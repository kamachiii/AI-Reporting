"""Versioned corrections supported by the local KB audit.

This module has no DB/AI calls. Applying a review is a maintenance operation.
Unconfirmed business mappings stay explicit, rather than becoming substitute metrics.
"""
from copy import deepcopy

from app.services.kamus_nama import kamus_nama

REVIEW_VERSION = '2026-10-06-kb-facts-v1'
EVIDENCE_SOURCE = 'docs/PROGRES-IMPLEMENTASI.md#3bx'

GLOBAL_TEXT_CORRECTIONS = {
    1: ('metadata', 'View pembelian biasa vw_laporanpembeliankendaraan memiliki thn/bln numeric pada skema TST_01 lokal, sedangkan view accounting memakai text. Dasar tanggal dan populasi kedua view berbeda. Periksa tipe skema efektif, jangan menyamakan keduanya. Pembelian unit default memakai untt_pembelian.tglinvoice sesuai definisi cabang, tanggal pembelian/posting hanya jika diminta.'),
    3: ('archived', 'Artefak nama file CSV dari percakapan lama, bukan pengetahuan bisnis atau hasil query terkini.'),
    2398: ('policy', 'Gunakan metadata skema efektif dan tool KB yang tersedia untuk menemukan tabel, kolom dan relasi. Ketersediaan katalog PostgreSQL tidak membuktikan kueri katalog diizinkan untuk chat pengguna.'),
    2399: ('policy', 'SQL harus read-only dan lolos verifier. Quote identifier sesuai skema. Gunakan batas hasil aplikasi dan ungkapkan bila hasil terpotong; jangan menganggap LIMIT 100 sebagai seluruh data yang diminta.'),
    2400: ('metadata', 'Awalan glbm_* umumnya master, untt_* transaksi kendaraan, acct* akuntansi dan srvt_* transaksi servis pada skema lokal. Awalan adalah petunjuk, bukan bukti tabel, relasi atau definisi metrik pada seluruh tenant.'),
    7222: ('definition', 'Table untt_pembelian columns: nomor (nomor transaksi), norangka (nomor rangka), hpdpp (nilai DPP tersimpan), hpppn (PPN tersimpan), hpunit (nilai pembelian unit tersimpan, tidak selalu sama dengan hpdpp + hpppn)'),
    7223: ('metadata', 'Table untt_penjualan columns: nomor, tanggal, batal, retur, hjakhir, hjdpp, hjppn, hjunit, diskon'),
    9643: ('definition', 'revenue penjualan unit maps to nilai akhir faktur penjualan SUM(untt_penjualan.hjakhir), periode tanggal penjualan. Default transaksi valid non-batal dan non-retur. Bruto/neto serta dashboard tanpa retur adalah definisi berbeda yang memerlukan kebijakan sumber, jangan dianggap sama dengan nilai valid.'),
    9644: ('definition', 'spk outstanding maps to SPK non-batal dengan COALESCE(jumlahpenjualan,0)=0 untuk definisi standar lokal. Bila diminta belum ada faktur valid, periksa penjualan non-batal/non-retur; ini berbeda dari belum ada faktur apa pun. Pemenuhan sebagian membutuhkan sisa jumlah sesuai definisi permintaan.'),
    9646: ('unconfirmed_mapping', 'penjualan tunai maps to jenis pembiayaan yang harus mengikuti mapping kode resmi cabang. Kode bank kosong tidak membuktikan tunai. Data lokal menunjukkan jenispenjualan 0/1, tetapi arti kode untuk tenant lain belum disahkan; gunakan sumber aplikasi/master atau minta klarifikasi spesifik, jangan menebak dari korelasi.'),
    9647: ('unconfirmed_mapping', 'komposisi leasing maps to kelompok pembiayaan SPK valid. Identitas bank dari master, bukan label dummy. Bank kosong tampilkan sebagai bank belum tersedia, bukan otomatis tunai. Gunakan jenis pembiayaan hanya setelah mapping kode terkonfirmasi; ranking tidak boleh menghilangkan kategori tunai yang secara eksplisit diminta.'),
    9648: ('definition', 'revenue servis maps to nilai total faktur servis SUM(srvt_faktur.grandtotal), tanggal faktur dan faktur non-batal. Komponen pendapatan jasa memakai total_jasa dan berbeda dari total faktur. Pengakuan pendapatan akuntansi memerlukan kebijakan resmi yang sesuai.'),
    9649: ('unconfirmed_metric', 'laba kotor bengkel maps to pendapatan dikurangi biaya yang terkonfirmasi dalam scope sama. grandtotal-discount tidak membuktikan laba kotor karena tidak mengurangi biaya pokok. Jika sumber biaya belum tersedia minta definisi/sumber biaya spesifik, jangan mengganti laba dengan omzet. Nilai nol estimasi WO adalah observasi snapshot lokal, bukan sifat permanen kolom.'),
    9650: ('definition', 'unit entry wo maps to jumlah kunjungan WO non-batal. Hitung identitas WO satu kali, tanggal WO. Pada TST_01 lokal nomor unik saat audit, tetapi PK fisik komposit sehingga uniqueness tidak boleh diasumsikan lintas cabang. Gunakan identitas sumber yang terbukti.'),
    9651: ('definition', 'sisa stok part maps to stockawal+masuk-keluar dari srvt_stockparts per periode dan lokasi/cabang. Jangan jumlahkan snapshot lintas periode. Stok terkini memakai snapshot terakhir yang tersedia dalam scope dan menyebut periode data, bukan menganggapnya tanggal hari ini.'),
    9653: ('policy', 'filter periode maps to rentang dari inklusif >= dan sampai eksklusif <. Grain bulanan memakai tanggal sumber metrik: penjualan tanggal, pembelian invoice tglinvoice, kunjungan tanggal WO, nilai faktur servis tanggal faktur. Jangan mengganti dasar tanggal saat lanjutan atau COALESCE tanggal berbeda tanpa permintaan/definisi sumber.'),
    9654: ('policy', 'filter cabang multi-item maps to kode cabang yang nyata dan diizinkan dalam permintaan. Daftar kosong bukan otorisasi mengambil semua cabang fisik. Scope pengguna/tenant tetap berlaku, dan identitas lokasi/cabang harus dipertahankan pada JOIN serta snapshot stok.'),
    9656: ('unconfirmed_metric', 'laba unit resmi maps to definisi laporan yang dipilih. Komponen labaunit vw_detailprofit lokal memakai hjdpp-hjaccessories-hpdpp, tetapi view juga memproses retur dan komponen lain. Dashboard profit memakai hjdpp-hpdpp. Jangan menyamakan kedua laporan atau menyebut selisih bruto hjakhir-hpunit sebagai laba resmi. Jika sumber/kebijakan belum jelas, ajukan klarifikasi spesifik.'),
    9657: ('unconfirmed_mapping', 'Pemisahan GR/BP belum terverifikasi dan belum punya mapping bisnis yang disahkan. Jangan menyimpulkan kategori dari bodypaint atau jenisservice. Periksa sumber mapping cabang atau tanyakan pemetaan yang diperlukan, tanpa mengganti kategori dengan metrik lain.'),
    16895: ('definition', 'revenue dealer gabungan maps to total dari komponen yang terbukti tidak tumpang tindih dan memakai basis/status/periode yang sesuai. Parts merupakan komponen faktur servis; jangan menjumlahkan lagi nilai parts WO di atas grandtotal faktur servis. Accessories unit nol tidak membuktikan servis dan parts terpisah. Sajikan rincian sumber atau ajukan klarifikasi definisi total bila pemisahannya belum tersedia.'),
}


def correct_tenant_kb(raw, schema):
    """Correct proven misleading notes, preserving access lists and custom entries."""
    kb = deepcopy(raw or {})
    notes = kb.get('catatan_kolom', {})
    kamus = kamus_nama(schema)
    for key in ('untt_penjualan.hjpokok', 'untt_penjualan.hargajual'):
        table, column = key.split('.', 1)
        # Nama kanonik dipetakan ke nama fisik (Fase 1.2), mis. UntT_Penjualan di ClickHouse.
        # A legitimate custom schema may have either column. Missing metadata
        # cannot be used as proof that a column is absent.
        if kamus.info(table) is not None and not any(
                c.casefold() == column for c in kamus.kolom_tabel(table)):
            notes.pop(key, None)
    replacements = {
        'untt_pembelian.hpunit': 'Nilai pembelian unit tersimpan. Jangan mengganti dengan hpdpp+hpppn tanpa memeriksa kesetaraan pada data/sumber yang diminta.',
        'srvt_wo.totalestimasibiaya': 'Nilai estimasi biaya WO, bukan nilai faktur terealisasi atau komponen pendapatan jasa. Nilai nol pada snapshot tidak membuktikan selalu nol untuk setiap tenant/waktu.',
        'srvt_wodetail.nama_tasklist': 'Nama pekerjaan/keluhan dalam detail WO; dipakai untuk klasifikasi paket kilometer. Bukan identitas pasti suku cadang.',
        'srvt_stockparts.kode_parts': 'Kode referensi parts pada snapshot stok. Identitas snapshot juga memuat periode dan scope lokasi/cabang; jangan menganggap kode saja unik.',
    }
    for key,text in replacements.items():
        if key in notes: notes[key] = text
    for entry in kb.get('glossary', []):
        term = entry.get('istilah', '').casefold()
        if term == 'omzet jasa servis':
            entry['arti'] = ('Nilai total faktur servis memakai SUM(srvt_faktur.grandtotal), tanggal faktur dan non-batal. '
                            'Pendapatan jasa sebagai komponen memakai total_jasa, bukan grandtotal, estimasi WO atau jasa detail WO. '
                            'Jika pengguna hanya menyebut jasa dan kedua makna belum jelas dari konteks, tanyakan komponen jasa atau nilai total faktur.')
        elif term == 'harga total pembelian':
            entry['arti'] = 'Nilai tersimpan untt_pembelian.hpunit. Tidak selalu sama dengan hpdpp+hpppn, jangan mengganti sumber nilai secara diam-diam.'
        elif term == 'sisa stok sparepart':
            entry['arti'] = 'stockawal+masuk-keluar dari srvt_stockparts pada satu periode dan scope lokasi/cabang. Untuk terkini pilih snapshot terakhir yang tersedia dan ungkapkan periode.'
        elif term == 'service 20000km':
            entry['arti'] = ("Klasifikasi paket servis pada srvt_wodetail.nama_tasklist, bukan rentang odmeter. "
                            "Pola dengan batas angka seperti ~* '(^|[[:space:](])20([.]000|000|k)([^0-9]|$)' "
                            "membedakan 20K dari 120K/220K. Penulisan dan jumlah harus diperiksa pada data cabang, jangan mengklaim TIDAK PERNAH variasi tertentu.")
        elif term == 'penjualan sparepart bengkel':
            entry['arti'] = ('Nilai part pada detail WO adalah komponen pekerjaan, bukan otomatis penjualan produk atau nilai faktur. '
                            'Untuk identitas/nilai DPP parts faktur servis gunakan kode_referensi, qty dan subtotal detail faktur jenis=1 '
                            'sesuai mapping cabang; tanggal/status dari faktur. Counter/shop adalah sumber berbeda. '
                            'Jangan mengganti identitas produk dengan nama_tasklist atau menjumlah komponen lagi pada grandtotal.')
    return kb


def review_metadata(kind):
    """Status describes proof strength, never blanket approval of a query."""
    return {'kb_review': {'version': REVIEW_VERSION, 'category': kind,
            'source': EVIDENCE_SOURCE, 'physical_validation_scope': 'TST_01_local',
            'business_authority_approved': False}}
