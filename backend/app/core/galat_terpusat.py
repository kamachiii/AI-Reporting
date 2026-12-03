"""Penanganan galat tak terduga terpusat (review 3.15).

Router tidak lagi membungkus tiap handler dengan `except Exception: log; raise HTTPException(500)`. Galat yang
lolos sampai sini dicatat sekali (dengan traceback, metode, dan path) dan dijawab dengan bentuk yang seragam:
HTTP 500 `{"detail": "Internal server error"}`. Isi galat tidak pernah dikirim ke klien.

Ini middleware ASGI murni yang dipasang di dalam CORSMiddleware, jadi respons 500 tetap membawa header CORS
(handler `Exception` bawaan Starlette berjalan di luar CORS, sehingga browser melihat galat CORS, bukan 500).
Bila respons sudah mulai dikirim (misalnya stream SSE), galat diteruskan apa adanya karena status tidak bisa
diubah lagi; jalur chat menangani galatnya sendiri.
"""
from __future__ import annotations

import logging

from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

DETAIL_GALAT_INTERNAL = "Internal server error"


class GalatTerpusatMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        mulai = False

        async def kirim(pesan):
            nonlocal mulai
            if pesan["type"] == "http.response.start":
                mulai = True
            await send(pesan)

        try:
            await self.app(scope, receive, kirim)
        except Exception:
            logger.exception("Galat tak tertangani %s %s", scope.get("method"), scope.get("path"))
            if mulai:
                raise
            respons = JSONResponse({"detail": DETAIL_GALAT_INTERNAL}, status_code=500)
            await respons(scope, receive, send)
