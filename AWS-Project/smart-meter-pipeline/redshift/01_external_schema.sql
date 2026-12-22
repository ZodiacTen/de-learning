-- Bridge: lets Redshift read the Silver Iceberg tables in S3 (no data copied)
CREATE EXTERNAL SCHEMA IF NOT EXISTS silver_ext
FROM DATA CATALOG
DATABASE 'smp_visakh_db'
REGION 'eu-west-2'
IAM_ROLE default
