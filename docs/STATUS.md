# Status singkat

**Diperbarui:** 2026-12-04. Rincian lama ada di `PROGRES-IMPLEMENTASI.md` dan `archive/`.

## Arsitektur aktif

- Chat selalu lewat Agent Vanna (`app/services/agen/`). Tier 1/2, SQL memory, antrean promosi KB, dan latih
  pgvector sudah dihapus.
- Katalog data (dataset + metrik admin) selesai dan dipakai chat secara bawaan (`KATALOG_RUNTIME_ENABLED`,
  default true sejak 9 Des 2026). Kebijakan batal/retur gerbang makna diambil dari dataset katalog.
- Rencana perbaikan review fase 1–3 selesai; fase 4 tersisa 3.14 (A/B katalog) dan 4.6 (keputusan bisnis).

## Perubahan 2026-12-04

- Korpus gerbang (`scripts/korpus_gerbang.py`): 1.651 SQL audit TST_01 diberi label lewat acuan golden set.
  Penolakan palsu gerbang makna 142 -> 111 (BETWEEN sampai 23:59:59, lanjutan "bagaimana dengan ...",
  perbandingan bulan antar tahun). Sisa penolakan palsu terbesar adalah gerbang definisi yang benar secara arti.
- Prompt ringkas: 33,6 -> 27,8 ribu token per panggilan (`scripts/ukur_prompt.py`).
- Eval dua tingkat: `--kasus` dan `--asap` (15 kasus).
- Docs dirapikan: AGENTS.md jadi aturan keras saja; rancangan dan POC lama ke `archive/`.

## Flag

`KATALOG_RUNTIME_ENABLED` (true), `API_DOCS_ENABLED` (false; lokal true), `VANNA_ANSWER_CHECKS_ENABLED` (true),
`RATE_LIMIT_BACKEND` (redis), `TRUSTED_PROXY_IPS` (kosong = abaikan X-Forwarded-For),
`VANNA_NATIVE_CONTEXT_ENABLED` (false; lokal true).

## Menunggu

- Eval `--asap` (katalog nyala dan mati) untuk memverifikasi perubahan gerbang dan prompt; kuota provider habis
  2026-12-04. Run #599 (katalog nyala) baru 13 dari 22 kasus terukur.
- Prompt tahap lanjut setelah eval tersedia: ringkas deskripsi tool (`respond_to_conversation` ~3,8 ribu token),
  pilih tabel skema per domain.
- Kolom bernama kredensial (`passwordapipayroll`, `apikey`, `tokenlmaxapi` di `glbm_cabang`) ikut terkirim di skema
  prompt; perlu keputusan apakah dikeluarkan dari whitelist.
- CI (integrasi PostgreSQL, siklus migrasi) belum pernah jalan di GitHub karena belum di-push.
