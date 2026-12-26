-- One row per customer: current details, and totals over all versions of the customer
DROP MATERIALIZED VIEW IF EXISTS gold.mv_customer_summary;
CREATE MATERIALIZED VIEW gold.mv_customer_summary AS
SELECT
    c.customer_id, c.meter_id, c.region, c.tariff_type, c.property_type, c.status, c.start_date,
    c.version_number                                  AS tariff_versions,
    COALESCE(u.reading_days, 0)                       AS reading_days,
    COALESCE(u.total_kwh, 0)::DECIMAL(18,2)           AS total_kwh,
    COALESCE(u.est_cost_gbp, 0)::DECIMAL(18,2)        AS est_cost_gbp
FROM gold_ext.dim_customer c
LEFT JOIN (
    SELECT v.customer_id, COUNT(*) AS reading_days, SUM(f.kwh_consumed) AS total_kwh,
           SUM(f.kwh_consumed * t.unit_rate_p_per_kwh / 100.0
               + t.standing_charge_p_per_day / 100.0) AS est_cost_gbp
    FROM gold_ext.fact_meter_readings f
    JOIN gold_ext.dim_customer v ON v.customer_key = f.customer_key
    JOIN gold_ext.dim_tariff t   ON t.tariff_key = f.tariff_key
    GROUP BY v.customer_id
) u ON u.customer_id = c.customer_id
WHERE c.is_current
