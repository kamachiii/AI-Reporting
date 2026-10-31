DROP TABLE IF EXISTS question_template_runs;
DROP TABLE IF EXISTS ai_usage_calls;
DROP TABLE IF EXISTS question_templates;
ALTER TABLE ai_configs DROP COLUMN IF EXISTS manual_pricing;
