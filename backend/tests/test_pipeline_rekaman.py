"""Review 3.13 (TS L3/L4): kasus golden set diputar ulang offline dan deterministik.

Rekaman di `tests/fixtures/rekaman_pipeline/` dibuat `scripts/rekam_pipeline_golden.py` dari jalur evaluasi produksi
dengan provider dan tenant sungguhan. Tes ini menjalankan `vanna_agen.jalankan_satu` asli (prompt, registry tool,
verifier SQL, eksekusi, pemilihan hasil, penyaji jawaban) dengan:
- model diganti respons rekaman sesuai urutan (tanpa provider);
- tenant diganti hasil rekaman per teks SQL (tanpa database). SQL yang tidak terekam menggagalkan tes.

Yang dibuktikan per kasus:
- L3: status, SQL final, kolom, dan baris hasil sama persis dengan rekaman; semua respons model terpakai;
- L4: baris hasil setara dengan hasil SQL acuan golden set yang tersimpan di rekaman, dinilai dengan pembanding
  evaluasi produksi (`eval_runner.hasil_cocok`), untuk kasus yang lulus evaluasi saat direkam.

Perubahan kode yang menggeser SQL, verifier, atau penyaji jawaban terlihat di sini tanpa memakai kuota provider. Bila
perubahan itu disengaja, rekam ulang (lihat docstring skrip) dan jelaskan selisihnya di PROGRES.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from tests.rekaman_pipeline import (
    PoolPutar, buat_llm_putar, dekode, enkode, ringkas_hasil,
)

DIR_REKAMAN = Path(__file__).resolve().parent / "fixtures" / "rekaman_pipeline"
REKAMAN = sorted(DIR_REKAMAN.glob("kasus_*.json"))
CFG_DB_REKAMAN = {"host": "rekaman", "port": 0, "database": "rekaman", "user": "rekaman", "password": ""}
MINIMAL_KASUS = 10


def _muat(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_rekaman_tersedia_dan_bebas_kredensial():
    assert len(REKAMAN) >= MINIMAL_KASUS, f"Rekaman golden set kurang dari {MINIMAL_KASUS} kasus."
    for path in REKAMAN:
        teks = path.read_text(encoding="utf-8")
        data = json.loads(teks)
        for p in data["panggilan"]:
            kw = dekode(p["kwargs"])
            assert kw["ai_config"]["api_key"] == "rekaman-tanpa-kunci", path.name
        for terlarang in ("password\": \"", "sk-", "Bearer "):
            assert terlarang not in teks.replace('"password": ""', ""), (path.name, terlarang)


async def _putar_satu(panggilan: dict, monkeypatch) -> tuple[dict, object, PoolPutar]:
    from app.services.agen import vanna_agen

    llm = buat_llm_putar(panggilan["respons_model"])
    monkeypatch.setattr(vanna_agen, "buat_layanan_llm_vanna", lambda **_: llm)
    pool = PoolPutar(panggilan["tenant"])
    kwargs = dekode(panggilan["kwargs"])
    kwargs["tenant_pool"] = pool
    hasil = await vanna_agen.jalankan_satu(
        dict(CFG_DB_REKAMAN), panggilan["pertanyaan"], panggilan["idx"], dekode(panggilan["schema_config"]),
        **kwargs)
    return hasil, llm, pool


@pytest.mark.parametrize("path", REKAMAN, ids=[p.stem for p in REKAMAN])
def test_kasus_golden_set_diputar_ulang_identik_dengan_rekaman(path, monkeypatch):
    data = _muat(path)
    for panggilan in data["panggilan"]:
        hasil, llm, _pool = asyncio.run(_putar_satu(panggilan, monkeypatch))
        assert json.loads(json.dumps(ringkas_hasil(hasil))) == panggilan["hasil"], path.name
        assert llm.sisa == [], f"{path.name}: respons model rekaman tidak terpakai semua"


@pytest.mark.parametrize("path", REKAMAN, ids=[p.stem for p in REKAMAN])
def test_baris_hasil_setara_dengan_sql_acuan_golden_set(path, monkeypatch):
    from app.services.eval_runner import hasil_cocok

    data = _muat(path)
    if data["status_eval"] not in ("persis", "semantik"):
        pytest.skip(f"Kasus tidak lulus evaluasi saat direkam ({data['status_eval']}).")
    acuan = data.get("acuan")
    assert acuan, f"{path.name}: hasil SQL acuan tidak terekam"
    terakhir = data["panggilan"][-1]
    hasil, _llm, _pool = asyncio.run(_putar_satu(terakhir, monkeypatch))
    kolom = hasil.get("sql_final_kolom") or []
    baris = [[enkode(r.get(k)) for k in kolom] for r in hasil.get("sql_final_baris") or []]
    baris = json.loads(json.dumps(baris))
    assert hasil_cocok(dekode(baris), dekode(acuan["baris"]), data["kasus"]["sql_harapan"]), path.name
