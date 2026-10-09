"""Move physical KB to owned tenants; only the local core is mutated.

Default preview, --apply-local commits one backed-up transaction. Tenant DBs
are queried only for catalog/branch-code evidence in READ ONLY transactions.
"""
import argparse,asyncio,hashlib,json,os,re
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
from app.core.config import settings
from app.core.database import get_core_pool,close_core_pool
from app.services.chat_pipeline import resolve_tenant
from app.services.tenant_pool import TenantPoolManager
from app.services.knowledge_base import parse_stored_kb,validate_kb
from app.services.kb_scope import SCOPE_VERSION,global_policy_rows,global_scope_error,item_applies,scoped_item
from app.services.automotive_thesaurus import ambil_semua_aturan_thesaurus
from app.services.vanna_pgvector import _get_local_model
ROOT=Path(__file__).resolve().parents[1]
LEGACY_GENERAL={'schema':2398,'security':2399,'terminology':2402,'intent':2407,'period':9654,'result':16896}
def decode(x):return json.loads(x) if isinstance(x,str) else x or {}
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,default=str)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()

async def run(apply=False):
    assert settings.core_db_host in {'localhost','127.0.0.1'} and settings.core_db_port==5433
    core=await get_core_pool();manager=TenantPoolManager(pool_max_size=1)
    try:
        async with core.acquire() as c:
            async with c.transaction(readonly=True):
                globals_=[dict(x) for x in await c.fetch('SELECT * FROM global_knowledge_base ORDER BY id')]
                tenants=[dict(x) for x in await c.fetch('SELECT branch_code,knowledge_base,schema_config_json FROM tenants ORDER BY branch_code')]
                vectors=[dict(x) for x in await c.fetch('SELECT id,branch_code,item_type,content,metadata,embedding::text AS embedding FROM tenant_vector_kb ORDER BY id')]
        if {t['branch_code'] for t in tenants}!={'TST_01','TST_02','TST_03'}:
            raise RuntimeError('Tenant inventory changed; review scope before applying')
        if any(decode(g['metadata']).get('scope_version')==SCOPE_VERSION for g in globals_):
            assert all(global_scope_error(g) is None for g in globals_)
            assert all(not validate_kb(decode(t['knowledge_base']))[1] for t in tenants)
            assert all(parse_stored_kb(t['knowledge_base'])['knowledge_items'] for t in tenants)
            assert all(v['item_type']=='ddl' and not global_scope_error({'content':v['content']}) for v in vectors if v['branch_code']=='GLOBAL')
            print(json.dumps({'already_applied':True,'changes':0,'scope_version':SCOPE_VERSION}));return
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        path=ROOT/'output'/f'kb-scope-{stamp}-{"apply" if apply else "preview"}.json'
        backup={'scope_version':SCOPE_VERSION,'scope':'local core metadata changes only','globals':globals_,'tenants':tenants,'vectors':vectors}
        path.write_text(json.dumps(backup,ensure_ascii=False,indent=2,default=str),encoding='utf8')
        schemas={};codes={}
        for t in tenants:
            branch=t['branch_code'];tenant=await resolve_tenant(core,branch);pool=await manager.get_pool(tenant)
            async with asyncio.timeout(15):
                async with pool.acquire() as c:
                    async with c.transaction(readonly=True):
                        await c.execute('SELECT set_config($1,$2,true)','statement_timeout','8000')
                        assert await c.fetchval('SELECT current_setting($1)','transaction_read_only')=='on'
                        rows=await c.fetch("SELECT c.relname,a.attname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid WHERE n.nspname=$1 AND a.attnum>0 AND NOT a.attisdropped AND c.relkind::text=ANY($2::text[]) ORDER BY c.relname,a.attnum",'public',['r','p','v','m','f'])
                        if any(x['relname']=='glbm_cabang' for x in rows):codes[branch]={str(x['kode']).strip() for x in await c.fetch('SELECT DISTINCT kode FROM glbm_cabang')}
            tables={}
            for x in rows:tables.setdefault(x['relname'],[]).append(x['attname'])
            schemas[branch]=tables
        sources={}
        for g in globals_:
            m=re.match(r'^Table\s+(.+?)\s+columns:',g['content'] or '',re.I)
            if m:sources.setdefault(m[1].strip(),[]).append(g['id'])
        plan=[];new_tenants={};payloads=[]
        for t in tenants:
            branch=t['branch_code'];tables=schemas[branch];cols={n:set(v) for n,v in tables.items()}
            raw=deepcopy(decode(t['knowledge_base']));kb=parse_stored_kb(raw)
            items={i['id']:deepcopy(i) for i in kb['knowledge_items']}
            for table,names in tables.items():
                content=f'Table {table} columns: '+', '.join(names)
                key='schema:'+table
                items[key]={'id':key,'kind':'text','content':content,'question':None,'sql_example':None,
                    'metadata':{'kb_scope':'tenant','branch_code':branch,'scope_version':SCOPE_VERSION,
                    'category':'schema','source_global_ids':sources.get(table,[]),'captured_at':stamp,
                    'source':'actual pg_catalog via tenant_pool READ ONLY','kb_review':{'category':'metadata','physical_validation_scope':branch,'business_authority_approved':False}}}
            excluded=[]
            for g in globals_:
                if g['id'] in set(LEGACY_GENERAL.values()) or re.match(r'^Table\s+.+?\s+columns:',g['content'] or '',re.I):continue
                meta=decode(g['metadata'])
                if meta.get('kb_review',{}).get('category')=='archived':excluded.append({'id':g['id'],'reason':'archived_non_business_artifact'});continue
                if not item_applies(g,cols):excluded.append({'id':g['id'],'reason':'physical_source_not_available'});continue
                if g['id']==9659 and not {'210','211'}<=codes.get(branch,set()):
                    archived=scoped_item(g,branch)
                    archived['metadata']['kb_review'].update(category='archived',reason='example_branch_codes_not_present')
                    items[archived['id']]=archived
                    excluded.append({'id':g['id'],'reason':'example_branch_codes_not_present; retained as inactive tenant example'});continue
                item=scoped_item(g,branch)
                if g['id']==9646:
                    item['content']='penjualan tunai maps to definisi pembiayaan yang memerlukan mapping resmi cabang. Kode bank kosong tidak membuktikan tunai. Jangan menebak arti kode pembayaran dari korelasi data.'
                if g['id'] in {1,9650}:
                    item['content']=item['content'].replace('TST_01 lokal',branch)
                items[item['id']]=item
            for rule in ambil_semua_aturan_thesaurus():
                if not item_applies(rule,cols):continue
                key='domain:'+rule['category']
                items[key]={'id':key,'kind':'text','content':rule['content'],'question':None,'sql_example':None,
                    'metadata':{'kb_scope':'tenant','branch_code':branch,'scope_version':SCOPE_VERSION,
                    'category':'domain_thesaurus','tables':rule['tables'],'source':'automotive_thesaurus, physical compatibility checked',
                    'kb_review':{'category':'domain_guidance','physical_validation_scope':branch,'business_authority_approved':False}}}
            if branch=='TST_03':
                for key,text in {
                    'jasa':'Observasi audit TST_03 2026-10-07: tiga faktur non-batal memiliki total_jasa header berbeda dari SUM subtotal detail jenis3. Header dan detail adalah sumber berbeda; sebutkan sumber yang dipakai, jangan mengganti sumber pada lanjutan atau mengklaim keduanya selalu sama. Penyebab bisnis belum disahkan.',
                    'purchase':'Observasi audit TST_03 2026-10-07: hpunit pada sebagian pembelian valid berbeda dari hpdpp+hpppn. Gunakan nilai tersimpan sesuai metrik yang diminta, bukan rumus pengganti. Penyebab biaya/pajak belum disahkan.',
                    'payment':'Observasi audit TST_03 2026-10-07: jenispenjualan mempunyai kode2selain0dan1. Mapping pembayaran resmi belum disahkan; jangan menganggap bank kosong tunai atau memaksakan hanya dua kategori.',
                    'joins':'Observasi audit TST_03 2026-10-07: norangka tidak unik di master kendaraan; JOIN penjualan/pembelian/WO ke master dapat memiliki beberapa pasangan. Agregasi nominal harus menjaga grain fakta; jangan memilih satu tipe arbitrer bila mapping kendaraan ambigu.'}.items():
                    iid='audit:'+key
                    items[iid]={'id':iid,'kind':'text','content':text,'question':None,'sql_example':None,
                        'metadata':{'kb_scope':'tenant','branch_code':branch,'scope_version':SCOPE_VERSION,
                        'source':'output/kb-tst02-tst03-audit.json','captured_at':stamp,
                        'kb_review':{'category':'observation','physical_validation_scope':branch,'business_authority_approved':False}}}
            raw['knowledge_items']=list(items.values())
            clean,errors=validate_kb(raw)
            if errors:raise RuntimeError('Tenant KB validation failed: '+str(errors[:3]))
            for key in ['tabel_diizinkan','tabel_dilarang','kolom_dikecualikan']:
                assert clean[key]==kb[key]
            new_tenants[branch]=raw
            plan.append({'branch':branch,'physical_tables':len(tables),'items':len(items),'excluded':excluded,
                         'old_kb_unchanged_except_knowledge_items':all(raw.get(k)==v for k,v in decode(t['knowledge_base']).items() if k!='knowledge_items')})
            for item in items.values():
                if item['metadata'].get('kb_review',{}).get('category')=='archived':continue
                meta=item['metadata'];content=item.get('sql_example') or item['content']
                typ='sql_example' if item['kind']=='example' else 'domain_thesaurus' if meta.get('category')=='domain_thesaurus' else 'ddl'
                payloads.append({'branch':branch,'type':typ,'content':content,'metadata':{**meta,'question':item.get('question'),'tenant_item_id':item['id']}})
        globals_new=global_policy_rows()
        for g in globals_new:
            payloads.append({'branch':'GLOBAL','type':'ddl','content':g['content'],'metadata':g['metadata']})
        manifest={'scope_version':SCOPE_VERSION,'backup':str(path),'applied':apply,'global_old':len(globals_),
                  'global_new':len(globals_new),'tenant_plan':plan,'vector_payloads':len(payloads),'mutates_only':'local core 5433; tenant databases read-only'}
        manifest['branch_codes_evidence']={b:sorted(v) for b,v in codes.items()}
        out=ROOT/'output'/f'kb-scope-plan-{stamp}.json';out.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(manifest,ensure_ascii=True),flush=True)
        if not apply:return
        for p in payloads:
            question=p['metadata'].get('question')
            p['embedding_text']=f'Question: {question}\nSQL: {p["content"]}' if p['type']=='sql_example' and question else p['content']
        cache={v['content']:v['embedding'] for v in vectors if v['embedding'] and not decode(v['metadata']).get('question')}
        texts=list(dict.fromkeys(p['embedding_text'] for p in payloads if p['embedding_text'] not in cache))
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        model=_get_local_model()
        for start in range(0,len(texts),64):
            chunk=texts[start:start+64];embeddings=await asyncio.to_thread(lambda:model.encode(chunk,batch_size=64).tolist())
            for text,vec in zip(chunk,embeddings):cache[text]=str(vec)
            print(json.dumps({'embedding_local_complete':min(start+64,len(texts)),'embedding_local_total':len(texts)}),flush=True)
        async with core.acquire() as c:
            async with c.transaction():
                locked=[dict(x) for x in await c.fetch('SELECT * FROM global_knowledge_base ORDER BY id FOR UPDATE')]
                if digest(locked)!=digest(globals_):raise RuntimeError('Global KB changed after preview; transaction cancelled')
                for t in tenants:
                    current=await c.fetchval('SELECT knowledge_base FROM tenants WHERE branch_code=$1 FOR UPDATE',t['branch_code'])
                    if digest(decode(current))!=digest(decode(t['knowledge_base'])):raise RuntimeError('Tenant KB changed after preview')
                    await c.execute('UPDATE tenants SET knowledge_base=$2::jsonb,updated_at=CURRENT_TIMESTAMP WHERE branch_code=$1',t['branch_code'],json.dumps(new_tenants[t['branch_code']],ensure_ascii=False))
                kept=[]
                for g in globals_new:
                    gid=LEGACY_GENERAL.get(g['metadata']['policy_key'])
                    args=(g['kind'],g['content'],g['external_id'],json.dumps(g['metadata']))
                    if gid:
                        await c.execute('UPDATE global_knowledge_base SET kind=$1,content=$2,external_id=$3,metadata=$4::jsonb,question=NULL,sql_example=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=$5',*args,gid)
                    else:gid=await c.fetchval('INSERT INTO global_knowledge_base(kind,content,external_id,metadata) VALUES($1,$2,$3,$4::jsonb) RETURNING id',*args)
                    kept.append(gid)
                await c.execute('DELETE FROM global_knowledge_base WHERE NOT(id=ANY($1::int[]))',kept)
                insert='INSERT INTO tenant_vector_kb(branch_code,item_type,content,embedding,metadata) VALUES($1,$2,$3,$4::vector,$5::jsonb) ON CONFLICT(branch_code,item_type,md5(content)) DO UPDATE SET metadata=EXCLUDED.metadata,embedding=EXCLUDED.embedding,updated_at=CURRENT_TIMESTAMP'
                branch_payloads=[p for p in payloads if p['branch']!='GLOBAL']
                await c.executemany(insert,[(p['branch'],p['type'],p['content'],cache[p['embedding_text']],json.dumps(p['metadata'])) for p in branch_payloads])
                await c.execute('DELETE FROM tenant_vector_kb WHERE branch_code=$1','GLOBAL')
                await c.executemany(insert,[(p['branch'],p['type'],p['content'],cache[p['embedding_text']],json.dumps(p['metadata'])) for p in payloads if p['branch']=='GLOBAL'])
                for branch in new_tenants:
                    await c.execute("UPDATE tenant_vector_kb SET metadata=COALESCE(metadata,'{}'::jsonb)||$2::jsonb WHERE branch_code=$1",branch,json.dumps({'kb_scope':'tenant','branch_code':branch}))
        print(json.dumps({'applied':True,'backup':str(path),'manifest':str(out),'scope_version':SCOPE_VERSION}),flush=True)
    finally:await manager.close_all();await close_core_pool()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply-local',action='store_true')
    asyncio.run(run(parser.parse_args().apply_local))
