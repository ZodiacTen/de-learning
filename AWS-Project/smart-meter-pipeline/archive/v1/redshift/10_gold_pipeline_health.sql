-- Gold: one row per pipeline run (full load and incremental loads, data quality)
CREATE OR REPLACE VIEW gold.gold_pipeline_health AS
SELECT
    ROW_NUMBER() OVER (ORDER BY started_at)                                   AS run_number,
    run_id,
    CASE WHEN mode = 'full' THEN 'Full load' ELSE 'Incremental load' END      AS load_type,
    source,
    started_at,
    rows_read,
    duplicates_removed,
    rows_rejected,
    rows_inserted,
    rows_updated,
    tariff_changes,
    dates_fixed,
    reject_rate_pct,
    rejected_missing_field,
    rejected_invalid_kwh,
    rejected_invalid_date,
    rejected_unknown_meter,
    rejected_other,
    SUM(rows_inserted) OVER (ORDER BY started_at ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS silver_rows_loaded
FROM silver_ext.run_audit

WITH NO SCHEMA BINDING
