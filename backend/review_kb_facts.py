"""Preview/apply reviewed KB text corrections to the local core only.

Does not connect to tenant DBs, regenerate embeddings, or modify AI config.
The default is preview. A backup of touched rows is written before any update.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path

from app.core.config import settings
from app.core.database import get_core_pool, close_core_pool
from app.services.kb_corrections import (
    GLOBAL_TEXT_CORRECTIONS, REVIEW_VERSION, correct_tenant_kb, review_metadata,
)
from app.services.knowledge_base import validate_kb


def decode(value):
    return json.loads(value) if isinstance(value, str) else value or {}


async def review(apply_local=False):
    if settings.core_db_host not in {'localhost', '127.0.0.1'} or settings.core_db_port != 5433:
        raise RuntimeError('This maintenance operation is restricted to local core port 5433')
    pool = await get_core_pool()
    try:
        async with pool.acquire() as conn:
            async with conn.transaction(readonly=not apply_local):
                rows = await conn.fetch(
                    'SELECT id,content,metadata FROM global_knowledge_base WHERE id=ANY($1::int[]) ORDER BY id',
                    list(GLOBAL_TEXT_CORRECTIONS))
                tenants = await conn.fetch(
                    'SELECT branch_code,knowledge_base,schema_config_json FROM tenants WHERE branch_code=ANY($1::text[]) ORDER BY branch_code',
                    ['TST_01', 'TST_02'])
                if {r['id'] for r in rows} != set(GLOBAL_TEXT_CORRECTIONS):
                    raise RuntimeError('A reviewed Global entry is missing; re-audit before applying')
                changes = []; tenant_changes = []
                for row in rows:
                    category, text = GLOBAL_TEXT_CORRECTIONS[row['id']]
                    meta = {**decode(row['metadata']), **review_metadata(category)}
                    if text != row['content'] or meta != decode(row['metadata']):
                        changes.append({'id': row['id'], 'before_content': row['content'],
                                        'before_metadata': decode(row['metadata']), 'content': text, 'metadata': meta})
                for row in tenants:
                    old = decode(row['knowledge_base'])
                    new = correct_tenant_kb(old, decode(row['schema_config_json']))
                    _, errors = validate_kb(new)
                    if errors: raise RuntimeError(f'Corrected KB fails validation for {row["branch_code"]}: {errors}')
                    if new != old:
                        tenant_changes.append({'branch': row['branch_code'], 'before': old, 'after': new})
                stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                report = {'version': REVIEW_VERSION, 'apply_local': apply_local,
                          'scope': 'Local core metadata only; no tenant DB connection',
                          'global_changes': changes, 'tenant_changes': tenant_changes}
                output = Path(__file__).resolve().parents[1] / 'output'
                output.mkdir(exist_ok=True)
                path = output / f'kb-text-review-{stamp}-{ "apply" if apply_local else "preview"}.json'
                path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                if apply_local:
                    for c in changes:
                        result = await conn.execute(
                            'UPDATE global_knowledge_base SET content=$1,metadata=$2::jsonb,updated_at=CURRENT_TIMESTAMP WHERE id=$3 AND content IS NOT DISTINCT FROM $4 AND COALESCE(metadata,$5::jsonb)=$6::jsonb',
                            c['content'], json.dumps(c['metadata']), c['id'], c['before_content'], '{}', json.dumps(c['before_metadata']))
                        if result != 'UPDATE 1': raise RuntimeError('Concurrent KB edit detected; transaction rolled back')
                    for c in tenant_changes:
                        result = await conn.execute(
                            'UPDATE tenants SET knowledge_base=$1::jsonb,updated_at=CURRENT_TIMESTAMP WHERE branch_code=$2 AND knowledge_base IS NOT DISTINCT FROM $3::jsonb',
                            json.dumps(c['after']), c['branch'], json.dumps(c['before']))
                        if result != 'UPDATE 1': raise RuntimeError('Concurrent tenant KB edit detected; transaction rolled back')
                print(json.dumps({'global_changes': len(changes), 'tenant_changes': len(tenant_changes),
                                  'applied': apply_local, 'backup_and_review': str(path)}, ensure_ascii=True))
    finally:
        await close_core_pool()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply-local', action='store_true')
    args = parser.parse_args()
    asyncio.run(review(args.apply_local))
