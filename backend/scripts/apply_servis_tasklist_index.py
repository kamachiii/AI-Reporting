"""Apply the idempotent tasklist trigram migration to explicitly selected tenants.

Run from backend with one or more --branch arguments. The concurrent index
statement is intentionally executed outside an explicit transaction.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402


async def main(branches):
    core = await get_core_pool()
    manager = get_tenant_pool_manager()
    try:
        for branch in branches:
            tenant = await core.fetchrow(
                """SELECT t.branch_code, d.id, d.db_host, d.db_port, d.db_name,
                          d.db_username, d.db_password, d.is_active
                   FROM tenants t JOIN db_connections d ON d.id=t.db_connection_id
                   WHERE t.branch_code=$1""",
                branch,
            )
            if tenant is None:
                raise SystemExit(f"Tenant {branch} tidak ditemukan")
            pool = await manager.get_pool(tenant)
            async with pool.acquire() as conn:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
                await conn.execute(
                    """CREATE INDEX CONCURRENTLY IF NOT EXISTS
                       idx_srvt_wodetail_nama_tasklist_trgm
                       ON public.srvt_wodetail USING gin (nama_tasklist gin_trgm_ops)"""
                )
                definition = await conn.fetchval(
                    """SELECT indexdef FROM pg_indexes
                       WHERE schemaname='public'
                         AND indexname='idx_srvt_wodetail_nama_tasklist_trgm'"""
                )
                if not definition:
                    raise RuntimeError(f"Index tidak ditemukan setelah migrasi di {branch}")
                print(f"{branch}: applied — {definition}")
    finally:
        await manager.close_all()
        await core.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", action="append", required=True,
                        help="Tenant branch code; repeat to select multiple tenants")
    args = parser.parse_args()
    asyncio.run(main(args.branch))
