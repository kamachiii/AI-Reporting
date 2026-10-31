import pytest
from scripts.accuracy_matrix_validation import compare_table,compare_response,canonical


def oracle(columns,rows):return {'verdict':{'ok':True},'result':{'columns':columns,'rows':rows}}


def test_compare_preserves_decimal_null_zero_duplicates_and_column_identity():
    ref=oracle(['nomor','hjakhir'],[['001','1234567890123456789.1234'],['002',None],['003',0]])
    assert compare_table({'columns':['hjakhir','nomor'],'rows':[['1234567890123456789.1234','001'],[None,'002'],[0,'003']]},ref)
    for bad in ([['001',1234567890123456800],['002',None],['003',0]],
                [['1','1234567890123456789.1234'],['002',None],['003',0]],
                [['001','1234567890123456789.1234'],['002',0],['003',0]],
                [['001','1234567890123456789.1234'],['002',None],['003',0],['003',0]]):
        with pytest.raises(AssertionError):compare_table({'columns':['nomor','hjakhir'],'rows':bad},ref)


def test_month_label_must_match_its_year():
    ref=oracle(['tahun','bulan','jumlah_unit'],[[2024,2,3]])
    assert compare_table({'columns':['tahun','bulan','jumlah_unit'],'rows':[[2024,'Februari 2024',3]]},ref)
    with pytest.raises(AssertionError):compare_table({'columns':['tahun','bulan','jumlah_unit'],'rows':[[2024,'Februari 2023',3]]},ref)


def test_missing_domain_cannot_pass_even_when_one_tab_is_correct():
    ref=oracle(['jumlah_unit'],[[4]])
    with pytest.raises(AssertionError):compare_response({'tabs':[{'id':'sub_mobil','columns':['jumlah_unit'],'rows':[[4]]}]},{'sub_mobil':ref,'sub_pembelian':ref})


def test_partial_or_truncated_results_never_pass_as_complete():
    ref=oracle(['jumlah_unit'],[[4]])
    for flag in ('is_partial','truncated','is_truncated'):
        with pytest.raises(AssertionError):compare_table({'columns':['jumlah_unit'],'rows':[[4]],flag:True},ref)


def test_native_fanout_visit_alias_compares_all_domains_and_exact_amounts():
    refs = {
        'sub_servis': oracle(['jumlah_kunjungan'], [[7]]),
        'sub_mobil': oracle(['jumlah_unit', 'omzet'], [[5, '350000007.1234']]),
    }
    body = {'tabs': [
        {'id': 'sub_servis', 'columns': ['kunjungan_wo_servis_valid'], 'rows': [[7]]},
        {'id': 'sub_mobil', 'columns': ['unit_terjual', 'total_omzet'],
         'rows': [[5, '350000007.1234']]},
    ]}
    assert compare_response(body, refs)['sub_servis']['all_groups_match']
    body['tabs'][0]['rows'] = [[8]]
    with pytest.raises(AssertionError, match='Rows/groups differ'):
        compare_response(body, refs)


@pytest.mark.parametrize('column', ['jumlah_faktur', 'pendapatan_jasa', 'jumlah_task', 'jumlah_unit'])
def test_visits_are_not_interchangeable_with_other_service_metrics(column):
    with pytest.raises(AssertionError, match='Missing requested columns'):
        compare_table({'columns': [column], 'rows': [[7]]}, oracle(['jumlah_kunjungan'], [[7]]))


def test_duplicate_column_names_cannot_hide_missing_dimension():
    with pytest.raises(AssertionError):
        compare_table({'columns': ['tahun', 'tahun', 'jumlah_unit'], 'rows': [[2024, 2023, 5]]},
                      oracle(['tahun', 'bulan', 'jumlah_unit'], [[2024, 2, 5]]))


def year_reference(sql="SELECT COUNT(*) AS jumlah_kunjungan FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"):
    return {**oracle(['jumlah_kunjungan'], [[7]]), 'sql':sql}


def test_a_context_year_column_must_match_the_verified_oracle_calendar():
    actual = {'columns':['tahun','jumlah_kunjungan_servis'], 'rows':[['2024',7]]}
    assert compare_table(actual, year_reference())['all_groups_match']
    for bad in [
        {'columns':['tahun','jumlah_kunjungan_servis'], 'rows':[[2023,7]]},
        {'columns':['tahun','jumlah_kunjungan_servis'], 'rows':[[2024,6]]},
        {'columns':['tahun','jumlah_kunjungan_servis'], 'rows':[[2024,7],[2024,7]]},
        {'columns':['model','jumlah_kunjungan_servis'], 'rows':[['A',7]]},
        {'columns':['tahun','bulan','jumlah_kunjungan_servis'], 'rows':[[2024,2,7]]},
    ]:
        with pytest.raises(AssertionError):compare_table(bad, year_reference())


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) AS jumlah_kunjungan FROM srvt_wo',
    'SELECT 2024 AS tahun,COUNT(*) AS jumlah_kunjungan FROM srvt_wo',
    "SELECT COUNT(*) AS jumlah_kunjungan FROM srvt_wo WHERE tanggal>='2023-01-01' AND tanggal<'2025-01-01'",
])
def test_a_title_or_one_returned_year_does_not_establish_shared_year_scope(sql):
    with pytest.raises(AssertionError):
        compare_table({'columns':['tahun','jumlah_kunjungan_servis'], 'rows':[[2024,7]]}, year_reference(sql))


@pytest.mark.parametrize('alias', ['jumlah_kunjungan_wo_servis', 'total_kunjungan_wo_valid',
                                  'kunjungan_servis_valid', 'jumlah_wo_servis', 'count_wo_service'])
def test_visit_alias_word_order_and_qualifiers_do_not_need_individual_whitelists(alias):
    assert compare_table({'columns':[alias], 'rows':[[7]]}, oracle(['jumlah_kunjungan'], [[7]]))


@pytest.mark.parametrize('alias', ['jumlah_kunjungan_faktur', 'nominal_kunjungan', 'jumlah_wo_detail',
                                  'jumlah_faktur_servis', 'wo_id', 'jumlah_task', 'rata_rata_kunjungan'])
def test_other_service_sources_and_aggregations_are_not_visit_aliases(alias):
    with pytest.raises(AssertionError):
        compare_table({'columns':[alias], 'rows':[[7]]}, oracle(['jumlah_kunjungan'], [[7]]))
