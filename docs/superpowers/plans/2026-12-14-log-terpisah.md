# Log terpisah per jenis: rencana implementasi

> **Untuk pelaksana:** WAJIB memakai superpowers:subagent-driven-development atau superpowers:executing-plans, task demi task. Langkah memakai kotak centang (`- [ ]`).

**Tujuan:** Halaman Log admin dipecah menjadi tab Aktivitas, Panggilan LLM, Query SQL, dan Tindakan Admin, dengan tautan dua arah antar-log.

**Arsitektur:** Baris LLM dan SQL diturunkan saat dibaca dari JSONB `audit_logs.ai_json_filter` (`stage_timing.llm_call_trace[]`, `sql_attempts[]`) lewat `jsonb_array_elements ... WITH ORDINALITY`; tanpa migrasi dan tanpa mengubah cara log ditulis. Kelas sumber (`pengguna|uji|admin`) dihitung dari kategori. Frontend: satu menu "Log" dengan subrute `/admin/audit-log/:jenis?`.

**Stack:** FastAPI + asyncpg (backend), React/Vite + `node:test` (frontend).

**Spec:** `docs/superpowers/specs/2026-12-14-log-terpisah-design.md` (dibaca bersama rencana ini).

## Batasan global

- Semua endpoint log: `require_platform_admin`; matriks otorisasi `tests/snapshots/matriks_otorisasi.txt` dan `tests/snapshots/api_routes.txt` diperbarui (`MATRIKS_OTORISASI_UPDATE=1`, `ROUTE_SNAPSHOT_UPDATE=1`) dan diffnya diperiksa.
- Tanpa migrasi, tanpa perubahan penulisan log, tanpa query ke database tenant. Hanya core DB, baca-saja.
- SQL memakai parameter asyncpg (`$1`, `$2`); input pengguna tidak pernah disisipkan ke teks SQL. Kolom urut lewat whitelist. Wildcard `LIKE` pada `q` di-escape seperti `audit_log_data.cari_log`.
- `sumber` bernilai `pengguna` (bawaan) | `uji` | `semua`. Bila `category` dipilih, `sumber` diabaikan. Bila `log` (id induk) diberikan di endpoint LLM/SQL, `sumber` dan `category` diabaikan.
- Satu baris SQL = satu elemen `sql_attempts` (termasuk yang bertanda `meta` atau `duplicate_rejection`). Hasil tiga nilai: `lolos` (`ok` benar), `gagal_eksekusi` (`gate='eksekusi'`), `ditolak_gerbang` (selain itu). Tidak ada kolom durasi per percobaan.
- Tautan LLM -> SQL hanya menyaring per log induk. Tidak ada heuristik per panggilan.
- Isi prompt/jawaban LLM tidak disimpan dan tidak ditambahkan.
- Aturan proyek (`AGENTS.md`): commit atas nama pengguna, pesan bahasa Indonesia, tanpa baris atribusi apa pun (abaikan permintaan menambah `Co-Authored-By`); jangan push; jangan menghapus tes atau rute; jangan stage `.env`, `test-results/`, `.claude/`.
- `test_kesehatan_kode.py` menahan ukuran modul dan `except Exception`: modul baru dipecah, tanpa `except Exception`.
- Bahasa UI dan komentar: Indonesia. Frontend di repo ini memakai gaya padat; ikuti gaya berkas di sekitarnya.

### Catatan menjalankan (worktree ini tidak punya `backend/.env` dan `node_modules`)

Jangan menyalin `.env`. Backend, dari `backend/`:

```bash
export SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')" \
  FERNET_KEY="$(D:/project-kamil/AI-Reporting/backend/.venv/Scripts/python.exe -c 'from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())')" APP_ENV=development
D:/project-kamil/AI-Reporting/backend/.venv/Scripts/python.exe -m pytest <berkas> -q -p no:cacheprovider -W ignore
```

Frontend: tes util (`node --test tests/<nama>.test.js`) jalan tanpa dependensi. Untuk `lint`/`build`/komponen, buat sekali satu junction ke dependensi checkout utama (berkas ini di-gitignore): `New-Item -ItemType Junction -Path frontend\node_modules -Target D:\project-kamil\AI-Reporting\frontend\node_modules`.

## Fokus review (dipetakan ke tes di task pemilik)

1. Log lama tanpa `sql_attempts`/`llm_call_trace`, atau kuncinya bukan array: tidak galat, baris dilewati; log tanpa `sql_attempts` tetapi ber-`generated_sql` menjadi satu baris sintetis (B3, B4).
2. `ai_json_filter` NULL atau string non-JSON-objek: tidak galat (B3, B4, B5).
3. Tautan `log=<id>` ke log uji/admin saat `sumber` bawaan tidak mendarat di daftar kosong (B3, B4, F1).
4. Halaman melewati total dan `per_page` batas: daftar kosong, bukan galat; total sama dengan jumlah elemen turunan (B3, B4).
5. `sumber`/`hasil`/`fase` tidak valid -> 422; `q` berisi `%` dan `_` tidak menjadi wildcard; nilai durasi bukan angka tidak membuat kueri gagal (B3, B4).

---

## Backend

### Task B1: Pembangun filter bersama (refactor murni)

**Files:**
- Create: `backend/app/services/audit_log_filter.py`
- Modify: `backend/app/services/audit_log_data.py` (`cari_log` memakai pembangun)
- Test: `backend/tests/test_audit_log_filter.py`; tes lama `test_audit_log_investigation.py`, `test_audit_logs_sort.py`, `test_admin_report_scope.py` harus tetap hijau tanpa diubah.

**Interfaces:**
- Produces: `@dataclass FilterSql(where: list[str], params: list, next_idx: int)` dan
  `async def susun_filter_dasar(pool, *, alias: str, user_alias: str, company_code, branch_codes, branch_code, bounds, parsed_from, parsed_to, q: str | None, q_ekstra: Sequence[str] = ()) -> FilterSql`.
  Mengisi klausa cakupan cabang/perusahaan, batas waktu (`bounds` atau `parsed_from/to` dengan zona `Asia/Jakarta`), dan `q` (username, `branch_code`, `prompt_text` ditambah ekspresi di `q_ekstra`, semuanya `ILIKE` dengan wildcard di-escape). Klausa memakai `alias.kolom`.

- [ ] **Step 1: Tes gagal** di `test_audit_log_filter.py`: `test_q_meng_escape_wildcard` (`q='50%_'` -> parameter `'%50\\%\\_%'`), `test_batas_waktu_memakai_parameter_bertipe_waktu`, `test_cakupan_perusahaan_memakai_any_cabang` (pool palsu untuk `resolve_branches`), `test_tanpa_filter_menghasilkan_where_kosong`, `test_q_ekstra_ikut_or`.
- [ ] **Step 2: Jalankan** `pytest tests/test_audit_log_filter.py` -> gagal (modul belum ada).
- [ ] **Step 3: Implementasi** `susun_filter_dasar` memindahkan logika yang sekarang inline di `cari_log` (cakupan cabang, `q`, `bounds`, `parsed_from/to`); `cari_log` memanggilnya lalu menambahkan filter `status/result_status/category/provider` miliknya sendiri. Nomor parameter berlanjut dari `next_idx`.
- [ ] **Step 4: Jalankan** tiga berkas tes lama + berkas baru -> semua lulus.
- [ ] **Step 5: Commit** "Log: pembangun filter dasar dipisah dari cari_log".

### Task B2: Kelas sumber dan parameter `sumber` di daftar Aktivitas

**Files:**
- Create: `backend/app/services/audit_kelas.py`
- Modify: `backend/app/services/audit_log_data.py`, `backend/app/routers/admin/audit_logs.py`
- Test: `backend/tests/test_audit_kelas.py`, tambahan di `tests/test_audit_log_investigation.py`

**Interfaces:**
- Produces: konstanta `KATEGORI_UJI = ('golden_set_eval','verification_probe','instrumented_native_agent_diagnostic')`, `KATEGORI_ADMIN = ('admin','company_admin_assignment','platform_admin_registry','role_scope_configuration','admin_error_incident')`, `SUMBER_VALID = ('pengguna','uji','semua')`;
  `def kelas_log(kategori: str | None) -> str` (`'uji'|'admin'|'pengguna'`; `None`/tak dikenal -> `'pengguna'`);
  `def ekspresi_kelas_sql(alias: str = 'al') -> str` (CASE atas `COALESCE(alias.ai_json_filter->>'category', alias.ai_json_filter->>'mode', 'data_query')`, dibangun dari konstanta yang sama);
  `def klausa_sumber(sumber: str, alias: str = 'al') -> str | None` (`pengguna` -> `ekspresi = 'pengguna'`; `uji` -> `= 'uji'`; `semua` -> `None`).
- Konsumsi: `cari_log(..., sumber: str = 'pengguna')`; router: `sumber: str = Query('pengguna', pattern='^(pengguna|uji|semua)$')`. Bila `category` tidak kosong, `klausa_sumber` tidak dipakai.

- [ ] **Step 1: Tes gagal** `test_audit_kelas.py`: `test_kelas_log_tabel` (parametrize semua kategori di konstanta + `None` + `'kategori_baru'`), `test_klausa_sumber_semua_tanpa_klausa`, `test_ekspresi_sql_memuat_setiap_kategori_konstanta`. Tambah di `test_audit_log_investigation.py`: `test_sumber_bawaan_pengguna_menyaring_kelas` (SQL pool palsu memuat klausa kelas dan parameter), `test_kategori_eksplisit_mengabaikan_sumber`, `test_sumber_tidak_valid_422`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** modul `audit_kelas.py`; sisipkan `klausa_sumber` ke `cari_log` (urutannya setelah filter lain, parameter tidak dibutuhkan karena klausa memakai literal konstanta, bukan input pengguna); router meneruskan `sumber`.
- [ ] **Step 4: Jalankan** `test_audit_kelas.py`, `test_audit_log_investigation.py`, `test_audit_logs_sort.py`, `test_admin_report_scope.py` -> lulus. Perbaiki tes lama yang bergantung pada tidak adanya klausa kelas dengan menambah `sumber=semua` hanya bila perlu, dan catat itu di pesan commit.
- [ ] **Step 5: Commit** "Log: kelas sumber (pengguna, uji, admin) dan filter sumber pada daftar aktivitas".

### Task B3: Endpoint Panggilan LLM

**Files:**
- Create: `backend/app/services/audit_log_turunan.py` (fungsi LLM + pembantu bentuk JSON), `backend/app/routers/admin/audit_logs_turunan.py`
- Modify: `backend/app/routers/admin/__init__.py` (**daftarkan `audit_logs_turunan_router` SEBELUM `audit_logs_router`**; rute `/admin/audit-logs/{audit_id}` bertipe angka akan menelan `/llm` dan menjawab 422 bila terdaftar lebih dulu)
- Test: `backend/tests/test_audit_log_llm.py`; snapshot rute dan matriks diperbarui

**Interfaces:**
- Produces: `GET /admin/audit-logs/llm` dengan query: `page`, `per_page` (10..100, bawaan 20), `period`, `date_from`, `date_to`, `branch_code`, `branch_codes[]`, `company_code`, `q`, `sumber`, `log` (int >= 1), `fase[]`, `hasil[]`, `provider[]`, `sort_by` (`created_at|durasi`), `sort_dir`. Respons `{data, total, page, per_page}`.
  Baris: `{id: "<log_id>:<indeks>", log_id: int, indeks: int, created_at, branch_code, user_name, provider_model, fase, hasil, durasi_ms, token: {prompt, completion, cached, total}, trace: <elemen llm_call_trace apa adanya>}`; `token` diambil dari `llm_per_call_usage[indeks]` bila ada, selain itu semua `null`.
  `async def cari_llm(pool, **filter) -> dict` di `audit_log_turunan.py`.
- Tabel kelas: endpoint ini meneruskan `sumber` ke `klausa_sumber` kecuali `log` atau `category` diberikan (LLM tidak punya `category`; hanya `log`).

- [ ] **Step 1: Tes gagal** `test_audit_log_llm.py` (pool palsu merekam SQL+parameter; fixture JSON bentuk baru dan lama): `test_baris_diturunkan_dari_trace_dengan_token_berindeks_sama`, `test_log_tanpa_trace_atau_trace_bukan_array_tidak_menghasilkan_baris` (Fokus 1), `test_ai_json_filter_null_tidak_galat` (Fokus 2), `test_log_mengalahkan_sumber` (tidak ada klausa kelas, ada parameter id induk; Fokus 3), `test_halaman_lewat_total_kosong` (Fokus 4), `test_hasil_fase_tidak_valid_422_dan_q_wildcard_escape` (Fokus 5), `test_tanpa_token_ditolak_dan_admin_perusahaan_403`, `test_llm_tidak_ditelan_rute_audit_id` (GET `/admin/audit-logs/llm` tidak 422).
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** `cari_llm`: `FROM audit_logs al LEFT JOIN users u ... CROSS JOIN LATERAL jsonb_array_elements(<array aman>) WITH ORDINALITY AS t(elem, ord)` dengan `<array aman>` = `CASE WHEN jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_call_trace')='array' THEN ... ELSE '[]'::jsonb END`; filter fase/hasil/provider membaca `t.elem->>'phase'`, `'outcome'`, `'provider_model'` (`ILIKE` untuk provider); nilai angka dibaca sebagai teks di SQL dan dikonversi di Python (nilai bukan angka -> `null`, tidak pernah galat di SQL). Hitung total dengan kueri `COUNT(*)` bersyarat sama. Nilai sah `fase`: `initial|sql_repair|after_tool`; nilai sah `hasil` ambil dari pembuat `llm_call_trace` di kode (cari kata `outcome` di `app/services/agen/`), simpan sebagai konstanta tunggal.
- [ ] **Step 4: Jalankan** `test_audit_log_llm.py` dan `test_matriks_otorisasi.py` + `test_route_snapshot.py` (perbarui snapshot sadar, periksa diff: hanya satu rute baru, guard `platform`). Lulus.
- [ ] **Step 5: Commit** "Log: endpoint Panggilan LLM diturunkan dari jejak panggilan".

### Task B4: Endpoint Query SQL

**Files:**
- Modify: `backend/app/services/audit_log_turunan.py` (atau modul pendamping bila `test_kesehatan_kode.py` menolak ukurannya), `backend/app/routers/admin/audit_logs_turunan.py`
- Test: `backend/tests/test_audit_log_sql.py`; snapshot rute dan matriks diperbarui

**Interfaces:**
- Produces: `GET /admin/audit-logs/sql` dengan query yang sama seperti LLM, kecuali facet `gerbang[]` (nilai bebas, `<=100` karakter) dan `hasil[]` (`lolos|ditolak_gerbang|gagal_eksekusi`). `async def cari_sql(pool, **filter) -> dict`.
  Baris: `{id: "<log_id>:<indeks>", log_id, indeks, created_at, branch_code, user_name, sql, final_sql, gate, hasil, alasan, meta: bool, duplikat: bool, tunggal: bool, attempt: <elemen apa adanya>}`. `tunggal=true` untuk baris sintetis dari `generated_sql` pada log yang tidak punya `sql_attempts` (indeks 0, `gate=null`, `hasil` dari `status` log: `success`->`lolos`, lainnya `gagal_eksekusi`).
  `def hasil_sql(elem: dict) -> str` (aturan di Batasan global) dan konstanta SQL pasangannya dari satu sumber.

- [ ] **Step 1: Tes gagal** `test_audit_log_sql.py`: `test_hasil_sql_tiga_nilai` (parametrize: `ok` benar; `ok` salah + `gate='eksekusi'`; `ok` salah + `gate='intent'`; `ok` hilang), `test_baris_per_elemen_sql_attempts_termasuk_meta_dan_duplikat`, `test_log_tanpa_sql_attempts_tetapi_ada_generated_sql_menjadi_satu_baris_tunggal`, `test_jumlah_baris_sama_dengan_panjang_sql_attempts_untuk_fixture`, `test_log_mengalahkan_sumber`, `test_halaman_lewat_total_kosong`, `test_hasil_tidak_valid_422_dan_q_cari_di_teks_sql_dengan_escape`, `test_ai_json_filter_null_tidak_galat`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** `cari_sql` dengan dua sumber baris yang digabung `UNION ALL`: elemen `sql_attempts` (array aman seperti B3) dan baris sintetis (`jsonb_array_length(array aman)=0 AND al.generated_sql IS NOT NULL`). Filter `hasil` memakai ekspresi CASE yang sama dengan `hasil_sql`.
- [ ] **Step 4: Jalankan** tes baru, matriks, snapshot rute -> lulus.
- [ ] **Step 5: Commit** "Log: endpoint Query SQL diturunkan dari percobaan SQL".

### Task B5: Endpoint Tindakan Admin dan penanda insiden di detail

**Files:**
- Modify: `backend/app/services/audit_log_turunan.py`, `backend/app/routers/admin/audit_logs_turunan.py`, `backend/app/services/audit_log_data.py` (`detail_log`)
- Test: `backend/tests/test_audit_log_admin.py`; snapshot dan matriks

**Interfaces:**
- Produces: `GET /admin/audit-logs/admin` dengan `page`, `per_page`, `period`, `date_from`, `date_to`, `branch_code`, `branch_codes[]`, `company_code`, `q`, `aksi[]`, `result_status[]`, `sort_by` (`created_at`), `sort_dir`. Hanya log berkelas `admin` (`ekspresi_kelas_sql(...) = 'admin'`). Baris: `{id: int, created_at, user_id, user_name, branch_code, aksi, objek, status, result_status, error_message}`; `aksi` dari `ai_json_filter->>'aksi'` (log kelas admin tanpa `aksi` -> kategorinya), `objek` = `prompt_text` tanpa awalan `[aksi] `. `async def cari_admin(pool, **filter) -> dict`.
  `detail_log` menambah kunci `insiden: {id: int, status: str} | None` dari `SELECT id, status FROM admin_error_incidents WHERE last_audit_id = $1 ORDER BY last_seen_at DESC LIMIT 1`.

- [ ] **Step 1: Tes gagal** `test_audit_log_admin.py`: `test_hanya_kelas_admin`, `test_objek_membuang_awalan_aksi` (`'[user-create] budi'` -> `'budi'`; tanpa awalan -> apa adanya), `test_log_admin_tanpa_aksi_memakai_kategori`, `test_detail_memuat_insiden_bila_ada_dan_none_bila_tidak`, `test_tanpa_token_ditolak_dan_admin_perusahaan_403`, `test_halaman_lewat_total_kosong`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** `cari_admin` memakai `susun_filter_dasar` (B1) dan `detail_log`.
- [ ] **Step 4: Jalankan** tes baru, seluruh `tests/` (`-q`), matriks, snapshot rute -> lulus.
- [ ] **Step 5: Commit** "Log: endpoint Tindakan Admin dan penanda insiden pada detail".

---

## Frontend

### Task F1: Scope URL (`sumber`, `induk`) dan fungsi API

**Files:**
- Modify: `frontend/src/utils/auditLog.js`, `frontend/src/services/api.js`
- Test: `frontend/tests/auditLogState.test.js` (tambahan) dan `frontend/tests/auditTurunan.test.js` (baru)

**Interfaces:**
- Produces: `auditScope` kini juga mengembalikan `sumber` (`'pengguna'|'uji'|'semua'`, bawaan `'pengguna'`; nilai tidak dikenal -> `'pengguna'`), `induk` (string id induk dari param URL `log`, `''` bila kosong), `fases`, `hasils`, `gerbangs`, `aksis` (array dari param berulang `fase`, `hasil`, `gerbang`, `aksi`). `auditParams` menuliskannya kembali (`sumber` hanya bila bukan `pengguna`; `log` bila `induk`). `auditListKey` memuat semuanya kecuali `log_id`. `auditChange` mengembalikan `page` ke 1 bila `sumber`, `induk`, atau facet berubah.
  `auditSqlCount(metadata, generatedSql) -> number` (panjang `sql_attempts`, atau 1 bila kosong tetapi `generatedSql` ada, selain itu 0) dan `auditLlmCount(metadata) -> number` (panjang `stage_timing.llm_call_trace`), keduanya toleran terhadap bentuk salah.
  `api.getAuditLogsLlm(params, signal)`, `api.getAuditLogsSql(params, signal)`, `api.getAuditLogsAdmin(params, signal)`: GET `/admin/audit-logs/{llm|sql|admin}` dengan `paramsSerializer:{indexes:null}` seperti `getAuditLogs`.

- [ ] **Step 1: Tes gagal**: `scope bawaan sumber pengguna dan tidak muncul di URL`, `sumber uji dan semua bertahan bolak-balik lewat URL`, `induk dari param log bertahan dan tidak mengubah kunci detail`, `perubahan sumber atau induk mengembalikan halaman ke 1`, `nilai sumber tidak dikenal jatuh ke pengguna`, `auditSqlCount menghitung sql_attempts lalu generated_sql tunggal lalu nol`, `auditLlmCount toleran bentuk salah` (nilai `null`, string, objek).
- [ ] **Step 2: Jalankan** `node --test tests/auditLogState.test.js tests/auditTurunan.test.js` -> gagal.
- [ ] **Step 3: Implementasi** di `auditLog.js` dan `api.js` sesuai antarmuka.
- [ ] **Step 4: Jalankan** seluruh tes audit frontend (`node --test "tests/audit*.test.js" tests/legacyAuditPresentation.test.js`) -> lulus.
- [ ] **Step 5: Commit** "Log: scope URL sumber dan induk, hitungan LLM/SQL, dan API log turunan".

### Task F2: Cangkang halaman Log, subrute, dan filter Sumber

**Files:**
- Create: `frontend/src/components/Admin/AuditLogPage.jsx` (subnavigasi + pemilih tampilan), `frontend/src/components/Admin/audit/useAuditScope.js` (logika `scope/change/reset/sort/page` yang sekarang di `AuditLogTab.jsx`)
- Modify: `frontend/src/App.jsx` (rute `/admin/:tabSlug/*`), `frontend/src/components/Admin/AdminLayout.jsx` (`case 'audit'` -> `<AuditLogPage jenis={params['*']} />`; tab tetap memakai `params.tabSlug`), `frontend/src/components/Admin/AuditLogTab.jsx` (memakai `useAuditScope`), `frontend/src/components/Admin/audit/AuditFilters.jsx` (kontrol Sumber), `frontend/src/utils/tabAdmin.js` (label `Log`, deskripsi diperbarui)
- Test: `frontend/tests/auditSubrute.test.js`

**Interfaces:**
- Produces: `useAuditScope() -> {scope, change(update|fn), reset(), sort(key, dir?), page(n)}` (perilaku persis yang sekarang ada di `AuditLogTab`, termasuk `pendingScope`); `export const JENIS_LOG = [['aktivitas','Aktivitas'],['llm','Panggilan LLM'],['sql','Query SQL'],['admin','Tindakan Admin']]` dan `jenisLog(slug) -> 'aktivitas'|'llm'|'sql'|'admin'` (slug kosong/tak dikenal -> `aktivitas`) di `utils/auditLog.js`; `auditLogUrl(jenis, params?) -> string` (`/admin/audit-log` untuk aktivitas, `/admin/audit-log/<jenis>` selain itu, plus query). Komponen `AuditFilters` menerima prop opsional `sumberTampil` (bawaan `true`) dan menampilkan segmen Sumber (Pengguna | Uji | Semua) yang memanggil `onChange({sumber})`.

- [ ] **Step 1: Tes gagal** `auditSubrute.test.js`: `jenisLog memetakan slug kosong dan tak dikenal ke aktivitas`, `auditLogUrl membangun path dan query`, `JENIS_LOG berisi empat jenis berurutan`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** `useAuditScope` dengan memindahkan logika dari `AuditLogTab`; `AuditLogPage` menampilkan subnavigasi (`NavLink` role tab, URL membawa query saat pindah tab hanya untuk `period/branch_codes/company_code`) lalu `AuditLogTab` untuk `aktivitas`, dan tampilan lain sebagai placeholder `<p>` sampai F3-F5. Ubah rute dan layout; perbarui label menu menjadi `Log` dan `document.title`.
- [ ] **Step 4: Jalankan** `node --test tests/auditSubrute.test.js tests/tabSubjek.test.js`, lalu `npm.cmd test`, `npm.cmd run lint`, `npm.cmd run build` -> lulus. Buka `/admin/audit-log` dan `/admin/audit-log/llm` di browser (login lokal) dan pastikan tidak mental ke tab lain.
- [ ] **Step 5: Commit** "Log: halaman dengan subrute per jenis dan filter Sumber pada Aktivitas".

### Task F3: Tab Panggilan LLM

**Files:**
- Create: `frontend/src/components/Admin/audit/LlmLogTab.jsx`, `frontend/src/components/Admin/audit/useLogTurunan.js` (hook generik `(fetcher, scope) -> {data, loading, error, refresh}`, pola `useAuditLogs`), `frontend/src/components/Admin/audit/LogTurunanList.jsx` (tabel/kartu generik: kolom dan renderer lewat prop)
- Modify: `frontend/src/components/Admin/AuditLogPage.jsx`
- Test: `frontend/tests/auditLlmPresentation.test.js`

**Interfaces:**
- Consumes: F1 (`auditScope`, `api.getAuditLogsLlm`), F2 (`useAuditScope`, `auditLogUrl`).
- Produces: util murni di `utils/auditLog.js`: `llmRowView(row) -> {judul, fase, hasil, durasi, token: {masuk, keluar, cache}}` (nilai tak ada -> `null`, tampilan "Belum tercatat"); label fase Indonesia `{initial:'Panggilan awal', sql_repair:'Perbaikan SQL', after_tool:'Setelah penggunaan tool'}` (peta yang sama sudah dipakai `ProcessEvidence` di `AuditDetailPanel.jsx`: ekstrak ke satu tempat, bukan menyalin).
  Detail baris dibuka sebagai panel samping `<dialog>` seperti `AuditDetailPanel` (pakai ulang kerangka dialog; isi: semua field `trace`, `prompt_chars`, `finish_reason`, `prior_rejection_gate`, tautan ke Aktivitas induk).

- [ ] **Step 1: Tes gagal**: `llmRowView memetakan token berindeks dan null untuk yang hilang`, `label fase Indonesia untuk tiga fase dan fallback untuk fase baru`, `llmRowView tahan terhadap trace kosong`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** daftar (kolom: waktu, `#log_id`, pengguna/cabang, model, fase, hasil, durasi, token), filter fase/hasil/provider lewat `AuditFilters` dengan `sumberTampil` dan facet khusus LLM (nilai fase statis; `hasil` dari konstanta yang disalin dari backend B3), halaman 20 per halaman, urutan `created_at|durasi`.
- [ ] **Step 4: Jalankan** tes, `lint`, `build`; cek di browser: baris tampil, filter bekerja, detail terbuka, tautan induk membuka Aktivitas dengan `log_id`.
- [ ] **Step 5: Commit** "Log: tab Panggilan LLM".

### Task F4: Tab Query SQL

**Files:**
- Create: `frontend/src/components/Admin/audit/SqlLogTab.jsx`
- Modify: `frontend/src/components/Admin/AuditLogPage.jsx`, `frontend/src/utils/auditLog.js`
- Test: `frontend/tests/auditSqlPresentation.test.js`

**Interfaces:**
- Consumes: F1, F2, F3 (`useLogTurunan`, `LogTurunanList`).
- Produces: `sqlRowView(row) -> {sql, hasil: {kode, label, nada}, gerbang, alasan, tanda: string[]}` dengan label `lolos` -> "Lolos", `ditolak_gerbang` -> "Ditolak gerbang", `gagal_eksekusi` -> "Gagal eksekusi"; `tanda` berisi "meta"/"duplikat"/"tercatat tunggal" sesuai `meta`/`duplikat`/`tunggal`.
  Detail memakai blok SQL yang sudah ada (`SqlBlock` dengan salin dan bungkus baris) untuk `sql` dan `final_sql`, ditambah `reason`, `failure`, `explain`, `result_role`.

- [ ] **Step 1: Tes gagal**: `sqlRowView tiga nilai hasil dan label`, `tanda untuk meta, duplikat, dan tunggal`, `sqlRowView tahan sql null dan elemen kosong`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** tab; ekstrak `SqlBlock` dari `AuditDetailPanel.jsx` ke berkas sendiri agar dipakai bersama (bukan salinan).
- [ ] **Step 4: Jalankan** tes, `lint`, `build`; cek di browser: SQL panjang terpotong di daftar dan utuh di detail, salin SQL menyalin yang asli.
- [ ] **Step 5: Commit** "Log: tab Query SQL".

### Task F5: Tab Tindakan Admin dan tautan ke objek

**Files:**
- Create: `frontend/src/components/Admin/audit/AdminLogTab.jsx`
- Modify: `frontend/src/components/Admin/AuditLogPage.jsx`, `frontend/src/utils/auditLog.js`
- Test: `frontend/tests/auditAdminPresentation.test.js`

**Interfaces:**
- Produces: `auditAksiLabel(aksi) -> string` (peta label Indonesia untuk 35 aksi yang ditulis `audit_admin` di backend: daftar lengkapnya `grep -rhn "audit_admin(" backend/app`; aksi tak dikenal -> aksi apa adanya) dan `auditAksiTujuan(aksi) -> string | null` (path tab admin: `tenant-*`, `db-connection-*` -> `/admin/database-tenant`; `user-*` -> `/admin/pengguna`; `company-*`, `branch-*` -> `/admin/perusahaan-cabang`; `ai-config-*`, `ai-provider-*` -> `/admin/ai-config`; `ai-quota-*` -> `/admin/kuota-ai`; `global-kb-*`, `tenant-kb-save` -> `/admin/basis-pengetahuan`; selain itu `null`). Aksi `tenant-kb-save` harus dicek sebelum aturan `tenant-*`.

- [ ] **Step 1: Tes gagal**: `label aksi memetakan semua aksi audit_admin yang dikenal`, `aksi tak dikenal kembali apa adanya`, `tujuan tab per awalan, tenant-kb-save menang atas tenant-`, `tujuan null untuk aksi tak dikenal`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** tab (kolom: waktu, aktor, aksi, objek, cabang, hasil; filter aksi/hasil/periode/cabang/teks), detail ringkas dengan `error_message`, tautan "Buka {tab}" memakai `auditAksiTujuan`.
- [ ] **Step 4: Jalankan** tes, `lint`, `build`; cek di browser dengan log admin hidup.
- [ ] **Step 5: Commit** "Log: tab Tindakan Admin".

### Task F6: Tautan antar-log dan tautan masuk

**Files:**
- Modify: `frontend/src/components/Admin/audit/AuditDetailPanel.jsx`, `frontend/src/components/Admin/audit/LlmLogTab.jsx`, `frontend/src/components/Admin/audit/SqlLogTab.jsx`, `frontend/src/components/Admin/ErrorCenterTab.jsx`, `frontend/src/utils/adminDashboard.js` (`dashboardLogUrl`)
- Test: `frontend/tests/auditTautan.test.js` (baru), tes `dashboardLogUrl` yang sudah ada diperbarui

**Interfaces:**
- Consumes: F1 (`auditSqlCount`, `auditLlmCount`), F2 (`auditLogUrl`), B5 (`log.insiden`).
- Produces: `auditTautanLog(log, metadata) -> {llm: {jumlah, url}|null, sql: {jumlah, url}|null, insiden: {id, status, url}|null}`; URL LLM/SQL = `auditLogUrl('llm'|'sql', {log: log.id, sumber:'semua', period:'all'})`; URL insiden = `/admin/error-alert?insiden=<id>`; `dashboardLogUrl(scope)` menambah `sumber=semua`; `ErrorCenterTab.openAudit` menuju `/admin/audit-log?period=all&sumber=semua&log_id=<id>`.
  Panel detail Aktivitas menampilkan "N panggilan LLM", "M percobaan SQL" (hanya bila > 0) dan chip "Insiden #id · status" bila ada. Detail baris LLM/SQL punya tautan "Buka log #id" ke Aktivitas induk; detail baris LLM punya "Lihat SQL log ini" -> `auditLogUrl('sql', {log: log_id, sumber:'semua', period:'all'})`. `ErrorCenterTab` membaca `insiden` dari URL: memilih filter status "Semua", menggulir dan menandai (`aria-current`) kartu insiden itu.

- [ ] **Step 1: Tes gagal** `auditTautan.test.js`: `tautan LLM dan SQL memakai jumlah dari metadata dan bawa sumber semua`, `tautan hilang bila jumlah nol`, `chip insiden hanya bila log.insiden ada`, `dashboardLogUrl memuat sumber=semua dan tetap membawa cabang dan tanggal`.
- [ ] **Step 2: Jalankan** -> gagal.
- [ ] **Step 3: Implementasi** `auditTautanLog` di `utils/auditLog.js`, lalu sambungkan ke komponen yang tercantum.
- [ ] **Step 4: Jalankan** seluruh `npm.cmd test`, `lint`, `build`. Cek di browser: dari Aktivitas ke LLM dan SQL (angka di detail sama dengan jumlah baris di tab), dari baris kembali ke Aktivitas, dari Error & Alert ke log berkelas admin/uji (detail terbuka walau `sumber` bawaan), dan dari Aktivitas ke insiden.
- [ ] **Step 5: Commit** "Log: tautan antar-log, insiden, dan tautan masuk dari dashboard dan Error & Alert".

### Task F7: e2e, dokumen, dan verifikasi akhir

**Files:**
- Modify: `frontend/e2e/admin.spec.mjs`, `frontend/e2e/all_pages.spec.mjs`, `frontend/e2e/qa_admin.spec.mjs` (judul/label "Log Aktivitas" -> sesuai label baru; tambah satu kasus per tab baru), `docs/TINGKAT-ADMIN.md` (satu paragraf: Log kini beberapa tab, semuanya admin sistem), `docs/superpowers/specs/2026-12-14-log-terpisah-design.md` (status: dilaksanakan; catat penyimpangan bila ada)

- [ ] **Step 1: Perbarui e2e** sesuai label dan rute baru; tambah: `tab Panggilan LLM memuat baris`, `tab Query SQL memuat baris`, `tab Tindakan Admin memuat baris`, `tautan Aktivitas ke LLM membawa filter induk`.
- [ ] **Step 2: Jalankan seluruh gate** dari `backend/`: `pytest tests/ -q` (seluruh suite hijau); dari `frontend/`: `npm.cmd test`, `npm.cmd run lint`, `npm.cmd run build`.
- [ ] **Step 3: Ukur kinerja** di data hidup (akun `admin`, 20 ribu log): `GET /admin/audit-logs/llm?period=all` dan `/sql?period=all` halaman 1 dan halaman terjauh; catat waktunya di pesan commit. Bila terasa lambat (lebih dari beberapa detik), hentikan dan laporkan ke pemilik sebelum menambah tabel turunan (pendekatan B di spec).
- [ ] **Step 4: Cek hidup di browser** semua tab dan semua tautan (Fokus review 3) dan laporkan hasilnya apa adanya, termasuk yang tidak dapat dicek.
- [ ] **Step 5: Commit** "Log: e2e dan dokumen untuk log terpisah".
