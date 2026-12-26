-- Dimension: one row per customer
CREATE OR REPLACE VIEW gold.dim_customer AS
SELECT customer_id, meter_id, region, property_type, status, start_date, tariff_type
FROM silver_ext.customers
WITH NO SCHEMA BINDING
