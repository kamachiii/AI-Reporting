"""Nama model sebenarnya dari respons provider tercatat di audit dan konfigurasi eval (rancangan bagian 17)."""
from vanna.core.llm import LlmResponse

from app.services.eval_biaya import konfigurasi_run, ukur_dari_audit
from app.services.vanna_audit import _waktu_tahap_audit_aman
from app.services.vanna_diagnostics import response_shape, safe_call_evidence


def _jejak(*model):
    return [{"index": i, "duration_ms": 10, "outcome": "response",
             **response_shape(LlmResponse(content="x", metadata={"model": m}))} for i, m in enumerate(model)]


def test_model_sebenarnya_sampai_ke_audit_dan_konfigurasi_eval():
    tahap = _waktu_tahap_audit_aman({"durasi_tahap": {
        "llm_calls": 3, "llm_call_trace": _jejak("deepseek-v3.1", "qwen3-coder:480b", "deepseek-v3.1")}})
    assert [t["provider_model"] for t in tahap["llm_call_trace"]] == ["deepseek-v3.1", "qwen3-coder:480b",
                                                                      "deepseek-v3.1"]
    assert tahap["model_aktual"] == ["deepseek-v3.1", "qwen3-coder:480b"]
    konfigurasi = ukur_dari_audit({"provider": "9Router", "model": "free-use", "stage_timing": tahap})["konfigurasi"]
    assert konfigurasi["model"] == "9Router/free-use"
    assert konfigurasi["model_aktual"] == "deepseek-v3.1, qwen3-coder:480b"


def test_run_dengan_model_sebenarnya_berbeda_bukan_pembanding_setara():
    a = {"konfigurasi": {"katalog": True, "model": "9Router/free-use", "model_aktual": "deepseek-v3.1"}}
    b = {"konfigurasi": {"katalog": True, "model": "9Router/free-use", "model_aktual": "qwen3"}}
    assert konfigurasi_run([a]) != konfigurasi_run([b])


def test_nama_model_aneh_tidak_masuk_audit():
    assert "provider_model" not in safe_call_evidence({"provider_model": "x" * 200})
    assert "provider_model" not in safe_call_evidence({"provider_model": "<script>"})
    assert "provider_model" not in response_shape(LlmResponse(content="x"))
