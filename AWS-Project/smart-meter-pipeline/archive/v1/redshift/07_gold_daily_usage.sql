-- Gold: energy used per day and region (usage trend, effect of each load)
CREATE OR REPLACE VIEW gold.gold_daily_usage AS
SELECT
    f.date_key                                       AS reading_date,
    c.region,
    COUNT(*)                                         AS readings,
    ROUND(SUM(f.kwh_consumed), 2)::DECIMAL(18,2)                    AS total_kwh,
    ROUND(AVG(f.kwh_consumed), 2)::DECIMAL(18,2)                    AS avg_kwh_per_reading,
    SUM(CASE WHEN f.is_corrected THEN 1 ELSE 0 END)  AS corrected_readings
FROM gold.fact_meter_readings f
JOIN gold.dim_customer c ON f.customer_id = c.customer_id
GROUP BY f.date_key, c.region
WITH NO SCHEMA BINDING
