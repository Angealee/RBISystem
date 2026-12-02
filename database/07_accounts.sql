-- ============================================================
-- RBI SYSTEM
-- FILE   : 07_accounts.sql
-- SUMMARY: Least-privilege database accounts for the application and
--          for backups.
--
-- DETAILED:
--   The caller must set two session variables first (the setup script
--   does this with random values kept in Windows Credential Manager):
--       SET @app_password = '...', @backup_password = '...';
--   If a variable is missing, the statement is a syntax error and the
--   script stops. No password is ever written in this file.
--
--   rbi_app    : daily application work. No DROP, ALTER, TRUNCATE or
--                CREATE. Cannot change the audit trail. Real DELETE only
--                on address lookups and role_permissions.
--   rbi_backup : read-only dumps. It deliberately has no TRIGGER
--                privilege, because that would also allow dropping the
--                audit triggers. Triggers and procedures are rebuilt
--                from these SQL files, so backups hold data only.
--
--   Run with the target database selected.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;

-- The old design's separate audit writer is replaced by triggers.
DROP USER IF EXISTS 'rbi_audit'@'localhost';

-- ------------------------------------------------------------
-- Application account
-- ------------------------------------------------------------
EXECUTE IMMEDIATE CONCAT(
    "CREATE USER IF NOT EXISTS 'rbi_app'@'localhost' IDENTIFIED BY ", QUOTE(@app_password));
EXECUTE IMMEDIATE CONCAT(
    "ALTER USER 'rbi_app'@'localhost' IDENTIFIED BY ", QUOTE(@app_password), " ACCOUNT UNLOCK");

-- Read only
GRANT SELECT ON roles         TO 'rbi_app'@'localhost';
GRANT SELECT ON permissions   TO 'rbi_app'@'localhost';
GRANT SELECT ON barangay_name TO 'rbi_app'@'localhost';
GRANT SELECT ON audit_trails  TO 'rbi_app'@'localhost';

-- Accounts and RBAC
GRANT SELECT, INSERT, UPDATE ON users            TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT         ON password_history TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT, DELETE ON role_permissions TO 'rbi_app'@'localhost';

-- Address lookups: full CRUD (foreign keys block deleting rows in use)
GRANT SELECT, INSERT, UPDATE, DELETE ON streets TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON zone    TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON sitio   TO 'rbi_app'@'localhost';

-- Records: archive instead of delete
GRANT SELECT, INSERT, UPDATE ON households               TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON inhabitants              TO 'rbi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON inhabitant_registrations TO 'rbi_app'@'localhost';

-- Views
GRANT SELECT ON v_inhabitant_profile    TO 'rbi_app'@'localhost';
GRANT SELECT ON v_population_by_zone    TO 'rbi_app'@'localhost';
GRANT SELECT ON v_age_sex_pyramid       TO 'rbi_app'@'localhost';
GRANT SELECT ON v_civil_status          TO 'rbi_app'@'localhost';
GRANT SELECT ON v_household_size        TO 'rbi_app'@'localhost';
GRANT SELECT ON v_dashboard_kpis        TO 'rbi_app'@'localhost';
GRANT SELECT ON v_monthly_registrations TO 'rbi_app'@'localhost';
GRANT SELECT ON v_audit_summary_daily   TO 'rbi_app'@'localhost';

-- Controlled operations
GRANT EXECUTE ON PROCEDURE sp_log_event        TO 'rbi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE sp_purge_inhabitant TO 'rbi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE sp_purge_household  TO 'rbi_app'@'localhost';

-- ------------------------------------------------------------
-- Backup account
-- ------------------------------------------------------------
EXECUTE IMMEDIATE CONCAT(
    "CREATE USER IF NOT EXISTS 'rbi_backup'@'localhost' IDENTIFIED BY ", QUOTE(@backup_password));
EXECUTE IMMEDIATE CONCAT(
    "ALTER USER 'rbi_backup'@'localhost' IDENTIFIED BY ", QUOTE(@backup_password), " ACCOUNT UNLOCK");

GRANT SELECT, SHOW VIEW, LOCK TABLES ON * TO 'rbi_backup'@'localhost';

-- ============================================================
-- END OF 07_accounts.sql
-- ============================================================
