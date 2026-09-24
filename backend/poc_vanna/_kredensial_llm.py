"""Ambil kredensial LLM dari core DB (`ai_configs`, Fernet) untuk POC Vanna.

Dipakai oleh `_jalankan_poc.ps1`: print `API_KEY<TAB>BASE_URL<TAB>MODEL` ke stdout,
yang ditangkap PowerShell ke environment variable proses launcher — key TIDAK
pernah ditulis ke file mana pun (aturan POC §10).

Mode `--cek` hanya mencetak info tersamarkan (aman untuk log/terminal).

Pakai venv backend (punya asyncpg + cryptography):
    backend\\.venv\\Scripts\\python.exe backend\\poc_vanna\\_kredensial_llm.py --cek
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Muat .env backend (dotenv kalau ada; kalau tidak, parse manual)
ENV_BACKEND = BACKEND / ".env"
try:
    from dotenv import load_dotenv

    load_dotenv(ENV_BACKEND, override=True)
except Exception:  # pragma: no cover
    if ENV_BACKEND.exists():
        for baris in ENV_BACKEND.read_text(encoding="utf-8").splitlines():
            baris = baris.strip()
            if not baris or baris.startswith("#") or "=" not in baris:
                continue
            k, v = baris.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


async def ambil() -> tuple[str, str, str]:
    import asyncpg

    from app.core.security import decrypt_credential

    conn = await asyncpg.connect(
        host=os.getenv("CORE_DB_HOST", "localhost"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        database=os.getenv("CORE_DB_NAME", "ai-dms"),
        user=os.getenv("CORE_DB_USER", "postgres"),
        password=os.getenv("CORE_DB_PASSWORD", "postgres"),
    )
    try:
        row = await conn.fetchrow(
            """
            SELECT api_key, base_url, model
            FROM ai_configs
            WHERE api_key IS NOT NULL AND api_key <> ''
            ORDER BY (scope = 'global') DESC, id
            LIMIT 1
            """
        )
    finally:
        await conn.close()
    if not row:
        sys.exit("[FATAL] tidak ada ai_configs dengan api_key di core DB.")
    key = decrypt_credential(row["api_key"])
    return key, row["base_url"] or "", row["model"] or ""


def main() -> int:
    key, base_url, model = asyncio.run(ambil())
    if "--cek" in sys.argv:
        print(f"KEY_OK len={len(key)} prefix={key[:6]}...")
        print(f"BASE_URL={base_url}")
        print(f"MODEL={model}")
    else:
        # Konsumsi internal launcher PowerShell — jangan dijalankan manual di terminal.
        print(f"{key}\t{base_url}\t{model}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
