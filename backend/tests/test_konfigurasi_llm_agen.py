"""Review 1.4: agent platform memakai konfigurasi AI web apa adanya.

Tanpa cadangan kunci/model/base_url dari variabel lingkungan atau default tertanam, dan tanpa `sys.exit` di jalur
request (SystemExit di dalam request web bisa mematikan worker).
"""
import inspect

import pytest

from app.services.agen import vanna_agen
from app.services.query_planner import AIConfigError


def test_konfigurasi_web_dipakai_apa_adanya(monkeypatch):
    monkeypatch.setenv("POC_LLM_API_KEY", "kunci-env")
    monkeypatch.setenv("POC_LLM_MODEL", "model-env")
    monkeypatch.setenv("POC_LLM_BASE_URL", "https://env.contoh/v1")
    cfg = vanna_agen.konfigurasi_llm({"api_key": "kunci-web", "model": "model-web", "api_type": "openai",
                                       "base_url": "https://web.contoh/v1"})
    assert cfg == {"api_type": "openai", "model": "model-web", "api_key": "kunci-web",
                   "base_url": "https://web.contoh/v1"}


@pytest.mark.parametrize("cfg", [{"model": "m"}, {"api_key": "k"}, {"api_key": "", "model": "m"}])
def test_konfigurasi_web_tidak_lengkap_galat_bukan_cadangan_env(monkeypatch, cfg):
    monkeypatch.setenv("POC_LLM_API_KEY", "kunci-env")
    monkeypatch.setenv("POC_LLM_MODEL", "model-env")
    with pytest.raises(AIConfigError):
        vanna_agen.konfigurasi_llm(cfg)


def test_harness_tanpa_env_galat_terstruktur(monkeypatch):
    monkeypatch.delenv("POC_LLM_API_KEY", raising=False)
    monkeypatch.delenv("POC_LLM_MODEL", raising=False)
    with pytest.raises(AIConfigError):
        vanna_agen.konfigurasi_llm(None)


def test_tidak_ada_sys_exit_atau_model_tertanam():
    src = inspect.getsource(vanna_agen)
    assert "sys.exit(" not in src
    assert "glm-5.3-flash-promo" not in src and "router.bynara.id" not in src


def test_statement_timeout_satu_sumber_dengan_settings():
    from app.core.config import settings
    from app.services.database_adapters import timeout_ms
    assert vanna_agen.STATEMENT_TIMEOUT_MS == timeout_ms(settings.statement_timeout)
