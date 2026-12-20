-- Gold: energy used per day and region (usage trend, effect of each load)
CREATE OR REPLACE VIEW smp_visakh_db.gold_daily_usage AS
SELECT
    r.reading_date,
    c.region,
    COUNT(*)                          AS readings,
    ROUND(SUM(r.kwh_consumed), 2)     AS total_kwh,
    ROUND(AVG(r.kwh_consumed), 2)     AS avg_kwh_per_reading,
    COUNT_IF(r.is_corrected)          AS corrected_readings
FROM smp_visakh_db.meter_readings r
JOIN smp_visakh_db.customers c ON r.meter_id = c.meter_id
GROUP BY r.reading_date, c.region
