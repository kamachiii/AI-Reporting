"""Regression for misleading business guidance found by the local KB audit."""
from app.services.automotive_thesaurus import AUTOMOTIVE_DOMAIN_RULES


def rules(category):
    return ' '.join(next(r['guidelines'] for r in AUTOMOTIVE_DOMAIN_RULES
                         if r['category'] == category)).lower()


def test_sales_guidance_does_not_invent_an_alternative_amount_column():
    assert 'untt_penjualan.hargajual' not in rules('penjualan_unit')


def test_visit_guidance_does_not_invent_an_alternative_wo_identifier():
    assert 'srvt_wo.nomor_pkb' not in rules('servis_bengkel')


def test_customer_identity_is_not_merged_only_by_name():
    text = rules('pelanggan_customer')
    assert 'telepon' not in text
    assert 'group by c.nomor, c.nama' in text


def test_parts_identity_comes_from_parts_not_job_description():
    text = rules('suku_cadang_inventori')
    assert 'srvt_fakturdetail' in text
    assert 'kode_referensi' in text
    assert "nama suku cadang/item yang diganti adalah 'd.nama_tasklist'" not in text


def test_stock_guidance_includes_period_and_location():
    text = rules('suku_cadang_inventori')
    assert 'periode' in text
    assert 'lokasi' in text or 'cabang' in text


def test_profit_guidance_does_not_claim_gross_purchase_difference_is_official_profit():
    text = rules('ar_ap_aging_keuangan')
    assert 'sum(p.hjakhir - b.hpunit)' not in text
    assert 'vw_detailprofit' in text
    assert 'dashboard' in text
    assert 'klarifikasi' in text
    assert 'leasing a, b, c' not in text


def test_outstanding_spk_keeps_valid_sale_status_and_partial_fulfillment_explicit():
    text = rules('spk_dan_pemesanan')
    assert 'jumlahpenjualan' in text
    assert 'batal' in text and 'retur' in text
    assert 'sebagian' in text


def test_foreign_key_guidance_does_not_assume_vin_is_a_unique_transaction_key():
    text = rules('penjualan_unit')
    assert 'kardinalitas' in text
    assert 'komposit' in text


def test_total_revenue_guidance_does_not_add_invoice_parts_twice():
    text = rules('komparasi_performa_tahunan')
    assert 'komponen' in text
    assert 'dua kali' in text


def test_tenant_correction_preserves_custom_schema_columns_and_access_policy():
    from app.services.kb_corrections import correct_tenant_kb
    raw = {'catatan_kolom': {'untt_penjualan.hjpokok': 'Custom cost'},
           'tabel_diizinkan': ['untt_penjualan'], 'tabel_dilarang': ['secret'],
           'glossary': [{'istilah': 'custom', 'arti': 'custom meaning'}]}
    schema = {'tables': {'untt_penjualan': {'columns': [{'name': 'hjpokok'}]}}}
    result = correct_tenant_kb(raw, schema)
    assert result == raw
    assert result is not raw


def test_tenant_correction_removes_only_proven_absent_columns():
    from app.services.kb_corrections import correct_tenant_kb
    raw = {'catatan_kolom': {'untt_penjualan.hjpokok': 'Cost',
                            'untt_penjualan.hargajual': 'Sale',
                            'untt_penjualan.hjakhir': 'Final'}}
    schema = {'tables': {'untt_penjualan': {'columns': [{'name': 'hjakhir'}]}}}
    assert set(correct_tenant_kb(raw, schema)['catatan_kolom']) == {'untt_penjualan.hjakhir'}
    assert correct_tenant_kb(raw, {}) == raw
    assert len(raw['catatan_kolom']) == 3


def test_kilometer_correction_is_scoped_and_does_not_claim_absolute_spelling():
    from app.services.kb_corrections import correct_tenant_kb
    raw = {'glossary': [{'istilah': 'service 20000km', 'arti': 'old %20K% rule'}]}
    text = correct_tenant_kb(raw, {})['glossary'][0]['arti']
    assert '120K/220K' in text
    assert "([^0-9]|$)" in text
    assert 'jangan mengklaim TIDAK PERNAH' in text
    assert raw['glossary'][0]['arti'] == 'old %20K% rule'


def test_uncertain_definitions_are_not_marked_as_approved_business_truth():
    from app.services.kb_corrections import GLOBAL_TEXT_CORRECTIONS, review_metadata
    assert GLOBAL_TEXT_CORRECTIONS[9647][0] == 'unconfirmed_mapping'
    assert 'bank belum tersedia' in GLOBAL_TEXT_CORRECTIONS[9647][1].lower()
    assert GLOBAL_TEXT_CORRECTIONS[9649][0] == 'unconfirmed_metric'
    assert not review_metadata('definition')['kb_review']['business_authority_approved']


def test_generated_glossary_uses_same_profit_and_total_definitions_as_fact_review():
    from poc_vanna._gen_kb_context import buat_glosarium
    from app.services.kb_corrections import GLOBAL_TEXT_CORRECTIONS
    items = {i['id']: i for i in buat_glosarium()}
    for key, source in [('GL-11', 9656), ('GL-12', 9656), ('GL-18', 16895),
                        ('GL-20', 9649), ('GL-17', 9646)]:
        assert items[key]['isi'] == GLOBAL_TEXT_CORRECTIONS[source][1]
