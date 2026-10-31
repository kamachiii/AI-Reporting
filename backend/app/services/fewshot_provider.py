"""Few-shot dari KB global. SQL Memory tidak dipakai oleh prompt AI."""
from app.services.database_source import current_dialect
import logging

import re
import json
import sqlglot
from sqlglot import exp

logger = logging.getLogger(__name__)

# Regex untuk mengekstrak nama tabel dari klausa FROM / JOIN pada SQL contoh
_TABLE_REF_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)


def _sql_relevan_dengan_skema(sql: str, schema_tables: set[str] | None) -> bool:
    """Cek apakah SQL contoh hanya menyentuh tabel yang ADA di skema tenant.

    Jika schema_tables None/kosong -> loloskan (tanpa filter).
    Jika SQL menyebut tabel asing (mis. 'untt_pembelian' saat skema tenant
    tidak memiliki tabel tsb) -> tolak agar tidak memicu halusinasi tabel.
    """
    if not schema_tables or not sql:
        return True
    try:
        tree=sqlglot.parse_one(sql,read=current_dialect())
        ctes={c.alias_or_name for c in tree.find_all(exp.CTE)}
        tabel_di_sql=[t.name for t in tree.find_all(exp.Table) if t.name not in ctes]
    except Exception:return False
    if not tabel_di_sql:
        return True
    skema_lower = {s.lower() for s in schema_tables}
    return all(t.lower() in skema_lower for t in tabel_di_sql)


async def ambil_fewshot_memory(core_pool, tenant_id: int,
                                limit: int = 3) -> list[dict]:
    """Kompatibilitas API lama: SQL Memory tidak lagi menjadi sumber prompt."""
    return []


async def ambil_fewshot_global(core_pool, limit: int = 2,
                              schema_tables: set[str] | None = None) -> list[dict]:
    """Ambil contoh question→SQL dari global KB yang relevan dengan skema tenant.
    
    Returns: [{'pertanyaan': str, 'sql': str}, ...]
    """
    # Compatibility API. Physical SQL is no longer a Global KB source.
    return []


async def ambil_fewshot(core_pool, tenant_id: int,
                        schema_tables: set[str] | None = None,
                        max_total: int = 5) -> list[dict]:
    """Curated SQL only from this tenant; never SQL Memory or another tenant."""
    if max_total <= 0:
        return []
    try:
        rows=await core_pool.fetch('SELECT branch_code,knowledge_base FROM tenants WHERE id=$1',tenant_id)
        if not rows:return []
        row=rows[0];kb=row['knowledge_base'] or {}
        if isinstance(kb,str):kb=json.loads(kb)
        result=[]
        for item in kb.get('knowledge_items',[]):
            meta=item.get('metadata') or {}
            if meta.get('branch_code')!=row['branch_code'] or meta.get('kb_review',{}).get('category')=='archived':continue
            if item.get('kind')=='example' and item.get('question') and item.get('sql_example') and _sql_relevan_dengan_skema(item['sql_example'],schema_tables):
                result.append({'pertanyaan':item['question'],'sql':item['sql_example']})
                if len(result)>=max_total:break
        return result
    except Exception as e:
        logger.warning('Gagal mengambil curated fewshot tenant: %s',e)
        return []
