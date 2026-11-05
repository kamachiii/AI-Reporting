-- Manual rollback only. Custom-role assignments are moved to legacy user.
UPDATE users
SET role = 'user'
WHERE role NOT IN ('admin', 'user', 'direksi', 'sales_manager',
                   'sales_supervisor', 'service_manager', 'finance_manager',
                   'accounting_manager', 'admin_head');

DELETE FROM role_permissions
WHERE role NOT IN ('direksi', 'sales_manager', 'sales_supervisor',
                   'service_manager', 'finance_manager', 'accounting_manager',
                   'admin_head');

ALTER TABLE users DROP CONSTRAINT IF EXISTS check_role;
ALTER TABLE users ADD CONSTRAINT check_role CHECK (
    role IN ('admin', 'user', 'direksi', 'sales_manager', 'sales_supervisor',
             'service_manager', 'finance_manager', 'accounting_manager', 'admin_head')
);

DROP TABLE IF EXISTS role_source_permissions;
DROP TABLE IF EXISTS role_registry;
