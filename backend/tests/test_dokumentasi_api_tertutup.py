"""Review 2.13: dokumentasi API (/docs, /redoc, /openapi.json) tertutup kecuali API_DOCS_ENABLED=true."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import opsi_dokumentasi


def test_default_kode_tertutup():
    assert Settings.model_fields["api_docs_enabled"].default is False


def test_app_tanpa_flag_tidak_membuka_dokumentasi():
    app = FastAPI(**opsi_dokumentasi(False))
    klien = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert klien.get(path).status_code == 404, path


def test_app_dengan_flag_membuka_docs_dan_openapi():
    app = FastAPI(**opsi_dokumentasi(True))
    klien = TestClient(app)
    assert klien.get("/docs").status_code == 200
    assert klien.get("/openapi.json").status_code == 200
