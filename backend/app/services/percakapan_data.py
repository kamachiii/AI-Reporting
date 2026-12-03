"""Query riwayat percakapan dan daftar cabang chat untuk router `chat` (review 4.3, TD-17).

Semua query percakapan dibatasi `user_id` pemilik; pemeriksaan cabang penugasan dan pesan HTTP tetap di router.
Pool diterima dari router (tes mengganti `get_core_pool` milik router).
"""
from __future__ import annotations

SQL_CABANG_CHAT = (
    "SELECT b.code, b.name, b.company_code, c.name AS company_name, "
    "       dc.db_engine, "
    "       (t.id IS NOT NULL AND t.is_active AND dc.is_active) AS connected "
    "FROM branches b "
    "JOIN companies c ON c.code = b.company_code "
    "LEFT JOIN tenants t ON t.branch_code = b.code "
    "LEFT JOIN db_connections dc ON dc.id = t.db_connection_id "
    "WHERE b.code = ANY($1::text[]) "
    "ORDER BY c.name, b.name, b.code")


async def cabang_chat(pool, allowed: list[str]):
    """Cabang dan status sumbernya; kredensial dan host koneksi tidak pernah dibaca."""
    return await pool.fetch(SQL_CABANG_CHAT, allowed)


async def daftar_percakapan(pool, user_id: int, branch_code: str):
    return await pool.fetch("""
        SELECT c.id, c.title, c.created_at, c.updated_at, COUNT(m.id) as message_count
        FROM conversations c
        LEFT JOIN messages m ON m.conversation_id = c.id
        WHERE c.user_id = $1 AND c.branch_code = $2
        GROUP BY c.id
        ORDER BY c.updated_at DESC, c.id DESC
        LIMIT 100
    """, user_id, branch_code)


async def ambil_percakapan(pool, conversation_id: int, user_id: int):
    return await pool.fetchrow(
        "SELECT id, branch_code, title, created_at FROM conversations WHERE id = $1 AND user_id = $2",
        conversation_id, user_id
    )


async def pesan_halaman(pool, conversation_id: int, before_id):
    """51 pesan terbaru sebelum `before_id` (satu lebih untuk mendeteksi halaman berikutnya)."""
    return await pool.fetch(
        "SELECT id, role, content, created_at FROM messages "
        "WHERE conversation_id = $1 AND ($2::bigint IS NULL OR id < $2) ORDER BY id DESC LIMIT 51", conversation_id, before_id
    )


async def cabang_percakapan(pool, conversation_id: int, user_id: int):
    return await pool.fetchrow(
        "SELECT id, branch_code FROM conversations WHERE id = $1 AND user_id = $2",
        conversation_id, user_id
    )


async def hapus_percakapan(pool, conversation_id: int) -> None:
    await pool.execute("DELETE FROM conversations WHERE id = $1", conversation_id)


async def hapus_semua_percakapan(pool, user_id: int, branch_code: str) -> None:
    await pool.execute(
        "DELETE FROM conversations WHERE user_id = $1 AND branch_code = $2",
        user_id, branch_code
    )


async def percakapan_terakhir(pool, user_id: int, branch_code: str):
    return await pool.fetchval(
        "SELECT id FROM conversations WHERE user_id = $1 AND branch_code = $2 "
        "ORDER BY updated_at DESC, id DESC LIMIT 1", user_id, branch_code)


async def pesan_terakhir(pool, conversation_id: int):
    return await pool.fetch(
        "SELECT role, content, created_at FROM messages "
        "WHERE conversation_id = $1 ORDER BY id DESC LIMIT 50", conversation_id)
