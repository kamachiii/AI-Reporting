from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna
from app.services.result_shape_guard import validate_vanna_result_shape
from app.services.request_semantics import domain_specs

CUSTOMER_NAME_SQL = """SELECT COALESCE(c.nama,'Customer belum tersedia') AS customer,COUNT(p.nomor) AS jumlah_unit
FROM untt_penjualan p LEFT JOIN untt_pesanankendaraan pk ON pk.nomor=p.nomor_pesanan
LEFT JOIN glbm_customer c ON c.nomor=pk.nomor_customer
WHERE p.tanggal>='2024-01-01' AND p.tanggal<'2025-01-01'
GROUP BY COALESCE(c.nama,'Customer belum tersedia') ORDER BY jumlah_unit DESC LIMIT 10"""


def test_customer_name_only_grouping_cannot_merge_distinct_customers():
    reason=validate_vanna_result_shape(CUSTOMER_NAME_SQL,'Top 10 customer dengan pembelian unit terbanyak tahun 2024')
    assert reason and 'identitas' in reason.lower()


def test_customer_code_and_name_grouping_is_accepted():
    sql=CUSTOMER_NAME_SQL.replace('SELECT COALESCE','SELECT c.nomor AS nomor_customer,COALESCE').replace(
        "GROUP BY COALESCE",'GROUP BY c.nomor,COALESCE')
    assert validate_vanna_result_shape(sql,'Top 10 customer dengan pembelian unit terbanyak tahun 2024') is None


def test_parts_invoice_is_source_context_not_extra_service_domain():
    q='Top 10 sparepart berdasarkan nilai DPP faktur servis tahun 2024'
    assert set(domain_specs(q)) == {'part'}
    assert _fanout_multi_domain_vanna(q) is None
    assert domain_specs(q)['part']['fact_source']=='srvt_fakturdetail'


def test_explicit_parts_and_service_comparison_keeps_two_domains():
    q='Bandingkan sparepart dan omzet faktur servis tahun 2024'
    assert set(domain_specs(q))=={'part','servis'}
    assert len(_fanout_multi_domain_vanna(q))==2


def test_invoice_parts_rejects_joining_counter_detail_to_service_invoice():
    sql="""SELECT p.kode_parts AS sparepart,SUM(p.subtotal) AS dpp
FROM srvt_partcounterfakturdetail p JOIN srvt_faktur f ON f.nomor=p.nomor_faktur
WHERE f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01'
GROUP BY p.kode_parts ORDER BY dpp DESC LIMIT 10"""
    reason=validate_vanna_result_shape(sql,'Top 10 sparepart berdasarkan nilai DPP faktur servis tahun 2024')
    assert reason and 'sumber' in reason.lower()


def test_stock_quantity_is_not_a_count_of_rows():
    sql="""SELECT kode_cabang AS lokasi,COUNT(*) AS jumlah_part_stok_rendah FROM srvt_stockparts
WHERE stockawal+masuk-keluar<=5 GROUP BY kode_cabang"""
    reason=validate_vanna_result_shape(sql,'Tampilkan stok sparepart <= 5 pada periode terakhir yang tersedia per lokasi')
    assert reason and 'stok' in reason.lower()


def test_explicit_number_of_skus_can_count_rows():
    sql="""SELECT kode_cabang AS lokasi,COUNT(*) AS jumlah_part_stok_rendah FROM srvt_stockparts
WHERE stockawal+masuk-keluar<=5 GROUP BY kode_cabang"""
    assert validate_vanna_result_shape(sql,'Berapa jumlah item sparepart dengan stok <=5 per lokasi?') is None


def test_stock_sum_preserves_physical_balance_metric():
    sql="""SELECT kode_cabang AS lokasi,SUM(stockawal+masuk-keluar) AS sisa_stok
FROM srvt_stockparts WHERE stockawal+masuk-keluar<=5 GROUP BY kode_cabang"""
    assert validate_vanna_result_shape(sql,'Tampilkan stok sparepart <=5 per lokasi') is None


def test_valid_invoice_parts_projection_is_not_falsely_rejected():
    sql="""SELECT d.kode_referensi AS sparepart,SUM(d.subtotal) AS dpp
FROM srvt_fakturdetail d JOIN srvt_faktur f ON f.nomor=d.nomor_faktur
WHERE d.jenis=1 AND f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01'
GROUP BY d.kode_referensi ORDER BY dpp DESC LIMIT 10"""
    assert validate_vanna_result_shape(sql,'Top 10 sparepart berdasarkan nilai DPP faktur servis tahun 2024') is None


def test_job_description_is_not_a_product_dimension():
    sql="""SELECT d.nama_tasklist AS sparepart,SUM(d.part) AS nilai FROM srvt_wodetail d
JOIN srvt_wo w ON w.nomor=d.nomor_wo WHERE w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01'
GROUP BY d.nama_tasklist ORDER BY nilai DESC LIMIT 10"""
    assert validate_vanna_result_shape(sql,'Top 10 sparepart dengan nilai tertinggi tahun 2024')


def test_followup_sorting_metric_is_not_a_group_dimension():
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions('tambahkan jumlah qty sparepartnya, tetap urut berdasarkan nilai DPP') == []
    assert requested_group_dimensions('per bulan, urutkan berdasarkan nilai DPP') == ['month']


def test_sorting_instruction_does_not_drop_explicit_grouping():
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions('per sparepart, diurutkan berdasarkan nilai DPP') == ['sparepart']


def test_followup_accepts_parts_grouping_with_quantity_and_sorting_metric():
    sql="""SELECT d.kode_referensi AS sparepart,SUM(d.subtotal) AS dpp,SUM(d.qty) AS qty
FROM srvt_fakturdetail d JOIN srvt_faktur f ON f.nomor=d.nomor_faktur
WHERE d.jenis=1 AND f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01'
GROUP BY d.kode_referensi ORDER BY dpp DESC LIMIT 10"""
    assert validate_vanna_result_shape(sql,'tambahkan jumlah qty sparepartnya, tetap urut berdasarkan nilai DPP') is None
