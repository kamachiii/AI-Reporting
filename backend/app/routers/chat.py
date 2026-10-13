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
import anyio
import json
import logging
import time
from collections import defaultdict, deque

import re
from typing import Optional

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, Response, Request
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.database import get_core_pool
from app.core.security import require_admin_role, require_user_role
from app.services.chat_pipeline import (
    KuotaTokenHabis, MemoryTidakDitemukan, SkemaTidakTersedia,
    StatusMemoryBertentangan, TenantTidakAda, VerifierDitolak,
    proses_pertanyaan, resolve_tenant, ubah_status_memory)
from app.services.query_planner import AIConfigError, PlanningError
from app.services.query_executor import ExecutorError, verify_and_execute
from app.services.sql_composer import SqlComposerError
from app.services.sql_guard import SqlGuardError
from app.services.knowledge_base import KnowledgeBaseUnavailable
from app.services.vanna_conversation_store import NativeContextUnavailable, NativeContextConflict
from app.services.conversation_intent import VannaOutputError
from app.services.tenant_pool import TenantPoolError, get_tenant_pool_manager
from app.services.chat_deadline import (
    ChatRequestTimeout, ChatClientDisconnected, ChatCleanupError, run_chat_operation, request_state)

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


# HIGH-5 (T-2): pemetaan gate + penanda reason verifier -> bahasa awam +
# saran konkret. Gate/reason mentah TIDAK boleh dirender ke user; hanya
# tersedia lewat debug_detail (dipakai tombol "Detail Teknis"/admin panel).
# Urutan penting: entri pertama yang cocok menang. Marker "" = semua reason.
_PETA_PESAN_VERIFIER: tuple[tuple[str, str, str], ...] = (
    ("profil", "regexp",
     "Sistem belum bisa memakai pencocokan pola lanjutan. "
     "Coba: 'data servis berkala 5.000 KM 2024'."),
    ("profil", "similar",
     "Sistem belum bisa memakai pencocokan pola lanjutan. "
     "Coba: 'data servis berkala 5.000 KM 2024'."),
    ("whitelist", "kolom",
     "Pertanyaan menyebut kolom yang tidak tersedia di data cabang. "
     "Coba sebut metrik lain: 'penjualan unit' atau 'omzet servis'."),
    ("budget", "",
     "Pertanyaan terlalu kompleks untuk dijawab sekaligus. "
     "Coba pecah menjadi beberapa pertanyaan yang lebih sederhana."),
    ("intent", "dimensi",
     "Sistem belum berhasil menjaga rincian yang Anda minta. Hasil satu total "
     "tidak ditampilkan sebagai pengganti. Jika kendala berulang, administrator "
     "perlu memeriksa pemetaan dimensi pada data cabang."),
    ("intent", "",
     "Sistem belum berhasil memastikan rincian dan periode hasil sesuai "
     "permintaan. Hasil yang belum terverifikasi tidak ditampilkan."),
)

_PESAN_VERIFIER_DEFAULT = (
    "Pertanyaan ini belum bisa dijawab otomatis karena sistem keamanan "
    "menolak cara pengambilan datanya. Coba ubah kalimat pertanyaan atau "
    "sebut metrik lain.")


def _pesan_verifier_humanis(gate: str | None, reason: str | None) -> str:
    """HIGH-5 (T-2): ubah (gate, reason) teknis jadi pesan awam + saran."""
    g = (gate or "").strip().lower()
    r = (reason or "").lower()
    for gate_cocok, marker, pesan in _PETA_PESAN_VERIFIER:
        if g == gate_cocok and (not marker or marker in r):
            return pesan
    return _PESAN_VERIFIER_DEFAULT


def _detail_verifier_422(gate: str | None, reason: str | None) -> dict:
    """Detail 422: pesan humanized untuk user + debug_detail untuk admin.

    `gate`/`reason` mentah tetap disertakan demi kompatibilitas klien lama,
    tetapi UI user HANYA merender `message` (HIGH-5/T-2).
    """
    return {
        "message": _pesan_verifier_humanis(gate, reason),
        "debug_detail": {"gate": gate, "reason": reason},
        "gate": gate,
        "reason": reason,
    }


def _galat_verifier_422(exc: SqlGuardError, user=None) -> HTTPException:
    """SqlGuardError jalur vanna -> 422 {message humanized, debug_detail}.

    Format pesan "verifier menolak (gate X): Y" diurai agar UI user menerima
    pesan awam (bukan jargon gate/reason), sementara admin bisa membuka
    debug_detail. Bukan 500 generik (insiden: penolakan pasca-enforcement
    Fase B).
    """
    pesan = str(exc)
    gate, reason = None, pesan
    m = re.search(r"gate\s+([^)]+)\):\s*(.*)$", pesan)
    if m:
        gate, reason = m.group(1).strip(), m.group(2).strip()
    from app.services.query_failure import from_exception,public_failure,redact
    identity=from_exception(exc,code='query_check_failed')
    public=public_failure(identity,admin=(user or {}).get('role')=='admin')
    return HTTPException(status_code=422,detail={'message':public['safe_reason'],'failure':public,
        'gate':gate,'reason':public['safe_reason'],
        **({'debug_detail':redact({'gate':gate,'reason':reason})} if (user or {}).get('role')=='admin' else {})})


# Penanda SQL yang disembunyikan — TIDAK boleh berupa SQL valid yang bisa
# disalahartikan sebagai kueri nyata. Sengaja bukan komentar "-- ..." supaya
# klien tidak bisa membedakan "SQL disensor" dari "SQL berkomentar".
SQL_DISEMBUNYIKAN = "(SQL tidak ditampilkan untuk role Anda)"


def sql_boleh_dilihat(user: dict | None) -> bool:
    """Apakah role user ini boleh menerima raw SQL di respons? (HIGH-1)

    DIPUTUSKAN DI SERVER MURNI BERDASARKAN ROLE dari JWT yang sudah
    diverifikasi ulang ke DB (require_*_role). User-Agent / Origin /
    Sec-Fetch-* TIDAK dipakai sama sekali.

    Sebelumnya masking memakai UA-sniffing ("mozilla"/origin/sec-fetch), jadi
    klien non-browser (curl) menerima SQL utuh — kontrol keamanan yang semu.
    Sekarang: role anggota SQL_VISIBLE_ROLES (env, default "admin") -> boleh;
    selain itu -> disensor (default-deny).

    Fail-closed: konfigurasi kosong/tak valid = tidak ada yang boleh lihat.
    """
    role = (user or {}).get("role")
    if not role:
        return False
    daftar = {r.strip() for r in (settings.sql_visible_roles or "").split(",") if r.strip()}
    return role in daftar


def _failure_payload(exc, detail, user=None):
    from app.services.query_failure import from_exception,public_failure
    code=('provider_failure' if isinstance(exc,AIConfigError) else
          'generation_failure' if isinstance(exc,VannaOutputError) else
          'query_check_failed' if isinstance(exc,SqlGuardError) else
          'preflight_unavailable' if isinstance(exc,TenantPoolError) else None)
    identity=from_exception(exc,code=code)
    evidence=getattr(exc,'failure_evidence',None) or {}
    if type(evidence.get('audit_id')) is int:identity={**identity,'audit_id':evidence['audit_id']}
    safe=public_failure(identity,admin=(user or {}).get('role')=='admin')
    detail=({'message':safe['safe_reason'],'failure':safe,'gate':detail.get('gate'),
             'reason':safe['safe_reason']} if isinstance(detail,dict) else safe['safe_reason'])
    return {'detail':detail,'failure':safe,
            **({'conversation_id':getattr(exc,'conversation_id')} if type(getattr(exc,'conversation_id',None)) is int else {})}

def _failure_response(exc, status: int, detail, user=None):
    from app.services.query_failure import http_status
    payload=_failure_payload(exc,detail,user)
    return JSONResponse(status_code=http_status(payload.get('failure'),status),content=payload)


def _mask_sql_if_needed(response: dict, user: dict) -> dict:
    """Sensor raw SQL pada payload respons bila role user tidak berhak (HIGH-1).

    Args:
        response: payload respons chat (kunci opsional sql / tabs).
        user: payload user terverifikasi; hanya kunci role yang dipakai.

    Returns:
        Salinan payload dengan sql (dan tabs[*].sql) diganti penanda bila role
        tidak ada di SQL_VISIBLE_ROLES; selain itu apa adanya.
    """
    if not isinstance(response, dict):
        return response
    # Bukti lengkap disimpan server untuk AI lanjutan, bukan payload UI.
    # Termasuk SQL internal yang tidak boleh melewati kebijakan role.
    response = dict(response)
    # Upgrade optional presentation metadata for legacy history before masking
    # SQL. Historical rows stay unchanged, and no query is replayed.
    from app.services.result_semantics import result_column_metadata
    def presentation(item):
        if not isinstance(item,dict):return item
        copy=dict(item)
        from app.services.query_failure import public_failure
        for field in ('failure','failure_context'):
            if isinstance(copy.get(field),dict):
                clean=public_failure(copy[field],admin=user.get('role')=='admin')
                copy[field]=clean or {k:copy[field][k] for k in ('version','stage','safe_reason','audit_id','completed') if k in copy[field]}
        if copy.get('sql') and copy.get('columns'):
            from app.services.vanna_context import ranking_context
            spec=copy.get('request_context') or {}
            ranking=spec.get('ranking') or ranking_context(copy.get('query_context') or copy.get('question') or '')
            copy['column_metadata']=result_column_metadata(copy['sql'],copy['columns'],request_spec=spec,
                question=copy.get('query_context') or copy.get('question') or '')
            candidate=next((name for name,info in copy['column_metadata'].items() if info.get('primary')),None)
            copy['result_metadata']={'primary_metric':candidate,'dimensions':spec.get('dimensions',[]),
                'periods':spec.get('periods',[]),'ranking':ranking,
                'comparison_periods':[str(year) for year in (spec.get('comparison_periods') or [])
                                      if re.fullmatch(r'20\d{2}',str(year))] if isinstance(spec.get('comparison_periods'),list) else [],
                'complete':not (copy.get('truncated') or copy.get('is_partial')) and copy.get('row_count',len(copy.get('rows',[])))==len(copy.get('rows',[])),
                'coverage':'selected_groups' if ranking.get('count') and not ranking.get('include_other') else 'returned_scope'}
            from app.services.public_result_scope import public_result_scope
            copy['result_metadata']['scope'] = public_result_scope(spec, copy['sql'])
        elif isinstance(copy.get('result_context'),dict):
            # Explanations have no new table. Follow-ups refer to the owned
            # result being explained, not just a year in the latest question.
            from app.services.public_result_scope import public_result_scope
            from app.services.vanna_context import request_context
            referenced=copy['result_context'].get('tabs') or []
            scopes=[public_result_scope(request_context(t.get('scope') or '',t.get('scope') or ''),t.get('sql') or '')
                    for t in referenced if isinstance(t,dict)]
            copy['result_metadata']={**(copy.get('result_metadata') or {}),'scopes':scopes,
                                     **({'scope':scopes[0]} if len(scopes)==1 else {})}
        return copy
    response=presentation(response)
    if isinstance(response.get('tabs'),list):response['tabs']=[presentation(t) for t in response['tabs']]
    response.pop("result_context", None)
    response.pop("request_context", None)
    response.pop("pending_clarification", None)
    if isinstance(response.get("tabs"), list):
        response["tabs"] = [{k: v for k, v in t.items() if k != "request_context"}
                            if isinstance(t, dict) else t for t in response["tabs"]]
    if sql_boleh_dilihat(user):
        return response

    res = dict(response)
    if res.get("sql"):
        res["sql"] = SQL_DISEMBUNYIKAN
    if isinstance(res.get("tabs"), list):
        tabs_baru = []
        for t in res["tabs"]:
            if isinstance(t, dict):
                t_copy = dict(t)
                if t_copy.get("sql"):
                    t_copy["sql"] = SQL_DISEMBUNYIKAN
                tabs_baru.append(t_copy)
            else:
                tabs_baru.append(t)
        res["tabs"] = tabs_baru
    return res


def _public_message_content(role: str, content: str, user: dict) -> str:
    if role != "assistant":
        return content
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        return content
    if not isinstance(data, dict):
        return content
    return json.dumps(_mask_sql_if_needed(data, user), ensure_ascii=False)


async def _chat_query_impl(payload: ChatQueryRequest,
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
                core_pool, get_tenant_pool_manager(), {**user, "_use_vanna_sdk": True}, payload.question,
                payload.branch_code, conversation_id=payload.conversation_id)
            return _mask_sql_if_needed(raw_res, user)

        if payload.mode in ("auto", ""):
            t_row = await core_pool.fetchrow(
                "SELECT t.chat_mode, t.chat_tier2 FROM tenants t WHERE t.branch_code = $1",
                payload.branch_code
            )
            mode_tenant = t_row.get("chat_mode") if (t_row and hasattr(t_row, "get")) else None
            if mode_tenant == "vanna":
                from app.services.vanna_engine import jalankan_mode_vanna
                raw_res = await jalankan_mode_vanna(
                    core_pool, get_tenant_pool_manager(), {**user, "_use_vanna_sdk": True}, payload.question,
                    payload.branch_code, conversation_id=payload.conversation_id)
                return _mask_sql_if_needed(raw_res, user)

        raw_res = await proses_pertanyaan(
            core_pool, get_tenant_pool_manager(), user, payload.question,
            payload.branch_code, conversation_id=payload.conversation_id)
        return _mask_sql_if_needed(raw_res, user)
    except KuotaTokenHabis as e:
        raise HTTPException(status_code=429, detail=str(e))
    except TenantTidakAda as e:
        raise HTTPException(status_code=409, detail=str(e))
    except SkemaTidakTersedia as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TenantPoolError as e:
        logger.exception("chat_query tenant pool error: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Database tenant tidak tersedia. Silakan coba lagi.")
    except PermissionError as e:
        return _failure_response(e,403,'Percakapan tidak tersedia untuk pengguna/cabang.')
    except NativeContextConflict as e:
        return _failure_response(e,409,str(e))
    except (KnowledgeBaseUnavailable,NativeContextUnavailable) as e:
        return _failure_response(e,503,'Konteks atau metadata chat tidak tersedia. Permintaan belum dapat diselesaikan.')
    except AIConfigError as e:
        return _failure_response(e,503,str(e))
    except VannaOutputError as e:
        logger.error("chat_query Vanna output error: %s", e)
        return _failure_response(e,502,
            "Vanna belum berhasil menghasilkan jawaban yang sesuai. Silakan coba lagi.")
    except PlanningError as e:
        logger.exception("chat_query planning error: %s", e)
        raise HTTPException(
            status_code=502,
            detail="Perencana AI gagal. Silakan coba lagi.")
    except SqlComposerError as e:
        logger.exception("chat_query compose error: %s", e)
        raise HTTPException(
            status_code=502,
            detail="Perencana AI gagal menyusun query. Silakan coba lagi.")
    except VerifierDitolak as e:
        # HIGH-5/T-2: pesan awam ke user; gate/reason mentah hanya di
        # debug_detail (dibuka admin lewat "Detail Teknis").
        return _failure_response(e,422,_detail_verifier_422(e.verdict.get('gate'),e.verdict.get('reason')),user)
    except SqlGuardError as e:
        # Jalur vanna pasca-enforcement Fase B: penolakan verifier WAJIB
        # 422 beralasan (dipakai pesanErrorChat), bukan 500 generik.
        failure=_galat_verifier_422(e)
        return _failure_response(e,failure.status_code,failure.detail,user)
    except TimeoutError as e:
        return _failure_response(e,504,str(e))
    except asyncpg.exceptions.QueryCanceledError as e:
        from app.services.query_failure import from_postgres
        e.failure_info=from_postgres(e,sql_executed=True)
        return _failure_response(e,504,'Query dibatalkan.',user)
    except ExecutorError as e:
        logger.error("chat_query executor invariant: %s", e)
        raise HTTPException(status_code=500,
                            detail="Kesalahan internal executor.")
    except Exception as e:
        logger.error("chat_query error: %s", e)
        return _failure_response(e,500,"Terjadi kesalahan internal.")


async def _with_chat_budget(operation, core_pool, payload, user, request=None):
    state={};token=request_state.set(state);started=time.perf_counter()
    try:
        return await run_chat_operation(operation,timeout_seconds=settings.chat_request_timeout_seconds,request=request)
    except (ChatRequestTimeout, ChatClientDisconnected, ChatCleanupError, asyncio.CancelledError) as error:
        spec=state.get('request_context')
        from app.services.query_failure import from_exception
        error.failure_info={**from_exception(error,code='request_cancelled' if isinstance(error,asyncio.CancelledError) else None,
            sql_executed=state.get('sql_executed')),'cancelled':True,'cleanup_completed':not isinstance(error,ChatCleanupError)}
        from app.services.chat_pipeline import tulis_audit
        audit_id=await tulis_audit(core_pool,user_id=user['user_id'],branch_code=payload.branch_code,
            prompt_text=payload.question,generated_sql=None,status='error',
            error_message='chat_request_timeout' if isinstance(error,ChatRequestTimeout) else 'chat_request_cancelled',
            execution_time_ms=round((time.perf_counter()-started)*1000),
            ai_json_filter={'mode':'chat_request_budget','category':'request_timeout' if isinstance(error,ChatRequestTimeout) else 'request_cancelled',
                            'request_context':spec,'timeout_seconds':settings.chat_request_timeout_seconds,
                            'failure':error.failure_info},atomic_id=True)
        error.failure_evidence={**error.failure_info,**({'audit_id':audit_id} if type(audit_id) is int else {})}
        if spec:
            from app.services.vanna_engine import _simpan_konteks_gagal_vanna
            await _simpan_konteks_gagal_vanna(core_pool,payload.conversation_id,payload.question,spec,error,
                user=user,branch_code=payload.branch_code)
        raise
    finally:
        request_state.reset(token)


@router.get('/runtime-config')
async def chat_runtime_config(user: dict = Depends(require_user_role)):
    """Public timing contract for the authenticated chat client, no secrets."""
    return {'request_timeout_seconds':settings.chat_request_timeout_seconds,
            'client_timeout_seconds':settings.chat_request_timeout_seconds+30,
            'answer_checks_enabled':settings.vanna_answer_checks_enabled,
            'sql_security_checks_enabled':True,
            'native_context_enabled':settings.vanna_native_context_enabled}


@router.post('/query')
async def chat_query(payload: ChatQueryRequest,user: dict = Depends(require_user_role),request: Request = None):
    if payload.branch_code not in (user.get('allowed_branches') or []):
        raise HTTPException(403,detail=f"Cabang '{payload.branch_code}' bukan penugasan Anda.")
    core_pool=await get_core_pool()
    try:
        return await _with_chat_budget(_chat_query_impl(payload,user),core_pool,payload,user,request)
    except ChatRequestTimeout as error:
        return _failure_response(error,504,str(error))
    except ChatCleanupError as error:
        return _failure_response(error,500,str(error),user)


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
                                    before_id: Optional[int] = Query(default=None, ge=1),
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
        "WHERE conversation_id = $1 AND ($2::bigint IS NULL OR id < $2) ORDER BY id DESC LIMIT 51", conversation_id, before_id
    )
    has_more=len(rows)>50
    rows=list(reversed(rows[:50]))
    messages = [
        {
            "id": r["id"],
            "role": r["role"],
            "content": _public_message_content(r["role"], r["content"], user),
            "created_at": r["created_at"].isoformat() if r["created_at"] else None
        }
        for r in rows
    ]
    return {
        "conversation_id": conv["id"],
        "branch_code": conv["branch_code"],
        "title": conv.get("title") or "Percakapan Baru",
        "created_at": conv.get("created_at").isoformat() if conv.get("created_at") else None,
        "messages": messages,
        "has_more": has_more,
        "next_before_id": rows[0]['id'] if has_more and rows else None,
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
        {"role": r["role"], "content": _public_message_content(r["role"], r["content"], user),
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
        # MEDIUM-1: detail penuh (termasuk exception) HANYA ke log server.
        # Respons ke klien wajib generik agar path file / struktur DB / versi
        # library tidak terpakai untuk rekonesans.
        logger.exception("chat_explain error: %s", e)
        raise HTTPException(
            status_code=500,
            detail="Gagal membuat penjelasan naratif. Silakan coba lagi.")


async def _konteks_ekspor(core_pool, branch_code: str, user: dict):
    """Siapkan (pool tenant, skema efektif role, tabel terlarang) untuk ekspor.

    Memakai resolusi skema yang SAMA dengan /chat/query (vanna_engine
    `_sc_berperan`), sehingga ekspor tunduk pada whitelist tabel, kolom yang
    dikecualikan role, dan `tabel_dilarang` dari knowledge base — bukan cuma
    cek AST dangkal. Konfigurasi role rusak -> SqlGuardError (fail-closed).
    """
    from app.services.vanna_engine import _sc_berperan

    tenant = await resolve_tenant(core_pool, branch_code)
    sc, kb_forbidden, _, _, _ = await _sc_berperan(core_pool, tenant, user)
    pool_tenant = await get_tenant_pool_manager().get_pool(tenant)
    return pool_tenant, sc, kb_forbidden


def _norm_sql(sql: str) -> str:
    """Normalisasi SQL untuk pembandingan (spasi + titik-koma akhir)."""
    return re.sub(r"\s+", " ", (sql or "").strip()).rstrip(";").strip().lower()


def _sql_body_asing(sql, sql_tersimpan: set) -> str | None:
    """SQL body yang TIDAK dikenal (bukan salah satu SQL tersimpan) -> kandidat serangan.

    Frontend mengirim SQL yang sudah di-mask untuk browser non-admin
    (SQL_DISEMBUNYIKAN) atau string kosong; keduanya bukan SQL dan
    dilewati. SQL body yang IDENTIK dengan SQL tersimpan di audit_logs juga
    dilewati (itu memang kueri sah yang baru dieksekusi, sudah terverifikasi
    saat /chat/query — memverifikasi ulang hanya berisiko false-negative
    karena budget jalur fanout berbeda).

    Yang tersisa = SQL asing yang tidak pernah lewat pipeline -> diverifikasi
    dan ditolak bila melanggar whitelist (defense-in-depth).
    """
    if not sql or not isinstance(sql, str):
        return None
    s = sql.strip()
    if not s or s == SQL_DISEMBUNYIKAN or s.startswith("--"):
        return None
    if _norm_sql(s) in sql_tersimpan:
        return None
    return s


async def _tolak_sql_body_tidak_sah(sql, sc, kb_forbidden) -> None:
    """Verifikasi SQL body yang asing; gagal -> SqlGuardError (422)."""
    from app.services.sql_guard import verify_sql

    verdict = verify_sql(sql, sc, kb_forbidden=kb_forbidden)
    if not verdict["ok"]:
        error=SqlGuardError(
            f"verifier menolak (gate {verdict.get('gate')}): "
            f"{verdict.get('reason')}")
        error.verification_failure=verdict
        raise error


async def _eksekusi_sql_ekspor(pool_tenant, sql: str, sc: dict = None,
                               kb_forbidden=None,
                               max_rows: int = settings.query_row_cap
                               ) -> tuple[list[dict], list[str]]:
    """Eksekusi SQL ekspor HANYA lewat gerbang verifier #1-#6.

    Menutup CRITICAL-1: sebelumnya jalur ini memanggil
    `validasi_readonly_ast_vanna` + `_set_export_limit` — keduanya tanpa
    whitelist tabel/kolom, tanpa budget, dan menaikkan LIMIT 500 -> 50.000,
    sehingga satu request role 'user' bisa membaca pg_shadow / tabel di luar
    skema. Sekarang jalur ini memakai `verify_and_execute` yang sama dengan
    /chat/query: whitelist objek, profil fitur, budget, EXPLAIN, lalu eksekusi
    READ ONLY dengan cap baris (default QUERY_ROW_CAP=500) dan LIMIT 500 yang
    dipaksa verifier (tidak ada lagi penaikan cap).

    Verdict verifier gagal -> SqlGuardError (fail-closed; pemanggil memetakan
    ke HTTP 422 dan TIDAK boleh menelan exception ini jadi fallback data).

    TODO(future work, keputusan owner 2026-09-21 — opsi "a: terima cap 500"):
        Ekspor dibatasi 500 baris karena memakai QUERY_ROW_CAP yang sama dengan
        /chat/query. Bila kelak dibutuhkan ekspor besar (buku besar penuh), JANGAN
        mengembalikan trik penaikan LIMIT seperti _set_export_limit yang lama.
        Implementasi yang benar: jalur "budget eksplisit" — endpoint terpisah
        dengan budget verifier khusus (mis. kedalaman_ast/join/CTE diperlonggar),
        row_cap eksplisit sebagai parameter teraudit, pagination/keyset per
        potongan, plus audit log yang mencatat alasan ekspor besar. Wajib tetap
        lewat verify_and_execute (#1-#6).
    """
    if not isinstance(sc, dict) or "tables" not in sc:
        raise SqlGuardError(
            "skema tenant tidak tersedia — ekspor ditolak (fail-closed)")

    hasil = await verify_and_execute(
        pool_tenant, sql, sc, params=None,
        kb_forbidden=kb_forbidden, row_cap=max_rows)
    if not hasil["verdict"]["ok"]:
        error=SqlGuardError(
            f"verifier menolak (gate {hasil['verdict'].get('gate')}): "
            f"{hasil['verdict'].get('reason')}")
        error.verification_failure=hasil['verdict']
        raise error

    result = hasil["result"] or {}
    kolom = list(result.get("columns") or [])
    baris: list[dict] = []
    for r in result.get("rows") or []:
        baris.append(r if isinstance(r, dict) else dict(zip(kolom, r)))
    return baris, kolom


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
        export_metadata = {}
        from app.services.result_semantics import result_column_metadata
        rows = payload.rows
        columns = payload.columns

        # Catatan cap: ekspor dibatasi QUERY_ROW_CAP (500) — keputusan owner
        # 2026-09-21 (opsi "a"). Ekspor besar = future work "budget eksplisit"
        # (lihat TODO di _eksekusi_sql_ekspor).
        #
        # --- Sumber SQL ekspor: HANYA audit_logs milik user ini (CRITICAL-1) ---
        # Body request TIDAK dipakai sebagai sumber SQL. SQL yang diekspor sudah
        # diverifikasi & dieksekusi saat /chat/query; menerima SQL baru dari body
        # membuka celah "inject di menit terakhir" (yang sebelumnya dieksekusi
        # jalur ekspor tanpa verifier).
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

        audit_default_sql = arow["generated_sql"] if arow else None
        audit_tabs_sql = {}
        if arow:
            raw_filter = arow["ai_json_filter"]
            if isinstance(raw_filter, str):
                try:
                    raw_filter = json.loads(raw_filter)
                except Exception:
                    raw_filter = {}
            if isinstance(raw_filter, dict):
                audit_tabs_sql = raw_filter.get("tabs_sql") or {}

        # Konteks tenant (pool + skema efektif role) dibangun LAZY: hanya bila
        # ada SQL tersimpan yang benar-benar akan dieksekusi. Ekspor dari
        # payload rows (data yang sudah dimiliki user) tidak menyentuh DB.
        pool_tenant = sc_ekspor = kb_forbidden_ekspor = None

        async def _pastikan_konteks():
            nonlocal pool_tenant, sc_ekspor, kb_forbidden_ekspor
            if pool_tenant is None:
                (pool_tenant, sc_ekspor,
                 kb_forbidden_ekspor) = await _konteks_ekspor(
                    core_pool, payload.branch_code, user)
            return pool_tenant

        # Defense-in-depth: SQL ASING di body (tidak dikenal di audit_logs dan
        # bukan mask) WAJIB lolos verifier. SQL body tidak pernah dieksekusi,
        # tapi serangan ditolak tegas 422 — bukan diabaikan diam-diam.
        sql_tersimpan = {_norm_sql(s) for s in
                         ([audit_default_sql] + list(audit_tabs_sql.values()))
                         if s}
        for kandidat in [payload.sql] + [
                (t.get("sql") if isinstance(t, dict) else None)
                for t in (payload.tabs or [])]:
            sql_asing = _sql_body_asing(kandidat, sql_tersimpan)
            if sql_asing:
                await _pastikan_konteks()
                await _tolak_sql_body_tidak_sah(
                    sql_asing, sc_ekspor, kb_forbidden_ekspor)

        if payload.tabs and len(payload.tabs) > 0:
            processed_tabs = []

            for idx, tab in enumerate(payload.tabs):
                t_name = tab.get("tab_name") or tab.get("title") or tab.get("label") or f"Sheet_{idx+1}"
                t_id = tab.get("id") or str(t_name).lower().strip()
                t_rows = tab.get("rows", [])
                t_cols = tab.get("columns", [])

                # SQL HANYA dari audit_logs — tab.get("sql") sengaja diabaikan.
                t_sql = (audit_tabs_sql.get(t_id) or audit_tabs_sql.get(t_name)
                         or audit_tabs_sql.get(f"tab_{idx}"))
                if not t_sql and idx == 0 and audit_default_sql:
                    t_sql = audit_default_sql

                if t_sql:
                    try:
                        await _pastikan_konteks()
                        db_rows, db_cols = await _eksekusi_sql_ekspor(
                            pool_tenant, t_sql, sc=sc_ekspor,
                            kb_forbidden=kb_forbidden_ekspor)
                        processed_tabs.append({
                            "tab_name": t_name,
                            "rows": db_rows,
                            "columns": db_cols,
                            "column_metadata": result_column_metadata(t_sql,db_cols),
                        })
                        continue
                    except SqlGuardError:
                        # Penolakan verifier = keputusan keamanan. JANGAN
                        # ditelan jadi fallback data (itu justru bug aslinya).
                        raise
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
            sql_to_run = audit_default_sql

            if sql_to_run:
                try:
                    await _pastikan_konteks()
                    rows, columns = await _eksekusi_sql_ekspor(
                        pool_tenant, sql_to_run, sc=sc_ekspor,
                        kb_forbidden=kb_forbidden_ekspor)
                    export_metadata=result_column_metadata(sql_to_run,columns)
                except SqlGuardError:
                    raise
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
            tabs=processed_tabs,
            column_metadata=export_metadata,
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
    except SqlGuardError as e:
        # Penolakan verifier pada jalur ekspor WAJIB 4xx beralasan (paritas
        # /chat/query), bukan 500 generik.
        raise _galat_verifier_422(e,user)
    except Exception as e:
        logger.exception("chat_export_excel error: %s", e)
        raise HTTPException(
            status_code=500,
            detail="Gagal mengekspor laporan Excel. Silakan coba lagi.")


class ChatTrainRequest(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    question: str = Field(min_length=1, max_length=2000)
    sql: str = Field(min_length=1)




def _bingkai_sse(data: dict) -> str:
    if data.get('jenis')=='galat' and data.get('failure'):
        from app.services.query_failure import http_status
        data={**data,'status':http_status(data['failure'],data.get('status',500))}
    return "data: " + json.dumps(data, ensure_ascii=False, default=str) + "\n\n"


@router.post("/query-stream")
async def chat_query_stream(payload: ChatQueryRequest,
                            user: dict = Depends(require_user_role), request: Request = None):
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

        async def jalankan_impl():
            try:
                if payload.mode == "vanna":
                    from app.services.vanna_engine import jalankan_mode_vanna
                    hasil = await jalankan_mode_vanna(
                        core_pool, get_tenant_pool_manager(), {**user, "_use_vanna_sdk": True},
                        payload.question, payload.branch_code,
                        conversation_id=payload.conversation_id, lapor=lapor)
                    await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user)})
                    return
                if payload.mode in ("auto", ""):
                    t_row = await core_pool.fetchrow(
                        "SELECT t.chat_mode, t.chat_tier2 FROM tenants t WHERE t.branch_code = $1",
                        payload.branch_code)
                    mode_tenant = t_row.get("chat_mode") if (t_row and hasattr(t_row, "get")) else None
                    if mode_tenant == "vanna":
                        from app.services.vanna_engine import jalankan_mode_vanna
                        hasil = await jalankan_mode_vanna(
                            core_pool, get_tenant_pool_manager(), {**user, "_use_vanna_sdk": True},
                            payload.question, payload.branch_code,
                            conversation_id=payload.conversation_id, lapor=lapor)
                        await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user)})
                        return
                hasil = await proses_pertanyaan(
                    core_pool, get_tenant_pool_manager(), user, payload.question,
                    payload.branch_code, conversation_id=payload.conversation_id)
                await antrean.put({"jenis": "selesai", "jawaban": _mask_sql_if_needed(hasil, user)})
            except HTTPException as e:
                await antrean.put({"jenis": "galat", "status": e.status_code,
                                   "detail": e.detail})
            except KuotaTokenHabis as e:
                await antrean.put({"jenis": "galat", "status": 429, "detail": str(e)})
            except (TenantTidakAda, SkemaTidakTersedia) as e:
                await antrean.put({"jenis": "galat", "status": 409, "detail": str(e)})
            except VannaOutputError as e:
                logger.error("query-stream Vanna output error: %s", e)
                await antrean.put({'jenis':'galat','status':502,**_failure_payload(e,'',user)})
            except PlanningError as e:
                # MEDIUM-1c: detail asli HANYA ke log server; event SSE memakai
                # pesan generik (paritas penuh dengan /chat/query MEDIUM-1b).
                logger.exception("query-stream planning error: %s", e)
                await antrean.put({
                    "jenis": "galat", "status": 502,
                    "detail": "Perencana AI gagal. Silakan coba lagi."})
            except SqlComposerError as e:
                # MEDIUM-1c: pesan komposer dibedakan seperti jalur REST.
                logger.exception("query-stream compose error: %s", e)
                await antrean.put({
                    "jenis": "galat", "status": 502,
                    "detail": "Perencana AI gagal menyusun query. Silakan coba lagi."})
            except VerifierDitolak as e:
                # HIGH-5/T-2: paritas REST — pesan humanized + debug_detail.
                await antrean.put({'jenis':'galat','status':422,**_failure_payload(e,{},user)})
            except SqlGuardError as e:
                g = _galat_verifier_422(e)
                await antrean.put({'jenis':'galat','status':g.status_code,**_failure_payload(e,{},user)})
            except asyncpg.exceptions.QueryCanceledError as e:
                from app.services.query_failure import from_postgres
                e.failure_info=from_postgres(e,sql_executed=True)
                await antrean.put({'jenis':'galat','status':504,**_failure_payload(e,'',user)})
            except TimeoutError as e:
                await antrean.put({'jenis':'galat','status':504,**_failure_payload(e,'',user)})
            except TenantPoolError as e:
                logger.exception("query-stream tenant pool error: %s", e)
                await antrean.put({"jenis": "galat", "status": 503,
                                   "detail": "Database tenant tidak tersedia. Silakan coba lagi."})
            except PermissionError as e:
                await antrean.put({'jenis':'galat','status':403,'detail':'Percakapan tidak tersedia untuk pengguna/cabang.'})
            except NativeContextConflict as e:
                await antrean.put({'jenis':'galat','status':409,'detail':str(e),
                                   'conversation_id':getattr(e,'conversation_id',None)})
            except (KnowledgeBaseUnavailable,NativeContextUnavailable) as e:
                await antrean.put({'jenis':'galat','status':503,
                                   'detail':'Konteks atau metadata chat tidak tersedia. Permintaan belum dapat diselesaikan.',
                                   'conversation_id':getattr(e,'conversation_id',None)})
            except AIConfigError as e:
                await antrean.put({'jenis':'galat','status':503,**_failure_payload(e,'',user)})
            except Exception as e:
                # MEDIUM-1c: traceback lengkap ke log server; klien tetap generik.
                logger.exception("query-stream error: %s", e)
                await antrean.put({"jenis": "galat", "status": 500,
                                   "detail": "Internal server error","conversation_id":getattr(e,'conversation_id',None)})

        async def jalankan():
            try:
                # StreamingResponse owns the ASGI disconnect listener.
                await _with_chat_budget(jalankan_impl(),core_pool,payload,user)
            except (ChatRequestTimeout,ChatCleanupError) as error:
                await antrean.put({'jenis':'galat','status':500 if isinstance(error,ChatCleanupError) else 504,**_failure_payload(error,'',user)})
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
            # StreamingResponse cancels its AnyIO scope on disconnect. Shield
            # this await so repeated cancellation cannot interrupt the worker's
            # async cleanup and cancellation audit after task.cancel().
            with anyio.CancelScope(shield=True):
                if not tugas.done():
                    tugas.cancel()
                await asyncio.gather(tugas,return_exceptions=True)

    return StreamingResponse(aliran(), media_type="text/event-stream")

@router.post("/train")
async def chat_train(payload: ChatTrainRequest,
                     admin: dict = Depends(require_admin_role)):
    """Latih AI seketika (admin-only): simpan contoh kueri -> SQL ke pgvector.

    CRITICAL-2 (audit 2026-09-21): endpoint ini dulu dapat dipanggil role
    'user' dan menyimpan SQL APA PUN tanpa verifikasi, sehingga
    `DROP TABLE glbm_cabang` / `SELECT pg_read_file('/etc/passwd')` masuk ke
    tenant_vector_kb sebagai `sql_example` — lalu terambil sebagai konteks
    few-shot/RAG untuk seluruh cabang (vektor serangan, lihat
    PERANCANGAN-REVISI-v3.md §10 PoC K1b).

    Dua lapis perbaikan:
    1. Guard diubah dari `require_user_role` -> `require_admin_role`
       (role 'user' & role bisnis kini ditolak 403).
    2. `latih_pertanyaan_sql` WAJIB lolos verifier #1-#4 + whitelist tabel
       tenant sebelum menyimpan apa pun (fail-closed).
    """
    core_pool = await get_core_pool()
    try:
        from app.services.vanna_pgvector import (
            LatihSqlDitolak, ambil_skema_untuk_latih, latih_pertanyaan_sql)

        sc, kb_forbidden = await ambil_skema_untuk_latih(
            core_pool, payload.branch_code)
        result = await latih_pertanyaan_sql(
            core_pool,
            branch_code=payload.branch_code,
            question=payload.question,
            sql=payload.sql,
            schema_config=sc,
            kb_forbidden=kb_forbidden,
        )
        return result
    except LatihSqlDitolak as e:
        # Penolakan keamanan -> 422 beralasan (paritas gerbang verifier lain)
        raise HTTPException(status_code=422, detail={
            "message": "Contoh SQL ditolak verifikasi keamanan",
            "gate": e.gate,
            "reason": e.reason,
        })
    except Exception as e:
        # Pesan internal tidak dibocorkan ke klien.
        logger.error("chat_train error: %s", e)
        raise HTTPException(status_code=500, detail="Gagal melatih AI.")

