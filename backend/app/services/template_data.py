"""Query template pertanyaan dan eksekusinya untuk router `chat_templates` (review 4.3, TD-17).

Semua query dibatasi `user_id` pemilik. Pool diterima dari router (tes mengganti `get_core_pool` milik router).
Validasi isian, pratinjau, dan pemanggilan chat tetap di router.
"""
from __future__ import annotations

import json

from app.services.galat_domain import Bentrok, Terlarang, TidakDitemukan


async def daftar_template(pool, user_id: int):
    return await pool.fetch(
        'SELECT * FROM question_templates WHERE user_id=$1 ORDER BY updated_at DESC,id DESC', user_id)


async def buat_template(pool, user_id: int, name: str, questions_json: str, settings_json: str):
    return await pool.fetchrow('''INSERT INTO question_templates(user_id,name,questions,settings)
        VALUES($1,$2,$3,$4) RETURNING *''', user_id, name, questions_json, settings_json)


async def ubah_template(pool, template_id: int, user_id: int, name: str, questions_json: str, settings_json: str):
    return await pool.fetchrow('''UPDATE question_templates SET name=$3,questions=$4,settings=$5,updated_at=CURRENT_TIMESTAMP
        WHERE id=$1 AND user_id=$2 RETURNING *''', template_id, user_id, name, questions_json, settings_json)


async def hapus_template(pool, template_id: int, user_id: int):
    return await pool.fetchrow('DELETE FROM question_templates WHERE id=$1 AND user_id=$2 RETURNING id',
                               template_id, user_id)


async def ambil_template(pool, template_id: int, user_id: int):
    return await pool.fetchrow('SELECT * FROM question_templates WHERE id=$1 AND user_id=$2', template_id, user_id)


async def buat_run(pool, user_id: int, branch_code: str, name: str, items_json: str, submission_id):
    """None bila submission_id yang sama sudah pernah dibuat (idempoten)."""
    return await pool.fetchrow('''INSERT INTO question_template_runs(user_id,branch_code,name,items,submission_id)
        VALUES($1,$2,$3,$4,$5) ON CONFLICT (user_id,submission_id) DO NOTHING RETURNING id''',
        user_id, branch_code, name, items_json, submission_id)


async def daftar_run(pool, user_id: int, branch_code: str):
    return await pool.fetch('''SELECT r.id,r.name,r.created_at,r.updated_at,
        s.question_count,s.completed_count,s.partial_count,s.failed_count,s.pending_count,s.running_count,s.clarification_count,s.scope_labels
        FROM question_template_runs r
        LEFT JOIN LATERAL (
            SELECT COUNT(*) AS question_count,
                COUNT(*) FILTER (WHERE state='completed') AS completed_count,
                COUNT(*) FILTER (WHERE state='partial') AS partial_count,
                COUNT(*) FILTER (WHERE state='failed') AS failed_count,
                COUNT(*) FILTER (WHERE state='pending') AS pending_count,
                COUNT(*) FILTER (WHERE state='running') AS running_count,
                COUNT(*) FILTER (WHERE state='clarification') AS clarification_count,
                COALESCE(ARRAY_AGG(DISTINCT item->>'scope_label' ORDER BY item->>'scope_label') FILTER (WHERE item->>'scope_label' IS NOT NULL),ARRAY[]::text[]) AS scope_labels
            FROM (SELECT item,CASE WHEN item->>'status'='completed' AND
                (item->'answer'->'is_partial'='true'::jsonb OR item->'answer'->'failure'->>'code'='partial_result')
                THEN 'partial' ELSE item->>'status' END AS state
                FROM jsonb_array_elements(CASE WHEN jsonb_typeof(r.items)='array' THEN r.items ELSE '[]'::jsonb END) AS item) decoded
        ) s ON TRUE
        WHERE r.user_id=$1 AND r.branch_code=$2 ORDER BY r.id DESC LIMIT 20''', user_id, branch_code)


async def ambil_run(pool, run_id: int, user_id: int):
    return await pool.fetchrow('SELECT * FROM question_template_runs WHERE id=$1 AND user_id=$2', run_id, user_id)


async def cabang_run(pool, run_id: int, user_id: int):
    return await pool.fetchrow(
        'SELECT branch_code FROM question_template_runs WHERE id=$1 AND user_id=$2',
        run_id, user_id)


async def klaim_item(pool, run_id: int, user_id: int, index: int, allowed_branches) -> tuple[dict, list, dict]:
    """Tandai satu pertanyaan `running` sebelum pekerjaan berbayar; kembalikan (baris run, items, item).

    Baris dikunci FOR UPDATE: klik ganda, refresh, atau restart tidak menjalankan ulang item yang sudah berjalan.
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow('SELECT * FROM question_template_runs WHERE id=$1 AND user_id=$2 FOR UPDATE', run_id, user_id)
            if not row:
                raise TidakDitemukan('Hasil template tidak tersedia.')
            if row['branch_code'] not in (allowed_branches or []):
                raise Terlarang('Cabang bukan penugasan Anda.')
            items = json.loads(row['items']) if isinstance(row['items'], str) else row['items']
            if index < 0 or index >= len(items):
                raise TidakDitemukan('Pertanyaan tidak tersedia.')
            item = items[index]
            if item['status'] != 'pending':
                raise Bentrok('Pertanyaan sudah dijalankan atau masih diproses. Muat hasil, jangan jalankan ulang otomatis.')
            item['status'] = 'running'
            await conn.execute('UPDATE question_template_runs SET items=$2 WHERE id=$1', run_id, json.dumps(items))
    return row, items, item


async def simpan_item(pool, run_id: int, index: int, item: dict, user_id: int) -> None:
    await pool.execute('''UPDATE question_template_runs SET items=jsonb_set(items,$2::text[],$3::jsonb),updated_at=CURRENT_TIMESTAMP
        WHERE id=$1 AND user_id=$4''', run_id, [str(index)], json.dumps(item, default=str), user_id)
