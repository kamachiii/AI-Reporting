import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html
from fastapi.responses import HTMLResponse
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.database import close_core_pool, get_core_pool, get_redis
from app.core.galat_http import pasang_penangan_galat
from app.core.galat_terpusat import GalatTerpusatMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.routers import admin, auth, chat, chat_templates
from app.services.tenant_pool import get_tenant_pool_manager

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up...")
    await get_core_pool()
    try:
        await get_redis()
    except RedisError as e:
        logger.warning("Redis tidak tersedia, startup lanjut tanpa Redis: %s", e)
    yield
    await get_tenant_pool_manager().close_all()
    await close_core_pool()
    logger.info("Shutdown complete.")


_REDOC_JS_URL = "https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"

def opsi_dokumentasi(aktif: bool) -> dict:
    """URL dokumentasi API. Tertutup kecuali API_DOCS_ENABLED=true (lihat config)."""
    if aktif:
        return {"docs_url": "/docs", "openapi_url": "/openapi.json", "redoc_url": None}
    return {"docs_url": None, "openapi_url": None, "redoc_url": None}


app = FastAPI(
    title="DMS AI Platform API",
    version="1.0.0",
    lifespan=lifespan,
    **opsi_dokumentasi(settings.api_docs_enabled),
)

# Asal localhost hanya untuk development. Staging/production melayani frontend dari asal yang sama (nginx
# meneruskan /api), jadi CORS hanya berisi CORS_ORIGINS yang diisi eksplisit.
_LOKAL = not settings.lingkungan_server
_default_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
] if _LOKAL else []
if settings.cors_origins:
    _extra = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    _default_origins = list(dict.fromkeys(_default_origins + _extra))

# Galat domain service (404/409/422 dst.) dijawab langsung oleh penangan ini; router tidak membungkusnya.
pasang_penangan_galat(app)

# Dipasang sebelum CORS supaya berada di dalamnya: respons 500 tetap membawa header CORS (review 3.15).
app.add_middleware(GalatTerpusatMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins,
    allow_origin_regex=r"^http:\/\/(localhost|127\.0\.0\.1):(517\d|8000)$" if _LOKAL else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.add_middleware(SecurityHeadersMiddleware)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(chat.router)
app.include_router(chat_templates.router)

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


if settings.api_docs_enabled:
    app.add_api_route("/redoc", redoc_html, methods=["GET"], include_in_schema=False)


@app.get("/health", include_in_schema=False)
async def health():
    """Liveness endpoint; dependency readiness is checked separately."""
    return {"status": "ok", "service": "dms-ai-platform-api"}


@app.get("/")
async def root():
    return {"message": "DMS AI Platform Backend is running!"}
