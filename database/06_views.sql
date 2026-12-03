-- ============================================================
-- RBI SYSTEM
-- FILE   : 06_views.sql
-- SUMMARY: Read-only views for the dashboard and reports.
--
-- DETAILED:
--   Age is calculated here from date_of_birth and never stored (3NF).
--   "Active" means neither the resident nor the household is archived.
--   SQL SECURITY INVOKER: a view never gives the caller more access
--   than the caller already has on the underlying tables.
-- ============================================================

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
SET SESSION sql_mode = 'STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION';

-- ------------------------------------------------------------
-- One row per active resident with computed age and full address.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_inhabitant_profile AS
SELECT
    i.id AS inhabitant_id,
    i.household_id,
    h.household_number,
    i.member_number,
    i.relationship_to_head,
    i.last_name,
    i.first_name,
    i.middle_name,
    i.ext,
    CONCAT(i.last_name, ', ', i.first_name,
           IFNULL(CONCAT(' ', i.middle_name), ''),
           IFNULL(CONCAT(' ', i.ext), '')) AS full_name,
    i.date_of_birth,
    TIMESTAMPDIFF(YEAR, i.date_of_birth, CURDATE()) AS age,
    CASE
        WHEN TIMESTAMPDIFF(YEAR, i.date_of_birth, CURDATE()) < 13 THEN 'Child (0-12)'
        WHEN TIMESTAMPDIFF(YEAR, i.date_of_birth, CURDATE()) < 18 THEN 'Teen (13-17)'
        WHEN TIMESTAMPDIFF(YEAR, i.date_of_birth, CURDATE()) < 60 THEN 'Adult (18-59)'
        ELSE 'Senior (60+)'
    END AS age_group,
    i.place_of_birth,
    i.sex,
    i.marital_status,
    i.citizenship,
    i.occupation,
    h.house_no,
    h.street_id,
    s.name AS street_name,
    h.zone_id,
    z.name AS zone_name,
    h.sitio_id,
    st.name AS sitio_name,
    b.barangay,
    b.city,
    b.province,
    b.region,
    CONCAT_WS(', ', CONCAT(h.house_no, ' ', s.name), st.name, z.name,
              b.barangay, b.city, b.province) AS full_address,
    i.created_at,
    i.updated_at
FROM inhabitants i
JOIN households h    ON h.id = i.household_id
JOIN streets s       ON s.id = h.street_id
LEFT JOIN zone z     ON z.id = h.zone_id
LEFT JOIN sitio st   ON st.id = h.sitio_id
JOIN barangay_name b ON b.id = h.barangay_id
WHERE i.archived_at IS NULL
  AND h.archived_at IS NULL;

-- ------------------------------------------------------------
-- Households and residents per zone (zones with none show zero).
-- Households without a zone are counted in one row with a NULL zone.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_population_by_zone AS
SELECT
    z.id AS zone_id,
    z.name AS zone_name,
    COUNT(DISTINCT h.id) AS household_count,
    COUNT(i.id) AS inhabitant_count,
    COALESCE(SUM(i.sex = 'Male'), 0) AS male_count,
    COALESCE(SUM(i.sex = 'Female'), 0) AS female_count
FROM zone z
LEFT JOIN households h  ON h.zone_id = z.id AND h.archived_at IS NULL
LEFT JOIN inhabitants i ON i.household_id = h.id AND i.archived_at IS NULL
GROUP BY z.id, z.name
UNION ALL
SELECT
    NULL,
    NULL,
    COUNT(DISTINCT h.id),
    COUNT(i.id),
    COALESCE(SUM(i.sex = 'Male'), 0),
    COALESCE(SUM(i.sex = 'Female'), 0)
FROM households h
LEFT JOIN inhabitants i ON i.household_id = h.id AND i.archived_at IS NULL
WHERE h.zone_id IS NULL AND h.archived_at IS NULL
HAVING COUNT(h.id) > 0;

-- ------------------------------------------------------------
-- Population pyramid: five-year age bands by sex.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_age_sex_pyramid AS
SELECT
    LEAST(FLOOR(age / 5) * 5, 80) AS band_start,
    IF(age >= 80, '80+', CONCAT(FLOOR(age / 5) * 5, '-', FLOOR(age / 5) * 5 + 4)) AS age_band,
    sex,
    COUNT(*) AS inhabitant_count
FROM v_inhabitant_profile
GROUP BY band_start, age_band, sex;

-- ------------------------------------------------------------
-- Civil status distribution.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_civil_status AS
SELECT marital_status, COUNT(*) AS inhabitant_count
FROM v_inhabitant_profile
GROUP BY marital_status;

-- ------------------------------------------------------------
-- Active member count of each active household.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_household_size AS
SELECT
    h.id AS household_id,
    h.household_number,
    h.zone_id,
    z.name AS zone_name,
    COUNT(i.id) AS member_count
FROM households h
LEFT JOIN zone z ON z.id = h.zone_id
LEFT JOIN inhabitants i ON i.household_id = h.id AND i.archived_at IS NULL
WHERE h.archived_at IS NULL
GROUP BY h.id, h.household_number, h.zone_id, z.name;

-- ------------------------------------------------------------
-- Single-row dashboard KPIs.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_dashboard_kpis AS
SELECT
    (SELECT COUNT(*) FROM v_inhabitant_profile) AS total_residents,
    (SELECT COUNT(*) FROM households WHERE archived_at IS NULL) AS total_households,
    (SELECT IFNULL(ROUND(AVG(member_count), 2), 0) FROM v_household_size) AS average_household_size,
    (SELECT COUNT(*) FROM v_inhabitant_profile WHERE sex = 'Male') AS male_count,
    (SELECT COUNT(*) FROM v_inhabitant_profile WHERE sex = 'Female') AS female_count,
    (SELECT COUNT(*) FROM v_inhabitant_profile WHERE age < 18) AS minor_count,
    (SELECT COUNT(*) FROM v_inhabitant_profile WHERE age >= 18) AS voting_age_count,
    (SELECT COUNT(*) FROM v_inhabitant_profile WHERE age >= 60) AS senior_count,
    (SELECT COUNT(*) FROM v_inhabitant_profile
      WHERE created_at >= DATE_FORMAT(CURDATE(), '%Y-%m-01')) AS new_this_month,
    (SELECT COUNT(*) FROM inhabitant_registrations WHERE status = 'Pending') AS pending_registrations;

-- ------------------------------------------------------------
-- Residents registered per month.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_monthly_registrations AS
SELECT DATE_FORMAT(created_at, '%Y-%m') AS month_label, COUNT(*) AS registered_count
FROM inhabitants
WHERE archived_at IS NULL
GROUP BY month_label;

-- ------------------------------------------------------------
-- Audit activity per day and action.
-- ------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'rbi_owner'@'localhost' SQL SECURITY INVOKER VIEW v_audit_summary_daily AS
SELECT DATE(created_at) AS activity_date, action, COUNT(*) AS event_count
FROM audit_trails
GROUP BY activity_date, action;

-- ============================================================
-- END OF 06_views.sql
-- ============================================================
