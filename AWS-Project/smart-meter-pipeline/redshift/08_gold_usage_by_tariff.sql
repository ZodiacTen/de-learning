-- Gold: customers, energy and ESTIMATED cost per tariff (illustrative rates, current tariff)
CREATE OR REPLACE VIEW gold.gold_usage_by_tariff AS
SELECT
    c.tariff_type,
    COUNT(DISTINCT c.customer_id)                                              AS customers,
    COUNT(DISTINCT CASE WHEN c.status = 'ACTIVE' THEN c.customer_id END)       AS active_customers,
    ROUND(COALESCE(SUM(f.kwh_consumed), 0), 2)::DECIMAL(18,2)                                 AS total_kwh,
    ROUND(COALESCE(SUM(f.kwh_consumed), 0) * MAX(t.unit_rate_p_per_kwh) / 100.0
          + COUNT(f.reading_id) * MAX(t.standing_charge_p_per_day) / 100.0, 2)::DECIMAL(18,2) AS est_cost_gbp
FROM gold.dim_customer c
JOIN gold.dim_tariff t ON c.tariff_type = t.tariff_type
LEFT JOIN gold.fact_meter_readings f ON f.customer_id = c.customer_id
GROUP BY c.tariff_type
WITH NO SCHEMA BINDING
