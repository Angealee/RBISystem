-- ============================================================
-- RBI SYSTEM
-- FILE   : 99_verify_tests.sql
-- SUMMARY: Manual verification script for demonstrations.
--
-- DETAILED:
--   PART A prints the database structure and account privileges.
--   PART B attempts changes that MUST FAIL. Everything runs inside one
--   transaction that is rolled back, so no data is kept (only some
--   AUTO_INCREMENT numbers are skipped).
--
--   Run from the project folder with --force, so that the script
--   continues after each expected error:
--       mysql -u root -p --force --table rbi_db -e "source database/99_verify_tests.sql"
--
--   Privilege tests (what rbi_app may not do) must be run as rbi_app;
--   they are automated in tests/integration/test_database_security.py.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';

-- ############################################################
-- PART A: STRUCTURE
-- ############################################################
SELECT VERSION() AS server_version, DATABASE() AS database_name;

SHOW FULL TABLES;

SELECT TABLE_NAME, COLUMN_NAME, CONSTRAINT_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL
ORDER BY TABLE_NAME, CONSTRAINT_NAME;

SELECT TRIGGER_NAME, ACTION_TIMING, EVENT_MANIPULATION, EVENT_OBJECT_TABLE, DEFINER
FROM information_schema.TRIGGERS
WHERE TRIGGER_SCHEMA = DATABASE()
ORDER BY EVENT_OBJECT_TABLE, ACTION_TIMING, EVENT_MANIPULATION;

SELECT ROUTINE_NAME, ROUTINE_TYPE, SECURITY_TYPE, DEFINER
FROM information_schema.ROUTINES
WHERE ROUTINE_SCHEMA = DATABASE();

SHOW GRANTS FOR 'rbi_app'@'localhost';
SHOW GRANTS FOR 'rbi_backup'@'localhost';
SHOW GRANTS FOR 'rbi_owner'@'localhost';

-- ############################################################
-- PART B: INTEGRITY TESTS (rolled back)
-- ############################################################
START TRANSACTION;

SET @test_street = (SELECT MIN(id) FROM streets);

INSERT INTO households (barangay_id, household_number, house_no, street_id, zone_id)
VALUES ((SELECT MIN(id) FROM barangay_name), 'VERIFY-0001', '1', @test_street, (SELECT MIN(id) FROM zone));
SET @test_household = LAST_INSERT_ID();

INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 1, 'Head', 'Verify', 'Head', '1980-01-01', 'Test', 'Female', 'Single', 'Filipino');

SELECT 'TEST 1: future date of birth. EXPECTED: ERROR' AS test_case;
INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 2, 'Son', 'Verify', 'Future', CURDATE() + INTERVAL 1 DAY, 'Test', 'Male', 'Single', 'Filipino');

SELECT 'TEST 2: blank last name. EXPECTED: ERROR' AS test_case;
INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 3, 'Son', '   ', 'Blank', '2000-01-01', 'Test', 'Male', 'Single', 'Filipino');

SELECT 'TEST 3: second active household head. EXPECTED: ERROR' AS test_case;
INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 4, 'Head', 'Verify', 'SecondHead', '1981-01-01', 'Test', 'Male', 'Single', 'Filipino');

SELECT 'TEST 4: same person twice (case differs). EXPECTED: ERROR' AS test_case;
INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 5, 'Spouse', 'VERIFY', '  head ', '1980-01-01', 'Test', 'Female', 'Single', 'Filipino');

SELECT 'TEST 5: invalid sex value. EXPECTED: ERROR' AS test_case;
INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, first_name,
    date_of_birth, place_of_birth, sex, marital_status, citizenship)
VALUES (@test_household, 6, 'Son', 'Verify', 'Enum', '2001-01-01', 'Test', 'Unknown', 'Single', 'Filipino');

SELECT 'TEST 6: delete a street that is in use. EXPECTED: ERROR' AS test_case;
DELETE FROM streets WHERE id = @test_street;

SELECT 'TEST 7: archive a household with active members. EXPECTED: ERROR' AS test_case;
UPDATE households SET archived_at = NOW() WHERE id = @test_household;

SELECT 'TEST 8: modify the audit trail. EXPECTED: ERROR' AS test_case;
UPDATE audit_trails SET action = 'MODIFIED' ORDER BY audit_id DESC LIMIT 1;

SELECT 'TEST 9: delete from the audit trail. EXPECTED: ERROR' AS test_case;
DELETE FROM audit_trails ORDER BY audit_id DESC LIMIT 1;

SELECT 'TEST 10: forge a data-change audit event. EXPECTED: ERROR' AS test_case;
CALL sp_log_event(NULL, 'forger', 'DELETE', 'Inhabitants', 'Forged entry', NULL, NULL);

SELECT 'CHECK: this session made direct changes. EXPECTED: rows labelled DIRECT_SQL' AS test_case;
SELECT audit_id, username, action, module, description, db_account
FROM audit_trails
ORDER BY audit_id DESC
LIMIT 5;

ROLLBACK;
SELECT 'Verification finished. All test data was rolled back.' AS result;

-- ============================================================
-- END OF 99_verify_tests.sql
-- ============================================================
