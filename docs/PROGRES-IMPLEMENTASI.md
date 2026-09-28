# Progres Implementasi — DMS AI Platform (Pipeline AI v2)

> Dokumen kontinuitas: dibaca PERTAMA kali oleh AI/engineer yang melanjutkan kerja.
> Update dokumen ini SETIAP selesai satu fase. Jangan hapus riwayat — tambahkan.
> Terakhir diperbarui: 2026-09-28 (jalur SQL deterministik untuk **hasil analitik 3S satu tahun**:
> tanpa panggilan ByNara saat skema efektif lengkap, tetap verifier penuh; lihat §3c3.
> Sebelumnya 2026-09-27 (penutupan tiga temuan audit read-only + alur **review admin SQL Memory**:
> KB/parser gagal kini fail-closed, fanout memakai cursor read-only ber-cap, dan approval admin
> memverifikasi ulang SQL dengan EXPLAIN tanpa menjalankan query bisnis; lihat §3c2.
> Sebelumnya 2026-09-25 (review kesiapan rilis dan optimasi **bundle frontend**:
> rute admin/user di-lazy-load, warning hooks ditutup, E2E browser user/admin; lihat §3c1.
> Sebelumnya triage lanjutan **Log Aktivitas**: pertanyaan kondisi umum
> dan hitung tabel dialihkan ke jalur yang tepat; prompt follow-up diarahkan agar menjaga domain
> dan kompleksitas query; lihat §3c0.
> Sebelumnya audit **Log Aktivitas**: tes admin tidak lagi menulis
> baris sintetis ke DB core; filter KM fanout disederhanakan agar servis 5.000 km lolos budget
> AST. Lihat **§3by**, commit `66ec381`). Sebelumnya 2026-09-25 (fix **fanout servis 2023
> timeout**: index GIN trigram untuk `srvt_wodetail.nama_tasklist`, deteksi frasa `hasil
> analitik`, E2E TST_01/TST_02 3 tab sukses; lihat **§3bx**, commit `b193aa3`). Sebelumnya
> 2026-09-25 (fix **bug taxonomy**: `omzet`/`omset` dihapus dari pattern
> entitas `mobil` — keduanya **metrik**, bukan entitas, sehingga `omzet servis` kembali utuh ke
> domain servis; sekaligus mencatat fix frasa perbandingan 2-domain `c800a7e` — lihat **§3bv + §3bw**).
> Sebelumnya 2026-09-25 (reseed **thesaurus "TANGGAL OMZET SERVIS"** ke
> `tenant_vector_kb` — 9 baris lama ID 2518–2526 → 9 baris baru ID 2527–2535, total tabel **±0**,
> E2E omzet servis 2025 **Rp 14.650.498.858**; plus larangan `CROSS JOIN` di `susun_prompt_vanna`
> — lihat §3bq).
> Sebelumnya 2026-09-24 (**snapshot cabang kedua `SNAPSHOT_TST_02`** ditambahkan ke
> `backend/scripts/apply_kb_tenant.py` — bootstrap tenant baru TST_02 kini bisa dari skrip; hanya
> data + test, logika `SNAPSHOT_PER_BRANCH`/`--branch` sudah multi-cabang sejak §3bn — lihat §3bp).
> Sebelumnya 2026-09-24 (cleanup **teks lama KB live TST_01**: `tenants.knowledge_base` 2 path dikoreksi `SUM(srvt_wo.totalestimasibiaya)` → `SUM(srvt_faktur.grandtotal)` via SQL `jsonb_set` ber-guard + backup, E2E omzet servis 2025 **Rp 14.650.498.858** — lihat §3bo). Sebelumnya 2026-09-24 (cleanup sisa bug thesaurus: fix `seed_kb_3s.py` + `inspect_kb.py` + hapus 2 entri `sql_memory` E2E — lihat §3bn). Sebelumnya 2026-09-24 (fix(kb): reseed KB vektor — hapus 9 baris basi, migration 019 + E2E omzet servis 2025 Rp 14,65 M — lihat §3bm). Sebelumnya 2026-09-23 (dokumentasi saja, TANPA perubahan kode: **T-4/T-5/item baru eks-T-6b akhirnya TERDEFINISI** — rekonstruksi dari catatan sesi uji manual pemilik proyek, dinomori ulang & diverifikasi ke HEAD `2ad7c7a`; **T-7…T-12 DITUTUP** sebagai "tidak dapat direproduksi" (tidak ada definisi di repo, petunjuk `git log -S` = false positive `Etc/GMT-*`). Lihat **§6 butir 7–10** + catatan provenance §3bl. Sebelumnya 2026-09-22: HIGH-5/T-2+T-3: humanisasi pesan verifier 422, prompt contract SQL + repair hint per-gate — 929 test backend, 8 test frontend; lihat §3bj. Sebelumnya lagi: Sprint-1 Security Hardening SELESAI total: 14 commit logis — 12 temuan ditutup = 3 CRITICAL + 3 HIGH + 4 MEDIUM + 2 LOW, security header 4/4 + CSP terdiferensiasi + runner test frontend baru — backend 812 → 916 test (+104) & 5 test frontend `node --test`).

## 0. Cara cepat paham konteks (5 menit)

1. Baca `docs/PERANCANGAN-PIPELINE-AI-v2.md` — desain final yang disetujui owner (dua tier:
   Tier 1 constrained composer + Tier 2 verified text2sql, verifier 6 gerbang, SQL Memory,
   taxonomy kegagalan, rollout order). Dokumen v1 (`PERANCANGAN-PIPELINE-AI.md`) masih berisi
   acuan bentuk Knowledge Base (§3), model deployment, dan skalabilitas dasar.
2. Baca `Readme.md` untuk arsitektur umum, setup, dan ERD.
3. Keputusan owner yang mengikat (dari diskusi 2026-08-31):
   - Desain v2 disetujui sebagai dasar eksekusi, bertahap, wajib verifikasi tiap fase.
   - Default TANPA antrean persetujuan admin untuk SQL baru (mode `auto`, §7 v2) —
     keamanan dari verifier, bukan persetujuan manusia.
   - UI chat role `user` sudah ada (mock) — dibangun lebih dulu atas permintaan owner.

## 1. Urutan kerja yang disepakati (dari v2 §10)

```
F2.0  Knowledge base                 ← SELESAI (lihat §3)
F2.3' Verifier v2 (gerbang #1–#5)    ← SELESAI (lihat §3b)
F2.2  SQL Composer Tier 1             SELESAI (lihat 3c)
F2.4  Query Executor (gerbang #6)        SELESAI (lihat 3d)
F3    Chat API (Tier 1 + SQL Memory replay) SELESAI (lihat 3d)
F2.5  Presenter + Number Check        SELESAI (lihat 3e)
F2.6  Generator Tier 2 + Router       SELESAI (lihat 3f)
F2.7  Eval Harness Golden-Set         SELESAI (lihat 3g)
F3'   Few-Shot Learning + KB Global   SELESAI (lihat 3h)
F3.1  Quick Hardening Fondasi         SELESAI (lihat 3i)
F3.2  Global KB SSOT & Full CRUD      SELESAI (lihat 3j)
F4    UI chat lengkap (level keyakinan, lihat SQL, feedback)
F5    Mode laporan + export + PII Masking
F6    Hardening (Statistik DB, Redis rate limit, cache, metrik)
```

## 2. Status fase

| Fase | Status | Commit | Catatan |
|---|---|---|---|
| UI chat user (mock, data mockChat.js) | ✅ | `0b098fb` | Kontrak `askAssistant()` di `frontend/src/services/mockChat.js` — saat F3 tinggal tukar ke API nyata, UI tidak berubah |
| Draft desain v2 disetujui | ✅ | `0b098fb` | `docs/PERANCANGAN-PIPELINE-AI-v2.md` |
| **F2.0 Knowledge Base** | ✅ | (lihat git log) | KB = JSONB `tenants.knowledge_base`; endpoint admin CRUD + dry-run validate; 20 test unit; round-trip HTTP lolos; migration idempotent 2x |
| **F2.3' Verifier v2** | ✅ | (lihat git log) | Gerbang #1–#4 offline (`sql_guard.verify_sql`) + #5 EXPLAIN (`query_verifier.verify_query`); 30 kasus positif + 49 kasus serangan; 163 test lulus; `tabel_dilarang` KB terintegrasi |
| **F2.2 Composer** | selesai | (lihat git log) | `sql_composer.py`: `validate_plan` + `compose_sql` (deterministik, params $1..$n, auto-join FK path, preset waktu dari `now`, belt-and-suspenders `verify_sql`); 91 test baru (total 254); 4 cacat dari run terputus ditemukan & diperbaiki (lihat 3c) |
| **F2.4 + F3 Executor & Chat API** | selesai | `7b09158` | Pipeline end-to-end: planner LLM (retry 1x, config user>tenant>global) -> composer -> verifier -> executor (READ ONLY + timeout 10s + cap 500); POST /chat/query + GET /chat/history (guard user, isolasi allowed_branches, rate limit); sql_memory replay (verifier tetap jalan, auto-stale); 62 test baru (total 316); smoke nyata vs DB tenant (source=memory, rows nyata) |
| **F4 UI chat nyata + skema efektif** | selesai | `6961f3a` | UI chat -> POST /chat/query (badge keyakinan, Lihat SQL, Jawaban benar/salah); KB `tabel_diizinkan`+`kolom_dikecualikan` -> skema efektif per tenant (DB 2.387 tabel terkelola); prompt planner dipadatkan 37.648->9.109 chars (lolos TPM); live: Groq/GLM tier1 B + replay memory A |
| **F2.5 Presenter + Number Check** | selesai | `653ea0c` | `presenter.py`: ringkasan maks 2 kalimat + saran lanjutan; NUMBER CHECK id-ID (ribuan titik/desimal koma/persen) — angka karangan ditolak, 1x retry, fallback template; migration 007 (sql_memory.ringkasan+saran); replay pakai cache = 0 LLM, self-heal bila kosong; UI: paragraf ringkasan + chip saran; 385 test |
| **F2.6 Tier 2 Verified Text2SQL** | selesai | `238ad2d` | Generator 1-panggilan router tier1/tier2 + self-repair maks 2x (feedback verifier); flag `chat_tier2` per tenant (default OFF, toggle admin UI); tier2 = source tier2/Level C/attempts; replay tier2 dgn literal tanggal = MISS; fallback tier1 otomatis; 410 test |
| **F2.7 Eval Harness Golden-Set** | selesai | `2df6c41` | eval_cases (009) + eval_runs (010); jalankan_eval (persis/semantik/pelanggaran), status_gate pass>=95% & 0 pelanggaran; toggle Tier 2 kini wajib lolos gate; admin CRUD eval-cases + eval-run + riwayat; 458 test |
| **F3' Few-Shot & KB Global** | selesai | (lihat git log) | KB Global dari Vanna API (~2.407 docs) di-sync ke `global_knowledge_base` (migration 011); `muat_kb_gabungan` (global + per-tenant merge, tenant menang jika konflik); `fewshot_provider` (injeksi approved sql_memory + global examples ke prompt LLM); admin endpoints CRUD/sync global KB; 483 test |
| **F3.1 Quick Hardening Fondasi** | selesai | (lihat git log) | Strict Operator Normalization (anti-collision komparasi); Schema-Aware Few-Shot Filter (anti-halusinasi tabel asing); Cross-Tenant Isolation Test Suite; Penegakan token quota harian (HTTP 429) + Request Decision Trace di audit; 493 test |
| **F3.2 Global KB SSOT & Full CRUD** | selesai | (lihat git log) | Snapshot final Vanna (2.407 items tersimpan permanen); Backend CRUD lengkap (`POST /admin/global-kb/items` [extra=forbid], `PUT /items/{id}`, `GET /items/{id}`, `DELETE /items/{id}`); Frontend Admin Modal `GlobalKnowledgeBaseModal.jsx` (List, Search, Filter Kind, Pagination, Tambah, Edit, Hapus, Sync); 498 test |
| **F3.4 Mode Vanna & Penyatuan Mode AI** | selesai | `fc163f1` | Pure Vanna engine mandiri (`vanna_engine.py`); Hapus saran pertanyaan lanjutan (hemat token 70%); Format mata uang Rp otomatis; Penyatuan kontrol mode per-tenant di Admin Panel (`vanna` / `tier2` / `tier1`) via migrasi 012 (`chat_mode`); UI Chat User bersih; 513 test lulus |
| **Unified Vanna AI + pgvector** | selesai | `11c7701` | Single DB pgvector (384 dim all-MiniLM-L6-v2), dual-mode narasi (Executive vs 0-token Operasional + on-demand explain), Visualizer React (recharts + silent error boundary), Instant Training API, Timeout 15s + Semaphore(5), branch v2 diarsipkan; 519 test lulus |
| **Smart Domain Thesaurus Otomotif** | selesai | LIVE | Kamus istilah otomotif Indonesia (penjualan unit, servis/WO, sparepart, customer, periode), filter transaksi sah (batal=false & retur=false), alur 2-hop customer, vektorisasi pgvector GLOBAL, endpoint /sync-thesaurus; 527 test lulus |
| **Zero-Token Smart Insights & Chips** | selesai | LIVE | Engine analitik klien (Δ%, peak, bottom, total/avg) 0 token LLM + 3 chips rekomendasi kontekstual otomotif (sales, customer, workshop, spareparts); UI AssistantAnswerCard; 527 test backend lulus, build 0 error |
| **Interactive Clarification Loop** | selesai | LIVE | Mesin deteksi ambiguitas pra-eksekusi (clarification_engine.py, <10ms, 0 token LLM); ClarificationCard interaktif 2S (Unit Kendaraan vs Sparepart); 535 test backend lulus |
| **Proactive Multi-Table 3S (Query Fan-Out)** | selesai | LIVE | Single-shot multi-SQL prompt 3S (Sales, Service, Sparepart), eksekusi paralel asyncio.gather, ringkasan eksekutif gabungan, multi-tab switcher dinamis di UI; 542 test backend lulus, build 0 error |
| **Auto-Adaptive Visual Charts (0-Token)** | selesai | LIVE | Client-side Recharts 0 token, auto-default time-series (tren kuartal/bulan/tahun), toggle dinamis Bar vs Line chart, formatting sumbu eksekutif (rb/jt/M/T), isolasi per-tab 3S; 542 test backend lulus, build 0 error |
| **Ekspor Excel Berformat & Grafik Native + Pertanyaan Emas Dealer** | selesai | LIVE | Integrasi 32 KPI dealer dari acuan Design Dashboard (SPK, Unit Entry GR/BP, SA produktivitas, Stock Value, AR/AP Aging); Fitur ekspor Excel .xlsx dengan format akuntansi Indonesia & native openpyxl embedded chart; 548 test lulus, build 0 error |
| **Metrik Utilisasi AI Admin & Skenario Demo PKL (Opsi 5)** | selesai | LIVE | Dashboard analitik AI admin (overview, tren Recharts 7-hari, kuota token cabang real-time), modal ubah kuota cabang, dokumen panduan sidang PKL; 554 test backend lulus, lint 0 error, build 0 error |
| **Penyempurnaan Analisis Multi-Divisi** | selesai | LIVE | Koreksi skema riil dealer (srvt/pwt1/inv1), komparasi sejajar, smart context note, de-duplikasi chip; 557 test backend lulus |
| **Fix Format Mata Uang vs Kuantitas & Total Transaksi** | selesai | LIVE | Perbaikan deteksi kolom: hapus total_transaksi dari UANG_KEYWORDS, tambahkan kuantiti, transaksi, unit ke KUANTITAS_KEYWORDS di UI, smartInsights, dan Excel exporter; 557 test lulus |
| **Manajemen Riwayat Chat & Tabel Pintar** | selesai | `348ef57` | Sidebar riwayat multi-sesi (+ Chat Baru, ganti sesi, hapus riwayat per sesi / semua); Tabel cerdas di kartu jawaban (search filter, sorting kolom asc/desc, paginasi mini 10/25/50/semua, salin tabel TSV/Excel); Koreksi skema bengkel riil srvt_wo & srvt_wodetail (138k & 927k rows); Ekstraksi robust JSON SQL; 558 test lulus |
| **Redesign Anti-AI-Slop & Executive Command Deck** | selesai | `0d6b68e` | Instalasi 2 skill baru (anti-ai-slop-design & web-design-guidelines); Eliminasi pola AI slop (bot avatar raksasa, badge spam 0-token, tombol warna-warni inkonsisten); Command Deck 4 kartu analitis dealer; Precision Dossier & Tabular Numbers; 558 test lulus, lint 0 error, build 0 error |
| **Penerapan Claude Editorial Design System** | selesai | `d88610c` | Penerapan design system DESIGN-claude.md: palet terracotta #cc785c & warm canvas #faf9f5, tipografi Cormorant Garamond & Inter, Claude code-window-card dengan Apple window controls, category tabs, and active state cream; 558 test lulus, lint 0 error, build 0 error |
| **Restorasi Icon Bot Warm Coral & Struktur Narasi Analisis** | selesai | `d3e3a51` | Mengembalikan icon Bot warm coral di header & message bubble (menghilangkan kotak hitam [DMS] & [AI]), font ringkasan sans-serif tajam, dan pemecahan narasi analisis eksekutif menjadi paragraf terstruktur + callout rekomendasi tanpa efek semut berbaris |
| **Penyempurnaan Visual & UX Editorial** | selesai | `95a105f` | Warm user bubble (anti-pitch-black), palet chart terracotta #cc785c, deduplikasi judul toolbar, smart insights label Bulan (bukan Baris), prompt deck sans-serif, login card warm surface, tombol Coba Lagi pada error |
| **Redesign Sidebar History Chat Editorial & Fix Hydration** | selesai | `04ec492` | Redesign sidebar gaya Claude.ai (header compact h-14, button Percakapan Baru tactile, search terintegrasi, timestamp item, delete pill inline, empty state ramah); Fix parsing array getConversations agar riwayat ter-render nyata |
| **Floating Edge Handle Sidebar (Zero Layout Shift Navbar)** | selesai | `2b2cb55` | Menghapus tombol toggle dari navbar atas agar logo dan judul tidak pernah terdorong/bergeser; Menggantinya dengan Floating Edge Tab Handle di tepi layar kiri gaya Linear & Cursor |
| **Penyempurnaan Tipografi Sidebar, Arsip Percakapan & Polish UI/UX** | selesai | `a196fad` | Pembesaran font Arsip Percakapan (text-[15px] font-medium font-serif), mempertahankan font-normal khusus "Riwayat Chat" pada floating handle, restorasi font-medium/semibold pada aksi & active item, scrollbar ramping editorial di index.css, shortcut keyboard Ctrl+B / Cmd+B, dan animasi aktif tactile |
| **Eliminasi Badge Visual Ctrl+B & Perluasan Trigger Fan-Out Tiap Divisi** | selesai | `a25c07b` | Menghapus badge teks visual Ctrl+B dari floating handle (informasi tetap via hover title), menghapus cache memory tunggal #67, dan memperluas trigger regex fanout_engine untuk menangani typo 'peforma' & frasa 'tiap divisi' sehingga perbandingan performa antar divisi per tahun sukses terpecah ke 4 tab (Komparasi, Unit, Servis, Sparepart) |
| **Progressive Comparison (Gaya 1 -> Gaya 2) & Zero Emoji** | selesai | LIVE | Deteksi kueri periode (Gaya 1 tabel terpadu default + chart); ProactiveBreakdownOffer interaktif ke Gaya 2 (multi-tab rincian terpisah per periode tanpa jargon 3S); Penegakan 100% Zero-Emoji (SVG Lucide SplitSquareVertical, Calendar, Table2); 562 test backend lulus, lint 0 error, build 0 error |
| **Arsitektur Chatbot Percakapan Murni & Dynamic Multi-Query** | selesai | LIVE | Mode Percakapan Murni (0 SQL, 0 Table untuk salam, konsep bisnis dealer PKB/SPK/VIN, kapabilitas); Eliminasi pola 3S fan-out divisi & tombol ambiguitas pembajak kueri; Kueri analitik tunggal 1 tabel presisi; Dynamic Multi-Query berbasis permintaan nyata (tab judul kustom); 577 test lulus, lint 0 error, build 0 error |
| **Conversational AI Standar Gemini-Claude & Inline Markdown** | selesai | LIVE | Penanganan kueri konsultatif/hipotetis ("semisal semua data bisa?") 0 SQL; Multi-turn 5 riwayat percakapan; unforced json LLM streaming; Markdown inline formatter (**bold**, *italic*, code) editorial; 16/16 test skenario E2E lulus; 577 test lulus, lint 0 error, build 0 error |
| **Peta Database Otomatis (Eliminasi Manual JSON) & Penyelarasan Follow-Up Tester02** | selesai | LIVE | Auto-mapping 2.387 tabel via prefix ERP (vw_, srv, unt, stp, cari, glb, acct); Peta database dinamis; Resolusi amnesia follow-up 'data apa ini?' & 'tadi lu kasih data apa'; Pembersihan racun sql_memory (ID 82, 86, 87); 577 test lulus |
| **Transformasi Conversational AI Murni & Skema Agnostik** | selesai | LIVE | Eliminasi fake stepper pipeline di UI; Penahanan tombol ekspor Excel; Unified LLM conversational & SQL routing (0 crash ValueError); Database-agnostic schema context; 583 test backend lulus, lint 0 error, build 0 error |
| **Dialogue State Tracking (DST) & Direct Action Policy** | selesai | `a7e4371` | DST evaluasi_state_percakapan, direct action policy (no-stall), mechanical output guard anti-halusinasi tabel fiktif, penanganan kueri eksplanatori grafik jujur; 591 test backend lolos |
| **Executive Dossier Layout & Quick Operational Deck** | selesai | LIVE | Stacked Hybrid View (Grafik di atas + Tabel data di bawah, eliminasi friksi "loh grafiknya mana?"), 3-card Executive KPI Metric Banner (Total, Tren/Rata-rata, Rekor), Quick Operational Deck 1-klik di atas chat input, support 1-row smart insights; 591 test backend lolos, lint 0 error, build 0 error |
| **Analisis Domain 7 Role & Pemetaan Riil Database 2.387 Tabel** | selesai | LIVE | Dokumentasi ANALISIS-DOMAIN-ROLE-DEALER.md memetakan kebutuhan 7 role (Direksi, Finance, Accounting, Admin Head, Sales & Service Manager) ke tabel nyata demo_otobitzcloud (14k sales, 138k WO, 927k part/labor, 104k survey, AR/AP aging, dan dokumen STNK/BPKB); 648 test lulus |
| **Sprint-1 Security Hardening (branch `fix/sprint-1-security`)** | selesai | `9e0335c` | 14 commit logis (15 commit Git kode; LOW-5 dipecah `2975c90`+`2244809`; HEAD final `9e0335c`): CRITICAL-1 bypass verifier `/chat/export-excel`, CRITICAL-2 `/chat/train` admin-only, CRITICAL-3 intent dua-domain runtuh + tahun pembanding karangan (uji manual), HIGH-1 visibilitas SQL berbasis role, HIGH-2 security header + CSP + `redoc@2`, HIGH-3 alias kuantitas bukan Rupiah + biaya nol jujur (uji manual), MEDIUM-1/1b/1c anti-kebocoran exception, MEDIUM-3 badge periode jujur + gema dari SQL + delta dari 0 (uji manual), LOW-5 tahun dinamis backend, LOW-6 chip/tahun dinamis frontend; baseline backend 812 → 916 (+104) + runner frontend BARU `node --test` 5 test; 12 temuan ditutup (lihat §3bi) |
| **HIGH-5 (T-2 + T-3) — humanisasi verifier + prompt contract** | selesai | (lihat git log) | T-2: 422 verifier humanized (`message` awam + `debug_detail{gate,reason}`) di REST & SSE serta UI user (`errorChat.js`, tombol "Detail Teknis"); T-3: blok "KONSTRUKSI SQL YANG DILARANG" + generalisasi KM di `susun_prompt_vanna`, hint repair per-gate + repair maks 2x; backend 926 -> 929 (+3), frontend 5 -> 8 test `node --test` (lihat §3bj) |


## 3. Detail F2.0 (yang baru selesai) — penting untuk lanjutan

**Skema KB** (`tenants.knowledge_base`, JSONB, NULL = kosong):
```jsonc
{
  "glossary":      [{"istilah": "omzet", "arti": "SUM(penjualan.harga_deal)"}],
  "catatan_kolom": {"penjualan.harga_deal": "Harga final setelah negosiasi"},  // dict-of-string
  "nilai_map":     {"penjualan.metode_pembayaran": {"cash": "tunai"}},          // dict-of-dict
  "contoh_tanya":  [{"tanya": "omzet bulan ini", "tabel": ["penjualan"], "agg": "sum(harga_deal)", "time_range": "this_month"}],
  "tabel_dilarang": ["log_audit_internal"]
}
```

**File kunci:**
- `backend/app/services/knowledge_base.py` — `load_kb` (NULL/rusak → struktur kosong),
  `validate_kb(payload) -> (clean, errors)` (validasi ketat, error per indeks).
- `backend/app/routers/admin/knowledge_base.py` — `GET/PUT /admin/tenants/{branch}/knowledge-base`,
  `POST .../validate` (dry-run, tidak menyimpan). Guard: `require_admin_role` (pola sama router lain).
- `backend/sql/migrations/005_knowledge_base.sql` + `005_knowledge_base_rollback.sql`.
- Frontend: tombol "Knowledge Base" per baris tenant (`TenantConnectionsTable.jsx`) →
  `KnowledgeBaseModal.jsx` (textarea JSON + tombol Validasi/Simpan).
- `backend/init_db.py` — +guard: file `*_rollback.sql` di-skip oleh loop migrasi.

**Keputusan kecil yang sudah diambil (jangan diubah tanpa alasan):**
- `catatan_kolom` = dict-of-string, `nilai_map` = dict-of-dict (mengikuti bentuk v1 §3).
- Field tak dikenal = error validasi (bukan diabaikan).
- `tabel_dilarang` HANYA disimpan — integrasi ke whitelist verifier adalah bagian F2.3'.
- Endpoint validate tidak mengecek eksistensi tenant (dry-run murni).
- `updated_at` yang ditampilkan = `tenants.updated_at` (bukan khusus KB).

## 3b. Detail F2.3' (yang baru selesai) — penting untuk lanjutan

**File kunci:**
- `backend/app/services/sql_guard.py` — DUA API dalam satu file:
  - `validate_readonly_query(sql, allowed_tables)` (F2.3 lama) **tidak diubah sama sekali**
    (kompatibel pemanggil lama; saat ini hanya dipakai test).
  - `verify_sql(sql, schema_config, kb_forbidden=None, budget=None) -> Verdict`
    (F2.3') — gerbang offline #1–#4, TANPA DB. Verdict = `{ok, gate, reason, detail}`;
    `gate` = `"bentuk"|"whitelist"|"profil"|"budget"` (None bila lolos);
    `detail["final_sql"]` = SQL siap eksekusi (LIMIT 500 dipaksa).
- `backend/app/services/query_verifier.py` — `verify_query(sql, schema_config,
  tenant_conn_factory, kb_forbidden=None)` — gerbang #1–#4 lalu #5 EXPLAIN
  pre-flight (`EXPLAIN (FORMAT JSON)`; cost ≤ 100_000, rows ≤ 500_000;
  EXPLAIN gagal = TOLAK). TIDAK mengeksekusi query (itu F2.4, gerbang #6).
- `backend/tests/conftest.py` — fixture `schema_config_dealer` (bentuk
  `schema_config_json` ala dealer_dummy: 5 tabel + FK), dipakai test verifier tanpa DB.
- `backend/tests/test_sql_guard.py` — + `TestVerifierV2` (30 positif, 49 serangan).
- `backend/tests/test_query_verifier.py` — gerbang #5 dengan fake conn factory (11 test).

**Keputusan teknis yang diambil (review bila perlu):**
- Nama gerbang Verdict pakai bahasa Indonesia: `bentuk`, `whitelist`, `profil`,
  `budget`, `explain` — nyambung dengan audit log & self-repair (reason = umpan balik).
- Profil fitur `SQL_FEATURE_PROFILE_V1` (dict publik + `PROFILE_VERSION`):
  whitelist node AST sqlglot (struktur/agregasi/fungsi string & tanggal umum
  postgres) + `exp.Anonymous` eksplisit hanya `replace` + denylist eksplisit
  (pg_sleep, dblink, pg_read_file, pg_ls_dir, lo_import/export, DDL/DML,
  RECURSIVE, UNION dedup, CROSS JOIN, window function, HAVING, OFFSET, EXISTS).
  Node AST yang tidak tercantum = tolak (default-deny).
- Kolom divalidasi per-scope postgres: unquoted = case-insensitive, quoted =
  case-sensitive. Kolom unqualified ambigu dalam satu scope = tolak (minta
  kualifikasi). Korrelasi subquery ke scope luar diizinkan; korrelasi MELINTASI
  batas CTE dihentikan (sesuai semantik postgres).
- CTE/subquery ber-`SELECT *`: kolom output tidak bisa diinfer → fallback
  "kolom ada di tabel basis di dalam body-nya"; ambiguitas yang tak pasti
  diserahkan ke gerbang #5 (EXPLAIN mengecek DB sungguhan, fail-closed).
- JOIN wajib ON/USING dan kedua sisi harus terhubung FK skema (dua arah);
  self-join tabel yang sama diizinkan; JOIN dengan CTE/subquery dilewati dari
  cek FK (biayanya ditangkap gerbang #4/#5).
- Budget default: kedalaman_ast 12 (semua node termasuk daun — konservatif),
  join 6, CTE 4, UNION 3; bisa dioverride per panggilan (`budget={...}`).
- `tenant_conn_factory` = async callable () -> koneksi; verifier TIDAK menutup
  koneksi (pemilik pool yang mengelola) — kontrak terdokumentasi di docstring.

## 3c. Detail F2.2 SQL Composer (yang baru selesai) - penting untuk F3

**Kontrak rencana JSON (dipakai prompt planner F3):**
```jsonc
{
  "tables":   ["penjualan", "kendaraan"],   // >=1; tables[0] utama; sisanya via FK path
  "columns":  ["penjualan.tanggal", {"agg": "SUM", "column": "penjualan.harga_deal", "alias": "omzet"}],
  "filters":  [{"column": "penjualan.metode_pembayaran", "op": "eq", "value": "cash"}],
  "time_range": {"field": "penjualan.tanggal", "preset": "this_month"},  // ATAU {"field", "from", "to"}
  "group_by": ["kendaraan.merek"],
  "order_by": [{"by": "omzet", "dir": "DESC"}],  // by = alias SELECT atau kolom tabel
  "limit": 50,                                // clamp 1..500; default 200
  "distinct": false
}
```

**API:**
- `validate_plan(plan, schema_config) -> (clean_plan, errors)` - ketat, error per indeks.
- `compose_sql(plan, schema_config, now=None) -> {"sql", "params", "used_tables", "limit"}`
  - DETERMINISTIK (plan+now sama -> SQL byte-identik); urutan bagian selalu
    SELECT->FROM->JOIN->WHERE->GROUP BY->ORDER BY->LIMIT.
  - SEMUA nilai jadi parameter asyncpg $1..$n (urut: filter lalu time_range) -
    SQL string TIDAK PERNAH memuat nilai literal (injection via value terbukti aman).
  - Preset waktu dihitung dari `now` yang DI-INJECT pemanggil (keputusan TZ di pemanggil;
    preset tanpa now = error). `now` beda -> hanya PARAMS yang berubah, teks SQL sama.
  - Kolom wajib qualified `tabel.kolom`; tabel perantara auto-join via BFS FK path.
  - Belt-and-suspenders: hasil wajib lolos `verify_sql()` (sql_guard) - composer yang
    benar selalu lolos; gagal = raise (bug composer, bukan lubang keamanan).
  - `ganti_placeholder_null(sql)` HANYA untuk verifikasi offline (node Parameter belum
    terdaftar profil verifier v1) - JANGAN untuk eksekusi.

**Bug yang ditemukan & diperbaiki saat audit (file dari run terputus):**
1. `_fk_join_chain`: loop kedalaman meng-unpack entri root `{root: None}` -> TypeError
   (observed via smoke test). Fix: guard `entri is None`.
2. Cacat A: `validate_plan` membuang `value` filter di clean plan -> compose selalu gagal.
3. Cacat B1/B2: `op`/`preset` bertipe unhashable (mis. list) memicu TypeError, bukan
   error validasi. Fix: guard tipe -> masuk daftar errors.

**Test**: `backend/tests/test_sql_composer.py` - 91 kasus (32 fungsi, sebagian parametrize):
positif (semua preset, FK chain 3 tabel, auto-join perantara, clamp, distinct, field
presentasional tak memengaruhi SQL, urutan params), negatif (skema asing, agg/op asing,
alias jahat, field asing, FK tak terhubung & tak berarah, preset tanpa now, injection
masuk params bukan SQL), determinisme byte-per-byte.

## 3d. Detail F2.4 + F3 (yang baru selesai) - penting untuk F4/F2.5

**Alur POST /chat/query** (guard `require_user_role`, admin=403):
  body {question, branch_code} -> cek allowed_branches token (403) -> rate limit 10/60dtk
  -> load tenant by branch (join tenants+db_connections; 409 bila tak ada/nonaktif/belum
  introspeksi) -> resolve ai_config user>tenant>global (503 bila kosong)
  -> normalisasi pertanyaan (lowercase, tanda baca->spasi, collapse)
  -> memory HIT (approved): verify_and_execute SQL tersimpan (VERIFIER TETAP JALAN),
     params dihitung ulang dari plan_json (jendela waktu relatif); komposisi ulang !=
     SQL tersimpan / verifier menolak -> status stale + lanjut MISS
  -> MISS: plan_query (LLM #1, injectable llm_call_fn, retry 1x dgn feedback; PlanningError=502)
     -> compose_sql (now=TZ server) -> verify_and_execute -> upsert sql_memory pending
  -> conversation per user+branch + 2 pesan (assistant menyimpan SQL+rows JSON)
  -> audit SELALU (sukses/rejected/error) -> response {source, confidence, sql, params,
     columns, rows, row_count, truncated, duration_ms}

**Keputusan penting:**
- SQL berparameter: profil verifier v1 belum kenal node Parameter -> gerbang #1-#5 dijalankan
  pada teks NULL (ganti_placeholder_null); SEBELUM eksekusi struktur SQL asli dibuktikan
  identik dgn final_sql (parse, Parameter->Null, bandingkan render) - fail-closed.
- Konversi JSON: Decimal->float, date/datetime->ISO str, UUID/bytes->str.
- Row cap: fetch row_cap+1; lebih -> truncated=true (baris ke-501 dibuang).
- TenantPoolManager: LRU maks 8 pool, max_size=2, idle sweep 600dtk lazy; close_all saat
  shutdown; kredensial Fernet dari db_connections; interface tunggal (siap deployment B).
- Memory write: upsert berkunci (tenant, pertanyaan_ternormalisasi, sql); status tidak
  pernah diturunkan. Konfirmasi pending->approved = F4 (tombol 'Jawaban benar') / admin.
- Error map: PlanningError 502; verifier tolak 422 (gate+reason); timeout 504; tanpa
  config 503; tenant bermasalah 409; semua ter-audit.

**Bug yang tertangkap saat integrasi nyata (bukti smoke):**
1. Komentar migration 006 memuat ';' - jebakan 4.2 (sudah didokumentasi, terulang lagi).
2. get_pool mencari kunci 'id' vs baris join 'db_connection_id' - diterima keduanya.
3. _buat_pool KeyError 'id' - cid diresolusi eksplisit.
4. json.dumps pesan assistant gagal krn params berisi date - konversi sebelum simpan.

**Bukti integrasi nyata**: init_db 2x idempotent (006 ter-apply); uvicorn :8010; login
user_jkt; seed 1 entri approved; POST /chat/query -> source=memory, confidence=A,
rows=[[2]] (DB tenant aleza-si); admin 403; history 6 pesan; audit 3 sukses;
times_used=3; normalisasi tahan kapitalisasi & tanda baca. Jejak smoke dibersihkan.

**Belum dikerjakan (urutan berikutnya)**: F4 UI chat nyata (tukar askAssistant mock ->
POST /chat/query; tampilkan SQL+confidence; tombol 'Jawaban benar' -> endpoint konfirmasi
memory pending->approved); F2.5 presenter LLM #2 + number check; Tier 2 + eval harness.

## 3e. Detail F2.5 + status LIVE (2026-09-01)

- Sistem LIVE: UI browser -> chat API -> planner (GLM 5.3-flash via B.AI utk tester01;
  Groq pernah dipakai) -> composer -> verifier -> executor -> presenter -> DB Backup nyata
  (2.387 tabel). Data & jawaban tervalidasi live.
- Skema efektif per tenant: KB `tabel_diizinkan` (wajib utk skema besar; >150 tabel tanpa
  allowlist = 422 gate skema) + `kolom_dikecualikan` (sembunyikan kolom sensitif).
- Prompt planner padat: kolom `nama:tipe` satu string per tabel + FK `kol -> tabel.kol` +
  peta tipe singkat; 37.648 -> 9.109 chars (76% hemat) utk 11 tabel x 70 kolom.
- Presenter: LLM #2 ringkasan maks 2 kalimat + 2-3 saran; NUMBER CHECK mekanis id-ID;
  karangan -> retry 1x -> fallback template (fail-open, tidak pernah menggagalkan query);
  ringkasan di-cache di sql_memory (migration 007) -> replay 0 LLM; metode response:
  llm | template | cache.
- Konfigurasi AI: user > tenant > global; B.AI rate limit harian bisa 503
  (activity_cost_limit_reached) — error ter-audit; pemakaian live menyusul konfigurasi
  admin (UI chat sudah dipakai user nyata untuk pertanyaan pembelian/penjualan/customer).

## 3f. Detail F2.6 Tier 2 (arsitektur v2 KOMPLET)

- `tier2_generator.generate_sql`: SATU panggilan LLM -> {"tier":1,"plan":...} atau
  {"tier":2,"sql":...}; tier2 diverifikasi `verify_query` (EXPLAIN via conn_factory);
  gagal -> self-repair maks 2x (feedback gate+reason+output lama) -> Tier2Error.
- Pipeline: flag `tenants.chat_tier2` (default OFF; toggle POST /admin/tenants/{b}/tier2;
  GET admin tenants menyertakan flag). Flag ON: generator dipanggil dulu; tier1 hasil
  compose di-reuse (tidak compose 2x); tier2 -> verify_and_execute ULANG (defense in
  depth) -> source=tier2, confidence=C, attempts=N -> memory pending (sumber=tier2,
  plan_json={"tier2":true}) -> presenter normal. Tier2Error -> fallback alur tier1 lama;
  dua2nya gagal -> 502 pesan gabungan.
- Replay tier2: SQL dengan literal tanggal (regex YYYY-MM-DD / ::date) = MISS tanpa
  menghapus baris (anti data basi); tanpa literal -> replay normal (verify ulang).
- UI: chip 'Tier 2 ON/OFF' per tenant (Admin), badge 'SQL Kompleks (Level C)' +
  'N percobaan' di chat.
- BELUM: eval harness golden-set (gate aktivasi otomatis), metrik mingguan, kuota token.

## 3g. Detail F2.7 Eval Harness (2026-09-02)

- Golden set per tenant: tabel `eval_cases` (pertanyaan + sql_harapan; sql_harapan wajib
  lolos verify_sql saat dibuat/diedit — golden set salah tidak boleh masuk).
- `POST /admin/tenants/{b}/eval-run`: jalankan_eval memanggil pipeline internal per case
  (tanpa presenter), bandingkan SQL final vs harapan: `persis` (normalisasi: lowercase,
  spasi, kutip-ganda, LIMIT implisit) atau `semantik` (eksekusi keduanya, bandingkan hasil
  maks 20 baris, params dipakai utk SQL pipeline). Pelanggaran verifier dihitung terpisah.
- Snapshot ke `eval_runs`; `GET eval-runs?limit=5` riwayat.
- GATE: `status_gate` — Tier 2 hanya boleh diaktifkan bila run terakhir pass_rate>=95%
  & 0 pelanggaran; toggle menolak 400 + pesan alasan (belum pernah run -> 'jalankan eval
  dulu'). Ini melaksanakan janji v2 §8 secara mekanis.
- Alat regresi: eval TIDAK mengubah state (memory tidak di-stale saat eval).
- Sisa roadmap desain v2: hanya F5 (laporan+export PDF) & F6 (hardening: kuota token,
  Redis rate limit, cache skema, metrik mingguan) — keduanya peningkatan, bukan fondasi.

## 3h. Detail F3' Few-Shot Learning & KB Global (2026-09-02)

- **KB Global dari Vanna API (`http://103.179.57.59:8000`)**:
  - `vanna_sync.py`: endpoint `POST /login` (form auth 303 redirect) + `GET /api/kb/items`
    (pagination 100/page). Upsert idempotent ke tabel `global_knowledge_base` (migration 011).
    2.407 item (2.399 text + 8 SQL examples) ter-sync bersih tanpa error.
  - `global_kb.py`: router admin `POST /admin/global-kb/sync`, `GET /admin/global-kb/stats`,
    `GET /admin/global-kb/items`, `DELETE /admin/global-kb/items/{id}` (guard `require_admin_role`).
- **KB Merger (`muat_kb_gabungan` di `knowledge_base.py`)**:
  - Menggabungkan KB global + KB per-tenant secara transparan sebelum masuk pipeline.
  - Aturan konflik: KB tenant SELALU menang atas KB global (glossary, catatan_kolom, nilai_map).
  - Filtering skema: text global `Table X columns: ...` disaring sesuai `schema_tables` tenant
    (hanya tabel relevan yang masuk prompt).
  - Kontrol akses (`tabel_dilarang`, `tabel_diizinkan`, `kolom_dikecualikan`): HANYA dari tenant.
- **Few-Shot Provider (`fewshot_provider.py`)**:
  - Mengambil contoh nyata yang sudah terbukti benar dari:
    1. `sql_memory` (approved, per-tenant, prioritas utama, times_used DESC)
    2. `global_knowledge_base` (kind='example', mengisi sisa slot hingga `fewshot_max_examples`)
  - Diinjeksi ke prompt LLM planner & tier2 generator (`build_user_prompt`) sebagai section
    `CONTOH PERTANYAAN & JAWABAN YANG SUDAH TERBUKTI BENAR`.
  - Backward compatible: fallback otomatis jika pemanggil mock lama tidak menyediakan parameter `fewshot`.
- **Hasil Verifikasi**: 483 tests passed (25 test baru: test_kb_merger, test_fewshot_provider, test_vanna_sync, test_query_planner), compileall exit 0, init_db 2x idempotent, frontend lint 0 error & build exit 0.

## 3i. Detail F3.1 Quick Hardening Fondasi (2026-09-02)

- **Strict Operator Normalization (`chat_pipeline.normalisasi_pertanyaan`)**:
  - Mengonversi operator komparasi dan aritmatika (`>=`, `<=`, `!=`, `>`, `<`, `=`, `+`, `%`)
    menjadi token eksplisit (`_gte_`, `_lte_`, `_neq_`, `_gt_`, `_lt_`, `_eq_`, `_plus_`, `_pct_`)
    sebelum strip tanda baca. Mencegah collision fatal SQL memory replay (mis. `omzet > 100` vs `omzet < 100`).
- **Schema-Aware Few-Shot Filtering (`fewshot_provider.py`)**:
  - `ambil_fewshot_global` mengekstrak tabel dari SQL contoh via regex `_TABLE_REF_RE` (`FROM`/`JOIN`)
    dan membandingkannya dengan `schema_tables` tenant. Contoh SQL yang menyebut tabel asing
    (mis. tabel Otobitz `untt_pembelian` pada database `aleza-si`) otomatis di-skip untuk mencegah
    halusinasi nama tabel/kolom pada prompt LLM.
- **Cross-Tenant Isolation Test Suite (`tests/test_cross_tenant_isolation.py`)**:
  - Menguji perimeter keamanan multi-tenant:
    - User query cabang di luar `allowed_branches` -> 403 Forbidden.
    - User confirm/reject `memory_id` milik tenant lain -> 404 Not Found (zero-leak).
    - User akses `chat_history` cabang lain -> 403 Forbidden.
    - Test collision operator & schema-aware filtering.
- **Penegakan `daily_token_quota` & Request Decision Trace**:
  - Pipeline memeriksa `daily_token_quota` tenant terhadap pemakaian non-memory hari ini. Jika kuota habis,
    mengembalikan HTTP 429 Too Many Requests yang informatif (Memory HIT tetap diizinkan).
  - Kolom `ai_json_filter` di `audit_logs` kini menyimpan `trace` terstruktur (`memory_hit`, `tier_selected`,
    `tables_effective`, `fewshot_injected`, `presenter_method`) untuk observabilitas dan debugging instan di produksi.
- **Hasil Verifikasi**: 493 tests passed (+10 test baru), compileall exit 0, frontend lint 0 error, build exit 0.

## 3j. Detail Global KB SSOT & Full CRUD Admin (2026-09-02)

- **Pemutusan Ketergantungan Live Vanna API (SSOT PostgreSQL)**:
  - Eksekusi snapshot seed final: 2.407 item (2.399 text + 8 SQL examples) ter-upsert permanen ke tabel core `global_knowledge_base`.
  - Sistem AI tidak lagi memerlukan Vanna API saat runtime (sepenuhnya membaca DB internal `global_knowledge_base`).
- **Backend CRUD Endpoints (`global_kb.py`)**:
  - `POST /admin/global-kb/items` (status 201): Buat item manual baru (`kind`, `content`, `question`, `sql_example`, `metadata`). Validasi ketat Pydantic `extra='forbid'`.
  - `GET /admin/global-kb/items/{id}`: Ambil detail single item untuk view/edit.
  - `PUT /admin/global-kb/items/{id}`: Update item existing dengan auto `updated_at`.
  - `DELETE /admin/global-kb/items/{id}`: Hapus item dari Global KB.
  - `GET /admin/global-kb/items` & `/admin/global-kb/stats` & `POST /admin/global-kb/sync`: Tetap dipertahankan untuk backward-compatibility.
- **Frontend Admin Modal (`GlobalKnowledgeBaseModal.jsx`)**:
  - Header dengan ringkasan status statistik (Total, Text, Example).
  - Search kata kunci dan filter Kind (`Semua`, `Teks`, `Contoh SQL`) dengan pagination.
  - Tabel items dengan indikator Badge, preview Q->SQL monospace, dan tombol aksi Edit / Hapus per baris.
  - Form Modal Create & Edit dengan validasi jenis item (field question/sql kondisional).
  - Dialog konfirmasi hapus aman.
  - Tombol "Global KB" di toolbar tab `TenantsTab.jsx` admin.
- **Hasil Verifikasi**: 498 tests passed (5 test baru: `test_global_kb_crud.py`), compileall exit 0, frontend lint 0 error, build exit 0, uji manual chat memory replay status 200 Level A.

## 3k. Detail F3.3 Virtual Foreign Keys (relasi_tabel) di Knowledge Base (2026-09-02)

- **Akar Masalah**:
  - Database DMS/ERP produksi nyata (seperti `backup_demo_otobitzcloud` dengan 2.387 tabel) memiliki **0 foreign key constraints fisik di PostgreSQL** karena relasi dijaga pada logika aplikasi.
  - Akibatnya, Tier 1 Deterministic SQL Composer melempar `SqlComposerError: tidak ada FK path dari 'tabel_a' ke: tabel_b` saat pertanyaan membutuhkan multi-tabel `JOIN`.
- **Solusi Virtual FK (`relasi_tabel`) di Knowledge Base**:
  - Menambahkan field `relasi_tabel` pada skema KB: `[{"tabel": "...", "kolom": "...", "merujuk_tabel": "...", "merujuk_kolom": "..."}]`.
  - Didukung penuh di `knowledge_base.py` (`KNOWN_KEYS`, `EMPTY_KB`, `_validate_relasi_tabel`, `_SECTION_VALIDATORS`).
  - Helper non-mutatif `suntikkan_relasi_ke_skema(schema_config, relasi_tabel)` menyuntikkan relasi virtual ke `schema_config["tables"][tabel]["foreign_keys"]` pada runtime.
  - Terintegrasi otomatis di `chat_pipeline.py` dan `eval_runner.py` setelah pemotongan skema efektif (`_siapkan_skema_efektif`).
  - Prompt LLM planner (`_skema_ringkas`) otomatis menampilkan relasi virtual ini (`kolom -> tabel.kolom`) sehingga AI dapat merencanakan join multi-tabel dengan presisi.
  - Zero DDL impact: tidak perlu memodifikasi database klien (`ALTER TABLE ADD CONSTRAINT`).
- **Seed Relasi Standar Otobitz DMS**:
  - `untt_pembelian.norangka` <-> `untt_datakendaraan.norangka`
  - `untt_penjualan.norangka` <-> `untt_datakendaraan.norangka`
  - `untt_penjualan.kode_customer` <-> `glbm_customer.nomor`
  - `untt_penjualan.kode_cabang` <-> `glbm_cabang.kode`
  - `srvt_wo.kode_cabang` <-> `glbm_cabang.kode`
- **Hasil Verifikasi**: 502 tests passed (+5 test baru: `test_virtual_fk.py`), compileall exit 0, frontend lint 0 error & build exit 0.

### 3h. Standardisasi Fitur Sortir di Seluruh Tabel Admin (Frontend & Backend)

- **Masalah**: Sebelumnya, fitur sortir kolom hanya tersedia pada tab *Perusahaan & Cabang* (`CompaniesTable` & `BranchesTable`), sementara tabel lain di panel admin belum memiliki sortir.
- **Implementasi**:
  1. **Komponen Reusable `SortIcon.jsx`** (`frontend/src/components/Admin/common/SortIcon.jsx`): Menyatukan ikon indikator netral (`ChevronsUpDown`), ascending (`ArrowUp`), dan descending (`ArrowDown`) dengan token tema proyek (`text-primary`, `text-muted`).
  2. **DatabaseRegistryTable**: Menambahkan sortir kolom `Nama` (`name`), `Host` (`db_host`), `Database` (`db_name`), `Dipakai` (`used_by`), `Status` (`is_active`), dan `Koneksi` (`connection`).
  3. **TenantConnectionsTable**: Menambahkan sortir kolom `Cabang` (`branch_code`), `Database` (`db_name_label`), `Lokasi` (`db_host`), dan `Status` (`status`).
  4. **UsersTab**: Menambahkan sortir kolom `Username` (`username`), `Email` (`email`), `Role` (`role`), `Akses Cabang` (`branches`), dan `Status` (`is_active`).
  5. **AIConfigTab**: Menambahkan sortir kolom `Scope` (`scope`), `Provider / Type` (`provider`), `Model` (`model`), `Temp.` (`temperature`), dan `Status` (`status`).
  6. **AuditLogTab & Backend `audit_logs.py`**: Mendukung sortir *server-side* menyeluruh dengan parameter `sort_by` dan `sort_dir`. Backend memvalidasi kolom terhadap whitelist ketat (`created_at`, `user_name`, `branch_code`, `execution_time_ms`, `status`) dan arah (`ASC`/`DESC`) untuk keamanan penuh dari SQL injection.
  7. **GlobalKnowledgeBaseModal**: Menambahkan sortir pada kolom `ID` (`id`), `Jenis` (`kind`), dan `Konten` (`content`).
- **Hasil Verifikasi**:
  - Backend: 507 passed (+2 unit tests baru `test_audit_logs_sort.py`), `compileall app` exit 0.
  - Frontend: `npm run lint` exit 0 (0 error), `npm run build` exit 0.
  - Live Web Testing (Chrome DevTools): Teruji interaktif klik header A-Z dan Z-A pada seluruh tabel admin di browser.

### 3l. Detail F3.4 Mode Vanna, Penghematan Token, dan Penyatuan Mode AI di Admin Panel (2026-09-03)

- **Latar Belakang & Kebutuhan Bisnis**:
  - Kebutuhan kecepatan respons dan keluwesan kueri setara sistem Vanna saingan (`http://103.179.57.59:8501/`) untuk demo dan kebutuhan komparasi data.
  - Permintaan penghematan token maksimal (memangkas pemborosan token output yang tidak perlu).
  - Penyatuan arsitektur pemilihan mode (Opsi 1): Admin menentukan kebijakan mode AI per tenant/cabang, dan antarmuka User Chat tetap bersih dan bebas kebingungan teknis.
- **Implementasi Teknis**:
  1. **Engine Pure Vanna (`backend/app/services/vanna_engine.py`)**:
     - Template prompt standar resmi Vanna (`You are a Postgres expert...`).
     - Konteks skema ditarik dinamis dari 2.409 dokumen DDL/teks di `global_knowledge_base`.
     - Single-call LLM: AI menulis SQL teks bebas, dieksekusi langsung ke tenant database (dengan statement timeout 30s).
     - Ringkasan naratif deterministik otomatis tanpa pemanggilan LLM kedua (hemat token 100% pada fase presenter).
     - Menghasilkan SQL dan data yang **100% identik** dengan Vanna saingan (terbukti pada kueri agregasi 2025 vs 2026: 2.332 vs 1 transaksi).
  2. **Penghematan Token**:
     - Menghapus instruksi pembuatan pertanyaan lanjutan (`saran`) dari presenter LLM dan UI.
     - Memotong konsumsi token sebesar >70% (~900 token vs ~3.300 token sebelumnya) dan memangkas latensi dari 62 detik menjadi ~6-9 detik.
  3. **Format Mata Uang Rupiah (`Rp `)**:
     - Normalisasi nilai numerik mentah dari database (membersihkan notasi ilmiah `5.0E+5` menjadi integer `500000`).
     - Fungsi pendeteksi otomatis kolom mata uang di `AssistantAnswerCard.jsx` yang memformat nilai angka menjadi `Rp 20.312.027` dan `Rp 500.000` dengan pemisah ribuan standar Indonesia.
  4. **Penyatuan Mode AI di Admin Panel (Opsi 1)**:
     - Migrasi `012_tenant_chat_mode.sql` (idempotent, rollback aman): menambahkan kolom `tenants.chat_mode VARCHAR(20) NOT NULL DEFAULT 'vanna'`.
     - Endpoint baru: `POST /admin/tenants/{branch_code}/mode` (`vanna`, `tier2`, `tier1`).
     - Jika memilih `tier2`, tetap diverifikasi oleh gate evaluasi golden-set ($\ge 95\%$).
     - Kompatibilitas mundur: endpoint `POST /admin/tenants/{branch_code}/tier2` tetap berjalan sinkron.
     - UI Admin `TenantConnectionsTable.jsx`: Selector dropdown mode AI per cabang (`⚡ Mode Vanna`, `🛡️ Tier 2 (Kompleks)`, `🔒 Tier 1 (Standar)`).
     - UI User `UserWorkspace.jsx`: Bersih dari tombol teknis switcher mode; otomatis mengeksekusi sesuai konfigurasi cabang di backend.
- **Hasil Verifikasi**:
  - Backend: **513 passed in 11.69s** (+4 unit tests di `test_vanna_engine.py`, +2 di `test_tenant_mode.py`), `compileall app` exit 0.
  - Database: Migrasi 012 idempotent (sukses dijalankan 2x berturut-turut).
  - Frontend: `npm run lint` exit 0 (0 error), `npm run build` exit 0.
  - End-to-End Live Test: Perubahan mode di admin langsung mengatur alur routing di chat query secara transparan.

### 3m. Penyelesaian Relasi Database Riil, Pembersihan KB, Rebranding Sinkronisasi Skema Bebas Copyright, dan Koreksi Formatting (2026-09-04)

- **Latar Belakang & Masalah**:
  1. Relasi fiktif di Knowledge Base cabang `TST_01` (`untt_penjualan.kode_customer -> glbm_customer.nomor`) menyebabkan query analitik customer selalu gagal (502 Tertahan) karena kolom `kode_customer` fisik tidak ada di tabel `untt_penjualan`.
  2. Adanya key dictionary bersarang di `catatan_kolom` (`untt_penjualan: {...}`) yang melanggar skema `table.column: string`.
  3. Tombol dan teks sinkronisasi pada modal Global Knowledge Base masih mencantumkan nama pihak ketiga ("Sync dari Vanna", "Vanna API") sehingga rentan copyright issue.
  4. Kolom kuantitas/hitungan transaksi (`jumlah_penjualan`) salah diformat menjadi mata uang (`Rp 322`), dan kolom perbandingan finansial musiman (`semester_1_2025`) belum memunculkan prefix `Rp`.
- **Implementasi Solusi**:
  1. **Relasi Riil Penjualan ke Customer (Otobitz Dealer Domain)**:
     - Hasil introspeksi view `vw_untt_penjualan`: Penjualan unit kendaraan dibuat berdasarkan Surat Pesanan Kendaraan (SPK).
     - Alur 2-hop sah: `untt_penjualan.nomor_pesanan -> untt_pesanankendaraan.nomor` lalu `untt_pesanankendaraan.nomor_customer -> glbm_customer.nomor`.
     - Ditambahkan `untt_pesanankendaraan` dan view `vw_untt_penjualan` ke `tabel_diizinkan` cabang `TST_01`.
     - Didaftarkan relasi formal pada `relasi_tabel` dan diperbarui prioritas heuristik join di `sql_composer.py` (`nomor_pesanan`, `nomor_customer`).
  2. **Pembersihan Knowledge Base**:
     - Dihapus relasi fiktif `untt_penjualan.kode_customer`.
     - Dirapikan struktur `catatan_kolom` menjadi format standar kolom terpisah.
     - Diverifikasi seluruh 2.409 entri Global KB bersih dari nama merek/copyright pihak ketiga.
  3. **Rebranding Fitur Sinkronisasi Bebas Copyright**:
     - `GlobalKnowledgeBaseModal.jsx`: Tombol diganti menjadi **"Sinkronisasi Skema"**, tooltip menjadi **"Sinkronisasi ulang kamus skema dan aturan bisnis sistem"**, dan pesan error/empty state dibersihkan dari nama eksternal.
     - `global_kb.py`: Pesan error dan docstring diselaraskan sebagai modul kamus skema internal enterprise.
  4. **Koreksi Formatting Angka & Mata Uang (`AssistantAnswerCard.jsx`)**:
     - Ditambahkan `KUANTITAS_KEYWORDS` (`jumlah`, `qty`, `count`, `cnt`, `banyak`, `total_unit`, `unit`, `frekuensi`) sehingga kolom seperti `jumlah_transaksi` dan `jumlah_penjualan` tidak diberi prefix `Rp` (tampil murni `350` atau `349`).
     - Ditambahkan regex deteksi periode musiman (`semester_...`, `kuartal_...`) dengan threshold nominal besar ($\ge 100.000$) sehingga kolom `semester_1_2025` berformat rapi `Rp 40.299.000.000`.
- **Hasil Verifikasi**:
  - Backend: **514 passed in 11.29s**, `compileall app` exit 0.
  - Frontend: `npm run lint` exit 0 (0 error), `npm run build` exit 0.
  - Live Testing:
    - Query perbandingan penjualan vs pembelian: `jumlah_transaksi` tampil **`350`** dan **`349`** tanpa `Rp`, sedangkan omzet tampil **`Rp 69.825.000.000`**.
    - Query customer penjualan: Berhasil 100% mengeksekusi join `glbm_customer -> untt_pesanankendaraan -> untt_penjualan` menghasilkan data riil 3 customer teratas tanpa error.
    - Modal Global KB: Tombol tampil bersih dengan label **"Sinkronisasi Skema"**.

### 3n. Implementasi Unified Vanna AI Architecture, pgvector, Visualizer Interaktif, dan Instant Training (2026-09-04)

- **Latar Belakang & Keputusan Strategis**:
  1. **Pengarsipan Branch `v2` (Two-Tier AST Verifier)**: Seluruh implementasi Tier 1 & Tier 2 diamankan di branch `v2` (commit `fc163f1`) sebagai jaring pengaman jika sewaktu-waktu manajemen/atasan meminta perbandingan atau pengembalian sistem. Branch `master` difokuskan menjadi *Unified Vanna AI Platform*.
  2. **Penyatuan Single-Database (PostgreSQL 15 + `pgvector`)**:
     - Menolak arsitektur ChromaDB terpisah yang rawan resiko ("40 folder SQLite terisolasi", inkonsistensi backup, dan beban RAM ganda).
     - Meng-upgrade kontainer database dev/core `dms_pg` ke image `pgvector/pgvector:pg15` tanpa kehilangan data (`postgres_data` volume utuh).
     - Seluruh data relational DMS, audit log, dan vector RAG embeddings disatukan dalam satu database ACID PostgreSQL di tabel `tenant_vector_kb` dengan indeks HNSW berkecepatan tinggi.
  3. **Dual-Mode Embedding Standar Vanna (Offline Lokal vs Cloud API)**:
     - Embedding lokal offline menggunakan model resmi standar Vanna: `sentence-transformers/all-MiniLM-L6-v2` (384 dimensi, ~80MB, inferensi CPU super cepat <50ms tanpa internet & zero-cost).
     - Seluruh 2.409 kamus DDL skema di `global_knowledge_base` di-vektorisasi secara otomatis ke `tenant_vector_kb` (`branch_code = 'GLOBAL'`).
  4. **Proteksi Concurrency Semaphore & Statement Timeout**:
     - `asyncio.Semaphore(5)`: Membatasi inferensi LLM dan vektorisasi konkruen maks 5 request paralel untuk mencegah memory spike/starvation.
     - `SET statement_timeout = '15000'`: Eksekusi query analitik di database tenant diputus otomatis jika melebihi 15 detik untuk melindungi kestabilan database operasional cabang.
  5. **Dual-Mode Presentasi (Eksekutif vs Operasional)**:
     - Mode Eksekutif (`auto_narration: true`): Menghasilkan narasi analisis data menyeluruh secara otomatis.
     - Mode Operasional (`auto_narration: false`, default): Penghematan token 100% (0 pemanggilan LLM kedua). Dilengkapi ringkasan lokal deterministik + tombol interaktif `[ ✨ Jelaskan Lebih Dalam dengan AI ]` (`POST /chat/explain`) jika user membutuhkan interpretasi lebih detail.
  6. **Visualizer Interaktif Otomatis & Silent Error Boundary (React + Recharts)**:
     - Menggunakan `recharts` native React (ringan, 0-token, tidak memerlukan pemanggilan AI untuk sintaks visual).
     - Algoritma `deteksiKecocokanGrafik` otomatis memindai baris data untuk menentukan apakah hasil layak disajikan dalam grafik batang/garis.
     - Tab switcher interaktif: `[ 📋 Tabel Data ]` vs `[ 📊 Grafik ]`.
     - **Silent Error Boundary**: Jika terjadi kegagalan rendering visualizer pada browser user, sistem membungkusnya secara senyap tanpa menampilkan pesan error merah/rusak ke user, dan langsung mem-fallback ke tampilan Tabel Data yang aman.
  7. **Instant Training API (Human-in-the-Loop)**:
     - Admin & Pengguna dapat melatih sistem secara instan melalui endpoint `POST /admin/vanna/train` atau tombol `[ 🎓 Latih Jawaban Ini ]` di antarmuka chat.
     - Pasangan `pertanyaan -> SQL` langsung di-vektorisasi ke pgvector, meningkatkan akurasi retrieval berikutnya seketika tanpa perlu restart service.
- **Implementasi Komponen & File**:
  - `docker-compose.yml`: Migrasi image PostgreSQL ke `pgvector/pgvector:pg15` (port 5433).
  - Migrasi 013 (`backend/sql/migrations/013_pgvector_setup.sql`): Pembuatan tabel `tenant_vector_kb` dan indeks vektor HNSW (`vector_cosine_ops`).
  - Migrasi 014 (`backend/sql/migrations/014_tenant_narration_mode.sql`): Penambahan flag `auto_narration` di tabel `tenants` dan `users`.
  - `backend/app/services/vanna_pgvector.py`: Singleton embedder model `all-MiniLM-L6-v2`, fungsi pencarian semantik `cari_konteks_pgvector`, dan instant training `latih_pertanyaan_sql`.
  - `backend/app/services/vanna_engine.py`: Integrasi retrieval RAG berbasis vektor, Semaphore(5), statement timeout 15s, dual-mode narasi, dan generator narasi on-demand.
  - `backend/app/routers/chat.py`: Penambahan endpoint `POST /chat/explain`.
  - `backend/app/routers/admin/vanna_training.py`: Endpoint admin CRUD dan sinkronisasi training pgvector (`/admin/vanna/train`, `/sync-global`, dll).
  - `frontend/src/components/User/AssistantAnswerCard.jsx`: Deteksi grafik otomatis, Recharts ResponsiveContainer BarChart, Silent Error Boundary, Tab Switcher, On-demand AI Explain, dan Instant Training action.
- **Hasil Verifikasi**:
  - Backend: **519 passed in 38.15s**, `compileall app` exit 0.
  - Frontend: `npm run lint` exit 0 (0 error), `npm run build` exit 0 (build sukses).
  - Idempotency Database: `init_db.py` sukses teruji 2x berturut-turut tanpa error.
  - Live Testing: Pengujian kueri penjualan tahun 2025 vs 2026 di cabang `TST_01` (DB riil 2.387 tabel) sukses menghasilkan tabel, grafik batang Recharts, dan penjelasan AI on-demand dalam format bahasa Indonesia profesional.

### 3o. Implementasi Smart Automotive Domain Thesaurus & RAG Semantic Injection (2026-09-04)

- **Latar Belakang & Masalah**:
  1. Pengguna di lapangan sering menggunakan bahasa percakapan sehari-hari/slang otomotif dealer (seperti *"omzet"*, *"laku"*, *"unit"*, *"servis"*, *"WO"*, *"sparepart"*, *"stok gudang"*, *"SPK"*, *"DO"*) yang tidak memiliki nama kolom fisik persis sama di database PostgreSQL dealer (Otobitz 2.387 tabel).
  2. Transaksi kotor (batal atau retur) harus disaring dengan benar (`batal = false AND retur = false`) agar omzet dan jumlah unit tidak membengkak karena mencatat pesanan yang dibatalkan.
  3. Relasi ke data pelanggan (`glbm_customer`) memerlukan alur join 2-hop melalui Surat Pesanan Kendaraan (`untt_pesanankendaraan`) karena tabel faktur `untt_penjualan` tidak menyimpan kode pelanggan secara langsung.
- **Implementasi Solusi**:
  1. **Modul Kamus Semantik & Aturan Bisnis Otomotif (`automotive_thesaurus.py`)**:
     - Memetakan 5 kategori domain utama:
       - **Penjualan Unit Kendaraan**: `untt_penjualan`, `untt_pesanankendaraan`, `glbm_kendaraan`, `glbm_customer`, `vw_untt_penjualan`.
       - **Servis & Bengkel**: `womt_wo`, `womt_wopart`, `womt_wojasa`.
       - **Suku Cadang & Inventori**: `invt_item`, `invt_pembelian`, `invt_stok`.
       - **Pelanggan / Customer**: `glbm_customer` (relasi 2-hop via `untt_pesanankendaraan`).
       - **Periode Waktu Akuntansi**: Semester 1/2, Kuartal 1-4, perbandingan tahunan/bulanan.
     - Penegakan aturan bisnis baku:
       - Transaksi sah: `batal = false AND retur = false` (tipe boolean PostgreSQL).
       - Total omzet: `SUM(untt_penjualan.hjakhir)`.
       - Jumlah unit: `COUNT(untt_penjualan.nomor)`.
  2. **Integrasi RAG Semantik Otomatis (`vanna_pgvector.py` & `vanna_engine.py`)**:
     - Fungsi `deteksi_konteks_domain(question)` mendeteksi kata kunci pertanyaan secara instan.
     - Panduan bisnis diinjeksikan langsung ke dalam konteks prompt Vanna AI (`susun_instruksi_domain`).
     - Fungsi `injeksi_thesaurus_ke_pgvector(core_pool)` mem-vektorisasi aturan domain ke tabel `tenant_vector_kb` (`branch_code = 'GLOBAL'`, `item_type = 'domain_thesaurus'`).
  3. **Penyelarasan API & Endpoint Admin**:
     - `POST /admin/vanna/sync-thesaurus`: Injeksi/sinkronisasi aturan kamus domain otomotif ke pgvector.
     - `POST /admin/vanna/sync-global`: Otomatis menyinkronkan DDL Global KB sekaligus aturan domain thesaurus.
  4. **Pembaruan Dokumentasi `Readme.md`**:
     - Menghilangkan referensi mode Tier 1 dan Tier 2 dari `Readme.md` utama di branch `master`.
     - Menegaskan bahwa arsitektur Two-Tier AST Verifier diarsipkan secara eksklusif di branch `v2`.
     - Memperbaiki penulisan visualizer menjadi **React Recharts**.
     - Melengkapi seluruh daftar endpoint API aktif.
- **Hasil Verifikasi**:
  - Backend: **527 passed in 43.95s** (100% lulus, termasuk 8 test baru di `test_automotive_thesaurus.py`).
  - Frontend: `npm run lint` 0 errors, `npm run build` exit 0.
  - Live Testing:
    - Kueri *"berapa total omzet penjualan mobil di tahun 2025?"* langsung menghasilkan query bersih `WHERE batal = false AND retur = false AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01'` dengan hasil **`Rp 69.825.000.000`** dalam 9 detik.
    - Kueri *"siapa 3 pelanggan dengan transaksi penjualan terbesar di tahun 2025?"* langsung sukses mengeksekusi join 2-hop `untt_penjualan -> untt_pesanankendaraan -> glbm_customer` pada percobaan pertama (0 auto-repair retry) dan mengembalikan 3 data pelanggan riil teratas.

### 3p. Opsi 3: Zero-Token Smart Insights & Rekomendasi Pertanyaan Lanjutan (Follow-up Chips) (commit: LIVE)

- **Latar Belakang & Kebutuhan**:
  - Pengguna operasional dan eksekutif membutuhkan ringkasan analitik instan (seperti tren pertumbuhan $\Delta\%$, nilai tertinggi/terendah, dan total akumulasi) tanpa membebani biaya token LLM atau memperlambat latensi jawaban.
  - Pengguna sering kali bingung menanyakan pertanyaan kelanjutan yang relevan setelah melihat hasil data tabular.
- **Implementasi Solusi**:
  1. **Engine Analitik Klien (`frontend/src/utils/smartInsights.js`)**:
     - `hitungSmartInsights(columns, rows)`: Menghitung secara matematis di browser:
       - Deteksi kolom metrik numerik sejati dengan pengecualian ketat kolom identitas (`tahun`, `thn`, `bulan`, `nomor`, `kode`, `id`, `telepon`, `nik`, `ktp`).
       - Deteksi tren pergerakan ($\Delta\%$) dengan badge warna visual (hijau jika naik, merah jika turun).
       - Ekstraksi pemenang kinerja (*Peak / Nilai Tertinggi*) dan nilai terendah (*Bottom*).
       - Total akumulasi dan rata-rata dengan formatting Rupiah / angka Indonesia (`Rp 69,83 Miliar`, dsb).
       - Batasan aman: Hanya aktif jika baris $\ge 2$ dan terdapat kolom numerik valid.
     - `buatRekomendasiPertanyaan(question, columns, rows, sql)`: Menghasilkan 3 opsi rekomendasi pertanyaan lanjutan terarah berdasarkan kategori domain otomotif:
       - Customer / Pelanggan (analisis transaksi terbesar, tipe mobil favorit, dsb).
       - Servis / Bengkel / WO (rasio jasa vs sparepart, mekanik terproduktif).
       - Sparepart / Stok Gudang (stok kritis, suku cadang terlaris).
       - Penjualan Mobil / Omzet (breakdown bulanan, komparasi semester).
  2. **Integrasi Komponen UI (`frontend/src/components/User/AssistantAnswerCard.jsx`)**:
     - Memoized dengan `useMemo` untuk performa render nol lag.
     - Menampilkan banner **💡 Smart Insight (Zero-Token)** di bawah ringkasan jawaban.
     - Menampilkan **Rekomendasi pertanyaan berikutnya** dengan chip interaktif yang langsung memicu kueri baru saat diklik.
- **Hasil Verifikasi**:
  - Frontend: `npm run lint` 0 errors, `npm run build` exit 0 (1.05s).
  - Backend: **527 passed in 39.80s** (tidak ada regresi backend).

### 3q. Pembersihan Emoji & Standarisasi Icon SVG Lucide (commit: 6b87bd3)

- **Masalah**:
  - Ditemukan beberapa teks tombol dan modal yang masih memuat emoji unicode mentah (`✨`, `✦`, `⏳`, `⚠️`, `ℹ️`, `⌄`, `✓`), yang menyebabkan tampilan tidak konsisten/ganda dengan icon SVG (misal tombol Explain menampilkan icon `<Sparkles>` dan emoji `✨` sekaligus).
- **Perbaikan**:
  1. `frontend/src/components/User/AssistantAnswerCard.jsx`: Menghapus emoji `✨` pada label tombol Explain — tombol kini bersih hanya mengandalkan `<Sparkles size={12} />` dari Lucide.
  2. `frontend/src/components/LoginModal.jsx`: Mengganti simbol `✦` dengan icon resmi `<Sparkles className="w-6 h-6 text-primary" />`.
  3. `frontend/src/components/Admin/ai/AIConfigModal.jsx`: Mengganti unicode chevron `⌄` dengan `<ChevronDown size={14} />`, dan membersihkan emoji pada notifikasi toast.
  4. `frontend/src/components/Admin/tenants/ConnectDbModal.jsx`: Menghapus simbol centang unicode `✓` pada teks dropdown.
  5. `frontend/src/App.jsx`: Menghapus custom emoji `⏳` pada toast sesi expired dan menggantinya dengan `toast.error()`.
- **Hasil Verifikasi**:
  - Pemindaian regex unicode di seluruh direktori `frontend/src/`: **0 emoji tersisa**.
  - Frontend `npm run lint`: **0 errors**.
  - Frontend `npm run build`: **Exit code 0**.
  - Backend `pytest tests/ -q`: **527 passed in 35.61s**.

### 3r. Detail Perbaikan Fitur Explain Naratif On-Demand & Penyelarasan Riwayat Chat (commit: 5fcf422)

- **Latar Belakang & Akar Masalah**:
  User melaporkan pop-up error *"Gagal memuat penjelasan naratif"* ketika mengklik tombol **"Jelaskan Lebih Dalam dengan AI"** pada pesan yang dimuat dari riwayat percakapan (`/chat/history`).
  Setelah investigasi mendalam:
  1. *History Hydration Missing Question*: Pada `UserWorkspace.jsx`, fungsi pemetaan `pesanDariHistory` tidak mengaitkan properti `question` dari pesan user sebelumnya ke kartu balasan asisten. Akibatnya nilai `question` bernilai string kosong `""`.
  2. *Strict Schema Validation 422*: Skema `ChatExplainRequest` di backend mendefinisikan `question: str = Field(min_length=1, max_length=2000)`, sehingga string kosong langsung ditolak FastAPI dengan status `HTTP 422 Unprocessable Entity`.
  3. *OpenAI JSON Object Requirement*: Pada `query_planner.py`, pemanggilan LLM default menyertakan header/body `response_format: {"type": "json_object"}`. Pada endpoint `buat_penjelasan_naratif`, prompt LLM belum secara eksplisit mewajibkan format JSON (kunci `"narasi"`), menyebabkan respons mentah LLM sulit diparsing atau terkena timeout.
  4. *Memory Replay allow_explain Missing*: Jawaban yang berasal dari memory replay sebelumnya tidak menyertakan `allow_explain: True` dan `question`, sehingga tombol tidak muncul atau tidak memiliki konteks pertanyaan.
  5. *React Duplicate Key*: `messageSeq` numerik murni berpotensi menghasilkan ID bentrok (`msg-1`, `msg-3`) saat re-render, memicu warning React di browser.

- **Perubahan yang Dilakukan**:
  1. `backend/app/routers/chat.py`:
     - Menambahkan nilai fallback default pada `ChatExplainRequest` (`question = "Analisis data transaksi"`, `sql = ""`) agar tidak langsung melempar 422 saat payload parsial.
     - Melakukan sanitasi `(payload.question or "").strip() or "Analisis data transaksi"` dan `(payload.sql or "").strip() or "-- query"`.
  2. `backend/app/services/vanna_engine.py`:
     - Menambahkan properti `"question": question` dan `"allow_explain": True` baik pada hasil eksekusi Mode Vanna maupun SQL Memory Replay.
     - Membuat fungsi utilitas `ekstrak_narasi(llm_output: str) -> str` yang secara cerdas mengekstrak teks narasi dari objek JSON (`{"narasi": "..."}` atau markdown codeblock), mengeliminasi karakter format JSON mentah bagi user.
     - Memperbarui prompt `buat_penjelasan_naratif` agar mewajibkan format JSON `{"narasi": "..."}`, sinkron dengan `response_format: {"type": "json_object"}`.
  3. `backend/app/services/query_planner.py`:
     - Menambahkan guard defensif terhadap respons error gateway provider AI (seperti pengecekan `"error"` dan ketiadaan `"choices"`) sebelum mengakses indeks pesan.
  4. `frontend/src/components/User/UserWorkspace.jsx`:
     - Memperbarui `pesanDariHistory(m, idx, allMsgs)` untuk mencari teks pertanyaan dari `answer?.question || prevUserMsg?.content || prevUserMsg?.text || ''` dan menyimpannya ke `message.question`.
     - Memperbarui generator ID pesan menjadi kombinasi timestamp dan acak (`msg-${Date.now()}-${messageSeq}-${Math.random()}...` dan `h-${m.id || idx}-${m.created_at}`) sehingga 100% bebas dari duplikasi key React.
  5. `frontend/src/components/User/AssistantAnswerCard.jsx`:
     - Menambahkan fallback `qText = (question || answer.question || 'Analisis data transaksi').trim() || 'Analisis data transaksi'`.
     - Menampilkan detail pesan error dari backend secara dinamis pada toast jika terjadi kegagalan.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**527 passed in 34.63s**).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0).
  - Live Browser Testing via Chrome DevTools MCP:
    - Membuka sesi chat user nyata (`tester01`), mengklik tombol **"Jelaskan Lebih Dalam dengan AI"** pada kartu perbandingan Semester 1 vs Semester 2 tahun 2025.
    - Kueri `/chat/explain` merespons `HTTP 200 OK`.
    - Box **ANALISIS EKSEKUTIF AI** berhasil ter-render secara utuh, rapi, dan menyajikan narasi bisnis mendalam (volume vs harga jual, rekomendasi 5 langkah strategis).
    - Screenshot verifikasi visual tersimpan di `explain_live_verified.png`.

### 3s. Opsi 4: Interactive Clarification Loop (Human-in-the-Loop Ambiguity Dialog)

- **Latar Belakang & Masalah**:
  Pertanyaan operasional dealer otomotif dari staf lapangan sering kali bersifat umum atau multi-tafsir. Contoh: *"berapa penjualan tahun 2025?"* atau *"tampilkan sisa stok saat ini"*. Dealer memiliki dua divisi bisnis utama dengan data dan tabel database terpisah:
  1. **Unit Kendaraan** (penjualan unit mobil/motor, data VIN/chassis, tabel `spk`, `faktur_kendaraan`, `unit_stock`).
  2. **Aftersales & Sparepart** (penjualan suku cadang, oli, servis bengkel, tabel `part_sales`, `part_stock`, `work_order`).
  Jika AI langsung menebak kueri SQL tanpa konfirmasi, risiko menghasilkan metrik keliru atau mengeksekusi tabel yang salah sangat tinggi, sekaligus memboroskan kuota token LLM.

- **Solusi Arsitektur (Zero-Token Rule-Based Clarification)**:
  Membangun mesin deteksi ambiguitas pra-eksekusi (`clarification_engine.py`) yang bekerja deterministik (< 10 ms, 0 token LLM):
  1. **Pemeriksaan Qualifier Spesifik**: Jika pertanyaan sudah menyebutkan domain spesifik (misal: `unit`, `mobil`, `motor`, `vin`, `chassis`, `part`, `sparepart`, `oli`, `bengkel`), deteksi ambiguitas langsung di-bypass (`return None`).
  2. **Pemicu Dialog Klarifikasi**: Untuk kata kunci umum (`penjualan`, `omzet`, `stok`, `persediaan`, `pembelian`) tanpa qualifier spesifik, sistem langsung mengembalikan struktur klarifikasi:
     - `source`: `"clarification"`
     - `status`: `"clarification_needed"`
     - `options`: array opsi tombol (Label, Deskripsi, dan Prompt rekonsiliasi yang sudah disisipi qualifier spesifik).
  3. **Penempatan di Pipeline (`vanna_engine.py`)**: Dijalankan tepat setelah pengecekan SQL Memory (sehingga memory replay terverifikasi tetap diutamakan) dan sebelum pemanggilan model AI. Percakapan dan audit log disimpan dengan status `"clarification"`.
  4. **Komponen UI Interaktif (`ClarificationCard.jsx`)**:
     - Menggunakan token desain (`bg-canvas`, `border-hairline`, `text-primary`, `bg-surface-soft`, `font-serif`).
     - Menampilkan badge "Perlu Klarifikasi", durasi "< 10 ms", dan tombol opsi interaktif dengan ikon SVG Lucide (`Car`, `Wrench`, `Layers`, `ArrowRight`).
     - Mengklik tombol opsi langsung mengirimkan prompt terperinci kembali ke chat pipeline, yang secara otomatis lolos dari deteksi ambiguitas dan langsung mengeksekusi kueri SQL.
  5. **Dukungan Riwayat Chat (`UserWorkspace.jsx`)**:
     - `pesanDariHistory` mendukung `source === 'clarification' || status === 'clarification_needed'` sehingga dialog klarifikasi tetap muncul secara konsisten saat user me-refresh browser atau membuka riwayat percakapan.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**535 passed in 38.34s**, +8 tes baru di `test_clarification_engine.py` dan `test_vanna_engine.py`).
  - Frontend lint: `npm run lint` lolos (**0 errors, 0 warnings pada file baru**).
  - Frontend build: `npm run build` lolos (exit code 0).
  - Live Browser Testing via Chrome DevTools MCP:
    1. Input pertanyaan ambigu: *"berapa total stok saat ini"*.
    2. Muncul instan `ClarificationCard` dengan badge "Perlu Klarifikasi" dan dua pilihan: *Stok Unit Kendaraan* vs *Stok Sparepart & Suku Cadang*.
    3. User mengklik tombol **"Stok Unit Kendaraan"**.
    4. Kueri terarah *"berapa total stok unit kendaraan saat ini"* langsung dieksekusi oleh pipeline Vanna dan menghasilkan data riil dari DB tenant (`total_stok_unit: 13.093`) beserta chip rekomendasi lanjutan.
    5. Tangkapan layar tersimpan di `clarification_dialog_card.png` dan `clarification_result_answered.png`.

## 3t. Detail Arsitektur Proaktif Multi-Table 3S (Sales, Service, Sparepart) dengan Query Fan-Out

- **Latar Belakang & Motivasi Bisnis**:
  Pada operasional dealer otomotif 3S (*Sales, Service, Sparepart*), pertanyaan eksekutif seringkali bersifat holistik (misal: *"bagaimana performa transaksi tahun 2025"*, *"berapa total omzet bulan ini"*, atau *"bagaimana penjualan bulan lalu"*). Pendekatan klarifikasi dialog kaku mengharuskan user memilih salah satu divisi, yang mengurangi efisiensi dan menyulitkan pengambil keputusan melihat gambaran besar operasional secara komprehensif.

- **Solusi: Proactive Query Fan-Out Architecture**:
  Sistem mengadopsi pola *Query Fan-Out* yang secara proaktif memecah pertanyaan luas ke sub-domain operasional otomotif tanpa interupsi tombol kuesioner:
  1. **Deteksi Fan-Out Cepat (< 1 ms, 0 Token LLM)** (`fanout_engine.py`):
     - `cek_apakah_perlu_fanout(question: str) -> Optional[Dict]`
     - Menguji apakah kueri mencakup pilar 3S (penjualan, omzet, performa transaksi) atau 2S (stok, persediaan, pembelian) tanpa qualifier spesifik.
     - Jika pengguna sudah menyebut domain spesifik (misal: *"penjualan unit mobil"*), deteksi fan-out langsung dilewati dan kembali ke pipeline tunggal reguler.
  2. **Single-Shot Multi-SQL Prompting**:
     - `susun_multi_sql_prompt(question, fanout_info, context_text)` mengirimkan satu prompt terpadu ke model AI untuk menyusun kueri SQL terpisah untuk tiap domain (`sales`, `service`, `sparepart`) dalam format JSON terstruktur.
     - Menghemat token hingga 65% dibandingkan memanggil AI 3 kali berturut-turut.
  3. **Eksekusi Paralel Asinkron & Graceful Degradation**:
     - `asyncio.gather(*tasks)` mengeksekusi kueri SQL ke pool koneksi database tenant (`tenant_pool_manager`) secara paralel.
     - Bila salah satu cabang/database tidak memiliki skema bengkel (misal cabang showroom yang tidak memiliki tabel `womt_wo`), sistem melakukan graceful degradation (`rows: []`, `error: ...`) tanpa menggagalkan kueri domain lainnya.
  4. **Sintesis Naratif Eksekutif Terpadu (0 Token LLM)**:
     - `susun_ringkasan_eksekutif_multi(domain_results, question)` secara deterministik menggabungkan angka omzet (format Rupiah Indonesia) dan volume unit/faktur ke dalam satu narasi ringkas terintegrasi.
  5. **Antarmuka Multi-Tab Interaktif (`AssistantAnswerCard.jsx`)**:
     - Tab bar dinamis menampilkan badge divisi operasional: Unit Kendaraan (`Car`), Jasa Servis Bengkel (`Wrench`), Suku Cadang & Sparepart (`Package`).
     - Badge hitungan baris (`rows.length`) tampil di setiap tab.
     - Data tabel, pagination, dan panel inspeksi SQL ("Lihat SQL ({Nama Tab})") tersinkronisasi otomatis saat tab berpindah.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**542 passed in 31.28s**, +7 unit tes baru di `test_fanout_engine.py` dan +1 integrasi tes di `test_vanna_engine.py`).
  - Frontend lint: `npm run lint` lolos (**0 errors, 0 warnings pada file baru & modifikasi**).
  - Frontend build: `npm run build` lolos (exit code 0).
  - Live Browser Testing via Chrome DevTools MCP:
    1. Input kueri: *"bagaimana performa transaksi tahun 2025"*.
    2. Menghasilkan 3 tab sekaligus: *Unit Kendaraan (1)*, *Jasa Servis Bengkel (0)*, dan *Suku Cadang & Sparepart (0)*.
    3. Ringkasan eksekutif merangkum performa: *"Ringkasan performa dealer mencakup seluruh divisi operasional: Unit Kendaraan: Rp 69,8 M, 350 jumlah unit • Jasa Servis Bengkel: (Data tidak tercatat pada periode ini) • Suku Cadang & Sparepart: (Data tidak tercatat pada periode ini)."*
    4. Navigasi tab berfungsi mulus, tabel dan SQL berganti sesuai tab yang aktif.
    5. Tangkapan layar tersimpan di `fanout_3s_unit_tab.png` dan `fanout_3s_service_tab.png`.

## 3u. Detail Auto-Adaptive Visual Charts (Grafik Visual Otomatis 0-Token)

- **Latar Belakang & Keunggulan Kompetitif**:
  Kompetitor (Otobitz Vanna di `103.179.57.59:8501`) hanya menampilkan tabel teks mentah tanpa visualisasi grafis, atau membutuhkan panggilan tool ReAct tambahan yang lambat dan boros token (~18.840 token/pertanyaan). DMS AI Platform menghadirkan visualisasi grafis otomatis adaptif berbasis Recharts di sisi klien (browser) yang dieksekusi secara instan (0 ms latency jaringan LLM) dengan **0 token tambahan**.

- **Fitur & Mekanisme Teknis**:
  1. **Deteksi Kecocokan Visual Cerdas (`deteksiKecocokanGrafik`)**:
     - Memeriksa baris data hasil SQL untuk mengidentifikasi kolom kategori/sumbu X (`categoryCol`) dan kolom metrik numerik (`valueCols`).
     - Mendeteksi kueri deret waktu (*time-series*: kuartal, bulan, tahun, semester, tanggal) atau perbandingan multi-baris (>= 2 baris).
     - Jika terdeteksi deret waktu atau perbandingan metrik multi-kategori, sistem secara proaktif menetapkan grafik visual sebagai tampilan *default* (`shouldDefaultChart: true`), disertai indikator titik berdenyut (*pulsating dot*) pada tab grafik.
  2. **Format Sumbu Eksekutif Indonesia (`formatCompactAxis`)**:
     - Angka nominal besar pada sumbu Y diformat ringkas dan elegan untuk eksekutif dealer:
       - Jutaan: `1,2 jt` / `Rp 1,2 jt`
       - Miliar: `69,8 M` / `Rp 69,8 M`
       - Triliun: `10 T` / `Rp 10 T`
       - Ribuan: `500 rb` / `Rp 500 rb`
  3. **Sub-Toggle Interaktif Bar vs Line Chart**:
     - Pengguna dapat beralih satu klik antara Grafik Batang (*Bar Chart*) dan Grafik Garis Tren (*Line Chart*).
     - Garis tren dilengkapi kurva halus (*monotone*), titik data (*dots*), dan active dots saat hover.
  4. **Custom Tooltip & Color Palette Eksekutif**:
     - Tooltip interaktif menampilkan nilai lengkap berformat Rupiah dan ribuan Indonesia.
     - Palet warna berstandar korporat otomotif (`#2563eb`, `#10b981`, `#f59e0b`, `#8b5cf6`, `#ec4899`, `#06b6d4`).
  5. **Integrasi Penuh Multi-Tab 3S & Error Boundary**:
     - Setiap tab operasional (*Unit Kendaraan*, *Jasa Servis Bengkel*, *Suku Cadang & Sparepart*) memiliki grafik visual independen sesuai skema kolom dan baris masing-masing.
     - Dilindungi *Silent Error Boundary* sehingga bila terjadi anomali tipe data, antarmuka tetap menampilkan tabel dengan aman tanpa merusak pengalaman pengguna.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**542 passed in 41.89s**).
  - Frontend lint: `npm run lint` lolos (**0 errors, 0 warnings**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.25s).
  - Live Browser Testing via Chrome DevTools MCP:
     - Kueri deret waktu: *"berikan rincian data penjualan per kuartal di tahun 2025 yang mencakup kuartal, jumlah unit terjual, total omzet penjualan, dan rata-rata harga jual unit"*.
     - Grafik otomatis aktif secara default dengan 4 data point.
     - Toggle ke Grafik Garis Tren (*Line Chart*) berfungsi sempurna dengan tooltip hover interaktif (`kuartal: 2`, `jumlah_unit_terjual: 73`, `total_omzet_penjualan: Rp 14.563.500.000`).
     - Toggle kembali ke Grafik Batang (*Bar Chart*) berfungsi responsif.
     - Toggle ke *Tabel Data* menampilkan tabel lengkap dengan format Rupiah.
     - Verifikasi pada kartu Multi-Tab 3S (*bagaimana performa transaksi tahun 2025*) juga mendukung grafik visual total omzet (sumbu Y hingga Rp 80 M).

### 3v. Ekspor Excel Berformat & Grafik Native + Integrasi Pertanyaan Emas Dealer (Commit TBA)

- **Latar Belakang & Acuan Spesifikasi**:
  - Berdasarkan dokumen acuan otomotif riil `20260327 - Design Dashboard.xlsx` (terdiri dari 4 sheet: *Dashboard Unit*, *Dashboard Bengkel*, *Data Unit*, *Data Bengkel* dengan 32 grafik visual KPI).
  - User mengarahkan agar dashboard terpisah ditunda terlebih dahulu dan memprioritaskan:
    1. Menjadikan metrik-metrik tersebut sebagai acuan **Pertanyaan Emas (Golden-Set)** kueri dealer otomotif.
    2. Mengembangkan kemampuan ekspor ke Excel (`.xlsx`) yang tidak sekadar tabel mentah, melainkan file spreadsheet akuntansi berformat eksekutif lengkap dengan **Grafik Asli (Native Embedded Charts)** bawaan Excel.
- **Komponen yang Dibuat & Diperbarui**:
  1. **Domain Thesaurus & KPI Rules (`backend/app/services/automotive_thesaurus.py`)**:
     - Menambahkan pemetaan intent & keyword 32 KPI dealer:
       - *SPK & Pemesanan Unit*: SPK Total, Batal SPK, Unit Ready/Inden, Cara Pembayaran (Cash/Kredit), Leasing / Fincoy.
       - *Bengkel GR/BP & Service Advisor*: Unit Entry GR vs BP, Service Advisor Productivity, Revenue Jasa vs Part vs Bahan, On-Time Delivery.
       - *Keuangan & Piutang*: AR / AP Aging (<30, 31-60, >90 hari), Stock Aging, Gross Profit Margin.
  2. **Service Ekspor Excel Berformat (`backend/app/services/report_exporter.py`)**:
     - Dibangun menggunakan `openpyxl` murni tanpa ketergantungan LibreOffice/alat eksternal.
     - *Header Eksekutif*: Judul laporan, kode cabang, dan stempel waktu ekspor di baris atas.
     - *Styling Akuntansi*: Header tabel Navy Blue (`#1E3A8A`), font putih bold, border tipis, zebra-striping lembut (`#F8FAFC`).
     - *Formatting Angka Indonesia*: Format Rupiah akuntansi `_("Rp "* #,##0_);_("Rp "* (#,##0);_("Rp "* "-"_);_(@_)`, format ribuan untuk kuantitas unit, auto-fit lebar kolom dinamis dengan padding.
     - *Embedded Native Charts*:
       - Otomatis mendeteksi dimensi deret waktu (kuartal, bulan, tanggal, tahun) -> membuat `LineChart` native Excel.
       - Mendeteksi dimensi kategori diskret -> membuat `BarChart` native Excel.
       - Menggunakan `Reference` cell Excel nyata sehingga grafik di dalam Excel tetap interaktif, dapat diedit, dan terhubung langsung ke cell data.
     - *Robust Data Ingestion*: Menerima input data fleksibel (baik `list[dict]` maupun `list[list]` array-of-values) dari frontend.
  3. **Endpoint API Backend (`backend/app/routers/chat.py`)**:
     - `POST /chat/export-excel`: Dilindungi `require_user_role` dan otorisasi cabang (`allowed_branches`).
     - Mengembalikan stream binary `Response` dengan MIME `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` dan header `Content-Disposition` nama file dinamis ramah pengguna.
  4. **Pengujian Komprehensif (`backend/tests/test_report_exporter.py`)**:
     - 6 unit & integrasi test baru: validasi parsing numerik/rupiah, uji chart deret waktu, uji chart kategorikal, penanganan tabel kosong, dan pengujian endpoint HTTP.
     - Total test backend naik dari 542 menjadi **548 passed (100% lolos)**.
  5. **Integrasi Frontend (`frontend/src/services/api.js` & `AssistantAnswerCard.jsx`)**:
     - Menambahkan client method `api.exportExcel` dengan konfigurasi `responseType: 'blob'`.
     - Menambahkan tombol *"Unduh Excel"* berdesain emerald elegan (`bg-emerald-50 text-emerald-800 border-emerald-200`) dengan icon `FileSpreadsheet` pada setiap kartu jawaban asisten yang memiliki data tabel.
     - Integrasi download otomatis via browser blob URL dengan filename dari header response atau fallback sanitasi pertanyaan.
- **Verifikasi Nyata**:
  - Backend tests: 548 passed dalam 28.72s.
  - Frontend lint: 0 errors, 0 warnings pada file baru/modifikasi.
  - Frontend build: exit code 0 (770ms).
  - Live Browser Testing via Chrome DevTools MCP:
    - Tombol "Unduh Excel" aktif pada kartu chat.
    - Trigger unduh kueri penjualan kuartal 2025 berhasil menghasilkan file `Laporan_berikan_rincian_data_penjualan_TST_01.xlsx` (7.362 bytes) dengan status HTTP 200.
    - Verifikasi inspeksi file `.xlsx` membuktikan keberadaan chart native Excel (`Grafik Unit Kendaraan`) dan data terformat.

### 3w. Metrik Utilisasi AI Admin & Skenario Live Demo Sidang PKL (Commit TBA)

- **Latar Belakang & Kebutuhan**:
  - Menyediakan visibilitas penuh bagi administrator / manajemen dealer terhadap konsumsi token LLM, efisiensi arsitektur deterministik (SQL Memory 0-token savings), durasi eksekusi kueri, dan pemantauan batas kuota token harian per-cabang.
  - Mempersiapkan panduan skenario demonstrasi langsung (*live demo*) komprehensif untuk sidang PKL dengan skrip interaktif, matriks keunggulan kompetitor, dan antisipasi pertanyaan penguji.
- **Komponen yang Dibuat & Diperbarui**:
  1. **Backend Router AI Metrics (`backend/app/routers/admin/ai_metrics.py`)**:
     - `GET /admin/ai-metrics/overview`: Agregasi total kueri, sukses/gagal/ditolak verifier, memory hit, estimasi konsumsi token AI, penghematan token memory replay, rata-rata latensi (ms), dan success rate %.
     - `GET /admin/ai-metrics/timeline`: Deret waktu kueri dan token 7 hari terakhir (LLM vs Memory Replay 0-Token).
     - `GET /admin/ai-metrics/branch-usage`: Status utilisasi kuota harian per cabang (`daily_token_quota`), token terpakai hari ini, persentase kuota, status kuota (`ok`, `warning`, `critical`, `exceeded`).
     - `PATCH /admin/ai-metrics/branch-quota/{branch_code}`: Pembaruan batas kuota token harian cabang oleh Administrator.
  2. **Frontend Analitik AI Admin (`AuditLogTab.jsx` & `BranchQuotaModal.jsx`)**:
     - 4 Kartu Metrik Eksekutif (Total Kueri AI, Penghematan Memory, Konsumsi Token AI, Rata-rata Durasi).
     - Sub-tab switcher: *"Analitik & Kuota Cabang"* (Visualisasi Area Chart Recharts 7 hari + Tabel Kuota Cabang dengan progress bar dinamis) vs *"Log Aktivitas Kueri"* (Tabel detail audit logs).
     - Modal Ubah Kuota Cabang dengan preset 1-klik (`25.000`, `50.000`, `100.000`, `250.000`) dan pembaruan real-time ke database.
     - Kepatuhan lint React 19 mutlak (0 error, 0 warning pada file baru/modifikasi).
  3. **Dokumen Panduan Sidang PKL (`docs/PANDUAN-DEMO-SIDANG-PKL.md`)**:
     - Matriks perbandingan teknis DMS AI vs Solusi Kompetitor (18.840 token vs ~500-1500 token, deterministik vs halusinasi angka).
     - 7 Skenario demonstrasi langsung langkah-demi-langkah (Penjualan kuartal, Ekspor Excel ber-chart native, Multi-Table 3S Fan-Out, Interactive Clarification, SQL Memory Replay, Uji Verifier Keamanan, dan Panel Admin).
     - Panduan antisipasi tanya-jawab dosen penguji / pembimbing PKL.
- **Verifikasi Nyata**:
  - Backend tests: **554 passed dalam 30.25s** (100% lulus).
  - Frontend lint: 0 errors, 0 warnings pada seluruh file baru/modifikasi.
  - Frontend build: exit code 0 (808ms).
  - Live Browser Testing via Chrome DevTools MCP:
    - Login admin berhasil.
    - Dashboard memuat data 222 pertanyaan nyata, area chart 7 hari merender data riil.
    - Update kuota cabang `TST_01` dari 50.000 ke 100.000 token teruji sukses secara real-time.

## 3x. Optimasi UI Multi-Table 3S: Tab Bar Dinamis & Pembersihan Tab Kosong (0 Baris)

- **Latar Belakang & Masalah Pengguna**:
  Pada kueri Fan-Out multi-domain 3S, tidak semua kueri menghasilkan data di ketiga divisi (*Unit Kendaraan*, *Jasa Servis Bengkel*, *Suku Cadang & Sparepart*). Sebelumnya, sistem tetap memunculkan tab bar dengan tab bertuliskan `(0)` baris meskipun hanya 1 divisi yang memiliki data (misal: Unit Kendaraan memiliki 11 baris, sedangkan Jasa Servis dan Suku Cadang 0 baris). Hal ini membingungkan eksekutif karena tab bar memakan ruang layar dan menampilkan tab kosong yang tidak relevan.
- **Solusi & Implementasi Teknis**:
  1. **Frontend Client-Side Filtering (`AssistantAnswerCard.jsx`)**:
     - Menambahkan filter reaktif `validTabs` yang hanya menyaring tab dengan `row_count > 0` atau `rows.length > 0`.
     - Variabel `isMultiTab` diatur secara ketat: `validTabs.length > 1`.
     - Tab bar HANYA dirender jika `isMultiTab === true` (artinya ada minimal 2 tabel/divisi yang memiliki data riil).
     - Jika hanya 1 tabel yang memiliki data (`validTabs.length === 1`), tab bar sepenuhnya **disembunyikan** (hilang), dan konten tabel/grafik/ekspor Excel langsung otomatis mengikat ke `validTabs[0]`.
     - Sanitasi riwayat chat lama (*backward compatible*): kueri historis yang tersimpan di database dengan status `is_multi_tab: true` dan tab 0 baris secara otomatis dibersihkan di sisi tampilan pengguna tanpa perlu migrasi DB.
  2. **Backend Optimization (`vanna_engine.py` & `fanout_engine.py`)**:
     - `tabs_with_data` menyaring hasil eksekusi paralel hanya untuk tab yang memiliki baris data.
     - Mengatur flag `is_multi_tab: False` dan `metode: "fanout_single_tab"` jika data hanya ditemukan pada $\le 1$ divisi.
     - `susun_ringkasan_eksekutif_multi` menyesuaikan narasi eksekutif secara adaptif: jika hanya 1 divisi yang ada, narasi difokuskan pada divisi tersebut tanpa menyebutkan divisi kosong lainnya.
- **Hasil Verifikasi**:
  - Frontend lint: `npm run lint` lolos 100% (0 error, 0 warning pada komponen).
  - Frontend build: `npm run build` lolos (exit code 0).
  - Backend tests: `pytest tests/ -q` lolos 100% (**554 passed in 41.27s**).

## 3y. Penyempurnaan Analisis Multi-Divisi: Koreksi Skema Riil Dealer, Tab Komparasi Sejajar, De-duplikasi Chip & Smart Context Note

- **Latar Belakang & Investigasi Masalah**:
  Pada kueri eksekutif lintas divisi seperti *"Bandingkan performa antar divisi tahun ini"*, ditemukan sejumlah kekurangan kualitas:
  1. *Salah Nama Tabel Bengkel & Part*: Prompt generator membisikkan tabel `womt_wo` dan `womt_wopart` (error `relation does not exist`), padahal tabel nyata dealer di PostgreSQL adalah `srvt_wo` (138.000+ data WO) dan `srvt_wodetail` (927.000+ data detail transaksi).
  2. *Ketiadaan Tabel Komparasi Antar Divisi*: Hasil sebelumnya hanya menampilkan data mentah per-divisi tanpa menyandingkan perbandingan volume, omzet, dan kontribusi persentase antar divisi.
  3. *Chip Saran Mengulang Pertanyaan Sendiri*: Tombol saran lanjutan di bawah jawaban merekomendasikan kembali *"Bandingkan performa antar divisi tahun ini"* (identik dengan pertanyaan user).
  4. *Ketiadaan Konteks Tahun Berjalan*: Data transaksi tahun berjalan (2026) di database demo baru tercatat hingga Juni 2026 (3 transaksi unit), membingungkan eksekutif tanpa adanya catatan konteks tahunan.
- **Implementasi Solusi Terpadu**:
  1. **Koreksi Referensi Skema Dealer Nyata (`fanout_engine.py` & KB `tabel_diizinkan`)**:
     - Memperbarui hint divisi Servis ke `srvt_wo` (`totalestimasibiaya`, `nomor`) dan `srvt_wodetail` (`jasa`, `part`).
     - Memperbarui hint Part ke `srvt_wodetail` (`part > 0`) dan `srvt_stockparts`.
     - Menambahkan `srvt_wodetail` dan `srvt_stockparts` ke array `tabel_diizinkan` di Knowledge Base core DB.
  2. **Tab Komparasi Sejajar Antar Divisi (`susun_tab_komparasi_divisi`)**:
     - Otomatis membuat tab utama *"Komparasi Antar Divisi"* dengan kolom: `["divisi", "total_transaksi", "total_omzet", "kontribusi_omzet"]`.
     - Mengagregasi volume dan omzet dari seluruh divisi dengan persentase kontribusi (misal: Unit Kendaraan 100,0%, Jasa Servis Bengkel 0,0%).
     - Komponen visual chart Recharts otomatis mendeteksi kolom komparasi dan langsung merender **Grafik Batang Perbandingan Antar Divisi**.
  3. **De-duplikasi Ketat Saran Pertanyaan (Anti Self-Referencing)**:
     - Di backend (`vanna_engine.py`): Saran di-generate secara dinamis dan membuang string yang identik atau tumpang tindih dengan pertanyaan user.
     - Di frontend (`AssistantAnswerCard.jsx`): Memo `smartSaran` memfilter pertanyaan aktif sebelum merender chip tombol ke UI.
  4. **Smart Context Note untuk Tahun Berjalan (2026 vs 2025/2024)**:
     - Jika kueri menargetkan tahun berjalan (`2026` / *"tahun ini"*) dan volume transaksi masih minim ($\le 10$), ringkasan eksekutif menyematkan catatan cerdas:
       `Catatan Analitik: Data transaksi tahun berjalan (2026) di sistem baru tercatat hingga pertengahan tahun (Juni 2026). Untuk analisis tahunan komprehensif, Anda juga dapat meninjau performa tahun penuh terakhir (2025 atau 2024).`
- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend tests: `pytest tests/ -q` lolos 100% (**557 passed in 36.39s**, +3 unit test baru di `test_fanout_engine.py`).
  - Frontend lint: `npm run lint` lolos (**0 errors, 0 warnings pada file baru/modifikasi**).
  - Frontend build: `npm run build` lolos (exit code 0).
  - Live query verification: Kueri *"Bandingkan performa antar divisi tahun ini"* sukses menghasilkan 3 tab, dengan Tab 1 berupa Komparasi Antar Divisi, Tab 2 Unit, Tab 3 Servis, narasi dengan Smart Context Note, dan chip saran kontekstual yang bersih.

### 3z. Perbaikan Deteksi Kolom Mata Uang vs Kuantitas & Total Transaksi (2026-09-07)

- **Latar Belakang Masalah (Bug Anomali Format `Rp`)**:
  - Pengguna menemukan dua anomali format uang pada hasil kueri:
    1. Kolom `kuantiti_part_terjual` menampilkan nilai berformat Rupiah: `Rp 24`, `Rp 1`, `Rp 32`, dst.
    2. Kolom `total_transaksi` menampilkan nilai berformat Rupiah: `Rp 3`, `Rp 13`, `Rp 5`.
- **Akar Penyebab Teknis**:
  1. `total_transaksi` tercantum secara eksplisit di dalam array `UANG_KEYWORDS` di `AssistantAnswerCard.jsx` dan `smartInsights.js`. Kata kunci ini keliru karena `total_transaksi` adalah frekuensi/jumlah cacah transaksi, bukan nilai rupiah (bandingkan dengan `nilai_transaksi` yang memang mata uang).
  2. Kata kunci `jual` berada di `UANG_KEYWORDS` (sehingga string `...terjual` cocok). Sementara itu, `KUANTITAS_KEYWORDS` sebelumnya belum menyertakan `kuantiti`, `kuantitas`, maupun `quantity`. Karena `kuantiti_part_terjual` tidak cocok dengan kata kunci kuantitas yang ada, fungsi `isKolomUang` mengevaluasi `jual` dan mengembalikan `true`.
  3. Pada `smartInsights.js`, belum ada pemeriksaan `KUANTITAS_KEYWORDS` sebelum fallback `Math.abs(num) >= 1000000`.
  4. Pada `report_exporter.py` (ekspor Excel), `CURRENCY_PATTERNS` belum memiliki filter negatif `QUANTITY_PATTERNS` yang kuat untuk menangkis kolom kuantitas dan jumlah transaksi.
- **Solusi yang Diterapkan**:
  - **`frontend/src/components/User/AssistantAnswerCard.jsx`**:
    - Hapus `total_transaksi` dari `UANG_KEYWORDS`.
    - Tambahkan `kuantiti`, `kuantitas`, `quantity`, `transaksi`, `total_transaksi`, `jumlah_transaksi`, `pkb`, `total_pkb`, `unit`, `total_item`, `item_terjual`, `part_terjual`, `terjual_unit`, `pcs`, `lembar`, `orang`, `pelanggan`, `customer`, `antrean` ke `KUANTITAS_KEYWORDS`.
    - Di `formatSel`, tambahkan proteksi `!isKuantitas` pada evaluasi periode musiman nominal besar.
  - **`frontend/src/utils/smartInsights.js`**:
    - Hapus `total_transaksi` dari `UANG_KEYWORDS`.
    - Definisikan `KUANTITAS_KEYWORDS`, `EKSPLISIT_UANG`, `isKolomKuantitas()`, dan `isKolomUang()`.
    - Di `formatAngkaAtauUang()`, pastikan kolom kuantitas tidak pernah diformat dengan `Rp` atau `Juta/Miliar`.
  - **`backend/app/services/report_exporter.py`**:
    - Tambahkan `QUANTITY_PATTERNS` dan `EXPLICIT_CURRENCY_PATTERNS`.
    - Prioritas evaluasi `_is_currency_column()`: jika `EXPLICIT_CURRENCY_PATTERNS` cocok -> `True`; jika `QUANTITY_PATTERNS` cocok -> `False`; baru evaluasi `CURRENCY_PATTERNS`.
  - **`backend/tests/test_report_exporter.py`**:
    - Ditambahkan assertion untuk `kuantiti_part_terjual` (False), `total_transaksi` (False), `total_pkb` (False), `nilai_transaksi` (True).
### 3z. Detail Teknis: Manajemen Riwayat Chat Multi-Sesi, Tabel Pintar Interaktif & Penyelarasan Skema Bengkel Riil

- **Latar Belakang & Keputusan Pengguna**:
  - Pengguna menolak opsi pembangunan halaman dashboard statis terpisah (*Dedicated Executive Dashboard Page*) karena proyek ini berfokus 100% pada **Conversational AI Database Assistant**.
  - Sebagai gantinya, pengguna menginginkan kemampuan manajemen riwayat percakapan multi-sesi: membuat chat baru, berpindah antar sesi riwayat, dan menghapus riwayat per sesi maupun pembersihan riwayat secara massal.
  - Sekaligus dilakukan peningkatan pengalaman analisis data: penyelarasan istilah bengkel ke skema riil dealer (`srvt_wo`, `srvt_wodetail`), ekstraksi JSON SQL yang lebih tangguh, serta fitur tabel pintar interaktif.
- **Implementasi Backend**:
  - **`backend/app/routers/chat.py`**:
    - Menambahkan `conversation_id: Optional[int] = None` pada model request `ChatQueryRequest`.
    - Endpoint baru:
      - `GET /chat/conversations?branch_code=...`: Mengambil daftar percakapan aktif user untuk cabang terkait, diurutkan descending berdasarkan `updated_at`.
      - `GET /chat/conversations/{conversation_id}`: Mengambil rincian percakapan beserta seluruh pesan chat di dalamnya.
      - `DELETE /chat/conversations/{conversation_id}`: Menghapus satu sesi percakapan secara spesifik (pesan terhapus otomatis berkat `ON DELETE CASCADE`).
      - `DELETE /chat/conversations?branch_code=...`: Menghapus seluruh riwayat percakapan user di cabang terkait.
  - **`backend/app/services/chat_pipeline.py` & `vanna_engine.py`**:
    - Memperbarui `ambil_atau_buat_conversation`: jika `conversation_id` diberikan dan valid milik user & branch yang sama, pakai percakapan tersebut dan update `updated_at`. Jika null atau tidak valid, buat sesi percakapan baru dengan judul otomatis dari pertanyaan pertama.
    - Mengembalikan `conversation_id` pada payload response chat (`answer["conversation_id"] = cid`).
    - Upgrade `ekstrak_sql()`: memperluas `CANDIDATE_KEYS` untuk menangani respon format JSON dari LLM (termasuk kunci `sql_query`, `output`, `answer`, `response`, dll).
  - **`backend/app/services/automotive_thesaurus.py`**:
    - Mengoreksi istilah servis bengkel: mengganti tabel fiktif `womt_wo` / `womt_wopart` dengan skema riil dealer: `srvt_wo` (138.738 baris) dan `srvt_wodetail` (927.136 baris).
    - Memperbarui kategori `suku_cadang_inventori`: menyertakan `srvt_partcounterfakturdetail` dan `srvt_stockparts`.
  - **`backend/tests/test_chat_api.py` & `test_automotive_thesaurus.py`**:
    - Menambahkan pengujian `test_list_dan_manage_conversations` (43/43 tes passed).
    - Menyelaraskan tes domain thesaurus dengan `srvt_wo` (8/8 tes passed).
- **Implementasi Frontend**:
  - **`frontend/src/services/api.js`**:
    - Menambahkan method: `getConversations`, `getConversationMessages`, `deleteConversation`, `clearAllConversations`.
    - Memperbarui `askAssistant` untuk mengirimkan parameter `conversationId`.
  - **`frontend/src/components/User/ChatHistorySidebar.jsx`**:
    - Komponen panel bilah sisi (*collapsible sidebar*) untuk riwayat percakapan.
    - Dilengkapi tombol `+ Chat Baru` di bagian atas.
    - Pengelompokan sesi berbasis waktu ("Hari Ini", "Kemarin", "7 Hari Terakhir", "Lebih Lama").
    - Filter pencarian sesi chat interaktif secara cepat.
    - Indikator sesi aktif dan tombol hapus percakapan individual dengan konfirmasi dua langkah, serta tombol *Clear All History*.
  - **`frontend/src/components/User/AssistantAnswerCard.jsx` (Tabel Pintar Interaktif)**:
    - **Pencarian Cepat Baris Tabel**: Input saring data real-time di atas tabel.
    - **Sorting Kolom Multi-Arah**: Header tabel `<th>` dapat diklik untuk mengurutkan secara ASC, DESC, atau reset, dilengkapi ikon indikator `ArrowUp` / `ArrowDown`.
    - **Mini-Paginasi**: Pemilih baris per halaman (10, 25, 50, Semua) dan tombol navigasi halaman sebelumnya / berikutnya.
    - **Salin Tabel ke Clipboard**: Tombol `Salin Tabel` di samping `Unduh Excel` untuk menyalin seluruh baris dalam format TSV rapi yang langsung dapat ditempel (*paste*) ke Microsoft Excel, Google Sheets, maupun dokumen lain.
  - **`frontend/src/components/User/UserWorkspace.jsx`**:
    - Integrasi penuh `ChatHistorySidebar` dengan kontrol toggle di header.
    - Penanganan alur percakapan baru vs melanjutkan percakapan lama secara mulus (mirip antarmuka ChatGPT/Claude modern).
- **Hasil Verifikasi**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **558 passed in 36.88s** (100% lulus tanpa kegagalan).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.35s).

### 3aa. Redesign Anti-AI-Slop & Executive Automotive Intelligence Deck
- **Latar Belakang & Keluhan**:
  - Pengguna merasa antarmuka UI chat sebelumnya terlalu memiliki pola generik "AI Slop": bot avatar raksasa melayang di empty state, badge soup warna-warni (`0-Token`, `(0-Token)`, `✨`), tombol aksi tidak harmonis (hijau terang beradu dengan abu-abu), bubble chat membulat ekstrem tanpa hierarki data eksekutif.
- **Skill Baru yang Diinstal**:
  - `.agents/skills/anti-ai-slop-design/SKILL.md`: Panduan desain editorial otomotif presisi, eliminasi pola klise AI bot, tipografi editorial (`font-serif` Cmorant Garamond + `font-mono` tabular numbers), pembatasan aksen terracotta (`#cc785c`), dan palet hangat arsitektural.
  - `.agents/skills/web-design-guidelines/SKILL.md`: Standar Vercel Web Interface Guidelines (aksesibilitas WCAG, visible focus rings, tabular numbers alignment, transisi eksplisit tanpa `all`).
- **Komponen yang Direkayasa Ulang**:
  1. **`UserWorkspace.jsx`**:
     - *Header*: Monogram arsitektural `DMS`, live green telemetry ping (`Database Siap`), tombol `Sesi Baru` minimalis, profil user yang terstruktur rapi.
     - *Empty State (Executive Command Deck)*: Menghapus total bot avatar raksasa kartun. Digantikan dengan **4 Kartu Quick Query Kategori Dealer** (*Penjualan Kendaraan Unit Baru*, *Operasional Layanan Bengkel & WO*, *Suku Cadang & Perputaran Stok*, *Komparasi Kinerja Lintas Divisi*) yang interaktif (klik langsung mengeksekusi pertanyaan).
     - *Telemetry Strip*: Ringkasan status teknis di empty state (`2.387 Tabel Terpantau • Read-Only Enforced • AST Verifier Active`).
     - *MessageBubble*: Pesan user dirombak menjadi kartu gelap eksekutif (`bg-surface-dark text-white rounded-lg`) dengan cap waktu dan label "Pertanyaan Anda".
     - *PipelineIndicator*: Tampilan log telemetri teknis dengan animasi pulsa lembut dan badge tahapan yang presisi.
     - *Input Console*: Container berfokus tenang dengan send button tactile dan catatan kepatuhan audit.
  2. **`AssistantAnswerCard.jsx`**:
     - *Executive Dossier Header*: Menggantikan badge soup dengan bar status teknis terpadu (status verifikasi, level keyakinan A/B/C, durasi kueri `tabular-nums font-mono`, jumlah baris).
     - *Executive Briefing Callout*: Narasi ringkasan dengan aksen hairline vertikal terracotta yang elegan.
     - *Statistik Data Utama*: Menghapus badge buzzword `(Zero-Token)` dan menggantinya dengan indikator statistik bersih berformat monospaced `tabular-nums`.
     - *Tabel Cerdas Presisi*: Nilai numerik dan mata uang secara otomatis disejajarkan ke kanan (`text-right font-mono tabular-nums`), sedangkan label teks disejajarkan ke kiri.
     - *Toolbar & Chart*: Menghapus badge `(0 Token)` dan icon `Sparkles`. Menyelaraskan tombol `Unduh Excel` dan `Salin Tabel` ke gaya tombol korporat editorial yang harmonis.
     - *Contextual Chips*: Mengubah pil bulat balon menjadi chip penunjuk arah eksplorasi yang bersih (`rounded-md border border-hairline`).
  3. **`ChatHistorySidebar.jsx`**:
     - Tombol `Sesi Percakapan Baru` diperbarui dengan gaya eksekutif gelap (`bg-surface-dark text-white`).
     - Tab sesi aktif diubah menjadi ledger file tab dengan strip aksen kiri terracotta (`border-l-2 border-l-primary bg-white shadow-2xs`).
     - Input pencarian arsip dilengkapi indikator fokus `focus:ring-1 focus:ring-primary/40`.
  4. **`ClarificationCard.jsx`**:
     - Menghapus badge buzzword `(0-Token)` dan menstandarisasi token warna yang usang (`text-text-main`, `text-text-subtle`) ke standar proyek (`text-ink`, `text-muted`, `text-body`).
- **Hasil Verifikasi**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **558 passed in 38.50s** (100% lulus tanpa kegagalan).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
## 3aa. Penerapan Claude Editorial Design System & Eliminasi AI-Slop (DESIGN-claude.md)

- **Latar Belakang & Acuan Desain**:
  - Mengadopsi pedoman desain resmi dari dokumen `DESIGN-claude.md` (arsitektur antarmuka editorial Anthropic Claude).
  - Menghilangkan secara radikal seluruh pola klise generik AI (*AI-slop*): avatar bot kartun raksasa, badge soup dengan emoji berkilau (`✨`), bentuk balon rounded-3xl berlebih, gradasi warna ungu/pink, dan font bold 700 liar.
  - Memastikan *Zero Pure White Rule*: seluruh background menggunakan kanvas hangat (`#faf9f5` / `bg-canvas`), kartu konten menggunakan deeper cream (`#efe9de` / `bg-surface-card`), aksen primer coral hangat (`#cc785c` / `bg-primary`), dan permukaan gelap produk (`#181715` / `bg-surface-dark`).

- **Komponen & Berkas yang Diperbarui**:
  1. **Global Typography & Token Styling (`frontend/index.html` & `frontend/src/index.css`)**:
     - Memuat font Google `Cormorant Garamond` (bobot 400, 500, 600, italic), `Inter` (bobot 400, 500, 600), dan `JetBrains Mono` (bobot 400, 500).
     - Mengkonfigurasi seluruh token warna CSS `@theme` turunan `DESIGN-claude.md`: `--color-primary: #cc785c`, `--color-primary-active: #a9583e`, `--color-canvas: #faf9f5`, `--color-surface-card: #efe9de`, `--color-surface-cream-strong: #e8e0d2`, `--color-surface-dark: #181715`, `--color-surface-dark-soft: #1f1e1b`, `--color-ink: #141413`, `--color-body: #3d3d3a`, `--color-muted: #6c6a64`, `--color-muted-soft: #8e8b82`, `--color-border-hairline: #e6dfd8`.
  2. **Layar Autentikasi (`LoginModal.jsx`)**:
     - Menghapus ikon Sparkles dan nuansa ungu/pink generic AI.
     - Menggunakan monogram arsitektural gelap `DMS` dengan tipografi display serif `Cormorant Garamond` 400 regular (`tracking-tight`).
     - Tombol login diubah menjadi Claude `button-primary` coral (`h-10`, `rounded-md`, `#cc785c` dengan hover `#a9583e`).
  3. **Workspace Asisten Eksekutif (`UserWorkspace.jsx`)**:
     - *Header*: Mengadopsi 64px (`h-16`) top-nav dengan monogram arsitektural `DMS`, pill status database dealer ber-hairline rapi, dan tombol Sesi Baru.
     - *Hero Empty State*: Format `hero-band` Claude dengan judul display serif Cormorant Garamond 400 regular dan 4 kartu kueri cepat berformat `feature-card` Claude (`#efe9de` surface-card, `rounded-lg` 12px, border hairline halus, hover border coral).
     - *Message Bubble*: Pesan pengguna berformat Claude `product-mockup-card-dark` (`bg-surface-dark text-on-dark rounded-lg p-4 font-sans`).
     - *Input Console*: Berfokus tenang dengan hairline hangat, focus ring coral lembut (`focus-within:ring-primary/15`), dan tombol kirim coral tactile.
  4. **Kartu Jawaban & Window Artifact (`AssistantAnswerCard.jsx`)**:
     - *SQL Code Block*: Dirombak menjadi signature Claude `code-window-card` (`bg-surface-dark` #181715 dengan container luar ber-border halus, window control bar 3 titik berwarna Apple #ff5f57, #febc2e, #28c840, tab `query.sql`, tombol Salin SQL, dan teks SQL JetBrains Mono `#f5f4ef`).
     - *Pilar 3S Multi-Table & Category Tabs*: Berganti ke Claude `category-tab` (`rounded-md`, aktif dengan `bg-canvas border border-hairline text-primary`).
     - *Tabel & Aksi*: Menyelaraskan tombol `Unduh Excel` dan `Salin Tabel` ke Claude `button-secondary` (`bg-canvas border border-hairline rounded-md text-ink hover:bg-surface-soft`).
  5. **Sidebar Riwayat Chat (`ChatHistorySidebar.jsx`)**:
     - Header diselaraskan dengan ketinggian 64px (`h-16`).
     - Tombol `+ Sesi Percakapan Baru` menggunakan coral primary CTA (`bg-primary text-on-primary rounded-md h-10`).
     - Sesi aktif berganti ke Claude active item (`bg-surface-cream-strong text-ink font-medium border-l-2 border-l-primary rounded-md`).
  6. **Kartu Dialog Klarifikasi Parameter (`ClarificationCard.jsx`)**:
     - Dibungkus dalam kontainer `bg-surface-card border border-hairline rounded-lg`.
     - Opsi pilihan diformat sebagai Claude `connector-tile` (`bg-canvas border border-hairline hover:bg-surface-cream-strong hover:border-primary/50 rounded-md`).

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 56.75s** (100% lulus tanpa kegagalan).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.33s).
  - Visual Browser Verification via Chrome DevTools MCP:
    - Terverifikasi pada viewport desktop nyata di `http://localhost:5173/`.
    - Tangkapan layar hero, dossier eksekutif, dark code window card, dan table view membuktikan antarmuka editorial hangat dan bebas AI-slop secara nyata.

### 3ab. Restorasi Icon Bot Warm Coral, Tipografi Ringkasan, & Struktur Analisis Narasi (2026-09-07)

- **Masalah yang Diatasi**:
  1. **Gambar 1 (Top Navigation Brand)**: Kotak hitam monogram `[DMS]` membuat header terasa kaku dan kehilangan ikonografi ramah asisten bot.
  2. **Gambar 2 (Assistant Message Header)**: Monogram hitam `[AI]` dipertanyakan user karena menggunakan warna hitam solid dan bukan icon bot.
  3. **Gambar 3 (Keterbacaan Ringkasan & Analisis "Semut Berbaris")**: Font ringkasan Cormorant Garamond italic sulit dibaca cepat di monitor resolusi standar, dan teks penjelasan naratif eksekutif berupa satu paragraf raksasa tanpa jeda baris yang padat seperti semut berbaris.

- **Solusi & Perubahan**:
  1. **Restorasi Icon Bot & Brand Header (`UserWorkspace.jsx` & `LoginModal.jsx`)**:
     - Menggantikan monogram kotak hitam `[DMS]` di top-nav dan login dengan kontainer icon `Bot` (`lucide-react`) hangat berlatar coral lembut (`bg-primary/10 text-primary border border-primary/20 shadow-2xs`).
     - Menstandarkan subjudul menjadi `Asisten Laporan Dealer`.
  2. **Restorasi Icon Bot pada Bubble Asisten (`UserWorkspace.jsx`)**:
     - Menggantikan kotak hitam `[AI]` dengan kontainer `<div className="w-5 h-5 rounded-md bg-primary/10 text-primary flex items-center justify-center shrink-0 border border-primary/20"><Bot size={13} /></div>`.
  3. **Keterbacaan Ringkasan Eksekutif (`AssistantAnswerCard.jsx`)**:
     - Mengganti gaya font dari serif italic miring menjadi sans-serif tegas (`font-sans text-sm sm:text-[15px] leading-relaxed text-ink font-medium`).
  4. **Struktur Naratif Analisis Eksekutif Bebas Semut Berbaris (`AssistantAnswerCard.jsx` & `vanna_engine.py`)**:
     - Backend: Memperketat prompt `buat_penjelasan_naratif` di `vanna_engine.py` untuk mewajibkan 2–3 paragraf pendek dengan pemisah `\n\n`, serta baris terpisah untuk bullet rekomendasi.
     - Frontend: Mengimplementasikan helper `FormattedExecutiveAnalysis` yang secara cerdas mendeteksi kalimat transisi, memecah paragraf panjang, mengisolasi `Rekomendasi:` ke dalam dedicated callout box dengan icon `Compass` dan border coral, serta merender daftar bullet poin dengan dot bulat rapi.

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**).
  - Browser DevTools live testing: Tangkapan layar membuktikan brand bot coral, ringkasan sans-serif tajam, dan narasi analisis terstruktur rapi.

### 3ac. Penyempurnaan Visual & UX Editorial: Warm Bubble, Palet Chart Terracotta, Deduplikasi Judul & Label Bulan (2026-09-07)

- **Masalah yang Diatasi**:
  1. Bubble pesan pengguna berwarna hitam pekat `#181715` yang terlalu kontras dan menusuk mata pada kanvas ivory.
  2. Palet grafik visual Recharts masih menggunakan warna default Tailwind blue `#3b82f6` yang bertabrakan dengan palet terracotta dan cream.
  3. Duplikasi judul grafik di toolbar kartu jawaban (muncul mengambang di samping tombol Salin Tabel dan di dalam kartu grafik).
  4. Label Smart Insights menampilkan *"Baris 6"* alih-alih *"Bulan 6"* karena kolom `bulan` bernilai angka.
  5. Tipografi prompt saran di command deck menggunakan font serif italic yang kurang tegas untuk elemen interaktif.
  6. Kartu login menggunakan `bg-white` murni yang melanggar *Zero Pure White Rule*.
  7. Tidak adanya tombol aksi "Coba Lagi" saat pipeline kueri mengalami kendala jaringan atau error.

- **Solusi & Perubahan**:
  1. **Bubble Pesan Pengguna (`UserWorkspace.jsx`)**: Diubah ke warna permukaan hangat yang elegan: `bg-surface-cream-strong text-ink border border-hairline rounded-lg shadow-2xs font-sans`.
  2. **Palet Warna Chart Terkoordinasi (`AssistantAnswerCard.jsx`)**: Mengganti `BAR_COLORS` menjadi palet editorial terracotta `#cc785c`, deep teal `#2e6f77`, warm amber `#d97706`, dan slate `#475569`.
  3. **Eliminasi Duplikasi Judul (`AssistantAnswerCard.jsx`)**: Menghapus teks judul mengambang di samping tombol toolbar, mempertahankan judul rapi di dalam kartu visual dengan icon `TrendingUp`.
  4. **Penyempurnaan Deteksi Label Kategori (`smartInsights.js`)**: Memprioritaskan kata kunci kategori (`bulan`, `tahun`, `periode`, dsb.) dan memformat label otomatis (`Bulan 6`, `Tahun 2025`).
  5. **Tipografi Command Deck (`UserWorkspace.jsx`)**: Mengubah prompt saran menjadi `font-sans font-medium text-xs text-ink` yang bersih dan tegas.
  6. **Penyelarasan Kartu Login (`LoginModal.jsx`)**: Mengubah kontainer form menjadi `bg-surface-card rounded-xl border border-hairline`.
  7. **Tombol Coba Lagi pada Error (`UserWorkspace.jsx`)**: Menambahkan tombol `Coba Lagi` dengan ikon `RotateCcw` di samping judul `Pemeriksaan Gagal`.

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 40.95s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 2.64s).

### 3ad. Redesign Sidebar History Chat Bergaya Claude Editorial & Fix Hydration Array (2026-09-07)

- **Masalah yang Diatasi**:
  1. **Tampilan Sidebar Kaku & Boros Ruang**: Header sidebar setinggi 64px menumpuk canggung di bawah navbar utama, diikuti tombol raksasa berwarna oranye menyala `+ Sesi Percakapan Baru` yang memakan hampir 200px vertikal sebelum daftar percakapan terlihat.
  2. **Active State Kasar**: Item percakapan aktif menggunakan multi-border tebal (`border-l-2 border-primary border-y border-r border-hairline shadow-2xs`) yang terlihat seperti badge kaku bukan item daftar yang halus.
  3. **Metadata Waktu Nihil**: Item riwayat tidak menampilkan kapan percakapan dilakukan atau jumlah kueri.
  4. **Bug Hydration Percakapan Kosong**: `api.getConversations` dari backend mengembalikan *raw list array* `[...]`, namun kode `UserWorkspace.jsx` mencoba membaca `data.conversations`, sehingga daftar riwayat selalu terbaca `undefined` dan dianggap kosong (`[]`) meski data tersimpan di PostgreSQL.

- **Solusi & Perubahan**:
  1. **Fix Parsing Hydration Data (`UserWorkspace.jsx`)**: Mengubah `const list = Array.isArray(data) ? data : (data?.conversations || [])`, sehingga seluruh sesi tersimpan di database langsung ter-hydrate secara instan ke dalam sidebar.
  2. **Header Compact & Minimalis (`ChatHistorySidebar.jsx`)**: Mengganti header tumpuk 64px dengan header kompak setinggi `h-14` berikon `History` coral, tipografi serif anggun "Arsip Percakapan", badge penghitung total sesi, dan tombol ciutkan yang selaras.
  3. **Tombol Percakapan Baru Taktil & Elegan (`ChatHistorySidebar.jsx`)**: Mengganti tombol oranye mencolok dengan tombol berarsitektur Claude: `bg-canvas hover:bg-surface-cream-strong border border-hairline` dengan ikon `MessageSquarePlus` coral dan shortcut hint `+`.
  4. **Search Bar Terintegrasi**: Bilah pencarian halus dengan ikon lup dan tombol reset `X` yang tidak merusak tata letak.
  5. **Item Percakapan dengan Timestamp & Indicator Dot**: Item aktif kini menggunakan latar `bg-surface-cream-strong` dengan titik coral hangat (`w-1.5 h-1.5 bg-primary`). Menampilkan waktu relatif (`13:05`, `Kemarin`, `Sen`) yang secara elegan berganti menjadi tombol hapus saat di-hover.
  6. **Inline Delete Confirmation**: Konfirmasi hapus yang mulus tanpa merusak tata letak daftar.
  7. **Empty & Footer State Anggun**: Menampilkan ilustrasi bot lembut dengan pesan edukatif, serta footer minimalis dengan total sesi tersimpan dan tombol pembersihan terkonfirmasi.

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 37.42s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.31s).

### 3ae. Floating Edge Tab Handle Sidebar: Eliminasi Total Layout Shift Navbar (2026-09-07)

- **Masalah yang Diatasi**:
  - Ketika sidebar ditutup, tombol buka sidebar sebelumnya disuntikkan dinamis ke dalam navbar atas di sebelah kiri logo brand `[Bot] DMS AI Platform`.
  - Hal ini menyebabkan:
    1. Logo brand dan judul aplikasi terdorong ke kanan saat ditutup (*jarring layout shift*).
    2. Tombol toggle melompat vertikal dari area sidebar (di bawah navbar) ke dalam navbar atas.
    3. Penampilan navbar berubah-ubah dan tidak konsisten.

- **Solusi & Perubahan (Gaya Ide 3 - Linear & Cursor Floating Handle)**:
  1. **Navbar 100% Statis & Suci (`UserWorkspace.jsx`)**: Menghapus tombol toggle dari header navbar atas. Logo brand `[Bot]` dan teks `DMS AI Platform` kini terkunci statis di pojok kiri atas dan tidak pernah bergeser 1 piksel pun, baik saat sidebar dibuka maupun ditutup.
  2. **Floating Edge Tab Handle (`UserWorkspace.jsx`)**: Saat sidebar ditutup, muncul sebuah tab handle mengambang yang menempel rapi di garis batas tepi kiri layar (`absolute left-0 top-3 z-30`). Berdesain arsitektural (`bg-surface-card hover:bg-surface-cream-strong border-y border-r border-hairline rounded-r-xl shadow-xs`), tab ini memuat ikon `PanelLeftOpen` coral dan label teks "Riwayat Chat".
  3. **Pengalaman Pengguna Tanpa Goyang**: Navbar atas tetap tenang dan stabil, sementara akses membuka kembali riwayat percakapan berada persis di tepi kiri tempat sidebar akan muncul.

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 37.42s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 846ms).

### 3af. Animasi Slide Mulus (Framer Motion) & Tipografi Ringan Non-Bold (2026-09-07)

- **Masalah yang Diatasi**:
  1. **Hilangnya Animasi**: Sidebar sebelumnya langsung hilang atau muncul seketika secara mendadak (`return null`), tanpa animasi geser (*slide transition*), begitu pula tombol *floating edge handle*.
  2. **Ketebalan Teks (Bold)**: Penggunaan `font-medium` dan `font-semibold` pada item percakapan aktif, tombol, dan header sidebar membuat tipografi terlihat tebal/berat di monitor, tidak sesuai dengan estetika editorial tipis dan elegan.

- **Solusi & Perubahan**:
  1. **Animasi Slide Mulus Sidebar (`ChatHistorySidebar.jsx` & `UserWorkspace.jsx`)**:
     - Membungkus sidebar dalam `<AnimatePresence initial={false}>` dan komponen `<motion.aside>`.
     - Mengatur transisi geser horizontal (`width: 0 -> 288px`, `opacity: 0 -> 1`) dengan kurva cubic-bezier halus (`[0.16, 1, 0.3, 1]`) selama 220ms.
     - Mengunci tata letak konten dalam kontainer `w-72 shrink-0` agar teks tidak mengalami kompresi teks (*squish*) saat proses animasi berlangsung.
  2. **Animasi Geser Masuk Floating Handle (`UserWorkspace.jsx`)**:
     - Menggunakan `<AnimatePresence>` dan `<motion.button>` dengan animasi geser horizontal dari tepi kiri (`x: -30 -> 0`).
  3. **Penghapusan Teks Bold/Tebal (Font-Normal Refinement)**:
     - Mengubah seluruh label (judul percakapan, header "Arsip Percakapan", tombol "Percakapan Baru", dan teks "Riwayat Chat") menjadi `font-normal`.
     - Teks kini tampil sangat tipis, tajam, dan elegan (*crisp editorial typography*).

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 37.42s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 938ms).

### 3ag. Penyempurnaan Tipografi Sidebar, Arsip Percakapan & Polish UI/UX (2026-09-07)

- **Masalah & Masukan Pengguna**:
  1. **Teks "Arsip Percakapan" Terlalu Kecil**: Ukuran sebelumnya `text-xs` (12px serif) tampak sangat kecil dan sulit dibaca di monitor standar.
  2. **Klarifikasi Ketebalan Font (Bold)**: Pengguna mengklarifikasi bahwa yang dimaksud tidak boleh bold hanyalah teks *"Riwayat Chat"* pada floating edge handle. Elemen lainnya (seperti tombol aksi "Percakapan Baru", header grup waktu, dan sesi chat aktif) perlu mempertahankan bobot `font-medium`/`font-semibold` agar hirarki visual tetap jelas.
  3. **Audit Menyeluruh UI, UX, Animasi & Performa**: Menyelaraskan seluruh interaksi aplikasi dari scrollbar tebal default Windows, kemudahan navigasi keyboard, hingga umpan balik taktil klik.

- **Solusi & Implementasi Teknis**:
  1. **Pembesaran Tipografi "Arsip Percakapan" (`ChatHistorySidebar.jsx`)**:
     - Mengubah ukuran teks dari `text-xs font-normal` menjadi `text-[15px] font-serif font-medium text-ink tracking-tight`.
     - Header kini tampil berwibawa, mudah dibaca, dan proporsional dengan tinggi header 56px (`h-14`).
  2. **Restorasi Hirarki Bobot Tipografi Sidebar (`ChatHistorySidebar.jsx`)**:
     - Tombol "Percakapan Baru": Menggunakan `text-xs font-medium text-ink` dengan hover ring coral.
     - Header grup tanggal (`HARI INI`, `KEMARIN`, dll.): Menggunakan `text-[10px] font-mono uppercase font-semibold text-muted`.
     - Sesi chat aktif: Menggunakan `font-medium text-ink` pada judul sesi, memperjelas sesi mana yang sedang aktif.
     - Sesi chat tidak aktif: Tetap `font-normal text-body` yang ramah di mata.
     - Judul empty state: Menggunakan `text-sm font-serif font-medium text-ink`.
  3. **Preservasi Font-Normal Khusus "Riwayat Chat" (`UserWorkspace.jsx`)**:
     - Memastikan teks "Riwayat Chat" pada floating handle tetap `font-normal text-body group-hover:text-ink` (tidak bold), ditemani badge visual shortcut `Ctrl+B`.
  4. **Scrollbar Ramping Editorial Custom (`frontend/src/index.css`)**:
     - Menggantikan scrollbar default OS Windows yang kaku dan tebal (17px abu-abu) dengan scrollbar ramping 6px bertema hangat (`#d8d0c4` pada thumb dan transparan pada track).
     - Menambahkan kustomisasi warna seleksi teks (`::selection`) hangat bernuansa coral transparan (`rgba(204, 120, 92, 0.2)`).
  5. **Keyboard Shortcut Cepat (`UserWorkspace.jsx`)**:
     - Menambahkan listener keyboard global: `Ctrl+B` (Windows/Linux) atau `Cmd+B` (macOS) untuk toggle buka/tutup sidebar riwayat secara instan.
  6. **Umpan Balik Taktil Tombol Kirim (`UserWorkspace.jsx`)**:
     - Menambahkan transisi `active:scale-95` pada tombol submit chat untuk sensasi klik responsif.

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 48.50s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.13s).

### 3ah. Eliminasi Badge Visual Ctrl+B & Perluasan Trigger Fan-Out Tiap Divisi (2026-09-07)

- **Latar Belakang & Masukan Pengguna**:
  1. **Badge Visual Ctrl+B**: Pengguna meminta teks badge `<kbd>Ctrl+B</kbd>` dihilangkan dari floating handle dan cukup mengandalkan informasi tooltip hover.
  2. **Evaluasi Pertanyaan `tester02` ("bandingkan peforma tiap divisi dalam tiap tahunnya")**:
     - Hasil lama hanya mengeksekusi tabel `untt_penjualan` (hanya Unit Kendaraan, tanpa Jasa Servis Bengkel & Suku Cadang).
     - AI di fitur *Analisis Naratif Eksekutif* bahkan secara eksplisit mendeteksi kelemahan tersebut: *"Catatan penting: kueri yang dijalankan belum memuat dimensi divisi..."*.
     - Penyebab: kata kunci typo `"peforma"` (tanpa 'r') dan frasa `"tiap divisi"` belum terdaftar dalam trigger pattern `fanout_engine.py`.

- **Solusi & Implementasi Teknis**:
  1. **Pembersihan Tombol Floating Handle (`UserWorkspace.jsx`)**:
     - Menghapus elemen `<kbd>` dari tombol mengambang.
     - Menjaga informasi shortcut pada atribut `title="Buka Riwayat Percakapan (Ctrl+B)"` saat di-hover.
  2. **Pembersihan Cache SQL Memory Tunggal (#67)**:
     - Menghapus entri `sql_memory` lama id 67 yang terlanjur menyimpan kueri single-table unit agar tidak terjadi replay usang.
  3. **Perluasan Regex Deteksi Fan-Out 3S (`fanout_engine.py`)**:
     - Menambahkan pola `peforma` dan `divisi` ke dalam `trigger_patterns`.
     - Menambahkan pola `r"\b(?:tiap|setiap|antar|per|semua|lintas)\s+divisi\b"` pada aturan penjualan dan fungsi `cek_apakah_perlu_komparasi`.
  4. **Hasil Pengujian Nyata**:
     - Kueri *"bandingkan peforma tiap divisi dalam tiap tahunnya"* kini sukses menghasilkan **4 Tab Lengkap**:
       1. **Komparasi Antar Divisi**: Tabel ringkasan komparasi volume & omzet sejajar per divisi.
       2. **Unit Kendaraan**: 13 baris data (tahun 2014–2026).
       3. **Jasa Servis Bengkel**: 13 baris data PKB WO servis (tahun 2014–2026).
       4. **Suku Cadang & Sparepart**: 7 baris data part terjual & omzet part (tahun 2020–2026).

- **Hasil Verifikasi**:
  - Backend pytest: **558 passed in 49.19s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.38s).

### 3ai. Strukturisasi Knowledge Base 3S: Global KB vs Tenant Database KB & Sinkronisasi Pgvector (2026-09-07)

- **Latar Belakang & Permasalahan**:
  1. **Kesalahan AI pada Analisis Multi-Divisi**: Pertanyaan komparasi divisi per tahun sebelumnya berisiko hanya mengeksekusi tabel penjualan unit (`untt_penjualan`) tanpa menghubungkan data servis bengkel (`srvt_wo`) dan suku cadang (`srvt_wodetail`).
  2. **Tuntutan Presisi Multi-Tenant**: Tenant `TST_01` terhubung ke database `backup_demo_otobitzcloud` dengan **2.387 tabel**. Tanpa pemisahan tegas antara pengetahuan universal (Global KB) dan skema fisik spesifik (Tenant KB), AI dapat mengalami kebingungan semantik dan memilih tabel/kolom yang salah.

- **Implementasi Arsitektur Knowledge Base Dua Tingkat (Global vs Tenant)**:
  1. **Global Knowledge Base (Public Automotive Domain Knowledge)**:
     - **Tujuan**: Menyediakan prinsip bisnis otomotif 3S (Sales, Service, Sparepart) universal yang berlaku lintas semua tenant dealer.
     - **Tabel Penyimpanan**: `global_knowledge_base` dan `tenant_vector_kb` (`branch_code = 'GLOBAL'`).
     - **Automotive Domain Thesaurus (`automotive_thesaurus.py`)**:
       - Menambahkan kategori aturan baru `komparasi_divisi_3s`: menegaskan bahwa analisis divisi wajib merangkum Penjualan Unit Kendaraan (`untt_penjualan`), Jasa Servis Bengkel (`srvt_wo`), dan Pemakaian Suku Cadang (`srvt_wodetail.part > 0`).
       - Memperbaiki aturan stok gudang bengkel: rumus sisa stok adalah `stockawal + masuk - keluar` dari `srvt_stockparts` (bukan saldoakhir).
       - Menambahkan aturan penjualan sparepart bengkel melalui kolom `srvt_wodetail.part` (> 0).
     - **8 Golden Few-Shot Dealership Templates**:
       1. Komparasi performa tahunan 3 pilar divisi (Sales, Service, Sparepart).
       2. Tren omzet dan volume penjualan unit kendaraan bulanan (`batal = false`, `retur = false`).
       3. Tren unit entry dan total biaya estimasi servis bengkel bulanan (`srvt_wo.batal = false`).
       4. Top 10 suku cadang terlaris berdasarkan nilai pemakaian di bengkel (`srvt_wodetail.part`).
       5. Top 10 customer dengan pembelian unit terbanyak via 2-hop SPK (`untt_penjualan -> untt_pesanankendaraan -> glbm_customer`).
       6. Perbandingan pembelian unit kendaraan tahun 2025 vs 2026 (`untt_pembelian.tglinvoice`).
       7. Stok unit kendaraan ready berdasarkan tipe mobil (`untt_datakendaraan -> untm_tipe`).
       8. Sisa stok suku cadang gudang bengkel yang menipis/kritis (`stockawal + masuk - keluar <= 5`).
     - **Vektorisasi Pgvector**: Seluruh 8 template SQL dan 9 aturan thesaurus berhasil divektorisasi ke `tenant_vector_kb` (IDs 2416–2423 + 9 thesaurus).

  2. **Tenant Database Knowledge Base (`tenants.knowledge_base` untuk TST_01)**:
     - **Tujuan**: Menampung spesifikasi teknis fisik khusus database `backup_demo_otobitzcloud`.
     - **Allowlist Ketat (12 Tabel Operasional dari 2.387 Tabel)**:
       `untt_penjualan`, `untt_pembelian`, `untt_pesanankendaraan`, `untt_datakendaraan`, `untm_tipe`, `untm_model`, `srvt_wo`, `srvt_wodetail`, `srvt_stockparts`, `glbm_customer`, `glbm_cabang`, `vw_untt_penjualan`.
     - **Catatan Kolom Fisik Lengkap**: Deskripsi semantik operasional untuk semua kolom kunci di 12 tabel (misal: `hjakhir`, `hpunit`, `totalestimasibiaya`, `jasa`, `part`, `cogs`, `tglinvoice`, `thnpembuatan`).
     - **Pemetaan Relasi Eksplisit**: Mendefinisikan jalur join 2-hop untuk data customer dari transaksi penjualan (`untt_penjualan.nomor_pesanan -> untt_pesanankendaraan.nomor -> glbm_customer.nomor`), relasi WO ke customer dan unit kendaraan, serta relasi tipe mobil ke model kendaraan.
     - **Glossary Bisnis Spesifik**: Istilah-istilah percakapan dealer yang dipetakan langsung ke ekspresi SQL PostgreSQL.

- **Hasil Pengujian & Verifikasi Nyata**:
  - Seluruh 8 Golden Queries diuji langsung ke tenant database `backup_demo_otobitzcloud` (PostgreSQL port 5432) dan menghasilkan **100% SUKSES** dengan data nyata yang akurat.
  - Pengujian kueri *"bandingkan peforma tiap divisi dalam tiap tahunnya"* melalui `cari_konteks_pgvector` membuktikan bahwa pgvector secara akurat mengambil panduan 3S dan mendeteksi tabel `untt_penjualan`, `srvt_wo`, `srvt_wodetail`, dan `srvt_stockparts` pada peringkat teratas.
  - Backend compileall: **exit 0**.
  - Backend pytest: **558 passed in 41.37s** (100% lulus).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.15s).

### 3aj. Alur Komparasi Progresif (Gaya 1 Terpadu -> Tawaran Gaya 2 Terpisah) & Penegakan Disiplin Zero-Emoji

- **Konteks & Masalah**:
  1. Pengguna menginginkan alur perbandingan dua periode waktu (misal *"2024 vs 2025"*) yang fleksibel: default menjawab dengan **Gaya 1** (1 tabel komparasi side-by-side terpadu yang ringkas), sambil secara proaktif menawarkan apakah pengguna ingin melihat tabel rincian transaksi masing-masing periode secara terpisah (**Gaya 2**).
  2. Pengguna secara mutlak melarang penggunaan emoji unicode: *"JANGAN MENGGUNAKAN EMOJI! gunakan icon.."*. Semua indikator visual, judul tab, tombol saran, dan narasi wajib 100% menggunakan SVG Icon Lucide (`lucide-react`).
  3. Eliminasi total label dan jargon buatan "3S Dealer" di seluruh antarmuka.

- **Solusi Arsitektur & Teknis**:
  1. **Backend (`fanout_engine.py`, `vanna_engine.py`, `presenter.py`)**:
     - `_deteksi_kueri_komparasi_periode`: mendeteksi kueri perbandingan antar tahun/periode secara deterministik (0 token).
     - Menghasilkan saran lokal bebas emoji:
       - `"Tampilkan rincian transaksi {topik} tahun {p1} dan {p2} secara terpisah"`
       - `"Lihat detail transaksi {topik} tahun {p1}"`
       - `"Lihat detail transaksi {topik} tahun {p2}"`
     - `cek_apakah_minta_rincian_terpisah`: mendeteksi permintaan tabel rincian terpisah (Gaya 2) dan secara otomatis memecah eksekusi ke multi-tab murni temporal (*Tab "Rincian Tahun 2024"* dan *Tab "Rincian Tahun 2025"* ber-icon `Calendar`), tanpa kategori artifisial 3S.
     - `_bersihkan_emoji_teks`: filter regex ketat yang membuang seluruh karakter emoji 4-byte (`[\U00010000-\U0010ffff]`) dan simbol dingbat dari ringkasan, saran, dan respons sistem.
  2. **Frontend (`AssistantAnswerCard.jsx`)**:
     - Memasang komponen `ProactiveBreakdownOffer` saat mendeteksi kueri komparasi atau chip rincian terpisah.
     - Menggunakan icon Lucide: `SplitSquareVertical`, `ArrowRight`, `Calendar`, `Table2`.
     - Klik chip secara instan mengirim prompt ke input pengguna via `onAsk(s)`.
  3. **Unit Testing (`test_progressive_comparison.py`)**:
     - 4 test unit baru menguji ekstraksi periode, deteksi komparasi, deteksi rincian terpisah, dan pembersihan emoji. Total suite meningkat menjadi 562 test.

- **Verifikasi**:
  - `compileall app`: exit 0
  - `pytest tests/`: 562 passed
  - `npm run lint`: 0 error
  - `npm run build`: exit 0

### 3ak. Format Otomatis Cerdas Tanggal dan Waktu pada Tabel dan Ekspor Excel (commit: 4d8d635)

- **Masalah**:
  - Tanggal invoice (`tglinvoice`) dan kolom timestamp lainnya dari PostgreSQL tampil mentah berupa format ISO string (misal `2025-11-11T00:00:00`, `2026-07-10T00:00:00`).
  - Pengguna meminta format otomatis cerdas:
    1. Hanya tanggal: jika nilai berupa tanggal atau jam 00:00:00 (cth: `11 Nov 2025`).
    2. Hanya waktu: jika nilai berupa waktu saja (cth: `14:30`).
    3. Keduanya: jika terdapat tanggal dan waktu nyata bukan jam 00:00:00 (cth: `11 Nov 2025, 14:35`).
    4. Bebas pergeseran zona waktu (tidak boleh bergeser hari akibat konversi UTC).

- **Solusi & Implementasi**:
  1. **Frontend (`AssistantAnswerCard.jsx`)**:
     - `formatTanggalWaktu(nilai)`: regex parser akurat tanpa UTC drift (menggunakan konstruktor lokal `new Date(year, month - 1, day)`).
     - Otomatis membedakan waktu saja, tanggal saja (`00:00:00` diabaikan menjadi tanggal murni), dan tanggal beserta waktu.
     - Terintegrasi langsung pada `formatSel`, fungsi salin clipboard (`handleCopyTable`), serta styling sel tabel `td` dengan `font-mono tabular-nums text-left text-body`.
  2. **Backend Ekspor Excel (`report_exporter.py`)**:
     - `_parse_date_or_time(val)`: mengonversi string ISO/date menjadi objek Python native `datetime.date`, `datetime.datetime`, atau `datetime.time` dengan format Excel akuntansi yang tepat (`DD/MM/YYYY`, `DD/MM/YYYY HH:MM`, `HH:MM`).
     - Sel Excel kini dikenali sebagai tipe tanggal/waktu asli oleh Microsoft Excel, memungkinkan filter tanggal dan agregasi otomatis.

- **Verifikasi Nyata**:
  - Backend compile & pytest: **562 passed** (exit code 0).
  - Frontend lint: **0 error** (exit code 0).
  - Frontend build: **exit code 0**.
  - Browser DevTools MCP Live: tabel `tglinvoice` terverifikasi merender `11 Nov 2025`, `05 Nov 2025`, `10 Jul 2026`, `29 Jun 2026` secara rapi dan konsisten.

## 3al. Perbaikan Indikator Statistik Utama, Pelatihan AI Sisi User & Verifikasi Menyeluruh

- **Latar Belakang & Masalah**:
  1. Kartu jawaban menampilkan "Indikator Statistik Utama" bernilai 0: `Tertinggi: ... (0)`, `Total: 0`, `Rata-rata: 0`.
  2. Tombol "Latih Jawaban Ini" memanggil endpoint admin (`/admin/vanna/train`) yang menyebabkan error 403 Forbidden bagi pengguna biasa (`tester01`).
  3. Keraguan pengguna terkait fungsionalitas "Analisis Naratif Eksekutif", "Jawaban benar / salah", konsep 1 vs banyak tabel, serta cara kerja memori AI saat sesi percakapan berlangsung.

- **Akar Masalah & Solusi Teknis**:
  1. **Deteksi Kolom Metrik Statistik Pintar (`frontend/src/utils/smartInsights.js`)**:
     - Variabel `metricColIdx` sebelumnya terdefinisi `-1` dan tidak memiliki alur penugasan (assign) nilai kolom numerik, menyebabkan ekstraksi nilai bernilai `NaN` -> `0`.
     - Ditambahkan algoritma pemindaian kolom metrik berjenjang:
       - Prioritas 1: Kolom berstatus uang eksplisit (`isKolomUang`) yang memiliki data numerik.
       - Prioritas 2: Kolom kuantitas eksplisit (`isKolomKuantitas`) yang memiliki data numerik.
       - Prioritas 3: Kolom numerik pertama yang bukan identifier (`isIdentifierColumn`).
       - Prioritas 4: Kolom numerik apa pun yang tersisa.
     - Memperbaiki regex `IDENTIFIER_KEYWORDS`: sebelumnya `'hp'` mencocokkan substring pada `'hpunit'`, `'hpdpp'`, `'hpppn'`. Diperbaiki dengan regex batas kata `/(?:^|_)(?:no)?hp(?:_|$)|telepon|phone|telp/i` sehingga kolom biaya otomotif tidak keliru dianggap nomor telepon/ID.
     - Menambahkan `'hpunit'`, `'hpdpp'`, `'hpppn'`, `'hppbm'`, `'hp_unit'`, `'harga_unit'`, `'harga_per_unit'` ke dalam daftar `EKSPLISIT_UANG` pada `smartInsights.js` dan `AssistantAnswerCard.jsx` agar tidak tertimpa oleh aturan kuantitas `'unit'`.
     - Membatasi kalkulasi tren persentase (`deltaPersen`) khusus pada data yang berorientasi deret waktu (`isTimeSeriesCategory`: tahun, bulan, periode, tanggal).
  2. **Endpoint Pelatihan AI untuk User (`POST /chat/train`)**:
     - Menambahkan endpoint `POST /chat/train` di `backend/app/routers/chat.py` dengan dependency otorisasi pengguna (`require_user_role`) dan verifikasi `allowed_branches`.
     - Mengubah pemanggilan `api.trainVanna` pada `frontend/src/services/api.js` ke `/chat/train`.
     - Vektor embedding pertanyaan dan SQL disimpan langsung ke tabel `vanna_training_data` dengan status `success` via pgvector FastEmbed BGE-small.
  3. **Verifikasi Fitur "Analisis Naratif Eksekutif"**:
     - Mengalihkan provider AI global ke koneksi stabil dan responsif (`XKiro` / `qwen/qwen3.8-max:free`).
     - Diuji langsung pada browser via DevTools: klik tombol "Analisis Naratif Eksekutif" menghasilkan analisis komprehensif dua bagian (`ANALISIS EKSEKUTIF DATA` & `REKOMENDASI TINDAKAN STRATEGIS`).

- **Verifikasi & Bukti Nyata**:
  - Kartu Komparasi 2025 vs 2026: `Tren -98.4% | Tertinggi: Tahun 2025 (Rp 75.58 Miliar) | Total: Rp 76.79 Miliar | Rata-rata: Rp 38.39 Miliar`.
  - Tab 2025 (50 baris): `Tertinggi: UI-210-25100001 (Rp 527.73 Juta) | Total: Rp 9.72 Miliar | Rata-rata: Rp 194.38 Juta`.
  - Tab 2026 (6 baris): `Tertinggi: UI-210-26060003 (Rp 392.67 Juta) | Total: Rp 1.20 Miliar | Rata-rata: Rp 200.15 Juta`.
  - Backend pytest: **562 passed** (100% lulus dalam 37.47s).
  - Frontend lint: **0 error** (100% lulus).
  - Frontend build: **exit code 0** (1.21s).

## 3am. Penyelarasan Konteks Percakapan Multi-Turn & Koreksi Kolom Skema Riil Tabel Rincian

- **Latar Belakang & Masalah (Laporan Pengguna)**:
  1. *"data juga berbeda dari yg sebelumnyaa..":* Pengguna sebelumnya membandingkan **pembelian** unit 2025 vs 2026 (`untt_pembelian`, 2025 = Rp 75,58 Miliar). Kemudian menanyakan pertanyaan lanjutan eliptikal: *"bagaimana jika dibandingakn dengan 2024 vs 2025?"*. Karena sistem tidak meneruskan konteks topik percakapan aktif (`pembelian`), AI salah mengasumsikan pertanyaan sebagai **penjualan** (`untt_penjualan`, 2025 = Rp 69,82 Miliar), sehingga data tahun 2025 tampak berubah/inkonsisten bagi pengguna.
  2. *"baru lohh gw tes, langsung gabisa..":* Ketika pengguna mengklik chip saran rincian terpisah, kueri rincian terpisah `untt_penjualan` gagal total di database tenant dengan pesan kesalahan: `column "hargajual" does not exist` (karena nama kolom fisik PostgreSQL di tabel dealer adalah `hjunit`). Akibatnya sistem merender: *"Tidak ada data"*.
  3. Chip rekomendasi memunculkan anomali teks: duplikasi kata `"rincian transaksi transaksi"` serta kekosongan string tahun (`"tahun  vs  "`).
  4. SQL Memory replay memutar ulang entri salah yang pernah tersimpan karena tidak memvalidasi kesesuaian domain (*topic mismatch*).

- **Akar Masalah & Solusi Teknis**:
  1. **Multi-Turn Context Inheritance (`vanna_engine.py`)**:
     - Fungsi `deteksi_topik_riwayat_percakapan(core_pool, conversation_id)`: Memeriksa riwayat pesan user terdahulu dan judul sesi percakapan untuk mendeteksi topik aktif (`pembelian`, `penjualan`, `servis`, `sparepart`).
     - Jika pengguna mengajukan pertanyaan perbandingan tanpa menyebutkan entitas (misal: *"bagaimana jika dibandingakn dengan 2024 vs 2025?"*), konteks `pembelian` otomatis disuntikkan ke RAG pgvector dan prompt LLM:
       `Active Multi-turn Conversation Context: The user is currently discussing 'pembelian'...`.
     - Kueri yang dihasilkan konsisten menargetkan `untt_pembelian`: 2024 (963 unit, Rp 230,28 Miliar) & 2025 (349 unit, Rp 75,58 Miliar — persis sama dengan kartu sebelumnya).
  2. **Koreksi Kolom Skema Fisik Dealer (`vanna_engine.py` & `fanout_engine.py`)**:
     - Memperbaiki kolom `untt_penjualan` dari `"hargajual"` menjadi kolom fisik riil `"nomor, tanggal, nomor_pesanan, norangka, hjunit, diskon, hjakhir"`.
     - Menyelaraskan `date_col` di `fanout_engine.py` untuk tabel dealer (`tanggal` untuk `untt_penjualan`/`srvt_wo`/`prtt_penjualan`, dan `tglinvoice` untuk `untt_pembelian`).
     - Menambahkan parameter `p1`, `p2`, dan `topic` pada kamus kembalian `cek_apakah_minta_rincian_terpisah` sehingga saran chip terisi sempurna tanpa ada kata tahun yang kosong.
  3. **Pemberantasan Duplikasi Kata Chip Saran**:
     - Menghilangkan frasa `transaksi transaksi`. Menggunakan `transaksi {subject}` jika subjek spesifik terdeteksi (cth: `transaksi pembelian`), atau `data transaksi` jika subjek bersifat umum.
  4. **Topic-Aware SQL Memory Replay**:
     - Menambahkan guard `topic_mismatch` sebelum memutar ulang `sql_memory`: jika sesi aktif membahas `pembelian` namun SQL tersimpan menargetkan `untt_penjualan`, SQL Memory replay dilewati (dianggap MISS) dan dialihkan ke pemrosesan topik aktif.

- **Verifikasi & Bukti Nyata**:
  - Test skrip `test_multi_turn_fix.py`: **4/4 passed (100%)**.
  - Test follow-up kueri `test_followup.py`: berhasil menghasilkan SQL `untt_pembelian` 2024 vs 2025 dengan omzet Rp 230,28 M vs Rp 75,58 Miliar (konsistensi terbukti).
  - Test rincian terpisah `test_rincian_pembelian.py`: Tab 2024 (50 baris) & Tab 2025 (50 baris) berhasil dieksekusi dan tampil lengkap di browser.
  - Backend pytest: **562 passed** (100% lulus dalam 53.09s).
  - Frontend lint: **0 error** (100% lulus).

### 3an. Standardisasi Satuan Finansial Eksekutif: Juta, Miliar, Triliun (2026-09-08)

- **Latar Belakang & Masalah**:
  - Pengguna mendapati bahwa pada bagian "Ringkasan Eksekutif" dan indikator analitik tertentu, angka-angka besar ditampilkan sebagai angka mentah ribuan panjang (cth: `total Rp 189.924.000.000`) atau salah melabeli kolom biaya otomotif (cth: `310.578.000 hpunit` atau `225.713.358.000 nominal pembelian`) karena kolom mengandung substring `unit` atau `total` sehingga tertangkap oleh cabang penanganan kuantitas/frekuensi.
  - Pengguna menginstruksikan agar seluruh ringkasan eksekutif secara otomatis menggunakan satuan mata uang Indonesia human-readable: **Juta**, **Miliar**, dan **Triliun** dengan pemisah desimal koma standar Indonesia (`Rp 189,92 Miliar`, `Rp 310,58 Juta`, `Rp 2,5 Triliun`).

- **Perubahan Teknis**:
  1. **`backend/app/services/vanna_engine.py`**:
     - Menambahkan fungsi helper `_format_rupiah_human(val)` yang mengonversi angka `>= 1_000_000_000_000` ke `Rp X,XX Triliun`, `>= 1_000_000_000` ke `Rp X,XX Miliar`, `>= 1_000_000` ke `Rp X,XX Juta`, dengan pembulatan 2 desimal rapi (menghilangkan trailing nol) dan koma desimal Indonesia.
     - Memperbarui `_format_ringkasan_otomatis`:
       - Single row (`n == 1`): Mendeteksi kolom biaya/finansial otomotif eksplisit (`hpunit`, `hpdpp`, `hpppn`, `hppbm`, `hjunit`, `hjakhir`, `totalestimasibiaya`, `totalakhir`, `nominal`) sebelum kuantitas, dan memformat dengan `_format_rupiah_human`.
       - Comparison row (`"tahun" in columns`): Memformat `col_uang` dengan `total {_format_rupiah_human(u_val)}` (sehingga menghasilkan `total Rp 189,92 Miliar` alih-alih `total Rp 189.924.000.000`).
  2. **`backend/app/services/fanout_engine.py`**:
     - Memperbarui `_format_rupiah_singkat` untuk mendukung Triliun, Miliar, dan Juta secara konsisten (menggantikan singkatan `M` dan `Jt`).
     - Memperluas `UANG_KEYWORDS_ALL` mencakup `nominal`, `pembelian`, `penjualan`, `hpunit`, `hpdpp`, `hpppn`, `hppbm`, `hjunit`, `hjakhir`, `totalestimasibiaya`, `totalakhir`.
     - Memperbaiki `susun_tab_komparasi_divisi`: Mencegah kolom bernilai uang seperti `total_pembelian` atau `nominal_pembelian` salah teragregasi ke dalam `div_volume` (volume transaksi). Kolom uang selalu teragregasi ke `div_omzet`.
     - Memperbaiki tab rincian transaksi (`is_rincian_item`): Mengagregasi total nominal baris sampel dan menampilkan `{title}: {len(rows)} transaksi (total {_format_rupiah_singkat(total_nominal)})` secara elegan.
  3. **`frontend/src/utils/smartInsights.js`**:
     - Menambahkan ambang batas `>= 1_000_000_000_000` (`Triliun`) pada `formatAngkaAtauUang`.
     - Menyelaraskan format desimal ke standar Indonesia (koma `,` dan peniadaan `.00` / `,00`).
  4. **`frontend/src/components/User/AssistantAnswerCard.jsx`**:
     - Menambahkan helper `formatNominalSingkat(num)`.
     - Memperbarui `bersihkanRingkasan(teks)`:
       - Mengonversi format key-value numerik besar menjadi satuan singkat.
       - Regex pendeteksi angka nominal besar yang didahului `Rp` atau `total Rp` (cth: `total Rp 189.924.000.000` -> `total Rp 189,92 Miliar`).
       - Regex pendeteksi kolom biaya atau nominal yang tertempel suffix teks (cth: `225.713.358.000 nominal pembelian` -> `Rp 225,71 Miliar`, `310.578.000 hpunit` -> `Rp 310,58 Juta`).
       - Ekspansi otomatis singkatan lama `M` / `Jt` / `T` menjadi `Miliar` / `Juta` / `Triliun`.
  5. **Pengujian Unit & Verifikasi**:
     - `backend/tests/test_vanna_engine.py`: Menambahkan pengujian `_format_rupiah_human` dan `_format_ringkasan_otomatis` untuk memastikan assertion format Rupiah human-readable lulus.
     - `backend/tests/test_fanout_engine.py`: Memperbarui assertion `test_susun_ringkasan_eksekutif_multi` untuk memeriksa `Miliar`.

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **562 passed in 81.86s** (100% lulus tanpa kegagalan).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 2.01s).
  - Live Browser Viewport Test via Chrome DevTools MCP:
    - Terverifikasi pada browser `http://localhost:5173/`:
      - Ringkasan Eksekutif: `Perbandingan per tahun: Tahun 2024: 952 transaksi (total Rp 189,92 Miliar), Tahun 2025: 350 transaksi (total Rp 69,83 Miliar).`
      - Ringkasan Tab Rincian: `Rincian Tahun 2024: Rp 310,58 Juta • Rincian Tahun 2025: Rp 137,31 Juta.`
      - Indikator Statistik Utama: `Tertinggi: Tahun 2024 (Rp 189,92 Miliar)`, `Total: Rp 259,75 Miliar`, `Rata-rata: Rp 129,87 Miliar`.

### 3ao. Pemisahan Komparasi Temporal (Gaya 1 vs Gaya 2), Humanisasi Header Kolom Tabel & Pelebaran Sumbu Y Grafik (2026-09-08)

- **Latar Belakang & Masalah yang Diatasi**:
  1. **Anomali Intersepsi Fanout Divisi**: Pertanyaan komparasi tahunan (misal `"Bandingkan pembelian tahun 2024 vs 2025"`) sebelumnya sempat tertangkap oleh aturan umum `pembelian` pada `fanout_engine.py` dan disajikan sebagai multi-tab "Komparasi Antar Divisi", padahal pengguna menanyakan komparasi temporal antar tahun.
  2. **Placeholder Kosong pada Chip Rekomendasi Pertanyaan**: Rekomendasi eksplorasi data selanjutnya sempat menampilkan teks dengan variabel kosong (seperti `"tahun  vs "` atau `"penjualan tahun "`) jika parameter periode pada metadata fanout tidak lengkap.
  3. **Header Kolom Raw Database**: Header tabel data masih menampilkan nama kolom teknis database mentah (`tglinvoice`, `hpunit`, `hpdpp`, `hpppn`, dll.).
  4. **Wrap Vertikal Label Sumbu Y Grafik**: Label nominal angka di sumbu Y chart (seperti `Rp 20 M`) mengalami pemotongan atau wrap vertikal akibat margin kiri dan lebar sumbu Y yang terlalu sempit.

- **Solusi & Implementasi Teknis**:
  1. **Pemisahan Komparasi Temporal dari Fanout Divisi (`fanout_engine.py`)**:
     - Menambahkan guard dini di `cek_apakah_perlu_fanout(question)`: jika `_ekstrak_dua_periode(question)` terdeteksi (seperti perbandingan dua tahun), langsung return `None` sehingga kueri diproses murni sebagai **Gaya 1 (Tabel Tunggal Terkonsolidasi)**.
     - Memperketat `cek_apakah_perlu_komparasi(question)` agar hanya aktif jika terdapat kata kunci divisi operasional yang spesifik (`antar divisi`, `kontribusi divisi`, `unit vs servis/bengkel/part`), bukan sembarang kata `"vs"`.
  2. **Sanitasi Placeholder Chip Saran Pertanyaan (`vanna_engine.py`)**:
     - Memvalidasi bahwa `p1` dan `p2` bernilai non-empty string sebelum merender template chip saran pertanyaan. Menambahkan fallback format jika hanya 1 periode atau tanpa periode.
  3. **Humanisasi Header Kolom Tabel Data (`AssistantAnswerCard.jsx`)**:
     - Membuat kamus label kolom otomotif `COLUMN_LABEL_DICT` (`tglinvoice` -> `Tgl Invoice`, `norangka` -> `No. Rangka (VIN)`, `hpunit` -> `Harga Pokok Unit`, `hpdpp` -> `DPP Pembelian`, `hpppn` -> `PPN Pembelian`, dll.) dengan fallback Title Case kapitalisasi otomatis.
     - Menerapkannya di baris header `<th>` tabel data.
  4. **Pelebaran Sumbu Y & Margin Grafik Visual (`AssistantAnswerCard.jsx`)**:
     - Menambahkan `width={85}` dan `tickMargin={6}` pada `<YAxis>` komponen `BarChart` dan `LineChart`, serta menyesuaikan `margin.left: 10` untuk mencegah teks nominal terpotong atau wrap vertikal.

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **562 passed in 45.19s** (100% lulus tanpa kegagalan).
  - Frontend lint: `npm run lint` **0 errors** (100% lulus).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.24s).
  - Live Browser Viewport Test via Chrome DevTools MCP:
    - Kueri `"Bandingkan pembelian tahun 2024 vs 2025"` memicu klarifikasi domain cerdas: *Pembelian Unit Kendaraan vs Sparepart*.
    - Seleksi "Pembelian Unit Kendaraan" menghasilkan:
      - **Gaya 1 (Tabel Tunggal)**: Baris 2024 (963 unit, Rp 230,28 Miliar) dan 2025 (349 unit, Rp 75,58 Miliar).
      - Header tabel bersih: *Tahun Invoice*, *Unit Dibeli*, *Total Nilai Pembelian*.
      - Sumbu Y grafik horizontal rapi: `Rp 0`, `Rp 60 M`, `Rp 120 M`, `Rp 180 M`, `Rp 240 M`.
      - Chip rekomendasi: `Tampilkan rincian transaksi pembelian tahun 2024 dan 2025 secara terpisah`.
    - Klik chip beralih ke **Gaya 2 (Tab Rincian Terpisah)**:
      - 2 Tab aktif: `Rincian Tahun 2024 (50)` dan `Rincian Tahun 2025 (50)`.
      - Header tabel humanized: *No. Transaksi*, *Tgl Invoice* (`30 Des 2024`), *No. Rangka (VIN)*, *Harga Pokok Unit*, *DPP Pembelian* (`Rp 279.800.000`), *PPN Pembelian* (`Rp 30.778.000`).
      - Chip follow-up presisi terisi parameter: `Bandingkan performa pembelian tahun 2024 vs 2025 dalam satu tabel`, `Tampilkan tren bulanan pembelian tahun 2024`, `Tampilkan tren bulanan pembelian tahun 2025`.

### 3ap. Hardening Domain Suku Cadang/Inventori, Audit Form Accessibility & De-duplikasi Saran (2026-09-08)

- **Latar Belakang & Masalah yang Ditemukan**:
  1. **Kesalahan Kolom Domain Sparepart**: Kueri seputar suku cadang/stok (seperti "Tampilkan 5 suku cadang termahal") sebelumnya gagal dengan error `column "namapart" does not exist`, karena panduan domain sebelumnya salah menyebut kolom nama part sebagai `namapart` pada tabel stok.
  2. **Skema Riil Katalog Sparepart (`srvm_parts`)**: Tabel master suku cadang sebenarnya adalah `srvm_parts` (64.528 baris) dengan kolom `kode`, `nama`, `hargajual`, `hargabeli`, `cogs`, `lokasi`, `minstock`, `maxstock`, dan stok fisik di `srvt_stockparts` dihubungkan via `srvt_stockparts.kode_parts = srvm_parts.kode`.
  3. **Duplicate Key Warning di Konsol Browser**: Tombol chip saran pertanyaan lanjutan sempat memicu error React `Encountered two children with the same key` ketika riwayat sesi lama memuat rekomendasi yang berulang.
  4. **Form Field Accessibility Issue**: Elemen input percakapan, pencarian riwayat, serta filter dan limit pagination tabel belum memiliki atribut `id` dan `name`.
  5. **Label Kolom Finansial & Master Part**: Belum adanya pemetaan `hargajual`, `hargabeli`, `cogs`, `nomor_customer`, `nopolisi`, `penerima`, dan `nama_foreman` pada kamus humanisasi kolom tabel.

- **Solusi & Implementasi Teknis**:
  1. **Koreksi Aturan Domain Suku Cadang (`automotive_thesaurus.py`)**:
     - Memperbarui panduan domain otomotif agar secara eksplisit mereferensikan `srvm_parts` sebagai master katalog sparepart (`kode`, `nama`, `hargajual`, `hargabeli`), dan menjelaskan bahwa kolom nama sparepart adalah `nama` (bukan `namapart`).
     - Menyertakan formula stok fisik gudang yang tepat (`stockawal + masuk - keluar`) dengan relasi `JOIN srvm_parts ON srvt_stockparts.kode_parts = srvm_parts.kode`.
  2. **De-duplikasi Cerdas Chip Saran Pertanyaan (`AssistantAnswerCard.jsx`)**:
     - Mengimplementasikan `Set()` deduplikasi pada `smartSaran` dan menggunakan key berformat `${s}-${idx}` pada pemetaan tombol.
  3. **Penyempurnaan Penjelasan Tab Aktif pada Explain Naratif (`AssistantAnswerCard.jsx`)**:
     - Menambahkan judul tab aktif (misal `Rincian Tahun 2024`) ke parameter pertanyaan `handleExplain` agar narasi analitik fokus pada slice data yang sedang dibuka user.
  4. **Form Accessibility & Atribut ID/Name (`UserWorkspace.jsx`, `ChatHistorySidebar.jsx`, `AssistantAnswerCard.jsx`)**:
     - Menambahkan atribut `id`, `name`, dan `aria-label` pada semua form input (`chat-query`, `search-chat-history`, `table-filter`, `table-pagesize`).
  5. **Perluasan Kamus Header Kolom (`AssistantAnswerCard.jsx`)**:
     - Menambahkan `hargajual: 'Harga Jual'`, `hargabeli: 'Harga Beli'`, `cogs: 'COGS / HPP'`, `nomor_customer: 'No. Customer'`, `nopolisi: 'No. Polisi'`, `penerima: 'Penerima / SA'`, `nama_foreman: 'Nama Foreman'`.

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **562 passed in 61.64s** (100% lulus).
  - Frontend lint: **0 errors**.
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 2.18s).
  - Browser Console: **0 error, 0 warning** (bersih total).
  - Live Testing Multi-Domain:
    - Penjualan Unit: Komparasi 2024 vs 2025 (Gaya 1) & Tab Rincian Terpisah (Gaya 2) berjalan mulus.
    - Servis Bengkel: Kueri work order terbaru sukses menyajikan 5 baris dengan format tanggal+waktu Indonesia dan status boolean.
    - Suku Cadang: Kueri 5 suku cadang termahal sukses menampilkan data riil `srvm_parts` (`TRNS ASSY,BARE Rp 115,39 Juta`, dll.) dan kueri stok menipis sukses mengeksekusi JOIN stok fisik dengan formula `stockawal + masuk - keluar`.
    - Fitur Ekspor Excel, Salin Tabel, Konfirmasi Memory, dan Pelatihan AI pgvector terverifikasi 100% fungsional.

### 3aq. Koreksi Inversi Nilai Komparasi Tahunan, Formatting Kuantitas Suku Cadang & Audit Eksplanatori Cut-Off Data (2026-09-08)

- **Latar Belakang & Masalah (Audit Riwayat `tester02` & `tester01`)**:
  1. **Inversi Nilai Kuantitas vs Rupiah pada Komparasi Tahunan**:
     - Pada kueri komparasi lintas divisi per tahun (*"bandingkan peforma tiap divisi dalam tiap tahunnya"*), ringkasan otomatis menghasilkan nilai terbalik: `Tahun 2026: 944.900.000 transaksi (total Rp 3)` dan `Tahun 2025: 69.825.000.000 transaksi (total Rp 350)`.
     - *Akar masalah*: Kolom `omzet_penjualan_unit` (Rp 944,9 Jt) cocok dengan substring `'unit'` pada deteksi kuantitas lama, sedangkan `volume_unit_terjual` (3 unit) cocok dengan substring `'jual'` pada deteksi nominal uang lama. Angka transaksi dan uang tertukar secara fatal.
  2. **Kuantitas Suku Cadang Terformat Sebagai Rupiah**:
     - Pada ringkasan multi-tab performa 2025 (*"bagaimana performa transaksi tahun 2025"*), kuantitas part terformat sebagai: `Suku Cadang & Sparepart: Rp 117.790, Rp 42,18 Miliar`.
     - *Akar masalah*: Kata `"part"` dan `"penjualan"` berada di daftar deteksi uang `is_money` pada `fanout_engine.py` tanpa memeriksa apakah kolom merupakan kolom kuantitas (`kuantiti_part_terjual`).
     - *Tata bahasa*: Label tata bahasa canggung seperti `350 jumlah unit terjual` dan `13.313 jumlah wo pkb` akibat penggunaan langsung alias kolom dengan kata "jumlah".
  3. **Pertanyaan Eksplanatori Keterbatasan Data Dijawab Dump Kueri 24 Baris**:
     - Pada kueri follow-up *"kenapa data hanya sampai bulan 11?"*, sistem sebelumnya memaksa LLM membuat SQL `SELECT ... LIMIT 24` dan menjawab `Berhasil menampilkan 24 baris data dari database.`, tanpa memberikan jawaban analitik faktual mengenai penyebab ketiadaan data bulan 12.
     - *Fakta empiris database*: Transaksi tahun 2025 pada database cabang TST_01 di seluruh divisi (Unit, Bengkel, Part) memang berakhir pada **18 November 2025** (cut-off snapshot database demo).
  4. **Proteksi Tab Komparasi Divisi Tunggal**:
     - Tab "Komparasi Antar Divisi" sempat muncul ketika hasil kueri hanya memuat 1 domain, menghasilkan tabel 1 baris kontribusi 100%.

- **Solusi & Implementasi Teknis**:
  1. **Klasifikasi Kolom Ketat & Anti-Inversi (`fanout_engine.py` & `vanna_engine.py`)**:
     - Menambahkan fungsi helper terpusat `_is_column_qty` dan `_is_column_money`:
       - `_is_column_qty`: Mengidentifikasi volume, kuantiti, unit, pkb, count secara mutlak dan menolak kolom yang memuat penanda mata uang/biaya/harga.
       - `_is_column_money`: Mengidentifikasi kolom nominal uang hanya jika BUKAN kolom kuantitas.
     - Memperbarui `_format_ringkasan_otomatis` di `vanna_engine.py`:
       - Menjumlahkan seluruh kolom omzet divisi secara agregat per tahun (`total_uang_row`), dan memadankan kuantitas utama (`primary_qty`) dengan label yang tepat (`unit`, `servis`, `part`, `transaksi`).
       - Memperbarui replay SQL Memory: selalu memformat ringkasan secara segar dari data hasil kueri riil (`raw_ringkasan = _format_ringkasan_otomatis(db_rows[:500], columns, question)`) sehingga data tidak pernah basi atau membawa string cacat lama.
  2. **Penyempurnaan Format Kuantitas Part & Tata Bahasa Indonesia (`fanout_engine.py`)**:
     - Mengutamakan pemeriksaan `_is_column_money` dan `_is_column_qty` di `susun_ringkasan_eksekutif_multi`.
     - Membersihkan label redundan: `jumlah_unit_terjual` -> `350 unit terjual`, `jumlah_wo_pkb` -> `13.313 PKB servis`, `kuantiti_part_terjual` -> `117.790 part terjual`.
     - Memastikan angka uang diformat sebagai Rupiah singkat (`Rp 42,18 Miliar`) dan kuantitas sebagai integer bertitik ribuan.
  3. **Penanganan Otomatis Audit Batas Waktu Data / Cut-Off (`vanna_engine.py`)**:
     - Menambahkan fungsi `_is_data_cutoff_question` yang mendeteksi pola pertanyaan seputar ketiadaan data bulan tertentu / transaksi terakhir (`kenapa data hanya sampai bulan ...`, `mengapa cuma sampai ...`, `kapan transaksi terakhir`).
     - Fungsi `tangani_pertanyaan_keterbatasan_data`: mengeksekusi kueri inspeksi faktual `MAX(tanggal)` ke database cabang secara instan (0 token LLM), menyajikan tabel 3 divisi beserta tanggal transaksi terakhir (`18 November 2025`), dan narasi analitik ramah bisnis yang menerangkan cut-off operasional.
  4. **Proteksi Tab Komparasi Sejajar (`vanna_engine.py` & `fanout_engine.py`)**:
     - Mensyaratkan `len(tabs_with_data) > 1` sebelum membentuk tab `komparasi` sehingga tidak ada komparasi divisi artifisial pada kueri domain tunggal.

- **Verifikasi & Bukti Nyata**:
  1. **Unit & Regresi Tests (`test_fanout_engine.py` & `test_vanna_engine.py`)**:
     - `test_column_classification_rules`: Lulus.
     - `test_multitab_spareparts_and_grammar_cleaning`: Lulus (`117.790 part terjual`, `Rp 42,18 Miliar`, bebas `Rp 117.790`).
     - `test_susun_tab_komparasi_single_domain_rejected`: Lulus (return `None` untuk domain tunggal).
     - `test_annual_comparison_anti_inversion`: Lulus (`3 unit (total Rp 1,01 Miliar)` dan `350 unit (total Rp 112 Miliar)`).
     - `test_is_data_cutoff_question_detection`: Lulus (akurasi deteksi 100%).
  2. **Pytest Backend**: **567 passed in 50.11s** (100% lulus tanpa kegagalan).
  3. **Frontend Quality**:
     - `npm run lint`: **0 errors** (100% lulus).
     - `npm run build`: **exit 0** (built in 1.52s).
  4. **Live API Integration Test untuk Akun `tester02`**:
     - Kueri 1 (*"bandingkan peforma tiap divisi dalam tiap tahunnya"*): Menghasilkan `Tahun 2026: 3 unit (total Rp 1,01 Miliar), Tahun 2025: 350 unit (total Rp 112 Miliar), Tahun 2024: 952 unit (total Rp 233,18 Miliar)` — inversi tereliminasi total.
     - Kueri 2 (*"bagaimana performa transaksi tahun 2025"*): Menghasilkan `Unit Kendaraan: 350 unit terjual, Rp 69,83 Miliar • Jasa Servis Bengkel: 13.313 PKB servis • Suku Cadang & Sparepart: 117.790 part terjual, Rp 42,18 Miliar` — kuantitas part dan label tata bahasa sempurna.
     - Kueri 3 (*"kenapa data hanya sampai bulan 11?"*): Menyajikan tabel 3 baris berisi tanggal transaksi terakhir (18 November 2025) dengan narasi eksplanatori cut-off snapshot database yang akurat dan transparan.

### 3ar. Isolasi Sesi Percakapan Riwayat Chat & Klarifikasi Konteks Pertanyaan Keterbatasan Data (2026-09-08)

- **Latar Belakang & Keluhan Pengguna**:
  Pengguna menemukan bahwa pada sesi baru ("+ Percakapan Baru", `conversation_id: null`), ketika mengetik kueri tanpa tahun atau divisi spesifik (*"kenapa data hanya sampai bulan 11?"*), AI langsung menjawab fakta data tahun 2025 di seluruh divisi operasional (Penjualan Unit, Servis Bengkel, Suku Cadang). Pengguna mengeluhkan:
  > *"bro ini gaada chat sebelumnya kok tiba tiba bisa jawab kesana? harusnya baca dari chat chat sebelumnya dong dan gabisa lintas history.."*

- **Akar Penyebab Masalah**:
  1. **Fallback Hardcode Tahun 2025**:
     Pada `vanna_engine.py`, fungsi `_is_data_cutoff_question` memiliki baris fallback:
     `target_year = int(thn_match.group(1)) if thn_match else 2025`
     Ketika pertanyaan tidak memuat tahun, sistem langsung menetapkan tahun 2025 secara asumtif tanpa memeriksa riwayat sesi yang bersangkutan.
  2. **Ketiadaan Pembacaan Konteks Sesi Aktif**:
     Sistem belum membaca tahun transaksi dan topik dari percakapan aktif di sesi tersebut secara terstruktur.
  3. **Kebocoran Kueri Eliptikal via SQL Memory**:
     Kueri eliptikal sebelumnya sempat tersimpan ke `sql_memory` global (misal: *"coba bandingkan keduanya"* atau *"kenapa data hanya sampai bulan 11"*), sehingga dapat memicu SQL Memory Replay (Confidence A) lintas sesi/user lain.

- **Solusi & Rekayasa Arsitektur**:
  1. **Ekstraksi Konteks Percakapan Aktif Terisolasi (`ambil_konteks_percakapan_aktif`)**:
     - Membaca riwayat pesan **HANYA** untuk `conversation_id` aktif (`WHERE conversation_id = $1 ORDER BY id DESC LIMIT 10`).
     - Jika `conversation_id` adalah `None` atau belum ada riwayat: mengembalikan `{"year": None, "topic": None, "has_prior_chat": False}` secara netral (Zero Cross-Session Bleed).
  2. **Pencegahan Tebakan Liar & Interactive Clarification Loop**:
     - Pada `_is_data_cutoff_question(question, active_context=active_context)`:
       - Cek tahun eksplisit di pertanyaan. Jika tidak ada, cek dari `active_context["year"]`.
       - Jika tetap tidak ada: tandai `needs_clarification = True` dan `target_year = None`.
     - Pada `jalankan_mode_vanna`:
       - Jika `needs_clarification`: mengembalikan kartu klarifikasi interaktif (`source: "clarification"`, `status: "clarification_needed"`) dengan pilihan divisi: Penjualan Unit (2025), Servis Bengkel (2025), dan Seluruh Divisi (2025). 0 panggilan LLM, 0 token, <10 ms response time.
  3. **Multi-Turn Continuity & Audit Spesifik Divisi**:
     - Jika percakapan aktif memang sedang membahas suatu topik (misal servis) dan tahun (misal 2025), pertanyaan lanjutan *"kenapa data hanya sampai bulan 11?"* otomatis mewarisi konteks tersebut dan mengaudit tabel spesifik (`srvt_wo` untuk servis, `untt_penjualan` untuk unit, dst.).
  4. **Proteksi Anti-Polusi SQL Memory**:
     - Guard `is_elliptical`: Kueri yang bergantung pada `inherited_topic` dari sesi aktif dilarang disimpan ke tabel `sql_memory` global agar tidak terjadi replay salah tafsir ke sesi pengguna lain.
     - Pembersihan entri eliptikal ambigu dari DB: Menghapus ID #15, #35, #71, #72 dari `sql_memory`.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend tests: `pytest tests/ -q` lolos 100% (**568 passed in 52.69s**, +1 unit test baru).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.29s).
  - Live API Integration Test (`test_live_scenarios.py`):
    - Skenario 1 (Sesi Baru): Kueri *"kenapa data hanya sampai bulan 11?"* -> menghasilkan `clarification_needed` dengan kartu klarifikasi interaktif (0 tebakan 2025, 0 kebocoran).
    - Skenario 2 (Multi-Turn): Dalam sesi yang membahas servis 2025, kueri lanjutan langsung menghasilkan audit eksplanatori cut-off data servis 2025.
    - Skenario 3 (Eksplisit): Kueri *"kenapa data 2026 hanya sampai bulan 6?"* langsung terjawab akurat tanpa ambiguitas.

### 3as. Arsitektur Conversational Slot-Filling & Natural Clarification Flow (2026-09-08)

- **Latar Belakang & Masukan Pengguna**:
  Pengguna menyoroti tiga hal fundamental dari implementasi klarifikasi sebelumnya:
  1. *"Kenapa dia tahu 2025?"*: Opsi pilihan sebelumnya masih menyertakan teks "Tahun 2025" pada label tombolnya, padahal pengguna sama sekali belum menyebutkan tahun 2025.
  2. *"Kenapa dalam bentuk button kaku?"*: Tampilan kartu tombol form besar terasa seperti kuesioner statis, bukan asisten percakapan cerdas.
  3. *"Emang gabisa dari chat lagi kayak chatbot lain?"*: Pengguna ingin kebebasan membalas langsung di input chat (misal: *"penjualan unit 2025"* atau *"servis 2024"*), dan AI harus cerdas menyambungkan jawaban tersebut dengan pertanyaan awal (*Conversational Slot-Filling*).

- **Rekayasa Arsitektur yang Diterapkan**:
  1. **Conversational Slot-Filling Engine (`rekonsiliasi_slot_percakapan`)**:
     - Memeriksa pesan asisten terakhir pada percakapan aktif: jika berstatus `clarification_needed` dan memuat `pending_clarification` (misal: `intent: "data_cutoff"`, `captured_slots: {"month": 11}`).
     - Menganalisis pesan baru dari pengguna:
       - Ekstraksi slot tahun: regex `20[12]\d`.
       - Ekstraksi slot domain: `penjualan`, `servis`, `sparepart`, `pembelian`, `all`.
     - *Query Reconstruction / Synthesis*: Jika slot terdeteksi, merekonstruksi pertanyaan utuh tanpa ambiguitas (contoh: *"kenapa data hanya sampai bulan 11?"* + balasan *"penjualan unit 2025"* -> disintesiskan menjadi *"Kenapa data penjualan unit tahun 2025 hanya sampai bulan 11?"*).
     - *Topic Shift Protection*: Jika pengguna bertanya hal baru yang tidak berhubungan (misal: *"siapa 5 customer terbesar?"*), sistem mendeteksi perpindahan topik dan memproses pertanyaan baru secara independen tanpa memaksakan slot-filling lama.
  2. **Eliminasi Asumsi 2025 pada Opsi Klarifikasi**:
     - Template klarifikasi awal diubah menjadi netral total:
       `"Pertanyaan Anda mengenai batas data transaksi memerlukan informasi divisi data dan tahun yang ingin diperiksa. Data transaksi apa (misalnya Penjualan Unit, Servis Bengkel, atau Suku Cadang) dan tahun berapa yang ingin Anda analisis?"`
     - Opsi saran diubah menjadi chip netral tanpa tahun: `Penjualan Unit`, `Jasa Servis Bengkel`, `Suku Cadang & Sparepart`, `Seluruh Divisi`.
  3. **Proteksi Polusi Topik Asisten (`ambil_konteks_percakapan_aktif`)**:
     - Pesan asisten berstatus `clarification_needed` secara eksplisit dikecualikan dari pemindaian kata kunci topik, sehingga kata-kata contoh ("servis", "penjualan", "sparepart") dalam pertanyaan klarifikasi tidak mencemari topik riwayat percakapan.
  4. **Redesign Antarmuka Percakapan (`ClarificationCard.jsx`)**:
     - Mengubah kartu tombol besar kaku menjadi bubble chat asisten editorial yang mengalir.
     - Menyematkan panduan ramah: *"Ketik balasan Anda di kolom pesan di bawah, atau pilih opsi cepat berikut:"*.
     - Menyajikan opsi dalam bentuk horizontal pill chips (`rounded-full`) yang elegan, dapat diklik untuk pengiriman cepat, atau pengguna dapat mengetik bebas di kolom chat.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend pytest: `pytest tests/ -q` lolos 100% (**569 passed in 44.69s**, +1 unit test `test_rekonsiliasi_slot_percakapan`).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.22s).
  - Live Multi-Turn End-to-End Test (`test_live_slot_filling.py`):
    - Skenario A (Balas Bebas via Chat): Turn 1 minta klarifikasi tanpa 2025 -> Turn 2 user ketik *"penjualan unit 2025"* -> AI merekonstruksi dan mengeksekusi audit penjualan unit 2025 secara presisi.
    - Skenario B (Balas Hanya Tahun): User ketik *"2025"* -> AI mengaudit seluruh divisi operasional tahun 2025.
    - Skenario C (Pergantian Topik): User mengetik *"siapa 5 customer terbesar?"* -> AI langsung mengeksekusi kueri baru via Vanna tanpa terjebak di slot lama.

### 3at. Arsitektur Multi-Mode Percakapan: Mode Data, Penjelasan Eksplanatori, dan Panduan Orientasi Sistem (2026-09-08)

- **Latar Belakang & Kasus Riil (`tester02` Percakapan #31)**:
  1. *Kueri Vague/Umum Dipaksa Jadi SQL*: Saat user mengetik *"kasih aku dong data data"*, asisten secara buta mengeksekusi SQL acak ke `untt_penjualan` dan melempar tabel 50 baris dengan ringkasan kaku: *"Berhasil menampilkan 50 baris data dari database."*.
  2. *Pertanyaan Eksplanatori Dijawab Lemparan Tabel Lagi*: Saat user bingung dan bertanya *"loh data apa ini?"*, sistem menganggap pertanyaan itu sebagai Text-to-SQL baru, mengeksekusi query lagi, dan memuntahkan tabel 50 baris yang sama.
  3. *Arahan Pengguna*: *"berarti harus gimana? berarti ga harus selalu setiap chattan itu memberikan tabel dan grafik kann... bisa juga text.. kira kira gimana.. kasih tau aku plan kamu.. JANGAN CODING DLUU"*.

- **Arsitektur 3 Mode Respons Percakapan**:
  1. **Mode Data & Analitik (`mode: data_query`)**:
     - Ditujukan untuk permintaan data spesifik (omzet, kuantiti unit, ranking, rincian perbandingan).
     - Menghasilkan: Eksekusi SQL terverifikasi + Tabel Data Interaktif + Visualisasi Grafik Auto-Adaptive + Ringkasan Angka Terformat.
  2. **Mode Penjelasan Jawaban Sebelumnya (`mode: conversational_explanation`)**:
     - Ditujukan untuk pertanyaan seperti: *"loh data apa ini?"*, *"ini data apa?"*, *"maksud tabel ini apa?"*, *"jelaskan data di atas"*, *"apa maksud kolom hjakhir?"*.
     - Menghasilkan: **100% Teks Naratif Murni** menjelaskan secara manusiawi modul transaksi riil (`untt_penjualan` -> Penjualan Unit, `srvt_wo` -> Jasa Servis Bengkel, `glbm_customer` -> Master Customer), fungsi kolom-kolom utama, dan 3 saran eksplorasi data lanjutan.
     - **0 SQL baru, 0 lemparan tabel duplikat**.
  3. **Mode Panduan Orientasi Modul Dealer (`mode: conversational_guide`)**:
     - Ditujukan untuk pertanyaan vague atau sapaan: *"kasih aku dong data data"*, *"ada data apa aja di sini"*, *"kamu bisa apa saja"*, *"halo"*.
     - Menghasilkan: Teks panduan ramah mengenai 4 pilar modul data operasional yang tersedia di dealer (Penjualan Unit, Jasa Servis Bengkel, Suku Cadang, dan Master Customer) + 4 horizontal prompt chips siap klik.
     - **0 SQL acak, 0 tabel sembarangan**.

- **Implementasi Komponen & Berkas**:
  1. **Backend Engine (`vanna_engine.py`)**:
     - `_is_general_guide_question(question)`: mendeteksi sapaan dan kueri data sangat samar (vague) via token filtering ketat tanpa salah mendeteksi kueri data riil.
     - `_is_explanatory_question(question)`: mendeteksi pertanyaan eksplanatori yang menanyakan maksud data/tabel/kolom sebelumnya.
     - `tangani_kueri_panduan_umum(...)`: menyusun panduan operasional dealer dengan 4 saran pertanyaan siap klik (`is_conversational_text: True`, `metode: "conversational_guide"`).
     - `tangani_kueri_eksplanatori(...)`: menginspeksi pesan asisten terakhir pada `conversation_id`, membedah modul transaksi riil yang baru ditampilkan beserta kamus fungsi kolom (`PENJELASAN_KOLOM`), dan menyusun narasi editorial yang berkelas.
     - Pengecualian pesan conversational dari `ambil_konteks_percakapan_aktif` agar teks panduan tidak mencemari topik percakapan berikutnya.
     - Pembersihan 2 memori usang (ID #78 & #79) dari `sql_memory` yang sebelumnya terlanjur diapprove user pada saat bug lempar tabel.
  2. **Frontend UI (`AssistantAnswerCard.jsx` & `UserWorkspace.jsx`)**:
     - `isConversational` rendering: Jika `is_conversational_text` aktif, kartu menampilkan header badge *"Panduan Asisten AI"* atau *"Penjelasan Data Percakapan"*, teks naratif berjarak baris nyaman dan kontras tinggi, serta horizontal clickable suggestion chips dengan icon `ArrowRight`.
     - Tidak merender kotak tabel kosong (*"Tidak ada data"*), tidak merender dark code window SQL, dan tidak merender tombol download Excel.
     - 100% kepatuhan aturan: **Zero Emoji**, token warna Claude Editorial (`bg-canvas`, `border-hairline`, `text-ink`, `text-body`, `text-primary`).

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend pytest: **572 passed in 35.57s** (100% lulus, +3 unit test baru).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.24s).
  - Live Multi-Turn Simulation (`test_live_conversational_modes.py`):
    - **Turn 1** (*"kasih aku dong data data"*): menghasilkan panduan orientasi modul 4 pilar + 4 prompt chips. 0 SQL acak, 0 tabel.
    - **Turn 2** (*"siapa 5 customer terbesar"*): menghasilkan tabel 5 customer teratas dari database.
    - **Turn 3** (*"loh data apa ini?"*): menghasilkan teks naratif manusiawi yang menjelaskan tabel customer di atas tanpa mengeksekusi SQL atau melempar tabel baru.

### 3au. Anti-Dummy SQL Interceptor, Normalisasi Variasi Sapaan Cepat (<200ms) & Hardening Balon Obrolan Alami (2026-09-08)

- **Masalah Riil Pengguna (Kasus Kueri *"alohaa"* ID #338)**:
  1. *Waktu Tunggu 58,8 Detik*: Saat pengguna mengetik sapaan informal *"alohaa"*, filter kata kaku sebelumnya gagal mendeteksi huruf berulang `aa`, sehingga input dilempar ke Text-to-SQL.
  2. *LLM Mengarang Dummy SQL*: LLM Vanna yang dipaksa menghasilkan SQL mengarang kueri fiktif:
     `SELECT 'Alohaa! 👋 Silakan ajukan pertanyaan Anda tentang data penjualan, stok unit, BPKB, STNK, atau transaksi DMS otomotif.' AS pesan;`
  3. *Tampilan Laporan Frankenstein yang Cacat*:
     Sistem mengeksekusi SQL tersebut dan membungkus sapaan satu baris menjadi laporan eksekutif lengkap dengan badge *"Hasil Basis Data Terverifikasi"*, hitungan *1 baris*, tombol *"Unduh Excel"*, *"Salin Tabel"*, tabel 1 baris ber-kolom `Pesan`, emoji `👋`, dan tombol training rating.

- **Solusi Tiga Lapis (Triple-Shield Architecture)**:
  1. **Layer 1: Normalisasi Karakter Berulang & Sapaan Komprehensif (`vanna_engine.py`)**:
     - `_is_general_guide_question`: Menambahkan algoritma kompresi karakter berulang `re.sub(r'(.)\1{1,}', r'\1', w)` sehingga variasi kasual seperti `alohaa` -> `aloha`, `halooo` -> `halo`, `heyyy` -> `hey`, `woiii` -> `woi` terdeteksi seketika.
     - Memperluas kamus sapaan informal, kedaerahan, dan sapaan waktu (`aloha`, `alo`, `oi`, `pagi`, `siang`, `met pagi`, `apa kabar`, dsb.).
     - Menambahkan deteksi pesan pendek non-data (jika $\le 4$ kata dan tidak memuat entitas/metrik bisnis otomotif, otomatis diperlakukan sebagai obrolan).
     - **Hasil**: Waktu respon kueri *"alohaa"* terpangkas dari **58,8 detik** menjadi **0,203 detik** (<100ms internal processing).
  2. **Layer 2: Anti-Dummy SQL Interceptor (`vanna_engine.py`)**:
     - Jika LLM suatu saat tetap menghasilkan kueri tanpa klausul `FROM <table>` (misal: `SELECT '...' AS pesan`), engine backend secara tegas **mencegat kueri sebelum dieksekusi**.
     - Teks pesan di-ekstrak, dibersihkan dari emoji, dan dikonversi langsung menjadi respon percakapan alami (`is_conversational_text: True`, `sql: ""`, `rows: []`, `columns: []`).
     - Mencegah kueri dummy masuk ke database dan mencegah tercatatnya cache kotor di `sql_memory`.
  3. **Layer 3: Hardening Balon Obrolan Alami Frontend (`AssistantAnswerCard.jsx`)**:
     - Menambahkan proteksi `isDummySqlResponse`: jika kolom tunggal bernilai `pesan` atau `message`, antarmuka otomatis dialihkan ke render balon chat asisten alami.
     - Header kartu percakapan diselaraskan menjadi badge berwibawa: `[Compass] Asisten Dealer • Panduan Modul` (tanpa tombol Excel, tanpa tabel, tanpa toggle SQL).
     - Menambahkan fallback 4 suggestion chips default agar pengguna selalu memiliki rekomendasi pertanyaan siap klik.
  4. **Pembersihan Data Eksisting**:
     - Menghapus entri `sql_memory` ID #80 dan men-sanitasi pesan #338 di database menjadi bubble percakapan bersih.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend pytest: **572 passed in 37.33s** (100% lulus).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.25s).
  - Live Alohaa Test (`test_live_alohaa.py`): Berhasil dalam **0,203 detik** (0 baris, 0 SQL, 0 emoji).
### 3av. Eliminasi Bocoran Teknis Database Sisi User & Audit Log Telemetri AI Terstruktur (Provider, Model, Kategori, Diagnosa Error) (2026-09-08)

- **Latar Belakang & Masukan Pengguna**:
  1. *Kebocoran Teknis Database Internal*: Asisten AI sebelumnya menyebutkan nama tabel operasional mentah (seperti `untt_penjualan`, `srvt_wo`, `glbm_customer`) pada pesan panduan dan eksplanatori data. Pengguna menegaskan bahwa nama tabel fisik internal adalah urusan dapur yang sama sekali tidak boleh diketahui pengguna umum.
  2. *Tampilan Query SQL di Sisi Pengguna*: Antarmuka chat pengguna sebelumnya menampilkan accordion/window kode SQL (`> SQL Query` / `query.sql`). Pengguna meminta agar kueri SQL dihilangkan dari antarmuka obrolan pengguna biasa karena itu adalah komponen internal dapur.
  3. *Audit Log Kurang Informatif & Tanpa Pelacakan Provider/Model*: Administrator kesulitan mengidentifikasi provider AI apa (Groq, OpenAI, B.AI, Ollama) dan model apa yang digunakan saat user melakukan interaksi atau ketika terjadi kegagalan. Kategori log juga belum dibedakan secara tegas, dan ketika terjadi error tidak ada penjelasan diagnostik visual yang ramah admin.

- **Solusi & Rekayasa Arsitektur**:
  1. **Eliminasi Total Nama Tabel Fisik dari Teks Asisten (`vanna_engine.py`)**:
     - Menghapus penyebutan `(tabel untt_penjualan)`, `(tabel srvt_wo & srvt_wodetail)`, `(tabel glbm_customer)`, dan `(tabel \`{modul_tabel}\`)` dari seluruh template balasan asisten.
     - Menggantikannya dengan sebutan modul bisnis yang alami dan profesional (*Modul Penjualan Unit Kendaraan*, *Modul Servis & Perawatan Bengkel*, *Modul Suku Cadang & Sparepart*, *Modul Master Data Pelanggan*).
     - Menambahkan assertion unit test ketat di `test_vanna_engine.py` untuk memastikan string nama tabel fisik tidak pernah lolos ke teks respon asisten.
  2. **Penghapusan Tampilan Query SQL di Sisi User (`AssistantAnswerCard.jsx`)**:
     - Menghapus seluruh blok UI `SQL Window Card` (tombol toggle accordion SQL, tabs `query.sql`, dan preformatted code block) dari kartu respon pengguna.
     - Antarmuka chat pengguna kini tampil bersih, berfokus murni pada jawaban analitis, ringkasan eksekutif, tabel data interaktif, dan grafik visual.
  3. **Metadata Provider AI, Model, & Kategori Terstruktur pada Audit Log (`vanna_engine.py` & `chat_pipeline.py`)**:
     - Melakukan resolusi dini konfigurasi AI (`ai_config`) di awal alur pipeline obrolan.
     - Seluruh pencatatan audit log (`tulis_audit`) kini menyimpan metadata terstruktur ke dalam kolom JSONB `ai_json_filter`:
       - `provider`: nama provider aktif (misal `groq`, `openai`, `b.ai`, `ollama`).
       - `model`: model yang digunakan (misal `llama-3.3-70b-versatile`, `gpt-4o`).
       - `category`: klasifikasi jenis interaksi (`data_query`, `conversational_guide`, `conversational_explanation`, `clarification`, `provider_error`, `sql_error`, `verifier_rejected`).
       - `error_type`: klasifikasi teknis kegagalan.
       - `error_diagnosa`: diagnosa berbahasa Indonesia yang jelas untuk admin (misal penjelasan mengenai TPM rate limit HTTP 429 atau 503 service unavailable).
  4. **Pembaruan Endpoint API Audit Logs Admin (`audit_logs.py`)**:
     - Ekstraksi `ai_provider`, `ai_model`, dan `log_category` menggunakan ekspresi JSONB PostgreSQL (`al.ai_json_filter->>'provider'`).
     - Parameter filter kueri baru: `category` dan `provider` untuk menyaring log secara instan.
     - Whitelist sorting baru untuk kolom `ai_provider` dan `log_category`.
     - Parameter pencarian global `q` kini juga mencocokkan nama provider dan nama model AI.
  5. **Peningkatan UI Audit Log Admin (`AuditLogTab.jsx`)**:
     - Menambahkan filter dropdown interaktif untuk **Kategori Log** dan **Provider AI**.
     - Kolom tabel baru: **AI Provider & Model** (dengan badge warna korporat: oranye Groq, emerald OpenAI, sky B.AI, ungu Ollama) dan **Kategori** (dengan badge penanda fungsionalitas).
     - Panel Detail Baris (Expanded View): Menampilkan card **Telemetri AI & Kategori** terstruktur dan **Box Diagnosa Masalah / Error Detail** visual ber-ikon `AlertTriangle` yang langsung memandu administrator mengenai penyebab error dan solusinya.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend tests: `pytest tests/ -q` lolos 100% (**574 passed in 39.09s**, +2 tes baru di `test_audit_logs_sort.py` dan asersi anti-leak di `test_vanna_engine.py`).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.25s).

### 3aw. Resolusi Kueri Mobil Terlaris, Anti-Loop Greeting Fanout, Textarea Auto-Resize, Smart Scroll & Pembersihan Total UI Pengguna (commit: HEAD)

- **Latar Belakang & Masukan Pengguna (Audit Sesi tester02)**:
  1. *Bug Kueri Mobil Terlaris*: Kueri *"tampilkan 5 mobil terlaris"* gagal karena LLM menebak view/kolom fiktif `kode_barang`/`namatipe` di tabel `vw_untt_penjualan`. Pada skema dealer Otobitz riil, nama tipe mobil hanya dapat diperoleh lewat relasi join 3 tabel: `untt_penjualan p JOIN untt_datakendaraan dk ON p.norangka = dk.norangka JOIN untm_tipe t ON dk.kode_tipe = t.kode`.
  2. *Looping Greeting (Amnesia Dialog)*: Balasan user seperti *"gw mau semua data"* atau *"semua"* setelah asisten memaparkan 4 modul operasional memicu salam pembuka *"Selamat datang di Asisten AI Database Dealer..."* berulang-ulang tanpa menyajikan data.
  3. *Scroll Jumping Mengganggu*: Setiap 1,1 detik saat asisten memproses kueri, `UserWorkspace.jsx` memanggil auto-scroll paksa ke bawah, menarik layar secara kasar ketika user sedang membaca tabel data atau narasi ke atas.
  4. *Input Terbatas Single-Line*: Input bar chat masih menggunakan `<input type="text">` satu baris kaku yang menyulitkan pengguna mengetik pertanyaan panjang atau membuat baris baru.
  5. *Bocoran Dapur Teknis di UI Chat Pengguna*: Kartu balasan masih memuat badge teknis internal (*"Keyakinan: B"*, *"· X percobaan"*), tombol developer *"Latih Jawaban Ini"* (GraduationCap), dan footer empty state teknis (*"2.387 Tabel Terpantau • AST Verifier Active"*).
  6. *Tabel Lebar Sulit Dibaca*: Pada layar sedang/kecil, scrolling horizontal menyebabkan hilangnya konteks nama entitas/baris pertama.

- **Solusi & Rekayasa**:
  1. **Knowledge Base & Thesaurus Otomotif (`automotive_thesaurus.py` & Vector KB)**:
     - Menambahkan aturan domain baku, sinonim kata kunci (`terlaris`, `ranking mobil`, `model mobil`, `tipe mobil`), tabel utama (`untt_penjualan`, `untt_datakendaraan`, `untm_tipe`), dan formula join eksplisit untuk kueri mobil terlaris.
     - Menambahkan contoh SQL terverifikasi golden-set ke `global_knowledge_base` dan menyinkronkan embedding ke `tenant_vector_kb`.
  2. **Fan-Out 3S untuk Kueri Konsolidasi (`fanout_engine.py` & `vanna_engine.py`)**:
     - Memperluas trigger pattern fanout untuk menangkap frasa *"semua data"*, *"seluruh data"*, *"semua divisi"*, dan balasan kata tunggal *"semua"* / *"semuanya"* untuk langsung mengeksekusi multi-table 3S fan-out (Unit Kendaraan, Jasa Servis Bengkel, Suku Cadang & Sparepart).
     - Menambahkan pengecekan `has_prior_chat` di `tangani_kueri_panduan_umum`: jika sesi percakapan sudah berjalan, asisten dilarang mengulang ucapan salam pembuka formal.
     - Menambahkan properti `label` berdampingan dengan `title` pada hasil sub-domain fanout untuk konsistensi frontend.
  3. **Textarea Auto-Resize & Keyboard Navigation (`UserWorkspace.jsx`)**:
     - Mengganti `<input type="text">` dengan `<textarea>` auto-resize responsif (tinggi otomatis bertambah dinamis dari min 38px hingga maks 160px).
     - Menambahkan dukungan navigasi keyboard standar industri: `Enter` untuk mengirim pertanyaan, `Shift+Enter` untuk menyisipkan baris baru (*newline*).
  4. **Smart Auto-Scroll Bebas Jumping (`UserWorkspace.jsx`)**:
     - Menambahkan container scroll ref dan pendeteksi posisi scroll `isAtBottomRef`.
     - Auto-scroll halus HANYA berjalan jika user sedang berada di dasar chat (<100px dari dasar) atau saat user baru saja mengirim pertanyaan baru. Jika user sedang men-scroll ke atas untuk membaca data, layar tetap tenang dan tidak meloncat.
  5. **Pembersihan Total UI & Humanisasi (`AssistantAnswerCard.jsx` & `UserWorkspace.jsx`)**:
     - Menghapus badge teknis *"Keyakinan: B"* dari header kartu balasan.
     - Menghapus metrik *"· X percobaan"* dari footer kartu balasan.
     - Menghapus tombol developer *"Latih Jawaban Ini"* dari sisi pengguna biasa (mekanisme feedback terpusat pada *"Jawaban benar / Jawaban salah"*).
     - Menambahkan *Sticky First Column* (`sticky left-0 bg-surface-card z-10 shadow-[1px_0_0_0_rgba(0,0,0,0.08)]`) pada tabel data sehingga nama entitas/kolom pertama tetap terkunci saat scroll horizontal.
     - Mengubah metadata empty state menjadi kalimat humanis: *"Koneksi Cabang Terverifikasi • Akses Read-Only Aman • Siap Menganalisis Data"*.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**574 passed in 45.74s**).
  - Frontend lint: `npm run lint` lolos (**0 errors, 0 warnings pada file baru/ubahan**).
  - Frontend build: `npm run build` lolos (**exit code 0, 1.10s**).
  - Live E2E Database Test (`test_e2e_user_queries.py`):
    - Kueri *"tampilkan 5 mobil terlaris"* berhasil dieksekusi 100% akurat terhadap database dealer riil: New Brio Satya E CVT (2.392 unit, Rp 477,2 M), New Brio Satya E MT (1.606 unit, Rp 320,3 M), New Jazz RS CVT (617 unit), New Brio RS CVT (615 unit), HR-V E CVT (605 unit).
    - Kueri lanjutan *"gw mau semua data"* dan *"semua"* sukses merespons Fan-Out 3S (Unit Kendaraan: 24 baris, Jasa Servis Bengkel: 24 baris, Suku Cadang & Sparepart: 24 baris) dengan 0 loop greeting.

### 3ax. Arsitektur Chatbot Percakapan Murni, Eliminasi Pola 3S Divisi, dan Dynamic Multi-Query Planning (commit: HEAD)

- **Latar Belakang & Masukan Pengguna**:
  1. *Keluhan Pengguna Mengenai Pola 3S & Divisi*: Pengguna mengkritisi penggunaan pola Fan-Out 3S statis yang selalu memecah pertanyaan tunggal (misal *"berapa total penjualan tahun 2025?"*) ke dalam domain buatan "Unit Kendaraan", "Jasa Servis Bengkel", "Suku Cadang & Sparepart", lengkap dengan tab komparasi fiktif "Komparasi Antar Divisi" dan kolom buatan `divisi`. Dealer otomotif nyata tidak memerlukan pembagian divisi yang dipaksakan.
  2. *Keinginan Chatbot AI Sejati*: Pengguna menginginkan asisten cerdas yang:
     - Jika pengguna bertanya sapaan (*"halo"*, *"selamat pagi"*), kapabilitas (*"kamu bisa apa?"*), atau konsep bisnis dealer (*"apa itu PKB?"*, *"apa bedanya norangka dan nopolisi?"*), AI merespons murni dengan percakapan naratif yang ramah dan berwawasan (0 SQL, 0 Table) tanpa kartu tabel kosong atau box "Tidak ada data".
     - Jika pengguna meminta 1 analitik data (*"berapa total penjualan tahun 2025?"*, *"tampilkan 5 mobil terlaris"*), asisten menyajikan **1 tabel tunggal yang tepat** (tanpa tab switcher dan tanpa memaksakan 3S).
     - Jika pengguna memang meminta beberapa hal sekaligus (*"tampilkan 5 mobil terlaris dan 5 pelanggan teratas"*), asisten merencanakan sub-kueri dinamis dan menampilkan tab dengan judul asli sesuai permintaan pengguna (misal Tab 1: *"5 Mobil Terlaris"*, Tab 2: *"5 Pelanggan Teratas"*), **bukan istilah fiktif "divisi"**.

- **Solusi & Rekayasa Arsitektur**:
  1. **Mode Percakapan Murni (`_is_conversational_question` & `tangani_kueri_percakapan` di `vanna_engine.py`)**:
     - Deteksi komprehensif untuk sapaan, ucapan terima kasih, pertanyaan kapabilitas, dan istilah konsep otomotif (PKB/WO, SPK, VIN/No Rangka, No Polisi, OTR, Faktur, dll.).
     - AI merespons dengan teks naratif bahasa Indonesia yang profesional (0 SQL, 0 rows) + 4 chip saran kontekstual. Dilengkapi mekanisme ekstraksi JSON ke prosa jika LLM membungkus respons dalam JSON, serta fallback cerdas deterministik bila provider eksternal mengalami kendala.
     - Penulisan pesan ke history dan audit log dengan kategori `conversational`.
  2. **Bypass Ambiguitas Pembajak Kueri (`clarification_engine.py`)**:
     - Mem-bypass `cek_ambiguitas_pertanyaan` pada alur kueri data sehingga pertanyaan seperti *"berapa total penjualan tahun 2025?"* tidak lagi diinterupsi oleh kartu pertanyaan "divisi bisnis mana yang ingin dianalisis", melainkan langsung dieksekusi menghasilkan 1 tabel total penjualan riil.
  3. **Dynamic Multi-Query Planning (`cek_apakah_minta_multi_query` di `fanout_engine.py`)**:
     - Taksonomi entitas dealer (`ENTITY_TAXONOMY`: mobil, customer, servis, sparepart, stok, pembelian, sales).
     - Deteksi konjungsi multi-laporan (*"dan"*, *"serta"*, *"sekaligus"*) yang menghubungkan entitas bisnis berbeda, secara otomatis menetapkan judul tab spesifik sesuai permintaan pengguna (*"5 Mobil Terlaris"*, *"5 Pelanggan Teratas"*).
     - Kueri tunggal (*"berapa total penjualan tahun 2025?"*, *"sisa stok saat ini"*) otomatis dieksekusi sebagai single-query table (`is_multi_tab: False`).
  4. **Pembersihan Kosakata "Divisi" (`fanout_engine.py`)**:
     - Mengubah kolom `divisi` menjadi `kategori` dan tab "Komparasi Antar Divisi" menjadi "Ringkasan Komparasi" pada `susun_tab_komparasi_divisi`.
     - Menghapus penyebutan kata "divisi" pada narasi `susun_ringkasan_eksekutif_multi`.
  5. **Presentasi Adaptif Sisi Klien (`AssistantAnswerCard.jsx`)**:
     - Kartu percakapan murni (`is_conversational_text: True` atau `source: 'conversational'`) menyembunyikan box "Tidak ada data", badge "Hasil Basis Data Terverifikasi", dan tombol "Apakah jawaban ini benar?", menyajikan tipografi editorial bersih dan chip rekomendasi eksplorasi data.

- **Hasil Verifikasi**:
  - Backend compile: `compileall app` lolos 100% (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos 100% (**577 passed in 33.69s**).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (exit code 0, 1.18s).
  - Live E2E Database Test (`test_live_all_modes.py`):
    - *Percakapan Murni*: *"halo selamat sore"*, *"apa itu PKB?"*, *"apa bedanya norangka dan nopolisi?"*, *"kamu bisa apa saja?"*, *"terima kasih banyak"* lolos 100% dengan respons naratif Indonesia luwes, 0 SQL, 0 tabel.
    - *Kueri Tunggal*: *"berapa total penjualan tahun 2025?"* (1 baris: `total_penjualan_2025: Rp 69,83 Miliar`, 187 ms), *"tampilkan 5 mobil terlaris"* (5 baris, 125 ms) lolos 100% tabel tunggal tanpa pola 3S atau kata divisi.
    - *Multi-Tabel Dinamis*: *"tampilkan 5 mobil terlaris dan 5 pelanggan teratas"* lolos 100% dengan 2 tab dinamis: Tab 1 *"5 Mobil Terlaris"* dan Tab 2 *"5 Pelanggan Teratas"*.

### 3ay. Conversational AI Standar Gemini-Claude, Multi-Turn Context, dan Inline Markdown Typography (commit: HEAD)

- **Latar Belakang & Penyelidikan Kasus `tester02` (Percakapan #67)**:
  1. *Masalah di Percakapan Riil*: Pengguna `tester02` mengajukan pertanyaan konsultatif/hipotetis: *"semisal gw mau SEMUA DATA bisa?"*.
  2. *Akar Masalah*: Sistem salah mengklasifikasikan frasa *"semua data"* sebagai kueri analitis data alih-alih pertanyaan konsultatif batasan sistem. Akibatnya, sistem mengeksekusi kueri berat `UNION ALL` 13 tahun lintas 3 tabel (`untt_penjualan`, `srvt_wo`, `srvt_wodetail`) dan mengembalikan tabel ringkasan tahun dengan 13 baris dan narasi kaku robotik, alih-alih menjelaskan batasan arsitektur database berskala 2.387 tabel secara elegan layaknya Gemini, GPT, atau Claude.
  3. *Pembungkus JSON Mentah*: Pemanggilan LLM via gateway OpenAI-compatible (`panggil_llm_default`) memaksakan parameter `response_format: {"type": "json_object"}`. Hal ini memaksa model AI mengembalikan format JSON mentah seperti `{"response": "..."}`, yang pada pesan pendek dapat mengalami malformed string.
  4. *Ketiadaan Inline Markdown Parser*: Komponen antarmuka chat di frontend sebelumnya mencetak tanda asteriks mentah `**kata**`, `*kata*`, dan code block tanpa dirender menjadi elemen HTML tipografi yang sebenarnya.

- **Solusi & Rekayasa Arsitektur**:
  1. **Unforced JSON LLM Call (`query_planner.py`)**:
     - Menambahkan parameter `response_json: bool = True` pada fungsi `panggil_llm_default`.
     - Ketika `response_json=False`, `response_format: {"type": "json_object"}` tidak dikirim ke gateway LLM, memberikan kebebasan penuh bagi model untuk mengalirkan teks Markdown alami bebas JSON.
  2. **Perluasan Mesin Pendeteksi Percakapan & Hipotetis (`vanna_engine.py`)**:
     - *Pertanyaan Hipotetis/Kapabilitas*: Menangkap pola `semisal ...`, `misal ...`, `kalau ... bisa?`, `apakah bisa ...`, `bisa ga kalau ...`.
     - *Ekspresi Keraguan & Fillers*: Menangkap pola `emm apa yaa..`, `bingung mau tanya apa`, `rekomendasi dong`.
     - *Permintaan Skala Tak Berbatas*: Menangkap pola `semisal gw mau semua data bisa?`, `semua data`, `tampilkan semua data`.
     - *Fitur & Kapabilitas Sistem*: Menangkap pola `bisa ekspor ke excel gak?`, `apakah ada fitur grafik?`.
  3. **Multi-Turn Conversation History (`vanna_engine.py`)**:
     - Fungsi `tangani_kueri_percakapan` kini secara otomatis memuat 5 riwayat percakapan terakhir dari database core (`chat_history`) dan menginjeksikannya ke dalam konteks LLM, menciptakan kesinambungan obrolan yang kontekstual dan kohesif layaknya ChatGPT dan Claude.
  4. **Pembersih Ekstraksi & Fallback Editorial Kontekstual (`vanna_engine.py`)**:
     - Fungsi `_ekstrak_teks_naratif_bersih` mengupas tuntas jika model tetap menyisipkan pembungkus JSON seperti `{"response": "..."}`.
     - Fallback edukatif komprehensif disiapkan per-kategori jika koneksi penyedia LLM eksternal mengalami timeout atau limitasi kuota.
  5. **Tipografi Inline Markdown Editorial (`AssistantAnswerCard.jsx`)**:
     - Helper `renderMarkdownInline(str)` merender `**bold**` menjadi `<strong className="font-semibold text-ink">`, `*italic*` menjadi `<em>`, dan `` `code` `` menjadi `<code>` dengan background surface lembut.
     - Komponen `MarkdownNarrativeContent` menyusun hierarki visual paragraf yang mengalir (`leading-relaxed`), poin-poin bertingkat dengan penanda rapi, serta penomoran otomatis.
     - Menghapus variabel tak terpakai untuk mempertahankan standar ESLint 0 warning pada file baru/ubahan.

- **Hasil Verifikasi & Bukti Empiris**:
  - **Uji E2E Simulasi 16 Skenario Percakapan (`test_e2e_chatbot_gemini_gpt_claude.py`)**:
    1. Sapaan santai (`"aloww"`) -> LULUS (0 SQL, narasi ramah)
    2. Sapaan kilat (`"p"`) -> LULUS (0 SQL, narasi responsif)
    3. Sapaan formal (`"halo selamat pagi"`) -> LULUS (0 SQL, salam hangat)
    4. Keraguan / filler (`"emm apa yaa.."` -> LULUS (0 SQL, panduan topik)
    5. Minta ide (`"bingung mau nanya apa nih"`) -> LULUS (0 SQL, ide pertanyaan dealer)
    6. Permintaan skala luas hipotetis (`"semisal gw mau SEMUA DATA bisa?"`) -> LULUS (0 SQL, edukasi batasan 2.387 tabel)
    7. Batasan kapasitas data (`"apakah bisa menampilkan semua data?"`) -> LULUS (0 SQL, saran filtrasi spesifik)
    8. Pertanyaan ambigu singkat (`"semua data"`) -> LULUS (0 SQL, panduan eksplorasi)
    9. Fitur ekspor (`"bisa ekspor ke excel gak?"`) -> LULUS (0 SQL, penjelasan fitur Excel & Chart)
    10. Fitur visualisasi (`"apakah ada fitur grafik?"`) -> LULUS (0 SQL, panduan visual chart)
    11. Konsep bisnis otomotif (`"apa bedanya PKB sama SPK?"`) -> LULUS (0 SQL, perbandingan istilah dealer)
    12. Konsep regulasi kendaraan (`"apa itu OTR dan off the road?"`) -> LULUS (0 SQL, terminologi harga)
    13. Kueri analitis data agregat (`"berapa total penjualan tahun 2025?"`) -> LULUS (1 tabel teragregasi: 350 unit, Rp 69,83 Miliar)
    14. Kueri analitis data peringkat (`"tampilkan 5 mobil terlaris"`) -> LULUS (1 tabel 5 mobil teratas)
    15. Kueri analitis multi-laporan dinamis (`"tampilkan 5 mobil terlaris dan 5 pelanggan teratas"`) -> LULUS (2 tab dinamis)
    16. Ucapan apresiasi penutup (`"mantap banget, makasih ya"`) -> LULUS (0 SQL, apresiasi balik)
    - **Hasil: 16/16 Lulus Sempurna (100.0% Pass Rate)**.
  - Backend compile: `compileall app` lolos (exit code 0).
  - Backend pytest: `pytest tests/ -q` lolos (**577 passed in 62.38s**).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (**exit code 0, 1.01s**).

### 3az. Auto-Mapping Database Schema (Eliminasi Manual JSON), Peta Database 2.387 Tabel, dan Resolusi Percakapan Follow-Up Tester02 (commit: HEAD)

- **Latar Belakang & Masukan Pengguna**:
  1. *Perbandingan dengan Kompetitor (Peta Database Otomatis)*: Pengguna membagikan tangkapan layar bot kompetitor yang dapat memetakan seluruh isi database dealer (2.387 tabel) secara otomatis ke dalam 8 kategori konvensi ERP tanpa harus memberi/mengisi file JSON allowlist manual (`knowledge_base`). Pengguna mempertanyakan: *"kok kita perlu kasih-kasih dulu sih di JSON?"*.
  2. *Audit Riwayat Chat Pengguna `tester02` (Sesi "p" dan "aloww")*:
     - Pada sesi chat `"aloww"` (Conv #67): Pengguna bertanya *"data apa ini?"* setelah bot menampilkan data ringkasan. Bot sebelumnya mengalami amnesia total dan menjawab: *"Namun, saya belum melihat data atau lampiran spesifik pada percakapan ini..."*.
     - Pengguna yang bingung lalu bertanya: *"tadi yg gw minta data, itu lu kasih data apaa?"*. Karena ketiadaan pola eksplanatori, bot malah menjalankan kueri SQL baru `SELECT p.nomor... LIMIT 50` dan mencetak 50 baris tabel transaksi penjualan mobil mentah.
     - Kedua kueri cacat tersebut bahkan otomatis tersimpan ke `sql_memory` sebagai `approved` (ID 82, 86, 87), sehingga pada sesi `"p"` (Conv #71) saat pengguna bertanya *"misal yg gw butuhin itu semua data gimana? bisa?"*, bot memutar ulang kueri UNION ALL 13 tahun yang keliru tersebut.

- **Solusi & Rekayasa Arsitektur**:
  1. **Auto-Mapping Database Schema (`backend/app/services/schema_mapper.py`)**:
     - Memeriksa langsung `information_schema.tables` dari database tenant aktif dan mengelompokkan 2.387 tabel secara dinamis berdasarkan prefix standar ERP Otobitz:
       - `vw_`: 706 tabel (View Laporan / Ready-made Reports)
       - `srv / srvt / srvm`: 1.080 tabel (Service - Work Order, servis, mekanik)
       - `untt / untm`: 274 tabel (Unit - transaksi & master kendaraan: SPK, faktur, DO)
       - `stpm`: 88 tabel (Suku cadang/Parts - stok, master part)
       - `cari_`: 67 tabel (View pencarian - daftar umur piutang, hutang, dll)
       - `glbm`: 32 tabel (Master data GL - customer, salesman, karyawan)
       - `acctt / acctm`: 31 tabel (Akuntansi - jurnal, account)
       - `Lainnya`: 109 tabel (Dashboard, tax invoice, konfigurasi)
     - Dilengkapi in-memory caching per database tenant sehingga instan (<1ms) pada panggilan berulang.
     - **0 Manual JSON Maintenance**: Admin dan pengguna tidak perlu lagi mengetik atau memelihara tabel di file konfigurasi JSON.
  2. **Mode Peta Database Interaktif & Penjelasan "Semua Data"**:
     - Deteksi `is_schema_map_question(question)` menangkap kueri seperti *"peta database"*, *"ada tabel apa aja"*, *"struktur database"*, *"kamu punya data apa"*.
     - Pertanyaan hipotetis *"semisal gw mau semua data bisa?"* kini secara proaktif menyajikan tabel peta database 2.387 tabel ini, lalu menjelaskan alasan arsitektural mengapa jutaan baris tidak dicetak ke satu layar sekaligus, dan mengajak pengguna memilih modul yang ingin dianalisis.
  3. **Resolusi Amnesia & Follow-up Kueri Eksplanatori (`vanna_engine.py`)**:
     - Penempatan `_is_explanatory_question` diprioritaskan **SEBELUM** `_is_conversational_question` agar tidak dibajak oleh penanganan percakapan umum.
     - Memperluas deteksi regex untuk menangkap variasi pertanyaan pengguna: *"tadi yg gw minta data, itu lu kasih data apaa?"*, *"tadi data apa"*, *"tadi lu kasih apa"*, *"data apa barusan"*, *"maksud data ini apa"*.
     - Menyempurnakan `tangani_kueri_eksplanatori`: membaca konteks pesan asisten sebelumnya (apakah tabel tunggal, multi-tab, atau naratif) dan menjelaskannya secara transparan dan akurat.
  4. **Pembersihan Racun `sql_memory` & Pengetatan Guard Auto-Approve**:
     - Menghapus entri bermasalah dari `sql_memory` (ID 82, 86, 87).
     - Menambahkan guard ketat `is_conversational_or_meta`: kueri yang bersifat percakapan murni, eksplanatori, peta database, klarifikasi, atau tanpa baris data **DILARANG KERAS** disimpan ke `sql_memory`.

- **Hasil Verifikasi & Bukti Empiris**:
  - **Uji Skenario Interaktif `test_tester02_scenarios.py`**:
    1. `"aloww"` -> LULUS (0 SQL, salam pembuka ramah)
    2. `"semisal gw mau SEMUA DATA bisa?"` -> LULUS (0 SQL, menyajikan Peta Database 2.387 tabel)
    3. `"data apa ini?"` -> LULUS (0 SQL, menjelaskan konteks jawaban sebelumnya)
    4. `"tadi yg gw minta data, itu lu kasih data apaa?"` -> LULUS (0 SQL, menjelaskan konteks jawaban sebelumnya tanpa kueri liar)
    5. `"peta database"` -> LULUS (0 SQL, menyajikan Peta Database dinamis)
    6. `"ada tabel apa aja"` -> LULUS (0 SQL, menyajikan Peta Database dinamis)
    7. `"p"` -> LULUS (0 SQL, siap membantu)
    8. `"berapa total penjualan tahun 2025?"` -> LULUS (1 baris: Rp 69,83 Miliar)
    9. `"data apa ini?"` (follow-up setelah tabel penjualan) -> LULUS (0 SQL, menjelaskan modul Penjualan Unit Kendaraan dari tabel di atas)
  - Backend compile: `compileall app` lolos (exit code 0).
  - Backend test suite: `pytest tests/ -q` lolos (**577 passed in 52.30s**).
  - Frontend lint: `npm run lint` lolos (**0 errors**).
  - Frontend build: `npm run build` lolos (**exit code 0, 1.01s**).

### 3ax. Transformasi Conversational AI Murni, Eliminasi Fake Stepper, Penahanan Ekspor Excel, dan Skema Agnostik (2026-09-09)

1. **Latar Belakang & Masukan Pengguna**:
   - Pengguna mengamati anomali antarmuka: ketika mengetik "p", UI menampilkan checklist eksekusi database kaku (*"Memvalidasi skema... Menyusun SQL... Memeriksa verifier 6-gerbang... Mengeksekusi database read-only..."*).
   - Pengguna mempertanyakan: mengapa menggunakan puluhan regex manual yang rapuh untuk mendeteksi obrolan manusia alih-alih membiarkan AI provider (LLM) sendiri yang menentukan arahnya secara alami?
   - Pengguna menginginkan auto-discovery skema dan relasi Foreign Keys langsung terisi dari database tanpa konfigurasi JSON manual.
   - Pengguna mengarahkan agar fitur ekspor Excel di-hold terlebih dahulu, dan kode SQL disembunyikan dari sisi user biasa agar UI tetap bersih dan berorientasi data bisnis.

2. **Perubahan Arsitektur & Implementasi**:
   - **Frontend (`UserWorkspace.jsx`)**:
     - Menghapus total `PIPELINE_STAGES`, `STAGE_INTERVAL_MS`, dan `PipelineIndicator`.
     - Menggantikannya dengan `ThinkingIndicator` editorial (tiga titik berdenyut lembut + label *"Menganalisis pertanyaan dan menyiapkan jawaban…"*) tanpa kebohongan status database.
     - Menyederhanakan `handleSend` menjadi asynchronous fetch murni tanpa interval timer tiruan.
   - **Frontend (`AssistantAnswerCard.jsx`)**:
     - Menyembunyikan tombol *"Unduh Excel"* (`showExportExcel = false`) sesuai instruksi penahanan fitur.
   - **Backend (`vanna_engine.py`)**:
     - **Unified Prompting**: Prompt SQL diperluas dengan instruksi dwifungsi: jika kueri data -> hasilkan blok ```sql ... ```; jika percakapan / sapaan / konsep umum -> jawab langsung dengan bahasa Indonesia naratif tanpa blok SQL.
     - **Graceful Conversational Fallback**: Jika respon LLM tidak memuat query `SELECT`/`WITH` dengan klausa `FROM`, backend tidak lagi melempar `ValueError`, melainkan mengemasnya sebagai respon percakapan naratif murni (`source: "conversational"`, `is_conversational_text: True`).
### 3ay. Parser Editorial Markdown Table & Heading, Eliminasi Pipa Teks Mentah (2026-09-09)

- **Latar Belakang & Masalah yang Dilaporkan User**:
  - Pengguna mengunggah tangkapan layar respon chatbot saat menampilkan katalog Peta Database (`backup_demo_otobitzcloud` dengan 2.387 tabel).
  - Teks tabel markdown (`| Kategori | Jumlah | Isinya | ...`) mencuat keluar sebagai raw text dengan baris-baris pipa (`|`) bertumpuk menjadi satu paragraf tak beraturan, serta tag heading `###` tampil sebagai teks biasa dengan tanda pagar.
  - *Akar masalah*: Komponen `MarkdownNarrativeContent` dan `FormattedExecutiveAnalysis` di `AssistantAnswerCard.jsx` sebelumnya hanya memecah teks per `\n\n+` dan mengenali bullet list (`•`, `-`), namun belum memiliki parser blok untuk Tabel Markdown (`| col | col |` dengan separator `| --- |`) dan Heading Markdown (`#`, `##`, `###`).

- **Solusi & Implementasi Teknis**:
  1. **Parser Blok Markdown Terpadu (`parseMarkdownBlocks`)**:
     - Ditambahkan ke `AssistantAnswerCard.jsx` untuk menganalisis teks secara struktural:
       - **Tabel Markdown**: Mendeteksi baris berpola `| ... |` dengan baris separator `| :--- | :--- |`, memecah sel, mendeteksi alignment (`left`, `center`, `right`), serta merendernya sebagai tabel HTML murni dengan styling editorial Vercel/Claude (`border-hairline`, thead `bg-surface-card`, hover row `bg-surface-soft/40`, dan sel numerik otomatis berformat `font-mono tabular-nums text-right`).
       - **Heading Markdown**: Mendeteksi `#`, `##`, `###` dan merendernya sebagai elemen judul proporsional dengan aksen baris vertikal halus warna `bg-primary`.
       - **Daftar Berbutir & Bernomor**: Mendeteksi `•`, `-`, `*`, atau `1.` dengan indentasi dan bullet bulat halus.
       - **Blok Rekomendasi Strategis**: Menjaga kartu rekomendasi ber-ikon kompas tetap tampil elegan jika terdapat awalan `Rekomendasi:`.
  2. **Penyelarasan Format Output Backend (`schema_mapper.py`)**:
     - Memperbaiki baris judul markdown agar dipisahkan oleh baris baru bersih sebelum tabel dimulai.
  3. **Penyelarasan `FormattedExecutiveAnalysis`**:
     - Dibuat mendelegasikan parsing ke `MarkdownNarrativeContent` sehingga seluruh drawer analisis eksekutif mendapatkan kemampuan rendering tabel dan heading yang identik.

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend pytest: **583 passed in 39.61s** (0 failed).
  - Frontend lint: `npm run lint` **0 error** (100% lulus, 0 warning baru).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.26s).
  - Live Browser Viewport Test via Chrome DevTools MCP:
    - Kueri `"ada data apa saja?"` pada browser riil (`http://localhost:5173`) login `tester01`:
    - Header judul tampil sebagai `PETA DATABASE BACKUP_DEMO_OTOBITZCLOUD (2.387 TABEL)`.
    - Tabel 8 kategori ERP (`vw_`, `srv`, `untt`, `stpm`, `cari_`, `glbm`, `acctt`, `Lainnya`) ter-render sebagai tabel HTML arsitektural yang presisi, angka rata kanan berfont monospace tabular, dan badge kode rapi.
    - Zero emoji & zero pipe leaks terverifikasi visual.

### 3az. Dialogue State Tracking (DST), Direct Action Policy & Mechanical Output Guard (2026-09-09)

- **Latar Belakang Masalah (Audit Percakapan `tester02`, Conversation ID 79)**:
  - User meminta data modul keuangan dan grafik interaktif di turn #11.
  - Asisten AI di turn #12 menyajikan opsi modul keuangan secara naratif.
  - Di turn #13, user mendelegasikan: *"hmm yaudah atur aja.."*.
  - Di turn #14, AI mengalami **stalling/ping-pong**: *"Baik saya yang atur... Silakan ketik 'lanjutkan' dan saya langsung proses."*
  - Di turn #15, user mengetik: *"lanjutkan"*.
  - Di turn #16, kata *"lanjutkan"* dicegat oleh regex kalimat pendek (`_is_general_guide_question`) dan dibelokkan ke mode percakapan kosong (`source: "conversational"`). LLM kemudian **berhalusinasi mengarang tabel numerik fiktif** (*Januari 12,4 M, Total 177 M*) dan **berbohong bahwa grafik interaktif sudah disiapkan di panel kanan**, padahal query SQL kosong dan `rows: 0`.
  - Di turn #17, user komplain: *"loh grafiknya mana?"*, dan di turn #18 AI lepas tangan & gaslighting: *"Mohon maaf... saya tidak menampilkan grafik secara langsung, silakan pakai Excel / Power BI..."*.
  - *Akar Masalah*: **Kegagalan State Management & Split-Brain Router**. Sistem tidak memiliki memori dialog turn sebelumnya (*Dialogue State Tracking*) untuk mengetahui bahwa AI sedang menawarkan proposal aksi, serta ketiadaan *Mechanical Output Guard* berbasis kode keras (Python fence) untuk membabat tabel fiktif dan klaim palsu.

- **Arsitektur & Solusi Teknis yang Diterapkan**:
  1. **Dialogue State Tracking (DST)** (`evaluasi_state_percakapan`):
     - Membaca pesan asisten terakhir pada percakapan aktif dari tabel `messages`.
     - Mendeteksi `pending_proposal` yang berstatus `awaiting_confirmation`.
     - Mengenali frase persetujuan dan delegasi pengguna (*"atur aja"*, *"lanjutkan"*, *"gas"*, *"pilihan 2"*, dll) via `is_action_confirmation_phrase(question)`.
     - Memetakan respon pengguna secara deterministik ke `default_action.query` atau pilihan opsi spesifik (misal: *"Tampilkan tren penjualan unit dan total omzet per bulan tahun 2025"*).
     - Menandai status proposal menjadi `accepted` di database (`UPDATE messages SET content = ...`) agar tidak terulang.
  2. **Direct Action Policy (No-Stall Rule)**:
     - Ketika pengguna memberikan persetujuan / delegasi tindakan, sistem DILARANG menunda eksekusi dengan meminta ketik kata sandi lagi.
     - Router langsung memotong jalur percakapan (`if not is_action_accepted and _is_conversational_question(...)`) dan mengalirkan kueri langsung ke **SQL Pipeline riil**.
  3. **Mechanical Output Guard** (`_periksa_integritas_output_percakapan`):
     - Memeriksa teks naratif pada jalur non-SQL menggunakan *block markdown parser*.
     - Jika terdeteksi tabel numerik yang memuat data transaksi fiktif (bukan skema ERP), seluruh blok tabel numerik tersebut dibabat habis.
     - Memblokir klaim eksekusi palsu (*"analisis selesai dijalankan"*, *"grafik interaktif sudah disiapkan di panel"*).
     - Jika teks menjadi kosong akibat pembersihan, sistem menyajikan fallback jujur bahwa sistem perlu mengeksekusi kueri ke database cabang nyata.
  4. **Penanganan Eksplanatori Grafik Jujur**:
     - `_is_explanatory_question` mendeteksi pertanyaan user mengenai grafik yang belum tampil (*"loh grafiknya mana?"*, *"mana grafiknya"*).
     - `_is_explanatory_question` mendeteksi pertanyaan user mengenai visualisasi grafik (*"loh grafiknya mana?"*, *"mana grafiknya"*).
     - **Saat data tabel sudah dimuat (`rows > 0`)**: Asisten tidak lagi salah mengira sebagai permintaan rincian tabel kolom, melainkan langsung memandu pengguna ke tombol toggle tab **Grafik** (ikon chart batang) di pojok kanan atas kartu laporan data tersebut, serta menjelaskan opsi grafik batang & garis.
     - **Saat data belum dimuat**: Asisten menjelaskan secara transparan bahwa grafik otomatis aktif begitu kueri dieksekusi, dan menyediakan tombol pilihan kueri nyata.

- **Verifikasi & Bukti Nyata**:
  - Unit Test Baru: `backend/tests/test_dialogue_state_tracking.py` (**8 passed in 1.09s**).
  - Rangkaian Pengujian Penuh Backend: `pytest tests/ -q` (**591 passed in 41.27s**, 0 failed).
  - Frontend Lint: `npm run lint` (**0 error**, 100% lulus).
  - Frontend Build: `npm run build` (**exit 0**, built in 1.54s).
  - Live End-to-End Simulation Replay:
    - Turn 1: User meminta data keuangan -> Assistant memberikan pending proposal modul keuangan tervalidasi.
    - Turn 2: User mengetik *"hmm yaudah atur aja.."* -> Query di-resolve ke *"Tampilkan tren penjualan unit dan total omzet per bulan tahun 2025"*, mengeksekusi database operasional dealer, menghasilkan **11 baris data transaksi nyata**, query SQL riil, dan visualisasi grafik interaktif siap diakses!
    - Turn 3: User bertanya *"loh grafiknya mana?"* -> Dijawab tepat sasaran membimbing pengguna membuka toggle tab **Grafik** di kartu laporan atas.

### 3ba. Executive Dossier Layout: Stacked Hybrid View, KPI Metric Banner, Quick Operational Deck & Zero-Token Insights Enhancement (2026-09-09)

- **Latar Belakang & Diagnosa User Experience (UX)**:
  - Pada pengujian nyata, pengguna (termasuk kasus `tester02`) sering kali bingung saat meminta data visual: sistem sebelumnya menyajikan tabel data di tab terpisah, sehingga pengguna mengira grafik gagal dibuat (*"loh grafiknya mana?"*).
  - Selain itu, pengguna tingkat eksekutif (Kepala Cabang, Manajer Keuangan) harus membaca baris demi baris tabel untuk mengetahui metrik inti seperti total omzet, rata-rata, atau bulan terbaik karena tidak adanya *Executive KPI Metric Banner*.
  - Di sisi lain, pengguna pemula sering mengalami *blank input paralysis* (kebingungan merumuskan format kueri yang dipahami sistem).

- **Arsitektur & Solusi yang Diimplementasikan**:
  1. **Stacked Executive Dossier Layout (`AssistantAnswerCard.jsx`)**:
     - Mengubah paradigma tampilan eksklusif (hanya grafik ATAU hanya tabel) menjadi **Stacked Hybrid View** bertingkat.
     - Saat kueri menghasilkan time-series atau komparasi kategori (`grafikConfig.shouldDefaultChart = true`), mode default otomatis adalah `'hybrid'`: grafik visual interaktif langsung tampil gagah di atas tabel rincian data.
     - Pengguna mendapatkan gambaran makro visual seketika sekaligus dapat memeriksa angka rinci per baris di bawahnya tanpa perlu berpindah tab.
     - Menyediakan kontrol switcher tab 3-mode elegan: `[Kombinasi]` (`Layers`), `[Grafik]` (`BarChart2`), dan `[Tabel]` (`TableIcon`), lengkap dengan sub-toggle tipe visualisasi Batang / Garis Tren (`BarChart2` / `LineChartIcon`).
  2. **Executive KPI Metric Banner (`KpiMetricBanner`)**:
     - Menghitung dan menyajikan 3 kartu metrik ringkasan eksekutif tepat di bawah ringkasan naratif:
       - **Card 1 (Total Akumulasi)**: Total nilai finansial atau kuantitas agregat dalam format standar Indonesia (`Rp 189,92 Miliar`, `842 Unit`).
       - **Card 2 (Dinamika Tren / Rata-Rata)**: Perubahan delta % tren temporal (`+24.5%`) dengan badge tren dinamis (hijau/merah) serta nilai rata-rata per periode.
       - **Card 3 (Puncak Performa / Rekor Tertinggi)**: Periode dan nilai pencapaian tertinggi (`Bulan 12 (Rp 28,14 Miliar)`).
     - Menggunakan tipografi presisi Web Design Guidelines: label font-mono uppercase tracking-wider, nilai angka `tabular-nums`, dan warna aksen editorial terracotta/primary.
  3. **Penyempurnaan Engine Insights untuk Agregat 1-Baris (`smartInsights.js`)**:
     - Memperluas fungsi `hitungSmartInsights(columns, rows)` agar mendukung kueri agregat tunggal (`rows.length === 1`, misal: `SELECT SUM(total) FROM ...`), sehingga metrik finansial instan tetap dapat dipresentasikan dalam kartu KPI.
  4. **Quick Operational Deck (`UserWorkspace.jsx`)**:
     - Memasang bilah pill kueri operasional cepat (Quick Operational Dock) tepat di atas form input footer console:
       - `[Tren Omzet 2025]` -> *"Bandingkan tren penjualan unit per bulan tahun 2025"*
       - `[5 Model Terlaris]` -> *"Tampilkan 5 model mobil terlaris dengan total penjualan tertinggi"*
       - `[Pendapatan Bengkel 2025]` -> *"Berapa total pendapatan servis bengkel tahun 2025?"*
       - `[Suku Cadang Stok Menipis]` -> *"Tampilkan suku cadang dengan stok menipis di gudang"*
       - `[Komparasi Divisi 3S]` -> *"Bandingkan performa kontribusi omzet antara penjualan unit, servis, dan suku cadang"*
     - Menghilangkan hambatan mengetik bagi staf dealer dan menyajikan panduan kueri instan 1-klik yang dapat diakses kapan saja.

- **Verifikasi & Bukti Nyata**:
  - Frontend Lint: `npm run lint` (**0 error**, 100% lolos).
  - Frontend Build: `npm run build` (**exit 0**, built in 1.24s).
  - Backend Test Suite: `pytest tests/ -q` (**591 passed in 45.04s**, 0 failed).

### 3bb. SQL Window Aggregation Rincian Terpisah, Eliminasi Disinformasi Sampel & Penyelarasan Multiturn (2026-09-09)

- **Latar Belakang & Investigasi Masalah User (`tester02`, Conversation ID 84)**:
  - Pada Turn #4, user menanyakan komparasi penjualan 2023 vs 2024. Sistem merespons dengan data agregat akurat: 2023 membukukan **1.032 transaksi (Rp 205,88 Miliar)** dan 2024 membukukan **952 transaksi (Rp 189,92 Miliar)**.
  - Pada Turn #5, user meminta: *"coba tampilin rincian transaksi 2023 dan 2024 terpisah"*.
  - Sistem mengeksekusi multi-tab rincian transaksi (`LIMIT 50`), namun teks ringkasan keliru berbunyi: *"Rincian Tahun 2023: 10 transaksi (total Rp 1,65 Miliar) • Rincian Tahun 2024: 10 transaksi (total Rp 1,75 Miliar)"*.
  - User kaget dan bertanya: *"loh tapi kan konteks sebelumnya gimana.. kenapa dikasihnya 10 dulu.. engga langsung semua? planning dulu"*.
  - *Akar Masalah Teknis*:
    1. Di `backend/app/services/vanna_engine.py`, terdapat hardcoded slicing `raw_records: [dict(r) for r in records[:10]]`.
    2. Di `backend/app/services/fanout_engine.py`, fungsi `susun_ringkasan_eksekutif_multi` memprioritaskan `raw_records` sehingga hanya menjumlahkan 10 baris pertama sampel (10 × ~165 jt = 1,65 Miliar).
    3. Timbul disinformasi fatal: tabel browser memuat 50 baris data, teks menyebut "10 transaksi Rp 1,65 Miliar", sementara total tahunan riil di turn sebelumnya adalah 1.032 transaksi Rp 205,88 Miliar.

- **Solusi & Arsitektur Teknis**:
  1. **Pilar 1: SQL Window Aggregation (`COUNT(*) OVER()`, `SUM(...) OVER()`)**:
     - Pada `cek_apakah_minta_rincian_terpisah` di `vanna_engine.py`, kueri SQL rincian diperkaya window function:
       ```sql
       SELECT nomor, tanggal, nomor_pesanan, norangka, hjunit, diskon, hjakhir,
              COUNT(*) OVER() AS total_transaksi_tahun,
              SUM(hjakhir) OVER() AS total_omzet_tahun
       FROM untt_penjualan
       WHERE EXTRACT(YEAR FROM tanggal) = 2023 AND NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)
       ORDER BY tanggal DESC LIMIT 50;
       ```
     - Kueri ini mengeksekusi dalam **15 ms** pada database tenant riil (0 overhead) dan langsung mengembalikan 50 baris sampel teratas SEKALIGUS menghitung akumulasi total tahun penuh (`total_transaksi_tahun = 1032`, `total_omzet_tahun = 205.884.000.000`).
  2. **Pilar 2: Metadata Extraction & UI Column Sanitization (`vanna_engine.py`)**:
     - Di `_eksekusi_subdomain`, kolom window disaring keluar dari `columns` dan `rows` tabel UI agar tidak mengotori tabel dengan 2 kolom berulang.
     - Nilai diekstrak ke metadata: `total_full_count` dan `total_full_money`.
     - Pemotongan artifisial `records[:10]` dihapus total; `raw_records` memuat seluruh 50 data sampel.
  3. **Pilar 3: Penyusun Ringkasan Transparan & Zero Contradiction (`fanout_engine.py`)**:
     - Di `susun_ringkasan_eksekutif_multi`, jika terdeteksi metadata window function dengan `total_full_count > len(rows)`, narasi disusun secara jujur dan transparan:
       `"Rincian transaksi per periode: Rincian Tahun 2023: Menampilkan pratinjau 50 transaksi terbaru dari total 1.032 transaksi (Total Omzet: Rp 205,88 Miliar) • Rincian Tahun 2024: Menampilkan pratinjau 50 transaksi terbaru dari total 952 transaksi (Total Omzet: Rp 189,92 Miliar)."`
     - Format angka menggunakan pemisah ribuan titik Indonesia tanpa merusak format desimal rupiah.
  4. **Pilar 4: Transparansi UI di Tab Badge & Paginasi (`AssistantAnswerCard.jsx`)**:
     - Badge tab menampilkan perbandingan pratinjau vs total riil: `50 / 1.032`.
     - Keterangan paginasi di bawah tabel menginformasikan secara gamblang: `Menampilkan 1–10 dari 50 data (Total: 1.032 transaksi)`.
  5. **Pilar 5: Eliminasi Total Semu pada Mode Buku Transaksi Satuan (Ledger Mode) (`AssistantAnswerCard.jsx`)**:
     - Menerapkan arsitektur enterprise Opsi 2: mendeteksi `isRincianTransaksi` (tabel berisi nomor transaksi/faktur perorangan atau berstatus sampel).
     - Menyembunyikan kartu `KpiMetricBanner` 3-kolom pada tabel rincian transaksi sehingga pengguna tidak akan pernah lagi melihat kotak *"TOTAL: Rp 8,25 Miliar"* yang menyusut dan menyesatkan.
     - Menggantinya dengan **Header Buku Transaksi** yang bersih dan profesional: `[Table2] Buku Transaksi (Rincian Tahun 2023) | Menampilkan 50 faktur sampel dari total 1.032 transaksi`.
     - Menghindari render grafik barcode yang padat untuk puluhan nomor faktur, dan langsung menyajikan tabel data murni dengan pencarian dan paginasi.

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend test suite: `pytest tests/ -q` (**593 passed in 50.10s**, 0 failed).
  - Frontend lint: `npm run lint` (**0 error, 0 warning baru**).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 2.16s).
  - Real Database Execution Test against `backup_demo_otobitzcloud`:
    - Tab 2023: 50 rows | Full Count: 1.032 | Full Money: Rp 205,88 Miliar.
    - Tab 2024: 50 rows | Full Count: 952 | Full Money: Rp 189,92 Miliar.
    - Ringkasan 100% konsisten dengan Turn #4 tanpa kontradiksi angka sedikit pun.

### 3bc. Deterministic Comparison Engine & N-Tabel Dinamis Multi-Tahun (> 3 Tabel) (2026-09-09)

- **Latar Belakang & Investigasi Masalah User (`tester02`, Turn 17-18)**:
  - Pada Turn 17, setelah membahas modul penjualan sepanjang Turn 1–16, pengguna mengajukan kueri komparasi eliptikal (tanpa kata benda): *"sekarang coba bandingkan 2020 vs 2021 vs 2022"*.
  - Timbul 3 kegagalan sistemik:
    1. **Topik Melenceng ke Pembelian**: LLM probabilistik membaca ribuan tabel dan memilih `untt_pembelian` (kulakan unit) alih-alih `untt_penjualan`, menghasilkan angka pembelian yang sama sekali tidak relevan dengan sesi aktif.
    2. **Tahun ke-3 Terpotong**: Logika `years[:2]` membuang tahun `2022`, sehingga saran dan metadata hanya menangkap 2 tahun.
    3. **Fallback Ringkasan Robotik**: Karena kueri menghasilkan kolom `tahun_invoice`, pengecekan kaku `"tahun" in columns` gagal dan AI menampilkan: *"Berhasil menampilkan 3 baris data dari database."*.
  - Pengguna bertanya:
    1. *"apakah dengan langkah itu bisa jamin error yg sama hilang?"*
    2. *"apakah nanti user ketika meminta tabel lebih dari 3 tetap aman?"*

- **Solusi & Arsitektur Teknis**:
  1. **Deterministic Comparison Engine (Zero LLM, 0 Halusinasi, 0 Token)**:
     - Mengimplementasikan `susun_kueri_komparasi_deterministik()` di `backend/app/services/vanna_engine.py`.
     - Ketika terdeteksi kueri perbandingan waktu standar tanpa dimensi atribut mikro (seperti model/warna), sistem langsung menyusun SQL deterministik yang dipetakan ke `inherited_topic` aktif:
       - `penjualan`: `SELECT EXTRACT(YEAR FROM tanggal)::INT AS tahun, COUNT(nomor) AS unit_terjual, COALESCE(SUM(hjakhir), 0) AS total_omzet FROM untt_penjualan WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE) AND EXTRACT(YEAR FROM tanggal) IN (...) GROUP BY 1 ORDER BY 1 ASC;`
       - `pembelian`: kueri ke `untt_pembelian`.
       - `servis`: kueri ke `srvt_wo`.
       - `sparepart`: kueri ke `srvt_wodetail`.
     - **Garansi 100%**: Topik tidak mungkin tertukar ke pembelian, kueri mengeksekusi dalam ~15ms (0 token AI).
  2. **Dukungan N-Tabel Dinamis Multi-Tahun (> 3 Tabel)**:
     - Menghapus pembatasan kaku `years[:2]` di `vanna_engine.py` dan `fanout_engine.py`.
     - Mengubahnya menjadi iterasi dinamis `unique_years = sorted(list(dict.fromkeys(years)))`.
     - Jika user meminta 3 tahun (`2020, 2021, 2022`), dibuatkan tepat 3 tab (`thn_2020`, `thn_2021`, `thn_2022`).
     - Jika meminta 4 tahun (`2020, 2021, 2022, 2023`), dibuatkan 4 tab.
     - Setiap tab dieksekusi paralel via `asyncio.gather` dengan Window Function (`COUNT(*) OVER()`, `SUM(...) OVER()`) dan batas aman `LIMIT 50` baris agar memori browser tetap ringan dan bebas lag.
  3. **Deteksi Kolom Tahun Fleksibel pada `_format_ringkasan_otomatis`**:
     - Mengganti pencocokan kaku menjadi substring match (`any(t in str(c).lower() for t in ["tahun", "year", "thn"])`).
     - Kolom `tahun_invoice`, `tahun_transaksi`, `thn`, atau `year` kini langsung terdeteksi dan menghasilkan ringkasan perbandingan tahun yang kaya (format Rupiah Indonesia).

- **Verifikasi & Bukti Nyata**:
  - Backend compileall: **exit 0**.
  - Backend test suite: `pytest tests/ -q` (**597 passed in 36.43s**, 0 failed).
  - Frontend lint: `npm run lint` (**0 error, 0 warning baru**).
  - Frontend build: `npm run build` exit code 0 (**100% lulus**, built in 1.42s).
  - Real Database Execution Test against `backup_demo_otobitzcloud`:
    - Uji 1 (3 Tahun Gaya 1): 2020 (870 unit, Rp 173,56 M), 2021 (777 unit, Rp 155,01 M), 2022 (888 unit, Rp 177,16 M) via `untt_penjualan`.
    - Uji 2 (3 Tahun Gaya 2): Dihasilkan 3 tab (`Rincian Tahun 2020`, `Rincian Tahun 2021`, `Rincian Tahun 2022`) dengan Window Agregat lengkap.
    - Uji 3 (4 Tahun Gaya 1): Dihasilkan 4 baris data komparasi 2020 s/d 2023 lengkap.
    - Uji 4 (4 Tahun Gaya 2): Dihasilkan 4 tab terpisah secara dinamis tanpa batas artifisial.

### 3bd. Analisis Domain 7 Role Dealer & Pemetaan Database Riil demo_otobitzcloud (2026-09-14)

- **Latar Belakang & Sinkronisasi Arahan Bisnis**:
  - Berdasarkan rujukan diskusi domain bisnis dealer (`docs/ANALISIS-DOMAIN-ROLE-DEALER.md`), dilakukan audit mendalam terhadap kebutuhan 7 role operasional: *Direksi, Finance Manager, Accounting Manager, Admin Head, Sales Manager, Sales Supervisor,* dan *Service Manager*.
  - Dilakukan pencocokan langsung (*field-to-table mapping*) ke database riil `demo_otobitzcloud` (remote `103.179.57.59:5432`) dan `backup_demo_otobitzcloud` (lokal `localhost:5432`) yang masing-masing memuat **2.387 tabel**.
- **Hasil Pemetaan & Temuan Kunci Database Riil**:
  1. **Sales & Pipeline Unit**:
     - `untt_penjualan`: 14.045 baris data transaksi penjualan unit sah (`batal = false`, `retur = false`, omzet `hjakhir`, HPP `hjpokok`, diskon).
     - `untt_pesanankendaraan`: 13.867 baris SPK (Surat Pesanan Kendaraan).
     - `spk_belummatching_dashboard`: 13.867 baris SPK outstanding (belum matching fisik unit).
     - `untt_aplikasikredit`: 9.062 baris & `untt_historyaplikasikredit`: 5.545 baris pengajuan leasing (approval vs rejection rate).
     - `untm_karyawan`: 63 baris data salesman aktif.
  2. **After-Sales, Bengkel & Sparepart**:
     - `srvt_wo`: 138.738 baris Work Order (PKB servis bengkel).
     - `srvt_wodetail`: 927.136 baris rincian pekerjaan (ongkos jasa teknisi, pemakaian suku cadang, dan bahan).
     - `srvt_stockparts`: Tabel stok inventori sparepart di gudang (stock awal, mutasi masuk, keluar, dan COGS).
     - `srv_vw_laporanservicephonesurvey`: 104.318 baris survey kepuasan pelanggan bengkel (CSI & NPS retention).
     - `srvm_mechanic`: 67 baris data teknisi/mekanik bengkel.
  3. **Finance & Accounting (Kas, AR/AP Aging, Jurnal)**:
     - `cari_daftarumurpiutangsemuajenis`: 56 baris modul umur piutang (*AR Aging: 0–30, 31–60, 61–90, >90 hari*).
     - `cari_daftarumurhutangsemuajenis`: 140 baris modul umur utang (*AP Aging*).
     - `cari_tagihanleasing`: 14.046 baris tagihan piutang leasing dealer.
     - `acctt_entrydatajournal`: 8.599 baris & `acctt_entrydatajournaldetail`: 29.754 baris transaksi jurnal GL.
     - `acctt_trialbalancedepartemen`: 62.088 baris neraca saldo trial balance per departemen.
     - `TaxInvoice` & `TaxInvoice_ori`: 78.936 & 195.220 baris faktur pajak PPN keluaran.
  4. **Admin Head & Kelancaran Dokumen**:
     - `srv_vw_cetak_orderpengajuanstnkbpkb`: 13.691 baris pengajuan faktur polisi dan STNK/BPKB ke biro jasa.
     - `srv_vw_bpkbselesaileasing`: 8.996 baris BPKB selesai untuk serah terima leasing.
     - `srv_vw_cetak_suratjalangudangout`: 15.739 baris surat jalan DO unit keluar.
     - `srv_vw_cetak_permohonanrevisispk`: 103.435 baris riwayat revisi dan pembatalan SPK.
- **Kesiapan Eksekusi**:
  - Matriks izin tabel dan kolom siap dituangkan ke migrasi `017_rbac.sql` (Fase C) tanpa perlu skema *dummy/mocking*, dengan jaminan kesesuaian 100% terhadap arsitektur verifier 6 gerbang.
  - Dokumen rujukan tersimpan permanen di `docs/ANALISIS-DOMAIN-ROLE-DEALER.md`.

### 3be. Adversarial Stress-Testing Non-Kilometer & Imunisasi Skema Database Otomotif Multi-Domain (2026-09-18)

- **Latar Belakang & Investigasi Proaktif**:
  - Menindaklanjuti mandat pengujian adversarial non-kilometer untuk menguji ketahanan AI terhadap aneka "gocekan" prompt domain otomotif (salesman, laba kotor HPP, fast moving parts, perbandingan semester, service advisor, retur, diskon, ready stock unit, suku cadang di bawah batas minimum, komparasi Body & Paint vs General Repair, hingga repeat customer).
  - Melakukan 2 putaran adversarial stress testing (Total 20 prompt adversarial) langsung terhadap database operasional dealer `backup_demo_otobitzcloud` (2.387 tabel) dan browser Live UI via Playwright.

- **Temuan Cacat Skema & Jebakan Arsitektural**:
  1. **Poisoned Hint pada `ENTITY_TAXONOMY["sales"]` dan `["customer"]` di `fanout_engine.py`**:
     - Sebelumnya tercantum `"hint": "Gunakan kolom 'salesman' pada untt_penjualan."` yang meracuni LLM menghasilkan `p.salesman` dan ditolak verifier whitelist. Tabel `untt_penjualan` tidak memiliki kolom `salesman`, melainkan `kode_salesman` yang harus di-JOIN ke `untm_salesman s ON p.kode_salesman = s.kode (s.nama)`.
     - `["customer"]` menyarankan `GROUP BY customer` padahal alur sah adalah 2-hop via SPK `untt_penjualan -> untt_pesanankendaraan -> glbm_customer`.
  2. **Jebakan Tabel Suku Cadang Servis (`srvt_wopartsdetail` vs `srvt_wodetail`)**:
     - `srvt_wopartsdetail` pada database operasional riil ternyata bernilai 0 baris dan tidak memiliki kolom `nama_tasklist`. Sementara transaksi penggantian suku cadang riil tersimpan di `srvt_wodetail` (708.348 baris data dengan `part > 0`, nama sparepart pada `nama_tasklist`).
  3. **Pembajakan Kueri Intra-Tahun oleh `_deteksi_kueri_komparasi_periode` (vanna_engine.py)**:
     - Logika komparasi 1 tahun sebelumnya mengasumsikan setiap pertanyaan dengan 1 tahun dan kata "bandingkan" adalah komparasi dengan tahun sebelumnya (`IN (2023, 2024)`). Akibatnya, kueri komparasi intra-tahun seperti `"bandingkan penjualan semester 1 terhadap semester 2 tahun 2024"` dan `"bandingkan pendapatan servis body repair dan general repair tahun 2024"` dibajak menjadi komparasi 2023 vs 2024.
  4. **Jebakan View Kompleks vs Physical Base Table (Ready Stock Unit)**:
     - Kueri ready stock sebelumnya memilih view `vw_inventorystockunit` yang memicu sequential scan lintas puluhan tabel dengan EXPLAIN cost 1.542.057 (> 100.000 limit) dan durasi 18 detik. Solusi: diarahkan ke tabel fisik `untt_datakendaraan` (`WHERE nopenjualan IS NULL OR nopenjualan = ''`) dengan cost hanya 1.219 dan durasi 31 milidetik.
  5. **Penolakan Klausa `HAVING` pada Repeat Order Customer**:
     - Pertanyaan customer repeat order ("beli lebih dari 1x") awalnya menghasilkan `HAVING COUNT(*) > 1` yang ditolak verifier profile (default-deny). Diberikan instruksi cerdas & auto-repair hint untuk membungkus GROUP BY ke dalam subkueri `SELECT * FROM (SELECT ... GROUP BY ...) sub WHERE unit_terbeli > 1`.

- **Solusi & Imunisasi Arsitektural**:
  1. `backend/app/services/automotive_thesaurus.py`: Diperkaya aturan domain untuk:
     - Relasi salesman (`untm_salesman`), alur 2-hop customer (`glbm_customer`), rumus laba kotor/HPP (`untt_pembelian.hpunit`), stok unit fisik (`untt_datakendaraan`), suku cadang servis (`srvt_wodetail` part > 0), dan komparasi BP vs GR (`CASE WHEN bodypaint = true THEN ...`).
  2. `backend/app/services/fanout_engine.py`: Diperbarui `ENTITY_TAXONOMY` dan aturan komposisi prompt multi-SQL (Rules 8–11).
  3. `backend/app/services/vanna_engine.py`:
     - Diperluas `_GRANULARITAS_SUBTAHUN` dan ditambahkan guard `_SEGMEN_INTRA_TAHUN` serta ekstraksi pasangan komparasi entitas non-temporal agar tidak membajak kueri intra-tahun.
     - Ditambahkan guardrail keamanan `HAVING` dan `EXISTS` pada system prompt dan pemandu auto-repair bertarget (`extra_hint`).
  4. `backend/app/services/sql_guard.py`: Ditambahkan node `Filter` pada `SQL_FEATURE_PROFILE_V2` untuk mendukung agregasi kondisional PostgreSQL `COUNT(*) FILTER (WHERE ...)`.

- **Hasil Verifikasi & Bukti Nyata**:
  - **Pytest**: **763 passed in 37.62s** (100% green).
  - **Adversarial Stress Test Round 1 (10/10 Passed)**: Salesman omzet tertinggi (Weli Susanti Rp 6,78 M), Laba kotor HPP (Rp -23,63 M), 5 suku cadang terbanyak (3.823x Boots Driveshaft), Hari tersibuk bengkel (Saturday 2.774 kunjungan), Semester 1 vs 2 (488 vs 464 unit), Mobil terbang (0 unit, no halusinasi), Target 2035 (BUKAN_DATA conversational), Top SA (10 SA), Retur 2024 (0 unit), Diskon (Rp 30,53 M).
  - **Adversarial Stress Test Round 2 (10/10 Passed)**: Rata-rata transaksi faktur (Rp 1,02 Juta), SPK batal (961 SPK), Top customer (Four Best Synergy 952 unit), Mekanik tersibuk (151.324 pekerjaan), Suku cadang di bawah batas minimum (500 baris gudang), Ready stock unit (2.117 unit via `untt_datakendaraan`), Komparasi BP vs GR (GR 13.256 unit Rp 116,07 Miliar vs BP 1 unit Rp 500.00), Tarikan leasing (678 unit), Transaksi tanpa diskon (7 unit), Customer repeat order (> 1x beli via subkueri).
  - **Frontend E2E Live Browser (Playwright)**: `qa_boss_adversarial.spec.mjs` lulus 100% (23.6s), tangkapan layar `adversarial-1-salesman.png`, `adversarial-2-bp-gr.png`, dan `adversarial-3-lowstock.png` tersimpan.
  - **Frontend Lint & Build**: `npm run lint` 0 error, `npm run build` exit code 0.

### 3bf. Implementasi P0 Canonical Result Contract, Normalizer, Scope Resolver & Symmetrical Detail Propagation (2026-09-18)

- **Latar Belakang & Eliminasi Pencemaran Metrik Preview**:
  - Pada arsitektur sebelumnya, query rincian/detail transaksi dengan batas limit (misal 500 baris preview) rentan mencemari agregat bisnis karena fallback `len(rows)` ketika kolom kuantitas tidak ditemukan di baris individual. Akibatnya, narasi dan rasio dapat keliru menyajikan 500 sebagai total kuantitas unit/servis.
- **Komponen yang Diimplementasikan & Dihardening**:
  1. `app/models/result_contract.py`: Model `MetricValue` (dengan pembatasan sumber: `CANONICAL_AGGREGATE`, `EXPLICIT_COUNT`, `PREVIEW_QUERY`) dan `CanonicalResultContract` yang memisahkan tegas `displayed_count`, `business_quantity`, `monetary_total`, `count_semantics`, dan `raw_rows`.
  2. `app/services/scope_resolver.py`: `SemanticScopeResolver` dengan 4 dimensi analitik (`period`, `branch`, `entity_filter`, `grain`), resolusi semester/kuartal (`S1/S2`, `Q1-Q4`), generalisasi filter kilometer (`10k`-`100k` km), dan fail-closed logic ketika dimensi `UNKNOWN`.
  3. `app/services/result_normalizer.py`: `ResultNormalizer` yang mengonversi hasil kueri mentah menjadi `CanonicalResultContract`:
     - Seleksi baris target multi-tahun (`_seleksi_baris_target_normalizer`) agar tidak buta mengambil baris indeks ke-0.
     - Penanganan granularitas transaksi 1-baris agar tidak salah terklasifikasi sebagai summary aggregate.
     - Proteksi kolom kuantitas `_is_col_qty` dengan batasan prefix (`warna_`, `status_`, `tipe_`, `model_`) dan eliminasi kata `account` agar bebas false positive.
  4. `app/services/fanout_engine.py`:
     - Pencegahan pencucian pratinjau transaksi menjadi agregat pada `susun_tab_komparasi_divisi` (mengirim domain result riil ke `hitung_rasio_dua_domain`).
     - Konsolidasi jalur rincian pada `susun_ringkasan_eksekutif_multi` agar selalu menggunakan presenter kanonikal bertransparansi status pratinjau tanpa merusak format desimal nominal Rupiah.
     - Validasi rasio kanonikal terpusat via `SemanticScopeResolver.validate_ratio_safety`.
  5. `app/services/vanna_engine.py:1535`: Propagasi simetris pengubah detail (`rincian transaksi`), kendala temporal (tahun, semester, kuartal), dan kendala cabang (`cabang TST_01`) di seluruh konektor komparasi (`terhadap`, `vs`, `versus`, `dibandingkan`, `dibanding`, `dengan`) pada rekonstruksi multi-turn.
  6. `backend/tests/test_canonical_result_contract.py`: Implementasi menyeluruh Test A–E (27 test cases lengkap mencakup seluruh edge cases).
  7. `frontend/e2e/qa_boss_multiturn.spec.mjs`: Pembaruan asersi Turn 4 untuk memverifikasi kontrak kanonikal dan proteksi rasio pratinjau.
- **Hasil Verifikasi**:
  - `pytest tests/ -q`: **790 passed in 71.89s** (0 gagal, 0 regresi).
  - `python -m compileall app`: exit code 0.
  - `npm run lint`: exit code 0 (0 error).
  - `npm run build`: exit code 0.

### 3bg. Audit & Verifikasi Menyeluruh 10-Gate P0 Semantic Contract (2026-09-18)

- **Latar Belakang & Mandat Verifikasi**:
  - Melakukan audit dan verifikasi menyeluruh (10 Verification Gates) atas arsitektur P0: `MetricValue`, `CanonicalResultContract`, `ResultNormalizer`, dan `SemanticScopeResolver`.
  - Membuktikan secara deterministik bahwa kuantitas bisnis (`business_quantity = 981 PKB / 952 Unit`) tidak pernah tercemar oleh baris pratinjau (`displayed_count = 500`) atau jumlah baris periode waktu (`len(rows) = 12`).
  - Memastikan rasio `1,03x` (`round(981 / 952, 2)`) dihitung dari metrik kanonikal, secara permanen menolak `1,14x` dan `0,53x`.
- **Perbaikan Konkret Selama Audit**:
  1. `backend/app/services/scope_resolver.py`:
     - Menambahkan deteksi kota besar Indonesia (`jakarta`, `bandung`, `surabaya`, dll.) ke resolusi cabang.
     - Mengimplementasikan `evaluate_parent_child_relationship(parent_scope, child_scope)` yang mencakup 6 skenario matriks dengan fail-closed security.
     - Menambahkan parameter `allow_cross_grain_if_canonical` pada `are_compatible` agar dua kontrak kanonikal yang memiliki `has_canonical_quantity() == True` tetap aman dikomputasi rasionya meski salah satu tab menampilkan pratinjau transaksi.
  2. `backend/app/services/fanout_engine.py`:
     - Menghapus fallback `agg_row["total_transaksi"] = len(records_to_sum)` pada `_agregasi_baris_time_series` jika kolom kuantitas tidak ada (mencegah 12 bulan menjadi 12 unit).
     - Menghapus fallback `len(records_to_sum)` pada `susun_tab_komparasi_divisi` ketika `is_preview == True`.
  3. `backend/app/services/vanna_engine.py`:
     - Memperbaiki propagasi `truncated`, `is_truncated`, dan `displayed_count` dari hasil kueri ke dictionary tab fanout dan response kueri API.
  4. `backend/app/models/result_contract.py`:
     - Menambahkan property `business_revenue` sebagai alias `monetary_total` untuk kenyamanan akses kontrak metrik finansial.
  5. `backend/tests/test_canonical_result_contract.py`:
     - Menambahkan kelas uji Gate 1 (`TestOriginalAcceptanceCriteria_Gate1_A_to_E`), Gate 2 (`TestActualDataPathIntegration_Gate2`), Gate 6 (`TestSemanticScopeMatrix_Gate6_Cases_1_to_6`), dan Gate 9 (`TestRatioInvariantChain_Gate9`). Total bertambah menjadi 46 test cases spesifik.
  6. `frontend/e2e/qa_boss_multiturn.spec.mjs`:
     - Memperketat asersi Turn 1 & 3: wajib `981 PKB`, `952 unit`, `1,03x`; menolak tegas `1,14x`, `0,53x`, `133 PKB`, dan `12 transaksi`.
     - Menambahkan skenario E2E multi-turn Scope Change (ALL -> Jakarta -> rincian) yang memverifikasi bahwa kuantitas induk 981 tidak diwariskan ketika cabang berganti ke Jakarta (penjualan terkomputasi ulang menjadi 6 unit, rasio 163,50x).
- **Hasil Pengujian**:
  - `pytest tests/test_canonical_result_contract.py`: **46 passed in 1.39s**.
  - `pytest tests/ -q`: **809 passed in 36.73s** (0 gagal, 0 regresi).
  - Playwright E2E: **2 passed in 1.9m** (Turn 1-4 full alignment + Scope Change).
  - `npm run lint`: exit code 0 (0 error).
  - `npm run build`: exit code 0 (1.06s).

### 3bh. Implementasi P1: Multi-Turn Context Carry-Over, Banner Pratinjau Transparan, SQL Distinct Guard & Multi-Tab Export (2026-09-21)

- **Latar Belakang & Kebutuhan P1**:
  - Setelah P0 Semantic Contract berhasil membedakan `CANONICAL_AGGREGATE` (981 PKB / 952 Unit) dari `PREVIEW_QUERY` (500 baris sampel), fase P1 menyempurnakan pengalaman eksekutif saat melakukan drill-down rincian transaksi:
    1. Mengalirkan metrik kanonikal induk (981 PKB, 952 Unit, rasio 1,03x) ke metadata tab (`total_full_count`, `total_full_money`) dan narasi eksekutif HANYA jika relasi kueri adalah `DRILL_DOWN`.
    2. Menjaga isolasi ketat (*fail-closed*) saat pengguna mengganti scope (`SCOPE_CHANGED`, misal: "sekarang khusus Jakarta" atau ganti tahun/entitas).
    3. Mencegah duplikasi baris faktur pada SQL planner akibat join 1-ke-N (`automotive_thesaurus.py` guard).
    4. Memberikan transparansi visual pada UI via *Preview Alert Banner* dan badge per tab (`500 / 981`).
- **Rincian Implementasi**:
  1. `backend/app/services/scope_resolver.py`:
     - Memperbaiki resolusi periode pada pertanyaan multi-domain yang mengulang tahun yang sama (misal: "service tahun 2024 dan penjualan tahun 2024"). Menggunakan `unique_years` agar tidak menghasilkan rentang `2024-2024`, sehingga relasi dievaluasi tepat sebagai `DRILL_DOWN` (periode `2024 == 2024`).
  2. `backend/app/services/vanna_engine.py`:
     - Mengimplementasikan `_ekstrak_parent_canonical_metrics` yang menelusuri pesan asisten sebelumnya, menormalisasi data ke `CanonicalResultContract`, mengevaluasi relasi semantik via `SemanticScopeResolver.evaluate_parent_child_relationship`, dan mengekstrak metrik induk kanonikal.
     - Menyematkan `total_full_count` dan `total_full_money` ke dalam tab rincian transaksi (`active_tabs`).
     - Menetapkan flag `truncated` dan `is_truncated` secara deterministik pada `eksekusi_subdomain_fanout` (`len(records) >= 500`).
     - Menyematkan metrik induk ke response single-query mode jika pengguna meminta drill-down divisi tunggal.
  3. `backend/app/services/fanout_engine.py`:
     - Memperbarui `susun_ringkasan_eksekutif_multi` untuk menerima `parent_metrics` dan mengomputasi rasio kanonikal `1,03x` secara deterministik jika kueri anak adalah drill-down rincian transaksi.
  4. `backend/app/services/automotive_thesaurus.py`:
     - Menegakkan `COUNT(DISTINCT srvt_wo.nomor)` dan `COUNT(DISTINCT untt_penjualan.nomor)` pada template thesaurus untuk mencegah inflasi kuantitas akibat tasklist ganda atau relasi 1-ke-N.
  5. `frontend/src/components/User/AssistantAnswerCard.jsx`:
     - Menambahkan *Transparent Preview Alert Banner* dengan token Claude Editorial (`bg-surface-soft`, `border-hairline`, `text-ink`, `text-muted`, icon `Info`) di atas tabel terpotong:
       *"Menampilkan pratinjau 500 data transaksi pertama dari total 981 data terdaftar. Untuk menganalisis keseluruhan buku besar atau laporan lengkap tanpa batasan 500 baris, silakan gunakan tombol Unduh Excel di atas."*
     - Menampilkan badge dinamis rasio pratinjau pada tab domain: `[ Jasa Servis Bengkel  500 / 981 ]` dan `[ 2024 Penjualan Mobil  500 / 952 ]`.
     - Memperjelas footer paginasi: `Menampilkan 1–10 dari 500 data (Total: 981 transaksi)`.
  6. `backend/tests/test_canonical_result_contract.py`:
     - Menambahkan kelas uji `TestP1_MultiTurnContextCarryOverAndPreview` (3 test cases: ekstraksi parent metrics pada drill-down, isolasi scope change, dan narasi rasio kanonikal 1,03x pada pratinjau). Total bertambah menjadi 49 test cases spesifik.
  7. `frontend/e2e/qa_boss_multiturn.spec.mjs`:
     - Menambahkan asersi verifikasi kemunculan `preview-alert-banner`, teks panduan unduh Excel, dan sinkronisasi status textarea input.
- **Hasil Verifikasi**:
  - `pytest tests/test_canonical_result_contract.py`: **49 passed in 1.12s**.
  - `pytest tests/ -q`: **812 passed in 43.96s** (0 gagal, 0 regresi).
  - Playwright E2E: **2 passed in 1.8m** (Turn 1–4 full alignment + Scope Change).
  - `npm run lint`: exit code 0 (0 error).
  - `npm run build`: exit code 0 (1.03s).
  - `init_db.py`: exit code 0 (idempotent).

### 3bi. Sprint-1 Security Hardening: Ringkasan Lengkap 12 Temuan + Temuan Uji Manual (14 commit logis: 3 CRITICAL + 3 HIGH + 4 MEDIUM + 2 LOW) (2026-09-21/22)

- **Latar Belakang**:
  - Audit keamanan 2026-09-21 mengidentifikasi temuan pada permukaan API chat dan konfigurasi
    web. Sprint diperlakukan sebagai satu fase keamanan terpisah di branch
    `fix/sprint-1-security` (baseline 812 test), dengan aturan: setiap temuan ditutup 1 commit +
    test regresi yang mengunci kontraknya, lalu diverifikasi ulang lewat uji manual di browser/CLI.
  - Sprint menutup **12 temuan**: CRITICAL-1/2/3, HIGH-1/2/3, MEDIUM-1/1b/1c/3, LOW-5/6.
    Tiga temuan terakhir (CRITICAL-3, HIGH-3, MEDIUM-3) lahir dari putaran **uji manual**
    setelah 9 temuan pertama hijau, lalu diperbaiki dengan protokol yang sama.
  - HIGH-4 (`totalestimasibiaya` = 0 di semua baris) **sengaja TIDAK disentuh** — butuh
    keputusan owner soal sumber revenue (`srvt_faktur.grandtotal`), bukan perbaikan kode.
- **Daftar 14 commit logis (15 commit Git kode — LOW-5 dipecah 2 commit; urut kronologis)**:
  1. `fd14656` — **CRITICAL-1**: tutup bypass verifier di `/chat/export-excel`.
  2. `c710977` — **CRITICAL-2**: validasi + batasi `/chat/train` ke admin-only.
  3. `2811d96` — **HIGH-1**: ganti UA-sniffing dengan keputusan role server-side.
  4. `be16ab1` — **HIGH-2**: tambah security header via middleware.
  5. `eb1e04b` — **HIGH-2**: izinkan CSP untuk `/docs` Swagger UI.
  6. `492ff0e` — **HIGH-2**: perbaiki `redoc_url` ke `redoc@2` (`redoc@next` 404).
  7. `8fd7a6a` — **MEDIUM-1**: jangan bocorkan exception internal di `/chat/explain`.
  8. `22e90a8` — **MEDIUM-1b**: hilangkan kebocoran exception di 5 endpoint chat lainnya.
  9. `7a2099d` — **MEDIUM-1c**: tutup kebocoran exception di SSE `/chat/query-stream`.
  10. `2975c90` + `2244809` — **LOW-5**: ganti hardcoded tahun 2025 → tahun dinamis di
      `vanna_engine` (kategori a/b1/b2/b3) + seluruh `2024` user-facing.
  11. `c6c8449` — **LOW-6**: chip & teks cepat frontend memakai tahun dinamis.
  12. `15c05f5` — **CRITICAL-3** (uji manual): hentikan intent dua-domain runtuh + jangan
      karang tahun pembanding di komposer komparasi deterministik.
  13. `f5b09a6` — **HIGH-3** (uji manual): alias kuantitas (`jumlah_wo`) tidak lagi diformat
      Rupiah + ringkasan biaya nol jujur.
  14. `9e0335c` — **MEDIUM-3** (uji manual): badge periode jujur (tanpa klaim puncak saat
      nilai identik, gema periode dari SQL, delta dari 0) + runner test frontend baru.
  - Commit dokumentasi parsial (tidak dihitung commit kode): `eae49e7` dan `7f4567b`;
    keduanya digantikan oleh section ini. HEAD final sprint: `9e0335c`.
- **Detail per temuan**:
  1. **CRITICAL-1 — Bypass verifier `/chat/export-excel`**:
     - Sebelumnya jalur ekspor memakai `validasi_readonly_ast_vanna` + `_set_export_limit`
       (tanpa whitelist tabel/kolom, tanpa budget, dan LIMIT dinaikkan 500 → 50.000). Role
       `user` dapat mengirim `SELECT usename, passwd FROM pg_shadow` atau `SELECT current_user`
       lalu menerima XLSX berisi hasilnya.
     - Fix: jalur ekspor WAJIB lewat `verify_and_execute` (gerbang verifier #1–#6) yang sama
       dengan `/chat/query`; SQL diambil HANYA dari `audit_logs` milik user; cap baris kembali
       ke `QUERY_ROW_CAP` (500); SQL body asing diverifikasi ulang (defense-in-depth).
     - Test: `test_export_critical1_regression.py`.
  2. **CRITICAL-2 — Poisoning Knowledge Base `/chat/train`**:
     - Sebelumnya `POST /chat/train` dapat dipanggil role `user` dan menyimpan SQL APA PUN ke
       `tenant_vector_kb` sebagai `sql_example` tanpa verifier apa pun (mis. `DROP TABLE`,
       `pg_read_file('/etc/passwd')`, `information_schema.tables`).
     - Fix dua lapis: (a) guard endpoint `require_user_role` → `require_admin_role`;
       (b) `latih_pertanyaan_sql` WAJIB lolos `verify_sql` (#1–#4) + whitelist tabel tenant
       sebelum menyimpan apa pun (fail-closed).
     - Test: `test_train_critical2_regression.py`.
  3. **HIGH-1 — UA-sniffing diganti keputusan role server-side**:
     - Masking raw SQL dulu memakai User-Agent/Origin/Sec-Fetch (`curl`/Postman menerima SQL
       utuh, browser disensor) — kontrol keamanan semu dan tidak konsisten.
     - Fix: `_mask_sql_if_needed` murni keputusan server-side berbasis role, dikonfigurasi
       `SQL_VISIBLE_ROLES` (default `admin`); User-Agent tidak pernah dibaca lagi.
     - Test: `test_sql_visibility_high1.py`.
  4. **HIGH-2 — Security header, CSP, dan dokumentasi**:
     - `SecurityHeadersMiddleware` menambahkan `X-Content-Type-Options: nosniff`,
       `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, dan
       `Permissions-Policy: geolocation=(), microphone=(), camera=()` ke setiap respons
       (termasuk 4xx/5xx). HSTS default OFF di dev/HTTP, bisa dinyalakan lewat env.
     - CSP global tetap ketat (`default-src 'self'`, tanpa CDN dan tanpa `unsafe-inline`
       script); CSP terpisah HANYA berlaku untuk path dokumentasi `/docs`, `/redoc`,
       `/docs/*`, `/openapi.json` agar Swagger UI/ReDoc tidak blank.
     - `/redoc` disajikan sendiri dengan `redoc@2` (bawaan upstream `redoc@next` 404).
     - Test: `test_security_headers_high2.py`, `test_docs_csp.py`.
  5. **MEDIUM-1 / 1b / 1c — Anti-kebocoran exception internal**:
     - Semua `detail=f"...{e}"` pada endpoint chat diganti pesan generik; status code
       dipertahankan; `logger.exception` tetap merekam detail asli ke log server.
     - Cakupan: `/chat/explain` (MEDIUM-1), `/chat/query` (`TenantPoolError` 503,
       `PlanningError` 502, `SqlComposerError` 502), `/chat/export-excel` (500),
       `/chat/query-stream` (`TenantPoolError` 503), event SSE `{"jenis":"galat"}` untuk
       `PlanningError`/`SqlComposerError`, serta handler `Exception` generik 500 (MEDIUM-1b/1c).
     - Test: `test_medium1_explain_leak.py`, `test_medium1b_chat_leak.py`,
       `test_medium1c_stream_leak.py`.
  6. **LOW-5 / LOW-6 — Tahun hardcoded 2025/2024 → tahun dinamis**:
     - **LOW-5 (backend, `vanna_engine.py`)**: helper `tahun_referensi()` =
       satu-satunya sumber tahun berjalan (`datetime.now().year`), diterapkan per kategori:
       - (a) saran & label user-facing → tahun berjalan;
       - (b1) narasi cut-off snapshot dataset demo (data berakhir Nov 2025) SENGAJA
         tetap literal + komentar alasan — ini laporan ketersediaan data faktual,
         bukan label periode yang harus ikut tahun berjalan;
       - (b2) Smart Context Note → netral, tidak lagi mengklaim cut-off palsu
         "Juni {tahun berjalan}"; cut-off aktual dilaporkan empiris lewat kategori b1;
       - (b3) `BUSINESS_DATA_KEYWORDS` → `tahun_keyword_set()` = `{N-1, N, N+1}`
         sehingga pertanyaan "data 2027" tetap terdeteksi tanpa update tahunan;
       - Sisa literal `2024` user-facing → `tahun_referensi() - 1`.
       - Test: `test_low5_tahun_berjalan.py` (termasuk assertion tidak ada klaim bulan cut-off).
     - **LOW-6 (frontend)**: tahun tidak lagi hardcoded pada chip/teks cepat —
       `AssistantAnswerCard.jsx` (fallback saran), `UserWorkspace.jsx`
       (`QUICK_OPERATIONAL_DECK`), `ClarificationCard.jsx` (regex pembuang
       `tahun \d{4}` generik, bukan hanya 2025), dan `smartInsights.js`
       (default tahun = `new Date().getFullYear()`).
  7. **CRITICAL-3 — Intent dua-domain runtuh + tahun pembanding karangan** (temuan uji manual):
     - Sebelumnya `_deteksi_kueri_komparasi_periode` + `susun_kueri_komparasi_deterministik`
       dapat meringkas pertanyaan yang menyebut **≥2 domain sekaligus** (mis. "perbandingan data
       servis 10000km berbanding penjualan 2025") menjadi SQL komparasi temporal SATU domain —
       domain lain diam-diam terbuang; bila hanya satu tahun disebut tanpa penanda eksplisit,
       komposer juga mengarang tahun pembanding (tahun−1).
     - Fix: guard `_deteksi_domain_jamak` (deteksi kehadiran ≥2 domain: penjualan/servis/
       sparepart/pembelian) → kembalikan `None` dan serahkan ke LLM; komparasi antar-tahun hanya
       sah bila ada penanda waktu eksplisit ("tahun sebelumnya/lalu", "periode lalu"); kualifikasi
       yang tak dipahami komposer (interval km, tasklist PKB) juga diserahkan ke LLM.
     - Test: `backend/tests/test_vanna_engine.py` (+65 baris).
  8. **HIGH-3 — Alias kuantitas diformat Rupiah + klaim biaya nol** (temuan uji manual):
     - `susun_kueri_komparasi_deterministik` memberi alias `total_servis` pada `COUNT(nomor)`;
       whitelist `_is_column_money` mengenali `total_servis` sebagai moneter sehingga jumlah work
       order diformat Rupiah (selisih ~6 orde magnitudo dari revenue asli), dan ringkasan
       menjumlahkan SEMUA kolom moneter per baris.
     - Fix: alias → `jumlah_wo` (konvensi kuantitas), pemilihan SATU kolom moneter utama via
       `_rank_money_column` (komponen divisi tetap dijumlahkan bila tak ada grand total), dan
       kalimat jujur "nilai biaya tidak tersedia pada data ini" bila seluruh nilai 0 — bukan
       "total Rp 0" yang menyesatkan.
     - Test: `backend/tests/test_kuantitas_high3.py` (baru).
  9. **MEDIUM-3 — Badge periode tidak jujur** (temuan uji manual):
     - Backend: `konteks_presentasi` menggemakan periode dari **SQL final / `comparison_meta`**
       (bukan regex pertanyaan), dan menyembunyikan gema periode bila pertanyaan menyebut tahun
       tetapi SQL/meta tidak memastikannya.
     - Frontend: `hitungSmartInsights` menandai `semuaNilaiSama`/`semuaNilaiNol` (tidak
       mengklaim "Puncak Tertinggi" saat semua nilai identik) dan `trenDariNol` saat Δ% dari 0
       tak berhingga; kartu menampilkan label netral ("Baru", "Semua periode bernilai sama",
       "Tidak ada nilai tercatat") alih-alih angka menyesatkan.
     - Test: `backend/tests/test_vanna_engine.py` (+36 baris) + **runner frontend BARU**
       `node --test` (script `"test"` di `frontend/package.json`) dengan
       `frontend/tests/smartInsights.test.js` — **5 test**, tanpa dependency baru.
- **Ringkasan angka**:
  - Baseline test backend: **812 → 916 (+104 test regresi)** = +96 dari 9 temuan pertama
    (908) + 8 test dari 3 temuan uji manual (CRITICAL-3/HIGH-3/MEDIUM-3).
  - **10 file test backend baru**: `test_export_critical1_regression`,
    `test_train_critical2_regression`, `test_sql_visibility_high1`,
    `test_security_headers_high2`, `test_docs_csp`, `test_medium1_explain_leak`,
    `test_medium1b_chat_leak`, `test_medium1c_stream_leak`, `test_low5_tahun_berjalan`,
    `test_kuantitas_high3` (+ `test_vanna_engine.py` diperluas; 4 file test lama disesuaikan).
  - **Frontend test runner BARU** (0 dependency): `npm test` = `node --test "tests/**/*.test.js"`
    → `frontend/tests/smartInsights.test.js`, **5 test lulus**.
  - Temuan ditutup: **12 temuan = 3 CRITICAL + 3 HIGH + 4 MEDIUM + 2 LOW**
    (CRITICAL-1/2/3; HIGH-1/2/3; MEDIUM-1/1b/1c/3; LOW-5/6). HIGH-4 di-defer (keputusan owner).
  - Security header: **4/4** (`nosniff`, `X-Frame-Options`, `Referrer-Policy`,
    `Permissions-Policy`) + CSP global ketat + pengecualian `/docs`/`/redoc`/`/openapi.json`.
- **Temuan uji manual & future work (dicatat lengkap; sengaja tidak dikerjakan / butuh keputusan)**:
  - **HIGH-4 (BUTUH KEPUTUSAN OWNER — sengaja tidak disentuh)**: kolom `totalestimasibiaya`
    bernilai **0 di semua baris**; jangan "diperbaiki" tanpa keputusan. Sumber revenue yang
    benar = `srvt_faktur.grandtotal`.
  - **MEDIUM-2**: rate limiter masih in-memory per-proses (belum terdistribusi multi-worker) —
    sudah tercatat di backlog F6 (Redis Distributed Rate Limiter).
  - **MEDIUM-3b**: gema **cabang** masih dibaca dari regex pertanyaan (bukan dari SQL/meta) —
    sprint ini baru menegakkan gema *periode* dari SQL; gema cabang menyusul.
  - **MEDIUM-4**: gate CI ESLint `--max-warnings 99` (11 warning pre-existing; 0 error).
  - **LOW-1**: bundle frontend **1.192,15 kB** (gzip 335,04 kB) dalam satu chunk — perlu
    code-splitting / dynamic import.
  - **LOW-2**: migrasi nomor `016` hilang (penomoran bolong).
  - **LOW-3**: drift dokumentasi (AGENTS.md masih menyebut 558 test; aktual **916** backend).
  - **LOW-4**: panggilan API ganda per tab admin (N+1 / efek StrictMode di dev).
  - **LOW-7**: label JSX (`AssistantAnswerCard.jsx`) tidak ter-cover test karena belum ada
    vitest/DOM test harness — runner baru hanya menguji kontrak data `hitungSmartInsights`.
  - **`_format_ringkasan_otomatis` cabang `n == 1`** masih bisa mencetak "Rp 0" (guard jujur
    baru berlaku untuk jalur komparasi multi-baris).
  - **`_kolom_total_saudaranya` tidak dihapus** — sengaja ditinggalkan untuk menghindari
    refactor besar; pemilihan kolom moneter kini lewat `_rank_money_column`.
  - **Temuan sampingan**: tombol "Periksa Logika Kueri SQL Audit" tidak muncul — akar kandidat:
    `UserWorkspace.jsx` kehilangan field `sql` saat hidrasi riwayat (investigasi terpisah,
    BUKAN regresi HIGH-1).
  - **`dashboard.py:75`**: pola exception leak sama dengan MEDIUM-1 (di luar scope sprint ini).
  - **CSP memblokir `eval`** (browser warning): CSP global `default-src 'self'` tanpa
    `unsafe-eval` memicu warning pada library frontend yang memakai `eval`; perlu audit
    dependensi frontend sebelum produksi (dev masih aman, hanya warning).
  - **Provider AI XKiro rate limit 429** → UX issue: saat provider menolak/kuota habis, chat
    jatuh ke fallback greeting; perlu penanganan UX (retry/notifikasi provider) di fase lain.
  - **Kebijakan akses (butuh keputusan owner)**: role `user` masih dapat membaca tabel HR/gaji
    (dicatat sejak audit awal; kebijakan akses, bukan bug kode).
- **Hasil Verifikasi (dijalankan ulang & dikonfirmasi, 2026-09-22)**:
  - `pytest tests/ -q`: **916 passed in 57.37s** (0 gagal, +104 dari baseline 812).
  - `python -m compileall app`: exit code 0.
  - `npm test` (runner BARU `node --test`): **5 passed, 0 fail** (176 ms).
  - `npm run lint`: exit code 0 (**0 error**, 11 warning pre-existing ≤ `max-warnings 99`).
  - `npm run build`: exit code 0 (bundle `index-*.js` 1.192,15 kB / gzip 335,04 kB — lihat LOW-1).
  - Branch `fix/sprint-1-security`, HEAD final `9e0335c` (14 commit logis kode: `fd14656` … `9e0335c`).
  - Commit dokumentasi parsial sebelumnya: `eae49e7` dan `7f4567b` — digantikan section ini.

### 3bj. HIGH-5 (T-2 + T-3): Humanisasi Pesan Error Verifier + Prompt Contract SQL + Repair Hint Per-Gate (2026-09-22)

Temuan: user awam menerima jargon verifier 3 lapis (gate+reason+AST) dan LLM
mengulang konstruksi yang sudah ditolak verifier (REGEXP_LIKE/SIMILAR TO/HAVING),
sementara repair hanya 1x dengan hint terbatas.

**T-2 — humanisasi pesan 422 (user-facing):**
- `backend/app/routers/chat.py`: peta `_PETA_PESAN_VERIFIER` (gate + marker reason
  -> pesan awam + saran konkret) + fallback; `_detail_verifier_422` mengembalikan
  `message` (humanized) dan `debug_detail {gate, reason}`. Field lama `gate`/`reason`
  dipertahankan demi kompatibilitas klien. Dipakai di `/chat/query` (REST),
  `/chat/query-stream` (SSE), dan `/chat/export-excel`.
- `frontend/src/utils/errorChat.js` (BARU, murni tanpa React): `pesanErrorChat` kini
  merender `detail.message` humanized — TIDAK menyusun ulang dari gate/reason mentah;
  `debugVerifierChat` mengekstrak `debug_detail`.
- `frontend/src/components/User/UserWorkspace.jsx`: hapus salinan lokal `pesanErrorChat`,
  pakai util; pesan error menyimpan `debugDetail`; tombol "Detail Teknis"
  menampilkan/menyembunyikan JSON gate/reason (admin/dukungan) — user biasa tidak
  pernah melihat jargon mentah.

**T-3 — prompt contract + repair hint (backend):**
- `susun_prompt_vanna`: item "KONTRUKSI SQL YANG DILARANG" (regex `~ ~* !~`,
  REGEXP_LIKE, SIMILAR TO; HAVING, EXISTS, OFFSET, FOR UPDATE, WITH RECURSIVE;
  multi-statement) + "YANG DIIZINKAN" (ILIKE/LIKE/NOT ILIKE, COALESCE, FILTER,
  CASE WHEN) + filter wajib batal/retur. Panduan KM digeneralisasi ke SEMUA kelipatan
  (5.000/10.000/20.000/40.000/120.000; dengan/tanpa titik & akhiran K).
  Blok filter batal/retur bersifat role-aware (`tabel_diizinkan`) agar nama tabel
  terlarang tidak bocor ke prompt user ber-role (menjaga `test_role_wiring`).
- `_susun_hint_perbaikan` + `susun_prompt_perbaikan` (BARU, level modul): hint
  per-gate verifier — profil/RegexpLike->ILIKE, budget->RATAKAN CTE, whitelist->cek
  nama kolom, plus hint runtime lama.
- `_perbaiki_otomatis` dipanggil dalam loop `range(2)` (repair maks 2x, naik dari 1x)
  untuk jalur SqlGuardError maupun exception runtime.

**Test regresi:** `test_galat_verifier_422_pesan_humanized`,
`test_prompt_template_memuat_kontrak`, `test_repair_hint_per_gate`
(+ penyesuaian `test_export_critical1_regression` ke kontrak baru), dan
`frontend/tests/errorChat.test.js` (3 test).

**Hasil verifikasi (2026-09-22):**
- `pytest tests/ -q`: **929 passed** (0 gagal; 926 sebelum perubahan + 3 test baru).
- `python -m compileall app`: exit 0.
- `npm test`: **8 passed, 0 fail** (5 lama + 3 baru).
- `npm run lint`: exit 0 (0 error; 11 warning pre-existing; file ubahan 0 warning).
- `npm run build`: exit 0.

**Belum diuji / catatan:**
- Render JSX `UserWorkspace` tidak diuji lewat `node --test` (tidak ada vitest/JSX
  runner); yang diuji kontrak data pada `errorChat.js` — paritas catatan LOW-7.
  Pengujian visual tombol "Detail Teknis" masih manual.
- Hint repair tidak diuji lewat LLM nyata (hanya kontrak string prompt).
- HIGH-4 (`totalestimasibiaya`), T-4/T-5/T-6 tetap tidak disentuh.

### 3bk. MEDIUM-4 (T-13): Akar Refine Query (Previous SQL) + Transparency Modifikasi/Column Drift + Guard Eliptikal (2026-09-22, commit `782e78e`)

Temuan: permintaan lanjutan yang bergantung pada kueri sebelumnya ("diurutkan
berdasarkan tanggal", "tambahkan filter ...", "kecuali ...") diterjemahkan LLM
sebagai **kueri baru dari nol** — bukan modifikasi kueri turn sebelumnya — dan
gema periode mengklaim tahun batas atas eksklusif sebagai periode data.

**Root cause (level sedang):**
- **Item 1** — `ambil_riwayat_percakapan_terakhir` (vanna_engine.py) kini
  melampirkan `sql` (potong **500 char**) + `columns` (maks **24**) pada entri
  assistant. Sebelumnya riwayat hanya membawa ringkasan teks, sehingga SQL turn
  sebelumnya tidak pernah sampai ke prompt. Konstanta: `_SQL_PREV_PROMPT_MAX_CHAR`,
  `_SQL_PREV_MEMORY_MAX_CHAR`, `_KOLOM_PREV_MAX`.
- **Item 2** — `_blok_previous_query` (BARU) + placeholder `{previous_block}` di
  template `susun_prompt_vanna`: blok `=== PREVIOUS QUERY` berisi SQL + Columns +
  instruksi "kembalikan query sebelumnya dengan HANYA perubahan yang diminta;
  JANGAN buat query baru dari nol". Hanya **turn terakhir yang ber-SQL** yang
  dipakai (turn lebih tua diabaikan agar prompt tidak membengkak).

**Transparency (level kecil):**
- **Item 3** — `modifikasi_diterapkan: [str]` di `konteks_presentasi`. Deteksi
  deterministik tanpa LLM: `_beda_kueri_sebelumnya` + `_klausa_sql`
  (`_POLA_ORDER_BY`/`_POLA_LIMIT`/`_POLA_WHERE`/`_kondisi_where`/`_arah_urut`)
  membandingkan ORDER BY (arah ASC/DESC), LIMIT, dan kondisi WHERE
  ditambah/dihapus. **Tanpa perubahan → field tidak dikirim** (UI senyap, anti
  klaim palsu).
- **Item 4** — `kolom_berubah: {hilang, baru, peringatan}` = disclosure column
  drift; warning hanya bila ada kolom **hilang**. Hanya dihitung bila
  `conversation_id` + `columns` diberikan (jalur data utama); jalur `memory`
  replay & multi-tab sengaja tidak dihitung demi tetap 0-token.
- **Item 5** — `_periode_dari_sql(sql, pertanyaan)` + `_tahun_batas_atas_eksklusif`:
  pola setahun penuh `tanggal >= '2025-01-01' AND tanggal < '2026-01-01'` kini
  menggemakan **"2025"**, bukan "2025, 2026". Hanya operator `<` yang eksklusif
  (`<=` tidak cocok karena `=` memutus `\s*'`), dan tahun batas atas dipertahankan
  bila user menyebutnya eksplisit ("sampai sebelum 2026").
  **Pelajaran**: percobaan pertama membuang seluruh literal string SQL sebelum
  ekstraksi tahun — itu ikut menghapus periode sah `tanggal >= '2025-01-01'`
  sehingga gema jadi "cabang semua" (lebih buruk dari bug asli). Test menangkapnya;
  helper tersebut dihapus, tahun dibaca dari SQL apa adanya.
- **Item 6** — `_is_permintaan_modifikasi_eliptikal` (BARU) menambah guard pada
  `is_elliptical` di jalur simpan sql_memory: pertanyaan yang **diawali kata aksi
  tanpa kata domain** ("diurutkan", "tambahkan filter", "kecuali", "batasi")
  → `is_elliptical=True` → **tidak** disimpan ke sql_memory global (cegah bocor
  lintas sesi/user sebagai pertanyaan mandiri tak bermakna). Guard hanya aktif
  bila `inherited_topic` ada **dan** tak ada kata domain, sehingga
  "batasi 10 baris penjualan mobil 2025" tetap boleh masuk memori.

**Frontend:** `frontend/src/utils/konteksPresentasi.js` (BARU, murni tanpa JSX) +
render di `<KonteksPresentasi>` `AssistantAnswerCard.jsx` (ikon `ArrowUpDown`
existing, token tema existing, 0 dependency baru). Util dipisah mengikuti pola
`filterBatalRetur.js` agar bisa diuji `node --test` (JSX tidak bisa diimpor).

**Test regresi (+6 backend, +7 frontend):** `test_refine_query_pakai_previous_sql`,
`test_previous_query_dipotong_500_char_dan_tanpa_sql_tidak_disisipkan`,
`test_echo_modifikasi_order_by`, `test_disclosure_column_drift`,
`test_gema_filter_tidak_sebut_batas_atas`, `test_is_elliptical_modifikasi_skip_memory`;
`frontend/tests/konteksPresentasi.test.js`.

**Hasil verifikasi (2026-09-22):**
- `pytest tests/ -q`: **969 passed** (0 gagal; 963 sebelum + 6 test baru).
- `python -m compileall app`: exit 0.
- `npm test`: **20 passed, 0 fail** (13 lama + 7 baru).
- `npm run lint`: 0 error; 11 warning pre-existing (file ubahan 0 warning).
- `npm run build`: exit 0.

**Belum diuji / future work (PENTING):**
- **Eval LLM nyata untuk refine query — BELUM DIJALANKAN** (tidak ada provider/
  API key di sesi ini). Assertion yang ada membuktikan **isi prompt** benar
  (blok `PREVIOUS QUERY` + SQL turn sebelumnya + instruksi refine), BUKAN bahwa
  model mematuhinya. **KEPUTUSAN OWNER (2026-09-22): DITERIMA** — guard
  "ABAIKAN blok ini jika permintaannya berbeda/baru" dinilai tepat; owner
  memverifikasi manual via UI. Wajib ditindaklanjuti dengan eval nyata.
- **Panjang prompt**: template dasar `susun_prompt_vanna` **sudah 3.518 char
  SEBELUM fase ini** (guidelines statis 1–5 + larangan SQL + filter batal/retur);
  blok `PREVIOUS QUERY` menambah **550 char** → total **~4.068 char** (terburuk
  4.298). **KEPUTUSAN OWNER (2026-09-22): BIARKAN** — pre-existing, bukan regresi
  dari fase ini; dicatat sebagai future work (bukan dipangkas sekarang).
- Render JSX `KonteksPresentasi` tidak diuji lewat `node --test` (tanpa vitest);
  paritas catatan LOW-7 — pengujian visual masih manual.
- Item 5 diuji pada cabang parametrik (`_periode_dari_sql`) dengan unit test,
  belum terhadap DB nyata/kueri LLM nyata.
- Efek samping guard Item 6: pertanyaan lanjutan tanpa kata domain (mis.
  "tampilkan hanya 5 teratas") tidak lagi di-replay dari memory → 1 panggilan LLM
  tambahan (konservatif, sesuai tujuan guard).
- Jalur multi-tab (fanout) & replay `memory` tidak menghitung Item 3/4 (sengaja).
- `docs/PROGRES-IMPLEMENTASI.md` (section ini) adalah commit terpisah di luar
  3 file yang dibatasi; T-4/T-5/T-6b tidak tersentuh (definisinya kini ada di §6 butir 7–9, lihat §3bl).

### 3bl. Ringkasan Final T-13 / MEDIUM-4 — Keputusan Owner & Status Penutupan (2026-09-22)

**Status: T-13 DITERIMA & DITUTUP.** Commit fix: **`782e78e`**; catatan sesi:
`2626d9d` (§3bk) + commit dokumen ini (§3bl). Tidak ada perubahan kode setelah
verifikasi owner (`git diff` kosong).

**Verifikasi yang dikonfirmasi owner:**
- `git diff` setelah commit: **kosong** (tidak ada sisa perubahan tak ter-commit).
- Commit `782e78e` tercatat di `fix/sprint-1-security`.
- `npm test`: **20 passed**; `pytest`: **969 passed**; lint 0 error; build exit 0.

**3 keputusan owner (final):**
1. **Prompt >2000 char → BIARKAN.** Template dasar 3.518 char sudah ada sebelum
   fase ini (pre-existing), jadi bukan regresi dari Item 1+2. Dicatat sebagai
   future work (audit & rampingkan prompt), bukan dikerjakan sekarang.
2. **Item 1+2 belum diuji LLM nyata → TERIMA.** Guard "ABAIKAN blok ini jika
   permintaannya berbeda/baru" dinilai tepat. Owner memverifikasi manual via UI.
   Future work: **"eval LLM nyata refine query"**.
3. **5 file → TERIMA.** Util murni `frontend/src/utils/konteksPresentasi.js`
   memang diperlukan agar `node --test` bisa menguji kontrak data (JSX tidak bisa
   diimpor test runner Node).

**Catatan provenance (jujur, jangan dihapus):** **T-4, T-5, dan item baru (eks T-6b)
direkonstruksi dari laporan sesi uji manual (chat) pemilik proyek pada 2026-09-23** —
catatan aslinya (uji ketahanan prompt, sesi TST_02) **tidak tersimpan sebagai file di repo**,
sehingga isinya adalah **klaim pemilik proyek, bukan hasil audit independen**. Nomor baris
kode pada definisi di §6 **diverifikasi ulang terhadap HEAD `2ad7c7a`**, bukan disalin dari
catatan sesi (dua nomor baris di catatan asli sudah bergeser — lihat §6 butir 7).
**T-7…T-12 tetap tanpa definisi** dan **ditutup sebagai "tidak dapat direproduksi"**
(§6 butir 10) — jangan digabung ke dalam klaim "sudah terdefinisi".

**Future work yang di-defer dari fase ini (jangan diklaim selesai):**
- **Eval LLM nyata refine query** — buktikan model mematuhi blok `PREVIOUS QUERY`
  (memodifikasi kueri, bukan membuat kueri baru) pada provider nyata.
- **Audit & rampingkan panjang prompt `susun_prompt_vanna`** (3.518 char template
  dasar + 550 char blok `PREVIOUS QUERY`).
- **T-4, T-5, T-6b** — dipindahkan ke future work atas keputusan owner (fase ini
  HANYA menyentuh T-13/MEDIUM-4; ketiganya tidak tersentuh di commit `782e78e`).
  Ketiganya kini **SUDAH TERDEFINISI** (rekonstruksi 2026-09-23 dari catatan sesi uji
  manual pemilik proyek — lihat §6 butir 7–9). Yang masih tanpa definisi: **T-7…T-12**
  → ditutup sebagai "tidak dapat direproduksi" (§6 butir 10).


### 3bm. Reseed KB Vektor — Hapus 9 Baris Basi `SUM(totalestimasibiaya)` (2026-09-24)

**Konteks.** Fix thesaurus (`370238f`) + `vanna_engine` (`e5ddf3d`) sudah mengganti rumus omzet
servis dari kolom mati `srvt_wo.totalestimasibiaya` → `srvt_faktur.grandtotal`, **tetapi KB vektor
LIVE masih menyimpan 9 baris basi**. Akibatnya pertanyaan **"rincian transaksi servis 2025"**
(satu tahun) tetap dijawab **Rp 0** karena LLM meniru contoh SQL basi dari KB.

**Yang dikerjakan (data KB saja — tidak ada perubahan kode aplikasi).**
1. **Backup read-only** 9 baris → `backend/backups/backup_kb_basi.json` (folder ter-gitignore,
   3 baris `global_knowledge_base` + 6 baris `tenant_vector_kb` lengkap dengan embedding, 35.670 byte).
2. **Hapus 9 baris**: `global_knowledge_base` 9631, 9633, 9642 (`DELETE 3`) dan `tenant_vector_kb`
   2416, 2418, 2477 (salinan `sql_example`) + 2506, 2507, 2512 (`domain_thesaurus` lama) (`DELETE 6`).
3. **Re-injeksi thesaurus versi fix** lewat `injeksi_thesaurus_ke_pgvector`
   (`app/services/vanna_pgvector.py` — fungsi produksi yang sama dipanggil
   `POST /admin/vanna/sync-thesaurus`): **9 aturan**, ID baru **2518–2526**; 3 di antaranya
   mewajibkan `SUM(srvt_faktur.grandtotal)` dan **0** yang masih menyebut kolom estimasi biaya.
4. **Migration `019_reseed_kb_vector_basi.sql`** (+ `_rollback.sql`) agar reseed reproducible di
   lingkungan lain (`WHERE id IN (...)` → idempotent). Sudah ter-apply dan terekam di
   `_migrations`; `init_db.py` dijalankan **2x** → run kedua = no-op (idempotent terbukti).

**Bukti.**
- **Baseline DB tenant** (TST_01 = `backup_demo_otobitzcloud`): `SUM(srvt_wo.totalestimasibiaya)`
  tahun 2025 = **0**, sedangkan `SUM(srvt_faktur.grandtotal)` (JOIN `srvt_wo`, non-batal) =
  **14.650.498.858** dari 13.313 WO.
- **Retriever** `cari_konteks_pgvector("rincian transaksi servis 2025")` = 6.745 char, memuat
  instruksi `grandtotal` **dan** larangan kolom estimasi; **0** baris `sql_example` /
  `domain_thesaurus` yang masih memuat `totalestimasibiaya`.
- **E2E `tester01`** (login → `POST /chat/query`, branch `TST_01`):
  - `"rincian transaksi servis 2025"` → `source=vanna`, `confidence=A`, 100 baris; SQL ter-audit
    (via `sql_memory` id 309) memakai `f.grandtotal AS omzet_servis` dengan
    `LEFT JOIN srvt_faktur f ON f.nomor_wo = w.nomor AND NOT COALESCE(f.batal, false)`;
    omzet per baris **non-nol** (mis. 576.409 · 183.483) — bukan lagi nol.
  - `"Berapa total omzet servis tahun 2025?"` → 1 baris **14.650.498.858**, ringkasan
    *"Ditemukan 1 baris hasil (total_omzet_servis: Rp 14,65 Miliar)"* = sesuai ekspektasi ~14,65 M.

**SENGAJA tidak disentuh.**
- 5 baris `global_knowledge_base` kind `text` (564, 570, 1025, 1291, 9649) + salinan DDL-nya di
  `tenant_vector_kb` (565, 571, 1026, 1292, 2484) yang menyebut `totalestimasibiaya`: empat di
  antaranya **daftar kolom DDL** (kolomnya memang ada di skema tenant) dan satu (9649) justru
  **melarang** pemakaiannya sebagai omzet — jadi bukan SQL basi.
- Semua file kode aplikasi.

**Sisa kerja (temuan baru — butuh keputusan owner).** Konstanta `GOLDEN_TEMPLATES` di
`backend/seed_kb_3s.py` (dipakai `seed_global_kb` + `vectorize_golden_templates`) dan
`backend/inspect_kb.py` **masih memuat `SUM(totalestimasibiaya)`**. Selama belum diperbaiki,
menjalankan `seed_kb_3s.py` akan **menanam ulang** 3 contoh basi dengan ID baru — peringatan ini
sudah ditulis di header migration 019. Perbaikannya = perubahan kode, di luar lingkup fase ini.
→ **SUDAH DIPERBAIKI di commit `31c6053`** (§3bn). Sisa bahaya lain: konstanta
`TENANT_KB_TST_01` masih basi (12 tabel vs 19 tabel live) — lihat §3bn "sisa kerja baru".

**Efek samping terduga.** Dua entri `sql_memory` status `pending` (id 309, 310) terbentuk dari uji
E2E — perilaku normal pipeline (menunggu konfirmasi "Jawaban benar" user), bukan residu.
→ **DIHAPUS 2026-09-24** sebagai residu uji E2E (backup + bukti lengkap: §3bn).


### 3bn. Cleanup Sisa Bug Thesaurus — Fix `seed_kb_3s.py` + `inspect_kb.py` & Hapus 2 Entri `sql_memory` E2E (2026-09-24)

**Konteks.** Tindak lanjut §3bm: konstanta `GOLDEN_TEMPLATES` (`backend/seed_kb_3s.py`) dan
`backend/inspect_kb.py` masih memuat rumus kolom mati `SUM(totalestimasibiaya)`, sehingga
menjalankan seed akan **menanam ulang** contoh basi. Commit kode: **`31c6053`**.

**1. Kode — rumus omzet servis disamakan dengan kanal produksi (`31c6053`).**
- 4 kemunculan diperbaiki: `GOLDEN_TEMPLATES` #1 (komparasi performa tahunan) & #3 (unit entry +
  pendapatan servis bulanan) → `COALESCE(SUM(f.grandtotal), 0)` dengan
  `FROM srvt_faktur f JOIN srvt_wo w ON f.nomor_wo = w.nomor` (komparasi; sama dengan
  `susun_kueri_komparasi_deterministik`) / `LEFT JOIN` (tren bulanan, agar unit entry tetap
  menghitung SELURUH WO sah); unit entry = `COUNT(DISTINCT w.nomor)`; `tables` metadata ikut
  menambahkan `srvt_faktur`. Catatan kolom `srvt_wo.totalestimasibiaya` (TENANT_KB) dan glossary
  "omzet jasa servis" kini **melarang** kolom mati + menunjuk rumus kanonik (pola sama dengan
  `global_knowledge_base` 9649 di §3bm: menyebut kolomnya untuk **melarang**, bukan memakainya).
  Alias `total_estimasi_biaya` → `total_pendapatan_servis` (alias lama tidak dikenali
  `result_normalizer` sebagai kolom moneter).
- `inspect_kb.py` Q1/Q3 disamakan agar smoke-test mencerminkan kueri KB.
- **Bonus 1 (bug pre-existing, ditemukan saat uji):** Q1 `inspect_kb.py` di HEAD kehilangan klausa
  `SELECT tahun,` → **selalu** `[FAILED] syntax error at or near "COALESCE"`. Diperbaiki.
- **Bonus 2 (peringatan, bukan perubahan perilaku):** docstring `seed_kb_3s.py` diberi PERINGATAN —
  `update_tenant_kb_tst01()` **menimpa** `tenants.knowledge_base` TST_01 dengan `TENANT_KB_TST_01`
  yang sudah basi: file **12 tabel / 44 catatan kolom** vs live **19 tabel / 50 catatan kolom**
  (live memuat `srvt_faktur`, `srvm_parts`, `glbm_bank`, `untt_pesananaccessories`, dll).
  Menjalankan skrip ini hari ini akan **menghapus `srvt_faktur` dari allowlist live** → merusak
  fix omzet servis §3bm.

**Bukti (semua read-only terhadap DB tenant kecuali bagian 2).**
- `python -m compileall seed_kb_3s.py inspect_kb.py` → exit **0**.
- **8/8 kueri `GOLDEN_TEMPLATES`** dieksekusi read-only ke DB tenant TST_01 (`EXPLAIN` + fetch)
  lewat harness sementara: semua **OK** dengan nilai non-nol (komparasi 2026 `omzet_servis_bengkel`
  = 23.009.002; tren bulanan 2026-08 `total_pendapatan_servis` = 2.796.145). `grep
  totalestimasibiaya` di SQL template = **0**.
- **Before/after 2025** (TST_01): `SUM(srvt_wo.totalestimasibiaya)` = **0** vs
  `SUM(srvt_faktur.grandtotal)` (JOIN, non-batal) = **14.650.498.858** — identik dengan baseline §3bm.
- `python inspect_kb.py` → **8/8 SUCCESS** (Q1 sebelumnya `[FAILED]`).
- `seed_kb_3s.py --dry-run` **tidak tersedia** (tidak ada `argparse`/dry-run di skrip) → skrip
  **TIDAK dijalankan** (akan menulis KB); validasi digantikan harness read-only di atas.
- `pytest tests/ -q` → **983 passed**, exit 0.

**2. Data — 2 entri `sql_memory` pending residu uji E2E dihapus.**
- `DELETE FROM sql_memory WHERE id IN (309, 310)` → `DELETE 2`; total baris 270 → **268**;
  sisa `WHERE id IN (309,310)` = **0**.
- Dasar penetapan "dari uji E2E": §3bm menyatakannya eksplisit + `tenant_id = 3` (= `TST_01`,
  cabang akun uji `tester01`) + timestamp 2026-09-24 06:27/06:28 (jendela E2E sesi `dcfaf7c`) +
  pertanyaannya persis prompt verifikasi bug §3bm.
- Backup read-only 2 baris (SQL penuh, status, plan) → `backend/backups/backup_sql_memory_e2e_309_310.json`
  (1.672 byte; folder ter-gitignore, sama seperti `backup_kb_basi.json` §3bm) — **bisa dipulihkan**.

**Sisa kerja baru §3bn → DITUTUP 2026-09-24, commit `da5bbcf` "fix(seed): pisahkan KB tenant ke script terpisah + fail-closed guard".**
Keputusan owner: **OPSI C** (seed tidak boleh punya kuasa tulis ke KB tenant), bukan (a) samakan
konstanta dengan live dan bukan (b) ubah jadi *merge*.
- `TENANT_KB_TST_01` **dan** `update_tenant_kb_tst01()` **DIHAPUS** dari `backend/seed_kb_3s.py`
  (32 insertions / 210 deletions). `main()` kini hanya: (1) `global_knowledge_base`,
  (2) vektor Golden Templates, (3) vektor thesaurus — **nol SQL ke tabel `tenants`**.
  Docstring skrip menjelaskan lingkup + alasan (jangan dihidupkan lagi).
- KB tenant punya **dua** jalur tulis yang sah: admin panel
  `PUT /admin/tenants/{branch}/knowledge-base` (validator `validate_kb` + `admin_audit`) dan alur
  promosi KB (`contoh_tanya`). **Bootstrap tenant baru** (KB masih kosong) lewat skrip baru
  `backend/scripts/apply_kb_tenant.py` yang **fail-closed**: KB live kosong -> tulis; identik
  snapshot -> refresh idempoten; **berisi tetapi beda dari snapshot -> SKIP + log ERROR (exit 1)**
  sehingga edit admin tidak pernah hilang. Dry-run default; menulis butuh `--confirm`; re-snapshot
  lewat `--dump` (read-only).
- Snapshot yang dibawa skrip itu = KB live TST_01 apa adanya (19 tabel, 50 catatan kolom);
  dibuktikan identik secara kanonik (16 hex pertama sha256 JSONB kanonik: `961b75a323816037`)
  dan **lolos `validate_kb`**.
- **Snapshot per cabang (desain multi-tenant).** `SNAPSHOT_PER_BRANCH: {branch_code: snapshot}`
  sengaja berbentuk peta, dan CLI sudah punya `--branch` (wajib) sejak commit ini — jadi
  menambah cabang baru **tidak** memerlukan perubahan logika apa pun, cukup satu konstanta data.
  Cabang kedua **`TST_02`** baru ditambahkan 2026-09-24 — lihat **§3bp**.
- Catatan temuan tambahan (alasan OPSI C, bukan sekadar 7 tabel hilang): konstanta lama juga
  membuat `contoh_tanya` berbentuk `list[str]`, bentuk yang **ditolak `validate_kb` (8 error)** —
  jadi menjalankan seed dulu bukan hanya menghapus `srvt_faktur`, tetapi juga membuat alur promosi
  KB TST_01 (`promosi.py` menambah `{"tanya": ...}` lalu memvalidasi) **selalu gagal 422**.
- **Yang hilang bersama konstanta:** teks koreksi `31c6053` (`srvt_wo.totalestimasibiaya` =
  kolom mati + glossary omzet servis kanonik) tidak lagi ada di `seed_kb_3s.py`. Teks itu tetap
  hidup di `automotive_thesaurus.py` (jalur produksi yang benar-benar dipanggil chat) dan di
  riwayat git; snapshot sengaja **menyalin KB live apa adanya** (masih teks lama) — kalau snapshot
  "diperbaiki" manual, guard fail-closed akan selalu menganggap live != snapshot dan menolak menulis.
- Bukti: baseline `pytest tests/ -q` = **983 passed** (exit 0) sebelum perubahan; sesudah =
  **993 passed** (exit 0, +10 test baru di `tests/test_seed_kb_tenant_isolation.py`).
  `python -m compileall seed_kb_3s.py scripts/apply_kb_tenant.py tests/test_seed_kb_tenant_isolation.py`
  = exit **0**. `seed_kb_3s.py` **TIDAK dijalankan** (dan `apply_kb_tenant.py` juga tidak).
  `tenants.updated_at` TST_01 tetap `2026-09-11` — KB live tidak tersentuh.

**Sisa kerja (data, di luar lingkup commit kode `da5bbcf`).**
- ~~Catatan kolom & glossary **di KB live TST_01** masih memuat teks lama (`"Nilai total estimasi
  biaya servis / faktur WO bengkel"`, glossary `... atau SUM(srvt_wo.totalestimasibiaya)`).
  Perbaikannya = perubahan **data** lewat admin panel (validasi + audit), bukan seed script.~~
  ✅ **SELESAI 2026-09-24 — lihat §3bo.** Cleanup teks di `tenants.knowledge_base` TST_01
  (tepat 2 path: `$.glossary[2].arti` + `$.catatan_kolom["srvt_wo.totalestimasibiaya"]`) lewat
  **OPSI A — SQL `jsonb_set`** ber-guard fail-closed (bukan admin panel), backup dulu ke
  `backend/backups/kb_tst01_backup_20260924.json`; E2E omzet servis 2025 = **Rp 14.650.498.858**.
- Nomor baris `vanna_engine.py` di §3bl/§6 (2599, 4547, 5267–5268) sudah bergeser setelah
  `370238f`/`e5ddf3d`/`dcfaf7c`: kini **2617**, **4578**, **5299** (klaim substantifnya tetap valid).


### 3bo. Cleanup Teks Lama KB Live TST_01 — `SUM(srvt_wo.totalestimasibiaya)` → `SUM(srvt_faktur.grandtotal)` (2026-09-24)

**Konteks.** Menutup butir **"Sisa kerja (data, di luar lingkup commit kode `da5bbcf`)"** di §3bn:
`tenants.knowledge_base` cabang **TST_01** (KB tenant **live**) masih memuat teks lama yang
menyebut kolom mati `srvt_wo.totalestimasibiaya` sebagai sumber omzet servis. Kode (`370238f`,
`e5ddf3d`), KB global (2.447 item), dan `tenant_vector_kb` (9 aturan thesaurus) sudah bersih —
**hanya KB live tenant** yang tertinggal. Perubahan ini **100% data**: **nol perubahan kode**.

**1. Lokasi teks lama — tepat 2 path JSON di `tenants.knowledge_base` TST_01.**

| Path JSON | Nilai lama |
|---|---|
| `$.glossary[2].arti` (istilah `omzet jasa servis`) | `Total pendapatan jasa servis bengkel: SUM(srvt_wodetail.jasa) atau SUM(srvt_wo.totalestimasibiaya)` |
| `$.catatan_kolom["srvt_wo.totalestimasibiaya"]` | `Nilai total estimasi biaya servis / faktur WO bengkel` |

Ditemukan lewat `jsonb_path_query(knowledge_base, '$.** ? (@ like_regex "totalestimasibiaya" flag "i")')`
(mengembalikan **1** baris) **plus** penelusuran kunci `catatan_kolom`: nilai catatannya tidak
memuat literal nama kolom, tetapi **kuncinya** ya — jadi `like_regex` saja tidak cukup.
Kemunculan `totalestimasibiaya` di KB global/vector (masing-masing 5) adalah **listing kolom
fisik** (`Table srvt_wo columns: ...`) dan 1 catatan yang memang **melarang** pemakaiannya
(`id` 9649 / 2484) — **sah, tidak disentuh**.

**2. Diff teks (before → after).**
- `$.glossary[2].arti`
  - **before:** `Total pendapatan jasa servis bengkel: SUM(srvt_wodetail.jasa) atau SUM(srvt_wo.totalestimasibiaya)`
  - **after:** `Total omzet/pendapatan servis bengkel (nilai faktur servis): SUM(srvt_faktur.grandtotal) dari tabel srvt_faktur dengan filter NOT COALESCE(srvt_faktur.batal, false), dihubungkan ke work order melalui srvt_faktur.nomor_wo = srvt_wo.nomor. DILARANG memakai kolom srvt_wo.totalestimasibiaya (kolom mati, seluruh baris bernilai 0) sebagai omzet servis.`
- `$.catatan_kolom["srvt_wo.totalestimasibiaya"]`
  - **before:** `Nilai total estimasi biaya servis / faktur WO bengkel`
  - **after:** `KOLOM MATI: selalu 0 di seluruh baris database ini - DILARANG dipakai sebagai omzet/pendapatan servis. Omzet servis memakai SUM(srvt_faktur.grandtotal) dari tabel srvt_faktur (filter NOT COALESCE(srvt_faktur.batal, false), relasi srvt_faktur.nomor_wo = srvt_wo.nomor).`

Keduanya memakai rumus kanonik yang **sama dengan jalur produksi** (`automotive_thesaurus.py`
`370238f` + `vanna_engine.py` `e5ddf3d`): `SUM(srvt_faktur.grandtotal)` + filter
`NOT COALESCE(srvt_faktur.batal, false)` + relasi `srvt_faktur.nomor_wo = srvt_wo.nomor`, dan
menegaskan larangan kolom estimasi biaya. Alternatif `SUM(srvt_wodetail.jasa)` **dihapus** dari
glossary omzet agar tidak ada dua angka berbeda untuk pertanyaan yang sama: terukur pada TST_01
2025 → grandtotal = **14.650.498.858**, jasa = **2.487.543.750**. Definisi sistem yang mengikat
memang grandtotal sejak §3bm (angka verifikasi bug = grandtotal).

**3. Metode — OPSI A (SQL `jsonb_set`, guard fail-closed), bukan admin panel.**
- `UPDATE tenants SET knowledge_base = jsonb_set(jsonb_set(kb, '{glossary,2,arti}', ...), '{catatan_kolom,srvt_wo.totalestimasibiaya}', ...)` — **hanya dua path** yang disentuh, **parameterized** (`$1..$7`).
- **Guard fail-closed di `WHERE`**: `knowledge_base->'glossary'->2->>'arti' = <teks lama>` **AND** `knowledge_base->'catatan_kolom'->>'srvt_wo.totalestimasibiaya' = <teks lama>`. Bila KB live berubah sejak backup → **0 baris** ter-update + `exit 3`, tidak menulis apa pun. Diuji dua kali: dry-run dulu (exit 0, tanpa tulis), baru `--confirm`.
- **Backup sebelum UPDATE**: `backend/backups/kb_tst01_backup_20260924.json` (8.978 byte; JSONB utuh + metadata `branch_code`/`backed_up_at`/`source`/`table`; folder `backend/backups/` **ter-gitignore** ⇒ **bisa dipulihkan**).
- **Catatan audit:** karena lewat SQL langsung (OPSI A), perubahan ini **tidak** meninggalkan baris `admin_audit` (jalur `PUT /admin/.../knowledge-base` yang ber-audit tidak dipakai). Jejaknya = commit dokumen ini + file backup + `tenants.updated_at`.
- **Batasan dipatuhi:** **hanya** `tenants.knowledge_base` TST_01. `global_knowledge_base`, `tenant_vector_kb`, dan database tenant **tidak disentuh** (diverifikasi pasca-fix: 5 + 5 kemunculan tetap sama, semuanya listing kolom/larangan). Branch `feat/vanna-poc` tidak disentuh.

**4. Verifikasi (semua bukti nyata).**
- **Diff backup vs live: tepat 2 path berubah**, struktur identik — `kunci_top` sama, `glossary` 8, `catatan_kolom` 50, `tabel_diizinkan` 19, `relasi_tabel` 11, `contoh_tanya` 8 (tidak ada bagian lain yang bergeser).
- `jsonb_path_query` kini mengembalikan **1 baris** = teks **larangan** ("DILARANG memakai kolom srvt_wo.totalestimasibiaya ..."), bukan lagi teks yang memakainya sebagai omzet.
- **Fragmen prompt nyata** (`muat_kb_gabungan` → `teks_glosarium_untuk_prompt`, pertanyaan "berapa total omzet servis 2025"): memuat `SUM(srvt_faktur.grandtotal)` = **True**; memuat larangan = **True**; masih menawarkan `SUM(srvt_wodetail.jasa)` sebagai omzet = **False**. Relevan karena header prompt berbunyi "GLOSARIUM OPERASIONAL DEALER (definisi resmi, wajib dipakai)" dan glosarium tenant ≤ 12 entri ⇒ **semua** entri **selalu** ikut — jadi teks lama dulu benar-benar sampai ke LLM.
- **E2E** (`tester01`/`tester123` → `POST /chat/query`, "berapa total omzet servis 2025", branch `TST_01`): status **200**, `source=vanna`, `confidence=A`, `rows=[[14650498858]]`, ringkasan "total_omzet_servis: Rp 14,65 Miliar" = **Rp 14.650.498.858** (bukan Rp 0). Audit `audit_logs` **id 4089** mencatat SQL `SELECT COALESCE(SUM(f.grandtotal), 0) ... FROM srvt_faktur f WHERE NOT COALESCE(f.batal, false) AND f.tanggal >= '2025-01-01' ...`, **tanpa** `totalestimasibiaya`.

**5. Catatan jujur — apa yang (tidak) dibuktikan.**
- Kolom mati terkonfirmasi ulang: `SUM(srvt_wo.totalestimasibiaya)` 2025 = **0**; `srvt_wo` **138.738 baris, 0** di antaranya non-nol. Baseline grandtotal 2025 = **14.650.498.858** (identik §3bm/§3bn).
- **Teks lama ini bukan penyebab aktif Rp 0 pada saat E2E ini dijalankan.** Audit `audit_logs` **id 4002** (2026-09-24 06:28 UTC, **sebelum** cleanup ini) sudah memakai `SUM(srvt_faktur.grandtotal)` dan sudah benar; penyebab historis Rp 0 adalah jalur deterministik/builder yang sudah diperbaiki `370238f`/`e5ddf3d`. 48 audit historis memakai `totalestimasibiaya` (terakhir **2026-09-23**, id 3778 & 3451 — contoh `SUM(totalestimasibiaya) AS total_biaya_servis`), dan sejak 2026-09-24 kemunculan barunya **0**.
- **Nilai cleanup ini = menghapus kontradiksi laten.** Teks lama masuk ke prompt sebagai "definisi resmi, wajib dipakai" sementara builder deterministik memakai grandtotal; pada phrasa lain (mis. "pendapatan jasa servis bengkel") dan pada jalur planner Tier 1 yang membaca `catatan_kolom`, teks itu masih bisa menyeret LLM ke kolom mati. Klaim "penyebab Rp 0" untuk kasus ini **tidak** diklaim berlebihan di sini.

**6. Efek samping yang disengaja: snapshot bootstrap kini basi (perilaku fail-closed bekerja).**
`backend/scripts/apply_kb_tenant.py` (snapshot `SNAPSHOT_TST_01`, §3bn) menyimpan KB live **apa
adanya**. Sesudah cleanup ini live ≠ snapshot, sehingga dry-run sekarang **FAIL-CLOSED (exit 1)**:
"KB live BERBEDA dari snapshot ... PENULISAN DIBATALKAN agar edit itu tidak hilang". Ini
**perilaku yang diinginkan** (edit admin/KB tidak boleh hilang), **bukan regresi**. Konsekuensi
praktis: refresh TST_01 lewat skrip itu tidak lagi menulis tanpa `--dump` re-snapshot lebih dulu.
Snapshot **sengaja tidak** ikut diubah di commit ini (di luar lingkup "hanya KB live TST_01").

**Yang tidak dilakukan (sengaja).**
- Tidak menambah migration/script baru untuk cleanup ini (sesuai brief: cukup SQL + catat di PROGRES). Bila perlu replay di environment lain, jalur sahnya = `PUT /admin/tenants/{branch}/knowledge-base` (validator `validate_kb` + `admin_audit`) atau re-snapshot `apply_kb_tenant.py`.
- Tidak menyentuh kode aplikasi, frontend, DB tenant, `global_knowledge_base`, `tenant_vector_kb`, maupun branch `feat/vanna-poc`.


### 3bp. Snapshot Cabang Kedua `SNAPSHOT_TST_02` di `apply_kb_tenant.py` (2026-09-24)

**Konteks.** `backend/scripts/apply_kb_tenant.py` (§3bn) hanya membawa `SNAPSHOT_TST_01`.
Akibatnya **bootstrap tenant baru dari skrip hanya bisa untuk TST_01**: menyiapkan TST_02 dari
nol akan berhenti di `STATUS_TANPA_SNAPSHOT` (exit 2) — jalurnya cuma admin panel. Fase ini
melengkapi data itu. Branch kerja **`master`** (HEAD `c0d4563`); `feat/vanna-poc` tidak disentuh.

**1. KB live TST_02 (read-only, `SELECT knowledge_base FROM tenants WHERE branch_code='TST_02'`).**

| Bagian | TST_01 | TST_02 |
|---|---|---|
| `tabel_diizinkan` | 19 | **19** |
| `catatan_kolom` | 50 | **50** |
| `relasi_tabel` | 11 | **11** |
| `glossary` | 8 | **9** |
| `contoh_tanya` | 8 | **8** |
| `tabel_dilarang` / `kolom_dikecualikan` / `nilai_map` | kosong | kosong |
| `updated_at` | 2026-09-24 07:53 | 2026-09-15 09:23 |

KB TST_02 **ada dan tidak kosong** (`kb_len` 7.617 byte) dan **lolos `validate_kb` (0 error)** —
jadi bukan kasus "KB kosong / beda signifikan" yang di-brief-kan untuk STOP.

**2. Diff terhadap TST_01 — bedanya HANYA dua hal (bukan struktural).**
Dibandingkan program ke program (`kanonik()` atas snapshot vs JSONB live), bukan dibaca manual:
- **Urutan `tabel_diizinkan` berbeda** — himpunan **tetap identik 19 tabel** (`set(a) == set(b)` = True);
  satu blok bergeser: `glbm_customer` pindah dari indeks **5 → 9** (TST_02:
  `... untm_tipe, untm_model, srvt_wo, srvt_wodetail, srvt_stockparts, glbm_customer, glbm_cabang ...`).
- **Satu entri `glossary` tambahan** (TST_02 saja, di akhir): istilah **`service 20000km`** — aturan
  nilai nyata servis berkala bertitik/akhiran `K` (`'20.000 KM'`/`'KM 20K'`, TIDAK PERNAH `'20000'`,
  filter `srvt_wodetail.nama_tasklist ILIKE '%20.000%' OR ... ILIKE '%20K%'`).
- **Semua bagian lain identik**: `catatan_kolom` (50 kunci, nilai sama), `relasi_tabel` (11),
  `contoh_tanya` (8), `tabel_dilarang`/`kolom_dikecualikan`/`nilai_map` kosong.
  ⇒ TST_02 adalah spesialisasi dealer yang sama + satu aturan tasklist; bukan skema berbeda.

**3. Perubahan kode — hanya DATA (+ test). Nol perubahan logika.**
- Konstanta baru `SNAPSHOT_TST_02` (literal eksplisit, format & gaya identik `SNAPSHOT_TST_01`).
- `SNAPSHOT_PER_BRANCH` kini `{"TST_01": ..., "TST_02": ...}`.
- **`--branch` sudah ada** dan fungsi lookup `terapkan_kb_tenant()` sudah multi-cabang
  (`SNAPSHOT_PER_BRANCH.get(branch_code)`, + jalur override parameter `snapshot=`) **sejak §3bn** —
  brief meminta "tambah `--branch` bila belum ada", dan jawabannya: sudah ada, **tidak diubah**.
  Guard fail-closed (KB kosong → tulis; identik → idempoten; beda → SKIP + log ERROR exit 1)
  dan exit code (0/1/2) **tidak disentuh sama sekali**.
- Snapshot **menyalin KB live apa adanya** (termasuk teks lama TST_01-style yang di-TST_01 sudah
  dibersihkan §3bo). Sengaja: kalau snapshot "diperbaiki" manual, guard akan selalu menganggap
  live ≠ snapshot dan menolak menulis (§3bn).

**4. Verifikasi (bukti nyata).**
- **Kesetaraan kanonik**: `kanonik(SNAPSHOT_TST_02) == kanonik(KB live TST_02)` = **True**;
  per-bagian juga `True` untuk kedelapan kunci. `validate_kb(SNAPSHOT_TST_02)` = **0 error**.
  `ringkas()`: 19 tabel / 50 catatan / 11 relasi / 9 glossary / 8 contoh. Registry = `['TST_01','TST_02']`.
- **Dry-run TST_02** (`python scripts/apply_kb_tenant.py --branch TST_02`, **tanpa `--confirm`**):
  `KB live identik dengan snapshot -> refresh idempoten` → **exit 0**. `--confirm` **TIDAK PERNAH**
  dijalankan (dilarang brief) ⇒ **nol penulisan**; `tenants.updated_at` TST_02 tetap
  `2026-09-15` dan seluruh akses DB fase ini **hanya `SELECT`**.
- **Kontras TST_01 (pre-existing, bukan regresi)**: dry-run TST_01 = **FAIL-CLOSED exit 1**
  ("KB live BERBEDA dari snapshot"), persis konsekuensi yang didokumentasikan §3bo butir 6 —
  artinya guard **terbukti masih bekerja** dan snapshot TST_02 yang baru benar-benar cocok live.
  Snapshot TST_01 **sengaja tidak** di-refresh (di luar lingkup fase ini).
- **Test baru** di `tests/test_seed_kb_tenant_isolation.py` (+6, file 10 → **16**):
  `test_snapshot_kb_tst02_valid_dan_setara_tst01` (valid + 19/50 + tabel penyelamat + setara TST_01
  tetapi **bukan salinan buta**), `test_apply_bootstrap_tst02_menulis_snapshot_tst02` (tenant baru →
  payload UPDATE = `SNAPSHOT_TST_02`, **bukan** TST_01), `test_apply_dry_run_tidak_menulis_semua_cabang`
  (parametris TST_01/TST_02), `test_apply_guard_fail_closed_semua_cabang` (parametris: edit admin di
  TST_02 pun tidak dihapus + `FAIL-CLOSED` ter-log), dan assertion identitas registry TST_02.
- **Hasil**: `pytest tests/test_seed_kb_tenant_isolation.py -q` = **16 passed**;
  `pytest tests/ -q` = **999 passed** (baseline §3bo 993 → +6, exit 0);
  `python -m compileall app scripts` = **exit 0**.
  Skrip `apply_kb_tenant.py` **tidak** dijalankan dengan `--confirm`; `seed_kb_3s.py` tidak dijalankan.

**Yang tidak dilakukan (sengaja).** Tidak menyentuh KB live TST_02 (baca saja), tidak
me-refresh `SNAPSHOT_TST_01`, tidak mengubah guard/exit code/`--dump`, tidak menyentuh
`global_knowledge_base`/`tenant_vector_kb`/DB tenant, frontend, maupun branch `feat/vanna-poc`.
Hanya 3 file tersentuh: `backend/scripts/apply_kb_tenant.py`,
`backend/tests/test_seed_kb_tenant_isolation.py`, dan dokumen ini.


### 3bq. Reseed Thesaurus "Tanggal Faktur" ke pgvector + Larangan `CROSS JOIN` di `susun_prompt_vanna` (2026-09-25)

**Konteks.** Dua commit fix sudah mengubah **sumber** aturan domain: `46e4fc9`
(`fix(omzet): hitung omzet servis dari tanggal faktur`) dan `10ec025`
(`fix(fanout): samakan definisi omzet servis = grandtotal faktur`). Yang belum ikut bergerak
adalah **KB vektor LIVE**: `tenant_vector_kb` (`branch_code='GLOBAL'`, `item_type='domain_thesaurus'`)
masih menyimpan 9 aturan versi lama yang **sama sekali tidak memuat** aturan TANGGAL OMZET SERVIS
(`srvt_faktur.tanggal`) — jadi LLM tidak pernah diberi tahu koreksi itu. Branch kerja **`master`**
(HEAD `10ec025`); `feat/vanna-poc` tidak disentuh.

**1. Keputusan lingkup: `seed_kb_3s.py` PENUH sengaja TIDAK dijalankan.** Brief awal meminta
`python backend/seed_kb_3s.py`; setelah blast radius-nya diukur ke DB live, jalur itu **ditolak**
karena melanggar batasan "HANYA sentuh `tenant_vector_kb`":

| Aksi bila `seed_kb_3s.py` dijalankan penuh | Dampak terukur |
|---|---|
| `seed_global_kb()` → tabel `global_knowledge_base` | **+2 INSERT & 6 UPDATE** baris `kind='example'` (25 → 27) — di luar `tenant_vector_kb` |
| `vectorize_golden_templates()` → `GLOBAL/sql_example` | **+2 INSERT** (md5 baru) & **6 UPDATE** embedding |
| `vectorize_thesaurus()` → `GLOBAL/domain_thesaurus` | 9 DELETE + 9 INSERT (satu-satunya bagian yang diinginkan) |

Docstring `seed_kb_3s.py` sendiri dan header `019_reseed_kb_vector_basi.sql` sudah menulis
"JANGAN dipakai untuk sinkronisasi thesaurus / pakai `injeksi_thesaurus_ke_pgvector`".
Yang dijalankan = **fungsi yang sama persis** dengan baris 287 script itu dan dengan
`POST /admin/vanna/sync-thesaurus` — jadi hasil thesaurus **identik** tanpa efek samping.
Keputusan ini dikonfirmasi owner sebelum eksekusi.

**2. Backup (wajib, sebelum tulis).** 9 baris `domain_thesaurus` (content penuh + metadata +
embedding tercatat) → `backend/backups/tenant_vector_kb_backup_20260925.json`. Folder
`backend/backups/` sudah ter-gitignore (`baris backups/` di `.gitignore` root) sehingga tidak masuk
commit.

**3. Diff KB — 9 baris lama dihapus, 9 baris baru (jumlah tabel TIDAK berubah).**

| | Sebelum | Sesudah |
|---|---|---|
| `GLOBAL/domain_thesaurus` | 9 baris, ID **2518–2526** | 9 baris, ID **2527–2535** |
| total `tenant_vector_kb` | 2.458 | 2.458 (**±0**) |
| baris menyebut `srvt_faktur.tanggal` | **0** | **3** (ID 2528, 2529, 2534) |
| baris "beracun" (`srvt_wo.tanggal` tanpa `srvt_faktur.tanggal`) | — | **0** |
| baris menyebut `totalestimasibiaya` | 0 | **0** |
| `sql_example` memuat `totalestimasibiaya`/`CROSS JOIN` | 0 | **0** |
| sisa baris ID lama 2518–2526 | — | **0** |

Aturan baru masuk ke entri `Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales)`,
`Aturan Komparasi Performa & Tren Operasional Tahunan`, dan entri rata-rata revenue per faktur —
yakni aturan `PENTING TANGGAL OMZET SERVIS`: periode omzet memakai **`srvt_faktur.tanggal`**,
`srvt_wo.tanggal` hanya untuk kunjungan/unit entry. Tiga baris yang menyebut `srvt_wo.tanggal`
adalah **konteks larangan** ("DILARANG memfilter omzet … dengan `srvt_wo.tanggal`"), bukan aturan
lama — karena itu pemeriksaan kebocoran memakai pola "menyebut `srvt_wo.tanggal` TANPA
`srvt_faktur.tanggal`", yang hasilnya 0.

**4. Retriever terbukti membawa aturan baru.** `cari_konteks_pgvector(branch='TST_01',
'berapa total omzet servis 2025')` = **7.036 char** (sebelumnya 6.745 char) dan memuat blok
`PENTING TANGGAL OMZET SERVIS` secara utuh.

**5. E2E `tester01` (login → `POST /chat/query`, branch `TST_01`).**

| Pertanyaan | Hasil |
|---|---|
| `berapa total omzet servis 2025` | `source=vanna`, `confidence=A`, 1 baris **14.650.498.858** (= Rp 14,65 M) |
| `tampilkan penjualan unit dan omzet servis bengkel terpisah 2025` | `vanna`, `A`, 2 baris terpisah: Penjualan Unit 350 unit / 69.825.000.000, Omzet Servis Bengkel 14.650.498.858 |
| `tampilkan rincian transaksi penjualan tahun 2024 dan 2025 secara terpisah` | `metode=fanout_multi_tab`, **2 tab** (Rincian Tahun 2024 & 2025) — jalur fanout/multi-tab sehat |

**Bukti SQL dari `audit_logs`** (SQL di-mask untuk role `user`, jadi dibaca dari audit): audit
**4245** = `SELECT COALESCE(SUM(f.grandtotal),0) FROM srvt_faktur f WHERE f.tanggal >= DATE
'2025-01-01' AND f.tanggal < DATE '2026-01-01'` — **filter tahun di `f.tanggal`
(`srvt_faktur.tanggal`)**, bukan `w.tanggal`. Audit 4246 (pertanyaan 2) memakai `UNION ALL` dua
metrik dengan omzet servis juga difilter `f.tanggal`. **Tidak ada** `CROSS JOIN` di keduanya.

**6. Bonus lintas jalur: larangan `CROSS JOIN` di prompt Vanna.** Blok
`KONTRUKSI SQL YANG DILARANG` di `susun_prompt_vanna` (`backend/app/services/vanna_engine.py`)
tidak pernah menyebut `CROSS JOIN`, padahal verifier **default-deny** untuk itu: `CROSS JOIN` ada di
`denylist_constructions` profil aktif `SQL_FEATURE_PROFILE_V2` (`sql_guard.py`) dan ditolak dengan
alasan `"CROSS JOIN tidak diizinkan (produk kartesian)"`. Akibatnya LLM mencobanya tanpa tahu:
`audit_logs` memuat **3 insiden** `CROSS JOIN` semuanya `status=error` (verifier menolak) pada
2026-09-24 — audit **4223, 4226, 4228**. Perbaikannya **1 baris**:
`- HAVING, EXISTS, OFFSET, FOR UPDATE, WITH RECURSIVE, CROSS JOIN (produk kartesian — dilarang verifier)`.
Commit kode terpisah: `fix(prompt): larang CROSS JOIN di susun_prompt_vanna`
(+1 assertion baru di `tests/test_vanna_engine.py::test_prompt_template_memuat_kontrak`).

*Catatan akurasi:* klaim brief "dampak lintas jalur (single + fanout)" **hanya benar separuh** —
jalur fanout punya prompt sendiri (`susun_multi_sql_prompt` di `fanout_engine.py`) yang **sudah**
melarang `CROSS JOIN` ("CROSS JOIN is ALWAYS rejected by the security verifier… use SCALAR
SUBQUERIES"). Yang bolong hanya jalur single/Vanna (`susun_prompt_vanna`), dan itulah yang
diperbaiki.

**7. Verifikasi akhir.** `pytest tests/ -q` = **1.012 passed** (exit 0, 51,86s; baseline §3bp 999).
`compileall` bersih. Audit `CROSS JOIN` tidak bertambah setelah fix (tetap 3, semuanya pra-fix).

**Yang tidak dilakukan (sengaja).** `seed_kb_3s.py` **tidak** dijalankan; `global_knowledge_base`
dan baris `sql_example`/`ddl` **tidak disentuh** (total tabel `tenant_vector_kb` terbukti ±0);
`tenants.knowledge_base` (KB live tenant) tidak disentuh; tidak ada file kode lain yang diubah;
`feat/vanna-poc` tidak disentuh. Lingkup tulis fase ini = **hanya** 9 baris
`GLOBAL/domain_thesaurus`.

### 3bv. Fix Fanout: Deteksi Frasa Perbandingan 2-Domain Lebih Luas (2026-09-25, commit `c800a7e`)

**Konteks.** Insiden live `data perbandingan servis 20000km penjualan 2024`: dua topik
operasional TANPA konektor (`terhadap`/`vs`/`dan`) sehingga `cek_apakah_perlu_komparasi`
mengembalikan `False` → pertanyaan jatuh ke **satu query LLM monolitik** → ditolak verifier
karena kedalaman AST (`EXPLAIN`/pre-flight gagal), bukan karena SQL-nya salah secara bisnis.
Branch kerja **`master`** (HEAD saat itu `7bf2329`); `feat/vanna-poc` tidak disentuh.

**1. Tiga perubahan di `backend/app/services/fanout_engine.py` (89 baris, +73/−16).**

| Perubahan | Isi | Alasan |
|---|---|---|
| `POLA_KONJUNGSI` | + `berbanding` | Sinonim konektor yang sudah dipakai user nyata belum ikut terpecah |
| `POLA_KATA_KOMPARASI` (**baru**) | `perbandingan\|komparasi\|bandingkan\|banding\|rasio\|proporsi\|berbanding\|dibandingkan\|dibanding\|versus\|vs\|terhadap` | Penanda komparasi eksplisit, terpisah dari konektor |
| `_segmen_per_kemunculan_entitas` (**baru**) + fallback di `cocokkan_entitas_per_bagian` | Potong teks pada kemunculan kata kunci tiap entitas (`"servis 20000km"`, `"penjualan 2024"`) | Frasa berdampingan tak punya pemisah apa pun untuk di-split |

**2. Blast radius sengaja sempit.** Fallback segmentasi **hanya** aktif bila (a) jalur
konjungsi gagal memberi ≥ 2 entitas berbeda, **DAN** (b) ada kata penanda komparasi eksplisit.
Kontrol negatif dijaga test: `penjualan mobil honda dan toyota` dan `tampilkan sisa stok saat ini`
tetap `None` (satu entitas tidak boleh jadi 2 tab).

**3. Test baru (+64 baris di `backend/tests/test_fanout_engine.py`).**
`test_multi_query_komparasi_tanpa_konektor` (4 frasa termasuk insiden live, wajib ≥ 2 tab dan
`category == "multi_request"`) dan `test_multi_query_konjungsi_tanpa_komparasi_tetap_utuh`
(kontrol negatif). `pytest tests/ -q` = **1.028 passed** (exit 0).

**4. Sisa akar ambigu (ditemukan saat memverifikasi fase ini) → §3bw.** Fallback di atas
"kebetulan menyelamatkan" frasa `bandingkan omzet servis dan penjualan unit 2024`, tetapi
**pemetaan topiknya masih salah**: kata `omzet` masih terdaftar sebagai kata kunci entitas
`mobil`, sehingga potongan `omzet` diklaim mobil dan tab servis menerima sisa frasa milik unit.

### 3bw. Fix Bug Taxonomy: "omzet"/"omset" Bukan Entitas Mobil (2026-09-25)

**Konteks.** `ENTITY_TAXONOMY["mobil"]["patterns"]` memuat `omzet|omset` — **metrik** (ukuran
nilai) diperlakukan sebagai **entitas domain**. Akibatnya `omzet servis` dibaca sebagai `mobil`:
klausa "omzet" diklaim mobil, lalu potongan teks berikutnya (yang justru berisi topik unit)
menempel ke tab servis. Fallback §3bv menutupi gejalanya di kasus paling umum, tetapi akarnya
ambigu dan ada kasus yang **benar-benar kehilangan tab servis**. Branch kerja **`master`**;
`feat/vanna-poc` tidak disentuh. Lingkup tulis: `fanout_engine.py` + test + dokumen ini.

**1. Diff sebelum → sesudah (pertanyaan `bandingkan omzet servis dan penjualan unit 2024`).**

| | Sebelum (c800a7e) | Sesudah |
|---|---|---|
| `cocokkan_entitas_per_bagian` | `[("omzet", "mobil"), ("servis dan penjualan unit 2024", "servis")]` | `[("bandingkan omzet servis", "servis"), ("penjualan unit 2024", "mobil")]` |
| Tab hasil | `sub_mobil` + `sub_servis` (**via fallback**, urutan tertukar) | `sub_servis` + `sub_mobil` (**langsung dari jalur konjungsi**) |
| Judul tab servis | `Jasa Servis Bengkel` (frasa `omzet` hilang dari segmennya) | `Pendapatan Servis Bengkel` (kata `omzet` benar milik servis) |
| `bandingkan omzet servis dengan stok part` | `sub_mobil` + `sub_sparepart` — **tab servis hilang total** | `sub_servis` + `sub_sparepart` |

**2. Perubahan (2 baris efektif).** `omzet|omset` **dihapus** dari pattern entitas `mobil`
(+ komentar guard di `ENTITY_TAXONOMY` supaya tidak "diperbaiki" balik). Kata itu **tidak**
dipindahkan ke entitas lain: `omzet` bersifat **domain-neutral** — kualifier domain
(`servis`, `unit`, `part`) yang menentukan entitasnya, dan hal ini diuji eksplisit untuk
**semua** entri `ENTITY_TAXONOMY`. `penjualan|revenue|spk` tetap di pattern mobil (bukan metrik
netral, melainkan domain sales) sehingga perilaku lama yang sah tidak berubah.

**3. Test baru (2 fungsi, `backend/tests/test_fanout_engine.py`).**
`test_taxonomy_omzet_bukan_mobil` — menguji **pattern-nya langsung** (bukan hanya jumlah tab,
karena fallback bisa menutupi bug lagi), urutan entitas, isi segmen tiap tab, judul tab servis,
kasus `stok part` yang dulu kehilangan servis, dan larangan `omzet`/`omset` di semua entri
taksonomi. `test_taxonomy_omzet_tidak_mengubah_komparasi_berdampingan_c800a7e` — regresi §3bv:
segmentasi `servis 20000km` + `penjualan 2024`, `cek_apakah_perlu_komparasi` tetap `True`, dan
komparasi temporal satu topik (`perbandingan penjualan 2024 vs 2025`) tetap `False`.

**4. Verifikasi.** `pytest tests/ -q` = **1.030 passed** (exit 0, 43,84s; baseline §3bv
**1.028** → +2 test baru, **nol** test lama berubah/rebuild). `pytest tests/test_fanout_engine.py -q`
= 66 passed. `compileall app` bersih. Yang **tidak** disentuh: blok `FANOUT_RULES` 3S
(kategori makro `penjualan` sengaja masih memicu `omzet|omset` sebagai *trigger*, bukan
*taxonomy*), komparasi temporal, `feat/vanna-poc`.

### 3bx. Fix Fanout "hasil analitik 2023": Servis Timeout karena ILIKE Tanpa Index (2026-09-25)

**Konteks.** Branch `master`; tidak ada checkout atau perubahan pada `feat/vanna-poc`.
Service tab mencari tasklist berkala di `srvt_wodetail` (927.136 baris, sekitar 162 MB)
dengan beberapa substring `ILIKE`. Timeout bukan disebabkan join kartesian, SQL UNION/nested,
atau perbedaan besar performa tenant remote. Index hanya primary key sebelumnya.

**1. Bukti before/after pada tenant TST_01 dan TST_02.** Diagnosa dijalankan dalam sesi
read-only, `statement_timeout=0` hanya untuk pengukuran tersebut. EXPLAIN ANALYZE query servis
2023 sebelum perubahan memakai `Parallel Seq Scan on srvt_wodetail`, cost TST_01 **44.144,78** /
TST_02 **43.794,94**, actual **3,381 s** / **3,905 s**, menghasilkan 870 PKB dan omzet
Rp584.459.302. Query penjualan pembanding (`untt_penjualan`, 2023) selesai **4,212 ms** /
**7,272 ms**. Biaya dominan adalah filter substring tanpa index; remote hanya sekitar 0,5 s
lebih lambat. Join menggunakan key `nomor_wo` dan tidak membentuk kartesian.

Sesudah migration `001_srvt_wodetail_tasklist_trgm.sql`, planner memakai `Bitmap Heap Scan`,
`BitmapOr`, dan tujuh `Bitmap Index Scan` pada `idx_srvt_wodetail_nama_tasklist_trgm`.
EXPLAIN ANALYZE: TST_01 cost **26.189,14**, **309,987 ms**; TST_02 cost **24.264,17**,
**185,489 ms**. Hasil agregat tetap 870 PKB / Rp584.459.302. Itu sekitar **11x** dan **21x**
lebih cepat. Index dibuat `GIN (nama_tasklist gin_trgm_ops)` dan extension `pg_trgm` dipasang;
skrip `apply_servis_tasklist_index.py --branch TST_01 --branch TST_02` menerapkan migration
secara idempotent pada dua tenant.

**2. SQL diagnostik servis.** Audit historis 4294 memuat bentuk lengkap query servis yang
timeout. Audit lama 4383 menyimpan error tab tanpa kolom SQL untuk tab gagal, jadi SQL yang
gagal tersebut tidak bisa dipulihkan persis dari `audit_logs`. Query ini merepresentasikan
filter dan join yang sama, dengan rentang tahun 2023 yang eksplisit:

```sql
SELECT COUNT(DISTINCT w.nomor) AS jumlah_pkb,
       COUNT(DISTINCT f.nomor) AS jumlah_faktur,
       COALESCE(SUM(f.grandtotal), 0) AS omzet
FROM srvt_wo w
JOIN (
    SELECT DISTINCT d.nomor_wo
    FROM srvt_wodetail d
    WHERE (d.nama_tasklist ILIKE '% 20.000%'
       OR d.nama_tasklist ILIKE '20.000%'
       OR d.nama_tasklist ILIKE '% 20K%'
       OR d.nama_tasklist ILIKE '20K%'
       OR d.nama_tasklist ILIKE '%(20K)%'
       OR d.nama_tasklist ILIKE '% 20000%'
       OR d.nama_tasklist ILIKE '20000%')
      AND d.nama_tasklist NOT ILIKE '%120K%'
      AND d.nama_tasklist NOT ILIKE '%220K%'
      AND d.nama_tasklist NOT ILIKE '%120.000%'
      AND d.nama_tasklist NOT ILIKE '%220.000%'
) d20 ON d20.nomor_wo = w.nomor
JOIN srvt_faktur f ON f.nomor_wo = w.nomor
WHERE w.batal = false
  AND NOT COALESCE(f.batal, false)
  AND f.tanggal >= DATE '2023-01-01'
  AND f.tanggal < DATE '2024-01-01';
```

**3. Perubahan kode dan regresi.** Migration tenant menambah trigram GIN beserta rollback.
Deteksi fanout sekarang mengenali "hasil analitik" sebagai ringkasan tiga lini 3S, dan
penggunaan detector umum dibatasi pada frasa tersebut supaya query satu domain tetap di rute
lama. Test live menjalankan EXPLAIN ANALYZE dengan `settings.statement_timeout` pada TST_01
dan TST_02 dan memastikan index dipakai serta waktu di bawah timeout. Test verifier memastikan
query depth 32 tetap ditolak.

**4. Verifikasi dan E2E.** `backend/.venv/Scripts/python.exe -m pytest tests/ -q` =
**1.036 passed** (exit 0, 51,81 s); `compileall app` exit 0. HTTP login tester01/TST_01 dan
tester03/TST_02 lalu POST `hasil analitik 2023` menghasilkan HTTP 200, `source=vanna`,
`metode=fanout_multi_tab`, tiga tab (`unit`, `service`, `part`) tanpa `tab_gagal`. Tab servis
memuat 12 baris bulanan; screenshot hasil TST_01 ada di
`output/playwright/jasa-servis-2023-tst01.png`. Regresi `bandingkan penjualan 2023 vs 2024`
juga HTTP 200, dua baris tahunan benar.

Catatan E2E: konfigurasi global saat pengujian menunjuk model ByNara
`gpt-5.6-luna-promo`, yang tidak tersedia di daftar `/models` dan menjawab 502. E2E dijalankan
ke endpoint ByNara yang sama dengan override model **sementara di proses lokal** ke
`gpt-5.6-luna`; konfigurasi tersimpan tidak diubah. Karena itu E2E membuktikan fanout dan query
servis di TST_01/TST_02 dengan model ByNara aktif, tetapi bukan verifikasi konfigurasi model
global saat ini.

### 3by. Triage Log Aktivitas: Isolasi Audit Test dan Query Servis 5.000 KM (2026-09-25)

**Konteks dan temuan.** Pemeriksaan read-only `audit_logs` core menemukan 980 status
`error` dari 4.394 baris (snapshot setelah suite sebelum E2E terakhir). Banyak error admin
merupakan kasus uji sengaja: branch `CABANG_GHAIB`, promosi ID 7 yang sudah diputus, item KB
yang tidak ada, dan percobaan training `DROP` yang benar ditolak verifier. Sumber polusi:
test API mem-mock `get_core_pool` milik router, tetapi decorator `@audit_admin` memakai
dependency pool terpisah dan menulis ke DB core developer.

**1. Isolasi penulisan test.** Fixture autouse `isolate_admin_audit_writes` di
`backend/tests/conftest.py` mengalihkan pool decorator ke sink memory. Tes Global KB juga
memastikan aksi admin tetap tercatat pada sink lokal. Tes khusus 16 kasus lulus. Sebelum dan
sesudah suite penuh, DB tetap **4.394** audit, maksimum ID **4462**, jumlah kategori admin
**3295**. Jadi suite penuh (**1.037 passed**) tidak menambah satu pun audit ke DB nyata;
`compileall app` juga exit 0. Riwayat lama tetap dipertahankan untuk audit.

**2. Perbaikan query servis yang masih gagal parsial.** Audit 4447 untuk
`perbandingan data servis 5000km berbanding penjualan 2024` berstatus success tetapi
`tab_gagal` menunjukkan servis ditolak karena kedalaman AST **32 > 25**. Prompt fanout dan
Vanna kini meminta pola `ILIKE` dengan batas kiri spasi/tanda kurung/awal nilai, dan
melarang daftar `NOT ILIKE` berulang yang memperdalam AST. Verifier dan budget tidak berubah.
E2E pasca-fix melalui HTTP lokal memunculkan tiga tab (komparasi, servis, penjualan), tanpa
`tab_gagal`; SQL servis pada audit **4448** memiliki kedalaman AST **20**. TST_02 memang tidak
memiliki kunjungan 5.000 km untuk tanggal WO tahun 2024 dengan pola yang diminta, sehingga
agregat servis nol adalah hasil data tenant saat ini, bukan tab yang gagal.

**3. Pemeriksaan ulang insiden pengguna.** `hasil analitik 2023` pada TST_02 berhasil HTTP
200 dengan tiga tab dan tanpa kegagalan. Query servis 20.000 km vs penjualan 2024 yang pernah
timeout (`audit_logs` 4293/4294) kini berhasil pada TST_02 setelah index trigram §3bx. Query
performa transaksi 2025, top-5 sparepart, dan pencarian customer yang sebelumnya tercatat
gagal juga menghasilkan HTTP 200 saat diulang. Penolakan verifier untuk SQL berbahaya atau
di luar profil tetap diperlakukan sebagai penjagaan yang berhasil, bukan dibuka agar status
log menjadi success.

**4. Status masalah provider.** Error provider historis menggunakan model ByNara yang sudah
tidak menjadi konfigurasi aktif. Config aktif saat pemeriksaan (`muse-spark-1.3-contributor`)
terdaftar di endpoint `/models`; chat 3 tab TST_02 berhasil. Uji sementara `gpt-5.6-luna`
juga menghasilkan tiga tab, tetapi satu run membutuhkan sekitar **44,5 s**. Run query
kompleks dengan model aktif mencatat **81,6 s** dan **143,7 s** walau berhasil.
Latensi bergantung model/provider; belum ada alternatif yang terbukti konsisten lebih cepat,
dan konfigurasi global tidak diubah.

**Batas triage.** Log historis tetap memuat provider outage, request model lama yang tidak
valid, query LLM yang benar ditolak verifier, serta percobaan admin sintetis sebelum isolasi
test. Baris audit tidak dihapus atau ditulis ulang. Perbaikan ini mencegah sumber test baru
dan mengatasi kasus servis yang dapat direproduksi; gangguan layanan provider dan pilihan
model global berada di luar perubahan fase ini.

### 3bz. Fanout Performa Transaksi Umum (2026-09-25)

**Temuan.** Prompt umum seperti "bagaimana performa transaksi tahun 2025" sebelumnya tidak
terdeteksi sebagai fanout. LLM lalu mencoba satu SQL lintas domain; catatan audit menunjukkan
verifier repair berulang dan waktu eksekusi sekitar 81,6–153,7 detik. Frasa ini bermakna
ringkasan performa dealer, bukan satu metrik domain.

**Perbaikan.** `cek_apakah_minta_multi_query` kini mengarahkan kombinasi performa/kinerja/
kondisi dengan transaksi/dealer/perusahaan ke tiga tab 3S bila user tidak menyebut domain
spesifik. Guard periode tetap lebih dulu sehingga "bandingkan penjualan 2023 vs 2024" tetap
single query; frasa dengan `servis`, `penjualan`, `unit`, dan domain spesifik lain juga tidak
berubah jalurnya. Test unit mencakup dua bentuk bahasa umum dan guard domain; test Vanna
memastikan hasil fanout membawa tiga tab sukses.

**Verifikasi kode.** Test terarah `tests/test_fanout_engine.py tests/test_vanna_engine.py`:
**143 passed**; suite penuh **1.040 passed**; `python -m compileall app` exit 0.

**E2E HTTP.** Login `tester01` berhasil. "bagaimana performa transaksi tahun 2025"
menghasilkan HTTP 200, `source=vanna`, `metode=fanout_multi_tab`, dan tiga tab `unit`,
`service`, `part` tanpa error (54,6 s). "hasil analitik 2023" menghasilkan HTTP 200 dalam
13,9 s dengan tiga tab berisi masing-masing 12 baris, termasuk `Jasa Servis Bengkel` tanpa
timeout. Regression "bandingkan penjualan 2023 vs 2024" juga HTTP 200 (0,7 s) melalui jalur
Vanna single query. Screenshot E2E servis tersedia di
`output/playwright/jasa-servis-2023-tst01.png`.

### 3c0. Triage Lanjutan Log Aktivitas: Metadata dan Follow-up Query (2026-09-25)

**Audit terkini.** Snapshot read-only setelah uji HTTP memuat 4.412 baris sampai ID **4480**:
3.422 success, 981 error, 4 no-context, 3 clarification, dan 2 rejected. Error pengguna paling
baru adalah ID **4475**: koneksi ke gateway AI gagal pada query servis 2025 (5,4 s) saat uji
follow-up. Ini kegagalan provider/jaringan yang terjadi sebelum SQL dibuat; konfigurasi global
ByNara tidak diubah. Banyak error lebih lama mengarah ke model promo yang tidak valid atau
provider rate limit/outage. Kasus penolakan verifier dan request admin negatif tetap dicatat
sebagai error/rejected karena memang tidak berhasil, dan bukan kesalahan verifier.

**Perbaikan tambahan dari pola gagal berulang.** Audit lama menunjukkan pertanyaan
"berapa jumlah tabel yang ada di database ini" berulang kali masuk prompt LLM berisi skema
besar dan gagal 413. Helper di `vanna_engine.py` kini mengarahkan variasi pertanyaan hitung
tabel ke jalur peta skema/information_schema yang sudah ada. Uji HTTP versi kode terbaru
menghasilkan HTTP 200, 2.387 tabel/views, `metode=schema_map` dalam 0,5 s. Pola
"kondisi perusahaan tahun 2026" juga sebelumnya tidak cocok dengan trigger kategori 3S;
trigger kini mengenali kondisi bisnis/perusahaan/dealer umum. E2E HTTP menghasilkan tiga tab
(unit, servis, part) tanpa error dalam 49,7 s.

Prompt Vanna sekarang meminta SQL datar dan melarang CTE/nested query/UNION/baris kalender
sintetis yang tidak dibutuhkan. Untuk follow-up yang meminta hasil lebih lengkap atau tabel/
grafik, prompt mempertahankan domain, periode, dan filter query sebelumnya, dan melarang
penggabungan domain fakta yang tidak diminta. Ini menargetkan SQL berlebihan/keluar domain di
audit 4189/4243. E2E follow-up pertama tertunda karena provider gagal pada query dasarnya.
Setelah gateway pulih, base servis 2025 dan follow-up "berikan lebih lengkap disertai dengan
tabel dan grafiknya" sama-sama HTTP 200; follow-up menghasilkan 11 baris bulanan. Audit
**4478** memakai `srvt_faktur`, mempertahankan filter faktur 2025, dan mengelompokkan per bulan
tanpa menggabungkan domain lain.

Untuk error supplier pembelian (audit historis 1206/1207), fakta skema tenant dimasukkan ke
prompt hanya bila objeknya tersedia di skema efektif: `untt_pembelian` tidak mempunyai kolom
`supplier`/`kodesupplier`; view `vw_untt_pembelian` menyediakan `nomor` dan `supplier`. E2E
HTTP terbaru sukses dan audit **4476** berisi SQL yang join view ke tabel dasar lewat `nomor`,
filter periode, dan tanpa kolom rekaan. Respons mengembalikan supplier **FOUR BEST SYNERGY**,
338 unit, nilai pembelian Rp 72.960.660.080.

**Verifikasi.** Test terarah `test_vanna_engine.py test_fanout_engine.py test_sql_guard.py`:
**263 passed**, termasuk pagar query depth 32 tetap ditolak. E2E HTTP pada kode terbaru:
"berapa jumlah tabel..." HTTP 200; "kondisi perusahaan 2026" HTTP 200 dengan tiga tab;
"hasil analitik 2023" HTTP 200 dengan tiga tab berisi 12 baris termasuk servis; dan
"bandingkan penjualan 2023 vs 2024" tetap HTTP 200 single query; query supplier pembelian
HTTP 200 dengan SQL sesuai skema; follow-up servis juga HTTP 200 dengan domain dan periode tetap.
Query customer top-5 yang pernah gagal `KeyError: user_id` dan komparasi pembelian yang pernah
gagal mengikat tanggal kini juga HTTP 200 (masing-masing 5 baris dan 2 tahun). Audit **4479**
dan **4480** masing-masing success; SQL customer memakai join aktual ke pesanan/customer,
sedangkan SQL komparasi menggunakan rentang tahun.
Percobaan servis pertama berhenti di 502 karena gateway, tetapi retry manual berikutnya
berhasil. Suite penuh **1.047 passed** dan
`python -m compileall app` exit 0. Snapshot `audit_logs` sebelum/sesudah suite tetap sama:
maksimum ID **4480**, tanpa test yang menulis ke DB core. E2E HTTP tercatat sebagai success
ID 4477–4480; sesudahnya suite terbaru tidak menambah baris atau error.

### 3c1. Review Kesiapan Rilis dan Optimasi UI Frontend (2026-09-25)

**Cakupan lingkungan.** Pengujian dilakukan pada API/frontend lokal dan tenant TST, bukan server
production perusahaan. Tidak ada kredensial atau URL production yang dipakai. Tujuan fase ini
adalah memperbaiki temuan frontend yang aman, mengukur tenant TST_03, dan mencatat hal yang masih
menghalangi keputusan go-live.

**1. Ukur tenant TST_03 tanpa mengubah DB.** Registry lokal menunjukkan TST_03 aktif, namun tidak
ada user aktif yang ditugaskan ke cabang tersebut. Tabel `srvt_wodetail` mempunyai estimasi
38.182 baris; extension `pg_trgm` dan index tasklist memang tidak ada. Query servis tahun 2023
yang sama dengan diagnosis §3bx dijalankan dalam transaksi read-only. EXPLAIN ANALYZE memakai
sekitar **495,177 ms**, total cost **2.519,99**, satu baris agregat, dan hasilnya 0 PKB/0 faktur.
Itu di bawah `statement_timeout` 10 detik; index tidak dipasang karena cabang ini tidak punya
user aktif dan belum menjadi target rilis yang terkonfirmasi. Jika cabang ini akan dibuka untuk
user atau datasetnya tumbuh, ukur ulang dan terapkan tenant migration sebelum akses dibuka.

**2. Pecah bundle berdasarkan rute dan tutup warning React Hooks.** `App.jsx` kini memakai
`React.lazy` + `Suspense` untuk `AdminLayout` dan `UserWorkspace`; login awal tidak memuat seluruh
halaman admin/chat. Bundle entry turun dari **1.195,33 KB (335,85 KB gzip)** menjadi
**307,79 KB (100,93 KB gzip)**, sekitar 74% lebih kecil untuk JS entry. Build mengeluarkan chunk
admin 253,24 KB, chat 152,31 KB, dan chart 484,77 KB; tidak ada peringatan chunk >500 KB.
Warning Hooks dari load data effect dan perubahan halaman pencarian diperbaiki; tiga pemanggilan
loader async mendapat pengecualian lint lokal dengan alasan eksplisit karena state baru berubah
setelah request selesai. `npm run lint:strict` kini exit 0 tanpa warning.

Login juga menambahkan asosiasi label dan `autocomplete` username/password setelah console browser
menemukan field sandi tanpa metadata autofill.

**3. Uji browser dan responsive.** Playwright membuka aplikasi di `127.0.0.1`: login tester01
berhasil menuju `/chat`; halaman chat dan hasil fanout tampil. Logout lalu login admin berhasil
memuat rute `/admin/perusahaan-cabang`, membuktikan chunk lazy kedua termuat. Console pada sesi
browser baru setelah atribut autofill login diperbaiki melaporkan **0 error dan 0 warning**.
Pada viewport **390 × 844**, halaman
admin dapat dirender, tetapi tabel kolom rapat dan navigasi tab horizontal tampak terpotong.
Ini tindak lanjut UX mobile yang belum diubah pada fase ini.

**4. Verifikasi setelah perubahan.** Backend `pytest tests/ -q`: **1.047 passed** (71,87 s);
`compileall app` exit 0. Frontend: **20 test passed**, `npm run lint:strict` exit 0, dan
`npm run build` exit 0. E2E HTTP TST_01 pada versi yang diuji: `hasil analitik 2023` HTTP 200,
`source=vanna`, `fanout_multi_tab`, tiga tab masing-masing 12 baris termasuk servis; durasi
sekitar 17,7–18,4 s. Regresi penjualan 2023 vs 2024 HTTP 200 dalam 0,26 s. E2E browser juga
membuktikan rute user/admin bisa login dan render setelah code splitting.

**5. Batas go-live yang tersisa.** Import konfigurasi backend lokal melaporkan HSTS nonaktif,
CORS origin belum dikonfigurasi, `STATEMENT_TIMEOUT=10s`, dan `LLM_TIMEOUT_SECONDS=120s`.
HSTS/CORS harus disetel sesuai hostname HTTPS production; nilai lokal bukan bukti konfigurasi
deployment. Latensi fanout API 17–18 s masih didominasi LLM/provider dan perlu SLO serta uji
concurrency. Item akurasi yang sudah menunggu keputusan owner tetap terbuka di §6: perilaku
klarifikasi pertanyaan ambigu, routing bahasa bisnis yang santai, dan kebijakan filter transaksi
batal/retur untuk builder internal. Tidak ada pengujian production, beban paralel, atau penerapan
migrasi tenant production dalam fase ini.

### 3c2. Penutupan Temuan Audit dan Review Admin SQL Memory (2026-09-27)

**1. Jalur SQL Vanna fail-closed.** Kegagalan memuat gabungan KB tenant kini menghentikan
pemrosesan dengan `SqlGuardError`; daftar `tabel_dilarang` tidak lagi berubah menjadi kosong.
Jika parser sqlglot gagal, pemeriksaan AST-only juga menolak query dan tidak memakai fallback
regex yang dapat meloloskan SELECT tanpa pemeriksaan fungsi.

**2. Batas eksekusi fanout AST-only.** Jalur trusted/internal dan tenant tanpa introspeksi memakai
transaksi PostgreSQL `READ ONLY`, `SET LOCAL statement_timeout = '15s'`, dan cursor yang membaca
maksimal 501 baris. Hanya 500 baris pratinjau yang dikirim pada `rows` maupun `raw_records`; baris
ke-501 hanya menjadi penanda `truncated`. Ini menghindari pem-bufferan seluruh hasil ke memory proses.

**3. Review admin SQL Memory.** Panel Knowledge Base > Jawaban Tersimpan menampilkan SQL pending
dan menyediakan aksi setujui/tolak dengan dialog konfirmasi. Approval memuat ulang tenant, skema,
KB dan allowlist saat ini, menjalankan gerbang verifier + EXPLAIN (tanpa query bisnis), lalu
mengubah `pending -> approved` secara compare-and-set. Skema/KB/verifier gagal berarti status tetap
pending. Penolakan mengubah `pending -> rejected`; status terminal tidak dapat diputus ulang.
Setiap keputusan berhasil/gagal dicatat melalui audit. Replay user tetap melewati verifier dan
executor READ ONLY. Alur ini adalah review untuk penggunaan ulang SQL Memory; kebijakan chat
`auto` tetap sesuai keputusan desain, sehingga review admin tidak menahan eksekusi pertama yang
sudah lolos verifier.

**4. Verifikasi lokal.** Tes regresi mencakup KB load error dan parser error fail-closed, cursor
fanout cap, guard endpoint admin, approval verifier gagal/sukses, penolakan, dan pemeriksaan bahwa
review hanya mengirim EXPLAIN ke koneksi tenant. Suite backend penuh dengan core lokal, tenant
TST_01 lokal, dan dua test migrasi idempotent: **1058 passed, 1 deselected** (hanya parameter
integrasi TST_02 yang menunjuk host eksternal). `compileall app`, frontend `lint:strict`, `npm test`
(**20 passed**), dan `npm run build` exit 0. E2E HTTP + browser pada core lokal dan tenant TST_01
lokal: `hasil analitik 2023` **HTTP 200**, `source=vanna`, `metode=fanout_multi_tab`, tiga
tab berisi data (servis 12 baris), audit **4488** mencatat **34.281 ms**; uji terukur ulang audit
**4492** berhasil dalam **32.735 ms**. `bandingkan penjualan 2023 vs 2024` **HTTP 200**, **280 ms**.
Instrumentasi ulang satu request mengukur retrieval konteks/embedding **17.223 ms**, panggilan
ByNara **14.635 ms**, dan query+verifikasi tab masing-masing **236 / 478 / 627 ms**. EXPLAIN ANALYZE
read-only atas tiga SQL dari audit 4488 mencatat execution time **9,7 ms (unit), 170,0 ms
(servis), 180,1 ms (part)**. Artinya durasi tinggi pada pengukuran ini berada di retrieval/model,
bukan eksekusi query tenant. Sepasang request berikutnya dalam satu proses: audit **4493** cold
**30.140 ms** (embedding **17.636 ms**, ByNara **11.725 ms**), lalu audit **4494** warm **15.125 ms**
(embedding **23 ms**, ByNara **14.295 ms**). Log mengonfirmasi model embedding dimuat dan metadata
model diperiksa ke Hugging Face saat cold-start; request warm menunjukkan biaya itu hilang setelah
model resident. Latensi provider tetap sekitar 14 detik per fanout baru. Persetujuan
pending #343 dibuka di UI, dialog konfirmasi ditampilkan lalu dibatalkan; status tetap `pending`.
Antrean lokal mengandung 243 pending. Screenshot user: `.playwright-cli/page-2026-09-27T02-05-14-677Z.png`;
dialog admin: `.playwright-cli/page-2026-09-27T02-13-11-956Z.png`. TST_02 tidak diuji karena
registrinya menunjuk host eksternal yang tidak dapat dipastikan non-production. Tidak ada migrasi
diperlukan; tidak ada database production yang disentuh.

### 3c3. SQL Deterministik untuk Hasil Analitik Tahunan 3S (2026-09-28)

**Akar latensi fanout yang tersisa** setelah query servis diperbaiki adalah panggilan ByNara dan
retrieval konteks untuk tiga SQL pada pertanyaan makro yang punya definisi tetap. Jalur khusus hanya
aktif untuk frasa `hasil analitik` dengan tepat satu tahun dan domain 3S kanonik. Ia memastikan
semua tabel serta kolom yang dibutuhkan ada dalam skema efektif; jika tidak, alur kembali ke LLM.

SQL disusun dengan rentang tanggal setengah-terbuka agar filter dapat memakai indeks tanggal.
Tab servis mengagregasi `srvt_faktur.grandtotal` menurut tanggal faktur, menghitung WO berbeda,
dan menggabungkan faktur ke WO tanpa tabel detail. Tab part mengagregasi nilai `srvt_wodetail.part`
setelah join WO dan memakai tanggal WO. Filter batal unit, faktur, dan WO tetap eksplisit; retur
unit tetap dikecualikan. Ketiga query jalur baru diwajibkan melewati verifier penuh dan executor
terkurung yang sama dengan SQL buatan LLM.

**Verifikasi lokal:** unit/regresi terkait fanout **77 passed**; tes integrasi DB TST_01 yang
dipilih **2 passed**. Full backend suite pada core lokal + tenant TST_01 lokal: **1060 passed,
1 deselected**; satu parameter TST_02 menunjuk host eksternal dan tidak dijalankan. E2E HTTP dengan
akun tester di localhost: `hasil analitik 2023` **HTTP 200**, `source=vanna`,
`metode=fanout_multi_tab`, tiga tab masing-masing 12 baris, termasuk `Jasa Servis Bengkel` tanpa
error; durasi server **1.531 ms**. Jalur analitik tidak memanggil LLM, dijaga test integrasi
fanout. Regresi `bandingkan penjualan 2023 vs 2024` **HTTP 200**, perbandingan tetap single result,
**360 ms** (447 ms wall). TST_02 dan production tidak diuji/disentuh; tidak ada commit pada fase ini.

## 4. Pelajaran teknis & jebakan (baca sebelum menyentuh backend)


1. **Python yang benar**: `backend\.venv\Scripts\python.exe` (venv proyek). Jangan pakai
   python global — tidak ada pytest di sana.
2. **init_db memecah file SQL per `;`** — KOMENTAR di file migration TIDAK BOLEH mengandung
   `;` di tengah kalimat (pernah memicu syntax error di migration 005, sudah diperbaiki).
3. **Loop migrasi menjalankan semua `*.sql` di `migrations/` urut nama** — penomoran file
   baru harus lanjut (006, 007, ...), dan jangan taruh SQL non-migration di folder itu.
4. **Guard admin**: selalu pakai dependency `require_admin_role` yang sama dengan router
   admin lain — jangan bikin mekanisme auth baru.
5. **Semua query asyncpg wajib parameterized** ($1, $2, ...) — tidak ada eksepsi.
6. **Frontend**: React 19 + Tailwind 4 + token tema custom (`bg-canvas`, `border-hairline`,
   `font-serif`, `bg-surface-soft`, `text-primary` — lihat komponen Admin). Lint gate CI:
   0 error wajib (warning boleh, tapi file BARU harus 0 warning). `npm run build` harus exit 0.
7. **CI**: frontend lint+build; backend compileall + import app.main + pytest. Playwright e2e
   TIDAK jalan di CI (manual saja). Snapshot visual berbasis win32.
8. Migration 005 sudah ter-apply ke DB dev docker (`dms_pg`) + teruji idempotent 2x.
9. File besar dari run AI terputus WAJIB di-smoke-test dini (jangan tunggu semua selesai)
   - file 700+ baris F2.2 pertama ternyata mengandung 4 bug dan belum pernah dieksekusi.
   Sisa file probe/debug (`_*.py`) harus dibersihkan sebelum commit.
   Kolom KB di DB dev sengaja dikembalikan NULL setelah round-trip test.
10. **Gema periode: JANGAN buang literal string SQL sebelum ekstraksi tahun.** Periode
    sah hidup di literal tanggal (`tanggal >= '2025-01-01'`). Saat memperbaiki gema
    batas atas eksklusif (T-13 Item 5), percobaan pertama yang mengupas semua literal
    lebih dulu justru menghapus periode sah → gema jadi "cabang semua" (lebih buruk dari
    bug aslinya). Urutan benar: baca tahun dari SQL apa adanya, lalu buang HANYA tahun
    yang muncul sebagai batas atas eksklusif (`< 'YYYY-MM-DD'`; `<=` tidak eksklusif).
11. **`konteks_presentasi` adalah fungsi observasi bertry/except lebar** — kegagalan
    hitung disclosure (mis. mock pool tanpa `fetchrow`, test lama) mengembalikan default
    aman, bukan melempar. Konsekuensinya: field baru (`modifikasi_diterapkan`,
    `kolom_berubah`) hanya muncul bila datanya ada; test lama yang membandingkan
    dict secara utuh tetap lulus.

## 5. Checklist verifikasi standar (jalankan SETIAP selesai fase)

```powershell
# Backend (dari backend/, pakai .venv)
.venv\Scripts\python.exe -m compileall app              # exit 0
.venv\Scripts\python.exe -m pytest tests/ -q            # exit 0, semua passed
# Frontend (dari frontend/)
npm run lint                                            # exit 0, 0 error
npm run build                                           # exit 0
# Integrasi DB (bila fase menyentuh skema/migrasi)
.venv\Scripts\python.exe init_db.py                     # exit 0, jalankan 2x untuk idempotency
```

Konvensi commit: `feat(scope): ...` / `fix(scope): ...` bahasa Indonesia, 1 commit per fase.

## 6. Yang sedang / belum dikerjakan (jangan lupa)

- [x] F2.3' Verifier v2: gerbang #2 whitelist AST menyeluruh, #3 profil fitur versioned,
      #4 budget kompleksitas, #5 EXPLAIN pre-flight — SELESAI (lihat §3b).
      `tabel_dilarang` dari KB sudah terintegrasi (parameter `kb_forbidden`).
- [x] F2.2 SQL Composer Tier 1 - SELESAI (lihat 3c).
- [x] F2.4 Executor: gerbang #6 via `query_executor.verify_and_execute` - SELESAI (lihat 3d).
      `query_verifier.verify_query` — verdict + `detail["final_sql"]` sudah disiapkan.
- [x] Pengarsipan Arsitektur Two-Tier ke branch `v2` (commit `fc163f1`) & pembaruan `Readme.md` bersih dari Tier 1/2.
- [x] **Smart Automotive Domain Thesaurus & Semantic RAG Injection** — SELESAI (lihat §3o).
- [x] **Opsi 3: Zero-Token Smart Insights & Rekomendasi Pertanyaan (Follow-up Chips)** — SELESAI (lihat §3p).
- [x] **Pembersihan Emoji & Standarisasi Icon SVG Lucide** — SELESAI (lihat §3q).
- [x] **Perbaikan Fitur Explain Naratif On-Demand & Penyelarasan Riwayat Chat** — SELESAI (lihat §3r).
- [x] **Opsi 4: Interactive Clarification Loop (Human-in-the-Loop Dialog)** — SELESAI (lihat §3s).
- [x] **Arsitektur Proaktif Multi-Table 3S (Sales, Service, Sparepart) dengan Query Fan-Out** — SELESAI (lihat §3t).
- [x] **Auto-Adaptive Visual Charts (Grafik Visual Otomatis 0-Token)** — SELESAI (lihat §3u).
- [x] **Ekspor Excel Berformat & Grafik Native + Pertanyaan Emas Dealer (Opsi 1)** — SELESAI (lihat §3v).
- [x] **Metrik Utilisasi AI Admin & Skenario Live Demo Sidang PKL (Opsi 5)** — SELESAI (lihat §3w).
- [x] **Optimasi UI Multi-Table 3S: Tab Bar Dinamis & Pembersihan Tab Kosong** — SELESAI (lihat §3x).
- [x] **Penyempurnaan Analisis Multi-Divisi: Koreksi Skema Riil Dealer, Tab Komparasi Sejajar, De-duplikasi Chip & Smart Context Note** — SELESAI (lihat §3y).
- [x] **Fix Format Mata Uang vs Kuantitas & Total Transaksi** — SELESAI (lihat §3y).
- [x] **Manajemen Riwayat Chat Multi-Sesi, Tabel Pintar Interaktif & Penyelarasan Skema Bengkel Riil** — SELESAI (lihat §3z).
- [x] **Penerapan Claude Editorial Design System & Eliminasi AI-Slop (DESIGN-claude.md)** — SELESAI (lihat §3aa).
- [x] **Strukturisasi Knowledge Base 3S: Global KB vs Tenant Database KB & Sinkronisasi Pgvector** — SELESAI (lihat §3ai).
- [x] **Format Otomatis Cerdas Tanggal dan Waktu pada Tabel dan Ekspor Excel** — SELESAI (lihat §3ak).
- [x] **Perbaikan Indikator Statistik Utama, Pelatihan AI Sisi User & Verifikasi Menyeluruh** — SELESAI (lihat §3al).
- [x] **Penyelarasan Konteks Percakapan Multi-Turn & Koreksi Kolom Skema Riil Tabel Rincian** — SELESAI (lihat §3am).
- [x] **Standardisasi Satuan Finansial Eksekutif: Juta, Miliar, Triliun** — SELESAI (lihat §3an).
- [x] **Pemisahan Komparasi Temporal (Gaya 1 vs Gaya 2), Humanisasi Header Kolom Tabel & Pelebaran Sumbu Y Grafik** — SELESAI (lihat §3ao).
- [x] **Hardening Domain Suku Cadang/Inventori, Audit Form Accessibility & De-duplikasi Saran** — SELESAI (lihat §3ap).
- [x] **Koreksi Inversi Nilai Komparasi Tahunan, Formatting Kuantitas Suku Cadang & Audit Eksplanatori Cut-Off Data** — SELESAI (lihat §3aq).
- [x] **Isolasi Sesi Percakapan Riwayat Chat & Klarifikasi Konteks Pertanyaan Keterbatasan Data** — SELESAI (lihat §3ar).
- [x] **Arsitektur Conversational Slot-Filling & Natural Clarification Flow** — SELESAI (lihat §3as).
- [x] **Arsitektur Multi-Mode Percakapan: Mode Data, Penjelasan Eksplanatori, dan Panduan Orientasi Sistem** — SELESAI (lihat §3at).
- [x] **Eliminasi Bocoran Teknis Database Sisi User & Audit Log Telemetri AI Terstruktur (Provider, Model, Kategori, Diagnosa Error)** — SELESAI (lihat §3av).
- [x] **Resolusi Kueri Mobil Terlaris, Anti-Loop Greeting Fanout, Textarea Auto-Resize, Smart Scroll & Pembersihan Total UI Pengguna** — SELESAI (lihat §3aw).
- [x] **Transformasi Conversational AI Murni, Eliminasi Fake Stepper, Penahanan Ekspor Excel, dan Skema Agnostik** — SELESAI (lihat §3ax).
- [x] **Parser Editorial Markdown Table & Heading, Eliminasi Pipa Teks Mentah** — SELESAI (lihat §3ay).
- [x] **Dialogue State Tracking (DST), Direct Action Policy & Mechanical Output Guard** — SELESAI (lihat §3az).
- [x] **Executive Dossier Layout, KPI Metric Banner & Quick Operational Deck** — SELESAI (lihat §3ba).
- [x] **SQL Window Aggregation Rincian Terpisah, Eliminasi Disinformasi Sampel & Penyelarasan Multiturn** — SELESAI (lihat §3bb).
- [x] **Deterministic Comparison Engine & N-Tabel Dinamis Multi-Tahun (> 3 Tabel)** — SELESAI (lihat §3bc).
- [x] **P0 Semantic Contract & Verification Gate (MetricValue, CanonicalResultContract, ResultNormalizer, ScopeResolver, 10 Gates Passed)** — SELESAI (lihat §3bd).
- [x] **P1 Multi-Turn Context Carry-Over, Transparent Preview Banner, SQL Distinct Guard & Multi-Tab Export** — SELESAI (lihat §3be).
- [x] **Sprint-1 Security Hardening (14 commit logis, HEAD `9e0335c`; 12 temuan ditutup = 3 CRITICAL + 3 HIGH + 4 MEDIUM + 2 LOW; backend 812 → 916 test (+104) + runner frontend BARU `node --test` 5 test)** — SELESAI (lihat §3bi). Future work yang di-defer: **HIGH-4** (kolom `totalestimasibiaya` = 0 di semua baris — **BUTUH KEPUTUSAN OWNER**, sumber revenue = `srvt_faktur.grandtotal`; sengaja tidak disentuh), MEDIUM-2 (rate limiter in-memory per-proses → backlog F6), MEDIUM-3b (gema cabang masih dari regex pertanyaan), MEDIUM-4 (ESLint `--max-warnings 99`, 11 warning pre-existing), LOW-1 (bundle frontend 1.192,15 kB satu chunk), LOW-2 (migrasi nomor 016 hilang), LOW-3 (drift dokumentasi: AGENTS.md 558 vs aktual 916 test), LOW-4 (panggilan API ganda per tab admin / N+1 StrictMode dev), LOW-7 (label JSX `AssistantAnswerCard.jsx` tak ter-cover test — belum ada vitest), cabang `n == 1` `_format_ringkasan_otomatis` masih bisa cetak "Rp 0", `_kolom_total_saudaranya` sengaja tidak dihapus (hindari refactor), tombol "Periksa Logika Kueri SQL Audit" tidak muncul (kandidat: `UserWorkspace.jsx` kehilangan field `sql`, bukan regresi HIGH-1), `dashboard.py:75` (exception leak sama dengan MEDIUM-1), CSP memblokir `eval` (perlu audit library frontend untuk produksi), provider AI XKiro rate limit 429 → UX fallback greeting, dan kebijakan akses role `user` ke tabel HR/gaji (butuh keputusan owner).
- [x] **MEDIUM-4/T-13: Akar Refine Query (Previous SQL) + Transparency Modifikasi/Column Drift + Guard Eliptikal** — SELESAI & DITERIMA owner (lihat §3bk + **ringkasan final §3bl**, commit `782e78e`). Backend 963 → **969 test**, frontend 13 → **20 test**. Keputusan owner: prompt >2000 char **DIBIARKAN** (template dasar 3.518 char pre-existing, bukan regresi), Item 1+2 tanpa LLM nyata **DITERIMA** (owner verifikasi manual via UI), 5 file **DITERIMA** (util murni perlu untuk test runner Node). Future work: **eval LLM nyata refine query** + **audit/rampingkan prompt** + **T-4/T-5/T-6b**.
- [ ] **Roadmap Opsi Pengembangan Lanjutan (Tercatat untuk Eksekusi Berikutnya)**:
  1. *Dedicated Executive Dashboard Page*: Ditutup/dibatalkan atas arahan pengguna untuk mempertahankan identitas murni Conversational AI Assistant.
  2. **Ekspor PDF Siap Cetak**: Mode cetak laporan PDF eksekutif bertandatangan.
  3. **F6 Hardening Skala Besar**: Redis Distributed Rate Limiter & Distributed Schema Cache.
  4. **Eval LLM nyata untuk refine query (T-13 Item 1+2)**: buktikan model mematuhi blok `PREVIOUS QUERY` (modifikasi, bukan kueri baru) pada provider nyata — saat ini baru kontrak prompt yang diuji.
  5. **Audit & rampingkan panjang prompt `susun_prompt_vanna`**: template dasar 3.518 char (di atas ambang 2000 char) + 550 char blok `PREVIOUS QUERY` — owner memutuskan **DIBIARKAN** dulu (pre-existing, bukan regresi).
  6. **T-4, T-5, T-6b**: dipindahkan ke future work atas keputusan owner (fase T-13/MEDIUM-4 tidak menyentuhnya). **Definisi → §6 butir 7–9** (rekonstruksi 2026-09-23; T-7…T-12 ditutup di butir 10).
  7. **T-4 — mesin klarifikasi dimatikan (`HIGH`, integritas jawaban domain).**
     🔴 **Belum dikerjakan.**
     - *Gejala*: bypass disengaja di `vanna_engine.py:5267–5268` (`# 0.5. Cek Ambiguitas
       Domain Dealer (Bypassed: langsung eksekusi kueri analitik tanpa membajak alur)` →
       `ambiguitas = None`). Akibatnya `cek_ambiguitas_pertanyaan`
       (`clarification_engine.py`, diimpor di `vanna_engine.py:40`) **tidak pernah
       dipanggil**. Prompt ambigu (mis. `"2025"`, `"penjualan?"`) → sistem **menebak**
       domain/granularitas, bukan bertanya balik.
     - *Dampak*: user awam bisa menerima jawaban **domain salah** tanpa disadari. Kode
       klarifikasi lengkap ada di kedua sisi (backend `clarification_engine.py`; frontend
       `ClarificationCard.jsx`, dirender `UserWorkspace.jsx:233–239`) tetapi **mati** —
       backend tidak pernah mengirim `status="clarification_needed"`, sehingga cabang UI
       itu tidak pernah tercapai.
     - *Koreksi verifikasi*: catatan sesi menyebut `vanna_engine.py:4344-4346`; di HEAD
       `2ad7c7a` lokasinya **:5267–5268** (baris 4344 adalah `_kondisi_where`, tak terkait).
     - *Butuh keputusan owner*: hidupkan kembali klarifikasi (risiko: 1 panggilan balik
       menambah friksi/alur) atau hapus kode mati + `ClarificationCard` (risiko: kehilangan
       kemampuan tanya-balik). **Jangan dibiarkan "bypassed" tanpa keputusan** — ini
       satu-satunya alasan user awam bisa dapat jawaban salah domain.
  8. **T-5 — prompt LLM menyuruh jawab santai TANPA SQL (`HIGH`, aksesibilitas user awam).**
     🔴 **Belum dikerjakan.**
     - *Gejala*: aturan prompt Vanna butir 2 (`vanna_engine.py:404–408`) berbunyi *"If the
       user's input is a casual conversation, greeting, capability question, clarification,
       or question about concepts/terms that DOES NOT require querying database tables:
       DO NOT generate SQL."* Prompt seperti `"eh bengkel 2025 brp sih"` → LLM balas
       bertanya apakah bengkel yang dimaksud ada di game; `"data dong"` → LLM membahas
       BPS/Kaggle. Akar: deteksi "casual" (`_deteksi_...`, lihat `vanna_engine.py:2741`,
       `:2804`) menang atas kata kunci bisnis yang tipis.
     - *Dampak*: user awam berbahasa santai **gagal memakai sistem**; konteks dealer hilang
       dan jawaban keluar dari domain. Ini kebalikan dari tujuan platform.
     - *Butuh keputusan owner*: perkuat pra-deteksi (kata kunci bisnis mengalahkan
       "casual") atau tambah aturan prompt agar ragu → **tetap coba SQL**, bukan mengobrol.
       Perlu hati-hati: aturan ini juga yang mencegah sistem menyusun SQL untuk sapaan murni.
  9. **Item baru (eks T-6b) — builder internal tanpa filter batal/retur (`HIGH`, integritas angka bisnis).**
     🔴 **Belum dikerjakan.** Dibuka sebagai **item BARU dengan definisi eksplisit** (keputusan
     owner 2026-09-23), **bukan** diwarisi sebagai "T-6b".
     - *Latar*: T-6/HIGH-6 (`4935484`) menegakkan filter batal/retur **hanya** untuk SQL yang
       dihasilkan LLM + jalur replay SQL Memory + fanout (semua pemanggil
       `_terapkan_filter_batal_retur`, `vanna_engine.py:1094`). **Builder internal — SQL
       100% dari kode — tidak melewati filter tersebut**, mis. `susun_kueri_revenue_dealer`
       (`:4547`, UNION) dan `susun_kueri_komparasi_deterministik` (`:2599`).
     - *Konsekuensi*: jawaban revenue/komparasi pembelian kini menampilkan disclosure status
       `"missing"` → *"Angka ini mungkin termasuk transaksi batal/retur. Gunakan dengan
       hati-hati."* (`frontend/src/utils/filterBatalRetur.js:20–23`) — jadi **tidak
       difilter diam-diam**, tapi **angkanya masih salah**.
     - *Dampak*: user yang bertanya "revenue dealer 2025" menerima angka yang **termasuk
       transaksi batal/retur** disertai peringatan.
     - *Butuh keputusan owner*: (A) filter juga builder internal (risiko: **mengubah angka
       yang sudah diverifikasi** dan dipakai di laporan), atau (B) biarkan + andalkan
       disclosure (status quo). Ini keputusan **bisnis**, bukan teknis.
     - *Catatan tumpang tindih*: komentar "T-6: sisa" di `vanna_engine.py:4929–4933` merujuk
       **jalur replay SQL Memory**, bukan builder internal — jadi item ini **tidak**
       tumpang tindih dengan lingkup T-6 yang sudah ditutup.
 10. **T-7 … T-12 — DITUTUP: "tidak dapat direproduksi".** Enam ID ini hanya pernah dirujuk
     namanya sebagai "deferred"; **tidak ada definisi di repo** (bukan di `docs/`, riwayat
     commit, kode, test, `.hermes/`, `backup_*/`, maupun `docs/_uji/`). Petunjuk "T-7"…
     "T-12" yang muncul di `git log -S` hanyalah **false positive** (`Etc/GMT-7`,
     `Etc/GMT-10`, `Etc/GMT-12` di `backend/.venv/.../tzdata/zoneinfo` dan string
     `test-128`). Ditutup atas keputusan owner 2026-09-23 agar tidak menjadi **utang tak
     terukur** — **jangan** dicantumkan sebagai pekerjaan tertunda di laporan stakeholder.
     Bila notulen sesi lama ditemukan, buka kembali sebagai temuan baru dengan definisi
     eksplisit (ID → gejala → dampak), bukan sebagai "T-7…T-12".
 11. ~~**`TENANT_KB_TST_01` di `backend/seed_kb_3s.py` belum direkonsiliasi dengan KB live TST_01**~~
      ✅ **SELESAI 2026-09-24 (commit `da5bbcf`)** — konstanta `TENANT_KB_TST_01` dan
      `update_tenant_kb_tst01()` **dihapus** dari seed script (§3bn); `seed_kb_3s.py` kini
      **nol SQL ke tabel `tenants`**, dijaga `tests/test_seed_kb_tenant_isolation.py`.
      KB tenant dikelola admin panel/promosi; **bootstrap tenant baru** = jalankan
      `python scripts/apply_kb_tenant.py --branch <KODE> --confirm` (fail-closed, dry-run default).
      `srvt_faktur` tetap ada di allowlist live (19 tabel) — fix omzet servis §3bm aman.
      ~~Sisa (perubahan **data**, bukan kode): catatan kolom & glossary **live** masih memuat teks lama
      `SUM(srvt_wo.totalestimasibiaya)` — perbaikannya lewat admin panel.~~
      ✅ **SELESAI 2026-09-24 (§3bo)** — catatan kolom & glossary **live** TST_01 sudah bersih
      (SQL `jsonb_set`, guard fail-closed, backup + E2E Rp 14.650.498.858). Catatan: snapshot
      `SNAPSHOT_TST_01` di `apply_kb_tenant.py` kini basi ⇒ dry-run **FAIL-CLOSED exit 1**
      (disengaja; re-snapshot `--dump` bila perlu refresh).
      ✅ **Snapshot cabang kedua `SNAPSHOT_TST_02` ditambahkan 2026-09-24 (§3bp)** — KB live TST_02
      (19 tabel / 50 catatan / 9 glossary) kini identik kanonik dengan snapshot ⇒ dry-run
      `--branch TST_02` = **exit 0**. `--branch` + lookup multi-cabang sudah ada sejak §3bn
      (fase itu murni data + test, nol perubahan logika/guard).
- [ ] Pembersihan repo (menunggu waktu khusus): `git rm --cached frontend/test-results/.last-run.json`
      (file ter-track padahal sudah di .gitignore); 3 folder `backup_*` root dipindah ke arsip eksternal.

## 7. Cara menjalankan untuk uji manual

```powershell
docker compose up -d                    # postgres:15 (5433) + redis
cd backend; .venv\Scripts\python.exe init_db.py
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
cd ..\frontend; npm run dev             # http://localhost:5173
# akun: admin/admin123 · user_jkt/user123 (chat UI: login user_jkt)
```
