# Berkontribusi

Aturan keras proyek ada di [AGENTS.md](AGENTS.md). Dokumen ini hanya mencatat alat bantu yang menjaga kualitas kode.

## Pemeriksaan sebelum commit (pre-commit)

Pasang sekali per klon:

```powershell
pip install pre-commit
pre-commit install
```

Hook berjalan otomatis di berkas yang di-stage; untuk semua berkas: `pre-commit run --all-files`. Isinya
(`.pre-commit-config.yaml`):

- higiene berkas: konflik merge, nama berkas bentrok huruf besar-kecil, YAML/JSON rusak, kunci privat, berkas > 1 MB;
- `ruff check` untuk `backend/` (aturan di `backend/pyproject.toml`);
- `gitleaks`: memindai rahasia pada berkas yang di-stage;
- larangan men-stage `.env`, `test-results/`, `playwright-report/`, dan `.claude/` (kecuali `.env.example` dan `env.contoh`).

CI menjalankan pemeriksaan yang sama (job "Pre-commit + gitleaks") dan memindai gitleaks ke seluruh riwayat.

## Lint backend (ruff)

```powershell
cd backend
.venv/Scripts/python.exe -m ruff check .
```

`ruff` hanya memeriksa (impor/nama tak terpakai atau tak terdefinisi, jebakan async, flake8-bugbear); kode tidak
diformat otomatis. Pengecualian per berkas dicatat dengan alasannya di `backend/pyproject.toml`. Jangan menambah
pengecualian baru untuk meluluskan kode baru: perbaiki kodenya, atau beri `# noqa: KODE - alasan` pada barisnya.

Temuan lama di berkas yang sedang dikerjakan sesi lain ditahan lewat `per-file-ignores` (blok terakhir di
`pyproject.toml`); hapus barisnya saat berkas itu selesai dirapikan.

## Temuan gitleaks lama

`.gitleaksignore` memuat sidik jari temuan riwayat yang sudah ditelaah dan tidak berbahaya. Rahasia sungguhan tidak
boleh dimasukkan ke sana: putar (rotate) rahasianya.
