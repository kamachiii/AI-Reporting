ALTER TABLE tenants
    DROP COLUMN IF EXISTS quota_period,
    DROP COLUMN IF EXISTS quota_reset_time,
    DROP COLUMN IF EXISTS quota_timezone,
    DROP COLUMN IF EXISTS quota_manual_reset_at,
    DROP COLUMN IF EXISTS monthly_cost_quota_usd,
    DROP COLUMN IF EXISTS subscription_starts_at,
    DROP COLUMN IF EXISTS subscription_ends_at,
    DROP COLUMN IF EXISTS subscription_grace_days,
    DROP COLUMN IF EXISTS subscription_suspended;
