
-- ============================================================
-- RBI SYSTEM
-- Resident / Barangay Information System
-- Database: rbi_db
-- MySQL 8.0+
-- Storage Engine: InnoDB
-- Character Set: utf8mb4
-- Normalization Target: Third Normal Form (3NF)
-- ============================================================


-- ============================================================
-- 1. DATABASE CONFIGURATION
-- ============================================================

CREATE DATABASE IF NOT EXISTS rbi_db
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE rbi_db;


-- ============================================================
-- 2. ROLES
-- PURPOSE: Stores system access roles.
-- RELATIONSHIP: One role can belong to many users.
-- ============================================================

CREATE TABLE IF NOT EXISTS roles (
    role_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


INSERT IGNORE INTO roles (role_name)
VALUES
    ('Administrator'),
    ('Standard User');


-- ============================================================
-- 3. USERS
-- PURPOSE: Stores authenticated system accounts.
-- RELATIONSHIP: Each user belongs to one role.
-- SECURITY: Passwords must be stored as secure password hashes.
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    user_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    role_id INT UNSIGNED NOT NULL,

    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
	last_name VARCHAR(255) NOT NULL,
	first_name VARCHAR(255) NOT NULL,
	middle_name VARCHAR(255),

    account_status ENUM(
        'Active',
        'Inactive',
        'Suspended'
    ) NOT NULL DEFAULT 'Active',

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_users_roles
        FOREIGN KEY (role_id)
        REFERENCES roles(role_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    INDEX idx_users_role (role_id),
    INDEX idx_users_status (account_status)

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 4. BARANGAY INFORMATION
-- PURPOSE: Stores the official barangay location.
-- DESIGN: One barangay is configured for this system.
-- ============================================================

CREATE TABLE IF NOT EXISTS barangay_name (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    region VARCHAR(150) NOT NULL,
    province VARCHAR(150) NOT NULL,
    city VARCHAR(150) NOT NULL,
    barangay VARCHAR(150) NOT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_barangay_location
        UNIQUE (region, province, city, barangay)

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 5. STREETS
-- PURPOSE: Stores registered street names.
-- RELATIONSHIP: One street can have many households.
-- ============================================================

CREATE TABLE IF NOT EXISTS streets (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    name VARCHAR(150) NOT NULL UNIQUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 6. ZONES
-- PURPOSE: Stores barangay zone or purok classifications.
-- RELATIONSHIP: One zone can have many households.
-- ============================================================

CREATE TABLE IF NOT EXISTS zone (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    name VARCHAR(100) NOT NULL UNIQUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 7. SITIOS
-- PURPOSE: Stores sitio classifications.
-- RELATIONSHIP: One sitio can have many households.
-- ============================================================

CREATE TABLE IF NOT EXISTS sitio (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    name VARCHAR(150) NOT NULL UNIQUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 8. HOUSEHOLDS
-- PURPOSE: Stores household registration and addresses.
-- RELATIONSHIPS:
-- Barangay 1:N Households
-- Street   1:N Households
-- Zone     1:N Households
-- Sitio    1:N Households
-- ============================================================

CREATE TABLE IF NOT EXISTS households (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    barangay_id BIGINT UNSIGNED NOT NULL,

    household_number VARCHAR(50) NOT NULL,
    house_no VARCHAR(50) NOT NULL,

    street_id BIGINT UNSIGNED NOT NULL,
    zone_id BIGINT UNSIGNED NOT NULL,
    sitio_id BIGINT UNSIGNED NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_barangay_household
        UNIQUE (barangay_id, household_number),

    CONSTRAINT fk_household_barangay
        FOREIGN KEY (barangay_id)
        REFERENCES barangay_name(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_household_street
        FOREIGN KEY (street_id)
        REFERENCES streets(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_household_zone
        FOREIGN KEY (zone_id)
        REFERENCES zone(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_household_sitio
        FOREIGN KEY (sitio_id)
        REFERENCES sitio(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,

    INDEX idx_household_barangay (barangay_id),
    INDEX idx_household_street (street_id),
    INDEX idx_household_zone (zone_id),
    INDEX idx_household_sitio (sitio_id)

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 9. INHABITANTS
-- PURPOSE: Stores individual resident information.
-- RELATIONSHIP: One household can have many inhabitants.
-- MEMBER NUMBER: Unique within each household.
-- ============================================================

CREATE TABLE IF NOT EXISTS inhabitants (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    household_id BIGINT UNSIGNED NOT NULL,
    member_number INT UNSIGNED NOT NULL,

    last_name VARCHAR(100) NOT NULL,
    first_name VARCHAR(100) NOT NULL,
    middle_name VARCHAR(100) NULL,
    ext VARCHAR(20) NULL,

    date_of_birth DATE NOT NULL,
    place_of_birth VARCHAR(255) NOT NULL,

    sex ENUM(
        'Male',
        'Female'
    ) NOT NULL,

    marital_status ENUM(
        'Single',
        'Married',
        'Widow/er',
        'Separated'
    ) NOT NULL,

    citizenship VARCHAR(100) NOT NULL,
    occupation VARCHAR(150) NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_household_member
        UNIQUE (household_id, member_number),

    CONSTRAINT fk_inhabitants_household
        FOREIGN KEY (household_id)
        REFERENCES households(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    INDEX idx_inhabitant_name (last_name, first_name),
    INDEX idx_inhabitant_birth (date_of_birth),
    INDEX idx_inhabitant_sex (sex)

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 10. AUDIT TRAILS
-- PURPOSE: Records user activities and database changes.
-- SECURITY: Append-only application records.
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_trails (
    audit_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NULL,
    username VARCHAR(50) NULL,

    action VARCHAR(100) NOT NULL,
    module VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,

    table_name VARCHAR(100) NULL,
    record_id BIGINT UNSIGNED NULL,

    old_values JSON NULL,
    new_values JSON NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_audit_users
        FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE SET NULL
        ON UPDATE RESTRICT,

    INDEX idx_audit_user (user_id),
    INDEX idx_audit_username (username),
    INDEX idx_audit_action (action),
    INDEX idx_audit_module (module),
    INDEX idx_audit_created (created_at),
    INDEX idx_audit_record (table_name, record_id)

) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 11. AUDIT SECURITY TRIGGERS
-- PURPOSE: Prevent modification and deletion of audit records.
-- ============================================================

DELIMITER //

DROP TRIGGER IF EXISTS prevent_audit_update //

CREATE TRIGGER prevent_audit_update
BEFORE UPDATE ON audit_trails
FOR EACH ROW
BEGIN

    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT =
        'Security Violation: Audit records cannot be modified.';

END //


DROP TRIGGER IF EXISTS prevent_audit_delete //

CREATE TRIGGER prevent_audit_delete
BEFORE DELETE ON audit_trails
FOR EACH ROW
BEGIN

    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT =
        'Security Violation: Audit records cannot be deleted.';

END //

DELIMITER ;


-- ============================================================
-- 12. APPLICATION DATABASE ACCOUNT
-- PURPOSE: Provides limited access to application operations.
-- SECURITY: No DROP, ALTER, TRUNCATE or audit modification.
-- ============================================================

CREATE USER IF NOT EXISTS 'rbi_app'@'localhost'
IDENTIFIED BY 'CHANGE_TO_A_STRONG_APP_PASSWORD';

-- Remove previously granted direct privileges.
REVOKE ALL PRIVILEGES, GRANT OPTION
FROM 'rbi_app'@'localhost';


-- Read role information.
GRANT SELECT ON rbi_db.roles
TO 'rbi_app'@'localhost';

-- Manage user accounts.
GRANT SELECT, INSERT, UPDATE ON rbi_db.users
TO 'rbi_app'@'localhost';

-- Read barangay information.
GRANT SELECT ON rbi_db.barangay_name
TO 'rbi_app'@'localhost';

-- Manage address classifications.
GRANT SELECT, INSERT, UPDATE ON rbi_db.streets
TO 'rbi_app'@'localhost';

GRANT SELECT, INSERT, UPDATE ON rbi_db.zone
TO 'rbi_app'@'localhost';

GRANT SELECT, INSERT, UPDATE ON rbi_db.sitio
TO 'rbi_app'@'localhost';

-- Manage household registrations.
GRANT SELECT, INSERT, UPDATE ON rbi_db.households
TO 'rbi_app'@'localhost';

-- Manage inhabitants.
GRANT SELECT, INSERT, UPDATE ON rbi_db.inhabitants
TO 'rbi_app'@'localhost';


-- ============================================================
-- 13. DEDICATED AUDIT WRITER ACCOUNT
-- PURPOSE: Separates audit recording from normal CRUD operations.
-- SECURITY: SELECT and INSERT only.
-- ============================================================

CREATE USER IF NOT EXISTS 'rbi_audit'@'localhost'
IDENTIFIED BY 'CHANGE_TO_A_STRONG_AUDIT_PASSWORD';

REVOKE ALL PRIVILEGES, GRANT OPTION
FROM 'rbi_audit'@'localhost';

GRANT SELECT, INSERT
ON rbi_db.audit_trails
TO 'rbi_audit'@'localhost';


-- ============================================================
-- 14. VERIFY DATABASE OBJECTS
-- ============================================================

SHOW TABLES;

DESCRIBE roles;
DESCRIBE users;
DESCRIBE barangay_name;
DESCRIBE streets;
DESCRIBE zone;
DESCRIBE sitio;
DESCRIBE households;
DESCRIBE inhabitants;
DESCRIBE audit_trails;


-- ============================================================
-- 15. VERIFY FOREIGN KEY RELATIONSHIPS
-- ============================================================

SELECT
    TABLE_NAME,
    COLUMN_NAME,
    CONSTRAINT_NAME,
    REFERENCED_TABLE_NAME,
    REFERENCED_COLUMN_NAME
FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = 'rbi_db'
AND REFERENCED_TABLE_NAME IS NOT NULL
ORDER BY TABLE_NAME;


-- ============================================================
-- 16. VERIFY AUDIT TRIGGERS
-- ============================================================

SHOW TRIGGERS
FROM rbi_db
LIKE 'audit_trails';


-- ============================================================
-- 17. VERIFY APPLICATION PRIVILEGES
-- ============================================================

SHOW GRANTS FOR 'rbi_app'@'localhost';

SHOW GRANTS FOR 'rbi_audit'@'localhost';


-- ============================================================
-- 18. SECURITY TESTING
-- IMPORTANT:
-- Connect separately using rbi_audit credentials.
-- ============================================================

-- TEST 1: INSERT
-- EXPECTED: SUCCESS

-- INSERT INTO rbi_db.audit_trails
-- (username, action, module, description)
-- VALUES
-- ('admin', 'LOGIN', 'AUTHENTICATION',
--  'Administrator logged into the system');


-- TEST 2: SELECT
-- EXPECTED: SUCCESS

-- SELECT * FROM rbi_db.audit_trails;


-- TEST 3: UPDATE
-- EXPECTED: FAIL

-- UPDATE rbi_db.audit_trails
-- SET action = 'MODIFIED'
-- WHERE audit_id = 1;


-- TEST 4: DELETE
-- EXPECTED: FAIL

-- DELETE FROM rbi_db.audit_trails
-- WHERE audit_id = 1;


-- TEST 5: TRUNCATE
-- EXPECTED: FAIL (NO DROP PRIVILEGE)

-- TRUNCATE TABLE rbi_db.audit_trails;


-- TEST 6: DROP
-- EXPECTED: FAIL (NO DROP PRIVILEGE)

-- DROP TABLE rbi_db.audit_trails;


-- TEST 7: ALTER
-- EXPECTED: FAIL (NO ALTER PRIVILEGE)

-- ALTER TABLE rbi_db.audit_trails
-- ADD COLUMN test_column VARCHAR(50);


-- ============================================================
-- END OF RBI DATABASE SCHEMA
-- ============================================================
