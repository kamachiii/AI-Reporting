"""Penyimpanan KB global (`global_knowledge_base`) untuk router `admin/global_kb` (review 4.3, TD-17).

Pool diterima dari router (tes mengganti `get_core_pool` milik router). Filter daftar disusun dari kolom tetap dan
parameter $n; input pengguna tidak pernah disisipkan ke teks SQL.
"""
from __future__ import annotations

import json
import uuid

from app.services.galat_domain import TidakDitemukan, TidakValid
from app.services.kb_scope import global_scope_error


def _iso(nilai):
    return nilai.isoformat() if nilai else None


def _tidak_ada(item_id: int) -> TidakDitemukan:
    return TidakDitemukan(f"Item KB global #{item_id} tidak ditemukan.")


async def statistik(pool) -> dict:
    total = await pool.fetchval(
        "SELECT COUNT(*) FROM global_knowledge_base")
    text_count = await pool.fetchval(
        "SELECT COUNT(*) FROM global_knowledge_base WHERE kind = 'text'")
    example_count = await pool.fetchval(
        "SELECT COUNT(*) FROM global_knowledge_base WHERE kind = 'example'")
    return {"total": total or 0, "text": text_count or 0, "example": example_count or 0}


async def daftar_item(pool, kind: str | None, q: str | None, limit: int, offset: int) -> dict:
    conditions = []
    params = []
    param_idx = 1

    if kind:
        conditions.append(f"kind = ${param_idx}")
        params.append(kind)
        param_idx += 1
    if q:
        conditions.append(f"(content ILIKE ${param_idx} OR question ILIKE ${param_idx})")
        params.append(f"%{q}%")
        param_idx += 1

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    # Count query
    count_sql = f"SELECT COUNT(*) FROM global_knowledge_base {where}"
    total = await pool.fetchval(count_sql, *params)

    # Data query
    data_sql = (
        f"SELECT id, external_id, kind, content, question, sql_example, "
        f"created_at, updated_at "
        f"FROM global_knowledge_base {where} "
        f"ORDER BY updated_at DESC "
        f"LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    )
    params.extend([limit, offset])
    rows = await pool.fetch(data_sql, *params)

    return {
        "total": total or 0,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": r["id"],
                "external_id": r["external_id"],
                "kind": r["kind"],
                "content": r["content"],
                "question": r["question"],
                "sql_example": r["sql_example"],
                "created_at": _iso(r["created_at"]),
                "updated_at": _iso(r["updated_at"]),
            }
            for r in rows
        ],
    }


async def buat_item(pool, *, kind, content, question, sql_example, metadata) -> dict:
    external_id = f"manual_{uuid.uuid4().hex[:12]}"
    meta_json = json.dumps(metadata, ensure_ascii=False) if metadata else None

    row = await pool.fetchrow(
        "INSERT INTO global_knowledge_base "
        "(external_id, kind, content, question, sql_example, metadata, created_at, updated_at) "
        "VALUES ($1, $2, $3, $4, $5, $6, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP) "
        "RETURNING id, external_id, kind, content, question, sql_example, metadata, created_at, updated_at",
        external_id, kind, content, question,
        sql_example, meta_json
    )
    return {
        "id": row["id"],
        "external_id": row["external_id"],
        "kind": row["kind"],
        "content": row["content"],
        "question": row["question"],
        "sql_example": row["sql_example"],
        "metadata": metadata,
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


async def ambil_item(pool, item_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT id, external_id, kind, content, question, sql_example, metadata, created_at, updated_at "
        "FROM global_knowledge_base WHERE id = $1",
        item_id
    )
    if not row:
        raise _tidak_ada(item_id)
    meta = row["metadata"]
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except ValueError:
            pass
    return {
        "id": row["id"],
        "external_id": row["external_id"],
        "kind": row["kind"],
        "content": row["content"],
        "question": row["question"],
        "sql_example": row["sql_example"],
        "metadata": meta,
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


async def ubah_item(pool, item_id: int, payload) -> dict:
    """Ubah item; field None dipertahankan. Cakupan global diperiksa pada nilai gabungan (422 bila tidak sah)."""
    existing = await pool.fetchrow(
        "SELECT id, external_id, kind, content, question, sql_example, metadata "
        "FROM global_knowledge_base WHERE id = $1",
        item_id
    )
    if not existing:
        raise _tidak_ada(item_id)

    new_kind = payload.kind if payload.kind is not None else existing["kind"]
    new_content = payload.content if payload.content is not None else existing["content"]
    new_question = payload.question if payload.question is not None else existing["question"]
    new_sql = payload.sql_example if payload.sql_example is not None else existing["sql_example"]
    scope_error=global_scope_error({'kind':new_kind,'content':new_content,'sql_example':new_sql,
        'metadata':payload.metadata if payload.metadata is not None else existing['metadata']})
    if scope_error:raise TidakValid(scope_error)
    new_meta = json.dumps(payload.metadata, ensure_ascii=False) if payload.metadata is not None else (
        existing["metadata"] if isinstance(existing["metadata"], str) else (
            json.dumps(existing["metadata"]) if existing["metadata"] else None
        )
    )

    row = await pool.fetchrow(
        "UPDATE global_knowledge_base "
        "SET kind = $1, content = $2, question = $3, sql_example = $4, metadata = $5, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = $6 "
        "RETURNING id, external_id, kind, content, question, sql_example, metadata, created_at, updated_at",
        new_kind, new_content, new_question, new_sql, new_meta, item_id
    )
    return {
        "id": row["id"],
        "external_id": row["external_id"],
        "kind": row["kind"],
        "content": row["content"],
        "question": row["question"],
        "sql_example": row["sql_example"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


async def hapus_item(pool, item_id: int) -> None:
    result = await pool.execute(
        "DELETE FROM global_knowledge_base WHERE id = $1", item_id)
    if result == "DELETE 0":
        raise _tidak_ada(item_id)
