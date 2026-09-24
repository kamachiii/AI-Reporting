"""POC Vanna 2.0 - M3-A (KONTROL): Vanna generate SQL DENGAN verifier custom.

Tujuan
------
Kontrol pembanding untuk 02b_generate_noverifier.py. Harness-nya IDENTIK
(model, temperature, max_tool_iterations, 4 pertanyaan sama, runner, registry),
SATU-SATUNYA perbedaan: verifier custom (`app.services.sql_guard.verify_sql`)
dipasang di `ToolRegistry.transform_args` — persis seperti M4
(`03_verifier_hook.py`), termasuk efek sampingnya: referensi
`information_schema` DITOLAK karena tidak ada di whitelist skema.

Jadi perbandingan A vs B = eksperimen terkontrol:
    A = Vanna + verifier (schema discovery terblokir)
    B = Vanna tanpa verifier (schema discovery bebas)

Script ini dibuat HANYA sebagai kontrol pengukuran; ia bukan bagian dari
permintaan "test Vanna tanpa verifier", melainkan sisi A dari perbandingan.
SQL TIDAK dieksekusi manual oleh kami (hanya oleh Vanna sendiri di clone).

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\02a_generate_verifier.py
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
ENV_BACKEND = BACKEND / ".env"

sys.path.insert(0, str(BACKEND))  # agar `app.services.sql_guard` bisa di-import

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

PERTANYAAN_UJI = [
    "berapa total penjualan 2025",
    "berapa jumlah unit terjual tahun 2025",
    "siapa 5 salesman dengan penjualan tertinggi 2025",
    "total omzet servis bengkel tahun 2025",
]

TIMEOUT_DETIK = int(os.getenv("POC_TIMEOUT", "300"))
JEDA_ANTAR_PERTANYAAN = float(os.getenv("POC_JEDA", "5"))
DIR_HASIL = BACKEND / "poc_vanna" / "_artefak"

RE_BATAL = re.compile(r"\bbatal\b", re.I)
RE_RETUR = re.compile(r"\bretur\b", re.I)
RE_READ = re.compile(r"^\s*(select|with|table|show|explain|values)\b", re.I)
RE_VIEW = re.compile(r"^(cari_|api_|vw_|view_)", re.I)

SYARAT_DOMAIN = {
    1: {"tabel": ["untt_penjualan"], "metrik": ["hjakhir", "hargajual"], "filter": ["batal"]},
    2: {"tabel": ["untt_penjualan"], "metrik": ["count("], "filter": ["batal"]},
    3: {"tabel": ["untt_penjualan", "untm_salesman"], "metrik": [], "filter": ["batal"]},
    4: {"tabel": ["srvt_wo"], "metrik": ["totalestimasibiaya"], "filter": ["batal"]},
}


def muat_konfigurasi_db() -> dict:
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
        sys.exit(f"[FATAL] target '{cfg['database']}' adalah DB tenant ASLI. Dibatalkan.")
    if cfg["database"] != DB_CLONE_WAJIB:
        sys.exit(f"[FATAL] target wajib '{DB_CLONE_WAJIB}', tetapi '{cfg['database']}'.")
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


def tabel_dari_sql(sql: str) -> list[str]:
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


def verdict(idx: int, sql: str | None, tabel: list[str]) -> dict:
    low = (sql or "").lower()
    tset = " ".join(tabel)
    syarat = SYARAT_DOMAIN.get(idx, {})
    tabel_ok = all(t in tset for t in syarat.get("tabel", []))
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


def bangun_agent(cfg_db: dict, rekam: list[dict], eksekusi: list[str], schema_config: dict):
    """Agent Vanna + VERIFIER custom di transform_args (persis pola M4)."""
    from app.services.sql_guard import verify_sql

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
        """Merekam + memverifikasi; SQL yang ditolak TIDAK pernah dieksekusi."""

        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if not isinstance(sql, str) or not sql.strip():
                return args

            v = verify_sql(sql, schema_config)
            catatan = {
                "sql": sql,
                "ok": bool(v.get("ok")),
                "gate": v.get("gate"),
                "reason": v.get("reason"),
            }
            if v.get("ok"):
                final_sql = v.get("detail", {}).get("final_sql")
                if final_sql and final_sql != sql:
                    catatan["limit_dipaksa"] = final_sql
                    try:
                        args.sql = final_sql
                    except Exception:
                        pass
            rekam.append(catatan)
            if not v.get("ok"):
                return ToolRejection(
                    reason=f"[{v.get('gate')}] {v.get('reason')}"
                )
            return args

    class RunnerAman(PostgresRunner):
        def __init__(self, **kw):
            super().__init__(**kw)

        async def run_sql(self, args, context):
            sql = getattr(args, "sql", "") or ""
            eksekusi.append(sql)
            if not RE_READ.match(sql):
                raise RuntimeError("POC safety: hanya pernyataan baca yang diizinkan di clone.")
            return await super().run_sql(args, context)

    class ResolverSederhana(UserResolver):
        async def resolve_user(self, request_context):
            return User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])

    api_key = os.getenv("POC_LLM_API_KEY", "")
    if not api_key:
        sys.exit("[FATAL] POC_LLM_API_KEY belum diset (pakai _jalankan_poc.ps1).")

    llm = OpenAILlmService(
        model=os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
        api_key=api_key,
        base_url=os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
    )

    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    registry = VerifierRegistry()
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

    return RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M3-A", "no": idx})


async def jalankan_satu(cfg_db: dict, pertanyaan: str, idx: int, schema_config: dict) -> dict:
    rekam: list[dict] = []
    eksekusi: list[str] = []
    agent = bangun_agent(cfg_db, rekam, eksekusi, schema_config)

    teks: list[str] = []
    status = "OK"
    mulai = time.perf_counter()
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=buat_request_context(idx),
                message=pertanyaan,
                conversation_id=f"poc-m3a-q{idx}",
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

    ditolak = [r for r in rekam if not r["ok"]]
    lolos = [r for r in rekam if r["ok"]]
    gate = {}
    for r in ditolak:
        gate[r["gate"]] = gate.get(r["gate"], 0) + 1

    # SQL yang benar-benar sampai ke DB = SQL lolos verifier terakhir
    sql_final = lolos[-1]["sql"] if lolos else None
    tabel = tabel_dari_sql(sql_final) if sql_final else []

    hasil = {
        "no": idx,
        "pertanyaan": pertanyaan,
        "status": status,
        "durasi_s": round(durasi, 2),
        "jumlah_tool_call": len(rekam),
        "jumlah_ditolak_verifier": len(ditolak),
        "gate_penolakan": gate,
        "jumlah_lolos_verifier": len(lolos),
        "sql_ditolak": [{"sql": r["sql"], "gate": r["gate"], "reason": r["reason"]} for r in ditolak],
        "sql_final": sql_final,
        "tabel_final": tabel,
        "filter_batal": bool(sql_final and RE_BATAL.search(sql_final)),
        "filter_retur": bool(sql_final and RE_RETUR.search(sql_final)),
        "semua_sql": [r["sql"] for r in rekam],
        "sql_dieksekusi": eksekusi,
        "panjang_jawaban_char": sum(len(t) for t in teks),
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
    print("M3-A (KONTROL) - Vanna generate SQL DENGAN verifier custom")
    print("=" * 78)
    print(f"DB target          : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print(f"LLM                : {os.getenv('POC_LLM_MODEL', 'glm-5.3-flash-promo')}")
    print("VERIFIER           : DIPASANG (sql_guard.verify_sql di transform_args)")
    print("information_schema : DITOLAK verifier (tidak ada di whitelist skema)")
    print(f"Timeout/pertanyaan : {TIMEOUT_DETIK}s | max_tool_iterations: {os.getenv('POC_MAX_ITER', '6')}")
    print()

    schema_config = ambil_schema_config()
    print(f"schema_config      : {len(schema_config.get('tables', {}))} tabel dimuat dari core DB\n")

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
        print(f"tool call          : {r['jumlah_tool_call']} "
              f"(lolos verifier: {r['jumlah_lolos_verifier']}, ditolak: {r['jumlah_ditolak_verifier']})")
        if r["gate_penolakan"]:
            print(f"gate penolakan     : {r['gate_penolakan']}")
        print(f"tabel dipilih      : {', '.join(r['tabel_final']) or '(tidak ada SQL yang lolos verifier)'}")
        print(f"filter batal/retur : batal={r['filter_batal']} retur={r['filter_retur']}")
        print(f"verdict struktural : {r['verdict']}")
        print("SQL yang lolos verifier (sampai ke DB):")
        for line in (r["sql_final"] or "(TIDAK ADA)").strip().splitlines():
            print(f"    {line}")
        if r["sql_ditolak"]:
            print("SQL yang DITOLAK verifier (contoh maks 3):")
            for d in r["sql_ditolak"][:3]:
                satu = " ".join(d["sql"].split())[:110]
                print(f"    - [{d['gate']}] {satu}")
        print()

        if i < len(pertanyaan) and JEDA_ANTAR_PERTANYAAN:
            await asyncio.sleep(JEDA_ANTAR_PERTANYAAN)

    sesuai = sum(1 for r in hasil if r["verdict"] == "SESUAI DOMAIN")
    ada_sql = sum(1 for r in hasil if r["sql_final"])
    total_durasi = round(sum(r["durasi_s"] for r in hasil), 2)

    ringkasan = {
        "jumlah_pertanyaan": len(hasil),
        "menghasilkan_sql_lolos_verifier": ada_sql,
        "sesuai_domain": sesuai,
        "tanpa_filter_batal": sum(1 for r in hasil if not r["filter_batal"]),
        "total_ditolak_verifier": sum(r["jumlah_ditolak_verifier"] for r in hasil),
        "total_lolos_verifier": sum(r["jumlah_lolos_verifier"] for r in hasil),
        "total_durasi_s": total_durasi,
        "rata_durasi_s": round(total_durasi / len(hasil), 2) if hasil else 0,
        "total_tool_call": sum(r["jumlah_tool_call"] for r in hasil),
    }

    keluaran = {
        "skenario": "A - Vanna + verifier custom (schema discovery terblokir)",
        "waktu_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "feat/vanna-poc",
        "db": cfg_db["database"],
        "llm": {
            "model": os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
            "base_url": os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
            "temperature": 0.0,
            "max_tool_iterations": int(os.getenv("POC_MAX_ITER", "6")),
        },
        "verifier": "DIPASANG (app.services.sql_guard.verify_sql)",
        "information_schema": "DITOLAK verifier",
        "schema_config_tabel": len(schema_config.get("tables", {})),
        "ringkasan": ringkasan,
        "pertanyaan": hasil,
    }
    DIR_HASIL.mkdir(parents=True, exist_ok=True)
    berkas = DIR_HASIL / os.getenv("POC_OUT", "hasil_A_verifier.json")
    berkas.write_text(json.dumps(keluaran, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 78)
    print("RINGKASAN SKENARIO A (Vanna + verifier)")
    print("=" * 78)
    print(f"SQL lolos verifier : {ada_sql}/{len(hasil)}")
    print(f"sesuai domain (KB) : {sesuai}/{len(hasil)}")
    print(f"total ditolak      : {ringkasan['total_ditolak_verifier']} | lolos: {ringkasan['total_lolos_verifier']}")
    print(f"durasi total/rata  : {total_durasi} s / {ringkasan['rata_durasi_s']} s")
    print(f"JSON hasil         : {berkas}")
    print("=" * 78)
    return 0 if ada_sql else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
