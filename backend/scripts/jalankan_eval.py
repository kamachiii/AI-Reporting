"""Jalankan pertanyaan uji satu cabang lewat mesin chat yang sebenarnya.

Menjalankan semua eval case aktif, menyimpan hasilnya ke eval_runs, lalu
mencetak ringkasan: akurasi, waktu, jumlah panggilan AI, dan sebab gagal.
Pakai ini sebelum dan sesudah perubahan supaya keputusan berbasis angka.

Satu putaran bervariasi beberapa kasus antar jalankan. Untuk membandingkan perubahan,
pakai --ulang 3 (atau lebih): tiap putaran tetap tersimpan sebagai run sendiri, lalu
dicetak rentang lulus total dan per kategori serta kasus yang goyah. Ringkasan JSON
ditulis ke poc_vanna/_artefak/ (diabaikan git).

Contoh:
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01 --batas 3
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01 --ulang 3 --jeda 2
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01 --akun tester01 --asap --jeda 2
    .venv/Scripts/python.exe scripts/jalankan_eval.py --cabang TST_01 --akun tester01 --kasus 18,19,30
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.eval_biaya import ambil_pembanding, banding_biaya, teks_banding  # noqa: E402
from app.services.eval_ringkasan import ringkas_ulangan  # noqa: E402
from app.services.eval_runner import (  # noqa: E402
    ambil_pengguna_eval, jalankan_eval, nilai_kesehatan_run, simpan_metrik,
)
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402

ARTEFAK = Path(__file__).resolve().parents[1] / "poc_vanna" / "_artefak"
# Uji asap TST_01: minimal satu kasus per kategori, sebagian besar stabil lulus di baseline (run #573-#575)
# supaya regresi cepat terlihat. Dipakai setiap prompt/model/gerbang berubah; set penuh --ulang 3 hanya
# saat ganti model atau sebelum rilis.
KASUS_ASAP = [16, 18, 37, 85, 86, 93, 88, 45, 91, 44, 42, 84, 35, 80, 34]
LULUS = {"persis", "semantik"}


def cetak_putaran(hasil: dict, run_id, branch_code: str, kesehatan: dict, rinci: bool) -> None:
    print(f"\nrun #{run_id}  cabang {branch_code}")
    print(f"akurasi: {hasil['lulus']}/{hasil['total']}"
          f"  ({round(hasil['pass_rate'] * 100)}%)")

    sebab = Counter()
    waktu = []
    panggilan = []
    for case in hasil["detail"]:
        waktu.append(float(case.get("durasi_s") or 0))
        panggilan.append(int(case.get("llm_calls") or 0))
        if case["status"] not in LULUS:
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
    if not rinci:
        return

    print("\nper pertanyaan:")
    for case in hasil["detail"]:
        tanda = "OK  " if case["status"] in LULUS else "GAGAL"
        print(f"  {tanda} [{case['status']}] {case['pertanyaan'][:62]}")
        if case["status"] not in LULUS:
            print(f"        sebab: {str(case.get('alasan'))[:110]}")
    if sebab:
        print("\nsebab gagal terbanyak:")
        for alasan, jumlah in sebab.most_common():
            print(f"  {jumlah}x  {alasan}")


def _persen(nilai) -> str:
    return "-" if nilai is None else f"{round(nilai * 100)}%"


def cetak_ringkasan_ulangan(ringkasan: dict, run_ids: list) -> None:
    t = ringkasan["total"]
    print(f"\n=== ringkasan {ringkasan['putaran']} putaran (run {', '.join(f'#{r}' for r in run_ids)}) ===")
    print(f"lulus total: {_persen(t['min'])} - {_persen(t['maks'])}, rata-rata {_persen(t['rata'])}")
    print("\nper kategori (min - maks, rata-rata):")
    for nama, r in ringkasan["kategori"].items():
        print(f"  {nama:<22} {_persen(r['min'])} - {_persen(r['maks'])}, rata-rata {_persen(r['rata'])}")
    goyah = {c["id"]: c for c in ringkasan["kasus"]}
    if ringkasan["goyah"]:
        print("\nkasus goyah (kadang lulus, kadang gagal):")
        for i in ringkasan["goyah"]:
            c = goyah[i]
            print(f"  #{i} {c['lulus']}/{c['jalan']}  {str(c['pertanyaan'])[:70]}")
    selalu_gagal = [c for c in ringkasan["kasus"] if c["lulus"] == 0]
    if selalu_gagal:
        print("\nselalu gagal:")
        for c in selalu_gagal:
            sebab = c["alasan_gagal"][0] if c["alasan_gagal"] else "-"
            print(f"  #{c['id']} {str(c['pertanyaan'])[:60]}\n        sebab: {sebab[:110]}")


async def jalankan(branch_code: str, batas: int | None, username: str,
                   jeda: float = 0.0, lewati: int = 0, ulang: int = 1,
                   kasus_ids: list[int] | None = None) -> int:
    pool = await get_core_pool()
    user_id = await pool.fetchval("SELECT id FROM users WHERE username = $1", username)
    if user_id is None:
        print(f"akun '{username}' tidak ditemukan")
        return 1
    tester = await ambil_pengguna_eval(pool, user_id, branch_code)

    semua_detail, run_ids, kode = [], [], 0
    for _ in range(max(1, ulang)):
        hasil = await jalankan_eval(pool, branch_code, tester, batas=batas,
                                    tenant_pool_manager=get_tenant_pool_manager(),
                                    jeda_detik=jeda, lewati=lewati, kasus_ids=kasus_ids)
        simpan = await simpan_metrik(pool, branch_code, hasil,
                                     dijalankan_oleh=tester.get("username"),
                                     penguji=tester.get("username"))
        kesehatan = nilai_kesehatan_run(hasil['detail'])
        cetak_putaran(hasil, simpan['run_id'], branch_code, kesehatan, rinci=ulang <= 1)
        # Regresi biaya (panggilan AI, token, waktu) terhadap run sah terakhir dengan kasus yang sama.
        tenant_id = await pool.fetchval("SELECT tenant_id FROM eval_runs WHERE id = $1", simpan['run_id'])
        run_banding, detail_banding = await ambil_pembanding(pool, tenant_id, hasil['detail'], simpan['run_id'])
        for baris in teks_banding(banding_biaya(hasil['detail'], detail_banding), run_banding):
            print(baris)
        run_ids.append(simpan['run_id'])
        # Putaran tidak sah/diragukan tidak dicampur ke rentang akurasi.
        if kesehatan["status"] in {"tidak_sah", "diragukan"}:
            kode = max(kode, {"tidak_sah": 2, "diragukan": 3}[kesehatan["status"]])
            print("putaran ini tidak dimasukkan ke ringkasan.")
            continue
        semua_detail.append(hasil["detail"])

    if ulang > 1:
        ringkasan = ringkas_ulangan(semua_detail)
        cetak_ringkasan_ulangan(ringkasan, run_ids)
        ARTEFAK.mkdir(parents=True, exist_ok=True)
        berkas = ARTEFAK / f"eval_ulang_{branch_code}_{datetime.now():%Y%m%d_%H%M%S}.json"
        berkas.write_text(json.dumps({"cabang": branch_code, "run": run_ids, **ringkasan},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nringkasan JSON: {berkas}")
    # Kode keluar: 0 sah/perhatian, 2 tidak sah, 3 diragukan. Rangkaian skrip bisa membacanya.
    return kode


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cabang", default="TST_01")
    p.add_argument("--batas", type=int, default=None)
    p.add_argument("--akun", default="user_service_mgr")
    p.add_argument("--lewati", type=int, default=0,
                   help="lewati N kasus pertama (jalankan rangkaian panjang dalam beberapa bagian)")
    p.add_argument("--jeda", type=float, default=0.0,
                   help="detik jeda antar pertanyaan (hindari batas laju provider)")
    p.add_argument("--ulang", type=int, default=1,
                   help="jumlah putaran; >1 mencetak rentang lulus per kategori dan kasus goyah")
    p.add_argument("--kasus", default="",
                   help="uji terarah: id kasus dipisah koma, mis. 18,19,30 (bawaan semua kasus aktif)")
    p.add_argument("--asap", action="store_true",
                   help=f"uji asap {len(KASUS_ASAP)} kasus (satu per kategori), 1 putaran")
    a = p.parse_args()
    kasus_ids = [int(x) for x in a.kasus.split(",") if x.strip()] or (KASUS_ASAP if a.asap else None)
    return asyncio.run(jalankan(a.cabang, a.batas, a.akun, a.jeda, a.lewati, a.ulang, kasus_ids))


if __name__ == "__main__":
    raise SystemExit(main())
