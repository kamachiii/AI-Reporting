# Definisi Metrik Resmi (semantic layer)

Satu metrik = satu definisi resmi. Kalau AI memakai sumber atau filter lain,
jawabannya bukan metrik ini, walau angkanya terlihat masuk akal.

Aturan main:

- Definisi di sini **mengikat**. Perubahan harus lewat persetujuan pemilik data,
  bukan lewat eksperimen prompt.
- Nama fisik tabel/kolom harus sama dengan skema tenant. Kalau skema berubah,
  dokumen ini ikut diperbarui.
- Eval (`scripts/semai_eval_cases.py`) memakai definisi ini sebagai acuan benar.
  Jadi dokumen ini dan pertanyaan uji tidak boleh berbeda.

## Penjualan unit

| Metrik | Sumber nilai | Filter wajib | Tanggal acuan |
|---|---|---|---|
| Omzet penjualan | `untt_penjualan.hjakhir` | `NOT COALESCE(batal,false)` dan `NOT COALESCE(retur,false)` | `untt_penjualan.tanggal` |
| Jumlah unit terjual | `COUNT(untt_penjualan.nomor)` | idem | idem |
| Diskon penjualan | `untt_penjualan.diskon` | idem | idem |

Catatan: satu baris `untt_penjualan` = satu unit. Jangan memakai `hjunit`
(bruto) atau `hjdpp` untuk omzet; itu dasar pajak/HPP, bukan nilai transaksi.

## Servis

| Metrik | Sumber nilai | Filter wajib | Tanggal acuan |
|---|---|---|---|
| Nilai faktur servis | `srvt_faktur.grandtotal` | `NOT COALESCE(batal,false)` | `srvt_faktur.tanggal` |
| Jumlah faktur servis | `COUNT(srvt_faktur.nomor)` | idem | idem |
| Jumlah work order | `COUNT(srvt_wo.nomor)` | `NOT COALESCE(batal,false)` | `srvt_wo.tanggal` |
| WO sudah close | `COUNT(srvt_wo.nomor)` dengan `tglclosewo IS NOT NULL` | idem | idem |
| Pelanggan servis | `COUNT(DISTINCT srvt_wo.nomor_customer)` | idem | idem |

Catatan: WO dan faktur adalah dua dokumen berbeda. "Jumlah WO" tidak boleh
dihitung dari `srvt_faktur`, dan "nilai servis" tidak boleh dari
`srvt_wo.totalestimasibiaya` (itu estimasi, bukan nilai tertagih).

## Pembelian

| Metrik | Sumber nilai | Filter wajib | Tanggal acuan |
|---|---|---|---|
| Total pembelian | **belum diputuskan pemilik** — `hpdpp` (DPP, tanpa PPN) atau `hpunit` (bruto) | `NOT COALESCE(batal,false)` dan `NOT COALESCE(retur,false)` | `untt_pembelian.tanggal` (bukan `tglinvoice`) |

Catatan: `hpdpp` adalah dasar pajak, `hpunit` adalah nilai bruto. Keduanya
menghasilkan angka berbeda, jadi definisi ini **menunggu keputusan pemilik
data**. Yang sudah pasti: tanggal acuan adalah tanggal dokumen pembelian;
memakai tanggal invoice menggeser periode. Sampai diputuskan, pertanyaan
"total pembelian" sengaja dibiarkan gagal di eval agar tidak ada angka yang
diam-diam dianggap benar.

## Piutang dan hutang

| Metrik | Sumber nilai | Filter wajib |
|---|---|---|
| Sisa piutang | `SUM(nilaipiutang - COALESCE(nilaipenerimaan,0))` pada `untt_piutang` | `NOT COALESCE(batal,false)` dan `tgllunas IS NULL` |
| Umur piutang | selisih `tgljatuhtempo` terhadap tanggal acuan, dikelompokkan per bucket | idem |

Catatan: piutang lunas ditandai `tgllunas` terisi. Jangan mengurangi dengan
`nilaimemo`; itu catatan, bukan penerimaan.

## Aturan yang berlaku untuk semua metrik

1. Transaksi batal dan retur selalu dikecualikan, kecuali pengguna meminta
   secara eksplisit ("termasuk yang batal").
2. Ranking memakai ukuran yang diminta: "omzet tertinggi" berarti nominal,
   "transaksi terbanyak" berarti jumlah. Kalau pengguna tidak menyebut ukuran
   ("5 WO terbaru"), urutkan berdasarkan tanggal, jangan mengarang ukuran.
3. Bila beberapa periode dibandingkan, tiap periode memakai filter tanggalnya
   sendiri; jangan menggabungkan periode lalu membandingkan totalnya.
4. Bila definisi di sini tidak menjawab pertanyaan, AI harus bertanya, bukan
   menebak.

## Hubungan ke eval

`scripts/semai_eval_cases.py` menyemai pertanyaan uji yang jawabannya memakai
definisi di atas. Bila definisi berubah, perbarui `KASUS` di skrip itu juga,
lalu jalankan `scripts/jalankan_eval.py` untuk melihat dampaknya pada akurasi,
waktu, dan jumlah panggilan AI.
