"""Konteks native dapat melewati panggilan AI kedua bila jawaban deterministik ada.

Sejak commit c43a2cb (13 Okt) syarat `conversation_store is None` membuat konteks native
selalu memakai dua panggilan AI, walau jawaban skalar/satu baris/bulanan sudah dihitung dari
baris terverifikasi (audit UI 15434: final_synthesis_bypassed = 0). Opsi
VANNA_DETERMINISTIC_BYPASS_NATIVE (bawaan false) membukanya (PROGRES 3fe).
"""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import settings
from app.services.vanna_engine import _muat_agent_vanna_sdk

SQL_AGREGAT = ("SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan "
               "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'")


def _jalankan(monkeypatch, *, native: bool, bypass: bool, sql: str = SQL_AGREGAT,
              baris=({'jumlah_unit': 350},)):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.local.storage import MemoryConversationStore
    from app.services.vanna_context import request_context

    modul = _muat_agent_vanna_sdk()
    monkeypatch.setattr(modul, 'PAKAI_KB', False)
    monkeypatch.setattr(settings, 'vanna_deterministic_bypass_native', bypass)
    permintaan = []

    async def provider(_self, request):
        permintaan.append(request)
        if len(permintaan) == 1:
            return LlmResponse(tool_calls=[ToolCall(
                id='q0', name='run_sql', arguments={'sql': sql, 'result_role': 'answer'})])
        return LlmResponse(content='Narasi dari AI.')

    monkeypatch.setattr(modul, 'panggil_llm_vanna_async_transport', provider)
    monkeypatch.setattr(
        'app.services.query_verifier.verify_query',
        AsyncMock(side_effect=lambda s, *a, **k: {'ok': True, 'detail': {'final_sql': s + ' LIMIT 500'}}))
    conn = SimpleNamespace(execute=AsyncMock(), fetch=AsyncMock(return_value=[dict(b) for b in baris]))
    tx = MagicMock()
    tx.__aenter__ = AsyncMock(return_value=conn)
    tx.__aexit__ = AsyncMock(return_value=False)
    conn.transaction = MagicMock(return_value=tx)
    diperoleh = MagicMock()
    diperoleh.__aenter__ = AsyncMock(return_value=conn)
    diperoleh.__aexit__ = AsyncMock(return_value=False)
    pool = SimpleNamespace(acquire=MagicMock(return_value=diperoleh), release=AsyncMock())

    class Store(MemoryConversationStore):
        prompt_state = {}
        last_error = None

        async def patch_state(self, patch):
            self.prompt_state = deepcopy({**self.prompt_state, **patch})

    hasil = asyncio.run(modul.jalankan_satu(
        {}, 'Berapa jumlah unit terjual tahun 2025?', 0, {'tables': {}}, tenant_pool=pool,
        ai_config={'api_key': 'fake', 'model': 'test'}, answer_checks_enabled=False,
        allow_conversation=True, principal={'user_id': 7, 'username': 'fixture'},
        request_spec=request_context('Berapa jumlah unit terjual tahun 2025?',
                                     'Berapa jumlah unit terjual tahun 2025?'),
        conversation_store=Store() if native else None))
    return hasil, permintaan


def test_bawaan_konteks_native_tetap_dua_panggilan_ai(monkeypatch):
    hasil, permintaan = _jalankan(monkeypatch, native=True, bypass=False)
    assert len(permintaan) == 2
    assert hasil['durasi_tahap']['llm_bypassed_calls'] == 0
    assert hasil['jawaban_teks'] == 'Narasi dari AI.'


def test_opsi_menyala_konteks_native_melewati_panggilan_kedua(monkeypatch):
    hasil, permintaan = _jalankan(monkeypatch, native=True, bypass=True)
    assert len(permintaan) == 1
    assert hasil['durasi_tahap']['llm_bypassed_calls'] == 1
    assert hasil['status'] == 'OK'
    assert 'jumlah unit' in hasil['jawaban_teks'] and '350' in hasil['jawaban_teks']
    # Data dan SQL tetap sama: yang berubah hanya sumber kalimat jawaban.
    assert hasil['sql_final_baris'] == [{'jumlah_unit': 350}]


def test_tanpa_konteks_native_perilaku_lama_tidak_bergantung_opsi(monkeypatch):
    for bypass in (False, True):
        hasil, permintaan = _jalankan(monkeypatch, native=False, bypass=bypass)
        assert len(permintaan) == 1
        assert hasil['durasi_tahap']['llm_bypassed_calls'] == 1


def test_hasil_non_agregat_tetap_memakai_panggilan_kedua_walau_opsi_menyala(monkeypatch):
    # Daftar baris biasa tidak punya jawaban deterministik: AI tetap menulis ringkasannya.
    hasil, permintaan = _jalankan(
        monkeypatch, native=True, bypass=True,
        sql="SELECT nomor, tanggal FROM srvt_wo ORDER BY tanggal DESC",
        baris=({'nomor': 'A1', 'tanggal': '2025-01-01'}, {'nomor': 'A2', 'tanggal': '2025-01-02'}))
    assert len(permintaan) == 2
    assert hasil['jawaban_teks'] == 'Narasi dari AI.'


def test_opsi_bawaan_di_konfigurasi_adalah_false():
    from app.core.config import Settings
    assert Settings.model_fields['vanna_deterministic_bypass_native'].default is False
