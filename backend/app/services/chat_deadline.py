"""One request budget for REST/SSE, including cancellation cleanup."""
import asyncio
from contextvars import ContextVar
from fastapi import HTTPException

request_state = ContextVar('chat_request_state', default=None)
# Review 1.11: id tab fanout yang sedang dijalankan task ini (None di luar fanout). Setiap tab berjalan di task sendiri
# dengan salinan konteks, jadi nilainya tidak bocor ke tab lain.
bagian_permintaan = ContextVar('chat_bagian_permintaan', default=None)


def track_request_context(spec):
    state=request_state.get()
    if state is not None:state['request_context']=spec


class ChatRequestTimeout(TimeoutError):
    pass

class ChatCleanupError(RuntimeError):
    """Cancellation could not prove successful resource cleanup."""



MARGIN_PEMBERSIHAN_DETIK = 5.0
# Review 1.11: tab fanout berbagi satu tenggat. Setelah tab terakhir berhenti, hasil semua tab masih harus disusun,
# percakapan dan audit masih harus ditulis. Margin lebih besar menjaga tab yang sudah selesai tidak ikut hilang
# ketika pembatalan luar menyala di tahap itu.
MARGIN_FANOUT_DETIK = 10.0


def sisa_waktu(bawaan: float, margin: float = MARGIN_PEMBERSIHAN_DETIK) -> float:
    """Sisa anggaran permintaan untuk timeout di dalam (agent), dikurangi margin pembersihan.

    Anggaran keseluruhan dimulai di router; muat skema/KB/riwayat dan antre semaphore sudah memakai sebagian.
    Timeout dalam yang memakai anggaran PENUH tidak pernah sempat menyala sebelum pembatalan luar, sehingga
    jalur timeout terstruktur (hasil parsial, SQL terakhir) tidak pernah terjadi. Tanpa tenggat terdaftar
    (pemanggil non-router, mis. eval), `bawaan` dipakai.
    """
    import time
    state = request_state.get()
    tenggat = (state or {}).get('tenggat')
    if not tenggat:
        return bawaan
    return max(1.0, min(bawaan, tenggat - time.monotonic() - margin))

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
