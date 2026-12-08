"""Pemanggil LLM default dan resolusi konfigurasi AI (user > tenant > global).

Dipindah dari query_planner (mesin Tier 1 yang sudah dihapus). `panggil_llm_default`
memanggil gateway OpenAI-compatible / Anthropic lewat `build_chat_url`;
`resolve_ai_config` mencari config AI dan mendekripsi api_key dengan Fernet.
Kegagalan gateway -> PlanningError, config tidak ada/rusak -> AIConfigError.
"""
import json
import logging

import httpx
from fastapi import HTTPException

from app.core.config import settings
from app.services.galat_domain import AIConfigError, PlanningError
from app.core.security import decrypt_credential
from app.services.ai_orchestrator import build_chat_url

logger = logging.getLogger(__name__)

_LLM_TIMEOUT_SECONDS = settings.llm_timeout_seconds
_MAX_TOKENS_ANTHROPIC = 4096


# ---------------------------------------------------------------------------
# Default LLM call (httpx, pola ai_orchestrator.build_chat_url)
# ---------------------------------------------------------------------------
async def panggil_llm_default(system: str, user: str, ai_config: dict, response_json: bool = True) -> str:
    """Panggilan HTTP default ke gateway AI (openai/anthropic).

    openai: messages system+user + response_format json_object jika response_json=True.
    anthropic: system terpisah + messages.
    Semua kegagalan jaringan/HTTP/konten -> PlanningError (bukan exception
    HTTP — pemetaan status dilakukan router).
    """
    api_type = (ai_config.get("api_type") or "openai").lower()
    model = ai_config.get("model")
    api_key = ai_config.get("api_key")
    temperature = ai_config.get("temperature", 0.2)

    try:
        url = build_chat_url({**ai_config, "api_type": api_type})
    except HTTPException as e:
        raise PlanningError(f"api_type tidak dikenali: {e.detail}") from e

    if api_type == "openai":
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": _MAX_TOKENS_ANTHROPIC,
        }
        if response_json:
            payload["response_format"] = {"type": "json_object"}
    else:  # anthropic
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01",
                   "Content-Type": "application/json"}
        payload = {
            "model": model,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": _MAX_TOKENS_ANTHROPIC,
        }

    from app.services.ai_usage import usage_context
    from types import SimpleNamespace
    meter = usage_context.get()
    call = await meter.begin_call(ai_config, payload) if meter else None
    try:
        async with httpx.AsyncClient(timeout=_LLM_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, headers=headers, json=payload)
    except BaseException as error:
        if meter:
            await meter.complete_call(call, failed=True)
        if isinstance(error, (httpx.TimeoutException, httpx.ConnectError)):
            raise PlanningError('AI gateway tidak dapat dihubungi.') from error
        raise
    if meter:
        try:
            received, _ = json.JSONDecoder().raw_decode(resp.text.strip())
        except (ValueError, TypeError):
            received = {}
        usage = received.get('usage')
        if api_type == 'anthropic' and isinstance(usage, dict):
            usage = {'prompt_tokens':usage.get('input_tokens'), 'completion_tokens':usage.get('output_tokens')}
        await meter.complete_call(call, SimpleNamespace(usage=usage, content=received.get('choices') or received.get('content')), failed=resp.status_code != 200)

    if resp.status_code != 200:
        # Pesan RINGKAS utk user (2026-09-02: popup panjang berisi JSON provider
        # dikomplain user; pola sama dgn perbaikan di admin/ai_configs.py).
        _reason = {401: "API Key tidak valid untuk provider ini",
                   403: "API Key tidak punya akses ke model ini",
                   404: "Base URL atau model salah (endpoint tidak ditemukan)",
                   429: "Rate limit provider — coba lagi sebentar"}.get(
            resp.status_code, f"Provider AI merespons HTTP {resp.status_code}")
        logger.warning("llm: gateway %s: %s", resp.status_code, resp.text[:200])
        raise PlanningError(_reason)

    try:
        raw_text = resp.text.strip()
        if "data: [DONE]" in raw_text:
            raw_text = raw_text.split("data: [DONE]")[0].strip()
        data, _ = json.JSONDecoder().raw_decode(raw_text)
        if api_type == "openai":
            if "error" in data:
                err_msg = data["error"].get("message") if isinstance(data["error"], dict) else str(data["error"])
                raise PlanningError(f"Provider AI: {err_msg}")
            if "choices" not in data or not data["choices"]:
                raise PlanningError(f"Respons AI tidak memuat pilihan jawaban (choices)")
            msg = data["choices"][0]["message"]
            content = msg.get("content")
            if (not content or not str(content).strip()) and msg.get("reasoning_content"):
                content = msg["reasoning_content"]
        else:
            content = data["content"][0]["text"]
    except PlanningError:
        raise
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise PlanningError(f"respons gateway tidak terbaca: {e}") from e

    if not content or not str(content).strip():
        raise PlanningError("AI mengembalikan konten kosong")
    return str(content)


# ---------------------------------------------------------------------------
# Resolusi konfigurasi AI (user > tenant > global)
# ---------------------------------------------------------------------------
_SELECT_CONFIG = (
    "SELECT id, scope, target_id, provider, model, api_key, temperature, "
    "api_type, base_url, manual_pricing FROM ai_configs WHERE scope = $1 AND target_id = $2 "
    "ORDER BY id LIMIT 1")


async def resolve_ai_config(pool, username: str, branch_code: str) -> dict:
    """Cari config AI untuk request chat ini: user > tenant > global.

    Raises:
        AIConfigError: tidak ada config sama sekali, API key kosong, atau
            API key gagal didekripsi (pesan siap ditampilkan ke user —
            HTTP 503 di router).
    """
    kandidat = (("user", username), ("tenant", branch_code), ("global", ""))
    row = None
    for scope, target in kandidat:
        row = await pool.fetchrow(_SELECT_CONFIG, scope, target)
        if row is not None:
            logger.info("llm: pakai ai_config scope '%s' (target '%s')",
                        scope, target)
            break
    if row is None:
        raise AIConfigError(
            "AI belum dikonfigurasi (tidak ada config scope user/tenant/global). "
            "Hubungi administrator.")

    cfg = dict(row)
    tersimpan = cfg.get("api_key")
    if not tersimpan:
        raise AIConfigError("Config AI ditemukan tetapi API key-nya kosong. "
                            "Hubungi administrator.")
    try:
        cfg["api_key"] = decrypt_credential(tersimpan)
    except Exception as e:
        raise AIConfigError(
            "API key tersimpan tidak dapat didekripsi (periksa FERNET_KEY).") from e
    return cfg
