"""Penolakan karena tabel di luar skema efektif dilaporkan jelas, bukan galat generik.

Temuan eval lanjutan (audit 15441): pertanyaan salesman untuk akun terbatas berakhir dengan
"Pemeriksaan query belum berhasil. Alasan rinci belum tersedia" padahal setiap SQL ditolak
gerbang whitelist (tabel tidak ada di skema efektif akun).
"""
from app.services.query_failure import failure, public_failure, safe_reason
from app.services.vanna_engine import _identitas_tabel_di_luar_skema


def _ditolak(gate="whitelist", code="access_denied", meta=False):
    return {"gate": gate, "failure": {"code": code}, "meta": meta, "reason": "tabel di luar whitelist: x"}


def _bagian(ditolak, dieksekusi=0):
    return {"sql_ditolak": ditolak, "jumlah_sql_dieksekusi": dieksekusi}


def test_semua_bagian_ditolak_whitelist_menghasilkan_identitas_jelas():
    identitas = _identitas_tabel_di_luar_skema([_bagian([_ditolak(), _ditolak()]), _bagian([_ditolak()])])
    assert identitas["code"] == "access_denied" and identitas["cause"] == "table_outside_schema"
    assert identitas["sql_executed"] is False
    assert "Pemeriksaan query belum berhasil" not in identitas["safe_reason"]
    assert "tidak ada angka" in identitas["safe_reason"].lower()


def test_pesan_tidak_menuduh_izin_saja():
    teks = safe_reason("access_denied", "table_outside_schema")
    assert "tidak ada pada skema efektif" in teks


def test_cause_lolos_allowlist_publik():
    publik = public_failure(failure("access_denied", "application_check", "sql_guard",
                                    sql_executed=False, cause="table_outside_schema"))
    assert publik["cause"] == "table_outside_schema"
    assert publik["safe_reason"] == safe_reason("access_denied", "table_outside_schema")


def test_tanpa_cause_pesan_access_denied_lama_tetap():
    assert safe_reason("access_denied") == "Permintaan membutuhkan data yang tidak diizinkan untuk akun Anda."


def test_tidak_berlaku_bila_ada_sql_dieksekusi():
    assert _identitas_tabel_di_luar_skema([_bagian([_ditolak()], dieksekusi=1)]) is None


def test_tidak_berlaku_bila_ada_penolakan_gate_lain():
    assert _identitas_tabel_di_luar_skema([_bagian([_ditolak(), _ditolak(gate="bentuk")])]) is None
    assert _identitas_tabel_di_luar_skema([_bagian([_ditolak(code="sql_parser_unsupported")])]) is None


def test_tidak_berlaku_bila_ada_bagian_tanpa_penolakan_atau_daftar_kosong():
    assert _identitas_tabel_di_luar_skema([_bagian([_ditolak()]), _bagian([])]) is None
    assert _identitas_tabel_di_luar_skema([]) is None


def test_query_meta_tidak_dihitung_sebagai_penolakan():
    assert _identitas_tabel_di_luar_skema([_bagian([_ditolak(meta=True)])]) is None
    assert _identitas_tabel_di_luar_skema(
        [_bagian([_ditolak(meta=True), _ditolak()])])["cause"] == "table_outside_schema"


def test_galat_argumen_tool_diabaikan_bila_ada_penolakan_whitelist():
    """Kasus audit 15441: tiap bagian punya penolakan "arguments" dan "whitelist"."""
    bagian = _bagian([_ditolak(gate="arguments", code="generation_failure"), _ditolak()])
    assert _identitas_tabel_di_luar_skema([bagian, bagian])["cause"] == "table_outside_schema"


def test_hanya_galat_argumen_tanpa_whitelist_bukan_penolakan_skema():
    assert _identitas_tabel_di_luar_skema(
        [_bagian([_ditolak(gate="arguments", code="generation_failure")])]) is None
