"""Bukti kesetaraan B2: tab Panggilan LLM dan Query SQL membaca tabel anak, jawabannya sama dengan kueri JSON lama.

Kueri lama (`jsonb_array_elements` atas `ai_json_filter`, jalur cepat dan penuh) ada di `tests/audit_turunan_lama.py`,
fotokopi beku dari commit 451d2e1. Keduanya dijalankan dengan pembangun filter dasar dan parameter yang sama, lalu
dibandingkan baris demi baris (semua kunci respons, nilai, id baris, urutan) dan total.

Satu transaksi bersama (modul, `repeatable read`) yang selalu di-rollback: migrasi 055/056/057/059 dipasang bila belum
ada, `scripts/isi_audit_log.isi_kepala` dan `isi_anak` mengisi kepala dan tabel anak SEKALI (tabel anak core DB dev
kosong sampai pemilik menjalankan backfill; isi hanya ada di transaksi ini). Tidak ada yang pernah di-commit ke
database dev dan CLI skrip tidak dijalankan. Waktu: backfill 20-65 detik untuk ~20 ribu log nyata ditambah
perbandingan (kueri lama jalur penuh 1-5 detik per panggilan di periode Semua); keseluruhan modul ~4 menit (belasan
menit bila mesin sedang sibuk atau dengan `AUDIT_KESETARAAN_PENUH=1`).

Pembagian: `test_192_kombinasi_identik_tanpa_fanout` membandingkan SEMUA kombinasi pada log tanpa kunci `tab_*`
(baris anak log ber-`tab_*` dibuang dari sisi baru di savepoint dan log itu dikecualikan dari sisi lama lewat
`kondisi_tambahan`; metode ini dipilih karena tidak mengubah kode aplikasi dan membuktikan persamaan total tanpa
menyaring di Python. Id log fan-out dihitung sekali ke tabel sementara `_fanout_uji` di savepoint, karena ekspresi
`jsonb_object_keys` per baris membuat kueri lama 3x lebih lambat).
`test_fanout_selisih_hanya_baris_bertab` memeriksa log ber-`tab_*`: baris `tab = ''` identik dengan kueri lama dan
selisih baru-dikurangi-lama persis baris `tab <> ''`.
"""
from __future__ import annotations

import asyncio
import importlib.util
import itertools
import math
import os
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

import pytest

from app.services import audit_log_turunan as baru
from tests import audit_turunan_lama as lama
from tests.test_sql_router_integrasi import _pasang_055, _pasang_056, _pasang_057, _pasang_059, _semai_log

pytestmark = pytest.mark.integration

AKAR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("isi_audit_log", AKAR / "scripts" / "isi_audit_log.py")
isi_audit_log = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(isi_audit_log)

# Log punya kunci `tab_*` tingkat atas (tab_stage_timing, tab_sql_attempts, tab_failures, ...). CASE menjaga agar
# `jsonb_object_keys` tidak dievaluasi pada JSON yang bukan objek. Ekspresi ini mahal (membuka JSON tiap log), jadi
# dihitung SEKALI ke tabel sementara `_fanout_uji` (di savepoint tes); kueri memakai anti/semi join ke tabel itu.
_FANOUT_ISI = ("(CASE WHEN jsonb_typeof(al.ai_json_filter) = 'object' THEN EXISTS ("
               "SELECT 1 FROM jsonb_object_keys(al.ai_json_filter) k WHERE k LIKE 'tab\\_%') ELSE false END)")
FANOUT_SQL = "EXISTS (SELECT 1 FROM _fanout_uji f WHERE f.id = al.id)"
TANPA_FANOUT_SQL = f"NOT {FANOUT_SQL}"
PENUH = bool(os.environ.get("AUDIT_KESETARAAN_PENUH"))  # grid penuh (jauh lebih lama) bila diset


async def _buat_tabel_fanout(conn):
    await conn.execute(f"CREATE TEMP TABLE _fanout_uji AS SELECT al.id FROM audit_logs al WHERE {_FANOUT_ISI}")
    await conn.execute("CREATE UNIQUE INDEX ON _fanout_uji (id)")
    await conn.execute("ANALYZE _fanout_uji")


WAKTU: dict = {}  # detik backfill di fixture, dicetak oleh tes
MINIMAL_LOG = 200  # di bawah ini data nyata terlalu sedikit untuk bukti yang bermakna: tes dilewati


# ---------------------------------------------------------------------------
# fixture: satu transaksi modul, backfill sekali
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def db():
    """(loop, koneksi) dalam transaksi snapshot yang di-rollback saat modul selesai; kepala dan anak sudah terisi."""
    from tests.test_fase1_integrasi import _conn
    loop = asyncio.new_event_loop()
    tampung = {}

    async def buka():
        conn = await _conn()
        tampung["conn"] = conn
        tx = conn.transaction(isolation="repeatable_read")
        await tx.start()
        tampung["tx"] = tx
        for pasang in (_pasang_055, _pasang_056, _pasang_057, _pasang_059):
            await pasang(conn)
        t0 = time.perf_counter()
        await isi_audit_log.isi_kepala(conn)
        await isi_audit_log.isi_anak(conn)
        WAKTU["backfill"] = time.perf_counter() - t0
        assert await conn.fetchval("SELECT count(*) FROM audit_logs "
                                   "WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL") == 0

    try:
        loop.run_until_complete(buka())
        yield loop, tampung["conn"]
    finally:
        async def tutup():
            if "tx" in tampung:
                await tampung["tx"].rollback()
            if "conn" in tampung:
                await tampung["conn"].close()
        loop.run_until_complete(tutup())
        loop.close()


def _jalan(db, fungsi):
    loop, conn = db
    return loop.run_until_complete(fungsi(conn))


async def _savepoint(conn, fungsi):
    """Jalankan `fungsi` lalu batalkan semua perubahannya (savepoint di dalam transaksi modul)."""
    sp = conn.transaction()
    await sp.start()
    try:
        return await fungsi()
    finally:
        await sp.rollback()


# ---------------------------------------------------------------------------
# pembanding baris
# ---------------------------------------------------------------------------
def _beda(a, b, jalur="", selisih_tipe=None):
    """Perbedaan pertama antara dua nilai JSON-like (jalur, a, b), atau None bila sama.

    Ketat: bool tidak sama dengan angka, urutan list dihitung, kunci dict harus sama. Satu kelonggaran: `int` dan
    `float` bernilai sama dianggap sama (spec 5.5: durasi `12.0` tampil `12`); kemunculannya dicatat di
    `selisih_tipe` supaya tes bisa membatasi di mana itu boleh terjadi."""
    if isinstance(a, bool) or isinstance(b, bool):
        return None if (isinstance(a, bool) and isinstance(b, bool) and a == b) else (jalur, a, b)
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return (jalur + "{kunci}", sorted(a.keys() ^ b.keys()), None)
        for k in a:
            d = _beda(a[k], b[k], f"{jalur}.{k}", selisih_tipe)
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return (jalur + "[len]", len(a), len(b))
        for n, (x, y) in enumerate(zip(a, b)):
            d = _beda(x, y, f"{jalur}[{n}]", selisih_tipe)
            if d:
                return d
        return None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if type(a) is not type(b) and selisih_tipe is not None:
            selisih_tipe.add(jalur)
        return None if a == b else (jalur, a, b)
    return None if (type(a) is type(b) and a == b) else (jalur, a, b)


def _bandingkan_halaman(ket, lama_h, baru_h, selisih_tipe, *, tab_kosong=True):
    """Total, halaman, dan setiap baris identik; baris baru boleh punya satu kunci ekstra `tab` (harus '')."""
    for kunci in ("total", "page", "per_page"):
        assert lama_h[kunci] == baru_h[kunci], (ket, kunci, lama_h[kunci], baru_h[kunci])
    assert len(lama_h["data"]) == len(baru_h["data"]), (ket, "jumlah baris", len(lama_h["data"]), len(baru_h["data"]))
    for n, (l, b) in enumerate(zip(lama_h["data"], baru_h["data"])):
        if tab_kosong:
            assert b["tab"] == "", (ket, n, "baris bertab pada log tanpa fan-out", b["id"])
        b2 = {k: v for k, v in b.items() if k != "tab"}
        d = _beda(l, b2, "", selisih_tipe)
        assert d is None, (ket, f"baris {n}", f"id lama={l['id']} baru={b['id']}", d)


def _tanpa_tab(baris):
    return [{k: v for k, v in r.items() if k != "tab"} for r in baris]


# ---------------------------------------------------------------------------
# bahan kombinasi dari data nyata
# ---------------------------------------------------------------------------
async def _bahan(conn):
    """Nilai filter nyata (bukan karangan): dari baris anak tab '' yang sudah terisi dan dari log induknya."""
    async def top(sql, n=2):
        return [r[0] for r in await conn.fetch(sql + f" LIMIT {n}")]

    dari_llm = "FROM audit_llm_panggilan WHERE tab = '' AND {kolom} IS NOT NULL GROUP BY 1 ORDER BY count(*) DESC"
    dari_sql = "FROM audit_sql_percobaan WHERE tab = '' AND {kolom} IS NOT NULL {tambah} GROUP BY 1 ORDER BY count(*) DESC"
    provider = await top("SELECT provider_model " + dari_llm.format(kolom="provider_model"), 3)
    pengguna = await top(
        "SELECT u.username FROM audit_logs al JOIN users u ON u.id = al.user_id "
        "WHERE EXISTS (SELECT 1 FROM audit_llm_panggilan a WHERE a.audit_id = al.id) GROUP BY 1 "
        "ORDER BY count(*) DESC", 1)
    cabang = await top(
        "SELECT al.branch_code FROM audit_logs al WHERE EXISTS (SELECT 1 FROM audit_sql_percobaan a "
        "WHERE a.audit_id = al.id) AND al.branch_code <> '' GROUP BY 1 ORDER BY count(*) DESC", 1)
    maks = await conn.fetchval("SELECT max(created_at)::date FROM audit_logs")
    return {
        "fase": await top("SELECT fase " + dari_llm.format(kolom="fase")),
        "hasil_llm": await top("SELECT hasil " + dari_llm.format(kolom="hasil")),
        "provider": provider, "pengguna": pengguna, "cabang": cabang,
        "hasil_sql": await top("SELECT hasil " + dari_sql.format(kolom="hasil", tambah="")),
        "gerbang": await top("SELECT gate " + dari_sql.format(kolom="gate", tambah="AND gate <> ''")),
        "maks": maks,
    }


def _fragmen(nilai: str) -> str:
    """Potongan teks nyata dari nilai provider (sebelum '/' bila ada), untuk pencarian ILIKE sebagian."""
    return nilai.split("/")[0] if "/" in nilai else nilai[: max(3, len(nilai) // 2)]


def _filter_llm(b):
    f = {"tanpa filter": {}}
    if b["fase"]:
        f["fase"] = {"fase": b["fase"][:1]}
        f["dua fase"] = {"fase": b["fase"]}
    if b["hasil_llm"]:
        f["hasil"] = {"hasil": b["hasil_llm"][:1]}
    if b["provider"]:
        f["provider penuh"] = {"provider": b["provider"][:1]}
        f["provider sebagian"] = {"provider": [_fragmen(b["provider"][-1])]}
        f["q provider"] = {"q": _fragmen(b["provider"][0])}
    if b["pengguna"]:
        f["q pengguna"] = {"q": b["pengguna"][0]}
    if b["fase"] and b["hasil_llm"] and b["provider"] and b["cabang"]:
        f["gabungan"] = {"fase": b["fase"][:1], "hasil": b["hasil_llm"][:1], "provider": [_fragmen(b["provider"][0])],
                         "branch_code": b["cabang"][0]}
    return f


def _filter_sql(b):
    f = {"tanpa filter": {}}
    if b["hasil_sql"]:
        f["hasil"] = {"hasil": b["hasil_sql"][:1]}
        f["dua hasil"] = {"hasil": b["hasil_sql"]}
    if b["gerbang"]:
        f["gerbang"] = {"gerbang": b["gerbang"][:1]}
        f["dua gerbang"] = {"gerbang": b["gerbang"]}
    f["q kata SQL"] = {"q": "join"}
    if b["pengguna"]:
        f["q pengguna"] = {"q": b["pengguna"][0]}
    if b["hasil_sql"] and b["gerbang"] and b["cabang"]:
        f["gabungan"] = {"hasil": b["hasil_sql"][-1:], "gerbang": b["gerbang"][:1], "branch_code": b["cabang"][0]}
    return f


SUMBER = ("semua", "pengguna", "uji")
ARAH = ("asc", "desc")
BENTUK_DASAR = ("hal1_ukuran20", "hal2_ukuran7", "terakhir_ukuran7", "lewat_akhir_ukuran20")
BENTUK_FILTER = ("hal1_ukuran20", "terakhir_ukuran7")
BENTUK_RINGKAS = ("hal1_ukuran20", "hal2_ukuran7", "terakhir_ukuran7")  # bergilir per kelompok berfilter
FILTER_DURASI = ("fase", "gabungan")  # filter yang juga diuji dengan urut durasi (grid ringkas)
FILTER_SEMUA = ("fase", "hasil", "gerbang", "q kata SQL", "gabungan")  # filter yang juga diuji di periode Semua (ringkas)


def _bentuk(nama: str, total: int) -> tuple[int, int]:
    """(halaman, ukuran) untuk satu bentuk; `terakhir` dan `lewat_akhir` bergantung pada total hasil kueri."""
    if nama == "hal1_ukuran20":
        return 1, 20
    if nama == "hal2_ukuran7":
        return 2, 7
    if nama == "terakhir_ukuran7":
        return max(1, math.ceil(total / 7)), 7
    return math.ceil(total / 20) + 1, 20


def _kombinasi(tab: str, filters: dict, periode: dict, penuh: bool):
    """Semua kombinasi sebuah tab.

    Tanpa filter: sumber x arah x urutan x periode x empat bentuk halaman. Berfilter, grid penuh: semua periode dan dua
    bentuk halaman. Grid ringkas (bawaan; kueri lama jalur penuh di periode Semua 3-10 detik per panggilan):
    periode Semua hanya untuk sumber `semua` arah `desc` dan `FILTER_SEMUA`, urutan durasi hanya untuk
    `FILTER_DURASI`, dan satu bentuk halaman per kelompok yang bergilir (halaman 1, halaman 2, terakhir). Tanpa
    filter dengan urutan durasi di periode Semua memakai dua bentuk halaman."""
    urutan = ("created_at", "durasi") if tab == "llm" else ("created_at",)
    giliran = itertools.count()
    for nama_filter, isi in filters.items():
        dasar = nama_filter == "tanpa filter"
        for sumber, arah, kunci_urut, (nama_periode, kw_periode) in itertools.product(
                SUMBER, ARAH, urutan, periode.items()):
            if not dasar and not penuh:
                if nama_periode == "semua" and not (
                        sumber == "semua" and arah == "desc" and nama_filter in FILTER_SEMUA):
                    continue
                if kunci_urut == "durasi" and nama_filter not in FILTER_DURASI:
                    continue
            if dasar and not penuh and nama_periode == "semua" and kunci_urut == "durasi":
                bentuk = BENTUK_FILTER  # kueri lama jalur penuh di periode Semua paling mahal: dua bentuk cukup
            elif dasar:
                bentuk = BENTUK_DASAR
            elif penuh:
                bentuk = BENTUK_FILTER
            else:
                bentuk = (BENTUK_RINGKAS[next(giliran) % len(BENTUK_RINGKAS)],)
            for nama_bentuk in bentuk:
                yield {"tab": tab, "filter": nama_filter, "sumber": sumber, "arah": arah, "urut": kunci_urut,
                       "periode": nama_periode, "bentuk": nama_bentuk,
                       "kw": {**isi, **kw_periode, "sumber": sumber, "sort_dir": arah, "sort_by": kunci_urut}}


# ---------------------------------------------------------------------------
# (1) kesetaraan seluruh kombinasi pada log tanpa fan-out
# ---------------------------------------------------------------------------
async def _uji_kombinasi(conn):
    if await conn.fetchval("SELECT count(*) FROM audit_logs") < MINIMAL_LOG:
        pytest.skip("butuh data log nyata (>= %d log) di core DB" % MINIMAL_LOG)
    async def tanpa_fanout():
        # sisi baru: baris anak log ber-`tab_*` dibuang; sisi lama: log yang sama dikecualikan lewat kondisi_tambahan
        await _buat_tabel_fanout(conn)
        for tabel in ("audit_llm_panggilan", "audit_sql_percobaan"):
            await conn.execute(f"DELETE FROM {tabel} WHERE audit_id IN (SELECT id FROM _fanout_uji)")
        bahan = await _bahan(conn)
        maks = bahan["maks"]
        periode = {"semua": {}, "sempit": {"parsed_from": maks - timedelta(days=14), "parsed_to": maks}}
        if PENUH:
            periode["sedang"] = {"parsed_from": maks - timedelta(days=45), "parsed_to": maks}
        fungsi = {"llm": (lama.cari_llm_lama, baru.cari_llm), "sql": (lama.cari_sql_lama, baru.cari_sql)}
        filters = {"llm": _filter_llm(bahan), "sql": _filter_sql(bahan)}
        statistik: dict = {"kombinasi": 0, "tidak_kosong": 0, "tidak_kosong_di_luar_lewat_akhir": 0,
                           "di_luar_lewat_akhir": 0, "per_tab": {}, "tipe_berbeda": set(), "waktu": {}}
        selisih_tipe: set = statistik["tipe_berbeda"]
        t0 = time.perf_counter()
        for tab in ("llm", "sql"):
            lama_fn, baru_fn = fungsi[tab]
            per_tab = statistik["per_tab"].setdefault(tab, {"kombinasi": 0, "tidak_kosong": 0, "filter": {}, "sumber": {},
                                                           "urut": {}, "periode": {}})
            for k in _kombinasi(tab, filters[tab], periode, PENUH):
                # `terakhir`/`lewat_akhir` memakai total sisi baru; bila salah, perbandingan total di bawah menggagalkan
                total = (await baru_fn(conn, page=1, per_page=1, **k["kw"]))["total"]
                halaman, ukuran = _bentuk(k["bentuk"], total)
                ket = {kk: vv for kk, vv in k.items() if kk != "kw"}
                ket["halaman"], ket["ukuran"] = halaman, ukuran
                t1 = time.perf_counter()
                lama_h = await lama_fn(conn, page=halaman, per_page=ukuran, kondisi_tambahan=TANPA_FANOUT_SQL,
                                       **k["kw"])
                kunci_waktu = f"{tab}/{k['periode']}/{k['urut']}/{'dasar' if k['filter'] == 'tanpa filter' else 'filter'}"
                statistik["waktu"][kunci_waktu] = statistik["waktu"].get(kunci_waktu, 0.0) + time.perf_counter() - t1
                baru_h = await baru_fn(conn, page=halaman, per_page=ukuran, **k["kw"])
                _bandingkan_halaman(ket, lama_h, baru_h, selisih_tipe)
                ada = bool(lama_h["data"])
                statistik["kombinasi"] += 1
                per_tab["kombinasi"] += 1
                if k["bentuk"] != "lewat_akhir_ukuran20":
                    statistik["di_luar_lewat_akhir"] += 1
                    statistik["tidak_kosong_di_luar_lewat_akhir"] += ada
                if ada:
                    statistik["tidak_kosong"] += 1
                    per_tab["tidak_kosong"] += 1
                    for dimensi, nilai in (("filter", k["filter"]), ("sumber", k["sumber"]), ("urut", k["urut"]),
                                           ("periode", k["periode"])):
                        per_tab[dimensi][nilai] = per_tab[dimensi].get(nilai, 0) + 1
        statistik["detik"] = time.perf_counter() - t0
        statistik["bahan"] = {k: v for k, v in bahan.items() if k != "maks"}
        return statistik, filters, periode

    return await _savepoint(conn, tanpa_fanout)


def test_192_kombinasi_identik_tanpa_fanout(db):
    """Tab LLM dan SQL lama (JSON) dan baru (tabel anak) identik pada log tanpa `tab_*`: 243 kombinasi pada data dev.

    Dimensi: sumber (semua/pengguna/uji) x arah (asc/desc) x urutan (LLM: created_at dan durasi; SQL: created_at) x
    periode (semua dan 14 hari terakhir data; grid penuh menambah 45 hari) x filter nyata (tanpa filter, fase, dua
    fase, hasil, provider penuh/sebagian, q provider, q pengguna, gabungan; SQL: hasil, dua hasil, gerbang, dua
    gerbang, q kata SQL, q pengguna, gabungan) x bentuk halaman (halaman 1 ukuran 20, halaman 2 ukuran 7, halaman
    terakhir ukuran 7, lewat halaman terakhir ukuran 20). Grid bawaan (ringkas, `_kombinasi`) menjalankan 243
    kombinasi pada data dev saat ini (LLM 149, SQL 94; jumlah pastinya dicetak dengan `pytest -s` dan dijaga `>= 192`);
    `AUDIT_KESETARAAN_PENUH=1` menjalankan grid penuh (~500 kombinasi, belasan menit). Kueri lama memakai jalur
    cepat/penuh seperti dulu (urutan durasi, filter, dan q selalu jalur penuh). Setiap baris dibandingkan penuh: semua
    kunci, id, urutan, angka, `trace`/`attempt`. Tolok vakuum: mayoritas kombinasi (di luar halaman lewat-akhir yang
    memang kosong) harus berisi data, dan setiap filter, sumber, urutan, dan periode harus menghasilkan data di
    minimal satu kombinasi per tab. Waktu: ~4 menit (backfill 20-65 dtk, perbandingan ~3-9 menit tergantung beban)."""
    statistik, filters, periode = _jalan(db, _uji_kombinasi)
    assert statistik["kombinasi"] >= 192, statistik["kombinasi"]
    for tab in ("llm", "sql"):
        per_tab = statistik["per_tab"][tab]
        assert per_tab["kombinasi"] >= 40, (tab, per_tab["kombinasi"])
        assert per_tab["tidak_kosong"] > per_tab["kombinasi"] // 2, (tab, per_tab)
        for dimensi, nilai_semua in (("filter", filters[tab].keys()), ("sumber", SUMBER),
                                     ("urut", ("created_at", "durasi") if tab == "llm" else ("created_at",)),
                                     ("periode", periode.keys())):
            kosong = [n for n in nilai_semua if not per_tab[dimensi].get(n)]
            assert not kosong, (tab, dimensi, "tidak pernah menghasilkan data (kesetaraan vakuum)", kosong)
    assert statistik["tidak_kosong_di_luar_lewat_akhir"] * 10 > statistik["di_luar_lewat_akhir"] * 5
    # `12.0` lama vs `12` baru (spec 5.5) hanya boleh pada durasi
    assert all(p.endswith(".durasi_ms") for p in statistik["tipe_berbeda"]), statistik["tipe_berbeda"]
    print(f"\n[kesetaraan] backfill {WAKTU.get('backfill', 0.0):.0f} dtk; {statistik['kombinasi']} kombinasi "
          f"(LLM {statistik['per_tab']['llm']['kombinasi']}, SQL {statistik['per_tab']['sql']['kombinasi']}), "
          f"{statistik['tidak_kosong']} berisi data, {statistik['detik']:.0f} dtk; "
          f"detik kueri lama per kelompok: { {k: round(v) for k, v in sorted(statistik['waktu'].items())} }; "
          f"beda tipe int/float: {sorted(statistik['tipe_berbeda'])}; bahan filter: {statistik['bahan']}")


# ---------------------------------------------------------------------------
# (2) log ber-`tab_*`: baris tab '' identik, selisih persis baris tab <> ''
# ---------------------------------------------------------------------------
_EKSPEKTASI_LLM = (
    "SELECT count(*) FROM audit_logs al, LATERAL jsonb_each(CASE WHEN jsonb_typeof(al.ai_json_filter->'tab_stage_timing')"
    " = 'object' THEN al.ai_json_filter->'tab_stage_timing' ELSE '{}'::jsonb END) AS e(tab, timing), "
    "LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(e.timing) = 'object' AND "
    "jsonb_typeof(e.timing->'llm_call_trace') = 'array' THEN e.timing->'llm_call_trace' ELSE '[]'::jsonb END) "
    "AS x(elem) WHERE e.tab <> '' AND jsonb_typeof(x.elem) = 'object'")
_EKSPEKTASI_SQL = (
    "SELECT count(*) FROM audit_logs al, LATERAL jsonb_each(CASE WHEN jsonb_typeof(al.ai_json_filter->'tab_sql_attempts')"
    " = 'object' THEN al.ai_json_filter->'tab_sql_attempts' ELSE '{}'::jsonb END) AS e(tab, larik), "
    "LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(e.larik) = 'array' THEN e.larik ELSE '[]'::jsonb END) "
    "AS x(elem) WHERE e.tab <> '' AND jsonb_typeof(x.elem) = 'object'")


def _periksa_id_bertab(r):
    assert r["id"] == f"{r['log_id']}:{quote(r['tab'], safe='')}:{r['indeks']}", r["id"]


def _selisih(lama_baris, baru_baris, ket):
    """Pecah baris baru menjadi baris tab '' (harus sama dengan lama) dan baris bertab; kembalikan baris bertab."""
    sama = [r for r in baru_baris if r["tab"] == ""]
    bertab = [r for r in baru_baris if r["tab"] != ""]
    selisih_tipe: set = set()
    assert len(sama) == len(lama_baris), (ket, "jumlah baris tab ''", len(sama), len(lama_baris))
    for n, (l, b) in enumerate(zip(lama_baris, _tanpa_tab(sama))):
        d = _beda(l, b, "", selisih_tipe)
        assert d is None, (ket, f"baris {n}", l["id"], d)
    assert all(p.endswith(".durasi_ms") for p in selisih_tipe), (ket, selisih_tipe)
    # tidak ada yang hilang di sisi baru, dan baris bertab tidak menabrak id lama
    id_lama = {r["id"] for r in lama_baris}
    id_baru = [r["id"] for r in baru_baris]
    assert id_lama <= set(id_baru), (ket, "id lama hilang di sisi baru")
    assert len(id_baru) == len(set(id_baru)), (ket, "id baris ganda")
    assert not ({r["id"] for r in bertab} & id_lama), (ket, "id baris bertab menabrak id lama")
    for r in bertab:
        _periksa_id_bertab(r)
    return bertab


async def _uji_fanout_nyata(conn):
    await _buat_tabel_fanout(conn)
    ids = [r["id"] for r in await conn.fetch("SELECT id FROM _fanout_uji")]
    ids_set = set(ids)
    hasil = {}
    for tab, lama_fn, baru_fn, ekspektasi in (
            ("llm", lama.cari_llm_lama, baru.cari_llm, _EKSPEKTASI_LLM),
            ("sql", lama.cari_sql_lama, baru.cari_sql, _EKSPEKTASI_SQL)):
        # sisi lama: hanya log ber-tab_*; sisi baru: semua log, lalu disaring ke log yang sama
        kw = dict(page=1, per_page=10 ** 6, sumber="semua", sort_dir="desc")
        lama_f = await lama_fn(conn, kondisi_tambahan=FANOUT_SQL, **kw)
        baru_semua = await baru_fn(conn, **kw)
        lama_semua = await lama_fn(conn, **kw)
        baru_f = [r for r in baru_semua["data"] if r["log_id"] in ids_set]
        assert lama_f["total"] == len(lama_f["data"])
        bertab = _selisih(lama_f["data"], baru_f, (tab, "log ber-tab_*"))
        diharapkan = await conn.fetchval(ekspektasi)  # hitungan dari JSON, bukan dari pengurai
        assert len(bertab) == diharapkan, (tab, len(bertab), diharapkan)
        # selisih total semua log = persis baris bertab
        assert baru_semua["total"] - lama_semua["total"] == len(bertab) == len(
            [r for r in baru_semua["data"] if r["tab"] != ""]), (tab, baru_semua["total"], lama_semua["total"])
        hasil[tab] = (len(ids), len(lama_f["data"]), len(bertab))
    return hasil


def _llm(durasi, fase="initial"):
    return {"phase": fase, "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": durasi}


def _atp(sql, ok=True, gate=""):
    return {"sql": sql, "ok": ok, "gate": gate}


# (nama, ai_json, generated_sql, tab LLM bertab yang diharapkan, tab SQL bertab yang diharapkan,
#  baris tab '' SQL (tunggal?))
_KASUS_FANOUT = [
    ("tunggal+fanout", {"stage_timing": {"llm_call_trace": [_llm(9)]},
                        "tab_sql_attempts": {"Stok": [_atp("SELECT s1"), 5, _atp("SELECT s2", False, "intent")],
                                             "Jual/Beli: A": [_atp("SELECT j")]},
                        "tab_stage_timing": {"Stok": {"llm_call_trace": [_llm(1), _llm(2.5, "after_tool")]},
                                             "Jual/Beli: A": {"llm_call_trace": ["x", _llm(3)]}}},
     "SELECT gabung", {("Stok", 0), ("Stok", 1), ("Jual/Beli: A", 1)}, {("Stok", 0), ("Stok", 2), ("Jual/Beli: A", 0)}, True),
    ("attempts tingkat log+fanout", {"sql_attempts": [_atp("SELECT 1"), _atp("SELECT 2", False, "eksekusi")],
                                     "tab_sql_attempts": {"T1": [_atp("SELECT t")]}}, "SELECT 1",
     set(), {("T1", 0)}, False),
    ("sql kosong+fanout", {"tab_sql_attempts": {"T2": [_atp("SELECT u")]},
                           "tab_stage_timing": {"T2": {"llm_call_trace": [_llm(4)]}}}, "",
     {("T2", 0)}, {("T2", 0)}, False),
    ("tab_failures saja", {"tab_failures": {"T3": {"code": "x"}}, "stage_timing": {"llm_call_trace": [_llm(5)]}},
     "SELECT z", set(), set(), True),
    ("attempts kosong+fanout", {"sql_attempts": [], "tab_sql_attempts": {"T4": [_atp("SELECT w")]}}, "SELECT w0",
     set(), {("T4", 0)}, True),
]


async def _uji_fanout_semai(conn):
    from tests.test_fase1_integrasi import _cabang_dan_sumber
    cabang, _ = await _cabang_dan_sumber(conn)
    total_bertab = 0
    for nama, ai, sql, llm_harap, sql_harap, ada_tunggal in _KASUS_FANOUT:
        log = await _semai_log(conn, cabang, ai, sql)
        for tab, lama_fn, baru_fn, harap in (("llm", lama.cari_llm_lama, baru.cari_llm, llm_harap),
                                             ("sql", lama.cari_sql_lama, baru.cari_sql, sql_harap)):
            kw = dict(page=1, per_page=500, sumber="semua", log=log)
            lama_h = await lama_fn(conn, **kw)
            baru_h = await baru_fn(conn, **kw)
            bertab = _selisih(lama_h["data"], baru_h["data"], (nama, tab))
            assert {(r["tab"], r["indeks"]) for r in bertab} == harap, (nama, tab)
            assert baru_h["total"] - lama_h["total"] == len(harap), (nama, tab)
            total_bertab += len(bertab)
            if tab == "sql":
                # tepi baris tunggal: log tanpa `sql_attempts` tingkat log tetapi ber-SQL: lama dan baru sama-sama
                # menghasilkan satu baris tab '' bertanda tunggal (bukan baris dari `tab_sql_attempts`)
                tunggal = [r for r in baru_h["data"] if r["tab"] == "" and r["tunggal"]]
                assert len(tunggal) == (1 if ada_tunggal else 0), (nama, "baris tunggal")
                assert len([r for r in lama_h["data"] if r["tunggal"]]) == len(tunggal), (nama, "tunggal lama")
                if tunggal:
                    assert tunggal[0]["indeks"] == 0 and tunggal[0]["id"] == f"{log}:0"
    return total_bertab


def test_fanout_selisih_hanya_baris_bertab(db):
    """Log ber-`tab_*`: baris `tab = ''` identik dengan kueri lama; baru-dikurangi-lama = persis baris `tab <> ''`.

    Data nyata: banding seluruh log ber-`tab_*`; jumlah baris bertab dicocokkan dengan hitungan langsung dari JSON
    (`jsonb_each` atas `tab_stage_timing`/`tab_sql_attempts`, bukan dari pengurai), dan selisih `total` semua log
    sama dengan jumlah itu. Data semai (di savepoint) menutup tepi yang tidak ada di data nyata: baris tunggal
    pada log fan-out tanpa `sql_attempts` tingkat log, nama tab bertanda baca, elemen bukan objek, `generated_sql`
    kosong, dan log yang hanya ber-`tab_failures`."""
    nyata = _jalan(db, lambda conn: _savepoint(conn, lambda: _uji_fanout_nyata(conn)))
    semai = _jalan(db, lambda conn: _savepoint(conn, lambda: _uji_fanout_semai(conn)))
    assert semai == 10, semai  # 6 (tunggal+fanout) + 1 + 2 + 0 + 1, dari tabel `_KASUS_FANOUT`
    print(f"\n[fan-out nyata] (log ber-tab_*, baris tingkat log, baris bertab) per tab: {nyata}; "
          f"baris bertab semai: {semai}")
