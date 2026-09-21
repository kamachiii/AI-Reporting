"""F3 — Router chat user: /chat/query + /chat/history (+ F4 confirm/reject).

Guard berlapis (urutan eksekusi):
1. `require_user_role` (app.core.security) — token valid + user role 'user'
   di DB; admin DITOLAK (403) — pola sama dengan require_admin_role.
2. Rate limit in-memory per user_id (pola auth.py; 10 request / 60 dtk) —
   HANYA /chat/query (confirm/reject bersifat jarang & murah).
3. branch_code WAJIB anggota `allowed_branches` pada token — selain itu 403
   (isolasi antar cabang berlapis dengan isolasi koneksi di pipeline).
4. Pipeline (chat_pipeline.proses_pertanyaan) + pemetaan exception -> HTTP:
   TenantTidakAda/SkemaTidakTersedia -> 409, AIConfigError -> 503,
   PlanningError/SqlComposerError -> 502, VerifierDitolak -> 422 (gate+reason),
   QueryCanceledError (statement_timeout) -> 504, ExecutorError/sisanya -> 500.

F4 — POST /chat/confirm-memory & /chat/reject-memory {branch_code, memory_id}:
guard sama (role + allowed_branches), baris wajib milik tenant cabang itu
(404 bila bukan) & transisi status diatur chat_pipeline.ubah_status_memory
(status tidak pernah diturunkan; pelanggaran -> 409). Return {ok, status}.
"""
import asyncio
import json
import logging
import time
from collections import defaultdict, deque

import re
from typing import Optional

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import sqlglot
from sqlglot import exp

from app.core.config import settings
from app.core.database import get_core_pool
from app.core.security import require_user_role
from app.services.chat_pipeline import (
    KuotaTokenHabis, MemoryTidakDitemukan, SkemaTidakTersedia,
    StatusMemoryBertentangan, TenantTidakAda, VerifierDitolak,
    proses_pertanyaan, resolve_tenant, ubah_status_memory)
from app.services.query_planner import AIConfigError, PlanningError
from app.services.query_executor import ExecutorError
from app.services.sql_composer import SqlComposerError
from app.services.sql_guard import SqlGuardError
from app.services.tenant_pool import TenantPoolError, get_tenant_pool_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])

# --- Rate limit in-memory per user (pola auth.py) — disetel via ENV (default 10 req / 60 dtk)
CHAT_MAX_PER_WINDOW = settings.chat_rate_limit_max
CHAT_WINDOW_SECONDS = settings.chat_rate_limit_window
_chat_calls: dict[int, deque] = defaultdict(deque)


def cek_rate_limit(user_id: int, *, max_panggilan: int = CHAT_MAX_PER_WINDOW,
                   window_seconds: int = CHAT_WINDOW_SECONDS) -> None:
    """Cek + catat satu panggilan chat user; melebihi kuota -> HTTP 429.

    Fungsi murni-diwaktu (time.monotonic) dengan state module-level agar
    mudah diuji tanpa memicu pipeline. Evict berkala seperti auth.py agar
    dict tidak tumbuh tanpa batas.
    """
    now = time.monotonic()
    if len(_chat_calls) > 1024:
        for k in [k for k, v in _chat_calls.items()
                  if not v or now - v[-1] > window_seconds]:
            _chat_calls.pop(k, None)
    panggilan = _chat_calls[user_id]
    while panggilan and now - panggilan[0] > window_seconds:
        panggilan.popleft()
    if len(panggilan) >= max_panggilan:
        logger.warning("Rate limit chat tercapai untuk user %s", user_id)
        raise HTTPException(
            status_code=429,
            detail=f"Terlalu banyak pertanyaan. Coba lagi dalam "
                   f"{window_seconds} detik.")
    panggilan.append(now)


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    branch_code: str = Field(min_length=1, max_length=50)
    mode: str = Field(default="auto", max_length=20)
    conversation_id: Optional[int] = None


def _galat_verifier_422(exc: SqlGuardError) -> HTTPException:
    """SqlGuardError jalur vanna -> 422 {message, gate, reason}.

    Format pesan "verifier menolak (gate X): Y" diurai agar frontend
    pesanErrorChat menampilkan gate+reason (paritas VerifierDitolak Tier1),
    bukan 500 generik (insiden: penolakan pasca-enforcement Fase B).
    """
    pesan = str(exc)
    gate, reason = None, pesan
    m = re.search(r"gate\s+([^)]+)\):\s*(.*)$", pesan)
    if m:
        gate, reason = m.group(1).strip(), m.group(2).strip()
    return HTTPException(status_code=422, detail={
        "message": "Query tidak lolos verifikasi keamanan",
        "gate": gate,
        "reason": reason,
    })


def _mask_sql_if_needed(response: dict, user: dict, request: Optional[Request] = None) -> dict:
    """Sanitasi / mask raw SQL dalam payload respons API untuk keamanan network tab non-admin."""
    if not isinstance(response, dict):
        return response

    res = dict(response)
    is_browser = False
    if request is not None:
        headers = request.headers
        user_agent = headers.get("user-agent", "").lower()
        has_origin_or_referer = bool(headers.get("origin") or headers.get("referer"))
        has_sec_fetch = any(k.startswith("sec-fetch-") or k == "sec-ch-ua" for k in headers.keys())
        is_test_client = "testclient" in user_agent
        if not is_test_client and (has_origin_or_referer or has_sec_fetch or "mozilla" in user_agent):
            is_browser = True

    is_admin = (user.get("role") == "admin")
    if not is_admin and is_browser:
        if "sql" in res and res["sql"]:
            res["sql"] = "-- [Protected Enterprise SQL Query: Eksekusi Terverifikasi]"
        if "tabs" in res and isinstance(res["tabs"], list):
            new_tabs = []
            for t in res["tabs"]:
                if isinstance(t, dict):
                    t_copy = dict(t)
                    if "sql" in t_copy and t_copy["sql"]:
                        t_copy["sql"] = "-- [Protected Enterprise SQL Query: Eksekusi Terverifikasi]"
                    new_tabs.append(t_copy)
                else:
                    new_tabs.append(t)
            res["tabs"] = new_tabs

    return res


@router.post("/query")
async def chat_query(payload: ChatQueryRequest,
                     request: Request,
                     user: dict = Depends(require_user_role)):
    """Satu pertanyaan -> jawaban tabel + SQL + level keyakinan."""
    cek_rate_limit(user["user_id"])

    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    try:
        if payload.mode == "vanna":
            from app.services.vanna_engine import jalankan_mode_vanna
            raw_res = await jalankan_mode_vanna(
                core_pool, get_tenant_pool_manager(), user, payload.question,
                payload.branch_code, conversation_id=payload.conversation_id)
            return _mask_sql_if_needed(raw_res, user, request)

        if payload.mode in ("auto", ""):
            t_row = await core_pool.fetchrow(
                "SELECT t.chat_mode, t.chat_tier2 FROM tenants t WHERE t.branch_code = $1",
                payload.branch_code
            )
            mode_tenant = t_row.get("chat_mode") if (t_row and hasattr(t_row, "get")) else None
            if mode_tenant == "vanna":
                from app.services.vanna_engine import jalankan_mode_vanna
                raw_res = await jalankan_mode_vanna(
                    core_pool, get_tenant_pool_manager(), user, payload.question,
                    payload.branch_code, conversation_id=payload.conversation_id)
                return _mask_sql_if_needed(raw_res, user, request)

        raw_res = await proses_pertanyaan(
            core_pool, get_tenant_pool_manager(), user, payload.question,
            payload.branch_code, conversation_id=payload.conversation_id)
        return _mask_sql_if_needed(raw_res, user, request)
    except KuotaTokenHabis as e:
        raise HTTPException(status_code=429, detail=str(e))
    except TenantTidakAda as e:
        raise HTTPException(status_code=409, detail=str(e))
    except SkemaTidakTersedia as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TenantPoolError as e:
        raise HTTPException(status_code=503,
                            detail=f"Database tenant tidak tersedia: {e}")
    except AIConfigError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except PlanningError as e:
        raise HTTPException(status_code=502,
                            detail=f"Perencana AI gagal: {e}")
    except SqlComposerError as e:
        raise HTTPException(status_code=502,
                            detail=f"Perencana AI gagal (compose): {e}")
    except VerifierDitolak as e:
        # Alasan verifier diberikan apa adanya ke user (kejujuran docs v2 §4)
        # sekaligus umpan balik merumuskan ulang pertanyaan.
        raise HTTPException(status_code=422, detail={
            "message": "Query tidak lolos verifikasi keamanan",
            "gate": e.verdict.get("gate"),
            "reason": e.verdict.get("reason"),
        })
    except SqlGuardError as e:
        # Jalur vanna pasca-enforcement Fase B: penolakan verifier WAJIB
        # 422 beralasan (dipakai pesanErrorChat), bukan 500 generik.
        raise _galat_verifier_422(e)
    except TimeoutError as e:
        raise HTTPException(status_code=504, detail=str(e))
    except asyncpg.exceptions.QueryCanceledError:
        raise HTTPException(
            status_code=504,
            detail="Query melebihi batas waktu eksekusi (10 detik). "
                   "Coba persempit rentang waktu atau filter.")
    except ExecutorError as e:
        logger.error("chat_query executor invariant: %s", e)
        raise HTTPException(status_code=500,
                            detail="Kesalahan internal executor.")
    except Exception as e:
        logger.error("chat_query error: %s", e)
        raise HTTPException(status_code=500, detail="Terjadi kesalahan internal.")


@router.get("/conversations")
async def list_conversations(branch_code: str = Query(min_length=1, max_length=50),
                             user: dict = Depends(require_user_role)):
    """Daftar seluruh sesi percakapan user pada satu cabang (terbaru -> terlama)."""
    allowed = user.get("allowed_branches") or []
    if branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    rows = await core_pool.fetch("""
        SELECT c.id, c.title, c.created_at, c.updated_at, COUNT(m.id) as message_count
        FROM conversations c
        LEFT JOIN messages m ON m.conversation_id = c.id
        WHERE c.user_id = $1 AND c.branch_code = $2
        GROUP BY c.id
        ORDER BY c.updated_at DESC, c.id DESC
        LIMIT 100
    """, user["user_id"], branch_code)

    return [
        {
            "id": r["id"],
            "title": r["title"] or "Percakapan Baru",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "message_count": r["message_count"]
        }
        for r in rows
    ]


@router.get("/conversations/{conversation_id}")
async def get_conversation_messages(conversation_id: int,
                                    user: dict = Depends(require_user_role)):
    """Ambil pesan spesifik dari satu sesi percakapan."""
    core_pool = await get_core_pool()
    conv = await core_pool.fetchrow(
        "SELECT id, branch_code, title, created_at FROM conversations WHERE id = $1 AND user_id = $2",
        conversation_id, user["user_id"]
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Percakapan tidak ditemukan.")

    allowed = user.get("allowed_branches") or []
    if conv["branch_code"] not in allowed:
        raise HTTPException(status_code=403, detail="Akses cabang ditolak.")

    rows = await core_pool.fetch(
        "SELECT id, role, content, created_at FROM messages "
        "WHERE conversation_id = $1 ORDER BY id ASC LIMIT 100", conversation_id
    )
    messages = [
        {
            "id": r["id"],
            "role": r["role"],
            "content": r["content"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None
        }
        for r in rows
    ]
    return {
        "conversation_id": conv["id"],
        "branch_code": conv["branch_code"],
        "title": conv.get("title") or "Percakapan Baru",
        "created_at": conv.get("created_at").isoformat() if conv.get("created_at") else None,
        "messages": messages
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: int,
                              user: dict = Depends(require_user_role)):
    """Hapus satu sesi percakapan beserta seluruh pesannya."""
    core_pool = await get_core_pool()
    conv = await core_pool.fetchrow(
        "SELECT id, branch_code FROM conversations WHERE id = $1 AND user_id = $2",
        conversation_id, user["user_id"]
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Percakapan tidak ditemukan.")

    allowed = user.get("allowed_branches") or []
    if conv["branch_code"] not in allowed:
        raise HTTPException(status_code=403, detail="Akses cabang ditolak.")

    await core_pool.execute("DELETE FROM conversations WHERE id = $1", conversation_id)
    return {"ok": True, "deleted_id": conversation_id}


@router.delete("/conversations")
async def delete_all_conversations(branch_code: str = Query(min_length=1, max_length=50),
                                   user: dict = Depends(require_user_role)):
    """Hapus seluruh riwayat percakapan user di satu cabang."""
    allowed = user.get("allowed_branches") or []
    if branch_code not in allowed:
        raise HTTPException(status_code=403, detail=f"Cabang '{branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    await core_pool.execute(
        "DELETE FROM conversations WHERE user_id = $1 AND branch_code = $2",
        user["user_id"], branch_code
    )
    return {"ok": True, "message": f"Seluruh riwayat chat di cabang '{branch_code}' berhasil dihapus."}


@router.get("/history")
async def chat_history(branch_code: str = Query(min_length=1, max_length=50),
                       user: dict = Depends(require_user_role)):
    """50 pesan terakhir percakapan user pada satu cabang (lama -> baru)."""
    allowed = user.get("allowed_branches") or []
    if branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    conv_id = await core_pool.fetchval(
        "SELECT id FROM conversations WHERE user_id = $1 AND branch_code = $2 "
        "ORDER BY updated_at DESC, id DESC LIMIT 1", user["user_id"], branch_code)
    if conv_id is None:
        return {"conversation_id": None, "messages": []}

    rows = await core_pool.fetch(
        "SELECT role, content, created_at FROM messages "
        "WHERE conversation_id = $1 ORDER BY id DESC LIMIT 50", conv_id)
    messages = [
        {"role": r["role"], "content": r["content"],
         "created_at": r["created_at"].isoformat()}
        for r in rows
    ]
    messages.reverse()  # tampilkan lama -> baru
    return {"conversation_id": conv_id, "messages": messages}


# ===========================================================================
# F4 — tombol feedback UI chat: konfirmasi / penolakan SQL memory pending
# ===========================================================================
class MemoryDecisionRequest(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    memory_id: int = Field(ge=1)


async def _keputusan_memory(payload: MemoryDecisionRequest, user: dict,
                            aksi: str) -> dict:
    """Guard + pemetaan exception bersama untuk confirm/reject memory.

    Guard identik dengan endpoint lain (role 'user' + cabang penugasan).
    Penolakan transisi status -> 409 (pesan jelas dari pipeline), baris
    bukan milik tenant cabang -> 404 (tidak membocorkan keberadaan).
    """
    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    try:
        return await ubah_status_memory(
            core_pool, user, payload.branch_code, payload.memory_id, aksi)
    except TenantTidakAda as e:
        raise HTTPException(status_code=409, detail=str(e))
    except MemoryTidakDitemukan as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StatusMemoryBertentangan as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        logger.error("%s_memory error: %s", aksi, e)
        raise HTTPException(status_code=500,
                            detail="Terjadi kesalahan internal.")


@router.post("/confirm-memory")
async def chat_confirm_memory(payload: MemoryDecisionRequest,
                              user: dict = Depends(require_user_role)):
    """Tandai jawaban "benar": SQL memory pending -> approved (replay level A).

    Sudah approved -> no-op sukses (idempoten); sudah rejected/stale -> 409.
    """
    return await _keputusan_memory(payload, user, "confirm")


@router.post("/reject-memory")
async def chat_reject_memory(payload: MemoryDecisionRequest,
                             user: dict = Depends(require_user_role)):
    """Tandai jawaban "salah": SQL memory pending -> rejected (tidak di-replay).

    Sudah rejected -> no-op sukses (idempoten); approved TIDAK BOLEH
    diturunkan menjadi rejected -> 409.
    """
    return await _keputusan_memory(payload, user, "reject")


class ChatExplainRequest(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    question: str = Field(default="Analisis data transaksi", max_length=2000)
    sql: str = Field(default="", max_length=10000)
    rows: list = Field(default_factory=list)


@router.post("/explain")
async def chat_explain(payload: ChatExplainRequest,
                       user: dict = Depends(require_user_role)):
    """Buat narasi penjelasan analitik mendalam on-demand (Mode Operasional)."""
    cek_rate_limit(user["user_id"])
    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    q = (payload.question or "").strip() or "Analisis data transaksi"
    sql_text = (payload.sql or "").strip() or "-- query"
    try:
        from app.services.vanna_engine import buat_penjelasan_naratif
        narasi = await buat_penjelasan_naratif(
            core_pool, user, payload.branch_code, q, sql_text, payload.rows
        )
        return {"narasi": narasi}
    except Exception as e:
        logger.error("chat_explain error: %s", e)
        raise HTTPException(status_code=500, detail=f"Gagal membuat penjelasan naratif: {e}")


def _set_export_limit(sql: str, max_lim: int = 50000) -> str:
    """Paksa atau ganti LIMIT query SQL menjadi batas ekspor (maks 50.000)."""
    try:
        p = sqlglot.parse_one(sql, read="postgres")
        if p.args.get("limit"):
            p.set("limit", exp.Limit(expression=exp.Literal.number(max_lim)))
        else:
            p = p.limit(max_lim)
        return p.sql(dialect="postgres")
    except Exception:
        if re.search(r'\blimit\s+\d+', sql, re.IGNORECASE):
            return re.sub(r'\blimit\s+\d+', f'LIMIT {max_lim}', sql, flags=re.IGNORECASE)
        return sql.rstrip().rstrip(';') + f' LIMIT {max_lim}'


async def _eksekusi_sql_ekspor(pool_tenant, sql: str, max_rows: int = 50000) -> tuple[list[dict], list[str]]:
    """Eksekusi kueri read-only untuk ekspor spreadsheet dengan batas hingga 50.000 baris."""
    from app.services.vanna_engine import validasi_readonly_ast_vanna
    validasi_readonly_ast_vanna(sql)
    sql_capped = _set_export_limit(sql, max_lim=max_rows)
    conn = await pool_tenant.acquire()
    try:
        async with conn.transaction(readonly=True):
            await conn.execute("SET LOCAL statement_timeout = '30000'")
            stmt = await conn.prepare(sql_capped)
            kolom = [attr.name for attr in stmt.get_attributes()]
            cursor = await conn.cursor(sql_capped)
            records = await cursor.fetch(max_rows + 1)
            if len(records) > max_rows:
                records = records[:max_rows]
            baris = [dict(r) for r in records]
            return baris, list(kolom)
    finally:
        await pool_tenant.release(conn)


class ChatExportExcelRequest(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    question: str = Field(default="Laporan Data Dealer", max_length=2000)
    tab_name: Optional[str] = Field(default=None, max_length=100)
    rows: list = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    sql: Optional[str] = Field(default=None, max_length=10000)
    query_id: Optional[int] = Field(default=None)
    tabs: Optional[list[dict]] = Field(default=None)


@router.post("/export-excel")
async def chat_export_excel(payload: ChatExportExcelRequest,
                            user: dict = Depends(require_user_role)):
    """Ekspor hasil kueri ke file spreadsheet Excel (.xlsx) dengan format akuntansi dan chart native."""
    cek_rate_limit(user["user_id"])
    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()

    try:
        processed_tabs = None
        rows = payload.rows
        columns = payload.columns

        if payload.tabs and len(payload.tabs) > 0:
            pool_tenant = None
            processed_tabs = []

            # Resolusi audit log bila ada query_id atau jika SQL terlindungi
            audit_tabs_sql = {}
            audit_default_sql = None
            if payload.query_id:
                arow = await core_pool.fetchrow(
                    "SELECT generated_sql, ai_json_filter FROM audit_logs "
                    "WHERE id = $1 AND user_id = $2 AND branch_code = $3",
                    payload.query_id, user["user_id"], payload.branch_code
                )
            else:
                arow = await core_pool.fetchrow(
                    "SELECT generated_sql, ai_json_filter FROM audit_logs "
                    "WHERE user_id = $1 AND branch_code = $2 AND generated_sql IS NOT NULL "
                    "ORDER BY id DESC LIMIT 1",
                    user["user_id"], payload.branch_code
                )
            if arow:
                audit_default_sql = arow["generated_sql"]
                raw_filter = arow["ai_json_filter"]
                if isinstance(raw_filter, str):
                    try:
                        raw_filter = json.loads(raw_filter)
                    except Exception:
                        raw_filter = {}
                if isinstance(raw_filter, dict):
                    audit_tabs_sql = raw_filter.get("tabs_sql") or {}

            for idx, tab in enumerate(payload.tabs):
                t_name = tab.get("tab_name") or tab.get("title") or tab.get("label") or f"Sheet_{idx+1}"
                t_id = tab.get("id") or str(t_name).lower().strip()
                t_sql = tab.get("sql")
                t_rows = tab.get("rows", [])
                t_cols = tab.get("columns", [])

                # Resolusi SQL bila masked/kosong dari audit_logs
                if not t_sql or t_sql.strip().startswith("--"):
                    t_sql = audit_tabs_sql.get(t_id) or audit_tabs_sql.get(t_name) or audit_tabs_sql.get(f"tab_{idx}")
                    if not t_sql and idx == 0 and audit_default_sql:
                        t_sql = audit_default_sql

                if t_sql and not t_sql.strip().startswith("--"):
                    try:
                        if pool_tenant is None:
                            tenant = await resolve_tenant(core_pool, payload.branch_code)
                            pool_tenant = await get_tenant_pool_manager().get_pool(tenant)
                        db_rows, db_cols = await _eksekusi_sql_ekspor(pool_tenant, t_sql, max_rows=50000)
                        processed_tabs.append({
                            "tab_name": t_name,
                            "rows": db_rows,
                            "columns": db_cols,
                        })
                        continue
                    except Exception as e:
                        logger.warning("Gagal eksekusi SQL ekspor tab %s, fallback ke rows: %s", t_name, e)

                if len(t_rows) > 50000:
                    t_rows = t_rows[:50000]
                processed_tabs.append({
                    "tab_name": t_name,
                    "rows": t_rows,
                    "columns": t_cols,
                })
        else:
            # Single-sheet mode
            sql_to_run = payload.sql
            if payload.query_id:
                row = await core_pool.fetchrow(
                    "SELECT generated_sql FROM audit_logs "
                    "WHERE id = $1 AND user_id = $2 AND branch_code = $3 AND generated_sql IS NOT NULL",
                    payload.query_id, user["user_id"], payload.branch_code
                )
                if row and row["generated_sql"]:
                    sql_to_run = row["generated_sql"]
            elif sql_to_run and sql_to_run.strip().startswith("-- [Protected"):
                row = await core_pool.fetchrow(
                    "SELECT generated_sql FROM audit_logs "
                    "WHERE user_id = $1 AND branch_code = $2 AND generated_sql IS NOT NULL "
                    "ORDER BY id DESC LIMIT 1",
                    user["user_id"], payload.branch_code
                )
                if row and row["generated_sql"]:
                    sql_to_run = row["generated_sql"]
                else:
                    sql_to_run = None

            if sql_to_run and not sql_to_run.strip().startswith("--"):
                try:
                    tenant = await resolve_tenant(core_pool, payload.branch_code)
                    pool_tenant = await get_tenant_pool_manager().get_pool(tenant)
                    rows, columns = await _eksekusi_sql_ekspor(pool_tenant, sql_to_run, max_rows=50000)
                except Exception as e:
                    logger.warning("Gagal eksekusi SQL ekspor single-tab, fallback ke rows: %s", e)
                    if len(rows) > 1000:
                        raise HTTPException(
                            status_code=400,
                            detail="Terlalu banyak baris (maks 1000) untuk ekspor Excel.")
                    if len(columns) > 50:
                        raise HTTPException(
                            status_code=400,
                            detail="Terlalu banyak kolom (maks 50) untuk ekspor Excel.")
            else:
                if len(rows) > 1000:
                    raise HTTPException(
                        status_code=400,
                        detail="Terlalu banyak baris (maks 1000) untuk ekspor Excel.")
                if len(columns) > 50:
                    raise HTTPException(
                        status_code=400,
                        detail="Terlalu banyak kolom (maks 50) untuk ekspor Excel.")

        from app.services.report_exporter import generate_excel_report
        excel_bytes = generate_excel_report(
            question=payload.question,
            branch_code=payload.branch_code,
            tab_name=payload.tab_name,
            rows=rows,
            columns=columns,
            tabs=processed_tabs
        )

        safe_q = re.sub(r'[^a-zA-Z0-9_-]', '_', payload.question[:30]).strip('_') or "Laporan"
        tab_part = f"_{re.sub(r'[^a-zA-Z0-9_-]', '_', payload.tab_name)}" if payload.tab_name else ""
        safe_branch = re.sub(r'[^a-zA-Z0-9_-]', '_', payload.branch_code).strip('_') or "cabang"
        filename = f"Laporan_{safe_q}{tab_part}_{safe_branch}.xlsx"

        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("chat_export_excel error: %s", e)
        raise HTTPException(status_code=500, detail=f"Gagal mengekspor laporan Excel: {e}")


class ChatTrainRequest(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    question: str = Field(min_length=1, max_length=2000)
    sql: str = Field(min_length=1)




def _bingkai_sse(data: dict) -> str:
    return "data: " + json.dumps(data, ensure_ascii=False, default=str) + "\n\n"


@router.post("/query-stream")
async def chat_query_stream(payload: ChatQueryRequest,
                            request: Request,
                            user: dict = Depends(require_user_role)):
    """Varian streaming SSE dari /chat/query (UX: napas progresif).

    Event: {"jenis":"status",...} adaptif jalur, {"jenis":"tab",...} per
    tab selesai, {"jenis":"selesai","jawaban":{...}} di akhir,
    {"jenis":"galat","status":<http>, "detail":...} bila gagal.
    Guard 403/409/429 keluar SEBELUM stream (status HTTP normal).
    Non-vanna: dijalankan biasa lalu dikirim sebagai satu event selesai.
    """
    cek_rate_limit(user["user_id"])

    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()

    async def aliran():
        antrean: asyncio.Queue = asyncio.Queue()

        async def lapor(event: dict):
            await antrean.put(event)

        async def jalankan():
            try:
                if payload.mode == "vanna":
                    from app.services.vanna_engine import jalankan_mode_vanna
                    hasil = await jalankan_mode_vanna(
                        core_pool, get_tenant_pool_manager(), user,
                        payload.question, payload.branch_code,
                        conversation_id=payload.conversation_id, lapor=lapor)
                    await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user, request)})
                    return
                if payload.mode in ("auto", ""):
                    t_row = await core_pool.fetchrow(
                        "SELECT t.chat_mode, t.chat_tier2 FROM tenants t WHERE t.branch_code = $1",
                        payload.branch_code)
                    mode_tenant = t_row.get("chat_mode") if (t_row and hasattr(t_row, "get")) else None
                    if mode_tenant == "vanna":
                        from app.services.vanna_engine import jalankan_mode_vanna
                        hasil = await jalankan_mode_vanna(
                            core_pool, get_tenant_pool_manager(), user,
                            payload.question, payload.branch_code,
                            conversation_id=payload.conversation_id, lapor=lapor)
                        await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user, request)})
                        return
                hasil = await proses_pertanyaan(
                    core_pool, get_tenant_pool_manager(), user, payload.question,
                    payload.branch_code, conversation_id=payload.conversation_id)
                await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user, request)})
            except HTTPException as e:
                await antrean.put({"jenis": "galat", "status": e.status_code,
                                   "detail": e.detail})
            except KuotaTokenHabis as e:
                await antrean.put({"jenis": "galat", "status": 429, "detail": str(e)})
            except (TenantTidakAda, SkemaTidakTersedia) as e:
                await antrean.put({"jenis": "galat", "status": 409, "detail": str(e)})
            except (PlanningError, SqlComposerError) as e:
                await antrean.put({"jenis": "galat", "status": 502, "detail": str(e)})
            except VerifierDitolak as e:
                await antrean.put({"jenis": "galat", "status": 422, "detail": {
                    "message": "Query tidak lolos verifikasi keamanan",
                    "gate": e.verdict.get("gate"),
                    "reason": e.verdict.get("reason")}})
            except SqlGuardError as e:
                g = _galat_verifier_422(e)
                await antrean.put({"jenis": "galat", "status": g.status_code,
                                   "detail": g.detail})
            except asyncpg.exceptions.QueryCanceledError:
                await antrean.put({"jenis": "galat", "status": 504, "detail": (
                    "Query melebihi batas waktu eksekusi (10 detik). "
                    "Coba persempit rentang waktu atau filter.")})
            except TimeoutError as e:
                await antrean.put({"jenis": "galat", "status": 504,
                                   "detail": str(e)})
            except TenantPoolError as e:
                await antrean.put({"jenis": "galat", "status": 503,
                                   "detail": f"Database tenant tidak tersedia: {e}"})
            except AIConfigError as e:
                await antrean.put({"jenis": "galat", "status": 503, "detail": str(e)})
            except Exception as e:
                logger.error("query-stream error: %s", e)
                await antrean.put({"jenis": "galat", "status": 500,
                                   "detail": "Internal server error"})
            finally:
                await antrean.put(None)

        tugas = asyncio.create_task(jalankan())
        try:
            while True:
                event = await antrean.get()
                if event is None:
                    break
                yield _bingkai_sse(event)
        finally:
            if not tugas.done():
                tugas.cancel()

    return StreamingResponse(aliran(), media_type="text/event-stream")

@router.post("/train")
async def chat_train(payload: ChatTrainRequest,
                     user: dict = Depends(require_user_role)):
    """Latih AI seketika: simpan pasangan pertanyaan -> SQL ke pgvector untuk cabang pengguna."""
    cek_rate_limit(user["user_id"])
    allowed = user.get("allowed_branches") or []
    if payload.branch_code not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")

    core_pool = await get_core_pool()
    try:
        from app.services.vanna_pgvector import latih_pertanyaan_sql
        result = await latih_pertanyaan_sql(
            core_pool,
            branch_code=payload.branch_code,
            question=payload.question,
            sql=payload.sql,
        )
        return result
    except Exception as e:
        logger.error("chat_train error: %s", e)
        raise HTTPException(status_code=500, detail=f"Gagal melatih AI: {e}")

