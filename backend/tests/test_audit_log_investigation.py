from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_platform_admin


@pytest.fixture
def audit_client(monkeypatch):
    pool=MagicMock(fetchval=AsyncMock(return_value=1),fetch=AsyncMock(return_value=[]),fetchrow=AsyncMock(return_value=None))
    monkeypatch.setattr('app.routers.admin.audit_logs.get_core_pool',AsyncMock(return_value=pool))
    app.dependency_overrides[require_platform_admin]=lambda:{'role':'admin','user_id':1}
    try: yield TestClient(app),pool
    finally: app.dependency_overrides.pop(require_platform_admin,None)


@pytest.mark.parametrize('status,metadata,expected',[
    ('success',{},'success'),('failed',{},'error'),('partial',{},'partial'),
    ('success',{'failure':{'code':'partial_result'}},'partial'),
    ('error',{'trace':{'failure':{'code':'partial_result'}}},'partial'),
    ('rejected',{},'rejected'),('old_value',{},'other')])
def test_status_uses_same_meaning_as_dashboard(status,metadata,expected):
    from app.services.audit_reporting import audit_result_status
    assert audit_result_status(status,metadata)==expected


def test_canonical_filter_is_bound_and_legacy_status_retained(audit_client):
    client,pool=audit_client
    response=client.get('/admin/audit-logs?result_status=partial&provider=Bynara')
    assert response.status_code==200
    sql,*args=pool.fetchval.call_args.args
    assert args==[['partial'],['%Bynara%']]
    assert "(al.hasil) = ANY($1::text[])" in sql  # kolom `hasil` nyata, bukan CASE atas JSON
    assert "'{failure,code}'" not in sql and "status IN ('error','failed')" not in sql
    assert "= ANY($1::text[])" in sql and "ILIKE ANY($2::text[])" in sql
    assert "al.provider ILIKE ANY($2::text[])" in sql
    assert "Bynara" not in sql
    assert client.get('/admin/audit-logs?status=failed').status_code==200
    assert pool.fetchval.call_args.args[1:]==(['failed'],)
    assert client.get('/admin/audit-logs?result_status=unknown').status_code==422


def test_multiple_filter_values_use_or_within_each_bound_filter(audit_client):
    client,pool=audit_client
    response=client.get('/admin/audit-logs?status=failed&status=success&result_status=partial&result_status=error&category=admin&category=data_query&provider=groq&provider=OpenAI')
    assert response.status_code==200
    sql,*args=pool.fetchval.call_args.args
    assert 'al.status = ANY($1::text[])' in sql
    assert "(al.hasil) = ANY($2::text[])" in sql and "CASE" not in sql
    assert "al.kategori = ANY($3::text[])" in sql
    assert "al.provider ILIKE ANY($4::text[])" in sql and "ai_json_filter" not in sql.split("WHERE")[1]
    assert args==[['failed','success'],['partial','error'],['admin','data_query'],['%groq%','%OpenAI%']]
    assert client.get('/admin/audit-logs?result_status=partial&result_status=unknown').status_code==422


def test_rows_keep_raw_status_and_add_canonical_status(audit_client):
    client,pool=audit_client
    pool.fetch.return_value=[{'id':1,'status':'success','ai_json_filter':'{"failure":{"code":"partial_result"}}'}]
    row=client.get('/admin/audit-logs').json()['data'][0]
    assert row['status']=='success' and row['result_status']=='partial'


def test_options_include_historical_providers_without_tenant_access(audit_client):
    client,pool=audit_client
    pool.fetch.side_effect=[
        [{'branch_code':'TST_01','branch_name':'Test','company_code':'C'}],
        [{'code':'C','name':'Company'}],
        [{'value':'Bynara'},{'value':'retired-provider'}],
        [{'value':'data_query'},{'value':'legacy_mode'}]]
    response=client.get('/admin/audit-logs/options')
    assert response.status_code==200
    assert response.json()['providers']==['Bynara','retired-provider']
    assert response.json()['categories']==['data_query','legacy_mode']
    assert response.json()['branch_options'][0]['branch_code']=='TST_01'


def test_direct_detail_parameterized_not_found_and_legacy_json(audit_client):
    client,pool=audit_client
    assert client.get('/admin/audit-logs/789').status_code==404
    assert pool.fetchrow.call_args.args[1:]==(789,)
    assert 'al.id = $1' in pool.fetchrow.call_args.args[0]
    pool.fetchrow.return_value={'id':789,'status':'failed','generated_sql':'SELECT 1','ai_json_filter':'bad json'}
    response=client.get('/admin/audit-logs/789')
    assert response.status_code==200 and response.json()['result_status']=='error'
    assert response.json()['generated_sql']=='SELECT 1'
    assert client.get('/admin/audit-logs/0').status_code==422


def test_period_and_dates_are_validated_without_replacing_legacy_ranges(audit_client):
    client,pool=audit_client
    assert client.get('/admin/audit-logs?period=custom&date_from=2024-02-28&date_to=2024-02-29').status_code==200
    args=pool.fetchval.call_args.args[1:]
    assert args[0].date().isoformat()=='2024-02-27'
    assert args[1].isoformat().startswith('2024-02-29T17:00')
    assert client.get('/admin/audit-logs?period=custom&date_from=2024-03-01&date_to=2024-02-29').status_code==400
    assert client.get('/admin/audit-logs?period=month&date_from=2024-01-01').status_code==400
    assert client.get('/admin/audit-logs?period=custom&date_from=9999-12-31&date_to=9999-12-31').status_code==400
    assert client.get('/admin/audit-logs?date_from=2024-02-29').status_code==200


def test_new_endpoints_do_not_allow_unauthenticated_access():
    client=TestClient(app)
    for path in ('/admin/audit-logs/options','/admin/audit-logs/1'):
        assert client.get(path).status_code in (401,403)


def test_longest_duration_keeps_unknown_duration_after_measured_rows(audit_client):
    client,pool=audit_client
    assert client.get('/admin/audit-logs?sort_by=execution_time_ms&sort_dir=desc').status_code==200
    assert 'ORDER BY al.execution_time_ms DESC NULLS LAST, al.id DESC' in pool.fetch.call_args.args[0]


def test_sumber_bawaan_pengguna_menyaring_kelas(audit_client):
    from app.services.audit_kelas import ekspresi_kelas_sql
    client,pool=audit_client
    assert client.get('/admin/audit-logs').status_code==200
    sql,*args=pool.fetchval.call_args.args
    assert f"{ekspresi_kelas_sql('al')} = 'pengguna'" in sql and args==[]
    assert client.get('/admin/audit-logs?sumber=uji').status_code==200
    assert f"{ekspresi_kelas_sql('al')} = 'uji'" in pool.fetchval.call_args.args[0]
    assert client.get('/admin/audit-logs?sumber=semua').status_code==200
    assert ekspresi_kelas_sql('al') not in pool.fetchval.call_args.args[0]


def test_kategori_eksplisit_mengabaikan_sumber(audit_client):
    from app.services.audit_kelas import ekspresi_kelas_sql
    client,pool=audit_client
    assert client.get('/admin/audit-logs?category=golden_set_eval&sumber=pengguna').status_code==200
    sql,*args=pool.fetchval.call_args.args
    assert ekspresi_kelas_sql('al') not in sql and args==[['golden_set_eval']]


def test_sumber_tidak_valid_422(audit_client):
    client,pool=audit_client
    pool.fetchval.reset_mock()
    assert client.get('/admin/audit-logs?sumber=admin').status_code==422
    assert client.get("/admin/audit-logs?sumber=x'--").status_code==422
    pool.fetchval.assert_not_called()


def test_options_bagian_cabang_tidak_memindai_audit_logs(audit_client):
    # Tab LLM/SQL/Tindakan Admin hanya butuh perusahaan dan cabang; dua DISTINCT JSON atas seluruh audit_logs dilewati.
    client,pool=audit_client
    pool.fetch.side_effect=[
        [{'branch_code':'TST_01','branch_name':'Test','company_code':'C'}],
        [{'code':'C','name':'Company'}]]
    response=client.get('/admin/audit-logs/options?bagian=cabang')
    assert response.status_code==200
    assert pool.fetch.await_count==2
    assert all('audit_logs' not in call.args[0] for call in pool.fetch.await_args_list)
    body=response.json()
    assert body['providers']==[] and body['categories']==[]
    assert body['branch_options'][0]['branch_code']=='TST_01' and body['company_options'][0]['code']=='C'


def test_options_bawaan_tetap_lengkap_dan_bagian_tidak_dikenal_ditolak(audit_client):
    client,pool=audit_client
    assert client.get('/admin/audit-logs/options?bagian=semua').status_code==200
    assert pool.fetch.await_count==4
    for nilai in ('x','CABANG',''):
        assert client.get(f'/admin/audit-logs/options?bagian={nilai}').status_code==422


def _pool_opsi():
    # Daftar opsi dibaca dari kolom nyata: `DISTINCT provider` dan `DISTINCT kategori` (tanpa membuka JSON).
    pool=MagicMock()
    pool.fetch=AsyncMock(side_effect=lambda sql,*a:
        [{'value':'Bynara'}] if "DISTINCT provider" in sql else
        [{'value':'data_query'}] if "DISTINCT kategori" in sql else
        [{'code':'C','name':'Company','branch_code':'B'}])
    return pool


def _jumlah_pindai(pool):
    return sum('audit_logs' in call.args[0] for call in pool.fetch.await_args_list)


def test_provider_dan_kategori_disimpan_sementara_cabang_selalu_baru(monkeypatch):
    import asyncio
    from app.services import audit_log_data as svc
    sekarang=[1000.0]
    monkeypatch.setattr(svc,'_sekarang',lambda:sekarang[0])
    pool=_pool_opsi()
    pertama=asyncio.run(svc.opsi_log(pool))
    assert pertama['providers']==['Bynara'] and pertama['categories']==['data_query']
    assert _jumlah_pindai(pool)==2
    sekarang[0]+=svc.OPSI_CACHE_DETIK-1
    kedua=asyncio.run(svc.opsi_log(pool))
    assert kedua==pertama and _jumlah_pindai(pool)==2          # dari cache
    assert pool.fetch.await_count==6                            # 4 dari panggilan pertama + cabang dan perusahaan lagi
    sekarang[0]+=2
    asyncio.run(svc.opsi_log(pool))
    assert _jumlah_pindai(pool)==4                              # kedaluwarsa -> pindai ulang


def test_cache_opsi_terikat_pada_pool_dan_bagian_cabang_tidak_mengisinya(monkeypatch):
    import asyncio
    from app.services import audit_log_data as svc
    monkeypatch.setattr(svc,'_sekarang',lambda:5000.0)
    pool_a,pool_b=_pool_opsi(),_pool_opsi()
    asyncio.run(svc.opsi_log(pool_a,'cabang'))
    assert _jumlah_pindai(pool_a)==0
    asyncio.run(svc.opsi_log(pool_a))
    asyncio.run(svc.opsi_log(pool_b))                                   # pool lain tidak memakai isi cache pool_a
    assert _jumlah_pindai(pool_a)==2 and _jumlah_pindai(pool_b)==2


def test_detail_tidak_membocorkan_kolom_turunan_kategori_log(audit_client):
    # `SELECT al.*` ikut membawa kolom turunan migrasi 055 dan enam kolom kepala 057; bentuk respons detail tidak
    # boleh berubah karenanya. `jalur_jawaban` tetap ada: `public_audit` selalu mengisinya dari JSON.
    client,pool=audit_client
    kepala={'kategori':'data_query','kelas':'pengguna','provider':'openai','model':'gpt-x','jalur_jawaban':'vanna','hasil':'success'}
    pool.fetchrow.side_effect=[{'id':5,'status':'success','ai_json_filter':{'jalur_jawaban':'vanna'},'kategori_log':'data_query','log_category':'data_query',**kepala},None]
    body=client.get('/admin/audit-logs/5').json()
    assert body['id']==5 and body['log_category']=='data_query'
    assert 'kategori_log' not in body
    for kolom in ('kategori','kelas','provider','model','hasil'):
        assert kolom not in body, kolom
    assert body['jalur_jawaban']=='vanna' and body['result_status']=='success'


def test_opsi_provider_dan_kategori_tidak_membuka_json():
    import asyncio
    from app.services import audit_log_data as svc
    svc._cache_opsi.clear()
    pool=_pool_opsi()
    asyncio.run(svc.opsi_log(pool))
    sql=[c.args[0] for c in pool.fetch.await_args_list if 'DISTINCT' in c.args[0]]
    assert len(sql)==2 and all('ai_json_filter' not in s for s in sql)
    assert any('provider' in s and "<> ''" in s for s in sql)    # provider kosong tetap tidak jadi opsi
    svc._cache_opsi.clear()
