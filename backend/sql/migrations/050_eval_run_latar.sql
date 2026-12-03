-- Review 3.7: eval berjalan sebagai job latar, hasil disimpan per kasus, satu run berjalan per cabang.
-- status: berjalan (sedang memproses), selesai, terhenti (kuota habis atau proses terputus, kasus yang
-- sudah selesai tetap tersimpan), gagal (galat sebelum kasus pertama).
-- Run lama tanpa kolom ini dianggap selesai.
-- Indeks unik parsial menjadi kunci per cabang yang berlaku lintas worker.

ALTER TABLE eval_runs
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'selesai'
        CHECK (status IN ('berjalan', 'selesai', 'terhenti', 'gagal')),
    ADD COLUMN IF NOT EXISTS rencana_total INTEGER,
    ADD COLUMN IF NOT EXISTS alasan_berhenti TEXT,
    ADD COLUMN IF NOT EXISTS diperbarui_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    ADD COLUMN IF NOT EXISTS selesai_at TIMESTAMP WITH TIME ZONE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_eval_runs_satu_berjalan
    ON eval_runs (tenant_id) WHERE status = 'berjalan';
