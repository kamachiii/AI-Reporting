import logging

import asyncpg
import redis.asyncio as redis

from app.core.config import settings

logger = logging.getLogger(__name__)

# Global variable untuk pool
core_pool = None
redis_client = None

def opsi_koneksi_core() -> dict:
    """Argumen koneksi core sebagai kata kunci, bukan DSN.

    DSN f-string rusak bila password memuat @, :, / atau %, dan pool tanpa timeout membuat kueri macet
    menahan worker selamanya. Kini ada batas waktu sambung dan batas waktu per perintah.
    """
    return {
        "host": settings.core_db_host, "port": settings.core_db_port, "user": settings.core_db_user,
        "password": settings.core_db_password, "database": settings.core_db_name,
        "timeout": settings.core_db_connect_timeout, "command_timeout": settings.core_db_command_timeout,
    }


async def get_core_pool():
    global core_pool
    is_stale = False
    if core_pool is not None:
        loop = getattr(core_pool, "_loop", None)
        if getattr(core_pool, "_closed", False) or (loop and loop.is_closed()):
            is_stale = True
    if core_pool is None or is_stale:
        try:
            core_pool = await asyncpg.create_pool(**opsi_koneksi_core(), min_size=1, max_size=10)
            logger.info("Core database pool created.")
        except Exception as e:
            # Pesan driver bisa memuat parameter koneksi: catat tipenya saja.
            logger.error("Failed to create core database pool: %s", type(e).__name__)
            raise
    return core_pool

async def close_core_pool():
    global core_pool
    if core_pool:
        await core_pool.close()
        core_pool = None
        logger.info("Core database pool closed.")

async def get_redis():
    global redis_client
    if redis_client is None:
        try:
            redis_client = redis.from_url(settings.redis_url, decode_responses=True)
            await redis_client.ping()
            logger.info("Redis connected.")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    return redis_client