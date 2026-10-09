"""Reviewed SQL examples. Not replayed and not injected automatically in SDK chat.

Dates in examples belong to the example question, never defaults for live users.
Unresolved definitions are questions for clarification, not executable templates.
"""
SALES_VALID = 'NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)'
PURCHASE_VALID = SALES_VALID
LOCATION = ('kode_cabang', 'kodesubcabang', 'kodegrupcabang', 'kodecompany')


def current_stock(table, dimensions, threshold=None):
    """Latest snapshot per full location key; never sum historical balances."""
    location = ', '.join(LOCATION)
    joins = ' AND '.join(f's.{c}=p.{c}' for c in LOCATION)
    fields = ', '.join('s.'+c for c in dimensions+LOCATION)
    where = f' WHERE (s.stockawal+s.masuk-s.keluar)<={threshold}' if threshold is not None else ''
    return (f'WITH periods AS (SELECT {location},MAX(periode) AS periode FROM {table} GROUP BY {location}) '
            f'SELECT s.periode,{fields},(s.stockawal+s.masuk-s.keluar) AS sisa_stok '
            f'FROM {table} s JOIN periods p ON s.periode=p.periode AND {joins}{where} '
            'ORDER BY sisa_stok,s.periode')


CUSTOMER_UNITS = """SELECT c.nomor AS kode_customer,c.nama AS nama_customer,
COUNT(p.nomor) AS total_unit_dibeli,SUM(p.hjakhir) AS total_pembelian
FROM untt_penjualan p JOIN untt_pesanankendaraan spk ON spk.nomor=p.nomor_pesanan
JOIN glbm_customer c ON c.nomor=spk.nomor_customer
WHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false)
GROUP BY c.nomor,c.nama ORDER BY total_unit_dibeli DESC,c.nomor LIMIT 10"""

MODEL_UNITS = """WITH vehicles AS (
SELECT norangka,CASE WHEN COUNT(DISTINCT kode_tipe)=1 THEN MIN(kode_tipe) ELSE NULL END AS kode_tipe
FROM untt_datakendaraan GROUP BY norangka)
SELECT m.kode AS kode_model,COALESCE(m.nama,'Model belum tersedia') AS nama_model,
COUNT(p.nomor) AS unit_terjual,SUM(p.hjakhir) AS total_omzet
FROM untt_penjualan p LEFT JOIN vehicles v ON v.norangka=p.norangka
LEFT JOIN untm_tipe t ON t.kode=v.kode_tipe LEFT JOIN untm_model m ON m.kode=t.kode_model
WHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false)
GROUP BY m.kode,m.nama ORDER BY unit_terjual DESC,m.kode LIMIT 5"""

PARTS_RANKING = """WITH parts AS (
SELECT kode,kode_cabang,CASE WHEN COUNT(DISTINCT nama)=1 THEN MIN(nama) ELSE NULL END AS nama
FROM srvm_parts GROUP BY kode,kode_cabang)
SELECT fd.kode_referensi AS kode_parts,f.kode_cabang,
COALESCE(p.nama,'Nama parts belum tersedia') AS nama_parts,
SUM(fd.qty) AS jumlah_parts,SUM(fd.subtotal) AS nilai_dpp_parts
FROM srvt_fakturdetail fd JOIN srvt_faktur f ON f.nomor=fd.nomor_faktur
LEFT JOIN parts p ON p.kode=fd.kode_referensi AND p.kode_cabang=f.kode_cabang
WHERE fd.jenis=1 AND NOT COALESCE(f.batal,false)
GROUP BY fd.kode_referensi,f.kode_cabang,p.nama
ORDER BY nilai_dpp_parts DESC,fd.kode_referensi,f.kode_cabang LIMIT 10"""

SERVICE_SALES_2024 = """SELECT 'Servis paket 20K' AS metrik,COUNT(DISTINCT w.nomor) AS jumlah,
NULL::numeric AS nilai_faktur FROM srvt_wo w
WHERE NOT COALESCE(w.batal,false) AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01'
AND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor
AND d.nama_tasklist ~* '(^|[[:space:](])20([.]000|000|k)([^0-9]|$)')
UNION ALL SELECT 'Penjualan unit' AS metrik,COUNT(*) AS jumlah,SUM(hjakhir) AS nilai_faktur
FROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'
AND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)"""

PURCHASE_COMPARISON = f"""SELECT EXTRACT(YEAR FROM tglinvoice)::int AS tahun_invoice,
COUNT(*) AS jumlah_transaksi,SUM(hpunit) AS nilai_pembelian_tercatat
FROM untt_pembelian WHERE tglinvoice>='2025-01-01' AND tglinvoice<'2027-01-01'
AND {PURCHASE_VALID} GROUP BY EXTRACT(YEAR FROM tglinvoice)::int ORDER BY tahun_invoice"""

MONTHLY_SALES = f"""SELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,
COUNT(nomor) AS volume_unit,SUM(hjakhir) AS total_omzet FROM untt_penjualan
WHERE {SALES_VALID} GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)"""

MONTHLY_SERVICE_JASA = """SELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,
COUNT(nomor) AS jumlah_faktur,SUM(total_jasa) AS pendapatan_jasa
FROM srvt_faktur WHERE NOT COALESCE(batal,false)
GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)"""

# Preserve original questions when their intent is definite. Clarification entries
# are converted to text so no made-up metric becomes a SQL learning example.
EXAMPLE_CORRECTIONS = {
    2: {'sql': f"SELECT nomor,tglinvoice,norangka,hpunit,hpdpp,hpppn FROM untt_pembelian WHERE tglinvoice>='2025-01-01' AND tglinvoice<'2027-01-01' AND {PURCHASE_VALID} ORDER BY tglinvoice DESC,nomor", 'note': 'Rincian invoice, default valid; cap/truncation handled by execution.'},
    4: {'sql': f"SELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,COUNT(*) AS jumlah_faktur,SUM(hjakhir) AS total_hjakhir FROM untt_penjualan WHERE tanggal>='2026-01-01' AND tanggal<'2026-04-01' AND {SALES_VALID} GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)", 'note': 'Count and amount share population.'},
    5: {'clarification': 'Top customer membutuhkan ukuran yang belum disebut: jumlah unit, frekuensi transaksi, atau nominal pembelian? AI menanyakan ukuran spesifik berdasarkan konteks; jangan otomatis memilih nilaitransaksi master.'},
    6: {'sql': 'SELECT kode,nama FROM glbm_cabang ORDER BY kode', 'note': 'Only branch identity, no credentials.'},
    8: {'sql': 'SELECT nomor,nama,kota FROM glbm_customer ORDER BY nomor LIMIT 10', 'note': 'Minimum customer list, not SELECT *.'},
    9632: {'sql': MONTHLY_SALES, 'note': 'All monthly groups, execution cap disclosed separately.'},
    9634: {'sql': PARTS_RANKING, 'question': 'Top 10 sparepart menurut nilai DPP pada faktur servis', 'note': 'Product identity and invoiced DPP value, not task description.'},
    9635: {'sql': CUSTOMER_UNITS, 'note': 'Unit ranking and customer identity.'},
    9636: {'sql': PURCHASE_COMPARISON, 'note': 'Invoice dates and default valid purchases.'},
    9637: {'sql': current_stock('untt_stockfisikkendaraan', ('kode_tipe','kode_warna')), 'question': 'Stok fisik unit per tipe, warna dan lokasi pada periode terakhir tersedia', 'note': 'Physical stock per type/color/location and latest available period; not ready availability.'},
    9638: {'sql': current_stock('srvt_stockparts', ('kode_parts',), 5), 'question': 'Stok sparepart <= 5 pada periode terakhir tersedia per lokasi', 'note': 'Low snapshot stock, includes negatives; not historical balances.'},
    9641: {'sql': MODEL_UNITS, 'note': 'Model source, preserve unmatched sales and ambiguous mapping.'},
    9658: {'sql': f"SELECT COUNT(*) AS unit,SUM(hjakhir) AS omzet,SUM(diskon) AS diskon FROM untt_penjualan WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND {SALES_VALID}", 'note': 'Default valid sale, not accounting neto.'},
    9659: {'sql': f"SELECT SUM(hjakhir) AS omzet FROM untt_penjualan WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND kode_cabang=ANY(ARRAY['210','211']) AND {SALES_VALID}", 'note': 'Explicit requested branch codes plus user access scope.'},
    9661: {'clarification': 'Komposisi leasing termasuk tunai memerlukan mapping jenis pembiayaan yang disahkan. Kode bank kosong tidak membuktikan tunai. Jika mapping tersedia hitung kategori tunai tersendiri tanpa menghilangkannya lewat LIMIT; jika belum, tanyakan pemetaan kode spesifik.'},
    9663: {'sql': "SELECT COUNT(*) AS jumlah_faktur,AVG(total_jasa) AS rata_rata_jasa,AVG(total_parts) AS rata_rata_parts,COUNT(total_jasa) AS faktur_dengan_nilai_jasa,COUNT(total_parts) AS faktur_dengan_nilai_parts FROM srvt_faktur WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND NOT COALESCE(batal,false)", 'note': 'AVG with explicit non-NULL denominators.'},
    9665: {'clarification': 'Performa transaksi membutuhkan domain dan ukuran bila konteks belum menentukan: penjualan, pembelian, servis, jumlah, nilai atau status? Jangan memilih penjualan total termasuk batal secara diam-diam.'},
    9666: {'clarification': 'Performa transaksi membutuhkan domain dan ukuran bila konteks belum menentukan. Gunakan definisi periode/status dari konteks atau ajukan satu klarifikasi spesifik, bukan metrik pengganti.'},
    9667: {'clarification': 'Pembelian unit default invoice, tetapi pembelian accessories/lain-lain memakai sumber/status yang berbeda. Untuk pembelian lintas kategori, tentukan sumber, dasar tanggal dan bruto/neto yang sama; bila belum tersedia tanyakan kategori dan dasar nilai tanpa menjumlah basis berbeda.'},
    16897: {'sql': SERVICE_SALES_2024, 'question': 'Bandingkan total kunjungan paket servis 20K dan total penjualan unit tahun 2024', 'note': 'Independent domains; visit date for package count, sale date for sales.'},
}

VECTOR_ONLY_CORRECTIONS = {
    1: {'clarification': 'Omzet dealer tidak otomatis omzet unit. Gunakan komponen yang tidak tumpang tindih; parts faktur servis tidak boleh dihitung lagi. Tentukan scope/definisi total bila belum tersedia.'},
    2450: {'sql': f"SELECT COUNT(*) AS unit_terjual FROM untt_penjualan WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND {SALES_VALID}", 'note': 'Valid sale population.'},
    2451: {'sql': f"SELECT nomor,tglinvoice,norangka,hpunit,hpdpp,hpppn FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01' AND {PURCHASE_VALID} ORDER BY tglinvoice,nomor", 'note': 'Both requested years, no hidden 50-row sample.'},
    2504: {'clarification': 'Total revenue dealer membutuhkan komponen yang terbukti disjoint. Parts pada faktur servis adalah komponen grandtotal, jangan menambah kembali parts WO. Sajikan scope dan sumber atau tanyakan definisi total yang belum tersedia.'},
}
