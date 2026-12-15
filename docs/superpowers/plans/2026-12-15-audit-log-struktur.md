# Struktur ulang `audit_logs` (Fase B) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Memberi `audit_logs` kolom kepala nyata, tabel anak `audit_llm_panggilan` / `audit_sql_percobaan`, dan `audit_tindakan_admin`, lalu membuang kolom turunan migrasi 055/056, dalam tiga tahap yang masing-masing bisa berhenti.

**Architecture:** Pola perluas-lalu-rapatkan. B1 (migrasi 057) dan B2 (059) hanya menambah struktur NULL/baru yang kompatibel dengan kode lama; data lama diisi skrip Python idempoten yang memakai pengurai yang sama dengan `tulis_audit`; B3 (060) memasang NOT NULL/CHECK dan membuang kolom turunan setelah penjaga lolos. Satu modul murni `audit_struktur.py` memuat semua aturan turunan (kelas, hasil, aksi, baris anak) agar penulisan, backfill, dan tes memakai kode yang sama.

**Tech Stack:** FastAPI, asyncpg, PostgreSQL 15 (core DB, `pg_trgm` tersedia), pytest, React/Vite (hanya penyandian id baris fan-out).

**Spec:** `docs/superpowers/specs/2026-12-15-audit-log-struktur-design.md`

## Global Constraints

- Semua balasan, pesan commit, dan dokumen berbahasa Indonesia. Commit atas nama pengguna, **tanpa** baris atribusi (Co-Authored-By dan sejenisnya). Jangan push.
- Migrasi: berkas baru `backend/sql/migrations/NNN_nama.sql` + `NNN_nama_rollback.sql`; jangan ubah migrasi yang sudah jalan (055/056 tetap utuh). Nomor: 057, 059, 060.
- SQL aplikasi memakai parameter asyncpg (`$1`, `$2`), bukan f-string dari input pengguna; teks SQL dinamis hanya dari konstanta/whitelist dan terdaftar di `tests/test_sql_router_integrasi.py` (`DINAMIS_TERUJI`, docstring).
- Jangan menerapkan migrasi atau menjalankan backfill ke database dev nyata; pemilik yang menjalankannya (`init_db.py`, `scripts/isi_audit_log.py`). Uji integrasi memasang migrasi di transaksi yang di-rollback (pola `_pasang_055/_pasang_056`).
- Data tenant tidak disentuh; semua yang diubah ada di core DB. Tidak ada tes yang dihapus untuk meluluskan gate; tes disesuaikan.
- `tests/test_kesehatan_kode.py`: modul baru <= 800 baris, tidak menambah `except Exception` (tangkap `asyncpg.PostgresError`/`ValueError` spesifik), tidak ada perbandingan engine literal.
- File repo CRLF; sunting lewat alat yang menjaga akhir baris. Peringatan git "LF will be replaced by CRLF" tidak berbahaya.
- Pola penggabungan per tahap: commit migrasi saja -> `master` -> **pemilik menerapkan migrasi dan backfill** -> verifikasi baca-saja -> baru commit kode ke `master`. Gerbang pemilik ditandai **[GERBANG PEMILIK]**; berhenti dan lapor di sana.
- Hasil kueri tab dan dashboard harus identik dengan sebelumnya, kecuali baris fan-out baru (spec 5.7).
- Nilai literal: kelas `pengguna|uji|admin`; hasil `success|partial|error|rejected|other`; hasil SQL `lolos|ditolak_gerbang|gagal_eksekusi`.

## Review Focus

Input/kondisi yang tidak disebut tugas mana pun secara eksplisit tetapi paling mungkin menggigit (tes pinnya ada di tugas pemilik kodenya):

1. Log dengan `ai_json_filter` NULL, bukan objek, atau `sql_attempts`/`llm_call_trace` bukan larik atau berisi elemen bukan objek: kepala terisi, nol baris anak, tanpa galat (Task 1, 7).
2. Log `user_id` NULL (2.326 baris nyata) dan `branch_code = ''` (log admin): tab dan dashboard tetap menampilkan, JOIN pengguna harus LEFT (Task 5, 10).
3. `llm_per_call_usage` tidak selaras panjangnya dengan `llm_call_trace`: token semua NULL, bukan bergeser (Task 7).
4. Dua permintaan menulis log bersamaan: id kepala yang dipakai baris anak milik log itu sendiri, tidak pernah log lain (Task 3).
5. `category` bukan string (angka, bool, objek) atau status `partial` lewat `failure.code`/`trace.failure.code`: `kategori`/`hasil` Python sama dengan ekspresi SQL lama (Task 1).

---

## Tahap B1: kolom kepala + detail admin

### Task 1: Modul murni `audit_struktur` (kepala dan aksi admin)

**Files:**
- Create: `backend/app/services/audit_struktur.py`
- Create: `backend/tests/test_audit_struktur.py`
- Modify: `backend/tests/test_sql_router_integrasi.py` (tes kesetaraan kepala vs ekspresi SQL lama)

**Interfaces:**
- Produces:
  - `def teks_jsonb(nilai) -> str | None` — meniru operator `->>`: `None`->`None`, `str` apa adanya, `bool`->`'true'|'false'`, angka dan dict/list -> `json.dumps(nilai, ensure_ascii=False)`.
  - `def kategori_log(ai_json) -> str` — `COALESCE(json['category'], json['mode'], 'data_query')` memakai `teks_jsonb`; `ai_json` bukan dict -> `'data_query'`.
  - `def hasil_log(status, ai_json) -> str` — membungkus `audit_reporting.audit_result_status`; tidak menduplikasi aturan.
  - `@dataclass(frozen=True) class Kepala: kategori: str; kelas: str; provider: str | None; model: str | None; jalur_jawaban: str | None; hasil: str`
  - `def kepala_dari_log(*, ai_json, status) -> Kepala` — `kelas = audit_kelas.kelas_log(kategori)`; provider/model/jalur dari `teks_jsonb(ai_json.get(...))`, string kosong -> `None`.
  - `def tindakan_admin(*, ai_json, prompt_text, kategori) -> tuple[str, str | None]` — `(aksi, objek)`; `aksi` = `ai_json['aksi']` bila string tak kosong, selain itu `kategori`; `objek = audit_log_admin.objek_dari(prompt_text)`.
- Consumes: `audit_kelas.kelas_log`, `audit_reporting.audit_result_status`, `audit_log_admin.objek_dari`.

- [ ] **Step 1: Tes gagal** di `tests/test_audit_struktur.py`: `test_kategori_category_lalu_mode_lalu_bawaan`, `test_kategori_bukan_string_meniru_operator_teks` (angka `5`->`'5'`, `True`->`'true'`, `None` melanjutkan ke `mode`), `test_ai_json_bukan_dict_bawaan_data_query`, `test_kelas_admin_uji_pengguna`, `test_hasil_partial_dari_status_dan_failure_code` (status `partial`; `failure.code='partial_result'`; `trace.failure.code='partial_result'`), `test_hasil_error_rejected_other`, `test_aksi_dari_json_atau_kategori`, `test_objek_dari_prompt`.
- [ ] **Step 2: Jalankan** `.venv/Scripts/python.exe -m pytest tests/test_audit_struktur.py -q -p no:cacheprovider`; harapan: gagal (modul belum ada).
- [ ] **Step 3: Implementasi** modul sesuai Interfaces (fungsi murni, tanpa I/O).
- [ ] **Step 4: Tes kesetaraan integrasi** `test_kepala_python_sama_dengan_ekspresi_sql_lama` (`@pytest.mark.integration`): di transaksi yang di-rollback, semai ~30 JSON ganjil (NULL, `[]`, `"teks"`, `category` angka/bool/objek/kosong, `mode` saja, `failure.code` partial, `trace.failure.code`), lalu bandingkan `kategori_log`, `kelas_log`, dan `hasil_log` Python dengan `ekspresi_kategori_sql` (versi `COALESCE(...)` lama), `ekspresi_kelas_sql` lama, dan `RESULT_STATE_SQL` untuk setiap baris; dan atas seluruh log nyata (baca-saja). Harapan: identik.
- [ ] **Step 5: Jalankan** kedua berkas tes; harapan: lulus. Commit: `Audit: modul audit_struktur menurunkan kelas, hasil, dan aksi dari satu aturan`.

### Task 2: Migrasi 057 (perluas kepala + tindakan admin)

**Files:**
- Create: `backend/sql/migrations/057_audit_kepala_tindakan_admin.sql`, `057_audit_kepala_tindakan_admin_rollback.sql`
- Create: `backend/tests/test_migrasi_057_kepala_audit.py`
- Modify: `backend/sql/migrations/README.md` (baris tabel 057)

**Interfaces:** Produces kolom `audit_logs.kategori|kelas|provider|model|jalur_jawaban|hasil` (text, NULL, tanpa default, tanpa CHECK); tabel `audit_tindakan_admin(audit_id int PRIMARY KEY REFERENCES audit_logs(id) ON DELETE CASCADE, aksi text NOT NULL, objek text)`; indeks `audit_logs(kelas, created_at DESC)`, `audit_logs(kategori, created_at DESC)`, `audit_logs(provider) WHERE provider IS NOT NULL`, `audit_tindakan_admin(aksi)`. Rollback membuang semuanya.

- [ ] **Step 1: Tes gagal** (`@pytest.mark.integration`, pola `test_migrasi_056_jumlah_baris_log.py`): `test_057_menambah_kolom_null_dan_tabel`, `test_057_tidak_menulis_ulang_data_lama` (jumlah baris dan isi kolom lama tak berubah), `test_rollback_057_membuang_semuanya`, `test_siklus_naik_turun_naik`.
- [ ] **Step 2: Tulis migrasi + rollback.** Kolom hanya `ADD COLUMN` tanpa default (tidak menulis ulang tabel).
- [ ] **Step 3: Jalankan** tes migrasi dan `scripts/uji_siklus_migrasi.py` (DB sekali pakai lokal); harapan: lulus.
- [ ] **Step 4: Commit hanya migrasi + tes + README**: `Audit: migrasi 057 menambah kolom kepala dan tabel tindakan admin`. Gabung ke `master` (fast-forward dari cabang kerja bila hanya berisi commit ini, atau cherry-pick).
- [ ] **Step 5: [GERBANG PEMILIK]** Minta pemilik menjalankan `cd backend; .venv/Scripts/python.exe init_db.py` (backup terverifikasi otomatis), lalu verifikasi baca-saja: kolom dan tabel ada, 0 baris terisi. Lanjutkan hanya setelah pemilik konfirmasi.

### Task 3: `tulis_audit` menulis kolom kepala, `RETURNING` di semua jalur, `tandai_log_uji`

**Files:**
- Modify: `backend/app/services/chat_pipeline.py` (`tulis_audit`), `backend/app/services/eval_runner.py` (ganti `UPDATE` di sekitar baris 344)
- Create: `backend/app/services/audit_tulis.py` (`tulis_turunan`, `tandai_log_uji`)
- Test: `backend/tests/test_audit_tulis.py`; sesuaikan tes yang memakai kolam tiruan (`test_admin_audit*.py`, `test_audit_log_investigation.py`, dll.) bila kontrak `execute`/`fetchval` berubah

**Interfaces:**
- Consumes: `audit_struktur.kepala_dari_log`, `audit_struktur.tindakan_admin`.
- Produces:
  - `async def tulis_turunan(conn, audit_id: int, *, ai_json, prompt_text, kepala: Kepala) -> None` — untuk `kepala.kelas == 'admin'` menyisipkan `audit_tindakan_admin(audit_id, aksi, objek)` (`ON CONFLICT (audit_id) DO NOTHING`). (Tahap B2 menambah baris anak di fungsi yang sama.)
  - `async def tandai_log_uji(conn, *, audit_id: int, user_id: int, branch_code: str, case_id: int, tester_user_id: int) -> None` — satu `UPDATE` yang menggabung JSON `{"category":"golden_set_eval","evaluation":{...}}` (isi sama seperti sekarang) dan menetapkan `kategori='golden_set_eval'`, `kelas='uji'`, `hasil` tak berubah; WHERE tetap `id, user_id, branch_code`.
  - `tulis_audit(...)` tetap bertanda tangan sama; INSERT kini menyertakan `kategori, kelas, provider, model, jalur_jawaban, hasil`.

- [ ] **Step 1: Tes gagal:** `test_tulis_audit_mengisi_kolom_kepala` (kolam tiruan merekam argumen INSERT), `test_semua_jalur_memakai_returning` (jalur sukses tidak lagi membaca ulang `ORDER BY id DESC LIMIT 1`), `test_log_admin_menulis_tindakan_admin`, `test_kegagalan_tulis_turunan_tidak_menggagalkan_kepala` (savepoint dibatalkan, id tetap dikembalikan, peringatan dicatat), `test_tandai_log_uji_menyelaraskan_kolom_dan_json`; integrasi `test_dua_penulisan_bersamaan_mendapat_id_masing_masing` (dua `asyncio.gather` `tulis_audit`, tiap `audit_tindakan_admin`/baris terikat ke id log sendiri).
- [ ] **Step 2: Jalankan; harapan gagal.**
- [ ] **Step 3: Implementasi.** Bila `core_pool` punya `acquire` (asyncpg Pool asli): `async with core_pool.acquire() as conn, conn.transaction():` INSERT `... RETURNING id`, lalu `tulis_turunan` di savepoint (`async with conn.transaction():` dalam `try/except asyncpg.PostgresError` -> `logger.warning`). Kolam tiruan tanpa `acquire` mempertahankan jalur `execute`/`fetchval` lama dan melewati penulisan turunan. Pertahankan penambahan `database_source`, `katalog_runtime`, `jalur_jawaban`, dan `record_admin_error_incident` apa adanya.
- [ ] **Step 4: Jalankan** `tests/test_audit_tulis.py`, `test_admin_audit*.py`, `test_audit_log_*.py`, `test_eval_*`; harapan: lulus. Commit: `Audit: tulis_audit mengisi kolom kepala dan tindakan admin dalam satu transaksi, id lewat RETURNING`.

### Task 4: Skrip backfill kepala dan tindakan admin

**Files:**
- Create: `backend/scripts/isi_audit_log.py`
- Test: `backend/tests/test_isi_audit_log.py`

**Interfaces:**
- Produces: `async def isi_kepala(conn, *, ukuran: int = 500) -> int` — memproses `audit_logs` dengan `kategori IS NULL` (atau `kelas`/`hasil` NULL) per kelompok `ukuran` urut id, transaksi per kelompok, mengisi kolom kepala memakai `kepala_dari_log` dan `audit_tindakan_admin` untuk kelas admin (`ON CONFLICT DO NOTHING`); mengembalikan jumlah log terisi. `async def laporan_sisa(conn) -> dict[str, int]` — `{"kepala_kosong": n, ...}`. CLI: `python scripts/isi_audit_log.py [--ukuran N]` mencetak jumlah terisi dan sisa; kode keluar 0 hanya bila sisa 0. Tahap B2 menambah `isi_anak` ke berkas yang sama.

- [ ] **Step 1: Tes gagal** (integrasi, transaksi di-rollback, 057 dipasang): `test_isi_kepala_mengisi_semua_baris_dan_idempoten` (jalankan dua kali: kedua kali tidak mengubah; kedua mengembalikan 0), `test_isi_kepala_sama_dengan_ekspresi_lama_pada_data_nyata`, `test_isi_admin_membuat_tindakan_admin_dengan_aksi_cadangan_kategori`, `test_laporan_sisa_nol_setelah_isi`.
- [ ] **Step 2: Jalankan; harapan gagal.**
- [ ] **Step 3: Implementasi.** Koneksi dari `settings` core seperti skrip lain; hanya menulis kolom kepala dan tabel `audit_tindakan_admin`; tidak menyentuh data tenant.
- [ ] **Step 4: Jalankan tes; harapan lulus.** Commit: `Audit: skrip isi_audit_log mengisi kolom kepala dan tindakan admin untuk log lama`.

### Task 5: Pembaca B1 membaca kolom nyata

**Files:**
- Modify: `backend/app/services/audit_kelas.py` (`ekspresi_kategori_sql` -> `{alias}.kategori`, `ekspresi_kelas_sql` -> `{alias}.kelas`; `klausa_sumber` memakai `{alias}.kelas`), `audit_log_data.py` (opsi `provider`/`kategori` dari `SELECT DISTINCT` kolom nyata, urut/filter), `audit_log_admin.py` (`FROM audit_tindakan_admin ta JOIN audit_logs al`, `aksi = ta.aksi`, `objek = ta.objek`), `audit_reporting.py` (`result_state_sql(alias)` -> kolom `hasil`, tanpa `CASE` JSON), `admin_dashboard.py`, `dashboard_banding.py` (`is_admin` = `kelas = 'admin'`)
- Test: `test_audit_kelas.py`, `test_audit_log_admin.py`, `test_audit_logs_sort.py`, `test_audit_log_investigation.py`, `test_admin_dashboard*.py`, `test_sql_router_integrasi.py`

**Interfaces:** nama fungsi publik tidak berubah (`ekspresi_kelas_sql(alias)`, `result_state_sql(alias)`, `cari_log`, `cari_admin`); hanya teks SQL. Kolom `kategori_log` tidak lagi dibaca oleh kode ini.

- [ ] **Step 1: Sesuaikan tes ke kolom baru** (assert teks SQL memuat `al.kelas`/`al.hasil`), tambahkan integrasi `test_tab_aktivitas_dan_admin_identik_dengan_kueri_lama` (semua kombinasi sumber x urutan x halaman pada data nyata + 057 terpasang + backfill dijalankan di transaksi, bandingkan dengan SQL lama berbasis JSON) dan `test_dashboard_angka_identik` (rentang periode sama; total, sukses, partial, error, rejected, other, admin_actions, latensi).
- [ ] **Step 2: Jalankan; harapan gagal** (SQL masih lama).
- [ ] **Step 3: Ubah pembaca.** Daftar opsi `kategori` dan `provider` tidak boleh lagi membuka JSON. Pertahankan `LEFT JOIN users` (log `user_id` NULL harus tetap tampil). Perbarui `DINAMIS_TERUJI`/docstring bila jumlah SQL dinamis berubah.
- [ ] **Step 4: Jalankan** seluruh tes terkait + `tests/test_kesehatan_kode.py`; harapan lulus. Commit: `Audit: tab Aktivitas, Tindakan Admin, dan dashboard membaca kolom kepala nyata`.

### Task 6: Penutup B1 dan gerbang penggabungan kode

**Files:** Modify `backend/README.md` (kebijakan backfill), spec (status B1).

- [ ] **Step 1: Jalankan seluruh suite** `.venv/Scripts/python.exe -m pytest tests/ -q -p no:cacheprovider`, gate CI (`-m contract`, `tests/test_route_snapshot.py`, `tests/test_contract_inventory.py`); harapan: semua lulus.
- [ ] **Step 2: [GERBANG PEMILIK]** Minta pemilik menjalankan `.venv/Scripts/python.exe scripts/isi_audit_log.py`; harapan: sisa 0, kode keluar 0. Verifikasi baca-saja: 0 baris `kategori/kelas/hasil` NULL; hitungan per kelas sama dengan sebelumnya (admin ~8.9 ribu, dst.).
- [ ] **Step 3: Verifikasi di browser** (backend worktree di port lain, bukan port 8000 milik pemilik): empat tab Log dan dashboard menampilkan angka sama seperti sebelum B1; tanpa galat konsol. Gabung kode ke `master` (commit Task 1, 3, 4, 5).

---

## Tahap B2: tabel anak LLM dan SQL

### Task 7: Pengurai baris anak (termasuk fan-out)

**Files:**
- Modify: `backend/app/services/audit_struktur.py`
- Test: `backend/tests/test_audit_struktur_anak.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class BarisLlm: tab: str; indeks: int; fase: str | None; hasil: str | None; provider_model: str | None; durasi_ms: float | None; token_prompt/token_completion/token_cached/token_total: int | None; elemen: dict`
  - `@dataclass(frozen=True) class BarisSql: tab: str; indeks: int; sql: str | None; final_sql: str | None; gate: str | None; hasil: str; alasan: str | None; meta: bool; duplikat: bool; tunggal: bool; elemen: dict`
  - `def baris_llm(ai_json) -> list[BarisLlm]` — larik tingkat log `stage_timing.llm_call_trace` (`tab=''`) lalu, untuk tiap `tab_stage_timing[tab].llm_call_trace`, baris `tab=tab`. Hanya elemen bertipe objek; `indeks` = posisi di larik asli (0-based, termasuk elemen non-objek yang dilewati, sama seperti `ord - 1` sekarang). Token dipasang hanya bila `llm_per_call_usage` (larik) sama panjang dengan `llm_call_trace`; selain itu semua token `None`. Angka non-numerik/bool/NaN/inf -> `None` (aturan `audit_log_turunan.angka`).
  - `def baris_sql(*, ai_json, generated_sql, status) -> list[BarisSql]` — `sql_attempts` tingkat log (`tab=''`) dan `tab_sql_attempts[tab]` (dict tab -> larik); `hasil` per elemen = `audit_log_turunan.hasil_sql(elem)`; bila larik tingkat log kosong/bukan larik dan `generated_sql` tak kosong setelah `strip`, satu baris `tunggal=True`, `indeks=0`, `tab=''`, `hasil=hasil_tunggal(status)`.
- Consumes: `audit_log_turunan.hasil_sql`, `hasil_tunggal`, `angka`, `teks`.

- [ ] **Step 1: Baca bentuk fan-out nyata** (baca-saja): `app/services/vanna_engine.py` sekitar baris 1090-1100 dan 1869, serta satu log nyata ber-`tab_sql_attempts` di DB lokal; catat bentuk `tab_stage_timing[tab]` (apakah memuat `llm_call_trace`). Bila `llm_call_trace` tidak ada di tab, `baris_llm` tidak menghasilkan baris tab (catat di spec).
- [ ] **Step 2: Tes gagal:** `test_elemen_non_objek_dilewati_tetapi_indeks_mengikuti_posisi`, `test_json_bukan_larik_menghasilkan_nol_baris`, `test_ai_json_none`, `test_token_hanya_bila_usage_selaras`, `test_token_non_numerik_menjadi_none`, `test_hasil_sql_dari_elemen`, `test_baris_tunggal_dari_generated_sql_bila_tanpa_attempts`, `test_generated_sql_kosong_tanpa_baris`, `test_fanout_menghasilkan_baris_bertab_dan_indeks_per_tab`, `test_log_dengan_attempts_tingkat_log_dan_fanout_menghasilkan_keduanya`.
- [ ] **Step 3: Implementasi; jalankan; harapan lulus.** Integrasi `test_baris_python_sama_dengan_kueri_tab_lama` (log nyata tanpa kunci `tab_*`): hitungan, `indeks`, `hasil`, `gate`, token cocok dengan `cari_llm`/`cari_sql` lama di data nyata. Commit: `Audit: pengurai baris anak LLM dan SQL termasuk fan-out`.

### Task 8: Migrasi 059 (tabel anak)

**Files:**
- Create: `backend/sql/migrations/059_audit_tabel_anak.sql`, `059_audit_tabel_anak_rollback.sql`, `backend/tests/test_migrasi_059_tabel_anak.py`
- Modify: `backend/sql/migrations/README.md`

**Interfaces:** Produces
- `audit_llm_panggilan(audit_id int NOT NULL REFERENCES audit_logs(id) ON DELETE CASCADE, tab text NOT NULL DEFAULT '', indeks int NOT NULL, fase text, hasil text, provider_model text, durasi_ms numeric, token_prompt bigint, token_completion bigint, token_cached bigint, token_total bigint, elemen jsonb NOT NULL, PRIMARY KEY (audit_id, tab, indeks))` + indeks `(fase)`, `(hasil)`, `(durasi_ms)`, GIN trigram `provider_model`.
- `audit_sql_percobaan(audit_id, tab, indeks` sama`, sql text, final_sql text, gate text, hasil text NOT NULL, alasan text, meta boolean NOT NULL DEFAULT false, duplikat boolean NOT NULL DEFAULT false, tunggal boolean NOT NULL DEFAULT false, elemen jsonb NOT NULL, PRIMARY KEY (audit_id, tab, indeks))` + indeks `(hasil)`, `(gate)`, GIN trigram `sql` (`CREATE EXTENSION IF NOT EXISTS pg_trgm`; rollback tidak membuang ekstensi).

- [ ] **Step 1: Tes gagal** (pola Task 2): kolom/tipe/PK/FK-cascade, `test_cascade_menghapus_anak_saat_log_dihapus`, rollback, siklus naik-turun-naik.
- [ ] **Step 2: Tulis migrasi + rollback; jalankan tes dan `scripts/uji_siklus_migrasi.py`; harapan lulus.**
- [ ] **Step 3: Commit hanya migrasi + tes + README** (`Audit: migrasi 059 membuat tabel anak panggilan LLM dan percobaan SQL`), gabung ke `master`.
- [ ] **Step 4: [GERBANG PEMILIK]** Pemilik menjalankan `init_db.py`; verifikasi baca-saja tabel ada dan kosong.

### Task 9: Penulisan baris anak + backfill anak

**Files:**
- Modify: `backend/app/services/audit_tulis.py` (`tulis_turunan` menulis anak), `backend/scripts/isi_audit_log.py`
- Test: `backend/tests/test_audit_tulis.py`, `backend/tests/test_isi_audit_log.py`

**Interfaces:**
- `tulis_turunan(conn, audit_id, *, ai_json, prompt_text, kepala, generated_sql, status)` (tambah dua kata kunci; pemanggil di `tulis_audit` memberi nilai yang sama dengan yang ditulis ke kepala) menyisipkan `baris_llm(...)`/`baris_sql(...)` dengan `executemany`.
- `async def isi_anak(conn, *, ukuran: int = 500) -> int` — untuk log yang JSON-nya menghasilkan baris tetapi tabel anak belum memuat set baris yang sama (bandingkan hitungan per `(audit_id, tab)`), hapus baris anak log itu lalu sisipkan ulang dari pengurai (idempoten); `laporan_sisa` menambah `anak_kurang`.

- [ ] **Step 1: Tes gagal:** `test_tulis_audit_menulis_baris_anak_llm_dan_sql`, `test_anak_gagal_tidak_menggagalkan_kepala_dan_terdeteksi_isi_anak`, `test_isi_anak_idempoten`, `test_isi_anak_mengisi_ulang_log_yang_anaknya_hilang`, integrasi `test_anak_backfill_sama_dengan_jumlah_baris_056` (`SUM` per log sama dengan `jumlah_baris_llm`/`jumlah_baris_sql` untuk log tanpa `tab_*`).
- [ ] **Step 2: Jalankan; harapan gagal. Step 3: Implementasi; jalankan; harapan lulus.** Commit: `Audit: tulis_audit dan skrip isi menulis baris anak LLM dan SQL`.

### Task 10: Tab LLM dan SQL membaca tabel anak

**Files:**
- Modify: `backend/app/services/audit_log_turunan.py` (tulis ulang `cari_llm`/`cari_sql`; hapus `larik_aman`, `larik_sekali`, `jalur_cepat`, `_kandidat`, `_total_cepat`, `USAGE_SELARAS_SQL`, CASE `HASIL_*_SQL`; pertahankan `FASE_VALID`, `HASIL_VALID`, `GERBANG_VALID`, `HASIL_SQL_VALID`, `hasil_sql`, `hasil_tunggal`, `angka`, `teks`, `json_aman`), `backend/app/routers/admin/audit_logs_turunan.py` (hanya bila skema respons berubah), `frontend/src/components/Admin/audit/LlmLogTab.jsx`, `SqlLogTab.jsx` (id baris fan-out)
- Test: `test_audit_log_llm.py`, `test_audit_log_sql.py`, `test_sql_router_integrasi.py` (inventaris SQL dinamis), `frontend` tes terkait

**Interfaces:** `cari_llm(...)`/`cari_sql(...)` mempertahankan tanda tangan dan bentuk respons; ditambah field `tab` (string, `''` bila tidak fan-out) pada tiap baris. Id baris: `f"{log_id}:{indeks}"` bila `tab == ''`, selain itu `f"{log_id}:{quote(tab, safe='')}:{indeks}"`. Filter fase/hasil/gerbang/provider/`q` menjadi kondisi biasa pada kolom tabel anak (provider/`q` memakai `ILIKE` dengan `escape_like`); urutan `created_at` dan `durasi` memakai kolom; total = `COUNT(*)` tanpa jalur cepat/penuh. `JOIN audit_logs al ON al.id = a.audit_id LEFT JOIN users u`.

- [ ] **Step 1: Sesuaikan tes ke kueri baru** dan tambah `test_baris_fanout_tampil_dengan_tab_dan_id_bersandi`, `test_log_tanpa_user_id_tetap_tampil`, `test_q_mencari_sql_dan_provider_model`. Frontend: tes `getByText` baris dengan tab, tautan silang memakai id baru.
- [ ] **Step 2: Jalankan; harapan gagal. Step 3: Tulis ulang modul** (modul menyusut; perbarui `DINAMIS_TERUJI` dan docstring inventaris). Frontend: tampilkan label tab bila `tab` tidak kosong.
- [ ] **Step 4: Jalankan** pytest terkait + `npm.cmd test`, `npm.cmd run lint`, `npm.cmd run build`; harapan lulus. Commit: `Audit: tab LLM dan SQL membaca tabel anak, jalur cepat dan penuh dihapus`.

### Task 11: Bukti kesetaraan B2 dan gerbang penggabungan

**Files:** Create `backend/tests/test_audit_anak_kesetaraan.py` (integrasi) dan, bila perlu, `backend/scripts/periksa_audit_anak.py` (baca-saja: bandingkan JSON dengan tabel anak, cetak selisih).

- [ ] **Step 1: Tes integrasi** `test_192_kombinasi_identik_tanpa_fanout` (sumber x arah x halaman x ukuran x periode, kueri lama dibangun ulang di tes dari ekspresi JSON lama, dibandingkan baris demi baris) dan `test_fanout_selisih_hanya_baris_bertab` (log ber-`tab_*`: baris `tab=''` identik; selisih = persis baris `tab <> ''`).
- [ ] **Step 2: Jalankan seluruh suite + gate CI; harapan lulus.**
- [ ] **Step 3: [GERBANG PEMILIK]** Pemilik menjalankan `scripts/isi_audit_log.py` (mengisi kepala yang tertinggal dan anak); harapan: sisa 0. Verifikasi baca-saja: `SUM` baris anak per jenis = 11.395 (SQL) / 15.758 (LLM) ditambah baris fan-out; pemeriksa tanpa selisih.
- [ ] **Step 4: Verifikasi di browser** keempat tab (periode Semua, sumber Semua, filter hasil/gerbang/teks, sortir durasi): waktu respons kurang dari 300 ms, tanpa galat konsol; baris fan-out tampil. Gabung kode ke `master`.

---

## Tahap B3: penutup

### Task 12: Pembaca terakhir memakai tabel anak

**Files:** Modify `backend/app/services/vanna_audit.py` (sekitar baris 437-441: klasifikasi ulang dari `audit_sql_percobaan`), `backend/scripts/korpus_gerbang.py`, `backend/scripts/putar_ulang_audit.py`; Test: `test_vanna_audit*.py`, tes skrip yang ada.

**Interfaces:** perilaku sama; sumber data berpindah ke `SELECT elemen FROM audit_sql_percobaan WHERE audit_id = $1 AND tab = '' ORDER BY indeks`. Filter pemilik (`user_id`, `branch_code`) tetap lewat `audit_logs`.

- [ ] **Step 1: Tes disesuaikan + tes baru** `test_klasifikasi_ulang_memakai_baris_anak`. **Step 2: gagal. Step 3: implementasi. Step 4: lulus; commit:** `Audit: klasifikasi ulang dan skrip korpus membaca percobaan SQL dari tabel anak`.

### Task 13: Buang rujukan kolom turunan 055/056

**Files:** Modify `backend/app/services/audit_kelas.py` (komentar kategori_log), `audit_log_data.py` (pop `kategori_log` pada detail), konstanta `KOLOM_BARIS_*`; Modify tes: `test_migrasi_055_kategori_log.py`/`test_migrasi_056_jumlah_baris_log.py` (tetap menguji migrasinya sendiri, tanpa mengandalkan kode aplikasi), `test_sql_router_integrasi.py` (`_pasang_055/_056` dipertahankan untuk tes migrasi).

- [ ] **Step 1:** `grep -rn "kategori_log\|jumlah_baris_llm\|jumlah_baris_sql" app scripts tests` dan pastikan kode aplikasi tidak lagi membacanya (hanya migrasi dan tes migrasi). Hapus rujukan sisa; jangan menghapus tes migrasi 055/056.
- [ ] **Step 2: Jalankan suite penuh; harapan lulus.** Commit: `Audit: kode aplikasi tidak lagi bergantung pada kolom turunan 055 dan 056`. **[GERBANG PEMILIK]** Gabung kode ke `master` setelah Task 11 terpasang (pemilik sudah menjalankan backfill); pastikan backend yang berjalan memakai kode ini sebelum Task 14.

### Task 14: Migrasi 060 (rapatkan) dengan penjaga

**Files:**
- Create: `backend/sql/migrations/060_audit_rapatkan.sql`, `060_audit_rapatkan_rollback.sql`, `backend/tests/test_migrasi_060_rapatkan.py`
- Modify: `backend/sql/migrations/README.md`

**Interfaces:** Migrasi (satu transaksi): blok `DO $$` penjaga yang `RAISE EXCEPTION` bila ada baris `audit_logs` dengan `kategori/kelas/hasil` NULL, atau bila untuk log mana pun `jumlah_baris_llm` / `jumlah_baris_sql` (kolom 056) berbeda dari `COUNT(*)` baris anak `tab=''` log itu; lalu `ALTER COLUMN kategori|kelas|hasil SET NOT NULL`, `ADD CONSTRAINT audit_logs_kelas_cek CHECK (kelas IN ('pengguna','uji','admin'))`, `ADD CONSTRAINT audit_logs_hasil_cek CHECK (hasil IN ('success','partial','error','rejected','other'))`, `DROP COLUMN kategori_log, jumlah_baris_llm, jumlah_baris_sql`. Rollback: membuang kedua CHECK dan NOT NULL, menambah kembali ketiga kolom `GENERATED ... STORED` dengan ekspresi yang sama persis seperti di 055/056 (salin dari berkas itu).

- [ ] **Step 1: Tes gagal** (integrasi): `test_penjaga_menolak_bila_ada_kepala_kosong` (semai satu baris NULL di transaksi; migrasi memunculkan galat), `test_penjaga_menolak_bila_anak_kurang`, `test_060_menetapkan_not_null_check_dan_membuang_kolom`, `test_rollback_060_mengembalikan_kolom_turunan_sama_nilainya`, siklus naik-turun-naik pada DB sekali pakai.
- [ ] **Step 2: Tulis migrasi + rollback; jalankan tes dan `scripts/uji_siklus_migrasi.py`; harapan lulus.**
- [ ] **Step 3: Commit hanya migrasi + tes + README** (`Audit: migrasi 060 merapatkan kolom kepala dan membuang kolom turunan 055/056`), gabung ke `master`.
- [ ] **Step 4: [GERBANG PEMILIK]** Pemilik menjalankan `init_db.py`; bila penjaga menolak, jalankan `scripts/isi_audit_log.py` lalu ulangi. Verifikasi baca-saja: kolom turunan hilang; browser: keempat tab dan dashboard tetap benar.

### Task 15: Dokumentasi dan penutup

**Files:** Modify `backend/README.md`, `backend/sql/migrations/README.md` (tabel 057, 059, 060), `docs/superpowers/specs/2026-12-15-audit-log-struktur-design.md` (status "selesai"), `docs/superpowers/specs/2026-12-14-log-terpisah-design.md` (catatan: 055/056 digantikan).

- [ ] **Step 1: Perbarui dokumen** (struktur tabel, perintah backfill, kebijakan penjaga migrasi penutup). **Step 2: Suite penuh + gate CI + `npm.cmd test/lint/build`; harapan lulus.** Commit: `Docs: struktur audit_logs Fase B selesai`.
