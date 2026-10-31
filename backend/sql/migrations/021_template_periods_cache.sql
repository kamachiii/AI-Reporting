-- Local core application migration, no tenant database changes.
ALTER TABLE question_templates ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{}';
ALTER TABLE ai_usage_calls ADD COLUMN IF NOT EXISTS cached_input_tokens BIGINT
    CHECK (cached_input_tokens IS NULL OR (cached_input_tokens >= 0 AND cached_input_tokens <= input_tokens));
ALTER TABLE ai_usage_calls ADD COLUMN IF NOT EXISTS cache_pricing_mode VARCHAR(40) NOT NULL DEFAULT 'legacy';
ALTER TABLE question_template_runs ADD COLUMN IF NOT EXISTS submission_id UUID;
CREATE UNIQUE INDEX IF NOT EXISTS question_template_runs_submission ON question_template_runs(user_id,submission_id);
