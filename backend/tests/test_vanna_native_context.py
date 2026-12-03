import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from vanna.core.storage import Conversation, Message
from vanna.core.user import User
from app.services.vanna_conversation_store import CoreConversationStore, NativeContextConflict, NativeContextUnavailable, BudgetedConversationFilter
from app.services.vanna_request_state import RequestInterpretation, apply_interpretation, inherit_request
from app.services.vanna_context import request_context as _request_context, ranking_context
from app.services.conversation_intent import build_conversation_tool, ConversationResponseArgs
from app.services.previous_result_context import asks_to_explain_result

@pytest.fixture(autouse=True)
def native_source_fixture(monkeypatch):
    # Native orchestration unit tests provide no core DB; source resolution is explicit.
    monkeypatch.setattr('app.services.vanna_engine.resolve_tenant',AsyncMock(return_value={
        'db_connection_id':1,'db_engine':'postgresql','db_name':'fixture','db_schemas':['public'],
        'source_revision':1,'branch_code':'TST_01'}))

def request_context(text,resolved=None):
    return _request_context(text,resolved or text)

@pytest.fixture
def anyio_backend():
    return 'asyncio'


class Pool:
    def __init__(self):
        self.rows={};self.owner=(42,7,'TST_01')
    async def fetchval(self,sql,*args):
        assert '$1' in sql and tuple(args[:3]) == self.owner
        if sql.startswith('SELECT id'):return 42
        key=args[3];row=self.rows.setdefault(key,{'state':{},'transcript':None,'revision':0})
        if row['revision'] != args[5]:return None
        row.update(transcript=json.loads(args[4]),revision=row['revision']+1)
        return row['revision']
    async def fetchrow(self,sql,*args):
        assert tuple(args[:3])==self.owner
        return self.rows.get(args[3])
    async def execute(self,sql,*args):
        assert tuple(args[:3])==self.owner
        if sql.startswith('INSERT'):
            row=self.rows.setdefault(args[3],{'state':{},'transcript':None,'revision':0})
            row['state'].update(json.loads(args[4]))
        return 'DELETE 1'


@pytest.mark.anyio
async def test_store_reloads_official_messages_and_tool_ids_in_new_instance():
    pool=Pool();user=User(id='dms-user-7',username='tester01')
    first=CoreConversationStore(pool,42,7,'TST_01')
    conv=Conversation(id=first.sdk_id,user=user,messages=[Message(role='user',content='penjualan 2024')])
    await first.update_conversation(conv)
    await first.patch_state({'active_request':{'periods':['2024']}})
    other=CoreConversationStore(pool,42,7,'TST_01')
    loaded=await other.get_conversation(other.sdk_id,user)
    assert loaded.messages[0].content=='penjualan 2024'
    assert (await other.load_state())['active_request']['periods']==['2024']
    assert loaded.metadata['_core_revision']==1


@pytest.mark.anyio
async def test_store_rejects_stale_writer_without_overwriting_transcript():
    pool=Pool();store=CoreConversationStore(pool,42,7,'TST_01');user=User(id='dms-user-7',username='x')
    a=Conversation(id=store.sdk_id,user=user);b=Conversation(id=store.sdk_id,user=user)
    await store.update_conversation(a)
    with pytest.raises(NativeContextConflict):await store.update_conversation(b)
    assert store.last_error and pool.rows['main']['revision']==1


@pytest.mark.anyio
@pytest.mark.parametrize('bad_id,bad_user',[('dms:43:main','dms-user-7'),('dms:42:main','dms-user-8')])
async def test_store_rejects_foreign_identity_before_read(bad_id,bad_user):
    pool=SimpleNamespace(fetchval=AsyncMock())
    store=CoreConversationStore(pool,42,7,'TST_01')
    with pytest.raises(PermissionError):await store.get_conversation(bad_id,User(id=bad_user,username='x'))
    pool.fetchval.assert_not_called()


@pytest.mark.anyio
async def test_store_denies_wrong_branch_and_never_falls_back_to_memory():
    pool=SimpleNamespace(fetchval=AsyncMock(return_value=None),fetchrow=AsyncMock())
    store=CoreConversationStore(pool,42,7,'OTHER')
    with pytest.raises(PermissionError):await store.load_state()
    assert pool.fetchval.call_args.args[1:]==(42,7,'OTHER')
    pool.fetchrow.assert_not_called()


@pytest.mark.anyio
async def test_store_missing_table_is_metadata_error_not_fresh_history():
    pool=SimpleNamespace(fetchval=AsyncMock(return_value=42),fetchrow=AsyncMock(side_effect=RuntimeError('secret')))
    store=CoreConversationStore(pool,42,7,'TST_01')
    with pytest.raises(NativeContextUnavailable,match='Penyimpanan'):await store.load_state()
    assert 'secret' not in str(store.last_error)


@pytest.mark.anyio
async def test_domain_streams_do_not_overwrite_main_or_other_domain():
    pool=Pool()
    for stream,period in [('main','2024'),('domain:sub_servis','2023'),('domain:sub_mobil','2025')]:
        store=CoreConversationStore(pool,42,7,'TST_01',stream_key=stream)
        await store.patch_state({'period':period})
    assert len(pool.rows)==3 and pool.rows['main']['state']['period']=='2024'


@pytest.mark.anyio
async def test_prompt_budget_preserves_whole_tool_turn_and_current_message():
    messages=[Message(role='user',content='x'*100),Message(role='assistant',content='old'),
              Message(role='user',content='latest'),Message(role='assistant',content='call'),
              Message(role='tool',content='result',tool_call_id='1')]
    actual=await BudgetedConversationFilter(30).filter_messages(messages)
    assert actual==messages[2:] and actual[-1].tool_call_id=='1'


@pytest.mark.parametrize('text',['masing masing tahun','masing-masing per tahun','hitung terpisah','dihitung terpisah'])
def test_ranking_selection_accepts_equivalent_short_replies(text):
    assert ranking_context(text)['cohort']=='per_period'


@pytest.mark.parametrize('text',['tanpa OTHER','jangan gabungkan sisanya','tidak usah tampilkan OTHER'])
def test_other_negation_is_preserved(text):
    assert ranking_context(text)['include_other'] is False


def test_monthly_display_does_not_erase_ranking_year_or_other():
    original=request_context('10 model terlaris penjualan 2024 vs 2025 setiap tahun dengan OTHER')
    original['ranking']['period_unit']='year'
    spec=inherit_request(request_context('perbulan','10 model terlaris penjualan 2024 vs 2025 per bulan'),original,'perbulan')
    assert spec['ranking']['cohort']=='per_period' and spec['ranking']['period_unit']=='year'
    assert spec['ranking']['include_other'] and spec['periods']==original['periods']


def test_native_tool_interpretation_partial_update_keeps_metric_and_period():
    original=request_context('10 model terlaris penjualan 2024 vs 2025 dengan OTHER')
    updated=apply_interpretation(original,RequestInterpretation(ranking={'cohort':'per_period','period_unit':'year'}))
    assert updated['ranking']['include_other'] and updated['ranking']['cohort']=='per_period'
    assert updated['domains']==original['domains'] and updated['metrics']==original['metrics']


def test_requested_rank_size_is_not_silently_reduced_to_display_cap():
    spec=request_context('1000 model terlaris penjualan 2024')
    updated=apply_interpretation(spec,RequestInterpretation(ranking={'count':1000}))
    assert updated['ranking']['count']==1000 and updated['requested_count']==1000


def test_changing_one_domain_period_keeps_the_other_domain():
    spec=request_context('bandingkan servis 2024 dan penjualan 2024')
    updated=apply_interpretation(spec,RequestInterpretation(domain='servis',periods=['2023']))
    assert updated['domains']['servis']['periods']==['2023']
    assert updated['domains']['penjualan']['periods']==['2024']
    assert updated['comparison_periods']==[]


def test_switching_to_one_year_clears_comparison_without_erasing_ranking():
    spec=request_context('10 model terlaris penjualan 2024 vs 2025 masing masing tahun dengan OTHER')
    updated=apply_interpretation(spec,RequestInterpretation(periods=['2023']))
    assert updated['periods']==['2023'] and updated['comparison_periods']==[]
    assert updated['ranking']==spec['ranking']


def test_new_topic_does_not_inherit_old_ranking_or_year():
    old=request_context('10 model terlaris penjualan 2024 dengan OTHER')
    now=request_context('berapa kunjungan servis seluruh periode')
    assert inherit_request(now,old,now['original_question'])==now


def test_unknown_ranking_cohort_is_ambiguity_and_known_choice_is_not():
    from app.services.vanna_request_state import unresolved_choice
    spec=request_context('10 model terlaris penjualan 2024 vs 2025 dengan OTHER')
    assert 'ranking.cohort' in unresolved_choice(spec,spec['resolved_question'])
    spec['ranking']['cohort']='per_period'
    assert unresolved_choice(spec,spec['resolved_question']) is None


def test_known_metric_from_active_request_does_not_prompt_best_again():
    from app.services.vanna_request_state import unresolved_choice
    spec=request_context('jumlah kunjungan servis 2024')
    assert unresolved_choice(spec,'mekanik terbaik') is None


def test_freeform_pending_reply_is_resolved_by_agent_without_changing_other_slots():
    from app.services.vanna_request_state import apply_pending_choice,unresolved_choice
    spec=request_context('10 model terlaris penjualan 2024 vs 2025 dengan OTHER')
    declared=RequestInterpretation(ranking={'cohort':'per_period','period_unit':'year'})
    assert apply_pending_choice(spec,None,declared)==spec
    updated=apply_pending_choice(spec,{'question':'Dipilih gabungan atau masing-masing tahun?'},declared)
    assert unresolved_choice(updated,'masing masing') is None
    assert updated['periods']==spec['periods'] and updated['ranking']['include_other']


def test_model_cannot_guess_rank_cohort_but_can_resolve_owned_pending_choice():
    from app.services.vanna_request_state import (
        RequestInterpretation, unresolved_choice_for_run,
    )
    q='bandingkan jumlah unit penjualan 2024 vs 2025 per model, ambil 10 teratas'
    spec=request_context(q)
    guessed=RequestInterpretation(ranking={'cohort':'shared'})
    assert unresolved_choice_for_run(spec,q,None,guessed) is not None
    pending={'slot':'ranking.cohort','question':'gabungan atau masing-masing?'}
    replied=RequestInterpretation(ranking={'cohort':'per_period'})
    assert unresolved_choice_for_run(spec,'masing masing',pending,replied) is None


@pytest.mark.anyio
async def test_failure_explanation_uses_safe_evidence_and_zero_sql():
    records=[];attempts=[];executions=[]
    failure={'safe_reason':'SQL gagal pada EXPLAIN, belum dieksekusi.','stage':'sql_check'}
    tool=build_conversation_tool(records,attempts,executions,failure_context=failure)
    result=await tool.execute(None,ConversationResponseArgs(kind='failure_explanation'))
    assert result.success and records[-1]['failure_context']==failure
    assert not attempts and not executions


@pytest.mark.anyio
async def test_unknown_failure_is_not_invented():
    result=await build_conversation_tool([],[],[]).execute(None,ConversationResponseArgs(kind='failure_explanation'))
    assert not result.success


@pytest.mark.parametrize('text',['datanya dari mana?','sumber data ini apa?','kok bisa datanya gini?','bagaimana cara menghitungnya?'])
def test_provenance_and_calculation_questions_are_result_explanations(text):
    assert asks_to_explain_result(text)


@pytest.mark.anyio
async def test_clarification_persists_slot_choices_and_active_request():
    store=SimpleNamespace(patch_state=AsyncMock());spec={'periods':['2024','2025']}
    tool=build_conversation_tool([],[],[],request_spec=spec,conversation_store=store)
    result=await tool.execute(None,ConversationResponseArgs(kind='clarification',
        clarification_question='Ranking dipilih gabungan atau terpisah setiap tahun?',
        missing_information='cohort',clarification_slot='ranking.cohort',clarification_options=['gabungan','masing masing']))
    assert result.success
    state=store.patch_state.call_args.args[0]
    assert state['active_request']==spec and state['pending_clarification']['slot']=='ranking.cohort'


@pytest.mark.anyio
async def test_lease_rejects_parallel_chat_without_replacing_state():
    pool=SimpleNamespace(fetchval=AsyncMock(side_effect=[42,None]),execute=AsyncMock())
    store=CoreConversationStore(pool,42,7,'TST_01')
    with pytest.raises(NativeContextConflict,match='masih memproses'):await store.acquire_lease(330)
    assert pool.fetchval.call_args.args[1:5]==(42,7,'TST_01','main')
    pool.execute.assert_not_called()


@pytest.mark.anyio
async def test_lease_release_requires_its_own_token():
    pool=SimpleNamespace(execute=AsyncMock())
    store=CoreConversationStore(pool,42,7,'TST_01')
    await store.release_lease()
    assert pool.execute.call_args.args[1:]==(42,7,'TST_01','main',store.lease_token)
    assert 'processing_token=$5' in pool.execute.call_args.args[0]


@pytest.mark.anyio
async def test_patch_state_with_expired_or_taken_lease_is_rejected_without_write():
    # Review 3.18: lease habis (atau sudah diambil permintaan lain) -> tulisan ditolak, tidak ada INSERT/upsert.
    pool=SimpleNamespace(fetchval=AsyncMock(side_effect=lambda sql,*a:42 if sql.startswith('SELECT id') else None),
                         execute=AsyncMock())
    store=CoreConversationStore(pool,42,7,'TST_01');store.lease_held=True
    with pytest.raises(NativeContextConflict,match='sudah habis'):await store.patch_state({'active_request':{'x':1}})
    sql,*args=pool.fetchval.call_args.args
    assert sql.startswith('UPDATE') and 'processing_token=$5' in sql and 'processing_until>now()' in sql
    assert tuple(args[:5])==(42,7,'TST_01','main',store.lease_token)
    pool.execute.assert_not_called()


@pytest.mark.anyio
async def test_patch_state_with_live_lease_writes_and_release_returns_to_free_write():
    calls=[]
    async def fetchval(sql,*a):
        calls.append(sql)
        if sql.startswith('SELECT id'):return 42
        if sql.startswith('INSERT'):return a[4]
        return 1
    pool=SimpleNamespace(fetchval=fetchval,execute=AsyncMock())
    store=CoreConversationStore(pool,42,7,'TST_01')
    await store.acquire_lease(330)
    assert store.lease_held
    await store.patch_state({'active_request':{'x':1}})
    assert calls[-1].startswith('UPDATE') and pool.execute.call_count==0
    await store.release_lease()
    assert not store.lease_held
    await store.patch_state({'period':'2024'})
    assert pool.execute.call_args.args[0].startswith('INSERT')


@pytest.mark.anyio
async def test_native_failure_keeps_original_error_when_lease_expired(monkeypatch):
    import app.services.vanna_engine as engine
    store=SimpleNamespace(load_state=AsyncMock(return_value={'source_identity':None}),
                          patch_state=AsyncMock(side_effect=[None,NativeContextConflict('Waktu pemrosesan chat ini sudah habis.')]))
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',AsyncMock(side_effect=RuntimeError('provider mati')))
    monkeypatch.setattr('app.services.database_source.source_metadata',lambda:{})
    with pytest.raises(RuntimeError,match='provider mati'):
        await engine._proses_native_chat(SimpleNamespace(),None,{'user_id':7},'penjualan 2024','TST_01',42,None,store,[])


def test_answered_cohort_can_change_previous_shared_choice():
    old=request_context('10 model terlaris penjualan 2024 vs 2025 gabungan dengan OTHER')
    now=request_context('masing masing per tahun',old['resolved_question']+'; masing masing per tahun')
    assert inherit_request(now,old,'masing masing per tahun')['ranking']['cohort']=='per_period'


@pytest.mark.anyio
async def test_recorded_failure_answer_does_not_require_live_provider(monkeypatch):
    from app.services import vanna_engine as engine
    from vanna.core.storage import Conversation
    failure={'safe_reason':'AI gagal di EXPLAIN. Data belum tersedia.','stage':'sql_check'}
    state={'last_failure':failure,'active_request':{'periods':['2024','2025']}}
    store=SimpleNamespace(load_state=AsyncMock(return_value=state),patch_state=AsyncMock(),
        sdk_id='dms:42:main',sdk_user_id='dms-user-7',get_conversation=AsyncMock(return_value=None),
        update_conversation=AsyncMock())
    monkeypatch.setattr(engine,'_simpan_percakapan_vanna_sdk',AsyncMock(return_value={
        'conversation_kind':'failure_explanation','ringkasan':failure['safe_reason']}))
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',AsyncMock(side_effect=AssertionError('provider must not be needed')))
    response=await engine._proses_native_chat(None,None,{'user_id':7,'username':'tester01'},
        'kenapa error tadi?','TST_01',42,None,store,[])
    assert response['ringkasan']==failure['safe_reason']
    patch=store.patch_state.call_args.args[0]
    assert 'active_request' not in patch and 'last_failure' not in patch
    assert isinstance(store.update_conversation.call_args.args[0],Conversation)


@pytest.mark.anyio
async def test_recorded_partial_failure_explains_the_nested_cause_without_provider(monkeypatch):
    from app.services import vanna_engine as engine
    from app.services.query_failure import failure
    recorded=failure('partial_result','supporting_query','vanna',cause='supporting_query_failed',
        parts=[{'title':'Pemeriksaan tambahan','failure':failure('application_failure','result_metadata','application',
            cause='result_metadata_unavailable',admin_detail={'message':'private driver text'})}])
    state={'last_failure':recorded,'active_request':{'periods':['2024']}}
    store=SimpleNamespace(load_state=AsyncMock(return_value=state),patch_state=AsyncMock(),
        sdk_id='dms:42:main',sdk_user_id='dms-user-7',get_conversation=AsyncMock(return_value=None),
        update_conversation=AsyncMock())
    async def save(*args,**kwargs):
        return {'conversation_kind':'failure_explanation','ringkasan':kwargs['clarification']['message']}
    monkeypatch.setattr(engine,'_simpan_percakapan_vanna_sdk',save)
    provider=AsyncMock(side_effect=AssertionError('provider must not be needed'))
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',provider)
    response=await engine._proses_native_chat(None,None,{'user_id':7,'username':'tester01'},
        'kenapa pemeriksaan tadi gagal?','TST_01',42,None,store,[])
    assert 'Pemeriksaan tambahan' in response['ringkasan'] and 'kolom' in response['ringkasan']
    assert 'private' not in response['ringkasan']
    provider.assert_not_awaited()


@pytest.mark.anyio
async def test_ai_declared_explanation_restores_active_request_and_keeps_verified_extra_evidence(monkeypatch):
    from copy import deepcopy
    from app.services import vanna_engine as engine
    active={'periods':['2024','2025'],'dimensions':['model']}
    pending={'slot':'ranking.cohort'}
    current={'active_request':deepcopy(active),'pending_clarification':pending}
    async def load():return deepcopy(current)
    async def patch(value):current.update(deepcopy(value))
    store=SimpleNamespace(load_state=load,patch_state=patch,last_error=None)
    evidence={'query_id':12,'tabs':[{'id':'result_0','additional_evidence':[{'sql':'SELECT aktif FROM model'}]}]}
    async def answer(*args,**kwargs):
        current['active_request']={'periods':[],'dimensions':['status']}
        current['pending_clarification']=None
        return {'source':'conversational','conversation_kind':'result_explanation',
                'ringkasan':'Status belum dapat disimpulkan dari transaksi.', 'result_context':evidence}
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',answer)
    await engine._proses_native_chat(None,None,{'user_id':7,'username':'tester01'},
        'Aktivitasnya gimana menurut hasil tadi?','TST_01',42,None,store,[])
    assert current['active_request']==active
    assert current['pending_clarification']==pending
    assert current['successful_result']==evidence


@pytest.mark.anyio
async def test_failed_request_preserves_active_scope_and_success_evidence(monkeypatch):
    from app.services import vanna_engine as engine
    state={'active_request':{'periods':['2024']},'successful_result':{'query_id':1},
           'pending_clarification':{'question':'Gabungan atau masing masing?'}}
    store=SimpleNamespace(load_state=AsyncMock(return_value=state),patch_state=AsyncMock())
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',AsyncMock(side_effect=TimeoutError('timeout')))
    with pytest.raises(TimeoutError):
        await engine._proses_native_chat(None,None,{'user_id':7,'username':'tester01'},
            'perbulan','TST_01',42,None,store,[])
    patch=store.patch_state.call_args.args[0]
    assert patch['last_failure']['code']=='application_failure'  # untyped legacy TimeoutError has no proven stage
    assert 'successful_result' not in patch and 'active_request' not in patch
    assert 'pending_clarification' not in patch


@pytest.mark.anyio
@pytest.mark.parametrize('kind',['greeting','thanks','help'])
async def test_social_response_keeps_pending_choice_and_active_request(monkeypatch,kind):
    from app.services import vanna_engine as engine
    frame={'periods':['2024','2025']};pending={'question':'Gabungan atau per tahun?'}
    from app.services.database_source import source_fingerprint
    fingerprint=source_fingerprint({'db_connection_id':1,'db_engine':'postgresql','db_name':'fixture',
        'db_schemas':['public'],'source_revision':1,'branch_code':'TST_01'})
    store=SimpleNamespace(load_state=AsyncMock(return_value={'active_request':frame,'pending_clarification':pending,
        'source_identity':{'fingerprint':fingerprint}}),
        patch_state=AsyncMock(),sdk_id='dms:42:main',sdk_user_id='dms-user-7',
        get_conversation=AsyncMock(return_value=None),update_conversation=AsyncMock())
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',AsyncMock(return_value={
        'conversation_kind':kind,'ringkasan':'Halo','request_context':{'wrong':'help request'}}))
    await engine._proses_native_chat(None,None,{'user_id':7,'username':'tester01'},
        'halo' if kind=='greeting' else 'makasih' if kind=='thanks' else 'bisa bantu apa?',
        'TST_01',42,None,store,[])
    patch=store.patch_state.call_args.args[0]
    assert patch['active_request']==frame and 'pending_clarification' not in patch
    if kind in {'greeting','thanks'}:
        assert all('source_identity' not in call.args[0] for call in store.patch_state.call_args_list)


@pytest.mark.anyio
async def test_source_change_rejects_new_data_query_before_agent_without_deleting_history(monkeypatch):
    from app.services import vanna_engine as engine
    stored={'source_identity':{'fingerprint':'old-source'},'successful_result':{'query_id':123}}
    store=SimpleNamespace(load_state=AsyncMock(return_value=stored),patch_state=AsyncMock())
    agent=AsyncMock()
    monkeypatch.setattr(engine,'_jalankan_mode_vanna_sdk',agent)
    with pytest.raises(NativeContextConflict):
        await engine._proses_native_chat(None,None,{'user_id':7},'penjualan 2024','TST_01',42,None,store,[])
    agent.assert_not_called()
    store.patch_state.assert_not_called()
    assert stored['successful_result']['query_id']==123


def test_old_tools_do_not_turn_first_provider_call_into_repair():
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    module=_muat_agent_vanna_sdk()
    messages=[SimpleNamespace(role=role) for role in ['user','assistant','tool','assistant','user']]
    assert module.has_current_tool_result(messages) is False
    messages.extend([SimpleNamespace(role='assistant'),SimpleNamespace(role='tool')])
    assert module.has_current_tool_result(messages) is True


def test_partial_evidence_stays_partial_when_explained_again():
    from app.services.previous_result_context import previous_result_context
    result={'source':'vanna','question':'servis dan penjualan 2024','query_id':1,'is_partial':True,
            'sql':'SELECT COUNT(*) AS unit FROM untt_penjualan','columns':['unit'],'rows':[[952]],'row_count':1}
    context=previous_result_context(result)
    assert context['is_partial'] is True
    refreshed=previous_result_context({'source':'vanna','result_context':context,'query_id':2})
    assert refreshed['is_partial'] is True and refreshed['query_id']==1


@pytest.mark.anyio
@pytest.mark.parametrize('failed',[False,True])
async def test_native_wrapper_explicitly_enabled_uses_owned_store_and_releases_lease(monkeypatch,failed):
    from app.services import vanna_engine as engine,vanna_conversation_store as storage
    from app.core.config import settings
    monkeypatch.setattr(settings,'vanna_native_context_enabled',True)
    core=SimpleNamespace(fetchval=AsyncMock(return_value=42))
    store=SimpleNamespace(acquire_lease=AsyncMock(),release_lease=AsyncMock())
    constructor=AsyncMock()
    # Constructor remains synchronous, like the real official store adapter.
    from unittest.mock import Mock
    constructor=Mock(return_value=store)
    monkeypatch.setattr(storage,'CoreConversationStore',constructor)
    monkeypatch.setattr(engine,'ambil_riwayat_percakapan_terakhir',AsyncMock(return_value=[]))
    operation=AsyncMock(side_effect=RuntimeError('private internal detail')) if failed else AsyncMock(return_value={'source':'vanna'})
    monkeypatch.setattr(engine,'_proses_native_chat',operation)
    monkeypatch.setattr(engine,'tulis_audit',AsyncMock(return_value=9))
    if failed:
        with pytest.raises(RuntimeError):await engine.jalankan_mode_vanna_sdk(core,None,{'user_id':7,'username':'tester01'},'perbulan','TST_01',42)
    else:
        assert (await engine.jalankan_mode_vanna_sdk(core,None,{'user_id':7,'username':'tester01'},'perbulan','TST_01',42))['source']=='vanna'
    assert constructor.call_args.args==(core,42,7,'TST_01')
    store.acquire_lease.assert_awaited_once();store.release_lease.assert_awaited_once()


@pytest.mark.anyio
async def test_native_wrapper_explicitly_enabled_rejects_foreign_chat_before_store(monkeypatch):
    from app.services import vanna_engine as engine,vanna_conversation_store as storage
    from app.core.config import settings
    from unittest.mock import Mock
    monkeypatch.setattr(settings,'vanna_native_context_enabled',True)
    constructor=Mock();monkeypatch.setattr(storage,'CoreConversationStore',constructor)
    core=SimpleNamespace(fetchval=AsyncMock(return_value=None))
    with pytest.raises(PermissionError):await engine.jalankan_mode_vanna_sdk(core,None,{'user_id':7,'username':'tester01'},'perbulan','TST_01',42)
    constructor.assert_not_called()


@pytest.mark.anyio
async def test_giliran_lama_diringkas_tanpa_hasil_tool_giliran_berjalan_utuh():
    """Hasil query lama tidak dikirim ulang; konteks native sudah mewakilinya."""
    from vanna.core.tool import ToolCall
    hasil_besar='{"rows": ['+','.join(['[1,2,3]']*500)+']}'
    messages=[
        Message(role='user',content='penjualan 2024 per bulan'),
        Message(role='assistant',content='',tool_calls=[ToolCall(id='a',name='run_sql',arguments={'sql':'SELECT 1'})]),
        Message(role='tool',content=hasil_besar,tool_call_id='a'),
        Message(role='assistant',content='Total 2024 adalah 120 unit.'),
        Message(role='user',content='per tipe'),
        Message(role='assistant',content='',tool_calls=[ToolCall(id='b',name='run_sql',arguments={'sql':'SELECT 2'})]),
        Message(role='tool',content='{"rows": [[5]]}',tool_call_id='b'),
    ]
    actual=await BudgetedConversationFilter().filter_messages(messages)
    assert [m.role for m in actual]==['user','assistant','user','assistant','tool']
    assert actual[1].content=='Total 2024 adalah 120 unit.'
    assert all(m.content!=hasil_besar for m in actual)
    assert actual[-1].tool_call_id=='b' and actual[-2].tool_calls[0].id=='b'
    # Perilaku lama tetap tersedia bila dimatikan.
    lama=await BudgetedConversationFilter(compact_earlier_tools=False).filter_messages(messages)
    assert lama==messages
