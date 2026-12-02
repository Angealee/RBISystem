-- ============================================================
-- RBI SYSTEM
-- FILE   : 04_procedures.sql
-- SUMMARY: Stored procedures for auditing, permission checks and
--          permanent deletion (purge).
--
-- DETAILED:
--   All procedures run as rbi_owner (SQL SECURITY DEFINER).
--
--   Callable by the application (EXECUTE granted in 07_accounts.sql):
--     sp_log_event          application events (login, export, ...)
--     sp_purge_inhabitant   permanent delete of an archived resident
--     sp_purge_household    permanent delete of an archived household
--
--   Internal only (the application cannot call them):
--     sp_write_audit        used by triggers
--     sp_require_permission used by triggers and purge procedures
--
--   SESSION CONTEXT
--   After login the application sets, on its own connection:
--       SET @app_user_id = <users.user_id>, @app_workstation = <host>;
--   The username is looked up from the id, so the client cannot record
--   a name that does not match the account. A change made while
--   @app_user_id is NULL is recorded as DIRECT_SQL.
--
--   KNOWN LIMIT: @app_user_id is supplied by the client. Someone who
--   holds the rbi_app password could claim another user's id. The
--   db_account column (USER()) still records which database login did
--   it, and the password is kept in Windows Credential Manager.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';

DELIMITER $$

-- ------------------------------------------------------------
-- sp_write_audit
-- SUMMARY : Writes one audit row for a data change.
-- DETAILED: Called only by triggers. p_system_actor names the actor
--           when no application user exists (first-account bootstrap);
--           otherwise such changes are labelled DIRECT_SQL.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' PROCEDURE sp_write_audit (
    IN p_action       VARCHAR(100),
    IN p_module       VARCHAR(100),
    IN p_description  TEXT,
    IN p_table_name   VARCHAR(100),
    IN p_record_id    BIGINT UNSIGNED,
    IN p_old_values   LONGTEXT,
    IN p_new_values   LONGTEXT,
    IN p_system_actor VARCHAR(50)
)
MODIFIES SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_username VARCHAR(50) DEFAULT NULL;

    IF @app_user_id IS NULL THEN
        SET v_username = IFNULL(p_system_actor, 'DIRECT_SQL');
    ELSE
        SET v_username = (SELECT username FROM users WHERE user_id = @app_user_id);
    END IF;

    INSERT INTO audit_trails (
        user_id, username, action, module, description, table_name,
        record_id, old_values, new_values, source, db_account, workstation
    ) VALUES (
        @app_user_id, v_username, p_action, p_module, p_description, p_table_name,
        p_record_id, p_old_values, p_new_values, 'TRIGGER', USER(), LEFT(@app_workstation, 100)
    );
END$$


-- ------------------------------------------------------------
-- sp_log_event
-- SUMMARY : Records an application event that changes no table row.
-- DETAILED: Only the listed event names are accepted, so the
--           application cannot forge data-change entries such as
--           CREATE, DELETE or PURGE. p_user_id may be NULL for a
--           failed login with an unknown username.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' PROCEDURE sp_log_event (
    IN p_user_id     INT UNSIGNED,
    IN p_username    VARCHAR(50),
    IN p_action      VARCHAR(100),
    IN p_module      VARCHAR(100),
    IN p_description TEXT,
    IN p_table_name  VARCHAR(100),
    IN p_record_id   BIGINT UNSIGNED
)
MODIFIES SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_username VARCHAR(50) DEFAULT p_username;

    IF p_action IS NULL OR p_action NOT IN (
        'LOGIN', 'LOGIN_FAILED', 'LOGOUT', 'LOCKOUT',
        'SESSION_LOCK', 'SESSION_UNLOCK', 'PASSWORD_CHANGE', 'PASSWORD_RESET',
        'ACCESS_DENIED', 'EXPORT_PDF', 'EXPORT_EXCEL',
        'BACKUP', 'DB_RESTORE', 'DB_INITIALIZE'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unknown application event. Data changes are audited by triggers only.';
    END IF;

    IF p_user_id IS NOT NULL THEN
        SET v_username = (SELECT username FROM users WHERE user_id = p_user_id);
    END IF;

    INSERT INTO audit_trails (
        user_id, username, action, module, description, table_name,
        record_id, source, db_account, workstation
    ) VALUES (
        p_user_id, v_username, UPPER(p_action), p_module, p_description, p_table_name,
        p_record_id, 'APP', USER(), LEFT(@app_workstation, 100)
    );
END$$


-- ------------------------------------------------------------
-- sp_require_permission
-- SUMMARY : Raises an error unless the user is Active and their role
--           holds the permission.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' PROCEDURE sp_require_permission (
    IN p_user_id INT UNSIGNED,
    IN p_code    VARCHAR(60)
)
READS SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_message VARCHAR(128);

    IF NOT EXISTS (
        SELECT 1
        FROM users u
        JOIN role_permissions rp ON rp.role_id = u.role_id
        JOIN permissions p       ON p.permission_id = rp.permission_id
        WHERE u.user_id = p_user_id
          AND u.account_status = 'Active'
          AND p.code = p_code
    ) THEN
        SET v_message = CONCAT('Permission denied: ', p_code);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_message;
    END IF;
END$$


-- ------------------------------------------------------------
-- sp_purge_inhabitant
-- SUMMARY : Permanently deletes one ARCHIVED resident record.
-- DETAILED: Checks the permission in the database, unlinks the
--           registration that created the record, then deletes it, in
--           one transaction. Triggers write the audit rows as PURGE.
--           Call it outside any open transaction: it manages its own.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' PROCEDURE sp_purge_inhabitant (
    IN p_inhabitant_id  BIGINT UNSIGNED,
    IN p_acting_user_id INT UNSIGNED
)
MODIFIES SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_found       INT DEFAULT 0;
    DECLARE v_archived_at DATETIME DEFAULT NULL;
    DECLARE v_previous_user INT UNSIGNED DEFAULT @app_user_id;

    -- Any error undoes the whole purge and restores the session context.
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        SET @app_user_id = v_previous_user, @rbi_purge = NULL;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- Step 1: authorisation
    CALL sp_require_permission(p_acting_user_id, 'inhabitant.purge');

    -- Step 2: lock the row and check that it is archived
    SELECT COUNT(*), MAX(archived_at) INTO v_found, v_archived_at
    FROM inhabitants
    WHERE id = p_inhabitant_id
    FOR UPDATE;

    IF v_found = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Resident record not found.';
    END IF;
    IF v_archived_at IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only an archived resident record can be purged.';
    END IF;

    -- Step 3: delete, attributed to the acting user
    SET @app_user_id = p_acting_user_id, @rbi_purge = 1;

    UPDATE inhabitant_registrations
    SET approved_inhabitant_id = NULL
    WHERE approved_inhabitant_id = p_inhabitant_id;

    DELETE FROM inhabitants WHERE id = p_inhabitant_id;

    SET @app_user_id = v_previous_user, @rbi_purge = NULL;
    COMMIT;
END$$


-- ------------------------------------------------------------
-- sp_purge_household
-- SUMMARY : Permanently deletes one ARCHIVED, empty household.
-- DETAILED: Every member record (active or archived) must already be
--           purged or transferred, and nothing may be pending. Reviewed
--           registrations of the household are removed with it.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' PROCEDURE sp_purge_household (
    IN p_household_id   BIGINT UNSIGNED,
    IN p_acting_user_id INT UNSIGNED
)
MODIFIES SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_found       INT DEFAULT 0;
    DECLARE v_archived_at DATETIME DEFAULT NULL;
    DECLARE v_previous_user INT UNSIGNED DEFAULT @app_user_id;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        SET @app_user_id = v_previous_user, @rbi_purge = NULL;
        RESIGNAL;
    END;

    START TRANSACTION;

    CALL sp_require_permission(p_acting_user_id, 'household.purge');

    SELECT COUNT(*), MAX(archived_at) INTO v_found, v_archived_at
    FROM households
    WHERE id = p_household_id
    FOR UPDATE;

    IF v_found = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Household not found.';
    END IF;
    IF v_archived_at IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only an archived household can be purged.';
    END IF;
    IF EXISTS (SELECT 1 FROM inhabitants WHERE household_id = p_household_id) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Purge or transfer every member record before purging the household.';
    END IF;
    IF EXISTS (SELECT 1 FROM inhabitant_registrations
               WHERE household_id = p_household_id AND status = 'Pending') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'The household still has pending registrations.';
    END IF;

    SET @app_user_id = p_acting_user_id, @rbi_purge = 1;

    DELETE FROM inhabitant_registrations WHERE household_id = p_household_id;
    DELETE FROM households WHERE id = p_household_id;

    SET @app_user_id = v_previous_user, @rbi_purge = NULL;
    COMMIT;
END$$

DELIMITER ;

-- ============================================================
-- END OF 04_procedures.sql
-- ============================================================
