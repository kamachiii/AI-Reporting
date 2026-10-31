-- Removes the optional daily USD quota setting. Existing usage ledger rows remain.
ALTER TABLE tenants DROP COLUMN IF EXISTS daily_cost_quota_usd;
