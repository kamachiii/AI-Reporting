"""Anggaran satu permintaan chat: tenggat, pemakaian token, dan audit saat waktu habis atau dibatalkan.

Dipakai router chat (REST dan SSE), router templat, dan eval. Dulu tinggal di `routers/chat.py` sehingga eval
(lapisan layanan) harus mengimpor router; dipindah tanpa mengubah isi (12 Des 2026).
"""
import asyncio
import time

from app.core.config import settings
from app.services.ai_usage import UsageSession, attach_usage, usage_context
from app.services.chat_deadline import (
    ChatCleanupError, ChatClientDisconnected, ChatRequestTimeout, request_state, run_chat_operation)


async def jalankan_dengan_anggaran(operation, core_pool, payload, user, request=None):
    state={'template_scope':payload.template_scope.model_dump(mode='json') if getattr(payload,'template_scope',None) else None,
           'tenggat':time.monotonic()+settings.chat_request_timeout_seconds};token=request_state.set(state);started=time.perf_counter()
    usage_token=usage_context.set(UsageSession(core_pool,user,payload.branch_code))
    try:
        return attach_usage(await run_chat_operation(operation,timeout_seconds=settings.chat_request_timeout_seconds,request=request))
    except (ChatRequestTimeout, ChatClientDisconnected, ChatCleanupError, asyncio.CancelledError) as error:
        error.usage_summary=usage_context.get().summary()
        spec=state.get('request_context')
        from app.services.query_failure import from_exception
        error.failure_info={**from_exception(error,code='request_cancelled' if isinstance(error,asyncio.CancelledError) else None,
            sql_executed=state.get('sql_executed')),'cancelled':True,'cleanup_completed':not isinstance(error,ChatCleanupError)}
        from app.services.chat_pipeline import tulis_audit
        audit_id=await tulis_audit(core_pool,user_id=user['user_id'],branch_code=payload.branch_code,
            prompt_text=payload.question,generated_sql=state.get('sql_terakhir'),status='error',
            error_message='chat_request_timeout' if isinstance(error,ChatRequestTimeout) else 'chat_request_cancelled',
            execution_time_ms=round((time.perf_counter()-started)*1000),
            ai_json_filter={'mode':'chat_request_budget','category':'request_timeout' if isinstance(error,ChatRequestTimeout) else 'request_cancelled',
                            'request_context':spec,'timeout_seconds':settings.chat_request_timeout_seconds,
                            'failure':error.failure_info,
                            **({'sql_terakhir_bagian':state['sql_terakhir_bagian']} if len(state.get('sql_terakhir_bagian') or {})>1 else {})},
                            atomic_id=True)
        error.failure_evidence={**error.failure_info,**({'audit_id':audit_id} if type(audit_id) is int else {})}
        if spec:
            from app.services.vanna_engine import _simpan_konteks_gagal_vanna
            await _simpan_konteks_gagal_vanna(core_pool,getattr(payload,"conversation_id",None),payload.question,spec,error,
                user=user,branch_code=payload.branch_code)
        raise
    finally:
        usage_context.reset(usage_token)
        request_state.reset(token)
