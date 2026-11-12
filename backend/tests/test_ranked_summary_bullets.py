"""Regression for actual ClickHouse audit 13825: list ordinals are not units."""
import pytest
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman

SQL=('SELECT m.kode AS kode_model,m.nama AS nama_model,count(p.nomor) AS jumlah_unit '
     'FROM untt_penjualan p LEFT JOIN untt_pesanankendaraan pk ON p.nomor_pesanan=pk.nomor '
     'LEFT JOIN untm_tipe t ON pk.kode_tipe=t.kode '
     'LEFT JOIN untm_model m ON t.kode_model=m.kode '
     'WHERE p.batal=0 AND p.retur=0 GROUP BY m.kode,m.nama ORDER BY jumlah_unit DESC LIMIT 5')
ROWS=[['DD11','BRIO SATYA E CVT',2393],['DD1T','BRIO SATYA E MT CKD',1920],
      ['RU1D','HR-V 1.5 E CVT',1790],['MOB','MOBILIO E',1206],['DD13','BRIO RS CVT',663]]
COLS=['kode_model','nama_model','jumlah_unit']
DRAFT='\n'.join(f'{i}. {row[1]} ({row[0]}) — {row[2]:,} unit'.replace(',','.') for i,row in enumerate(ROWS,1))


def checked(draft,sql=SQL,rows=ROWS):
    proof={}
    value=_ringkasan_vanna_sdk_aman('5 model terlaris berdasarkan jumlah unit penjualan',draft,rows,len(rows),
        columns=COLS,sql=sql,diagnostics=proof)
    return value,proof


def test_numbered_ranking_with_exact_ordered_labels_is_not_rejected_as_statistics():
    value,proof=checked(DRAFT)
    assert value==DRAFT and proof['decision']=='accepted'


@pytest.mark.parametrize('draft',[DRAFT.replace('2. BRIO','3. BRIO'),
    DRAFT.replace('BRIO SATYA E MT CKD','MODEL REKAAN'),
    DRAFT.replace('1. BRIO SATYA E CVT (DD11)','1. BRIO SATYA E MT CKD (DD1T)'),
    DRAFT.replace('1.920 unit','777 unit'), DRAFT+'\nTerjual 2 unit.'])
def test_list_format_never_approves_wrong_order_labels_or_business_numbers(draft):
    value,proof=checked(draft)
    assert value!=draft and proof['decision']=='rejected'


def test_query_without_numeric_order_does_not_prove_ranking_ordinals():
    _,proof=checked(DRAFT,SQL.replace('ORDER BY jumlah_unit DESC','ORDER BY nama_model'))
    assert proof['decision']=='rejected'

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
