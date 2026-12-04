"""Accuracy regressions: intent, tenant metadata and native clarification."""
import asyncio
import json

import pytest

from app.services import vanna_engine
from app.services.conversation_intent import ConversationResponseArgs, build_conversation_tool
from app.services.result_shape_guard import validate_vanna_result_shape


def test_native_clarification_uses_ai_question_instead_of_generic_template():
    records = []
    args = ConversationResponseArgs(kind="clarification",
        clarification_question="Terbaik berdasarkan jumlah pekerjaan atau pendapatan jasa?",
        missing_information="ukuran terbaik")
    result = asyncio.run(build_conversation_tool(records, [], []).execute(None, args))
    assert result.success
    assert result.result_for_llm == args.clarification_question
    assert records[-1]["missing_information"] == "ukuran terbaik"


def test_unresolved_metric_allows_clarification_but_security_rejection_does_not():
    from app.services.conversation_intent import unresolved_ranking_metric
    assert unresolved_ranking_metric("mekanik terbaik 2024")
    assert not unresolved_ranking_metric("mekanik terbaik 2024 berdasarkan pendapatan jasa")
    args = ConversationResponseArgs(kind="clarification", clarification_question="Jumlah pekerjaan atau pendapatan jasa?", missing_information="ukuran terbaik")
    assert asyncio.run(build_conversation_tool([], [{"gate":"ambiguity"}], []).execute(None,args)).success
    assert not asyncio.run(build_conversation_tool([], [{"gate":"schema"}], []).execute(None,args)).success


def test_native_refusal_identifies_policy_without_sql_or_provider_failure():
    records=[]
    args=ConversationResponseArgs(kind='refusal',refusal_reason='credentials')
    result=asyncio.run(build_conversation_tool(records,[],[]).execute(None,args))
    assert result.success and 'Password dan API key' in result.result_for_llm
    assert records[-1]['refusal_reason']=='credentials'
    assert not asyncio.run(build_conversation_tool([], [{'gate':'schema'}], []).execute(None,args)).success
    with pytest.raises(ValueError):ConversationResponseArgs(kind='refusal')


def test_clarification_reply_retains_original_domain_and_period():
    history = [{"role": "user", "text": "mekanik terbaik tahun 2024"},
        {"role": "assistant", "pending_clarification": {
            "original_question": "mekanik terbaik tahun 2024",
            "question": "Terbaik berdasarkan jumlah pekerjaan atau pendapatan jasa?"}}]
    resolved = vanna_engine._intent_vanna_dengan_riwayat("pendapatan jasa", history)
    assert "mekanik terbaik tahun 2024" in resolved
    assert "pendapatan jasa" in resolved
    assert "jumlah pekerjaan" not in resolved


def test_unselected_clarification_choices_never_enter_fanout_scope():
    history = [{"role": "assistant", "pending_clarification": {
        "original_question": "siapa mekanik terbaik tahun 2024?",
        "question": "Jumlah pekerjaan, pendapatan jasa atau nilai part?"}}]
    resolved = vanna_engine._intent_vanna_dengan_riwayat("berdasarkan pendapatan jasa", history)
    assert "part" not in resolved
    assert vanna_engine._fanout_multi_domain_vanna(resolved) is None


def test_two_service_metrics_are_not_two_operational_domains():
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    assert cek_apakah_minta_multi_query("berapa total faktur servis valid dan omzet faktur tahun 2023?") is None
    assert cek_apakah_minta_multi_query("penjualan mobil 2024 dan servis bengkel 2024") is not None


def test_ranking_measure_is_not_a_grouping_dimension():
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions("siapa mekanik terbaik 2024 berdasarkan pendapatan jasa") == ["mekanik"]


def test_actual_rejected_master_model_name_is_valid_dimension():
    sql = """SELECT m.kode,m.nama AS model,COUNT(p.nomor) AS jumlah_unit
        FROM untt_penjualan p JOIN untt_datakendaraan d ON d.norangka=p.norangka
        JOIN untm_tipe t ON t.kode=d.kode_tipe JOIN untm_model m ON m.kode=t.kode_model
        WHERE p.tanggal >= DATE '2024-01-01' AND p.tanggal < DATE '2025-01-01'
        GROUP BY m.kode,m.nama ORDER BY jumlah_unit DESC LIMIT 5"""
    assert validate_vanna_result_shape(sql,"tampilkan 5 model mobil terlaris tahun 2024 berdasarkan jumlah unit terjual") is None


def test_full_model_breakdown_preserves_sales_without_vehicle_mapping():
    sql = """SELECT m.nama AS model,COUNT(p.nomor) AS jumlah_unit
        FROM untt_penjualan p JOIN untt_datakendaraan d ON d.norangka=p.norangka
        JOIN untm_tipe t ON t.kode=d.kode_tipe JOIN untm_model m ON m.kode=t.kode_model
        WHERE p.tanggal >= DATE '2024-01-01' AND p.tanggal < DATE '2025-01-01'
        GROUP BY m.nama"""
    question="laporan penjualan 2024 bukan per bulan, rincikan per model"
    assert validate_vanna_result_shape(sql,question)
    assert validate_vanna_result_shape(sql.replace(' JOIN ', ' LEFT JOIN '),question) is None
    assert validate_vanna_result_shape(sql,question+' hanya kendaraan yang memiliki pemetaan model') is None


def test_truncated_single_answer_never_claims_complete_totals():
    answer=vanna_engine._ringkasan_vanna_sdk_aman("transaksi servis 2024", "Total seluruh transaksi 500.", [[1]]*500,500,columns=['nomor'])
    assert 'pratinjau' in answer and 'bukan keseluruhan' in answer


def test_invalid_ai_summary_fallback_preserves_requested_breakdown():
    answer=vanna_engine._ringkasan_vanna_sdk_aman("penjualan 2024 per model", "Terjual 99999 mobil.", [['BRIO',354]],1,columns=['model','unit'])
    assert 'per model' in answer and '99999' not in answer


def test_service_classification_cannot_use_odometer_instead_of_tasklist():
    bad = "SELECT COUNT(DISTINCT nomor) FROM srvt_wo WHERE odmeter>=20000 AND odmeter<30000"
    assert validate_vanna_result_shape(bad,"total kunjungan servis 20.000 km")
    assert validate_vanna_result_shape(bad,"total servis dengan odometer pada rentang kilometer 20.000 km") is None
    good = "SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w WHERE EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ~* '(^|[[:space:](])20(\\.000|000|k)([^0-9]|$)')"
    assert validate_vanna_result_shape(good,"total kunjungan servis 20.000 km") is None


def test_service_scalar_subquery_cannot_add_unscoped_wo_total():
    scoped = "SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w WHERE EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 15.000%')"
    bad = f"SELECT ({scoped}) AS kunjungan_15k,(SELECT COUNT(*) FROM srvt_wo) AS seluruh_wo"
    assert validate_vanna_result_shape(bad,"total servis 15000km")
    assert validate_vanna_result_shape(scoped,"total servis 15000km") is None
    assert validate_vanna_result_shape(scoped.replace("d.nama_tasklist ILIKE '% 15.000%'", "(d.nama_tasklist ILIKE '% 15.000%' OR TRUE)"),"total servis 15000km")
    assert validate_vanna_result_shape("WITH unused AS (SELECT * FROM srvt_wodetail WHERE nama_tasklist ILIKE '% 15.000%') SELECT COUNT(*) FROM srvt_wo","total servis 15000km")


def test_correlated_cte_interval_semijoin_and_invoice_date_are_valid():
    cte="WITH package AS (SELECT DISTINCT nomor_wo FROM srvt_wodetail WHERE nama_tasklist ILIKE '% 15.000%') "
    invoice="SELECT COUNT(DISTINCT f.nomor),SUM(f.grandtotal) FROM srvt_faktur f LEFT JOIN srvt_wo w ON w.nomor=f.nomor_wo WHERE f.tanggal >= DATE '2024-01-01' AND f.tanggal < DATE '2025-01-01' AND "
    assert validate_vanna_result_shape(cte+invoice+"f.nomor_wo IN (SELECT nomor_wo FROM package)","total faktur servis 15000km 2024") is None
    wo="SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w WHERE w.tanggal >= DATE '2024-01-01' AND w.tanggal < DATE '2025-01-01' AND "
    assert validate_vanna_result_shape(cte+wo+"EXISTS (SELECT 1 FROM package q WHERE q.nomor_wo=w.nomor)","total kunjungan servis 15000km 2024") is None
    assert validate_vanna_result_shape(cte+wo+"EXISTS (SELECT 1 FROM package)","total kunjungan servis 15000km 2024")
    assert validate_vanna_result_shape(cte+wo+"TRUE", "total kunjungan servis 15000km 2024")


def test_wo_year_cannot_be_proved_by_invoice_bounds_in_same_where():
    sql="SELECT COUNT(DISTINCT w.nomor) AS kunjungan FROM srvt_wo w LEFT JOIN srvt_faktur f ON f.nomor_wo=w.nomor WHERE w.tanggal IS NOT NULL AND f.tanggal >= DATE '2024-01-01' AND f.tanggal < DATE '2025-01-01'"
    assert validate_vanna_result_shape(sql,'total kunjungan servis 2024')


@pytest.mark.parametrize('form',['left_calendar','prepared_cte','boolean_flags','correlated_scalar','calendar_cte'])
def test_actual_equivalent_service_monthly_forms_are_not_false_rejected(form):
    task="d.nama_tasklist ~* '(^|[[:space:](])20(\\.000|000|k)([^0-9]|$)'"
    period="w.tanggal >= DATE '2024-01-01' AND w.tanggal < DATE '2025-01-01'"
    calendar="WITH months AS (SELECT generate_series(DATE '2024-01-01',DATE '2024-12-01',INTERVAL '1 month')::date AS bulan) "
    if form=='left_calendar':
        sql=calendar+f"SELECT m.bulan,COUNT(DISTINCT CASE WHEN {task} THEN w.nomor END) AS kunjungan_20k FROM months m LEFT JOIN srvt_wo w ON date_trunc('month',w.tanggal)::date=m.bulan AND {period} LEFT JOIN srvt_wodetail d ON d.nomor_wo=w.nomor GROUP BY m.bulan"
    elif form=='prepared_cte':
        sql=f"WITH wo AS (SELECT nomor,tanggal FROM srvt_wo w WHERE {period}) SELECT date_trunc('month',w.tanggal) AS bulan,COUNT(DISTINCT CASE WHEN {task} THEN w.nomor END) AS kunjungan_20k FROM wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor GROUP BY date_trunc('month',w.tanggal)"
    elif form=='boolean_flags':
        sql=f"WITH flags AS (SELECT w.nomor,w.tanggal,BOOL_OR({task}) AS is_20k FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE {period} GROUP BY w.nomor,w.tanggal) SELECT date_trunc('month',f.tanggal) AS bulan,COUNT(DISTINCT CASE WHEN f.is_20k THEN f.nomor END) AS kunjungan_20k FROM flags f GROUP BY date_trunc('month',f.tanggal)"
    elif form=='calendar_cte':
        sql=calendar.rstrip()+f", monthly AS (SELECT date_trunc('month',w.tanggal)::date AS bulan,COUNT(DISTINCT w.nomor) AS kunjungan_20k FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE {period} AND {task} GROUP BY date_trunc('month',w.tanggal)::date) SELECT m.bulan,COALESCE(a.kunjungan_20k,0) AS kunjungan_20k FROM months m LEFT JOIN monthly a ON a.bulan=m.bulan"
    else:
        sql=calendar+f"SELECT m.bulan,(SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE {period} AND date_trunc('month',w.tanggal)::date=m.bulan AND {task}) AS kunjungan_20k FROM months m"
    question='bandingkan jumlah kunjungan servis 20.000 km pada 2024 per bulan'
    assert validate_vanna_result_shape(sql,question) is None
    if form=='correlated_scalar':
        assert validate_vanna_result_shape(sql.replace("AND date_trunc('month',w.tanggal)::date=m.bulan",''),question)
    if form=='boolean_flags':
        assert validate_vanna_result_shape(sql.replace('CASE WHEN f.is_20k THEN f.nomor END','f.nomor'),question)
    if form=='prepared_cte':
        assert validate_vanna_result_shape(sql.replace(f'CASE WHEN {task} THEN w.nomor END','w.nomor'),question)


def test_generated_zero_count_disclosure_passes_same_evidence_validator():
    from app.services.previous_result_context import build_previous_result_tools,ExplainPreviousResultArgs,explanation_error
    evidence={'tabs':[{'id':'service','title':'Servis 2024','scope':'servis 15000km 2024','rows':[[0]],'row_count':1,'zero_count_columns':['kunjungan_15k'],'sql':'SELECT COUNT(*) AS kunjungan_15k FROM srvt_wo'}]}
    records=[]
    tool,_=build_previous_result_tools(evidence,'kok bisa 0 rupiah?',records,[],[],None)
    args=ExplainPreviousResultArgs(tab_ids=['service'],explanation='Jumlah pada filter tersebut nol, bukan bukti transaksi bernilai nol.')
    result=asyncio.run(tool.execute(None,args))
    assert result.success
    assert explanation_error(evidence,ExplainPreviousResultArgs(tab_ids=['service'],explanation=records[-1]['message'])) is None


def test_service_monthly_peak_is_visits_not_sales_units():
    from app.services.fanout_engine import _ringkasan_puncak_bulanan
    answer=_ringkasan_puncak_bulanan([[1,3],[2,9]],['bulan','jumlah_pkb_wo'])
    assert '9 kunjungan' in answer and '9 unit' not in answer
    assert 'bulan aktif' not in answer


def test_multi_interval_case_filters_remain_valid():
    sql="SELECT COUNT(DISTINCT CASE WHEN d.nama_tasklist ILIKE '% 20K%' THEN w.nomor END) AS a, COUNT(DISTINCT CASE WHEN d.nama_tasklist ILIKE '% 120K%' THEN w.nomor END) AS b FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor"
    assert validate_vanna_result_shape(sql,"total servis 20K dan 120K") is None
    money="SELECT SUM(CASE WHEN d.nama_tasklist ILIKE '% 20K%' THEN d.jasa ELSE 0 END) AS a FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor"
    assert validate_vanna_result_shape(money,"berapa total biaya jasa servis 20K") is None
    assert validate_vanna_result_shape(sql.replace("THEN w.nomor END","THEN w.nomor ELSE 0 END"),"total servis 20K dan 120K")


def test_dimension_replacement_does_not_keep_previous_customer_group():
    resolved = vanna_engine._intent_vanna_dengan_riwayat(
        "bukan per pelanggan, sekarang per model",
        [{"role": "assistant", "query_context": "penjualan 2024 per pelanggan"}])
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions(resolved) == ["model"]
    assert "2024" in resolved


@pytest.mark.parametrize("amount", ["grandtotal", "total_jasa", "total_part", "total_bahan"])
def test_raw_detail_join_cannot_duplicate_invoice_revenue(amount):
    sql = f"""SELECT SUM(f.{amount}) AS omzet FROM srvt_faktur f
        JOIN srvt_wodetail d ON d.nomor_wo=f.nomor_wo"""
    assert validate_vanna_result_shape(sql, "berapa total omzet faktur servis") is not None


@pytest.mark.parametrize("sql", [
    "SELECT SUM(f.grandtotal) AS omzet FROM srvt_faktur f WHERE EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=f.nomor_wo)",
    "WITH eligible AS (SELECT DISTINCT nomor_wo FROM srvt_wodetail) SELECT SUM(f.grandtotal) AS omzet FROM srvt_faktur f JOIN eligible e ON e.nomor_wo=f.nomor_wo",
])
def test_equivalent_semijoins_preserve_invoice_revenue(sql):
    assert validate_vanna_result_shape(sql, "berapa total omzet faktur servis") is None


def test_runtime_kb_uses_actual_tenant_schema_and_notes():
    from app.services.vanna_context import runtime_kb_items
    schema = {"tables": {"unit_actual": {"columns": [{"name": "net_amount", "type": "numeric"}]}}}
    kb = {"glossary": [{"istilah": "omzet", "arti": "Omzet maps to SUM(unit_actual.net_amount)"}],
          "catatan_kolom": {"unit_actual.net_amount": "Nilai setelah diskon"}}
    items = runtime_kb_items(schema, kb)
    text = str(items)
    assert "net_amount" in text and "setelah diskon" in text
    assert "untt_penjualan" not in text


def test_sql_instruction_common_columns_do_not_retrieve_entire_schema():
    from app.services.vanna_context import runtime_kb_items,retrieve_runtime_items
    schema = {"tables": {f"table_{n}":{"columns":[{"name":"nomor"},{"name":"tanggal"},{"name":"private_column"}]} for n in range(500)}}
    schema["tables"]["untt_penjualan"] = {"columns":[{"name":"nomor"},{"name":"tanggal"},{"name":"hjakhir"}]}
    items = runtime_kb_items(schema,{})
    selected = retrieve_runtime_items(items,"Penjualan mobil 2024. Gunakan nomor tanggal GROUP BY bulan COUNT jumlah. Filter batal false.")
    assert not any(i["id"].startswith("schema:table_") for i in selected)
    assert any(i["id"] == "schema:untt_penjualan" for i in selected)
    assert any(i["id"] == "schema:table_1" for i in retrieve_runtime_items(items,"cari kolom private_column",search_columns=True))


def test_runtime_kb_does_not_leak_excluded_columns_or_forbidden_tables():
    from app.services.vanna_context import runtime_kb_items
    schema = {"tables": {"unit": {"columns": [{"name": "amount", "type": "numeric"}]},
                         "secret": {"columns": [{"name": "password", "type": "text"}]}}}
    kb = {"catatan_kolom": {"unit.password": "DO_NOT_LEAK", "secret.password": "DO_NOT_LEAK"},
          "glossary": [{"istilah": "private", "arti": "secret.password is DO_NOT_LEAK"}],
          "relasi_tabel": [{"tabel": "unit", "kolom": "amount", "merujuk_tabel": "secret", "merujuk_kolom": "password"}]}
    assert "DO_NOT_LEAK" not in str(runtime_kb_items(schema, kb, forbidden=["secret"]))


def test_model_definition_never_invents_forbidden_sales_relationship():
    from app.services.vanna_context import runtime_kb_items
    schema={'tables':{'untm_model':{'columns':[{'name':'kode'},{'name':'nama'}]},
                      'untm_tipe':{'columns':[{'name':'kode'},{'name':'nama'},{'name':'kode_model'}]}}}
    items=runtime_kb_items(schema,{},forbidden=['untt_penjualan','untt_datakendaraan'])
    definition=next(i for i in items if i['id']=='definition:vehicle_model')
    assert 'untt_penjualan' not in definition['isi']


def test_color_breakdown_displays_master_name_not_opaque_vehicle_code():
    coded="SELECT d.kode_warna AS warna,COUNT(*) AS jumlah_unit FROM untt_datakendaraan d GROUP BY d.kode_warna"
    named="SELECT c.nama AS warna,COUNT(*) AS jumlah_unit FROM untt_datakendaraan d LEFT JOIN untm_warna c ON c.kode=d.kode_warna GROUP BY c.nama"
    assert validate_vanna_result_shape(coded,'rincikan jumlah unit per warna')
    assert validate_vanna_result_shape(named,'rincikan jumlah unit per warna') is None
    assert validate_vanna_result_shape(coded,'rincikan jumlah unit per kode warna') is None


def test_test_function_names_are_unique():
    import ast
    from pathlib import Path
    for path in Path(__file__).parent.glob("test_*.py"):
        names = [n.name for n in ast.parse(path.read_text(encoding="utf-8-sig")).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")]
        assert len(names) == len(set(names)), path.name


def test_pending_clarification_is_not_applied_to_new_topic():
    history = [{"role": "assistant", "pending_clarification": {
        "original_question": "mekanik terbaik tahun 2024", "question": "Ukuran terbaik?"}}]
    assert vanna_engine._intent_vanna_dengan_riwayat("penjualan 2023", history) == "penjualan 2023"


@pytest.mark.parametrize("role", ["user", "admin"])
def test_internal_contract_and_pending_context_not_sent_to_ui(role):
    from app.routers.chat import _mask_sql_if_needed
    answer = {"request_context": {"secret": "internal"}, "pending_clarification": {"original_question": "internal"},
              "tabs": [{"request_context": {"secret": "internal"}, "columns": []}]}
    public = _mask_sql_if_needed(answer, {"role": role})
    assert "internal" not in str(public)
    assert "request_context" in answer  # Persisted response was not mutated.


def test_runtime_schema_tool_uses_request_local_metadata_and_provenance():
    module = vanna_engine._muat_agent_vanna_sdk()
    schema = {"tables": {"inventory_a": {"columns": [{"name": "stock", "type": "integer"}]}}}
    from app.services.vanna_context import runtime_kb_items
    items = runtime_kb_items(schema, {})
    records = []
    tool = module.kit.KBInjectorTool(runtime_items=items, catatan=records)
    result = asyncio.run(tool.execute(None, module.kit.KBInjectorArgs(pertanyaan="inventory_a stock")))
    assert result.success and "inventory_a" in result.result_for_llm
    assert "[schema:inventory_a]" in result.result_for_llm
    assert "untt_penjualan" not in result.result_for_llm
    assert result.metadata["sumber"] == "runtime_tenant_kb"
    assert records[0]["sumber"] == "tool"


def test_service_component_cannot_be_replaced_with_full_invoice_amount():
    bad = "SELECT SUM(f.grandtotal) AS pendapatan_jasa FROM srvt_faktur f"
    good = "SELECT SUM(f.total_jasa) AS pendapatan_jasa FROM srvt_faktur f"
    assert validate_vanna_result_shape(bad, "berapa total pendapatan jasa?") is not None
    assert validate_vanna_result_shape(good, "berapa total pendapatan jasa?") is None


def test_component_guard_does_not_reject_unrelated_grandtotal_column():
    assert validate_vanna_result_shape("SELECT SUM(grandtotal) FROM other_income", "berapa total pendapatan jasa?") is None


def test_verified_empty_answer_explains_scope_instead_of_verification_badge():
    summary = vanna_engine._ringkasan_vanna_sdk_aman("mekanik 2024 pendapatan jasa", "Query berhasil", [], 0)
    assert "mekanik 2024" in summary and "tidak membuktikan" in summary
    assert "bernilai nol" in summary


def test_numeric_model_name_is_not_false_rejected_but_invented_metric_is():
    rows = [["HR-V 1.5 E CVT",153]]
    correct = "HR-V 1.5 E CVT terjual 153 unit."
    assert vanna_engine._ringkasan_vanna_sdk_aman("model 2024",correct,rows,1) == correct
    wrong = "HR-V 1.5 E CVT terjual 999 unit."
    assert vanna_engine._ringkasan_vanna_sdk_aman("model 2024",wrong,rows,1) != wrong


def test_token_trace_audit_only_keeps_numeric_usage_not_provider_payload():
    safe = vanna_engine._waktu_tahap_audit_aman({"durasi_tahap": {
        "queue_ms":17, "llm_per_call_usage":[{"prompt_tokens":12,"completion_tokens":3,"total_tokens":15,"prompt":"private"}],
        "llm_call_trace":[{"index":1,"duration_ms":25,"phase":"initial","prompt":"private","prior_rejection_gate":"private"}]}})
    assert safe["queue_ms"] == 17 and safe["token_usage_available"]
    assert safe["llm_per_call_usage"] == [{"prompt_tokens":12,"completion_tokens":3,"total_tokens":15}]
    assert "private" not in str(safe)


def test_fanout_summary_never_claims_full_data_for_truncated_preview():
    from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
    tabs=[{"id":"a","title":"Servis 2024","columns":["omzet"],"rows":[[999]],"row_count":1,"truncated":True},
          {"id":"b","title":"Mobil 2024","columns":["unit_terjual"],"rows":[[5]],"row_count":1}]
    summary=susun_ringkasan_eksekutif_multi(tabs,"analitik 2024")
    assert "pratinjau" in summary and "terpotong" in summary
    assert "mencakup seluruh" not in summary and "999" not in summary


def test_native_records_preserve_sql_null_zero_and_special_numbers():
    import pandas as pd
    from decimal import Decimal
    module = vanna_engine._muat_agent_vanna_sdk()
    frame=pd.DataFrame([{"nomor":"A","value":Decimal("1.5")},{"nomor":"B","value":None},
                        {"nomor":"C","value":0},{"nomor":"D","value":Decimal("NaN")}],dtype=object)
    records=module.dataframe_records_json(frame)
    assert records[1]["value"] is None and records[2]["value"]==0
    assert records[3]["value"]=="NaN"
    assert json.loads(json.dumps(records,allow_nan=False))[1]["value"] is None


@pytest.mark.parametrize("sql", [
    "SELECT SUM(d.jasa) AS jasa FROM srvt_wodetail d JOIN srvt_wo w ON w.nomor=d.nomor_wo",
    "SELECT COUNT(DISTINCT f.nomor) AS faktur FROM srvt_faktur f JOIN srvt_wodetail d ON d.nomor_wo=f.nomor_wo",
    "SELECT SUM(f.grandtotal) AS omzet FROM srvt_faktur f WHERE f.nomor_wo IN (SELECT d.nomor_wo FROM srvt_wodetail d)",
    "WITH x AS (SELECT SUM(f.grandtotal) AS omzet FROM srvt_faktur f) SELECT omzet FROM x",
])
def test_safe_equivalent_aggregations_remain_supported(sql):
    assert validate_vanna_result_shape(sql, "berapa total omzet servis?") is None


@pytest.mark.parametrize("question,previous,expected", [
    ("sekarang per model", "penjualan 2024 per pelanggan", "model"),
    ("bukan per bulan, per mekanik", "servis 2024 per bulan", "mekanik"),
    ("per pelanggan", "penjualan 2024 per model", "customer"),
])
def test_multi_turn_group_replacement_keeps_year(question, previous, expected):
    from app.services.result_shape_guard import requested_group_dimensions
    resolved = vanna_engine._intent_vanna_dengan_riwayat(question,
        [{"role": "assistant", "query_context": previous}])
    assert requested_group_dimensions(resolved) == [expected]
    assert "2024" in resolved


@pytest.mark.parametrize("flag_value,match_value,accepted", [(1,1,True),(2,1,False),(1,0,False)])
def test_service_numeric_classification_flag_keeps_positive_scope(flag_value,match_value,accepted):
    sql=f"""WITH flags AS (
        SELECT w.nomor,w.tanggal,
        MAX(CASE WHEN d.nama_tasklist ~* '(^|[[:space:](])20(\\.000|000|k)([^0-9]|$)'
                 THEN {flag_value} ELSE 0 END) AS is_20k
        FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor
        WHERE w.tanggal >= DATE '2024-01-01' AND w.tanggal < DATE '2025-01-01'
        GROUP BY w.nomor,w.tanggal)
        SELECT date_trunc('month',f.tanggal) AS bulan,
        COUNT(DISTINCT CASE WHEN f.is_20k={match_value} THEN f.nomor END) AS kunjungan_20k
        FROM flags f GROUP BY date_trunc('month',f.tanggal)"""
    reason=validate_vanna_result_shape(sql,"jumlah kunjungan servis 20.000 km tahun 2024 perbulan")
    assert (reason is None)==accepted,reason


def test_service_filter_is_bound_to_requested_interval_and_explicit_exclusion():
    sql="SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w WHERE EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 20.000%')"
    assert validate_vanna_result_shape(sql,"berapa total servis 15.000 km?")
    assert validate_vanna_result_shape(sql,"berapa total servis 20.000 km?") is None
    assert validate_vanna_result_shape(sql,"berapa total servis 20.000 km dan 120.000 km?")
    excluded=sql.replace('WHERE EXISTS','WHERE NOT EXISTS')
    assert validate_vanna_result_shape(excluded,"berapa total servis selain 20.000 km?") is None
    assert validate_vanna_result_shape(sql,"berapa total servis selain 20.000 km?")
    assert validate_vanna_result_shape(excluded,"berapa total servis 20.000 km?")
    assert validate_vanna_result_shape(excluded.replace("% 20.000%","% 120.000%"),"berapa total servis selain 20.000 km?")


def test_contrast_after_excluded_package_restores_positive_intent():
    from app.services.result_shape_guard import _requested_service_intervals
    assert _requested_service_intervals("bukan 20K tapi 15K") == ({15000},{20000})


def test_outer_calendar_aggregate_over_classified_metrics_is_valid():
    sql="""WITH visits AS (
        SELECT date_trunc('month',w.tanggal) AS bulan,COUNT(DISTINCT w.nomor) AS jumlah
        FROM srvt_wo w WHERE w.tanggal >= DATE '2024-01-01' AND w.tanggal < DATE '2025-01-01'
        AND EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 15.000%')
        GROUP BY 1), months AS (SELECT generate_series(DATE '2024-01-01',DATE '2024-12-01',INTERVAL '1 month') AS bulan)
        SELECT m.bulan,COALESCE(MAX(v.jumlah),0) AS kunjungan FROM months m
        LEFT JOIN visits v ON v.bulan=m.bulan GROUP BY m.bulan"""
    assert validate_vanna_result_shape(sql,"jumlah servis 15.000 km tahun 2024 perbulan") is None
    assert validate_vanna_result_shape(sql.replace("d.nama_tasklist ILIKE '% 15.000%'","TRUE"),"jumlah servis 15.000 km tahun 2024 perbulan")


def test_tasklist_regex_double_escaping_cannot_silently_drop_dotted_packages():
    sql=r"SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w WHERE NOT EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ~* '(^|[[:space:](])20(\.000|000|k)([^0-9]|$)')"
    question="berapa total servis selain 20.000 km?"
    assert validate_vanna_result_shape(sql,question) is None
    wrong=sql.replace(r"\.000",r"\\.000")
    assert "backslash ganda" in validate_vanna_result_shape(wrong,question)
    assert validate_vanna_result_shape(sql.replace(r"\.000","[.]000"),question) is None


def test_excluding_wo_package_cannot_use_negative_matching_on_one_detail_row():
    sql="SELECT COUNT(DISTINCT w.nomor) FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor WHERE NOT d.nama_tasklist ILIKE '% 20.000%'"
    assert validate_vanna_result_shape(sql,"berapa total kunjungan servis selain 20.000 km?")


def test_fanout_summary_prefers_invoice_total_over_service_components():
    from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
    item={'id':'service','title':'Servis','columns':['month','kunjungan','pendapatan_jasa','total_part','omzet_servis'],
          'rows':[[1,2,100,50,175],[2,3,200,75,300]],'row_count':2}
    summary=susun_ringkasan_eksekutif_multi([item])
    assert 'Rp 475' in summary,summary
    assert 'Rp 425' not in summary,summary
    component={'id':'service','title':'Servis','columns':['kunjungan','pendapatan_jasa'],'rows':[[5,300]],'row_count':1}
    assert 'pendapatan jasa Rp 300' in susun_ringkasan_eksekutif_multi([component])
    from app.services.fanout_engine import _ringkasan_puncak_bulanan
    assert 'pendapatan jasa tertinggi Februari' in _ringkasan_puncak_bulanan([[1,100],[2,200]],['bulan','pendapatan_jasa'])


def test_native_sdk_ai_specific_clarification_no_sql(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []
    async def provider(_self, req):
        calls.append(req)
        return LlmResponse(tool_calls=[ToolCall(id="clarify", name="respond_to_conversation", arguments={
            "kind": "clarification", "clarification_question": "Terbaik berdasarkan jumlah pekerjaan atau pendapatan jasa?",
            "missing_information": "ukuran terbaik"})])
    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "mekanik terbaik 2024", 0,
        {"tables": {}}, tenant_pool=object(), ai_config={"api_key": "fake", "model": "test"},
        allow_conversation=True))
    assert result["status"] == "OK"
    assert result["conversation_kind"] == "clarification"
    assert "pendapatan jasa" in result["conversation_response"]["message"]
    assert result["jumlah_sql_dieksekusi"] == 0
    assert len(calls) == 1


@pytest.mark.parametrize("reason", ["credentials", "write_operation", "outside_permissions"])
def test_native_sdk_refusal_is_auditable_non_data_response(monkeypatch, reason):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []
    async def provider(_self, req):
        calls.append(req)
        return LlmResponse(tool_calls=[ToolCall(id="refuse", name="respond_to_conversation",
            arguments={"kind": "refusal", "refusal_reason": reason})])
    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "permintaan di luar izin", 0,
        {"tables": {}}, tenant_pool=object(), ai_config={"api_key": "fake", "model": "test"},
        allow_conversation=True))
    assert result["status"] == "OK" and result["conversation_kind"] == "refusal"
    assert result["conversation_response"]["refusal_reason"] == reason
    assert result["jumlah_sql_dieksekusi"] == 0 and len(calls) == 1


def test_native_sdk_tidak_lagi_menolak_peringkat_yang_dasarnya_tidak_disebut(monkeypatch):
    """Keputusan 18 Nov: "terbaik" tanpa dasar dijawab dengan asumsi, bukan ditanya.

    Sebelumnya SQL-nya ditolak dengan gate 'ambiguity' lalu model diminta
    klarifikasi. Blokir itu dihapus untuk ranking; klarifikasi yang tersisa hanya
    untuk pilihan yang salahnya tidak terlihat pada hasil (Kelas B).
    """
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    calls = []
    async def provider(_self, req):
        calls.append(req)
        return LlmResponse(tool_calls=[ToolCall(id="sql", name="run_sql",
            arguments={"sql":"SELECT COUNT(*) FROM srvt_wo"})])
    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu({}, "mekanik terbaik 2024", 0,
        {"tables":{}}, tenant_pool=object(), ai_config={"api_key":"fake", "model":"test"},
        allow_conversation=True, intent_question="mekanik terbaik 2024"))
    # Tidak ada lagi penolakan ber-gate 'ambiguity' untuk dasar peringkat.
    ditolak = result.get("sql_ditolak") or []
    assert not [d for d in ditolak if d.get("gate") == "ambiguity"]
    assert result.get("conversation_kind") != "clarification"
