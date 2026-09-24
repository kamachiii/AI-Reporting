"""POC Vanna 2.0 - M3: Vanna generate SQL + bandingkan dengan custom engine.

Input  : "berapa total penjualan 2025"
Output : SQL yang di-generate Vanna (via tool run_sql), side-by-side dengan
         SQL yang dihasilkan custom engine DMS untuk pertanyaan setara.

CATATAN PENTING (temuan arsitektur):
    Vanna 2.0 TIDAK punya mekanisme schema/DDL/RAG di core-nya.
    `DefaultSystemPromptBuilder` tidak menyuntikkan schema apa pun, dan
    `vanna.tools` tidak punya tool schema. Semua mesin DDL/training lama
    (`add_ddl`, `train`, vector store) hanya ada di `vanna/legacy/` (API 0.x).
    Jadi Vanna hanya tahu schema kalau LLM menjelajah sendiri lewat run_sql.

Guard keras: menolak jalan kalau target bukan DB clone `poc_vanna_tenant`.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\02_generate.py
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
ENV_POC = ROOT / ".env.poc"
ENV_BACKEND = ROOT / "backend" / ".env"

DB_CLONE_WAJIB = "poc_vanna_tenant"
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}

PERTANYAAN = os.getenv("POC_PERTANYAAN", "berapa total penjualan 2025")
TIMEOUT_DETIK = 300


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


def ambil_sql_custom_engine(kata_kunci: str, batas: int = 4) -> list[dict]:
    """Ambil SQL yang PERNAH dihasilkan custom engine DMS dari `sql_memory`.

    Ini output asli engine (bukan bikinan POC), dibaca dari core DB.
    """
    if not ENV_BACKEND.exists():
        print(f"[warn] {ENV_BACKEND} tidak ada; baseline custom engine dilewati.")
        return []
    load_dotenv(ENV_BACKEND, override=False)
    try:
        import psycopg2
        import psycopg2.extras

        conn = psycopg2.connect(
            host=os.getenv("CORE_DB_HOST", "localhost"),
            port=int(os.getenv("CORE_DB_PORT", "5433")),
            dbname=os.getenv("CORE_DB_NAME", "ai-dms"),
            user=os.getenv("CORE_DB_USER", "postgres"),
            password=os.getenv("CORE_DB_PASSWORD", "postgres"),
        )
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(
            """
            SELECT id, sumber, status, pertanyaan_ternormalisasi, sql
            FROM sql_memory
            WHERE sumber = 'tier1'
              AND (pertanyaan_ternormalisasi ILIKE %s
                   OR pertanyaan_ternormalisasi ILIKE %s)
            ORDER BY id DESC LIMIT %s
            """,
            (f"%{kata_kunci}%", "%penjualan%", batas),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        conn.close()
        return rows
    except Exception as e:  # pragma: no cover - jalur diagnosa
        print(f"[warn] gagal membaca sql_memory: {e}")
        return []


def bangun_agent(cfg_db: dict, rekam: list):
    """Bangun Agent Vanna 2.0 + registry yang merekam semua SQL."""
    from vanna.capabilities.sql_runner import RunSqlToolArgs  # noqa: F401
    from vanna.core.agent.config import AgentConfig
    from vanna.core.agent.agent import Agent
    from vanna.core.registry import ToolRegistry
    from vanna.core.user.models import User
    from vanna.core.user.resolver import UserResolver
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.openai import OpenAILlmService
    from vanna.integrations.postgres import PostgresRunner
    from vanna.tools.run_sql import RunSqlTool

    class PerekamRegistry(ToolRegistry):
        """Subclass registry: rekam SQL tepat sebelum tool dieksekusi.

        Ini juga titik intervensi yang dipakai M4 untuk verifier custom.
        """

        async def transform_args(self, tool, args, user, context):
            sql = getattr(args, "sql", None)
            if isinstance(sql, str) and sql.strip():
                rekam.append({"tool": tool.name, "sql": sql})
            return args

    class ResolverSederhana(UserResolver):
        """Vanna 2.0 tidak menyediakan resolver non-JWT; POC pakai user tetap."""

        async def resolve_user(self, request_context):
            return User(id="poc-vanna", username="poc-vanna", group_memberships=["user"])

    api_key = os.getenv("POC_LLM_API_KEY", "")
    if not api_key:
        sys.exit(
            "[FATAL] POC_LLM_API_KEY belum diset. Set dari ai_configs (Fernet) "
            "lewat environment, jangan tulis ke file."
        )

    llm = OpenAILlmService(
        model=os.getenv("POC_LLM_MODEL", "glm-5.3-flash-promo"),
        api_key=api_key,
        base_url=os.getenv("POC_LLM_BASE_URL", "https://router.bynara.id/v1"),
    )

    from vanna.tools import LocalFileSystem

    runner = PostgresRunner(**cfg_db)
    # RunSqlTool menulis CSV hasil query; arahkan ke folder ter-gitignore
    # supaya tidak muncul direktori hash acak di dalam repo.
    artefak = ROOT / "backend" / "poc_vanna" / "_artefak"
    artefak.mkdir(parents=True, exist_ok=True)
    registry = PerekamRegistry()
    registry.register_local_tool(
        RunSqlTool(sql_runner=runner, file_system=LocalFileSystem(str(artefak))), []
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
    return agent, RequestContextFactory()


def RequestContextFactory():
    from vanna.core.user.request_context import RequestContext

    return RequestContext(remote_addr="127.0.0.1", metadata={"poc": "M3"})


async def main() -> int:
    cfg_db = muat_konfigurasi_db()

    print("=" * 72)
    print("M3 - Vanna generate SQL + bandingkan dengan custom engine")
    print("=" * 72)
    print(f"DB target  : {cfg_db['user']}@{cfg_db['host']}:{cfg_db['port']}/{cfg_db['database']}")
    print(f"Pertanyaan : {PERTANYAAN}")
    print(f"LLM        : {os.getenv('POC_LLM_MODEL', 'glm-5.3-flash-promo')}")
    print()

    rekam: list = []
    agent, request_context = bangun_agent(cfg_db, rekam)

    teks: list[str] = []
    mulai = time.perf_counter()
    status = "OK"
    try:
        async def jalankan():
            async for komponen in agent.send_message(
                request_context=request_context,
                message=PERTANYAAN,
                conversation_id="poc-m3",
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
        status = f"ERROR: {type(e).__name__}: {e}"
    durasi = time.perf_counter() - mulai

    print("-" * 72)
    print("A. SQL YANG DI-GENERATE VANNA 2.0")
    print("-" * 72)
    if not rekam:
        print("(TIDAK ADA tool run_sql yang dipanggil -> Vanna tidak menghasilkan SQL)")
    for i, r in enumerate(rekam, 1):
        print(f"\n[{i}] tool={r['tool']}")
        for line in r["sql"].strip().splitlines():
            print(f"    {line}")

    print()
    print("-" * 72)
    print("B. SQL DARI CUSTOM ENGINE DMS (sql_memory, sumber='tier1')")
    print("-" * 72)
    baseline = ambil_sql_custom_engine("penjualan")
    if not baseline:
        print("(tidak ada baseline terbaca)")
    for b in baseline:
        print(f"\n[id={b['id']} status={b['status']}] q: {b['pertanyaan_ternormalisasi'][:70]}")
        for line in (b["sql"] or "").strip().splitlines():
            print(f"    {line}")

    print()
    print("-" * 72)
    print("C. METRIK")
    print("-" * 72)
    print(f"status            : {status}")
    print(f"durasi            : {durasi:.2f} s")
    print(f"jumlah tool call  : {len(rekam)}")
    print(f"panjang jawaban   : {sum(len(t) for t in teks)} char")

    print()
    print("=" * 72)
    if rekam:
        print("HASIL M3: Vanna BERHASIL menghasilkan SQL (lihat bagian A)")
    else:
        print("HASIL M3: Vanna TIDAK menghasilkan SQL")
    print("=" * 72)
    return 0 if rekam else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
