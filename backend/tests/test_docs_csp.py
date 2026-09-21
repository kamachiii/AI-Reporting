"""Regresi HIGH-2 lanjutan — CSP khusus halaman dokumentasi (/docs, /redoc).

Insiden: setelah middleware security header dipasang, halaman /docs menjadi
BLANK karena CSP global (script-src 'self') memblokir bundle Swagger UI dari
cdn.jsdelivr.net dan inline <script> inisialisasi.

Perbaikan: CSP terpisah untuk path dokumentasi saja. CSP global untuk endpoint
API tetap ketat — itu yang dikunci oleh test di file ini.
"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


# ===========================================================================
# CSP khusus halaman dokumentasi interaktif (Swagger UI / ReDoc)
# ===========================================================================
# Insiden: CSP global yang ketat membuat /docs BLANK karena browser memblokir
# bundle dari cdn.jsdelivr.net dan inline <script> inisialisasi Swagger UI.
# Perbaikan: CSP terpisah HANYA untuk path dokumentasi; endpoint API tetap
# ketat.
def test_docs_csp_mengizinkan_cdn_swagger():
    """GET /docs -> CSP memuat cdn.jsdelivr.net + unsafe-inline script."""
    client = TestClient(app)
    r = client.get("/docs")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "https://cdn.jsdelivr.net" in csp
    # Swagger UI menyuntikkan konfigurasi lewat inline <script>.
    assert "script-src" in csp and "'unsafe-inline'" in csp.split("script-src")[1].split(";")[0]
    # Header keamanan lain tetap ada.
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_redoc_csp_mengizinkan_google_fonts():
    """GET /redoc -> CSP memuat CDN + fonts.googleapis.com."""
    client = TestClient(app)
    r = client.get("/redoc")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "https://cdn.jsdelivr.net" in csp
    assert "https://fonts.googleapis.com" in csp


def test_docs_subpath_oauth2_redirect_dapat_csp_docs():
    """Sub-path /docs/oauth2-redirect juga memakai CSP dokumentasi."""
    client = TestClient(app)
    r = client.get("/docs/oauth2-redirect")
    assert r.status_code == 200
    assert "https://cdn.jsdelivr.net" in r.headers["content-security-policy"]


def test_openapi_json_memakai_csp_docs():
    """openapi.json dibaca halaman dokumentasi -> CSP dokumentasi."""
    client = TestClient(app)
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "https://cdn.jsdelivr.net" in r.headers["content-security-policy"]


def test_endpoint_api_tetap_csp_ketat():
    """REGRESI utama: /chat/query TIDAK boleh ikut dilonggarkan.

    CDN dan unsafe-inline script hanya boleh ada di path dokumentasi.
    """
    client = TestClient(app)
    r = client.post("/chat/query", json={"branch_code": "TST_01", "question": "x"})
    # 403 (tanpa token) tetap membawa header; yang penting CSP-nya ketat.
    assert r.status_code in (401, 403, 422)
    csp = r.headers["content-security-policy"]
    assert "cdn.jsdelivr.net" not in csp, "CSP API bocor longgar dari docs"
    assert "fonts.googleapis.com" not in csp
    script_src = csp.split("script-src")[1].split(";")[0]
    assert "unsafe-inline" not in script_src, "unsafe-inline script bocor ke API"


def test_root_dan_endpoint_lain_tetap_ketat():
    """Path non-dokumentasi lain juga tetap memakai CSP global."""
    client = TestClient(app)
    for path in ("/", "/admin/users"):
        r = client.get(path)
        csp = r.headers.get("content-security-policy", "")
        assert "cdn.jsdelivr.net" not in csp, f"{path} memakai CSP docs"


def test_prefiks_mirip_bukan_dokumentasi():
    """"/docsomething" TIDAK boleh dianggap path dokumentasi."""
    from app.core.security_headers import _adalah_path_dokumentasi
    assert _adalah_path_dokumentasi("/docs") is True
    assert _adalah_path_dokumentasi("/docs/") is True
    assert _adalah_path_dokumentasi("/docs/oauth2-redirect") is True
    assert _adalah_path_dokumentasi("/redoc") is True
    assert _adalah_path_dokumentasi("/openapi.json") is True
    assert _adalah_path_dokumentasi("/docsomething") is False
    assert _adalah_path_dokumentasi("/redocx") is False
    assert _adalah_path_dokumentasi("/chat/query") is False
    assert _adalah_path_dokumentasi("/") is False
    assert _adalah_path_dokumentasi(None) is False


def test_csp_docs_dapat_dikonfigurasi_dan_off(monkeypatch):
    """CSP dokumentasi mengikuti env; "off" mematikan CSP untuk docs saja."""
    from app.core.security_headers import _csp_untuk
    monkeypatch.setattr(settings, "content_security_policy_docs", "default-src 'none'")
    assert _csp_untuk(settings, "/docs") == "default-src 'none'"
    assert "cdn.jsdelivr.net" not in _csp_untuk(settings, "/chat/query")
    # docs kosong -> fallback ke CSP global
    monkeypatch.setattr(settings, "content_security_policy_docs", "")
    assert _csp_untuk(settings, "/docs") == settings.content_security_policy.strip()


# ===========================================================================
# Regresi redoc_url — default "redoc@next" 404 membuat /redoc BLANK
# ===========================================================================
# Insiden: FastAPI 0.115.x menyajikan /redoc dengan redoc_js_url bawaan
# ".../redoc@next/bundles/redoc.standalone.js". Tag "next" sudah tidak ada di
# CDN (HTTP 404) -> halaman kosong (bukan masalah CSP). /redoc kini disajikan
# sendiri dengan bundel "@2" yang stabil.
REDOC_JS_URL_STABIL = "https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"


def test_redoc_memakai_bundle_stabil_at2():
    """GET /redoc -> script src memakai redoc@2, bukan redoc@next."""
    client = TestClient(app)
    r = client.get("/redoc")
    assert r.status_code == 200
    assert REDOC_JS_URL_STABIL in r.text
    assert "redoc@next" not in r.text
    # ReDoc tetap memuat spec aplikasi ini.
    assert 'spec-url="/openapi.json"' in r.text


def test_redoc_route_bawaan_fastapi_dinonaktifkan():
    """Pastikan /redoc bukan route bawaan (yang akan menimpa bundle @2)."""
    assert app.redoc_url is None
    paths = {getattr(route, "path", None) for route in app.routes}
    assert "/redoc" in paths
