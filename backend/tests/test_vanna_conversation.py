import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.services import vanna_engine
from app.services.conversation_intent import (
    CONVERSATION_REPLIES, ConversationResponseArgs, VannaOutputError,
    build_conversation_tool, pure_social_kind,
)


@pytest.mark.parametrize("question", [
    "kasih dalam bentuk perbulan",
    "kasih saya dalam bentuk per bulan.. bukan per tahun",
])
def test_refine_menerapkan_tahun_awal_ke_kedua_domain(question):
    origin = "berikan laporan perbandingan servis 15000km vs penjualan 2024"
    effective = vanna_engine._intent_vanna_dengan_riwayat(question, [
        {"role": "user", "text": origin},
    ])
    domains = vanna_engine._fanout_multi_domain_vanna(effective)
    assert {d["id"] for d in domains} == {"sub_servis", "sub_mobil"}
    for domain in domains:
        scope = domain["_shape_question"]
        assert "per bulan" in scope and "per tahun" not in scope
        assert "2024" in scope
    assert "15000" in effective


def test_refine_tahun_baru_diterapkan_ke_dua_domain_hanya_jika_disebut():
    effective = vanna_engine._intent_vanna_dengan_riwayat(
        "loh kok malah tiap tahun? saya maunya per bulan dalam tahun 2024", [
            {"role": "assistant", "query_context":
             "perbandingan servis 15000km vs penjualan 2023; per bulan"},
        ])
    domains = vanna_engine._fanout_multi_domain_vanna(effective)
    assert len(domains) == 2
    assert all("2024" in d["_shape_question"] for d in domains)
    assert "2023" not in effective
    assert "per tahun" not in effective


def test_refine_menggunakan_konteks_terstruktur_meski_pertanyaan_asal_sudah_lama():
    effective = vanna_engine._intent_vanna_dengan_riwayat("perbulan", [
        {"role": "user", "text": "kasih per tahun"},
        {"role": "assistant", "query_context":
         "perbandingan servis 15000km vs penjualan 2024; per tahun"},
    ])
    assert len(vanna_engine._fanout_multi_domain_vanna(effective)) == 2
    assert "per tahun" not in effective


def test_riwayat_lama_tanpa_konteks_terstruktur_melewati_refine_yang_bukan_topik():
    effective = vanna_engine._intent_vanna_dengan_riwayat("perbulan", [
        {"role": "user", "text": "perbandingan servis 15000km vs penjualan 2024"},
        {"role": "assistant", "text": "jawaban lama"},
        {"role": "user", "text": "kasih dalam bentuk perbulan"},
        {"role": "assistant", "text": "hasil per tahun yang keliru"},
        {"role": "user", "text": "kasih saya per bulan.. bukan per tahun"},
    ])
    assert len(vanna_engine._fanout_multi_domain_vanna(effective)) == 2
    assert "15000" in effective and "2024" in effective


@pytest.mark.parametrize("question,origin,dimension", [
    ("per pelanggan", "laporan penjualan 2024", "customer"),
    ("per mekanik", "laporan servis 2025", "mekanik"),
    ("per model", "laporan penjualan 2024", "model"),
])
def test_label_dimensi_tidak_dianggap_topik_baru(question, origin, dimension):
    effective = vanna_engine._intent_vanna_dengan_riwayat(question, [
        {"role": "user", "text": origin},
    ])
    assert origin in effective
    assert dimension in vanna_engine.requested_group_dimensions(effective)


def test_engine_memuat_riwayat_milik_user_sebelum_memilih_fanout(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {"status": "DITOLAK"})
    history = AsyncMock(return_value=[{
        "role": "assistant", "query_context":
        "perbandingan servis 15000km vs penjualan 2024",
    }])
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir", history)
    core = SimpleNamespace(fetchval=AsyncMock(return_value=42), fetchrow=AsyncMock(return_value=None))
    with pytest.raises(vanna_engine.SqlGuardError):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            core, manager, {"user_id": 5, "username": "tester01"},
            "kasih dalam bentuk perbulan", "TST_01", 42))
    assert core.fetchval.await_args.args[1:] == (42, 5, "TST_01")
    assert history.await_args.kwargs["limit"] == 12
    assert agent.jalankan_satu.await_count == 2
    scopes = [c.kwargs["intent_question"] for c in agent.jalankan_satu.await_args_list]
    assert all("per bulan" in s for s in scopes)
    assert sum("2024" in s for s in scopes) == 2
    assert all(not c.kwargs.get("allow_conversation") for c in agent.jalankan_satu.await_args_list)


def test_riwayat_duniamilik_orang_lain_tidak_dipakai(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {"status": "OK"})
    history = AsyncMock()
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir", history)
    with pytest.raises(VannaOutputError):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            SimpleNamespace(fetchval=AsyncMock(return_value=None), fetchrow=AsyncMock(return_value=None)), manager,
            {"user_id": 5, "username": "tester01"}, "perbulan", "TST_01", 999))
    history.assert_not_awaited()
    assert agent.jalankan_satu.await_args.kwargs["intent_question"] == "per bulan"


def test_audit_menyimpan_sql_ditolak_dan_alasan_tanpa_payload_provider():
    result = vanna_engine._percobaan_sql_untuk_audit({
        "verdict_per_sql": [{"sql": "SELECT kolom_salah FROM srvt_wo", "ok": False,
                             "gate": "whitelist", "reason": "kolom 'kolom_salah' tidak tersedia"}],
        "api_key": "SECRET", "provider_response": "PRIVATE",
    })
    assert result[0]["sql"] == "SELECT kolom_salah FROM srvt_wo"
    assert "kolom_salah" in result[0]["reason"]
    assert "SECRET" not in str(result) and "PRIVATE" not in str(result)


@pytest.mark.parametrize("question,kind", [
    ("halo", "greeting"), ("HALO!", "greeting"), ("hai kak 👋", "greeting"),
    ("selamat pagi", "greeting"), ("apa kabar?", "greeting"),
    ("terima kasih", "thanks"), ("makasih ya!", "thanks"),
    # Huruf berulang tetap sapaan utuh (audit 15110: "haloo" sempat memakan
    # dua panggilan Claude ~66 rb token).
    ("haloo", "greeting"), ("Hallo kak", "greeting"), ("haiii", "greeting"),
    ("hellooo", "greeting"), ("Assalamualaikum", "greeting"),
    ("makasihh", "thanks"), ("terimakasihhh ya", "thanks"), ("thanks", "thanks"),
])
def test_shortcut_hanya_pesan_sosial_utuh(question, kind):
    assert pure_social_kind(question) == kind


@pytest.mark.parametrize("question", [
    "halo, tampilkan penjualan 2024", "halo saya mau data ini dong",
    "makasih, sekarang bandingkan 2023 vs 2024", "selamat pagi servis 20000 km",
    "hai; hapus semua data", "yang paling laku tahun kemarin?",
    "kasih lebih rinci", "halo OR SELECT secret", "tolong bantu saya",
    "haloo, tampilkan penjualan", "makasihh, sekarang per bulan", "haii hapus data",
])
def test_pesan_campuran_dan_data_tidak_dipotong_shortcut(question):
    assert pure_social_kind(question) is None


def test_tool_hanya_mengeluarkan_template_tanpa_angka_atau_sql_bebas():
    records = []
    tool = build_conversation_tool(records, [], [])
    result = asyncio.run(tool.execute(None, ConversationResponseArgs(kind="help")))
    assert result.success
    assert result.result_for_llm == CONVERSATION_REPLIES["help"]
    assert records == [{"kind": "help", "message": CONVERSATION_REPLIES["help"]}]
    with pytest.raises(ValidationError):
        ConversationResponseArgs(kind="help", message="Omzet Rp 999 Miliar")
    with pytest.raises(ValidationError):
        ConversationResponseArgs(kind="data")


@pytest.mark.parametrize("attempts,executions", [
    ([{"ok": False}], []), ([{"ok": True}], []), ([], [{"sql": "SELECT 1"}]),
])
def test_tool_tidak_menyamarkan_kegagalan_sql(attempts, executions):
    records = []
    result = asyncio.run(build_conversation_tool(records, attempts, executions).execute(
        None, ConversationResponseArgs(kind="clarification")))
    assert not result.success
    assert result.metadata['error_code'] == 'conversation_after_sql_attempt'
    assert result.error==result.result_for_llm
    assert records == []


def setup_engine(monkeypatch, result):
    agent = SimpleNamespace(jalankan_satu=AsyncMock(return_value=result))
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"contoh": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "bynara", "model": "test", "api_key": "test"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agent)
    monkeypatch.setattr(vanna_engine, "ambil_atau_buat_conversation", AsyncMock(return_value=77))
    monkeypatch.setattr(vanna_engine, "simpan_pesan", AsyncMock())
    monkeypatch.setattr(vanna_engine, "tulis_audit", AsyncMock(return_value=91))
    manager = SimpleNamespace(get_pool=AsyncMock(return_value=object()))
    return agent, manager


def ask(manager, question, conversation_id=None):
    return asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        SimpleNamespace(fetchrow=AsyncMock(return_value=None)), manager,
        {"user_id": 5, "username": "tester01"},
        question, "TST_01", conversation_id))


def test_role_scope_denial_returns_conversational_refusal_and_passes_full_schema(monkeypatch):
    full_schema = {"tables": {"untt_penjualan": {}}}
    agent, manager = setup_engine(monkeypatch, {
        "status": "DITOLAK", "sql_ditolak": [
            {"sql": "SELECT nomor FROM srvt_wo", "gate": "whitelist",
             "role_scope_rejection": True}],
        "jumlah_sql_dicek_verifier": 1, "jumlah_ditolak_verifier": 1,
        "jumlah_lolos_verifier": 0, "jumlah_sql_dieksekusi": 0,
    })
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"untt_penjualan": {}}}, [], True,
                      full_schema, {})))
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        SimpleNamespace(fetchrow=AsyncMock(return_value=None)), manager,
        {"user_id": 5, "username": "tester01", "role": "sales_manager"},
        "tampilkan data servis", "TST_01"))
    assert response["source"] == "conversational"
    assert response["conversation_kind"] == "refusal"
    assert response["refusal_reason"] == "outside_permissions"
    assert "di luar hak akses" in response["ringkasan"]
    assert agent.jalankan_satu.await_args.kwargs["role_scope_schema"] == full_schema


def test_role_scope_denial_with_authorized_result_is_partial_not_failure(monkeypatch):
    full_schema = {"tables": {"untt_penjualan": {}, "srvt_wo": {}}}
    result = {
        "status": "OK", "sql_final": "SELECT nomor FROM untt_penjualan",
        "sql_final_kolom": ["nomor"], "sql_final_baris": [{"nomor": "P-1"}],
        "sql_final_n_baris": 1, "durasi_s": 0.01, "jawaban_teks": "Satu hasil tersedia.",
        "jumlah_sql_dicek_verifier": 2, "jumlah_ditolak_verifier": 1,
        "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
        "sql_ditolak": [{"sql": "SELECT nomor FROM srvt_wo", "gate": "whitelist",
                          "role_scope_rejection": True}],
    }
    agent, manager = setup_engine(monkeypatch, result)
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"untt_penjualan": {}}}, [], True,
                      full_schema, {})))
    monkeypatch.setattr(vanna_engine, "_ringkasan_vanna_sdk_aman",
                        lambda *args, **kwargs: "Hasil penjualan tersedia.")
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        SimpleNamespace(fetchrow=AsyncMock(return_value=None)), manager,
        {"user_id": 5, "username": "tester01", "role": "sales_manager"},
        "tampilkan penjualan 2024", "TST_01"))
    assert response["is_partial"] is True
    assert "di luar hak akses role tidak disertakan" in response["ringkasan"]
    assert response.get("failure") is None
    assert agent.jalankan_satu.await_args.kwargs["role_scope_schema"] == full_schema


def test_scope_refusal_classifier_does_not_hide_other_failures():
    assert vanna_engine._penolakan_hanya_scope_role({
        "status": "DITOLAK", "sql_ditolak": [{"role_scope_rejection": True}],
        "jumlah_sql_dicek_verifier": 1})
    assert not vanna_engine._penolakan_hanya_scope_role({
        "status": "DITOLAK", "sql_ditolak": [
            {"role_scope_rejection": True}, {"role_scope_rejection": False}],
        "jumlah_sql_dicek_verifier": 2})
    assert not vanna_engine._penolakan_hanya_scope_role({
        "status": "DITOLAK", "failure": {"code": "generation_failure"},
        "sql_ditolak": [{"role_scope_rejection": True}],
        "jumlah_sql_dicek_verifier": 1})


def test_invalid_native_tool_arguments_are_technical_failure_not_sql_verifier(monkeypatch):
    _,manager=setup_engine(monkeypatch,{'status':'DITOLAK','sql_ditolak':[],
        'durasi_tahap':{'tool_rejections':[{'tool':'explain_previous_result','kind':'arguments',
            'reason':'Kirim objek JSON lengkap dengan tab_ids dan explanation.'}]}})
    with pytest.raises(VannaOutputError,match='argumen tool'):
        ask(manager,'mengapa hasil servis 2024 kosong?')


def test_halo_tidak_memanggil_tenant_provider_atau_sql_dan_tetap_audit(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {})
    response = ask(manager, "halo", 44)
    agent.jalankan_satu.assert_not_awaited()
    manager.get_pool.assert_not_awaited()
    vanna_engine.resolve_tenant.assert_not_awaited()
    vanna_engine.resolve_ai_config.assert_not_awaited()
    assert response["source"] == "conversational"
    assert response["sql"] == ""
    assert response["rows"] == []
    assert response["is_conversational_text"]
    assert response["query_id"] == 91
    assert vanna_engine.simpan_pesan.await_count == 2
    assert vanna_engine.ambil_atau_buat_conversation.await_args.kwargs["conversation_id"] == 44
    audit = vanna_engine.tulis_audit.await_args.kwargs
    assert audit["ai_json_filter"]["category"] == "conversational"
    assert audit["generated_sql"] is None


def test_pesan_campuran_utuh_diserahkan_ke_vanna(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {"status": "OK"})
    question = "halo, tampilkan penjualan 2024 per model"
    with pytest.raises(VannaOutputError):
        ask(manager, question)
    call = agent.jalankan_satu.await_args
    assert call.args[1] == question
    assert call.kwargs["intent_question"] == question
    assert call.kwargs["allow_conversation"] is True
    assert call.kwargs["kb_tool_enabled"] is True
    assert vanna_engine.tulis_audit.await_args.kwargs["ai_json_filter"]["category"] == "generation_error"


def test_respons_tool_diterima_tanpa_percaya_narasi_model(monkeypatch):
    _, manager = setup_engine(monkeypatch, {
        "status": "OK", "conversation_kind": "clarification",
        "jawaban_teks": "Omzet fiktif Rp 999 Miliar",
    })
    response = ask(manager, "halo, saya mau data ini dong")
    assert response["intent"] == "ambiguous"
    assert response["ringkasan"] == CONVERSATION_REPLIES["clarification"]
    assert response["conversation_origin"] == "vanna_tool"


@pytest.mark.parametrize("bad", [
    {"jumlah_sql_dicek_verifier": 1}, {"jumlah_sql_dieksekusi": 1},
    {"jumlah_ditolak_verifier": 1}, {"sql_final": "SELECT 1"},
    {"conversation_kind": "bogus"}, {"status": "PARTIAL"},
])
def test_sql_tidak_bisa_lolos_dengan_label_percakapan(monkeypatch, bad):
    _, manager = setup_engine(monkeypatch, {
        "status": "OK", "conversation_kind": "help", **bad,
    })
    with pytest.raises(VannaOutputError):
        ask(manager, "tolong bantu saya")


def test_penolakan_sql_asli_tetap_ditolak(monkeypatch):
    _, manager = setup_engine(monkeypatch, {
        "status": "DITOLAK", "conversation_kind": "help",
        "sql_ditolak": [{"gate": "whitelist", "reason": "tabel terlarang"}],
    })
    with pytest.raises(vanna_engine.SqlGuardError, match="whitelist"):
        ask(manager, "tolong tampilkan data rahasia")


def test_riwayat_tidak_memaksa_sapaan_memanggil_sql():
    prompt = vanna_engine._prompt_vanna_dengan_riwayat(
        "halo, kasih lebih rinci", [{"role": "user", "text": "penjualan 2024"}])
    assert "Jika pertanyaan baru meminta data" in prompt
    assert "penjualan 2024" in prompt
    assert prompt.endswith("Pertanyaan baru: halo, kasih lebih rinci")


def test_perbandingan_lanjutan_membawa_tahun_dari_riwayat_ke_verifier():
    from app.services.result_shape_guard import (
        comparison_coverage_error, requested_comparison_years, validate_requested_result_shape)
    question = "makasih, bandingkan dengan 2023 per bulan"
    intent = vanna_engine._intent_vanna_dengan_riwayat(question, [
        {"role": "user", "text": "halo, tampilkan penjualan 2024 per bulan"},
        {"role": "assistant", "text": "hasil 12 bulan"},
    ])
    assert intent.startswith(question)
    assert set(requested_comparison_years(intent)) == {"2023", "2024"}
    sql_2023 = ("SELECT DATE_TRUNC('month', tanggal) AS bulan, COUNT(*) AS jumlah "
                "FROM untt_penjualan WHERE tanggal >= '2023-01-01' AND tanggal < '2024-01-01' "
                "GROUP BY DATE_TRUNC('month', tanggal)")
    # Satu tahun sah sebagai bagian jawaban (PROGRES 3fv), tetapi tidak pernah menjawab perbandingan
    # sendirian: tahun riwayat 2024 yang belum tercakup ditolak oleh pemeriksaan kelengkapan.
    assert validate_requested_result_shape(sql_2023, intent) is None
    assert 'tahun 2024' in comparison_coverage_error(intent, [sql_2023])


def test_engine_meneruskan_konteks_perbandingan_ke_prompt_dan_guard(monkeypatch):
    agent, manager = setup_engine(monkeypatch, {"status": "OK"})
    history = [{"role": "user", "text": "penjualan 2024 per bulan"}]
    monkeypatch.setattr(vanna_engine, "ambil_riwayat_percakapan_terakhir",
                        AsyncMock(return_value=history))
    core = SimpleNamespace(fetchval=AsyncMock(return_value=42), fetchrow=AsyncMock(return_value=None))
    with pytest.raises(VannaOutputError):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            core, manager, {"user_id": 5, "username": "tester01"},
            "makasih, bandingkan dengan 2023 per bulan", "TST_01", 42))
    call = agent.jalankan_satu.await_args
    assert "Konteks perbandingan: bandingkan tahun 2024 vs 2023" in call.args[1]
    assert "Konteks perbandingan: bandingkan tahun 2024 vs 2023" in call.kwargs["intent_question"]
    assert call.kwargs["skip_final_after_verified_sql"] is True


@pytest.mark.parametrize("question", [
    "halo", "penjualan 2023", "bandingkan 2022 vs 2023 per bulan",
    "bandingkan servis 2023 per bulan",
])
def test_konteks_tidak_mengubah_pertanyaan_mandiri_atau_topik_baru(question):
    assert vanna_engine._intent_vanna_dengan_riwayat(question, [
        {"role": "user", "text": "penjualan 2024 per bulan"},
    ]) == question


def test_agent_vanna_asli_memilih_tool_percakapan_satu_panggilan_provider(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService

    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    requests = []

    async def provider(_self, request):
        requests.append(request)
        return LlmResponse(tool_calls=[ToolCall(
            id="conv-1", name="respond_to_conversation", arguments={"kind": "help"})])

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu(
        {}, "Bisa jelaskan cara menggunakan asisten ini?", 0, {"tables": {}},
        ai_config={"api_key": "not-a-real-key", "model": "test"},
        tenant_pool=object(), allow_conversation=True, kb_tool_enabled=False))
    assert result["status"] == "OK", result
    assert result["conversation_kind"] == "help"
    assert result["sql_final"] is None
    assert result["jumlah_sql_dicek_verifier"] == 0
    assert result["jumlah_sql_dieksekusi"] == 0
    assert len(requests) == 1
    # Instruksi routing dikirim sekali, lewat deskripsi tool, bukan diulang di system prompt.
    alat = {t.name: t for t in requests[0].tools}
    assert "MAKSUD SELURUH PESAN" in alat["respond_to_conversation"].description
    assert "MAKSUD SELURUH PESAN" not in requests[0].system_prompt
    assert result["durasi_tahap"]["llm_bypassed_calls"] == 1


def test_fanout_gets_only_result_selection_not_social_conversation(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.integrations.openai import OpenAILlmService

    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)
    requests = []

    async def provider(_self, request):
        requests.append(request)
        return LlmResponse(content="Saya tidak menghasilkan SQL")

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    result = asyncio.run(module.jalankan_satu(
        {}, "penjualan 2024", 0, {"tables": {}},
        ai_config={"api_key": "not-a-real-key", "model": "test"},
        tenant_pool=object(), kb_tool_enabled=False))
    assert result["conversation_kind"] is None
    selector=next(t for t in requests[0].tools if t.name=='respond_to_conversation')
    assert selector.parameters['properties']['kind']['const']=='data_answer'


def test_agent_melaporkan_tahap_tanpa_isi_sensitif(monkeypatch):
    """Status per tahap untuk UI stream; isi pesan umum, tanpa SQL/data."""
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall

    module = vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module, "PAKAI_KB", False)

    async def provider(_self, request):
        return LlmResponse(tool_calls=[ToolCall(
            id="conv-1", name="respond_to_conversation", arguments={"kind": "help"})])

    monkeypatch.setattr(module, "panggil_llm_vanna_async_transport", provider)
    pesan = []

    async def catat(teks):
        pesan.append(teks)

    async def jalankan():
        token = module.PROGRES_AGENT.set(catat)
        try:
            return await module.jalankan_satu(
                {}, "Bisa jelaskan cara menggunakan asisten ini?", 0, {"tables": {}},
                ai_config={"api_key": "not-a-real-key", "model": "test"},
                tenant_pool=object(), allow_conversation=True, kb_tool_enabled=False)
        finally:
            module.PROGRES_AGENT.reset(token)

    result = asyncio.run(jalankan())
    assert result["status"] == "OK"
    assert pesan and pesan[0] == "AI sedang memahami pertanyaan dan menyusun langkah..."
    assert all("SELECT" not in p for p in pesan)


def test_progres_tanpa_callback_dan_callback_rusak_tidak_menggagalkan():
    module = vanna_engine._muat_agent_vanna_sdk()
    asyncio.run(module.lapor_progres("x"))

    async def rusak(_):
        raise RuntimeError("stream putus")

    async def jalankan():
        token = module.PROGRES_AGENT.set(rusak)
        try:
            await module.lapor_progres("x")
        finally:
            module.PROGRES_AGENT.reset(token)
    asyncio.run(jalankan())


def test_field_pemilihan_hasil_pada_kind_lain_dibuang_bukan_ditolak():
    from app.services.conversation_intent import conversation_fields_to_ignore
    kirim = {'kind': 'clarification', 'clarification_question': 'Maksudnya yang mana?', 'missing_information': 'dasar',
             'dugaan': ['a'], 'additional_result_ids': ['x'], 'result_titles': ['t']}
    assert set(conversation_fields_to_ignore(kirim)) == {'dugaan', 'additional_result_ids', 'result_titles'}
    assert conversation_fields_to_ignore({'kind': 'data_answer', 'result_id': 'rs1', 'dugaan': ['a']}) == []
    assert ConversationResponseArgs.model_validate({k: v for k, v in kirim.items()
                                                    if k not in conversation_fields_to_ignore(kirim)}).kind == 'clarification'


def test_instruksi_klarifikasi_meminta_bahasa_bisnis_tanpa_nama_teknis():
    from app.services.conversation_intent import CONVERSATION_ROUTING_INSTRUCTION
    assert 'bahasa bisnis' in CONVERSATION_ROUTING_INSTRUCTION
    # Contoh berformat kode TIDAK dimasukkan: tambahan itu membuat model gagal mengirim JSON pemilihan hasil
    # (A/B 2026-11-30: kasus pembelian 0/4 dengan contoh, 3/3 tanpa contoh; lihat PROGRES 3fy).
    assert 'vw_detailprofit' not in CONVERSATION_ROUTING_INSTRUCTION


def test_pilihan_klarifikasi_ikut_tampil_bila_belum_disebut_pada_pertanyaan():
    from app.services.vanna_prompt import _dengan_pilihan
    opsi = ['Laporan detail profit (aksesori dikurangkan)', 'Dashboard profit (tanpa pengurangan aksesori)']
    teks = _dengan_pilihan('Laba dihitung dengan dasar yang mana?', opsi)
    assert teks.startswith('Laba dihitung dengan dasar yang mana?')
    assert '1. Laporan detail profit (aksesori dikurangkan)' in teks and '2. Dashboard profit' in teks


def test_pilihan_tidak_diulang_bila_sudah_ada_pada_pertanyaan_atau_kosong():
    from app.services.vanna_prompt import _dengan_pilihan
    q = 'Pilih: Laporan detail profit (aksesori dikurangkan) atau dashboard?'
    assert _dengan_pilihan(q, ['Laporan detail profit (aksesori dikurangkan)', 'Dashboard']) == q
    assert _dengan_pilihan('Yang mana?', None) == 'Yang mana?'
    assert _dengan_pilihan('Yang mana?', ['  ', '']) == 'Yang mana?'


def test_klarifikasi_tanpa_pertanyaan_disusun_aplikasi():
    # Audit 20163-20217 (10 Des): model mengirim missing_information tanpa clarification_question, ikut
    # menyalin result_id/supporting_answers kosong, dan ditolak enam kali berturut-turut.
    from app.services.conversation_intent import ConversationResponseArgs
    args = ConversationResponseArgs.model_validate({
        "kind": "clarification", "missing_information": "metrik dan periode", "result_id": None,
        "result_titles": [], "supporting_answers": []})
    assert args.clarification_question == "Agar datanya tepat, mohon sebutkan metrik dan periode."
    assert args.result_id is None and args.supporting_answers == []


def test_klarifikasi_tetap_menolak_result_id_berisi():
    import pytest
    from pydantic import ValidationError
    from app.services.conversation_intent import ConversationResponseArgs
    with pytest.raises(ValidationError):
        ConversationResponseArgs.model_validate({
            "kind": "clarification", "missing_information": "periode", "result_id": "hasil_1"})


def test_klarifikasi_tanpa_informasi_kurang_disusun_aplikasi():
    # Kebalikan kasus di atas: model mengirim clarification_question + clarification_options tanpa
    # missing_information dan ditolak berulang di beberapa run (rancangan bagian 24).
    from app.services.conversation_intent import ConversationResponseArgs
    args = ConversationResponseArgs.model_validate({
        "kind": "clarification", "clarification_question": "Nilai yang dimaksud omzet atau jumlah unit?",
        "clarification_options": ["omzet", "jumlah unit"]})
    assert args.missing_information == "Nilai yang dimaksud omzet atau jumlah unit"
    panjang = ConversationResponseArgs.model_validate({"kind": "clarification", "clarification_question": "x" * 400})
    assert len(panjang.missing_information) <= 160


def test_klarifikasi_lengkap_tidak_diubah_dan_kind_lain_tetap_ditolak():
    import pytest
    from pydantic import ValidationError
    from app.services.conversation_intent import ConversationResponseArgs
    args = ConversationResponseArgs.model_validate({
        "kind": "clarification", "clarification_question": "Periode yang mana?", "missing_information": "periode"})
    assert args.missing_information == "periode"
    with pytest.raises(ValidationError):
        ConversationResponseArgs.model_validate({"kind": "greeting", "clarification_question": "Periode yang mana?"})
