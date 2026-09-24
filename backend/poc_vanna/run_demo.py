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
3. **Isolasi tetap.** DB target tetap divalidasi `muat_konfigurasi_db()` milik
   02d: wajib `poc_vanna_tenant`. Server ini tidak pernah menyentuh DB tenant asli.
4. **Audit selalu ditulis.** Setiap percobaan (sukses, gagal, maupun auth gagal)
   ditulis ke file JSONL di `_artefak/audit/`. Tidak ada integrasi ke DB audit
   platform - memang di luar lingkup demo ini.

Endpoint
--------
- `GET  /health`  (tanpa auth) : liveness ringkas, tanpa data sensitif.
- `GET  /`        (auth)       : deskripsi service + contoh pemakaian.
- `GET  /info`    (auth)       : konfigurasi efektif (DB, LLM, KB, verifier).
- `POST /chat`    (auth)       : pertanyaan -> SQL + hasil + jejak verifier & KB.

Cara jalan (dari root repo)
---------------------------
    pwsh -NoProfile -File backend\\poc_vanna\\_jalankan_demo.ps1
    # atau manual (kredensial LLM harus disuntik lebih dulu):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\run_demo.py

Cek cepat tanpa menyalakan server (self-test KB + verifier, tanpa panggilan LLM):
    ...\\run_demo.py --cek

Catatan: file ini SENGAJA tidak menyentuh `app/`, custom engine, KB, maupun
branch `master`.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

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
        "host": _env_atau("VANNA_DEMO_HOST", "127.0.0.1"),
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
        "catatan": "Terpisah dari custom engine platform; DB = clone terisolasi.",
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
            "host": cfg["host"],
            "port": cfg["port"],
            "database": cfg["database"],
            "user": cfg["user"],
        },
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "?"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "?"),
            "temperature": 0.0,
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
    jawaban = {
        "pertanyaan": hasil["pertanyaan"],
        "status": hasil["status"],
        "durasi_s": hasil["durasi_s"],
        "sql": hasil["sql_final"],
        "tabel": hasil["tabel_final"],
        "kolom": hasil["sql_final_kolom"],
        "jumlah_baris": hasil["sql_final_n_baris"],
        "baris": hasil["sql_final_cuplikan"],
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

    audit.tulis(
        event="chat",
        user=user,
        client=klien,
        pertanyaan=pertanyaan,
        status=hasil["status"],
        durasi_s=hasil["durasi_s"],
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
    print(f"DB clone      : {cfg['user']}@{cfg['host']}:{cfg['port']}/{cfg['database']} (OK)")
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
