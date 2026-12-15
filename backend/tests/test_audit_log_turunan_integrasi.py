"""Tab Panggilan LLM dan Query SQL terhadap tabel anak di core PostgreSQL nyata.

Log disemai di transaksi yang selalu di-rollback lewat `_semai_log` (menulis kepala dan baris anak seperti
`tulis_audit`), lalu dibaca lewat `cari_llm`/`cari_sql`. Tabel anak di core DB dev kosong sampai backfill dijalankan
pemilik, jadi tes tidak boleh bergantung pada isinya: semua data tes dibuat sendiri dan dibatasi ke cabang uji.
"""
from __future__ import annotations

import json
from urllib.parse import quote, unquote

import pytest

from app.services import audit_log_turunan as svc
from app.services.audit_struktur import baris_llm, baris_sql
from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
from tests.test_sql_router_integrasi import _pasang_055, _pasang_056, _semai_log

pytestmark = pytest.mark.integration

UNIK = "zqxv"  # potongan teks yang tidak muncul di data nyata mana pun
TAB_ANEH = ["Stok/Gudang: A", "Penjualan é中", "a:b:c", "100% _lunas_", ""]


def _llm(fase="initial", hasil="response", model="openai/gpt-x", durasi=10, **ekstra):
    return {"phase": fase, "outcome": hasil, "provider_model": model, "duration_ms": durasi, **ekstra}


def _atp(sql, ok=True, gate="", **ekstra):
    return {"sql": sql, "ok": ok, "gate": gate, **ekstra}


async def _semua(fungsi, conn, cabang, **kw):
    """Seluruh baris cabang uji (satu halaman besar) beserta totalnya."""
    return await fungsi(conn, page=1, per_page=200, branch_code=cabang, sumber="semua", **kw)


@pytest.mark.parametrize("fungsi", [svc.cari_llm, svc.cari_sql])
def test_baris_fanout_tampil_dengan_tab_dan_id_bersandi(fungsi):
    kunci = "llm" if fungsi is svc.cari_llm else "sql"

    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        timing = {tab: {"llm_call_trace": [_llm(fase="after_tool", durasi=3), _llm(durasi=4)]}
                  for tab in TAB_ANEH if tab}
        ai = {"stage_timing": {"llm_call_trace": [_llm(durasi=1)]}, "sql_attempts": [_atp("SELECT 0")],
              "tab_stage_timing": timing,
              "tab_sql_attempts": {tab: [_atp(f"SELECT '{tab}'"), _atp("SELECT 2", ok=False, gate="intent")]
                                   for tab in TAB_ANEH if tab}}
        biasa = await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": [_llm()]},
                                                "sql_attempts": [_atp("SELECT 1")]}, "SELECT 1")
        fanout = await _semai_log(conn, cabang, ai, "SELECT gabung")

        hasil = await _semua(fungsi, conn, cabang)
        per_log = {}
        for r in hasil["data"]:
            per_log.setdefault(r["log_id"], []).append(r)
        # log biasa: id lama `log:indeks`, tab kosong
        assert [(r["id"], r["tab"]) for r in per_log[biasa]] == [(f"{biasa}:0", "")]
        # log fan-out: baris tingkat log dulu (tab ''), lalu tiap tab; semua id berbeda dan dapat didekode
        baris = per_log[fanout]
        harapan = (baris_llm(ai) if kunci == "llm" else baris_sql(ai_json=ai, generated_sql="SELECT gabung",
                                                                  status="success"))
        assert hasil["total"] == len(per_log[biasa]) + len(harapan) and len(baris) == len(harapan)
        assert len({r["id"] for r in baris}) == len(baris)
        assert baris[0]["tab"] == "" and baris[0]["id"] == f"{fanout}:{baris[0]['indeks']}"
        assert {r["tab"] for r in baris} == {"", *[t for t in TAB_ANEH if t]}
        for r in baris:
            if r["tab"]:
                assert r["id"] == f"{fanout}:{quote(r['tab'], safe='')}:{r['indeks']}"
                kepala, tab_kode, indeks = r["id"].split(":")  # tab tersandi tidak pernah membawa ':' mentah
                assert (int(kepala), unquote(tab_kode), int(indeks)) == (fanout, r["tab"], r["indeks"])
                assert "/" not in tab_kode
            assert r["log_id"] == fanout
        # urutan: baris tingkat log ('') dulu, tiap tab berkelompok dengan indeks naik (urutan antartab mengikuti
        # collation DB, jadi hanya diminta stabil antarpemanggilan)
        urut = [(r["tab"], r["indeks"]) for r in baris]
        assert urut[0][0] == "" and [i for t, i in urut if t == ""] == sorted(i for t, i in urut if t == "")
        urutan_tab = [t for t, _ in urut]
        kelompok = [t for n, t in enumerate(urutan_tab) if n == 0 or t != urutan_tab[n - 1]]
        assert kelompok == list(dict.fromkeys(urutan_tab))  # tiap tab satu kelompok berurutan
        assert all([i for t, i in urut if t == tab] == sorted(i for t, i in urut if t == tab) for tab in kelompok)
        assert [r["id"] for r in (await _semua(fungsi, conn, cabang))["data"]] == [r["id"] for r in hasil["data"]]
        # filter log induk memuat semua baris fan-out, sumber diabaikan
        assert (await fungsi(conn, page=1, per_page=50, log=fanout, sumber="uji"))["total"] == len(harapan)
    _jalan(uji)


def test_isi_baris_fanout_llm_dan_sql_sama_dengan_elemen_per_tab():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        ai = {"tab_stage_timing": {"Stok": {"llm_call_trace": [_llm(model="p/stok", durasi=7)],
                                            "llm_per_call_usage": [{"total_tokens": 9, "prompt_tokens": 4}]}},
              "tab_sql_attempts": {"Stok": [_atp("SELECT stok", reason="", final_sql="SELECT stok LIMIT 5")]}}
        await _semai_log(conn, cabang, ai, None)
        [llm] = (await _semua(svc.cari_llm, conn, cabang))["data"]
        assert (llm["tab"], llm["provider_model"], llm["durasi_ms"]) == ("Stok", "p/stok", 7)
        assert llm["token"] == {"prompt": 4, "completion": None, "cached": None, "total": 9}
        assert llm["trace"] == _llm(model="p/stok", durasi=7)
        [sql] = (await _semua(svc.cari_sql, conn, cabang))["data"]
        assert (sql["tab"], sql["sql"], sql["final_sql"], sql["hasil"], sql["tunggal"]) == (
            "Stok", "SELECT stok", "SELECT stok LIMIT 5", "lolos", False)
        assert sql["attempt"] == _atp("SELECT stok", reason="", final_sql="SELECT stok LIMIT 5")
    _jalan(uji)


def test_log_tanpa_user_id_tetap_tampil():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        uid = await conn.fetchval("INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'user') "
                                  "RETURNING id", f"uji_{UNIK}_penulis")
        ai = {"stage_timing": {"llm_call_trace": [_llm()]}, "sql_attempts": [_atp("SELECT 1")]}
        tanpa = await _semai_log(conn, cabang, ai, "SELECT 1")
        dengan = await _semai_log(conn, cabang, ai, "SELECT 1", user_id=uid)
        assert await conn.fetchval("SELECT user_id FROM audit_logs WHERE id = $1", tanpa) is None
        for fungsi in (svc.cari_llm, svc.cari_sql):
            hasil = await _semua(fungsi, conn, cabang)
            nama = {r["log_id"]: r["user_name"] for r in hasil["data"]}
            assert hasil["total"] == 2 and nama == {tanpa: None, dengan: f"uji_{UNIK}_penulis"}
    _jalan(uji)


def test_q_mencari_sql_dan_provider_model():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        ai_sql = {"sql_attempts": [_atp(f"SELECT {UNIK}_Kolom FROM t"), _atp("SELECT lain")]}
        ai_llm = {"stage_timing": {"llm_call_trace": [_llm(model=f"vendor/{UNIK}-model"), _llm(model="p/lain")]}}
        ai_persen = {"sql_attempts": [_atp("SELECT 100% AS x_y")],
                     "stage_timing": {"llm_call_trace": [_llm(model="p/50%_x")]}}
        satu = await _semai_log(conn, cabang, ai_sql, None)
        dua = await _semai_log(conn, cabang, ai_llm, None)
        tiga = await _semai_log(conn, cabang, ai_persen, None)

        # q mencari di teks SQL (tidak peka huruf) dan hanya baris yang cocok yang tampil
        hasil = await _semua(svc.cari_sql, conn, cabang, q=UNIK.upper())
        assert [(r["log_id"], r["indeks"]) for r in hasil["data"]] == [(satu, 0)] and hasil["total"] == 1
        # q mencari di provider_model panggilan LLM
        hasil = await _semua(svc.cari_llm, conn, cabang, q=f"{UNIK}-model")
        assert [(r["log_id"], r["indeks"]) for r in hasil["data"]] == [(dua, 0)] and hasil["total"] == 1
        # q juga tetap mencari username/cabang/prompt induk (semua baris log yang cocok)
        assert (await _semua(svc.cari_llm, conn, cabang, q="uji semai"))["total"] == 3
        assert (await _semua(svc.cari_sql, conn, cabang, q=cabang.lower()))["total"] == 3
        # wildcard LIKE diperlakukan literal
        assert [r["log_id"] for r in (await _semua(svc.cari_sql, conn, cabang, q="100% AS x_y"))["data"]] == [tiga]
        assert (await _semua(svc.cari_sql, conn, cabang, q="%"))["total"] == 1
        assert [r["log_id"] for r in (await _semua(svc.cari_llm, conn, cabang, q="50%_x"))["data"]] == [tiga]
        assert (await _semua(svc.cari_llm, conn, cabang, q="_%_"))["total"] == 0
        # SQL tab: q tidak mencari di provider, tab LLM tidak mencari di teks SQL
        assert (await _semua(svc.cari_sql, conn, cabang, q=f"{UNIK}-model"))["total"] == 0
        assert (await _semua(svc.cari_llm, conn, cabang, q=f"{UNIK}_Kolom"))["total"] == 0
    _jalan(uji)


def test_filter_fase_hasil_provider_llm():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        trace = [_llm("initial", "response", "openai/gpt-x"), _llm("sql_repair", "error", "openai/gpt-y"),
                 _llm("after_tool", "empty", "anthropic/claude"), _llm("initial", "error", "openai/gpt-y")]
        log = await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": trace}}, None)

        async def indeks(**kw):
            hasil = await _semua(svc.cari_llm, conn, cabang, **kw)
            assert hasil["total"] == len(hasil["data"])
            return sorted(r["indeks"] for r in hasil["data"])

        assert await indeks() == [0, 1, 2, 3]
        assert await indeks(fase=["initial"]) == [0, 3]
        assert await indeks(fase=["initial", "after_tool"]) == [0, 2, 3]
        assert await indeks(hasil=["error"]) == [1, 3]
        assert await indeks(fase=["initial"], hasil=["error"]) == [3]
        assert await indeks(provider=["gpt-y"]) == [1, 3]  # ILIKE %...%, tidak peka huruf
        assert await indeks(provider=["GPT-Y", "claude"]) == [1, 2, 3]
        assert await indeks(provider=["gpt_y"]) == []  # '_' literal, bukan wildcard satu huruf
        assert await indeks(provider=["tidak-ada"]) == []
        assert await indeks(fase=["sql_repair"], provider=["openai"], hasil=["error"]) == [1]
        assert {r["log_id"] for r in (await _semua(svc.cari_llm, conn, cabang))["data"]} == {log}
    _jalan(uji)


def test_filter_hasil_dan_gerbang_sql():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        atp = [_atp("a"), _atp("b", ok=False, gate="intent"), _atp("c", ok=False, gate="eksekusi"),
               _atp("d", ok=False, gate="bentuk"), _atp("e", ok=False, gate="intent")]
        await _semai_log(conn, cabang, {"sql_attempts": atp}, "x")
        tunggal = await _semai_log(conn, cabang, {"sql_attempts": []}, "SELECT t", status="error")

        async def baris(**kw):
            hasil = await _semua(svc.cari_sql, conn, cabang, **kw)
            assert hasil["total"] == len(hasil["data"])
            return sorted((r["log_id"] == tunggal, r["indeks"]) for r in hasil["data"])

        assert len(await baris()) == 6
        assert await baris(hasil=["lolos"]) == [(False, 0)]
        assert await baris(hasil=["ditolak_gerbang"]) == [(False, 1), (False, 3), (False, 4)]
        assert await baris(hasil=["gagal_eksekusi"]) == [(False, 2), (True, 0)]  # baris tunggal berstatus error
        assert len(await baris(hasil=["lolos", "ditolak_gerbang", "gagal_eksekusi"])) == 6
        assert await baris(gerbang=["intent"]) == [(False, 1), (False, 4)]
        assert await baris(gerbang=["intent", "bentuk"]) == [(False, 1), (False, 3), (False, 4)]
        assert await baris(gerbang=["eksekusi"], hasil=["gagal_eksekusi"]) == [(False, 2)]
        assert await baris(gerbang=["intent"], hasil=["lolos"]) == []
    _jalan(uji)


def test_urut_durasi_dan_waktu_dengan_tie_breaker_deterministik():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        trace = [_llm(durasi=30), _llm(durasi=5.5), _llm(durasi=None), {"phase": "initial"}, _llm(durasi=30)]
        satu = await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": trace}}, None)
        dua = await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": [_llm(durasi=12)]}}, None)
        await conn.execute("UPDATE audit_logs SET created_at = created_at - interval '1 day' WHERE id = $1", satu)

        async def urut(**kw):
            hasil = await _semua(svc.cari_llm, conn, cabang, **kw)
            return [(r["log_id"], r["indeks"], r["durasi_ms"]) for r in hasil["data"]]

        # durasi turun: nilai besar dulu, seri -> id log turun lalu indeks naik; NULL selalu di akhir
        assert await urut(sort_by="durasi", sort_dir="desc") == [
            (satu, 0, 30), (satu, 4, 30), (dua, 0, 12), (satu, 1, 5.5), (satu, 2, None), (satu, 3, None)]
        assert await urut(sort_by="durasi", sort_dir="asc") == [
            (satu, 1, 5.5), (dua, 0, 12), (satu, 0, 30), (satu, 4, 30), (satu, 2, None), (satu, 3, None)]
        # waktu: log baru dulu (desc) dan log lama dulu (asc); di dalam satu log indeks naik
        assert [(a, b) for a, b, _ in await urut()] == [(dua, 0), (satu, 0), (satu, 1), (satu, 2), (satu, 3), (satu, 4)]
        assert [(a, b) for a, b, _ in await urut(sort_dir="asc")] == [
            (satu, 0), (satu, 1), (satu, 2), (satu, 3), (satu, 4), (dua, 0)]
        # JSON: durasi bulat tetap int, pecahan tetap float, bukan Decimal atau teks
        durasi = {r["durasi_ms"] for r in (await _semua(svc.cari_llm, conn, cabang))["data"]}
        assert json.loads(json.dumps(sorted(d for d in durasi if d is not None))) == [5.5, 12, 30]
        assert all(isinstance(d, (int, float)) for d in durasi if d is not None)
        # SQL: hanya urutan waktu
        await _semai_log(conn, cabang, {"sql_attempts": [_atp("a"), _atp("b")]}, None)
        asc = (await _semua(svc.cari_sql, conn, cabang, sort_dir="asc"))["data"]
        assert [r["indeks"] for r in asc] == [0, 1]
    _jalan(uji)


@pytest.mark.parametrize("fungsi", [svc.cari_llm, svc.cari_sql])
def test_halaman_berurutan_sama_dengan_satu_halaman_dan_total_sama_dengan_count(fungsi):
    kunci = "llm" if fungsi is svc.cari_llm else "sql"

    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        for i in range(4):
            await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": [_llm(durasi=i)] * 3},
                                            "sql_attempts": [_atp(f"SELECT {i}")] * 3,
                                            "tab_sql_attempts": {"T": [_atp("SELECT t")]},
                                            "tab_stage_timing": {"T": {"llm_call_trace": [_llm()]}}}, None)
        tabel = "audit_llm_panggilan" if kunci == "llm" else "audit_sql_percobaan"
        di_db = await conn.fetchval(
            f"SELECT count(*) FROM {tabel} a JOIN audit_logs al ON al.id = a.audit_id WHERE al.branch_code = $1", cabang)
        penuh = await _semua(fungsi, conn, cabang)
        assert penuh["total"] == len(penuh["data"]) == di_db == 16
        potongan = []
        for halaman in (1, 2, 3, 4, 5):
            h = await fungsi(conn, page=halaman, per_page=5, branch_code=cabang, sumber="semua")
            assert h["total"] == 16 and h["page"] == halaman and h["per_page"] == 5
            potongan += h["data"]
        assert [r["id"] for r in potongan] == [r["id"] for r in penuh["data"]]
        assert len({r["id"] for r in potongan}) == 16
    _jalan(uji)


def test_total_sama_dengan_kolom_jumlah_baris_056_pada_json_ganjil():
    """Pengganti perbandingan jalur cepat dan penuh: total tab = jumlah kolom turunan 056 (hitungan kueri lama)."""
    trace_ok = [_llm(), 5, None, [1], _llm(fase="after_tool", hasil="error")]
    ganjil = [None, {}, {"sql_attempts": None}, {"sql_attempts": {}}, {"sql_attempts": "x"}, {"sql_attempts": []},
              {"sql_attempts": [1, "a", None]},
              {"sql_attempts": [_atp("SELECT 1"), 5, [1], {"ok": False, "gate": "intent"}]},
              {"stage_timing": {"llm_call_trace": trace_ok}}, {"stage_timing": {"llm_call_trace": {}}},
              {"stage_timing": {"llm_call_trace": "x"}}, {"stage_timing": "x"},
              {"stage_timing": {"llm_call_trace": []}}]

    async def uji(conn):
        await _pasang_055(conn)
        await _pasang_056(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        for sql in (None, "", "   ", "SELECT 9"):
            for kasus in ganjil:
                await _semai_log(conn, cabang, kasus, sql)
        # per log: baris anak bertab '' = kolom 056 yang tersimpan (hitungan kueri lama), bukan hanya jumlahnya
        salah = await conn.fetchval(
            "SELECT count(*) FROM audit_logs al WHERE al.branch_code = $1 AND ("
            "al.jumlah_baris_llm IS DISTINCT FROM (SELECT count(*) FROM audit_llm_panggilan a "
            "WHERE a.audit_id = al.id AND a.tab = '') "
            "OR al.jumlah_baris_sql IS DISTINCT FROM (SELECT count(*) FROM audit_sql_percobaan a "
            "WHERE a.audit_id = al.id AND a.tab = ''))", cabang)
        assert salah == 0
        jumlah = await conn.fetchrow("SELECT sum(jumlah_baris_llm) AS llm, sum(jumlah_baris_sql) AS sql "
                                     "FROM audit_logs WHERE branch_code = $1", cabang)
        for fungsi, kolom in ((svc.cari_llm, "llm"), (svc.cari_sql, "sql")):
            for arah in ("desc", "asc"):
                penuh = await _semua(fungsi, conn, cabang, sort_dir=arah)
                assert penuh["total"] == len(penuh["data"]) == jumlah[kolom], (fungsi.__name__, arah)
                potongan = []
                for halaman in range(1, 12):
                    potongan += (await fungsi(conn, page=halaman, per_page=7, branch_code=cabang, sumber="semua",
                                              sort_dir=arah))["data"]
                assert [r["id"] for r in potongan] == [r["id"] for r in penuh["data"]], (fungsi.__name__, arah)
    _jalan(uji)


def test_log_tanpa_baris_anak_belum_tampil_dan_sumber_membatasi_kelas():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        log = await _semai_log(conn, cabang, {"sql_attempts": [_atp("SELECT 1")],
                                              "stage_timing": {"llm_call_trace": [_llm()]}}, None)
        uji_log = await _semai_log(conn, cabang, {"category": "golden_set_eval", "sql_attempts": [_atp("SELECT u")]},
                                   None)
        await conn.execute("DELETE FROM audit_sql_percobaan WHERE audit_id = $1", log)  # seperti sebelum backfill
        await conn.execute("DELETE FROM audit_llm_panggilan WHERE audit_id = $1", log)
        for fungsi in (svc.cari_llm, svc.cari_sql):
            hasil = await _semua(fungsi, conn, cabang)
            assert log not in {r["log_id"] for r in hasil["data"]}
        sumber = lambda nilai: svc.cari_sql(conn, page=1, per_page=20, branch_code=cabang, sumber=nilai)  # noqa: E731
        assert {r["log_id"] for r in (await sumber("uji"))["data"]} == {uji_log}
        assert (await sumber("pengguna"))["total"] == 0 and (await sumber("semua"))["total"] == 1
    _jalan(uji)
