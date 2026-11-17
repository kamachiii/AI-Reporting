"""Dashboard adalah satu laporan untuk tiga tingkat admin.

Yang dijaga di sini bukan tampilan, melainkan batas: admin cabang tidak boleh
melihat angka cabang lain walau menyebut kodenya sendiri, dan daftar pilihan
perusahaan/cabang tidak boleh membocorkan perusahaan lain.

Permintaan browser (`company_code`, `branch_codes`) adalah usulan, bukan fakta.
Wilayah milik si pemanggil selalu menang.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_company_admin
from app.routers.admin.ai_metrics import _iris_wilayah, _perusahaan_mengikat, _saring_pilihan

ADMIN_SISTEM = {'role': 'admin', 'user_id': 1, 'is_platform_admin': True,
                'is_company_admin': False, 'companies': [], 'admin_branches': []}
ADMIN_PERUSAHAAN = {'role': 'user', 'user_id': 2, 'is_platform_admin': False,
                    'is_company_admin': True, 'companies': ['ACME'],
                    'admin_branches': []}
ADMIN_CABANG = {'role': 'user', 'user_id': 3, 'is_platform_admin': False,
                'is_company_admin': True, 'companies': ['ACME'],
                'admin_branches': ['ACME_01']}


def test_platform_admin_may_omit_company_and_choose_any():
    assert _perusahaan_mengikat(ADMIN_SISTEM, None) is None
    assert _perusahaan_mengikat(ADMIN_SISTEM, 'APA_SAJA') == 'APA_SAJA'


def test_company_admin_is_bound_to_its_own_company():
    # Satu perusahaan: tidak menyebutkannya tetap mengikat ke perusahaan itu.
    assert _perusahaan_mengikat(ADMIN_PERUSAHAAN, None) == 'ACME'
    assert _perusahaan_mengikat(ADMIN_PERUSAHAAN, 'ACME') == 'ACME'


def test_company_admin_cannot_name_another_company():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        _perusahaan_mengikat(ADMIN_PERUSAHAAN, 'ORANG_LAIN')
    assert error.value.status_code == 403


def test_company_admin_with_several_companies_must_choose():
    dari_fastapi = __import__('fastapi').HTTPException
    ganda = {**ADMIN_PERUSAHAAN, 'companies': ['ACME', 'BETA']}
    with pytest.raises(dari_fastapi) as error:
        _perusahaan_mengikat(ganda, None)
    assert error.value.status_code == 400


def test_branch_admin_territory_wins_over_the_request():
    # Meminta seluruh perusahaan tetap menghasilkan wilayahnya sendiri.
    assert _iris_wilayah(ADMIN_CABANG, 'ACME', None) == ['ACME_01']
    # Meminta cabangnya sendiri boleh.
    assert _iris_wilayah(ADMIN_CABANG, 'ACME', ['ACME_01']) == ['ACME_01']


def test_branch_admin_cannot_read_another_branch():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        _iris_wilayah(ADMIN_CABANG, 'ACME', ['ACME_02'])
    assert error.value.status_code == 403


def test_company_admin_sees_all_branches_of_its_company():
    assert _iris_wilayah(ADMIN_PERUSAHAAN, 'ACME', None) is None
    assert _iris_wilayah(ADMIN_PERUSAHAAN, 'ACME', ['ACME_01', 'ACME_02']) == ['ACME_01', 'ACME_02']


def test_platform_admin_selection_is_untouched():
    assert _iris_wilayah(ADMIN_SISTEM, 'ACME', ['X']) == ['X']
    assert _iris_wilayah(ADMIN_SISTEM, None, None) is None


def test_options_are_trimmed_to_the_admin_company():
    data = {
        'company_options': [{'code': 'ACME', 'name': 'Acme'}, {'code': 'BETA', 'name': 'Beta'}],
        'branch_options': [
            {'branch_code': 'ACME_01', 'company_code': 'ACME'},
            {'branch_code': 'ACME_02', 'company_code': 'ACME'},
            {'branch_code': 'BETA_01', 'company_code': 'BETA'},
        ],
        'quotas': [{'branch_code': 'ACME_01'}, {'branch_code': 'BETA_01'}],
    }
    hasil = _saring_pilihan(ADMIN_PERUSAHAAN, dict(data))
    assert [row['code'] for row in hasil['company_options']] == ['ACME']
    assert [row['branch_code'] for row in hasil['branch_options']] == ['ACME_01', 'ACME_02']
    assert [row['branch_code'] for row in hasil['quotas']] == ['ACME_01']


def test_options_are_trimmed_to_the_admin_territory():
    data = {
        'company_options': [{'code': 'ACME', 'name': 'Acme'}],
        'branch_options': [
            {'branch_code': 'ACME_01', 'company_code': 'ACME'},
            {'branch_code': 'ACME_02', 'company_code': 'ACME'},
        ],
        'quotas': [{'branch_code': 'ACME_02'}],
    }
    hasil = _saring_pilihan(ADMIN_CABANG, dict(data))
    assert [row['branch_code'] for row in hasil['branch_options']] == ['ACME_01']
    assert hasil['quotas'] == []


def test_platform_admin_options_are_not_trimmed():
    data = {'company_options': [{'code': 'ACME'}, {'code': 'BETA'}],
            'branch_options': [{'branch_code': 'BETA_01', 'company_code': 'BETA'}],
            'quotas': [{'branch_code': 'BETA_01'}]}
    assert _saring_pilihan(ADMIN_SISTEM, dict(data)) == data


def _pool_for_route():
    conn = MagicMock(fetchval=AsyncMock(return_value=1),
                     fetch=AsyncMock(return_value=[{'code': 'ACME_01'}]))
    conn.transaction.return_value.__aenter__ = AsyncMock()
    conn.transaction.return_value.__aexit__ = AsyncMock(return_value=False)
    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def test_branch_admin_request_is_answered_with_its_own_territory():
    """Rute, bukan hanya helper: permintaan seluruh perusahaan tetap teriris."""
    pool, _ = _pool_for_route()
    laporan = {'company_options': [{'code': 'ACME'}, {'code': 'BETA'}],
               'branch_options': [{'branch_code': 'ACME_01', 'company_code': 'ACME'},
                                  {'branch_code': 'ACME_02', 'company_code': 'ACME'}],
               'quotas': [{'branch_code': 'ACME_02'}], 'scope': {}}
    app.dependency_overrides[require_company_admin] = lambda: ADMIN_CABANG
    try:
        with patch('app.routers.admin.ai_metrics.get_core_pool', AsyncMock(return_value=pool)), \
             patch('app.services.admin_dashboard.dashboard_report', AsyncMock(return_value=dict(laporan))) as report:
            client = TestClient(app)
            jawab = client.get('/admin/ai-metrics/dashboard?period=month')
            assert jawab.status_code == 200
            assert report.call_args.kwargs['company_code'] == 'ACME'
            assert report.call_args.kwargs['branch_codes'] == ['ACME_01']
            # Pilihan yang tampil di UI pun hanya wilayahnya.
            assert [row['branch_code'] for row in jawab.json()['branch_options']] == ['ACME_01']
            assert jawab.json()['quotas'] == []
            assert [row['code'] for row in jawab.json()['company_options']] == ['ACME']
    finally:
        app.dependency_overrides.pop(require_company_admin, None)


def test_no_second_dashboard_route_exists():
    """Satu laporan, satu rute. Rute dashboard perusahaan sudah dihapus."""
    client = TestClient(app)
    jalur = {getattr(route, 'path', '') for route in app.routes}
    assert '/admin/perusahaan/dashboard' not in jalur
    assert client.get('/admin/perusahaan/dashboard').status_code == 404
