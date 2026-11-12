# Panduan Mengubah Guard & Validator Tanpa Membuat Pengguna Sering Gagal

Dokumen ini mengatur cara memperlakukan **penjaga (guard)** di pipeline AI: `sql_guard`,
`result_shape_guard`, verifier SQL, dan validasi ringkasan (`summary_validation`).
Tujuannya satu: penjaga tetap ketat, tetapi pengguna tidak terjebak melihat pesan
"Nilai belum ditampilkan" / "Hasil Parsial" untuk jawaban yang sebenarnya benar.

## Prinsip dasar

1. **Jangan melonggarkan guard.** Bila output yang benar ditolak, yang kurang adalah
   *bukti* atau *konteks*, bukan kelonggaran aturan.
2. **Fail-closed tetap berlaku.** Menolak lebih aman daripada menampilkan angka palsu.
   Karena itu penolakan wajib **terukur**, bukan tersembunyi.
3. **Setiap penolakan punya alasan mesin.** `summary_validation.decision` +
   `summary_validation.reason` masuk audit; alasan generik seperti "tidak cocok"
   menyulitkan diagnosis.
4. **Bukti diambil server-side** untuk peran non-admin. Router menyensor `sql`
   dan `rows` ke klien, jadi bukti tidak boleh diambil dari payload klien.
5. **Angka turunan adalah bukti, asalkan dihitung dari nilai yang sudah sah.**
   Selisih antar putaran (`_selisih_antar_putaran`) dan total seluruh baris pada
   bucket lengkap & disjoint (`_total_seluruh_baris`) boleh masuk `allowed_numbers`
   — bukan dengan melonggarkan validator, melainkan dengan menyuplai operannya.
   Hitung tiap jenis metrik (kuantitas/uang) terpisah: jawaban `COUNT(*)` tanpa
   kolom uang tidak boleh kehilangan bukti selisih hanya karena uang tidak ada.
   Kasus wajib dikunci di tes: turunan benar → terima, selisih salah → tolak,
   arah salah → tolak, tanpa bukti putaran sebelumnya → tolak.

## Tiga jalur keputusan ketika guard menolak output yang benar

| Jalur | Kapan dipakai | Contoh nyata | Konsekuensi |
|---|---|---|---|
| **A. Tambah bukti eksplisit** | Angka benar memang ada di hasil, tetapi tidak diketahui validator (mis. angka putaran sebelumnya) | `narrative_comparisons.previous_result_evidence()` + `_bukti_putaran_sebelumnya()` di `vanna_engine.py` | Angka putaran sebelumnya hanya masuk `allowed_numbers` bila narasi memuat penanda komparatif — guard tetap menolak komparasi tanpa bukti |
| **B. Perbaiki hulu (prompt)** | Model menghasilkan klaim yang tidak pernah ada di data (tanggal "hari ini", persentase, "tahun berjalan") | `NARRATIVE_EVIDENCE_INSTRUCTION` di `poc_vanna/02d_generate_withkb_verifier.py` | Menurunkan frekuensi penolakan tanpa menyentuh guard |
| **C. Biarkan ditolak + ukur** | Klaim memang tidak dapat dibuktikan dari data mana pun | metrik `summary_validation` di `/admin/ai-metrics/overview` | Pengguna tetap menerima hasil query + catatan; tim memantau tren penolakan |

Jangan memilih jalur keempat yang pernah dicoba dan dibatalkan: **menghapus kalimat
komparatif yang tidak berbukti**. Cara itu melemahkan guard dan langsung menggagalkan
49 tes kontrak (`tests/test_clickhouse_demo_narrative_comparisons.py`), serta
menyembunyikan kesalahan model alih-alih melaporkannya.

## Anti-pola yang dilarang

- Menghapus atau memotong kalimat yang gagal divalidasi, lalu menampilkan sisanya
  seolah tidak ada masalah.
- Menambahkan angka/tahun ke `allowed_numbers` tanpa syarat, hanya agar lolos.
- Mengirim `sql`/`rows` mentah ke klien non-admin demi "menyediakan bukti".
- Menulis regex guard melalui heredoc/skrip (mis. `str.replace`): urutan `\b` bisa
  rusak menjadi byte backspace sehingga guard tidak pernah cocok. Tulis lewat patch
  editor, lalu cek `repr()` hasilnya.
- Menaruh `Decimal` di diagnostics/audit. Konversi ke `float` di batas serialisasi.

## Alur kerja standar

1. **Sebelum commit** — jalankan kontrak guard saja (cepat):

   ```bash
   cd backend && ./.venv/Scripts/python.exe -m pytest -m contract -q
   ```

   Seluruh tes guard/validator lama ditandai `pytest.mark.contract`; `pytest -q` biasa
   tetap menjalankan semuanya, jadi tidak ada tes yang hilang.

2. **Sesudah backend dijalankan** — smoke end-to-end dua putaran:

   ```bash
   cd backend
   SMOKE_USERNAME=<akun> SMOKE_PASSWORD=<sandi> \
   SMOKE_TENANT_DSN=postgresql://... SMOKE_CORE_DSN=postgresql://... \
   ./.venv/Scripts/python.exe scripts/smoke_chat.py
   ```

   Yang diperiksa: HTTP 200 pada kedua putaran, angka unit/omzet sama dengan ground
   truth (query SQL langsung bila DSN diisi, konstanta dataset demo bila tidak),
   ringkasan lintas-putaran tidak jatuh ke pesan "belum ditampilkan", tahun pembanding
   tetap disebut, dan audit mencatat `accepted`. Tambahkan `--abaikan-ringkasan` bila
   ingin memisahkan kegagalan kualitas model dari kegagalan wiring pipeline.

3. **Rutin / on-call** — pantau jendela 7 hari:

   ```bash
   curl -s -H "Authorization: Bearer <token-admin>" \
     http://127.0.0.1:8000/admin/ai-metrics/overview | jq '.summary_validation, .guard_retries'
   ```

   - `summary_validation.accept_rate` turun tajam → ada klaim model baru yang tak
     berbukti (jalur B) atau bukti yang perlu disuplai (jalur A).
   - `top_rejection_reasons` menunjukkan `unsupported_numbers`/`unsupported_money`
     mendominasi → periksa `rejected_numbers` pada audit terbaru.
   - `guard_retries.attempted` vs `recovered` menunjukkan apakah ulangan otomatis
     menyelamatkan tab: `recovered` tinggi = gangguan provider sesaat; `attempted`
     tinggi tetapi `recovered` rendah = perlu perbaikan hulu, bukan ulangan.

## Checklist perubahan guard

- [ ] Ada tes kontrak dua sisi: **output valid → diterima**, **output salah → ditolak**,
      **tanpa bukti → ditolak**. Tulis ketiganya lewat `tests/contract_helpers.py`
      (`KontrakGuard.terima` / `.tolak` / `.tolak_tanpa_bukti`), yang juga memastikan
      `decision` dan pesan penolakan yang dilihat pengguna tidak saling bertentangan
      (contoh pemakaian: `tests/test_cross_turn_comparison_summary.py`).
- [ ] Tidak ada tes yang dihapus/dilemahkan untuk meluluskan perubahan.
      `tests/test_contract_inventory.py` menjaga ratchet: modul kontrak baru wajib
      terdaftar, penanda `contract` tidak boleh dilepas, dan jumlah tes per modul
      tidak boleh turun (`tests/contract_inventory.json`).
- [ ] Daftar rute API sesuai kebijakan. `tests/test_route_snapshot.py` membandingkan
      seluruh rute dengan `tests/snapshots/api_routes.txt`, memastikan rute inti tetap
      ada, dan menolak hidupnya kembali endpoint mesin memori lama. Perubahan rute yang
      disengaja: `ROUTE_SNAPSHOT_UPDATE=1 pytest -q tests/test_route_snapshot.py`.
- [ ] Penolakan mengisi `decision` dan `reason` yang spesifik di diagnostics.
- [ ] Semua nilai di diagnostics JSON-serializable (`float`, bukan `Decimal`).
- [ ] Bukti untuk non-admin diambil dari `messages`/server, bukan dari payload klien.
- [ ] `pytest -m contract -q` hijau (gate wajib di CI), lalu suite penuh hijau sebelum deploy.
- [ ] Setelah deploy: `scripts/smoke_chat.py --matriks-frasa` lulus, dan metrik
      `summary_validation` tidak memburuk dibanding sebelum perubahan.

## Berkas rujukan

| Area | Berkas |
|---|---|
| Ringkasan & bukti lintas putaran | `app/services/vanna_engine.py` (`_ringkasan_vanna_sdk_aman`, `_bukti_putaran_sebelumnya`), `app/services/narrative_comparisons.py` |
| Angka turunan (selisih & total bucket) | `vanna_engine.py`: `_selisih_antar_putaran`, `_total_seluruh_baris`, `_satu_nilai` |
| Guard SQL & bentuk hasil | `app/services/sql_guard.py`, `app/services/result_shape_guard.py` |
| Instruksi hulu ke model | `poc_vanna/02d_generate_withkb_verifier.py` (`NARRATIVE_EVIDENCE_INSTRUCTION`) |
| Ulangan otomatis | `vanna_engine.py`: `_kegagalan_generasi_tanpa_sql`, `_tab_perlu_diulang` |
| Metrik penolakan & ulangan | `app/routers/admin/ai_metrics.py` (`/overview`) |
| Smoke end-to-end | `backend/scripts/smoke_chat.py` |
| Utilitas kontrak 3 kasus | `backend/tests/contract_helpers.py` |
| Tes kontrak | `pytest -m contract` (penanda `contract` terdaftar di `tests/conftest.py`) |
