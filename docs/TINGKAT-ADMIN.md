# Tingkat admin: siapa boleh melihat apa

Dokumen ini mengikat tiga tingkatan yang dipakai aplikasi sekarang, dan
mencatat satu keputusan pemilik yang mengubah perilaku akun demo.

## Tiga tingkatan

| Tingkat | Ditentukan oleh | Panel |
|---|---|---|
| Admin sistem | `users.role = 'admin'`, atau baris aktif `platform_admins` | Semua tab panel admin |
| Admin perusahaan | Baris aktif `company_admin_assignments` dengan `branch_codes` kosong | Dashboard, Pengguna, Role Perusahaan |
| Admin cabang | Baris aktif `company_admin_assignments` dengan `branch_codes` **terisi** | Sama dengan admin perusahaan, wilayahnya menyusut |

Ketiganya memakai **satu** dashboard: `GET /admin/ai-metrics/dashboard`. Dulu ada
dua rute dashboard terpisah — satu untuk admin sistem dan satu untuk admin
perusahaan — dan admin sistem melihat dua entri menu berlabel sama. Sekarang
tab `dashboard` berakses `semua`, dan `ai_metrics.py` yang mempersempit cakupan
lewat `_perusahaan_mengikat` dan `_iris_wilayah`.

Admin perusahaan dan admin cabang adalah **peran yang sama**; yang berbeda hanya
luas wilayahnya. Admin cabang mengatur tepat satu cabang (atau beberapa bila
ditugaskan begitu), admin perusahaan mengatur seluruh cabang perusahaannya.
Keduanya bisa chat dengan AI seperti pengguna biasa: hak panel dan hak chat
diputuskan terpisah (`role_guard.CHAT_ROLES` vs `require_company_admin`).

Satu kolom, dua peran, dipilih lewat isi daftar:

```
company_admin_assignments.branch_codes = '{}'          -> admin perusahaan
company_admin_assignments.branch_codes = '{LCL_01}'    -> admin cabang LCL_01
```

Tidak ada tabel `branch_admins` kedua, karena peran keduanya identik dan
memisahkannya berarti dua guard yang bisa menyimpang.

## Satu akun, satu tingkat

Sebelumnya satu akun bisa terdaftar di `platform_admins` **dan**
`company_admin_assignments` sekaligus. Karena tingkat tertinggi selalu menang,
akun seperti itu mendapat seluruh menu admin sistem dan kehilangan batas
perusahaannya tanpa ada yang menyadarinya.

Aturan sekarang: **penugasan perusahaan menang atas baris `platform_admins`.**
Akun `role = 'admin'` tetap admin sistem meski juga ditugaskan di perusahaan,
karena dialah yang mengangkat admin perusahaan.

Pengangkatan admin platform lewat `POST /admin/platform-admins` ditolak (400)
bila akun tujuan masih admin perusahaan aktif. Penugasan perusahaannya harus
dicabut lebih dulu, supaya perpindahan tingkat selalu disengaja.

## Wilayah ditegakkan di server

Wilayah admin tidak pernah dipercaya dari klien:

| Fungsi | Berkas | Guna |
|---|---|---|
| `wilayah_admin` | `app/services/wilayah_admin.py` | `None` = seluruh perusahaan, daftar = cabang yang boleh |
| `sempitkan` | sama | Irisan permintaan dengan hak; meminta cabang lain tetap menghasilkan wilayah sendiri |
| `pastikan_wilayah` | sama | Tolak 403 bila perusahaan di luar penugasan |
| `pastikan_cabang_tertulis` | sama | Tolak 403 bila menulis di luar wilayah; admin cabang wajib menyebut cabangnya |

Yang dibaca hanya wilayah, bukan hanya barisnya: `GET /admin/perusahaan/pengguna`
mengiris `branch_codes` tiap baris ke wilayah pemanggil, sehingga admin cabang
tidak bisa menyimpulkan bahwa seseorang juga bertugas di cabang lain.

Akun yang boleh **diubah** admin cabang dibatasi lebih ketat lagi: `branch_codes`
akun itu harus himpunan bagian dari wilayahnya. Alasannya, `user_company_roles.role`
berlaku satu perusahaan — mengubah role akun lintas cabang dari panel cabang
berarti mengubah cabang lain juga.

## Keadaan akun dibaca ulang, bukan dari token

`user_data` di `localStorage` adalah keadaan **saat login**. Tanpa penyegaran,
menu panel tetap mengikuti hak lama setelah akses dicabut, sampai pengguna
logout sendiri. Karena itu ada `GET /auth/me`: frontend memanggilnya setiap
kali aplikasi dimuat dan menimpa `user_data` dengan jawabannya.

`/auth/me` menolak (401) bila akun sudah nonaktif, sehingga sesi lama tidak
terus menghidupkan panel admin.

## Kelola pengguna dari panel wilayah

Admin perusahaan dan admin cabang boleh membuat akun, mengubahnya, dan
menonaktifkannya — tetapi **tidak menghapus permanen**. Menghapus akun memutus
jejak audit dan riwayat percakapan, dan itu tetap hak admin sistem.

Batas lain yang ditegakkan server:

- role yang boleh dipasang hanya role yang terdaftar untuk perusahaan itu;
  role `admin` ditolak 403, dan role tingkat perusahaan tidak boleh dibuat dari
  panel cabang (satu role dipakai lintas cabang);
- akun baru wajib ditempatkan di cabang dalam wilayah pembuatnya;
- admin terakhir yang aktif di sebuah perusahaan tidak bisa dinonaktifkan, dan
  akun sendiri tidak bisa dinonaktifkan dari panel ini.

## Log: beberapa tab, semuanya admin sistem

Menu Log (`/admin/audit-log`) kini terdiri dari empat tab: Aktivitas, Panggilan
LLM, Query SQL, dan Tindakan Admin. Semuanya khusus admin sistem, yaitu akun
`role = 'admin'` dan admin platform delegasi; admin perusahaan dan admin cabang
tidak melihat menunya. Server menegakkannya: keempat endpoint
(`GET /admin/audit-logs`, `/llm`, `/sql`, `/admin`) memakai
`require_platform_admin`, dan admin perusahaan mendapat 403 pada tiap tab.
Log hanya dibaca dari core DB; tab Panggilan LLM dan Query SQL diturunkan saat
dibaca dari JSON `audit_logs`, tanpa migrasi dan tanpa mengubah cara log
ditulis. Rancangannya ada di `docs/superpowers/specs/2026-12-14-log-terpisah-design.md`.

## Satu aturan, satu tempat

| Lapisan | Berkas |
|---|---|
| Keputusan tingkat (dibaca dari DB) | `backend/app/services/akses_admin.py::muat_akses_admin` |
| Wilayah & penegakannya | `backend/app/services/wilayah_admin.py` |
| Daftar tab + tingkat minimum | `frontend/src/utils/tabAdmin.js` |
| Aturan tampil menu & wilayah di UI | `frontend/src/utils/aksesAdmin.js` |
| Penjaga endpoint | `require_platform_admin`, `require_company_admin` |

Sebelumnya aturan ini tersebar di `auth.py`, `security.py`, `App.jsx`, dan
`AdminLayout.jsx` — empat tempat yang bisa berbeda. Sekarang `/auth/login`,
`/auth/me`, dan kedua penjaga endpoint memanggil `muat_akses_admin` yang sama,
dan tes memeriksa keduanya.

## Bukti yang menyertainya

- `backend/tests/test_admin_tingkat.py` — 8 tes. Tiga di antaranya terbukti
  merah bila aturan "perusahaan menang" dicabut.
- `backend/tests/test_wilayah_admin.py` — 19 tes, termasuk bahwa admin cabang
  yang meminta cabang lain tetap mendapat wilayahnya sendiri, dan bahwa akun
  lintas cabang tidak boleh diubah dari panel cabang (tes ini terbukti merah
  dengan aturan "beririsan" yang lama).
- `frontend/tests/aksesAdmin.test.js` — 15 tes, termasuk bahwa admin cabang
  mendapat **menu yang sama** dengan admin perusahaan dan tab sistem tertutup
  untuk keduanya.
- `GET /auth/me` serta empat rute `/admin/perusahaan/*` yang baru masuk
  `RUTE_WAJIB`/snapshot di `tests/test_route_snapshot.py`.
- Diukur lewat API dengan `adminOp` dipinjam sementara sebagai admin cabang
  `LCL_01` lalu dikembalikan ke `{}`: dashboard mengembalikan
  `branch_codes=['LCL_01']` untuk permintaan tanpa cabang **dan** untuk
  permintaan `branch_code=LCL_CH_01`; daftar pengguna hanya memuat cabang
  `LCL_01`. Sebelum irisan `branch_codes` ditambahkan, jalur yang sama
  membocorkan `['LCL_01','LCL_CH_01','LCL_CH_02']`.
- Diukur lewat API: `adminOp` → `is_platform_admin=false`,
  `is_company_admin=true`, `companies=['LCL']`; `/admin/companies` dan
  `/admin/company-admins` menjawab 403, `/admin/perusahaan/ringkasan` 200.
  `admin` tetap 200 di ketiganya.
- Suite penuh backend: 2911 passed, 11 skipped. Frontend: 285 pass.

### Satu dashboard (2026-11-17)

- `tests/test_dashboard_wilayah_scope.py` — 13 tes: admin cabang yang meminta
  cabang lain ditolak 403, admin cabang yang meminta seluruh perusahaan tetap
  mendapat wilayahnya, daftar perusahaan/cabang/kuota disaring ke wilayahnya,
  dan `/admin/perusahaan/dashboard` sudah tidak ada (404).
- Diukur lewat API dengan `adminOp` (admin perusahaan LCL):
  `company_options` hanya `['LCL']`, `branch_options` dan `quotas` hanya
  `LCL_01/LCL_CH_01/LCL_CH_02`, `scope.company_code='LCL'`.
- Diukur di browser: admin sistem melihat satu menu Dashboard, 6 kartu, dan 4
  grafik; `adminOp` melihat satu menu Dashboard, 4 kartu (tanpa biaya/hemat),
  dan 3 grafik. Tidak ada lagi "Buka Log"/"Lihat Log" untuk akun perusahaan
  karena tab Log Aktivitas memang milik admin sistem.

## Data yang diubah

`adminOp` (user 31) mencabut baris `platform_admins`-nya (warisan DB asal sejak
6 Nov), penugasan perusahaan LCL dipertahankan dengan `branch_codes = '{}'`
sehingga ia menjadi admin perusahaan. Pencabutan tercatat di `audit_logs`
sebagai `platform-admin-revoked`.

Migrasi 033 masih mencatat "adminOp = platform admin" di komentarnya. Komentar
itu dibiarkan sebagai catatan keadaan DB asal; yang berlaku adalah aturan di
dokumen ini.
