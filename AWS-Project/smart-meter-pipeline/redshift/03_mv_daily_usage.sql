-- Energy and ESTIMATED cost per day, region, tariff and property type, and which load added the readings.
-- The dashboard filters use these columns. Each reading uses the tariff that applied on that day (SCD type 2).
DROP MATERIALIZED VIEW IF EXISTS gold.mv_daily_usage;
CREATE MATERIALIZED VIEW gold.mv_daily_usage AS
SELECT
    d.full_date                                       AS reading_date,
    c.region,
    c.tariff_type,
    c.property_type,
    f.load_type,
    COUNT(*)                                          AS readings,
    SUM(f.kwh_consumed)::DECIMAL(18,2)                AS total_kwh,
    SUM(f.kwh_consumed * t.unit_rate_p_per_kwh / 100.0
        + t.standing_charge_p_per_day / 100.0)::DECIMAL(18,4) AS est_cost_gbp,
    SUM(CASE WHEN f.is_corrected THEN 1 ELSE 0 END)   AS corrected_readings
FROM gold_ext.fact_meter_readings f
JOIN gold_ext.dim_date d     ON d.date_key = f.date_key
JOIN gold_ext.dim_customer c ON c.customer_key = f.customer_key
JOIN gold_ext.dim_tariff t   ON t.tariff_key = f.tariff_key
GROUP BY d.full_date, c.region, c.tariff_type, c.property_type, f.load_type
