"""Emit konfigurasi koneksi TST_01 lokal ke stdout JSON untuk launcher.

Dipanggil hanya oleh `_jalankan_demo.ps1`; password ditangkap launcher ke
environment proses dan tidak ditulis ke file maupun terminal.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

load_dotenv(BACKEND / ".env", override=True)


async def ambil() -> dict:
    import asyncpg
    from app.core.security import decrypt_credential

    conn = await asyncpg.connect(
        host=os.getenv("CORE_DB_HOST", "localhost"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        database=os.getenv("CORE_DB_NAME", "ai-dms"),
        user=os.getenv("CORE_DB_USER", "postgres"),
        password=os.getenv("CORE_DB_PASSWORD", "postgres"),
        timeout=5,
        server_settings={"default_transaction_read_only": "on", "statement_timeout": "5000"},
    )
    try:
        row = await conn.fetchrow(
            "SELECT d.db_host, d.db_port, d.db_name, d.db_username, d.db_password "
            "FROM tenants t JOIN db_connections d ON d.id=t.db_connection_id "
            "WHERE t.branch_code='TST_01' AND t.is_active AND d.is_active"
        )
    finally:
        await conn.close()
    if not row:
        raise RuntimeError("Tenant aktif TST_01 tidak ditemukan.")
    if (row["db_host"] not in {"localhost", "127.0.0.1", "::1"}
            or int(row["db_port"]) != 5432
            or row["db_name"] != "backup_demo_otobitzcloud"
            or row["db_username"] != "postgres"):
        raise RuntimeError("Target TST_01 bukan backup lokal yang diizinkan.")
    return {
        "host": row["db_host"],
        "port": int(row["db_port"]),
        "database": row["db_name"],
        "user": row["db_username"],
        "password": decrypt_credential(row["db_password"]),
    }


if __name__ == "__main__":
    try:
        print(json.dumps(asyncio.run(ambil())))
    except Exception as exc:
        print(f"Gagal memuat koneksi TST_01: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
