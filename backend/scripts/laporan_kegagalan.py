"""Laporan kelas kegagalan dari audit: gratis, tanpa model, hanya membaca database core.

Dipakai sebelum memutuskan perbaikan: yang ditangani hanya kelas berstatus LAYAK (muncul di >= 2 run eval atau
>= 2 permintaan nyata). Kelas lain dicatat saja. Setelah perbaikan, ukur ulang dengan --sejak-id audit pertama
sesudah perubahan. Kelas yang tidak muncul di dua run eval terakhir berstatus "lama" dan tidak LAYAK. Jalur menunjukkan efek jalur
katalog di trafik nyata (istilah/lanjutan/biasa, run_sql dibuka, rata-rata panggilan AI).

Contoh:
    .venv/Scripts/python.exe scripts/laporan_kegagalan.py --cabang TST_01 --hari 7
    .venv/Scripts/python.exe scripts/laporan_kegagalan.py --cabang TST_01 --sejak-id 20400 --tanpa-eval
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _json(nilai):
    return json.loads(nilai) if isinstance(nilai, str) else (nilai or {})


async def _ambil(cabang: str, hari: int, sejak_id: int | None):
    from app.core.database import get_core_pool
    pool = await get_core_pool()
    if sejak_id is not None:
        audit = await pool.fetch(
            "SELECT id, user_id, status, prompt_text, ai_json_filter FROM audit_logs WHERE branch_code = $1 "
            "AND id >= $2 ORDER BY id", cabang, sejak_id)
    else:
        audit = await pool.fetch(
            "SELECT id, user_id, status, prompt_text, ai_json_filter FROM audit_logs WHERE branch_code = $1 "
            "AND created_at >= now() - make_interval(days => $2) ORDER BY id", cabang, hari)
    if not audit:
        return [], {}
    runs = await pool.fetch("SELECT id, detail FROM eval_runs WHERE id IN (SELECT DISTINCT r.id FROM eval_runs r, "
                            "jsonb_array_elements(r.detail) e WHERE (e->>'query_id')::bigint >= $1)", audit[0]["id"])
    run_per_audit = {}
    for r in runs:
        for item in _json(r["detail"]) if isinstance(r["detail"], str) else (r["detail"] or []):
            if isinstance(item, dict) and str(item.get("query_id") or "").isdigit():
                run_per_audit[int(item["query_id"])] = r["id"]
    return [{**dict(a), "ai_json_filter": _json(a["ai_json_filter"])} for a in audit], run_per_audit


def cetak(hasil: dict) -> None:
    print(f"permintaan: {hasil['permintaan']} (nyata {hasil['nyata']}, eval {hasil['permintaan'] - hasil['nyata']})")
    print("\njalur:")
    for nama, j in sorted(hasil["jalur"].items()):
        print(f"  {nama:9} {j.get('permintaan', 0):4} permintaan, gagal {j.get('gagal', 0)}, "
              f"dengan tolakan {j.get('dengan_tolakan', 0)}, run_sql dibuka {j.get('run_sql_dibuka', 0)}, "
              f"panggilan AI rata-rata {j.get('llm_rata')}")
    print("\nkelas kegagalan (LAYAK = >= 2 run eval atau >= 2 permintaan nyata; lama = tidak muncul sejak audit "
          f"#{hasil['batas_terbaru']}, awal dua run eval terakhir):")
    for kelas, d in hasil["kelas"].items():
        tanda = "LAYAK" if d["layak_ditangani"] else ("lama" if d["lama"] else "catat")
        print(f"  {tanda:5} {d['permintaan']:3}x  run {d['run'] or '-'}  nyata {d['nyata']}  "
              f"terakhir #{d['terakhir']}  {kelas}")
        for c in d["contoh"]:
            print(f"          {c}")


async def utama() -> None:
    from app.services.kelas_kegagalan import laporan, ringkas
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cabang", required=True)
    ap.add_argument("--hari", type=int, default=7)
    ap.add_argument("--sejak-id", type=int)
    ap.add_argument("--tanpa-eval", action="store_true", help="hanya trafik nyata")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    audit, run_per_audit = await _ambil(a.cabang, a.hari, a.sejak_id)
    ringkasan = [ringkas(b) for b in audit]
    if a.tanpa_eval:
        ringkasan = [r for r in ringkasan if not r["eval"]]
    hasil = laporan(ringkasan, run_per_audit)
    if a.json:
        print(json.dumps(hasil, ensure_ascii=False, indent=2, default=list))
    else:
        cetak(hasil)


if __name__ == "__main__":
    asyncio.run(utama())
