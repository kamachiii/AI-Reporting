# Konteks native Vanna dan perbaikan berdasarkan bukti

Status 2026-10-09: implementasi inti sudah diterapkan di working tree feat/vanna-poc.
Store native, state terpisah, klarifikasi, bukti kegagalan dan hardening KB diuji
lokal. Hasil serta pekerjaan tersisa berada di PROGRES §3cm. Bagian diagnosis
berikut tetap merupakan catatan kondisi sebelum perubahan, bukan status terbaru.
Pemeriksa makna SQL dinonaktifkan sementara pada environment lokal melalui
VANNA_ANSWER_CHECKS_ENABLED=false. Security SQL, EXPLAIN, read-only, timeout,
cap baris dan kepemilikan rujukan tetap aktif. SQL Memory otomatis tetap nonaktif.

## 1. Hasil mempelajari mekanisme percakapan lain

Dokumentasi publik OpenAI menjelaskan bahwa panggilan model stateless dapat
menerima history, atau menggunakan conversation/session ID yang persisten.
LangChain memisahkan history/state per thread dan menyimpannya melalui
checkpointer berbasis database. Sumber-sumber ini membuktikan pola publik API/
framework, bukan detail internal produk ChatGPT yang tidak dipublikasikan.

- https://developers.openai.com/api/docs/guides/conversation-state
- https://developers.openai.com/api/docs/guides/agents/running-agents
- https://docs.langchain.com/oss/python/langchain/short-term-memory

Vanna memiliki interface ConversationStore, dengan create/get/update/delete/list
dan get yang menerima user. Kode SDK terpasang 2.0.2 dikonfirmasi memiliki
messages berbentuk user/assistant/tool, tool_calls serta tool_call_id.
Jika store tidak diberikan, Agent membuat MemoryConversationStore baru.

- https://github.com/vanna-ai/vanna/blob/main/src/vanna/core/storage/base.py
- https://github.com/vanna-ai/vanna/blob/main/src/vanna/core/agent/agent.py
- Local: backend/.venv/Lib/site-packages/vanna/core/storage/{base,models}.py

Integrasi saat ini membangun Agent/store baru per pertanyaan, memakai ID POC
sementara, mengambil 12 pesan aplikasi dan menyusun empat pesan terakhir
sebagai teks. Pilihan tersimpan di request_context direkonstruksi lagi dengan
parser teks. Penyimpanan UI dan memori native Agent belum menjadi alur yang sama.
Mengganti provider atau menambah kata kunci tidak memperbaiki struktur tersebut.

## 2. Solusi konteks yang diusulkan

Gunakan adapter ConversationStore resmi Vanna ke PostgreSQL core existing.
Setiap chat memakai ID tetap terkait conversation aplikasi, user dan tenant.
Fanout memiliki sub-conversation per domain di bawah conversation induk yang
sama, menerima permintaan induk/proyeksi domain dan tidak berbagi history
secara global dengan tab atau chat lain.

Alur membuka chat A/B:

1. Frontend mengirim ID chat yang dipilih; backend memvalidasi user/branch.
2. Store memuat transcript native chat itu: user, assistant, panggilan tool dan
   hasilnya, dengan batas konteks berbasis token.
3. Vanna menerima pesan baru sebagai role user terpisah dan memakai conversation
   ID tersebut. Jangan sekaligus menambahkan replay history lama ke pesan baru.
4. Store menyimpan perkembangan turn dan tool. UI existing tetap memuat history
   dari endpoint aplikasi; agent tidak menggunakan isi chat lain.

Semua history disimpan di DB, tetapi tidak dikirim seluruhnya tanpa batas.
Permintaan aktif, pilihan klarifikasi dan hasil yang dirujuk tetap tersedia
di luar potongan transcript terbaru. Hasil tool besar memakai bukti ringkas
dan reference ID yang dapat diambil kembali, tidak dianggap sampel lengkap.
Compaction menjaga pasangan tool call/result serta provenance pilihan penting.
Tidak memakai SQL Memory replay/contoh otomatis atau mengirim data ke layanan
penyimpanan provider baru. Provider/model tetap konfigurasi web.

History lama dibootstrap dari pesan/data yang memang tersedia; jangan mengarang
tool call historis. Hindari duplikasi pesan antara store native dan history UI.
Pemindahan dari jalur lama harus bisa dimatikan kembali bila regresi ditemukan.

## 3. Klarifikasi dan kegagalan

Gunakan metadata terstruktur pada tool existing agar AI menyatakan slot yang
ambigu/pilihan yang diterima, berdasarkan pesan asli dan transcript. Backend
mengikat slot ke permintaan yang sedang ditanyakan. Metadata hasil parser
yang kosong berarti "parser belum mengetahui", bukan bukti pengguna ambigu.
AI tetap menafsirkan bahasa bebas melalui Agent yang sama, tanpa planner baru.

Pilihan tidak menunggu SQL berhasil agar tersimpan. State menyimpan active
request, pending clarification, last successful result dan failed operation
secara terpisah, dengan revision/source message ID. Failure tidak mempromosikan
hasil lama menjadi sukses baru dan tidak menghapus pilihan pengguna.

Pengaman regresi: jawaban singkat/parafrasa/negasi, perubahan topik, koreksi satu
domain, beberapa slot ambigu, dua chat yang diselingi, refresh, restart backend,
history panjang, timeout/cancel, request bersamaan, isolasi user/tenant dan history
lama. Pilihan yang sudah lengkap tidak ditanyakan ulang; pilihan yang masih
ambigu ditanya spesifik. Kepemilikan/izin dibaca dari konfigurasi saat ini,
bukan role lama yang tersimpan di transcript.

## 4. Ranking dan OTHER

Nyatakan dasar ranking, populasi, per-periode/gabungan, arah, jumlah, ties, dan
OTHER sebagai bagian pemahaman yang sama dengan SQL serta penyajian. AI membuat
SQL; backend tidak mengganti SQL atau angka secara diam-diam. Data sumber menjadi
acuan pengujian, bukan penilaian AI lain.

OTHER adalah komplemen dari kelompok terpilih pada populasi dan filter yang
sama. Regresi mencakup negasi, top N lebih besar dari jumlah kelompok, ties,
NULL/model tanpa mapping, setiap tahun, ranking gabungan, nominal vs unit,
multi-domain, populasi berbeda dan metrik tidak aditif. Unit/nilai dapat dijumlah
bila aditif dan kelompok tidak tumpang tindih; AVG/rasio/distinct memerlukan
perhitungan sumber, bukan penjumlahan sembarang. Zero untuk anggota tidak hadir
tidak dianggap bukti transaksi bernilai nol.

Pengujian SQL harus mengikat ranking yang benar-benar dipakai, bukan window
dummy. CASE dan UNION yang terbukti bounded harus setara dengan EXTRACT.
Saat ini pemeriksaan tersebut off, sehingga perilaku baru dinilai melalui
source matching dan audit tanpa ToolRejection dari checker lama.

## 5. KB: pisahkan pengetahuan dari kebijakan akses

Penyebab spesifik yang direproduksi: muat_kb_gabungan mengolah entri, lalu
_sc_berperan menangkap exception apa pun dan mengganti kb/denylist dengan kosong.
Simulasi global row rusak memicu jalur itu. Gangguan fetch global sendiri
memakai fallback tenant di muat_kb_gabungan dan pada probe mempertahankan
denylist. Jangan menyamakan kedua jalur failure.

Probe bentuk entri global di core lokal saat pemeriksaan tidak menemukan
content NULL/metadata atau kb_review berbentuk salah. Belum terbukti bahwa
failure KB ini pernah terjadi di percakapan tester01.

Solusi berlapis:

- Muat dan validasi kebijakan akses tenant/role secara independen dari retrieval
  teks KB. Error KB tidak mengubah izin. Konfigurasi akses tidak diperluas atau
  dipersempit dalam fase ini.
- Kebijakan akses rusak/tidak dapat diverifikasi menghentikan akses dengan error
  metadata. Jangan memperlakukan parser gagal sebagai denylist kosong yang sah.
- Validasi dokumen per entri. Entri rusak dikarantina/dicatat dengan ID/sumber;
  entri sehat tetap dapat dipakai. Hindari membuat semua pertanyaan gagal karena
  satu catatan opsional rusak.
- Knowledge yang dibutuhkan tetapi gagal dimuat dilaporkan sebagai technical
  metadata failure, tidak disamarkan sebagai ambiguitas pengguna. Definisi bisnis
  yang belum disahkan tetap memerlukan klarifikasi yang spesifik.
- Simpan versi/sumber KB dan health retrieval di audit. Bila memakai cache,
  key mencakup tenant/revisi/izin, serta invalidasi saat perubahan. Cache lama
  tidak boleh menghidupkan kembali izin yang sudah dicabut.
- Regresi mencakup global fetch gagal, dokumen rusak, tenant JSON/ACL rusak,
  merge gagal, cache invalid/stale dan isolasi tenant. Tidak menguji akses
  terlarang dengan data sensitif nyata.

## 6. Bukti penonaktifan dan pekerjaan yang belum selesai

Local runtime-config mengembalikan answer_checks_enabled=false dan
sql_security_checks_enabled=true. Switch default kode tetap true untuk
pemasangan baru. API/provider/SQL Memory/statement_timeout tidak diganti.

E2E baru tester01/TST_01, conversation 3670/audit 10865: satu panggilan AI,
2,615 detik tahap total, 18.740 token provider, 22 baris, HTTP 200. SQL memilih
top 10 gabungan meski diminta ranking terpisah. OTHER 2024 sesuai 49 unit,
OTHER 2025 salah 15 unit versus acuan terpisah 14; BR-V E CVT terpilih menggantikan
All New Civic RS CVT. Total 952/350 tetap sama. Jadi mode off berhasil menghilangkan
blokir mekanis, tetapi E2E **belum lulus ketepatan ranking**. Ini tidak digunakan
untuk menyatakan masalah konteks/AI sudah selesai.

Artefak lokal: output/answer-checks-off-e2e.json,
answer-switch-e2e-source-match.json, kb-failure-exact-path.json,
kb-current-shape-check.json. Implementasi store/clarification/ranking/KB di atas
belum dilakukan. Kelulusan memerlukan suite lengkap dan source/browser matching
setelah implementasi, termasuk kasus perilaku yang harus tetap utuh.

## 7. Penajaman setelah pemeriksaan lanjutan pengguna

### Pilihan penyimpanan dan alternatif

Untuk stack existing dan provider OpenAI-compatible yang dapat diganti melalui
web, adapter native Vanna ke PostgreSQL core paling sesuai dibanding hanya
menyimpan proses di RAM atau bergantung pada API conversation milik provider
tertentu. Core saat ini lokal port 5433. `conversations`/`messages` tetap history
UI; state/transcript SDK memerlukan penyimpanan terpisah yang terikat conversation
tersebut, misalnya `vanna_conversation_states`. Nama/skema ini masih usulan,
bukan tabel yang sudah dibuat. Database dealer tetap jalur pembacaan data.

Ada dua pengait yang wajib diperbaiki bersamaan: ResolverSederhana sekarang
memberi user ID `poc-vanna-{request_id}` yang berubah setiap permintaan, serta
send_message memakai `poc-m10-q{idx}` dalam store baru. Mengganti store saja tidak
cukup karena lookup SDK dibatasi user ID. ID user harus stabil dari principal
terautentikasi, conversation ID terkait chat/domain yang sah, dan store memvalidasi
user/branch saat get/update/delete/list. Permission saat ini tetap dimuat ulang.
Perubahan ID juga memerlukan perapihan artefak SQL per request agar cleanup
stable-user directory tidak menghapus artefak request lain yang bersamaan.

### Penolakan lain yang masih perlu ditangani

Inventaris 120 audit terakhir tester01/TST_01 (10865 sampai 9632, termasuk traffic
QA) menunjukkan audit yang mengandung gate intent 16, ambiguity 10, explain 3,
profil 2 dan kesalahan argumen tool 2. Kategori dapat bertumpang tindih; status
success juga dapat memuat repair atau respons klarifikasi, bukan selalu data
yang sepenuhnya berhasil. Ini bukan failure rate traffic manual murni.

Profil menolak RANK pada 9970 serta NullSafeNEQ/IS DISTINCT FROM pada 9921.
Keduanya konstruksi baca PostgreSQL yang sah; penambahan kemampuan harus berupa
profil versi baru dengan penerimaan/penolakan berpasangan dan katalog keamanan,
bukan menonaktifkan seluruh proteksi. EXPLAIN juga menemukan alias tidak sah,
GROUP BY invalid dan estimasi cost 134548 melampaui budget 100000. Penolakan
cost belum terbukti terlalu ketat: actual duration/plan workload tersebut belum
diukur pada fase ini. Jangan menaikkan budget berdasarkan estimasi saja.

Sumber primer:
- https://www.postgresql.org/docs/current/functions-window.html
- https://www.postgresql.org/docs/current/functions-comparison.html

### Ranking/OTHER: sumber penyimpangan dan perubahan yang dibutuhkan

Pada permintaan lengkap audit 10865, pengguna sudah meminta ranking terpisah,
tetapi request_context memberi ranking.cohort=null. SQL lalu memakai `top10`
yang GROUP BY model dan SUM(unit) atas kedua tahun. Kehilangan tahun pada tahap
seleksi mengubah populasi ranking; pemisahan baris tahun di akhir tidak memperbaiki
seleksi itu. Data sumber dan label periode memang benar, tetapi daftar 2025 salah.

AI harus menghasilkan pilihan ranking dan SQL dari pemahaman yang sama melalui
tool existing pada panggilan Agent yang sama. Gunakan metadata interpretasi yang
terstruktur dan provenance pesan, tanpa planner provider baru atau SQL pengganti
backend. Parser yang tidak mengenali kalimat tidak boleh menentukan bahwa
pengguna belum memilih. Native transcript memulihkan konteks multi-turn;
kesalahan single-turn ini tetap memerlukan penyelarasan interpretasi/SQL.

Untuk query yang diminta, seleksi top N harus per tahun (partisi tahun atau
seleksi bounded per tahun yang setara), dan OTHER dihitung dari anggota sisa
pada tahun itu. Ranking period_unit harus dipisahkan dari output grain. Probe
"perbulan" setelah "top 10 setiap tahun" menunjukkan replace_grouping saat ini
menghapus "setiap tahun" dan membuat cohort=null lagi. Mengubah grain tampilan
tidak boleh mengubah populasi ranking yang telah dipilih.

Tambahan regresi: identitas kelompok versus nama yang sama, tie-break yang stabil,
NULL/unmapped, negasi, top N melebihi kelompok, hasil kosong, filter per domain,
metrik aditif versus DISTINCT/rasio, dan tiga bentuk penyajian + export. Acuan
per model/tahun serta total populasi diperiksa bersama, tidak hanya total 952/350.

### Menjawab pertanyaan tentang kegagalan

Probe "kenapa bisa error?" dan "kenapa gagal?" dikenali sebagai penjelasan hasil,
tetapi setelah technical_failure latest_result_context memang kosong. State
gagal saat ini hanya memiliki pesan generik/error_kind, tanpa rujukan audit yang
dapat dipakai sebagai bukti penjelasan. "Coba lagi" dan "masing masing" juga
kehilangan request di probe. Ini belum diperbaiki.

Simpan failure_context berisi operation/request ID, query/audit ID, tahap,
kode sebab yang aman, status eksekusi, domain/periode dan bagian parsial. Raw
secret/error provider/DSN/SQL terlarang tidak diberikan ke pengguna atau prompt.
Perluas tool percakapan existing untuk menjelaskan kegagalan dari bukti ini,
tanpa SQL bisnis baru atau mengarang penyebab. Contoh alias/GROUP BY invalid:
"Query yang dibuat AI tidak sah terhadap PostgreSQL pada bagian pengurutan.
Ranking belum berhasil diambil. Pilihan tahun dan ranking tetap tersimpan."
Pernyataan terakhir hanya diberikan bila pilihan memang tersimpan lengkap.

Jika provider masih tidak dapat dihubungi, tampilkan fakta kegagalan yang sudah
tersimpan dengan template aman; jangan meminta provider yang sedang gagal untuk
menjadi satu-satunya cara menjelaskan kegagalannya. Retry data merupakan operasi
terpisah atas active request dan menggunakan AI yang dikonfigurasi, tanpa replay
SQL Memory. Rujukan hasil sukses lama digunakan hanya bila pengguna merujuknya.

Artefak pemeriksaan baru: output/tester01-verifier-categories.json,
ranking-failure-context-probes.json, inspect_verifier_categories_tester01.py,
probe_ranking_and_failure_context.py. Tidak ada perubahan kode aplikasi/commit
baru pada pemeriksaan lanjutan ini.

## 8. Temuan lanjutan dan status 2026-10-09

Audit tester01 menemukan pola jumlah `ambil 10 teratas` terlewat oleh parser,
sehingga Vanna dapat mengusulkan cohort bersama tanpa klarifikasi di satu sesi,
sementara sesi lain bertanya. Parser sekarang menangkap bentuk itu. Kebutuhan
klarifikasi dihitung dari request awal sebelum AI mengisi `request_interpretation`;
slot hanya dapat dilengkapi oleh jawaban pada klarifikasi yang tersimpan.
Regresi unit menguji kedua jalur tersebut.

Audit SQL 11142 menemukan SQL yang benar ditolak karena resolver kolom tidak
mengikuti scope CTE untuk `SELECT *` dalam UNION. Resolver kini menggunakan
binding lexical sqlglot, mengembangkan kolom derived, dan menguji shadowing CTE
terhadap denylist. SQL fisik `SELECT *` dinormalisasi menjadi kolom skema efektif,
agar kolom yang disembunyikan role tidak ikut diambil dari tabel PostgreSQL.
Profil aktif V9 mencatat perubahan ini; batas SQL depth 32 tetap aktif. CTE
ranking dangkal bercabang/bergabung (hingga 6 pada contoh audit) dibolehkan dengan
batas plan eksplisit; rantai CTE dalam tetap ditolak.

EXPLAIN ANALYZE audit 11142 pada TST_01 lokal: query lolos profile V9, plan cost
2283.53, 12 baris, execution ~33 ms. Dua E2E tester01 fresh-session menanyakan
pilihan cohort secara konsisten; pemilihan per periode dan tanpa OTHER cocok
dengan acuan per model/tahun, baik output long maupun pivot. Ringkasan bukti,
tes penuh terbaru, serta batas TST_02/production dicatat pada PROGRES §3cm.

Masih terbuka: verifier tetap strict untuk operator/konstruksi yang belum
ditambahkan (misalnya RANK dan `IS DISTINCT FROM`); tampilan dua tabel belum
didukung; sesi browser aktual perlu diulang setelah profil V9; full pytest saat
fase ini masih harus dipastikan hijau sebelum status penutupan diperbarui.
