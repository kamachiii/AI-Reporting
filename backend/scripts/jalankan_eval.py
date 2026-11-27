"""Jalankan pertanyaan uji satu cabang lewat mesin chat yang sebenarnya.

Menjalankan semua eval case aktif, menyimpan hasilnya ke eval_runs, lalu
mencetak ringkasan: akurasi, waktu, jumlah panggilan AI, dan sebab gagal.
Pakai ini sebelum dan sesudah perubahan supaya keputusan berbasis angka.

Contoh:
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01 --batas 3
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.eval_runner import (  # noqa: E402
    ambil_pengguna_eval, jalankan_eval, nilai_kesehatan_run, simpan_metrik,
)
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402


async def jalankan(branch_code: str, batas: int | None, username: str,
                   jeda: float = 0.0, lewati: int = 0) -> int:
    pool = await get_core_pool()
    user_id = await pool.fetchval("SELECT id FROM users WHERE username = $1", username)
    if user_id is None:
        print(f"akun '{username}' tidak ditemukan")
        return 1
    tester = await ambil_pengguna_eval(pool, user_id, branch_code)

    hasil = await jalankan_eval(pool, branch_code, tester, batas=batas,
                                tenant_pool_manager=get_tenant_pool_manager(),
                                jeda_detik=jeda, lewati=lewati)
    simpan = await simpan_metrik(pool, branch_code, hasil,
                                 dijalankan_oleh=tester.get("username"),
                                 penguji=tester.get("username"))

    print(f"\nrun #{simpan['run_id']}  cabang {branch_code}")
    print(f"akurasi: {hasil['lulus']}/{hasil['total']}"
          f"  ({round(hasil['pass_rate'] * 100)}%)")

    sebab = Counter()
    waktu = []
    panggilan = []
    for case in hasil["detail"]:
        waktu.append(float(case.get("durasi_s") or 0))
        panggilan.append(int(case.get("llm_calls") or 0))
        if case["status"] not in {"persis", "semantik"}:
            sebab[str(case.get("alasan") or case["status"]).split(":")[0][:70]] += 1
    if waktu:
        print(f"waktu per pertanyaan: rata-rata {sum(waktu) / len(waktu):.1f} detik,"
              f" terlama {max(waktu):.1f} detik")
    if any(panggilan):
        print(f"panggilan AI per pertanyaan: rata-rata"
              f" {sum(panggilan) / len(panggilan):.1f}, terbanyak {max(panggilan)}")

    # Kegagalan teknis provider (mis. HTTP 429) bukan jawaban salah, dan kegagalan generasi
    # yang banyak biasanya tanda provider tidak stabil. Run seperti itu tidak boleh dibaca
    # sebagai akurasi (ambang: eval_runner.nilai_kesehatan_run).
    kesehatan = nilai_kesehatan_run(hasil['detail'])
    total = kesehatan['total']
    if kesehatan['status'] == 'tidak_sah':
        print(f"\nPERINGATAN: {kesehatan['teknis']} dari {total} kasus gagal karena layanan AI "
              f"(bukan jawaban salah). Akurasi di atas TIDAK SAH; ulangi dengan --jeda.")
    elif kesehatan['status'] == 'perhatian':
        print(f"\nPERHATIAN: {kesehatan['teknis']} dari {total} kasus gagal karena layanan AI "
              f"(di bawah ambang). Ulangi kasus itu sebelum memakai angkanya.")
    elif kesehatan['status'] == 'diragukan':
        print(f"\nPERINGATAN: {kesehatan['generasi']} dari {total} kasus gagal di tahap generasi "
              f"(AI tidak memilih hasil utama / giliran awal gagal). Provider kemungkinan tidak "
              f"stabil: akurasi di atas DIRAGUKAN, ulangi sebelum dipakai.")
    print(f"kesehatan run: {kesehatan['status']}")

    print("\nper pertanyaan:")
    for case in hasil["detail"]:
        tanda = "OK  " if case["status"] in {"persis", "semantik"} else "GAGAL"
        print(f"  {tanda} [{case['status']}] {case['pertanyaan'][:62]}")
        if case["status"] not in {"persis", "semantik"}:
            print(f"        sebab: {str(case.get('alasan'))[:110]}")
    if sebab:
        print("\nsebab gagal terbanyak:")
        for alasan, jumlah in sebab.most_common():
            print(f"  {jumlah}x  {alasan}")

    (Path(__file__).resolve().parents[1] / "poc_vanna" / "_artefak").mkdir(
        parents=True, exist_ok=True)
    # Kode keluar: 0 sah/perhatian, 2 tidak sah, 3 diragukan. Rangkaian skrip bisa membacanya.
    return {"tidak_sah": 2, "diragukan": 3}.get(kesehatan["status"], 0)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cabang", default="TST_01")
    p.add_argument("--batas", type=int, default=None)
    p.add_argument("--akun", default="user_service_mgr")
    p.add_argument("--lewati", type=int, default=0,
                   help="lewati N kasus pertama (jalankan rangkaian panjang dalam beberapa bagian)")
    p.add_argument("--jeda", type=float, default=0.0,
                   help="detik jeda antar pertanyaan (hindari batas laju provider)")
    a = p.parse_args()
    return asyncio.run(jalankan(a.cabang, a.batas, a.akun, a.jeda, a.lewati))


if __name__ == "__main__":
    raise SystemExit(main())
