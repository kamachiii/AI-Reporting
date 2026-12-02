# Catatan kendala dan pelajaran (untuk AI lain)

> Disusun 2026-12-02 dari pekerjaan 2026-11-27 sampai 2026-12-02: halaman Evaluasi, penyaring narasi,
> jawaban beberapa blok (PROGRES 3fv), temuan anomali (3fw), klarifikasi laba (3fx-3fz), definisi laba (3ga).
> Tujuan: AI berikutnya tidak mengulang kesalahan yang sama. Tiap butir memuat gejala, akar masalah, tindakan,
> dan cara memverifikasi. Cocokkan dengan kode aktif sebelum mengandalkannya; angka dan nama berkas bisa berubah.
> Kebenaran angka dan batas keselamatan tetap mengikuti `AGENTS.md`.

## 0. Sepuluh hal yang paling sering menjebak

1. **Instruksi sistem sangat peka.** Satu paragraf tambahan berisi contoh berformat kode di
   `CONVERSATION_ROUTING_INSTRUCTION` menurunkan golden set dari 33/38 ke 25/38 dan membuat satu kasus gagal 4 dari 4.
   Setiap perubahan teks prompt/tool/KB wajib di-A/B terhadap golden set pada jam yang sama (bagian 6).
2. **Yang dibaca model bukan selalu yang Anda ubah.** Glosarium runtime berasal dari `tenants.knowledge_base`
   (`knowledge_items`), bukan `tenant_vector_kb` atau `global_knowledge_base`. Lihat label `Sumber:` pada prompt.
3. **Proses lama masih melayani port.** Server tanpa `--reload` terus memakai kode lama; hasil uji "gagal" atau
   "tidak berubah" sering berasal dari proses lama. Cek PID dan waktu mulai setelah restart.
4. **UI uji membuka percakapan lama.** Skrip browser yang tidak menekan "Percakapan Baru" membaca jawaban tersimpan
   dari sebelum perbaikan.
5. **Model berganti bentuk SQL antar putaran.** Satu pertanyaan bisa menghasilkan kolom `periode` ("2023-12"),
   `tahun`+`bulan`, atau `bulan` angka. Kode yang mengandalkan satu bentuk akan lolos di satu putaran dan gagal di lain.
6. **Gerbang makna (intent) menolak SQL yang benar.** Banyak penolakan adalah positif palsu pada kalimat, bukan
   kesalahan angka. Jangan menghapus gerbang; persempit, dan pindahkan penjagaan ke tempat yang lebih tepat.
7. **Satu hasil utama adalah asumsi lama.** Jalur satu-hasil memilih otomatis bila hanya ada satu kandidat dan menolak
   bila ada beberapa tanpa pilihan. Jawaban beberapa blok harus melewati `choose_results`.
8. **Jawaban deterministik memotong agen.** Bila kalimat jawaban dapat dibuat dari SQL terverifikasi, model tidak
   dipanggil lagi, sehingga tool tambahan (mis. analisis anomali) tidak pernah sempat dipakai.
9. **Penyaring narasi role non-SQL merusak teks berbahasa teknis**, termasuk pertanyaan klarifikasi.
10. **Gagal teknis provider tampak seperti gagal akurasi.** "LLM call failed", 503, 504 mengotori golden set.

## 1. Kendala proses kerja dan alat

| Gejala | Akar masalah | Tindakan | Verifikasi |
|---|---|---|---|
| Perintah bash dengan banyak tanda kutip berhenti "unexpected EOF" dan tidak menjalankan apa pun | Parser shell menolak heredoc dengan kutip bersarang | Tulis skrip dengan alat Write ke scratchpad, jalankan terpisah | Periksa berkas benar-benar tertulis |
| Regex/teks Python yang ditulis lewat `python - <<EOF` rusak: `\b` menjadi karakter backspace, `\n` menjadi baris baru | Escape diolah dua kali; ditemukan `\x08` di `result_shape_guard.py` | Hindari backslash pada penyuntingan lewat heredoc; pakai Write/Edit, atau `chr(92)` | `grep -c $'\x08' berkas` harus 0 untuk semua berkas ubahan |
| `Edit` gagal "File has not been read" padahal berkas sudah dibaca sebagian | Pembacaan parsial tidak selalu dihitung | Baca ulang lalu edit, atau sunting lewat skrip dengan penanda eksplisit | Edit berhasil dan tes lulus |
| Berkas repo campur LF dan CRLF | Riwayat berkas | Deteksi `\r\n` per berkas sebelum mengganti; tulis ulang dengan `newline=''` | `git diff --stat` tidak menunjukkan seluruh berkas berubah |
| Shell mati (exit 255) saat mematikan server | `Get-CimInstance ... -like '*--port 8001*' \| Stop-Process` ikut cocok dengan baris perintah shell sendiri | Matikan berdasarkan PID dari `Get-NetTCPConnection -LocalPort`, setelah memeriksa `CommandLine`; sertakan proses induk wrapper (`uvicorn` venv, `cmd /c vite`) | Listener lama hilang, listener baru PID berbeda |
| Server tidak memuat kode baru | uvicorn tanpa reload; percobaan restart sebelumnya diam-diam gagal | Hentikan, tunggu, mulai ulang, polling `/health` | Bandingkan PID dan perilaku baru (mis. field respons baru) |
| Uji UI melihat hasil lama | Halaman membuka percakapan tersimpan | Klik "Percakapan Baru" sebelum bertanya; cetak jumlah blok sebelum bertanya | `blok sebelum bertanya: 0` |
| Worktree tanpa `.env` atau `node_modules` | `.env` dan `node_modules` tidak ikut git | Salin `.env` (gitignored); tautkan `node_modules` dengan junction; lepas junction dengan `cmd /c rmdir` (jangan hapus rekursif) | `pytest` jalan; `Test-Path node_modules\.bin` master tetap benar setelah rapi-rapi |
| `npx vitest` memasang paket sendiri | Proyek memakai `node --test`, bukan vitest | `npm test` / `node --test "tests/**/*.test.js"`; impor memakai ekstensi `.js` | Tes lulus tanpa unduhan |
| Perintah panjang dipindah ke latar setelah 10 menit | Batas waktu alat | `nohup` + penantian bersyarat berloop; baca berkas keluaran, jangan polling berlebihan | Berkas log memuat baris ringkasan |
| `pytest` dari worktree gagal di fixture | Pengaturan butuh `.env` | Salin `.env`; jalankan dari `backend/` worktree dengan venv master | 0 error fixture |

## 2. Perangkat diagnosis yang terbukti berguna

- **Tangkap keluaran mentah model tanpa mengubah kode proyek.** Jalankan aplikasi di dalam proses dengan
  `httpx.ASGITransport(app=app)` dan bungkus `openai.resources.chat.completions.AsyncCompletions.create` untuk mencatat
  `tool_calls`, `finish_reason`, token keluaran, dan potongan prompt yang memuat kata tertentu. Ini yang mengungkap
  bahwa model sebenarnya benar pada kasus laba. Skrip contoh ada di scratchpad sesi; tulis ulang bila perlu.
- **Audit sebagai bukti.** `audit_logs.ai_json_filter` memuat `sql_attempts` (gate dan alasan), `stage_timing`
  (`tool_rejections`, `llm_call_trace`), `result_selection`, `summary_validation`. Mulailah dari sini, bukan dari tebakan.
- **A/B dengan `git stash`.** Jalankan pertanyaan yang sama pada kode sebelum dan sesudah perubahan, jam yang sama.
- **Baseline golden set hari itu.** Jalankan juga pada master. Rentang wajar antar putaran sekitar 31-36 dari 38.
- **Baca-saja ke database tenant.** Pakai `_eksekusi_bandingkan` (transaksi readonly, timeout 10 detik) dengan
  `resolve_tenant` dan `get_tenant_pool_manager().get_pool(...)`. Verifikasi SQL acuan dengan `verify_sql` memakai
  **skema efektif role penguji** (`_sc_berperan`), bukan `verifikasi_sql_harapan` (skema tenant penuh menolak view
  yang diizinkan role).
- **Ukur sebelum menyimpulkan.** Ulangi pertanyaan 4-6 kali; perilaku model berubah antar putaran.

## 3. Kendala pada gerbang SQL dan bentuk jawaban

| Gejala | Akar masalah | Tindakan | Catatan |
|---|---|---|---|
| "SQL ditolak verifier" pada SQL yang benar (mis. per bulan, tiap tahun, batal/retur) | Dua lapis verifier tercampur: gerbang keamanan/beban (jangan disentuh) dan pemeriksa makna `intent` (aturan bisnis dan bentuk). Positif palsu ada pada pemeriksa makna | Persempit gerbang tertentu, bukan mematikan semuanya; pertahankan keamanan | PROGRES 3fu: percobaan mati/hidup selisihnya di dalam variasi |
| "masing-masing" dan "lalu bandingkan keduanya" dianggap dimensi pengelompokan | `requested_group_dimensions` mengambil teks bebas setelah `per ...` | Tambah kata penghubung ke `_NON_DIMENSION_WORDS` | Pola ini mungkin masih ada untuk kata lain; uji frasa baru |
| "perbandingannya" tidak terbaca sebagai perbandingan | `_COMPARISON_CUE` memakai batas kata | Perluas dengan `perbandingan(?:nya)?`, `membandingkan` | |
| "Tampilkan data penjualan" menghasilkan 500 baris transaksi | `_RECORD_DETAIL_CUE` sengaja memperlakukannya sebagai daftar | `_record_detail_requested`: bila ada perbandingan antar tahun, frasa itu dibaca sebagai ringkasan | "daftar transaksi", "rincian faktur" tetap daftar |
| Perbandingan dua tahun ditolak bila SQL satu tahun | Gerbang menuntut satu SQL berisi kedua tahun | `_single_year_part`: query yang benar-benar satu tahun sah; kelengkapan diperiksa di `comparison_coverage_error` (saat memilih hasil, pada hasil run_sql, dan di akhir) | **Lubang yang sempat ada:** rentang 2024-2026 dengan kolom berlabel `q2025` yang memfilter 2024 lolos. Syarat ketat: tanpa nama/filter/literal tahun lain selain batas atas eksklusif |
| Pertanyaan perbandingan menghasilkan 502 "belum memilih hasil utama" | Beberapa hasil ada, hanya satu yang boleh dipilih | `choose_results` (`result_id`, `additional_result_ids`, `result_titles`) | Hasil `supporting` tidak bisa dipilih kecuali analisis anomali dipakai |
| Pertanyaan "kenapa X?" tidak boleh menjalankan query | Sengaja diarahkan ke `explain_previous_result`/`diagnose_previous_result` agar tidak mengarang sebab | `minta_telusuri` ("telusuri", "selidiki"): perintah eksplisit boleh memakai query baru | Pelonggaran juga di `vanna_engine` ("Penjelasan hasil belum selesai") |
| Query penelusuran gagal "hasil wajib mengembalikan dimensi 'month'" | Dimensi bulan diwarisi dari konteks dan dituntut pada setiap query | Model mengakali dengan menambah kolom bulan; boros (satu putaran 17 query) | Dibatasi lewat instruksi; belum ada batas keras di tool |
| Estimasi cost melewati budget 100.000 | Filter pada kolom hasil `max()` tidak bisa didorong turun | Pada `vw_detailprofit` pakai `thn`/`bln` (kolom kelompok), bukan `tanggal` | 31-77 detik dan putaran ulang bila salah |
| Jawaban ditandai parsial karena satu query pendukung ditolak | Kegagalan pendukung menurunkan seluruh jawaban (sesuai `AGENTS.md`: jangan menyamarkan kegagalan) | Tidak diubah; instruksikan model agar tidak menjalankan pendukung berat | Tabel utama tetap tampil |

## 4. Kendala pada narasi dan pemeriksa angka

- **Pemeriksa angka (`presenter.angka_melanggar`) buta tanda.** Narasi "-18.224.340.792" ditolak karena nilai data
  negatif. Sekarang peka tanda: minus eksplisit atau kata rugi/minus/negatif/defisit cocok dengan nilai negatif;
  angka polos tidak; minus pada angka yang di data positif ditolak.
- **Tahun pada kalimat jawaban ditolak** bila periode tidak terbukti dari SQL. `_sql_period_years` kini menerima
  `thn/tahun/year = 20xx` (tanpa OR/IN). Tanpa ini pertanyaan berbasis view `thn` selalu jatuh ke teks cadangan.
- **Penyaring narasi role non-SQL** (`narasi_publik.py`) membuang kalimat bernama teknis (`vw_detailprofit`, rumus).
  Untuk klarifikasi ini menghapus pertanyaannya. Perbaikan: instruksi klarifikasi berbahasa bisnis (versi pendek, tanpa
  contoh kode), pilihan klarifikasi ditambahkan ke teks (`_dengan_pilihan`), dan cadangan disesuaikan konteks
  (tanpa kata "tabel" bila tidak ada tabel). `pending_clarification` dan opsi masih membawa nama teknis; belum disaring.
- **Pilihan klarifikasi** (PROGRES 3gb): router mengirim `clarification_options` dan melepas daftar bernomor dari teks;
  UI menampilkannya sebagai tombol pada pesan terakhir. Akhiran daftar di `_dengan_pilihan` harus tetap sama dengan
  `pilihan_klarifikasi.akhiran_daftar`, kalau tidak daftar tampil dobel.
- **Teks cadangan boilerplate** ("Query final lolos verifier...", "Hasil yang dipilih tersedia pada tabel") disembunyikan
  di UI blok oleh `ringkasanBermakna`; jangan menampilkannya sebagai narasi.

## 5. Kendala data dan definisi bisnis

- **Laba unit.** KB menandai dua definisi sebagai belum disahkan dan menyuruh bertanya. Keputusan sementara
  (2026-12-02, atas delegasi pengguna, **belum disahkan pemilik**): `SUM(labaunit)+SUM(totalretur)` dari `vw_detailprofit`.
  Bukti: sama dengan laba penjualan valid pada 11 dari 12 tahun; 1 dari 13.094 unit tanpa harga pokok; aksesori 0 pada
  2025 sehingga dua definisi bersamaan. Rincian di `docs/METRIK-RESMI.md`; rollback di
  `backend/sql/rollback_definisi_laba.json`; skrip `backend/scripts/tetapkan_definisi_laba.py` (dry-run bawaan).
- **Data uji sintetis.** Laba 2021-2025 negatif (harga pokok rata-rata Rp 175,9 juta > harga jual DPP rata-rata
  Rp 165,0 juta). Jangan menganggap itu galat. `vw_detailprofit` mengembalikan 411 baris untuk 350 unit (baris nol dari
  gabungan), tetapi jumlahnya cocok.
- **`vw_detailprofit`**: `tanggal` = `max()`; `thn`/`bln` kolom kelompok; retur lewat `totalretur` (jangan memakai
  `labaunit` saja pada tahun berretur).
- **Audit lokal didominasi pertanyaan uji/regresi buatan sendiri.** Jangan menyimpulkan sebaran pertanyaan pengguna
  dari situ (pengukuran cakupan katalog metrik 66% hanya perkiraan kasar).
- **Eval case** adalah data, bukan kode: `eval_cases` tidak punya kolom `branch_code`; mengubah ekspektasi kasus untuk
  meluluskan perubahan harus berupa keputusan tertulis (kasus 52 diubah dari klarifikasi ke data, dicatat di 3ga).
- **Baris KB vektor tidak otomatis di-embed ulang** setelah `content` diubah; pencarian semantik memakai embedding lama.

## 6. Kendala pada perilaku model

- **Model: Bynara `deepseek-v4.1-flash`** (konfigurasi global). Murah tetapi bervariasi. Klaim "berfungsi" wajib diuji
  beberapa putaran. Tidak ada konfigurasi Claude di `ai_configs` dan tidak ada kunci Anthropic di `.env`
  (pengukuran ulang dengan Claude ditunda).
- **Panggilan tool dipaksa** (`tool_choice: required` sebelum ada hasil terverifikasi), sehingga model memilih salah satu
  tool walau ragu; klarifikasi menjadi jalan keluarnya.
- **Model menyalin field yang salah** (`dugaan` pada kind clarification) bila skema memuatnya; field itu kini dibuang,
  bukan ditolak (`conversation_fields_to_ignore`).
- **Model menjalankan query penelusuran berlebihan** dan melabelinya `supporting`; hasilnya tidak tampil kecuali
  analisis anomali dipakai (maksimal 3 hasil penelusuran ikut tampil otomatis).
- **Kegagalan provider** ("LLM call failed", 502/503/504) menurunkan golden set tanpa kaitan dengan kode. Putaran
  28/38 berisi tiga kegagalan seperti itu dan dibuang sebagai pembanding.
- **A/B instruksi:** versi pertama paragraf klarifikasi memuat contoh kode (`'vw_detailprofit'`, `'hjdpp - hpdpp'`)
  dan merusak pemilihan hasil (golden 25/38; kasus pembelian 0/4 vs 3/3 tanpa paragraf). Versi pendek tanpa contoh aman.
- **Leksikon sempit** (`ingin_analisis`, `minta_telusuri`) hanya mengatur jalur, bukan kebenaran. Parafrase di luar
  daftar tetap mendapat catatan proaktif untuk deret waktu.

## 7. Kendala frontend

- `AssistantAnswerCard.jsx` monolitik (satu jawaban atau tab per domain). Jangan menumpuk kartu itu untuk beberapa
  blok; komponen blok sendiri ada di `frontend/src/components/User/blok/`.
- Pemilihan blok: `blokDariJawaban` memetakan `blocks` (hasil, perbandingan, temuan, dugaan) dan jawaban multi-domain
  lama (tab) ke tampilan yang sama. `punyaBlok` mensyaratkan `columns`/`rows` untuk blok data dan `items` untuk
  `finding`/`hypothesis`.
- Tailwind v4: pakai container query (`@container`, `@2xl:`) untuk tata letak per lebar blok, bukan breakpoint layar.
- Modal admin: `ModalFrame` wajib selalu terpasang dengan prop `open` (penjaga `tests/animasiModal.test.js`);
  `max-w-full` bawaannya bentrok dengan `panelClassName`.
- Tabel perbandingan: sel uang diberi `whitespace-nowrap`; tanpa itu "Rp 13,57 M" terpecah tiga baris.
- Lint: 4 peringatan lama di berkas admin (`react-hooks/set-state-in-effect`); berkas baru harus 0 peringatan.
- Ekspor Excel blok memakai mekanisme tab (`tab_id` = id blok) pada snapshot tersimpan; tanpa `query_id` ekspor jatuh ke
  data kiriman klien.

## 8. Penjaga kontrak dan proses merge

- Tiga gerbang: `pytest -m contract -q`, `tests/test_route_snapshot.py`, `tests/test_contract_inventory.py`.
  Modul kontrak baru harus didaftarkan secara sadar (`CONTRACT_INVENTORY_UPDATE=1`) dengan alasan tertulis. Menandai
  fungsi tunggal dengan `@pytest.mark.contract` memicu "modul belum terdaftar"; pakai `pytestmark` tingkat modul.
- Tes lama yang mengunci perilaku lama boleh diubah hanya bila keputusan perilaku memang berubah dan alasannya tertulis
  di PROGRES (dua tes gerbang satu-tahun diubah menjadi pernyataan kelengkapan; instruksi klarifikasi mengganti tes
  yang menegaskan contoh kode). Jangan menghapus tes agar lulus.
- Rapikan worktree: matikan server milik sendiri (periksa pemilik listener), lepas junction, `git worktree remove`,
  hapus cabang, lalu verifikasi gerbang di master. Hapus salinan dokumen tak terlacak di master sebelum merge agar
  tidak bentrok.

## 9. Yang belum selesai atau tidak pasti

- Definisi laba unit belum disahkan pemilik bisnis; berlaku TST_01/TST_02 saja.
- `pending_clarification` (internal) memuat nama teknis; untuk role non-SQL pilihan bernama teknis tidak jadi tombol.
- Tindak lanjut yang merujuk blok tertentu ("rincikan yang 2024 saja") belum didukung; konteks hasil sebelumnya hanya
  melihat hasil pertama. Perbandingan otomatis hanya untuk tepat dua hasil.
- Golden set belum punya kasus beberapa blok atau analisis; bukti berasal dari uji API/UI dan tes unit.
- Batas jumlah query penelusuran belum keras di tool; data parsial (bulan terakhir belum lengkap) belum dikenali dan
  dapat tampil sebagai "penurunan".
- Pengukuran ulang dengan Claude ditunda (belum ada token). Satu model, satu dataset lokal pada seluruh bukti di atas.
- Belum ada commit yang di-push; CI belum dipastikan mencakup branch ini.
