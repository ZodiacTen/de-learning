-- Energy per day and region, and which load added the readings
DROP MATERIALIZED VIEW IF EXISTS gold.mv_daily_usage;
CREATE MATERIALIZED VIEW gold.mv_daily_usage AS
SELECT
    d.full_date                                       AS reading_date,
    c.region,
    f.load_type,
    COUNT(*)                                          AS readings,
    SUM(f.kwh_consumed)::DECIMAL(18,2)                AS total_kwh,
    SUM(CASE WHEN f.is_corrected THEN 1 ELSE 0 END)   AS corrected_readings
FROM gold_ext.fact_meter_readings f
JOIN gold_ext.dim_date d     ON d.date_key = f.date_key
JOIN gold_ext.dim_customer c ON c.customer_key = f.customer_key
GROUP BY d.full_date, c.region, f.load_type
