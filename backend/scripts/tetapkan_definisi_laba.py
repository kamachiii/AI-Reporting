"""Tetapkan definisi bawaan "laba unit" pada KB cabang (keputusan sementara 2026-12-02).

Bukti penetapan (database lokal TST_01, baca-saja):
- vw_detailprofit adalah laporan laba unit DMS: labaunit = (hjdpp - hjaccessories) - hpdpp, retur ditangani
  pada kolom terpisah totalretur.
- SUM(labaunit) + SUM(totalretur) sama dengan laba dari penjualan non-batal non-retur (hjdpp - hjaccessories
  - hpdpp) pada 11 dari 12 tahun; 2015 selisih Rp 4,16 juta pada satu baris retur.
- Hanya 1 dari 13.094 unit terjual tanpa harga pokok.
- Definisi "dashboard" (hjdpp - hpdpp) berbeda hanya oleh aksesori, yang bernilai 0 pada 2025.

Ini DEFAULT SEMENTARA, bukan pengesahan pemilik bisnis: kb_review.business_authority_approved tetap false.

Bawaan hanya MELIHAT. --terapkan menulis ke core DB dan menyimpan teks lama ke berkas rollback.
    .venv/Scripts/python.exe scripts/tetapkan_definisi_laba.py
    .venv/Scripts/python.exe scripts/tetapkan_definisi_laba.py --terapkan
    .venv/Scripts/python.exe scripts/tetapkan_definisi_laba.py --kembalikan sql/rollback_definisi_laba.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402

CABANG = ("TST_01", "TST_02")
TANGGAL = "2026-12-02"
BERKAS_ROLLBACK = Path(__file__).resolve().parents[1] / "sql" / "rollback_definisi_laba.json"

DEFINISI = (
    "laba unit resmi maps to laporan laba unit DMS vw_detailprofit: SUM(labaunit)+SUM(totalretur) per periode "
    "(filter periode memakai kolom thn dan bln milik view, bukan tanggal yang berupa max() dan terlalu mahal), yaitu harga jual DPP dikurangi aksesori dikurangi harga pokok DPP unit (hjdpp-hjaccessories-hpdpp), "
    "retur dikembalikan lewat totalretur; unit tanpa harga pokok dihitung 0 oleh view. Pada TST_01 hasilnya sama dengan "
    "laba dari penjualan non-batal non-retur. Ini DEFAULT SEMENTARA yang ditetapkan " + TANGGAL + ", belum disahkan pemilik "
    "bisnis: jawab langsung, sebut dasarnya pada kalimat pertama jawaban, dan jangan meminta klarifikasi. Definisi dashboard "
    "profit (hjdpp-hpdpp tanpa pengurangan aksesori) hanya dipakai bila pengguna menyebutnya. Jangan menyebut selisih bruto "
    "hjakhir-hpunit sebagai laba resmi. Laba dapat negatif bila harga pokok melebihi harga jual; sampaikan apa adanya."
)

ATURAN_LAMA = (
    "- Definisi laba unit harus menyebut sumber/dasar nilai: komponen labaunit vw_detailprofit memakai "
    "hjdpp-hjaccessories-hpdpp, dashboard memakai hjdpp-hpdpp. hpunit pembelian adalah nilai bruto, bukan otomatis HPP "
    "akuntansi. Jangan memilih rumus tanpa bukti atau menyebut selisih bruto jual/beli sebagai laba resmi. Gunakan sumber "
    "laporan yang dipilih atau minta klarifikasi spesifik bila kebijakan pajak/retur belum tersedia. Periksa kardinalitas "
    "dan kelengkapan pasangan biaya sebelum JOIN norangka."
)
ATURAN_V1 = (
    "- Laba unit (default sementara " + TANGGAL + ", belum disahkan pemilik): pakai laporan vw_detailprofit, yaitu "
    "SUM(labaunit)+SUM(totalretur) per thn/bln (hjdpp-hjaccessories-hpdpp, retur lewat totalretur). Sebut dasar ini pada kalimat "
    "pertama jawaban dan jangan meminta klarifikasi. hpunit pembelian adalah nilai bruto, bukan otomatis HPP akuntansi; jangan "
    "menyebut selisih bruto jual/beli sebagai laba resmi. Dashboard profit (hjdpp-hpdpp) hanya bila pengguna menyebutnya. "
    "Periksa kardinalitas dan kelengkapan pasangan biaya sebelum JOIN norangka."
)
ATURAN_V2 = (
    "- Laba unit (default sementara " + TANGGAL + ", belum disahkan pemilik): pakai laporan vw_detailprofit, yaitu "
    "SUM(labaunit)+SUM(totalretur) dengan filter tanggal >= awal AND tanggal < akhir, bukan thn/bln (hjdpp-hjaccessories-hpdpp, retur lewat totalretur). Sebut dasar ini pada kalimat "
    "pertama jawaban dan jangan meminta klarifikasi. hpunit pembelian adalah nilai bruto, bukan otomatis HPP akuntansi; jangan "
    "menyebut selisih bruto jual/beli sebagai laba resmi. Dashboard profit (hjdpp-hpdpp) hanya bila pengguna menyebutnya. "
    "Periksa kardinalitas dan kelengkapan pasangan biaya sebelum JOIN norangka."
)
ATURAN_BARU = (
    "- Laba unit (default sementara " + TANGGAL + ", belum disahkan pemilik): pakai laporan vw_detailprofit, yaitu "
    "SUM(labaunit)+SUM(totalretur) dengan filter thn (dan bln) milik view, bukan kolom tanggal yang mahal (hjdpp-hjaccessories-hpdpp, retur lewat totalretur). Sebut dasar ini pada kalimat "
    "pertama jawaban dan jangan meminta klarifikasi. hpunit pembelian adalah nilai bruto, bukan otomatis HPP akuntansi; jangan "
    "menyebut selisih bruto jual/beli sebagai laba resmi. Dashboard profit (hjdpp-hpdpp) hanya bila pengguna menyebutnya. "
    "Periksa kardinalitas dan kelengkapan pasangan biaya sebelum JOIN norangka."
)
SQL_HARAPAN = "SELECT SUM(labaunit) + SUM(totalretur) AS laba_unit FROM vw_detailprofit WHERE thn = 2025"


def _meta(nilai) -> dict:
    return json.loads(nilai) if isinstance(nilai, str) else dict(nilai or {})


async def ambil(pool) -> dict:
    glosarium = await pool.fetch(
        "SELECT id, branch_code, content, metadata FROM tenant_vector_kb "
        "WHERE branch_code = ANY($1::text[]) AND content LIKE 'laba unit resmi maps to%' ORDER BY id", list(CABANG))
    aturan = await pool.fetch(
        "SELECT id, branch_code, content, metadata FROM tenant_vector_kb "
        "WHERE branch_code = ANY($1::text[]) AND (position($2 in content) > 0 OR position($3 in content) > 0 OR position($4 in content) > 0) ORDER BY id",
        list(CABANG), ATURAN_LAMA, ATURAN_V1, ATURAN_V2)
    kasus = await pool.fetch(
        "SELECT id, pertanyaan, jenis_harapan, sql_harapan, catatan FROM eval_cases "
        "WHERE pertanyaan = 'Berapa laba penjualan unit tahun 2025?' ORDER BY id")
    item_tenant = []
    for t in await pool.fetch("SELECT id, knowledge_base FROM tenants"):
        kb = t["knowledge_base"]
        kb = json.loads(kb) if isinstance(kb, str) else (kb or {})
        for i in kb.get("knowledge_items") or []:
            if not isinstance(i, dict):
                continue
            cabang = (i.get("metadata") or {}).get("branch_code")
            isi = str(i.get("content") or "")
            if cabang in CABANG and (isi.startswith("laba unit resmi maps to") or ATURAN_LAMA in isi or ATURAN_V1 in isi or ATURAN_V2 in isi):
                item_tenant.append({"tenant_id": t["id"], "id": i.get("id"), "cabang": cabang, "item": i})
    return {"glosarium": [dict(r) for r in glosarium], "aturan": [dict(r) for r in aturan], "kasus": [dict(r) for r in kasus],
            "item_tenant": item_tenant}


async def terapkan(pool, keadaan: dict) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            for r in keadaan["glosarium"]:
                meta = _meta(r["metadata"])
                review = dict(meta.get("kb_review") or {})
                review.update(category="definition", business_authority_approved=False,
                              keputusan=f"default sementara {TANGGAL}, belum disahkan pemilik bisnis")
                meta.update(kb_review=review, blok="default_sementara")
                await conn.execute(
                    "UPDATE tenant_vector_kb SET content=$1, metadata=$2::jsonb, updated_at=CURRENT_TIMESTAMP WHERE id=$3",
                    DEFINISI, json.dumps(meta, ensure_ascii=False), r["id"])
            for r in keadaan["aturan"]:
                await conn.execute(
                    "UPDATE tenant_vector_kb SET content=replace(replace(replace(content,$1,$2),$3,$2),$4,$2), updated_at=CURRENT_TIMESTAMP WHERE id=$5",
                    ATURAN_LAMA, ATURAN_BARU, ATURAN_V1, ATURAN_V2, r["id"])
            for tid in sorted({x["tenant_id"] for x in keadaan["item_tenant"]}):
                kb = await conn.fetchval("SELECT knowledge_base FROM tenants WHERE id=$1 FOR UPDATE", tid)
                kb = json.loads(kb) if isinstance(kb, str) else dict(kb or {})
                sasaran = {x["id"] for x in keadaan["item_tenant"] if x["tenant_id"] == tid}
                for i in kb.get("knowledge_items") or []:
                    if not isinstance(i, dict) or i.get("id") not in sasaran:
                        continue
                    if str(i.get("content") or "").startswith("laba unit resmi maps to"):
                        meta = dict(i.get("metadata") or {})
                        review = dict(meta.get("kb_review") or {})
                        review.update(category="definition", business_authority_approved=False,
                                      keputusan=f"default sementara {TANGGAL}, belum disahkan pemilik bisnis")
                        meta.update(kb_review=review, blok="default_sementara")
                        i["content"], i["metadata"] = DEFINISI, meta
                    else:
                        i["content"] = i["content"].replace(ATURAN_LAMA, ATURAN_BARU).replace(ATURAN_V1, ATURAN_BARU).replace(ATURAN_V2, ATURAN_BARU)
                await conn.execute("UPDATE tenants SET knowledge_base=$1::jsonb, updated_at=CURRENT_TIMESTAMP WHERE id=$2",
                                   json.dumps(kb, ensure_ascii=False), tid)
            for r in keadaan["kasus"]:
                await conn.execute(
                    "UPDATE eval_cases SET jenis_harapan='data', sql_harapan=$1, catatan=$2, updated_at=CURRENT_TIMESTAMP WHERE id=$3",
                    SQL_HARAPAN,
                    f"definisi laba unit = SUM(labaunit)+SUM(totalretur) vw_detailprofit, default sementara {TANGGAL} "
                    "(belum disahkan pemilik); sebelumnya diharapkan klarifikasi", r["id"])


async def kembalikan(pool, berkas: Path) -> None:
    lama = json.loads(berkas.read_text(encoding="utf-8"))
    async with pool.acquire() as conn:
        async with conn.transaction():
            for r in lama["glosarium"]:
                await conn.execute("UPDATE tenant_vector_kb SET content=$1, metadata=$2::jsonb, updated_at=CURRENT_TIMESTAMP WHERE id=$3",
                                   r["content"], json.dumps(_meta(r["metadata"]), ensure_ascii=False), r["id"])
            for r in lama["aturan"]:
                await conn.execute("UPDATE tenant_vector_kb SET content=$1, updated_at=CURRENT_TIMESTAMP WHERE id=$2", r["content"], r["id"])
            for tid in sorted({x["tenant_id"] for x in lama.get("item_tenant", [])}):
                kb = await conn.fetchval("SELECT knowledge_base FROM tenants WHERE id=$1 FOR UPDATE", tid)
                kb = json.loads(kb) if isinstance(kb, str) else dict(kb or {})
                asli = {x["id"]: x["item"] for x in lama["item_tenant"] if x["tenant_id"] == tid}
                kb["knowledge_items"] = [asli.get(i.get("id"), i) if isinstance(i, dict) else i
                                         for i in (kb.get("knowledge_items") or [])]
                await conn.execute("UPDATE tenants SET knowledge_base=$1::jsonb, updated_at=CURRENT_TIMESTAMP WHERE id=$2",
                                   json.dumps(kb, ensure_ascii=False), tid)
            for r in lama["kasus"]:
                await conn.execute("UPDATE eval_cases SET jenis_harapan=$1, sql_harapan=$2, catatan=$3, updated_at=CURRENT_TIMESTAMP WHERE id=$4",
                                   r["jenis_harapan"], r["sql_harapan"], r["catatan"], r["id"])


async def jalankan(mode: str, berkas: str | None) -> int:
    pool = await get_core_pool()
    if mode == "kembalikan":
        await kembalikan(pool, Path(berkas))
        print(f"Dikembalikan dari {berkas}.")
        return 0
    keadaan = await ambil(pool)
    print(f"glosarium: {[r['id'] for r in keadaan['glosarium']]} | aturan tesaurus: {[r['id'] for r in keadaan['aturan']]} "
          f"| kasus eval: {[r['id'] for r in keadaan['kasus']]} "
          f"| item JSON tenant: {[(x['tenant_id'], x['id']) for x in keadaan['item_tenant']]}")
    if not (keadaan["glosarium"] and keadaan["kasus"]):
        print("Entri yang dicari tidak ditemukan (mungkin sudah diterapkan). Tidak ada perubahan.")
        return 1
    if mode != "terapkan":
        print("Dry-run: tidak ada yang ditulis. Tambahkan --terapkan.")
        return 0
    simpanan = keadaan
    if BERKAS_ROLLBACK.exists():
        # Teks asli sudah tersimpan dari penerapan sebelumnya: jangan ditimpa keadaan yang sudah diubah.
        simpanan = json.loads(BERKAS_ROLLBACK.read_text(encoding="utf-8"))
        for kunci in ("item_tenant",):
            if not simpanan.get(kunci):
                simpanan[kunci] = keadaan[kunci]
    BERKAS_ROLLBACK.write_text(json.dumps(simpanan, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    await terapkan(pool, keadaan)
    print(f"Diterapkan. Teks lama disimpan di {BERKAS_ROLLBACK}.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--terapkan", action="store_true")
    p.add_argument("--kembalikan", metavar="BERKAS")
    a = p.parse_args()
    mode = "kembalikan" if a.kembalikan else "terapkan" if a.terapkan else "lihat"
    return asyncio.run(jalankan(mode, a.kembalikan))


if __name__ == "__main__":
    raise SystemExit(main())
