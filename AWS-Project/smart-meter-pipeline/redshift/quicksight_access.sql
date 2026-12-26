-- Read-only access for the QuickSight user, which is created once by hand.
-- The password is never stored in Git. The user can read Gold only.
GRANT USAGE ON SCHEMA gold TO smp_quicksight;
GRANT SELECT ON gold.mv_daily_usage TO smp_quicksight;
GRANT SELECT ON gold.mv_usage_by_tariff TO smp_quicksight;
GRANT SELECT ON gold.mv_customer_summary TO smp_quicksight;
GRANT SELECT ON gold.mv_pipeline_health TO smp_quicksight
