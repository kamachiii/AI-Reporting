"""POC Vanna 2.0 - M3-B: Vanna generate SQL TANPA verifier (pemisahan variabel).

Tujuan
------
Menguji hipotesis: "mungkin verifier custom yang membuat Vanna salah".
Karena itu script ini adalah salinan 02_generate.py (M3) dengan tiga perubahan
yang diminta:

    1. VERIFIER TIDAK DIPASANG   -> tidak ada import sql_guard / ToolRejection.
    2. information_schema TIDAK DIBLOKIR.
    3. Vanna bebas menjelajah schema (schema discovery lewat run_sql penuh).

Yang diukur per pertanyaan (4 pertanyaan SAMA seperti M3):
    - SQL yang di-generate Vanna (semua tool call)
    - waktu eksekusi (wall clock per pertanyaan)
    - tabel yang dipilih (diparse dari SQL final pakai sqlglot)
    - apakah ada filter batal / retur (aturan domain wajib)
    - berapa kali Vanna menembak information_schema/pg_catalog (bukti schema bebas)
    - verdict heuristik struktural (BUKAN penilaian statistik)

CATATAN ETIKA/EKSEKUSI
----------------------
- RunSqlTool WAJIB aktif: tanpa itu Vanna tidak bisa menemukan schema sama sekali
  (Vanna 2.0 tidak punya injeksi DDL/RAG). Jadi SQL hasil Vanna memang dieksekusi
  oleh Vanna sendiri di dalam DB clone, persis seperti M3.
- SQL hasil Vanna TIDAK kami eksekusi manual untuk mengambil angka. Analisis di
  laporan murni struktural atas teks SQL.
- Safety (BUKAN verifier): runner menolak statement non-SELECT supaya clone tidak
  bisa dirusak LLM. Ini tidak menyentuh schema discovery maupun penilaian SQL.

Guard keras: menolak jalan kalau target bukan DB clone `poc_vanna_tenant`.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\02b_generate_noverifier.py

Kredensial LLM disuntikkan lewat environment variable (lihat _jalankan_poc.ps1),
TIDAK PERNAH ditulis ke file.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
ENV_POC = ROOT / ".env.poc"

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

# 4 pertanyaan yang SAMA dengan M3 (apples-to-apples)
PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

TIMEOUT_DETIK = int(os.getenv("POC_TIMEOUT", "300"))
JEDA_ANTAR_PERTANYAAN = float(os.getenv("POC_JEDA", "5"))
DIR_HASIL = BACKEND / "poc_vanna" / "_artefak"

RE_META = re.compile(
    r"\b(information_schema|pg_catalog|pg_class|pg_attribute|pg_namespace|"
    r"pg_tables|pg_views|pg_proc|pg_type|pg_indexes|pg_stat\w*)\b",
    re.I,
)
RE_BATAL = re.compile(r"\bbatal\b", re.I)
RE_RETUR = re.compile(r"\bretur\b", re.I)
RE_READ = re.compile(r"^\s*(select|with|table|show|explain|values)\b", re.I)
RE_VIEW = re.compile(r"^(cari_|api_|vw_|view_)", re.I)

# syarat struktural minimal per pertanyaan (ground truth KB: automotive_thesaurus.py)
SYARAT_DOMAIN = {
    1: {"tabel": ["untt_penjualan"], "metrik": ["hjakhir", "hargajual"], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": ["count("], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_wo"], "metrik": ["totalestimasibiaya"], "filter": ["batal"]},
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


def pilih_sql_final(rekam: list[dict]) -> str | None:
    """SQL final = SQL non-meta terakhir (query data), fallback SQL terakhir."""
    data = [r["sql"] for r in rekam if not query_meta(r["sql"])]
    if data:
        return data[-1]
    return rekam[-1]["sql"] if rekam else None


def verdict(idx: int, sql: str | None, tabel: list[str]) -> dict:
    """Verdict struktural (heuristik) terhadap aturan domain KB.

    Catatan kejujuran: ini penilaian STRUKTURAL atas teks SQL, bukan benchmark.
    """
    low = (sql or "").lower()
    tset = " ".join(tabel)
    syarat = SYARAT_DOMAIN.get(idx, {})
    # tabel: WAJIB semua (mis. Q3 butuh untt_penjualan + untm_salesman)
    tabel_ok = all(t in tset for t in syarat.get("tabel", []))
    # metrik: salah satu alternatif cukup (mis. SUM(hjakhir) ATAU SUM(hargajual))
    metrik = syarat.get("metrik", [])
    metrik_ok = (not metrik) or any(m in low for m in metrik)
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


def bangun_agent(cfg_db: dict, rekam: list[dict], eksekusi: list[str]):
    """Bangun Agent Vanna 2.0 + registry perekam. TANPA verifier."""
    from vanna.core.agent.agent import Agent
    from vanna.core.agent.config import AgentConfig
    from vanna.core.registry import ToolRegistry
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.openai import OpenAILlmService
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools import LocalFileSystem
    from vanna.tools.run_sql import RunSqlTool

    class PerekamRegistry(ToolRegistry):
        """Hanya MEREKAM SQL. Tidak ada verifier, tidak ada penolakan."""

        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if isinstance(sql, str) and sql.strip():
                rekam.append({"tool": tool.name, "sql": sql})
            return args

    class RunnerAman(PostgresRunner):
        """Runner POC: SELECT-only (safety clone), tanpa aturan verifier."""

        def __init__(self, **kw):
            super().__init__(**kw)

        async def run_sql(self, args, context):
            sql = getattr(args, "sql", "") or ""
            eksekusi.append(sql)
            if not RE_READ.match(sql):
                raise RuntimeError(
                    "POC safety: hanya pernyataan baca (SELECT) yang diizinkan "
                    "di clone — ini BUKAN verifier, hanya pengaman clone."
                )
            return await super().run_sql(args, context)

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
    registry = PerekamRegistry()
    registry.register_local_tool(
        RunSqlTool(sql_runner=RunnerAman(**cfg_db), file_system=LocalFileSystem(str(DIR_HASIL))),
        [],
    )

    agent = Agent(
        llm_service=llm,
        tool_registry=registry,
        user_resolver=ResolverSederhana(),
        agent_memory=DemoAgentMemory(),
        config=AgentConfig(
            stream_responses=False,
            max_tool_iterations=int(os.getenv("POC_MAX_ITER", "6")),
            temperature=0.0,
        ),
    )
    return agent


def buat_request_context(idx: int):
    from vanna.core.user.request_context import RequestContext

    return RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M3-B", "no": idx})


async def jalankan_satu(cfg_db: dict, pertanyaan: str, idx: int) -> dict:
    """Satu pertanyaan = satu Agent baru (paritas proses-per-pertanyaan M3)."""
    rekam: list[dict] = []
    eksekusi: list[str] = []
    agent = bangun_agent(cfg_db, rekam, eksekusi)

    teks: list[str] = []
    status = "OK"
    mulai = time.perf_counter()
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=buat_request_context(idx),
                message=pertanyaan,
                conversation_id=f"poc-m3b-q{idx}",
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
    durasi = time.perf_counter() - mulai

    sql_final = pilih_sql_final(rekam)
    tabel = tabel_dari_sql(sql_final) if sql_final else []
    meta = [r["sql"] for r in rekam if query_meta(r["sql"])]

    hasil = {
        "no": idx,
        "pertanyaan": pertanyaan,
        "status": status,
        "durasi_s": round(durasi, 2),
        "jumlah_tool_call": len(rekam),
        "jumlah_query_meta": len(meta),
        "pakai_information_schema": bool(meta),
        "sql_final": sql_final,
        "tabel_final": tabel,
        "filter_batal": bool(sql_final and RE_BATAL.search(sql_final)),
        "filter_retur": bool(sql_final and RE_RETUR.search(sql_final)),
        "semua_sql": [r["sql"] for r in rekam],
        "sql_dieksekusi": eksekusi,
        "sql_gagal_dieksekusi": len(eksekusi) - len([s for s in eksekusi if RE_READ.match(s)]),
        "panjang_jawaban_char": sum(len(t) for t in teks),
        # max_tool_iterations tercapai: pesan Vanna keluar di stderr, jadi
        # dideteksi juga dari jumlah tool call == budget.
        "batas_iterasi_tercapai": (
            any("iteration limit" in t.lower() for t in teks)
            or len(rekam) >= int(os.getenv("POC_MAX_ITER", "6"))
        ),
        "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        "jawaban_teks": "\n".join(teks)[-2000:],
    }
    hasil.update(verdict(idx, sql_final, tabel))
    return hasil


async def main() -> int:
    cfg_db = muat_konfigurasi_db()

    print("=" * 78)
    print("M3-B - Vanna generate SQL TANPA VERIFIER (pemisahan variabel)")
    print("=" * 78)
    print(f"DB target          : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print(f"LLM                : {os.getenv('POC_LLM_MODEL', 'glm-5.3-flash-promo')}")
    print("VERIFIER           : TIDAK DIPASANG (no sql_guard, no ToolRejection)")
    print("information_schema : TIDAK DIBLOKIR (schema exploration bebas)")
    print(f"Timeout/pertanyaan : {TIMEOUT_DETIK}s | max_tool_iterations: {os.getenv('POC_MAX_ITER', '6')}")
    print()

    pertanyaan = [os.getenv("POC_PERTANYAAN")] if os.getenv("POC_PERTANYAAN") else PERTANYAAN_UJI
    hasil: list[dict] = []

    for i, q in enumerate(pertanyaan, 1):
        print("-" * 78)
        print(f"[{i}/{len(pertanyaan)}] {q}")
        print("-" * 78)
        r = await jalankan_satu(cfg_db, q, i)
        hasil.append(r)

        print(f"status             : {r['status']}")
        print(f"durasi             : {r['durasi_s']} s")
        print(f"jumlah tool call   : {r['jumlah_tool_call']} (query meta: {r['jumlah_query_meta']})")
        print(f"tabel dipilih      : {', '.join(r['tabel_final']) or '(tidak terdeteksi)'}")
        print(f"filter batal/retur : batal={r['filter_batal']} retur={r['filter_retur']}")
        print(f"verdict struktural : {r['verdict']}")
        print("SQL final:")
        for line in (r["sql_final"] or "(TIDAK ADA SQL)").strip().splitlines():
            print(f"    {line}")
        print()

        if i < len(pertanyaan) and JEDA_ANTAR_PERTANYAAN:
            await asyncio.sleep(JEDA_ANTAR_PERTANYAAN)

    sesuai = sum(1 for r in hasil if r["verdict"] == "SESUAI DOMAIN")
    ada_sql = sum(1 for r in hasil if r["sql_final"])
    total_durasi = round(sum(r["durasi_s"] for r in hasil), 2)
    total_meta = sum(r["jumlah_query_meta"] for r in hasil)

    ringkasan = {
        "jumlah_pertanyaan": len(hasil),
        "menghasilkan_sql": ada_sql,
        "sesuai_domain": sesuai,
        "tanpa_filter_batal": sum(1 for r in hasil if not r["filter_batal"]),
        "total_durasi_s": total_durasi,
        "rata_durasi_s": round(total_durasi / len(hasil), 2) if hasil else 0,
        "total_query_meta": total_meta,
        "total_tool_call": sum(r["jumlah_tool_call"] for r in hasil),
    }

    keluaran = {
        "skenario": "B - Vanna TANPA verifier (schema bebas)",
        "waktu_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "feat/vanna-poc",
        "db": cfg_db["database"],
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
            "temperature": 0.0,
            "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        },
        "verifier": "TIDAK DIPASANG",
        "information_schema": "TIDAK DIBLOKIR",
        "ringkasan": ringkasan,
        "pertanyaan": hasil,
    }
    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    berkas = DIR_HASIL / os.getenv("POC_OUT", "hasil_B_noverifier.json")
    berkas.write_text(json.dumps(keluaran, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 78)
    print("RINGKASAN SKENARIO B (Vanna TANPA verifier)")
    print("=" * 78)
    print(f"menghasilkan SQL   : {ada_sql}/{len(hasil)}")
    print(f"sesuai domain (KB) : {sesuai}/{len(hasil)}")
    print(f"total query meta   : {total_meta} (bukti schema exploration bebas)")
    print(f"durasi total/rata  : {total_durasi} s / {ringkasan['rata_durasi_s']} s")
    print(f"JSON hasil         : {berkas}")
    print("=" * 78)
    return 0 if ada_sql else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
