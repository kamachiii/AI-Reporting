# ADR-001: Laporan PDF sekali klik dari template

**Status:** Diterima 14 Des 2026: Opsi A (cetak dari browser). Opsi C (ReportLab) ditunda, bukan dibuang.
**Tanggal:** 14 Des 2026
**Pemutus:** pemilik produk (pengguna proyek)

## Konteks

Tujuan fitur Template adalah pengguna yang sesekali (mingguan, bulanan, tiga bulanan) cukup klik sekali dan
mendapat laporan. Layar Jalankan dan halaman hasil sudah dirombak ke arah itu, tetapi keluarannya masih halaman
web. Yang diminta: hasil template berbentuk dokumen laporan yang bisa diunduh sebagai PDF.

Fakta kode yang membatasi pilihan (dicek 14 Des 2026):

- Hasil tiap run tersimpan utuh di `question_template_runs.items` (JSONB): pertanyaan, label cakupan, jawaban
  (narasi, blok hasil dengan kolom dan baris, perbandingan, status parsial/gagal). `GET /chat/template-runs/{id}`
  sudah memeriksa kepemilikan, cabang, dan menyamarkan SQL sesuai role.
- Ekspor Excel sudah ada (`report_exporter.py`, `export_snapshot.py`, rute `/chat/export-excel`). Prinsipnya:
  **ekspor dibuat dari hasil tersimpan, tanpa menjalankan SQL ke tenant**, jadi tidak melewati verifier dan
  tidak bisa menarik data baru yang berbeda dari yang dilihat pengguna.
- Tidak ada pustaka PDF di `backend/.venv` dan tidak ada CSS cetak di frontend. Playwright hanya ada sebagai
  devDependency uji e2e; tidak ada Chromium di jalur backend.
- Keputusan "data ini layak digrafikkan" kini ada di dua tempat: frontend (`chartData.js`, `periodSeries.js`,
  `GrafikBlok.jsx`) dan `report_exporter.py` (grafik Excel). PDF akan menjadi yang ketiga bila tidak dijaga.
- Deployment masih dipersiapkan (lihat memori "Eval CI ditunda"), jadi dependensi sistem yang berat
  (Chromium, Pango/GTK) berisiko.
- AGENTS.md: model memahami, aplikasi menjaga. Angka di laporan tidak boleh berasal dari tulisan model baru.

## Keputusan akhir

Pengguna memilih **Opsi A: cetak dari browser**. Halaman hasil template punya tombol "Cetak / simpan PDF"; pengguna
memilih "Simpan sebagai PDF" di dialog cetak browser. Tidak ada dependensi, rute, atau migrasi baru.

Cara kerjanya (`frontend/src/components/User/cetakLaporan.js` dan `cetakLaporan.css`):

- Isi laporan disalin ke iframe tersembunyi lalu dicetak dari sana. Dialog modal berada di lapisan teratas browser
  dan terpotong tinggi layar, jadi mencetak langsung dari dialog tidak mengalir ke banyak halaman.
- Semua bagian dibuka dulu (yang dilipat di layar ikut tercetak), lalu lipatan dikembalikan.
- Yang disembunyikan di cetakan: tombol, kontrol, rincian "Pemakaian dan sumber data", durasi, tautan "Buka di
  percakapan". Judul kolom tabel dan judul tiap pertanyaan tetap tampil.
- `document.title` iframe diisi `Laporan <nama> - <cabang> - <tanggal>` (`namaBerkasLaporan`), sehingga browser
  memakainya sebagai nama berkas PDF bawaan.
- Ukuran A4, margin 14 mm, warna dipertahankan.

Batasan yang diterima: tampilan mengikuti browser (header/footer bawaan browser bisa dimatikan pengguna lewat
"Header dan footer"), tabel hanya memuat baris yang sedang tampil di halaman tabelnya, bukan unduhan otomatis satu
klik, dan tidak bisa dipakai terjadwal. Bila kebutuhan "PDF otomatis/terjadwal" muncul, rencana di bawah (Opsi C)
tetap berlaku sebagai langkah berikutnya.

## Usulan awal (Opsi C, ditunda)

Buat PDF **di server, dari hasil run yang sudah tersimpan**, memakai pustaka Python murni (ReportLab). Tiap run
punya satu rute unduh; tidak ada panggilan model dan tidak ada SQL baru.

1. Rute baru `GET /chat/template-runs/{run_id}/pdf`, pemeriksaan sama dengan `get_run` (pemilik, cabang,
   rate limit seperti ekspor Excel). Dibuat saat diminta, tidak disimpan, jadi tanpa migrasi.
2. Dua lapis kode: `susun_dokumen_laporan(run)` menghasilkan struktur dokumen netral (murni, tanpa I/O, mudah
   dites tanpa PDF), lalu `render_pdf(dokumen)` yang menggambar. Mengganti pustaka nanti hanya menyentuh lapis kedua.
3. Isi PDF (urutan halaman):

```
 Halaman 1                          Halaman berikutnya
 ┌───────────────────────────┐      ┌───────────────────────────┐
 │ Nama laporan              │      │ 1  Pertanyaan             │
 │ Cabang · perusahaan       │      │    Cakupan: 1 Jan–31 Des  │
 │ Dibuat 14 Des 2026 09.42  │      │    Narasi ringkas         │
 │ WIB oleh <pengguna>       │      │    Tabel (maks ±40 baris) │
 │ ───────────────────────── │      │    Grafik bila layak      │
 │ Ringkasan: 3 dari 3       │      │    Catatan data           │
 │ jawaban selesai           │      │ 2  ...                    │
 │ Daftar isi pertanyaan     │      │ ───────────────────────── │
 │ Catatan jika tidak utuh   │      │ footer: nama · hal. n/N   │
 └───────────────────────────┘      └───────────────────────────┘
```

4. Aturan isi:
   - SQL tidak pernah masuk PDF (pembaca awam, dan role tertentu memang tidak boleh melihatnya).
   - Angka memakai formatter tunggal `format_rupiah.py` yang sama dengan layar, bukan format baru.
   - Item gagal/belum jalan/klarifikasi tetap muncul dengan alasan singkat. Laporan yang tidak utuh diberi
     catatan di halaman 1, bukan disembunyikan. Hasil terpotong dan hasil parsial memakai catatan yang sama
     dengan Excel (`TRUNCATED_NOTICE`, `partial_result`).
   - Tabel dibatasi (sekitar 40 baris), sisanya ditulis "N baris lainnya ada di Excel". PDF untuk dibaca; Excel
     tetap untuk data lengkap.
   - Tidak ada ringkasan eksekutif buatan model baru. Ringkasan disusun aplikasi dari narasi tersimpan.
5. Grafik: v1 hanya untuk bentuk data yang sudah dianggap layak oleh `report_exporter` (batang/garis).
   Aturan kelayakan diekstrak ke satu fungsi bersama yang dipakai Excel dan PDF. Aturan di frontend tidak diubah,
   tetapi tes paritas membandingkan keduanya pada korpus kecil agar tidak diam-diam menyimpang.
6. Frontend: tombol **Unduh PDF** di header halaman hasil dan di baris Riwayat eksekusi. Unduhan memakai pola
   `downloadExcel` (blob + nama berkas aman). Aktif bila minimal satu item punya jawaban.
7. Tahap 2 (terpisah): tombol "Jalankan dan unduh PDF" di layar Jalankan, yang mengunduh otomatis begitu run
   selesai. Ini yang paling mendekati "klik sekali, dapat laporan", tetapi bergantung pada tahap 1.

## Opsi yang dipertimbangkan

### Opsi A: Cetak dari browser (`window.print` + CSS cetak)
| Dimensi | Penilaian |
|---|---|
| Kompleksitas | Rendah |
| Biaya/dependensi | Tidak ada |
| Hasil | Bergantung browser; header/footer bawaan browser; pengguna harus memilih "Simpan sebagai PDF" |
| Familiar | Tinggi (frontend sudah ada) |

**Pro:** tercepat, grafik Recharts ikut apa adanya. **Kontra:** bukan unduhan satu klik, tampilan berbeda antar
browser, tidak bisa dipakai otomatis (jadwal, tahap 2), paginasi tabel panjang buruk.

### Opsi B: Chromium tanpa kepala di server (Playwright) merender halaman laporan
| Dimensi | Penilaian |
|---|---|
| Kompleksitas | Tinggi |
| Biaya | Chromium ±300 MB, memori besar per render |
| Fidelitas | Tertinggi (identik dengan layar) |

**Pro:** hasil sama persis dengan UI, grafik gratis. **Kontra:** dependensi sistem berat tepat saat deployment
belum diputuskan; halaman laporan perlu rute render terautentikasi (permukaan keamanan baru: cookie/CSRF, SSRF);
sulit diuji deterministik; satu lonjakan klik bisa menghabiskan memori.

### Opsi C (dipilih): PDF dari snapshot dengan ReportLab
| Dimensi | Penilaian |
|---|---|
| Kompleksitas | Sedang |
| Biaya | Satu paket Python murni (BSD), tanpa binary sistem |
| Fidelitas | Baik untuk dokumen; tidak identik dengan layar |

**Pro:** ringan, deterministik, bisa dites tanpa model dan tanpa browser, sejalan dengan prinsip ekspor yang
sudah ada, bisa dijalankan terjadwal. **Kontra:** tata letak ditulis sebagai kode, grafik digambar ulang oleh
penggambar lain, font harus disematkan agar rapi.

### Opsi D: WeasyPrint (HTML+CSS ke PDF)
**Pro:** tipografi dan tata letak lewat CSS, mudah mengatur gaya. **Kontra:** butuh Pango/GTK; di Windows dev
ini instalasinya rapuh. Grafik tetap harus dibuat sebagai SVG di server. Ditolak karena dependensi sistem.

### Opsi E: jsPDF/html2canvas di browser
**Pro:** tanpa server. **Kontra:** hasil raster, teks tidak bisa dipilih, tabel panjang terpotong, bundel
membesar, rapuh di ponsel. Ditolak.

## Analisis trade-off

- A paling murah tetapi tidak memenuhi "tinggal klik, jadi PDF". B paling mirip layar tetapi membawa beban
  operasi yang belum bisa ditanggung sebelum deployment jelas. C dan D mirip filosofinya; C menang karena tidak
  butuh pustaka sistem.
- Harga C adalah renderer kedua untuk grafik. Karena itu keputusan kelayakan grafik dipusatkan (poin 5), dan
  grafik v1 sengaja dibatasi sama dengan Excel.
- Membuat dari snapshot berarti PDF selalu sama dengan yang dilihat pengguna saat run, tidak berubah bila data
  tenant bergeser. Untuk laporan berkala ini justru yang diinginkan (arsip), dan cocok dengan aturan data tenant
  hanya dibaca lewat verifier: jalur ini tidak menyentuh tenant sama sekali.

## Konsekuensi

**Jadi lebih mudah:** laporan arsip sekali klik; jalur ekspor tidak menambah risiko akses data; tahap 2
(jalankan lalu unduh otomatis) dan penjadwalan tinggal memanggil rute yang sama.

**Jadi lebih sulit / harus dijaga:**
- Satu dependensi baru (`reportlab`, plus Pillow bila diperlukan) di `requirements.txt` dan `constraints.txt`.
  Versi dipin saat implementasi.
- Rute baru mengubah `tests/test_route_snapshot.py`; perubahan itu disengaja dan dicatat, bukan dihapus.
- Font dan logo perlu disematkan di repo (lisensi OFL). Tanpa itu PDF memakai Helvetica bawaan: rapi tetapi
  tidak sama dengan identitas visual aplikasi.
- Pembuatan PDF memakan CPU. Dijalankan di thread pool agar tidak memblokir event loop, dan memakai
  `cek_rate_limit` seperti ekspor Excel.
- Modul baru harus lolos `test_kesehatan_kode.py` (batas ukuran modul): itu alasan dua lapis dan pemisahan
  berkas per bagian (halaman 1, blok hasil, grafik).

**Perlu ditinjau ulang:** bila pengguna menuntut PDF identik dengan layar (Opsi B) setelah deployment jelas;
bila laporan butuh ringkasan eksekutif tertulis model (perlu keputusan token dan penjagaan angka tersendiri).

## Pertanyaan yang menunggu keputusan pengguna

1. **Identitas visual PDF:** logo dan nama apa di kop (perusahaan tenant, atau "DMS AI Platform")? Apakah ada
   font/warna resmi?
2. **Laporan tidak utuh:** boleh diunduh dengan catatan (usulan), atau PDF hanya aktif bila semua jawaban selesai?
3. **Isi:** apakah ada bagian yang wajib ada selain di atas (misalnya tanda tangan/disetujui oleh, kata pengantar
   per template)? Itu menuntut kolom baru di template.

## Rencana kerja Opsi C (ditunda)

1. [ ] Ekstrak aturan kelayakan grafik dari `report_exporter.py` menjadi fungsi bersama, dengan tes yang
       memastikan Excel tidak berubah.
2. [ ] `susun_dokumen_laporan(run)` + tes tanpa PDF (item gagal, parsial, terpotong, klarifikasi, SQL tersamar).
3. [ ] `render_pdf(dokumen)` dengan ReportLab: halaman 1, blok hasil, grafik batang/garis, footer berhalaman.
4. [ ] Rute `GET /chat/template-runs/{id}/pdf`, rate limit, thread pool; perbarui snapshot rute dan inventaris kontrak.
5. [ ] Frontend: tombol Unduh PDF di hasil dan Riwayat; `downloadPdf` dengan pola `downloadExcel`; tes.
6. [ ] Verifikasi: unduh satu run nyata yang sudah ada (tanpa menjalankan model), buka PDF, cek angka terhadap layar.
7. [ ] Tahap 2: "Jalankan dan unduh PDF" di layar Jalankan.
