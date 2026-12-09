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


KATALOG_TABEL = {"faktur_servis_valid": {"tabel_sumber": ["srvt_faktur"], "metrik": [{"nama": "Nilai faktur servis"}]},
                 "tanpa_metrik": {"tabel_sumber": ["untt_penjualan"], "metrik": []}}


def test_definisi_bawaan_untuk_tabel_katalog_dibuang_atau_dipendekkan():
    """Katalog satu-satunya rumah rumus; definisi bawaan aplikasi hanya menyisakan nuansa di luar katalog."""
    item = [
        {"id": "d:omzet", "jenis": "glosarium", "judul": "faktur dan omzet servis", "tabel": ["srvt_faktur"],
         "isi": "Omzet = SUM(grandtotal)", "isi_bila_katalog": ""},
        {"id": "d:jasa", "jenis": "glosarium", "judul": "pendapatan jasa", "tabel": ["srvt_faktur"],
         "isi": "SUM(total_jasa) ... jasa WO berbeda", "isi_bila_katalog": "jasa WO berbeda"},
        {"id": "d:jual", "jenis": "glosarium", "judul": "penjualan", "tabel": ["untt_penjualan"],
         "isi": "SUM(hjakhir)", "isi_bila_katalog": ""},                       # dataset tanpa metrik: tetap
        {"id": "runtime:rules", "jenis": "aturan_global", "selalu": True, "isi": "Inti. A. B.",
         "kalimat_tabel": {"SRVT_FAKTUR": " A.", "untt_penjualan": " B."}},
    ]
    hasil = {i["id"]: i["isi"] for i in saring_kb_tercakup_katalog(item, KATALOG_TABEL)}
    assert hasil == {"d:jasa": "jasa WO berbeda", "d:jual": "SUM(hjakhir)", "runtime:rules": "Inti. B."}
