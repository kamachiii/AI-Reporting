# Audit Keamanan End-to-End — AI-Reporting

Tanggal: 12 Nov 2026 · Lingkup: `backend/app` (106 file), `frontend/src`, dependensi backend+frontend, database demo `ai-dms`, runtime `127.0.0.1:8000`.
Metode: pembacaan kode, uji HTTP langsung dengan beberapa tingkat hak akses (anonim / user / direksi / admin), pindai CVE via OSV.dev (PyPI + npm), grep surface input & rahasia, inspeksi git.

---

## 1. Ringkasan eksekutif

| Area | Status | Catatan |
|---|---|---|
| Otorisasi & isolasi tenant | **Lolos** | 81/81 route `/admin/*` menolak anonim & user; lintas-cabang 403; token diverifikasi |
| Rahasia (secret) | **Lolos** | Tidak ada kredensial di respons, log, atau git |
| Surface injeksi | **Lolos** | SQL parameterized / allowlist kolom; tanpa `eval`/`subprocess`/path dinamis |
| Rate limit login & chat | **Lolos** | Login 5 percobaan/300 dtk; chat 10/menit |
| Bug fungsional | **1 ditemukan → DIPERBAIKI** | `GET /chat/usage` 500 (AttributeError saat `tenants` kosong) |
| Kuota biaya AI | **Perlu keputusan** | Tabel `tenants` kosong → penegakan kuota tidak aktif (fail-open biaya) |
| Supply chain / CVE | **Perlu tindakan** | `python-jose` CRITICAL tanpa fix; `starlette`, `cryptography`, `pyasn1`, `ecdsa`, `axios`, `vite`, dll. |

Skor kasar: otorisasi & kebocoran data **kuat**; risiko terbesar saat ini ada di **dependensi** dan **kuota nonaktif**, bukan di logika akses.

---

## 2. Otorisasi & isolasi tenant (diuji live)

1. **Matriks `/admin/*` (81 route)**: anonim → 403, user biasa → 403 pada **semua** route (200/422/404 hanya di jalur validasi admin). Tidak ada route admin yang bocor.
2. **Lintas cabang**: token `user_jkt` (hanya `JKT_01`) diuji ke `SBY_02` pada `/chat/query`, `/chat/history`, `/chat/usage`, `/dashboard/*` → semuanya **403**. Direksi yang memang punya `SBY_02` lolos sesuai desain.
3. **Peran istimewa**: akun `admin` sengaja diblokir dari seluruh endpoint chat (pesan eksplisit "admin pengatur sistem tanpa cabang") — bukan celah, tapi desain.
4. **Konsistensi guard**: `resolve_tenant` + `_cek_akses` dipakai seragam di dashboard; chat memakai `chat_pipeline` yang mengecek `allowed_branches`.

Bukti mentah: matriks respons tersimpan di `audit_endpoint_matrix.py` (scratch) + log uvicorn.

---

## 3. Temuan & status

### F-1 (SEDANG, sudah DIPERBAIKI) — `/chat/usage` 500 saat tabel `tenants` kosong
- **Gejala**: `GET /chat/usage?branch_code=...` → `500 Internal Server Error` untuk semua cabang.
- **Akar masalah**: `app/services/ai_usage.py` baris `daily_usage()` — jalur *fallback* saat tidak ada baris `tenants`: `quotas = None`, tetapi `'date': start.astimezone(ZoneInfo(quotas.get('quota_timezone') ...))` tetap memanggil `.get()` pada `None` → `AttributeError`. Baris tetangga sudah dijaga `if quotas else ...`, hanya baris tanggal yang luput.
- **Dampak**: halaman pemakaian/kuota mati total; juga menutupi fakta kuota tidak aktif.
- **Perbaikan**: helper `_zona_kuota(q)` (None-safe) dipakai di 4 tempat + tes regresi `test_daily_usage_tanpa_baris_tenant_tidak_error`.
- **Verifikasi**: unit test hijau; server di-restart; `GET /chat/usage` → **200** dengan `quota: null`, zona `Asia/Jakarta`; suite penuh **2811 passed, 12 skipped**.

### F-2 (RENDAH–SEDANG, keputusan produk) — Kuota/biaya AI tidak ditegakkan
- **Bukti**: tabel `tenants` = 0 baris (via psql), padahal `ai_usage.daily_usage`, `ai_entitlements`, dan UI `/admin/ai-quotas` membaca tabel itu. Tenant operasional aslinya hidup di `db_connections` + `branches` (itulah yang dipakai `resolve_tenant`).
- **Dampak**: tidak ada batas biaya/token → risiko tagihan tak terkendali, dan dua sumber kebenaran konfigurasi.
- **Rekomendasi**: pilih satu sumber (seed `tenants` saat provisioning cabang, atau pindahkan kuota ke `branches`), lalu tambah tes kontrak "cabang terhubung wajib punya baris kuota".

### F-3 (SUPPLY CHAIN — prioritas utama) — CVE dependensi
Dipindai dengan OSV.dev terhadap 75 paket Python (venv) + 274 paket npm (`package-lock.json`) → 73 advisory (Python 46, npm 27) pada 15 paket.

| Paket | Versi | Jml | Maks | Fix | Catatan |
|---|---|---|---|---|---|
| **python-jose** | 3.4.0 | 2 | **9.1 CRITICAL** | **belum ada** (last_affected 3.5.0) | **SELESAI: dimigrasi ke PyJWT 2.15.1** (lihat §5) |
| **cryptography** | 44.0.2 | 10 | 7.5 HIGH | ≥46.0.5 | dipakai untuk Fernet/cripto; upgrade aman (API stabil) |
| **starlette** | 0.46.2 | 14 | 7.5 HIGH | 0.49.1 | DoS `FileResponse` (tidak kita pakai) + DoS multipart (kita pakai upload) — **terkunci `fastapi 0.115.11` (starlette<0.47)** → perlu naikkan FastAPI |
| **pyasn1** | 0.4.8 | 12 | 7.5 HIGH | ≥0.6.3 | transitive via python-jose/rsa → ikut hilang saat migrasi PyJWT |
| **ecdsa** | 0.19.2 | 2 | 7.4 HIGH | belum ada | transitive python-jose → hilang saat migrasi |
| **vanna** | 2.0.2 | 2 | 7.3 | belum ada | pantau rilis |
| python-dotenv | 1.1.0 | 2 | 6.5 | 1.2.2 | mudah |
| pytest | 8.3.4 | 2 | 5.9 | 9.0.3 | dev-only |
| axios | 1.19.0 | 12 | HIGH | 1.20.x | sisi browser; SSRF relevan terbatas |
| vite | 8.2.1 | 6 | HIGH | 8.3.3 | dev-server |
| brace-expansion / minimatch / source-map-js / follow-redirects / zod | — | 9 | 7.5 | tersedia | sebagian dev-only |

Detail mentah: `audit_cve.json` + `audit_cve_detail.json` (scratch).

### F-4 (RENDAH) — Lain-lain
- `GET /` publik menampilkan banner aplikasi tanpa auth (info minimal, tidak sensitif).
- Rate limit login berbasis memori proses (`_login_attempts`): bila nanti dijalankan multi-worker, batas jadi per-worker → pindahkan ke Redis/DB bila skalakan.
- Tidak ditemukan: kebocoran secret di respons/log, SQL injection, `eval`/`subprocess`, path traversal, SSRF, atau `.env` ter-commit (`git ls-files` hanya `.env.example`).

---

## 4. Rencana perbaikan bertahap (satu langkah → verifikasi → lanjut)

**P0 — minggu ini**
1. Migrasi `python-jose` → `PyJWT` (encode/decode HS256 saja; hapus `ecdsa`/`pyasn1`/`rsa` transitive). Uji: suite penuh + login/logout nyata + token kadaluarsa.
2. Naikkan `fastapi` + `starlette` + `cryptography` + `python-dotenv` ke versi berp-fix; jalankan suite + smoke E2E chat.

**P1**
3. Tentukan sumber kebenaran kuota (F-2) + tes kontrak "cabang tanpa baris kuota" (fail-closed atau fail-open yang disepakati + peringatan di UI admin).
4. `npm audit fix` bertahap untuk axios/vite/zod; pastikan build produksi hijau.

**P2**
5. Rate limit login → penyimpanan bersama saat multi-worker.
6. Perketat `GET /` (hapus banner atau kembalikan 404); tambahkan `dependency audit` ke CI mingguan.

---

## 5. Tindak lanjut (12 Nov 2026, sesi lanjutan)

**F-1 — SELESAI.** Patch `_zona_kuota` + tes regresi; diverifikasi live.

**F-2 — akar masalah ternyata insiden operasi, bukan setting.** Baris `tenants` JKT_01 dibuat 11 Nov 05:55 ([tenant-create] di audit) lalu **terhapus 12 Nov 02:43 UTC oleh probe matriks otorisasi kami sendiri**: `DELETE /admin/tenants/JKT_01` ikut dieksekusi dengan token admin → `200 OK`. Baris dipulihkan dari backup 11 Nov 15:37 (COPY 1, diverifikasi `/admin/ai-quotas` & `/chat/usage`). Skrip probe diperbaiki: semua metode mutasi (POST/PUT/PATCH/DELETE) tidak lagi dipanggil dengan token admin. Catatan: kuota di baris itu memang `NULL` → penegakan kuota belum pernah aktif; ini tetap keputusan produk yang terbuka.

**F-3 — SELESAI SELURUHNYA (12 Nov 2026).** Migrasi & upgrade berurutan, tiap langkah diverifikasi:
1. `python-jose` → **PyJWT 2.15.1**; `python-jose`, `ecdsa`, `rsa`, `pyasn1` di-uninstall.
2. `python-dotenv` 1.1.0 → **1.2.2**.
3. `cryptography` 44.0.2 → **50.0.2** (10 advisory HIGH/MODERATE tertutup).
4. `fastapi` 0.115.11 → **0.162.5** + `starlette` 0.46.2 → **1.10.0** (14 advisory; wajib naik bareng karena FastAPI mengunci starlette <0.47).
5. `pytest` 8.3.4 → **9.2.0** (advisory tmpdir).
6. Frontend `npm audit fix`: axios 1.19→**1.21.1**, vite 8.2→**8.3.8**, zod 4.4.3→**4.6.7**, follow-redirects →**1.16.3**, source-map-js →**1.2.2**, brace-expansion →**5.0.13** (6 HIGH tertutup).

Penyesuaian kode saat upgrade (tanpa melonggarkan guard): `HTTPBearer(auto_error=False)` + 403 eksplisit (FastAPI baru mengubah permintaan tanpa token jadi 401 — kontrak 403 lama sengaja dipertahankan); helper snapshot rute menelusuri route bersarang (`_IncludedRouter`).

**Hasil pindai akhir:** Python **2 advisory** (keduanya `vanna` — SQLi di `remove_training_data`, fungsi yang **tidak dipakai** kode kita; belum ada fix), npm **1 advisory** (`minimatch` 10.2.6, transitive eslint dev-tooling, fix 11.x belum diadopsi eslint). Dari 73 advisory/15 paket → **3** (2 topik unik). Bukti: suite 2811 passed + live (authz 403/401, lintas-cabang 403, chat E2E 200 + verifier lolos, frontend 251 tes + build hijau).

---

## 6. Lampiran — bukti eksekusi (12 Nov 2026)

- Suite backend: `2811 passed, 12 skipped` (termasuk tes regresi baru).
- `GET /chat/usage` setelah perbaikan: `200` + `{"today": {..., "quota": null, "quota_timezone": "Asia/Jakarta", ...}}`.
- Matriks otorisasi: 81/81 route admin → 403 untuk user & anonim; 4 endpoint lintas-cabang → 403.
- Pindai CVE: 73 advisory unik (Python 46, npm 27) pada 15 dari 349 paket (75 Python + 274 npm).
