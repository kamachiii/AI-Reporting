"""Runtime schema hints must not authorize an unconfirmed sales->stock mapping."""
from app.services.vanna_context import runtime_kb_items


def test_two_physical_model_paths_are_candidates_until_kb_or_user_selects_one():
    fields={
        'untm_model':['kode','nama'], 'untm_tipe':['kode','nama','kode_model'],
        'untt_datakendaraan':['norangka','kode_tipe'],
        'untt_penjualan':['norangka','nomor_pesanan'],
        'untt_pesanankendaraan':['nomor','kode_tipe'],
    }
    schema={'tables':{name:{'columns':[{'name':c} for c in cols]} for name,cols in fields.items()}}
    hint=next(i for i in runtime_kb_items(schema,{}) if i['id']=='definition:vehicle_model')
    assert hint['kb_review']['business_authority_approved'] is False
    assert 'untt_datakendaraan' in hint['isi']
    assert 'untt_pesanankendaraan' in hint['isi']
    assert 'kandidat' in hint['isi']
    assert 'klarifikasi' in hint['isi']
    assert 'gunakan LEFT JOIN dari untt_penjualan ke kendaraan' not in hint['isi']


def test_forbidden_order_mapping_is_not_offered_as_a_candidate():
    fields={'untm_model':['kode','nama'], 'untm_tipe':['kode','nama','kode_model'],
        'untt_datakendaraan':['norangka','kode_tipe'], 'untt_penjualan':['norangka','nomor_pesanan'],
        'untt_pesanankendaraan':['nomor','kode_tipe']}
    schema={'tables':{name:{'columns':[{'name':c} for c in cols]} for name,cols in fields.items()}}
    hint=next(i for i in runtime_kb_items(schema,{},forbidden=['untt_pesanankendaraan'])
              if i['id']=='definition:vehicle_model')
    assert 'untt_pesanankendaraan' not in hint['isi']
