import asyncio
import pytest
from app.services.eval_runner import verifikasi_sql_harapan
from app.services.schema_mapper import dapatkan_peta_database_tenant


def test_eval_rejects_schema_from_previous_source():
    tenant={'db_engine':'mysql','db_name':'fixture','source_revision':2,
        'schema_config_json':{'tables':{'sales':{'columns':[{'name':'id'}]}}},'knowledge_base':{}}
    with pytest.raises(ValueError):verifikasi_sql_harapan(tenant,'SELECT id FROM sales')


def test_schema_map_requires_source_evidence_instead_of_static_fallback():
    with pytest.raises(ValueError):asyncio.run(dapatkan_peta_database_tenant(None,'missing-source'))


def test_schema_map_same_database_name_does_not_share_tenant_objects():
    async def run():
        first=await dapatkan_peta_database_tenant(None,'same',schema_config={'tables':{'untt_sales':{}}})
        second=await dapatkan_peta_database_tenant(None,'same',schema_config={'tables':{'srvt_wo':{},'srvt_detail':{}}})
        assert first['total_tables']==1 and second['total_tables']==2
    asyncio.run(run())


def test_dashboard_rejects_schema_from_previous_source(monkeypatch):
    from app.routers import dashboard
    from fastapi import HTTPException
    async def core():return object()
    async def tenant(*args):return {'db_engine':'sqlserver','db_name':'new_source','source_revision':2,
        'schema_config_json':{'tables':{'sales':{'columns':[{'name':'id'}]}}}}
    class Manager:
        async def get_pool(self,*args):return object()
    monkeypatch.setattr(dashboard,'get_core_pool',core)
    monkeypatch.setattr(dashboard,'resolve_tenant',tenant)
    monkeypatch.setattr(dashboard,'get_tenant_pool_manager',lambda:Manager())
    with pytest.raises(HTTPException) as error:asyncio.run(dashboard._konteks_tenant('FIXTURE',{'user_id':1,'role':'sales_manager'}))
    assert error.value.status_code==409
