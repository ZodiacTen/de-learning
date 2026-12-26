-- gold_ext: the Gold star schema in S3 (Iceberg), read through the Glue Data Catalog
CREATE EXTERNAL SCHEMA IF NOT EXISTS gold_ext
FROM DATA CATALOG
DATABASE 'smp_visakh_gold_db'
REGION 'eu-west-2'
IAM_ROLE default;
-- gold: the materialized views that feed the dashboard
CREATE SCHEMA IF NOT EXISTS gold
