# Frontend DMS AI Platform

Panduan untuk siapa pun yang meneruskan frontend ini. Kode dan tes adalah sumber kebenaran; dokumen ini peta dan
aturan mainnya, ditulis dari kode per 15 Des 2026. Bila kode sudah berbeda, ikuti kode lalu perbarui dokumen ini.

Stack: React 19, Vite, Tailwind v4, axios, react-router, framer-motion. JavaScript biasa (tanpa TypeScript).

## Menjalankan dan menguji

Dari `frontend/` (PowerShell):

```powershell
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
npm.cmd test                # node --test tests/**/*.test.js (logika murni, tanpa peramban)
npm.cmd run lint            # batas 99 peringatan; lint:strict = 0 peringatan
npm.cmd run build
```

- `npm.cmd test` mengukur logika di `src/utils` dan `src/hooks`, bukan tampilan. Tidak ada tes render komponen.
- `e2e/` berisi skenario Playwright untuk alur admin dan chat. Skenario itu mengasumsikan frontend dan backend sudah
  berjalan dan memakai akun uji (lihat `AGENTS.md` bagian menguji). Jalankan berurutan (`workers: 1`).
- `tests/kesehatanKode.test.js` menjaga ukuran dan pola kode (lihat bagian "Penjaga kesehatan kode").
- Perubahan tampilan harus dilihat di peramban pada lebar desktop dan 375 px; lulus lint dan tes belum berarti tampil benar.

## Peta folder

```
src/
  App.jsx                    rute: login, /admin/:tabSlug, ruang kerja pengguna (keduanya lazy)
  services/api.js            SATU-SATUNYA tempat memanggil backend (axios + CSRF + penanganan 401)
  utils/                     logika murni, tanpa React; setiap berkas baru wajib punya tes di tests/
  hooks/                     hook bersama (useResource, useDaftarTabel, useKonfirmasi, useTerakhir, ...)
  components/
    common/                  kerangka umum
    Admin/
      AdminLayout.jsx        kerangka panel admin: menu samping, pemilihan tab, lazy-load tiap tab
      <Nama>Tab.jsx          satu berkas per halaman admin (CompanyBranchesTab, TenantsTab, UsersTab, ...)
      common/                komponen bersama admin (daftar di bawah)
      <fitur>/               bagian dari satu halaman: kategori/, katalog/, tenants/, branch/, company/, kb/, audit/, ...
    User/                    ruang kerja chat: UserWorkspace, kartu jawaban, template laporan, cetak PDF
      blok/, jawaban/        potongan kartu jawaban (tabel hasil, grafik, narasi)
tests/                       tes logika (node --test) + kesehatanKode.test.js
e2e/                         Playwright
```

Penamaan: berkas dan identifier domain memakai bahasa Indonesia (`KartuTabel`, `useDaftarTabel`, `kelasThead`);
istilah teknis tetap Inggris (`useResource`, `ModalFrame`). Ikuti yang sudah ada di folder itu.

## Menambah halaman admin

1. Tambah satu baris di `src/utils/tabAdmin.js` (`id`, `path`, `label`, `desc`, `akses`, `subjek`).
   `akses`: `platform` (admin sistem), `perusahaan`, atau `semua`. `tests/tabSubjek.test.js` menolak dua tab
   dengan `subjek` sama.
2. Buat `components/Admin/<Nama>Tab.jsx`; daftarkan `lazy(() => import(...))` dan satu `case` di `AdminLayout.jsx`
   (ikon di peta `IKON`).
3. Jangan mengubah label menu samping tanpa keputusan pemilik produk; label itu bagian dari bahasa produk.
4. Bagian yang hanya dipakai satu halaman masuk ke folder `<fitur>/`, bukan ke `common/`.

## Komponen dan util bersama (pakai ini dulu, jangan menulis ulang)

Semua di `components/Admin/common/` kecuali dinyatakan lain. Komentar di kepala tiap berkas menjelaskan props.

| Kebutuhan | Pakai |
|---|---|
| Kartu berbingkai + kepala (judul, jumlah, aksi) | `KartuDaftar`, `KepalaDaftar` |
| Tabel admin (kepala, geser, nomor halaman, kartu di HP) | `KartuTabel` + `KolomUrut` + `PaginationBar` |
| Saring, urutkan, halaman untuk tabel | `hooks/useDaftarTabel` + `utils/tabel.js` (murni, ada tesnya) |
| Bilah cari di atas daftar / kolom cari di dalam panel | `BilahCari` / `KolomCari` |
| Tombol ikon di kolom aksi, menu "…" | `TombolIkon`, `MenuAksi` |
| Status koneksi, lencana status | `StatusKoneksi`, `LencanaStatus` |
| Tombol muat ulang, keadaan kosong, galat, skeleton | `TombolMuatUlang`, `EmptyState`, `ResourceError`, `KerangkaAdmin`, `SkeletonTable` |
| Memilih satu / banyak dari daftar panjang | `PemilihData`, `PemilihBanyak` (jangan `<select>` untuk daftar panjang) |
| Tab garis di dalam halaman | `TabGaris` |
| Modal | `ModalFrame` + `TombolTutupModal` (lihat aturan modal) |
| Konfirmasi ya/tidak | `hooks/useKonfirmasi` (berbentuk Promise, pengganti `window.confirm`) |
| Memuat data dengan status memuat/galat/basi | `hooks/useResource` (loader harus stabil: fungsi modul atau `useCallback`) |
| Menahan nilai terakhir agar modal tidak berkedip saat memudar | `hooks/useTerakhir` |
| Jalur Katalog Data > Kategori > Role > Pengguna | `components/Admin/kategori/AlurAkses.jsx` |

Kelas Tailwind yang dipakai berulang adalah konstanta di `utils/adminUi.js` (`tombolUtama`, `tombolSekunderKecil`,
`kelasThead`, `kelasTbody`, `kotakGulir`, `kelasFooterForm`, `bilahHalaman`, ...). Bila satu susunan kelas muncul
lebih dari dua kali, jadikan konstanta di sana atau komponen bersama; jangan menyalin.

### Aturan modal

- Semua modal lewat `ModalFrame`. Tes menolak `role="dialog"` atau `fixed inset-0` di tempat lain.
- Modal yang selalu ter-mount memakai `useTerakhir` untuk isinya; jaga isi dengan `{terbuka && ...}` bila perlu.
- Setiap header modal memakai `TombolTutupModal` di pojok kanan atas (kartu `relative`, judul `pr-8`).
  Modal lama punya tombol X buatan sendiri dengan ukuran berbeda; saat menyentuhnya, ganti ke komponen bersama.
- Modal sedang menyimpan harus `sibuk` agar tidak bisa ditutup lewat latar/Escape.

## Pola data

- Memanggil backend hanya lewat objek `api` di `services/api.js`; permintaan yang mengubah data otomatis membawa
  token CSRF, dan 401 mengakhiri sesi.
- Pola yang dituju: komponen memuat data lewat hook per fitur (bungkus `useResource`), bukan memanggil `api.`
  langsung. Kenyataannya 47 komponen masih memanggil `api.` langsung; jumlah itu dijaga agar tidak naik.
- Logika yang bisa ditulis tanpa React (hitung, urut, format, aturan bisnis tampilan) masuk `utils/` dan diuji.
- Izin dan tingkat admin: `utils/aksesAdmin.js` (`tingkatAdmin`, `bolehTab`). Jangan menyembunyikan tautan atau
  tombol dengan membandingkan nama peran di komponen. Server tetap yang memutuskan izin; UI hanya mengikuti.

## Bahasa antarmuka

Semua teks bagi pengguna berbahasa Indonesia, kalimat biasa, tanpa istilah internal. Tombol memakai kata kerja
("Simpan hak kategori", bukan "Submit"). Pesan galat menyebut apa yang gagal dan apa yang bisa dilakukan.
Istilah domain: objek = tabel atau view; kategori = kelompok objek; role = peran pengguna.

## Penjaga kesehatan kode

`tests/kesehatanKode.test.js` gagal bila:

- berkas baru melebihi 400 baris, atau berkas besar yang tercatat bertambah panjang;
- ada `role="dialog"` / `fixed inset-0` di luar `ModalFrame` dan `MenuAksi`;
- ada `window.confirm/alert/prompt`;
- jumlah `className` inline >= 200 karakter bertambah (batas 44);
- jumlah komponen yang memanggil `api.` langsung bertambah (batas 47).

Bila angka turun karena perbaikan, turunkan batasnya di berkas tes pada commit yang sama. Jangan menaikkan batas
untuk meluluskan perubahan; pecah kodenya.

## Utang teknis yang diketahui

Jujur apa adanya, urut dari yang paling berguna dibereskan:

1. Berkas terlalu besar: `UserWorkspace.jsx` (811 baris, 46 pemanggilan hook), `GlobalKbManager.jsx`,
   `RolePerusahaanTab.jsx`, `api.js`, `AssistantAnswerCard.jsx`. Pecah per tanggung jawab, bukan per baris.
2. Tidak ada tes render komponen; pengamannya hanya tes logika dan e2e.
3. Tanpa tipe (TypeScript/PropTypes): props hanya terdokumentasi di komentar kepala berkas.
4. Pemanggilan `api.` tersebar di komponen (lihat "Pola data").
5. Modal lama masih memakai tombol X buatan sendiri.
6. Empat peringatan lint "setState di dalam effect" belum dibereskan, dan batas lint 99 peringatan terlalu longgar.
7. Akhir baris campur: sebagian berkas CRLF, sebagian LF. Jangan menyeragamkan dalam commit fitur; lakukan
   dalam satu commit khusus agar riwayat diff tidak berisik.
