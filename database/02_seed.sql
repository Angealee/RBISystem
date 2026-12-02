-- ============================================================
-- RBI SYSTEM
-- FILE   : 02_seed.sql
-- SUMMARY: Reference data: roles, permissions, the role permission
--          matrix, and SAMPLE location data.
--
-- DETAILED:
--   Runs before the triggers are created, so the initial rows are not
--   reported as outside (DIRECT_SQL) changes. The setup script records
--   one DB_INITIALIZE audit event instead.
--
--   !! The barangay, zone, sitio and street names below are PLACEHOLDERS.
--   !! Replace them with the real values before real use.
--
--   No user accounts are seeded. Create the first Administrator with
--   scripts/create_admin.py so no password is ever stored in a file.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';

START TRANSACTION;

-- ------------------------------------------------------------
-- Roles
-- ------------------------------------------------------------
INSERT INTO roles (role_name) VALUES
    ('Administrator'),
    ('Standard User');

-- ------------------------------------------------------------
-- Permission catalogue
-- ------------------------------------------------------------
INSERT INTO permissions (code, module, description) VALUES
    ('dashboard.view',       'Dashboard',     'View operational KPIs and charts'),
    ('dashboard.view_admin', 'Dashboard',     'View the administrator security and activity panel'),

    ('inhabitant.view',      'Inhabitants',   'View and search resident records'),
    ('inhabitant.create',    'Inhabitants',   'Add a resident directly, without approval'),
    ('inhabitant.update',    'Inhabitants',   'Edit resident records and transfer households'),
    ('inhabitant.archive',   'Inhabitants',   'Archive (soft delete) a resident record'),
    ('inhabitant.restore',   'Inhabitants',   'Restore an archived resident record'),
    ('inhabitant.purge',     'Inhabitants',   'Permanently delete an archived resident record'),

    ('household.view',       'Households',    'View and search households'),
    ('household.create',     'Households',    'Register a household'),
    ('household.update',     'Households',    'Edit household details'),
    ('household.archive',    'Households',    'Archive (soft delete) a household'),
    ('household.restore',    'Households',    'Restore an archived household'),
    ('household.purge',      'Households',    'Permanently delete an archived household'),

    ('registration.submit',  'Registrations', 'Submit a resident registration for approval'),
    ('registration.review',  'Registrations', 'Approve or reject pending registrations'),

    ('address.view',         'Address',       'Browse the address hierarchy'),
    ('address.manage',       'Address',       'Add, edit and delete streets, zones and sitios'),

    ('report.pdf',           'Reports',       'Export reports to PDF'),
    ('report.excel',         'Reports',       'Export reports to Excel'),

    ('user.manage',          'Users',         'Create, edit, deactivate, unlock and reset user accounts'),
    ('role.manage',          'Users',         'Edit the role permission matrix'),

    ('audit.view_all',       'Audit',         'View every audit record'),
    ('audit.view_own',       'Audit',         'View your own activity'),

    ('backup.create',        'Backup',        'Create database backups'),
    ('backup.restore',       'Backup',        'Restore the database from a backup'),

    ('insights.view',        'Insights',      'Open the Algorithm Insights screen');

-- ------------------------------------------------------------
-- Administrator: every permission
-- ------------------------------------------------------------
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM roles r
CROSS JOIN permissions p
WHERE r.role_name = 'Administrator';

-- ------------------------------------------------------------
-- Standard User
-- Full record maintenance, but no direct resident creation
-- (registrations go through the approval queue), no purge,
-- no user management, no Excel export and no backup.
-- ------------------------------------------------------------
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM roles r
JOIN permissions p ON p.code IN (
    'dashboard.view',
    'inhabitant.view', 'inhabitant.update', 'inhabitant.archive', 'inhabitant.restore',
    'household.view', 'household.create', 'household.update', 'household.archive', 'household.restore',
    'registration.submit',
    'address.view',
    'report.pdf',
    'audit.view_own',
    'insights.view'
)
WHERE r.role_name = 'Standard User';

-- ------------------------------------------------------------
-- SAMPLE location data (placeholders)
-- ------------------------------------------------------------
INSERT INTO barangay_name (region, province, city, barangay) VALUES
    ('SAMPLE REGION', 'SAMPLE PROVINCE', 'SAMPLE CITY', 'SAMPLE BARANGAY');

INSERT INTO zone (name) VALUES
    ('Sample Zone 1'), ('Sample Zone 2'), ('Sample Zone 3'),
    ('Sample Zone 4'), ('Sample Zone 5');

INSERT INTO sitio (name) VALUES
    ('Sample Sitio A'), ('Sample Sitio B'), ('Sample Sitio C');

INSERT INTO streets (name) VALUES
    ('Sample Street 1'), ('Sample Street 2'), ('Sample Street 3'),
    ('Sample Street 4'), ('Sample Street 5'), ('Sample Street 6');

COMMIT;

-- ============================================================
-- END OF 02_seed.sql
-- ============================================================
