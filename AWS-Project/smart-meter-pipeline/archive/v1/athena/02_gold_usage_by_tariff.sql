-- Gold: customers, energy and ESTIMATED cost per tariff (illustrative rates, current tariff)
CREATE OR REPLACE VIEW smp_visakh_db.gold_usage_by_tariff AS
SELECT
    c.tariff_type,
    COUNT(DISTINCT c.customer_id)                                              AS customers,
    COUNT(DISTINCT CASE WHEN c.status = 'ACTIVE' THEN c.customer_id END)       AS active_customers,
    ROUND(COALESCE(SUM(r.kwh_consumed), 0), 2)                                 AS total_kwh,
    ROUND(COALESCE(SUM(r.kwh_consumed), 0) * MAX(t.unit_rate_p_per_kwh) / 100.0
          + COUNT(r.reading_id) * MAX(t.standing_charge_p_per_day) / 100.0, 2) AS est_cost_gbp
FROM smp_visakh_db.customers c
JOIN smp_visakh_db.tariffs t ON c.tariff_type = t.tariff_type
LEFT JOIN smp_visakh_db.meter_readings r ON r.meter_id = c.meter_id
GROUP BY c.tariff_type
