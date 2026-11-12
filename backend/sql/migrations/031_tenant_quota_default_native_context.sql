-- Prompt native-context memakai +/-51k token (skema + KB + riwayat), sehingga
-- default kuota token 50.000 membuat panggilan AI pertama langsung ditolak
-- (token_quota_reservation_insufficient). Default baru: 2.000.000 token/hari.
ALTER TABLE tenants ALTER COLUMN daily_token_quota SET DEFAULT 2000000;

-- Hanya tenant yang masih memakai default lama yang dinaikkan. Nilai lain
-- dianggap keputusan admin dan tidak diubah.
UPDATE tenants
SET daily_token_quota = 2000000,
    updated_at = CURRENT_TIMESTAMP
WHERE daily_token_quota = 50000;
