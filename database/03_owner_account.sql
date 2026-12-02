-- ============================================================
-- RBI SYSTEM
-- FILE   : 03_owner_account.sql
-- SUMMARY: Creates rbi_owner, the account that owns every trigger,
--          procedure and view.
--
-- DETAILED:
--   Stored programs run with the privileges of their DEFINER. Owning
--   them with a dedicated account (instead of root) limits what they
--   can do to exactly the list below. The account is LOCKED and gets a
--   random password, so nobody can ever log in as it.
--
--   This is why the application account never needs INSERT on
--   audit_trails: the triggers write audit rows as rbi_owner.
--
--   Run with the target database selected ("ON *" means "this
--   database" and fails if none is selected).
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'rbi_owner'@'localhost' ACCOUNT LOCK;

-- A random password that is never stored or shown anywhere.
EXECUTE IMMEDIATE CONCAT(
    "ALTER USER 'rbi_owner'@'localhost' IDENTIFIED BY ",
    QUOTE(SHA2(CONCAT(UUID(), RAND(), UUID()), 256)),
    " ACCOUNT LOCK"
);

-- Read data, run triggers, and let triggers call the audit procedures.
GRANT SELECT, TRIGGER, EXECUTE ON * TO 'rbi_owner'@'localhost';

-- Write the audit trail.
GRANT INSERT ON audit_trails TO 'rbi_owner'@'localhost';

-- Needed only by the purge procedures.
GRANT UPDATE, DELETE ON inhabitant_registrations TO 'rbi_owner'@'localhost';
GRANT DELETE ON inhabitants TO 'rbi_owner'@'localhost';
GRANT DELETE ON households TO 'rbi_owner'@'localhost';

-- ============================================================
-- END OF 03_owner_account.sql
-- ============================================================
