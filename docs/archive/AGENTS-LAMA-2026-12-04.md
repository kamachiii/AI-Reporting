# AGENTS.md — Panduan DMS AI Platform

> Diperbarui 2026-11-04 untuk Vanna dan pengelolaan arsip docs.
> Pengguna memilih Vanna sebagai implementasi utama pada master. Panduan ini
> mengikuti kode Vanna aktif; periksa kode sebelum memakai acuan custom engine lama.
> Jangan mengklaim selesai, semua pertanyaan benar, atau siap production tanpa bukti.

## 1. Urutan baca dan acuan

1. `docs/STATUS.md`: ringkasan satu halaman (fase, flag, yang tertunda). Rincian, keputusan pengguna dan bukti
   pengujian ada di `docs/PROGRES-IMPLEMENTASI.md` (bagian terbaru) dan `docs/archive/PROGRES-ARSIP-*.md` (bagian lama,
   lihat indeks di awal PROGRES): buka hanya bagian yang disebut STATUS, bukan seluruh berkas.
   Riwayat lama tidak selalu menggambarkan kode aktif.
2. Kode aktif: `backend/app/routers/chat.py`, `backend/app/services/vanna_engine.py`,
   `backend/app/services/vanna_context.py`, `backend/app/services/agen/vanna_agen.py`.
3. `docs/KB-GLOBAL-DAN-TENANT.md` untuk pemisahan KB;
   `docs/PERTANYAAN-KONFIRMASI-DEFINISI-DMS.md` untuk definisi bisnis belum disahkan;
   `docs/CATATAN-KENDALA-DAN-PELAJARAN.md` sebelum mengubah prompt/tool/KB, gerbang SQL, atau penyaji jawaban
   (setiap perubahan instruksi sistem wajib di-A/B terhadap golden set; sumber glosarium runtime adalah
   `tenants.knowledge_base`).
4. `docs/README.md` adalah indeks. Handbook/desain dua-tier dan `docs/archive/`
   berguna sebagai referensi sejarah, bukan acuan runtime. Cocokkan setiap klaim
   dengan branch dan kode aktif sebelum mengikuti contoh lama. Jangan membaca
   seluruh docs atau arsip; buka hanya file yang relevan dengan tugas.

## 2. Arsitektur aktif pada branch ini

- FastAPI + asyncpg/PostgreSQL, React/Vite. Frontend existing pada 5173,
  backend `app.main:app` pada 8000. Chat platform menggunakan Agent Vanna resmi,
  `run_sql`, tool KB existing, percakapan/klarifikasi dan penjelasan hasil.
- `/chat/query` dan `/chat/query-stream` selalu merutekan ke Vanna; nilai mode
  lama dari body request atau kolom tenant tidak memilih engine. Jangan
  menghidupkan kembali fallback Tier 1/Tier 2 atau selector admin.
- Admin golden-set evaluation sekarang menjalankan Vanna, bukan pipeline Tier 1/Tier 2.
  Run harus memakai ID pengguna aktif yang berhak ke cabang; percakapan dan audit
  penguji diberi label evaluasi, dan run lama tanpa metadata engine dianggap legacy.
- Jalur Tier 1/Tier 2 sudah **dihapus** (migrasi 032): tidak ada lagi
  `proses_pertanyaan`, pencocokan pertanyaan ternormalisasi, replay SQL, maupun
  antrean promosi KB. `chat_pipeline.py` tinggal helper bersama yang dipakai
  Vanna (resolver tenant, audit, percakapan, skema efektif, kuota token).
  Jangan menghidupkan kembali mesin lama atau menambah fallback non-Vanna.
- Agent Vanna platform ada di `app/services/agen/` (`vanna_agen`, `jawaban_agen`,
  `kb_context`, `kb_injector_tool`; dipindah dari `poc_vanna` pada fase 2).
  `vanna_engine` tinggal orkestrasi; helper tertutup ada di `vanna_audit`,
  `vanna_perbandingan`, `vanna_fanout_domain`, `vanna_prompt` dan diekspor ulang oleh
  engine supaya patch tes tetap mengenai nama lama. `jalankan_mode_vanna` selalu
  meneruskan ke `jalankan_mode_vanna_sdk`; mesin lama di belakangnya sudah dihapus. `poc_vanna` tinggal harness/demo 9000 dan
  generator KB; berkas lamanya alias ke modul baru.
- Provider/model mengikuti konfigurasi web: user > tenant > global. Jangan
  mengganti provider/model untuk meluluskan pengujian tanpa izin pengguna.
- SQL Memory & antrean promosi KB **dihapus** bersama tabel `sql_memory` dan
  `promosi_kb` (migrasi 032, rollback tersedia di
  `sql/migrations/032_hapus_mesin_memori_rollback.sql`). Jawaban selalu
  dihasilkan ulang oleh model dari KB + skema efektif; tidak ada arsip jawaban
  yang di-replay, tidak ada endpoint `/chat/confirm-memory`,
  `/chat/reject-memory`, `/admin/memories`, `/admin/promosi`.
- Kontrak request v2 menyimpan domain, metrik/sumber/tanggal, periode, dimensi,
  filter/negasi, ranking dan rujukan hasil. Modifier mengubah bagian yang disebut;
  topik baru menghentikan pewarisan. Jangan membuat planner AI pengganti diam-diam.
- Arah sistem (keputusan pengguna 2026-12-02): dataset terkurasi + metrik buatan admin sistem, lihat
  `docs/RANCANGAN-DATASET-DAN-METRIK.md`. Admin mendefinisikan, aplikasi menerapkan, model memilih; SQL bebas
  tetap tersedia dan semua SQL tetap lewat verifier yang sama. Ikuti urutan fase di dokumen itu.
  Fase 3 selesai (PROGRES §3ge): tabel `objek_deskripsi`/`dataset`/`metrik`/`katalog_versi` (migrasi 043),
  validasi `katalog_definisi.py`, API `/admin/katalog`, tab admin "Katalog Data". Katalog belum dipakai chat;
  pemakaian runtime (fase 4) wajib A/B golden set dan bukti angka cocok query baca-saja.
- Ambiguitas yang nyata diklarifikasi AI dengan pertanyaan spesifik. Kegagalan
  teknis dilaporkan sebagai kegagalan; jangan disamarkan menjadi klarifikasi/data kosong.

## 3. Ketepatan dan akses data

- Cocokkan jawaban dengan query sumber baca-saja per kelompok/baris, bukan total
  yang kebetulan sama. Jangan menebak rumus keuangan, arti kode atau relasi.
- Verifier keamanan tetap default-deny. Penambahan SQL sah memakai profil
  versioned dan regresi penerimaan/penolakan; tidak membuka bypass.
- Tiga gate wajib sebelum merge (dijalankan CI):
  `pytest -m contract -q` (kontrak penjaga), `tests/test_route_snapshot.py`
  (daftar rute API vs `tests/snapshots/api_routes.txt`), dan
  `tests/test_contract_inventory.py` (ratchet: modul kontrak terdaftar, penanda
  tidak dilepas, jumlah tes tidak menyusut). Menghapus tes/rute untuk meluluskan
  perubahan akan menggagalkan gate; perbarui snapshot/inventaris hanya dengan
  alasan tertulis di PR.
- Koneksi tenant platform melalui `tenant_pool.py`. Skrip demo lama dengan
  runner mandiri bukan jalur untuk melewati kebijakan platform.
- Gunakan dependency auth/role existing. Chat role user, pengelolaan role admin;
  perubahan kebijakan akses KB/role memerlukan keputusan pengguna yang jelas.
- Core SQL aplikasi memakai parameter asyncpg $1, $2, dan seterusnya.
  SQL hasil AI boleh memiliki literal yang telah diverifikasi. Jangan menyisipkan
  input pengguna langsung melalui f-string/string concatenation.
- Eksekusi tenant baca-saja, batas SQL/baris serta EXPLAIN tetap aktif. Total
  timeout chat berbeda dari statement_timeout; jangan menaikkan timeout database
  production hanya untuk menutupi query buruk.
- Simpan SQL asli pada audit. Visibilitas SQL respons mengikuti kebijakan role
  server, bukan User-Agent. Jangan membocorkan API key, password, token atau .env.
- Bedakan kosong, NULL, transaksi nol, kalender nol, parsial dan terpotong.
  Jangan menjumlahkan AVG/rasio/window/distinct yang belum terbukti aditif.
  KPI/grafik/tabel/Excel harus memiliki metrik dan cakupan yang sama.
- Pengujian tenant mengikuti izin terakhir pengguna. Jangan mengasumsikan
  target remote aman atau mengubah data/indeks/izin production saat verifikasi.

## 4. Runtime dan konfigurasi

- Satu environment: `backend/.venv/Scripts/python.exe`, manifest produksi
  `backend/requirements.txt`, tes `requirements-dev.txt`, lock `constraints.txt`
  (`pip install -r requirements-dev.txt -c constraints.txt`). `.venv-vanna` lama diarsipkan di luar repo.
- `CHAT_REQUEST_TIMEOUT_SECONDS`: budget seluruh permintaan, default 300,
  rentang 1–600 detik. `/chat/runtime-config` terautentikasi memberi budget
  backend dan grace client 30 detik untuk REST/SSE. Timeout membatalkan pekerjaan
  dan menunggu cleanup. Tidak mengirim ulang query otomatis setelah stream putus.
- `kb_tool_enabled` mengatur pendaftaran tool secara tegas. Platform mengirim
  True; False menonaktifkan tool. Enrichment prompt KB tetap independen dan
  sumber runtime harus sesuai tenant/skema efektif. Jangan memakai snapshot POC
  sebagai pengganti KB tenant yang gagal dimuat.
- `VANNA_ANSWER_CHECKS_ENABLED` membedakan pemeriksa makna/bentuk jawaban dari
  pengaman SQL. Default kode true dan `.env.example` mengirim true; nilai efektif
  ada di `backend/.env` (periksa berkas itu sebelum menyimpulkan perilaku lokal).
  Menonaktifkannya menuntut arahan pengguna eksplisit. Read-only, akses, EXPLAIN,
  timeout/baris dan kepemilikan rujukan tetap aktif. Mode off belum membuktikan
  ketepatan data. Rencana konteks native dan temuan ranking/KB ada di
  `docs/RENCANA-KONTEKS-NATIVE-VANNA.md`.
- Jangan menambah dependency tanpa kebutuhan yang terbukti. Optimasi tidak
  boleh menghapus kontrak aktif, bukti hasil, dimensi atau mengubah angka.
- `VANNA_NATIVE_CONTEXT_ENABLED`: default kode false untuk instalasi yang belum
  memiliki migrasi 019, aktif true di lokal. ConversationStore resmi Vanna memakai
  tabel core `vanna_conversation_states`, user/chat ID stabil dan stream per domain.
  Kepemilikan diperiksa pada tiap akses, lease mencegah proses paralel menimpa
  konteks. Klarifikasi tetap aktif saat pemeriksa makna SQL off. Lihat PROGRES §3cm
  untuk bukti serta batas pengujian, termasuk tampilan dua tabel yang belum selesai.
- Migrasi idempotent dengan rollback terpisah. init_db mencatat checksum tiap migrasi: jangan mengubah
  migrasi yang sudah diterapkan, buat migrasi baru. Jangan menjalankan init_db pada setiap startup/cleanup.

## 5. Cara menjalankan lokal (PowerShell)

```powershell
cd "D:/project-kamil/AI-Reporting"
docker compose up -d
cd backend
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Di terminal kedua:

```powershell
cd "D:/project-kamil/AI-Reporting/frontend"
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Docker Desktop harus siap; PostgreSQL tenant lokal harus berjalan. Dependency
dan migrasi hanya dipasang/dijalankan ketika diperlukan oleh perubahan fase.

## 6. Pengujian dan proses kerja

- Buat regresi untuk penyebab yang terbukti, termasuk perilaku yang harus tetap.
  Selama iterasi gunakan tes terkait; sebelum commit fase jalankan suite penuh.
- Backend dari backend/: compileall app poc_vanna, pytest tests/ -q.
- Frontend dari frontend/: npm test, npm run lint, npm run build.
  File frontend baru/diubah tanpa warning lint; warning lama dicatat terpisah.
- Jika menyentuh jawaban data, verifikasi alur aktual dan sumber lokal. HTTP 200
  atau verifier lolos saja bukan bukti ketepatan. Test mock bukan bukti provider hidup.
- Periksa pemilik listener sebelum menghentikan proses, dan validasi path
  absolut sebelum menghapus/memindah direktori Windows. Jangan hapus worktree
  dengan perubahan/artefak belum diamankan. Gunakan operasi Git worktree yang tepat.
- Pertahankan perubahan pengguna. Jangan checkout/reset branch lain, membuat
  commit atau push bila scope pengguna melarang. Bila diizinkan, commit per fase
  logis dengan pesan Indonesia; jangan memalsukan tanggal sejarah pekerjaan.
- Perbarui PROGRES setiap fase: akar masalah, berkas, test/exit code, bukti dan
  batas pengujian. Simpan output/data/screenshot lokal, jangan stage .env,
  environment, output, Playwright atau worktree agent. CI di luar scope fase
  ini mengikuti arahan pengguna, bukan diasumsikan sudah mencakup branch Vanna.
- UI memakai token tema existing, aksesibilitas/fokus jelas dan angka terbaca.
  Panduan .agents/skills adalah pedoman desain; instruksi pengguna didahulukan.
- Prioritas panduan UI (kontrak 3 lapis, agar tidak duplikat/rebutan):
  1. Estetika & standar visual repo ini: `.agents/skills/anti-ai-slop-design`
     dan `.agents/skills/web-design-guidelines` (menang atas aturan generik).
  2. API platform modern, fallback browser, performa: skill
     `modern-web-guidance`.
  3. Aturan generik `antislop` (global): jangan diduplikasi; dipakai hanya
     untuk hal yang belum tercakup di atas. Jangan menambah lapisan
     panduan anti-slop baru.
