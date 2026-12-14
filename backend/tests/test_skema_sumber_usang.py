"""Snapshot skema sumber yang usang punya identitas kegagalan sendiri, bukan 'pemeriksaan query gagal'."""
from unittest.mock import AsyncMock, patch

import pytest

from app.services.query_failure import MESSAGES, http_status, public_failure
from app.services.query_failure import galat_skema_usang
from app.services.sql_guard import SqlGuardError


def _tenant(revisi, snapshot=None):
    return {'branch_code': 'TST_02', 'source_revision': revisi,
            'schema_config_json': {'tables': {}} if snapshot is None else snapshot}


def test_membawa_identitas_kegagalan_dan_tetap_sqlguarderror():
    galat = galat_skema_usang('Skema engine ini belum diverifikasi; refresh skema diperlukan')
    assert isinstance(galat, SqlGuardError)  # penanganan lama tetap menangkapnya
    assert galat.failure_info['code'] == 'source_schema_stale'
    assert galat.failure_info['sql_executed'] is False
    assert galat.failure_info['admin_detail']['reason'].startswith('Skema engine ini belum diverifikasi')


def test_pengguna_menerima_pesan_tindakan_tanpa_penyebab_teknis_admin_menerimanya():
    info = galat_skema_usang('rincian internal').failure_info
    pengguna = public_failure(info, admin=False)
    assert pengguna['safe_reason'] == MESSAGES['source_schema_stale']
    assert 'refresh skema' in pengguna['safe_reason'] and 'admin' in pengguna['safe_reason'].lower()
    assert 'admin_detail' not in pengguna and 'rincian internal' not in str(pengguna)
    assert public_failure(info, admin=True)['admin_detail']['reason'] == 'rincian internal'
    assert http_status(pengguna, 422) == 503


@pytest.mark.parametrize('stream', [False, True])
def test_galat_422_menjadi_503_dengan_kode_baru(stream):
    from app.routers.chat import _galat_verifier_422
    http = _galat_verifier_422(galat_skema_usang('rincian internal'), {'role': 'user'})
    assert http.status_code == 503
    assert http.detail['failure']['code'] == 'source_schema_stale'
    assert 'rincian internal' not in str(http.detail)
    # pelanggaran kebijakan query biasa tetap 422 dengan kode lamanya
    biasa = _galat_verifier_422(SqlGuardError('verifier menolak (gate x): y'), {'role': 'user'})
    assert biasa.status_code == 422 and biasa.detail['failure']['code'] == 'query_check_failed'


@pytest.mark.anyio
@pytest.mark.parametrize('tenant', [_tenant(2), _tenant(1, '{bukan json'), _tenant(1, [1, 2])])
async def test_sc_berperan_snapshot_usang_atau_rusak_memberi_kode_sumber(tenant):
    from app.services.vanna_engine import _sc_berperan
    with patch('app.services.vanna_engine.muat_kb_gabungan', return_value={'tabel_dilarang': []}):
        with pytest.raises(SqlGuardError) as galat:
            await _sc_berperan(AsyncMock(), tenant, {'user_id': 1, 'username': 't'})
    assert galat.value.failure_info['code'] == 'source_schema_stale'


@pytest.mark.anyio
async def test_revisi_awal_dengan_snapshot_lama_tetap_lolos():
    from app.services.vanna_engine import _sc_berperan
    with patch('app.services.vanna_engine.muat_kb_gabungan', return_value={'tabel_dilarang': []}):
        hasil = await _sc_berperan(AsyncMock(), _tenant(1), {'user_id': 1, 'username': 't'})
    assert hasil[0]['tables'] == {}
