"""Ringkasan penolakan argumen tool: field/aturan tercatat, nilai tidak."""
from app.services.tool_arguments import validation_summary, validation_audit
from app.services.vanna_diagnostics import response_shape, safe_call_evidence


PYDANTIC_VALIDATOR = (
    "Invalid arguments: 1 validation error for ConversationResponseArgs\n"
    "  Value error, answer hanya untuk kind data_answer [type=value_error, "
    "input_value={'kind': 'refusal', 'answer': 'RAHASIA nomor 0812'}, input_type=dict]")
PYDANTIC_FIELD = (
    "Invalid arguments: 1 validation error for ConversationResponseArgs\n"
    "clarification_question\n"
    "  String should have at most 600 characters [type=string_too_long, "
    "input_value='RAHASIA panjang', input_type=str]")


def test_aturan_validator_dan_field_tercatat_tanpa_nilai():
    a = validation_summary(PYDANTIC_VALIDATOR, {'kind': 'refusal', 'answer': 'RAHASIA nomor 0812'})
    assert a == {'rules': ['answer_only_for_data_answer'], 'sent_keys': ['answer', 'kind'], 'kind': 'refusal'}
    b = validation_summary(PYDANTIC_FIELD, {'kind': 'clarification', 'clarification_question': 'RAHASIA panjang'})
    assert b['fields'] == [{'path': 'clarification_question', 'type': 'string_too_long'}]
    for hasil in (a, b, validation_audit(a), validation_audit(b)):
        assert 'RAHASIA' not in str(hasil) and '0812' not in str(hasil)


def test_audit_membuang_nama_field_dan_kind_aneh():
    bersih = validation_audit({'sent_keys': ['kind', 'DROP TABLE x', 'a' * 200],
                               'kind': 'hapus_data', 'rules': ['bocor'],
                               'fields': [{'path': 'x; rm', 'type': 'missing'}]})
    assert bersih == {'sent_keys': ['kind']}


def test_ukuran_keluaran_dan_token_reasoning_lolos_allowlist():
    from types import SimpleNamespace
    from vanna.core.tool import ToolCall
    resp = SimpleNamespace(content='halo', finish_reason='tool_calls',
                           tool_calls=[ToolCall(id='1', name='run_sql', arguments={'sql': 'SELECT 1'})],
                           usage={'completion_tokens': 388, 'reasoning_tokens': 300})
    shape = response_shape(resp)
    assert shape['content_chars'] == 4 and shape['output_tokens'] == 388 and shape['reasoning_tokens'] == 300
    assert shape['tool_args_chars'] > 0
    aman = safe_call_evidence({**shape, 'prompt_chars': {'system': 10, 'tools': 20, 'isi': 'bocor'}})
    assert aman['prompt_chars'] == {'system': 10, 'tools': 20}
    assert aman['reasoning_tokens'] == 300 and 'SELECT' not in str(aman)


def test_koreksi_menyebut_aturan_yang_dilanggar_tanpa_nilai_argumen():
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    module = _muat_agent_vanna_sdk()
    pesan = module.koreksi_argumen_tool_vanna('respond_to_conversation', PYDANTIC_VALIDATOR, None)
    assert pesan.startswith('Field answer hanya untuk kind data_answer')
    assert 'RAHASIA' not in pesan and '0812' not in pesan
    refusal = ("Invalid arguments: 1 validation error for ConversationResponseArgs\n"
               "  Value error, Penolakan harus menyebut kategori alasan, hanya untuk kind refusal "
               "[type=value_error, input_value={'kind': 'refusal'}, input_type=dict]")
    assert 'refusal_reason (credentials' in module.koreksi_argumen_tool_vanna('respond_to_conversation', refusal, None)
    # Galat lain tetap mendapat panduan umum.
    umum = module.koreksi_argumen_tool_vanna('respond_to_conversation', 'Invalid arguments: x', None)
    assert umum.startswith('Kirim ulang argumen sesuai kind')


def test_answer_dan_interpretasi_pada_balasan_non_data_diabaikan_bukan_ditolak():
    from app.services.conversation_intent import ConversationResponseArgs, conversation_fields_to_ignore
    refusal = ConversationResponseArgs.model_validate(
        {'kind': 'refusal', 'refusal_reason': 'outside_permissions', 'answer': 'teks model'})
    assert refusal.answer is None and refusal.refusal_reason == 'outside_permissions'
    bantuan = ConversationResponseArgs.model_validate(
        {'kind': 'help', 'answer': 'x', 'request_interpretation': {'action': 'new_topic'}})
    assert bantuan.answer is None and bantuan.request_interpretation is None
    assert conversation_fields_to_ignore({'kind': 'help', 'answer': 'x', 'request_interpretation': {}}) == \
        ['answer', 'request_interpretation']
    # Aturan yang mengubah makna tetap ditolak.
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ConversationResponseArgs.model_validate({'kind': 'refusal'})
    with pytest.raises(ValidationError):
        ConversationResponseArgs.model_validate({'kind': 'data_answer'})
    # data_answer tetap memakai answer.
    data = ConversationResponseArgs.model_validate({'kind': 'data_answer', 'result_id': 'r_123', 'answer': 'ok'})
    assert data.answer == 'ok'
    assert conversation_fields_to_ignore({'kind': 'data_answer', 'answer': 'ok'}) == []
