-- App core only. Prices are snapshots, no provider billing integration.
ALTER TABLE ai_configs ADD COLUMN IF NOT EXISTS manual_pricing JSONB;
CREATE TABLE IF NOT EXISTS question_templates (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    questions JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS question_templates_owner ON question_templates(user_id, id);
CREATE TABLE IF NOT EXISTS ai_usage_calls (
    id UUID PRIMARY KEY,
    request_id UUID NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    branch_code VARCHAR(50) NOT NULL,
    provider VARCHAR(100) NOT NULL,
    model VARCHAR(200) NOT NULL,
    input_tokens BIGINT,
    output_tokens BIGINT,
    total_tokens BIGINT,
    estimated_tokens BIGINT NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    pricing_snapshot JSONB,
    estimated_cost NUMERIC(30,12),
    currency VARCHAR(3),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ,
    CHECK (input_tokens IS NULL OR input_tokens >= 0),
    CHECK (output_tokens IS NULL OR output_tokens >= 0),
    CHECK (total_tokens IS NULL OR total_tokens >= 0),
    CHECK (estimated_tokens >= 0)
);
CREATE INDEX IF NOT EXISTS ai_usage_branch_day ON ai_usage_calls(branch_code, created_at);
CREATE INDEX IF NOT EXISTS ai_usage_user_day ON ai_usage_calls(user_id, created_at);
CREATE INDEX IF NOT EXISTS ai_usage_request ON ai_usage_calls(request_id);

CREATE TABLE IF NOT EXISTS question_template_runs (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    branch_code VARCHAR(50) NOT NULL,
    name VARCHAR(100) NOT NULL,
    items JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS question_template_runs_owner ON question_template_runs(user_id,branch_code,id);
