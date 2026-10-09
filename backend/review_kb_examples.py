"""Reviewed examples and matching vector copies, restricted to the local core.

Default preview. Backups precede a single transaction. No tenant DB access.
Embeddings use the existing local model offline, not the configured chat provider.
"""
import argparse,asyncio,json,os
from datetime import datetime,timezone
from pathlib import Path
from app.core.config import settings
from app.core.database import get_core_pool,close_core_pool
from app.services.kb_corrections import GLOBAL_TEXT_CORRECTIONS,review_metadata
from app.services.kb_query_examples import EXAMPLE_CORRECTIONS,VECTOR_ONLY_CORRECTIONS
from app.services.automotive_thesaurus import ambil_semua_aturan_thesaurus

ROOT=Path(__file__).resolve().parents[1]
def decode(value):return json.loads(value) if isinstance(value,str) else value or {}

def example_patch(row,correction):
    question=correction.get('question',row.get('question'))
    if 'clarification' in correction:
        return {'kind':'text','content':'Klarifikasi '+(question or 'permintaan')+': '+correction['clarification'],
                'question':question,'sql_example':None,'metadata':{**decode(row.get('metadata')),**review_metadata('clarification')}}
    return {'kind':'example','content':f'Question: {question}\nSQL: {correction["sql"]}',
            'question':question,'sql_example':correction['sql'],
            'metadata':{**decode(row.get('metadata')),**review_metadata('query_example'),
                        'review_note':correction['note'],'local_validation':'output/kb-query-example-validation.json'}}

async def review(apply_local=False):
    assert settings.core_db_host in ['localhost','127.0.0.1'] and settings.core_db_port==5433
    before=json.loads((ROOT/'output/kb-facts-evidence-before-text-fix.json').read_text(encoding='utf-8'))
    old_text={r['content']:r['id'] for r in before['global'] if r['kind']=='text'}
    old_sql={r['sql_example']:r['id'] for r in before['global'] if r['kind']=='example'}
    old_by_id={r['id']:r for r in before['global']}
    proof=json.loads((ROOT/'output/kb-query-example-validation.json').read_text(encoding='utf-8'))
    if not all(r['status']=='executed' for r in proof['queries']) or not all(r['match'] for r in proof['source_checks']):
        raise RuntimeError('Local example verification has not passed')
    core=await get_core_pool()
    try:
        async with core.acquire() as conn:
            async with conn.transaction(readonly=True):
                globals_=[dict(r) for r in await conn.fetch('SELECT id,kind,content,question,sql_example,metadata FROM global_knowledge_base WHERE id=ANY($1::int[]) ORDER BY id',list(EXAMPLE_CORRECTIONS))]
                vectors=[dict(r) for r in await conn.fetch('SELECT id,branch_code,item_type,content,metadata,embedding::text AS embedding FROM tenant_vector_kb ORDER BY id')]
        if {r['id'] for r in globals_}!=set(EXAMPLE_CORRECTIONS):raise RuntimeError('Missing reviewed example')
        global_changes=[]
        for row in globals_:
            new=example_patch(row,EXAMPLE_CORRECTIONS[row['id']])
            current={k:decode(row[k]) if k=='metadata' else row[k] for k in new}
            if current!=new:
                original=old_by_id[row['id']]
                if row['sql_example']!=original['sql_example'] and decode(row['metadata']).get('kb_review')!=new['metadata']['kb_review']:
                    raise RuntimeError(f'Example {row["id"]} changed since audit, re-review required')
                global_changes.append({'before':row,'after':new})
        domains={r['category']:r for r in ambil_semua_aturan_thesaurus()}
        vector_changes=[]
        for row in vectors:
            meta=decode(row['metadata']);new=None
            source=old_text.get(row['content']) or meta.get('global_kb_id')
            if isinstance(source,str) and source.isdigit():source=int(source)
            sql_source=old_sql.get(row['content']) or (source if source in EXAMPLE_CORRECTIONS else None)
            if source in GLOBAL_TEXT_CORRECTIONS:
                category,text=GLOBAL_TEXT_CORRECTIONS[source]
                new={'content':text,'item_type':row['item_type'],'metadata':{**meta,**review_metadata(category),'global_kb_id':source}}
            elif sql_source in EXAMPLE_CORRECTIONS or row['id'] in VECTOR_ONLY_CORRECTIONS:
                correction=EXAMPLE_CORRECTIONS[sql_source] if sql_source in EXAMPLE_CORRECTIONS else VECTOR_ONLY_CORRECTIONS[row['id']]
                question=correction.get('question',meta.get('question'))
                clarification='clarification' in correction
                text=correction['clarification'] if clarification else correction['sql']
                metadata={**meta,**review_metadata('clarification' if clarification else 'query_example'),'question':question}
                if sql_source:metadata['global_kb_id']=sql_source
                new={'content':text,'item_type':'clarification' if clarification else 'sql_example','metadata':metadata}
            elif row['item_type']=='domain_thesaurus':
                d=domains.get(meta.get('category'))
                if not d:raise RuntimeError('Unmapped domain vector requires review')
                new={'content':d['content'],'item_type':row['item_type'],
                     'metadata':{**meta,**review_metadata('domain_guidance'),'tables':d['tables']}}
            if new and any((decode(row[k]) if k=='metadata' else row[k])!=v for k,v in new.items()):
                vector_changes.append({'before':row,'after':new})
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        report={'apply_local':apply_local,'scope':'Local core only, no physical tenant DB access',
                'global_changes':global_changes,'vector_changes':vector_changes}
        path=ROOT/'output'/f'kb-example-review-{stamp}-{"apply" if apply_local else "preview"}.json'
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        if apply_local:
            # A changed vector must never retain the embedding of its old content.
            os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
            from app.services.vanna_pgvector import _get_local_model
            if vector_changes:
                texts=[str(c['after']['metadata'].get('question') or '')+'\n'+c['after']['content'] for c in vector_changes]
                vecs=await asyncio.to_thread(lambda:_get_local_model().encode(texts).tolist())
            else:vecs=[]
            async with core.acquire() as conn:
                async with conn.transaction():
                    for c in global_changes:
                        a,b=c['after'],c['before']
                        result=await conn.execute('UPDATE global_knowledge_base SET kind=$1,content=$2,question=$3,sql_example=$4,metadata=$5::jsonb,updated_at=CURRENT_TIMESTAMP WHERE id=$6 AND content IS NOT DISTINCT FROM $7 AND COALESCE(metadata,$8::jsonb)=$9::jsonb',a['kind'],a['content'],a['question'],a['sql_example'],json.dumps(a['metadata']),b['id'],b['content'],'{}',json.dumps(decode(b['metadata'])))
                        if result!='UPDATE 1':raise RuntimeError('Concurrent global edit; rolled back')
                    for c,vec in zip(vector_changes,vecs):
                        a,b=c['after'],c['before']
                        result=await conn.execute('UPDATE tenant_vector_kb SET item_type=$1,content=$2,metadata=$3::jsonb,embedding=$4::vector,updated_at=CURRENT_TIMESTAMP WHERE id=$5 AND content=$6 AND metadata=$7::jsonb',a['item_type'],a['content'],json.dumps(a['metadata']),str(vec),b['id'],b['content'],json.dumps(decode(b['metadata'])))
                        if result!='UPDATE 1':raise RuntimeError('Concurrent vector edit; rolled back')
        print(json.dumps({'applied':apply_local,'globals':len(global_changes),'vectors':len(vector_changes),'backup':str(path)},ensure_ascii=True))
    finally:await close_core_pool()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply-local',action='store_true')
    asyncio.run(review(p.parse_args().apply_local))
