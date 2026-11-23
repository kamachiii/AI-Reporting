"""Ranking dari topik lama tidak boleh memaksa topik baru (audit 15118/15121).

"tampilkan 3 pelanggan teratas berdasarkan piutang" lalu "kasih gw wo non batal
per periode" menghasilkan LIMIT 3 (3 dari 139 periode) karena ranking terwarisi
dan verifier menegakkannya. Lanjutan ranking yang sah tetap harus mewarisi.
"""
from app.services.request_semantics import domain_specs
from app.services.result_shape_guard import structured_scope_error
from app.services.vanna_context import request_context
from app.services.vanna_request_state import inherit_request


def _spec(q):
    return request_context(q, q)


def test_wo_dan_work_order_dikenali_sebagai_servis():
    assert 'servis' in domain_specs('kasih gw wo non batal per periode')
    assert 'servis' in domain_specs('jumlah work order 2024')
    assert 'servis' not in domain_specs('penjualan unit 2024 per bulan')


def test_topik_baru_wo_tidak_mewarisi_ranking_pelanggan_piutang():
    lama = _spec('tampilkan 3 pelanggan teratas berdasarkan piutang')
    assert lama['ranking']['count'] == 3
    baru = inherit_request(_spec('kasih gw wo non batal per periode'), lama,
                           'kasih gw wo non batal per periode')
    assert not baru['ranking'].get('count')
    assert not baru.get('requested_count')
    assert baru['reference']['uses_history'] is False
    assert 'ranking_origin' not in baru


def test_lanjutan_tanpa_topik_baru_tetap_mewarisi_dan_ditandai_warisan():
    lama = _spec('10 model terlaris penjualan 2024')
    lanjut = inherit_request(_spec('per bulan'), lama, 'per bulan')
    assert lanjut['ranking']['count'] == 10
    assert lanjut['ranking_origin'] == 'inherited'


def test_ranking_yang_disebut_sendiri_bukan_warisan():
    lama = _spec('10 model terlaris penjualan 2024')
    sendiri = inherit_request(_spec('5 teratas saja'), lama, '5 teratas saja')
    assert sendiri['ranking']['count'] == 5
    assert 'ranking_origin' not in sendiri


def test_verifier_tetap_menolak_tetapi_menyebut_warisan_dan_jalan_new_topic():
    spec = {'ranking': {'count': 3, 'direction': 'desc'}, 'requested_count': 3,
            'ranking_origin': 'inherited', 'dimensions': ['periode']}
    sql = ("SELECT TO_CHAR(tanggal,'YYYY-MM') AS periode, COUNT(DISTINCT nomor) AS jumlah "
           "FROM srvt_wo WHERE batal = FALSE GROUP BY 1 ORDER BY 1 LIMIT 500")
    pesan = structured_scope_error(sql, spec)
    assert pesan and pesan.startswith('Ranking 3 yang diminta belum diterapkan')
    assert 'diwarisi dari permintaan sebelumnya' in pesan and 'new_topic' in pesan
    tanpa_warisan = structured_scope_error(sql, {k: v for k, v in spec.items() if k != 'ranking_origin'})
    assert tanpa_warisan and 'new_topic' not in tanpa_warisan
