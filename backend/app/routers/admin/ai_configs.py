"""Endpoints admin untuk konfigurasi AI provider & model."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from decimal import Decimal
import json
import asyncio
import asyncpg
import httpx
import logging

from app.core.database import get_core_pool
from app.core.security import require_admin_role, encrypt_credential, decrypt_credential
from app.services.admin_audit import audit_admin
from app.services.anthropic_llm import daftar_model_anthropic, uji_koneksi_anthropic

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - AI Configs"])


class ManualPricing(BaseModel):
    input_per_million: Decimal = Field(ge=0, le=1000000000, allow_inf_nan=False)
    output_per_million: Decimal = Field(ge=0, le=1000000000, allow_inf_nan=False)
    cached_input_per_million: Decimal | None = Field(default=None, ge=0, le=1000000000, allow_inf_nan=False)
    currency: str = Field(pattern=r'^[A-Z]{3}$')


class AIConfigCreate(BaseModel):
    scope: str
    target_id: str = ""
    provider: str
    api_key: str
    model: str
    temperature: float = 0.7
    api_type: str = "openai"
    base_url: str = ""
    manual_pricing: ManualPricing | None = None

    @field_validator("model")
    @classmethod
    def _model_wajib(cls, value: str) -> str:
        # Model kosong membuat chat gagal saat dipakai, bukan saat disimpan.
        value = (value or "").strip()
        if not value:
            raise ValueError("Model wajib dipilih")
        return value

class AIConfigUpdate(BaseModel):
    scope: str
    target_id: str = ""
    provider: str
    api_key: str = ""
    model: str
    temperature: float = 0.7
    api_type: str = "openai"
    base_url: str = ""
    manual_pricing: ManualPricing | None = None

    @field_validator("model")
    @classmethod
    def _model_wajib(cls, value: str) -> str:
        # Model kosong membuat chat gagal saat dipakai, bukan saat disimpan.
        value = (value or "").strip()
        if not value:
            raise ValueError("Model wajib dipilih")
        return value

class AIConfigTestDraft(BaseModel):
    api_type: str
    base_url: str
    api_key: str = ""
    config_id: int | None = None

class FetchModelsRequest(BaseModel):
    provider: str
    api_key: str = ""
    api_type: str = "openai"
    base_url: str = ""
    config_id: int | None = None


def validate_scope_target_shape(scope: str, target_id: str | None) -> str:
    """Validasi bentuk target_id sesuai scope (murni, tanpa DB).

    Returns target_id yang sudah di-trim. Raise HTTPException 400 bila tidak valid.
    Pengecekan eksistensi (tenant/user nyata) tetap di endpoint dengan DB.
    """
    if scope == "global":
        return ""
    tid = (target_id or "").strip()
    if not tid:
        raise HTTPException(status_code=400,
            detail=f"Target ID wajib diisi untuk scope {scope}")
    if " " in tid:
        raise HTTPException(status_code=400,
            detail="Target ID tidak boleh mengandung spasi — pilih dari daftar")
    if len(tid) > 100:
        raise HTTPException(status_code=400,
            detail="Target ID maksimal 100 karakter")
    return tid


def _normalize_base(base_url: str | None) -> str:
    """Rapikan base_url provider: buang whitespace & trailing slash.

    Gateway inference dengan route-matching ketat (mis. B.AI) menolak
    '/v1//models' (double slash akibat base_url berakhiran '/').
    """
    if not base_url:
        return ""
    return base_url.strip().rstrip("/")


def build_models_url(base_url: str | None, api_type: str = "openai") -> str:
    """URL /models untuk api_type openai; default ke api.openai.com bila kosong."""
    base = _normalize_base(base_url) or "https://api.openai.com/v1"
    return f"{base}/models"


def build_me_url(base_url: str | None) -> str:
    """URL /me untuk provider router/aggregator (mis. Nara Router)."""
    base = _normalize_base(base_url) or "https://api.openai.com/v1"
    return f"{base}/me"


_PESAN_KUNCI_ULANG = ("Base URL atau tipe API berubah: isi ulang API key. Kunci tersimpan hanya dipakai untuk "
                      "tujuan yang sama dengan saat disimpan.")


def _tujuan_sama(row, base_url: str | None, api_type: str | None) -> bool:
    return (_normalize_base(row["base_url"]) == _normalize_base(base_url)
            and (row["api_type"] or "openai") == (api_type or "openai"))


async def _kunci_tersimpan(pool, config_id: int, base_url: str | None, api_type: str | None) -> str:
    """Dekripsi kunci tersimpan hanya untuk base_url dan api_type yang sama dengan yang tersimpan.

    Tanpa syarat ini, sesi admin yang dicuri bisa mengarahkan kunci tersimpan ke host penyerang (dan endpoint
    ini menjadi jalan SSRF ke jaringan internal).
    """
    row = await pool.fetchrow("SELECT api_key, base_url, api_type FROM ai_configs WHERE id = $1", config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Konfigurasi tidak ditemukan")
    if not _tujuan_sama(row, base_url, api_type):
        raise HTTPException(status_code=400, detail=_PESAN_KUNCI_ULANG)
    try:
        return decrypt_credential(row["api_key"])
    except Exception:
        raise HTTPException(status_code=500, detail="Kredensial tersimpan tidak dapat didekripsi (periksa FERNET_KEY)")


async def _probe_openai_endpoint(client: httpx.AsyncClient, base_url: str | None, headers: dict) -> httpx.Response:
    """Coba GET /models; jika bukan 200 (mis. error 500 pada Nara Router), fallback ke /me."""
    url_models = build_models_url(base_url, api_type="openai")
    resp = None
    try:
        resp = await client.get(url_models, headers=headers)
        if resp.status_code == 200:
            return resp
    except Exception as e:
        logger.warning(f"Probe ke {url_models} gagal: {e}, mencoba fallback ke /me")

    try:
        url_me = build_me_url(base_url)
        resp_me = await client.get(url_me, headers=headers)
        if resp_me.status_code == 200:
            return resp_me
        return resp if resp is not None else resp_me
    except Exception:
        if resp is not None:
            return resp
        raise


def _extract_raw_models(data: dict) -> list[str]:
    """Ekstrak list model ID baik dari format standard OpenAI (/models: data: [{id: ...}])
    maupun format router /me (models: ["model-a", ...])."""
    if isinstance(data.get("data"), list):
        return [
            item["id"] if isinstance(item, dict) and "id" in item else str(item)
            for item in data["data"]
        ]
    if isinstance(data.get("models"), list):
        return [
            item["id"] if isinstance(item, dict) and "id" in item else str(item)
            for item in data["models"]
        ]
    return []


def get_provider_label(model_id: str, user_provider: str) -> str:
    """Menentukan provider label berdasarkan nama model."""
    first_part = model_id.split('-')[0] if '-' in model_id else model_id
    mapping = {
        "deepseek": "DeepSeek",
        "qwen": "Qwen",
        "mistral": "Mistral",
        "claude": "Claude",
        "gpt": "OpenAI",
        "llama": "Meta Llama",
        "gemini": "Google Gemini",
        "stepfun": "StepFun"
    }
    return mapping.get(first_part.lower(), user_provider)


@router.get("/ai-configs")
async def get_ai_configs(user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT id, scope, target_id, provider, model, temperature, api_type, base_url, manual_pricing
            FROM ai_configs
        """)
        return [
            {
                "id": r["id"],
                "scope": r["scope"],
                "target_id": r["target_id"],
                "provider": r["provider"],
                "model": r["model"],
                "temperature": r["temperature"],
                "api_type": r["api_type"],
                "base_url": r["base_url"],
                "manual_pricing": json.loads(r.get("manual_pricing")) if isinstance(r.get("manual_pricing"), str) else r.get("manual_pricing")
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching AI configs: {e}")
        raise HTTPException(status_code=500, detail="Gagal memuat konfigurasi AI") from e

@router.post("/ai-configs")
@audit_admin("ai-config-create", target="payload.model")
async def create_ai_config(payload: AIConfigCreate, user: dict = Depends(require_admin_role)):
    try:
        target_id_val = validate_scope_target_shape(payload.scope, payload.target_id)
        pool = await get_core_pool()
        if payload.scope != "global":
            await _ensure_target_exists(pool, payload.scope, target_id_val)
        if payload.scope == "global":
            existing = await _get_global_config(pool)
            if existing:
                raise HTTPException(status_code=409, detail={
                    "message": "Sudah ada konfigurasi scope Global",
                    "existing": existing,
                    "hint": "Gunakan endpoint PUT pada config tersebut untuk mengganti (update-in-place)",
                })
        encrypted_key = encrypt_credential(payload.api_key)
        await pool.execute("""
            INSERT INTO ai_configs (scope, target_id, provider, model, api_key, temperature, api_type, base_url, manual_pricing)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        """, payload.scope, target_id_val, payload.provider, payload.model, encrypted_key, payload.temperature, payload.api_type, payload.base_url,
            payload.manual_pricing.model_dump_json() if payload.manual_pricing else None)
        return {"message": "Konfigurasi AI berhasil disimpan"}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Konfigurasi dengan scope & target ini sudah ada")
    except Exception as e:
        logger.error(f"Error creating AI config: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.put("/ai-configs/{config_id}")
@audit_admin("ai-config-update", target="config_id")
async def update_ai_config(config_id: int, payload: AIConfigUpdate, user: dict = Depends(require_admin_role)):
    try:
        target_id_val = validate_scope_target_shape(payload.scope, payload.target_id)
        pool = await get_core_pool()
        if payload.scope == "global":
            existing = await _get_global_config(pool)
            if existing and existing["id"] != config_id:
                raise HTTPException(status_code=409, detail={
                    "message": "Sudah ada konfigurasi scope Global",
                    "existing": existing,
                    "hint": "Gunakan endpoint PUT pada config tersebut untuk mengganti (update-in-place)",
                })
        if payload.scope != "global":
            await _ensure_target_exists(pool, payload.scope, target_id_val)

        if payload.api_key and payload.api_key.strip():
            encrypted_key = encrypt_credential(payload.api_key)
            await pool.execute("""
                UPDATE ai_configs
                SET scope = $1, target_id = $2, provider = $3, model = $4,
                    temperature = $5, api_type = $6, base_url = $7, api_key = $8,
                    manual_pricing = CASE WHEN $10 THEN $11::jsonb ELSE manual_pricing END
                WHERE id = $9
            """, payload.scope, target_id_val, payload.provider, payload.model,
                payload.temperature, payload.api_type, payload.base_url, encrypted_key, config_id,
                "manual_pricing" in payload.model_fields_set, payload.manual_pricing.model_dump_json() if payload.manual_pricing else None)
        else:
            # Update tanpa API Key: kunci lama hanya boleh dipertahankan bila tujuannya tidak berubah.
            lama = await pool.fetchrow("SELECT base_url, api_type FROM ai_configs WHERE id = $1", config_id)
            if lama and not _tujuan_sama(lama, payload.base_url, payload.api_type):
                raise HTTPException(status_code=400, detail=_PESAN_KUNCI_ULANG)
            await pool.execute("""
                UPDATE ai_configs
                SET scope = $1, target_id = $2, provider = $3, model = $4,
                    temperature = $5, api_type = $6, base_url = $7,
                    manual_pricing = CASE WHEN $9 THEN $10::jsonb ELSE manual_pricing END
                WHERE id = $8
            """, payload.scope, target_id_val, payload.provider, payload.model,
                payload.temperature, payload.api_type, payload.base_url, config_id,
                "manual_pricing" in payload.model_fields_set, payload.manual_pricing.model_dump_json() if payload.manual_pricing else None)
        return {"message": "Konfigurasi berhasil diperbarui"}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Konfigurasi dengan scope & target ini sudah ada")
    except Exception as e:
        logger.error(f"Error updating AI config {config_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.delete("/ai-configs/{config_id}")
@audit_admin("ai-config-delete", target="config_id")
async def delete_ai_config(config_id: int, user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        await pool.execute("DELETE FROM ai_configs WHERE id = $1", config_id)
        return {"message": "Konfigurasi berhasil dihapus"}
    except Exception as e:
        logger.error(f"Error deleting AI config: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.post("/ai-configs/{config_id}/test")
@audit_admin("ai-config-test", target="config_id")
async def test_ai_config(config_id: int, user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    row = await pool.fetchrow("SELECT api_type, base_url, api_key FROM ai_configs WHERE id = $1", config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Config tidak ditemukan")

    api_type = row["api_type"]

    try:
        decrypted_key = decrypt_credential(row["api_key"])
    except Exception as e:
        logger.error(f"Decrypt gagal utk config {config_id}: {e}")
        return {"status": "disconnected", "message": "Kredensial tidak dapat didekripsi (periksa FERNET_KEY)"}

    if api_type == "anthropic":
        return await uji_koneksi_anthropic(decrypted_key, row["base_url"])

    headers = {"Authorization": f"Bearer {decrypted_key}"}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await _probe_openai_endpoint(client, row["base_url"], headers)
            if resp.status_code == 200:
                return {"status": "connected", "message": "Koneksi berhasil"}
            return {"status": "disconnected", "message": f"Gagal: {resp.status_code}"}
    except Exception as e:
        return {"status": "disconnected", "message": str(e).splitlines()[0][:120]}

@router.post("/ai-providers/models")
@audit_admin("ai-provider-models", target="payload.provider")
async def fetch_models_from_provider(payload: FetchModelsRequest, user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    final_api_key = payload.api_key
    if not final_api_key and payload.config_id:
        final_api_key = await _kunci_tersimpan(pool, payload.config_id, payload.base_url, payload.api_type)
    elif not final_api_key and not payload.config_id:
        raise HTTPException(status_code=400, detail="API Key wajib diisi untuk mode tambah baru")

    headers = {}
    if payload.api_type == "openai":
        headers = {"Authorization": f"Bearer {final_api_key}"}
    elif payload.api_type == "anthropic":
        import anthropic
        try:
            raw_models = await daftar_model_anthropic(final_api_key, payload.base_url)
        except anthropic.APIStatusError as error:
            # Sama dengan jalur OpenAI: status provider tidak diteruskan apa
            # adanya agar 401/403 provider tidak dianggap sesi kadaluarsa.
            _reason = {401: "API Key tidak valid untuk provider ini",
                       403: "API Key tidak punya akses ke endpoint ini",
                       404: "Base URL salah (endpoint models tidak ditemukan)",
                       429: "Rate limit provider — coba lagi nanti"}.get(
                error.status_code, f"Provider merespons HTTP {error.status_code}")
            raise HTTPException(status_code=502, detail=_reason)
        except anthropic.APIConnectionError:
            raise HTTPException(status_code=502, detail="Gagal menghubungi provider AI")
        return {"provider": payload.provider, "models": [
            {"id": m, "label": m.replace("-", " ").title(),
             "provider": get_provider_label(m, payload.provider)} for m in raw_models]}
    else:
        raise HTTPException(status_code=400, detail="api_type tidak dikenali")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await _probe_openai_endpoint(client, payload.base_url, headers)
            if resp.status_code != 200:
                # Status provider TIDAK diteruskan apa adanya: 401/403 dari provider
                # dicocokkan interceptor frontend sebagai sesi-kadaluarsa -> logout paksa.
                # Kegagalan provider = gateway error (502). Pesan RINGKAS (2026-09-02:
                # user komplain popup panjang — JSON body provider tidak berguna di UI).
                _reason = {401: "API Key tidak valid untuk provider ini",
                           403: "API Key tidak punya akses ke endpoint ini",
                           404: "Base URL salah (endpoint models tidak ditemukan)",
                           429: "Rate limit provider — coba lagi nanti"}.get(
                    resp.status_code, f"Provider merespons HTTP {resp.status_code}")
                raise HTTPException(status_code=502, detail=_reason)
            data = resp.json()
            raw_models = _extract_raw_models(data)

            formatted_models = [
                {
                    "id": m,
                    "label": m.replace("-", " ").title(),
                    "provider": get_provider_label(m, payload.provider)
                }
                for m in raw_models
            ]
            return {"provider": payload.provider, "models": formatted_models}
    except HTTPException:
        raise  # jangan telan status code asli dari provider (mis. 401/403) — dulu jadi 500
    except Exception as e:
        logger.error(f"Error fetching models: {e}")
        raise HTTPException(status_code=502, detail="Gagal menghubungi provider AI")

@router.post("/ai-configs/test-draft")
@audit_admin("ai-config-test-draft")
async def test_ai_config_draft(payload: AIConfigTestDraft, user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    final_api_key = payload.api_key
    if not final_api_key and payload.config_id:
        final_api_key = await _kunci_tersimpan(pool, payload.config_id, payload.base_url, payload.api_type)
    elif not final_api_key and not payload.config_id:
        raise HTTPException(status_code=400, detail="API Key wajib diisi untuk mode tambah baru")

    try:
        if payload.api_type == "openai":
            headers = {"Authorization": f"Bearer {final_api_key}"}
        elif payload.api_type == "anthropic":
            return await uji_koneksi_anthropic(final_api_key, payload.base_url)
        else:
            return {"status": "disconnected", "message": "Tipe API tidak didukung"}

        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await _probe_openai_endpoint(client, payload.base_url, headers)
            if resp.status_code == 200:
                return {"status": "connected", "message": "Koneksi berhasil!"}
            return {"status": "disconnected", "message": f"Gagal: {resp.status_code}"}
    except Exception as e:
        return {"status": "disconnected", "message": f"Error: {str(e).splitlines()[0][:120]}"}


async def _ensure_target_exists(pool, scope: str, target_id: str) -> None:
    """Scope tenant/user wajib menunjuk entitas nyata — tolak target hantu (400)."""
    if scope == "tenant":
        exists = await pool.fetchval("SELECT 1 FROM tenants WHERE branch_code = $1", target_id)
        if not exists:
            raise HTTPException(status_code=400,
                detail=f"Cabang '{target_id}' tidak terdaftar sebagai tenant (hubungkan database dulu)")
    elif scope == "user":
        row = await pool.fetchrow("SELECT role FROM users WHERE username = $1", target_id)
        if not row:
            raise HTTPException(status_code=400,
                detail=f"User '{target_id}' tidak ditemukan")
        if row["role"] != "user":
            raise HTTPException(status_code=400,
                detail="Scope user hanya untuk role 'user' — admin mengatur global")


async def _get_global_config(pool) -> dict | None:
    """Ambil satu-satunya config global (max 1 dijamin index DB). None bila belum ada."""
    row = await pool.fetchrow(
        "SELECT id, provider, model FROM ai_configs WHERE scope = 'global' LIMIT 1")
    return dict(row) if row else None


async def _probe(row) -> tuple[int, dict]:
    """Tes satu config AI; tidak pernah raise — selalu return hasil."""
    try:
        api_key = decrypt_credential(row["api_key"]) if row["api_key"] else ""
        if row["api_type"] == "anthropic":
            return row["id"], await uji_koneksi_anthropic(api_key, row["base_url"])
        headers = {"Authorization": f"Bearer {api_key}"}
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await _probe_openai_endpoint(client, row["base_url"], headers)
        if resp.status_code == 200:
            return row["id"], {"status": "connected", "message": "Koneksi berhasil"}
        return row["id"], {"status": "disconnected", "message": f"Gagal: {resp.status_code}"}
    except Exception as e:
        return row["id"], {"status": "disconnected", "message": str(e).split("\n")[0][:120]}


@router.post("/ai-configs/test-all")
@audit_admin("ai-config-test-all")
async def test_all_ai_configs(user: dict = Depends(require_admin_role)):
    """
    Tes koneksi SEMUA config AI secara paralel.
    Return: { "<config_id>": {status, message}, ... }
    """
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("SELECT id, api_type, base_url, api_key FROM ai_configs")
        if not rows:
            return {}
        results = await asyncio.gather(*(_probe(r) for r in rows))
        return {str(cid): payload for cid, payload in results}
    except Exception as e:
        logger.error(f"ai-configs test-all failed: {e}")
        return {}
