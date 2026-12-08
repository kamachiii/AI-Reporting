-- Fase 1.4: zona waktu data per tenant.
-- Frasa relatif ("tahun ini", "bulan lalu", "hari ini") dihitung dari tanggal di zona ini, bukan jam server
-- aplikasi atau CURRENT_DATE database tenant. Terpisah dari quota_timezone (jendela kuota AI).
-- Nilai harus nama zona IANA; validasi isi dilakukan aplikasi (zoneinfo), kolom hanya membatasi panjang.

ALTER TABLE tenants
    ADD COLUMN IF NOT EXISTS zona_waktu_data VARCHAR(100) NOT NULL DEFAULT 'Asia/Jakarta'
        CHECK (char_length(zona_waktu_data) BETWEEN 1 AND 100)
