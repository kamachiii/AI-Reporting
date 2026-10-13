"""One request budget for REST/SSE, including cancellation cleanup."""
import asyncio
from contextvars import ContextVar
from fastapi import HTTPException

request_state = ContextVar('chat_request_state', default=None)


def track_request_context(spec):
    state=request_state.get()
    if state is not None:state['request_context']=spec


class ChatRequestTimeout(TimeoutError):
    pass

class ChatCleanupError(RuntimeError):
    """Cancellation could not prove successful resource cleanup."""


class ChatClientDisconnected(HTTPException):
    def __init__(self):
        super().__init__(499,'Permintaan dibatalkan karena koneksi klien terputus.')


async def run_chat_operation(operation, *, timeout_seconds, request=None):
    """Cancel and await work before returning a timeout/disconnect error."""
    async def disconnected():
        # FastAPI has already consumed the request body. Read the remaining
        # ASGI messages directly: is_disconnected() polls in a CancelScope
        # which can swallow task cancellation under BaseHTTPMiddleware.
        while True:
            if (await request.receive())['type']=='http.disconnect':return
    job=asyncio.create_task(operation)
    monitor=asyncio.create_task(disconnected()) if request is not None else None
    tasks=[job]+([monitor] if monitor else [])
    try:
        done,_=await asyncio.wait(tasks,timeout=timeout_seconds,return_when=asyncio.FIRST_COMPLETED)
        if job in done:return await job
        if monitor in done:
            await monitor  # A broken monitor is not a proven disconnect.
            raise ChatClientDisconnected()
        raise ChatRequestTimeout(f'Permintaan melebihi batas waktu keseluruhan ({timeout_seconds:g} detik). Proses dihentikan.')
    finally:
        cancelled_here=[]
        for task in tasks:
            if not task.done():
                cancelled_here.append(task)
                task.cancel()
        results=await asyncio.gather(*tasks,return_exceptions=True)
        if any(task in cancelled_here and isinstance(result,BaseException)
               and not isinstance(result,asyncio.CancelledError) for task,result in zip(tasks,results)):
            raise ChatCleanupError('Pembatalan diminta, tetapi pembersihan resource belum berhasil dikonfirmasi.')
