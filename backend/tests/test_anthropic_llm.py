"""Claude lewat SDK resmi untuk Agent Vanna dan panel admin (tanpa panggilan nyata)."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import anthropic_llm
from app.services.anthropic_llm import anthropic_base_url, usage_gaya_openai


@pytest.mark.parametrize("raw,akar", [
    (None, "https://api.anthropic.com"),
    ("", "https://api.anthropic.com"),
    ("https://api.anthropic.com/v1/messages", "https://api.anthropic.com"),
    ("https://api.anthropic.com/v1/messages/", "https://api.anthropic.com"),
    ("https://api.anthropic.com/v1", "https://api.anthropic.com"),
    (" https://gw.example.com/claude ", "https://gw.example.com/claude"),
])
def test_base_url_tersimpan_jadi_akar_sdk(raw, akar):
    assert anthropic_base_url(raw) == akar


def test_usage_anthropic_dibaca_pencatat_pemakaian():
    from app.services.ai_usage import normalize_cached_input, normalize_usage
    usage = SimpleNamespace(input_tokens=100, cache_read_input_tokens=900,
                            cache_creation_input_tokens=50, output_tokens=40)
    hasil = usage_gaya_openai(usage)
    assert hasil == {"prompt_tokens": 1050, "completion_tokens": 40,
                     "total_tokens": 1090, "cached_tokens": 900,
                     "cache_creation_tokens": 50}
    assert normalize_usage(hasil) == {"input": 1050, "output": 40, "total": 1090}
    assert normalize_cached_input(hasil, 1050) == 900
    assert usage_gaya_openai(None) is None


class _ClientPalsu:
    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []
        self.messages = SimpleNamespace(create=self._create)

    async def _create(self, **payload):
        self.payloads.append(payload)
        return self.responses.pop(0)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _request(messages, tools=None):
    from vanna.core.llm.models import LlmRequest
    from vanna.core.user.models import User
    return LlmRequest(messages=messages, tools=tools, temperature=0.2, max_tokens=4096,
                      system_prompt="sys", user=User(id="u", username="u"))


def test_layanan_claude_tanpa_temperature_dan_thinking_dikirim_balik(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolCall, ToolSchema

    thinking = SimpleNamespace(type="thinking", thinking="", signature="sig-1")
    tool_use = SimpleNamespace(type="tool_use", id="toolu_1", name="run_sql", input={"sql": "SELECT 1"})
    pertama = SimpleNamespace(content=[thinking, tool_use], stop_reason="tool_use",
                              usage=SimpleNamespace(input_tokens=10, output_tokens=5,
                                                    cache_read_input_tokens=0,
                                                    cache_creation_input_tokens=0))
    kedua = SimpleNamespace(content=[SimpleNamespace(type="text", text="Totalnya 1.")],
                            stop_reason="end_turn", usage=None)
    client = _ClientPalsu([pertama, kedua])
    dibuat = []

    def buat_client(api_key, base_url, *, timeout, max_retries):
        dibuat.append((api_key, base_url))
        return client
    monkeypatch.setattr(anthropic_llm, "_client", buat_client)

    layanan = anthropic_llm.buat_layanan_anthropic_vanna(
        model="claude-opus-5-5", api_key="k", base_url="https://api.anthropic.com/v1/messages")
    tools = [ToolSchema(name="run_sql", description="d", parameters={"type": "object"})]
    r1 = asyncio.run(layanan.send_request(_request([LlmMessage(role="user", content="berapa?")], tools)))
    assert r1.tool_calls[0].id == "toolu_1" and r1.finish_reason == "tool_calls"
    assert r1.usage["prompt_tokens"] == 10
    p1 = client.payloads[0]
    assert "temperature" not in p1
    # Prompt caching: tool terakhir, system, dan cache otomatis di ujung.
    assert p1["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert p1["system"] == [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}]
    assert p1["cache_control"] == {"type": "ephemeral"}
    # Belum ada hasil data terverifikasi: jawaban wajib lewat tool.
    assert p1["model"] == "claude-opus-5-5" and p1["tool_choice"] == {"type": "any"}

    # Putaran kedua: Vanna mengirim ulang pesan asisten tanpa blok thinking;
    # layanan harus mengembalikan isi asli (thinking + tool_use) apa adanya.
    riwayat = [
        LlmMessage(role="user", content="berapa?"),
        LlmMessage(role="assistant", content="", tool_calls=[
            ToolCall(id="toolu_1", name="run_sql", arguments={"sql": "SELECT 1"})]),
        LlmMessage(role="tool", content="1", tool_call_id="toolu_1"),
    ]
    r2 = asyncio.run(layanan.send_request(_request(riwayat, tools)))
    assert r2.content == "Totalnya 1." and r2.finish_reason == "stop"
    asisten = client.payloads[1]["messages"][1]
    assert asisten["role"] == "assistant"
    assert asisten["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig-1"}
    assert asisten["content"][1]["type"] == "tool_use"
    assert client.payloads[1]["messages"][2]["content"][0]["type"] == "tool_result"
    assert dibuat == [("k", "https://api.anthropic.com/v1/messages")] * 2


def test_jawaban_terpotong_dipetakan_ke_length(monkeypatch):
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="sebagian")],
                           stop_reason="max_tokens", usage=None)
    monkeypatch.setattr(anthropic_llm, "_client",
                        lambda *a, **k: _ClientPalsu([resp]))
    from vanna.core.llm.models import LlmMessage
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    hasil = asyncio.run(layanan.send_request(_request([LlmMessage(role="user", content="x")])))
    assert hasil.finish_reason == "length"


def test_pabrik_agent_memilih_claude_untuk_api_anthropic():
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    modul = _muat_agent_vanna_sdk()
    layanan = modul.buat_layanan_llm_vanna(api_type="anthropic", model="claude-opus-5-5",
                                           api_key="k", base_url="")
    assert type(layanan).__name__ == "LayananClaudeVanna"
    assert layanan.model == "claude-opus-5-5"


def test_validasi_model_wajib_pada_simpan_konfigurasi():
    from pydantic import ValidationError
    from app.routers.admin.ai_configs import AIConfigCreate, AIConfigUpdate
    for kelas in (AIConfigCreate, AIConfigUpdate):
        with pytest.raises(ValidationError):
            kelas(scope="user", target_id="adminOp", provider="Claude", api_key="k",
                  model="  ", api_type="anthropic")
    ok = AIConfigCreate(scope="global", provider="Claude", api_key="k",
                        model=" claude-opus-5-5 ", api_type="anthropic")
    assert ok.model == "claude-opus-5-5"


def _galat_400(pesan):
    import anthropic
    import httpx2
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.BadRequestError(pesan, response=httpx2.Response(400, request=req), body=None)


def test_model_yang_menolak_paksa_tool_diulang_dengan_auto_dan_instruksi(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema
    jawab = SimpleNamespace(content=[SimpleNamespace(type="tool_use", id="t1", name="respond", input={"message": "Halo"})],
                            stop_reason="tool_use", usage=None)

    class ClientMenolak(_ClientPalsu):
        async def _create(self, **payload):
            self.payloads.append(payload)
            if payload.get("tool_choice", {}).get("type") == "any":
                raise _galat_400('tool_choice: type "tool" and "any" are not supported for this model.')
            return jawab

    client = ClientMenolak([])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="claude-opus-5-5", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    hasil = asyncio.run(layanan.send_request(_request([LlmMessage(role="user", content="haloo")], tools)))
    assert hasil.tool_calls[0].name == "respond"
    assert [p["tool_choice"]["type"] for p in client.payloads] == ["any", "auto"]
    system = client.payloads[1]["system"]
    # Blok bercache tetap pertama; instruksi menyusul sebagai blok terpisah.
    assert system[0]["cache_control"] == {"type": "ephemeral"}
    assert "WAJIB berupa pemanggilan" in system[-1]["text"]
    # Panggilan berikutnya tidak mencoba 'any' lagi.
    asyncio.run(layanan.send_request(_request([LlmMessage(role="user", content="lagi")], tools)))
    assert client.payloads[2]["tool_choice"]["type"] == "auto"


def test_galat_400_lain_tidak_disamarkan(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema

    class ClientGagal(_ClientPalsu):
        async def _create(self, **payload):
            self.payloads.append(payload)
            raise _galat_400("max_tokens: too large")

    client = ClientGagal([])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    import anthropic
    with pytest.raises(anthropic.BadRequestError):
        asyncio.run(layanan.send_request(_request([LlmMessage(role="user", content="x")], tools)))
    assert len(client.payloads) == 1


def test_system_dipotong_di_penanda_bagian_stabil_saja_yang_dicache(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from app.services.conversation_intent import PENANDA_KONTEKS_DINAMIS
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    req = _request([LlmMessage(role="user", content="x")]).model_copy(
        update={"system_prompt": "ATURAN STABIL" + PENANDA_KONTEKS_DINAMIS + "skema tabel per pertanyaan"})
    asyncio.run(layanan.send_request(req))
    system = client.payloads[0]["system"]
    assert system[0] == {"type": "text", "text": "ATURAN STABIL", "cache_control": {"type": "ephemeral"}}
    # Blok dinamis punya titik cache sendiri agar panggilan kedua dalam satu
    # pertanyaan membacanya dari cache (PROGRES 3ew), tetapi tetap blok terpisah
    # sehingga prefix stabil di depannya cocok antar-pertanyaan.
    assert system[1]["cache_control"] == {"type": "ephemeral"}
    assert system[1]["text"].startswith("=== KONTEKS KHUSUS PERMINTAAN INI ===")
    assert system[1]["text"].endswith("skema tabel per pertanyaan")


def test_titik_cache_tidak_melebihi_empat_per_permintaan(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema
    from app.services.conversation_intent import PENANDA_KONTEKS_DINAMIS
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    req = _request([LlmMessage(role="user", content="x")], tools).model_copy(
        update={"system_prompt": "STABIL" + PENANDA_KONTEKS_DINAMIS + "dinamis"})
    asyncio.run(layanan.send_request(req))
    payload = client.payloads[0]
    titik = (sum("cache_control" in t for t in payload["tools"])
             + sum("cache_control" in b for b in payload["system"])
             + ("cache_control" in payload)
             + sum("cache_control" in b for m in payload["messages"] if isinstance(m["content"], list)
                   for b in m["content"]))
    assert titik == 4  # batas API Anthropic: maksimal 4


def test_kb_inti_dan_khas_menjadi_dua_blok_ber_cache_tanpa_cache_otomatis(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema
    from app.services.conversation_intent import PENANDA_KB_KHAS, PENANDA_KONTEKS_DINAMIS
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    req = _request([LlmMessage(role="user", content="x")], tools).model_copy(update={
        "system_prompt": "STABIL" + PENANDA_KONTEKS_DINAMIS + "KB inti"
                         + PENANDA_KB_KHAS + "KB khas" + "sisa"})
    asyncio.run(layanan.send_request(req))
    payload = client.payloads[0]
    system = payload["system"]
    assert [b["text"] for b in system][0] == "STABIL"
    assert system[1]["text"].startswith("=== KONTEKS KHUSUS PERMINTAAN INI ===")
    assert system[1]["text"].endswith("KB inti")
    assert system[2]["text"].startswith("=== KB TAMBAHAN KHAS PERTANYAAN INI ===")
    assert system[2]["text"].endswith("KB khassisa")
    assert all(b["cache_control"] == {"type": "ephemeral"} for b in system)
    # tool terakhir + tiga blok system = 4 titik; cache otomatis dilepas agar
    # tidak melewati batas API.
    assert payload["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in payload


def test_kb_khas_tanpa_isi_atau_tanpa_inti_tetap_satu_blok(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from app.services.conversation_intent import PENANDA_KB_KHAS, PENANDA_KONTEKS_DINAMIS
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp, resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    for dinamis in ("KB inti saja", "KB inti" + PENANDA_KB_KHAS):
        req = _request([LlmMessage(role="user", content="x")]).model_copy(update={
            "system_prompt": "STABIL" + PENANDA_KONTEKS_DINAMIS + dinamis})
        asyncio.run(layanan.send_request(req))
    for payload in client.payloads:
        assert len(payload["system"]) == 2
        assert payload["cache_control"] == {"type": "ephemeral"}


def test_kb_dasar_domain_dan_khas_menjadi_tiga_blok_dan_tool_tanpa_titik(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema
    from app.services.conversation_intent import (
        PENANDA_KB_DOMAIN, PENANDA_KB_KHAS, PENANDA_KONTEKS_DINAMIS)
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    req = _request([LlmMessage(role="user", content="x")], tools).model_copy(update={
        "system_prompt": "STABIL" + PENANDA_KONTEKS_DINAMIS + "KB dasar" + PENANDA_KB_DOMAIN
                         + "KB domain" + PENANDA_KB_KHAS + "KB khas" + "sisa"})
    asyncio.run(layanan.send_request(req))
    payload = client.payloads[0]
    system = payload["system"]
    assert len(system) == 4
    assert system[0]["text"] == "STABIL"
    assert system[1]["text"].startswith("=== KONTEKS KHUSUS PERMINTAAN INI ===")
    assert system[1]["text"].endswith("KB dasar")
    assert system[2]["text"].startswith("=== KB TAMBAHAN DOMAIN PERTANYAAN INI ===")
    assert system[2]["text"].endswith("KB domain")
    assert system[3]["text"].startswith("=== KB TAMBAHAN KHAS PERTANYAAN INI ===")
    assert system[3]["text"].endswith("KB khassisa")
    assert all(b["cache_control"] == {"type": "ephemeral"} for b in system)
    # Empat blok system sudah memakai seluruh jatah titik: titik blok pertama
    # mencakup tool (urutan render tools -> system), jadi tool dan cache
    # otomatis tidak diberi titik.
    assert "cache_control" not in payload["tools"][-1]
    assert "cache_control" not in payload


def test_tanpa_penanda_domain_tool_tetap_mendapat_titik(monkeypatch):
    from vanna.core.llm.models import LlmMessage
    from vanna.core.tool import ToolSchema
    from app.services.conversation_intent import PENANDA_KB_KHAS, PENANDA_KONTEKS_DINAMIS
    resp = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn", usage=None)
    client = _ClientPalsu([resp])
    monkeypatch.setattr(anthropic_llm, "_client", lambda *a, **k: client)
    layanan = anthropic_llm.buat_layanan_anthropic_vanna(model="m", api_key="k", base_url=None)
    tools = [ToolSchema(name="respond", description="d", parameters={"type": "object"})]
    req = _request([LlmMessage(role="user", content="x")], tools).model_copy(update={
        "system_prompt": "STABIL" + PENANDA_KONTEKS_DINAMIS + "KB inti" + PENANDA_KB_KHAS + "KB khas"})
    asyncio.run(layanan.send_request(req))
    payload = client.payloads[0]
    assert len(payload["system"]) == 3
    assert payload["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in payload  # 3 blok + tool = 4, tidak ada jatah lagi
