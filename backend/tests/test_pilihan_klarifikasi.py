"""Pilihan klarifikasi dikirim sebagai `clarification_options` agar antarmuka menampilkan tombol."""
from app.routers.chat import _mask_sql_if_needed
from app.services.pilihan_klarifikasi import daftar_pilihan, tanpa_daftar_pilihan
from app.services.vanna_engine import _dengan_pilihan

PERTANYAAN = 'Laba dihitung dengan dasar yang mana?'
OPSI = ['Laporan detail laba per unit', 'Rumus dashboard laba']


def _klarifikasi(opsi=OPSI, **lain):
    return {
        'conversation_kind': 'clarification', 'intent': 'ambiguous', 'is_conversational_text': True,
        'sql': '', 'rows': [], 'columns': [],
        'ringkasan': _dengan_pilihan(PERTANYAAN, opsi),
        'pending_clarification': {'question': PERTANYAAN, 'missing_information': 'dasar perhitungan laba',
                                  'options': opsi},
        **lain,
    }


def test_daftar_pilihan_rapi_tanpa_duplikat_dan_dibatasi():
    assert daftar_pilihan(['  A  b ', 'a B', '', None, 3, 'C']) == ['A b', 'C']
    assert daftar_pilihan([str(i) for i in range(9)]) == [str(i) for i in range(6)]
    assert daftar_pilihan(['x' * 161]) == []
    assert daftar_pilihan(None) == []


def test_daftar_bernomor_dilepas_hanya_bila_sama_persis():
    teks = _dengan_pilihan(PERTANYAAN, OPSI)
    assert teks != PERTANYAAN
    assert tanpa_daftar_pilihan(teks, OPSI) == PERTANYAAN
    assert tanpa_daftar_pilihan(teks, ['Pilihan lain']) == teks
    assert tanpa_daftar_pilihan(PERTANYAAN, OPSI) == PERTANYAAN


def test_respons_publik_memuat_pilihan_dan_teks_tanpa_daftar():
    for role in ('admin', 'user'):
        publik = _mask_sql_if_needed(_klarifikasi(), {'role': role})
        assert publik['clarification_options'] == OPSI
        assert publik['ringkasan'] == PERTANYAAN
        assert 'pending_clarification' not in publik


def test_pilihan_bernama_teknis_tidak_dikirim_ke_role_tanpa_sql():
    opsi = ['Kolom labaunit dari vw_detailprofit', 'Rumus dashboard laba']
    publik = _mask_sql_if_needed(_klarifikasi(opsi), {'role': 'user'})
    assert 'clarification_options' not in publik
    assert 'vw_detailprofit' not in publik['ringkasan']
    assert 'Rumus dashboard laba' in publik['ringkasan']
    admin = _mask_sql_if_needed(_klarifikasi(opsi), {'role': 'admin'})
    assert admin['clarification_options'] == opsi


def test_bukan_klarifikasi_atau_tanpa_pilihan_tidak_berubah():
    data = _mask_sql_if_needed(_klarifikasi(conversation_kind='data_answer'), {'role': 'admin'})
    assert 'clarification_options' not in data
    tanpa = _mask_sql_if_needed(_klarifikasi([]), {'role': 'admin'})
    assert 'clarification_options' not in tanpa
    assert tanpa['ringkasan'] == PERTANYAAN
