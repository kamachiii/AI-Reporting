DROP INDEX IF EXISTS question_template_runs_submission;
ALTER TABLE question_template_runs DROP COLUMN IF EXISTS submission_id;
ALTER TABLE ai_usage_calls DROP COLUMN IF EXISTS cache_pricing_mode;
ALTER TABLE ai_usage_calls DROP COLUMN IF EXISTS cached_input_tokens;
ALTER TABLE question_templates DROP COLUMN IF EXISTS settings;
