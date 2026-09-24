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
`sql_guard.py` membaca klausa FROM lewat `Select.args["from"]`. Di sqlglot >= 30
kunci itu berubah menjadi `from_`, sehingga resolver kolom mengembalikan "tidak
ada sumber" dan verifier MENOLAK SEMUA kolom tanpa kualifikasi (bukan karena
kebijakan, tetapi karena bug kompatibilitas). POC ini karena itu:
  1. Mencetak versi sqlglot dan membandingkannya dengan produksi (26.3.0).
  2. Menjalankan self-test: SQL benar harus LOLOS, information_schema harus
     DITOLAK. Bila self-test gagal, script BERHENTI - hasilnya tidak sah.

Guard keras: menolak jalan kalau target bukan DB clone `poc_vanna_tenant`.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\02d_generate_withkb_verifier.py
    # kontrol A' (verifier, tanpa KB) di harness yang sama:
    $env:POC_PAKAI_KB="0"; ...
    # lewat launcher (kredensial LLM didekripsi dari ai_configs):
    pwsh -NoProfile -File backend\\poc_vanna\\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
POC_DIR = Path(__file__).resolve().parent
ENV_POC = ROOT / ".env.poc"
ENV_BACKEND = BACKEND / ".env"

if str(POC_DIR) not in sys.path:
    sys.path.insert(0, str(POC_DIR))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))  # agar app.services.* bisa di-import

import kb_context  # noqa: E402
import kb_injector_tool as kit  # noqa: E402

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

# Versi sqlglot yang dipakai produksi (backend/.venv). Dipakai sebagai rujukan
# peringatan, BUKAN syarat mutlak - yang menentukan adalah self-test di bawah.
SQLGLOT_PRODUKSI = "26.3.0"

# 4 pertanyaan yang SAMA dengan M3 / M3-A / M3-B / M9 (apples-to-apples)
PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

TIMEOUT_DETIK = int(os.getenv("POC_TIMEOUT", "300"))
JEDA_ANTAR_PERTANYAAN = float(os.getenv("POC_JEDA", "5"))
PAKAI_KB = os.getenv("POC_PAKAI_KB", "1") not in {"0", "false", "False", ""}
PAKAI_VERIFIER = os.getenv("POC_VERIFIER", "1") not in {"0", "false", "False", ""}
TANPA_FEWSHOT = os.getenv("POC_KB_TANPA_FEWSHOT", "0") not in {"0", "false", "False", ""}
KECUALI_JENIS = set(kb_context.JENIS_FEWSHOT) if TANPA_FEWSHOT else None
DIR_HASIL = BACKEND / "poc_vanna" / "_artefak"

# Gerbang #6 - parameter produksi (lihat query_verifier + executor F2.4)
STATEMENT_TIMEOUT_MS = int(os.getenv("POC_STATEMENT_TIMEOUT_MS", "10000"))
OPSI_GATE6 = (
    f"-c statement_timeout={STATEMENT_TIMEOUT_MS} "
    "-c default_transaction_read_only=on"
)

RE_META = re.compile(
    r"\b(information_schema|pg_catalog|pg_class|pg_attribute|pg_namespace|"
    r"pg_tables|pg_views|pg_proc|pg_type|pg_indexes|pg_stat\w*)\b",
    re.I,
)
RE_BATAL = re.compile(r"\bbatal\b", re.I)
RE_RETUR = re.compile(r"\bretur\b", re.I)
RE_READ = re.compile(r"^\s*(select|with|table|show|explain|values)\b", re.I)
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
    """Muat .env.poc + tolak target apa pun selain DB clone."""
    if not ENV_POC.exists():
        sys.exit(f"[FATAL] {ENV_POC} tidak ditemukan.")
    load_dotenv(ENV_POC, override=True)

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
    return cfg


def ambil_schema_config() -> dict:
    """`tenants.schema_config_json` TST_01 dari core DB (dibutuhkan verify_sql)."""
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

    Menangkap bug kompatibilitas sqlglot (`Select.args['from']` vs `from_` ) yang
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


# ---------------------------------------------------------------------------
# Utilitas analisis SQL
# ---------------------------------------------------------------------------
def query_meta(sql: str) -> bool:
    return bool(RE_META.search(sql or ""))


def tabel_dari_sql(sql: str) -> list[str]:
    """Daftar tabel yang direferensikan SQL (sqlglot, dialect postgres)."""
    if not sql:
        return []
    try:
        import sqlglot
        from sqlglot import exp
    except Exception:
        return []
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:
        return []
    cte = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    out: set[str] = set()
    for tb in tree.find_all(exp.Table):
        nama = (tb.name or "").lower()
        if not nama or nama in cte:
            continue
        skema = (tb.db or "").lower()
        out.add(f"{skema}.{nama}" if skema else nama)
    return sorted(out)


def pilih_sql_final_dieksekusi(eksekusi: list[dict]) -> str | None:
    """SQL data terakhir yang BENAR-BENAR dieksekusi (bukan query meta)."""
    data = [e["sql"] for e in eksekusi if not query_meta(e["sql"])]
    if data:
        return data[-1]
    return eksekusi[-1]["sql"] if eksekusi else None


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


def _json_aman(x):
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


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


# ---------------------------------------------------------------------------
# Verifier (gerbang #1-#5) - dipanggil SEBELUM eksekusi
# ---------------------------------------------------------------------------
class PenghubungVerifier:
    """Jembatan ke `query_verifier.verify_query` (gerbang #1-#5) untuk clone.

    Satu koneksi asyncpg dipakai ulang untuk semua EXPLAIN pre-flight; koneksi
    ini hanya dipakai verifier (tidak mengeksekusi query data). Gerbang #6 ada
    di runner eksekusi.
    """

    def __init__(self, cfg_db: dict, schema_config: dict, kb_forbidden=None) -> None:
        self.cfg_db = cfg_db
        self.schema_config = schema_config
        self.kb_forbidden = kb_forbidden
        self._conn = None
        self.dipanggil = 0
        self.gagal_bridge = 0

    async def _conn_baru(self):
        import asyncpg

        return await asyncpg.connect(
            host=self.cfg_db["host"],
            port=self.cfg_db["port"],
            database=self.cfg_db["database"],
            user=self.cfg_db["user"],
            password=self.cfg_db["password"],
            timeout=10,
        )

    async def _factory(self):
        if self._conn is None or self._conn.is_closed():
            self._conn = await self._conn_baru()
        return self._conn

    async def verifikasi(self, sql: str) -> dict:
        from app.services.query_verifier import verify_query

        self.dipanggil += 1
        try:
            return await verify_query(
                sql, self.schema_config, self._factory, kb_forbidden=self.kb_forbidden
            )
        except Exception as e:  # fail-closed: verifier yang error = TOLAK
            self.gagal_bridge += 1
            return {
                "ok": False,
                "gate": "infra",
                "reason": f"verifier gagal dijalankan: {type(e).__name__}: {str(e)[:200]}",
                "detail": {},
            }

    async def tutup(self) -> None:
        if self._conn is not None and not self._conn.is_closed():
            await self._conn.close()
            self._conn = None


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
def bangun_agent(
    cfg_db: dict,
    rekam: list[dict],
    eksekusi: list[dict],
    catatan_kb: list[dict],
    penghubung: PenghubungVerifier,
):
    """Agent Vanna 2.0 + KB custom + verifier #1-#5 di transform_args + #6 di runner."""
    from vanna.core.agent.agent import Agent
    from vanna.core.agent.config import AgentConfig
    from vanna.core.registry import ToolRegistry
    from vanna.core.tool import ToolRejection
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.openai import OpenAILlmService
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools import LocalFileSystem
    from vanna.tools.run_sql import RunSqlTool

    class VerifierRegistry(ToolRegistry):
        """Merekam + MEMVERIFIKASI (gerbang #1-#5). SQL ditolak TIDAK dieksekusi."""

        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if not isinstance(sql, str) or not sql.strip():
                return args

            catatan = {
                "tool": tool.name,
                "sql": sql,
                "meta": query_meta(sql),
            }
            rekam.append(catatan)

            if not PAKAI_VERIFIER:
                return args

            v = await penghubung.verifikasi(sql)
            detail = v.get("detail") or {}
            catatan.update({
                "ok": bool(v.get("ok")),
                "gate": v.get("gate"),
                "reason": v.get("reason"),
                "sql_final_verifier": detail.get("final_sql"),
                "explain": detail.get("explain"),
            })
            if not v.get("ok"):
                return ToolRejection(reason=f"[{v.get('gate')}] {v.get('reason')}")

            final_sql = detail.get("final_sql")
            if final_sql and final_sql != sql:
                catatan["limit_dipaksa"] = final_sql
                try:
                    args.sql = final_sql
                except Exception:
                    pass
            return args

    class RunnerAman(PostgresRunner):
        """Gerbang #6: READ ONLY + statement_timeout (opsi koneksi) + SELECT-only.

        Sekaligus merekam SQL yang benar-benar dieksekusi beserta hasilnya.
        """

        async def run_sql(self, args, context):
            sql = getattr(args, "sql", "") or ""
            if not RE_READ.match(sql):
                raise RuntimeError(
                    "POC safety: hanya pernyataan baca (SELECT) yang diizinkan "
                    "di clone - ini BUKAN verifier, hanya pengaman clone."
                )
            df = await super().run_sql(args, context)
            try:
                cuplikan = json.loads(
                    json.dumps(df.head(10).to_dict("records"), default=_json_aman)
                )
            except Exception:
                cuplikan = []
            eksekusi.append({
                "sql": sql,
                "kolom": [str(c) for c in df.columns],
                "n_baris": int(len(df)),
                "cuplikan": cuplikan,
                "meta": query_meta(sql),
            })
            return df

    class ResolverSederhana(UserResolver):
        """Vanna 2.0 tidak menyediakan resolver non-JWT; POC pakai user tetap."""

        async def resolve_user(self, request_context):
            return User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])

    api_key = os.getenv("POC_LLM_API_KEY", "")
    if not api_key:
        sys.exit(
            "[FATAL] POC_LLM_API_KEY belum diset. Jalankan lewat "
            "backend\\poc_vanna\\_jalankan_poc.ps1 (kredensial didekripsi dari "
            "ai_configs). Jangan tulis key ke file."
        )

    llm = OpenAILlmService(
        model=os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
        api_key=api_key,
        base_url=os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
    )

    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    registry = VerifierRegistry()
    registry.register_local_tool(
        RunSqlTool(
            sql_runner=RunnerAman(**cfg_db, options=OPSI_GATE6, connect_timeout=10),
            file_system=LocalFileSystem(str(DIR_HASIL)),
        ),
        [],
    )

    enhancer = None
    if PAKAI_KB:
        # API RESMI #1: custom tool di ToolRegistry.
        kit.pasang_kb_injector(registry, catatan=catatan_kb, kecuali_jenis=KECUALI_JENIS)
        # API RESMI #2: enhancer lewat parameter konstruktor Agent.
        enhancer = kit.buat_enhancer(catatan=catatan_kb, kecuali_jenis=KECUALI_JENIS)

    agent = Agent(
        llm_service=llm,
        tool_registry=registry,
        user_resolver=ResolverSederhana(),
        agent_memory=DemoAgentMemory(),
        llm_context_enhancer=enhancer,
        config=AgentConfig(
            stream_responses=False,
            max_tool_iterations=int(os.getenv("POC_MAX_ITER", "6")),
            temperature=0.0,
        ),
    )
    return agent


def buat_request_context(idx: int):
    from vanna.core.user.request_context import RequestContext

    return RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M10", "no": idx})


async def jalankan_satu(
    cfg_db: dict, pertanyaan: str, idx: int, schema_config: dict
) -> dict:
    """Satu pertanyaan = satu Agent baru (paritas proses-per-pertanyaan)."""
    rekam: list[dict] = []
    eksekusi: list[dict] = []
    catatan_kb: list[dict] = []
    penghubung = PenghubungVerifier(cfg_db, schema_config)
    agent = bangun_agent(cfg_db, rekam, eksekusi, catatan_kb, penghubung)

    teks: list[str] = []
    status = "OK"
    mulai = time.perf_counter()
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=buat_request_context(idx),
                message=pertanyaan,
                conversation_id=f"poc-m10-q{idx}",
            ):
                isi = None
                sc = getattr(komponen, "simple_component", None)
                if sc is not None and getattr(sc, "text", None):
                    isi = sc.text
                elif getattr(komponen, "content", None):
                    isi = komponen.content
                if isi:
                    teks.append(str(isi))

        await asyncio.wait_for(jalankan(), timeout=TIMEOUT_DETIK)
    except asyncio.TimeoutError:
        status = f"TIMEOUT >{TIMEOUT_DETIK}s"
    except Exception as e:
        status = f"ERROR: {type(e).__name__}: {str(e)[:200]}"
    finally:
        await penghubung.tutup()
    durasi = time.perf_counter() - mulai

    ditolak = [r for r in rekam if r.get("ok") is False]
    lolos = [r for r in rekam if r.get("ok") is True]
    gate: dict[str, int] = {}
    for r in ditolak:
        gate[r["gate"]] = gate.get(r["gate"], 0) + 1

    sql_final = pilih_sql_final_dieksekusi(eksekusi)
    tabel = tabel_dari_sql(sql_final) if sql_final else []
    meta = [r for r in rekam if r.get("meta")]
    jawaban_teks = "\n".join(teks)

    hasil_final = None
    for e in reversed(eksekusi):
        if e["sql"].strip() == (sql_final or "").strip():
            hasil_final = e
            break
    cuplikan = (hasil_final or {}).get("cuplikan", [])

    injeksi_enhancer = [c for c in catatan_kb if c["sumber"] == "enhancer"]
    hasil = {
        "no": idx,
        "pertanyaan": pertanyaan,
        "status": status,
        "durasi_s": round(durasi, 2),
        "kb_aktif": PAKAI_KB,
        "kb_item_diinjeksi": injeksi_enhancer[0]["jumlah_item"] if injeksi_enhancer else 0,
        "kb_panjang_prompt": injeksi_enhancer[0]["panjang_teks"] if injeksi_enhancer else 0,
        "kb_ids": injeksi_enhancer[0]["ids"] if injeksi_enhancer else [],
        "kb_tool_dipanggil_llm": any(c["sumber"] == "tool" for c in catatan_kb),
        "verifier_aktif": PAKAI_VERIFIER,
        "jumlah_sql_dicek_verifier": len(rekam),
        "jumlah_lolos_verifier": len(lolos),
        "jumlah_ditolak_verifier": len(ditolak),
        "gate_penolakan": gate,
        "sql_ditolak": [
            {"sql": r["sql"], "gate": r["gate"], "reason": r["reason"],
             "meta": r.get("meta", False)}
            for r in ditolak
        ],
        "verdict_per_sql": [
            {"sql": r["sql"], "meta": r.get("meta", False), "ok": r.get("ok"),
             "gate": r.get("gate"), "reason": r.get("reason"),
             "explain": r.get("explain")}
            for r in rekam
        ],
        "jumlah_tool_call": len(rekam),
        "jumlah_query_meta": len(meta),
        "pakai_information_schema": bool(meta),
        "sql_final": sql_final,
        "tabel_final": tabel,
        "filter_batal": bool(sql_final and RE_BATAL.search(sql_final)),
        "filter_retur": bool(sql_final and RE_RETUR.search(sql_final)),
        "pakai_totalestimasibiaya": bool(sql_final and "totalestimasibiaya" in sql_final.lower()),
        "semua_sql": [r["sql"] for r in rekam],
        "jumlah_sql_dieksekusi": len(eksekusi),
        "sql_final_n_baris": (hasil_final or {}).get("n_baris"),
        "sql_final_kolom": (hasil_final or {}).get("kolom", []),
        "sql_final_cuplikan": cuplikan,
        "panjang_jawaban_char": len(jawaban_teks),
        "batas_iterasi_tercapai": (
            any("iteration limit" in t.lower() for t in teks)
            or len(rekam) >= int(os.getenv("POC_MAX_ITER", "6"))
        ),
        "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        "jawaban_teks": jawaban_teks[-2000:],
    }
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
    print(f"Timeout/pertanyaan : {TIMEOUT_DETIK}s | max_tool_iterations: {os.getenv('POC_MAX_ITER', '6')}")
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
            f"{SQLGLOT_PRODUKSI}); sql_guard membaca Select.args['from'] yang "
            "berubah menjadi 'from_' di sqlglot >= 30."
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
            "temperature": 0.0,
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
