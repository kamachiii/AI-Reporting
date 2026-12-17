# Frontend DMS AI Platform

Panduan untuk siapa pun yang meneruskan frontend ini. Kode dan tes adalah sumber kebenaran; dokumen ini peta dan
aturan mainnya, ditulis dari kode per 15 Des 2026. Bila kode sudah berbeda, ikuti kode lalu perbarui dokumen ini.

Stack: React 19, Vite, Tailwind v4, axios, react-router, framer-motion. JavaScript dengan migrasi bertahap ke TypeScript
(lihat "TypeScript"): `services/`, `utils/`, dan `types/` diperiksa tipenya; komponen masih JavaScript.

## Menjalankan dan menguji

Dari `frontend/` (PowerShell):

```powershell
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
npm.cmd test                # logika murni (node --test) lalu tes komponen (vitest), tanpa backend dan tanpa peramban
npm.cmd run test:logika     # hanya tests/*.test.js (cepat)
npm.cmd run test:komponen   # hanya tests/komponen (Vitest + Testing Library + MSW)
npm.cmd run lint            # batas 0 peringatan
npm.cmd run typecheck       # tsc: services, utils, types (JavaScript + JSDoc dan .ts)
npm.cmd run tipe:api        # buat ulang src/types/api.generated.ts dari skema OpenAPI backend (tanpa server)
npm.cmd run build
```

- **Tes logika** (`tests/*.test.js`, `node:test`): fungsi murni di `src/utils`. Berkas baru di `src/utils` wajib punya tes.
- **Tes komponen** (`tests/komponen/**/*.spec.jsx`, Vitest + Testing Library + MSW): merender komponen sungguhan di jsdom
  dengan backend palsu. Tidak ada Playwright dan tidak ada backend yang harus berjalan. Konfigurasi di `vitest.config.js`.
  - `tests/komponen/server.js`: server MSW. Permintaan tanpa handler dianggap galat. `rekam('put', '/path', balasan)`
    mencatat badan JSON dan token CSRF permintaan tulis, dipakai untuk mengunci payload kebijakan akses.
  - `common/` komponen bersama, `hooks/`, `halaman/` satu spec per halaman admin, `user/` ruang kerja chat (SSE palsu),
    `api/` lapisan HTTP (daftar fungsi `api` dikunci di `api/kunci-api.json`).
  - Tiap halaman diuji: tampil, memuat, galat + coba lagi, kosong, dan satu alur yang mengubah data dengan badan permintaan
    yang diperiksa persis. Modal: tombol X dan Batal tidak mengirim apa pun.
  - Yang tidak bisa diuji di jsdom: tata letak (overflow, lebar 375 px), posisi piksel, animasi, model AI sungguhan.
    Untuk itu lihat halaman di peramban (lihat bawah).
  - Tes `it.fails` menandai bug yang diketahui; saat bug diperbaiki tesnya merah, ganti jadi `it`.
- `tests/kesehatanKode.test.js` menjaga ukuran dan pola kode (lihat bagian "Penjaga kesehatan kode").
- Perubahan tampilan harus dilihat di peramban pada lebar desktop dan 375 px; lulus lint dan tes belum berarti tampil benar.

## Peta folder

```
src/
  App.jsx                    rute: login, /admin/:tabSlug, ruang kerja pengguna (keduanya lazy)
  services/api.js            SATU-SATUNYA pintu ke backend: menggabungkan fungsi per domain jadi satu objek `api`
  services/endpoint/         fungsi per domain (auth, perusahaan, chat, kategori, katalog, ...) dan `http.ts` (axios,
                             CSRF di memori, penanganan 401). Tambah fungsi baru di modul domainnya, bukan di api.js
  utils/                     logika murni, tanpa React; setiap berkas baru wajib punya tes di tests/
  hooks/                     hook bersama (useResource, useDaftarTabel, useKonfirmasi, useTerakhir, ...)
  types/                     api.ts (alias tipe) dan api.generated.ts (hasil mesin dari OpenAPI backend; jangan diedit)
  components/
    ui/                      primitif gaya (Tombol, Pil, Lencana, Input/Select/Textarea/Label, Kartu) + gaya.js
    common/                  kerangka umum
    Admin/
      AdminLayout.jsx        kerangka panel admin: menu samping, pemilihan tab, lazy-load tiap tab
      <Nama>Tab.jsx          satu berkas per halaman admin (CompanyBranchesTab, TenantsTab, UsersTab, ...)
      common/                komponen bersama admin (daftar di bawah)
      <fitur>/               bagian dari satu halaman: kategori/, katalog/, tenants/, branch/, company/, kb/, audit/, ...
    User/                    ruang kerja chat: UserWorkspace, kartu jawaban, template laporan, cetak PDF
      blok/, jawaban/        kartu jawaban: semua jawaban data tampil sebagai blok (BlokHasil: judul opsional, grafik
                             malas lewat GrafikMalas, tabel, Salin, Unduh Excel); jawaban/ memuat narasi dan catatan
tests/                       tes logika (node --test) + kesehatanKode.test.js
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

### Gaya: `components/ui/`

Satu sumber kelas Tailwind: `components/ui/gaya.js` (menggantikan tiga modul paralel `utils/adminUi`, `katalog/gaya`,
`kategori/gayaKategori`). Komponen memakai primitif, bukan menyalin string kelas:

| Primitif | Untuk |
|---|---|
| `Tombol` (`variasi` utama/sekunder, `ukuran` sedang/kecil) | tombol teks. Tidak menetapkan `type`: di dalam `<form>` bawaannya submit, jadi beri `type="button"` untuk aksi lain |
| `Pil` | pil filter (periode, status) |
| `Lencana` (`nada` success/warning/error/muted/garis) | lencana kecil |
| `Input`, `Select`, `Textarea`, `Label` (`mono`, `penuh`) | kolom isian dan labelnya |
| `Kartu` (`variasi` halaman/bilah/daftar, `as`) | kartu halaman, bilah alat, kartu daftar/tabel |

Elemen yang bukan `<button>` (mis. `Link`) memakai `kelasTombol(variasi, ukuran)` dari `ui/gaya`. Kelas tata letak dan tabel
(`tabelKartuHp`, `kelasThead`, `kotakGulir`, `kelasFooterForm`, ...) diimpor langsung dari `ui/gaya`. Pembantu teks
(`segmenJeda`, `namaEngine`) ada di `utils/teksAdmin.js`.

- `tests/komponen/ui/primitif.spec.jsx` membuktikan tiap primitif merender string kelas yang sama persis dengan konstanta lama
  (`kelas-lama.json` disalin dari sebelum pemusatan). Mengubah kelas di `gaya.js` berarti memperbarui fixture itu dengan sengaja.
- Penjaga di `kesehatanKode.test.js`: kelas inti tombol/isian/label/pil tidak boleh muncul di luar `ui/gaya.js` (batas 0);
  salinan kelas kartu, lencana, dan tombol utama tertulis langsung hanya boleh turun.
- Varian satu kali (mis. tombol dengan `rounded-lg`, isian `bg-canvas`) boleh tetap tertulis di komponennya. Bila varian yang
  sama muncul lebih dari dua kali, jadikan varian di `ui/gaya.js` dan primitifnya.
- Judul/heading belum punya primitif: gayanya belum cukup seragam untuk disatukan tanpa mengubah tampilan.

### Aturan modal

- Modal baru lewat `ModalFrame`; konfirmasi lewat `ConfirmationDialog`. Tes menolak `role="dialog"`, `fixed inset-0`, dan
  elemen `<dialog>` baru di luar daftar lama `DIALOG_BAWAAN_LAMA` (lima berkas, lihat utang teknis nomor 2).
- Modal yang selalu ter-mount memakai `useTerakhir` untuk isinya; jaga isi dengan `{terbuka && ...}` bila perlu.
- Setiap header modal memakai `TombolTutupModal` di pojok kanan atas (kartu `relative`, judul `pr-8`).
  Modal lama punya tombol X buatan sendiri dengan ukuran berbeda; saat menyentuhnya, ganti ke komponen bersama.
- Modal sedang menyimpan harus `sibuk` agar tidak bisa ditutup lewat latar/Escape.

## Pola data

- Memanggil backend hanya lewat objek `api` di `services/api.js` (fungsi per domain di `services/endpoint/`);
  permintaan yang mengubah data otomatis membawa token CSRF, dan 401 mengakhiri sesi.
- Komponen `.jsx` TIDAK memanggil `api.` dan TIDAK mengimpor `services/api`. Itu dijaga dua lapis: aturan ESLint
  `no-restricted-imports` untuk `src/**/*.jsx` dan tes penjaga (batas 0). Data dan aksi lewat hook `use*.js`:
  - Hook khusus satu fitur diletakkan di sebelah fiturnya (`components/Admin/katalog/useKesiapan.js`,
    `components/User/useRiwayatPercakapan.js`, ...); hook yang dipakai lintas fitur ada di `src/hooks/`.
  - Membaca data: bungkus `useResource(loader)` (loader harus stabil). Aksi tulis: fungsi bernama di hook
    (`simpan`, `hapus`, `ubahStatus`). Pesan galat dari server selalu lewat `pesanGalat(error, bawaan)`
    (`utils/pesanGalat.js`), jangan membaca `response.data.detail` langsung. `src/hooks/useAksi.js` (status `sedang` + toast)
    ada dan diuji, tetapi belum dipakai kode produksi: hook fitur memegang status dan toastnya sendiri.
  - Tes komponen bekerja di tingkat HTTP (MSW), jadi memindahkan panggilan ke hook tidak mengubah tesnya.
- Logika yang bisa ditulis tanpa React (hitung, urut, format, aturan bisnis tampilan) masuk `utils/` dan diuji.
- Izin dan tingkat admin: `utils/aksesAdmin.js` (`tingkatAdmin`, `bolehTab`). Jangan menyembunyikan tautan atau
  tombol dengan membandingkan nama peran di komponen. Server tetap yang memutuskan izin; UI hanya mengikuti.

## Memecah berkas besar

Batas 400 baris per berkas (daftar pengecualian di `kesehatanKode.test.js` kini kosong; berkas terbesar 378 baris).
Pola yang dipakai untuk memecah `UserWorkspace`, `GlobalKbManager`, `RolePerusahaanTab`, dan sembilan berkas lain, dan yang
sebaiknya diikuti untuk berkas baru:

1. **Logika murni** (hitung, urut, bentuk payload, validasi, teks) ke `src/utils/<nama>.js` dengan tes `node:test`.
2. **Data + state + efek yang saling terkait** ke SATU hook per fitur di sebelah komponennya (`useSesiRiwayat`,
   `useFormUser`, `useDataRole`, ...). Urutan efek dan penjaga balapan (nomor permintaan, `AbortController`) dipindah apa
   adanya; jangan menyatukan atau mengurutkan ulang saat memindah.
3. **Tampilan** dipecah per bagian layar menjadi komponen sebelah dengan props eksplisit dan komentar kepala. Induk tinggal
   perakit. State yang harus hidup selama bagian lain berganti (mis. urutan tabel saat kerangka memuat tampil) tetap di induk.
4. Tes komponen yang ada adalah jaring pengaman: jangan ubah agar lulus. Bila pemecahan membuka perilaku yang belum terukur,
   tulis tes penjaga dan jalankan juga terhadap versi lama (`git show HEAD:...`) untuk membuktikan perilaku tidak berubah.

## TypeScript

Bertahap, dengan `allowJs` + `checkJs`. `tsconfig.json` memeriksa `src/services`, `src/utils`, dan `src/types`; komponen
(`.jsx`) belum. `npm run typecheck` dijalankan di CI setelah lint.

- **Berkas baru** di area yang diperiksa boleh `.ts`/`.tsx`; berkas lama bermigrasi bila disentuh. ESLint memakai
  `typescript-eslint` (rekomendasi) untuk `*.ts`/`*.tsx`; `any` tanpa alasan ditolak.
- **Kendala tes logika**: `node --test` tidak bisa mengimpor `.ts`. Util yang diuji `node:test` tetap `.js` (tipe lewat JSDoc);
  menjadikannya `.ts` berarti memindahkan tesnya ke Vitest dalam commit yang sama.
- **Penjaga** (`kesehatanKode.test.js`) ikut mengukur `.ts/.tsx`, kecuali `*.generated.ts`.
- **Tipe dari backend**: `npm run tipe:api` membaca `app.openapi()` langsung dari kode FastAPI (butuh `backend/.venv`; tanpa
  server, tanpa database) dan menulis `src/types/api.generated.ts`. Hasilnya di-commit; jalankan ulang bila model request
  backend berubah. Pakai di JSDoc: `/** @param {import('../../types/api').Skema['GlobalKBItemCreate']} data */`
  (contoh di `services/endpoint/kb.js`). Payload yang salah dilaporkan `tsc`.
  Batasnya: backend baru mendeklarasikan `response_model` di 2 dari 174 operasi, jadi yang terlindungi terutama badan
  PERMINTAAN. Tipe respons ditulis tangan di tempat pemakaian sampai backend mendeklarasikannya.
- **PropTypes tidak dipakai**: React 19 menghapus pemeriksaannya. Props komponen didokumentasikan di komentar kepala dan, saat
  komponen dimigrasi ke `.tsx`, lewat tipe.
- **Sudah menyala**: `strictNullChecks`. **Belum dinyalakan**: `noImplicitAny` (~1.600 parameter tanpa tipe). Nyalakan setelah
  galatnya dibereskan, jangan dengan `// @ts-ignore`. Parameter berbawaan `null`/`[]` perlu anotasi JSDoc agar tipenya benar.

## Bahasa antarmuka

Semua teks bagi pengguna berbahasa Indonesia, kalimat biasa, tanpa istilah internal. Tombol memakai kata kerja
("Simpan hak kategori", bukan "Submit"). Pesan galat menyebut apa yang gagal dan apa yang bisa dilakukan.
Istilah domain: objek = tabel atau view; kategori = kelompok objek; role = peran pengguna.

## Penjaga kesehatan kode

`tests/kesehatanKode.test.js` gagal bila:

- berkas (`.js/.jsx/.ts/.tsx`, kecuali `*.generated.ts`) melebihi 400 baris; daftar pengecualian `BATAS_BERKAS_BESAR` kosong;
- ada `role="dialog"` / `fixed inset-0` di luar `ModalFrame` dan `MenuAksi`;
- ada `window.confirm/alert/prompt`;
- jumlah `className` inline >= 200 karakter bertambah (batas 44);
- ada komponen `.jsx` yang memanggil `api.` atau mengimpor `services/api` (batas 0);
- salinan kelas inti Tombol/Input/Label/Pil di luar `components/ui/gaya.js`, atau salinan kartu/lencana/tombol utama bertambah
  (tombol utama dihitung per baris, bukan per berkas, supaya memecah berkas tidak mengubah angkanya).

Bila angka turun karena perbaikan, turunkan batasnya di berkas tes pada commit yang sama. Jangan menaikkan batas
untuk meluluskan perubahan; pecah kodenya.

## Utang teknis yang diketahui

Jujur apa adanya, urut dari yang paling berguna dibereskan:

1. TypeScript baru mencakup `services/`, `utils/`, `types/` (dengan `strictNullChecks`, tanpa `noImplicitAny`); komponen dan
   hook masih JavaScript tanpa tipe props. Langkah berikutnya: `noImplicitAny` di `utils/`, lalu hook di `src/hooks`, lalu
   komponen satu per satu.
2. Lima berkas memakai `<dialog>` bawaan di luar `ModalFrame` (`AuditDialogFrame`, `TenantKbEntryDialog`, `DbConnectionModal`,
   `HistoryDrawer`, `WorkspaceModal`): panel samping, laci, dan wizard besar. Penjaga menahannya agar tidak bertambah. Memindahkannya
   ke `ModalFrame` (dengan varian panel samping) perlu diperiksa langsung di peramban: tata letak, animasi, fokus.
   Beberapa modal juga masih memakai tombol X buatan sendiri, bukan `TombolTutupModal`: `CompanyModal`, `BranchModal`,
   `CompanyDetailModal`, `BranchDetailModal`, `ModelPickerModal`, `PemilihBanyak`, `ModalKasus`, `ModalJalankan`,
   `ModalDetailRun`, dan panel detail audit. Ganti saat menyentuhnya; `ConnectDbModal`, `RiwayatVersi`, dan modal kategori
   sudah memakainya.
3. Celah yang diketahui, belum diperbaiki:
   - `useSesiRiwayat.js` masih punya satu `eslint-disable react-hooks/set-state-in-effect`: menyusun ulang tanpa
     menggeser urutan efek balapan riwayat belum ketemu caranya.
   - `useCabangChat` menelan galat daftar cabang (jatuh ke kode cabang dari login). Tombol coba lagi tidak aman karena
     urutan daftar menentukan cabang awal.
   - Banner kegagalan penyedia AI masih bisa terhapus bila pemeriksaan berkala membalas `bermasalah: false` tepat sesudah
     kegagalan nyata; backend belum ditelusuri apakah insiden sudah tercatat sebelum event `galat` terkirim.
   - Admin cabang dengan `branch_codes` kosong tidak bisa menyimpan pengguna (keputusan kebijakan akses).
   - `useGlobalKb` tidak membatalkan respons basi; mengetik di kolom cari dari halaman lain meminta halaman itu dengan kata
     kunci baru sebelum kembali ke halaman 1.
   - Pengenalan "aliran putus sebelum selesai" bergantung pada teks pesan `stream berakhir tanpa jawaban akhir` di
     `services/endpoint/chat.js`; bersihnya service melempar galat bertanda.
4. Tampilan belum diuji secara visual otomatis (tata letak, 375 px): hanya lewat peramban oleh manusia. Perbaikan modal
   terakhir (posisi `TombolTutupModal`, `py-px` di tab domain, pemilih yang hilang pada satu baris) baru diuji di jsdom.
