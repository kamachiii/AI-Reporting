"""M11 - Demo server Vanna POC di atas FastAPI (port terpisah, BUKAN port platform).

Tujuan
------
Membungkus POC Vanna yang sudah terbukti (`02d_generate_withkb_verifier.py`:
KB + verifier 6 gerbang, 4/4 menurut `docs/POC-VANNA-HASIL.md` §14) menjadi satu
service HTTP yang bisa didemokan berdampingan dengan custom engine:

    custom engine  -> http://127.0.0.1:8000   (branch master, TIDAK disentuh)
    Vanna POC      -> http://127.0.0.1:9000   (file ini)

Prinsip desain
--------------
1. **Wrap, bukan rombak.** Seluruh logika agent/KB/verifier diimpor apa adanya
   dari `02d_generate_withkb_verifier.py` lewat `importlib` (nama file berawalan
   angka sehingga tidak bisa di-`import` biasa). Tidak ada salinan logika kedua,
   tidak ada monkey-patching, tidak ada file di `vanna/core/...` yang diubah.
2. **Fail-closed.** Kalau basic auth belum diset, verifier tidak sehat, jembatan
   gerbang #5 gagal, atau kredensial LLM tidak ada -> server MENOLAK START
   dengan pesan jelas. Tidak ada mode "jalan tapi tidak aman".
3. **Isolasi tetap.** Target default adalah clone `poc_vanna_tenant`. Untuk perbandingan
   lokal saja, launcher dapat memilih backup TST_01 yang eksplisit; target remote ditolak.
4. **Audit selalu ditulis.** Setiap percobaan (sukses, gagal, maupun auth gagal)
   ditulis ke file JSONL di `_artefak/audit/`. Tidak ada integrasi ke DB audit
   platform - memang di luar lingkup demo ini.

Endpoint
--------
- `GET  /health`  (tanpa auth) : liveness ringkas, tanpa data sensitif.
- UI demo React : route `/vanna-demo` pada frontend, memakai proxy `/vanna-api`.
- `GET  /`        (auth)       : deskripsi service + contoh pemakaian.
- `GET  /info`    (auth)       : konfigurasi efektif (DB, LLM, KB, verifier).
- `POST /chat`    (auth)       : pertanyaan -> SQL + hasil + jejak verifier & KB.

Cara jalan (dari root repo)
---------------------------
    pwsh -NoProfile -File backend\\poc_vanna\\_jalankan_demo.ps1
    # atau manual (kredensial LLM harus disuntik lebih dulu):
    backend\\.venv\\Scripts\\python.exe backend\\poc_vanna\\run_demo.py

Cek cepat tanpa menyalakan server (self-test KB + verifier, tanpa panggilan LLM):
    ...\\run_demo.py --cek

Catatan: file ini SENGAJA tidak menyentuh `app/`, custom engine, KB, maupun
branch `master`.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import importlib.util
import io
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field
from demo_config import (
    bersihkan_hasil_query_kedaluwarsa,
    csv_aman,
    validasi_host_loopback,
)

# ---------------------------------------------------------------------------
# Path & pemuatan modul POC (satu sumber kebenaran: 02d)
# ---------------------------------------------------------------------------
POC_DIR = Path(__file__).resolve().parent
BACKEND = POC_DIR.parent
ROOT = BACKEND.parent
ENV_POC = ROOT / ".env.poc"
ENV_BACKEND = BACKEND / ".env"

KEBUTUHAN_POC = "02d_generate_withkb_verifier.py"

# Batas panjang pertanyaan (demo: cegah payload absurd)
MAKS_PANJANG_PERTANYAAN = 500
EKSPOR_MAKS_BARIS = 100_000
EKSPOR_MAKS_BYTE = 100 * 1024 * 1024
EKSPOR_TIMEOUT_MS = 60_000
EKSPOR_TOKEN_TTL_S = 15 * 60

PERAN_VERIFIER = (
    "verifier 6 gerbang: #1-#5 di ToolRegistry.transform_args (query_verifier), "
    "#6 di runner (read-only + statement_timeout)"
)


def muat_modul_poc():
    """Impor `02d_generate_withkb_verifier.py` sebagai modul Python biasa.

    Nama file diawali angka sehingga tidak bisa diimpor lewat `import`; spec
    dimuat dari path. Modul 02d tidak punya efek samping saat diimpor
    (semua aksi ada di `main()` yang dijaga `if __name__ == "__main__"`).
    """
    jalur = POC_DIR / KEBUTUHAN_POC
    if not jalur.exists():
        raise RuntimeError(
            f"[FATAL] {jalur} tidak ditemukan. Demo ini WAJIB memakai ulang "
            "logika 02d (KB + verifier) - jalankan dari branch feat/vanna-poc."
        )
    spec = importlib.util.spec_from_file_location("poc_vanna_02d", jalur)
    if spec is None or spec.loader is None:  # pragma: no cover - kegagalan impor
        raise RuntimeError(f"[FATAL] gagal menyiapkan spec impor untuk {jalur}.")
    modul = importlib.util.module_from_spec(spec)
    sys.modules["poc_vanna_02d"] = modul
    spec.loader.exec_module(modul)
    return modul


poc = muat_modul_poc()


# ---------------------------------------------------------------------------
# Audit (file JSONL - di luar repo karena _artefak/ ter-gitignore)
# ---------------------------------------------------------------------------
class AuditLog:
    """Penulis audit append-only (JSONL). Satu baris = satu JSON valid.

    Yang ditulis hanya field yang dipilih eksplisit oleh pemanggil, sehingga
    kredensial LLM (`POC_LLM_API_KEY`) tidak pernah bisa ikut terserialisasi.
    """

    def __init__(self, jalur: Path) -> None:
        self.jalur = jalur
        self._lock = threading.Lock()
        self.jalur.parent.mkdir(parents=True, exist_ok=True)

    def tulis(self, **kejadian: Any) -> None:
        baris = {"ts_utc": datetime.now(timezone.utc).isoformat(), **kejadian}
        teks = json.dumps(baris, ensure_ascii=False, default=str)
        with self._lock:
            with self.jalur.open("a", encoding="utf-8") as berkas:
                berkas.write(teks + "\n")


# ---------------------------------------------------------------------------
# Konfigurasi (semua dari environment - tidak ada rahasia di file ini)
# ---------------------------------------------------------------------------
def _env_atau(nama: str, bawaan: str) -> str:
    nilai = os.getenv(nama)
    return nilai if nilai not in (None, "") else bawaan


def ambil_pengaturan() -> dict:
    """Baca konfigurasi demo. Gagal keras kalau ada yang kurang."""
    host = _env_atau("VANNA_DEMO_HOST", "127.0.0.1")
    try:
        validasi_host_loopback(host)
    except ValueError as e:
        raise RuntimeError(f"[FATAL] {e}") from e
    user = os.getenv("VANNA_DEMO_USER", "")
    sandi = os.getenv("VANNA_DEMO_PASSWORD", "")
    if not user or not sandi:
        raise RuntimeError(
            "[FATAL] Basic auth belum diset. Isi VANNA_DEMO_USER dan "
            "VANNA_DEMO_PASSWORD (launcher `_jalankan_demo.ps1` sudah "
            "menyediakan nilai default demo). Server demo tidak boleh jalan "
            "tanpa autentikasi."
        )
    if not os.getenv("POC_LLM_API_KEY", ""):
        raise RuntimeError(
            "[FATAL] POC_LLM_API_KEY belum ada di environment. Jalankan lewat "
            "backend\\poc_vanna\\_jalankan_demo.ps1 (kredensial didekripsi dari "
            "tabel ai_configs). Jangan menulis key ke file mana pun."
        )
    if not poc.PAKAI_VERIFIER:
        raise RuntimeError(
            "[FATAL] POC_VERIFIER=0 ditolak di server demo. Skenario tanpa "
            "verifier sudah diukur di 02c; demo ini mendemonstrasikan KB + "
            "verifier aktif (lihat docs/POC-VANNA-HASIL.md §14)."
        )

    dir_audit = Path(
        _env_atau(
            "VANNA_DEMO_AUDIT_FILE",
            str(poc.DIR_HASIL / "audit" / "demo_audit.jsonl"),
        )
    )
    return {
        "host": host,
        "port": int(_env_atau("VANNA_DEMO_PORT", "9000")),
        "user": user,
        "sandi": sandi,
        "konkurensi": max(1, int(_env_atau("VANNA_DEMO_CONCURRENCY", "1"))),
        "audit_file": dir_audit,
    }


def _norm(teks: str) -> str:
    """Normalisasi pertanyaan untuk pencocokan golden set."""
    bersih = " ".join((teks or "").lower().split())
    return bersih.strip(" ?!.,;")


# Pertanyaan golden set (M3/M3-A/M3-B/M9/M10) -> nomor untuk verdict + ground truth
PETA_GOLDEN: dict[str, int] = {
    _norm(q): i for i, q in enumerate(poc.PERTANYAAN_UJI, 1)
}


async def bangun_state() -> dict:
    """Inisialisasi berat + self-test. Dipakai lifespan server maupun `--cek`.

    Semua kegagalan di sini berarti server TIDAK BOLEH jalan (fail-closed).

    Sengaja `async` (bukan `asyncio.run` internal): dipanggil dari dalam event
    loop uvicorn, sehingga `asyncio.run` akan meledak dengan "cannot be called
    from a running event loop".
    """
    # 1. DB clone (02d menolak apa pun selain poc_vanna_tenant)
    try:
        cfg_db = poc.muat_konfigurasi_db()
    except SystemExit as e:  # 02d memakai sys.exit untuk guard isolasi
        raise RuntimeError(f"[FATAL] guard DB clone menolak start: {e}") from e

    # 2. schema_config TST_01 dari core DB (dibutuhkan verifier)
    try:
        schema_config = poc.ambil_schema_config()
    except SystemExit as e:
        raise RuntimeError(f"[FATAL] schema_config tidak terbaca: {e}") from e

    # 3. Self-test verifier (offline, tanpa LLM)
    sehat = poc.cek_kesehatan_verifier(schema_config)
    if not sehat["sehat"]:
        raise RuntimeError(
            "[FATAL] Self-test verifier GAGAL "
            f"(SQL benar lolos={sehat['uji_lolos_ok']}, "
            f"info_schema ditolak={sehat['uji_tolak_ok']}, "
            f"sqlglot={sehat['sqlglot_versi']}). Verifier tidak sehat = demo "
            "tidak sah. Jangan menafsirkan ini sebagai penolakan SQL Vanna."
        )

    # 4. Jembatan gerbang #5 (EXPLAIN pre-flight) sebelum LLM dipanggil
    bridge = await poc.cek_kesehatan_bridge(cfg_db, schema_config)
    if not bridge["ok"]:
        raise RuntimeError(
            "[FATAL] Jembatan verifier gerbang #5 gagal SEBELUM panggilan LLM: "
            f"[{bridge['gate']}] {bridge['reason']}"
        )

    # 5. Bukti KB bisa diinjeksi (murni retrieval, tanpa LLM)
    kb_contoh = []
    for q in poc.PERTANYAAN_UJI:
        item = poc.kb_context.ambil_kb_relevan(q, maks=poc.kb_context.MAKS_ITEM_DEFAULT)
        kb_contoh.append({
            "pertanyaan": q,
            "jumlah_item": len(item),
            "ids": [it["id"] for it in item],
            "panjang_teks": len(poc.kb_context.susun_teks_kb(item)),
        })
    if poc.PAKAI_KB and not any(k["jumlah_item"] for k in kb_contoh):
        raise RuntimeError(
            "[FATAL] KB aktif tetapi retrieval mengembalikan 0 item untuk semua "
            "pertanyaan uji. Demo tanpa KB bukan skenario yang dijanjikan."
        )

    return {
        "cfg_db": cfg_db,
        "schema_config": schema_config,
        "self_test_verifier": sehat,
        "self_test_bridge": bridge,
        "kb_pratinjau": kb_contoh,
    }


# ---------------------------------------------------------------------------
# Skema request/response
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    """Terima `pertanyaan` (utama) atau `question` (alias) - memudahkan demo."""

    pertanyaan: Optional[str] = Field(default=None, description="Pertanyaan bisnis (bahasa Indonesia).")
    question: Optional[str] = Field(default=None, description="Alias dari `pertanyaan`.")

    def teks_pertanyaan(self) -> str:
        return (self.pertanyaan or self.question or "").strip()


class ExportRequest(BaseModel):
    """Token ekspor dikirim di body agar tidak tercetak di access log URL."""

    token: str = Field(min_length=32, max_length=128)


# ---------------------------------------------------------------------------
# Aplikasi
# ---------------------------------------------------------------------------
security = HTTPBasic(auto_error=False)


def verifikasi_basic_auth(
    request: Request,
    kredensial: Optional[HTTPBasicCredentials] = Depends(security),
) -> str:
    """Basic auth sederhana: user/sandi dari env, dibandingkan konstan-waktu."""
    harap_user = request.app.state.demo_user
    harap_sandi = request.app.state.demo_sandi
    klien = request.client.host if request.client else "?"

    if kredensial is None:
        request.app.state.audit.tulis(
            event="auth_gagal",
            user=None,
            client=klien,
            path=str(request.url.path),
            alasan="tanpa kredensial",
        )
        raise HTTPException(
            status_code=401,
            detail="Autentikasi basic diperlukan.",
            headers={"WWW-Authenticate": "Basic"},
        )

    user_ok = secrets.compare_digest(kredensial.username.encode(), harap_user.encode())
    sandi_ok = secrets.compare_digest(kredensial.password.encode(), harap_sandi.encode())
    if not (user_ok and sandi_ok):
        request.app.state.audit.tulis(
            event="auth_gagal",
            user=kredensial.username,
            client=klien,
            path=str(request.url.path),
            alasan="kredensial salah",
        )
        raise HTTPException(
            status_code=401,
            detail="Kredensial salah.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return kredensial.username


@asynccontextmanager
async def lifespan(app: FastAPI):
    pengaturan = ambil_pengaturan()
    state = await bangun_state()

    app.state.pengaturan = pengaturan
    app.state.state_poc = state
    app.state.demo_user = pengaturan["user"]
    app.state.demo_sandi = pengaturan["sandi"]
    app.state.audit = AuditLog(pengaturan["audit_file"])
    app.state.sem = asyncio.Semaphore(pengaturan["konkurensi"])
    app.state.ekspor = {}
    app.state.ekspor_lock = asyncio.Lock()
    app.state.ekspor_run_lock = asyncio.Lock()
    direktori_ekspor = poc.DIR_HASIL / "exports"
    bersihkan_hasil_query_kedaluwarsa(poc.DIR_HASIL, umur_minimum_detik=0)
    if direktori_ekspor.exists():
        kedaluwarsa = time.time() - 24 * 60 * 60
        for file_lama in direktori_ekspor.glob("vanna-poc-export-*.csv"):
            if file_lama.stat().st_mtime < kedaluwarsa:
                _hapus_file(str(file_lama))

    cfg = state["cfg_db"]
    print("=" * 78)
    print("VANNA POC DEMO SERVER (FastAPI) - terpisah dari custom engine")
    print("=" * 78)
    print(f"URL           : http://{pengaturan['host']}:{pengaturan['port']}")
    print(f"Basic auth    : user='{pengaturan['user']}' sandi=<dari env>")
    print(f"DB target     : {cfg['user']}@{cfg['host']}:{cfg['port']}/{cfg['database']}")
    print(f"LLM           : {os.getenv('POC_LLM_MODEL', '?')} @ {os.getenv('POC_LLM_BASE_URL', '?')}")
    print(f"KB            : {'AKTIF' if poc.PAKAI_KB else 'TIDAK AKTIF'} "
          f"({len(poc.kb_context.KB_SEMUA)} item, maks {poc.kb_context.MAKS_ITEM_DEFAULT}/pertanyaan)")
    print(f"Verifier      : {PERAN_VERIFIER}")
    print(f"  self-test   : SQL benar LOLOS={state['self_test_verifier']['uji_lolos_ok']}, "
          f"meta-query DITOLAK={not state['self_test_verifier']['uji_tolak_ok']} "
          f"(sqlglot {state['self_test_verifier']['sqlglot_versi']})")
    print(f"  gerbang #5  : ok={state['self_test_bridge']['ok']}")
    print(f"Audit         : {pengaturan['audit_file']}")
    print("=" * 78)
    yield
    print("[demo] server berhenti.")


app = FastAPI(
    title="Vanna POC Demo",
    description=(
        "Wrapper HTTP untuk POC Vanna 2.0 (KB + verifier 6 gerbang). "
        "Bukan bagian dari custom engine."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict:
    """Liveness TANPA auth. Sengaja tidak memuat kredensial/DSN."""
    return {
        "status": "ok",
        "service": "vanna-poc-demo",
        "kb_aktif": bool(poc.PAKAI_KB),
        "verifier_aktif": bool(poc.PAKAI_VERIFIER),
    }


@app.get("/")
async def root(request: Request, user: str = Depends(verifikasi_basic_auth)) -> dict:
    return {
        "service": "Vanna POC Demo (FastAPI)",
        "catatan": "Terpisah dari custom engine platform; target DB lokal ditampilkan di /info.",
        "endpoint": {
            "GET /health": "liveness (tanpa auth)",
            "GET /": "deskripsi ini (auth)",
            "GET /info": "konfigurasi efektif (auth)",
            "POST /chat": "pertanyaan -> SQL + hasil (auth)",
        },
        "contoh": {
            "curl": (
                f"curl -u {user}:<sandi> -H \"Content-Type: application/json\" "
                "-d '{\"pertanyaan\":\"berapa total penjualan 2025\"}' "
                "http://127.0.0.1:9000/chat"
            )
        },
    }


@app.get("/info")
async def info(request: Request, user: str = Depends(verifikasi_basic_auth)) -> dict:
    state = request.app.state.state_poc
    cfg = state["cfg_db"]
    return {
        "db": {
            "dataset": os.getenv("POC_DATA_TARGET", "clone"),
            "host": cfg["host"],
            "port": cfg["port"],
            "database": cfg["database"],
            "user": cfg["user"],
        },
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "?"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "?"),
            "temperature": poc.temperatur_demo(),
            "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        },
        "kb": {
            "aktif": bool(poc.PAKAI_KB),
            "korpus_total": len(poc.kb_context.KB_SEMUA),
            "maks_item_per_pertanyaan": poc.kb_context.MAKS_ITEM_DEFAULT,
            "sumber": "automotive_thesaurus + global_knowledge_base + golden set (M6)",
            "ground_truth_diinjeksi": False,
        },
        "verifier": {
            "aktif": bool(poc.PAKAI_VERIFIER),
            "peran": PERAN_VERIFIER,
            "statement_timeout_ms": poc.STATEMENT_TIMEOUT_MS,
            "self_test": state["self_test_verifier"],
            "jembatan_gerbang5": state["self_test_bridge"],
        },
        "pertanyaan_golden_set": poc.PERTANYAAN_UJI,
        "audit_file": str(request.app.state.pengaturan["audit_file"]),
    }


@app.post("/chat")
async def chat(
    payload: ChatRequest,
    request: Request,
    user: str = Depends(verifikasi_basic_auth),
) -> dict:
    """Jalankan satu pertanyaan lewat agent Vanna (KB + verifier)."""
    pertanyaan = payload.teks_pertanyaan()
    klien = request.client.host if request.client else "?"
    audit: AuditLog = request.app.state.audit

    if not pertanyaan:
        audit.tulis(event="chat_ditolak", user=user, client=klien,
                    alasan="pertanyaan kosong")
        raise HTTPException(status_code=422, detail="Field 'pertanyaan' wajib diisi.")
    if len(pertanyaan) > MAKS_PANJANG_PERTANYAAN:
        audit.tulis(event="chat_ditolak", user=user, client=klien,
                    alasan=f"pertanyaan > {MAKS_PANJANG_PERTANYAAN} char",
                    panjang=len(pertanyaan))
        raise HTTPException(
            status_code=422,
            detail=f"Pertanyaan maksimum {MAKS_PANJANG_PERTANYAAN} karakter.",
        )

    state = request.app.state.state_poc
    no_golden = PETA_GOLDEN.get(_norm(pertanyaan), 0)
    mulai = time.perf_counter()

    try:
        async with request.app.state.sem:
            hasil = await poc.jalankan_satu(
                state["cfg_db"], pertanyaan, no_golden, state["schema_config"]
            )
    except Exception as e:  # infra error -> tetap ter-audit, pesan tetap ramah
        durasi = round(time.perf_counter() - mulai, 2)
        audit.tulis(
            event="chat_error",
            user=user,
            client=klien,
            pertanyaan=pertanyaan,
            durasi_s=durasi,
            error=f"{type(e).__name__}: {str(e)[:300]}",
        )
        raise HTTPException(
            status_code=502,
            detail=f"Gagal menjalankan pertanyaan: {type(e).__name__}: {str(e)[:200]}",
        ) from e

    masuk_golden = no_golden > 0
    batas_sql = _batas_sql(hasil.get("sql_final"))
    baris_hasil = hasil.get("sql_final_n_baris")
    mungkin_dibatasi = bool(
        baris_hasil is not None
        and batas_sql is not None
        and baris_hasil >= min(500, batas_sql)
    )
    jawaban = {
        "pertanyaan": hasil["pertanyaan"],
        "status": hasil["status"],
        "durasi_s": hasil["durasi_s"],
        "durasi_tahap": hasil.get("durasi_tahap", {}),
        "data_target": hasil.get("data_target", os.getenv("POC_DATA_TARGET", "clone")),
        "sql": hasil["sql_final"],
        "tabel": hasil["tabel_final"],
        "kolom": hasil["sql_final_kolom"],
        "jumlah_baris": hasil["sql_final_n_baris"],
        "baris": hasil["sql_final_cuplikan"],
        "cakupan_hasil": {
            "jenis": _jenis_hasil(hasil.get("sql_final")),
            "baris_hasil_query": hasil["sql_final_n_baris"],
            "baris_pratinjau": len(hasil["sql_final_cuplikan"] or []),
            "batas_baris_chat": 500,
            "batas_di_sql": batas_sql,
            "kelengkapan": (
                "mungkin_dibatasi"
                if mungkin_dibatasi
                else "cakupan_semantik_tidak_dapat_dipastikan"
            ),
            "mungkin_dibatasi": mungkin_dibatasi,
            "catatan": (
                "Agregat dihitung oleh SQL atas baris yang cocok dengan filter; "
                "kebenaran metrik tetap bergantung pada SQL dan definisi bisnis."
                if _jenis_hasil(hasil.get("sql_final")) == "agregat"
                else "Respons hanya menampilkan pratinjau. Jumlah baris menunjukkan "
                     "hasil SQL, bukan bukti bahwa seluruh data yang dimaksud user "
                     "sudah tercakup. Pada 500 baris, hasil mungkin dibatasi."
            ),
        },
        "ringkasan": hasil["jawaban_teks"],
        "filter_batal": hasil["filter_batal"],
        "filter_retur": hasil["filter_retur"],
        "jumlah_query_meta": hasil["jumlah_query_meta"],
        "pakai_information_schema": hasil["pakai_information_schema"],
        "kb": {
            "aktif": hasil["kb_aktif"],
            "item_diinjeksi": hasil["kb_item_diinjeksi"],
            "panjang_prompt_char": hasil["kb_panjang_prompt"],
            "ids": hasil["kb_ids"],
            "tool_dipanggil_llm": hasil["kb_tool_dipanggil_llm"],
        },
        "verifier": {
            "aktif": hasil["verifier_aktif"],
            "jumlah_dicek": hasil["jumlah_sql_dicek_verifier"],
            "lolos": hasil["jumlah_lolos_verifier"],
            "ditolak": hasil["jumlah_ditolak_verifier"],
            "gate_penolakan": hasil["gate_penolakan"],
            "sql_ditolak": hasil["sql_ditolak"],
        },
    }
    # Verdict v1/v2 & ground truth HANYA sah untuk 4 pertanyaan golden set
    # (kriterianya spesifik per nomor). Di luar itu jangan mengarang verdict.
    if masuk_golden:
        jawaban["golden_set"] = {
            "masuk": True,
            "no": no_golden,
            "verdict_v1_asli": hasil["verdict_v1"],
            "verdict_v2_kb": hasil["verdict_v2"],
            "ground_truth": hasil["jawaban"],
        }
    else:
        jawaban["golden_set"] = {
            "masuk": False,
            "catatan": (
                "Di luar 4 pertanyaan golden set: verdict domain & ground truth "
                "tidak dievaluasi (tidak ada kriterianya). Yang tetap berlaku: "
                "hasil verifier 6 gerbang dan jejak injeksi KB di atas."
            ),
        }

    sql_ekspor = hasil.get("sql_export")
    if hasil.get("status") == "OK" and sql_ekspor:
        token_ekspor = secrets.token_urlsafe(32)
        async with request.app.state.ekspor_lock:
            sekarang = time.time()
            request.app.state.ekspor = {
                k: v for k, v in request.app.state.ekspor.items()
                if v["kedaluwarsa"] > sekarang
            }
            request.app.state.ekspor[token_ekspor] = {
                "sql": sql_ekspor,
                "user": user,
                "kedaluwarsa": sekarang + EKSPOR_TOKEN_TTL_S,
            }
        jawaban["ekspor"] = {
            "tersedia": True,
            "endpoint": "/export",
            "token": token_ekspor,
            "metode": "POST",
            "format": "CSV UTF-8",
            "maks_baris": EKSPOR_MAKS_BARIS,
            "maks_ukuran_byte": EKSPOR_MAKS_BYTE,
            "timeout_detik": EKSPOR_TIMEOUT_MS // 1000,
            "berlaku_detik": EKSPOR_TOKEN_TTL_S,
            "catatan": (
                "Ekspor menjalankan ulang SQL yang lolos verifier. Jika melewati "
                "batas, ekspor dibatalkan dan user diminta menghubungi pihak berwenang."
            ),
        }
    else:
        jawaban["ekspor"] = {
            "tersedia": False,
            "catatan": "Ekspor hanya tersedia untuk hasil query final berstatus OK.",
        }

    audit.tulis(
        event="chat",
        user=user,
        client=klien,
        data_target=hasil.get("data_target", os.getenv("POC_DATA_TARGET", "clone")),
        pertanyaan=pertanyaan,
        status=hasil["status"],
        durasi_s=hasil["durasi_s"],
        durasi_tahap=hasil.get("durasi_tahap", {}),
        sql=hasil["sql_final"],
        tabel=hasil["tabel_final"],
        jumlah_baris=hasil["sql_final_n_baris"],
        verifier_aktif=hasil["verifier_aktif"],
        verifier_ditolak=hasil["jumlah_ditolak_verifier"],
        gate_penolakan=hasil["gate_penolakan"],
        kb_aktif=hasil["kb_aktif"],
        kb_item_diinjeksi=hasil["kb_item_diinjeksi"],
        golden_set=masuk_golden,
        no_golden=no_golden or None,
    )
    return jawaban


def _jenis_hasil(sql: Optional[str]) -> str:
    """Klasifikasi indikatif; tidak menyatakan kebenaran definisi bisnis."""
    if not sql:
        return "tidak_tersedia"
    try:
        import sqlglot
        from sqlglot import exp

        tree = sqlglot.parse_one(sql, read="postgres")
        return "agregat" if any(tree.find_all(exp.AggFunc)) else "daftar"
    except Exception:
        return "tidak_diketahui"


def _batas_sql(sql: Optional[str]) -> Optional[int]:
    """Baca LIMIT akar hasil SQL; nilai ini indikatif, bukan total baris sumber."""
    if not sql:
        return None
    try:
        import sqlglot

        tree = sqlglot.parse_one(sql, read="postgres")
        limit = tree.args.get("limit")
        expression = getattr(limit, "expression", None) if limit is not None else None
        if expression is None and limit is not None:
            expression = limit
        if expression is not None and expression.is_int:
            return int(expression.this)
    except Exception:
        return None
    return None


def _csv_aman(nilai: Any) -> Any:
    """Cegah formula injection tanpa mengubah nilai numerik negatif."""
    return csv_aman(nilai)


def _hapus_file(jalur: str) -> None:
    try:
        Path(jalur).unlink(missing_ok=True)
    except OSError:
        pass


@app.post("/export")
async def ekspor_csv(
    payload: ExportRequest,
    request: Request,
    user: str = Depends(verifikasi_basic_auth),
):
    """Jalankan ulang SQL lewat verifier khusus ekspor dan kirim CSV terbatas."""
    token = payload.token
    audit: AuditLog = request.app.state.audit
    async with request.app.state.ekspor_lock:
        tiket = request.app.state.ekspor.get(token)
        if (not tiket or tiket["kedaluwarsa"] <= time.time()
                or tiket["user"] != user):
            raise HTTPException(status_code=404, detail="Tautan ekspor tidak berlaku atau kedaluwarsa.")
        # Token satu kali mencegah unduhan berulang menjalankan query berat.
        request.app.state.ekspor.pop(token, None)

    if request.app.state.ekspor_run_lock.locked():
        async with request.app.state.ekspor_lock:
            if tiket["kedaluwarsa"] > time.time():
                request.app.state.ekspor[token] = tiket
        raise HTTPException(status_code=429, detail="Ekspor lain sedang berjalan. Coba lagi nanti.")
    await request.app.state.ekspor_run_lock.acquire()

    state = request.app.state.state_poc
    verifier = None
    file_path = None
    jumlah = 0
    ukuran = 0
    try:
        import asyncpg
        import sqlglot

        verifier = poc.PenghubungVerifier(state["cfg_db"], state["schema_config"])
        tree = sqlglot.parse_one(tiket["sql"], read="postgres")
        if tree.args.get("limit") is None:
            tree = tree.limit(EKSPOR_MAKS_BARIS + 1)
        sql_ekspor = tree.sql(dialect="postgres")
        verdict = await verifier.verifikasi(sql_ekspor, max_rows=EKSPOR_MAKS_BARIS + 1)
        if not verdict.get("ok"):
            audit.tulis(event="ekspor_gagal", user=user, alasan="ditolak_verifier",
                        gate=verdict.get("gate"), jumlah_baris=0)
            raise HTTPException(
                status_code=422,
                detail="Query ekspor tidak lolos verifier. Persempit permintaan atau hubungi pihak berwenang.",
            )
        sql_final = (verdict.get("detail") or {}).get("final_sql")
        if not sql_final:
            raise HTTPException(status_code=422, detail="Verifier tidak menghasilkan SQL ekspor.")

        export_dir = poc.DIR_HASIL / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        fd, file_path = tempfile.mkstemp(
            prefix="vanna-poc-export-", suffix=".csv", dir=export_dir
        )
        os.close(fd)
        cfg = state["cfg_db"]
        conn = await asyncpg.connect(
            host=cfg["host"], port=cfg["port"], database=cfg["database"],
            user=cfg["user"], password=cfg["password"], timeout=10,
            server_settings={
                "statement_timeout": str(EKSPOR_TIMEOUT_MS),
                "default_transaction_read_only": "on",
            },
        )
        try:
            with open(file_path, "w", encoding="utf-8", newline="") as out:
                out.write("\ufeff")
                ukuran = 3
                buffer = io.StringIO(newline="")
                writer = csv.writer(buffer, lineterminator="\r\n")
                async with conn.transaction(readonly=True):
                    async for row in conn.cursor(sql_final, prefetch=1000):
                        if jumlah >= EKSPOR_MAKS_BARIS:
                            raise OverflowError("batas jumlah baris ekspor tercapai")
                        if jumlah == 0:
                            ukuran = _tulis_baris_csv(
                                writer, buffer, out,
                                [_csv_aman(k) for k in row.keys()], ukuran,
                            )
                        ukuran = _tulis_baris_csv(
                            writer, buffer, out,
                            [_csv_aman(v) for v in row.values()], ukuran,
                        )
                        jumlah += 1
                out.flush()
        finally:
            await conn.close()
        audit.tulis(event="ekspor_sukses", user=user, jumlah_baris=jumlah,
                    ukuran_byte=ukuran, format="csv")
        return FileResponse(
            file_path,
            media_type="text/csv; charset=utf-8",
            filename=f"vanna-export-{jumlah}-rows-{uuid.uuid4().hex[:10]}.csv",
            headers={
                "X-Export-Rows": str(jumlah),
                "X-Export-Complete": "true",
                "X-Export-Scope": "verified-query-result",
            },
            background=BackgroundTask(_hapus_file, file_path),
        )
    except OverflowError as e:
        _hapus_file(file_path) if file_path else None
        audit.tulis(event="ekspor_dibatalkan", user=user, alasan=str(e),
                    jumlah_baris=jumlah, ukuran_byte=ukuran)
        raise HTTPException(
            status_code=413,
            detail=("Ekspor melewati batas 100.000 baris atau 100 MB dan dibatalkan "
                    "tanpa mengirim file parsial. Persempit permintaan atau hubungi pihak berwenang."),
        ) from e
    except HTTPException:
        _hapus_file(file_path) if file_path else None
        raise
    except Exception as e:
        _hapus_file(file_path) if file_path else None
        audit.tulis(event="ekspor_gagal", user=user,
                    alasan=f"{type(e).__name__}: {str(e)[:200]}",
                    jumlah_baris=jumlah, ukuran_byte=ukuran)
        # Timeout PostgreSQL/asyncpg tidak boleh tampak seperti ekspor sukses.
        if "timeout" in str(e).lower() or "canceling statement" in str(e).lower():
            raise HTTPException(
                status_code=504,
                detail="Ekspor melewati batas waktu 60 detik dan dibatalkan tanpa mengirim file parsial. Persempit permintaan atau hubungi pihak berwenang.",
            ) from e
        raise HTTPException(status_code=502, detail="Ekspor gagal; tidak ada file parsial yang dikirim.") from e
    finally:
        try:
            if verifier is not None:
                await verifier.tutup()
        except Exception as e:
            audit.tulis(
                event="ekspor_pembersihan_gagal",
                user=user,
                alasan=f"{type(e).__name__}: {str(e)[:200]}",
            )
        finally:
            request.app.state.ekspor_run_lock.release()


def _tulis_baris_csv(writer, buffer: io.StringIO, out, nilai: list[Any], ukuran: int) -> int:
    """Tulis satu record hanya jika ukuran byte masih dalam batas keras."""
    buffer.seek(0)
    buffer.truncate(0)
    writer.writerow(nilai)
    baris = buffer.getvalue()
    ukuran_baru = ukuran + len(baris.encode("utf-8"))
    if ukuran_baru > EKSPOR_MAKS_BYTE:
        raise OverflowError("batas ukuran file ekspor tercapai")
    out.write(baris)
    return ukuran_baru


# ---------------------------------------------------------------------------
# Mode CLI
# ---------------------------------------------------------------------------
def mode_cek() -> int:
    """Self-test KB + verifier tanpa menyalakan server dan tanpa panggilan LLM."""
    try:
        pengaturan = ambil_pengaturan()
    except RuntimeError as e:
        print(e)
        print("[cek] dilewati: butuh VANNA_DEMO_USER/PASSWORD + POC_LLM_API_KEY.")
        return 2
    state = asyncio.run(bangun_state())
    cfg = state["cfg_db"]

    print("=" * 78)
    print("CEK KESIAPAN DEMO VANNA (tanpa LLM)")
    print("=" * 78)
    print(f"Database      : {cfg['user']}@{cfg['host']}:{cfg['port']}/{cfg['database']} (OK)")
    print(f"Dataset       : {os.getenv('POC_DATA_TARGET', 'clone')}")
    print(f"KB            : {'AKTIF' if poc.PAKAI_KB else 'TIDAK AKTIF'} - korpus "
          f"{len(poc.kb_context.KB_SEMUA)} item")
    s = state["self_test_verifier"]
    print(f"Verifier      : AKTIF - SQL benar lolos={s['uji_lolos_ok']}, "
          f"meta-query ditolak={not s['uji_tolak_ok']} (gate {s['uji_tolak_gate']})")
    print(f"Gerbang #5    : ok={state['self_test_bridge']['ok']}")
    print("-" * 78)
    print("Injeksi KB per pertanyaan golden set (retrieval nyata, tanpa LLM):")
    for k in state["kb_pratinjau"]:
        print(f"  - {k['pertanyaan']}")
        print(f"      {k['jumlah_item']} item / {k['panjang_teks']} char | ids: {k['ids']}")
    print("-" * 78)
    print(f"Audit akan ditulis ke: {pengaturan['audit_file']}")
    print("Rencana       : " f"http://{pengaturan['host']}:{pengaturan['port']}")
    print("=" * 78)
    print("SIAP DEMO")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo server Vanna POC (FastAPI).")
    parser.add_argument(
        "--cek",
        action="store_true",
        help="Self-test KB + verifier lalu keluar (tanpa menyalakan server).",
    )
    argumen = parser.parse_args()

    if argumen.cek:
        return mode_cek()

    try:
        pengaturan = ambil_pengaturan()
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 2

    import uvicorn

    uvicorn.run(
        app,
        host=pengaturan["host"],
        port=pengaturan["port"],
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
