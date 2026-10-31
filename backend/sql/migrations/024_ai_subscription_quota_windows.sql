ALTER TABLE tenants
    ADD COLUMN IF NOT EXISTS quota_period TEXT NOT NULL DEFAULT 'daily'
        CHECK (quota_period IN ('daily', 'weekly', 'monthly')),
    ADD COLUMN IF NOT EXISTS quota_reset_time TIME NOT NULL DEFAULT TIME '00:00',
    ADD COLUMN IF NOT EXISTS quota_timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta',
    ADD COLUMN IF NOT EXISTS quota_manual_reset_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS monthly_cost_quota_usd NUMERIC(20,8)
        CHECK (monthly_cost_quota_usd IS NULL OR monthly_cost_quota_usd > 0),
    ADD COLUMN IF NOT EXISTS subscription_starts_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS subscription_ends_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS subscription_grace_days INTEGER NOT NULL DEFAULT 0
        CHECK (subscription_grace_days BETWEEN 0 AND 30),
    ADD COLUMN IF NOT EXISTS subscription_suspended BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_quota_period_check;
ALTER TABLE tenants ADD CONSTRAINT tenants_quota_period_check
    CHECK (quota_period IN ('daily', 'weekly', 'monthly'));
ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_quota_reset_time_check;
ALTER TABLE tenants ADD CONSTRAINT tenants_quota_reset_time_check
    CHECK (quota_reset_time >= TIME '00:00' AND quota_reset_time < TIME '24:00');
ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_subscription_grace_days_check;
ALTER TABLE tenants ADD CONSTRAINT tenants_subscription_grace_days_check
    CHECK (subscription_grace_days BETWEEN 0 AND 30);
ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_monthly_cost_quota_usd_check;
ALTER TABLE tenants ADD CONSTRAINT tenants_monthly_cost_quota_usd_check
    CHECK (monthly_cost_quota_usd IS NULL OR monthly_cost_quota_usd > 0);
