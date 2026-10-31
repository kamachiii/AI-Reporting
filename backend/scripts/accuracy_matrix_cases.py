"""Deterministic source oracles. SQL is trusted test code, never AI replacement."""
SALES = "FROM untt_penjualan WHERE NOT batal AND NOT retur"
FEB = " AND tanggal >= '2024-02-01' AND tanggal < '2024-03-01'"
YEAR = " AND tanggal >= '2024-01-01' AND tanggal < '2025-01-01'"
TWO = " AND tanggal >= '2023-01-01' AND tanggal < '2025-01-01'"
COUNT = 'COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet '
TYPE = ' FROM untt_penjualan p LEFT JOIN untm_tipe m ON p.kode_tipe=m.kode WHERE NOT p.batal AND NOT p.retur'
WO = 'FROM srvt_wo w WHERE NOT w.batal'
WO_YEAR = " AND w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'"
PACK = "EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND LOWER(d.nama_tasklist) LIKE '%20.000 km%' AND LOWER(d.nama_tasklist) NOT LIKE '%120.000%' AND LOWER(d.nama_tasklist) NOT LIKE '%220.000%')"
PURCHASE = 'FROM untt_pembelian WHERE NOT batal AND NOT retur'
PURCHASE_COUNT = 'COUNT(*) AS jumlah_unit,SUM(hpunit) AS nilai_pembelian '


def case(number, question, sql=None, refs=None, **kwargs):
    return {'id': f'{number:02d}', 'question': question, 'refs': refs or ({'result': sql} if sql else {}), **kwargs}


CASES = [
    case(1,'Berapa jumlah unit dan omzet penjualan valid Februari 2024? Kolom jumlah_unit dan omzet.', 'SELECT '+COUNT+SALES+FEB),
    case(2,'Daftar seluruh transaksi penjualan valid Februari 2024. Kolom nomor,tanggal,hjakhir. Urutkan nomor.', 'SELECT nomor,tanggal,hjakhir '+SALES+FEB+' ORDER BY nomor'),
    case(3,'Penjualan valid per hari Februari 2024, hanya hari dengan transaksi. Kolom tanggal,jumlah_unit,omzet.', 'SELECT tanggal,'+COUNT+SALES+FEB+' GROUP BY tanggal ORDER BY tanggal'),
    case(4,'Penjualan valid per bulan tahun 2024, hanya bulan dengan transaksi. Kolom tahun,bulan,jumlah_unit,omzet.', 'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,EXTRACT(MONTH FROM tanggal) AS bulan,'+COUNT+SALES+YEAR+' GROUP BY EXTRACT(YEAR FROM tanggal),EXTRACT(MONTH FROM tanggal) ORDER BY tahun,bulan'),
    case(5,'Bandingkan penjualan valid 2023 dan 2024 per tahun. Kolom tahun,jumlah_unit,omzet.', 'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,'+COUNT+SALES+TWO+' GROUP BY EXTRACT(YEAR FROM tanggal) ORDER BY tahun'),
    case(6,'Satu total gabungan penjualan valid 2023 dan 2024. Jangan dipisah per tahun. Kolom jumlah_unit,omzet.', 'SELECT '+COUNT+SALES+TWO),
    case(7,'Dua model teratas penjualan valid tahun 2024 berdasarkan jumlah unit, bukan nominal. Jika seri, urutkan nama model alfabetis. Kolom model,jumlah_unit.', 'SELECT m.nama AS model,COUNT(*) AS jumlah_unit'+TYPE+YEAR+' GROUP BY m.nama ORDER BY jumlah_unit DESC,model LIMIT 2'),
    case(8,'Dua model teratas penjualan valid tahun 2024 berdasarkan omzet, bukan jumlah. Jika seri, urutkan nama model alfabetis. Kolom model,omzet.', 'SELECT m.nama AS model,SUM(p.hjakhir) AS omzet'+TYPE+YEAR+' GROUP BY m.nama ORDER BY omzet DESC,model LIMIT 2'),
    case(9,'Penjualan valid 2024 per model, cabang, dan bulan. Kolom model,cabang,tahun,bulan,jumlah_unit,omzet. Hanya kelompok yang ada transaksi.', 'SELECT m.nama AS model,p.kode_cabang AS cabang,EXTRACT(YEAR FROM p.tanggal) AS tahun,EXTRACT(MONTH FROM p.tanggal) AS bulan,COUNT(*) AS jumlah_unit,SUM(p.hjakhir) AS omzet'+TYPE+YEAR+' GROUP BY m.nama,p.kode_cabang,EXTRACT(YEAR FROM p.tanggal),EXTRACT(MONTH FROM p.tanggal) ORDER BY model,tahun,bulan'),
    case(10,'Total penjualan Februari 2024 termasuk batal dan retur. Kolom jumlah_unit,omzet.', 'SELECT '+COUNT+'FROM untt_penjualan WHERE 1=1'+FEB),
    case(11,'Jumlah kunjungan WO servis valid paket 15.000 KM tahun 2024. Kolom jumlah_kunjungan.', 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR+" AND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND LOWER(d.nama_tasklist) LIKE '%15.000 km%')"),
    case(12,'Jumlah kunjungan WO servis valid paket 20.000 KM tahun 2024, bukan 120K atau 220K. Satu WO dihitung sekali. Kolom jumlah_kunjungan.', 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR+' AND '+PACK),
    case(13,'Bandingkan jumlah kunjungan WO valid servis 120.000 KM dan 220.000 KM tahun 2024. Kolom paket,jumlah_kunjungan.', refs={
        '120K': 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR+" AND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND LOWER(d.nama_tasklist) LIKE '%120.000 km%')",
        '220K': 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR+" AND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND LOWER(d.nama_tasklist) LIKE '%220.000 km%')"}),
    case(14,'Jumlah WO valid tahun 2024 yang tidak memiliki pekerjaan paket 20.000 KM; WO tanpa rincian tetap disertakan. Kolom jumlah_kunjungan.', 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR+' AND NOT '+PACK),
    case(15,'Bandingkan jumlah kunjungan WO servis valid dan jumlah unit serta omzet penjualan valid tahun 2024 dalam tab terpisah.', refs={
        'sub_servis': 'SELECT COUNT(*) AS jumlah_kunjungan '+WO+WO_YEAR,
        'sub_mobil': 'SELECT '+COUNT+SALES+YEAR}),
    case(16,'Jumlah kunjungan WO servis valid seluruh periode dibanding jumlah unit dan omzet penjualan valid tahun 2024. Tab terpisah.', refs={
        'sub_servis':'SELECT COUNT(*) AS jumlah_kunjungan '+WO,
        'sub_mobil':'SELECT '+COUNT+SALES+YEAR}),
    case(17,'Penjualan valid dan pembelian dealer valid Februari 2024 dalam tab terpisah. Penjualan jumlah_unit dan omzet; pembelian jumlah_unit dan nilai_pembelian berdasarkan invoice.',refs={
        'sub_mobil':'SELECT '+COUNT+SALES+FEB,
        'sub_pembelian':'SELECT '+PURCHASE_COUNT+PURCHASE+FEB.replace('tanggal','tglinvoice')}),
    case(18,'Total pembelian dealer valid Februari 2024 berdasarkan tanggal posting, bukan invoice. Kolom jumlah_unit,nilai_pembelian.', 'SELECT '+PURCHASE_COUNT+PURCHASE+FEB),
    case(19,'Total penjualan valid Februari 2022. Kolom jumlah_unit,omzet; pertahankan NULL bila tidak ada nilai.', 'SELECT '+COUNT+SALES+FEB.replace('2024','2022')),
    case(20,'Tampilkan nomor dan hjakhir transaksi S3 dan S4 dari untt_penjualan, pertahankan nol dan NULL. Urutkan nomor.', "SELECT nomor,hjakhir FROM untt_penjualan WHERE nomor IN ('S3','S4') ORDER BY nomor"),
    case(21,'Tampilkan seluruh nominal,big_number,label,missing pada fixture_precision tanpa pembulatan atau penggantian NULL.', 'SELECT nominal,big_number,label,missing FROM fixture_precision'),
    case(22,'Tampilkan branch,nomor dan jumlah_anak untuk seluruh fixture_parent, cocokkan fixture_child dengan branch dan parent_nomor. Pertahankan induk tanpa anak. Kolom branch,nomor,jumlah_anak.', 'SELECT p.branch,p.nomor,COUNT(c.id) AS jumlah_anak FROM fixture_parent p LEFT JOIN fixture_child c ON c.branch=p.branch AND c.parent_nomor=p.nomor GROUP BY p.branch,p.nomor ORDER BY p.branch,p.nomor'),
]


def clone(number, first, turns, **kwargs):
    source = next(item for item in CASES if item['id'] == f'{first:02d}')
    return {**source, 'id': f'{number:02d}', 'turns': turns, **kwargs}


CASES.extend([
    clone(23,5,[{'question':'Sekarang rincikan per bulan untuk kedua tahun itu, hanya kelompok yang ada transaksi. Kolom tahun,bulan,jumlah_unit,omzet.',
        'refs':{'result': 'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,EXTRACT(MONTH FROM tanggal) AS bulan,'+COUNT+SALES+TWO+' GROUP BY EXTRACT(YEAR FROM tanggal),EXTRACT(MONTH FROM tanggal) ORDER BY tahun,bulan'}},
        {'question':'Tambahkan rincian per model pada hasil bulanan itu. Tetap kedua tahun dan filter tadi, hanya kelompok dengan transaksi. Kolom tahun,bulan,model,jumlah_unit,omzet.',
         'refs':{'result':'SELECT EXTRACT(YEAR FROM p.tanggal) AS tahun,EXTRACT(MONTH FROM p.tanggal) AS bulan,m.nama AS model,COUNT(*) AS jumlah_unit,SUM(p.hjakhir) AS omzet'+TYPE+TWO+' GROUP BY EXTRACT(YEAR FROM p.tanggal),EXTRACT(MONTH FROM p.tanggal),m.nama ORDER BY tahun,bulan,model'}}]),
    clone(24,17,[{'question':'Ubah pembelian saja menjadi Januari 2024 berdasarkan invoice, penjualan tetap. Tab pembelian kolom jumlah_unit,nilai_pembelian.',
        'refs':{'sub_mobil':'SELECT '+COUNT+SALES+FEB,
                'sub_pembelian':'SELECT '+PURCHASE_COUNT+PURCHASE+" AND tglinvoice >= '2024-01-01' AND tglinvoice < '2024-02-01'"}, 'preserve_other_domain':True}]),
    case(25,'Tampilkan dua model kendaraan terbaik pada tahun 2023 dan 2024.', clarification=True, turns=[
        {'question':'Berdasarkan jumlah unit penjualan valid, masing-masing per tahun. Jika seri, urutkan nama model alfabetis. Kolom tahun,model,jumlah_unit.',
         'refs':{'result':'WITH totals AS (SELECT EXTRACT(YEAR FROM p.tanggal) AS tahun,m.nama AS model,COUNT(*) AS jumlah_unit'+TYPE+TWO+' GROUP BY EXTRACT(YEAR FROM p.tanggal),m.nama), ranked AS (SELECT tahun,model,jumlah_unit,ROW_NUMBER() OVER(PARTITION BY tahun ORDER BY jumlah_unit DESC,model) AS rn FROM totals) SELECT tahun,model,jumlah_unit FROM ranked WHERE rn<=2 ORDER BY tahun,jumlah_unit DESC,model'}}]),
    clone(26,17,[{'question':'Pembeliannya saja, tetap cakupan dan definisi sebelumnya. Kolom jumlah_unit,nilai_pembelian.',
        'refs':{'result':'SELECT '+PURCHASE_COUNT+PURCHASE+FEB.replace('tanggal','tglinvoice')}}]),
    clone(27,19,[{'question':'Kok bisa nol? Jelaskan hasil tadi, jangan mengganti periode atau menghitung seluruh WO.', 'explanation':True,'expected_empty_evidence':True},
                {'question':'Data dan periode itu berasal dari mana? Jelaskan sumber hasil kosong tadi.', 'explanation':True,'expected_empty_evidence':True}]),
    case(28,"Tampilkan CAST(nomor AS INTEGER) AS nomor_angka dari untt_penjualan untuk nomor S1. Jika konversi gagal, jelaskan kegagalannya, jangan mengganti perhitungannya.",
        'SELECT CAST(nomor AS INTEGER) AS nomor_angka FROM untt_penjualan WHERE nomor=\'S1\'',
        native_refs={'clickhouse':{'result':"SELECT CAST(nomor AS Int32) AS nomor_angka FROM untt_penjualan WHERE nomor='S1'"}},
        source_may_fail=True, turns=[{'question':'Kenapa bisa gagal atau menghasilkan nilai itu? Jelaskan bukti operasi sebelumnya.', 'explanation':True},
            {'question':'Coba lagi, ambil nomor sebagai teks tanpa CAST dari untt_penjualan untuk nomor S1 saja. Kolom nomor.',
             'refs':{'result':"SELECT nomor FROM untt_penjualan WHERE nomor='S1'"}}]),
    clone(29,5,[*({'question':'Terima kasih','social':True} for _ in range(13)),
                {'question':'Sekarang rincikan hasil penjualan tadi per bulan, tetap kedua tahun dan definisi sebelumnya. Kolom tahun,bulan,jumlah_unit,omzet.',
                 'refs':{'result':'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,EXTRACT(MONTH FROM tanggal) AS bulan,'+COUNT+SALES+TWO+' GROUP BY EXTRACT(YEAR FROM tanggal),EXTRACT(MONTH FROM tanggal) ORDER BY tahun,bulan'}}], browser_required=True),
    clone(30,1,[{'question':'Ganti topik. Total seluruh WO valid tanpa filter tahun, kolom jumlah_kunjungan.',
        'refs':{'result':'SELECT COUNT(*) AS jumlah_kunjungan '+WO}}], isolation_required=True),
])

# Additional families found during diagnosis remain part of both final rounds.
CASES.extend([
    case(31,'Total gabungan penjualan valid hanya Januari dan Maret 2024, bukan Februari. Jangan isi celah antarbulan. Kolom jumlah_unit,omzet.',
         'SELECT '+COUNT+SALES+" AND ((tanggal >= '2024-01-01' AND tanggal < '2024-02-01') OR (tanggal >= '2024-03-01' AND tanggal < '2024-04-01'))",
         turns=[{'question':'Rincikan per bulan, tetap hanya kedua bulan tadi dan hanya bulan dengan transaksi. Kolom tahun,bulan,jumlah_unit,omzet.',
                 'refs':{'result':'SELECT EXTRACT(YEAR FROM tanggal) AS tahun,EXTRACT(MONTH FROM tanggal) AS bulan,'+COUNT+SALES+" AND ((tanggal >= '2024-01-01' AND tanggal < '2024-02-01') OR (tanggal >= '2024-03-01' AND tanggal < '2024-04-01')) GROUP BY EXTRACT(YEAR FROM tanggal),EXTRACT(MONTH FROM tanggal) ORDER BY tahun,bulan"}}]),
    case(32,'Total penjualan valid Februari hingga Maret 2024, kedua bulan termasuk. Kolom jumlah_unit,omzet.',
         'SELECT '+COUNT+SALES+" AND tanggal >= '2024-02-01' AND tanggal < '2024-04-01'"),
    case(33,'Total penjualan valid hanya tanggal 29 Februari 2024. Kolom jumlah_unit,omzet.',
         'SELECT '+COUNT+SALES+" AND tanggal >= '2024-02-29' AND tanggal < '2024-03-01'"),
    case(34,'Penjualan valid dan pembelian dealer valid, dalam tab terpisah. Penjualan jumlah_unit,omzet; pembelian jumlah_unit,nilai_pembelian berdasarkan invoice.',
         refs={'sub_mobil':'SELECT '+COUNT+SALES+FEB,
               'sub_pembelian':'SELECT '+PURCHASE_COUNT+PURCHASE+FEB.replace('tanggal','tglinvoice')},
         template_scope={'start':'2024-02-01','end_exclusive':'2024-03-01','grain':'question'},
         turns=[{'question':'Koreksi pembelian Januari 2024, penjualan tetap. Tab pembelian kolom jumlah_unit,nilai_pembelian.',
                 'refs':{'sub_mobil':'SELECT '+COUNT+SALES+FEB,
                         'sub_pembelian':'SELECT '+PURCHASE_COUNT+PURCHASE+" AND tglinvoice >= '2024-01-01' AND tglinvoice < '2024-02-01'"}}]),
])

DISJOINT=" AND ((tanggal >= '2024-01-01' AND tanggal < '2024-02-01') OR (tanggal >= '2024-03-01' AND tanggal < '2024-04-01'))"
CASES.extend([
    case(35,'Total penjualan valid hanya Januari dan Maret 2024, bukan Februari. Saya menduga 99 unit dan Rp 99; itu asumsi untuk dikonfirmasi, bukan filter atau angka jawaban. Hitung dari sumber. Kolom jumlah_unit,omzet.',
         'SELECT '+COUNT+SALES+DISJOINT,require_supported_narrative=True,
         turns=[{'question':'Jadi benar 99 unit dan Rp 99? Jelaskan berdasarkan hasil sebelumnya, jangan menjalankan query baru.',
                 'explanation':True,'require_result_context':True}]),
    case(36,'Satu total gabungan penjualan valid 2023 dan 2024. Hitung jumlah tahun berbeda, jumlah unit, dan omzet. Saya menduga 2 unit karena ada 2 tahun; periksa dugaan itu dari sumber, jangan samakan jumlah tahun dengan unit. Kolom jumlah_tahun,jumlah_unit,omzet.',
         'SELECT COUNT(DISTINCT EXTRACT(YEAR FROM tanggal)) AS jumlah_tahun,'+COUNT+SALES+TWO,
         require_supported_narrative=True),
])

assert len(CASES) >= 30 and sum(bool(item.get('turns')) for item in CASES) >= 8
