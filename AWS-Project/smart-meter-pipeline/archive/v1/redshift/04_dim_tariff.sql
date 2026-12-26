-- Dimension: one row per tariff (illustrative rates)
CREATE OR REPLACE VIEW gold.dim_tariff AS
SELECT tariff_type, unit_rate_p_per_kwh, standing_charge_p_per_day
FROM silver_ext.tariffs
WITH NO SCHEMA BINDING
