-- Energy and ESTIMATED cost per tariff. Each reading uses the tariff that applied on that day (SCD type 2).
-- Customers are counted on their current tariff.
DROP MATERIALIZED VIEW IF EXISTS gold.mv_usage_by_tariff;
CREATE MATERIALIZED VIEW gold.mv_usage_by_tariff AS
SELECT
    t.tariff_type,
    COALESCE(c.customers, 0)                          AS customers,
    COALESCE(c.active_customers, 0)                   AS active_customers,
    COALESCE(u.total_kwh, 0)::DECIMAL(18,2)           AS total_kwh,
    (COALESCE(u.total_kwh, 0) * t.unit_rate_p_per_kwh / 100.0
     + COALESCE(u.reading_days, 0) * t.standing_charge_p_per_day / 100.0)::DECIMAL(18,2) AS est_cost_gbp
FROM gold_ext.dim_tariff t
LEFT JOIN (
    SELECT tariff_type, COUNT(*) AS customers,
           SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_customers
    FROM gold_ext.dim_customer WHERE is_current GROUP BY tariff_type
) c ON c.tariff_type = t.tariff_type
LEFT JOIN (
    SELECT tariff_key, COUNT(*) AS reading_days, SUM(kwh_consumed) AS total_kwh
    FROM gold_ext.fact_meter_readings GROUP BY tariff_key
) u ON u.tariff_key = t.tariff_key
