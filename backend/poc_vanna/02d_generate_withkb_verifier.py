"""POC Vanna 2.0 - M10: generate SQL DENGAN knowledge base + VERIFIER (skenario D).

Hipotesis yang diuji
--------------------
KB menghilangkan kebutuhan Vanna menjelajah `information_schema`. Karena verifier
6 gerbang menolak `information_schema` (tidak ada di whitelist skema), konflik
A ("verifier membutakan Vanna") seharusnya hilang begitu KB diinjeksi.

    D = KB (skenario C) + verifier (skenario A) sekaligus.

Kalau D = 4/4 -> hipotesis TERBUKTI: Vanna + KB + verifier bisa jalan bareng.
Kalau D < 4/4 -> hipotesis GUGUR: verifier tetap bentrok walau sudah ada KB.

Hubungan dengan script sebelumnya
---------------------------------
- `02a_generate_verifier.py`    = A : verifier, TANPA KB      -> 0/4
- `02b_generate_noverifier.py`  = B : tanpa verifier, TANPA KB -> 2/4
- `02c_generate_withkb.py`      = C : tanpa verifier, DENGAN KB -> 4/4
- `02d_generate_withkb_verifier.py` = D : DENGAN KB + verifier

Script ini adalah salinan 02c dengan SATU variabel tambahan: verifier 6 gerbang.
Pertanyaan, model, temperature, max_tool_iterations, runner, dan jalur injeksi KB
identik dengan 02c, sehingga C vs D = eksperimen terkontrol (hanya verifier yang
berbeda). Skenario A bisa direproduksi di harness yang sama lewat
`POC_PAKAI_KB=0` -> kontrol A' (verifier, tanpa KB, harness ini).

Verifier: 6 gerbang, persis pipeline produksi
---------------------------------------------
- Gerbang #1-#4 (offline) + #5 (EXPLAIN pre-flight) dipanggil lewat
  `app.services.query_verifier.verify_query` di `ToolRegistry.transform_args`,
  SEBELUM SQL apa pun dieksekusi. Verdict ditolak -> `ToolRejection`, dan SQL
  yang ditolak TIDAK PERNAH sampai ke database.
- Gerbang #6 (eksekusi terkurung) ditegakkan di koneksi runner:
  `default_transaction_read_only=on` + `statement_timeout=10000`
  (READ ONLY + timeout 10 dtk, sama seperti produksi).

Guard kesehatan verifier (penting - jangan dihapus)
---------------------------------------------------
`sql_guard.py` membaca klausa FROM lewat `Select.args["from_"]` (sqlglot 30; di
sqlglot 26 kuncinya `from`). Versi sqlglot yang tidak cocok membuat resolver kolom
mengembalikan "tidak ada sumber" dan verifier MENOLAK SEMUA kolom tanpa kualifikasi
(bukan karena kebijakan, tetapi karena bug kompatibilitas). POC ini karena itu:
  1. Mencetak versi sqlglot dan membandingkannya dengan produksi (30.36.0).
  2. Menjalankan self-test: SQL benar harus LOLOS, information_schema harus
     DITOLAK. Bila self-test gagal, script BERHENTI - hasilnya tidak sah.

Guard keras: default hanya menerima clone `poc_vanna_tenant`. Mode pembanding
eksplisit dapat menerima backup lokal TST_01 `backup_demo_otobitzcloud` saja.

Jalankan (dari root repo):
    backend\\.venv\\Scripts\\python.exe backend\\poc_vanna\\02d_generate_withkb_verifier.py
    # kontrol A' (verifier, tanpa KB) di harness yang sama:
    $env:POC_PAKAI_KB="0"; ...
    # lewat launcher (kredensial LLM didekripsi dari ai_configs):
    pwsh -NoProfile -File backend\\poc_vanna\\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py
"""
from __future__ import annotations

# Harness eksperimen POC M10. Logika agen ada di app/services/agen/vanna_agen.py;
# berkas ini hanya menambah konfigurasi DB clone, verdict domain, ground truth
# dan main(). Semua nama agen disalin ke namespace ini supaya run_demo.py dan
# skrip lama tetap bisa memakai `modul.<nama>`.
import asyncio
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
POC_DIR = Path(__file__).resolve().parent
ENV_POC = ROOT / ".env.poc"
ENV_BACKEND = BACKEND / ".env"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

from datetime import timezone  # noqa: E402

from app.services.agen import vanna_agen as _agen  # noqa: E402
from app.services.agen.jawaban_agen import validasi_target_db  # noqa: E402

globals().update({k: v for k, v in vars(_agen).items()
                  if not k.startswith("__") and k not in {"BACKEND", "jalankan_satu"}})

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_MASTER_TST01_WAJIB = "backup_demo_otobitzcloud"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}
_MASTER_TST01_CACHE: tuple[dict, dict] | None = None

# Versi sqlglot yang dipakai produksi (backend/.venv). Dipakai sebagai rujukan
# peringatan, BUKAN syarat mutlak - yang menentukan adalah self-test di bawah.
SQLGLOT_PRODUKSI = "30.36.0"

# 4 pertanyaan yang SAMA dengan M3 / M3-A / M3-B / M9 (apples-to-apples)
PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

RE_VIEW = re.compile(r"^(cari_|api_|vw_|view_)", re.I)

# --- verdict v1: kriteria asli 02a/02b (dipertahankan agar A/B/C/D sebanding) ---
SYARAT_V1 = {
    1: {"tabel": ["untt_penjualan"], "metrik": ["hjakhir", "hargajual"], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": ["count("], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_wo"], "metrik": ["totalestimasibiaya"], "filter": ["batal"]},
}

# --- verdict v2: kriteria KOREKSI KB (lihat catatan di 02c / docs 13.5) ---
SYARAT_V2 = {
    1: {"tabel": ["untt_penjualan"], "metrik": [["hjakhir", "hargajual"]], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": [["count("]], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_faktur"], "metrik": [["grandtotal"]], "filter": ["batal"]},
}

# --- ground truth terverifikasi langsung ke DB clone (lihat KB_FAKTA_GROUND_TRUTH) ---
GROUND_TRUTH = {
    1: {"jenis": "angka", "nilai": 69_825_000_000, "toleransi": 0.01,
        "label": "total penjualan 2025 = Rp 69.825.000.000"},
    2: {"jenis": "angka", "nilai": 350, "toleransi": 0.0,
        "label": "unit terjual 2025 = 350 unit"},
    3: {"jenis": "teks", "nilai": "ELYANI BELLA",
        "label": "salesman peringkat 1 2025 = ELYANI BELLA"},
    4: {"jenis": "angka", "nilai": 14_650_498_858, "toleransi": 0.01,
        "label": "omzet servis 2025 = Rp 14.650.498.858 (srvt_faktur.grandtotal)"},
}


def muat_konfigurasi_db() -> dict:
    """Muat clone default; akses dataset master hanya melalui mode lokal opt-in."""
    if not ENV_POC.exists():
        sys.exit(f"[FATAL] {ENV_POC} tidak ditemukan.")
    load_dotenv(ENV_POC, override=True)

    target = os.getenv("POC_DATA_TARGET", "clone").strip()
    if target == "master_tst01_readonly":
        cfg, _ = ambil_konfigurasi_master_tst01()
        return cfg
    if target != "clone":
        sys.exit("[FATAL] POC_DATA_TARGET tidak dikenal; server dibatalkan.")

    cfg = {
        "host": os.getenv("DB_POC_HOST", ""),
        "port": int(os.getenv("DB_POC_PORT", "0") or 0),
        "database": os.getenv("DB_POC_NAME", ""),
        "user": os.getenv("DB_POC_USER", ""),
        "password": os.getenv("DB_POC_PASSWORD", ""),
    }
    if cfg["database"] in DB_TERLARANG:
        sys.exit(
            f"[FATAL] target '{cfg['database']}' adalah DB tenant ASLI. "
            "POC dibatalkan (aturan isolasi)."
        )
    if cfg["database"] != DB_CLONE_WAJIB:
        sys.exit(
            f"[FATAL] target wajib '{DB_CLONE_WAJIB}', tetapi '{cfg['database']}'."
        )
    try:
        validasi_target_db(cfg["database"], cfg["host"], cfg["port"], "clone")
    except ValueError as e:
        sys.exit(f"[FATAL] {e}")
    return cfg


def ambil_konfigurasi_master_tst01() -> tuple[dict, dict]:
    """Ambil koneksi TST_01 dari environment launcher dan skema dari core DB."""
    global _MASTER_TST01_CACHE
    if _MASTER_TST01_CACHE is not None:
        return _MASTER_TST01_CACHE

    load_dotenv(ENV_BACKEND, override=False)
    import psycopg2
    host = os.getenv("POC_MASTER_TST01_HOST", "")
    port = int(os.getenv("POC_MASTER_TST01_PORT", "0") or 0)
    database = os.getenv("POC_MASTER_TST01_DATABASE", "")
    user = os.getenv("POC_MASTER_TST01_USER", "")
    password = os.getenv("POC_MASTER_TST01_PASSWORD", "")
    if database != DB_MASTER_TST01_WAJIB or user != "postgres" or not password:
        sys.exit("[FATAL] Koneksi TST_01 harus dimuat launcher dan cocok dengan target lokal.")
    try:
        validasi_target_db(database, host, int(port), "master_tst01_readonly")
    except ValueError as e:
        sys.exit(f"[FATAL] Target master TST_01 ditolak: {e}")

    conn = psycopg2.connect(
        host=os.getenv("CORE_DB_HOST", "localhost"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        dbname=os.getenv("CORE_DB_NAME", "ai-dms"),
        user=os.getenv("CORE_DB_USER", "postgres"),
        password=os.getenv("CORE_DB_PASSWORD", "postgres"),
        connect_timeout=5,
        options="-c default_transaction_read_only=on -c statement_timeout=5000",
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT schema_config_json FROM tenants WHERE branch_code = %s AND is_active",
                ("TST_01",),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        sys.exit("[FATAL] schema_config_json tenant TST_01 tidak ditemukan di core DB.")
    schema_config = row[0]
    cfg = {
        "host": host,
        "port": int(port),
        "database": database,
        "user": user,
        "password": password,
    }
    if not isinstance(schema_config, dict):
        schema_config = json.loads(schema_config)
    _MASTER_TST01_CACHE = (cfg, schema_config)
    return _MASTER_TST01_CACHE


def ambil_schema_config() -> dict:
    """`tenants.schema_config_json` TST_01 dari core DB (dibutuhkan verify_sql)."""
    if os.getenv("POC_DATA_TARGET", "clone").strip() == "master_tst01_readonly":
        return ambil_konfigurasi_master_tst01()[1]
    load_dotenv(ENV_BACKEND, override=False)
    import psycopg2

    conn = psycopg2.connect(
        host=os.getenv("CORE_DB_HOST", "localhost"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        dbname=os.getenv("CORE_DB_NAME", "ai-dms"),
        user=os.getenv("CORE_DB_USER", "postgres"),
        password=os.getenv("CORE_DB_PASSWORD", "postgres"),
    )
    cur = conn.cursor()
    cur.execute("SELECT schema_config_json FROM tenants WHERE branch_code = %s", ("TST_01",))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        sys.exit("[FATAL] schema_config_json TST_01 tidak ditemukan di core DB.")
    return row[0] if isinstance(row[0], dict) else json.loads(row[0])


def cek_kesehatan_verifier(schema_config: dict) -> dict:
    """Self-test WAJIB (offline): verifier harus menerima SQL benar & menolak meta-query.

    Menangkap bug kompatibilitas sqlglot (`Select.args['from_']` vs `from` ) yang
    membuat verifier menolak SEMUA kolom tanpa kualifikasi. Tanpa self-test ini,
    kegagalan lingkungan akan salah dibaca sebagai "verifier bentrok dengan KB".
    """
    from app.services.sql_guard import verify_sql

    import sqlglot

    uji_lolos = "SELECT nomor FROM untt_penjualan LIMIT 1"
    uji_tolak = "SELECT table_name FROM information_schema.tables LIMIT 1"
    v_lolos = verify_sql(uji_lolos, schema_config)
    v_tolak = verify_sql(uji_tolak, schema_config)

    laporan = {
        "sqlglot_versi": getattr(sqlglot, "__version__", "?"),
        "sqlglot_produksi": SQLGLOT_PRODUKSI,
        "uji_lolos_ok": bool(v_lolos.get("ok")),
        "uji_lolos_reason": v_lolos.get("reason"),
        "uji_tolak_gate": v_tolak.get("gate"),
        "uji_tolak_ok": bool(v_tolak.get("ok")),
    }
    laporan["sehat"] = bool(laporan["uji_lolos_ok"] and not laporan["uji_tolak_ok"])
    return laporan


async def cek_kesehatan_bridge(cfg_db: dict, schema_config: dict) -> dict:
    """Self-test gerbang #5: EXPLAIN pre-flight lewat jembatan verifier.

    Dijalankan SEBELUM panggilan LLM pertama supaya kegagalan wiring (mis.
    `asyncpg` tidak terpasang) tidak terbaca sebagai "verifier menolak SQL".
    """
    penghubung = PenghubungVerifier(cfg_db, schema_config)
    try:
        v = await penghubung.verifikasi("SELECT nomor FROM untt_penjualan LIMIT 1")
        return {
            "ok": bool(v.get("ok")),
            "gate": v.get("gate"),
            "reason": v.get("reason"),
            "explain": (v.get("detail") or {}).get("explain"),
        }
    finally:
        await penghubung.tutup()


def _verdict(syarat: dict, sql: str | None, tabel: list[str]) -> dict:
    low = (sql or "").lower()
    tset = " ".join(tabel)
    tabel_ok = all(t in tset for t in syarat.get("tabel", []))
    grup_metrik = syarat.get("metrik", [])
    metrik_ok = all(any(alt in low for alt in grup) for grup in grup_metrik) if grup_metrik else True
    filter_ok = all(f in low for f in syarat.get("filter", []))
    all_view = bool(tabel) and all(RE_VIEW.match(t.split(".")[-1]) for t in tabel)
    sesuai = bool(sql) and tabel_ok and metrik_ok and filter_ok and not all_view
    return {
        "tabel_benar": tabel_ok,
        "metrik_benar": metrik_ok,
        "filter_wajib_ada": filter_ok,
        "hanya_view": all_view,
        "verdict": "SESUAI DOMAIN" if sesuai else "TIDAK SESUAI DOMAIN",
    }


def verdict_v1(idx: int, sql: str | None, tabel: list[str]) -> dict:
    return _verdict(SYARAT_V1.get(idx, {}), sql, tabel)


def verdict_v2(idx: int, sql: str | None, tabel: list[str]) -> dict:
    return _verdict(SYARAT_V2.get(idx, {}), sql, tabel)


def angka_dari_cuplikan(cuplikan: list[dict]) -> list[float]:
    out: list[float] = []
    for baris in cuplikan or []:
        for v in (baris or {}).values():
            if isinstance(v, Decimal):
                out.append(float(v))
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(float(v))
    return out


def cek_ground_truth(idx: int, cuplikan: list[dict], jawaban_teks: str) -> dict:
    gt = GROUND_TRUTH.get(idx)
    if not gt:
        return {"dievaluasi": False}

    if gt["jenis"] == "teks":
        target = gt["nilai"].upper()
        ketemu_hasil = any(
            target in str(v).upper() for baris in (cuplikan or []) for v in (baris or {}).values()
        )
        ketemu_teks = target in (jawaban_teks or "").upper()
        return {
            "dievaluasi": True,
            "target": gt["label"],
            "cocok": bool(ketemu_hasil or ketemu_teks),
            "ditemukan_di": ("hasil_sql" if ketemu_hasil else "") + ("|teks" if ketemu_teks else ""),
        }

    target = float(gt["nilai"])
    tol = float(gt.get("toleransi", 0.0))
    kandidat = angka_dari_cuplikan(cuplikan)
    for a in kandidat:
        if tol > 0:
            if target != 0 and abs(a - target) / abs(target) <= tol:
                return {"dievaluasi": True, "target": gt["label"], "cocok": True,
                        "nilai_terdekat": a, "selisih_relatif": abs(a - target) / abs(target)}
        elif abs(a - target) < 1e-9:
            return {"dievaluasi": True, "target": gt["label"], "cocok": True, "nilai_terdekat": a}

    terdekat = None
    if kandidat:
        terdekat = min(kandidat, key=lambda a: abs(a - target))
    return {
        "dievaluasi": True,
        "target": gt["label"],
        "cocok": False,
        "nilai_terdekat": terdekat,
        "selisih_relatif": (abs(terdekat - target) / abs(target)) if (terdekat is not None and target) else None,
    }




async def jalankan_satu(cfg_db: dict, pertanyaan: str, idx: int, schema_config: dict, **kwargs) -> dict:
    """Jalankan agen lalu tambahkan verdict domain dan ground truth eksperimen."""
    hasil = await _agen.jalankan_satu(cfg_db, pertanyaan, idx, schema_config, **kwargs)
    if "tabel_final" not in hasil:
        return hasil
    sql_final, tabel = hasil.get("sql_final"), hasil.get("tabel_final") or []
    cuplikan, jawaban_teks = hasil.get("sql_final_cuplikan"), hasil.get("jawaban_teks") or ""
    v1 = verdict_v1(idx, sql_final, tabel)
    hasil["verdict_v1"] = v1["verdict"]
    v2 = verdict_v2(idx, sql_final, tabel)
    hasil["verdict_v2"] = v2["verdict"]
    hasil["v2_tabel_benar"] = v2["tabel_benar"]
    hasil["v2_metrik_benar"] = v2["metrik_benar"]
    hasil["jawaban"] = cek_ground_truth(idx, cuplikan, jawaban_teks)
    return hasil


async def main() -> int:
    cfg_db = muat_konfigurasi_db()
    schema_config = ambil_schema_config()

    if not PAKAI_VERIFIER:
        sys.exit(
            "[FATAL] POC_VERIFIER=0 tidak diizinkan di script ini. Skenario tanpa "
            "verifier sudah diukur di 02c; mematikannya di sini akan menghapus "
            "variabel yang justru diuji."
        )

    print("=" * 78)
    print("M10 - Skenario D: Vanna + VERIFIER 6 gerbang + KNOWLEDGE BASE"
          if PAKAI_KB else
          "M10 - Kontrol A': Vanna + VERIFIER 6 gerbang, TANPA KB")
    print("=" * 78)
    print(f"DB target          : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print(f"LLM                : {os.getenv('POC_LLM_MODEL', 'glm-5.3-flash-promo')}")
    print("VERIFIER           : AKTIF - #1-#5 di transform_args, #6 di runner "
          f"(read-only + timeout {STATEMENT_TIMEOUT_MS} ms)")
    print(f"KNOWLEDGE BASE     : {'AKTIF (custom tool + enhancer)' if PAKAI_KB else 'TIDAK AKTIF'}")
    if PAKAI_KB:
        print(f"  korpus KB        : {len(kb_context.KB_SEMUA)} item "
              f"(maks {kb_context.MAKS_ITEM_DEFAULT} item diinjeksi/pertanyaan)")
        print(f"  few-shot         : {'DIBUANG (ablation: rules-only)' if TANPA_FEWSHOT else 'disertakan'}")
    print(f"Timeout/pertanyaan : {TIMEOUT_DETIK}s | max_tool_iterations: {os.getenv('POC_MAX_ITER', '6')} | temperature: {temperatur_demo()}")
    print()

    sehat = cek_kesehatan_verifier(schema_config)
    print("SELF-TEST VERIFIER (wajib lulus, kalau tidak hasilnya tidak sah)")
    print(f"  sqlglot          : {sehat['sqlglot_versi']} (produksi: {sehat['sqlglot_produksi']})")
    print(f"  SQL benar lolos  : {sehat['uji_lolos_ok']} "
          f"({sehat['uji_lolos_reason']})")
    print(f"  info_schema tolak: {sehat['uji_tolak_gate']} "
          f"(ok={sehat['uji_tolak_ok']})")
    print("  -> SEHAT" if sehat["sehat"] else "  -> TIDAK SEHAT")
    if not sehat["sehat"]:
        sys.exit(
            "[FATAL] Self-test verifier GAGAL. Verifier di environment ini tidak "
            "sehat, sehingga kegagalannya tidak bisa ditafsirkan sebagai bentrok "
            "KB vs verifier. Periksa versi sqlglot (produksi memakai "
            f"{SQLGLOT_PRODUKSI}); sql_guard membaca Select.args['from_'] yang "
            "di sqlglot 26 bernama 'from'."
        )

    bridge = await cek_kesehatan_bridge(cfg_db, schema_config)
    print(f"  gerbang #5      : ok={bridge['ok']} gate={bridge['gate']} "
          f"explain={bridge['explain']}")
    if not bridge["ok"]:
        sys.exit(
            "[FATAL] Jembatan verifier (gerbang #5 EXPLAIN) gagal SEBELUM panggilan "
            f"LLM: [{bridge['gate']}] {bridge['reason']}. Perbaiki wiring dulu - "
            "jangan menafsirkan ini sebagai penolakan verifier terhadap SQL Vanna."
        )
    print("  -> SEHAT\n")

    pertanyaan = [os.getenv("POC_PERTANYAAN")] if os.getenv("POC_PERTANYAAN") else PERTANYAAN_UJI
    hasil: list[dict] = []

    for i, q in enumerate(pertanyaan, 1):
        print("-" * 78)
        print(f"[{i}/{len(pertanyaan)}] {q}")
        print("-" * 78)
        r = await jalankan_satu(cfg_db, q, i, schema_config)
        hasil.append(r)

        print(f"status             : {r['status']}")
        print(f"durasi             : {r['durasi_s']} s")
        if r["kb_aktif"]:
            print(f"KB diinjeksi       : {r['kb_item_diinjeksi']} item / {r['kb_panjang_prompt']} char "
                  f"(tool dipanggil LLM: {r['kb_tool_dipanggil_llm']})")
        print(f"tool call          : {r['jumlah_tool_call']} "
              f"(lolos verifier: {r['jumlah_lolos_verifier']}, "
              f"ditolak: {r['jumlah_ditolak_verifier']}, "
              f"query meta: {r['jumlah_query_meta']})")
        if r["gate_penolakan"]:
            print(f"gate penolakan     : {r['gate_penolakan']}")
        print(f"tabel dipilih      : {', '.join(r['tabel_final']) or '(tidak ada SQL yang lolos verifier)'}")
        print(f"filter batal/retur : batal={r['filter_batal']} retur={r['filter_retur']}")
        print(f"verdict v1 (asli)  : {r['verdict_v1']}")
        print(f"verdict v2 (KB)    : {r['verdict_v2']}")
        jw = r["jawaban"]
        if jw.get("dievaluasi"):
            print(f"jawaban ground truth: {'COCOK' if jw['cocok'] else 'TIDAK COCOK'} "
                  f"(target: {jw['target']}; terdekat: {jw.get('nilai_terdekat')})")
        print("SQL final (yang lolos verifier & dieksekusi):")
        for line in (r["sql_final"] or "(TIDAK ADA SQL)").strip().splitlines():
            print(f"    {line}")
        if r["sql_ditolak"]:
            print("SQL yang DITOLAK verifier (contoh maks 3):")
            for d in r["sql_ditolak"][:3]:
                satu = " ".join(d["sql"].split())[:110]
                print(f"    - [{d['gate']}] {satu}")
        print()

        if i < len(pertanyaan) and JEDA_ANTAR_PERTANYAAN:
            await asyncio.sleep(JEDA_ANTAR_PERTANYAAN)

    sesuai_v1 = sum(1 for r in hasil if r["verdict_v1"] == "SESUAI DOMAIN")
    sesuai_v2 = sum(1 for r in hasil if r["verdict_v2"] == "SESUAI DOMAIN")
    cocok_jw = sum(1 for r in hasil if r["jawaban"].get("cocok"))
    ada_sql = sum(1 for r in hasil if r["sql_final"])
    total_durasi = round(sum(r["durasi_s"] for r in hasil), 2)
    total_meta = sum(r["jumlah_query_meta"] for r in hasil)

    ringkasan = {
        "kb_aktif": PAKAI_KB,
        "verifier_aktif": PAKAI_VERIFIER,
        "sqlglot_versi": sehat["sqlglot_versi"],
        "self_test_verifier_sehat": sehat["sehat"],
        "self_test_detail": sehat,
        "self_test_gerbang5": bridge,
        "jumlah_pertanyaan": len(hasil),
        "menghasilkan_sql_lolos_verifier": ada_sql,
        "sesuai_domain_v1": sesuai_v1,
        "sesuai_domain_v2": sesuai_v2,
        "jawaban_cocok_ground_truth": cocok_jw,
        "tanpa_filter_batal": sum(1 for r in hasil if not r["filter_batal"]),
        "pakai_totalestimasibiaya": sum(1 for r in hasil if r["pakai_totalestimasibiaya"]),
        "total_ditolak_verifier": sum(r["jumlah_ditolak_verifier"] for r in hasil),
        "total_lolos_verifier": sum(r["jumlah_lolos_verifier"] for r in hasil),
        "total_durasi_s": total_durasi,
        "rata_durasi_s": round(total_durasi / len(hasil), 2) if hasil else 0,
        "total_query_meta": total_meta,
        "total_tool_call": sum(r["jumlah_tool_call"] for r in hasil),
        "kb_tool_dipanggil_llm": sum(1 for r in hasil if r["kb_tool_dipanggil_llm"]),
    }

    keluaran = {
        "skenario": (
            "D - Vanna + verifier 6 gerbang + KB (custom tool + enhancer)" if PAKAI_KB
            else "A' - Vanna + verifier 6 gerbang, tanpa KB (harness M10)"
        ),
        "waktu_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "feat/vanna-poc",
        "db": cfg_db["database"],
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
            "temperature": temperatur_demo(),
            "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        },
        "verifier": (
            "DIPASANG - query_verifier.verify_query (#1-#5) di transform_args "
            f"+ gate #6 di runner (read-only, statement_timeout={STATEMENT_TIMEOUT_MS}ms)"
        ),
        "gate6_opsi_koneksi": OPSI_GATE6,
        "kb": {
            "aktif": PAKAI_KB,
            "korpus_total": len(kb_context.KB_SEMUA),
            "maks_item_per_pertanyaan": kb_context.MAKS_ITEM_DEFAULT,
            "sumber": "automotive_thesaurus + global_knowledge_base + golden set (M6)",
            "ground_truth_diinjeksi": False,
            "few_shot_disertakan": PAKAI_KB and not TANPA_FEWSHOT,
        },
        "ringkasan": ringkasan,
        "pertanyaan": hasil,
    }
    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    bawaan = "hasil_D_kb_verifier.json" if PAKAI_KB else "hasil_A2_verifier_tanpa_kb.json"
    berkas = DIR_HASIL / os.getenv("POC_OUT", bawaan)
    berkas.write_text(json.dumps(keluaran, ensure_ascii=False, indent=2), encoding="utf-8")

    label_ringkasan = (
        "SKENARIO D (KB + verifier)" if PAKAI_KB else "KONTROL A' (verifier tanpa KB)"
    )
    print("=" * 78)
    print(f"RINGKASAN {label_ringkasan}")
    print("=" * 78)
    print(f"SQL lolos verifier     : {ada_sql}/{len(hasil)}")
    print(f"ditolak/lolos verifier : {ringkasan['total_ditolak_verifier']} / {ringkasan['total_lolos_verifier']}")
    print(f"sesuai domain v1 (asli): {sesuai_v1}/{len(hasil)}")
    print(f"sesuai domain v2 (KB)  : {sesuai_v2}/{len(hasil)}")
    print(f"jawaban cocok GT       : {cocok_jw}/{len(hasil)}")
    print(f"query meta             : {total_meta}")
    print(f"durasi total/rata      : {total_durasi} s / {ringkasan['rata_durasi_s']} s")
    print(f"JSON hasil             : {berkas}")
    print("=" * 78)
    return 0 if ada_sql else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
