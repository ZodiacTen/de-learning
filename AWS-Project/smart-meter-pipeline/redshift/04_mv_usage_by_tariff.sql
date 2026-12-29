-- Customers, energy and ESTIMATED cost per tariff, region and property type.
-- Customers are counted on their current tariff. Energy and cost use the tariff that applied on each day (SCD type 2).
DROP MATERIALIZED VIEW IF EXISTS gold.mv_usage_by_tariff;
CREATE MATERIALIZED VIEW gold.mv_usage_by_tariff AS
SELECT tariff_type, region, property_type,
       SUM(customers)                     AS customers,
       SUM(active_customers)              AS active_customers,
       SUM(total_kwh)::DECIMAL(18,2)      AS total_kwh,
       SUM(est_cost_gbp)::DECIMAL(18,4)   AS est_cost_gbp
FROM (
    SELECT tariff_type, region, property_type, 1 AS customers,
           CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END AS active_customers,
           0::FLOAT8 AS total_kwh, 0::FLOAT8 AS est_cost_gbp
    FROM gold_ext.dim_customer WHERE is_current
    UNION ALL
    SELECT c.tariff_type, c.region, c.property_type, 0, 0, f.kwh_consumed,
           f.kwh_consumed * t.unit_rate_p_per_kwh / 100.0 + t.standing_charge_p_per_day / 100.0
    FROM gold_ext.fact_meter_readings f
    JOIN gold_ext.dim_customer c ON c.customer_key = f.customer_key
    JOIN gold_ext.dim_tariff t   ON t.tariff_key = f.tariff_key
) x
GROUP BY tariff_type, region, property_type
