-- Fact: one row per meter per day, with keys to the three dimensions
-- The tariff is the customer's CURRENT tariff (type 1, no history)
CREATE OR REPLACE VIEW gold.fact_meter_readings AS
SELECT
    r.reading_id,
    r.reading_date   AS date_key,
    c.customer_id,
    c.tariff_type,
    r.meter_id,
    r.kwh_consumed,
    r.is_corrected,
    r.date_fixed,
    r.load_run_id
FROM silver_ext.meter_readings r
JOIN silver_ext.customers c ON r.meter_id = c.meter_id
WITH NO SCHEMA BINDING
