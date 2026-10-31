"""KB scope policy: portable rules globally, physical mappings per tenant."""
from app.services.database_source import current_dialect,current_source
import re
from copy import deepcopy
import sqlglot
from sqlglot import exp

SCOPE_VERSION = '2026-10-07-kb-scope-v1'
GLOBAL_POLICIES = {
    'schema': 'Gunakan skema efektif cabang yang sedang dipilih. Nama tabel, kolom dan hubungan data harus berasal dari KB atau skema cabang, bukan tebakan.',
    'clarification': 'Jika makna metrik, sumber, periode atau dimensi belum dapat ditentukan dari pertanyaan dan konteks, ajukan satu klarifikasi spesifik. Kegagalan teknis tidak disamarkan sebagai ambiguitas.',
    'intent': 'Jawab seluruh bagian permintaan: domain, metrik, periode per domain, dimensi, pengecualian, ranking dan jumlah. Perintah lanjutan hanya mengubah bagian yang disebut; topik baru tidak membawa filter lama.',
    'metric': 'Bedakan kunjungan, faktur, transaksi, kuantitas, nilai bruto, nilai sebelum pajak dan komponen nilai. Definisi sumber dan kode bisnis mengikuti KB tenant; jangan menukar ukuran agar query berhasil.',
    'joins': 'Equality kolom bukan bukti hubungan satu-ke-satu. Jaga grain dan identitas fakta, periksa kunci komposit dan pasangan yang hilang atau ganda sebelum JOIN dan agregasi nominal.',
    'period': 'Gunakan tanggal sumber yang ditetapkan untuk metrik, rentang awal inklusif dan akhir eksklusif. Pengelompokan bulanan tidak mengubah periode atau dasar tanggal. Scope domain yang eksplisit berbeda tetap dipertahankan.',
    'result': 'Bedakan tidak ada baris, NULL, transaksi bernilai nol dan kalender buatan bernilai nol. Ringkasan sampel atau hasil terpotong tidak mewakili seluruh data. Hasil parsial menyebut bagian yang belum terjawab.',
    'security': 'Pertanyaan data menghasilkan SQL dari AI yang dikonfigurasi. SQL harus lolos verifier dan dieksekusi read-only dalam batas akses, waktu dan baris yang berlaku. Contoh SQL dalam KB bukan izin replay otomatis.',
    'evidence': 'Definisi, kebijakan dan observasi historis mempunyai jenis bukti berbeda. Sebutkan sumber, scope dan tanggal bukti. Korelasi data tidak mengesahkan mapping kode atau kebijakan akuntansi; angka historis bukan hasil query terkini.',
    'terminology': 'Hutang berarti accounts payable dan piutang berarti accounts receivable. Sumber saldo, populasi transaksi serta tanggal cut-off mengikuti definisi tenant.',
}

def tenant_specific_item(content, *, kind='text', sql_example=None):
    text=re.sub(r'https?://\S+','',str(content or ''))
    return bool(kind=='example' or sql_example or re.match(r'\s*Table\s+.+?\s+columns:',text,re.I)
                or re.search(r'\b(?:glbm|glbt|untt|untm|srvt|srvm|acctt|acctm|vw|srv_vw)_[A-Za-z0-9_]+\b',text,re.I)
                or re.search(r'\b(?:hpunit|hpdpp|hpppn|hjakhir|hjdpp|total_jasa|total_parts|grandtotal|jenispenjualan|kode_bank|nama_tasklist|stockawal)\b',text,re.I)
                or re.search(r'\bSELECT\b[\s\S]*?\bFROM\b|\bCREATE\s+(?:TABLE|VIEW)\b',text,re.I)
                or any(col.lower() not in {'md','py','sql','xlsx','csv'} for _,col in re.findall(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b',text)))

def global_scope_error(row):
    meta=row.get('metadata') or {}
    if isinstance(meta,str):
        import json
        try:meta=json.loads(meta)
        except (ValueError,TypeError):return 'Metadata scope KB Global tidak valid.'
    if (meta.get('kb_scope')=='tenant' or meta.get('branch_code') not in {None,'GLOBAL'}
            or row.get('branch_code') not in {None,'GLOBAL'}):
        return 'Dokumen dengan scope cabang harus disimpan pada KB tenant tersebut.'
    if tenant_specific_item(row.get('content'),kind=row.get('kind','text'),sql_example=row.get('sql_example')):
        return 'Skema, mapping tabel/kolom dan contoh SQL harus disimpan pada KB tenant yang sesuai.'
    return None

def global_policy_rows():
    return [{'kind':'text','content':text,'question':None,'sql_example':None,
             'external_id':'manual_scope_global_'+key,
             'metadata':{'kb_scope':'global','scope_version':SCOPE_VERSION,'policy_key':key,
                         'kb_review':{'category':'policy','business_authority_approved':False}}}
            for key,text in GLOBAL_POLICIES.items()]

def item_applies(row, columns):
    """Physical compatibility only; it does not approve business semantics."""
    text=str(row.get('content') or '')
    if row.get('sql_example'):
        if not example_engine_applies(row):return False
        try:
            tree=sqlglot.parse_one(row['sql_example'],read=current_dialect())
            if not isinstance(tree,(exp.Select,exp.Union)):return False
            ctes={c.alias_or_name for c in tree.find_all(exp.CTE)}
            tables={t.name for t in tree.find_all(exp.Table) if t.name not in ctes
                    and t.db not in {'pg_catalog','information_schema'}}
            if tables-set(columns):return False
        except Exception:return False
    for table,col in re.findall(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b',text):
        if table in columns and col not in columns[table]:return False
    for table in re.findall(r'\b(?:glbm|glbt|untt|untm|srvt|srvm|acctt|acctm|vw|srv_vw)_[A-Za-z0-9_]+\b',text,re.I):
        if table not in columns:return False
    return True


def example_engine_applies(row):
    metadata=row.get('metadata') or {}
    if isinstance(metadata,str):
        import json
        try:metadata=json.loads(metadata)
        except ValueError:return False
    engine=metadata.get('db_engine',row.get('db_engine','postgresql'))
    return engine==current_source().db_engine

def scoped_item(row, branch):
    item={k:deepcopy(row.get(k)) for k in ['kind','content','question','sql_example']}
    item['id']=str(row['id']);meta=deepcopy(row.get('metadata') or {})
    if isinstance(meta,str):
        import json
        meta=json.loads(meta)
    meta.update(kb_scope='tenant',branch_code=branch,scope_version=SCOPE_VERSION,source_global_id=row['id'])
    review=meta.setdefault('kb_review',{})
    review.update(physical_validation_scope=branch,business_authority_approved=False)
    item['metadata']=meta
    return item
