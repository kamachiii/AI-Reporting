# Status singkat

Ringkasan satu halaman. Rincian dan bukti ada di `PROGRES-IMPLEMENTASI.md` (bagian terbaru) dan
`archive/PROGRES-ARSIP-*.md` (bagian lama; indeks di awal PROGRES). Cari nomor bagian yang disebut di sini, jangan
membaca seluruh berkas. Perbarui berkas ini setiap fase selesai.

**Diperbarui:** 2026-12-04

## Arsitektur aktif

- Chat selalu lewat Agent Vanna (`app/services/agen/`). Mesin Tier 1/Tier 2, SQL Memory, antrean promosi KB
  (migrasi 032), dan latih pgvector (fase 2.9) sudah dihapus.
- Arah sistem: dataset terkurasi + metrik buatan admin (`RANCANGAN-DATASET-DAN-METRIK.md`). Katalog data
  (fase 3, PROGRES §3ge) selesai. Pemakaian di chat (fase 4, §3gf) ada di belakang `KATALOG_RUNTIME_ENABLED=false`
  sampai A/B golden set membuktikan tidak ada penurunan.

## Rencana perbaikan review (disetujui 2026-12-02, keputusan K1-K6, `RENCANA-PERBAIKAN-REVIEW.md`)

| Fase | Status | PROGRES |
|---|---|---|
| 1. Keamanan dan bug | Selesai, commit `828dbc6`. 1.11 selesai di §3gr, 1.17 selesai di §3gs (A/B lengan B katalog tetap di 3.14) | §3gg |
| 2. Fondasi (CI, migrasi, konfigurasi, frontend, docs) | Selesai, commit `dce5672` | §3gh |
| 3. Refactor menengah | Berjalan: batch 1 (3.1, 3.8, 3.16, 3.18, 3.19) commit `777ab25`; batch 2 (3.4, 3.5, 3.9) commit `125f305`; batch 3 (3.7, migrasi 050) commit `8d01278`; batch 4 (3.15, 3.11) commit `437bd0d`; batch 5 (3.10, 3.12) commit `9ec3f2f`; batch 6 (3.17 muat sekali, cache katalog) commit `4bf6d90`; batch 7 (3.20 latensi di kesehatan run; golden set 10 kasus per kategori menunggu jawaban acuan dari pengguna) commit `c90f4c5`; batch 8 (3.3 upgrade dependency, sqlglot/redis major ditunda; 3.6 cicilan 1: 165/175 SQL router diuji PREPARE) commit `65cb436`; batch 9 (3.6 cicilan 2: 175/175 SQL router dieksekusi tes integrasi) commit `de8babc`; batch 10 (1.11 fanout parsial) commit `10a8cd3`; batch 11 (1.17 celah katalog runtime) commit `18632b0`; batch 12 (3.13 tes pipeline golden set offline, 15 rekaman) commit `8bdb431`; batch 13 (3.2 sqlglot 30, diferensial 2606 SQL audit identik, A/B 52 dan 53 dalam rentang baseline 50-53) | §3gi–§3gu |
| 4. Bertahap | Berjalan: 4.7 selesai (templat katalog: salin deskripsi/dataset/metrik ke sumber berskema sama, divalidasi ulang, metrik masuk draf). 4.8 selesai (PROGRES aktif dijaga di bawah 50 KB; bagian lama ke `archive/`). 4.4 selesai (AssistantAnswerCard 1.700 ke 574, RolePerusahaanTab 1.032 ke 598, KategoriTab 962 ke 450). 4.9 selesai. 4.3 selesai: 19 router tanpa SQL langsung (175 SQL pindah ke service, ratchet per router 0). 4.5 selesai: token sesi di cookie HttpOnly plus CSRF, E2E login/logout/sesi tidak sah lulus. 4.1 selesai: tahap 1 (hidrasi riwayat, preflight mekanik), tahap 2 (penyusunan request_spec), tahap 3 (KB runtime dan katalog), tahap 4a (telemetri dan perakitan tab fanout), tahap 4b (penggabungan dan penyimpanan hasil fanout), dan tahap 5 (jalur Agent tunggal) keluar, `_jalankan_mode_vanna_sdk` 969 ke 368 baris; tahap 6a dan 6b: `bangun_agent` 867 ke 322 baris. 3.14 dan 4.6 menunggu (provider/keputusan bisnis) | §3hr |

## Flag yang perlu diketahui

- `KATALOG_RUNTIME_ENABLED` (default false), `API_DOCS_ENABLED` (default false, lokal isi true),
  `VANNA_ANSWER_CHECKS_ENABLED` (default true), `RATE_LIMIT_BACKEND` (default redis),
  `TRUSTED_PROXY_IPS` (kosong = abaikan X-Forwarded-For), `VANNA_NATIVE_CONTEXT_ENABLED` (default false, lokal true).

## Menunggu

- A/B golden set lengan B katalog runtime (3.14). Kredit provider habis 2026-12-03 (HTTP 402/429); eval hidup
  tertunda sampai kredit diisi.
- CI baru (job integrasi PostgreSQL dan siklus migrasi) belum pernah jalan di GitHub karena belum di-push.
