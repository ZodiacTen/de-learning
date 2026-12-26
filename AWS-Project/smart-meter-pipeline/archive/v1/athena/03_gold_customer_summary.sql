-- Gold: one row per customer (detail table, inactive customers, last reading date)
CREATE OR REPLACE VIEW smp_visakh_db.gold_customer_summary AS
SELECT
    c.customer_id,
    c.meter_id,
    c.region,
    c.tariff_type,
    c.property_type,
    c.status,
    c.start_date,
    COUNT(r.reading_id)                                                         AS reading_days,
    ROUND(COALESCE(SUM(r.kwh_consumed), 0), 2)                                  AS total_kwh,
    ROUND(COALESCE(AVG(r.kwh_consumed), 0), 2)                                  AS avg_kwh_per_day,
    ROUND(COALESCE(SUM(r.kwh_consumed), 0) * MAX(t.unit_rate_p_per_kwh) / 100.0
          + COUNT(r.reading_id) * MAX(t.standing_charge_p_per_day) / 100.0, 2)  AS est_cost_gbp,
    MAX(r.reading_date)                                                         AS last_reading_date
FROM smp_visakh_db.customers c
JOIN smp_visakh_db.tariffs t ON c.tariff_type = t.tariff_type
LEFT JOIN smp_visakh_db.meter_readings r ON r.meter_id = c.meter_id
GROUP BY c.customer_id, c.meter_id, c.region, c.tariff_type, c.property_type, c.status, c.start_date
