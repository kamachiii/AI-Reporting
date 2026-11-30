"""Blok jawaban: perbandingan dihitung aplikasi dari baris hasil, narasi dikutip dari hasil sendiri."""
from decimal import Decimal

import pytest

from app.services.agent_results import (
    MAX_HASIL_BLOK, choose_results, selected_blocks,
)
from app.services.answer_blocks import susun_blok, susun_perbandingan

META = {
    'bulan': {'kind': 'dimension', 'period_unit': 'month'},
    'unit_terjual': {'kind': 'quantity', 'additive': True, 'aggregation': 'sum'},
    'total_omzet': {'kind': 'money', 'additive': True, 'aggregation': 'sum'},
}


def meta(sql, kolom, konteks):
    return {c: dict(META[c]) for c in kolom if c in META}


def meta_periode(sql, kolom, konteks):
    return {c: dict(META[c]) for c in kolom if c in META} | {'periode': {'kind': 'dimension'}}


def konversi(v):
    return float(v) if isinstance(v, Decimal) else v


def hasil(tahun, nilai, kolom=('bulan', 'unit_terjual', 'total_omzet'), judul=None):
    return {'result_id': f'r{tahun}', 'title': judul or f'Penjualan {tahun}', 'sql': 'SELECT 1',
            'kolom': list(kolom), 'n_baris': len(nilai), 'request_context': {'periods': [str(tahun)]},
            'baris': [dict(zip(kolom, v)) for v in nilai]}


A = hasil(2023, [(1, 10, Decimal(1000)), (2, 20, Decimal(3000))])
B = hasil(2024, [(1, 15, Decimal(1500)), (2, 10, Decimal(1000))])


def test_dua_hasil_menjadi_dua_blok_dan_satu_perbandingan():
    r = susun_blok([A, B], konversi, meta)
    jenis = [b['type'] for b in r['blocks']]
    assert jenis == ['result', 'result', 'comparison']
    assert [b['title'] for b in r['blocks'][:2]] == ['Penjualan 2023', 'Penjualan 2024']
    assert r['blocks'][0]['rows'] == [[1, 10, 1000.0], [2, 20, 3000.0]]
    assert r['ringkasan'].startswith('Menampilkan 2 hasil: Penjualan 2023, Penjualan 2024')


def test_perbandingan_dihitung_dari_baris_bukan_ditulis_model():
    banding = susun_blok([A, B], konversi, meta)['blocks'][2]
    assert banding['columns'] == [
        'bulan', 'unit_terjual_2023', 'unit_terjual_2024', 'selisih_unit_terjual', 'persen_unit_terjual',
        'total_omzet_2023', 'total_omzet_2024', 'selisih_total_omzet', 'persen_total_omzet']
    januari, februari = banding['rows']
    assert januari[:5] == [1, 10, 15, 5, 50.0]
    assert februari[:5] == [2, 20, 10, -10, -50.0]
    assert banding['sql'] is None


def test_narasi_perbandingan_memakai_total_dua_sisi():
    teks = susun_blok([A, B], konversi, meta)['blocks'][2]['ringkasan']
    assert 'Unit terjual: 30 pada 2023 vs 25 pada 2024 (turun 16,7%)' in teks
    assert 'Total omzet: Rp 4.000 pada 2023 vs Rp 2.500 pada 2024 (turun 37,5%)' in teks
    assert 'Selisih unit terjual terbesar ada pada Februari: turun 10.' in teks


def test_kunci_tahun_bulan_berpasangan_menurut_bulan():
    kolom = ('periode', 'unit_terjual', 'total_omzet')
    kiri = hasil(2023, [('2023-01', 10, Decimal(1000)), ('2023-02', 20, Decimal(3000))], kolom)
    kanan = hasil(2024, [('2024-01', 15, Decimal(1500)), ('2024-02', 10, Decimal(1000))], kolom)
    blok = susun_blok([kiri, kanan], konversi, meta_periode)['blocks']
    assert 'Unit terjual tertinggi pada Februari 2023: 20.' in blok[0]['ringkasan']
    banding = blok[2]
    assert banding['columns'][0] == 'bulan' and banding['keys'] == ['bulan']
    assert [r[:5] for r in banding['rows']] == [[1, 10, 15, 5, 50.0], [2, 20, 10, -10, -50.0]]
    assert 'Unit terjual: 30 pada 2023 vs 25 pada 2024 (turun 16,7%)' in banding['ringkasan']


def test_kunci_tanggal_awal_bulan_juga_berpasangan():
    import datetime
    kolom = ('periode', 'unit_terjual', 'total_omzet')
    kiri = hasil(2023, [(datetime.date(2023, 1, 1), 10, Decimal(1)), ('2023-02-01', 20, Decimal(2))], kolom)
    kanan = hasil(2024, [(datetime.datetime(2024, 1, 1), 15, Decimal(1)), ('2024-02-01 00:00:00', 10, Decimal(1))], kolom)
    banding = susun_blok([kiri, kanan], konversi, meta_periode)['blocks'][2]
    assert banding['columns'][0] == 'bulan'
    assert [r[:3] for r in banding['rows']] == [[1, 10, 15], [2, 20, 10]]


def test_tanggal_harian_tidak_dipaksa_menjadi_bulan_dan_tanpa_kunci_bersama_tidak_dibandingkan():
    kolom = ('periode', 'unit_terjual', 'total_omzet')
    kiri = hasil(2023, [('2023-01-15', 10, Decimal(1))], kolom)
    kanan = hasil(2024, [('2024-01-15', 15, Decimal(1))], kolom)
    assert [b['type'] for b in susun_blok([kiri, kanan], konversi, meta_periode)['blocks']] == ['result', 'result']


def test_dua_sisi_bertahun_sama_menurut_isinya_tidak_dibandingkan():
    kolom = ('periode', 'unit_terjual', 'total_omzet')
    kiri = hasil(2023, [('2023-01', 10, Decimal(1))], kolom)
    kanan = hasil(2024, [('2023-01', 15, Decimal(1))], kolom)
    jenis = [b['type'] for b in susun_blok([kiri, kanan], konversi, meta_periode)['blocks']]
    assert jenis == ['result', 'result']


def test_kunci_hanya_di_satu_sisi_menjadi_kosong_bukan_nol():
    c = hasil(2024, [(1, 15, Decimal(1500)), (3, 7, Decimal(700))])
    banding = susun_blok([A, c], konversi, meta)['blocks'][2]
    baris = {r[0]: r for r in banding['rows']}
    assert baris[2][2:5] == [None, None, None]
    assert baris[3][1:5] == [None, 7, None, None]


def test_persen_kosong_bila_sisi_kiri_nol():
    kiri = hasil(2023, [(1, 0, Decimal(0))])
    kanan = hasil(2024, [(1, 5, Decimal(100))])
    baris = susun_blok([kiri, kanan], konversi, meta)['blocks'][2]['rows'][0]
    assert baris[3] == 5 and baris[4] is None


def test_metrik_tidak_aditif_tidak_dijumlahkan_lintas_baris_dalam_narasi():
    meta_rata = lambda sql, kolom, k: {'bulan': META['bulan'],
                                        'rata_faktur': {'kind': 'money', 'additive': False, 'aggregation': 'avg'}}
    kolom = ('bulan', 'rata_faktur')
    kiri = hasil(2023, [(1, Decimal(100)), (2, Decimal(120))], kolom)
    kanan = hasil(2024, [(1, Decimal(150)), (2, Decimal(130))], kolom)
    banding = susun_blok([kiri, kanan], konversi, meta_rata)['blocks'][2]
    assert banding['rows'][0][1:4] == [100.0, 150.0, 50.0]
    assert 'pada 2023 vs' not in banding['ringkasan'] and banding['totals'] == []


def test_struktur_kolom_berbeda_tidak_dibandingkan():
    lain = hasil(2024, [(1, 15)], ('bulan', 'unit_terjual'))
    jenis = [b['type'] for b in susun_blok([A, lain], konversi, meta)['blocks']]
    assert jenis == ['result', 'result']


def test_kunci_kembar_tidak_dibandingkan():
    kembar = hasil(2024, [(1, 15, Decimal(1)), (1, 3, Decimal(2))])
    assert susun_perbandingan(
        {'id': 'b1', 'label': '2023', 'kolom': A['kolom'], 'baris': A['baris'], 'column_metadata': META},
        {'id': 'b2', 'label': '2024', 'kolom': kembar['kolom'], 'baris': kembar['baris'], 'column_metadata': META},
        konversi, 'b3') is None


def test_satu_hasil_atau_lebih_dari_batas_bukan_blok():
    assert susun_blok([A], konversi, meta) is None
    assert susun_blok([A] * 7, konversi, meta) is None


def test_tiga_hasil_tanpa_perbandingan_otomatis():
    c = hasil(2025, [(1, 1, Decimal(1))])
    jenis = [b['type'] for b in susun_blok([A, B, c], konversi, meta)['blocks']]
    assert jenis == ['result', 'result', 'result']


def test_hasil_kosong_dinyatakan_kosong():
    kosong = hasil(2024, [])
    blok = susun_blok([A, kosong], konversi, meta)['blocks']
    assert blok[1]['ringkasan'] == 'Penjualan 2024: tidak ada baris data pada hasil ini.'
    assert blok[1]['rows'] == []


def test_satu_baris_mengutip_nilai():
    kiri = hasil(2023, [(None, 1032, Decimal(205884000000))], ('bulan', 'unit_terjual', 'total_omzet'))
    teks = susun_blok([kiri, B], konversi, meta)['blocks'][0]['ringkasan']
    assert teks == 'Penjualan 2023: unit terjual 1.032; total omzet Rp 205,88 Miliar.'


# ---- pemilihan hasil jamak ------------------------------------------------------------------

def _rekam(*ids):
    attempts, results = [], []
    for i in ids:
        attempts.append({'attempt_id': f'a{i}', 'ok': True, 'sql': f's{i}', 'executed_sql': f's{i}',
                         'sql_final_verifier': f's{i}'})
        results.append({'result_id': i, 'attempt_id': f'a{i}', 'sql': f's{i}', 'tool': 'run_sql',
                        'tool_succeeded': True, 'kolom': ['x'], 'baris': [{'x': 1}], 'n_baris': 1})
    return attempts, results


def test_pilih_beberapa_hasil_berurutan():
    attempts, results = _rekam('r1', 'r2', 'r3')
    dipilih = choose_results(attempts, results, 'r1', ['r2'], ['Satu', 'Dua'])
    assert dipilih['result_id'] == 'r1' and dipilih['block_ids'] == ['r1', 'r2']
    daftar = selected_blocks(results, dipilih)
    assert [d['result_id'] for d in daftar] == ['r1', 'r2'] and daftar[1]['title'] == 'Dua'


def test_hasil_ganda_atau_asing_ditolak():
    attempts, results = _rekam('r1', 'r2')
    with pytest.raises(ValueError):
        choose_results(attempts, results, 'r1', ['r1'])
    with pytest.raises(ValueError):
        choose_results(attempts, results, 'r1', ['r9'])
    with pytest.raises(ValueError):
        choose_results(attempts, results, 'r1', [f'r{i}' for i in range(2, 2 + MAX_HASIL_BLOK)])


def test_hasil_pendukung_tidak_bisa_jadi_blok():
    attempts, results = _rekam('r1', 'r2')
    results[1]['result_role'] = 'supporting'
    with pytest.raises(ValueError):
        choose_results(attempts, results, 'r1', ['r2'])


def test_judul_berangka_nilai_dibuang():
    attempts, results = _rekam('r1', 'r2')
    dipilih = choose_results(attempts, results, 'r1', ['r2'], ['Penjualan naik 12%', 'Penjualan 2024'])
    assert dipilih['block_titles'] == [None, 'Penjualan 2024']


def test_jumlah_judul_tak_cocok_diabaikan():
    attempts, results = _rekam('r1', 'r2')
    assert choose_results(attempts, results, 'r1', ['r2'], ['Satu'])['block_titles'] == [None, None]


def test_pilihan_tunggal_berikutnya_menghapus_blok_lama():
    attempts, results = _rekam('r1', 'r2')
    choose_results(attempts, results, 'r1', ['r2'])
    from app.services.agent_results import choose_result
    ulang = choose_result(attempts, results, 'r2')
    assert not ulang.get('block_ids') and selected_blocks(results, ulang) == []


def test_blok_kedaluwarsa_bila_ada_eksekusi_baru():
    attempts, results = _rekam('r1', 'r2')
    dipilih = choose_results(attempts, results, 'r1', ['r2'])
    results.append({'result_id': 'r3', 'tool': 'run_sql'})
    assert selected_blocks(results, dipilih) == []


# ---- ekspor snapshot: blok diperlakukan seperti tab -----------------------------------------

def test_ekspor_snapshot_memilih_blok_menurut_id():
    from types import SimpleNamespace
    from app.services.export_snapshot import build_snapshot_export
    jawaban = {'question': 'q', 'blocks': [
        {'id': 'b1', 'title': 'Penjualan 2023', 'columns': ['bulan', 'unit'], 'rows': [[1, 10]], 'sql': 'SELECT 1'},
        {'id': 'b3', 'title': 'Perbandingan 2023 dan 2024', 'columns': ['bulan', 'selisih'], 'rows': [[1, 5]], 'sql': None},
    ]}
    audit = {'generated_sql': 'SELECT 1', 'ai_json_filter': {}}
    payload = SimpleNamespace(branch_code='X', query_id=7, sql=None, tabs=None, tab_id='b3', tab_name='Perbandingan 2023 dan 2024')
    hasil = build_snapshot_export(payload, audit, jawaban)
    assert hasil['columns'] == ['bulan', 'selisih'] and hasil['rows'] == [[1, 5]]
    assert 'Cakupan ekspor: 1 dari 2' in hasil['report_notice']


def test_label_sisi_dari_isi_hasil_bukan_konteks_yang_memuat_kedua_tahun():
    kolom = ('bulan', 'unit_terjual', 'total_omzet')
    kiri = hasil(2023, [('2023-01', 10, Decimal(1))], kolom)
    kanan = hasil(2024, [('2024-01', 15, Decimal(1))], kolom)
    for h in (kiri, kanan):
        h['request_context'] = {'periods': ['2023', '2024']}
        h['title'] = 'Penjualan bulanan'
    banding = susun_blok([kiri, kanan], konversi, meta_periode)['blocks'][2]
    assert banding['columns'][1:3] == ['unit_terjual_2023', 'unit_terjual_2024']
    assert banding['rows'][0][:3] == [1, 10, 15]


def test_kolom_waktu_yang_salah_diberi_metadata_metrik_tetap_menjadi_kunci():
    kolom = ('bulan', 'unit_terjual', 'total_omzet')
    salah = lambda sql, k, c: {**{x: dict(META[x]) for x in k if x in META}, 'bulan': {'kind': 'quantity'}}
    kiri = hasil(2023, [('2023-01', 10, Decimal(1)), ('2023-02', 20, Decimal(2))], kolom)
    kanan = hasil(2024, [('2024-01', 15, Decimal(1)), ('2024-02', 10, Decimal(1))], kolom)
    banding = susun_blok([kiri, kanan], konversi, salah)['blocks'][2]
    assert banding['keys'] == ['bulan'] and banding['measures'] == ['unit_terjual', 'total_omzet']
    assert [r[:3] for r in banding['rows']] == [[1, 10, 15], [2, 20, 10]]


def test_hasil_terpotong_tidak_dibandingkan():
    banyak = [(m % 12 + 1, 1, Decimal(1)) for m in range(500)]
    kiri = hasil(2023, banyak)
    kiri['n_baris'] = 500
    jenis = [b['type'] for b in susun_blok([kiri, B], konversi, meta)['blocks']]
    assert jenis == ['result', 'result']


def test_daftar_mentah_tanpa_kunci_bersama_tidak_dibandingkan():
    kolom = ('nomor', 'hjakhir')
    meta_mentah = lambda sql, k, c: {'hjakhir': {'kind': 'money', 'additive': True}}
    kiri = hasil(2023, [('A-1', Decimal(5)), ('A-2', Decimal(6))], kolom)
    kanan = hasil(2024, [('B-1', Decimal(7)), ('B-2', Decimal(8))], kolom)
    for h, thn in ((kiri, '2023'), (kanan, '2024')):
        h['request_context'] = {'periods': [thn]}
    blok = susun_blok([kiri, kanan], konversi, meta_mentah)['blocks']
    assert [b['type'] for b in blok] == ['result', 'result']


def test_narasi_tanpa_puncak_untuk_daftar_panjang():
    kolom = ('nomor', 'hjakhir')
    meta_mentah = lambda sql, k, c: {'hjakhir': {'kind': 'money', 'additive': True}}
    panjang = hasil(2023, [(f'A-{i}', Decimal(i)) for i in range(100)], kolom)
    teks = susun_blok([panjang, panjang], konversi, meta_mentah)['blocks'][0]['ringkasan']
    assert teks == 'Penjualan 2023: 100 baris.'


def test_perbandingan_membawa_sisi_dan_total_terstruktur():
    banding = susun_blok([A, B], konversi, meta)['blocks'][2]
    assert banding['sides'] == ['2023', '2024']
    unit = next(t for t in banding['totals'] if t['measure'] == 'unit_terjual')
    assert (unit['left'], unit['right'], unit['selisih'], unit['persen']) == (30, 25, -5, -16.7)
    assert unit['kind'] == 'quantity'


# ---- satu hasil berkolom tahun dipecah per tahun -----------------------------------------------

def _hasil_dua_tahun(bulanan=False):
    if bulanan:
        kolom = ['tahun', 'bulan', 'unit_terjual', 'total_omzet']
        baris = [dict(zip(kolom, v)) for v in [(2023, 1, 10, Decimal(1000)), (2023, 2, 20, Decimal(3000)),
                                                (2024, 1, 15, Decimal(1500)), (2024, 2, 10, Decimal(1000))]]
    else:
        kolom = ['tahun', 'unit_terjual', 'total_omzet']
        baris = [dict(zip(kolom, v)) for v in [(2023, 1032, Decimal(205884000000)), (2024, 952, Decimal(189924000000))]]
    return kolom, baris


def test_hasil_tahunan_satu_baris_dipecah_menjadi_dua_blok_dan_perbandingan():
    from app.services.answer_blocks import partisi_per_tahun
    kolom, baris = _hasil_dua_tahun()
    bagian = partisi_per_tahun(kolom, baris, ['2023', '2024'], 'SELECT 1', 'bandingkan penjualan 2023 vs 2024', {})
    assert [b['title'] for b in bagian] == ['Penjualan 2023', 'Penjualan 2024']
    meta_t = lambda sql, k, c: {'tahun': {'kind': 'dimension'}, 'unit_terjual': dict(META['unit_terjual']),
                                'total_omzet': dict(META['total_omzet'])}
    blok = susun_blok(bagian, konversi, meta_t)['blocks']
    assert [b['type'] for b in blok] == ['result', 'result', 'comparison']
    assert 'Unit terjual: 1.032 pada 2023 vs 952 pada 2024 (turun 7,8%)' in blok[2]['ringkasan']


def test_hasil_bulanan_dua_tahun_dipecah_dan_berpasangan_menurut_bulan():
    from app.services.answer_blocks import partisi_per_tahun
    kolom, baris = _hasil_dua_tahun(bulanan=True)
    bagian = partisi_per_tahun(kolom, baris, ['2023', '2024'], 'SELECT 1', 'penjualan per bulan', {})
    meta_t = lambda sql, k, c: {'tahun': {'kind': 'dimension'}, 'bulan': META['bulan'],
                                'unit_terjual': dict(META['unit_terjual']), 'total_omzet': dict(META['total_omzet'])}
    banding = susun_blok(bagian, konversi, meta_t)['blocks'][2]
    assert [r[:3] for r in banding['rows']] == [[1, 10, 15], [2, 20, 10]]


def test_partisi_ditolak_bila_tahun_tidak_persis_yang_diminta():
    from app.services.answer_blocks import partisi_per_tahun
    kolom, baris = _hasil_dua_tahun()
    assert partisi_per_tahun(kolom, baris, ['2023', '2024', '2025'], 'x', 'q', {}) is None
    assert partisi_per_tahun(kolom, baris[:1], ['2023', '2024'], 'x', 'q', {}) is None
    assert partisi_per_tahun(['x'], [{'x': 1}], ['2023', '2024'], 'x', 'q', {}) is None
    assert partisi_per_tahun(kolom, baris, ['2023'], 'x', 'q', {}) is None


def test_satu_pasang_angka_dibandingkan_walau_metrik_tidak_aditif():
    kolom = ('bulan', 'rata_faktur')
    meta_rata = lambda sql, k, c: {'bulan': META['bulan'], 'rata_faktur': {'kind': 'money', 'additive': False}}
    kiri = hasil(2023, [(None, Decimal(100))], kolom)
    kanan = hasil(2024, [(None, Decimal(150))], kolom)
    banding = susun_blok([kiri, kanan], konversi, meta_rata)['blocks'][2]
    assert 'pada 2023 vs' in banding['ringkasan'] and 'naik 50%' in banding['ringkasan']
