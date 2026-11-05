CREATE TABLE IF NOT EXISTS user_company_role_settings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    configured BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_company_roles (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    company_code VARCHAR(50) NOT NULL REFERENCES companies(code) ON DELETE CASCADE,
    role VARCHAR(30) NOT NULL,
    branch_codes TEXT[] NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, company_code),
    CONSTRAINT user_company_roles_branch_codes_array CHECK (array_position(branch_codes, NULL) IS NULL)
);

CREATE INDEX IF NOT EXISTS idx_user_company_roles_company
    ON user_company_roles (company_code, user_id);
