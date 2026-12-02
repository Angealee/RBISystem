-- ============================================================
-- RBI SYSTEM
-- FILE   : 05_triggers.sql
-- SUMMARY: Business-rule triggers and automatic audit triggers.
--
-- DETAILED:
--   PART A  Rules that constraints cannot express
--           (they apply to every client, including phpMyAdmin).
--   PART B  Audit triggers: every INSERT / UPDATE / DELETE on the data
--           tables writes old and new values as JSON through
--           sp_write_audit. Password hashes are never written.
--
--   An UPDATE that changes no audited value writes nothing. Comparisons
--   are BINARY so that letter-case or accent corrections are recorded.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';

DELIMITER $$

-- ############################################################
-- PART A: BUSINESS RULES
-- ############################################################

-- ------------------------------------------------------------
-- Audit records are append-only.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER prevent_audit_update
BEFORE UPDATE ON audit_trails FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Security Violation: Audit records cannot be modified.';
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER prevent_audit_delete
BEFORE DELETE ON audit_trails FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Security Violation: Audit records cannot be deleted.';
END$$

-- ------------------------------------------------------------
-- Accounts are never deleted.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER prevent_user_delete
BEFORE DELETE ON users FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'User accounts cannot be deleted. Set the account to Inactive instead.';
END$$

-- ------------------------------------------------------------
-- The last active Administrator must stay active.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_users_protect_last_admin
BEFORE UPDATE ON users FOR EACH ROW
BEGIN
    DECLARE v_admin_role INT UNSIGNED
        DEFAULT (SELECT role_id FROM roles WHERE role_name = 'Administrator');

    IF OLD.role_id = v_admin_role
       AND OLD.account_status = 'Active'
       AND (NEW.role_id <> v_admin_role OR NEW.account_status <> 'Active')
       AND NOT EXISTS (
           SELECT 1 FROM users
           WHERE role_id = v_admin_role
             AND account_status = 'Active'
             AND user_id <> OLD.user_id
       )
    THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'The last active Administrator cannot be deactivated or demoted.';
    END IF;
END$$

-- ------------------------------------------------------------
-- Residents: no future birth date; no active member in an
-- archived household.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_inhabitants_validate_insert
BEFORE INSERT ON inhabitants FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future.';
    END IF;
    IF NEW.archived_at IS NULL AND EXISTS (
        SELECT 1 FROM households WHERE id = NEW.household_id AND archived_at IS NOT NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'An archived household cannot receive an active member.';
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_inhabitants_validate_update
BEFORE UPDATE ON inhabitants FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future.';
    END IF;
    IF NEW.archived_at IS NULL AND EXISTS (
        SELECT 1 FROM households WHERE id = NEW.household_id AND archived_at IS NOT NULL
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'An archived household cannot receive an active member.';
    END IF;
END$$

-- ------------------------------------------------------------
-- Households: cannot be archived while people still depend on it.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_households_validate_update
BEFORE UPDATE ON households FOR EACH ROW
BEGIN
    IF OLD.archived_at IS NULL AND NEW.archived_at IS NOT NULL THEN
        IF EXISTS (SELECT 1 FROM inhabitants
                   WHERE household_id = OLD.id AND archived_at IS NULL) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Archive or transfer the active members before archiving the household.';
        END IF;
        IF EXISTS (SELECT 1 FROM inhabitant_registrations
                   WHERE household_id = OLD.id AND status = 'Pending') THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Review the pending registrations before archiving the household.';
        END IF;
    END IF;
END$$

-- ------------------------------------------------------------
-- Registration queue: starts Pending; only a permitted reviewer
-- can decide; a decision is final.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_registrations_validate_insert
BEFORE INSERT ON inhabitant_registrations FOR EACH ROW
BEGIN
    IF NEW.status <> 'Pending' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A new registration must be Pending.';
    END IF;
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future.';
    END IF;
    IF EXISTS (SELECT 1 FROM households
               WHERE id = NEW.household_id AND archived_at IS NOT NULL) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Registrations cannot be filed for an archived household.';
    END IF;
    CALL sp_require_permission(NEW.submitted_by, 'registration.submit');
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_registrations_validate_update
BEFORE UPDATE ON inhabitant_registrations FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future.';
    END IF;

    IF OLD.status <> 'Pending' THEN
        -- Only allowed change: unlinking a purged resident record.
        IF BINARY JSON_ARRAY(
                OLD.household_id, OLD.relationship_to_head, OLD.last_name, OLD.first_name,
                OLD.middle_name, OLD.ext, OLD.date_of_birth, OLD.place_of_birth, OLD.sex,
                OLD.marital_status, OLD.citizenship, OLD.occupation, OLD.status,
                OLD.submitted_by, OLD.submitted_at, OLD.reviewed_by, OLD.reviewed_at,
                OLD.review_remarks)
           <> BINARY JSON_ARRAY(
                NEW.household_id, NEW.relationship_to_head, NEW.last_name, NEW.first_name,
                NEW.middle_name, NEW.ext, NEW.date_of_birth, NEW.place_of_birth, NEW.sex,
                NEW.marital_status, NEW.citizenship, NEW.occupation, NEW.status,
                NEW.submitted_by, NEW.submitted_at, NEW.reviewed_by, NEW.reviewed_at,
                NEW.review_remarks)
           OR (NEW.approved_inhabitant_id IS NOT NULL
               AND NOT (NEW.approved_inhabitant_id <=> OLD.approved_inhabitant_id))
        THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A reviewed registration cannot be changed.';
        END IF;
    ELSEIF NEW.status <> 'Pending' THEN
        CALL sp_require_permission(NEW.reviewed_by, 'registration.review');
    END IF;
END$$


-- ############################################################
-- PART B: AUDIT TRIGGERS
-- ############################################################

-- ============================================================
-- HOUSEHOLDS
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_households_audit_insert
AFTER INSERT ON households FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Households',
        CONCAT('Created household ', NEW.household_number), 'households', NEW.id, NULL,
        JSON_OBJECT('id', NEW.id, 'barangay_id', NEW.barangay_id,
            'household_number', NEW.household_number, 'house_no', NEW.house_no,
            'street_id', NEW.street_id, 'zone_id', NEW.zone_id, 'sitio_id', NEW.sitio_id,
            'archived_at', NEW.archived_at, 'archived_by', NEW.archived_by,
            'archive_reason', NEW.archive_reason),
        NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_households_audit_update
AFTER UPDATE ON households FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT 'UPDATE';
    DECLARE v_old LONGTEXT DEFAULT JSON_OBJECT('id', OLD.id, 'barangay_id', OLD.barangay_id,
        'household_number', OLD.household_number, 'house_no', OLD.house_no,
        'street_id', OLD.street_id, 'zone_id', OLD.zone_id, 'sitio_id', OLD.sitio_id,
        'archived_at', OLD.archived_at, 'archived_by', OLD.archived_by,
        'archive_reason', OLD.archive_reason);
    DECLARE v_new LONGTEXT DEFAULT JSON_OBJECT('id', NEW.id, 'barangay_id', NEW.barangay_id,
        'household_number', NEW.household_number, 'house_no', NEW.house_no,
        'street_id', NEW.street_id, 'zone_id', NEW.zone_id, 'sitio_id', NEW.sitio_id,
        'archived_at', NEW.archived_at, 'archived_by', NEW.archived_by,
        'archive_reason', NEW.archive_reason);

    IF BINARY v_old <> BINARY v_new THEN
        IF OLD.archived_at IS NULL AND NEW.archived_at IS NOT NULL THEN
            SET v_action = 'ARCHIVE';
        ELSEIF OLD.archived_at IS NOT NULL AND NEW.archived_at IS NULL THEN
            SET v_action = 'RESTORE_RECORD';
        END IF;
        CALL sp_write_audit(v_action, 'Households',
            CONCAT(v_action, ' household ', NEW.household_number),
            'households', NEW.id, v_old, v_new, NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_households_audit_delete
AFTER DELETE ON households FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT IF(@rbi_purge = 1, 'PURGE', 'DELETE');

    CALL sp_write_audit(v_action, 'Households',
        CONCAT(v_action, ' household ', OLD.household_number), 'households', OLD.id,
        JSON_OBJECT('id', OLD.id, 'barangay_id', OLD.barangay_id,
            'household_number', OLD.household_number, 'house_no', OLD.house_no,
            'street_id', OLD.street_id, 'zone_id', OLD.zone_id, 'sitio_id', OLD.sitio_id,
            'archived_at', OLD.archived_at, 'archived_by', OLD.archived_by,
            'archive_reason', OLD.archive_reason),
        NULL, NULL);
END$$

-- ============================================================
-- INHABITANTS
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_inhabitants_audit_insert
AFTER INSERT ON inhabitants FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Inhabitants',
        CONCAT('Created resident ', NEW.last_name, ', ', NEW.first_name), 'inhabitants', NEW.id, NULL,
        JSON_OBJECT('id', NEW.id, 'household_id', NEW.household_id,
            'member_number', NEW.member_number, 'relationship_to_head', NEW.relationship_to_head,
            'last_name', NEW.last_name, 'first_name', NEW.first_name,
            'middle_name', NEW.middle_name, 'ext', NEW.ext,
            'date_of_birth', NEW.date_of_birth, 'place_of_birth', NEW.place_of_birth,
            'sex', NEW.sex, 'marital_status', NEW.marital_status,
            'citizenship', NEW.citizenship, 'occupation', NEW.occupation,
            'archived_at', NEW.archived_at, 'archived_by', NEW.archived_by,
            'archive_reason', NEW.archive_reason),
        NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_inhabitants_audit_update
AFTER UPDATE ON inhabitants FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT 'UPDATE';
    DECLARE v_old LONGTEXT DEFAULT JSON_OBJECT('id', OLD.id, 'household_id', OLD.household_id,
        'member_number', OLD.member_number, 'relationship_to_head', OLD.relationship_to_head,
        'last_name', OLD.last_name, 'first_name', OLD.first_name,
        'middle_name', OLD.middle_name, 'ext', OLD.ext,
        'date_of_birth', OLD.date_of_birth, 'place_of_birth', OLD.place_of_birth,
        'sex', OLD.sex, 'marital_status', OLD.marital_status,
        'citizenship', OLD.citizenship, 'occupation', OLD.occupation,
        'archived_at', OLD.archived_at, 'archived_by', OLD.archived_by,
        'archive_reason', OLD.archive_reason);
    DECLARE v_new LONGTEXT DEFAULT JSON_OBJECT('id', NEW.id, 'household_id', NEW.household_id,
        'member_number', NEW.member_number, 'relationship_to_head', NEW.relationship_to_head,
        'last_name', NEW.last_name, 'first_name', NEW.first_name,
        'middle_name', NEW.middle_name, 'ext', NEW.ext,
        'date_of_birth', NEW.date_of_birth, 'place_of_birth', NEW.place_of_birth,
        'sex', NEW.sex, 'marital_status', NEW.marital_status,
        'citizenship', NEW.citizenship, 'occupation', NEW.occupation,
        'archived_at', NEW.archived_at, 'archived_by', NEW.archived_by,
        'archive_reason', NEW.archive_reason);

    IF BINARY v_old <> BINARY v_new THEN
        IF OLD.archived_at IS NULL AND NEW.archived_at IS NOT NULL THEN
            SET v_action = 'ARCHIVE';
        ELSEIF OLD.archived_at IS NOT NULL AND NEW.archived_at IS NULL THEN
            SET v_action = 'RESTORE_RECORD';
        END IF;
        CALL sp_write_audit(v_action, 'Inhabitants',
            CONCAT(v_action, ' resident ', NEW.last_name, ', ', NEW.first_name),
            'inhabitants', NEW.id, v_old, v_new, NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_inhabitants_audit_delete
AFTER DELETE ON inhabitants FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT IF(@rbi_purge = 1, 'PURGE', 'DELETE');

    CALL sp_write_audit(v_action, 'Inhabitants',
        CONCAT(v_action, ' resident ', OLD.last_name, ', ', OLD.first_name), 'inhabitants', OLD.id,
        JSON_OBJECT('id', OLD.id, 'household_id', OLD.household_id,
            'member_number', OLD.member_number, 'relationship_to_head', OLD.relationship_to_head,
            'last_name', OLD.last_name, 'first_name', OLD.first_name,
            'middle_name', OLD.middle_name, 'ext', OLD.ext,
            'date_of_birth', OLD.date_of_birth, 'place_of_birth', OLD.place_of_birth,
            'sex', OLD.sex, 'marital_status', OLD.marital_status,
            'citizenship', OLD.citizenship, 'occupation', OLD.occupation,
            'archived_at', OLD.archived_at, 'archived_by', OLD.archived_by,
            'archive_reason', OLD.archive_reason),
        NULL, NULL);
END$$

-- ============================================================
-- INHABITANT REGISTRATIONS
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_registrations_audit_insert
AFTER INSERT ON inhabitant_registrations FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Registrations',
        CONCAT('Submitted registration for ', NEW.last_name, ', ', NEW.first_name),
        'inhabitant_registrations', NEW.request_id, NULL,
        JSON_OBJECT('request_id', NEW.request_id, 'household_id', NEW.household_id,
            'relationship_to_head', NEW.relationship_to_head,
            'last_name', NEW.last_name, 'first_name', NEW.first_name,
            'middle_name', NEW.middle_name, 'ext', NEW.ext,
            'date_of_birth', NEW.date_of_birth, 'place_of_birth', NEW.place_of_birth,
            'sex', NEW.sex, 'marital_status', NEW.marital_status,
            'citizenship', NEW.citizenship, 'occupation', NEW.occupation,
            'status', NEW.status, 'submitted_by', NEW.submitted_by,
            'reviewed_by', NEW.reviewed_by, 'reviewed_at', NEW.reviewed_at,
            'review_remarks', NEW.review_remarks,
            'approved_inhabitant_id', NEW.approved_inhabitant_id),
        NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_registrations_audit_update
AFTER UPDATE ON inhabitant_registrations FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT 'UPDATE';
    DECLARE v_old LONGTEXT DEFAULT JSON_OBJECT('request_id', OLD.request_id,
        'household_id', OLD.household_id, 'relationship_to_head', OLD.relationship_to_head,
        'last_name', OLD.last_name, 'first_name', OLD.first_name,
        'middle_name', OLD.middle_name, 'ext', OLD.ext,
        'date_of_birth', OLD.date_of_birth, 'place_of_birth', OLD.place_of_birth,
        'sex', OLD.sex, 'marital_status', OLD.marital_status,
        'citizenship', OLD.citizenship, 'occupation', OLD.occupation,
        'status', OLD.status, 'submitted_by', OLD.submitted_by,
        'reviewed_by', OLD.reviewed_by, 'reviewed_at', OLD.reviewed_at,
        'review_remarks', OLD.review_remarks,
        'approved_inhabitant_id', OLD.approved_inhabitant_id);
    DECLARE v_new LONGTEXT DEFAULT JSON_OBJECT('request_id', NEW.request_id,
        'household_id', NEW.household_id, 'relationship_to_head', NEW.relationship_to_head,
        'last_name', NEW.last_name, 'first_name', NEW.first_name,
        'middle_name', NEW.middle_name, 'ext', NEW.ext,
        'date_of_birth', NEW.date_of_birth, 'place_of_birth', NEW.place_of_birth,
        'sex', NEW.sex, 'marital_status', NEW.marital_status,
        'citizenship', NEW.citizenship, 'occupation', NEW.occupation,
        'status', NEW.status, 'submitted_by', NEW.submitted_by,
        'reviewed_by', NEW.reviewed_by, 'reviewed_at', NEW.reviewed_at,
        'review_remarks', NEW.review_remarks,
        'approved_inhabitant_id', NEW.approved_inhabitant_id);

    IF BINARY v_old <> BINARY v_new THEN
        IF OLD.status = 'Pending' AND NEW.status = 'Approved' THEN
            SET v_action = 'APPROVE';
        ELSEIF OLD.status = 'Pending' AND NEW.status = 'Rejected' THEN
            SET v_action = 'REJECT';
        END IF;
        CALL sp_write_audit(v_action, 'Registrations',
            CONCAT(v_action, ' registration for ', NEW.last_name, ', ', NEW.first_name),
            'inhabitant_registrations', NEW.request_id, v_old, v_new, NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_registrations_audit_delete
AFTER DELETE ON inhabitant_registrations FOR EACH ROW
BEGIN
    DECLARE v_action VARCHAR(100) DEFAULT IF(@rbi_purge = 1, 'PURGE', 'DELETE');

    CALL sp_write_audit(v_action, 'Registrations',
        CONCAT(v_action, ' registration for ', OLD.last_name, ', ', OLD.first_name),
        'inhabitant_registrations', OLD.request_id,
        JSON_OBJECT('request_id', OLD.request_id, 'household_id', OLD.household_id,
            'relationship_to_head', OLD.relationship_to_head,
            'last_name', OLD.last_name, 'first_name', OLD.first_name,
            'middle_name', OLD.middle_name, 'ext', OLD.ext,
            'date_of_birth', OLD.date_of_birth, 'status', OLD.status,
            'submitted_by', OLD.submitted_by, 'reviewed_by', OLD.reviewed_by,
            'reviewed_at', OLD.reviewed_at, 'review_remarks', OLD.review_remarks),
        NULL, NULL);
END$$

-- ============================================================
-- USERS (password hashes are never recorded)
-- Login counters (failed_login_attempts, last_login_at) are not
-- audited here; sp_log_event records LOGIN / LOGIN_FAILED / LOCKOUT.
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_users_audit_insert
AFTER INSERT ON users FOR EACH ROW
BEGIN
    DECLARE v_system_actor VARCHAR(50) DEFAULT NULL;

    -- The very first account has no creator yet.
    IF (SELECT COUNT(*) FROM users) = 1 THEN
        SET v_system_actor = 'SYSTEM_SETUP';
    END IF;

    CALL sp_write_audit('CREATE', 'Users',
        CONCAT('Created user account ', NEW.username), 'users', NEW.user_id, NULL,
        JSON_OBJECT('user_id', NEW.user_id, 'role_id', NEW.role_id, 'username', NEW.username,
            'email', NEW.email, 'last_name', NEW.last_name, 'first_name', NEW.first_name,
            'middle_name', NEW.middle_name, 'account_status', NEW.account_status,
            'locked_until', NEW.locked_until,
            'must_change_password', NEW.must_change_password),
        v_system_actor);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_users_audit_update
AFTER UPDATE ON users FOR EACH ROW
BEGIN
    DECLARE v_password_changed BOOLEAN DEFAULT (BINARY OLD.password_hash <> BINARY NEW.password_hash);
    DECLARE v_old LONGTEXT DEFAULT JSON_OBJECT('user_id', OLD.user_id, 'role_id', OLD.role_id,
        'username', OLD.username, 'email', OLD.email, 'last_name', OLD.last_name,
        'first_name', OLD.first_name, 'middle_name', OLD.middle_name,
        'account_status', OLD.account_status, 'locked_until', OLD.locked_until,
        'must_change_password', OLD.must_change_password);
    DECLARE v_new LONGTEXT DEFAULT JSON_OBJECT('user_id', NEW.user_id, 'role_id', NEW.role_id,
        'username', NEW.username, 'email', NEW.email, 'last_name', NEW.last_name,
        'first_name', NEW.first_name, 'middle_name', NEW.middle_name,
        'account_status', NEW.account_status, 'locked_until', NEW.locked_until,
        'must_change_password', NEW.must_change_password);

    IF v_password_changed OR BINARY v_old <> BINARY v_new THEN
        IF v_password_changed THEN
            SET v_new = JSON_SET(v_new, '$.password_changed', 'yes');
        END IF;
        CALL sp_write_audit('UPDATE', 'Users',
            CONCAT('Updated user account ', NEW.username,
                   IF(v_password_changed, ' (password changed)', '')),
            'users', NEW.user_id, v_old, v_new, NULL);
    END IF;
END$$

-- ============================================================
-- ROLES AND ROLE PERMISSIONS
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_roles_audit_insert
AFTER INSERT ON roles FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Roles', CONCAT('Created role ', NEW.role_name),
        'roles', NEW.role_id, NULL,
        JSON_OBJECT('role_id', NEW.role_id, 'role_name', NEW.role_name), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_roles_audit_update
AFTER UPDATE ON roles FOR EACH ROW
BEGIN
    IF BINARY OLD.role_name <> BINARY NEW.role_name THEN
        CALL sp_write_audit('UPDATE', 'Roles', CONCAT('Renamed role to ', NEW.role_name),
            'roles', NEW.role_id,
            JSON_OBJECT('role_id', OLD.role_id, 'role_name', OLD.role_name),
            JSON_OBJECT('role_id', NEW.role_id, 'role_name', NEW.role_name), NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_roles_audit_delete
AFTER DELETE ON roles FOR EACH ROW
BEGIN
    CALL sp_write_audit('DELETE', 'Roles', CONCAT('Deleted role ', OLD.role_name),
        'roles', OLD.role_id,
        JSON_OBJECT('role_id', OLD.role_id, 'role_name', OLD.role_name), NULL, NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_role_permissions_audit_insert
AFTER INSERT ON role_permissions FOR EACH ROW
BEGIN
    DECLARE v_role VARCHAR(50) DEFAULT (SELECT role_name FROM roles WHERE role_id = NEW.role_id);
    DECLARE v_code VARCHAR(60) DEFAULT (SELECT code FROM permissions WHERE permission_id = NEW.permission_id);

    CALL sp_write_audit('GRANT_PERMISSION', 'Roles',
        CONCAT('Granted ', v_code, ' to ', v_role), 'role_permissions', NEW.role_id, NULL,
        JSON_OBJECT('role_id', NEW.role_id, 'role_name', v_role,
                    'permission_id', NEW.permission_id, 'code', v_code),
        NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_role_permissions_audit_update
AFTER UPDATE ON role_permissions FOR EACH ROW
BEGIN
    CALL sp_write_audit('UPDATE', 'Roles', 'Changed a role permission assignment',
        'role_permissions', NEW.role_id,
        JSON_OBJECT('role_id', OLD.role_id, 'permission_id', OLD.permission_id),
        JSON_OBJECT('role_id', NEW.role_id, 'permission_id', NEW.permission_id), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_role_permissions_audit_delete
AFTER DELETE ON role_permissions FOR EACH ROW
BEGIN
    DECLARE v_role VARCHAR(50) DEFAULT (SELECT role_name FROM roles WHERE role_id = OLD.role_id);
    DECLARE v_code VARCHAR(60) DEFAULT (SELECT code FROM permissions WHERE permission_id = OLD.permission_id);

    CALL sp_write_audit('REVOKE_PERMISSION', 'Roles',
        CONCAT('Revoked ', v_code, ' from ', v_role), 'role_permissions', OLD.role_id,
        JSON_OBJECT('role_id', OLD.role_id, 'role_name', v_role,
                    'permission_id', OLD.permission_id, 'code', v_code),
        NULL, NULL);
END$$

-- ============================================================
-- BARANGAY
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_barangay_audit_insert
AFTER INSERT ON barangay_name FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Barangay', CONCAT('Created barangay ', NEW.barangay),
        'barangay_name', NEW.id, NULL,
        JSON_OBJECT('id', NEW.id, 'region', NEW.region, 'province', NEW.province,
                    'city', NEW.city, 'barangay', NEW.barangay), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_barangay_audit_update
AFTER UPDATE ON barangay_name FOR EACH ROW
BEGIN
    DECLARE v_old LONGTEXT DEFAULT JSON_OBJECT('id', OLD.id, 'region', OLD.region,
        'province', OLD.province, 'city', OLD.city, 'barangay', OLD.barangay);
    DECLARE v_new LONGTEXT DEFAULT JSON_OBJECT('id', NEW.id, 'region', NEW.region,
        'province', NEW.province, 'city', NEW.city, 'barangay', NEW.barangay);

    IF BINARY v_old <> BINARY v_new THEN
        CALL sp_write_audit('UPDATE', 'Barangay', CONCAT('Updated barangay ', NEW.barangay),
            'barangay_name', NEW.id, v_old, v_new, NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_barangay_audit_delete
AFTER DELETE ON barangay_name FOR EACH ROW
BEGIN
    CALL sp_write_audit('DELETE', 'Barangay', CONCAT('Deleted barangay ', OLD.barangay),
        'barangay_name', OLD.id,
        JSON_OBJECT('id', OLD.id, 'region', OLD.region, 'province', OLD.province,
                    'city', OLD.city, 'barangay', OLD.barangay), NULL, NULL);
END$$

-- ============================================================
-- STREETS
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_streets_audit_insert
AFTER INSERT ON streets FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Address', CONCAT('Created street ', NEW.name),
        'streets', NEW.id, NULL, JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_streets_audit_update
AFTER UPDATE ON streets FOR EACH ROW
BEGIN
    IF BINARY OLD.name <> BINARY NEW.name THEN
        CALL sp_write_audit('UPDATE', 'Address', CONCAT('Renamed street to ', NEW.name),
            'streets', NEW.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name),
            JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_streets_audit_delete
AFTER DELETE ON streets FOR EACH ROW
BEGIN
    CALL sp_write_audit('DELETE', 'Address', CONCAT('Deleted street ', OLD.name),
        'streets', OLD.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name), NULL, NULL);
END$$

-- ============================================================
-- ZONE
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_zone_audit_insert
AFTER INSERT ON zone FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Address', CONCAT('Created zone ', NEW.name),
        'zone', NEW.id, NULL, JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_zone_audit_update
AFTER UPDATE ON zone FOR EACH ROW
BEGIN
    IF BINARY OLD.name <> BINARY NEW.name THEN
        CALL sp_write_audit('UPDATE', 'Address', CONCAT('Renamed zone to ', NEW.name),
            'zone', NEW.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name),
            JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_zone_audit_delete
AFTER DELETE ON zone FOR EACH ROW
BEGIN
    CALL sp_write_audit('DELETE', 'Address', CONCAT('Deleted zone ', OLD.name),
        'zone', OLD.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name), NULL, NULL);
END$$

-- ============================================================
-- SITIO
-- ============================================================
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_sitio_audit_insert
AFTER INSERT ON sitio FOR EACH ROW
BEGIN
    CALL sp_write_audit('CREATE', 'Address', CONCAT('Created sitio ', NEW.name),
        'sitio', NEW.id, NULL, JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_sitio_audit_update
AFTER UPDATE ON sitio FOR EACH ROW
BEGIN
    IF BINARY OLD.name <> BINARY NEW.name THEN
        CALL sp_write_audit('UPDATE', 'Address', CONCAT('Renamed sitio to ', NEW.name),
            'sitio', NEW.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name),
            JSON_OBJECT('id', NEW.id, 'name', NEW.name), NULL);
    END IF;
END$$

CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' TRIGGER trg_sitio_audit_delete
AFTER DELETE ON sitio FOR EACH ROW
BEGIN
    CALL sp_write_audit('DELETE', 'Address', CONCAT('Deleted sitio ', OLD.name),
        'sitio', OLD.id, JSON_OBJECT('id', OLD.id, 'name', OLD.name), NULL, NULL);
END$$

DELIMITER ;

-- ============================================================
-- END OF 05_triggers.sql
-- ============================================================
