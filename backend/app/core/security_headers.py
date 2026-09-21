"""HIGH-2 — Security header HTTP untuk seluruh respons FastAPI.

Latar (audit 2026-09-21): aplikasi tidak mengirim satu pun header keamanan
(CSP, X-Frame-Options, X-Content-Type-Options, HSTS, Referrer-Policy),
sehingga tidak ada pertahanan berlapis di sisi browser untuk aplikasi yang
memegang kredensial database dealer.

Semua nilai dikonfigurasi lewat env (lihat app/core/config.py) agar dev dan
produksi bisa berbeda:

    SECURITY_HEADERS_ENABLED=true|false   (default true)
    SECURITY_HSTS_ENABLED=true|false      (default false — HSTS hanya di HTTPS)
    SECURITY_HSTS_MAX_AGE=31536000
    SECURITY_FRAME_OPTIONS=DENY|SAMEORIGIN
    SECURITY_CSP="..." | off
    SECURITY_REFERRER_POLICY=strict-origin-when-cross-origin
"""
import logging

from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings

logger = logging.getLogger(__name__)

# Header yang TIDAK bergantung lingkungan (aman di dev maupun produksi).
_HEADER_DASAR = {
    # Cegah MIME-sniffing: browser tidak menebak tipe konten.
    "X-Content-Type-Options": "nosniff",
    # Jangan bocorkan URL internal (termasuk token di query) ke situs lain.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Batasi fitur browser yang tidak dipakai aplikasi ini.
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


def _header_untuk(settings_obj) -> dict:
    """Susun dict header keamanan dari konfigurasi (murni, mudah diuji).

    Dipisah dari middleware agar bisa diuji tanpa menembak HTTP.
    """
    header = dict(_HEADER_DASAR)

    frame = (getattr(settings_obj, "frame_options", "") or "").strip().upper()
    if frame in ("DENY", "SAMEORIGIN"):
        header["X-Frame-Options"] = frame
    else:
        # Nilai tak dikenal jangan diam-diam melemahkan proteksi -> pakai DENY.
        logger.warning("SECURITY_FRAME_OPTIONS tidak valid (%r), memakai DENY", frame)
        header["X-Frame-Options"] = "DENY"

    # frame-ancestors adalah pengganti modern X-Frame-Options; pastikan CSP
    # tidak bertentangan dengan pilihan frame_options.
    csp = (getattr(settings_obj, "content_security_policy", "") or "").strip()
    if csp and csp.lower() != "off":
        if "frame-ancestors" not in csp:
            csp = f"{csp.rstrip(';')}; frame-ancestors " + (
                "'none'" if header["X-Frame-Options"] == "DENY" else "'self'")
        header["Content-Security-Policy"] = csp

    if getattr(settings_obj, "hsts_enabled", False):
        max_age = int(getattr(settings_obj, "hsts_max_age", 31536000) or 0)
        # includeSubDomains: tanpa preload (keputusan konservatif, bisa
        # dinyalakan lewat env bila domain sudah siap).
        header["Strict-Transport-Security"] = f"max-age={max_age}; includeSubDomains"

    return header


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Tambahkan header keamanan ke setiap respons HTTP."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if not getattr(settings, "security_headers_enabled", False):
            return response
        for nama, nilai in _header_untuk(settings).items():
            # setdefault: jangan menimpa header yang sengaja dipasang endpoint.
            response.headers.setdefault(nama, nilai)
        return response
