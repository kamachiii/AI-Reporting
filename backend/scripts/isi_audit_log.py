"""Isi kolom kepala `audit_logs`, `audit_tindakan_admin`, dan tabel anak LLM/SQL untuk log lama (Fase B, 057/059).

Log yang ditulis sebelum migrasi 057 punya kolom `kategori`, `kelas`, `provider`, `model`, `jalur_jawaban`, `hasil`
bernilai NULL. Skrip ini menurunkannya dari `ai_json_filter` dan `status` dengan aturan yang sama dengan penulisan log
baru (`app.services.audit_struktur`), per kelompok log urut id, satu transaksi per kelompok. Log kelas `admin` juga
mendapat satu baris `audit_tindakan_admin`.

Baris anak (`audit_llm_panggilan`, `audit_sql_percobaan`) diturunkan dari `ai_json_filter`, `generated_sql`, dan
`status` oleh pengurai yang sama dengan penulisan log baru. `isi_anak` membandingkan, per log, hitungan baris tiap
`(audit_id, tab)` di tabel anak dengan hitungan yang dihasilkan pengurai; log yang berbeda (kurang atau berlebih)
dibersihkan baris anaknya lalu diisi ulang dari pengurai, dalam satu transaksi per kelompok. Perbandingan hanya pada
hitungan, bukan isi kolom.

Aman diulang: hanya kolom yang masih NULL yang diisi (isi yang ada tidak pernah ditimpa), baris anak memakai
`ON CONFLICT DO NOTHING`, dan log admin yang kepalanya sudah terisi tetapi baris anaknya belum ada dilengkapi pada
run berikutnya; run kedua `isi_anak` tidak mengubah apa pun. Hanya core DB yang ditulis (kolom kepala,
`audit_tindakan_admin`, dan dua tabel anak); data tenant tidak disentuh.

Contoh:
    .venv/Scripts/python.exe scripts/isi_audit_log.py
    .venv/Scripts/python.exe scripts/isi_audit_log.py --ukuran 1000

Kode keluar 0 hanya bila tidak ada sisa (kepala kosong, tindakan admin kurang, dan anak kurang semuanya nol).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.audit_struktur import (  # noqa: E402
    baris_llm, baris_sql, kategori_log, kepala_dari_log, tindakan_admin)
from app.services.audit_tulis import SISIP_LLM, SISIP_SQL, argumen_llm, argumen_sql  # noqa: E402

UKURAN_BAWAAN = 500

_KEPALA_KOSONG = "(kategori IS NULL OR kelas IS NULL OR hasil IS NULL)"
_ANAK_ADA = "EXISTS (SELECT 1 FROM audit_tindakan_admin t WHERE t.audit_id = audit_logs.id)"

# `ai_json_filter::text`: asyncpg mengembalikan jsonb sebagai teks, jadi selalu di-decode di Python (bukan skalar).
_AMBIL_KEPALA = (
    "SELECT id, status, prompt_text, ai_json_filter::text AS ai_json, kategori, kelas FROM audit_logs "
    f"WHERE id > $1 AND {_KEPALA_KOSONG} ORDER BY id LIMIT $2")
_AMBIL_ANAK_KURANG = (
    "SELECT id, prompt_text, ai_json_filter::text AS ai_json, kategori FROM audit_logs "
    f"WHERE id > $1 AND kelas = 'admin' AND NOT {_ANAK_ADA} ORDER BY id LIMIT $2")
# COALESCE per kolom: isi yang sudah ada tidak pernah ditimpa.
_ISI_KEPALA = (
    "UPDATE audit_logs SET kategori = COALESCE(kategori, $2), kelas = COALESCE(kelas, $3), "
    "provider = COALESCE(provider, $4), model = COALESCE(model, $5), "
    "jalur_jawaban = COALESCE(jalur_jawaban, $6), hasil = COALESCE(hasil, $7) WHERE id = $1")
_SISIP_ANAK = ("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3) "
               "ON CONFLICT (audit_id) DO NOTHING")
# Semua log, bukan hanya yang kepalanya terisi: pembanding anak memakai isi log apa adanya.
_AMBIL_LOG_ANAK = (
    "SELECT id, status, generated_sql, ai_json_filter::text AS ai_json FROM audit_logs "
    "WHERE id > $1 ORDER BY id LIMIT $2")
_HITUNG_ANAK = {
    "audit_llm_panggilan": "SELECT audit_id, tab, count(*) AS n FROM audit_llm_panggilan "
                           "WHERE audit_id = ANY($1::int[]) GROUP BY audit_id, tab",
    "audit_sql_percobaan": "SELECT audit_id, tab, count(*) AS n FROM audit_sql_percobaan "
                           "WHERE audit_id = ANY($1::int[]) GROUP BY audit_id, tab",
}
_HAPUS_ANAK = (
    "DELETE FROM audit_llm_panggilan WHERE audit_id = ANY($1::int[])",
    "DELETE FROM audit_sql_percobaan WHERE audit_id = ANY($1::int[])")
_SISA = (
    f"SELECT count(*) FILTER (WHERE {_KEPALA_KOSONG}) AS kepala_kosong, "
    f"count(*) FILTER (WHERE kelas = 'admin' AND NOT {_ANAK_ADA}) AS tindakan_admin_kurang FROM audit_logs")


def _decode(teks):
    """Teks jsonb dari asyncpg -> nilai Python. NULL SQL -> None; teks yang bukan JSON sah dianggap kosong."""
    if teks is None:
        return None
    try:
        return json.loads(teks)
    except ValueError:
        return None


def _baris_anak(audit_id: int, ai_json, prompt_text, kategori: str) -> tuple:
    aksi, objek = tindakan_admin(ai_json=ai_json, prompt_text=prompt_text, kategori=kategori)
    return audit_id, aksi, objek


async def _isi_satu_kelompok(conn, baris) -> None:
    kepala_baru, anak = [], []
    for r in baris:
        ai_json = _decode(r["ai_json"])
        kepala = kepala_dari_log(ai_json=ai_json, status=r["status"])
        kepala_baru.append((r["id"], kepala.kategori, kepala.kelas, kepala.provider, kepala.model,
                            kepala.jalur_jawaban, kepala.hasil))
        if (r["kelas"] or kepala.kelas) == "admin":
            anak.append(_baris_anak(r["id"], ai_json, r["prompt_text"], r["kategori"] or kepala.kategori))
    async with conn.transaction():
        await conn.executemany(_ISI_KEPALA, kepala_baru)
        if anak:
            await conn.executemany(_SISIP_ANAK, anak)


async def _lengkapi_tindakan_admin(conn, ukuran: int) -> None:
    """Log admin yang kepalanya sudah terisi (mis. ditulis kode baru yang baris anaknya gagal) tetapi tanpa anak."""
    terakhir = 0
    while True:
        baris = await conn.fetch(_AMBIL_ANAK_KURANG, terakhir, ukuran)
        if not baris:
            return
        anak = []
        for r in baris:
            ai_json = _decode(r["ai_json"])
            anak.append(_baris_anak(r["id"], ai_json, r["prompt_text"], r["kategori"] or kategori_log(ai_json)))
        async with conn.transaction():
            await conn.executemany(_SISIP_ANAK, anak)
        terakhir = baris[-1]["id"]


async def isi_kepala(conn, *, ukuran: int = UKURAN_BAWAAN) -> int:
    """Isi kolom kepala log lama (urut id, per `ukuran` log, satu transaksi per kelompok); kembalikan jumlah log terisi."""
    if ukuran < 1:
        raise ValueError("ukuran harus >= 1")
    terisi, terakhir = 0, 0
    while True:
        baris = await conn.fetch(_AMBIL_KEPALA, terakhir, ukuran)
        if not baris:
            break
        await _isi_satu_kelompok(conn, baris)
        terisi += len(baris)
        terakhir = baris[-1]["id"]
    await _lengkapi_tindakan_admin(conn, ukuran)
    return terisi


def _hitungan(audit_id: int, baris) -> dict:
    """`{(audit_id, tab): jumlah}` dari baris pengurai."""
    hasil: dict = {}
    for b in baris:
        hasil[(audit_id, b.tab)] = hasil.get((audit_id, b.tab), 0) + 1
    return hasil


async def _anak_berbeda(conn, kelompok) -> list[tuple]:
    """Log di `kelompok` yang hitungan anaknya berbeda dari pengurai: `[(audit_id, baris_llm, baris_sql)]`.

    Hanya membaca. Hitungan anak di DB per `(audit_id, tab)` untuk seluruh kelompok diambil dengan satu GROUP BY
    per tabel.
    """
    ids = [r["id"] for r in kelompok]
    ada = {}
    for tabel, sql in _HITUNG_ANAK.items():
        per_log: dict = {}
        for r in await conn.fetch(sql, ids):
            per_log.setdefault(r["audit_id"], {})[(r["audit_id"], r["tab"])] = r["n"]
        ada[tabel] = per_log
    berbeda = []
    for r in kelompok:
        ai_json = _decode(r["ai_json"])
        llm = baris_llm(ai_json)
        sql = baris_sql(ai_json=ai_json, generated_sql=r["generated_sql"], status=r["status"])
        if (_hitungan(r["id"], llm) != ada["audit_llm_panggilan"].get(r["id"], {})
                or _hitungan(r["id"], sql) != ada["audit_sql_percobaan"].get(r["id"], {})):
            berbeda.append((r["id"], llm, sql))
    return berbeda


async def isi_anak(conn, *, ukuran: int = UKURAN_BAWAAN, sejak_id: int = 0) -> int:
    """Samakan tabel anak LLM/SQL dengan pengurai (urut id, satu transaksi per kelompok); kembalikan jumlah log diperbaiki.

    Log yang hitungan per `(audit_id, tab)` anaknya berbeda (kurang atau berlebih) dihapus baris anaknya di kedua tabel
    lalu disisipkan ulang dari pengurai. Run kedua tidak mengubah apa pun dan mengembalikan 0. `sejak_id` hanya
    memeriksa log berid > nilai itu (bawaan semua log; dipakai tes agar tidak menyisir puluhan ribu log nyata).
    """
    if ukuran < 1:
        raise ValueError("ukuran harus >= 1")
    diperbaiki, terakhir = 0, sejak_id
    while True:
        kelompok = await conn.fetch(_AMBIL_LOG_ANAK, terakhir, ukuran)
        if not kelompok:
            return diperbaiki
        berbeda = await _anak_berbeda(conn, kelompok)
        if berbeda:
            ids = [audit_id for audit_id, _, _ in berbeda]
            llm = [argumen_llm(i, b) for i, baris, _ in berbeda for b in baris]
            sql = [argumen_sql(i, b) for i, _, baris in berbeda for b in baris]
            async with conn.transaction():
                for perintah in _HAPUS_ANAK:
                    await conn.execute(perintah, ids)
                if llm:
                    await conn.executemany(SISIP_LLM, llm)
                if sql:
                    await conn.executemany(SISIP_SQL, sql)
            diperbaiki += len(berbeda)
        terakhir = kelompok[-1]["id"]


async def _anak_kurang(conn, ukuran: int, sejak_id: int) -> int:
    """Jumlah log (id > `sejak_id`) yang anaknya masih berbeda dari pengurai; hanya membaca."""
    kurang, terakhir = 0, sejak_id
    while True:
        kelompok = await conn.fetch(_AMBIL_LOG_ANAK, terakhir, ukuran)
        if not kelompok:
            return kurang
        kurang += len(await _anak_berbeda(conn, kelompok))
        terakhir = kelompok[-1]["id"]


async def laporan_sisa(conn, *, sejak_id: int = 0) -> dict[str, int]:
    """Hitung yang belum terisi; hanya membaca. `sejak_id` hanya membatasi hitungan `anak_kurang` (lihat `isi_anak`)."""
    baris = await conn.fetchrow(_SISA)
    return {"kepala_kosong": baris["kepala_kosong"], "tindakan_admin_kurang": baris["tindakan_admin_kurang"],
            "anak_kurang": await _anak_kurang(conn, UKURAN_BAWAAN, sejak_id)}


async def jalankan(conn, ukuran: int) -> int:
    """Isi, cetak ringkasan, dan kembalikan kode keluar: 0 hanya bila semua sisa nol."""
    terisi = await isi_kepala(conn, ukuran=ukuran)
    diperbaiki = await isi_anak(conn, ukuran=ukuran)
    sisa = await laporan_sisa(conn)
    print(f"log terisi: {terisi}")
    print(f"log anak diperbaiki: {diperbaiki}")
    for nama, jumlah in sisa.items():
        print(f"sisa {nama}: {jumlah}")
    return 0 if not any(sisa.values()) else 1


async def _dengan_koneksi(ukuran: int) -> int:
    import asyncpg

    from app.core.database import opsi_koneksi_core
    conn = await asyncpg.connect(**opsi_koneksi_core())
    try:
        return await jalankan(conn, ukuran)
    finally:
        await conn.close()


def _ukuran_positif(teks: str) -> int:
    nilai = int(teks)
    if nilai < 1:
        raise argparse.ArgumentTypeError("harus >= 1")
    return nilai


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ukuran", type=_ukuran_positif, default=UKURAN_BAWAAN,
                    help=f"jumlah log per kelompok/transaksi (bawaan {UKURAN_BAWAAN})")
    a = ap.parse_args(argv)
    return asyncio.run(_dengan_koneksi(a.ukuran))


if __name__ == "__main__":
    raise SystemExit(main())
