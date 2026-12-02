"""Susunan KB berawalan stabil agar cache provider bisa dipakai antar-pertanyaan.

Dasar: audit run #73/#74 (PROGRES 3ex) menunjukkan 78 dari 91 item KB identik pada
semua pertanyaan, tetapi urutan pemilihan dan hitungan di header memutus awalan
teks di dekat permulaan. Perubahan ini hanya mengatur urutan; item yang dikirim,
isi tiap item, dan hasil pemilihan tidak berubah.
"""
import asyncio

from app.services.conversation_intent import PENANDA_KB_DOMAIN, PENANDA_KB_KHAS
from app.services.vanna_context import item_dasar_ids, retrieve_runtime_items
from app.services.agen.kb_context import _baris_item, susun_teks_kb, susun_teks_kb_stabil
from app.services.agen.kb_injector_tool import KBInjectorEnhancer

PERTANYAAN = "Berapa total omzet penjualan unit tahun 2025?"


def _item(id_, jenis, judul="", isi="isi", tabel=(), **tambahan):
    return {"id": id_, "jenis": jenis, "judul": judul or f"judul {id_}", "isi": isi,
            "tabel": list(tabel), "sumber": "uji", **tambahan}


def _sumber():
    return [
        _item("r1", "aturan_domain", "aturan umum", selalu=True),
        _item("s1", "skema", "untt_penjualan", "tanggal: date", ["untt_penjualan"]),
        _item("rel1", "relasi", "penjualan ke pelanggan", "join", ["untt_penjualan", "glbm_customer"]),
        _item("g1", "glosarium", "omzet penjualan unit", "definisi omzet"),
        _item("g2", "glosarium", "piutang", "sisa piutang"),
        _item("g3", "glosarium", "omzet penjualan unit warna", "definisi warna", ["untm_warna"]),
        _item("s2", "skema", "untm_warna", "kode: text", ["untm_warna"]),
        _item("s4", "skema", "untm_tipe", "kode: text", ["untm_tipe"]),
        _item("s3", "skema", "srvt_wo", "tanggal: date", ["srvt_wo"]),
    ]


# --- pemilihan: tidak berubah, hanya mencatat item khas ---------------------

def test_pemilihan_sama_dengan_atau_tanpa_pencatatan_khas():
    sumber = _sumber()
    tanpa = retrieve_runtime_items(sumber, PERTANYAAN)
    khas: set = set()
    dengan = retrieve_runtime_items(sumber, PERTANYAAN, khas_ids=khas)
    assert [i["id"] for i in dengan] == [i["id"] for i in tanpa]
    assert all(a is b for a, b in zip(dengan, tanpa))


def test_item_inti_dan_khas_dibedakan_menurut_alasan_terpilih():
    khas: set = set()
    terpilih = {i["id"] for i in retrieve_runtime_items(_sumber(), PERTANYAAN, khas_ids=khas)}
    assert {"r1", "s1", "rel1", "g1", "g3", "s2"} <= terpilih
    assert not {"g2", "s3"} & terpilih
    # selalu, tabel domain, dan relasi pada tabel inti = inti
    assert not {"r1", "s1", "rel1"} & khas
    # dipilih karena kata pertanyaan (dan skema turunannya) = khas
    assert {"g1", "g3", "s2"} <= khas
    # untm_tipe adalah tabel utama domain penjualan: skemanya inti, bukan khas
    assert "s4" in terpilih and "s4" not in khas


# --- penyusun: awalan identik, isi utuh -------------------------------------

def _indeks(sumber):
    return {it["id"]: n for n, it in enumerate(sumber)}


def test_awalan_teks_identik_selama_item_inti_sama():
    sumber = _sumber()
    indeks = _indeks(sumber)
    inti = [sumber[0], sumber[1], sumber[2]]
    a = susun_teks_kb_stabil(inti + [sumber[3]], {"g1"}, indeks, PENANDA_KB_KHAS)
    b = susun_teks_kb_stabil(inti + [sumber[5], sumber[6]], {"g3", "s2"}, indeks, PENANDA_KB_KHAS)
    awal_a, pemisah_a, _ = a.partition(PENANDA_KB_KHAS)
    awal_b, pemisah_b, _ = b.partition(PENANDA_KB_KHAS)
    assert pemisah_a and pemisah_b
    assert awal_a == awal_b
    assert "g1" in a and "g1" not in b


def test_urutan_masukan_tidak_memengaruhi_teks():
    sumber = _sumber()
    indeks = _indeks(sumber)
    satu = susun_teks_kb_stabil([sumber[3], sumber[1], sumber[0], sumber[2]], {"g1"}, indeks, PENANDA_KB_KHAS)
    dua = susun_teks_kb_stabil([sumber[2], sumber[0], sumber[3], sumber[1]], {"g1"}, indeks, PENANDA_KB_KHAS)
    assert satu == dua


def test_header_jenis_tanpa_hitungan_item_dan_tanpa_penanda_bila_tak_ada_khas():
    sumber = _sumber()
    teks = susun_teks_kb_stabil(sumber[:3], set(), _indeks(sumber), PENANDA_KB_KHAS)
    assert " item)" not in teks
    assert PENANDA_KB_KHAS.strip() not in teks


def test_setiap_item_ditulis_tepat_sekali_dengan_isi_yang_sama_seperti_penyusun_lama():
    sumber = _sumber()
    pilihan = [sumber[i] for i in (0, 1, 2, 3, 5, 6)]
    baru = susun_teks_kb_stabil(pilihan, {"g1", "g3", "s2"}, _indeks(sumber), PENANDA_KB_KHAS)
    lama = susun_teks_kb(pilihan)
    for item in pilihan:
        blok = "\n".join(_baris_item(item))
        assert baru.count(blok) == 1
        assert lama.count(blok) == 1


def test_penyusun_lama_tetap_menulis_hitungan_item_di_header():
    teks = susun_teks_kb([_item("g1", "glosarium")])
    assert "## GLOSARIUM & DEFINISI METRIK (1 item)" in teks
    assert "- [g1] judul g1" in teks


# --- enhancer: dua pertanyaan, awalan sama ----------------------------------

def test_enhancer_runtime_memberi_awalan_sama_untuk_pertanyaan_serupa():
    sumber = _sumber()
    enhancer = KBInjectorEnhancer(runtime_items=sumber, catatan=[])
    a = asyncio.run(enhancer.enhance_system_prompt("SYS", PERTANYAAN, None))
    b = asyncio.run(enhancer.enhance_system_prompt(
        "SYS", "Berapa total omzet penjualan unit warna tahun 2024?", None))
    assert a.startswith("SYS") and b.startswith("SYS")
    awal_a, _, _ = a.partition(PENANDA_KB_KHAS)
    awal_b, _, _ = b.partition(PENANDA_KB_KHAS)
    assert awal_a == awal_b
    assert "r1" in awal_a and "s1" in awal_a and "rel1" in awal_a


def test_enhancer_tanpa_runtime_items_tetap_memakai_penyusun_lama():
    enhancer = KBInjectorEnhancer(runtime_items=None, catatan=[])
    hasil = asyncio.run(enhancer.enhance_system_prompt("SYS", PERTANYAAN, None))
    assert PENANDA_KB_KHAS.strip() not in hasil


# --- himpunan dasar: dibagi lintas domain ------------------------------------

PERTANYAAN_SERVIS = "Berapa total nilai faktur servis tahun 2025?"


def _sumber_dua_domain():
    sumber = _sumber()
    sumber.append(_item("s5", "skema", "srvt_faktur", "tanggal: date", ["srvt_faktur"]))
    sumber.append(_item("g4", "glosarium", "faktur servis", "definisi faktur servis", ["srvt_faktur"]))
    return sumber


def test_himpunan_dasar_tidak_bergantung_pada_pertanyaan():
    sumber = _sumber_dua_domain()
    pertama = item_dasar_ids(sumber)
    assert pertama == item_dasar_ids(sumber)
    assert "r1" in pertama  # item selalu masuk dasar
    assert "g2" not in pertama and "s3" not in pertama  # tidak terpilih tanpa kata domain


def test_dasar_domain_dan_khas_disajikan_berurutan_dengan_penanda():
    sumber = _sumber_dua_domain()
    teks = susun_teks_kb_stabil(
        [sumber[0], sumber[1], sumber[3]], {"g1"}, _indeks(sumber), PENANDA_KB_KHAS,
        dasar_ids={"r1"}, penanda_domain=PENANDA_KB_DOMAIN)
    urutan = [teks.index("[r1]"), teks.index(PENANDA_KB_DOMAIN.strip()), teks.index("[s1]"),
              teks.index(PENANDA_KB_KHAS.strip()), teks.index("[g1]")]
    assert urutan == sorted(urutan)


def test_dasar_sama_lintas_domain_walau_tambahan_domain_berbeda():
    sumber = _sumber_dua_domain()
    indeks = _indeks(sumber)
    jual = susun_teks_kb_stabil([sumber[0], sumber[1], sumber[2]], set(), indeks,
                                PENANDA_KB_KHAS, dasar_ids={"r1"}, penanda_domain=PENANDA_KB_DOMAIN)
    servis = susun_teks_kb_stabil([sumber[0], sumber[-2], sumber[-1]], set(), indeks,
                                  PENANDA_KB_KHAS, dasar_ids={"r1"}, penanda_domain=PENANDA_KB_DOMAIN)
    awal_jual = jual.split(PENANDA_KB_DOMAIN)[0]
    awal_servis = servis.split(PENANDA_KB_DOMAIN)[0]
    assert awal_jual == awal_servis and "[r1]" in awal_jual
    assert jual != servis


def test_tanpa_dasar_penyusun_berperilaku_seperti_sebelumnya():
    sumber = _sumber()
    indeks = _indeks(sumber)
    pilihan = [sumber[0], sumber[1], sumber[3]]
    lama = susun_teks_kb_stabil(pilihan, {"g1"}, indeks, PENANDA_KB_KHAS)
    baru = susun_teks_kb_stabil(pilihan, {"g1"}, indeks, PENANDA_KB_KHAS,
                                dasar_ids=None, penanda_domain=PENANDA_KB_DOMAIN)
    assert lama == baru
    assert PENANDA_KB_DOMAIN.strip() not in baru


def test_enhancer_runtime_membagi_dasar_antar_domain_dan_tidak_mengubah_item_terkirim():
    sumber = _sumber_dua_domain()
    enhancer = KBInjectorEnhancer(runtime_items=sumber, catatan=[])
    a = asyncio.run(enhancer.enhance_system_prompt("SYS", PERTANYAAN, None))
    b = asyncio.run(enhancer.enhance_system_prompt("SYS", PERTANYAAN_SERVIS, None))
    def awal(teks):
        # Potong di penanda pertama yang ada (domain atau khas).
        posisi = [teks.index(m) for m in (PENANDA_KB_DOMAIN, PENANDA_KB_KHAS) if m in teks]
        return teks[:min(posisi)] if posisi else teks

    assert awal(a) == awal(b) and "[r1]" in awal(a)
    # Item yang terkirim sama dengan hasil pemilihan; hanya penyajiannya yang bertingkat.
    for pertanyaan, teks in ((PERTANYAAN, a), (PERTANYAAN_SERVIS, b)):
        for item in retrieve_runtime_items(sumber, pertanyaan):
            assert "\n".join(_baris_item(item)) in teks
