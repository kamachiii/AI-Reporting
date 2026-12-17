"""Pemeriksa baca-saja: bandingkan JSON `audit_logs` dengan tabel anak `audit_llm_panggilan` / `audit_sql_percobaan`.

Untuk setiap log, pengurai `app.services.audit_struktur` (yang sama dengan penulisan log baru dan `isi_audit_log.py`)
dijalankan atas `ai_json_filter`, `generated_sql`, dan `status`, lalu hasilnya dibandingkan dengan isi tabel anak:
hitungan per `(audit_id, tab)`, dan isi tiap baris (`tab`, `indeks`, kolom kunci, dan `elemen`). Untuk `tab = ''`
hitungan juga dibandingkan dengan kolom tersimpan `jumlah_baris_llm` / `jumlah_baris_sql` (migrasi 056) bila kolomnya
masih ada (dibuang migrasi 061, jadi pemeriksaan itu dilewati sesudahnya).

Hanya SELECT, di dalam transaksi `READ ONLY` (tidak ada INSERT/UPDATE/DELETE/DDL). Aman dijalankan ke database dev
atau produksi kapan saja, juga sementara aplikasi berjalan; tidak butuh argumen:
    .venv/Scripts/python.exe scripts/periksa_audit_anak.py
    .venv/Scripts/python.exe scripts/periksa_audit_anak.py --contoh 25 --sejak-id 20000

Keluaran: jumlah log, jumlah log yang berselisih, contoh pertama (bawaan 10), dan jumlah baris anak per jenis (LLM,
SQL) dipisah `tab = ''` dan `tab <> ''` (baris fan-out). Kode keluar 0 hanya bila tidak ada log yang berselisih.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.audit_struktur import baris_llm, baris_sql  # noqa: E402

UKURAN_BAWAAN = 500
CONTOH_BAWAAN = 10
ALASAN_PER_LOG = 3  # alasan yang dicetak per contoh; hitungan log berselisih tetap menghitung semuanya

_ADA_056 = ("SELECT count(*) FROM information_schema.columns WHERE table_name = 'audit_logs' "
            "AND column_name IN ('jumlah_baris_llm', 'jumlah_baris_sql')")
_ADA_TABEL = "SELECT to_regclass('audit_llm_panggilan') IS NOT NULL AND to_regclass('audit_sql_percobaan') IS NOT NULL"
_LOG = ("SELECT id, status, generated_sql, ai_json_filter::text AS ai_json FROM audit_logs "
        "WHERE id > $1 ORDER BY id LIMIT $2")
_LOG_056 = ("SELECT id, status, generated_sql, ai_json_filter::text AS ai_json, jumlah_baris_llm, jumlah_baris_sql "
            "FROM audit_logs WHERE id > $1 ORDER BY id LIMIT $2")
_ANAK_LLM = ("SELECT audit_id, tab, indeks, fase, hasil, provider_model, durasi_ms, token_prompt, token_completion, "
             "token_cached, token_total, elemen::text AS elemen FROM audit_llm_panggilan "
             "WHERE audit_id = ANY($1::int[])")
_ANAK_SQL = ("SELECT audit_id, tab, indeks, sql, final_sql, gate, hasil, alasan, meta, duplikat, tunggal, "
             "elemen::text AS elemen FROM audit_sql_percobaan WHERE audit_id = ANY($1::int[])")
_JUMLAH = {
    "llm": "SELECT count(*) FILTER (WHERE tab = '') AS kosong, count(*) FILTER (WHERE tab <> '') AS bertab "
           "FROM audit_llm_panggilan WHERE audit_id > $1",
    "sql": "SELECT count(*) FILTER (WHERE tab = '') AS kosong, count(*) FILTER (WHERE tab <> '') AS bertab "
           "FROM audit_sql_percobaan WHERE audit_id > $1",
}
SEMUA_SQL = (_ADA_056, _ADA_TABEL, _LOG, _LOG_056, _ANAK_LLM, _ANAK_SQL, *_JUMLAH.values())  # dijaga tes: hanya SELECT


@dataclass
class Laporan:
    total_log: int = 0
    berselisih: int = 0
    contoh: list[tuple[int, list[str]]] = field(default_factory=list)
    jumlah: dict[str, dict[str, int]] = field(default_factory=dict)
    cek_056: bool = False


def _decode(teks):
    if teks is None:
        return None
    try:
        return json.loads(teks)
    except ValueError:
        return None


def _desimal(nilai):
    return None if nilai is None else Decimal(str(nilai))


def _kunci_llm(b) -> tuple:
    return (b.fase, b.hasil, b.provider_model, _desimal(b.durasi_ms), b.token_prompt, b.token_completion,
            b.token_cached, b.token_total, b.elemen)


def _kunci_sql(b) -> tuple:
    return (b.sql, b.final_sql, b.gate, b.hasil, b.alasan, b.meta, b.duplikat, b.tunggal, b.elemen)


def _baris_db(r, kolom: tuple[str, ...]) -> tuple:
    nilai = [r[k] for k in kolom]
    nilai.append(_decode(r["elemen"]))
    return tuple(nilai)


_KOLOM_LLM = ("fase", "hasil", "provider_model", "durasi_ms", "token_prompt", "token_completion", "token_cached",
              "token_total")
_KOLOM_SQL = ("sql", "final_sql", "gate", "hasil", "alasan", "meta", "duplikat", "tunggal")


def _bandingkan_jenis(jenis: str, parser, db_rows, kunci, kolom) -> list[str]:
    """Alasan perbedaan satu jenis (llm/sql) untuk satu log: hitungan per tab, lalu isi per `(tab, indeks)`."""
    alasan: list[str] = []
    harap = {(b.tab, b.indeks): kunci(b) for b in parser}
    ada = {(r["tab"], r["indeks"]): _baris_db(r, kolom) for r in db_rows}
    for tab in sorted({t for t, _ in harap} | {t for t, _ in ada}):
        n_harap = sum(1 for t, _ in harap if t == tab)
        n_ada = sum(1 for t, _ in ada if t == tab)
        if n_harap != n_ada:
            alasan.append(f"{jenis} tab {tab!r}: pengurai {n_harap} baris, tabel anak {n_ada}")
    for kunci_baris in sorted(harap.keys() & ada.keys()):
        if harap[kunci_baris] != ada[kunci_baris]:
            beda = [kolom[n] for n, (x, y) in enumerate(zip(harap[kunci_baris], ada[kunci_baris], strict=False)) if x != y
                    and n < len(kolom)]
            alasan.append(f"{jenis} tab {kunci_baris[0]!r} indeks {kunci_baris[1]}: isi berbeda "
                          f"({', '.join(beda) or 'elemen'})")
    for kunci_baris in sorted(harap.keys() - ada.keys()):
        alasan.append(f"{jenis} tab {kunci_baris[0]!r} indeks {kunci_baris[1]}: hilang di tabel anak")
    for kunci_baris in sorted(ada.keys() - harap.keys()):
        alasan.append(f"{jenis} tab {kunci_baris[0]!r} indeks {kunci_baris[1]}: berlebih di tabel anak")
    return alasan


async def _periksa_kelompok(conn, kelompok, cek_056: bool) -> list[tuple[int, list[str]]]:
    """Log berselisih di `kelompok`: `[(audit_id, alasan)]`. Hanya SELECT."""
    ids = [r["id"] for r in kelompok]
    llm_db: dict[int, list] = {}
    for r in await conn.fetch(_ANAK_LLM, ids):
        llm_db.setdefault(r["audit_id"], []).append(r)
    sql_db: dict[int, list] = {}
    for r in await conn.fetch(_ANAK_SQL, ids):
        sql_db.setdefault(r["audit_id"], []).append(r)
    selisih = []
    for r in kelompok:
        ai_json = _decode(r["ai_json"])
        llm = baris_llm(ai_json)
        sql = baris_sql(ai_json=ai_json, generated_sql=r["generated_sql"], status=r["status"])
        alasan = _bandingkan_jenis("LLM", llm, llm_db.get(r["id"], []), _kunci_llm, _KOLOM_LLM)
        alasan += _bandingkan_jenis("SQL", sql, sql_db.get(r["id"], []), _kunci_sql, _KOLOM_SQL)
        if cek_056:
            for nama, kolom, parser in (("LLM", "jumlah_baris_llm", llm), ("SQL", "jumlah_baris_sql", sql)):
                n_parser = sum(1 for b in parser if b.tab == "")
                if r[kolom] != n_parser:
                    alasan.append(f"{nama} kolom 056 {kolom}={r[kolom]} tetapi pengurai tab '' {n_parser} baris")
        if alasan:
            selisih.append((r["id"], alasan))
    return selisih


async def periksa(conn, *, ukuran: int = UKURAN_BAWAAN, contoh: int = CONTOH_BAWAAN, sejak_id: int = 0) -> Laporan:
    """Periksa semua log (id > `sejak_id`) per kelompok `ukuran`; hanya membaca."""
    if ukuran < 1:
        raise ValueError("ukuran harus >= 1")
    laporan = Laporan(cek_056=(await conn.fetchval(_ADA_056)) == 2)
    sql_log = _LOG_056 if laporan.cek_056 else _LOG
    terakhir = sejak_id
    while True:
        kelompok = await conn.fetch(sql_log, terakhir, ukuran)
        if not kelompok:
            break
        laporan.total_log += len(kelompok)
        for audit_id, alasan in await _periksa_kelompok(conn, kelompok, laporan.cek_056):
            laporan.berselisih += 1
            if len(laporan.contoh) < contoh:
                laporan.contoh.append((audit_id, alasan))
        terakhir = kelompok[-1]["id"]
    for jenis, sql in _JUMLAH.items():
        baris = await conn.fetchrow(sql, sejak_id)
        laporan.jumlah[jenis] = {"kosong": baris["kosong"], "bertab": baris["bertab"]}
    return laporan


def cetak(laporan: Laporan, keluar=None) -> None:
    keluar = keluar or sys.stdout
    print(f"total log: {laporan.total_log}", file=keluar)
    print(f"log berselisih: {laporan.berselisih}", file=keluar)
    if not laporan.cek_056:
        print("catatan: kolom 056 (jumlah_baris_*) tidak ada, perbandingannya dilewati", file=keluar)
    for audit_id, alasan in laporan.contoh:
        print(f"  log {audit_id}:", file=keluar)
        for teks in alasan[:ALASAN_PER_LOG]:
            print(f"    - {teks}", file=keluar)
        if len(alasan) > ALASAN_PER_LOG:
            print(f"    - ... {len(alasan) - ALASAN_PER_LOG} alasan lain", file=keluar)
    if laporan.berselisih > len(laporan.contoh):
        print(f"  ... {laporan.berselisih - len(laporan.contoh)} log berselisih lain tidak ditampilkan", file=keluar)
    for jenis, nama in (("llm", "LLM"), ("sql", "SQL")):
        j = laporan.jumlah[jenis]
        print(f"baris anak {nama}: tab '' = {j['kosong']}, tab <> '' = {j['bertab']}", file=keluar)


async def jalankan(conn, *, ukuran: int, contoh: int, sejak_id: int = 0) -> int:
    """Periksa, cetak, dan kembalikan kode keluar: 0 hanya bila tidak ada log berselisih."""
    if not await conn.fetchval(_ADA_TABEL):
        print("tabel anak belum ada (migrasi 059 belum diterapkan)", file=sys.stderr)
        return 2
    laporan = await periksa(conn, ukuran=ukuran, contoh=contoh, sejak_id=sejak_id)
    cetak(laporan)
    return 0 if laporan.berselisih == 0 else 1


async def _dengan_koneksi(ukuran: int, contoh: int, sejak_id: int) -> int:
    import asyncpg

    from app.core.database import opsi_koneksi_core
    conn = await asyncpg.connect(**opsi_koneksi_core())
    try:
        # READ ONLY + snapshot tunggal: database menolak setiap penulisan, dan hitungan konsisten walau ada log baru.
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            return await jalankan(conn, ukuran=ukuran, contoh=contoh, sejak_id=sejak_id)
    finally:
        await conn.close()


def _positif(teks: str) -> int:
    nilai = int(teks)
    if nilai < 1:
        raise argparse.ArgumentTypeError("harus >= 1")
    return nilai


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ukuran", type=_positif, default=UKURAN_BAWAAN,
                    help=f"jumlah log per kelompok (bawaan {UKURAN_BAWAAN})")
    ap.add_argument("--contoh", type=_positif, default=CONTOH_BAWAAN,
                    help=f"jumlah contoh log berselisih yang dicetak (bawaan {CONTOH_BAWAAN})")
    ap.add_argument("--sejak-id", type=int, default=0, help="hanya log berid > nilai ini (bawaan semua)")
    a = ap.parse_args(argv)
    return asyncio.run(_dengan_koneksi(a.ukuran, a.contoh, a.sejak_id))


if __name__ == "__main__":
    raise SystemExit(main())
