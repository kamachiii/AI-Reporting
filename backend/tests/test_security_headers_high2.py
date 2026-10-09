"""Regresi HIGH-2 — security header HTTP pada setiap respons.

Konteks (audit 2026-09-21): aplikasi tidak mengirim satu pun header keamanan
(CSP, X-Frame-Options, X-Content-Type-Options, HSTS, Referrer-Policy),
sehingga tidak ada pertahanan berlapis di sisi browser untuk aplikasi yang
memegang kredensial database dealer.

Fix: middleware SecurityHeadersMiddleware + konfigurasi env
(SECURITY_HEADERS_ENABLED, SECURITY_HSTS_ENABLED, SECURITY_FRAME_OPTIONS,
SECURITY_CSP, SECURITY_REFERRER_POLICY).
"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security_headers import _header_untuk
from app.main import app


class _Palsu:
    """Objek konfigurasi palsu untuk menguji _header_untuk tanpa env nyata."""

    def __init__(self, **kw):
        self.frame_options = kw.get("frame_options", "DENY")
        self.content_security_policy = kw.get("content_security_policy", "default-src 'self'")
        self.hsts_enabled = kw.get("hsts_enabled", False)
        self.hsts_max_age = kw.get("hsts_max_age", 31536000)
        self.referrer_policy = kw.get("referrer_policy", "strict-origin-when-cross-origin")


def test_header_keamanan_ada_di_tiap_respons():
    """Setiap respons HTTP memuat header keamanan wajib."""
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "permissions-policy" in r.headers
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp


def test_hsts_tidak_dikirim_di_http_dev():
    """Di dev (HTTP) HSTS default MATI — jangan menempel di browser localhost."""
    client = TestClient(app)
    r = client.get("/")
    assert "strict-transport-security" not in r.headers


def test_header_keamanan_ikut_di_respons_error():
    """Respons 4xx juga harus membawa header keamanan."""
    client = TestClient(app)
    r = client.get("/admin/users")  # tanpa token -> 403
    assert r.status_code == 403
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_cors_preflight_tetap_berfungsi():
    """Middleware baru tidak boleh merusak CORS preflight."""
    client = TestClient(app)
    r = client.options("/chat/query", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize('origin',['http://localhost:5173','http://127.0.0.1:5173'])
def test_browser_boleh_membaca_nama_file_ekspor(origin):
    response=TestClient(app).get('/',headers={'Origin':origin})
    exposed={h.strip().lower() for h in response.headers.get('access-control-expose-headers','').split(',')}
    assert 'content-disposition' in exposed
    assert 'authorization' not in exposed and '*' not in exposed


def test_susunan_header_murni():
    """_header_untuk() murni: HSTS mengikuti flag, frame_options divalidasi."""
    tanpa = _header_untuk(_Palsu(hsts_enabled=False))
    assert "Strict-Transport-Security" not in tanpa

    dengan = _header_untuk(_Palsu(hsts_enabled=True, hsts_max_age=600))
    assert dengan["Strict-Transport-Security"] == "max-age=600; includeSubDomains"

    # Nilai frame_options tak dikenal -> fallback aman DENY
    aneh = _header_untuk(_Palsu(frame_options="ngawur"))
    assert aneh["X-Frame-Options"] == "DENY"

    # SAMEORIGIN harus konsisten dengan frame-ancestors
    same = _header_untuk(_Palsu(frame_options="SAMEORIGIN",
                                content_security_policy="default-src 'self'"))
    assert same["X-Frame-Options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in same["Content-Security-Policy"]

    # CSP "off" -> header CSP tidak dikirim
    off = _header_untuk(_Palsu(content_security_policy="off"))
    assert "Content-Security-Policy" not in off
    # ...tapi X-Frame-Options tetap ada
    assert off["X-Frame-Options"] == "DENY"


def test_konfigurasi_header_mengikuti_env(monkeypatch):
    """Perubahan env benar-benar mengubah header yang dikirim (bukan hard-code)."""
    monkeypatch.setattr(settings, "hsts_enabled", True)
    monkeypatch.setattr(settings, "hsts_max_age", 123)
    client = TestClient(app)
    r = client.get("/")
    assert r.headers["strict-transport-security"] == "max-age=123; includeSubDomains"
    monkeypatch.setattr(settings, "hsts_enabled", False)


def test_security_headers_bisa_dimatikan(monkeypatch):
    """SECURITY_HEADERS_ENABLED=false -> header tidak dipasang."""
    monkeypatch.setattr(settings, "security_headers_enabled", False)
    client = TestClient(app)
    r = client.get("/")
    assert "x-content-type-options" not in r.headers
    monkeypatch.setattr(settings, "security_headers_enabled", True)
