# AGENTS.md — DMS AI Platform

Kode dan tes adalah sumber kebenaran. Dokumen di `docs/` adalah referensi dan sejarah: buka hanya yang relevan
dengan tugas, dan cocokkan dengan kode sebelum mengikutinya. Versi panjang lama ada di
`docs/archive/AGENTS-LAMA-2026-12-04.md` (sejarah, bukan aturan).

## Aturan keras

- Data tenant hanya dibaca. Jangan mengubah data, indeks, atau izin database tenant/produksi.
- Jangan membuka atau mencetak `backend/.env`, password, API key, atau token. Jangan stage `.env`, output eval,
  Playwright, `test-results/`, atau `.claude/`.
- Semua SQL ke tenant lewat verifier (`app/services/query_verifier.py`): baca-saja, whitelist tabel/kolom per role,
  EXPLAIN dan batas baris/timeout. Jangan membuat jalur yang melewatinya.
- SQL aplikasi memakai parameter asyncpg (`$1`, `$2`), bukan f-string dari input pengguna.
- Provider dan model AI diatur pengguna lewat web (user > tenant > global). Jangan mengganti untuk meluluskan uji.
- Perubahan kebijakan akses (role, kategori, KB per role) menunggu keputusan pengguna.
- Migrasi: berkas baru di `backend/sql/migrations/` dengan rollback terpisah; jangan ubah migrasi yang sudah jalan.
- Jangan push. Commit atas nama pengguna, pesan bahasa Indonesia, tanpa baris atribusi (Co-Authored-By dan
  sejenisnya). Jangan menghapus tes atau rute untuk meluluskan gate.

## Peta kode

- Backend FastAPI + asyncpg (`backend/app`), frontend React/Vite (`frontend/src`; peta folder,
  komponen bersama, dan aturan modal di `frontend/README.md`, dijaga `frontend/tests/kesehatanKode.test.js`).
- Chat: `routers/chat.py` -> `services/vanna_engine.py` (orkestrasi) -> `services/agen/vanna_agen.py`
  (Agent Vanna, tool `run_sql`, verifier, prompt). Selalu Vanna; mesin Tier 1/2, SQL memory, `query_planner`, dan
  `sql_composer` sudah dihapus. Pemanggil LLM dan resolusi config AI ada di `services/llm_config.py`; galat jalur
  chat (`AIConfigError`, `PlanningError`, `SqlComposerError`) di `services/galat_domain.py`.
- Gerbang verifier ada dua jenis:
  - keamanan: `query_verifier.verify_query` (tidak boleh dilonggarkan);
  - makna: `vanna_agen.periksa_makna_sql` -> `result_shape_guard.py` (aturan bentuk hasil, periode, transaksi
    valid). Gerbang makna boleh diubah, tetapi ukur dulu dengan korpus (lihat bawah).
- Engine sumber: profil per engine di `services/dialek/` (kutip identifier, cakupan skema, aturan huruf, SQL
  introspeksi, cek akun baca-saja, flag verifier). Tanya ke profil (`config.profil`, `dialek(engine)`), jangan
  membandingkan nama engine; `test_kesehatan_kode.py` menahan perbandingan literal di nol.
- KB tenant: kolom `tenants.knowledge_base`; konteks prompt disusun di `services/vanna_context.py` dan
  `services/agen/kb_context.py`.
- Katalog data (dataset + metrik buatan admin): tabel `dataset`, `metrik`, `objek_deskripsi`;
  runtime `services/katalog_runtime.py`, aktif secara bawaan (`KATALOG_RUNTIME_ENABLED=false` mematikannya).

## Menjalankan lokal (PowerShell)

```powershell
cd "D:/project-kamil/AI-Reporting"; docker compose up -d
cd backend; .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
cd frontend; npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Satu environment Python: `backend/.venv`. Dependency: `pip install -r requirements-dev.txt -c constraints.txt`.

## Menguji: mulai dari yang gratis

1. Tes unit/kontrak (gratis), dari `backend/`:
   - `.venv/Scripts/python.exe -m pytest tests/ -q -p no:cacheprovider`
   - gate CI: `-m contract`, `tests/test_route_snapshot.py`, `tests/test_contract_inventory.py`
   - `tests/test_kesehatan_kode.py` (contract) menahan ukuran modul, `except Exception`, siklus impor, perbandingan
     engine literal, regex gerbang, dan tambalan per kasus (rujukan run/kasus, koreksi isian model, jenis
     tolakan ke model, aturan gerbang makna) agar tidak naik; turunkan batasnya saat angka membaik.
   - Jangan menambal kasus yang gagal di satu run hidup: model yang sama bolak-balik lulus/gagal antar-run.
     Perbaiki hanya kelas kesalahan yang muncul di >= 2 run atau audit trafik nyata, dengan tes tanpa model, dan
     dengan menghapus kelasnya (pilihan tertutup di skema tool, jalur dipilih aplikasi), bukan menambah
     penanganan khusus.
   - Kelas kegagalan dibaca dari audit (gratis): `scripts/laporan_kegagalan.py --cabang TST_01 --hari 7`
     (`--sejak-id N` untuk mengukur sesudah perubahan, `--tanpa-eval` untuk trafik nyata). Yang ditangani hanya
     kelas berstatus LAYAK.
   - frontend dari `frontend/`: `npm.cmd test`, `npm.cmd run lint`, `npm.cmd run build`
2. Gerbang makna (gratis, tanpa model): `scripts/korpus_gerbang.py`.
   - `bangun` sekali (SQL kandidat dari audit, diberi label lewat SQL acuan golden set, baca-saja);
   - `ukur --simpan sebelum.json`, ubah kode, lalu `ukur --banding sebelum.json`.
   - Label "benar" berarti cocok di data TST_01. Gerbang definisi (batal/retur, dasar tanggal pembelian) bisa
     tampak "menolak benar" hanya karena datanya kebetulan sama; jangan dilonggarkan atas dasar itu.
3. Ukuran prompt (gratis): `scripts/ukur_prompt.py --tanya "..."` merekam payload model tanpa memanggil provider.
4. Model hidup (berbayar), dari kecil ke besar:
   - `scripts/jalankan_eval.py --akun tester01 --kasus 18,19` untuk kasus yang terdampak;
   - `--asap` (15 kasus, satu per kategori) setiap prompt, model, atau gerbang berubah;
   - set penuh `--ulang 3` hanya saat ganti model atau sebelum rilis. Hentikan begitu putaran pertama jelas turun.
   - Akun eval `tester01` (akun bawaan tidak berhak ke semua tabel).

HTTP 200 atau verifier lolos bukan bukti angka benar: cocokkan hasil dengan query baca-saja.
