"""Rekam kasus golden set untuk tes pipeline offline (review 3.13).

Menjalankan kasus terpilih lewat jalur evaluasi produksi (`eval_runner._proses_satu_case` -> engine Vanna) dengan
provider dan tenant sungguhan, lalu menyimpan per kasus: argumen setiap `jalankan_satu`, urutan respons model,
query tenant beserta hasilnya, dan hasil agent. Tes `tests/test_pipeline_rekaman.py` memutar ulang tanpa keduanya.

Rekaman tidak memuat kredensial (password sumber, API key). Skema disimpan hanya untuk tabel yang muncul di SQL
rekaman atau di respons model. Pilih kasus berjawaban angka/agregat supaya data baris tenant tidak ikut tersimpan.
Konteks native dimatikan selama merekam (ConversationStore tidak bisa diserialisasi); kasus lanjutan tidak dipilih.
KB runtime tenant (megabyte, isi definisi bisnis) tidak disimpan: hanya jumlah dan sidiknya. Putar ulang memakai KB
kosong; tes membandingkan hasilnya dengan rekaman, jadi kasus yang bergantung pada isi KB akan terlihat gagal.
Hasil SQL acuan (`sql_harapan`) dijalankan baca-saja dan ikut disimpan untuk pembanding L4.

Pemakaian (dari backend/, provider dan tenant lokal harus hidup; memakai kuota provider):
    .venv/Scripts/python.exe scripts/rekam_pipeline_golden.py --cabang TST_01 --pengguna user_jkt \
        --kasus 16 17 18 --keluar tests/fixtures/rekaman_pipeline
"""
from __future__ import annotations

import argparse
import asyncio
import contextvars
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.rekaman_pipeline import PoolRekam, buat_llm_rekam, enkode, ringkas_hasil  # noqa: E402

_aktif: contextvars.ContextVar = contextvars.ContextVar("rekaman_aktif", default=None)
CFG_DB_REKAMAN = {"host": "rekaman", "port": 0, "database": "rekaman", "user": "rekaman", "password": ""}
KWARGS_DIBUANG = {"tenant_pool", "conversation_store", "native_user_id", "native_conversation_id",
                  "native_stream_key"}


def _ai_config_aman(ai_config: dict | None) -> dict:
    ai = ai_config or {}
    return {"provider": ai.get("provider"), "model": ai.get("model"), "api_type": ai.get("api_type") or "openai",
            "api_key": "rekaman-tanpa-kunci"}


def _skema_ringkas(schema_config: dict, teks_rujukan: str) -> dict:
    tabel = (schema_config or {}).get("tables") or {}
    kata = set(re.findall(r"[a-z_][a-z0-9_]*", teks_rujukan.lower()))
    return {**{k: v for k, v in (schema_config or {}).items() if k != "tables"},
            "tables": {nama: info for nama, info in tabel.items() if nama.lower() in kata}}


async def utama(args) -> int:
    from app.core.config import settings
    from app.core.database import get_core_pool
    from app.services import eval_runner
    from app.services.agen import vanna_agen
    from app.services.chat_pipeline import resolve_tenant
    from app.services.tenant_pool import get_tenant_pool_manager

    settings.vanna_native_context_enabled = False
    asli_satu, asli_llm = vanna_agen.jalankan_satu, vanna_agen.buat_layanan_llm_vanna

    async def satu_rekam(cfg_db, pertanyaan, idx, schema_config, **kw):
        kasus = _aktif.get()
        catat = {"pertanyaan": pertanyaan, "idx": idx, "respons_model": []}
        pool = PoolRekam(kw["tenant_pool"]) if kw.get("tenant_pool") is not None else None
        if pool is not None:
            kw["tenant_pool"] = pool
        token = _aktif.set({**kasus, "_panggilan": catat})
        try:
            hasil = await asli_satu(cfg_db, pertanyaan, idx, schema_config, **kw)
        finally:
            _aktif.reset(token)
        kb = kw.get("runtime_kb") or []
        catat["runtime_kb_asli"] = {"jumlah": len(kb), "sha256": hashlib.sha256(
            json.dumps(enkode(kb), sort_keys=True).encode()).hexdigest()}
        catat["kwargs"] = enkode({k: (_ai_config_aman(v) if k == "ai_config" else [] if k == "runtime_kb" else v)
                                  for k, v in kw.items() if k not in KWARGS_DIBUANG})
        catat["tenant"] = pool.catatan if pool is not None else []
        catat["hasil"] = ringkas_hasil(hasil)
        rujukan = json.dumps([catat["respons_model"], catat["tenant"]], ensure_ascii=False, default=str)
        catat["schema_config"] = enkode(_skema_ringkas(schema_config, rujukan))
        kasus["panggilan"].append(catat)
        return hasil

    def llm_rekam(**config):
        return buat_llm_rekam(asli_llm(**config), _aktif.get()["_panggilan"]["respons_model"])

    vanna_agen.jalankan_satu = satu_rekam
    vanna_agen.buat_layanan_llm_vanna = llm_rekam

    core = await get_core_pool()
    tenant = await resolve_tenant(core, args.cabang)
    uid = await core.fetchval("SELECT id FROM users WHERE username = $1", args.pengguna)
    pengguna = await eval_runner.ambil_pengguna_eval(core, uid, args.cabang)
    kasus_db = await core.fetch(
        "SELECT id, pertanyaan, sql_harapan, catatan, jenis_harapan, giliran_awal, kategori, sql_harapan_blok "
        "FROM eval_cases WHERE tenant_id = $1 AND aktif AND id = ANY($2::int[]) ORDER BY id",
        tenant["tenant_id"], args.kasus)
    keluar = Path(args.keluar)
    keluar.mkdir(parents=True, exist_ok=True)
    gagal = 0
    for baris in kasus_db:
        kasus = dict(baris)
        wadah = {"panggilan": []}
        token = _aktif.set(wadah)
        try:
            hasil_kasus = await eval_runner._proses_satu_case(
                core, tenant, pengguna, args.cabang, kasus, get_tenant_pool_manager())
        finally:
            _aktif.reset(token)
        status = hasil_kasus.get("status")
        print(f"kasus {kasus['id']}: {status} panggilan={len(wadah['panggilan'])} "
              f"model={[len(p['respons_model']) for p in wadah['panggilan']]}")
        if not wadah["panggilan"]:
            gagal += 1
            continue
        sumber = await core.fetchrow("SELECT * FROM db_connections WHERE id = $1", tenant["db_connection_id"])
        pool_tenant = await get_tenant_pool_manager().get_pool(dict(sumber))
        async with pool_tenant.acquire() as conn:
            kolom, baris_acuan = await eval_runner._eksekusi_bandingkan(conn, kasus["sql_harapan"])
        rekaman = {"versi": 1, "kasus": {k: kasus[k] for k in ("id", "pertanyaan", "kategori", "sql_harapan")},
                   "status_eval": status, "alasan_eval": hasil_kasus.get("reason"),
                   "acuan": {"kolom": kolom, "baris": enkode(baris_acuan)},
                   "panggilan": wadah["panggilan"]}
        (keluar / f"kasus_{kasus['id']}.json").write_text(
            json.dumps(rekaman, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 1 if gagal else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cabang", required=True)
    p.add_argument("--pengguna", required=True, help="username pengguna chat yang berhak ke cabang")
    p.add_argument("--kasus", type=int, nargs="+", required=True)
    p.add_argument("--keluar", default="tests/fixtures/rekaman_pipeline")
    raise SystemExit(asyncio.run(utama(p.parse_args())))
