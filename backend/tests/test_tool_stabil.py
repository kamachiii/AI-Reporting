"""Deskripsi tool respond_to_conversation stabil antar-pertanyaan (PROGRES 3fb).

Tool berada paling depan pada urutan cache (tools, system, pesan). Deskripsi yang
berganti per domain membuat seluruh cache setelahnya tidak terbaca. Isi instruksi
tidak berubah, hanya letaknya.
"""
from app.services.conversation_intent import (
    CONVERSATION_ROUTING_INSTRUCTION, build_conversation_tool)

DEF_A = "- pembelian unit dealer: nilai pembelian memakai hpunit"
DEF_B = "- kunjungan servis: COUNT(DISTINCT srvt_wo.nomor)"


def test_deskripsi_tool_sama_untuk_definisi_berbeda_bila_definisi_di_system():
    a = build_conversation_tool([], [], [], question="q", definisi=DEF_A, definisi_di_system=True)
    b = build_conversation_tool([], [], [], question="q", definisi=DEF_B, definisi_di_system=True)
    assert a.description == b.description == CONVERSATION_ROUTING_INSTRUCTION
    assert DEF_A not in a.description and DEF_B not in b.description


def test_definisi_dan_kegagalan_pindah_ke_instruksi_dinamis_dengan_isi_yang_sama():
    lama = build_conversation_tool([], [], [], question="q", definisi=DEF_A,
                                   failure_context={"code": "x"})
    baru = build_conversation_tool([], [], [], question="q", definisi=DEF_A,
                                   failure_context={"code": "x"}, definisi_di_system=True)
    tambahan = lama.description[len(CONVERSATION_ROUTING_INSTRUCTION):]
    assert DEF_A in tambahan
    assert baru.dynamic_instruction == tambahan
    assert baru.description + baru.dynamic_instruction == lama.description


def test_perilaku_bawaan_tidak_berubah():
    tool = build_conversation_tool([], [], [], question="q", definisi=DEF_A)
    assert DEF_A in tool.description
    assert tool.dynamic_instruction == ""


def test_mode_pemilihan_hasil_tidak_terpengaruh():
    tool = build_conversation_tool([], [], [], selection_only=True, definisi=DEF_A,
                                   definisi_di_system=True)
    assert DEF_A not in tool.description
    assert tool.dynamic_instruction == ""


def test_routing_ringkas_tetap_berfungsi_dan_definisi_di_system_tidak_menimpanya():
    tool = build_conversation_tool([], [], [], question="q", definisi=DEF_A,
                                   routing_in_system=True, definisi_di_system=True)
    assert DEF_A not in tool.description
    assert DEF_A in tool.dynamic_instruction
