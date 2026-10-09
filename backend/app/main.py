from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager
import logging

from app.core.config import settings
from app.core.database import get_core_pool, close_core_pool, get_redis
from app.core.security_headers import SecurityHeadersMiddleware
from app.routers import auth, admin, chat, dashboard
from app.services.tenant_pool import get_tenant_pool_manager

logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logging.info("Starting up...")
    await get_core_pool()
    try:
        await get_redis()
    except Exception as e:
        # Redis belum dipakai fitur manapun (disiapkan untuk cache/rate-limit Fase 6):
        # jangan gagalkan startup hanya karena Redis mati.
        logging.warning(f"Redis tidak tersedia, startup lanjut tanpa Redis: {e}")
    yield
    # Shutdown
    await get_tenant_pool_manager().close_all()  # F2.4: pool tenant LRU
    await close_core_pool()
    logging.info("Shutdown complete.")

# ReDoc bundle yang dipakai halaman /redoc. Default FastAPI menunjuk ke
# ".../redoc@next/bundles/redoc.standalone.js" yang sekarang 404 di CDN
# (bug upstream), sehingga /redoc blank. Pakai tag mayor stabil "@2"
# (terverifikasi HTTP 200, redoc 2.5.4). redoc_url di-disable agar route
# bawaan tidak dipakai; /redoc disajikan sendiri di bawah.
_REDOC_JS_URL = "https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"

app = FastAPI(
    title="DMS AI Platform API",
    version="1.0.0",
    lifespan=lifespan,
    redoc_url=None,
)

# CORS Origins default (dev lokal) + tambahan dari ENV CORS_ORIGINS
_default_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5175",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
if settings.cors_origins:
    _extra = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    _default_origins = list(dict.fromkeys(_default_origins + _extra))

app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins,
    allow_origin_regex=r"^http:\/\/(localhost|127\.0\.0\.1):(517\d|8000)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Frontend must read the export filename across ports without exposing auth headers.
    expose_headers=["Content-Disposition"],
)

# HIGH-2: security header di setiap respons (CSP, X-Frame-Options, nosniff,
# Referrer-Policy, Permissions-Policy, HSTS bila HTTPS). Didaftarkan SETELAH
# CORS agar header CORS tetap ditambahkan lebih dulu oleh Starlette.
app.add_middleware(SecurityHeadersMiddleware)

# Register Routers
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(chat.router)
app.include_router(dashboard.router)

@app.get("/redoc", include_in_schema=False)
async def redoc_html(request: Request) -> HTMLResponse:
    """Halaman ReDoc dengan bundle @2 (lihat _REDOC_JS_URL).

    Menggantikan route bawaan FastAPI (redoc_url=None) yang memakai
    "redoc@next" 404. root_path tetap dihormati seperti implementasi asli.
    """
    root_path = request.scope.get("root_path", "").rstrip("/")
    return get_redoc_html(
        openapi_url=f"{root_path}{app.openapi_url}",
        title=f"{app.title} - ReDoc",
        redoc_js_url=_REDOC_JS_URL,
    )


@app.get("/")
async def root():
    return {"message": "DMS AI Platform Backend is running!"}
