-- ============================================================
-- RBI SYSTEM (Barangay Inhabitant Record Management System)
-- FILE   : 01_schema.sql
-- SUMMARY: Creates every table, key, index and constraint.
--
-- DETAILED:
--   Target engine : MariaDB 10.11 (XAMPP), InnoDB, utf8mb4_unicode_ci.
--   Normal form   : 3NF. Derived values such as age are never stored;
--                   they are computed in the views (06_views.sql).
--   Database      : this file contains no CREATE DATABASE / USE. The
--                   caller selects the database, so the same file builds
--                   both rbi_db and rbi_db_test.
--
--   REFERENTIAL ACTION POLICY
--   Every foreign key is ON DELETE RESTRICT / ON UPDATE RESTRICT.
--   MariaDB does not fire triggers for rows changed by a foreign-key
--   cascade, so CASCADE or SET NULL would change data without leaving
--   an audit record. Primary keys are surrogate AUTO_INCREMENT values
--   that never change, so nothing is lost by restricting them.
--
--   RUN ORDER : 01 -> 07 (see database/README.md). Run on an empty
--               database; the script fails loudly if a table exists.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';


-- ============================================================
-- 1. ROLES
-- PURPOSE     : System access roles.
-- RELATIONSHIP: One role has many users; many-to-many with permissions.
-- ============================================================
CREATE TABLE roles (
    role_id     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    role_name   VARCHAR(50) NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_roles_name UNIQUE (role_name),
    CONSTRAINT chk_roles_name CHECK (TRIM(role_name) <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 2. PERMISSIONS
-- PURPOSE     : Catalogue of actions that can be granted to a role.
--               The application checks these codes, not role names.
-- ============================================================
CREATE TABLE permissions (
    permission_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code          VARCHAR(60)  NOT NULL,
    module        VARCHAR(50)  NOT NULL,
    description   VARCHAR(255) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_permissions_code UNIQUE (code),
    CONSTRAINT chk_permissions_code CHECK (TRIM(code) <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 3. ROLE_PERMISSIONS (junction table)
-- PURPOSE     : Which permissions each role holds (RBAC).
-- KEY         : Composite primary key prevents duplicate grants.
-- ============================================================
CREATE TABLE role_permissions (
    role_id       INT UNSIGNED NOT NULL,
    permission_id INT UNSIGNED NOT NULL,
    granted_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_role_permissions PRIMARY KEY (role_id, permission_id),
    CONSTRAINT fk_role_permissions_role
        FOREIGN KEY (role_id) REFERENCES roles (role_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_role_permissions_permission
        FOREIGN KEY (permission_id) REFERENCES permissions (permission_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_role_permissions_permission (permission_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 4. USERS
-- PURPOSE     : Authenticated system accounts.
-- SECURITY    : Only bcrypt hashes are stored. Accounts are never
--               deleted, only set Inactive or Suspended, so the audit
--               trail can always name who did what.
-- ============================================================
CREATE TABLE users (
    user_id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    role_id               INT UNSIGNED NOT NULL,
    username              VARCHAR(50)  NOT NULL,
    password_hash         VARCHAR(255) NOT NULL,
    email                 VARCHAR(255) NOT NULL,
    last_name             VARCHAR(100) NOT NULL,
    first_name            VARCHAR(100) NOT NULL,
    middle_name           VARCHAR(100) NULL,
    account_status        ENUM('Active','Inactive','Suspended') NOT NULL DEFAULT 'Active',

    -- Login security state (lockout and forced password change)
    failed_login_attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until          DATETIME NULL,
    last_login_at         DATETIME NULL,
    password_changed_at   DATETIME NULL,
    must_change_password  BOOLEAN NOT NULL DEFAULT TRUE,

    created_at            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_users_username UNIQUE (username),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT chk_users_username CHECK (username REGEXP '^[A-Za-z0-9_.]{3,50}$'),
    CONSTRAINT chk_users_email CHECK (email LIKE '%_@_%._%'),
    -- A bcrypt hash is always 60 characters; this rejects plain-text passwords.
    CONSTRAINT chk_users_password_hash CHECK (CHAR_LENGTH(password_hash) >= 60),
    CONSTRAINT chk_users_last_name CHECK (TRIM(last_name) <> ''),
    CONSTRAINT chk_users_first_name CHECK (TRIM(first_name) <> ''),
    CONSTRAINT chk_users_middle_name CHECK (middle_name IS NULL OR TRIM(middle_name) <> ''),
    CONSTRAINT fk_users_roles
        FOREIGN KEY (role_id) REFERENCES roles (role_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_users_role (role_id),
    INDEX idx_users_status (account_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 5. PASSWORD_HISTORY
-- PURPOSE     : Previous password hashes, used to block reuse.
-- ============================================================
CREATE TABLE password_history (
    history_id    BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id       INT UNSIGNED NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_password_history_hash CHECK (CHAR_LENGTH(password_hash) >= 60),
    CONSTRAINT fk_password_history_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_password_history_user (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 6. BARANGAY_NAME
-- PURPOSE     : The official barangay location.
-- DESIGN      : One barangay is configured for this system.
-- ============================================================
CREATE TABLE barangay_name (
    id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    region     VARCHAR(150) NOT NULL,
    province   VARCHAR(150) NOT NULL,
    city       VARCHAR(150) NOT NULL,
    barangay   VARCHAR(150) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_barangay_location UNIQUE (region, province, city, barangay),
    CONSTRAINT chk_barangay_location CHECK (
        TRIM(region) <> '' AND TRIM(province) <> ''
        AND TRIM(city) <> '' AND TRIM(barangay) <> ''
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 7-9. ADDRESS LOOKUPS: STREETS, ZONE, SITIO
-- PURPOSE     : Address classifications used by households.
-- DELETE RULE : Hard delete is allowed only while no household uses
--               the row (foreign key RESTRICT).
-- ============================================================
CREATE TABLE streets (
    id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_streets_name UNIQUE (name),
    CONSTRAINT chk_streets_name CHECK (TRIM(name) <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE zone (
    id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_zone_name UNIQUE (name),
    CONSTRAINT chk_zone_name CHECK (TRIM(name) <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE sitio (
    id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_sitio_name UNIQUE (name),
    CONSTRAINT chk_sitio_name CHECK (TRIM(name) <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 10. HOUSEHOLDS
-- PURPOSE      : Household registration and address.
-- RELATIONSHIPS: Barangay, Street, Zone, Sitio each 1:N Households.
-- ARCHIVE      : archived_at IS NULL means the record is active.
--                "Delete" in the application archives the row.
-- ============================================================
CREATE TABLE households (
    id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    barangay_id      BIGINT UNSIGNED NOT NULL,
    household_number VARCHAR(50) NOT NULL,
    house_no         VARCHAR(50) NOT NULL,
    street_id        BIGINT UNSIGNED NOT NULL,
    zone_id          BIGINT UNSIGNED NOT NULL,
    sitio_id         BIGINT UNSIGNED NULL,

    archived_at      DATETIME NULL,
    archived_by      INT UNSIGNED NULL,
    archive_reason   VARCHAR(255) NULL,

    created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_barangay_household UNIQUE (barangay_id, household_number),
    CONSTRAINT chk_household_number CHECK (TRIM(household_number) <> ''),
    CONSTRAINT chk_household_house_no CHECK (TRIM(house_no) <> ''),
    -- Archive details may exist only on an archived row.
    CONSTRAINT chk_household_archive CHECK (
        archived_at IS NOT NULL OR (archived_by IS NULL AND archive_reason IS NULL)
    ),
    CONSTRAINT fk_household_barangay
        FOREIGN KEY (barangay_id) REFERENCES barangay_name (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_household_street
        FOREIGN KEY (street_id) REFERENCES streets (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_household_zone
        FOREIGN KEY (zone_id) REFERENCES zone (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_household_sitio
        FOREIGN KEY (sitio_id) REFERENCES sitio (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_household_archived_by
        FOREIGN KEY (archived_by) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_household_barangay (barangay_id),
    INDEX idx_household_street (street_id),
    INDEX idx_household_zone (zone_id),
    INDEX idx_household_sitio (sitio_id),
    INDEX idx_household_archived (archived_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 11. INHABITANTS
-- PURPOSE      : Individual resident records.
-- RELATIONSHIP : One household has many inhabitants.
-- MEMBER NUMBER: Unique within each household.
--
-- GENERATED COLUMNS (computed by the database, never written to)
--   identity_key      : normalised name + birth date. UNIQUE, so the
--                       same person cannot be registered twice. The
--                       unicode_ci collation also ignores letter case
--                       and accents (Pena = Peña).
--   head_household_id : household_id only for an active Head, otherwise
--                       NULL. UNIQUE, so each household has at most one
--                       active head (NULLs never collide).
-- ============================================================
CREATE TABLE inhabitants (
    id                   BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    household_id         BIGINT UNSIGNED NOT NULL,
    member_number        INT UNSIGNED NOT NULL,
    relationship_to_head ENUM(
        'Head','Spouse','Son','Daughter','Father','Mother','Brother','Sister',
        'Grandchild','Grandparent','Other Relative','Non-relative'
    ) NOT NULL,

    last_name            VARCHAR(100) NOT NULL,
    first_name           VARCHAR(100) NOT NULL,
    middle_name          VARCHAR(100) NULL,
    ext                  VARCHAR(20)  NULL,

    date_of_birth        DATE NOT NULL,
    place_of_birth       VARCHAR(255) NOT NULL,
    sex                  ENUM('Male','Female') NOT NULL,
    marital_status       ENUM('Single','Married','Widow/er','Separated') NOT NULL,
    citizenship          VARCHAR(100) NOT NULL,
    occupation           VARCHAR(150) NULL,

    archived_at          DATETIME NULL,
    archived_by          INT UNSIGNED NULL,
    archive_reason       VARCHAR(255) NULL,

    identity_key         VARCHAR(355) AS (
        CONCAT_WS('|',
            LOWER(TRIM(last_name)),
            LOWER(TRIM(first_name)),
            LOWER(TRIM(IFNULL(middle_name, ''))),
            LOWER(TRIM(IFNULL(ext, ''))),
            date_of_birth)
    ) STORED,
    head_household_id    BIGINT UNSIGNED AS (
        IF(relationship_to_head = 'Head' AND archived_at IS NULL, household_id, NULL)
    ) STORED,

    created_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_household_member UNIQUE (household_id, member_number),
    CONSTRAINT uq_inhabitant_identity UNIQUE (identity_key),
    CONSTRAINT uq_inhabitant_head UNIQUE (head_household_id),
    CONSTRAINT chk_inhabitant_member_number CHECK (member_number > 0),
    CONSTRAINT chk_inhabitant_last_name CHECK (TRIM(last_name) <> ''),
    CONSTRAINT chk_inhabitant_first_name CHECK (TRIM(first_name) <> ''),
    CONSTRAINT chk_inhabitant_middle_name CHECK (middle_name IS NULL OR TRIM(middle_name) <> ''),
    CONSTRAINT chk_inhabitant_ext CHECK (ext IS NULL OR TRIM(ext) <> ''),
    -- Lower bound only. "Not in the future" needs CURDATE(), so it is a trigger.
    CONSTRAINT chk_inhabitant_birth CHECK (date_of_birth >= '1880-01-01'),
    CONSTRAINT chk_inhabitant_birthplace CHECK (TRIM(place_of_birth) <> ''),
    CONSTRAINT chk_inhabitant_citizenship CHECK (TRIM(citizenship) <> ''),
    CONSTRAINT chk_inhabitant_archive CHECK (
        archived_at IS NOT NULL OR (archived_by IS NULL AND archive_reason IS NULL)
    ),
    CONSTRAINT fk_inhabitants_household
        FOREIGN KEY (household_id) REFERENCES households (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_inhabitants_archived_by
        FOREIGN KEY (archived_by) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_inhabitant_name (last_name, first_name),
    INDEX idx_inhabitant_birth (date_of_birth),
    INDEX idx_inhabitant_sex (sex),
    INDEX idx_inhabitant_archived (archived_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 12. INHABITANT_REGISTRATIONS
-- PURPOSE : Approval queue. A registration waits here as 'Pending'
--           until a reviewer approves or rejects it, oldest first
--           (FIFO on submitted_at, request_id).
-- DESIGN  : pending_identity_key is NULL once reviewed, so the same
--           person cannot be queued twice at the same time.
-- ============================================================
CREATE TABLE inhabitant_registrations (
    request_id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    household_id           BIGINT UNSIGNED NOT NULL,
    relationship_to_head   ENUM(
        'Head','Spouse','Son','Daughter','Father','Mother','Brother','Sister',
        'Grandchild','Grandparent','Other Relative','Non-relative'
    ) NOT NULL,

    last_name              VARCHAR(100) NOT NULL,
    first_name             VARCHAR(100) NOT NULL,
    middle_name            VARCHAR(100) NULL,
    ext                    VARCHAR(20)  NULL,
    date_of_birth          DATE NOT NULL,
    place_of_birth         VARCHAR(255) NOT NULL,
    sex                    ENUM('Male','Female') NOT NULL,
    marital_status         ENUM('Single','Married','Widow/er','Separated') NOT NULL,
    citizenship            VARCHAR(100) NOT NULL,
    occupation             VARCHAR(150) NULL,

    status                 ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
    submitted_by           INT UNSIGNED NOT NULL,
    submitted_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_by            INT UNSIGNED NULL,
    reviewed_at            DATETIME NULL,
    review_remarks         VARCHAR(255) NULL,
    approved_inhabitant_id BIGINT UNSIGNED NULL,

    pending_identity_key   VARCHAR(355) AS (
        IF(status = 'Pending',
           CONCAT_WS('|',
               LOWER(TRIM(last_name)),
               LOWER(TRIM(first_name)),
               LOWER(TRIM(IFNULL(middle_name, ''))),
               LOWER(TRIM(IFNULL(ext, ''))),
               date_of_birth),
           NULL)
    ) STORED,

    updated_at             TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_registration_pending_identity UNIQUE (pending_identity_key),
    CONSTRAINT chk_registration_last_name CHECK (TRIM(last_name) <> ''),
    CONSTRAINT chk_registration_first_name CHECK (TRIM(first_name) <> ''),
    CONSTRAINT chk_registration_middle_name CHECK (middle_name IS NULL OR TRIM(middle_name) <> ''),
    CONSTRAINT chk_registration_ext CHECK (ext IS NULL OR TRIM(ext) <> ''),
    CONSTRAINT chk_registration_birth CHECK (date_of_birth >= '1880-01-01'),
    CONSTRAINT chk_registration_birthplace CHECK (TRIM(place_of_birth) <> ''),
    CONSTRAINT chk_registration_citizenship CHECK (TRIM(citizenship) <> ''),
    -- Pending rows carry no review data; reviewed rows must say who and when.
    CONSTRAINT chk_registration_review CHECK (
        (status = 'Pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
        OR (status <> 'Pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    ),
    CONSTRAINT chk_registration_reject_reason CHECK (
        status <> 'Rejected' OR (review_remarks IS NOT NULL AND TRIM(review_remarks) <> '')
    ),
    CONSTRAINT chk_registration_approved_link CHECK (
        approved_inhabitant_id IS NULL OR status = 'Approved'
    ),
    CONSTRAINT fk_registration_household
        FOREIGN KEY (household_id) REFERENCES households (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_registration_submitted_by
        FOREIGN KEY (submitted_by) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_registration_reviewed_by
        FOREIGN KEY (reviewed_by) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_registration_inhabitant
        FOREIGN KEY (approved_inhabitant_id) REFERENCES inhabitants (id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_registration_queue (status, submitted_at, request_id),
    INDEX idx_registration_household (household_id),
    INDEX idx_registration_submitter (submitted_by)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 13. AUDIT_TRAILS
-- PURPOSE : Who did what, when, to which record.
-- SECURITY: Append-only. Written only by database triggers and stored
--           procedures; the application account has SELECT only.
-- COLUMNS : source     TRIGGER = data change, APP = application event.
--           db_account The MariaDB login that caused the row (USER()).
--                      The client cannot choose this value.
-- ============================================================
CREATE TABLE audit_trails (
    audit_id    BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     INT UNSIGNED NULL,
    username    VARCHAR(50)  NULL,
    action      VARCHAR(100) NOT NULL,
    module      VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    table_name  VARCHAR(100) NULL,
    record_id   BIGINT UNSIGNED NULL,
    old_values  JSON NULL,
    new_values  JSON NULL,
    source      ENUM('APP','TRIGGER') NOT NULL,
    db_account  VARCHAR(190) NOT NULL,
    workstation VARCHAR(100) NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_audit_users
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    INDEX idx_audit_user (user_id),
    INDEX idx_audit_username (username),
    INDEX idx_audit_action (action),
    INDEX idx_audit_module (module),
    INDEX idx_audit_created (created_at),
    INDEX idx_audit_record (table_name, record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================
-- END OF 01_schema.sql
-- ============================================================
