"""Vanna pgvector Engine: RAG Semantik Murni dengan PostgreSQL pgvector.

Mendukung:
1. Dual-Mode Embedding:
   - Lokal: all-MiniLM-L6-v2 (384 dimensi, offline, gratis)
   - Cloud API: OpenAI / Gemini Compatible Embedding via HTTP
2. Penyimpanan Vektor Terpadu:
   - Tabel tenant_vector_kb di database core PostgreSQL (port 5433).
   - Isolasi branch_code + entri GLOBAL (bebas kebocoran skema antar-cabang).
3. Instant Training (Few-Shot SQL Injection):
   - Menyimpan pasangan pertanyaan -> SQL ke vektor agar AI belajar seketika.
"""
import asyncio
import hashlib
import inspect
import json
import logging
import os
import re
import time
from typing import Optional

import httpx

from app.services.automotive_thesaurus import (
    ambil_semua_aturan_thesaurus,
    deteksi_konteks_domain,
    susun_instruksi_domain,
)

logger = logging.getLogger(__name__)

# Singleton untuk model lokal agar tidak reload setiap query
_LOCAL_MODEL = None
_MODEL_LOCK = asyncio.Lock()


def _get_local_model():
    global _LOCAL_MODEL
    if _LOCAL_MODEL is None:
        from sentence_transformers import SentenceTransformer
        logger.info("Memuat model embedding lokal all-MiniLM-L6-v2 ke memori...")
        _LOCAL_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
    return _LOCAL_MODEL


async def hitung_embedding(
    text: str,
    provider: str = "local",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model_name: Optional[str] = None
) -> list[float]:
    """Hitung vektor embedding dari teks menggunakan mode Lokal atau Cloud API."""
    if provider == "api" and api_key:
        # Panggilan Cloud API (OpenAI-compatible)
        url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/embeddings"
        model = model_name or "text-embedding-3-small"
        headers = {"Authorization": f"Bearer {api_key}"}
        payload = {"input": text, "model": model}
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, headers=headers, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            return data["data"][0]["embedding"]
    else:
        # Mode Lokal all-MiniLM-L6-v2 (dijalankan di thread terpisah agar non-blocking)
        def _encode():
            model = _get_local_model()
            vec = model.encode(text)
            return vec.tolist()

        return await asyncio.to_thread(_encode)


async def simpan_vektor_item(
    core_pool,
    branch_code: str,
    item_type: str,
    content: str,
    embedding: list[float],
    metadata: Optional[dict] = None
) -> int:
    """Simpan atau perbarui entri vektor ke tenant_vector_kb."""
    meta_json = json.dumps(metadata or {})
    vec_str = "[" + ",".join(f"{x:.6f}" for x in embedding) + "]"
    
    query = """
        INSERT INTO tenant_vector_kb (branch_code, item_type, content, embedding, metadata, updated_at)
        VALUES ($1, $2, $3, $4::vector, $5::jsonb, CURRENT_TIMESTAMP)
        ON CONFLICT (branch_code, item_type, md5(content))
        DO UPDATE SET 
            embedding = EXCLUDED.embedding,
            metadata = EXCLUDED.metadata,
            updated_at = CURRENT_TIMESTAMP
        RETURNING id;
    """
    row = await core_pool.fetchrow(query, branch_code, item_type, content, vec_str, meta_json)
    return row["id"] if row else 0


async def cari_konteks_pgvector(
    core_pool,
    branch_code: str,
    question: str,
    limit: int = 8,
    embedding_provider: str = "local",
    api_key: Optional[str] = None
) -> tuple[str, list[str]]:
    """Cari tabel, contoh SQL, dan aturan bisnis domain relevan menggunakan semantic search pgvector."""
    # 0. Deteksi aturan domain otomotif & tabel utama terkait
    matched_rules = deteksi_konteks_domain(question)
    domain_instructions = susun_instruksi_domain(matched_rules)
    tables_found = []
    for r in matched_rules:
        for t in r.get("primary_tables", []):
            if t not in tables_found:
                tables_found.append(t)

    # 1. Hitung vektor pertanyaan
    query_vec = await hitung_embedding(question, provider=embedding_provider, api_key=api_key)
    vec_str = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"

    # 2. Query Cosine Similarity di PostgreSQL pgvector
    search_sql = """
        SELECT content, item_type, metadata,
               1 - (embedding <=> $1::vector) AS similarity
        FROM tenant_vector_kb
        WHERE (branch_code = $2 OR branch_code = 'GLOBAL')
          AND COALESCE(metadata->'kb_review'->>'category','') <> 'archived'
        ORDER BY embedding <=> $1::vector ASC
        LIMIT $3;
    """
    rows = await core_pool.fetch(search_sql, vec_str, branch_code, limit)

    contexts = []

    for r in rows:
        c = r.get("content", "") if hasattr(r, "get") else (r["content"] if "content" in r else "")
        if c:
            contexts.append(c)
            # Ekstrak nama tabel fisik
            m = re.search(r"Table\s+([a-zA-Z0-9_]+)", c, re.IGNORECASE)
            if m:
                tbl = m.group(1)
                if tbl not in tables_found:
                    tables_found.append(tbl)

    # Jika tabel DDL belum pernah di-sync ke tenant_vector_kb, fallback ke teks global_knowledge_base
    if not contexts:
        fb_rows = await core_pool.fetch(
            "SELECT content FROM global_knowledge_base "
            "WHERE (content ILIKE '%penjualan%' OR content ILIKE '%pembelian%') "
            "AND COALESCE(metadata->'kb_review'->>'category','') <> 'archived' "
            "LIMIT 5"
        )
        for r in fb_rows:
            c = r.get("content", "") if hasattr(r, "get") else (r["content"] if "content" in r else "")
            if c:
                contexts.append(c)

    # Ambil 2 contoh SQL terlatih paling relevan jika ada
    ex_sql = """
        SELECT content, metadata
        FROM tenant_vector_kb
        WHERE (branch_code = $1 OR branch_code = 'GLOBAL')
          AND item_type = 'sql_example'
          AND COALESCE(metadata->'kb_review'->>'category','') <> 'archived'
        ORDER BY embedding <=> $2::vector ASC
        LIMIT 2;
    """
    ex_rows = await core_pool.fetch(ex_sql, branch_code, vec_str)
    for ex in ex_rows:
        raw_meta = ex.get("metadata") if hasattr(ex, "get") else (ex["metadata"] if "metadata" in ex else None)
        meta = raw_meta if isinstance(raw_meta, dict) else json.loads(raw_meta or "{}")
        q = meta.get("question", "") if isinstance(meta, dict) else ""
        sql_content = ex.get("content", "") if hasattr(ex, "get") else (ex["content"] if "content" in ex else "")
        contexts.append(f"Example question: {q}\nExample SQL: {sql_content}")

    # Susun konteks akhir: panduan domain bisnis otomotif di awal, diikuti oleh DDL & contoh SQL
    all_contexts = []
    if domain_instructions:
        all_contexts.append(domain_instructions)
    all_contexts.extend(contexts)

    return "\n\n".join(all_contexts), tables_found


class LatihSqlDitolak(Exception):
    """Contoh SQL pelatihan ditolak verifier (CRITICAL-2).

    Membawa gate+reason verifier agar pemanggil bisa memetakan ke HTTP 4xx
    beralasan (bukan 500 generik). Ini penolakan KEAMANAN, bukan kegagalan
    teknis — jangan pernah di-fallback menjadi "simpan saja".
    """

    def __init__(self, reason: str, gate: str | None = None):
        super().__init__(reason)
        self.gate = gate
        self.reason = reason


async def ambil_skema_untuk_latih(core_pool, branch_code: str):
    """(schema_config, kb_forbidden) tenant untuk verifikasi contoh SQL latih.

    Fail-closed: tenant/skema tidak ada -> LatihSqlDitolak. Tanpa skema,
    whitelist tabel tak bisa ditegakkan, dan menyimpan contoh SQL tanpa
    whitelist justru akar kerentanan CRITICAL-2 (SQL jahat tersimpan lalu
    terambil sebagai few-shot/RAG untuk seluruh cabang).

    Raises:
        LatihSqlDitolak: tenant tidak ada atau skema kosong/tidak valid.
    """
    row = await core_pool.fetchrow(
        "SELECT schema_config_json, knowledge_base FROM tenants "
        "WHERE branch_code = $1", branch_code)
    if not row:
        raise LatihSqlDitolak(
            f"Tenant untuk cabang '{branch_code}' tidak ditemukan.")
    try:
        sc = row["schema_config_json"]
        kb = row["knowledge_base"]
    except (KeyError, TypeError):
        raise LatihSqlDitolak(
            "Baris tenant tidak lengkap — training ditolak (fail-closed).")

    if isinstance(sc, str):
        try:
            sc = json.loads(sc)
        except Exception:
            sc = None
    if not isinstance(sc, dict) or not (sc.get("tables")):
        raise LatihSqlDitolak(
            "Skema tenant tidak tersedia — training ditolak (fail-closed). "
            "Jalankan refresh schema tenant terlebih dahulu.")

    if isinstance(kb, str):
        try:
            kb = json.loads(kb)
        except Exception:
            kb = {}
    kb_forbidden = (kb or {}).get("tabel_dilarang") or []
    return sc, kb_forbidden


def validasi_sql_latih(sql: str, schema_config: dict, kb_forbidden=None) -> dict:
    """Jalankan verifier gerbang #1-#4 pada contoh SQL training.

    Gerbang yang sama dengan /chat/query: hanya SELECT, tanpa DDL/DML, tanpa
    pg_read_file/pg_sleep/dblink, tanpa multi-statement, dan HANYA tabel/kolom
    di whitelist skema tenant (opsi (c) audit CRITICAL-2).

    Returns:
        Verdict dari sql_guard.verify_sql ({ok, gate, reason, detail}).
    """
    from app.services.sql_guard import verify_sql

    return verify_sql(sql, schema_config, kb_forbidden=kb_forbidden)


async def latih_pertanyaan_sql(
    core_pool,
    branch_code: str,
    question: str,
    sql: str,
    embedding_provider: str = "local",
    api_key: Optional[str] = None,
    schema_config: Optional[dict] = None,
    kb_forbidden=None,
) -> dict:
    """Latih AI seketika (Instant Training) — WAJIB lolos verifier lebih dulu.

    CRITICAL-2: sebelumnya fungsi ini menyimpan SQL apa pun tanpa verifikasi,
    sehingga `DROP TABLE` / `SELECT pg_read_file(...)` bisa tersimpan sebagai
    `sql_example` dan terambil sebagai konteks few-shot/RAG bagi seluruh
    cabang (tercatat sebagai vektor serangan di PERANCANGAN-REVISI-v3.md §10
    PoC K1b).

    Verifikasi dilakukan DI SINI (bukan hanya di router) agar tidak ada jalur
    pemanggil yang bisa melewatinya — termasuk /admin/vanna/train.

    Args:
        schema_config: skema tenant; bila None, diambil dari tabel tenants
            (fail-closed bila tidak ada).
        kb_forbidden: daftar tabel terlarang tenant (opsional; diambil dari
            knowledge_base bila None dan schema diambil dari DB).

    Raises:
        LatihSqlDitolak: SQL bukan SELECT sah / di luar whitelist tenant, atau
            skema tenant tidak tersedia.
    """
    # --- Gerbang verifier #1-#4 (default-deny) ---
    if branch_code=='GLOBAL':
        raise LatihSqlDitolak('Contoh SQL memerlukan cabang tenant, bukan GLOBAL.',gate='scope')
    if schema_config is None:
        schema_config, kb_forbidden = await ambil_skema_untuk_latih(
            core_pool, branch_code)

    verdict = validasi_sql_latih(sql, schema_config, kb_forbidden=kb_forbidden)
    if not verdict["ok"]:
        raise LatihSqlDitolak(
            f"verifier menolak (gate {verdict.get('gate')}): "
            f"{verdict.get('reason')}",
            gate=verdict.get("gate"))

    # Vektor dihitung dari gabungan pertanyaan dan penjelasan SQL
    text_to_embed = f"Question: {question.strip()}\nSQL: {sql.strip()}"
    vec = await hitung_embedding(text_to_embed, provider=embedding_provider, api_key=api_key)
    
    item_id = await simpan_vektor_item(
        core_pool,
        branch_code=branch_code,
        item_type="sql_example",
        content=sql.strip(),
        embedding=vec,
        metadata={"question": question.strip(), "trained_at": time.time()}
    )
    return {
        "status": "success",
        "id": item_id,
        "branch_code": branch_code,
        "question": question,
        "sql": sql
    }


async def sync_global_kb_ke_pgvector(core_pool, batch_size: int = 64) -> dict:
    """Migrasi/sinkronisasi isi tabel global_knowledge_base ke tenant_vector_kb (batch).
    
    Menjamin idempotensi dan imunisasi:
    - Entri lama diganti jika konten/SQL berubah (tidak menumpuk karena beda hash MD5).
    - Entri yatim (orphaned) yang sudah dihapus dari global_knowledge_base dibersihkan.
    """
    # Bersihkan entri vektor yatim yang referensi global_kb_id-nya sudah terhapus
    await core_pool.execute("""
        DELETE FROM tenant_vector_kb 
        WHERE branch_code = 'GLOBAL' 
          AND (metadata->>'global_kb_id') IS NOT NULL
          AND (metadata->>'global_kb_id') NOT IN (SELECT id::text FROM global_knowledge_base)
    """)

    # Ambil item yang belum ada atau kontennya telah berubah di global_knowledge_base
    rows = await core_pool.fetch("""
        SELECT g.id, g.content, g.kind, g.question, g.sql_example, g.metadata, t.id AS existing_vector_id
        FROM global_knowledge_base g
        LEFT JOIN tenant_vector_kb t 
          ON t.branch_code = 'GLOBAL' 
         AND (
             t.metadata->>'global_kb_id' = g.id::text
             OR (
                 t.item_type = CASE WHEN g.kind = 'example' THEN 'sql_example' ELSE 'ddl' END
                 AND (
                     md5(t.content) = md5(COALESCE(g.sql_example, g.content))
                     OR (g.kind = 'example' AND t.metadata->>'question' = g.question)
                 )
             )
         )
        WHERE t.id IS NULL OR md5(t.content) != md5(COALESCE(g.sql_example, g.content))
        ORDER BY g.id ASC
    """)
    
    total = len(rows)
    if total == 0:
        return {"total": 0, "processed": 0, "message": "Semua data global sudah tersinkronisasi"}

    logger.info("Memulai sinkronisasi %d item global KB ke pgvector...", total)
    model = _get_local_model()
    processed = 0

    for i in range(0, total, batch_size):
        batch = rows[i:i+batch_size]
        texts_to_embed = []
        payloads = []

        for r in batch:
            from app.services.kb_scope import global_scope_error
            if global_scope_error(r):
                continue
            if r["kind"] == "example" and r["sql_example"]:
                item_type = "sql_example"
                content = r["sql_example"].strip()
                embed_text = f"Question: {r['question']}\nSQL: {content}"
                metadata = {"question": r["question"], "global_kb_id": r["id"]}
            else:
                item_type = "ddl"
                content = r["content"].strip()
                embed_text = content
                existing_meta=r.get('metadata') or {}
                if isinstance(existing_meta,str):existing_meta=json.loads(existing_meta)
                metadata = {**existing_meta,"kind": r["kind"], "global_kb_id": r["id"],"kb_scope":"global"}

            texts_to_embed.append(embed_text)
            payloads.append((r["id"], r["existing_vector_id"], item_type, content, metadata))

        # Encode batch
        vecs = await asyncio.to_thread(lambda: model.encode(texts_to_embed, batch_size=batch_size).tolist())

        # Simpan batch ke database: bersihkan versi lama dari ID yang sama sebelum simpan baru
        for (gid, existing_vid, item_type, content, meta), vec in zip(payloads, vecs):
            if existing_vid:
                await core_pool.execute("DELETE FROM tenant_vector_kb WHERE id = $1", existing_vid)
            await core_pool.execute(
                "DELETE FROM tenant_vector_kb WHERE branch_code = 'GLOBAL' AND metadata->>'global_kb_id' = $1",
                str(gid)
            )
            if item_type == "sql_example" and "question" in meta:
                await core_pool.execute(
                    "DELETE FROM tenant_vector_kb WHERE branch_code = 'GLOBAL' AND item_type = 'sql_example' AND metadata->>'question' = $1",
                    meta["question"]
                )
            await simpan_vektor_item(
                core_pool,
                branch_code="GLOBAL",
                item_type=item_type,
                content=content,
                embedding=vec,
                metadata=meta
            )
            processed += 1

        logger.info("Progress sinkronisasi pgvector: %d / %d...", processed, total)

    return {"total": total, "processed": processed, "status": "completed"}


async def injeksi_thesaurus_ke_pgvector(core_pool, embedding_provider: str = "local") -> int:
    """Vektorisasi seluruh aturan kamus semantik domain otomotif ke tenant_vector_kb.
    
    Imunisasi: Selalu bersihkan aturan lama domain_thesaurus GLOBAL sebelum reinjeksi
    agar aturan usang/beracun tidak menumpuk akibat perbedaan hash MD5.
    """
    from app.services.kb_scope import item_applies,SCOPE_VERSION
    entries = ambil_semua_aturan_thesaurus()
    tenants=await core_pool.fetch('SELECT branch_code,schema_config_json FROM tenants WHERE is_active=true')
    # Bersihkan entri thesaurus lama agar aturan yang telah dimodifikasi tidak menumpuk
    del_res = core_pool.execute(
        "DELETE FROM tenant_vector_kb WHERE branch_code = 'GLOBAL' AND item_type = 'domain_thesaurus'"
    )
    if inspect.isawaitable(del_res):
        await del_res
    count = 0
    for entry in entries:
        vec = await hitung_embedding(entry["content"], provider=embedding_provider)
        for tenant in tenants:
            schema=tenant['schema_config_json'] or {}
            if isinstance(schema,str):schema=json.loads(schema)
            cols={t:{c['name'] for c in info.get('columns',[])} for t,info in schema.get('tables',{}).items()}
            if not item_applies(entry,cols):continue
            await simpan_vektor_item(core_pool,branch_code=tenant['branch_code'],item_type='domain_thesaurus',
                content=entry['content'],embedding=vec,metadata={'category':entry['category'],'title':entry['title'],
                'tables':entry['tables'],'kb_scope':'tenant','branch_code':tenant['branch_code'],'scope_version':SCOPE_VERSION})
            count += 1
    logger.info("Berhasil menginjeksi %d aturan domain ke tenant yang sesuai", count)
    return count

