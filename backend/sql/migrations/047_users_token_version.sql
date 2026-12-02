-- 047: versi token per akun (review 1.15). JWT membawa klaim tv. Ganti password atau nonaktifkan akun menaikkan
-- versi sehingga token lama (termasuk yang dicuri) langsung ditolak, tanpa menunggu kedaluwarsa.
ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0;
