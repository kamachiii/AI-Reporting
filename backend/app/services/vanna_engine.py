"""Orkestrasi chat Vanna: pintu `jalankan_mode_vanna` -> Agent Vanna resmi (`agen/vanna_agen`).

Menyiapkan tenant, role, KB dan skema efektif; menjalankan agen per domain (fanout);
memeriksa bentuk hasil; menyusun ringkasan yang hanya memakai angka dari hasil; menyimpan
percakapan, konteks native dan audit. Helper tertutup ada di `vanna_audit`,
`vanna_perbandingan`, `vanna_fanout_domain`, `vanna_prompt` (diekspor ulang di sini).
"""
from app.services.chat_deadline import MARGIN_FANOUT_DETIK, bagian_permintaan, sisa_waktu
from app.services.database_source import (
    source_for_chat,
    current_tenant_row,
    validate_snapshot,
    current_source,
    current_dialect, DIALEK,
    source_fingerprint,
    tenant_dialect,
    source_metadata,
)
import asyncio
import json
from copy import deepcopy
import logging
import re
import time
from app.core.config import settings

from app.services.chat_pipeline import (
    resolve_tenant,
    tulis_audit,
    ambil_atau_buat_conversation,
    simpan_pesan,
    _siapkan_skema_efektif,
    VerifierDitolak,
)
from app.services.role_guard import (
    RoleDitolak,
    RolePermissionUnavailable,
    ambil_izin_role,
    bisnis_role_user,
    catat_gagal_scope_role,
    komposisikan_izin,
)
from app.services.knowledge_base import muat_kb_gabungan
from app.services.query_executor import _konversi_nilai, verify_and_execute
from app.services.presenter import angka_melanggar, kumpulkan_angka_diizinkan
from app.services.galat_domain import AIConfigError
from app.services.llm_config import panggil_llm_default, resolve_ai_config
from app.services.conversation_intent import (
    CONVERSATION_REPLIES, REFUSAL_REPLIES, VannaOutputError, pure_social_kind,
)
from app.services.previous_result_context import (
    previous_result_context, latest_result_context, ExplainPreviousResultArgs, explanation_error,
    can_explain_previous, asks_to_explain_result,
)
from app.services.vanna_context import request_context, runtime_kb_items, project_request_context
from app.services.result_semantics import result_column_metadata
from app.services.fanout_engine import susun_ringkasan_eksekutif_multi, cek_apakah_perlu_komparasi
from app.services.sql_guard import SqlGuardError
from app.services.result_shape_guard import (
    requested_comparison_years,
    requested_group_dimensions,
    requested_annual_monthly_contract,
    normalize_requested_grain,
    canonical_month_column,
    unavailable_result_dimensions,
    validate_vanna_result_shape,
)
from app.services.batas_hasil import MAX_LIMIT  # noqa: E402
# Helper dipindah dari engine pada fase 2. Nama di bawah dipakai engine sendiri, jadi patch tes pada
# `vanna_engine.<nama>` mengenai panggilan engine. Tes yang memanggil helper langsung mengimpor dari modul
# pendefinisinya (review 3.12, dijaga test_impor_helper_vanna).
from app.services.vanna_audit import (  # noqa: E402
    _pesan_dimensi_data_tidak_tersedia,
    _ringkas_alasan_penolakan_verifier,
    _jejak_verifier_aman,
    _percobaan_sql_untuk_audit,
    _waktu_tahap_audit_aman,
    _detik_log,
    _daftar_detik_log,
    _kegagalan_tab_fanout_untuk_audit,
    _native_agent_arguments,
    _penolakan_hanya_scope_role,
    _identitas_tabel_di_luar_skema,
    _punya_penolakan_scope_role,
    _failure_evidence,
    _kegagalan_generasi_tanpa_sql,
    _tab_perlu_diulang,
    _refresh_recorded_sql_failure,
)
from app.services.vanna_perbandingan import (  # noqa: E402
    _ringkasan_komparasi_tahunan,
    _selisih_antar_putaran,
    _arah_perbandingan_salah,
    _bukti_putaran_sebelumnya,
)
from app.services.vanna_fanout_domain import (  # noqa: E402
    _fanout_analitik_3s,
    _fanout_multi_domain_vanna,
    _intent_vanna_dengan_riwayat,
    _prompt_vanna_dengan_riwayat,
)
from app.services.vanna_prompt import (  # noqa: E402
    _SQL_PREV_MEMORY_MAX_CHAR,
    _KOLOM_PREV_MAX,
    _dengan_pilihan,
    _izinkan_bulanan_implisit,
)

logger = logging.getLogger(__name__)


class AIProviderUnavailableError(AIConfigError):
    """Gangguan sementara provider berbeda dari verifier yang menolak SQL."""


def _konfigurasi_ai_vanna_sdk(config: dict) -> dict:
    """Normalize formatting, preserving the selected provider and model.

    An invalid endpoint is a configuration failure before any Agent/tool call,
    not a rejection of the user's SQL. Do not expose the URL (may contain secrets).
    """
    import httpx
    normalized = dict(config)
    api_type = (config.get('api_type') or 'openai').lower()
    if api_type not in {'openai', 'anthropic'}:
        raise AIConfigError('Tipe API konfigurasi AI tidak dikenali. Admin perlu memilih OpenAI-compatible atau Anthropic.')
    raw = config.get('base_url')
    if api_type == 'anthropic':
        from app.services.anthropic_llm import anthropic_base_url
        normalized['base_url'] = anthropic_base_url(raw)
        return normalized
    if raw is None or raw == '':
        # Same OpenAI-compatible default as ai_orchestrator.build_chat_url.
        # Pass it explicitly so the PoC's ByNara/environment default cannot win.
        normalized['base_url'] = 'https://api.openai.com/v1'
        return normalized
    if raw is not None and raw != '':
        try:
            endpoint = raw.strip().rstrip('/')
            url = httpx.URL(endpoint)
            valid = url.scheme in {'http', 'https'} and bool(url.host)
        except (AttributeError, httpx.InvalidURL, ValueError):
            valid = False
        if not valid:
            raise AIConfigError('URL layanan AI tidak sah. Admin perlu memeriksa alamat HTTP/HTTPS pada konfigurasi AI.')
        normalized['base_url'] = endpoint
    return normalized


@tenant_dialect
async def _sc_berperan(core_pool, tenant, user):
    """Skema + KB terlarang untuk jalur vanna dengan batasan role (Fase C).

    Returns (sc, kb_forbidden, dibatasi, sc_full, kb). Tanpa role bisnis =
    skema penuh tenant + kb_forbidden (paritas penuh perilaku lama; KB
    allowlist TIDAK diterapkan di jalur vanna, seperti semula). Dengan role
    = skema efektif hasil _siapkan_skema_efektif; konfigurasi role rusak ->
    RolePermissionUnavailable (fail-closed dan dicatat untuk admin). sc_full =
    skema penuh pra-potong (untuk saring konteks prompt). kb = KB gabungan
    (untuk glosarium prompt).
    """
    sc_full = tenant.get("schema_config_json") or {}
    # Review 3.4: snapshot rusak adalah kegagalan teknis, bukan skema kosong (model tidak boleh
    # bekerja tanpa tabel lalu menjawab seolah datanya tidak ada).
    if isinstance(sc_full, str):
        try:
            sc_full = json.loads(sc_full)
        except ValueError as error:
            raise SqlGuardError('Snapshot skema sumber rusak; refresh skema diperlukan.') from error
    if not isinstance(sc_full, dict):
        raise SqlGuardError('Snapshot skema sumber rusak; refresh skema diperlukan.')
    try:validate_snapshot(tenant,sc_full)
    except ValueError as error:raise SqlGuardError(str(error)) from error
    sc_full={**sc_full,'db_engine':current_source().db_engine,
             'database':current_source().db_name,'schemas':current_source().db_schemas,
             '_source_identity':{'fingerprint':source_fingerprint(tenant),
                 'db_engine':current_source().db_engine,'revision':tenant.get('source_revision',1)}}
    schema_tables = set((sc_full.get("tables") or {}).keys())
    from app.services.knowledge_base import access_policy_from_kb, KnowledgeBaseUnavailable
    policy = access_policy_from_kb(tenant.get('knowledge_base'))
    try:
        kb = await muat_kb_gabungan(core_pool, tenant.get("knowledge_base"),
                                      schema_tables, branch_code=tenant.get('branch_code'),
                                      source_identity=source_metadata(tenant))
        if (kb.get('_kb_health') or {}).get('global_available') is False:
            raise KnowledgeBaseUnavailable('Aturan KB global tidak dapat dimuat; permintaan data belum dikirim ke AI.')
        kb.update(policy)
        kb_forbidden = policy['tabel_dilarang']
    except KnowledgeBaseUnavailable:
        raise
    except Exception as error:
        raise KnowledgeBaseUnavailable('Konteks KB cabang gagal dimuat. Izin akses tidak diubah.') from error
    role = bisnis_role_user(user)
    if not role:
        return sc_full, kb_forbidden, False, sc_full, kb
    role_perms = await ambil_izin_role(
        core_pool, role, tenant.get("db_connection_id"))
    if not role_perms:
        raise RolePermissionUnavailable(role, "permission_row_missing")
    # Sumber ber-mode 'kategori' (migrasi 033): izin efektif berasal dari
    # pohon kategori untuk (role, perusahaan, cabang). Tanpa pemberian
    # kategori -> fail-closed. Deny kolom lama tetap menang (gabung).
    from app.services.kategori_akses import izin_efektif_sumber
    role_perms = await izin_efektif_sumber(
        core_pool, role=role, db_connection_id=tenant.get("db_connection_id"),
        branch_code=tenant.get("branch_code"), izin_lama=role_perms,
        nama_tabel_skema=schema_tables)
    if (role_perms or {}).get("mapping_missing"):
        # Sumber mode lama tanpa aturan role untuk sumber ini: default tolak (K4).
        raise RolePermissionUnavailable(role, "source_mapping_missing")
    try:
        diizinkan, dikecualikan, _ = komposisikan_izin(
            [], [],
            role_perms,
            {t: [c.get("name", "") for c in (info.get("columns") or [])]
             for t, info in (sc_full.get("tables") or {}).items()})
        sc_eff, _ = _siapkan_skema_efektif(
            sc_full, kb_forbidden, diizinkan, dikecualikan)
    except RoleDitolak as error:
        raise RolePermissionUnavailable(
            role, "permission_scope_mismatch") from error
    except VerifierDitolak as error:
        raise RolePermissionUnavailable(
            role, "permission_scope_invalid") from error
    return sc_eff, kb_forbidden, True, sc_full, kb


async def _eksekusi_vanna_terverifikasi(pool_tenant, sql: str, sc: dict,
                                        kb_forbidden, row_cap: int = 500,
                                        params=None) -> dict:
    """Eksekusi SQL BUATAN LLM lewat gerbang penuh (Fase B durable fix).

    SQL builder internal (revenue/komparasi/rincian deterministik, splitter
    fanout) TIDAK lewat sini — dibentuk kode tepercaya dan dieksekusi jalur
    AST-only seperti semula (provenance-based trust boundary).
    Verdict deterministik gagal -> SqlGuardError (fail-closed; pemanggil
    single-query boleh repair maks 2x, fanout gagal per-tab). Transient
    (timeout/executor/asyncpg) -> propagasi ke pemanggil apa adanya.
    """
    hasil = await verify_and_execute(pool_tenant, sql, sc, params=params,
                                     kb_forbidden=kb_forbidden, row_cap=row_cap)
    if not hasil["verdict"]["ok"]:
        raise SqlGuardError(
            f"verifier menolak (gate {hasil['verdict'].get('gate')}): "
            f"{hasil['verdict'].get('reason')}")
    return hasil["result"]


def _kolom_skema(schema: dict, table_name: str) -> set[str]:
    tables = schema.get("tables") or {}
    info = next((value for name, value in tables.items()
                 if str(name).casefold() == table_name.casefold()), {})
    columns = (info.get("columns") or []) if isinstance(info, dict) else []
    return {
        str(column.get("name") if isinstance(column, dict) else column).casefold()
        for column in columns
    }


async def _preflight_mekanik_terisi(
    pool_tenant, schema: dict, kb_forbidden, question: str,
) -> dict | None:
    """Cek cepat apakah kode mekanik tersedia sebelum memanggil provider.

    Hanya aktif untuk permintaan rincian mekanik servis dan skema yang punya
    relasi transaksi mekanik yang dikenali. Tabel master saja tidak cukup.
    Query tetap parameterized, melalui verifier, tenant_pool, dan executor
    read-only yang sama dengan SQL Agent. `None` berarti skema tidak cukup
    dikenal untuk melakukan preflight dengan aman.
    """
    if "mekanik" not in requested_group_dimensions(question):
        return None
    if not re.search(r"\b(?:servis|service|bengkel|work\s+order|\bwo\b)\b",
                     question or "", re.IGNORECASE):
        return None
    wo_columns = _kolom_skema(schema, "srvt_wo")
    detail_columns = _kolom_skema(schema, "srvt_wodetail")
    faktur_columns = _kolom_skema(schema, "srvt_faktur")
    faktur_detail_columns = _kolom_skema(schema, "srvt_fakturdetail")
    years = set(re.findall(r"\b20\d{2}\b", question or ""))
    year = next(iter(years)) if len(years) == 1 else None
    clauses = []

    # Baris jasa pada faktur menyimpan nama/kode mekanik yang benar-benar
    # ditugaskan. Hitung kehadiran data transaksi, bukan keberadaan master.
    fact_detail_codes = [column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
        "nama_mechanic", "nama_mekanik", "namamechanic", "namamekanik",
    ) if column in faktur_detail_columns]
    if fact_detail_codes and "nomor_faktur" in faktur_detail_columns and {
        "nomor", "tanggal",
    }.issubset(faktur_columns):
        assigned = " OR ".join(
            f"(fd.{column} IS NOT NULL AND TRIM(fd.{column}::text) <> '')"
            for column in fact_detail_codes
        )
        conditions = [f"({assigned})"]
        if "batal" in faktur_columns:
            conditions.append("NOT COALESCE(f.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM f.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_faktur AS f "
            "JOIN srvt_fakturdetail AS fd ON fd.nomor_faktur = f.nomor "
            "WHERE " + " AND ".join(conditions)
        )

    # Mekanik juga dapat dicatat pada header WO/faktur atau per rincian tugas.
    # Kehadiran tabel master saja tidak membuktikan ada penugasan transaksi.
    wo_code = next((column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
    ) if column in wo_columns), None)
    if wo_code and "tanggal" in wo_columns:
        conditions = [
            f"w.{wo_code} IS NOT NULL",
            f"TRIM(w.{wo_code}::text) <> ''",
        ]
        if "batal" in wo_columns:
            conditions.append("NOT COALESCE(w.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM w.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_wo AS w WHERE " + " AND ".join(conditions)
        )

    if {"nomor", "tanggal"}.issubset(wo_columns) and {
        "nomor_wo", "kode_mekanik",
    }.issubset(detail_columns):
        conditions = [
            "d.kode_mekanik IS NOT NULL",
            "TRIM(d.kode_mekanik::text) <> ''",
        ]
        if "batal" in wo_columns:
            conditions.append("NOT COALESCE(w.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM w.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_wo AS w "
            "JOIN srvt_wodetail AS d ON d.nomor_wo = w.nomor "
            "WHERE " + " AND ".join(conditions)
        )

    mechanic_code = next((column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
    ) if column in faktur_columns), None)
    if mechanic_code and (not year or "tanggal" in faktur_columns):
        conditions = [
            f"f.{mechanic_code} IS NOT NULL",
            f"TRIM(f.{mechanic_code}::text) <> ''",
        ]
        if "batal" in faktur_columns:
            conditions.append("NOT COALESCE(f.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM f.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_faktur AS f WHERE " + " AND ".join(conditions)
        )

    if not clauses:
        return None
    sql = " UNION ALL ".join(clauses) + " LIMIT 1"
    params = [int(year)] if year else None
    if not current_source().profil.template_asli:
        from app.services.internal_sql import compile_internal_sql
        sql,params=compile_internal_sql(sql,params or [],current_source())
    try:
        hasil = await _eksekusi_vanna_terverifikasi(
            pool_tenant, sql, schema, kb_forbidden, row_cap=1, params=params)
    except SqlGuardError:
        # Skema/profil tenant yang berbeda: lewati probe dan biarkan jalur
        # Agent + verifier menangani query seperti biasa.
        logger.debug("Preflight mekanik dilewati karena verifier menolak probe")
        return None
    return {
        "available": bool(hasil.get("rows")),
        "sql": sql,
        "duration_ms": int(hasil.get("duration_ms") or 0),
    }


def _bersihkan_emoji_teks(teks: str) -> str:
    """Membersihkan emoji unicode dan simbol piktograf dari teks (Zero Emoji policy)."""
    if not teks:
        return ""
    clean = re.sub(r'[\U00010000-\U0010ffff]', '', teks)
    clean = re.sub(r'[\u2600-\u27bf\u2300-\u23ff\u2b50\u200d\ufe0f]', '', clean)
    return clean.strip()


# Concurrency Semaphore untuk membatasi beban query AI serentak (maksimal 5 serentak)
VANNA_SEMAPHORE = asyncio.Semaphore(5)


def _tab_timeout_antrean(detik_antre: float) -> dict:
    """Hasil tab fanout yang habis waktu saat menunggu giliran agent (review 1.11).

    Bentuknya sama dengan TIMEOUT dari agent, jadi audit mencatat jenis `timeout` dan tab lain tetap tampil sebagai
    hasil parsial. SQL belum pernah dijalankan untuk tab ini.
    """
    from app.services.query_failure import failure
    return {"status": "TIMEOUT_ANTREAN", "jumlah_lolos_verifier": 0, "jumlah_sql_dieksekusi": 0,
            "jumlah_sql_dicek_verifier": 0, "verdict_per_sql": [],
            "durasi_tahap": {"queue_ms": round(detik_antre * 1000, 1)},
            "failure": failure("request_timeout", "queue", "vanna", sql_executed=False, cancelled=True)}


async def ambil_riwayat_percakapan_terakhir(core_pool, conversation_id: int | None, limit: int = 4) -> list[dict]:
    """Mengambil riwayat percakapan terakhir (user questions dan assistant summaries/numbers) untuk konteks multi-turn.

    MEDIUM-4 (T-13) Item 1: entri assistant juga membawa `sql` + `columns` dari
    jawaban sebelumnya. Tanpa itu, permintaan refine ("diurutkan berdasarkan
    tanggal") diterjemahkan LLM sebagai kueri baru dari nol — bukan modifikasi
    kueri sebelumnya. SQL dipotong MAX 500 char (hemat token) dan kolom dibatasi
    24 nama agar prompt tidak membengkak.
    """
    if not conversation_id:
        return []
    # Galat database TIDAK ditelan: riwayat yang gagal dimuat harus menjadi kegagalan teknis, bukan "tanpa konteks"
    # (pertanyaan lanjutan akan diam-diam kehilangan cakupan warisan). Yang ditoleransi hanya isi pesan lama yang
    # tidak bisa dibaca sebagai JSON.
    rows = await core_pool.fetch(
        "SELECT role, content FROM messages WHERE conversation_id = $1 ORDER BY id DESC LIMIT $2",
        conversation_id, limit
    )
    if not rows:
        return []
    msgs = []
    for r in reversed(rows):
        role = r["role"]
        raw_content = r["content"] or ""
        if role == "user":
            msgs.append({"role": "user", "text": raw_content.strip()})
        elif role == "assistant":
            text_to_show = raw_content
            sql_prev = ""
            kolom_prev: list[str] = []
            query_context = ""
            result_context = None
            pending_clarification = None
            conversation_kind = None
            data = {}
            try:
                data = json.loads(raw_content)
                if data.get("source") == "memory":
                    msgs.append({"role": "assistant", "text":
                        "Jawaban historis dari SQL Memory tidak digunakan sebagai bukti. "
                        "Permintaan data membutuhkan query AI baru."})
                    continue
                result_context = previous_result_context(data)
                query_context = str(data.get("query_context") or (data.get('request_context') or {}).get('resolved_question') or "")
                pending_clarification = data.get("pending_clarification")
                conversation_kind = data.get("conversation_kind")
                q = data.get("question", "")
                ringkasan = data.get("ringkasan", "")
                tabs = data.get("tabs", [])
                tab_info = ""
                if tabs:
                    tab_titles = [t.get("title", "") for t in tabs if t.get("title")]
                    tab_info = f" [Tabs: {', '.join(tab_titles)}]"
                if ringkasan:
                    text_to_show = f"{ringkasan}{tab_info}"
                elif q:
                    text_to_show = f"Menjawab '{q}'{tab_info}"
                sql_prev = str(data.get("sql") or "").strip()
                if isinstance(data.get("columns"), (list, tuple)):
                    kolom_prev = [
                        str(k).strip() for k in data["columns"] if str(k or "").strip()
                    ]
            except (ValueError, TypeError, AttributeError):
                data = data if isinstance(data, dict) else {}  # pesan lama/teks biasa
            entri = {"role": "assistant", "text": text_to_show[:800].strip()}
            if pending_clarification:
                entri["pending_clarification"] = pending_clarification
            if conversation_kind:
                entri["conversation_kind"] = conversation_kind
            if result_context:
                entri["result_context"] = result_context
            if query_context:
                entri["query_context"] = query_context
            if isinstance(data.get('request_context'),dict):
                entri['request_context']=data['request_context']
            if sql_prev:
                entri["sql"] = sql_prev[:_SQL_PREV_MEMORY_MAX_CHAR]
                entri["columns"] = kolom_prev[:_KOLOM_PREV_MAX]
            msgs.append(entri)
    return msgs


async def jalankan_mode_vanna(core_pool, tenant_pool_manager, user: dict,
                              question: str, branch_code: str,
                              llm_call_fn=None,
                              conversation_id: int | None = None,
                              inherited_topic: str | None = None,
                              lapor=None) -> dict:
    """Pintu tunggal chat: selalu Agent Vanna resmi (`jalankan_mode_vanna_sdk`).

    Mesin lama setelah cabang `_use_vanna_sdk` dihapus pada fase 2 (PROGRES 3gd) karena
    tidak terjangkau produksi. `llm_call_fn` dan `inherited_topic` diterima demi
    kompatibilitas pemanggil dan tidak dipakai. lapor: async callable opsional untuk
    event progres streaming.
    """
    return await jalankan_mode_vanna_sdk(
        core_pool, tenant_pool_manager,
        {k: v for k, v in user.items() if k != "_use_vanna_sdk"},
        question, branch_code, conversation_id=conversation_id, lapor=lapor)
def ekstrak_narasi(llm_output: str) -> str:
    """Ekstrak narasi dari response JSON atau raw text LLM."""
    text = (llm_output or "").strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            for k in ("narasi", "analysis", "penjelasan", "text", "response", "content", "summary"):
                if k in data and isinstance(data[k], str) and data[k].strip():
                    return data[k].strip()
            if len(data) == 1 and isinstance(list(data.values())[0], str):
                return list(data.values())[0].strip()
    except Exception:
        m_json = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
        if m_json:
            try:
                data = json.loads(m_json.group(1))
                if isinstance(data, dict):
                    for k in ("narasi", "analysis", "penjelasan", "text", "response"):
                        if k in data and isinstance(data[k], str) and data[k].strip():
                            return data[k].strip()
            except Exception:
                pass
    return text


async def buat_penjelasan_naratif(
    core_pool,
    user: dict,
    branch_code: str,
    question: str,
    sql: str,
    rows: list
) -> str:
    """Buat narasi penjelasan mendalam on-demand saat user mengklik tombol 'Jelaskan Lebih Dalam'."""
    ai_config = await resolve_ai_config(core_pool, user.get("username", ""), branch_code)
    panggil_fn = panggil_llm_default
    q_text = (question or "Analisis data hasil kueri").strip()
    sample_rows = rows[:5] if rows else []

    narr_prompt = f"""Kueri Data:
Pertanyaan: {q_text}
SQL: {sql}
Hasil Data (sampel 5 baris pertama):
{json.dumps(sample_rows, default=str)}
Total Baris: {len(rows)}

Sebagai senior business analyst dealer, buatkan analisis naratif bisnis yang mendalam, profesional, dan SANGAT MUDAH DIBACA dalam bahasa Indonesia untuk membantu manajemen dealer mengambil keputusan.

PANDUAN FORMAT TAMPILAN:
- JANGAN menuliskan satu paragraf panjang yang padat tanpa jeda baris.
- Pisahkan penjelasan menjadi 2-3 paragraf pendek dengan baris baru ganda (\\n\\n).
- Jika ada poin rekomendasi tindakan, awali dengan 'Rekomendasi:' pada paragraf terpisah dan gunakan poin bertitik (• ) agar mudah dicerna eksekutif.

Format respons HARUS berupa JSON murni dengan kunci 'narasi':
{{"narasi": "tulis analisis naratif terstruktur di sini..."}}"""

    raw_output = await panggil_fn(
        "You are a senior business data analyst. Always respond in pure JSON format with a 'narasi' key.",
        narr_prompt,
        ai_config
    )
    return ekstrak_narasi(raw_output)


def _muat_agent_vanna_sdk():
    """Modul Agent Vanna platform (dimuat saat dipakai, bukan saat import)."""
    from app.services.agen import vanna_agen
    return vanna_agen


def _ringkasan_vanna_sdk_aman(question: str, ringkasan: str,
                              rows: list[list], row_count: int,
                              parsial: bool = False,
                              columns: list | None = None,
                              column_metadata: dict | None = None,
                              request_spec: dict | None = None,
                              sql: str = '',
                              diagnostics: dict | None = None,
                              supporting_answers: list | None = None,
                              previous_result: dict | None = None,
                              _evidence_only: bool = False) -> str:
    """Bind measured narrative numbers to result metrics; mask context labels."""
    if supporting_answers:
        from app.services.supporting_evidence import validate_supporting_answers,append_supporting_answers
        main=_ringkasan_vanna_sdk_aman(question,ringkasan,rows,row_count,parsial,columns,
            column_metadata,request_spec,sql,diagnostics)
        valid=[];checks=[]
        for item in supporting_answers:
            try:
                checked=validate_supporting_answers([{'result_id':item.get('result_id'),'answer':item.get('answer')}],
                    [item],question=question)[0]
                valid.append(checked)
                checks.append({'result_id':checked['result_id'],**checked['validation']})
            except ValueError:
                checks.append({'result_id':item.get('result_id'),'decision':'rejected','reason':'unsupported_supporting_answer'})
        if diagnostics is not None:diagnostics['supporting_answers']=checks
        shown=append_supporting_answers(main,valid)
        if len(valid)!=len(supporting_answers):
            shown+='\n\nPenjelasan pemeriksaan tambahan belum seluruhnya dapat dicocokkan dengan bukti hasil.'
        return shown
    # Private audit evidence. Never include this dictionary in the chat response:
    # the draft may contain unsupported claims and tenant data.
    if diagnostics is not None:
        diagnostics.update(version=1, agent_summary=ringkasan or "",
                           row_count=row_count, decision="replaced",
                           reason="empty_result" if row_count == 0 and not rows and not parsial
                           else "preview_limit" if row_count >= MAX_LIMIT else "pending")
    if not _evidence_only and row_count == 0 and not rows and not parsial:
        return (f"Tidak ada baris yang cocok untuk permintaan: {question.strip()[:300]}. "
                "Hasil kosong tidak membuktikan adanya transaksi bernilai nol.")
    if not _evidence_only and row_count >= MAX_LIMIT:
        return (f"Menampilkan pratinjau {row_count} baris sesuai batas tampilan, bukan keseluruhan data. "
                "Jumlah atau nominal dalam pratinjau tidak boleh dianggap total seluruh transaksi.")
    ranked_scope_note = ''
    if columns and column_metadata:
        year_index=next((i for i,c in enumerate(columns) if column_metadata.get(c,{}).get('period_unit')=='year'
                         or str(c).casefold() in {'year','tahun','thn'}),None)
        groups={}
        dimensions=[i for i,c in enumerate(columns) if i!=year_index and column_metadata.get(c,{}).get('kind')=='dimension']
        if year_index is not None:
            for row in rows:groups.setdefault(str(row[year_index]),[]).append(tuple(row[i] for i in dimensions))
        ranking=(request_spec or {}).get('ranking') or {}
        if (ranking.get('count') or ranking.get('direction')) and ranking.get('cohort')=='per_period' and not ranking.get('include_other') and len(groups)>1 and dimensions:
            sets=[set(values) for values in groups.values()]
            if any(values!=sets[0] for values in sets[1:]):
                if not (ringkasan or '').strip():
                    if diagnostics is not None:
                        diagnostics['reason'] = 'incomparable_ranking_groups'
                    return 'Ranking dipilih terpisah per periode. Kelompok yang terpilih berbeda antar periode; persentase tren gabungan tidak dihitung. Lihat tabel untuk membandingkan kelompok yang sama.'
                # Different selected cohorts describe result scope. They do not
                # invalidate every per-group statement in the Agent's narrative.
                # Keep numeric evidence checks below before showing that text.
                ranked_scope_note = ('Catatan cakupan: ranking mencakup kelompok terpilih '
                    'yang berbeda pada setiap periode. Perbandingan gabungan kelompok '
                    'tersebut bukan tren seluruh populasi atau kelompok yang sama.')
                if diagnostics is not None:
                    diagnostics['scope_note'] = 'different_ranked_groups_per_period'
    if (not parsial and re.search(r"\b(?:hasil\s+)?parsial\b", ringkasan or "",
                                  flags=re.IGNORECASE)):
        if diagnostics is not None:
            diagnostics['reason'] = 'unsupported_partial_claim'
        return "Data tersedia sesuai query terakhir. Lihat tabel untuk rinciannya."
    # Two years do not make a monthly/entity breakdown an annual-only answer.
    # Keep the Agent's detailed narrative and validate its sourced numbers.
    summary_metadata=column_metadata or (result_column_metadata(sql,columns or []) if sql else {})
    has_detail=bool(requested_group_dimensions(question)) or any(
        info.get('kind')=='dimension' and info.get('period_unit')!='year'
        for info in summary_metadata.values())
    nonadditive=any(info.get('additive') is False for info in summary_metadata.values()
        if info.get('kind') in {'money','quantity'})
    if nonadditive and not (ringkasan or '').strip():
        if diagnostics is not None:diagnostics['reason']='no_narrative_non_additive_metric'
        return 'Rincian hasil tersedia pada tabel. Metrik yang tidak aditif tidak dijumlahkan menjadi total gabungan atau persentase tren antar kelompok.'
    deterministic = (None if _evidence_only else _ringkasan_komparasi_tahunan(question, columns or [], rows)
                     if not has_detail and not nonadditive and (len(rows)==2 or not (ringkasan or '').strip()) else None)
    if deterministic:
        if diagnostics is not None:
            diagnostics['reason'] = 'annual_comparison_from_result'
        return deterministic
    # User assumptions and requested limits are context, not measured results.
    diizinkan = kumpulkan_angka_diizinkan('', rows, row_count)
    from app.services.summary_evidence import build_summary_evidence, remove_supported_money_phrases, remove_supported_dates,remove_supported_rank_phrases,remove_table_row_numbers,remove_supported_rank_lists,remove_supported_filter_codes
    evidence = build_summary_evidence(sql, columns or [], rows, row_count)
    diizinkan.extend(evidence['allowed_numbers'])
    previous_tabs = [t for t in ((previous_result or {}).get('tabs') or [])
                     if isinstance(t, dict) and not t.get('error')]
    previous_numbers = []
    previous_money, previous_quantity = [], []
    delta_qty = delta_money = None
    if previous_tabs:
        # Angka dari putaran sebelumnya adalah bukti percakapan, bukan karangan.
        # Hanya relevan bila narasi memang membandingkan dengan putaran itu.
        from app.services.narrative_comparisons import (
            previous_result_evidence, _comparison_marker_present,
            _single_period_buckets)
        if _comparison_marker_present(ringkasan):
            previous_numbers, previous_years = previous_result_evidence(previous_result)
            diizinkan.extend(previous_numbers)
            diizinkan.extend(previous_years)
            # Selisih yang dapat dihitung dari angka kedua putaran juga bukti.
            selisih = _selisih_antar_putaran(evidence, previous_tabs,
                                             previous_result, row_count=row_count)
            if selisih:
                delta_qty, delta_money, nilai_selisih = selisih
                previous_numbers = list(previous_numbers) + nilai_selisih
                diizinkan.extend(nilai_selisih)
    from app.services.summary_evidence import remove_nonstatistical_zero_phrases
    numeric_narrative=remove_nonstatistical_zero_phrases(ringkasan)
    from app.services.narrative_comparisons import remove_supported_comparisons
    numeric_narrative,comparison_matches,comparison_errors=remove_supported_comparisons(
        numeric_narrative,sql,columns or [],rows,row_count,complete=not parsial,
        previous_tabs=previous_tabs or None,question=question)
    numeric_narrative,rank_list_matches=remove_supported_rank_lists(numeric_narrative,evidence['ranking_period_facts'])
    numeric_narrative,rank_matches,unsupported_rank = remove_supported_rank_phrases(numeric_narrative,evidence['rank_positions'])
    numeric_narrative,row_number_matches=remove_table_row_numbers(numeric_narrative)
    from app.services.summary_evidence import remove_supported_rank_bullets
    numeric_narrative,rank_bullet_matches=remove_supported_rank_bullets(numeric_narrative,sql,columns or [],rows)
    row_number_matches.extend(rank_bullet_matches)
    # Names may contain numbers (HR-V 1.5, model codes). An exact data label
    # is evidence for that label, not a new business amount. Check remaining
    # narrative numbers after removing only complete labels present in rows.
    # Mask complete, evidenced dates before month labels can match their prefixes.
    numeric_narrative, date_matches = remove_supported_dates(numeric_narrative,sql,columns or [],rows)
    from app.services.calendar_evidence import unsupported_date_ranges
    from app.services.summary_evidence import mask_result_entity_labels
    range_narrative=mask_result_entity_labels(ringkasan,sql,columns or [],rows,column_metadata=summary_metadata)
    date_range_errors=unsupported_date_ranges(range_narrative,sql)
    labels = {v for row in rows for v in row if isinstance(v, str) and len(v) >= 3 and re.search(r'[A-Za-z]',v)}
    removed_labels = []
    for label in sorted(labels, key=len, reverse=True):
        numeric_narrative, matches = re.subn(r"(?<!\w)" + re.escape(label) + r"(?!\w)",
                                           " [label data] ", numeric_narrative, flags=re.I)
        if matches:
            removed_labels.append(label)
    from app.services.summary_evidence import remove_request_number_labels,remove_supported_quantity_phrases
    numeric_narrative,request_label_matches,unsupported_request_labels=remove_request_number_labels(numeric_narrative,question,
        legacy_years=not sql,request_spec=request_spec)
    values=evidence['metric_values']
    numeric_narrative, money_matches, unsupported_money = remove_supported_money_phrases(numeric_narrative, values['money']+values['untyped']+previous_numbers)
    numeric_narrative, filter_code_matches = remove_supported_filter_codes(numeric_narrative,sql)
    numeric_narrative,quantity_matches,unsupported_quantity=remove_supported_quantity_phrases(numeric_narrative,
        values['quantity']+values['untyped']+previous_numbers,count_values=evidence['count_values'])
    arah_salah = _arah_perbandingan_salah(ringkasan, delta_qty, delta_money)
    if arah_salah and not comparison_errors:
        comparison_errors.append({'text': arah_salah, 'reason': 'comparison_direction'})
    rejected_numbers = angka_melanggar(numeric_narrative, diizinkan)
    if diagnostics is not None:
        diagnostics.update(checked_summary=numeric_narrative,
                           matched_comparison_phrases=comparison_matches,
                           rejected_comparison_phrases=comparison_errors,
                           removed_labels=removed_labels, allowed_numbers=diizinkan,
                           matched_money_phrases=money_matches,
                           matched_dates=date_matches,
                           rejected_date_ranges=date_range_errors,
                           matched_filter_codes=filter_code_matches,
                           matched_request_labels=request_label_matches,
                           rejected_request_labels=unsupported_request_labels,
                           matched_quantity_phrases=quantity_matches,
                           rejected_quantity_phrases=unsupported_quantity,
                           metric_values=values,
                           count_values=evidence['count_values'],
                           matched_rank_phrases=rank_matches,
                           matched_rank_lists=rank_list_matches,
                           rejected_rank_phrases=unsupported_rank,
                           removed_table_row_numbers=row_number_matches,
                           rejected_money_phrases=unsupported_money,
                           group_totals=evidence['group_totals'],
                           dimension_cardinalities=evidence['dimension_cardinalities'],
                           period_years=evidence['period_years'],
                           period_membership=evidence['period_membership'],
                           rejected_numbers=rejected_numbers,
                           decision='rejected' if rejected_numbers or unsupported_money or unsupported_rank or date_range_errors or unsupported_quantity or unsupported_request_labels or comparison_errors else 'accepted',
                           reason='unsupported_comparison' if comparison_errors else 'unsupported_date_range' if date_range_errors else 'unsupported_rank' if unsupported_rank else 'unsupported_money' if unsupported_money else 'unsupported_numbers' if rejected_numbers else 'unsupported_quantity' if unsupported_quantity else 'unsupported_request_label' if unsupported_request_labels else 'numbers_match')
    if not rejected_numbers and not unsupported_money and not unsupported_rank and not date_range_errors and not unsupported_quantity and not unsupported_request_labels and not comparison_errors:
        return f'{ringkasan}\n\n{ranked_scope_note}' if ranked_scope_note else ringkasan
    dimensions = ([info.get('period_unit') or name for name,info in summary_metadata.items()
                   if info.get('kind') in {'dimension','period'}]
                  if sql or summary_metadata else requested_group_dimensions(question))
    labels={'day':'hari','month':'bulan','year':'tahun','week':'minggu','quarter':'kuartal','customer':'pelanggan','mechanic':'mekanik'}
    dimensions=[labels.get(name,name.replace('_',' ')) for name in dimensions]
    detail = ("Rincian per " + ", ".join(dimensions) + f" ada di tabel ({row_count} kelompok). "
              if dimensions else f"{row_count} baris hasilnya ada di tabel di bawah. ")
    if date_range_errors:
        return (detail + 'Rentang tanggalnya menggabungkan beberapa periode, jadi angkanya '
                'belum bisa dipastikan. Tabelnya tetap bisa dibaca.')
    return (detail + 'Ringkasan angkanya belum bisa dipastikan dengan data, jadi tidak '
            'saya tampilkan. Semua nilainya ada di tabel.')


async def _simpan_percakapan_vanna_sdk(core_pool, user, question, branch_code,
                                     conversation_id, kind, mulai, *,
                                     origin, ai_config=None, hasil=None, explanation=None, result_context=None,
                                     clarification=None, resolved_question=None, request_spec=None):
    """Persist sapaan atau penjelasan AI atas bukti percakapan, tanpa replay."""
    response = {
        "source": "conversational", "metode": "vanna_sdk_conversation",
        "is_conversational_text": True,
        "intent": "ambiguous" if kind == "clarification" else "conversation",
        "conversation_kind": kind, "conversation_origin": origin,
        "sql": "", "params": [], "columns": [], "rows": [], "row_count": 0,
        "truncated": False, "is_truncated": False,
        "question": question, "ringkasan": explanation or CONVERSATION_REPLIES[kind],
        "saran": [], "allow_explain": False,
        "duration_ms": int((time.monotonic() - mulai) * 1000),
    }
    if explanation:
        response.update({"source": "vanna", "metode": "vanna_sdk_result_explanation",
                         "intent": "result_explanation", "result_context": result_context,
                         "query_context": result_context["question"],
                         "referenced_query_id": result_context.get("query_id"),
                         "sql": "\n\n".join(e["sql"] for t in result_context["tabs"]
                                             for e in [t]+t.get('additional_evidence',[]))})
    if kind == 'refusal' and clarification:
        response['ringkasan'] = clarification['message']
        response['refusal_reason'] = clarification['refusal_reason']
    if kind == "clarification" and clarification and clarification.get("missing_information"):
        response["ringkasan"] = _dengan_pilihan(clarification["message"], clarification.get("options"))
        response["pending_clarification"] = {
            "version": 1, "original_question": resolved_question or question,
            "question": clarification["message"],
            "missing_information": clarification["missing_information"],
        }
        response['request_context']=request_spec or request_context(question,resolved_question or question)
        response['pending_clarification'].update(slot=clarification.get('slot'),options=clarification.get('options') or [])
    if kind == 'failure_explanation' and clarification:
        response['ringkasan']=clarification['message']
        response['failure_context']=clarification.get('failure_context')
    if request_spec and not response.get('request_context'):
        response['request_context']=request_spec
    conv_id = await ambil_atau_buat_conversation(
        core_pool, user["user_id"], branch_code, question,
        conversation_id=conversation_id)
    response["conversation_id"] = conv_id
    await simpan_pesan(core_pool, conv_id, "user", question)
    audit_id = await tulis_audit(
        core_pool, user_id=user["user_id"], branch_code=branch_code,
        prompt_text=question,
        ai_json_filter={
            "category": "result_explanation" if explanation else "conversational",
            "mode": "vanna_sdk_result_explanation" if explanation else "vanna_sdk_conversation",
            "conversation_kind": kind, "conversation_origin": origin,
            **({'verifier_trace':_jejak_verifier_aman(hasil),'sql_attempts':_percobaan_sql_untuk_audit(hasil)}
               if explanation and isinstance(hasil,dict) else {}),
            **({"refusal_reason": clarification["refusal_reason"]}
               if kind == "refusal" and clarification else {}),
            **({"missing_information": clarification["missing_information"]}
               if clarification and clarification.get("missing_information") else {}),
            **({"referenced_query_id": result_context.get("query_id"),
                "referenced_tab_ids": [t["id"] for t in result_context["tabs"]]}
               if explanation else {}),
            **({"provider": ai_config.get("provider"),
                "model": ai_config.get("model")} if ai_config else {}),
            **({"stage_timing": _waktu_tahap_audit_aman(hasil)} if hasil else {}),
            **({"verifier_trace": _jejak_verifier_aman(hasil),
                "sql_attempts": _percobaan_sql_untuk_audit(hasil)}
               if explanation and hasil else {}),
        }, generated_sql=None, execution_time_ms=response["duration_ms"],
        status="success", error_message=None, atomic_id=True)
    if audit_id:
        response["query_id"] = audit_id
    await simpan_pesan(core_pool, conv_id, "assistant",
                       json.dumps(response, ensure_ascii=False))
    return response


async def _simpan_konteks_gagal_vanna(core_pool, owned_id, question, request_spec, exc, *, user=None, branch_code=None):
    """Keep the user's completed choice, without storing failed SQL as evidence."""
    if not isinstance(request_spec,dict):return
    if not owned_id and user and branch_code:
        owned_id=await ambil_atau_buat_conversation(core_pool,user['user_id'],branch_code,question)
    if not owned_id:return
    evidence=getattr(exc,'failure_evidence',None) or _failure_evidence(exc,question)
    code=evidence.get('code') or evidence.get('failure_code')
    kind=('timeout' if code in {'query_timeout','request_timeout'} else
          'cancelled' if code in {'query_cancelled','request_cancelled'} else
          'provider' if code=='provider_failure' else
          'generation' if code=='generation_failure' else
          'database' if evidence.get('component') in DIALEK else
          'verifier' if isinstance(exc,SqlGuardError) else 'application')
    error={
        'source':'vanna_error','conversation_kind':'technical_failure',
        'failure':evidence,
        'question':question,'query_context':request_spec['resolved_question'],
        'request_context':request_spec,
        'ringkasan':evidence['safe_reason'],
        'error_kind':kind,
    }
    await simpan_pesan(core_pool,owned_id,'user',question)
    await simpan_pesan(core_pool,owned_id,'assistant',json.dumps(error,ensure_ascii=False,default=str))
    exc.conversation_id=owned_id


async def jalankan_mode_vanna_sdk(core_pool,tenant_pool_manager,user,question,branch_code,
                                  conversation_id=None,lapor=None):
    """Persist official SDK transcript plus independent active/result/failure state."""
    if not settings.vanna_native_context_enabled:
        return await _jalankan_mode_vanna_sdk(core_pool,tenant_pool_manager,user,question,
                                              branch_code,conversation_id,lapor)
    from app.services.vanna_conversation_store import CoreConversationStore,bootstrap_messages
    if conversation_id:
        owned=await core_pool.fetchval('SELECT id FROM conversations WHERE id=$1 AND user_id=$2 AND branch_code=$3',
                                       conversation_id,user['user_id'],branch_code)
        if not owned:
            raise PermissionError('Percakapan tidak tersedia untuk pengguna/cabang.')
    else:
        owned=await ambil_atau_buat_conversation(core_pool,user['user_id'],branch_code,question)
    history=await ambil_riwayat_percakapan_terakhir(core_pool,owned,limit=12)
    store=CoreConversationStore(core_pool,owned,user['user_id'],branch_code,bootstrap=bootstrap_messages(history))
    acquired=False
    try:
        await store.acquire_lease(settings.chat_request_timeout_seconds+30)
        acquired=True
        return await _proses_native_chat(core_pool,tenant_pool_manager,user,question,branch_code,owned,lapor,store,history)
    except Exception as error:
        error.conversation_id=owned
        if not getattr(error,'failure_evidence',None):
            evidence=_failure_evidence(error,question)
            evidence['audit_id']=await tulis_audit(core_pool,user_id=user['user_id'],branch_code=branch_code,
                prompt_text=question,ai_json_filter={'mode':'vanna_sdk','category':'context_error','failure_context':evidence},
                generated_sql=None,execution_time_ms=0,status='error',error_message=evidence['safe_reason'],atomic_id=True)
            error.failure_evidence=evidence
        raise
    finally:
        if acquired:
            await store.release_lease()


@source_for_chat
async def _proses_native_chat(core_pool,tenant_pool_manager,user,question,branch_code,owned,lapor,store,history):
    state=await store.load_state()
    from app.services.database_source import source_metadata
    identity=source_metadata()
    if (identity.get('fingerprint') and (state.get('source_identity') or {}).get('fingerprint')
            and state['source_identity']['fingerprint']!=identity['fingerprint']):
        from app.services.vanna_conversation_store import NativeContextConflict
        raise NativeContextConflict('Sumber database berubah. Mulai percakapan baru; riwayat lama tetap tersedia.')
    if (state.get('last_operation') or {}).get('kind')=='processing':
        # The acquired lease proves the older operation is no longer active.
        state['last_failure']={'version':1,'stage':'interrupted','completed':False,
            'question':state['last_operation'].get('question'),
            'safe_reason':'Operasi sebelumnya belum memiliki hasil selesai yang tersimpan. Pemrosesan terputus; bukti yang tersedia belum menentukan penyebabnya. Ini tidak berarti datanya kosong.'}
        await store.patch_state({'last_failure':state['last_failure']})
    if not state:
        # Migrate old app history without inventing past SDK tool calls.
        frame=await core_pool.fetchrow('SELECT content FROM messages WHERE conversation_id=$1 AND role=$2 '
                                      'AND content LIKE $3 ORDER BY id DESC LIMIT 1',owned,'assistant','%"request_context":%')
        if frame:
            try:
                legacy=json.loads(frame['content'])
                await store.patch_state({'active_request':legacy.get('request_context'),
                    'pending_clarification':legacy.get('pending_clarification'),
                    'successful_result':latest_result_context(history)})
            except (ValueError,TypeError):
                logger.warning('Legacy chat context unavailable conversation=%s',owned)
    try:
        local_reply=bool(state.get('last_failure') and re.search(
            r'\b(?:kenapa|mengapa|kok|jelaskan|alasan)\b.*\b(?:error|gagal|kegagalan|timeout)\b',question,re.I))
        if local_reply:
            from app.services.query_failure import failure_explanation_message
            recorded=await _refresh_recorded_sql_failure(core_pool,user,branch_code,state['last_failure'])
            if recorded is not state['last_failure']:
                state['last_failure']=recorded
                await store.patch_state({'last_failure':recorded})
            response=await _simpan_percakapan_vanna_sdk(core_pool,user,question,branch_code,owned,
                'failure_explanation',time.monotonic(),origin='recorded_failure',
                clarification={'message':failure_explanation_message(state['last_failure']),
                               'failure_context':state['last_failure']})
        else:
            await store.patch_state({**({'source_identity':identity} if identity.get('fingerprint') else {}),
                'last_operation':{'kind':'processing','question':question}})
            response=await _jalankan_mode_vanna_sdk(core_pool,tenant_pool_manager,user,question,
                                                   branch_code,owned,lapor,native_store=store,
                                                   riwayat_awal=history)
        if local_reply or pure_social_kind(question):
            from vanna.core.storage import Conversation,Message
            from vanna.core.user import User
            principal=User(id=store.sdk_user_id,username=user.get('username') or '',group_memberships=['user'])
            transcript=await store.get_conversation(store.sdk_id,principal) or Conversation(id=store.sdk_id,user=principal)
            transcript.add_message(Message(role='user',content=question))
            transcript.add_message(Message(role='assistant',content=response['ringkasan']))
            await store.update_conversation(transcript)
        patch={'last_operation':{'question':question,'kind':response.get('conversation_kind') or 'data',
                                 'query_id':response.get('query_id'),'is_partial':bool(response.get('is_partial'))},
               }
        if response.get('conversation_kind') not in {'greeting','thanks','help','result_explanation','failure_explanation'}:
            patch['pending_clarification']=response.get('pending_clarification')
        if response.get('conversation_kind') in {'greeting','thanks','help','result_explanation'} or (
                response.get('conversation_kind')=='failure_explanation' and not local_reply):
            patch['active_request']=state.get('active_request')
        if response.get('conversation_kind')=='result_explanation' or (
                response.get('conversation_kind')=='failure_explanation' and not local_reply):
            patch['pending_clarification']=state.get('pending_clarification')
        if response.get('request_context') and response.get('conversation_kind') not in {'greeting','thanks','help','result_explanation','failure_explanation'}:
            patch['active_request']=response['request_context']
        evidence=previous_result_context(response)
        if evidence and response.get('conversation_kind')!='technical_failure':
            patch['successful_result']=evidence
        if response.get('conversation_kind')=='result_explanation' and response.get('result_context'):
            patch['successful_result']=response['result_context']
        if not response.get('conversation_kind') and response.get('source')=='vanna':
            from app.services.query_failure import public_failure
            partial_identity=public_failure(response.get('failure')) or {'version':1,'stage':'partial',
                'safe_reason':'Hasil permintaan sebelumnya hanya parsial. Sebagian laporan belum tersedia; data yang tampil berasal dari bagian yang berhasil, sehingga perbandingan belum lengkap.'}
            patch['last_failure']=({'version':1,'stage':'partial','completed':False,
                **partial_identity,
                'question':question,'audit_id':response.get('query_id'),
                }
                if response.get('is_partial') else None)
        await store.patch_state(patch)
        response['native_context_enabled']=True
        return response
    except Exception as exc:
        exc.conversation_id=owned
        from app.services.vanna_conversation_store import NativeContextConflict
        try:
            await store.patch_state({'last_failure':getattr(exc,'failure_evidence',None) or _failure_evidence(exc,question),
                                     'last_operation':{'question':question,'kind':'technical_failure'}})
        except NativeContextConflict:
            # Lease sudah habis: galat asli tetap dilaporkan, konteks milik permintaan lain tidak ditimpa.
            logger.warning('Native context failure state not saved, lease expired conversation=%s',owned)
        raise


async def _riwayat_milik(core_pool, user, branch_code, conversation_id, native_store, riwayat_awal):
    """Kepemilikan percakapan dan 12 pesan terakhir untuk jalur SDK.

    Review 3.17: jalur native sudah memeriksa kepemilikan (lease mengikat user dan cabang) lalu memuat 12 pesan
    terakhir, dan belum ada pesan baru yang ditulis sejak itu. Riwayat itu dipakai ulang (salinan, karena jalur
    SDK menyisipkan entri). Tanpa lease yang dipegang untuk percakapan yang sama, keduanya dibaca dari database.
    """
    if (riwayat_awal is not None and native_store is not None and getattr(native_store, "lease_held", False)
            and getattr(native_store, "app_id", None) == conversation_id):
        return conversation_id, deepcopy(riwayat_awal)
    owned_id = await core_pool.fetchval(
        "SELECT id FROM conversations WHERE id = $1 AND user_id = $2 AND branch_code = $3",
        conversation_id, user["user_id"], branch_code)
    if not owned_id:
        return owned_id, []
    return owned_id, await ambil_riwayat_percakapan_terakhir(core_pool, owned_id, limit=12)


async def _hidrasi_riwayat(core_pool, user, branch_code, conversation_id, native_store, riwayat_awal):
    """Tahap 1 (review 4.1): riwayat milik user plus frame semantik aktif.

    Mengembalikan (owned_id, history). Percakapan hanya dibaca bila kepemilikannya sudah diperiksa
    `_riwayat_milik`; konteks native (bila aktif) menggantikan riwayat mentah dengan permintaan aktif.
    """
    history = []
    owned_id = None
    if conversation_id:
        owned_id, history = await _riwayat_milik(core_pool, user, branch_code, conversation_id,
                                                 native_store, riwayat_awal)
        if owned_id:
            # The active semantic frame is independent of the raw-message
            # prompt window. Only an already authorized conversation is read.
            frame = await core_pool.fetchrow(
                'SELECT role, content FROM messages WHERE conversation_id=$1 AND role=$2 AND content LIKE $3 ORDER BY id DESC LIMIT 1',
                owned_id,'assistant','%"request_context":%')
            if frame:
                try:
                    stored=json.loads(frame['content'])
                    spec=stored.get('request_context')
                    if isinstance(spec,dict) and spec.get('resolved_question') and not any(e.get('request_context')==spec for e in history):
                        history.insert(0,{'role':'assistant','query_context':spec['resolved_question'],'request_context':spec,
                                          'conversation_kind':stored.get('conversation_kind')})
                    frame_evidence=previous_result_context(stored)
                    if frame_evidence and not any((e.get('result_context') or {}).get('query_id')==frame_evidence.get('query_id') for e in history):
                        history.insert(0,{'role':'assistant','result_context':frame_evidence})
                    if stored.get('pending_clarification') and not any(e.get('pending_clarification') for e in history):
                        history.insert(0,{'role':'assistant','pending_clarification':stored['pending_clarification'],'conversation_kind':'clarification'})
                    ref=(spec or {}).get('reference') or {}
                    reference_id=ref.get('query_id')
                    if reference_id and not any((e.get('result_context') or {}).get('query_id')==reference_id for e in history):
                        evidence_row=await core_pool.fetchrow(
                            'SELECT content FROM messages WHERE conversation_id=$1 AND role=$2 AND content ~ $3 ORDER BY id DESC LIMIT 1',
                            owned_id,'assistant',rf'"query_id"\s*:\s*{int(reference_id)}\s*[,}}]')
                        if evidence_row:
                            evidence=previous_result_context(json.loads(evidence_row['content']))
                            if evidence and evidence.get('query_id')==reference_id:
                                history.insert(0,{'role':'assistant','result_context':evidence})
                except (ValueError,TypeError,KeyError):
                    logger.debug('Legacy semantic frame could not be hydrated')
    if native_store is not None:
        persisted=await native_store.load_state()
        active=persisted.get('active_request')
        from app.services.public_result_scope import restore_active_calendar
        restored=restore_active_calendar(active,persisted.get('successful_result'),
            pending=bool(persisted.get('pending_clarification')))
        if restored is not active:
            await native_store.patch_state({'active_request':restored})
            active=restored
        if active:
            history=[{'role':'assistant','request_context':active,
                            'query_context':active.get('resolved_question',''),
                            'pending_clarification':persisted.get('pending_clarification')}]
    return owned_id, history


async def _jawab_dimensi_mekanik_kosong(core_pool, user, branch_code, conversation_id, question, sql,
                                        verifier_trace, mulai, lapor) -> dict:
    """Tahap preflight (review 4.1): data mekanik kosong dijawab tanpa Agent, disimpan, dan diaudit."""
    dimension_warning = _pesan_dimensi_data_tidak_tersedia(["mekanik"])
    duration_ms = int((time.monotonic() - mulai) * 1000)
    response = {
        "source": "vanna", "confidence": "C", "sql": sql,
        "params": [], "columns": [], "rows": [], "row_count": 0,
        "truncated": False, "is_truncated": False,
        "duration_ms": duration_ms,
        "question": question, "ringkasan": dimension_warning,
        "saran": [], "metode": "vanna_sdk_preflight",
        "allow_explain": False, "is_comparison": False,
        "comparison_meta": None, "is_partial": True,
        "partial_reason": dimension_warning,
        "result_quality": "dimension_data_unavailable",
        "verifier": {"aktif": True, "jumlah_dicek": 1,
                     "lolos": 1, "ditolak": 0},
    }
    conv_id = await ambil_atau_buat_conversation(
        core_pool, user["user_id"], branch_code, question,
        conversation_id=conversation_id)
    response["conversation_id"] = conv_id
    await simpan_pesan(core_pool, conv_id, "user", question)
    audit_id = await tulis_audit(
        core_pool, user_id=user["user_id"], branch_code=branch_code,
        prompt_text=question,
        ai_json_filter={
            "category": "data_query", "mode": "vanna_sdk_preflight",
            "result_quality": "dimension_data_unavailable",
            "dimensions": ["mekanik"],
            "verifier_trace": verifier_trace,
        },
        generated_sql=sql, execution_time_ms=duration_ms,
        status="error", error_message=dimension_warning,
        atomic_id=True)
    if audit_id:
        response["query_id"] = audit_id
    await simpan_pesan(core_pool, conv_id, "assistant",
                       json.dumps(response, ensure_ascii=False, default=str))
    if lapor:
        await lapor({"jenis": "selesai", "jawaban": response})
    return response


def _log_tab_fanout(domain_id, hasil_tab) -> None:
    """Tahap 4a (review 4.1): telemetri satu tab fanout (waktu tahap, token, penolakan verifier)."""
    durasi_tahap = hasil_tab.get("durasi_tahap") or {}
    logger.info(
        "Vanna fanout tab=%s total_s=%s provider_s=%s "
        "provider_calls=%s provider_bypassed_calls=%s "
        "final_synthesis_bypassed=%s verifier_s=%s verifier_calls=%s "
        "offline_s=%s acquire_s=%s explain_s=%s "
        "sql_s=%s sql_calls=%s verifier_rejections=%s "
        "verifier_rejection_gates=%s verifier_rejection_causes=%s "
        "provider_call_s=%s token_usage=%s kb_chars=%s max_iterations=%s "
        "iterations_reached=%s",
        domain_id, _detik_log(durasi_tahap.get("total_ms")),
        _detik_log(durasi_tahap.get("llm_ms")),
        durasi_tahap.get("llm_calls"),
        durasi_tahap.get("llm_bypassed_calls"),
        durasi_tahap.get("final_synthesis_bypassed"),
        _detik_log(durasi_tahap.get("verifier_ms")),
        durasi_tahap.get("verifier_calls"),
        _detik_log(durasi_tahap.get("verifier_offline_ms")),
        _detik_log(durasi_tahap.get("verifier_acquire_ms")),
        _detik_log(durasi_tahap.get("verifier_explain_ms")),
        _detik_log(durasi_tahap.get("sql_ms")),
        durasi_tahap.get("sql_calls"),
        hasil_tab.get("jumlah_ditolak_verifier"),
        hasil_tab.get("gate_penolakan"),
        _ringkas_alasan_penolakan_verifier(
            hasil_tab.get("sql_ditolak") or []),
        _daftar_detik_log(durasi_tahap.get("llm_per_call_ms")),
        {
            "prompt": durasi_tahap.get("llm_prompt_tokens"),
            "completion": durasi_tahap.get("llm_completion_tokens"),
            "total": durasi_tahap.get("llm_total_tokens"),
            "per_call": durasi_tahap.get("llm_per_call_usage"),
        },
        hasil_tab.get("kb_panjang_prompt"),
        hasil_tab.get("max_tool_iterations"),
        hasil_tab.get("batas_iterasi_tercapai"),
    )


def _rakit_tab_fanout(domain, hasil_tab, status_tab, question, request_spec, prior_evidence) -> dict:
    """Tahap 4a (review 4.1): hasil Agent satu tab menjadi tab jawaban.

    Validitas (status, SQL lolos verifier dan dieksekusi, cakupan metrik), baris, dimensi data kosong,
    cakupan periode, pesan galat, dan ringkasan. `domain['title']` diberi periode seperti sebelumnya.
    """
    from app.services.answer_completion import incomplete_current_data, INCOMPLETE_ANSWER_NOTICE
    sql_tab = hasil_tab.get("sql_final") or ""
    expected_cols = {
        canonical_month_column(kolom)
        for kolom in domain.get("_expected_columns") or []
    }
    returned_cols = {
        canonical_month_column(kolom)
        for kolom in hasil_tab.get("sql_final_kolom") or []
    }
    cakupan_metrik_lengkap = bool(expected_cols) and expected_cols.issubset(
        returned_cols)
    incomplete_answer=incomplete_current_data(hasil_tab)
    valid = ((status_tab in {"OK", "PARTIAL"} or incomplete_answer) and sql_tab
             and int(hasil_tab.get("jumlah_lolos_verifier") or 0) > 0
             and int(hasil_tab.get("jumlah_sql_dieksekusi") or 0) > 0
             and (not settings.vanna_answer_checks_enabled
                  or not expected_cols or cakupan_metrik_lengkap))
    cols = list(hasil_tab.get("sql_final_kolom") or []) if valid else []
    recs = (hasil_tab.get("sql_final_baris") or []) if valid else []
    tab_rows = [[_konversi_nilai(rec.get(col)) for col in cols]
                for rec in recs]
    unavailable_dimensions = (
        unavailable_result_dimensions(
            sql_tab, domain.get("_shape_question")
            or domain.get("focus") or question, cols, recs)
        if valid and settings.vanna_answer_checks_enabled else []
    )
    dimension_warning = (
        _pesan_dimensi_data_tidak_tersedia(unavailable_dimensions)
        if unavailable_dimensions else None
    )
    if dimension_warning:
        tab_rows = []
    from app.services.period_scope import normalize_context_periods,period_title,scope_range_instruction
    tab_request=normalize_context_periods(hasil_tab.get('request_context') or project_request_context(
        request_spec,domain['id'],domain.get('_shape_question') or domain.get('focus') or question))
    selected_scope=next(iter((tab_request.get('domains') or {}).values()),{})
    domain['title']=period_title(domain['title'],selected_scope)
    final_query_context=domain.get('_shape_question') or domain.get('focus') or question
    exact_scope=scope_range_instruction(selected_scope)
    if exact_scope:final_query_context+='; '+exact_scope
    summary_diagnostics = {}
    tab = {
        **domain, "label": domain["title"], "sql": sql_tab,
        "query_context": final_query_context,
        "request_context": tab_request,
        "columns": cols, "rows": tab_rows,
        "column_metadata": result_column_metadata(sql_tab, cols,
            request_spec=tab_request) if valid else {},
        "row_count": (int(hasil_tab.get("sql_final_n_baris") or 0)
                      if valid and not dimension_warning else 0),
        "truncated": bool(valid and not dimension_warning and
                          int(hasil_tab.get("sql_final_n_baris") or 0) >= MAX_LIMIT),
        **({'answer_completion':hasil_tab['answer_completion'],'is_partial':True} if incomplete_answer else {}),
        'failure':hasil_tab.get('failure') if not valid or incomplete_answer or status_tab=='PARTIAL' else None,
        **({'is_partial':True} if status_tab=='PARTIAL' and hasil_tab.get('failure') else {}),
        "error": dimension_warning or (None if valid else (hasil_tab.get('failure',{}).get('safe_reason') if isinstance(hasil_tab.get('failure'),dict) else None) or (
            ("waktu query habis" if status_tab.startswith("TIMEOUT")
             else "Layanan AI sementara tidak tersedia. Coba lagi beberapa saat."
             if hasil_tab.get("provider_unavailable")
             else "Akses layanan AI ditolak. Minta admin memeriksa izin akun API."
             if hasil_tab.get("provider_access_denied")
             else "query tidak lolos verifikasi atau gagal dijalankan")
            )),
        "ringkasan": INCOMPLETE_ANSWER_NOTICE if incomplete_answer else _ringkasan_vanna_sdk_aman(
            domain["prompt"],
            _bersihkan_emoji_teks(hasil_tab.get("jawaban_teks") or ""),
            tab_rows, int(hasil_tab.get("sql_final_n_baris") or 0),
            status_tab == "PARTIAL" and not cakupan_metrik_lengkap,
            columns=cols,column_metadata=result_column_metadata(sql_tab,cols),
            request_spec=tab_request,
            sql=sql_tab,
            supporting_answers=hasil_tab.get('supporting_answers'),
            previous_result=prior_evidence,
            diagnostics=summary_diagnostics)
            if valid and not dimension_warning else "",
        "_cakupan_metrik_lengkap": cakupan_metrik_lengkap,
        "_dimensi_data_tidak_tersedia": unavailable_dimensions,
        "_hasil_agent": hasil_tab,
        "_summary_validation": summary_diagnostics,
        "_query_valid": bool(valid and not dimension_warning),
    }
    return tab


def _gabung_tab_fanout(fanout_tabs, rencana_fanout, question, intent_question, request_spec,
                       jenis_fanout, mulai) -> dict | None:
    """Tahap 4b (review 4.1): gabungan tab fanout menjadi satu respons.

    None = semua tab ditolak cakupan role (fungsi utama menjawab penolakan). Tanpa tab berdata, galat yang
    sama dengan sebelumnya dinaikkan (akses provider, provider tidak tersedia, argumen tool, skema, verifier).
    """
    from app.services.answer_completion import incomplete_current_data, INCOMPLETE_ANSWER_NOTICE
    scope_only_tabs = [t for t in fanout_tabs
                       if _penolakan_hanya_scope_role(t["_hasil_agent"])]
    scope_omitted_tabs = [t for t in fanout_tabs
                          if _punya_penolakan_scope_role(t["_hasil_agent"])]
    # An executed monthly query with no matching rows is a valid empty
    # report, not a security failure. Keep its tab and actual scope.
    tabs_with_data = [t for t in fanout_tabs if t["_query_valid"]]
    tab_failures = [
        _kegagalan_tab_fanout_untuk_audit(t)
        for t in fanout_tabs if t not in tabs_with_data or incomplete_current_data(t) or t.get('is_partial')
    ]
    tab_gagal = [{"id": t["id"], "title": t["title"],
                  "error": t["error"] or "tidak ada baris"}
                 for t in fanout_tabs
                 if t not in tabs_with_data and t not in scope_only_tabs]
    if not tabs_with_data:
        if len(scope_only_tabs) == len(fanout_tabs) and fanout_tabs:
            # Semua tab ditolak cakupan role: fungsi utama menjawab penolakan.
            return None
        if any(t["_hasil_agent"].get("provider_access_denied")
               for t in fanout_tabs):
            raise AIConfigError(
                "Akses provider AI ditolak. Minta admin memeriksa izin akun API.")
        if any(t["_hasil_agent"].get("provider_unavailable")
               for t in fanout_tabs):
            raise AIProviderUnavailableError(
                "Layanan AI sedang mengalami gangguan sementara. "
                "Silakan coba lagi beberapa saat.")
        if all((t.get('failure') or {}).get('cause')=='invalid_tool_arguments' for t in fanout_tabs):
            from app.services.query_failure import failure as make_failure
            identity=make_failure('generation_failure','tool_arguments','tool_protocol',sql_executed=False,
                cause='invalid_tool_arguments',parts=[{'id':t['id'],'title':t['title'],'failure':t['failure']} for t in fanout_tabs])
            error=VannaOutputError(identity['safe_reason']);error.failure_info=identity
            raise error
        identitas_skema = _identitas_tabel_di_luar_skema(
            [t["_hasil_agent"] for t in fanout_tabs])
        if identitas_skema:
            error = SqlGuardError(identitas_skema["safe_reason"])
            error.failure_info = identitas_skema
            raise error
        raise SqlGuardError("Semua laporan fanout ditolak verifier atau tidak menghasilkan data.")
    tab_default = tabs_with_data[0]
    parsial = (len(tabs_with_data) != len(rencana_fanout)
        or any(incomplete_current_data(t) for t in tabs_with_data)
        or bool(scope_omitted_tabs)
        or any(t["_hasil_agent"].get("status") == "PARTIAL"
            and (not t.get("_cakupan_metrik_lengkap") or t.get('failure'))
            for t in tabs_with_data))
    failure_tabs = [t for t in fanout_tabs
                    if (not t["_query_valid"] or incomplete_current_data(t)
                        or t.get("is_partial"))
                    and t not in scope_only_tabs]
    from app.services.query_failure import failure as make_failure
    partial_failure=(make_failure('partial_result','fanout','vanna',sql_executed=True,
        **({'cause':'narrative_incomplete'} if not tab_gagal and any(incomplete_current_data(t) for t in tabs_with_data) else {}),
        parts=[{'id':t['id'],'title':t['title'],'failure':t.get('failure') or make_failure('generation_failure','agent','vanna')}
               for t in failure_tabs]) if parsial and failure_tabs else None)
    fanout_ms = int((time.monotonic() - mulai) * 1000)
    ringkasan = _bersihkan_emoji_teks(
        susun_ringkasan_eksekutif_multi([t for t in tabs_with_data if not incomplete_current_data(t)], question)
        if any(not incomplete_current_data(t) for t in tabs_with_data) else INCOMPLETE_ANSWER_NOTICE)
    for pending_tab in tabs_with_data:
        if incomplete_current_data(pending_tab):ringkasan+=' '+pending_tab['title']+': '+INCOMPLETE_ANSWER_NOTICE
    for empty_tab in tabs_with_data:
        if not empty_tab["rows"]:
            ringkasan += f" {empty_tab['title']}: tidak ada data untuk cakupan ini."
    if scope_omitted_tabs:
        ringkasan += " Bagian yang memerlukan data di luar hak akses role tidak disertakan."
    if tab_gagal:
        detail_gagal = "; ".join(f"{t['title']}: {t['error']}" for t in tab_gagal)
        ringkasan += f" Catatan: {len(tab_gagal)} bagian tidak tampil ({detail_gagal})."
    verifier = {
        "aktif": True,
        "jumlah_dicek": sum(int(t["_hasil_agent"].get("jumlah_sql_dicek_verifier") or 0)
                            for t in fanout_tabs),
        "lolos": sum(int(t["_hasil_agent"].get("jumlah_lolos_verifier") or 0)
                     for t in fanout_tabs),
        "ditolak": sum(int(t["_hasil_agent"].get("jumlah_ditolak_verifier") or 0)
                       for t in fanout_tabs),
    }
    response = {
        'failure':partial_failure,
        "source": "vanna", "confidence": "C" if parsial or not settings.vanna_answer_checks_enabled else "B",
        "sql": tab_default["sql"], "params": [],
        "columns": tab_default["columns"], "rows": tab_default["rows"],
        "row_count": tab_default["row_count"],
        "truncated": tab_default["truncated"],
        "is_truncated": tab_default["truncated"],
        "duration_ms": fanout_ms,
        "question": question, "query_context": intent_question,"request_context":request_spec,
        "ringkasan": ringkasan, "saran": [],
        "metode": ("vanna_sdk_fanout_3s" if jenis_fanout == "3s"
                   else "vanna_sdk_fanout_multi_domain"),
        "allow_explain": False,
        "is_comparison": bool(jenis_fanout == "multi_domain"
                              and cek_apakah_perlu_komparasi(question)),
        "comparison_meta": None,
        "is_multi_tab": True, "tabs": [
            {k: v for k, v in t.items()
             if not k.startswith("_") and k != "prompt"}
            for t in tabs_with_data
        ], "tab_gagal": tab_gagal, "verifier": verifier,
    }
    if parsial:
        response["is_partial"] = True
        response["partial_reason"] = (
            partial_failure['safe_reason'] if partial_failure else
            "Bagian yang memerlukan data di luar hak akses role tidak disertakan."
            if scope_omitted_tabs else None)
    return {"response": response, "tabs_with_data": tabs_with_data,
            "scope_omitted_tabs": scope_omitted_tabs, "tab_failures": tab_failures,
            "partial_failure": partial_failure, "parsial": parsial, "fanout_ms": fanout_ms}


async def _simpan_jawaban_fanout(core_pool, user, question, branch_code, conversation_id, ai_config,
                                 jenis_fanout, request_spec, fanout_tabs, verifier_trace, gabungan, sql,
                                 durasi_ms) -> dict:
    """Tahap 4b (review 4.1): simpan percakapan, audit fanout, dan konteks pendukung jawaban fanout."""
    response = gabungan["response"]
    tabs_with_data = gabungan["tabs_with_data"]
    scope_omitted_tabs = gabungan["scope_omitted_tabs"]
    tab_failures = gabungan["tab_failures"]
    partial_failure = gabungan["partial_failure"]
    parsial = gabungan["parsial"]
    conv_id = await ambil_atau_buat_conversation(
        core_pool, user["user_id"], branch_code, question,
        conversation_id=conversation_id)
    response["conversation_id"] = conv_id
    await simpan_pesan(core_pool, conv_id, "user", question)
    audit_id = await tulis_audit(
        core_pool, user_id=user["user_id"], branch_code=branch_code,
        prompt_text=question,
        ai_json_filter={"provider": ai_config.get("provider"),
                        "model": ai_config.get("model"),
                        "category": "data_query",
                        "mode": ("vanna_sdk_fanout_3s" if jenis_fanout == "3s"
                                 else "vanna_sdk_fanout_multi_domain"),
                        "tabs_sql": {t["id"]: t["sql"] for t in tabs_with_data},
                        "request_context": request_spec,
                        "tab_request_context": {t["id"]: t["request_context"] for t in fanout_tabs},
                        'tab_result_selection':{t['id']:{'selected_result_id':t['_hasil_agent'].get('selected_result_id'),
                            'results':t['_hasil_agent'].get('result_catalog',[])} for t in fanout_tabs},
                        "answer_checks_enabled": settings.vanna_answer_checks_enabled,
                        "tab_summary_validation": {t['id']: t['_summary_validation'] for t in fanout_tabs},
                        "tab_retry": {t["id"]: t["_hasil_agent"].get("_retry")
                                      for t in fanout_tabs
                                      if t["_hasil_agent"].get("_retry")},
                        "tab_answer_completion": {t['id']:t['answer_completion'] for t in fanout_tabs if t.get('answer_completion')},
                        "tab_kb_source": {t["id"]: t["_hasil_agent"].get("kb_source") for t in fanout_tabs},
                        "tab_kb_ids": {t["id"]: t["_hasil_agent"].get("kb_ids") or [] for t in fanout_tabs},
                        "verifier_trace": verifier_trace,
                        "tab_sql_attempts": {
                            t["id"]: _percobaan_sql_untuk_audit(t["_hasil_agent"])
                            for t in fanout_tabs},
                        "tab_stage_timing": {
                            t["id"]: _waktu_tahap_audit_aman(t["_hasil_agent"])
                            for t in fanout_tabs
                        },
                        "tab_failures": tab_failures,
                        "role_scope_omitted_tabs": [t["id"] for t in scope_omitted_tabs],
                        'failure':partial_failure},
        generated_sql=sql, execution_time_ms=durasi_ms,
        status="error" if parsial else "success",
        error_message=("Hasil parsial: sebagian tab tidak memiliki hasil tervalidasi."
                       if parsial else None), atomic_id=True)
    if audit_id:
        response["query_id"] = audit_id
    from app.services.supporting_evidence import attach_supporting_context
    attach_supporting_context(response,{t['id']:t['_hasil_agent'].get('supporting_results',[])
        for t in tabs_with_data})
    await simpan_pesan(core_pool, conv_id, "assistant",
                       json.dumps(response, ensure_ascii=False, default=str))
    return response


def _periksa_status_agent(hasil, status, incomplete_answer) -> bool:
    """Tahap 5 (review 4.1): status hasil Agent jalur tunggal.

    Menaikkan galat yang sama dengan urutan sama (akses provider, provider tidak tersedia, timeout, verifier
    menolak, status lain). True = semua penolakan hanya karena cakupan role; fungsi utama menjawab penolakan.
    """
    if hasil.get("provider_access_denied") and not incomplete_answer:
        raise AIConfigError(
            "Akses provider AI ditolak. Minta admin memeriksa izin akun API.")
    if hasil.get("provider_unavailable") and not incomplete_answer:
        raise AIProviderUnavailableError(
            "Layanan AI sedang mengalami gangguan sementara. Silakan coba lagi beberapa saat.")
    if status.startswith("TIMEOUT"):
        raise TimeoutError("Agent Vanna melewati batas waktu.")
    if _penolakan_hanya_scope_role(hasil):
        # Fungsi utama menjawab penolakan cakupan role.
        return True
    if status == "DITOLAK":
        rejected = hasil.get("sql_ditolak") or []
        tool_errors=(hasil.get('durasi_tahap') or {}).get('tool_rejections') or []
        if not rejected and tool_errors:
            last_tool=tool_errors[-1]
            cause='argumen tool' if last_tool.get('kind')=='arguments' else 'jawaban tool'
            raise VannaOutputError('Agent Vanna gagal menyelesaikan '+cause+': '
                +str(last_tool.get('reason') or 'keluaran belum valid'))
        last_rejection = rejected[-1] if rejected else {}
        gate = str(last_rejection.get("gate") or "intent")
        reason = str(last_rejection.get("reason") or
                     "tidak ada SQL final yang lolos verifier")
        error=SqlGuardError(f"verifier menolak (gate {gate}): {reason}")
        error.verification_failure={key:last_rejection.get(key) for key in ('gate','reason','explain','failure')}
        raise error
    if status not in {"OK", "PARTIAL"} and not incomplete_answer:
        if (hasil.get('failure') or {}).get('code')=='generation_failure':
            raise VannaOutputError(hasil['failure']['safe_reason'])
        raise RuntimeError(f"Agent Vanna tidak menghasilkan jawaban: {status}")
    return False


async def _rakit_jawaban_tunggal(core_pool, user, branch_code, question, intent_question, request_spec,
                                 hasil, sql, parsial, incomplete_answer, role_scope_omitted,
                                 prior_evidence) -> dict:
    """Tahap 5 (review 4.1): hasil Agent jalur tunggal menjadi respons jawaban data.

    Kolom dan baris, dimensi data kosong, ringkasan aman, asumsi peringkat, status parsial, cakupan
    perbandingan, blok hasil, temuan anomali proaktif, dan kegagalan parsial. Galat cakupan perbandingan
    dinaikkan sebelum apa pun disimpan, sama seperti sebelumnya.
    """
    from app.services.answer_completion import INCOMPLETE_ANSWER_NOTICE
    columns = list(hasil.get("sql_final_kolom") or [])
    records = hasil.get("sql_final_baris") or []
    rows = [[_konversi_nilai(record.get(col)) for col in columns]
            for record in records]
    row_count = int(hasil.get("sql_final_n_baris") or 0)
    unavailable_dimensions = (unavailable_result_dimensions(
        sql, intent_question, columns, records)
        if settings.vanna_answer_checks_enabled else [])
    dimension_warning = (
        _pesan_dimensi_data_tidak_tersedia(unavailable_dimensions)
        if unavailable_dimensions else None
    )
    excluded_placeholder_rows = row_count if dimension_warning else 0
    if dimension_warning:
        # SQL sah, tetapi placeholder-only GROUP BY bukan jawaban untuk
        # rincian yang diminta. Jangan mengekspos baris NULL/KOSONG.
        rows = []
        row_count = 0
        parsial = True
    truncated = row_count >= MAX_LIMIT
    summary_diagnostics = {}
    ringkasan = dimension_warning or (INCOMPLETE_ANSWER_NOTICE if incomplete_answer else _ringkasan_vanna_sdk_aman(
        intent_question, _bersihkan_emoji_teks(hasil.get("jawaban_teks") or ""),
        rows, row_count, parsial, columns=columns,column_metadata=result_column_metadata(sql,columns),request_spec=request_spec,
        sql=sql,
        supporting_answers=hasil.get('supporting_answers'),
        previous_result=prior_evidence,
        diagnostics=summary_diagnostics))
    if role_scope_omitted:
        ringkasan += " Bagian yang memerlukan data di luar hak akses role tidak disertakan."
    # Peringkat tanpa dasar dari pengguna: dasarnya dipilih sistem, jadi
    # jawaban menyebutkannya sekali dan admin diberi tahu istilahnya belum
    # didefinisikan. Best-effort: kegagalan mencatat tidak menyentuh jawaban.
    try:
        from app.services.vanna_context import asumsi_peringkat, catatan_asumsi
        asumsi = asumsi_peringkat(intent_question, request_spec)
        if asumsi:
            catatan = catatan_asumsi(intent_question, request_spec, ringkasan)
            if catatan:
                # Baris asumsi memimpin; peringatan teknis tetap ada di bawahnya
                # supaya pengguna melihat angkanya dulu, bukan pesan kegagalan.
                sisa = "" if ringkasan.strip().startswith(catatan) else ringkasan.strip()
                ringkasan = f"{catatan}\n\n{sisa}" if sisa else catatan
            from app.services.admin_error_incidents import record_missing_definition
            await record_missing_definition(
                core_pool, istilah=asumsi["istilah"], dasar=asumsi["dasar"],
                dasar_sumber=asumsi.get("dasar_sumber"),
                branch_code=branch_code, role=user.get("role"))
    except Exception as error:
        logger.warning("Catatan asumsi peringkat gagal (%s)", type(error).__name__)
    durasi_ms = int(float(hasil.get("durasi_s") or 0) * 1000)
    response = {
        "source": "vanna",
        "confidence": "C" if parsial or not settings.vanna_answer_checks_enabled else "B",
        "sql": sql,
        "params": [],
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "truncated": truncated,
        "is_truncated": truncated,
        "duration_ms": durasi_ms,
        "question": question,
        "query_context": intent_question,
        "request_context": request_spec,
        "column_metadata": result_column_metadata(sql, columns),
        "ringkasan": ringkasan,
        "saran": [],
        "metode": "vanna_sdk",
        "allow_explain": False,
        "is_comparison": bool(requested_comparison_years(intent_question)),
        "comparison_meta": None,
        "verifier": {
            "aktif": hasil.get("verifier_aktif", True),
            "jumlah_dicek": hasil.get("jumlah_sql_dicek_verifier", 0),
            "lolos": hasil.get("jumlah_lolos_verifier", 0),
            "ditolak": hasil.get("jumlah_ditolak_verifier", 0),
        },
    }
    if parsial:
        response["is_partial"] = True
        response["partial_reason"] = (
            dimension_warning or (INCOMPLETE_ANSWER_NOTICE if incomplete_answer else None) or
            ((hasil.get('failure') or {}).get('safe_reason') if not role_scope_omitted else None) or
            ("Bagian yang memerlukan data di luar hak akses role tidak disertakan."
             if role_scope_omitted else
             "Sebagian SQL ditolak verifier; hasil yang tampil hanya query tervalidasi.")
        )
    # Beberapa hasil terverifikasi yang dipilih berurutan menjadi blok jawaban: tiap hasil
    # dengan tabel/grafik sendiri, ditambah perbandingan yang dihitung aplikasi. Kolom, baris dan
    # SQL tingkat atas tetap milik hasil pertama agar klien lama membaca jawaban seperti biasa.
    if settings.vanna_answer_checks_enabled:
        from app.services.result_shape_guard import comparison_coverage_error
        kurang = comparison_coverage_error(
            intent_question, [b.get('sql') or '' for b in hasil.get('blok_hasil') or []] or [sql])
        if kurang:
            raise VannaOutputError(kurang[:1].upper() + kurang[1:] + '.')
    blok_masuk = hasil.get('blok_hasil') or []
    temuan_anomali = [t for t in (hasil.get('temuan_anomali') or []) if t.get('temuan')]
    dugaan_ai = hasil.get('dugaan') or []
    if (not blok_masuk and (temuan_anomali or dugaan_ai) and hasil.get('selected_result_id')
            and not dimension_warning and not incomplete_answer and not truncated):
        # Analisis anomali pada satu hasil: hasilnya ditampilkan bersama temuan dan dugaannya.
        blok_masuk = [{'result_id': hasil['selected_result_id'], 'title': 'Hasil yang dianalisis', 'sql': sql,
                       'kolom': columns, 'baris': records, 'n_baris': row_count,
                       'request_context': request_spec or {}}]
        if temuan_anomali:
            # Penelusuran sebab yang lolos verifikasi ikut tampil (maksimal 3), tanpa menunggu model memilihnya.
            for bukti in (hasil.get('supporting_results') or [])[:3]:
                kolom_b = [str(c) for c in (bukti.get('columns') or [])]
                if not kolom_b or not bukti.get('result_id') or int(bukti.get('row_count') or 0) >= MAX_LIMIT:
                    continue
                blok_masuk.append({
                    'result_id': bukti['result_id'], 'title': None, 'penelusuran': True, 'sql': bukti.get('sql'),
                    'kolom': kolom_b, 'baris': [dict(zip(kolom_b, r)) for r in (bukti.get('rows') or [])],
                    'n_baris': bukti.get('row_count'), 'request_context': bukti.get('request_context') or {}})
    if not blok_masuk and not dimension_warning and not incomplete_answer and not truncated:
        # Satu hasil berisi kolom tahun untuk tepat tahun-tahun yang dibandingkan: dipecah per tahun
        # agar tampilannya sama dengan jawaban yang memilih beberapa hasil. Tanpa query baru.
        from app.services.answer_blocks import partisi_per_tahun
        blok_masuk = partisi_per_tahun(columns, records, requested_comparison_years(intent_question),
                                       sql, intent_question, request_spec) or []
    if blok_masuk and not dimension_warning and not incomplete_answer:
        from app.services.answer_blocks import susun_blok
        rakitan = susun_blok(
            blok_masuk, _konversi_nilai,
            lambda sql_blok, kolom_blok, konteks: result_column_metadata(
                sql_blok, kolom_blok, request_spec=konteks or None, question=intent_question),
            intent_question, temuan=temuan_anomali, dugaan=dugaan_ai)
        if rakitan:
            response['blocks'] = rakitan['blocks']
            response['ringkasan'] = rakitan['ringkasan']
            response['is_multi_block'] = True
    if not response.get('is_multi_block') and not dimension_warning and not incomplete_answer and not truncated:
        # Temuan kuat pada satu deret ditampilkan proaktif, tanpa model dan tanpa kata kunci dari pengguna.
        try:
            from app.services.anomali import deteksi_anomali
            kuat = deteksi_anomali(columns, records, response.get('column_metadata') or {}, hanya_deret_waktu=True)
        except Exception as error:
            logger.warning('Deteksi anomali proaktif gagal (%s)', type(error).__name__)
            kuat = []
        if kuat:
            response['temuan'] = [{'text': t['kalimat'], 'jenis': t['jenis'], 'row': t['row_index'],
                                   'key': t['key_label']} for t in kuat[:4]]
    if incomplete_answer:
        from app.services.query_failure import failure as make_failure
        response['answer_completion']=hasil['answer_completion']
        response['failure']=make_failure('partial_result','answer','vanna',sql_executed=True,cause='narrative_incomplete',
            parts=[{'id':'result','title':'Jawaban','failure':hasil.get('failure')}])
    elif parsial and hasil.get('failure'):
        response['failure']=hasil['failure']
    if dimension_warning:
        response["result_quality"] = "dimension_data_unavailable"
        response["excluded_placeholder_rows"] = excluded_placeholder_rows
    return {"response": response, "parsial": parsial, "incomplete_answer": incomplete_answer,
            "dimension_warning": dimension_warning, "unavailable_dimensions": unavailable_dimensions,
            "summary_diagnostics": summary_diagnostics, "durasi_ms": durasi_ms}


async def _simpan_jawaban_tunggal(core_pool, user, branch_code, conversation_id, question, ai_config,
                                  request_spec, hasil, rakitan, sql, durasi_ms) -> dict:
    """Tahap 5 (review 4.1): simpan percakapan, audit, dan konteks pendukung jawaban jalur tunggal."""
    from app.services.answer_completion import INCOMPLETE_ANSWER_NOTICE
    response = rakitan["response"]
    parsial = rakitan["parsial"]
    incomplete_answer = rakitan["incomplete_answer"]
    dimension_warning = rakitan["dimension_warning"]
    unavailable_dimensions = rakitan["unavailable_dimensions"]
    summary_diagnostics = rakitan["summary_diagnostics"]
    conv_id = await ambil_atau_buat_conversation(
        core_pool, user["user_id"], branch_code, question,
        conversation_id=conversation_id)
    response["conversation_id"] = conv_id
    await simpan_pesan(core_pool, conv_id, "user", question)
    audit_id = await tulis_audit(
        core_pool, user_id=user["user_id"], branch_code=branch_code,
        prompt_text=question,
        ai_json_filter={"provider": ai_config.get("provider"),
                        "model": ai_config.get("model"),
                        "category": "data_query", "mode": "vanna_sdk",
                        "verifier_trace": _jejak_verifier_aman(hasil),
                        "sql_attempts": _percobaan_sql_untuk_audit(hasil),
                        'result_selection':{'selected_result_id':hasil.get('selected_result_id'),'results':hasil.get('result_catalog',[])},
                        "stage_timing": _waktu_tahap_audit_aman(hasil),
                        "kb_source": hasil.get("kb_source"),
                        "kb_ids": hasil.get("kb_ids") or [],
                        "request_context": request_spec,
                        "answer_checks_enabled": settings.vanna_answer_checks_enabled,
                        "summary_validation": summary_diagnostics,
                        "retry": hasil.get("_retry") or {},
                        **({'answer_completion':response['answer_completion'],'failure':response['failure']}
                           if incomplete_answer else {}),
                        **({'failure':response['failure']} if parsial and not incomplete_answer and response.get('failure') else {}),
                        **({"result_quality": "dimension_data_unavailable",
                            "dimensions": unavailable_dimensions}
                           if dimension_warning else {})},
        generated_sql=sql, execution_time_ms=durasi_ms,
        status="error" if parsial else "success",
        error_message=(dimension_warning or (INCOMPLETE_ANSWER_NOTICE if incomplete_answer else None) or
                       "Hasil parsial: sebagian query ditolak verifier."
                       if parsial else None), atomic_id=True)
    if audit_id:
        response["query_id"] = audit_id
    from app.services.supporting_evidence import attach_supporting_context
    attach_supporting_context(response,{'result_0':hasil.get('supporting_results',[])})
    await simpan_pesan(core_pool, conv_id, "assistant",
                       json.dumps(response, ensure_ascii=False, default=str))
    return response


async def _muat_konteks_runtime(core_pool, tenant, schema, merged_kb, full_schema, kb_forbidden,
                                dibatasi_role) -> tuple[list, dict]:
    """Tahap 3 (review 4.1): KB runtime (KB tenant + peta kategori) dan katalog data resmi bila aktif.

    Semua dibatasi skema efektif role. Mengembalikan (runtime_kb, katalog_runtime).
    """
    runtime_kb = runtime_kb_items(schema, merged_kb, full_schema=full_schema,
                                  forbidden=kb_forbidden)
    # Peta topik bisnis -> tabel/kolom dari katalog kategori (hanya objek
    # yang lolos izin role). Membantu AI memilih tabel dan kolom;
    # gagal = tanpa tambahan.
    from app.services.kategori_akses import item_kategori_untuk_ai
    _skema_efektif = schema.get('tables') or {}
    runtime_kb += await item_kategori_untuk_ai(
        core_pool, db_connection_id=tenant.get('db_connection_id'),
        tabel_efektif=_skema_efektif.keys(),
        kolom_efektif={t: {c.get('name') for c in (info.get('columns') or [])
                           if c.get('name')}
                       for t, info in _skema_efektif.items()})
    # Katalog data resmi (fase 4): hanya bila diaktifkan, dan selalu dibatasi skema efektif role.
    katalog_runtime = {}
    if settings.katalog_runtime_enabled:
        from app.services.katalog_runtime import muat_katalog_runtime, saring_kb_tercakup_katalog
        # Review 1.17 (CR-H7): nama kolom dataset dihitung dari skema penuh sumber; role hanya memangkas.
        katalog_runtime = await muat_katalog_runtime(
            core_pool, tenant.get('db_connection_id'), _skema_efektif, current_dialect(),
            skema_penuh=((full_schema or {}).get('tables') if dibatasi_role else None))
        # Katalog satu-satunya rumah definisi angka resmi: glosarium KB yang mengulang metriknya dibuang.
        runtime_kb = saring_kb_tercakup_katalog(runtime_kb, katalog_runtime)
    return runtime_kb, katalog_runtime


class _PermintaanTersusun:
    """Keluaran tahap 2 (review 4.1). Diisi bertahap: bila tahap gagal di tengah, permintaan terakhir tetap ada."""

    __slots__ = ("intent_question", "request_spec", "prior_result")

    def __init__(self, prior_result):
        self.intent_question = None
        self.request_spec = None
        self.prior_result = prior_result


async def _susun_permintaan(st: _PermintaanTersusun, question, history, native_store) -> None:
    """Tahap 2 (review 4.1): kontrak permintaan v2 dari pertanyaan, riwayat, cakupan templat, dan konteks native.

    Urutan sama dengan sebelumnya: intent dari riwayat, cakupan formulir templat, pewarisan permintaan aktif native
    (dan cakupan templat sekali lagi), diskusi hasil sebelumnya, lalu rujukan query_id/tab hasil sebelumnya.
    """
    st.intent_question = _intent_vanna_dengan_riwayat(question, history)
    st.request_spec = request_context(question, st.intent_question)
    from app.services.chat_deadline import request_state
    from app.services.template_scope import apply_scope
    form_scope=(request_state.get() or {}).get('template_scope')
    if form_scope: st.request_spec=apply_scope(st.request_spec,form_scope)
    if native_store is not None:
        from app.services.vanna_request_state import inherit_request
        native_state=await native_store.load_state()
        st.request_spec=inherit_request(st.request_spec,native_state.get('active_request'),question)
        if form_scope: st.request_spec=apply_scope(st.request_spec,form_scope)
        st.prior_result=native_state.get('successful_result') or st.prior_result
        native_store.failure_context=native_state.get('last_failure')
        native_store.prompt_state=native_state
        discussion=asks_to_explain_result(question,st.prior_result) and bool(st.prior_result or native_store.failure_context)
        if discussion and native_state.get('active_request'):
            st.request_spec=deepcopy(native_state['active_request'])
            st.request_spec['original_question']=question
        else:
            await native_store.patch_state({'active_request':st.request_spec})
    if st.prior_result and asks_to_explain_result(question,st.prior_result):
        # Keep the explanation message as the Agent's intent. The audit
        # metadata still identifies the evidence's domain/period/metrics.
        from app.services.vanna_context import explanation_request_context
        st.request_spec=explanation_request_context(question,st.prior_result,
            native_state.get('active_request') if native_store is not None else None)
    if st.prior_result and st.intent_question != normalize_requested_grain(question):
        st.request_spec['reference'].update(query_id=st.prior_result.get('query_id'),
                                            tab_ids=[t['id'] for t in st.prior_result['tabs']])


@source_for_chat
async def _jalankan_mode_vanna_sdk(core_pool, tenant_pool_manager, user: dict,
                                  question: str, branch_code: str,
                                  conversation_id: int | None = None,
                                  lapor=None, native_store=None, riwayat_awal=None) -> dict:
    """Jalankan Agent resmi Vanna di jalur chat existing dan pool tenant app.

    Autentikasi, otorisasi cabang, history, dan audit tetap
    berada pada kontrak backend platform. Runner serta verifier Agent menerima
    pool dari TenantPoolManager; tidak memakai DSN demo tetap.
    """
    from app.services.answer_completion import incomplete_current_data,INCOMPLETE_ANSWER_NOTICE
    mulai = time.monotonic()
    tenant_id = None
    sql = None
    verifier_trace = {}
    fanout_attempts = {}
    hasil_agent = None
    owned_id = None
    request_spec = None
    ai_config = None
    try:
        kind = pure_social_kind(question)
        if kind:
            return await _simpan_percakapan_vanna_sdk(
                core_pool, user, question, branch_code, conversation_id,
                kind, mulai, origin="fast_path")
        if lapor:
            await lapor({"jenis": "status", "pesan": "Vanna sedang menganalisis pertanyaan..."})
        tenant = current_tenant_row() or await resolve_tenant(core_pool, branch_code)
        tenant_id = tenant["tenant_id"]
        schema, kb_forbidden, dibatasi_role, full_schema, merged_kb = await _sc_berperan(
            core_pool, tenant, user)
        if not isinstance(schema, dict) or "tables" not in schema:
            raise SqlGuardError("skema tenant tidak tersedia untuk Agent Vanna")
        pool_tenant = await tenant_pool_manager.get_pool(tenant)
        owned_id, history = await _hidrasi_riwayat(
            core_pool, user, branch_code, conversation_id, native_store, riwayat_awal)
        prior_result = latest_result_context(history)
        prior_evidence = prior_result
        if not (prior_evidence or {}).get('tabs'):
            prior_evidence = await _bukti_putaran_sebelumnya(core_pool, owned_id, user['user_id'], branch_code)
        st = _PermintaanTersusun(prior_result)
        try:
            await _susun_permintaan(st, question, history, native_store)
        finally:
            # Penangan galat di bawah memakai permintaan terakhir yang sudah tersusun, juga bila tahap ini gagal.
            request_spec = st.request_spec
        intent_question, prior_result = st.intent_question, st.prior_result
        from app.services.kesiapan import gerbang_chat, jawab_belum_siap  # Fase 2.5: domain Belum tanpa model
        if (tolak := await gerbang_chat(core_pool, tenant, request_spec, question)) is not None:
            return await jawab_belum_siap(core_pool, user, branch_code, conversation_id, question, tolak, mulai, lapor)
        runtime_kb, katalog_runtime = await _muat_konteks_runtime(
            core_pool, tenant, schema, merged_kb, full_schema, kb_forbidden, dibatasi_role)
        from app.services.chat_deadline import track_request_context
        track_request_context(request_spec)
        rencana_fanout = _fanout_analitik_3s(intent_question)
        jenis_fanout = "3s" if rencana_fanout else None
        if not rencana_fanout:
            rencana_fanout = _fanout_multi_domain_vanna(intent_question, request_spec=request_spec)
            jenis_fanout = "multi_domain" if rencana_fanout else jenis_fanout
        if not rencana_fanout and settings.vanna_answer_checks_enabled:
            preflight = await _preflight_mekanik_terisi(
                pool_tenant, schema, kb_forbidden, question)
            if preflight is not None and not preflight["available"]:
                sql = preflight["sql"]
                verifier_trace = {"checked": 1, "passed": 1, "rejected": 0, "reasons": []}
                return await _jawab_dimensi_mekanik_kosong(
                    core_pool, user, branch_code, conversation_id, question, sql,
                    verifier_trace, mulai, lapor)
        ai_config = await resolve_ai_config(
            core_pool, user.get("username") or "", branch_code)
        # Check outside the Agent: its SDK catches LLM errors, which would
        # otherwise turn a quota error into a misleading generation failure.
        from app.services.ai_usage import usage_context
        meter = usage_context.get()
        if meter is not None:
            await meter.ensure_quota()
        ai_config = _konfigurasi_ai_vanna_sdk(ai_config)
        if not str(ai_config.get("model") or "").strip():
            # Tanpa ini agent jatuh ke model default POC milik provider lain dan
            # kegagalannya tampak seperti galat provider, bukan konfigurasi.
            raise AIConfigError(
                "Model AI belum dipilih pada konfigurasi yang berlaku. "
                "Admin perlu memilih model di panel Konfigurasi AI.")
        agent_module = _muat_agent_vanna_sdk()
        cfg_pool = {"host": "tenant_pool", "port": 5432,
                    "database": branch_code, "user": "tenant_pool"}
        principal = {"user_id": user["user_id"],
                     "username": user.get("username") or ""}
        if lapor:
            pesan_status = (
                "Menyiapkan tiga laporan analitik..." if jenis_fanout == "3s"
                else f"Memisahkan permintaan menjadi {len(rencana_fanout)} laporan..."
                if rencana_fanout else "Vanna sedang menganalisis pertanyaan...")
            await lapor({"jenis": "status", "pesan": pesan_status})

        if rencana_fanout:
            async def _panggil_agent_tab(idx, domain):
                """Satu panggilan agent untuk sebuah tab; kegagalan jadi status ERROR."""
                bagian_permintaan.set(domain["id"])
                queue_started = time.monotonic()
                try:
                    # Review 1.11: antre semaphore dibatasi tenggat. Tab yang tidak kebagian giliran menjadi TIMEOUT
                    # sendiri, bukan menahan seluruh permintaan sampai pembatalan luar menghapus tab yang sudah selesai.
                    await asyncio.wait_for(VANNA_SEMAPHORE.acquire(), timeout=sisa_waktu(
                        settings.chat_request_timeout_seconds, margin=MARGIN_FANOUT_DETIK))
                except TimeoutError:
                    return _tab_timeout_antrean(time.monotonic() - queue_started)
                try:
                    try:
                        queue_ms = round((time.monotonic() - queue_started) * 1000, 1)
                        hasil = await agent_module.jalankan_satu(
                            cfg_pool, domain["prompt"], idx, schema,
                            tenant_pool=pool_tenant, ai_config=ai_config,
                            principal=principal, kb_forbidden=kb_forbidden,
                            kb_tool_enabled=True, timeout_seconds=sisa_waktu(
                                settings.chat_request_timeout_seconds, margin=MARGIN_FANOUT_DETIK),
                            answer_checks_enabled=settings.vanna_answer_checks_enabled,
                            sql_contract=domain.get("_sql_contract"),
                            intent_question=(domain.get("_shape_question")
                                             or domain.get("focus") or question),
                            allow_implicit_report_monthly=False,
                            runtime_kb=runtime_kb,
                            request_spec=project_request_context(request_spec,domain['id'],domain.get('_shape_question') or domain.get('focus') or question),
                            role_scope_schema=full_schema if dibatasi_role else None,
                            katalog_runtime=katalog_runtime,
                            **_native_agent_arguments(native_store,domain['id']),
                            skip_final_after_verified_sql=True)
                        hasil.setdefault("durasi_tahap", {})["queue_ms"] = queue_ms
                        return hasil
                    finally:
                        VANNA_SEMAPHORE.release()
                except Exception:
                    logger.exception("Agent Vanna gagal pada tab fanout %s", domain["id"])
                    return {"status": "ERROR", "jumlah_lolos_verifier": 0,
                            "jumlah_sql_dieksekusi": 0}

            async def jalankan_tab(idx, domain):
                hasil_tab = await _panggil_agent_tab(idx, domain)
                # Argumen tool yang terpotong dari model dapat berhasil pada
                # percobaan baru. Batasi satu ulangan dan sisakan waktu request.
                if (_tab_perlu_diulang(hasil_tab)
                        and (time.monotonic() - mulai) < settings.chat_request_timeout_seconds * 0.6):
                    logger.info("Fanout tab %s gagal generasi; mengulang sekali", domain["id"])
                    ulang = await _panggil_agent_tab(idx, domain)
                    # Dicatat ke audit: berapa kali ulangan menyelamatkan tab.
                    hasil_tab["_retry"] = {"attempted": 1, "recovered": False}
                    if not _tab_perlu_diulang(ulang):
                        hasil_tab = ulang
                        hasil_tab["_retry"] = {"attempted": 1, "recovered": True}
                status_tab = str(hasil_tab.get("status", "ERROR"))
                _log_tab_fanout(domain["id"], hasil_tab)
                tab = _rakit_tab_fanout(domain, hasil_tab, status_tab, question, request_spec,
                                        prior_evidence)
                if lapor:
                    await lapor({"jenis": "tab", "id": domain["id"],
                                 "judul": domain["title"],
                                 "baris": tab["row_count"], "galat": tab["error"]})
                return tab

            fanout_tabs = await asyncio.gather(*[
                jalankan_tab(i, domain) for i, domain in enumerate(rencana_fanout)
            ])
            from app.services.vanna_context import merge_projected_source_choices
            for tab in fanout_tabs:
                merge_projected_source_choices(request_spec,tab.get('request_context'),tab['id'])
            verifier_trace = {
                t["id"]: _jejak_verifier_aman(t["_hasil_agent"])
                for t in fanout_tabs
            }
            fanout_attempts = {
                t["id"]: _percobaan_sql_untuk_audit(t["_hasil_agent"])
                for t in fanout_tabs}
            gabungan = _gabung_tab_fanout(fanout_tabs, rencana_fanout, question, intent_question,
                                          request_spec, jenis_fanout, mulai)
            if gabungan is None:
                return await _simpan_percakapan_vanna_sdk(
                    core_pool, user, question, branch_code, conversation_id,
                    "refusal", mulai, origin="role_scope",
                    ai_config=ai_config,
                    clarification={"message": REFUSAL_REPLIES["outside_permissions"],
                                   "refusal_reason": "outside_permissions"},
                    request_spec=request_spec)
            # Penangan galat memakai `sql`: diisi sebelum penyimpanan seperti sebelumnya.
            sql = gabungan["response"]["sql"]
            durasi_ms = gabungan["fanout_ms"]
            return await _simpan_jawaban_fanout(
                core_pool, user, question, branch_code, conversation_id, ai_config, jenis_fanout,
                request_spec, fanout_tabs, verifier_trace, gabungan, sql, durasi_ms)
        else:
            izinkan_bulanan_implisit = _izinkan_bulanan_implisit(request_spec)

            async def _panggil_satu():
                queue_started = time.monotonic()
                async with VANNA_SEMAPHORE:
                    queue_ms = round((time.monotonic() - queue_started) * 1000, 1)
                    keluaran = await agent_module.jalankan_satu(
                        cfg_pool, (question if native_store is not None else _prompt_vanna_dengan_riwayat(intent_question, history)),
                        0, schema, tenant_pool=pool_tenant, ai_config=ai_config,
                        principal=principal, kb_forbidden=kb_forbidden,
                        intent_question=intent_question,
                        kb_tool_enabled=True, timeout_seconds=sisa_waktu(settings.chat_request_timeout_seconds), allow_conversation=True,
                        answer_checks_enabled=settings.vanna_answer_checks_enabled,
                        allow_implicit_report_monthly=izinkan_bulanan_implisit,
                        previous_result=prior_result, current_question=question,
                        runtime_kb=runtime_kb,
                        request_spec=request_spec,
                        role_scope_schema=full_schema if dibatasi_role else None,
                        katalog_runtime=katalog_runtime,
                        **_native_agent_arguments(native_store),
                        # Presenter menghitung komparasi dari baris kedua tahun.
                        # Tidak perlu round-trip provider untuk narasi angka yang sama.
                        skip_final_after_verified_sql=bool(
                            requested_comparison_years(intent_question)
                            or requested_annual_monthly_contract(
                                intent_question,
                                allow_implicit_report_monthly=izinkan_bulanan_implisit)),
                    )
                    keluaran.setdefault("durasi_tahap", {})["queue_ms"] = queue_ms
                    return keluaran

            # Status per tahap (memahami, memeriksa, menjalankan, membaca)
            # hanya untuk jalur tunggal; fanout punya status sendiri per tab.
            token_progres = None
            if lapor:
                terakhir = {"pesan": None}

                async def _progres(pesan):
                    if pesan != terakhir["pesan"]:
                        terakhir["pesan"] = pesan
                        await lapor({"jenis": "status", "pesan": pesan})
                token_progres = agent_module.PROGRES_AGENT.set(_progres)
            try:
                hasil = await _panggil_satu()
            finally:
                if token_progres is not None:
                    agent_module.PROGRES_AGENT.reset(token_progres)
            # Argumen tool yang terpotong atau gangguan provider sebelum SQL
            # dieksekusi dapat berhasil pada percobaan baru. Satu ulangan saja dan
            # sisakan waktu request agar tidak menabrak batas waktu keseluruhan.
            if (_kegagalan_generasi_tanpa_sql(hasil)
                    and (time.monotonic() - mulai) < settings.chat_request_timeout_seconds * 0.6):
                logger.info("Permintaan tunggal gagal generasi tanpa SQL; mengulang sekali")
                ulang = await _panggil_satu()
                # Dicatat ke audit: berapa kali ulangan menyelamatkan permintaan.
                hasil["_retry"] = {"attempted": 1, "recovered": False}
                if not _kegagalan_generasi_tanpa_sql(ulang):
                    hasil = ulang
                    hasil["_retry"] = {"attempted": 1, "recovered": True}
        hasil_agent = hasil
        status = str(hasil.get("status", "ERROR"))
        incomplete_answer=incomplete_current_data(hasil)
        if _periksa_status_agent(hasil, status, incomplete_answer):
            return await _simpan_percakapan_vanna_sdk(
                core_pool, user, question, branch_code, conversation_id,
                "refusal", mulai, origin="role_scope", ai_config=ai_config,
                hasil=hasil,
                clarification={"message": REFUSAL_REPLIES["outside_permissions"],
                               "refusal_reason": "outside_permissions"},
                request_spec=request_spec)
        role_scope_omitted = _punya_penolakan_scope_role(hasil)
        parsial = status == "PARTIAL" or incomplete_answer or role_scope_omitted

        sql = hasil.get("sql_final") or ""
        explanation = hasil.get("result_explanation")
        diagnosis_context=(explanation or {}).get('result_context')
        valid_diagnosis=bool(explanation and explanation.get('evidence_origin')=='verified_diagnosis'
            and hasil.get('jumlah_sql_dieksekusi') and diagnosis_context
            and any(e.get('sql')==sql for t in diagnosis_context.get('tabs',[])
                    for e in [t]+t.get('additional_evidence',[]))
            and (hasil.get('verdict_per_sql') or [{}])[-1].get('ok') is True)
        if (status == "OK" and explanation and prior_result
                and (valid_diagnosis or not sql
                     and can_explain_previous(hasil.get("verdict_per_sql") or hasil.get("sql_ditolak") or [], [])
                     and not hasil.get("jumlah_lolos_verifier") and not hasil.get("jumlah_sql_dieksekusi"))):
            explanation_context=diagnosis_context if valid_diagnosis else prior_result
            args = ExplainPreviousResultArgs(tab_ids=explanation["tab_ids"],
                                             explanation=explanation.get('explanation') or explanation["message"],
                                             supporting_answers=explanation.get('supporting_answers') or [])
            if (settings.vanna_answer_checks_enabled and not asks_to_explain_result(question, prior_result)) or explanation_error(explanation_context, args,answer_checks_enabled=settings.vanna_answer_checks_enabled):
                raise VannaOutputError("Penjelasan hasil tidak sesuai bukti percakapan.")
            return await _simpan_percakapan_vanna_sdk(
                core_pool, user, question, branch_code, conversation_id,
                "result_explanation", mulai, origin="vanna_tool", ai_config=ai_config,
                hasil=hasil, explanation=explanation['message'], result_context=explanation_context)
        kind = hasil.get("conversation_kind")
        only_unresolved_metric = bool(kind == "clarification" and hasil.get("sql_ditolak")
            and all(r.get("gate") == "ambiguity" for r in hasil["sql_ditolak"]))
        if (status == "OK" and kind in CONVERSATION_REPLIES and not sql
                and not hasil.get("jumlah_sql_dieksekusi")
                and not hasil.get("jumlah_lolos_verifier")
                and (only_unresolved_metric or (
                    not hasil.get("jumlah_sql_dicek_verifier")
                    and not hasil.get("jumlah_ditolak_verifier")
                    and not hasil.get("sql_ditolak")))):
            return await _simpan_percakapan_vanna_sdk(
                core_pool, user, question, branch_code, conversation_id,
                kind, mulai, origin="vanna_tool", ai_config=ai_config, hasil=hasil,
                clarification=hasil.get("conversation_response"), resolved_question=intent_question, request_spec=request_spec)
        from app.services.anomali import minta_telusuri
        if prior_result and asks_to_explain_result(question,prior_result) and not minta_telusuri(question):
            raise VannaOutputError('Penjelasan hasil belum selesai. Hasil query diagnostik tidak boleh menggantikan jawaban penjelasan.')
        if (not sql or int(hasil.get("jumlah_lolos_verifier") or 0) < 1
                or int(hasil.get("jumlah_sql_dieksekusi") or 0) < 1):
            raise VannaOutputError(
                "Agent Vanna tidak menghasilkan respons non-data yang sah atau "
                "SQL tervalidasi dan hasil eksekusi.")
        rakitan = await _rakit_jawaban_tunggal(
            core_pool, user, branch_code, question, intent_question, request_spec, hasil, sql, parsial,
            incomplete_answer, role_scope_omitted, prior_evidence)
        durasi_ms = rakitan["durasi_ms"]
        return await _simpan_jawaban_tunggal(
            core_pool, user, branch_code, conversation_id, question, ai_config, request_spec, hasil, rakitan,
            sql, durasi_ms)
    except Exception as exc:
        durasi_ms = int((time.monotonic() - mulai) * 1000)
        if isinstance(exc, RolePermissionUnavailable):
            from app.services.query_failure import failure as make_failure
            exc.failure_info = make_failure(
                "role_scope_unavailable", "authorization", "role_guard",
                sql_executed=False,
                admin_detail={"role": exc.role, "reason_code": exc.reason_code})
        elif isinstance(hasil_agent,dict) and isinstance(hasil_agent.get('failure'),dict):
            exc.failure_info=hasil_agent['failure']
        exc.failure_evidence=_failure_evidence(exc,question)
        if isinstance(hasil_agent,dict):
            trace=_jejak_verifier_aman(hasil_agent)
            exc.failure_evidence.update(verifier_trace=trace,
                executed_queries=int(hasil_agent.get('jumlah_sql_dieksekusi') or 0))
        if isinstance(exc, RolePermissionUnavailable):
            audit_id = await catat_gagal_scope_role(
                core_pool, role=exc.role, reason_code=exc.reason_code,
                user_id=user.get("user_id"), branch_code=branch_code,
                error_type=type(exc.__cause__).__name__ if exc.__cause__ else type(exc).__name__)
            if type(audit_id) is int:
                exc.failure_evidence['audit_id'] = audit_id
        else:
            try:
                audit_id=await tulis_audit(
                    core_pool, user_id=user.get("user_id"), branch_code=branch_code,
                    prompt_text=question,
                    ai_json_filter={"category": ("generation_error" if isinstance(exc, VannaOutputError)
                                                 else "data_query"), "mode": "vanna_sdk",
                                    'failure':exc.failure_evidence,
                                    **({'provider':ai_config.get('provider'),'model':ai_config.get('model')}
                                       if isinstance(ai_config,dict) else {}),
                                    **({'request_context':request_spec} if request_spec else {}),
                                    **({"verifier_trace": verifier_trace}
                                       if verifier_trace else {}),
                                    **({"tab_sql_attempts": fanout_attempts}
                                       if fanout_attempts else {}),
                                    **({"verifier_trace": _jejak_verifier_aman(hasil_agent)}
                                       if isinstance(hasil_agent, dict) else {}),
                                    **({"sql_attempts": _percobaan_sql_untuk_audit(hasil_agent)}
                                       if isinstance(hasil_agent, dict) else {}),
                                    **({"stage_timing": _waktu_tahap_audit_aman(hasil_agent)}
                                       if isinstance(hasil_agent, dict) else {})},
                    generated_sql=sql, execution_time_ms=durasi_ms,
                    status="error", error_message=f"{type(exc).__name__}: {str(exc)[:500]}",atomic_id=True)
                exc.failure_evidence['audit_id']=audit_id
            except Exception:
                logger.exception("Vanna Agent: audit error tidak tersimpan")
        try:
            await _simpan_konteks_gagal_vanna(core_pool,owned_id,question,request_spec,exc,user=user,branch_code=branch_code)
        except Exception:
            logger.exception('Vanna Agent: konteks permintaan gagal tidak tersimpan')
        raise
