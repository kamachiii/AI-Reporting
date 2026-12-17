#!/usr/bin/env python
"""Smoke test end-to-end untuk jalur chat AI-Reporting.

Menjalankan skenario dua putaran (pertanyaan tahun dasar lalu "Kalau tahun X?"),
membandingkan angka jawaban dengan ground truth (query SQL langsung bila DSN
tersedia, atau konstanta dataset demo), dan memastikan ringkasan tidak jatuh ke
pesan "belum ditampilkan" serta audit mencatat keputusan yang diharapkan.

Contoh:
    SMOKE_USERNAME=direksi_jkt SMOKE_PASSWORD=... \\
    SMOKE_TENANT_DSN=postgresql://... SMOKE_CORE_DSN=postgresql://... \\
    ./.venv/Scripts/python.exe scripts/smoke_chat.py

Tanpa DSN, skrip memakai angka ground truth dataset demo dan melewati cek audit.
Keluar dengan kode 1 bila ada pemeriksaan yang gagal.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

PESAN_RINGKASAN_DITOLAK = "belum ditampilkan"
# Teks netral yang ditulis model sendiri saat ia tidak menyusun narasi (bukan
# penolakan guard). Dianggap "tanpa narasi" agar matriks tidak merah hanya
# karena kualitas model, kecuali --wajib-narasi dipakai.
_PENANDA_NARASI_GENERIK = ("query final lolos verifier", "lihat tabel untuk rincian")


def _ada_narasi(ringkasan: str) -> bool:
    teks = (ringkasan or "").strip()
    if not teks:
        return False
    rendah = teks.lower()
    return not any(penanda in rendah for penanda in _PENANDA_NARASI_GENERIK)


def _post(url: str, payload: dict, token: str | None = None, timeout: int = 300) -> tuple[int, Any]:
    request = urllib.request.Request(url, json.dumps(payload).encode(), method="POST")
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"detail": body[:500]}


def _angka_jawaban(body: dict) -> dict:
    """Ambil pasangan kolom→nilai dari tab pertama (atau respons datar)."""
    tab = (body.get("tabs") or [body])[0]
    columns = tab.get("columns") or body.get("columns") or []
    rows = tab.get("rows") or body.get("rows") or []
    if not rows:
        return {}
    return dict(zip(columns, rows[0], strict=False))


def _pilih_kolom(nilai: dict) -> tuple[str | None, str | None]:
    """Pisahkan kolom unit dan kolom uang tanpa tertukar pada nama seperti total_unit."""
    kunci = [k for k, v in nilai.items()
             if isinstance(v, (int, float)) and not isinstance(v, bool)]
    unit = next((k for k in kunci if "unit" in k.lower()), None)
    uang = next((k for k in kunci if k != unit and any(
        s in k.lower() for s in ("omzet", "omset", "rupiah", "pendapatan", "nominal", "revenue"))), None)
    if uang is None:
        uang = next((k for k in kunci if k != unit), None)
    return unit, uang


def _cek(nama: str, kondisi: bool, detail: str = "") -> bool:
    tanda = "OK  " if kondisi else "GAGAL"
    print(f"[{tanda}] {nama}" + (f" — {detail}" if detail else ""))
    return kondisi


def _total_unit(body: dict, kolom_unit: str | None) -> float | None:
    """Total nilai kolom unit pada semua baris (mendukung jawaban rincian)."""
    tab = (body.get("tabs") or [body])[0]
    columns = tab.get("columns") or body.get("columns") or []
    rows = tab.get("rows") or body.get("rows") or []
    if not columns or not rows:
        return None
    if kolom_unit is None or kolom_unit not in columns:
        kolom_unit = next((k for k in columns if "unit" in str(k).lower()), None)
    if kolom_unit is None or kolom_unit not in columns:
        return None
    indeks = columns.index(kolom_unit)
    nilai = [row[indeks] for row in rows
             if indeks < len(row) and isinstance(row[indeks], (int, float))
             and not isinstance(row[indeks], bool)]
    return float(sum(nilai)) if nilai else None


def _jalankan_matriks(base: str, token: str, args, ground_truth: dict, lulus: bool) -> bool:
    """Uji beberapa frasa lanjutan: tiap frasa memakai percakapan baru.

    Bug guard sering hanya muncul pada satu bentuk pertanyaan (mis. "bagaimana"
    memicu jawaban rincian per bulan), jadi matriks ini memastikan angka tetap
    benar dan ringkasan tidak ditolak untuk setiap frasa.
    """
    tahun = args.tahun_lanjut
    frasa = [f.strip().replace("{tahun}", str(tahun))
             for f in args.frasa.split(",") if f.strip()]
    if not frasa:
        print("[LEWAT] --matriks-frasa tanpa daftar frasa")
        return lulus

    pertanyaan_awal = (f"Berapa total unit penjualan mobil yang valid pada tahun "
                       f"{args.tahun_awal} dan berapa nilai omzetnya?")
    gt2 = ground_truth.get(tahun) or {}
    print(f"\n== Matriks frasa lanjutan ({len(frasa)} frasa) ==")
    for teks in frasa:
        status, awal = _post(f"{base}/chat/query",
                             {"question": pertanyaan_awal, "branch_code": args.branch},
                             token)
        lulus &= _cek(f"[{teks}] putaran dasar HTTP 200", status == 200, str(status))
        if status != 200:
            continue
        percakapan = awal.get("conversation_id")
        status, lanjut = _post(f"{base}/chat/query",
                               {"question": teks, "branch_code": args.branch,
                                "conversation_id": percakapan}, token)
        lulus &= _cek(f"[{teks}] jawaban HTTP 200", status == 200, str(status))
        if status != 200:
            print("        ", json.dumps(lanjut, ensure_ascii=False)[:200])
            continue
        tab = (lanjut.get("tabs") or [lanjut])[0]
        rows = tab.get("rows") or lanjut.get("rows") or []
        lulus &= _cek(f"[{teks}] ada baris hasil", bool(rows), f"{len(rows)} baris")
        kolom_unit, _ = _pilih_kolom(_angka_jawaban(lanjut))
        total = _total_unit(lanjut, kolom_unit)
        if gt2.get("unit") is not None:
            lulus &= _cek(f"[{teks}] total unit sesuai ground truth",
                          total is not None and total == float(gt2["unit"]),
                          f"{total} vs {gt2['unit']}")
        ringkasan = lanjut.get("ringkasan") or ""
        ringkasan_ok = PESAN_RINGKASAN_DITOLAK not in ringkasan
        if args.abaikan_ringkasan and not ringkasan_ok:
            print(f"[LEWAT] [{teks}] ringkasan ditolak model — " + ringkasan[:120])
        else:
            lulus &= _cek(f"[{teks}] ringkasan tidak ditolak", ringkasan_ok,
                          ringkasan[:110])
        if ringkasan_ok:
            if _ada_narasi(ringkasan):
                lulus &= _cek(f"[{teks}] menyebut tahun pembanding",
                              str(args.tahun_awal) in ringkasan,
                              "ada" if str(args.tahun_awal) in ringkasan else ringkasan[:110])
            elif args.wajib_narasi:
                lulus &= _cek(f"[{teks}] model menulis narasi", False, ringkasan[:110])
            else:
                print(f"[LEWAT] [{teks}] model tidak menulis narasi (kualitas model) — "
                      + ringkasan[:110])
    return lulus


async def _ground_truth(dsn: str, schema: str, tahun: int) -> dict | None:
    try:
        import asyncpg
    except ImportError:
        print("[LEWAT] asyncpg tidak tersedia; ground truth memakai konstanta demo")
        return None
    connection = await asyncpg.connect(dsn)
    try:
        row = await connection.fetchrow(
            f"""SELECT COUNT(*) AS unit, COALESCE(SUM(hjakhir), 0) AS omzet
                FROM {schema}.untt_penjualan
                WHERE tanggal >= $1 AND tanggal < $2
                  AND NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)""",
            f"{tahun}-01-01", f"{tahun + 1}-01-01")
        return {"unit": row["unit"], "omzet": row["omzet"]}
    finally:
        await connection.close()


async def _audit_terakhir(dsn: str) -> dict | None:
    try:
        import asyncpg
    except ImportError:
        return None
    connection = await asyncpg.connect(dsn)
    try:
        row = await connection.fetchrow(
            """SELECT id, ai_json_filter->'summary_validation'->>'decision' AS decision,
                      ai_json_filter->'summary_validation'->>'reason' AS reason
               FROM audit_logs ORDER BY id DESC LIMIT 1""")
        return dict(row) if row else None
    finally:
        await connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=os.getenv("SMOKE_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--username", default=os.getenv("SMOKE_USERNAME"))
    parser.add_argument("--password", default=os.getenv("SMOKE_PASSWORD"))
    parser.add_argument("--token", default=os.getenv("SMOKE_TOKEN"),
                        help="bearer token siap pakai (alternatif login; dipakai CI)")
    parser.add_argument("--branch", default=os.getenv("SMOKE_BRANCH", "JKT_01"))
    parser.add_argument("--schema", default=os.getenv("SMOKE_GT_SCHEMA", "demo_dms"))
    parser.add_argument("--tahun-awal", type=int, default=2024)
    parser.add_argument("--tahun-lanjut", type=int, default=2025)
    parser.add_argument("--tenant-dsn", default=os.getenv("SMOKE_TENANT_DSN"))
    parser.add_argument("--core-dsn", default=os.getenv("SMOKE_CORE_DSN"))
    parser.add_argument("--abaikan-ringkasan", action="store_true",
                        help="ringkasan yang ditolak model tidak menggagalkan smoke "
                             "(kualitas model, bukan wiring pipeline)")
    parser.add_argument("--matriks-frasa", action="store_true",
                        help="uji beberapa frasa lanjutan, tiap frasa percakapan baru")
    parser.add_argument("--frasa", default=os.getenv(
        "SMOKE_FRASA", "Kalau {tahun}?,Kalau {tahun} bagaimana?"),
        help="daftar frasa lanjutan dipisah koma; {tahun} diganti tahun lanjut")
    parser.add_argument("--wajib-narasi", action="store_true",
                        help="gagalkan matriks bila model tidak menulis narasi "
                             "(pakai hanya bila kualitas model stabil)")
    args = parser.parse_args()

    if not args.token and (not args.username or not args.password):
        parser.error("isi --token, atau --username/--password "
                     "(atau SMOKE_TOKEN / SMOKE_USERNAME+SMOKE_PASSWORD)")

    base = args.base_url.rstrip("/")
    if args.token:
        token = args.token
        print("[INFO] memakai bearer token dari --token/SMOKE_TOKEN")
    else:
        status, login = _post(f"{base}/auth/login",
                              {"username": args.username,
                               "password": args.password}, timeout=30)
        if status != 200 or not login.get("access_token"):
            print(f"Login gagal (HTTP {status})")
            return 1
        token = login["access_token"]

    default_gt = {2024: {"unit": 172, "omzet": 49_430_000_000},
                  2025: {"unit": 150, "omzet": 43_275_000_000}}
    ground_truth: dict[int, dict] = {}
    for tahun in (args.tahun_awal, args.tahun_lanjut):
        if args.tenant_dsn:
            nilai = asyncio.run(_ground_truth(args.tenant_dsn, args.schema, tahun))
            if nilai:
                ground_truth[tahun] = nilai
                continue
        ground_truth[tahun] = default_gt.get(tahun, {})

    lulus = True

    tanya = f"Berapa total unit penjualan mobil yang valid pada tahun {args.tahun_awal} dan berapa nilai omzetnya?"
    t0 = time.time()
    status, awal = _post(f"{base}/chat/query",
                         {"question": tanya, "branch_code": args.branch}, token)
    durasi = time.time() - t0
    lulus &= _cek("putaran 1 HTTP 200", status == 200, f"{status} dalam {durasi:.1f}s")
    if status != 200:
        print(json.dumps(awal, ensure_ascii=False)[:400])
        return 1
    nilai = _angka_jawaban(awal)
    gt1 = ground_truth[args.tahun_awal]
    kolom_unit, kolom_omzet = _pilih_kolom(nilai)
    if gt1:
        lulus &= _cek("putaran 1 unit sesuai ground truth",
                      kolom_unit is not None and float(nilai[kolom_unit]) == float(gt1["unit"]),
                      f"{nilai.get(kolom_unit)} vs {gt1['unit']}")
        lulus &= _cek("putaran 1 omzet sesuai ground truth",
                      kolom_omzet is not None and float(nilai[kolom_omzet]) == float(gt1["omzet"]),
                      f"{nilai.get(kolom_omzet)} vs {gt1['omzet']}")
    lulus &= _cek("putaran 1 punya ringkasan",
                  bool((awal.get("ringkasan") or "").strip()))

    percakapan = awal.get("conversation_id")
    status, lanjut = _post(f"{base}/chat/query",
                           {"question": f"Kalau tahun {args.tahun_lanjut}?",
                            "branch_code": args.branch, "conversation_id": percakapan}, token)
    lulus &= _cek("putaran 2 HTTP 200", status == 200, str(status))
    if status == 200:
        nilai2 = _angka_jawaban(lanjut)
        gt2 = ground_truth[args.tahun_lanjut]
        kolom_unit2, kolom_omzet2 = _pilih_kolom(nilai2)
        if gt2:
            lulus &= _cek("putaran 2 unit sesuai ground truth",
                          kolom_unit2 is not None and float(nilai2[kolom_unit2]) == float(gt2["unit"]),
                          f"{nilai2.get(kolom_unit2)} vs {gt2['unit']}")
            lulus &= _cek("putaran 2 omzet sesuai ground truth",
                          kolom_omzet2 is not None and float(nilai2[kolom_omzet2]) == float(gt2["omzet"]),
                          f"{nilai2.get(kolom_omzet2)} vs {gt2['omzet']}")
        ringkasan = lanjut.get("ringkasan") or ""
        ringkasan_ok = PESAN_RINGKASAN_DITOLAK not in ringkasan
        if args.abaikan_ringkasan and not ringkasan_ok:
            print("[LEWAT] ringkasan ditolak model — " + ringkasan[:140])
        else:
            lulus &= _cek("ringkasan lintas-putaran tidak ditolak", ringkasan_ok, ringkasan[:120])
        if ringkasan_ok:
            lulus &= _cek("ringkasan tetap menyebut tahun pembanding",
                          str(args.tahun_awal) in ringkasan,
                          "tahun pembanding ada" if str(args.tahun_awal) in ringkasan else ringkasan[:120])
        lulus &= _cek("percakapan yang sama dipakai",
                      lanjut.get("conversation_id") == percakapan)

    if args.core_dsn:
        audit = asyncio.run(_audit_terakhir(args.core_dsn))
        if audit:
            lulus &= _cek("audit ringkasan accepted",
                          audit.get("decision") == "accepted",
                          f"audit #{audit.get('id')}: {audit.get('decision')}/{audit.get('reason')}")
        else:
            print("[LEWAT] audit tidak ditemukan")
    else:
        print("[LEWAT] cek audit (SMOKE_CORE_DSN tidak diisi)")

    if args.matriks_frasa:
        lulus = _jalankan_matriks(base, token, args, ground_truth, lulus)

    print("\nHASIL:", "LULUS" if lulus else "GAGAL")
    return 0 if lulus else 1


if __name__ == "__main__":
    sys.exit(main())
