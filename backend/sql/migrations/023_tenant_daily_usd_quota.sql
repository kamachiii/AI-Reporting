-- Optional daily USD estimate quota per tenant/branch in the local core.
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS daily_cost_quota_usd NUMERIC(20,8)
    CHECK (daily_cost_quota_usd IS NULL OR daily_cost_quota_usd > 0);
