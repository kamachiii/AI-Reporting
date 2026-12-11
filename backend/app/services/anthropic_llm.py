"""Claude (Anthropic Messages API) untuk platform, lewat SDK resmi `anthropic`.

Satu tempat untuk tiga kebutuhan yang sebelumnya hilang:
- normalisasi `base_url` tersimpan (UI pernah menyimpan URL endpoint lengkap
  `https://api.anthropic.com/v1/messages`, sementara SDK butuh akar host);
- daftar model & uji koneksi nyata untuk panel admin (sebelumnya selalu
  "connected" tanpa memanggil apa pun, dan daftar model selalu kosong);
- layanan LLM Vanna untuk Agent chat. Integrasi bawaan Vanna
  (`vanna.integrations.anthropic`) memakai client sinkron di dalam coroutine,
  selalu mengirim `temperature` (ditolak API versi 2026-10-21 yang dipakai SDK
  2.x), dan membuang blok thinking saat loop tool. Kelas di sini memperbaiki
  ketiganya tanpa mengubah kontrak `LlmResponse` yang dibaca agent.
"""
from __future__ import annotations

import os
import re
from typing import Any

ANTHROPIC_DEFAULT_ROOT = "https://api.anthropic.com"

# Pemetaan stop_reason Anthropic -> finish_reason gaya OpenAI yang sudah dibaca
# agent (mis. `finish_reason == 'length'` untuk jawaban terpotong).
_FINISH = {"max_tokens": "length", "end_turn": "stop", "stop_sequence": "stop",
           "tool_use": "tool_calls", "pause_turn": "stop"}


def anthropic_base_url(base_url: str | None) -> str:
    """Akar API untuk SDK: buang '/messages' dan '/v1' di ujung URL tersimpan."""
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ANTHROPIC_DEFAULT_ROOT
    for akhiran in ("/messages", "/v1"):
        if url.endswith(akhiran):
            url = url[: -len(akhiran)].rstrip("/")
    return url or ANTHROPIC_DEFAULT_ROOT


def _angka_lingkungan(nama: str, bawaan: float, minimum: float) -> float:
    try:
        nilai = float(os.getenv(nama, bawaan))
    except (TypeError, ValueError):
        return bawaan
    return nilai if nilai >= minimum else bawaan


def _client(api_key: str, base_url: str | None, *, timeout: float, max_retries: int):
    from anthropic import AsyncAnthropic
    return AsyncAnthropic(api_key=api_key, base_url=anthropic_base_url(base_url),
                          timeout=timeout, max_retries=max_retries)


async def daftar_model_anthropic(api_key: str, base_url: str | None) -> list[str]:
    """ID model yang tersedia untuk key ini (Models API). Error SDK diteruskan."""
    async with _client(api_key, base_url, timeout=10.0, max_retries=0) as client:
        hasil = []
        async for model in client.models.list(limit=100):
            hasil.append(model.id)
            if len(hasil) >= 200:
                break
        return hasil


async def uji_koneksi_anthropic(api_key: str, base_url: str | None) -> dict:
    """Uji kredensial dengan satu panggilan baca (tanpa biaya token)."""
    import anthropic
    try:
        async with _client(api_key, base_url, timeout=8.0, max_retries=0) as client:
            await client.models.list(limit=1)
        return {"status": "connected", "message": "Koneksi berhasil"}
    except anthropic.AuthenticationError:
        return {"status": "disconnected", "message": "API Key tidak valid untuk Anthropic"}
    except anthropic.PermissionDeniedError:
        return {"status": "disconnected", "message": "API Key tidak punya akses"}
    except anthropic.NotFoundError:
        return {"status": "disconnected", "message": "Base URL salah (endpoint tidak ditemukan)"}
    except anthropic.RateLimitError:
        return {"status": "disconnected", "message": "Rate limit provider — coba lagi nanti"}
    except anthropic.APIStatusError as error:
        return {"status": "disconnected", "message": f"Provider merespons HTTP {error.status_code}"}
    except anthropic.APIConnectionError:
        return {"status": "disconnected", "message": "Provider tidak dapat dihubungi"}


def _blok_masukan(block: Any) -> dict | None:
    """Blok respons -> blok yang sah dikirim balik sebagai isi asisten."""
    jenis = getattr(block, "type", None)
    if jenis == "thinking":
        return {"type": "thinking", "thinking": block.thinking, "signature": block.signature}
    if jenis == "redacted_thinking":
        return {"type": "redacted_thinking", "data": block.data}
    if jenis == "text":
        return {"type": "text", "text": block.text}
    if jenis == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    return None


def usage_gaya_openai(usage: Any) -> dict | None:
    """Usage Anthropic -> kunci yang dibaca `ai_usage` (prompt/completion/cached).

    Input Anthropic terpecah: `input_tokens` (tidak tercache) + baca cache +
    tulis cache. Total input = jumlah ketiganya; `cached_tokens` = baca cache.
    """
    if usage is None:
        return None
    try:
        fresh = int(getattr(usage, "input_tokens", 0) or 0)
        baca = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
        tulis = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
        keluar = int(getattr(usage, "output_tokens", 0) or 0)
    except (TypeError, ValueError):
        return None
    masuk = fresh + baca + tulis
    # cache_creation_tokens dibaca ai_usage.manual_cost: penulisan cache
    # ditagih Anthropic 1,25x tarif input, bukan tarif input biasa.
    return {"prompt_tokens": masuk, "completion_tokens": keluar,
            "total_tokens": masuk + keluar, "cached_tokens": baca,
            "cache_creation_tokens": tulis}


# Instruksi pengganti pemaksaan tool untuk model yang menolak tool_choice
# any/tool. Agent platform hanya menerima jawaban lewat tool (data: run_sql,
# non-data: tool percakapan); balasan teks biasa ditolak sebagai galat output.
INSTRUKSI_WAJIB_TOOL = (
    "\n\nATURAN FORMAT JAWABAN: setiap balasan WAJIB berupa pemanggilan salah "
    "satu tool yang tersedia. Untuk sapaan, klarifikasi, atau jawaban non-data, "
    "pakai tool percakapan; untuk data, pakai tool query. Jangan pernah membalas "
    "dengan teks biasa tanpa tool.")


def _paksa_tool_ditolak(error: Exception) -> bool:
    """400 karena model/thinking tidak menerima tool_choice any/tool."""
    import anthropic
    if not isinstance(error, anthropic.BadRequestError):
        return False
    pesan = str(error).lower()
    return "tool_choice" in pesan or ("thinking" in pesan and "tool" in pesan)


def buat_layanan_anthropic_vanna(*, model: str, api_key: str, base_url: str | None):
    """LlmService Vanna yang memanggil Claude secara async dan cancelable."""
    from vanna.core.llm.models import LlmResponse
    from vanna.integrations.anthropic import AnthropicLlmService

    class LayananClaudeVanna(AnthropicLlmService):
        _native_async = True

        def __init__(self):  # noqa: D401 — client dibuat per panggilan (cancelable)
            self.model = model
            self._api_key = api_key
            self._base_url = base_url
            # tool_use ids -> isi asisten mentah (termasuk thinking) dari
            # respons sebelumnya, untuk dikirim balik utuh di loop tool.
            self._isi_asisten: dict[tuple[str, ...], list[dict]] = {}
            # True setelah model menolak tool_choice any: sisa panggilan pada
            # permintaan ini langsung memakai auto + instruksi wajib tool.
            self._tanpa_paksa_tool = False

        def _build_payload(self, request):
            payload = super()._build_payload(request)
            # API versi 2026-10-21 menolak parameter sampling; model memakai
            # default-nya. Thinking tidak diatur: tiap model memakai default.
            payload.pop("temperature", None)
            # Prompt caching. Urutan render API: tools -> system -> messages.
            # Cache hanya terbaca pada batas blok ber-cache_control, dan batas API
            # adalah 4 titik per permintaan. Pembagian:
            #   - system dipecah menjadi blok: stabil, lalu bagian per-pertanyaan
            #     yang dipotong di PENANDA_KB_DOMAIN dan PENANDA_KB_KHAS menjadi
            #     [KB dasar][tambahan domain][khas pertanyaan + sisa]. Tiap blok diberi
            #     titik. Isi tiap blok sama pada semua panggilan dalam satu pertanyaan,
            #     jadi panggilan kedua membacanya dari cache (PROGRES 3ew/3ex). KB dasar
            #     sama lintas domain, tambahan domain sama antar-pertanyaan sedomain.
            #   - tanpa penanda, seluruh bagian per-pertanyaan satu blok.
            #   - tool terakhir diberi titik hanya bila masih ada jatah: titik pada blok
            #     system pertama sudah mencakup tool (urutan render tools -> system).
            #   - cache otomatis di ujung percakapan hanya bila masih ada jatah.
            ephemeral = {"type": "ephemeral"}
            if payload.get("system"):
                from app.services.conversation_intent import (
                    PENANDA_KB_DOMAIN, PENANDA_KB_KHAS, PENANDA_KONTEKS_DINAMIS)
                stabil, penanda, dinamis = payload["system"].partition(PENANDA_KONTEKS_DINAMIS)
                blok = [{"type": "text", "text": stabil, "cache_control": ephemeral}]
                if penanda and dinamis.strip():
                    potongan = re.split(
                        "(" + "|".join(re.escape(m) for m in (PENANDA_KB_DOMAIN, PENANDA_KB_KHAS)) + ")",
                        dinamis)
                    bagian = [(penanda, potongan[0])] + [
                        (potongan[i], potongan[i + 1]) for i in range(1, len(potongan) - 1, 2)]
                    if len(bagian) > 1 and all(teks.strip() for _m, teks in bagian):
                        blok.extend({"type": "text", "text": m.lstrip("\n") + teks,
                                     "cache_control": ephemeral} for m, teks in bagian)
                    else:
                        blok.append({"type": "text", "text": penanda.lstrip("\n") + dinamis,
                                     "cache_control": ephemeral})
                payload["system"] = blok
            titik_system = sum("cache_control" in b for b in (payload.get("system") or [])
                               if isinstance(b, dict))
            if payload.get("tools") and titik_system < 4:
                payload["tools"][-1] = {**payload["tools"][-1], "cache_control": ephemeral}
            titik_eksplisit = titik_system + (
                1 if payload.get("tools") and "cache_control" in payload["tools"][-1] else 0)
            if titik_eksplisit < 4:
                payload["cache_control"] = ephemeral
            if payload.get("tools"):
                # Sama dengan jalur OpenAI ('required'): sebelum ada hasil data
                # terverifikasi, jawaban wajib lewat tool.
                wajib = not (getattr(request, "metadata", None) or {}).get("verified_result_available")
                if wajib and not self._tanpa_paksa_tool:
                    payload["tool_choice"] = {"type": "any"}
                elif wajib:
                    # Ditambahkan sebagai blok terpisah setelah blok bercache,
                    # agar prefix system yang sudah tercache tetap cocok.
                    payload["system"] = (payload.get("system") or []) + [
                        {"type": "text", "text": INSTRUKSI_WAJIB_TOOL.strip()}]
            for pesan in payload["messages"]:
                if pesan["role"] != "assistant":
                    continue
                ids = tuple(b["id"] for b in pesan["content"] if b.get("type") == "tool_use")
                if ids and ids in self._isi_asisten:
                    pesan["content"] = [dict(b) for b in self._isi_asisten[ids]]
            return payload

        async def send_request(self, request):
            batas = _angka_lingkungan("LLM_CALL_TIMEOUT_SECONDS", 90.0, 1.0)
            ulang = int(_angka_lingkungan("LLM_CALL_MAX_RETRIES", 1, 0))
            async with _client(self._api_key, self._base_url, timeout=batas, max_retries=ulang) as client:
                payload = self._build_payload(request)
                try:
                    resp = await client.messages.create(**payload)
                except Exception as error:
                    if (payload.get("tool_choice") or {}).get("type") != "any" or not _paksa_tool_ditolak(error):
                        raise
                    self._tanpa_paksa_tool = True
                    resp = await client.messages.create(**self._build_payload(request))
            teks, tool_calls = self._parse_message_content(resp)
            if tool_calls:
                isi = [b for b in (_blok_masukan(x) for x in resp.content) if b is not None]
                self._isi_asisten[tuple(tc.id for tc in tool_calls)] = isi
            stop = getattr(resp, "stop_reason", None)
            return LlmResponse(content=teks or None, tool_calls=tool_calls or None,
                               finish_reason=_FINISH.get(stop, stop),
                               usage=usage_gaya_openai(getattr(resp, "usage", None)),
                               metadata={"model": getattr(resp, "model", None)})

    return LayananClaudeVanna()
