"""Query konfigurasi AI (`ai_configs`) untuk router `admin/ai_configs` (review 4.3, TD-17).

Hanya pembacaan dan penulisan data. Enkripsi/dekripsi kunci, aturan tujuan kunci tersimpan (anti-SSRF), satu
konfigurasi global, dan pesan HTTP tetap di router. Pool diterima dari router.
"""
from __future__ import annotations


async def daftar_config(pool):
    return await pool.fetch("""
        SELECT id, scope, target_id, provider, model, temperature, api_type, base_url, manual_pricing
        FROM ai_configs
    """)


async def baris_kunci(pool, config_id: int):
    return await pool.fetchrow("SELECT api_key, base_url, api_type FROM ai_configs WHERE id = $1", config_id)


async def tujuan_tersimpan(pool, config_id: int):
    return await pool.fetchrow("SELECT base_url, api_type FROM ai_configs WHERE id = $1", config_id)


async def baris_uji(pool, config_id: int):
    return await pool.fetchrow("SELECT api_type, base_url, api_key FROM ai_configs WHERE id = $1", config_id)


async def semua_untuk_uji(pool):
    return await pool.fetch("SELECT id, api_type, base_url, api_key FROM ai_configs")


async def config_global(pool):
    return await pool.fetchrow(
        "SELECT id, provider, model FROM ai_configs WHERE scope = 'global' LIMIT 1")


async def sisipkan_config(pool, scope, target_id, provider, model, encrypted_key, temperature, api_type, base_url,
                          pricing_json) -> None:
    await pool.execute("""
        INSERT INTO ai_configs (scope, target_id, provider, model, api_key, temperature, api_type, base_url, manual_pricing)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
    """, scope, target_id, provider, model, encrypted_key, temperature, api_type, base_url, pricing_json)


async def ubah_config(pool, config_id: int, *, scope, target_id, provider, model, temperature, api_type, base_url,
                      encrypted_key: str | None, ganti_pricing: bool, pricing_json) -> None:
    """`encrypted_key` None = kunci lama dipertahankan (router sudah memastikan tujuannya sama)."""
    if encrypted_key is not None:
        await pool.execute("""
            UPDATE ai_configs
            SET scope = $1, target_id = $2, provider = $3, model = $4,
                temperature = $5, api_type = $6, base_url = $7, api_key = $8,
                manual_pricing = CASE WHEN $10 THEN $11::jsonb ELSE manual_pricing END
            WHERE id = $9
        """, scope, target_id, provider, model,
            temperature, api_type, base_url, encrypted_key, config_id,
            ganti_pricing, pricing_json)
    else:
        await pool.execute("""
            UPDATE ai_configs
            SET scope = $1, target_id = $2, provider = $3, model = $4,
                temperature = $5, api_type = $6, base_url = $7,
                manual_pricing = CASE WHEN $9 THEN $10::jsonb ELSE manual_pricing END
            WHERE id = $8
        """, scope, target_id, provider, model,
            temperature, api_type, base_url, config_id,
            ganti_pricing, pricing_json)


async def hapus_config(pool, config_id: int) -> bool:
    """Hapus konfigurasi; True bila barisnya ada. Id yang tidak ada bukan keberhasilan."""
    hasil = await pool.execute("DELETE FROM ai_configs WHERE id = $1", config_id)
    return str(hasil).endswith(" 1")


async def tenant_ada(pool, branch_code: str) -> bool:
    return bool(await pool.fetchval("SELECT 1 FROM tenants WHERE branch_code = $1", branch_code))


async def role_pengguna(pool, username: str):
    return await pool.fetchrow("SELECT role FROM users WHERE username = $1", username)
