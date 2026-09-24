"""POC Vanna 2.0 - M2: Vanna connect ke DB CLONE (isolated).

Membuktikan Vanna 2.0 (lewat `PostgresRunner` resmi) bisa connect dan membaca
schema dari DB clone `poc_vanna_tenant` - TANPA menyentuh DB tenant asli.

Guard keras: script MENOLAK jalan kalau target bukan `poc_vanna_tenant`,
dan MENOLAK kalau targetnya DB tenant asli.

Jalankan (dari root repo):
    backend\\.venv-vanna\\Scripts\\python.exe backend\\poc_vanna\\01_connect.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
ENV_POC = ROOT / ".env.poc"

DB_CLONE_WAJIB = "poc_vanna_tenant"
# DB tenant asli - HARAM disentuh oleh POC.
DB_TERLARANG = {"backup_demo_otobitzcloud", "demo_otobitzcloud"}


def muat_konfigurasi() -> dict:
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
    if not cfg["password"]:
        sys.exit("[FATAL] DB_POC_PASSWORD kosong.")
    return cfg


async def main() -> int:
    cfg = muat_konfigurasi()

    print("=" * 68)
    print("M2 - Vanna connect ke DB CLONE")
    print("=" * 68)
    print(f"target : {cfg['user']}@{cfg['host']}:{cfg['port']}/{cfg['database']}")
    print("status : GUARD lolos - target adalah DB clone, bukan DB asli\n")

    from vanna.capabilities.sql_runner import RunSqlToolArgs
    from vanna.core.tool import ToolContext
    from vanna.core.user.models import User
    from vanna.integrations.local.agent_memory.in_memory import DemoAgentMemory
    from vanna.integrations.postgres import PostgresRunner

    runner = PostgresRunner(**cfg)
    user = User(id="poc-vanna", username="poc-vanna")
    ctx = ToolContext(
        user=user,
        conversation_id="poc-m2",
        request_id="m2-connect",
        agent_memory=DemoAgentMemory(),
    )

    async def q(sql: str):
        return await runner.run_sql(RunSqlToolArgs(sql=sql), ctx)

    # --- 1. identitas koneksi -------------------------------------------------
    df = await q("SELECT current_database() AS db, version() AS versi")
    db_name = df.iloc[0]["db"]
    versi = str(df.iloc[0]["versi"]).split(" on ")[0]
    print(f"[OK] terhubung ke database : {db_name}")
    print(f"[OK] server                 : {versi}")

    if db_name != DB_CLONE_WAJIB:
        print(f"[FATAL] terhubung ke '{db_name}', bukan '{DB_CLONE_WAJIB}'.")
        return 1

    # --- 2. baca schema: hitung objek ----------------------------------------
    df = await q(
        """
        SELECT
          count(*) FILTER (WHERE table_type = 'BASE TABLE') AS base_table,
          count(*) FILTER (WHERE table_type = 'VIEW')       AS view,
          count(*)                                          AS total
        FROM information_schema.tables
        WHERE table_schema = 'public'
        """
    )
    base_table = int(df.iloc[0]["base_table"])
    jumlah_view = int(df.iloc[0]["view"])
    total = int(df.iloc[0]["total"])

    df = await q(
        "SELECT count(*) AS n FROM information_schema.columns WHERE table_schema='public'"
    )
    jumlah_kolom = int(df.iloc[0]["n"])

    print(f"[OK] base table dibaca      : {base_table}")
    print(f"[OK] view dibaca            : {jumlah_view}")
    print(f"[OK] total tabel+view       : {total}")
    print(f"[OK] total kolom            : {jumlah_kolom}")

    # --- 3. tabel kunci harus ada --------------------------------------------
    kunci = ["untt_penjualan", "srvt_wo", "glbm_customer", "glbm_cabang"]
    df = await q(
        "SELECT tablename FROM pg_tables "
        "WHERE schemaname='public' AND tablename IN "
        "('untt_penjualan','srvt_wo','glbm_customer','glbm_cabang') "
        "ORDER BY tablename"
    )
    ada = list(df["tablename"])
    hilang = [t for t in kunci if t not in ada]
    print(f"[OK] tabel kunci ditemukan  : {', '.join(ada)}")
    if hilang:
        print(f"[FATAL] tabel kunci hilang  : {hilang}")
        return 1

    # --- 4. contoh kolom (bukti schema benar-benar terbaca) ------------------
    df = await q(
        """
        SELECT column_name, data_type FROM information_schema.columns
        WHERE table_schema='public' AND table_name='untt_penjualan'
        ORDER BY ordinal_position LIMIT 6
        """
    )
    print("\n[contoh kolom untt_penjualan]")
    for _, r in df.iterrows():
        print(f"   - {r['column_name']}: {r['data_type']}")

    print("\n" + "=" * 68)
    print("HASIL M2: BERHASIL - Vanna terhubung & membaca schema DB clone")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
