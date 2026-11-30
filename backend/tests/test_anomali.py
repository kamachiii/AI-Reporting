"""Deteksi anomali deterministik: temuan hanya dari baris hasil, tanpa menyimpulkan sebab."""
from decimal import Decimal

from app.services.anomali import deteksi_anomali, untuk_model

META = {
    'bulan': {'kind': 'dimension', 'period_unit': 'month'},
    'unit_terjual': {'kind': 'quantity', 'label': 'Unit terjual', 'additive': True},
    'omzet': {'kind': 'money', 'label': 'Omzet', 'additive': True},
}
UNIT_2023 = [68, 56, 93, 69, 102, 60, 77, 75, 92, 85, 85, 170]


def seri(nilai, bulan=None, ukur='unit_terjual'):
    bulan = bulan or list(range(1, len(nilai) + 1))
    return ['bulan', ukur], [{'bulan': b, ukur: v} for b, v in zip(bulan, nilai)]


def test_lonjakan_desember_ditemukan_dengan_bukti_baris():
    kolom, baris = seri(UNIT_2023)
    temuan = deteksi_anomali(kolom, baris, META)
    assert [t['jenis'] for t in temuan] == ['lonjakan']
    t = temuan[0]
    assert t['key_label'] == 'Desember' and t['row_index'] == 11 and t['value'] == Decimal(170)
    assert t['median'] == Decimal(81)
    assert 'Desember: unit terjual 170, sekitar 2,1 kali median periode lain (81)' in t['kalimat']
    assert 'sebab' not in t['kalimat'].lower() and 'karena' not in t['kalimat'].lower()


def test_pola_biasa_tidak_menghasilkan_temuan():
    kolom, baris = seri([50, 52, 49, 51, 53, 48, 50, 52, 51, 49, 50, 52])
    assert deteksi_anomali(kolom, baris, META) == []


def test_data_terlalu_sedikit_tidak_dinilai():
    kolom, baris = seri([10, 10, 10, 500, 10])
    assert deteksi_anomali(kolom, baris, META) == []


def test_penurunan_tajam_dilaporkan_sebagai_penurunan():
    kolom, baris = seri([100, 98, 102, 101, 99, 100, 103, 20, 101, 99])
    t = deteksi_anomali(kolom, baris, META)[0]
    assert t['jenis'] == 'penurunan' and t['key_label'] == 'Agustus'


def test_nilai_nol_dinyatakan_nol_pada_hasil_bukan_transaksi_nol():
    kolom, baris = seri([40, 44, 41, 0, 43, 42, 45, 41])
    t = deteksi_anomali(kolom, baris, META)[0]
    assert t['jenis'] == 'nol' and 'bernilai 0 pada hasil' in t['kalimat']
    assert 'transaksi' not in t['kalimat'].lower()


def test_celah_kalender_bukan_klaim_transaksi_nol():
    kolom, baris = seri([40, 44, 41, 43, 42, 45, 41, 40], bulan=[1, 2, 3, 6, 7, 8, 9, 10])
    celah = [t for t in deteksi_anomali(kolom, baris, META) if t['jenis'] == 'celah']
    assert len(celah) == 1
    assert 'April, Mei' in celah[0]['kalimat'] and 'belum berarti transaksinya nol' in celah[0]['kalimat']


def test_kunci_tahun_bulan_dan_dua_metrik():
    kolom = ['bulan', 'unit_terjual', 'omzet']
    baris = [{'bulan': f'2023-{m:02d}', 'unit_terjual': u, 'omzet': Decimal(u) * 200_000_000}
             for m, u in enumerate(UNIT_2023, 1)]
    temuan = deteksi_anomali(kolom, baris, META)
    assert {t['measure'] for t in temuan} == {'unit_terjual', 'omzet'}
    assert all(t['key_label'] == 'Desember 2023' for t in temuan)


def test_kolom_waktu_berlabel_metrik_tidak_dianalisis_sebagai_metrik():
    meta_salah = {**META, 'bulan': {'kind': 'quantity'}}
    kolom, baris = seri(UNIT_2023)
    temuan = deteksi_anomali(kolom, baris, meta_salah)
    assert all(t['measure'] != 'bulan' for t in temuan) and temuan[0]['measure'] == 'unit_terjual'


def test_tanpa_kunci_bervariasi_atau_tanpa_metrik_tidak_ada_temuan():
    assert deteksi_anomali(['unit_terjual'], [{'unit_terjual': 5}] * 8, META) == []
    assert deteksi_anomali(['bulan'], [{'bulan': i} for i in range(1, 9)], META) == []
    assert deteksi_anomali([], [], META) == []


def test_simpangan_nol_memakai_cadangan_dan_tidak_membagi_nol():
    kolom, baris = seri([10, 10, 10, 10, 10, 10, 10, 90])
    assert deteksi_anomali(kolom, baris, META)[0]['jenis'] == 'lonjakan'
    kolom, baris = seri([10] * 8)
    assert deteksi_anomali(kolom, baris, META) == []


def test_bentuk_untuk_model_serial_dan_ringkas():
    kolom, baris = seri(UNIT_2023)
    ringkas = untuk_model(deteksi_anomali(kolom, baris, META))
    assert ringkas[0]['periode'] == 'Desember' and ringkas[0]['nilai'] == 170.0 and ringkas[0]['baris'] == 11
    import json
    json.dumps(ringkas)


# ---- blok temuan, dugaan, dan tool -----------------------------------------------------------

def _hasil_deret(result_id='rs1'):
    kolom = ['bulan', 'unit_terjual']
    return {'result_id': result_id, 'title': 'Penjualan 2023', 'sql': 'SELECT 1', 'kolom': kolom,
            'baris': [{'bulan': m, 'unit_terjual': u} for m, u in enumerate(UNIT_2023, 1)],
            'n_baris': 12, 'request_context': {}}


def _meta(sql, kolom, konteks):
    return {c: dict(META[c]) for c in kolom if c in META}


def test_satu_hasil_dengan_temuan_menjadi_blok_hasil_dan_temuan_dengan_bukti_baris():
    from app.services.answer_blocks import susun_blok
    h = _hasil_deret()
    temuan = [{'result_id': 'rs1', 'temuan': deteksi_anomali(h['kolom'], h['baris'], META)}]
    r = susun_blok([h], lambda v: v, _meta, temuan=temuan)
    assert [b['type'] for b in r['blocks']] == ['result', 'finding']
    finding = r['blocks'][1]
    assert finding['for'] == 'b1' and finding['certainty'] == 'data'
    assert finding['items'][0]['row'] == 11 and finding['items'][0]['jenis'] == 'lonjakan'
    assert r['blocks'][0]['rows'][11][1] == 170  # bukti baris menunjuk nilai yang sama
    assert '1 temuan menyimpang' in r['ringkasan']


def test_temuan_untuk_hasil_lain_atau_tanpa_result_id_tidak_ditampilkan():
    from app.services.answer_blocks import susun_blok
    h = _hasil_deret()
    t = deteksi_anomali(h['kolom'], h['baris'], META)
    assert susun_blok([h], lambda v: v, _meta, temuan=[{'result_id': 'lain', 'temuan': t}]) is None
    h2 = {**h, 'result_id': None}
    assert susun_blok([h2], lambda v: v, _meta, temuan=[{'result_id': None, 'temuan': t}]) is None


def test_dugaan_menjadi_blok_dengan_label_dugaan_bukan_temuan():
    from app.services.answer_blocks import susun_blok
    r = susun_blok([_hasil_deret()], lambda v: v, _meta, dugaan=['Mungkin ada program akhir tahun.'])
    blok = r['blocks'][-1]
    assert blok['type'] == 'hypothesis' and blok['certainty'] == 'hypothesis'
    assert blok['items'] == ['Mungkin ada program akhir tahun.']


def test_dugaan_berangka_dibuang_tahun_boleh():
    from app.services.agent_results import dugaan_aman
    hasil = dugaan_aman(['Mungkin ada promo akhir 2023.', 'Naik 40% karena promo', 'Terjual Rp 5 juta lebih banyak',
                         'Ada 12 unit tambahan', '  ', 'Kemungkinan stok kosong di awal tahun'])
    assert hasil == ['Mungkin ada promo akhir 2023.', 'Kemungkinan stok kosong di awal tahun']
    assert dugaan_aman(['a ' * 400])[0].__len__() <= 280
    assert len(dugaan_aman(['satu', 'dua', 'tiga', 'empat'])) == 3


def _jalankan_tool(eksekusi, result_id, monkeypatch=None):
    import asyncio
    import app.services.result_semantics as semantik
    semantik_asli = semantik.result_column_metadata
    semantik.result_column_metadata = lambda sql, kolom, **kw: {c: dict(META[c]) for c in kolom if c in META}
    from app.services.anomali_tool import buat_tool_anomali
    catatan = []
    tool = buat_tool_anomali(eksekusi, catatan)
    args = tool.get_args_schema()(result_id=result_id)
    try:
        hasil = asyncio.run(tool.execute(None, args))
    finally:
        semantik.result_column_metadata = semantik_asli
    return hasil, catatan


def test_tool_mengembalikan_temuan_dan_mencatatnya_untuk_blok():
    import json
    h = {**_hasil_deret(), 'tool_succeeded': True}
    hasil, catatan = _jalankan_tool([h], 'rs1')
    assert hasil.success is True
    isi = json.loads(hasil.result_for_llm)
    assert isi['temuan'][0]['periode'] == 'Desember'
    assert catatan[0]['result_id'] == 'rs1' and catatan[0]['temuan'][0]['jenis'] == 'lonjakan'


def test_tool_menolak_result_id_asing_gagal_atau_meta():
    h = {**_hasil_deret(), 'tool_succeeded': True}
    assert _jalankan_tool([h], 'asing')[0].success is False
    assert _jalankan_tool([{**h, 'tool_succeeded': False}], 'rs1')[0].success is False
    assert _jalankan_tool([{**h, 'meta': True}], 'rs1')[0].success is False


def test_tool_tanpa_penyimpangan_menyuruh_menyampaikan_apa_adanya():
    import json
    h = {'result_id': 'rs2', 'tool_succeeded': True, 'sql': 'SELECT 1', 'kolom': ['bulan', 'unit_terjual'],
         'baris': [{'bulan': m, 'unit_terjual': 50 + (m % 3)} for m in range(1, 13)], 'n_baris': 12}
    hasil, catatan = _jalankan_tool([h], 'rs2')
    isi = json.loads(hasil.result_for_llm)
    assert isi['temuan'] == [] and 'jangan mengarang' in isi['catatan'].lower()


def test_hasil_pendukung_boleh_jadi_blok_tambahan_hanya_bila_diizinkan():
    from app.services.agent_results import choose_results
    attempts = [{'attempt_id': f'a{i}', 'ok': True, 'sql': f's{i}', 'executed_sql': f's{i}', 'sql_final_verifier': f's{i}'}
                for i in (1, 2)]
    hasil = [{'result_id': f'rs{i}', 'attempt_id': f'a{i}', 'sql': f's{i}', 'tool': 'run_sql', 'tool_succeeded': True,
              'kolom': ['x'], 'baris': [], 'n_baris': 0} for i in (1, 2)]
    hasil[1]['result_role'] = 'supporting'
    import pytest
    with pytest.raises(ValueError):
        choose_results(attempts, hasil, 'rs1', ['rs2'])
    dipilih = choose_results(attempts, hasil, 'rs1', ['rs2'], boleh_pendukung=True)
    assert dipilih['block_ids'] == ['rs1', 'rs2']
    # hasil utama tetap harus kandidat jawaban, bukan pendukung
    with pytest.raises(ValueError):
        choose_results(attempts, hasil, 'rs2', ['rs1'], boleh_pendukung=True)


def test_penelusuran_diberi_judul_dari_kolom_rincian():
    from app.services.answer_blocks import susun_blok
    utama = _hasil_deret()
    rincian = {'result_id': 'rs9', 'title': None, 'penelusuran': True, 'sql': 'x',
               'kolom': ['bulan', 'model', 'unit_terjual'], 'n_baris': 2, 'request_context': {},
               'baris': [{'bulan': 12, 'model': 'A', 'unit_terjual': 90}, {'bulan': 12, 'model': 'B', 'unit_terjual': 80}]}
    meta_r = lambda sql, kolom, k: {c: dict(META[c]) for c in kolom if c in META}
    r = susun_blok([utama, rincian], lambda v: v, meta_r)
    assert [b['title'] for b in r['blocks'] if b['type'] == 'result'] == ['Penjualan 2023', 'Rincian per model']


def test_peringkat_kelompok_tidak_dianalisis_proaktif_tetapi_boleh_bila_diminta():
    kolom = ['model', 'unit_terjual']
    baris = [{'model': f'M{i}', 'unit_terjual': u} for i, u in enumerate([300, 60, 55, 52, 50, 48, 45, 40], 1)]
    assert deteksi_anomali(kolom, baris, META, hanya_deret_waktu=True) == []
    assert deteksi_anomali(kolom, baris, META)[0]['key_label'] == 'M1'


def test_deret_bulan_tetap_dianalisis_proaktif():
    kolom, baris = seri(UNIT_2023)
    assert deteksi_anomali(kolom, baris, META, hanya_deret_waktu=True)[0]['key_label'] == 'Desember'
