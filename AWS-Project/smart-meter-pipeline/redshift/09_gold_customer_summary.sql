-- Gold: one row per customer (detail table, inactive customers, last reading date)
CREATE OR REPLACE VIEW gold.gold_customer_summary AS
SELECT
    c.customer_id,
    c.meter_id,
    c.region,
    c.tariff_type,
    c.property_type,
    c.status,
    c.start_date,
    COUNT(f.reading_id)                                                         AS reading_days,
    ROUND(COALESCE(SUM(f.kwh_consumed), 0), 2)::DECIMAL(18,2)                                  AS total_kwh,
    ROUND(COALESCE(AVG(f.kwh_consumed), 0), 2)::DECIMAL(18,2)                                  AS avg_kwh_per_day,
    ROUND(COALESCE(SUM(f.kwh_consumed), 0) * MAX(t.unit_rate_p_per_kwh) / 100.0
          + COUNT(f.reading_id) * MAX(t.standing_charge_p_per_day) / 100.0, 2)::DECIMAL(18,2)  AS est_cost_gbp,
    MAX(f.date_key)                                                             AS last_reading_date
FROM gold.dim_customer c
JOIN gold.dim_tariff t ON c.tariff_type = t.tariff_type
LEFT JOIN gold.fact_meter_readings f ON f.customer_id = c.customer_id
GROUP BY c.customer_id, c.meter_id, c.region, c.tariff_type, c.property_type, c.status, c.start_date
WITH NO SCHEMA BINDING
