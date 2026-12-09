from app.services.katalog_runtime import saring_kb_tercakup_katalog

KATALOG = {"work_order_valid": {"metrik": [
    {"kode": "kunjungan_servis", "nama": "Kunjungan servis", "sinonim": ["unit entry"]}]}}


def test_glosarium_yang_sama_dengan_metrik_katalog_disaring():
    item = [
        {"id": "glossary:48", "jenis": "glosarium", "judul": "Unit  Entry"},
        {"id": "definition:srvt_wo:kunjungan servis", "jenis": "glosarium", "judul": "kunjungan servis"},
        {"id": "note:x", "jenis": "glosarium", "judul": "srvt_wo.nomor"},
        {"id": "runtime:rules", "jenis": "aturan_global", "judul": "kunjungan servis"},
        {"id": "g:selalu", "jenis": "glosarium", "judul": "unit entry", "selalu": True},
    ]
    sisa = [i["id"] for i in saring_kb_tercakup_katalog(item, KATALOG)]
    assert sisa == ["note:x", "runtime:rules", "g:selalu"]


def test_tanpa_katalog_kb_utuh():
    item = [{"id": "glossary:48", "jenis": "glosarium", "judul": "unit entry"}]
    assert saring_kb_tercakup_katalog(item, {}) == item
