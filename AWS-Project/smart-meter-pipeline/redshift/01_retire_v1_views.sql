-- Version 1 read Silver through views. Version 2 reads only the stored Gold tables.
DROP VIEW IF EXISTS gold.gold_daily_usage;
DROP VIEW IF EXISTS gold.gold_usage_by_tariff;
DROP VIEW IF EXISTS gold.gold_customer_summary;
DROP VIEW IF EXISTS gold.gold_pipeline_health;
DROP VIEW IF EXISTS gold.fact_meter_readings;
DROP VIEW IF EXISTS gold.dim_customer;
DROP VIEW IF EXISTS gold.dim_tariff;
DROP VIEW IF EXISTS gold.dim_date;
DROP SCHEMA IF EXISTS silver_ext
