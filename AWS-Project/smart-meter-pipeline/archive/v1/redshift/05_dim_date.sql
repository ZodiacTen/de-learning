-- Dimension: one row per date that has readings
CREATE OR REPLACE VIEW gold.dim_date AS
SELECT
    reading_date                                                   AS date_key,
    EXTRACT(year FROM reading_date)                                AS year,
    EXTRACT(month FROM reading_date)                               AS month,
    TRIM(TO_CHAR(reading_date, 'Month'))                           AS month_name,
    EXTRACT(week FROM reading_date)                                AS week_number,
    TRIM(TO_CHAR(reading_date, 'Day'))                             AS day_name,
    CASE WHEN EXTRACT(dow FROM reading_date) IN (0, 6)
         THEN 'Weekend' ELSE 'Weekday' END                         AS day_type
FROM (SELECT DISTINCT reading_date FROM silver_ext.meter_readings) d
WITH NO SCHEMA BINDING
