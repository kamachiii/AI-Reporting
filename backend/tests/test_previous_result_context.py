import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services import vanna_engine
from app.services.previous_result_context import (
    ExplainPreviousResultArgs, previous_result_context, diagnostic_scope_error,
    build_previous_result_tools,
    asks_to_explain_result, explanation_error,
)
from test_vanna_conversation import setup_engine


SQL = """SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan,
COUNT(DISTINCT w.nomor) AS kunjungan, SUM(d.harga) AS omzet
FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor
WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'
AND d.nama_tasklist ILIKE '% 15.000%' AND NOT COALESCE(w.batal,FALSE)
GROUP BY bulan"""


def evidence(rows=None):
    return previous_result_context({
        "source": "vanna", "question": "servis 15000km vs penjualan 2024; per bulan",
        "query_id": 6053,
        "tabs": [{"id": "sub_servis", "title": "Servis 15.000 km per Bulan (2024)",
                  "query_context": "servis 15000km 2024 per bulan", "sql": SQL,
                  "columns": ["bulan", "kunjungan", "omzet"],
                  "rows": rows or [], "row_count": len(rows or [])}]})


def test_interpretation_hypotheses_are_explanations_but_explicit_new_data_is_not():
    ctx = evidence()
    assert asks_to_explain_result('Berarti kelompok yang kosong itu sudah tidak aktif?', ctx)
    assert asks_to_explain_result('Bisa disimpulkan bahwa catatan itu sudah berhenti?', ctx)
    assert not asks_to_explain_result('Berarti tampilkan daftar transaksi 2025', ctx)
    assert not asks_to_explain_result('Saya mau laporan penjualan 2025', ctx)


def test_pertanyaan_keaslian_data_adalah_penjelasan_bukan_data_baru():
    # Audit 19589: "datanya rill asli?" ditolak sebagai permintaan data baru, lalu gagal dijawab.
    ctx = evidence()
    for q in ('datanya rill asli?', 'apakah data ini real?', 'ini data dummy ya?', 'angkanya beneran?'):
        assert asks_to_explain_result(q, ctx), q
    assert not asks_to_explain_result('tampilkan data asli penjualan 2025', ctx)
    assert not asks_to_explain_result('datanya rill asli?', None)


def test_ai_declared_owned_explanation_is_not_blocked_by_lexical_gate_when_checks_off():
    records = []
    tool, _ = build_previous_result_tools(evidence(), 'Aktivitasnya gimana menurut hasil tadi?', records, [], [],
                                         SimpleNamespace(), answer_checks_enabled=False)
    result = asyncio.run(tool.execute(None, ExplainPreviousResultArgs(
        tab_ids=['sub_servis'], explanation='Tidak ada catatan pada filter tersebut; status aktif tidak dapat disimpulkan.')))
    assert result.success
    assert records[-1]['kind'] == 'result_explanation'


def test_checks_off_keeps_owned_reference_required_for_explanation():
    tool, _ = build_previous_result_tools(evidence(), 'Itu berarti berhenti?', [], [], [],
                                         SimpleNamespace(), answer_checks_enabled=False)
    result = asyncio.run(tool.execute(None, ExplainPreviousResultArgs(
        tab_ids=['chat_or_tenant_lain'], explanation='Hasil tersebut kosong.')))
    assert not result.success


def test_pivot_explanation_uses_shared_period_count_and_currency_evidence():
    from pathlib import Path
    fixture=json.loads((Path(__file__).parent/'fixtures/summary-audit-11237.json').read_text(encoding='utf8'))
    context=previous_result_context({'source':'vanna','sql':fixture['sql'],
        'columns':fixture['columns'],'rows':fixture['rows'],'row_count':fixture['row_count'],
        'question':fixture['query_context']})
    args=ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=
        '15 kelompok tercatat di kedua periode. Total 2024 adalah 952 unit dan Rp 189,92 miliar; '
        '2025 adalah 350 unit dan Rp 69,83 miliar.')
    assert explanation_error(context,args) is None
    args.explanation='16 kelompok tercatat di kedua periode.'
    assert explanation_error(context,args) is not None


def test_riwayat_menyimpan_bukti_tiap_tab_dan_tidak_mengambil_sql_memory():
    data = {"source": "vanna", "question": "laporan 2024", "tabs": [
        {"id": "servis", "title": "Servis 2024", "sql": SQL, "columns": ["bulan"],
         "rows": [], "row_count": 0}]}
    pool = SimpleNamespace(fetch=AsyncMock(return_value=[
        {"role": "assistant", "content": json.dumps(data)}]))
    history = asyncio.run(vanna_engine.ambil_riwayat_percakapan_terakhir(pool, 1401))
    assert history[0]["result_context"]["tabs"][0]["row_count"] == 0
    assert history[0]["result_context"]["tabs"][0]["sql"] == SQL
    data["source"] = "memory"
    assert previous_result_context(data) is None
    pool.fetch.return_value = [{"role": "assistant", "content": json.dumps(data)}]
    archived = asyncio.run(vanna_engine.ambil_riwayat_percakapan_terakhir(pool, 1401))
    assert not archived[0].get("sql") and not archived[0].get("result_context")
    assert "srvt_wo" not in archived[0]["text"]


@pytest.mark.parametrize("role", ["user", "admin"])
def test_bukti_internal_tidak_bocor_ke_respons_atau_riwayat_ui(role):
    from app.routers.chat import _mask_sql_if_needed, _public_message_content
    raw = {"source": "vanna", "sql": SQL, "result_context": evidence()}
    public = _mask_sql_if_needed(raw, {"role": role})
    assert "result_context" not in public
    assert "result_context" not in json.loads(_public_message_content(
        "assistant", json.dumps(raw), {"role": role}))
    assert raw["result_context"] == evidence()  # server evidence remains intact


def test_prompt_penjelasan_memuat_scope_sql_dan_hasil_kosong():
    context = evidence()
    prompt = vanna_engine._prompt_vanna_dengan_riwayat("kok bisa 0 rupiah?", [
        {"role": "assistant", "text": "Omzet fiktif 999 miliar.", "result_context": context}])
    assert "explain_previous_result" in prompt
    assert "15000km 2024" in prompt and json.dumps(SQL, ensure_ascii=False)[1:-1] in prompt
    assert '"rows": []' in prompt
    assert "999 miliar" not in prompt


@pytest.mark.parametrize("rows,explanation,ok", [
    ([], "Hasil servis pada cakupan ini kosong, bukan bukti nilai transaksi nol.", True),
    ([[1, 5, 0]], "Nilai omzet hasil query nol; penyebab bisnis belum dapat ditentukan.", True),
    ([[1, 5, 0]], "Tidak ada transaksi servis.", False),
    ([], "Omzetnya 999 juta.", False),
    ([], "fact_status menunjukkan hasil kosong.", False),
    ([[None, None, None]], "Nilai yang ditampilkan tidak tersedia.", True),
])
def test_penjelasan_membedakan_kosong_nol_dan_null(rows, explanation, ok):
    records = []
    tool, _ = build_previous_result_tools(evidence(rows), "kok bisa 0 rupiah?",
        records, [], [], SimpleNamespace(execute=AsyncMock()))
    result = asyncio.run(tool.execute(None, ExplainPreviousResultArgs(
        tab_ids=["sub_servis"], explanation=explanation)))
    assert result.success is ok
    if ok and not rows:
        assert "tidak mengembalikan baris" in records[0]["message"]
    if rows == [[None, None, None]]:
        assert "NULL" in records[0]["message"]


def test_penjelasan_tidak_menggantikan_permintaan_data_baru_atau_gagal_sql():
    for question,attempts in [("tampilkan penjualan 2025", []),
                              ("kok bisa 0 rupiah?", [{"ok": False}])]:
        records = []
        tool, _ = build_previous_result_tools(evidence(), question, records, attempts, [], None)
        result = asyncio.run(tool.execute(None, ExplainPreviousResultArgs(
            tab_ids=["sub_servis"], explanation="Hasil kosong.")))
        assert not result.success and not records


@pytest.mark.parametrize("bad_sql", [
    "SELECT COUNT(*) FROM srvt_wo WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'",
    SQL.replace("w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'", "TRUE"),
    SQL.replace("srvt_wo w", "untt_penjualan w"),
    SQL.replace("AND d.nama_tasklist ILIKE '% 15.000%'", "AND (d.nama_tasklist ILIKE '% 15.000%' OR TRUE)"),
    SQL.replace("SUM(d.harga) AS omzet", "SUM(d.harga) AS omzet, BOOL_OR(d.nama_tasklist ILIKE '% 15.000%') AS cek")
       .replace("AND d.nama_tasklist ILIKE '% 15.000%'", ""),
    "WITH unused AS (" + SQL + ") SELECT COUNT(*) FROM srvt_wo w WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'",
])
def test_diagnosis_tidak_boleh_melepas_domain_tahun_atau_interval(bad_sql):
    assert diagnostic_scope_error(bad_sql, evidence()["tabs"][0])


def test_diagnosis_boleh_mengubah_metrik_dengan_cakupan_tetap():
    sql = SQL.replace("EXTRACT(MONTH FROM w.tanggal)::int AS bulan,", "")
    sql = sql.replace("GROUP BY bulan", "")
    assert diagnostic_scope_error(sql, evidence()["tabs"][0]) is None
    cte = "WITH wo_scoped AS (SELECT * FROM srvt_wo WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01') SELECT COUNT(*) FROM wo_scoped w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE d.nama_tasklist ILIKE '% 15.000%'"
    assert diagnostic_scope_error(cte, evidence()["tabs"][0]) is None


def test_aggregate_filter_does_not_scope_the_other_diagnostic_counts():
    sql = "SELECT COUNT(*) AS semua_detail,COUNT(*) FILTER(WHERE d.nama_tasklist ILIKE '% 15.000%') AS detail_15k FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'"
    tab = evidence()["tabs"][0]
    assert diagnostic_scope_error(sql, tab)
    assert diagnostic_scope_error(sql + " AND d.nama_tasklist ILIKE '% 15.000%'", tab) is None
    nested = "SELECT COUNT(DISTINCT w.nomor),COUNT(*) FILTER(WHERE EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 15.000%')) FROM srvt_wo w WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'"
    assert diagnostic_scope_error(nested,tab)
    ineffective = nested.split(',COUNT')[0]+' FROM srvt_wo w WHERE w.tanggal >= \'2024-01-01\' AND w.tanggal < \'2025-01-01\' AND EXISTS(SELECT COUNT(*) FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE \'% 15.000%\')'
    assert diagnostic_scope_error(ineffective,tab)


def test_known_empty_result_is_not_a_missing_user_scope():
    from app.services.conversation_intent import build_conversation_tool, ConversationResponseArgs
    ctx = evidence()
    records = []
    args = ConversationResponseArgs(kind='clarification',
        clarification_question='Mau diperluas ke semua WO 2024?', missing_information='scope')
    tool = build_conversation_tool(records, [], [], previous_result=ctx, question='kok bisa nol?')
    response = asyncio.run(tool.execute(None, args))
    assert not response.success and not records
    tool = build_conversation_tool(records, [], [], previous_result=ctx, question='mekanik terbaik siapa?')
    assert asyncio.run(tool.execute(None, args)).success
    ambiguous = dict(ctx, tabs=ctx['tabs'] + [dict(ctx['tabs'][0], id='another')])
    tool = build_conversation_tool([], [], [], previous_result=ambiguous, question='kok bisa nol?')
    assert asyncio.run(tool.execute(None, args)).success


def test_known_zero_result_requires_an_explanation_not_another_count():
    from app.services.previous_result_context import DiagnosePreviousResultArgs
    runner=SimpleNamespace(execute=AsyncMock())
    _explain,diagnose=build_previous_result_tools(evidence(),'kok bisa nol?',[],[],[],runner)
    response=asyncio.run(diagnose.execute(None,DiagnosePreviousResultArgs(tab_id='sub_servis',sql=SQL)))
    assert not response.success
    runner.execute.assert_not_awaited()
    unknown=evidence([[1,0,None]])
    unknown['tabs'][0]['fact_status']='values_present_or_unknown'
    unknown['tabs'][0]['zero_count_columns']=[]
    _explain,diagnose=build_previous_result_tools(unknown,'kok bisa nol?',[],[],[],runner)
    asyncio.run(diagnose.execute(None,DiagnosePreviousResultArgs(tab_id='sub_servis',sql=SQL)))
    runner.execute.assert_awaited_once()


def test_hidden_unmapped_groups_are_not_evidence_of_empty_transactions():
    data={'source':'vanna','sql':SQL,'columns':['mekanik','omzet'],'rows':[],
        'row_count':0,'result_quality':'dimension_data_unavailable','excluded_placeholder_rows':14}
    ctx=previous_result_context(data)
    assert ctx['tabs'][0]['fact_status']=='dimension_data_unavailable'
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],
        explanation='Tidak ada transaksi yang cocok pada cakupan tersebut.'))


def test_rejected_explanation_sends_the_actual_correction_to_vanna():
    tool,_=build_previous_result_tools(evidence(),'kok bisa nol?',[],[],[],None)
    response=asyncio.run(tool.execute(None,ExplainPreviousResultArgs(tab_ids=['sub_servis'],
        explanation='Ada 999 kunjungan pada hasil ini.')))
    assert not response.success
    assert response.error==response.result_for_llm
    assert 'Angka' in response.error and 'tab' in response.error


def test_failed_clarification_keeps_selected_metric_for_the_next_turn(monkeypatch):
    agent,manager=setup_engine(monkeypatch,{})
    agent.jalankan_satu.side_effect=RuntimeError('provider unavailable')
    history=[{'role':'assistant','pending_clarification':{'original_question':'mekanik terbaik 2024 siapa?',
        'question':'Jumlah pekerjaan atau pendapatan jasa?'}}]
    monkeypatch.setattr(vanna_engine,'ambil_riwayat_percakapan_terakhir',AsyncMock(return_value=history))
    core=SimpleNamespace(fetchval=AsyncMock(return_value=42), fetchrow=AsyncMock(return_value=None))
    with pytest.raises(RuntimeError,match='provider unavailable'):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(core,manager,{'user_id':5,'username':'tester01'},
            'berdasarkan pendapatan jasa','TST_01',42))
    saved=vanna_engine.simpan_pesan.await_args_list
    assert len(saved)==2
    payload=json.loads(saved[-1].args[-1])
    assert payload['source']=='vanna_error' and 'rows' not in payload and 'sql' not in payload
    assert payload['request_context']['version']==2
    effective=vanna_engine._intent_vanna_dengan_riwayat('perbulan',history+[{'role':'assistant',
        'query_context':payload['query_context'],'conversation_kind':'technical_failure'}])
    assert 'pendapatan jasa' in effective and '2024' in effective and 'per bulan' in effective


def test_filter_tanggal_tanpa_alias_valid_hanya_untuk_satu_sumber():
    from app.services.result_shape_guard import _period_scope_error
    import sqlglot
    single = "SELECT COUNT(*) FROM srvt_wo WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'"
    assert _period_scope_error(sqlglot.parse_one(single), "servis 2024") is None
    ambiguous = single.replace("FROM srvt_wo", "FROM srvt_wo w JOIN srvt_faktur f ON f.nomor_wo=w.nomor")
    assert _period_scope_error(sqlglot.parse_one(ambiguous), "servis 2024")


def test_urutan_or_dalam_filter_tidak_memicu_penolakan_palsu():
    old = SQL.replace("d.nama_tasklist ILIKE '% 15.000%'", "(d.nama_tasklist ILIKE '% 15.000%' OR d.nama_tasklist ILIKE '15.000%')")
    new = old.replace("(d.nama_tasklist ILIKE '% 15.000%' OR d.nama_tasklist ILIKE '15.000%')", "(d.nama_tasklist ILIKE '15.000%' OR d.nama_tasklist ILIKE '% 15.000%')")
    tab = dict(evidence()["tabs"][0], sql=old)
    assert diagnostic_scope_error(new, tab) is None


def test_kalender_nol_dibedakan_dari_transaksi_bernilai_nol():
    sql = "WITH hasil AS (SELECT COUNT(*) AS kunjungan FROM srvt_wo WHERE FALSE) SELECT COALESCE(h.kunjungan,0) AS jumlah FROM hasil h"
    data = {"sql": sql, "columns": ["jumlah"], "rows": [[0]], "row_count": 1}
    context = previous_result_context(data)
    assert context["tabs"][0]["zero_count_columns"] == ["jumlah"]
    assert explanation_error(context, ExplainPreviousResultArgs(tab_ids=["result_0"],
        explanation="Ini nilai transaksi nol hasil agregasi."))
    assert explanation_error(context, ExplainPreviousResultArgs(tab_ids=["result_0"],
        explanation="Jumlah yang dihitung nol, bukan nilai transaksi nol.")) is None
    # SUM = 0 without a COUNT must never become evidence of absent transactions.
    data["sql"] = sql.replace("COUNT(*)", "SUM(grandtotal)")
    assert previous_result_context(data)["tabs"][0]["zero_count_columns"] == []
    data["sql"] = sql
    data["truncated"] = True
    assert previous_result_context(data)["tabs"][0]["zero_count_columns"] == []


def test_count_pada_cte_lain_tidak_dianggap_bukti_sum_nol():
    data = {"sql": "WITH unused AS (SELECT COUNT(*) AS jumlah FROM srvt_wo) SELECT SUM(grandtotal) AS jumlah FROM srvt_faktur",
            "columns": ["jumlah"], "rows": [[0]], "row_count": 1}
    assert previous_result_context(data)["tabs"][0]["zero_count_columns"] == []


def test_penjelasan_topik_atau_tahun_baru_tetap_boleh_query_baru():
    assert not asks_to_explain_result("kenapa penjualan 2025 menurun?", evidence())
    assert not asks_to_explain_result("kenapa penjualan 2024 menurun?", evidence())
    assert asks_to_explain_result("kok bisa 0 rupiah?", evidence())


def test_engine_menampilkan_penjelasan_ai_tanpa_query_wo_yang_tidak_terkait(monkeypatch):
    context = evidence()
    result = {"status": "OK", "result_explanation": {
        "kind": "result_explanation", "tab_ids": ["sub_servis"],
        "message": "Servis 15.000 km tahun 2024 tidak mengembalikan baris pada cakupan ini."}}
    agent, manager = setup_engine(monkeypatch, result)
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir", AsyncMock(
        return_value=[{"role": "assistant", "result_context": context}]))
    core = SimpleNamespace(fetchval=AsyncMock(return_value=1401), fetchrow=AsyncMock(return_value=None))
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(core, manager,
        {"user_id": 5, "username": "tester01"}, "kok bisa 0 rupiah?", "TST_01", 1401))
    assert response["source"] == "vanna"
    assert response["metode"] == "vanna_sdk_result_explanation"
    assert response["rows"] == [] and response["is_conversational_text"]
    assert response["referenced_query_id"] == 6053
    assert agent.jalankan_satu.await_args.kwargs["previous_result"] == context
    assert response["sql"] == SQL
    audit = vanna_engine.tulis_audit.await_args.kwargs
    assert audit["generated_sql"] is None
    assert audit["ai_json_filter"]["referenced_query_id"] == 6053


def test_sdk_asli_menjelaskan_hasil_kosong_satu_panggilan_ai(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService

    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []

    async def provider(_self, request):
        calls.append(request)
        return LlmResponse(tool_calls=[ToolCall(id="explain-1",
            name="explain_previous_result", arguments={"tab_ids": ["sub_servis"],
            "explanation": "Hasil servis pada periode itu kosong; tidak membuktikan nilai transaksi nol."})])

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "kok bisa 0 rupiah?", 0,
        {"tables": {}}, tenant_pool=object(),
        ai_config={"api_key": "not-real", "model": "test"},
        allow_conversation=True, kb_tool_enabled=False,
        previous_result=evidence(), current_question="kok bisa 0 rupiah?"))
    assert result["status"] == "OK", result
    assert result["result_explanation"]["kind"] == "result_explanation"
    assert result["sql_final"] is None
    assert result["jumlah_sql_dieksekusi"] == 0
    assert result["jumlah_sql_dicek_verifier"] == 0
    assert len(calls) == 1
    assert "tidak mengembalikan baris" in result["result_explanation"]["message"]


def test_sdk_diagnosis_tetap_menolak_hitung_seluruh_wo(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []

    async def provider(_self, request):
        calls.append(request)
        if len(calls) == 1:
            return LlmResponse(tool_calls=[ToolCall(id="diag-1", name="diagnose_previous_result",
                arguments={"tab_id": "sub_servis", "sql": "SELECT COUNT(*) FROM srvt_wo w WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'"})])
        return LlmResponse(content="Diagnosis belum memenuhi cakupan.")

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "kok bisa 0 rupiah?", 0,
        {"tables": {}}, tenant_pool=object(),
        ai_config={"api_key": "not-real", "model": "test"},
        allow_conversation=True, kb_tool_enabled=False,
        previous_result=evidence(), current_question="kok bisa 0 rupiah?"))
    assert result["status"] == "DITOLAK", result
    assert result["jumlah_sql_dieksekusi"] == 0
    assert result["sql_ditolak"][0]["gate"] == "intent"
    assert "klasifikasi" in result["sql_ditolak"][0]["reason"]


def test_sdk_boleh_memperbaiki_pilihan_tool_setelah_penolakan_intent(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []

    async def provider(_self, request):
        calls.append(request)
        if len(calls) == 1:
            return LlmResponse(tool_calls=[ToolCall(id="wrong-tool", name="run_sql",
                arguments={"sql": "SELECT COUNT(*) FROM srvt_wo"})])
        return LlmResponse(tool_calls=[ToolCall(id="correct-tool", name="explain_previous_result",
            arguments={"tab_ids": ["sub_servis"], "explanation": "Hasil pada filter servis ini kosong, bukan nilai transaksi nol."})])

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "kok bisa 0 rupiah?", 0,
        {"tables": {}}, tenant_pool=object(),
        ai_config={"api_key": "not-real", "model": "test"},
        allow_conversation=True, kb_tool_enabled=False,
        previous_result=evidence(), current_question="kok bisa 0 rupiah?"))
    assert result["status"] == "OK", result
    assert result["jumlah_sql_dieksekusi"] == 0
    assert result["jumlah_ditolak_verifier"] == 1  # preserved, never hidden
    assert result["sql_ditolak"][0]["gate"] == "intent"
    assert result["result_explanation"]
    assert len(calls) == 2


def test_native_empty_explanation_arguments_receive_actionable_schema_and_audit(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module=vanna_engine._muat_agent_vanna_sdk()
    calls=[]
    async def provider(_self,request):
        calls.append(request)
        if len(calls)==1:
            return LlmResponse(tool_calls=[ToolCall(id='empty',name='explain_previous_result',arguments={})])
        feedback=[m.content for m in request.messages if m.role=='tool'][-1]
        assert 'tab_ids' in feedback and 'explanation' in feedback and 'sub_servis' in feedback
        assert 'objek JSON lengkap' in feedback
        return LlmResponse(tool_calls=[ToolCall(id='fixed',name='explain_previous_result',arguments={
            'tab_ids':['sub_servis'],'explanation':'Hasil servis pada cakupan ini kosong, bukan transaksi bernilai nol.'})])
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    result=asyncio.run(module.jalankan_satu({},'kok bisa nol?',0,{'tables':{}},tenant_pool=object(),
        ai_config={'api_key':'not-real','model':'test'},allow_conversation=True,kb_tool_enabled=False,
        previous_result=evidence(),current_question='kok bisa nol?'))
    assert result['status']=='OK',result
    assert result['jumlah_sql_dieksekusi']==0
    assert result['durasi_tahap']['tool_rejections'][0]['tool']=='explain_previous_result'
    assert len(calls)==2
    assert result['result_explanation']['tab_ids']==['sub_servis']
    assert result['failure'] is None


def test_prior_result_tool_schema_only_references_tabs_of_this_conversation():
    from pydantic import ValidationError
    from app.services.previous_result_context import build_previous_result_tools
    explain,diagnose=build_previous_result_tools(evidence(),'kok nol?',[],[],[],object())
    valid={'tab_ids':['sub_servis'],'explanation':'Hasil servis kosong pada cakupan itu.'}
    assert explain.get_args_schema().model_validate(valid).tab_ids==['sub_servis']
    with pytest.raises(ValidationError):
        explain.get_args_schema().model_validate(dict(valid,tab_ids=['other_conversation']))
    with pytest.raises(ValidationError):
        diagnose.get_args_schema().model_validate({'tab_id':'other_conversation','sql':'SELECT 1'})


@pytest.mark.parametrize("gate", ["whitelist", "profil", "budget", "eksekusi"])
def test_penjelasan_tidak_menyamarkan_penolakan_keamanan_atau_eksekusi(gate):
    tool, _ = build_previous_result_tools(evidence(), "kok bisa 0 rupiah?", [],
        [{"ok": False, "gate": gate}], [], None)
    result = asyncio.run(tool.execute(None, ExplainPreviousResultArgs(tab_ids=["sub_servis"],
        explanation="Hasil pada filter ini kosong.")))
    assert not result.success


@pytest.mark.parametrize("owned", [False, True])
def test_konteks_tidak_bocor_ke_percakapan_atau_tenant_lain(monkeypatch, owned):
    agent, manager = setup_engine(monkeypatch, {"status": "OK", "conversation_kind": "help"})
    history = AsyncMock(return_value=[{"role": "assistant", "result_context": evidence()}])
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir", history)
    core = SimpleNamespace(fetchval=AsyncMock(return_value=123 if owned else None), fetchrow=AsyncMock(return_value=None))
    asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(core, manager,
        {"user_id": 5, "username": "tester01"}, "bisa bantu?", "TST_01", 123))
    args = core.fetchval.await_args.args
    assert args[1:] == (123, 5, "TST_01")
    if owned:
        assert agent.jalankan_satu.await_args.kwargs["previous_result"] == evidence()
    else:
        history.assert_not_awaited()
        assert agent.jalankan_satu.await_args.kwargs["previous_result"] is None


def test_explanation_semantics_switch_preserves_numeric_reference_checks():
    import json
    from pathlib import Path
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11286.json').read_text(encoding='utf8'))
    context=previous_result_context({'source':'vanna','sql':f['sql'],'columns':f['columns'],
        'rows':f['rows'],'row_count':f['row_count'],'query_context':f['query_context']})
    args=ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Tidak ada transaksi yang cocok pada 2025 untuk WR-V 1.5 E CVT.')
    assert explanation_error(context,args)
    assert explanation_error(context,args,answer_checks_enabled=False) is None
    assert explanation_error(context,args.model_copy(update={'tab_ids':['unowned']}),answer_checks_enabled=False)
    assert explanation_error(context,args.model_copy(update={'explanation':'Ada 999999 transaksi.'}),answer_checks_enabled=False)


def test_provider_gagal_tidak_kembali_ke_sql_memory(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {})
    agent.jalankan_satu.side_effect = RuntimeError("provider unavailable")
    core = SimpleNamespace(fetchrow=AsyncMock(return_value={
        "status": "approved", "sql": "SELECT 999 AS total", "id": 99}))
    with pytest.raises(RuntimeError, match="provider unavailable"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(core, manager,
            {"user_id": 5, "username": "tester01"}, "berapa jumlah penjualan 2024", "TST_01"))
    agent.jalankan_satu.assert_awaited_once()
    core.fetchrow.assert_not_awaited()
    assert vanna_engine.tulis_audit.await_args.kwargs["status"] == "error"


def test_sdk_asli_menjelaskan_hasil_kosong_satu_panggilan_ai_ulang(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService

    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []

    async def provider(_self, request):
        calls.append(request)
        return LlmResponse(tool_calls=[ToolCall(id="explain-1",
            name="explain_previous_result", arguments={"tab_ids": ["sub_servis"],
            "explanation": "Hasil servis pada periode itu kosong; tidak membuktikan nilai transaksi nol."})])

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "kok bisa 0 rupiah?", 0,
        {"tables": {}}, tenant_pool=object(),
        ai_config={"api_key": "not-real", "model": "test"},
        allow_conversation=True, kb_tool_enabled=False,
        previous_result=evidence(), current_question="kok bisa 0 rupiah?"))
    assert result["status"] == "OK", result
    assert result["result_explanation"]["kind"] == "result_explanation"
    assert result["sql_final"] is None
    assert result["jumlah_sql_dieksekusi"] == 0
    assert result["jumlah_sql_dicek_verifier"] == 0
    assert len(calls) == 1
    assert "tidak mengembalikan baris" in result["result_explanation"]["message"]


@pytest.mark.parametrize("owned", [False, True])
def test_konteks_tidak_bocor_ke_percakapan_atau_tenant_lain_ulang(monkeypatch, owned):
    agent, manager = setup_engine(monkeypatch, {"status": "OK", "conversation_kind": "help"})
    history = AsyncMock(return_value=[{"role": "assistant", "result_context": evidence()}])
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir", history)
    core = SimpleNamespace(fetchval=AsyncMock(return_value=123 if owned else None), fetchrow=AsyncMock(return_value=None))
    asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(core, manager,
        {"user_id": 5, "username": "tester01"}, "bisa bantu?", "TST_01", 123))
    args = core.fetchval.await_args.args
    assert args[1:] == (123, 5, "TST_01")
    if owned:
        assert agent.jalankan_satu.await_args.kwargs["previous_result"] == evidence()
    else:
        history.assert_not_awaited()
        assert agent.jalankan_satu.await_args.kwargs["previous_result"] is None
def test_empty_comparison_does_not_prove_source_population_or_child_completeness():
    from app.services.previous_result_context import previous_result_context
    context=previous_result_context({'source':'vanna','sql':'SELECT f.nomor,f.total_jasa FROM srvt_faktur f WHERE f.total_jasa<>0',
        'columns':['nomor','total_jasa'],'rows':[],'row_count':0})
    basis=context['tabs'][0]['observation_basis']
    assert basis['population_presence_proven'] is False
    assert basis['source_completeness_proven'] is False
    assert 'rincian' in basis['meaning'] and 'belum membuktikan populasi sumber' in basis['meaning']


def test_positive_physical_population_count_proves_presence_only():
    from app.services.previous_result_context import previous_result_context
    context=previous_result_context({'source':'vanna','sql':'SELECT COUNT(nomor) AS n FROM srvt_faktur WHERE NOT batal',
        'columns':['n'],'rows':[[12]],'row_count':1})
    basis=context['tabs'][0]['observation_basis']
    assert basis['population_presence_proven'] is True and basis['source_completeness_proven'] is False


def test_incomplete_current_result_is_referenced_with_its_status_not_a_complete_answer():
    from app.services.previous_result_context import previous_result_context
    marker={'origin':'current_request','data_available':True,'answer_complete':False,
            'narrative_complete':False,'reason':'provider_failure_after_sql','cleanup_completed':True}
    context=previous_result_context({'source':'vanna','sql':'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,SUM(hjakhir) AS omzet FROM untt_penjualan GROUP BY 1',
        'columns':['tahun','omzet'],'rows':[[2024,10],[2025,20]],'row_count':2,
        'is_partial':True,'answer_completion':marker})
    tab=context['tabs'][0]
    assert tab['answer_completion']==marker and tab['sample_complete'] is True
    assert tab['derived_totals']==[] and tab['observation_basis']['answer_complete'] is False
