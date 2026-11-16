# Tingkat admin: siapa boleh melihat apa

Dokumen ini mengikat tiga tingkatan yang dipakai aplikasi sekarang, dan
mencatat satu keputusan pemilik yang mengubah perilaku akun demo.

## Tiga tingkatan

| Tingkat | Ditentukan oleh | Panel |
|---|---|---|
| Admin sistem | `users.role = 'admin'`, atau baris aktif `platform_admins` | Semua tab panel admin |
| Admin perusahaan | Baris aktif `company_admin_assignments` | Hanya `Role Perusahaan` |
| Admin cabang | **Tidak punya panel.** `user_company_roles.branch_codes` adalah cakupan DATA untuk chat | Tidak ada |

"Admin cabang" sengaja tidak dibuatkan panel. Yang membedakan seorang kepala
cabang dari staf lain adalah data yang boleh ia tanyakan di chat, bukan menu
pengaturan. Memberinya panel berarti memberinya hak mengubah konfigurasi
perusahaan, dan itu bukan yang dimaksud dengan "admin cabang".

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

## Keadaan akun dibaca ulang, bukan dari token

`user_data` di `localStorage` adalah keadaan **saat login**. Tanpa penyegaran,
menu panel tetap mengikuti hak lama setelah akses dicabut, sampai pengguna
logout sendiri. Karena itu ada `GET /auth/me`: frontend memanggilnya setiap
kali aplikasi dimuat dan menimpa `user_data` dengan jawabannya.

`/auth/me` menolak (401) bila akun sudah nonaktif, sehingga sesi lama tidak
terus menghidupkan panel admin.

## Satu aturan, satu tempat

| Lapisan | Berkas |
|---|---|
| Keputusan tingkat | `backend/app/routers/auth.py::_muat_akses_admin` |
| Daftar tab + tingkat minimum | `frontend/src/utils/tabAdmin.js` |
| Aturan tampil menu | `frontend/src/utils/aksesAdmin.js` |
| Penjaga endpoint | `require_platform_admin`, `require_company_admin` |

Sebelumnya aturan ini tersebar di `App.jsx` (siapa masuk panel),
`AdminLayout.jsx` (menu mana yang tampil), dan backend (siapa dilayani) —
tiga tempat yang bisa berbeda. Sekarang frontend dan backend memakai definisi
yang sama, dan tes memeriksa keduanya.

## Bukti yang menyertainya

- `backend/tests/test_admin_tingkat.py` — 8 tes. Tiga di antaranya terbukti
  merah bila aturan "perusahaan menang" dicabut.
- `frontend/tests/aksesAdmin.test.js` — 8 tes, termasuk bahwa tab sistem
  tertutup untuk admin perusahaan dan terbuka untuk admin sistem.
- `GET /auth/me` masuk `RUTE_WAJIB` di `tests/test_route_snapshot.py`, karena
  tanpa rute ini menu kembali mengikuti keadaan saat login.
- Diukur lewat API: `adminOp` → `is_platform_admin=false`,
  `is_company_admin=true`, `companies=['LCL']`; `/admin/companies` dan
  `/admin/company-admins` menjawab 403, `/admin/perusahaan/ringkasan` 200.
  `admin` tetap 200 di ketiganya.
- Diukur di browser: `adminOp` membuka `/admin`, `/admin/dashboard`,
  `/admin/pengguna`, `/admin/kategori-akses`, dan `/admin/audit-log` — semuanya
  dialihkan ke `/admin/role-perusahaan`, menu hanya berisi satu tab, label
  "Panel Admin Perusahaan".

## Data yang diubah

`adminOp` (user 31) mencabut baris `platform_admins`-nya (warisan DB asal sejak
6 Nov), penugasan perusahaan LCL dipertahankan. Tercatat di `audit_logs` sebagai
`platform-admin-revoked`. Akibatnya ia kehilangan tab Dashboard, Perusahaan &
Cabang, Database & Tenant, Knowledge Base, Penyedia & Model AI, Kuota AI,
Pengguna & Izin, Kategori Akses, Delegasi Admin, Log Aktivitas, dan Error &
Alert — semuanya memang bukan hak admin perusahaan.

Migrasi 033 masih mencatat "adminOp = platform admin" di komentarnya. Komentar
itu dibiarkan sebagai catatan keadaan DB asal; yang berlaku adalah aturan di
dokumen ini.
