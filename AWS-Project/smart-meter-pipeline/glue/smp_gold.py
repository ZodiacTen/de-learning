"""Glue job 2, Silver to Gold: builds the star schema as stored Iceberg tables.

dim_date       one row per calendar day
dim_tariff     one row per tariff
dim_customer   SCD type 2: one row per customer VERSION, a tariff change adds a new version
fact_meter_readings   one row per meter per day, points to the version that was valid that day
pipeline_runs  copy of run_audit for the data quality page of the dashboard

--mode full         start with empty tables, then load everything
--mode incremental  MERGE only the differences, so existing surrogate keys never change
Both modes run the same steps. Running it twice changes nothing.
"""
import sys

DDL = {
    "dim_date": """date_key int, full_date date, year int, month int, month_name string,
                   week_number int, day_name string, day_type string""",
    "dim_tariff": """tariff_key int, tariff_type string, unit_rate_p_per_kwh double,
                     standing_charge_p_per_day double""",
    "dim_customer": """customer_key int, customer_id string, meter_id string, region string,
                       property_type string, status string, start_date date, tariff_type string,
                       version_number int, valid_from date, valid_to date, is_current boolean""",
    "fact_meter_readings": """reading_id string, date_key int, customer_key int, tariff_key int,
                              meter_id string, kwh_consumed double, reading_type string,
                              is_corrected boolean, date_fixed boolean, load_type string,
                              last_run_id string""",
}


def merge(spark, target, source_view, keys, columns, update=True):
    """Insert new rows, and update a row only when one of its values is different."""
    on = " AND ".join(f"t.{k} = s.{k}" for k in keys)
    others = [c for c in columns if c not in keys]
    changed = " OR ".join(f"NOT (t.{c} <=> s.{c})" for c in others)
    matched = (f"WHEN MATCHED AND ({changed}) THEN UPDATE SET "
               + ", ".join(f"t.{c} = s.{c}" for c in others)) if update else ""
    spark.sql(f"""
        MERGE INTO {target} t USING {source_view} s ON {on} {matched}
        WHEN NOT MATCHED THEN INSERT ({", ".join(columns)})
          VALUES ({", ".join("s." + c for c in columns)})
    """)


def columns_of(name):
    return [part.split()[0] for part in DDL[name].split(",")]


def build_dim_date(spark, silver, gold):
    # Whole months, from the first reading to the last one
    spark.sql(f"""
        WITH days AS (
          SELECT explode(sequence(trunc(min(reading_date), 'MM'), last_day(max(reading_date)))) AS d
          FROM {silver}.meter_readings)
        SELECT CAST(date_format(d, 'yyyyMMdd') AS int) AS date_key, d AS full_date,
               year(d) AS year, month(d) AS month, date_format(d, 'MMMM') AS month_name,
               weekofyear(d) AS week_number, date_format(d, 'EEEE') AS day_name,
               CASE WHEN dayofweek(d) IN (1, 7) THEN 'Weekend' ELSE 'Weekday' END AS day_type
        FROM days""").createOrReplaceTempView("src_date")
    merge(spark, f"{gold}.dim_date", "src_date", ["date_key"], columns_of("dim_date"))


def build_dim_tariff(spark, silver, gold):
    # A new tariff gets the next surrogate key, a known tariff keeps its key
    spark.sql(f"""
        SELECT coalesce(g.tariff_key,
                 (SELECT coalesce(max(tariff_key), 0) FROM {gold}.dim_tariff)
                 + CAST(row_number() OVER (PARTITION BY g.tariff_key IS NULL ORDER BY s.tariff_type) AS int)
               ) AS tariff_key,
               s.tariff_type, s.unit_rate_p_per_kwh, s.standing_charge_p_per_day
        FROM {silver}.tariffs s LEFT JOIN {gold}.dim_tariff g ON g.tariff_type = s.tariff_type
        """).createOrReplaceTempView("src_tariff")
    merge(spark, f"{gold}.dim_tariff", "src_tariff", ["tariff_type"], columns_of("dim_tariff"))


def build_dim_customer(spark, silver, gold):
    # Version 1 = the tariff from the full load, valid from the day the customer joined.
    # Each tariff change = one more version, valid from the change date.
    spark.sql(f"""
        SELECT customer_id, start_date AS valid_from, original_tariff_type AS tariff_type
        FROM {silver}.customers
        UNION ALL
        SELECT c.customer_id, h.change_date, h.new_tariff
        FROM {silver}.tariff_changes h JOIN {silver}.customers c ON c.meter_id = h.meter_id
        WHERE h.change_date > c.start_date
        """).createOrReplaceTempView("all_versions")
    spark.sql(f"""
        WITH marked AS (
          SELECT *, lag(tariff_type) OVER (PARTITION BY customer_id ORDER BY valid_from) AS previous
          FROM all_versions),
        versions AS (  -- a "change" to the same tariff is not a new version
          SELECT customer_id, valid_from, tariff_type,
                 row_number() OVER (PARTITION BY customer_id ORDER BY valid_from) AS version_number,
                 lead(valid_from) OVER (PARTITION BY customer_id ORDER BY valid_from) AS next_from
          FROM marked WHERE previous IS NULL OR previous <> tariff_type)
        SELECT coalesce(g.customer_key,
                 (SELECT coalesce(max(customer_key), 0) FROM {gold}.dim_customer)
                 + CAST(row_number() OVER (PARTITION BY g.customer_key IS NULL
                                           ORDER BY v.customer_id, v.valid_from) AS int)
               ) AS customer_key,
               c.customer_id, c.meter_id, c.region, c.property_type, c.status, c.start_date,
               v.tariff_type, v.version_number, v.valid_from,
               coalesce(date_sub(v.next_from, 1), DATE '9999-12-31') AS valid_to,
               v.next_from IS NULL AS is_current
        FROM versions v
        JOIN {silver}.customers c ON c.customer_id = v.customer_id
        LEFT JOIN {gold}.dim_customer g
          ON g.customer_id = v.customer_id AND g.valid_from = v.valid_from
        """).createOrReplaceTempView("src_customer")
    merge(spark, f"{gold}.dim_customer", "src_customer", ["customer_id", "valid_from"],
          columns_of("dim_customer"))


def build_fact(spark, silver, gold):
    # The reading date decides which customer version, and so which tariff, applies
    desired = spark.sql(f"""
        SELECT r.reading_id, CAST(date_format(r.reading_date, 'yyyyMMdd') AS int) AS date_key,
               c.customer_key, t.tariff_key, r.meter_id, r.kwh_consumed, r.reading_type,
               r.is_corrected, r.date_fixed,
               CASE WHEN a.mode = 'full' THEN 'Full load' ELSE 'Incremental load' END AS load_type,
               r.load_run_id AS last_run_id
        FROM {silver}.meter_readings r
        JOIN {gold}.dim_customer c
          ON c.meter_id = r.meter_id AND r.reading_date BETWEEN c.valid_from AND c.valid_to
        JOIN {gold}.dim_tariff t ON t.tariff_type = c.tariff_type
        LEFT JOIN {silver}.run_audit a ON a.run_id = r.first_run_id""")
    desired.createOrReplaceTempView("src_fact")
    # Safety check: every Silver reading must find exactly one customer version
    expected, found = spark.table(f"{silver}.meter_readings").count(), desired.count()
    if expected != found:
        raise RuntimeError(f"Gold check failed: Silver has {expected} readings, the star join gives {found}")
    merge(spark, f"{gold}.fact_meter_readings", "src_fact", ["meter_id", "date_key"],
          columns_of("fact_meter_readings"))


def build_pipeline_runs(spark, silver, gold, full):
    source = spark.sql(f"SELECT * FROM {silver}.run_audit WHERE rows_read > 0")
    source.createOrReplaceTempView("src_runs")
    if full:
        spark.sql(f"""CREATE OR REPLACE TABLE {gold}.pipeline_runs USING iceberg
                      TBLPROPERTIES ('format-version' = '2') AS SELECT * FROM src_runs""")
    else:
        merge(spark, f"{gold}.pipeline_runs", "src_runs", ["run_id"], source.columns, update=False)


def build_gold(spark, silver, gold, full):
    if full:
        for name, columns in DDL.items():
            spark.sql(f"""CREATE OR REPLACE TABLE {gold}.{name} ({columns})
                          USING iceberg TBLPROPERTIES ('format-version' = '2')""")
    build_dim_date(spark, silver, gold)
    build_dim_tariff(spark, silver, gold)
    build_dim_customer(spark, silver, gold)  # dimensions first, the fact needs their keys
    build_fact(spark, silver, gold)
    build_pipeline_runs(spark, silver, gold, full)
    counts = {n: spark.table(f"{gold}.{n}").count() for n in [*DDL, "pipeline_runs"]}
    print(f"GOLD_SUMMARY {counts}")
    return counts


def main():
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark import SparkConf, SparkContext

    args = getResolvedOptions(sys.argv, ["JOB_NAME", "mode", "gold_bucket", "silver_database", "gold_database"])
    if args["mode"] not in ("full", "incremental"):
        raise ValueError("--mode must be full or incremental")
    cat = "glue_catalog"
    conf = (
        SparkConf()
        .set("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .set(f"spark.sql.catalog.{cat}", "org.apache.iceberg.spark.SparkCatalog")
        .set(f"spark.sql.catalog.{cat}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog")
        .set(f"spark.sql.catalog.{cat}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
        .set(f"spark.sql.catalog.{cat}.warehouse", f"s3://{args['gold_bucket']}/warehouse/")
    )
    glue_context = GlueContext(SparkContext.getOrCreate(conf))
    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)
    build_gold(glue_context.spark_session, f"{cat}.{args['silver_database']}",
               f"{cat}.{args['gold_database']}", args["mode"] == "full")
    job.commit()


if __name__ == "__main__":
    main()
