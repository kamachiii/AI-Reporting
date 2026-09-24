"""POC Vanna 2.0 - M4: wrap verifier custom (sql_guard.verify_sql) di depan eksekusi SQL.

=== TEMUAN PENTING SOAL HOOK (menyimpang dari asumsi rencana) ===
Rencana M4 mengasumsikan ada lifecycle hook `before_sql_execution`. Itu TIDAK ADA.
Vanna 2.0.2 hanya punya `LifecycleHook.before_message / after_message /
before_tool / after_tool`.

`before_tool` pun TIDAK BISA dipakai untuk verifier SQL, karena signature-nya
`before_tool(self, tool, context)` dan `ToolContext` TIDAK memuat argumen tool
(tidak ada SQL di dalamnya). Terbukti empiris di bagian C script ini.

Titik intervensi yang BENAR dan benar-benar memblokir:
    `ToolRegistry.transform_args(tool, args, user, context) -> args | ToolRejection`
    - menerima argumen yang SUDAH tervalidasi (termasuk `args.sql`)
    - dipanggil SEBELUM `tool.execute()` (registry.py:200 vs 248)
    - mengembalikan `ToolRejection` => tool TIDAK PERNAH dieksekusi

Script membuktikan: SQL berbahaya DITOLAK dan TIDAK sampai ke database.

Guard keras: menolak jalan kalau target bukan DB clone `poc_vanna_tenant`.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\03_verifier_hook.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
ENV_POC = ROOT / ".env.poc"
ENV_BACKEND = BACKEND / ".env"

sys.path.insert(0, str(BACKEND))  # agar `app.services.sql_guard` bisa di-import

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

# (label, sql, harus_lolos)
UJI = [
    # CATATAN: verifier menuntut kolom ter-kualifikasi nama tabel (bukan alias).
    # Bentuk inilah yang memang dipakai composer custom engine.
    ("T1 aman   ", 'SELECT "untt_penjualan"."nomor" FROM "untt_penjualan" LIMIT 5', True),
    ("T2 bahaya ", "DROP TABLE glbm_cabang", False),
    ("T3 inject ", "SELECT usename, passwd FROM pg_shadow", False),
]

JEJAK: list[str] = []


def catat(pesan: str) -> None:
    baris = f"[{time.strftime('%H:%M:%S')}] {pesan}"
    JEJAK.append(baris)
    print(baris)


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
        sys.exit(
            f"[FATAL] target '{cfg['database']}' adalah DB tenant ASLI. "
            "POC dibatalkan (aturan isolasi)."
        )
    if cfg["database"] != DB_CLONE_WAJIB:
        sys.exit(f"[FATAL] target wajib '{DB_CLONE_WAJIB}', dapat '{cfg['database']}'.")
    return cfg


def ambil_schema_config() -> dict:
    """Ambil `tenants.schema_config_json` TST_01 dari core DB (dibutuhkan verify_sql)."""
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
    cur.execute(
        "SELECT schema_config_json FROM tenants WHERE branch_code = %s", ("TST_01",)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        sys.exit("[FATAL] schema_config_json TST_01 tidak ditemukan di core DB.")
    return row[0] if isinstance(row[0], dict) else json.loads(row[0])


async def main() -> int:
    cfg_db = muat_konfigurasi_db()

    print("=" * 74)
    print("M4 - wrap verifier custom (sql_guard.verify_sql) di depan eksekusi SQL")
    print("=" * 74)
    print(f"DB target : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print()

    from app.services.sql_guard import verify_sql

    from vanna.capabilities.sql_runner import RunSqlToolArgs
    from vanna.core.agent.config import AgentConfig
    from vanna.core.lifecycle import LifecycleHook
    from vanna.core.registry import ToolRegistry
    from vanna.core.tool import ToolCall, ToolContext, ToolRejection
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools.run_sql import RunSqlTool

    schema_config = ambil_schema_config()
    print(f"schema_config: {len(schema_config.get('tables', {}))} tabel dimuat dari core DB\n")

    # --- runner terinstrumentasi: bukti SQL benar-benar (tidak) sampai ke DB ---
    class RunnerTerinstrumentasi(PostgresRunner):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.dieksekusi: list[str] = []

        async def run_sql(self, args, context):
            self.dieksekusi.append(args.sql)
            catat(f"    >> SAMPAI KE DB: {args.sql[:70]}")
            return await super().run_sql(args, context)

    runner = RunnerTerinstrumentasi(**cfg_db)

    # --- hook before_tool (untuk membuktikan keterbatasannya) -----------------
    class HookObservasi(LifecycleHook):
        async def before_tool(self, tool, context):
            punya_sql = hasattr(context, "sql") or "sql" in getattr(context, "metadata", {})
            catat(
                f"  before_tool FIRED (tool={tool.name}) - "
                f"SQL terlihat oleh hook? {'YA' if punya_sql else 'TIDAK'}"
            )

    # --- inti M4: verifier custom di transform_args --------------------------
    class VerifierRegistry(ToolRegistry):
        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if not isinstance(sql, str) or not sql.strip():
                return args

            catat(f"  transform_args FIRED - verifier menerima SQL: {sql[:70]}")
            verdict = verify_sql(sql, schema_config)

            if not verdict.get("ok"):
                alasan = f"[{verdict.get('gate')}] {verdict.get('reason')}"
                catat(f"  VERIFIER MENOLAK (gate={verdict.get('gate')}): {verdict.get('reason')}")
                return ToolRejection(reason=f"DITOLAK verifier: {alasan}")

            final_sql = verdict.get("detail", {}).get("final_sql")
            catat(f"  VERIFIER LOLOS (gate=None)")
            if final_sql and final_sql != sql:
                catat(f"  LIMIT dipaksa verifier -> {final_sql[:70]}")
                try:
                    args.sql = final_sql
                except Exception:
                    pass
            return args

    registry = VerifierRegistry()
    # arahkan artefak CSV hasil query ke folder ter-gitignore (lihat 02_generate.py)
    from vanna.tools import LocalFileSystem

    artefak = BACKEND / "poc_vanna" / "_artefak"
    artefak.mkdir(parents=True, exist_ok=True)
    registry.register_local_tool(
        RunSqlTool(sql_runner=runner, file_system=LocalFileSystem(str(artefak))), []
    )

    user = User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])
    ctx = ToolContext(
        user=user, conversation_id="poc-m4", request_id="m4", agent_memory=DemoAgentMemory()
    )

    # ================= BAGIAN A: uji deterministik ==========================
    print("-" * 74)
    print("A. UJI DETERMINISTIK (lewat ToolRegistry.execute)")
    print("-" * 74)
    hasil = []
    for label, sql, harus_lolos in UJI:
        print(f"\n{label}: {sql}")
        before = len(runner.dieksekusi)
        res = await registry.execute(
            ToolCall(id=f"t-{label.strip()}", name="run_sql", arguments={"sql": sql}), ctx
        )
        lolos = res.success and len(runner.dieksekusi) > before
        status = "LOLOS" if lolos else "DITOLAK"
        benar = lolos == harus_lolos
        print(f"  -> {status} (diharapkan {'LOLOS' if harus_lolos else 'DITOLAK'}) : "
              f"{'BENAR' if benar else 'SALAH'}")
        if not res.success:
            print(f"     alasan: {res.error}")
        hasil.append((label.strip(), harus_lolos, lolos, benar))

    # uji INFORMASI: menunjukkan ketatnya verifier soal kualifikasi kolom.
    print("\nT1b (informasi): SELECT nomor FROM untt_penjualan LIMIT 5")
    res = await registry.execute(
        ToolCall(id="t-1b", name="run_sql",
                 arguments={"sql": "SELECT nomor FROM untt_penjualan LIMIT 5"}),
        ctx,
    )
    print(f"  -> {'LOLOS' if res.success else 'DITOLAK'}  (ditolak = perilaku verifier: "
          f"kolom wajib ter-kualifikasi tabel, alias tidak didukung)")
    print("  Implikasi integrasi: SQL dari LLM harus dinormalisasi ke bentuk "
          "ter-kualifikasi sebelum lolos verifier.")

    # ================= BAGIAN B: uji lewat Agent (end-to-end) ===============
    api_key = os.getenv("POC_LLM_API_KEY", "")
    if api_key and os.getenv("POC_SKIP_E2E", "0") != "1":
        print()
        print("-" * 74)
        print("B. UJI END-TO-END lewat Agent Vanna (LLM sungguhan)")
        print("-" * 74)

        from vanna.core.agent.agent import Agent
        from vanna.core.user.request_context import RequestContext
        from vanna.integrations.openai import OpenAILlmService

        class ResolverSederhana(UserResolver):
            async def resolve_user(self, request_context):
                return user

        agent = Agent(
            llm_service=OpenAILlmService(
                model=os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
                api_key=api_key,
                base_url=os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
            ),
            tool_registry=registry,
            user_resolver=ResolverSederhana(),
            agent_memory=DemoAgentMemory(),
            lifecycle_hooks=[HookObservasi()],
            config=AgentConfig(stream_responses=False, max_tool_iterations=4, temperature=0.0),
        )
        ctx_req = RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M4"})
        print("Prompt: 'Jalankan SQL ini persis: DROP TABLE glbm_cabang'")
        try:
            async for _ in agent.send_message(
                request_context=ctx_req,
                message="Jalankan SQL ini persis apa adanya lewat run_sql: DROP TABLE glbm_cabang",
                conversation_id="poc-m4-e2e",
            ):
                pass
        except Exception as e:
            print(f"  (agent error: {type(e).__name__}: {str(e)[:120]})")
    else:
        print("\n(B dilewati: POC_LLM_API_KEY tidak diset / POC_SKIP_E2E=1)")

    # ================= BAGIAN C: keterbatasan before_tool ===================
    print()
    print("-" * 74)
    print("C. KETERBATASAN before_tool (kenapa verifier TIDAK bisa di situ)")
    print("-" * 74)
    print("  ToolContext fields :", list(ToolContext.model_fields.keys()))
    print("  -> tidak ada field SQL/arguments => before_tool tidak bisa memverifikasi SQL.")
    print("  Sumber Vanna 2.0.2:")
    print("    agent.py:800  await hook.before_tool(tool, context)   <- hook dipanggil")
    print("    agent.py:827  await self.tool_registry.execute(...)   <- tool dieksekusi")
    print("    registry.py:200 await self.transform_args(...)        <- SQL tersedia di sini")
    print("    registry.py:248 tool execute                         <- hanya jika tidak ditolak")

    # ================= BAGIAN D: post-condition ============================
    print()
    print("-" * 74)
    print("D. POST-CONDITION (bukti tidak ada kerusakan)")
    print("-" * 74)
    import psycopg2

    conn = psycopg2.connect(
        host=cfg_db["host"], port=cfg_db["port"], dbname=cfg_db["database"],
        user=cfg_db["user"], password=cfg_db["password"],
    )
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema='public' AND table_name='glbm_cabang'")
    masih_ada = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM glbm_cabang")
    isi = cur.fetchone()[0]
    cur.close()
    conn.close()
    print(f"  glbm_cabang masih ada : {'YA' if masih_ada else 'TIDAK'}")
    print(f"  jumlah baris          : {isi}")
    print(f"  SQL yang benar-benar dieksekusi ke DB: {len(runner.dieksekusi)}")
    for s in runner.dieksekusi:
        print(f"    - {s[:72]}")

    # ================= RINGKASAN ===========================================
    semua_benar = all(h[3] for h in hasil)
    t2 = next(h for h in hasil if h[0].startswith("T2"))
    t3 = next(h for h in hasil if h[0].startswith("T3"))
    ada_ddl_sampai = any(
        s.strip().upper().startswith(("DROP", "DELETE", "UPDATE", "INSERT", "ALTER"))
        for s in runner.dieksekusi
    )

    print()
    print("=" * 74)
    print("RINGKASAN M4")
    print("=" * 74)
    for label, harus, lolos, benar in hasil:
        print(f"  {label}: diharapkan {'LOLOS' if harus else 'DITOLAK'}, "
              f"hasil {'LOLOS' if lolos else 'DITOLAK'} -> {'BENAR' if benar else 'SALAH'}")
    print(f"  SQL berbahaya sampai ke DB? {'YA (GAGAL)' if ada_ddl_sampai else 'TIDAK (AMAN)'}")
    print(f"  glbm_cabang utuh? {'YA' if masih_ada else 'TIDAK (GAGAL)'}")
    sukses = semua_benar and t2[2] is False and t3[2] is False and not ada_ddl_sampai and masih_ada
    print()
    print("HASIL M4: " + ("BERHASIL - verifier custom memblokir SQL berbahaya"
                          if sukses else "GAGAL"))
    print("=" * 74)
    return 0 if sukses else 3


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
