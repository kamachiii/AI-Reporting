"""Penjelasan pendukung: satu kesempatan perbaikan, lalu dibuang; teks yang ditolak masuk audit.

LCL_CH_02 #98 (run #1110 dan #1126): jawaban utama sudah benar, tetapi 3-4 panggilan AI habis untuk memperbaiki
penjelasan tambahan yang terus ditolak, dan teks yang ditolak tidak tersimpan sehingga sebabnya hanya bisa ditebak.
"""
import pytest

from app.services import supporting_evidence as se
from app.services.vanna_audit import _waktu_tahap_audit_aman


@pytest.fixture
def selalu_tolak(monkeypatch):
    def tolak(claims, available, *, question=""):
        raise ValueError("Angka penjelasan supporting belum sesuai bukti sumber")
    monkeypatch.setattr(se, "validate_supporting_answers", tolak)


def test_tolakan_pertama_diteruskan_dengan_teks_lalu_berikutnya_dibuang(selalu_tolak):
    timing = {}
    klaim = [{"result_id": "r_1", "answer": "Ada 6 cabang dengan total 572." + "x" * 400}]
    with pytest.raises(ValueError):
        se.validasi_pendukung_terbatas(klaim, [], timing)
    assert timing["supporting_rejections"] == 1
    assert timing["_teks_ditolak"][0].startswith("Ada 6 cabang") and len(timing["_teks_ditolak"][0]) == 300
    timing.pop("_teks_ditolak")  # dipakai pencatat tolakan agen
    assert se.validasi_pendukung_terbatas(klaim, [], timing) == []
    assert se.validasi_pendukung_terbatas(klaim, [], timing) == []
    assert timing["supporting_dropped"] == 2 and "_teks_ditolak" not in timing


def test_penjelasan_valid_tidak_terpengaruh(monkeypatch):
    monkeypatch.setattr(se, "validate_supporting_answers", lambda c, a, *, question="": [{"answer": "ok"}])
    timing = {"supporting_rejections": 5}
    assert se.validasi_pendukung_terbatas([{"result_id": "r", "answer": "ok"}], [], timing) == [{"answer": "ok"}]
    assert "supporting_dropped" not in timing


def test_audit_menyimpan_teks_ditolak_terpotong_dan_hitungan_putaran():
    hasil = {"durasi_tahap": {
        "tool_rejections": [{"tool": "respond_to_conversation", "kind": "tool", "reason": "r",
                             "rejected_text": ["a" * 500, 7]}],
        "supporting_rejections": 1, "supporting_dropped": 1}}
    audit = _waktu_tahap_audit_aman(hasil)
    assert audit["tool_rejections"][0]["rejected_text"] == ["a" * 300, "7"]
    assert audit["supporting_rejections"] == 1 and audit["supporting_dropped"] == 1
