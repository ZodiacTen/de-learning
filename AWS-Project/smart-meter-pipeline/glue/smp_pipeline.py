"""Glue job 1, Bronze to Silver (--mode full | incremental).

full         Bronze full_load files -> validate -> Silver Iceberg tables (rebuilt),
             bad rows -> Rejected bucket, run_audit restarted with one row.
incremental  The Glue job bookmark finds the NEW files under stream/ -> validate -> MERGE into Silver:
             READING        insert when the meter and date are new
             CORRECTION     update kWh on the matching reading, mark is_corrected
             TARIFF_CHANGE  keep the change in tariff_changes, update the customer's current tariff
Both modes   Glue Data Quality checks Silver with DQDL rules. The result goes into run_audit,
             and Step Functions builds Gold only when every rule passed.
"""
import sys
from datetime import datetime, timezone

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

# ---- Validation settings (decision C) -------------------------------------
KWH_MIN = 0.0
KWH_MAX = 100.0  # per day; anything above is treated as a meter error
# UK data: a date such as 05/12/2026 is read as day first (5 December)
DATE_FORMATS = ["yyyy-MM-dd", "yyyy/MM/dd", "dd/MM/yyyy", "dd-MMM-yyyy"]

EVENT_SCHEMA = StructType(
    [StructField(n, StringType()) for n in
     ["event_id", "event_type", "meter_id", "reading_date", "kwh_consumed", "new_tariff", "event_time"]]
)

AUDIT_COLUMNS = [
    "run_id", "mode", "source", "started_at", "finished_at", "rows_read",
    "duplicates_removed", "rows_rejected", "rows_inserted", "rows_updated",
    "tariff_changes", "dates_fixed", "rejected_missing_field", "rejected_invalid_kwh",
    "rejected_invalid_date", "rejected_unknown_meter", "rejected_other", "reject_rate_pct",
    "quality_result", "quality_score_pct", "quality_failed_rules", "execution_id",
]

# ---- Data quality gate: DQDL rules, checked on Silver after every load --------
DQDL_RULES = """
Rules = [
  RowCount > 0,
  IsComplete "meter_id",
  IsComplete "reading_date",
  IsComplete "kwh_consumed",
  ColumnValues "kwh_consumed" >= 0,
  ColumnValues "kwh_consumed" <= 100,
  IsPrimaryKey "meter_id" "reading_date"
]
"""

QUALITY_NOT_RUN = ("NOT_RUN", 0.0, "")


def blank(col):
    return col.isNull() | (F.trim(col) == "")


def validate_readings(readings, customers, keep=()):
    """Return (good, rejected, duplicates_removed). Pure DataFrame logic.

    `readings` needs: reading_id, meter_id, reading_date, kwh_consumed, reading_type.
    Columns named in `keep` are carried through unchanged (used for stream events).
    """
    # 1. Duplicates: the same reading_id sent twice. Keep one.
    deduped = readings.dropDuplicates(["reading_id"])
    duplicates_removed = readings.count() - deduped.count()

    # 2. Clean up text, parse kWh and the date (try each known format)
    r = deduped.select([F.trim(F.col(c)).alias(c) for c in deduped.columns])
    r = r.withColumn("kwh", F.col("kwh_consumed").cast("double"))
    r = r.withColumn(
        "date_parsed",
        F.coalesce(*[F.to_date(F.col("reading_date"), f) for f in DATE_FORMATS]),
    )

    # 3. Is the meter known? (left join, then check for a match)
    known = customers.select("meter_id").distinct().withColumn("known", F.lit(True))
    r = r.join(F.broadcast(known), "meter_id", "left")

    # 4. First matching rule wins
    reason = (
        F.when(
            blank(F.col("meter_id"))
            | blank(F.col("reading_date"))
            | blank(F.col("kwh_consumed")),
            "MISSING_FIELD",
        )
        .when(
            F.col("kwh").isNull() | (F.col("kwh") < KWH_MIN) | (F.col("kwh") > KWH_MAX),
            "INVALID_KWH",
        )
        .when(F.col("date_parsed").isNull(), "INVALID_DATE")
        .when(F.col("known").isNull(), "UNKNOWN_METER")
    )
    r = r.withColumn("reject_reason", reason)

    rejected = r.filter(F.col("reject_reason").isNotNull()).select(
        "reading_id", "meter_id", "reading_date", "kwh_consumed", "reading_type",
        *keep, "reject_reason",
    )
    good = r.filter(F.col("reject_reason").isNull()).select(
        "reading_id",
        "meter_id",
        F.col("date_parsed").alias("reading_date"),
        F.col("kwh").alias("kwh_consumed"),
        "reading_type",
        # True when the date arrived in another format and we fixed it
        (~F.col("reading_date").rlike(r"^\d{4}-\d{2}-\d{2}$")).alias("date_fixed"),
        *keep,
    )
    return good, rejected, duplicates_removed


def validate_tariff_changes(events, customers, tariffs):
    """Return (good, rejected). A change needs a known meter, a known tariff name and a date."""
    e = events.select([F.trim(F.col(c)).alias(c) for c in events.columns])
    e = e.withColumn("change_date", F.coalesce(*[F.to_date(F.col("reading_date"), f) for f in DATE_FORMATS]))
    known = customers.select("meter_id").distinct().withColumn("known_meter", F.lit(True))
    valid = tariffs.select(F.col("tariff_type").alias("new_tariff")).withColumn("known_tariff", F.lit(True))
    e = e.join(F.broadcast(known), "meter_id", "left").join(F.broadcast(valid), "new_tariff", "left")
    reason = (
        F.when(blank(F.col("meter_id")) | blank(F.col("new_tariff")), "MISSING_FIELD")
        .when(F.col("known_meter").isNull(), "UNKNOWN_METER")
        .when(F.col("known_tariff").isNull(), "INVALID_TARIFF")
        .when(F.col("change_date").isNull(), "INVALID_DATE")
    )
    e = e.withColumn("reject_reason", reason)
    rejected = e.filter("reject_reason is not null").select(
        "event_id", "event_type", "meter_id", "new_tariff", "reject_reason")
    good = e.filter("reject_reason is null").select("event_id", "meter_id", "new_tariff", "change_date", "event_time")
    # Several changes for one meter on the same day: keep the latest
    w = Window.partitionBy("meter_id", "change_date").orderBy(F.col("event_time").desc(), F.col("event_id").desc())
    good = good.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")
    return good, rejected


def read_csv(spark, path):
    # Everything as text first: we decide the types ourselves
    return spark.read.option("header", "true").option("inferSchema", "false").csv(path)


def reason_counts(rejected):
    return {r["reject_reason"]: r["count"] for r in rejected.groupBy("reject_reason").count().collect()}


def write_audit(spark, table, row, full_mode):
    df = spark.createDataFrame([row], AUDIT_COLUMNS)
    if full_mode:
        # A full load restarts the history, so the demo always starts clean
        df.writeTo(table).using("iceberg").tableProperty("format-version", "2").createOrReplace()
    else:
        df.writeTo(table).append()


def audit_row(run_id, mode, source, started, rows_read, dups, rejected_counts, inserted,
              updated, tariff_changes, fixed, quality, execution_id):
    n_rej = sum(rejected_counts.values())
    main = ["MISSING_FIELD", "INVALID_KWH", "INVALID_DATE", "UNKNOWN_METER"]
    other = sum(v for k, v in rejected_counts.items() if k not in main)
    return (
        run_id, mode, source, started.isoformat(), datetime.now(timezone.utc).isoformat(),
        rows_read, dups, n_rej, inserted, updated, tariff_changes, fixed,
        *[rejected_counts.get(k, 0) for k in main], other,
        round(100.0 * n_rej / rows_read, 2) if rows_read else 0.0,
        *quality, execution_id,
    )


def check_quality(glue_context, spark, table):
    """Run the DQDL rules with Glue Data Quality. Return (result, score, failed rules)."""
    from awsglue.dynamicframe import DynamicFrame
    from awsgluedq.transforms import EvaluateDataQuality

    frame = DynamicFrame.fromDF(spark.table(table), glue_context, "silver_readings")
    outcome = EvaluateDataQuality.apply(
        frame=frame, ruleset=DQDL_RULES,
        publishing_options={"dataQualityEvaluationContext": "silver_meter_readings",
                            "enableDataQualityCloudWatchMetrics": True,
                            "enableDataQualityResultsPublishing": True},
    ).toDF().select("Rule", "Outcome").collect()
    failed = [r["Rule"] for r in outcome if r["Outcome"] != "Passed"]
    score = round(100.0 * (len(outcome) - len(failed)) / len(outcome), 2)
    result = "FAILED" if failed else "PASSED"
    print(f"QUALITY {result} score={score} failed={failed}")
    return result, score, "; ".join(failed)


def read_new_events(glue_context, bronze_root):
    """Read only the stream files that no earlier run has loaded (Glue job bookmark).

    Returns (events, source folders). events is None when there is nothing new.
    """
    frame = glue_context.create_dynamic_frame.from_options(
        connection_type="s3",
        connection_options={"paths": [f"{bronze_root}/stream/"], "recurse": True},
        format="json",
        format_options={"attachFilename": "source_file"},
        transformation_ctx="new_stream_files",  # the bookmark is stored under this name
    )
    df = frame.toDF()
    if not df.columns or df.isEmpty():
        return None, ""
    # Glue guesses the types. We want text first, and every expected column present.
    present = set(df.columns)
    df = df.select(*[
        (F.col(n).cast("string") if n in present else F.lit(None).cast("string")).alias(n)
        for n in EVENT_SCHEMA.fieldNames() + ["source_file"]]).cache()
    folders = [r[0] for r in df.select(
        F.regexp_extract("source_file", r"(stream/[^/]+/)", 1)).distinct().collect()]
    return df.drop("source_file"), ", ".join(sorted(folders))


# ---------------------------------------------------------------------------
def run_full(glue_context, spark, bronze_root, rejected_root, cat, db, run_id, started, execution_id):
    base = f"{bronze_root}/full_load"
    customers = read_csv(spark, f"{base}/customers/customers.csv")
    tariffs = read_csv(spark, f"{base}/tariffs/tariffs.csv")
    readings = read_csv(spark, f"{base}/meter_readings/meter_readings_history.csv")
    rows_read = readings.count()

    good, rejected, dups = validate_readings(readings, customers)
    good = (good.withColumn("is_corrected", F.lit(False))
                .withColumn("first_run_id", F.lit(run_id))  # the run that added the reading, never changes
                .withColumn("load_run_id", F.lit(run_id)).cache())
    rejected = rejected.withColumn("run_id", F.lit(run_id)).cache()

    n_good = good.count()
    n_fixed = good.filter("date_fixed").count()
    by_reason = reason_counts(rejected)

    # Rejected rows: one CSV file with the reason, easy to open and show
    (rejected.coalesce(1).write.mode("overwrite").option("header", "true")
        .csv(f"{rejected_root}/full_load/run_id={run_id}"))

    # Silver tables (Iceberg, format version 2 so MERGE works)
    customers_s = (customers.withColumn("start_date", F.to_date("start_date", "yyyy-MM-dd"))
                   .withColumn("original_tariff_type", F.col("tariff_type")))
    changes_s = spark.createDataFrame(
        [], "meter_id string, new_tariff string, change_date date, event_id string, load_run_id string")
    tariffs_s = tariffs
    for c in tariffs.columns:
        if c != "tariff_type":
            tariffs_s = tariffs_s.withColumn(c, F.col(c).cast("double"))
    for name, df in [("customers", customers_s), ("tariffs", tariffs_s),
                     ("tariff_changes", changes_s), ("meter_readings", good)]:
        (df.writeTo(f"{cat}.{db}.{name}").using("iceberg")
            .tableProperty("format-version", "2").createOrReplace())

    quality = check_quality(glue_context, spark, f"{cat}.{db}.meter_readings")
    row = audit_row(run_id, "full", "full_load", started, rows_read, dups, by_reason,
                    n_good, 0, 0, n_fixed, quality, execution_id)
    write_audit(spark, f"{cat}.{db}.run_audit", row, full_mode=True)
    print(f"RUN_SUMMARY run_id={run_id} mode=full read={rows_read} duplicates={dups} "
          f"rejected={sum(by_reason.values())} {by_reason} silver={n_good} dates_fixed={n_fixed}")


def run_incremental(glue_context, spark, bronze_root, rejected_root, cat, db, run_id, started, execution_id):
    t_read = f"{cat}.{db}.meter_readings"
    t_cust = f"{cat}.{db}.customers"
    t_changes = f"{cat}.{db}.tariff_changes"
    events, source = read_new_events(glue_context, bronze_root)
    if events is None:
        row = audit_row(run_id, "incremental", "none", started, 0, 0, {}, 0, 0, 0, 0,
                        QUALITY_NOT_RUN, execution_id)
        write_audit(spark, f"{cat}.{db}.run_audit", row, full_mode=False)
        print(f"RUN_SUMMARY run_id={run_id} mode=incremental NO NEW FILES")
        return
    rows_read = events.count()
    customers = spark.table(t_cust)
    tariffs = spark.table(f"{cat}.{db}.tariffs")

    # --- Readings and corrections share the same checks ----------------------
    rc = events.filter(F.col("event_type").isin("READING", "CORRECTION")).select(
        F.col("event_id").alias("reading_id"), "meter_id", "reading_date", "kwh_consumed",
        F.lit("Actual").alias("reading_type"), "event_type", "event_time")
    good, rej_rc, dups = validate_readings(rc, customers, keep=("event_type", "event_time"))
    # Two events for the same meter and date in one batch: keep the latest
    w = Window.partitionBy("meter_id", "reading_date", "event_type").orderBy(
        F.col("event_time").desc(), F.col("reading_id").desc())
    good = good.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")

    new_readings = good.filter("event_type = 'READING'")
    corrections = good.filter("event_type = 'CORRECTION'")

    target = spark.table(t_read)
    keys = ["meter_id", "reading_date"]
    # A correction needs an existing reading. If there is none, reject it.
    no_match = corrections.join(target.select(*keys), keys, "left_anti")
    rej_no_match = no_match.select(
        "reading_id", "meter_id", F.col("reading_date").cast("string").alias("reading_date"),
        F.col("kwh_consumed").cast("string").alias("kwh_consumed"), "reading_type",
        "event_type", "event_time", F.lit("NO_MATCHING_READING").alias("reject_reason"))
    corrections = corrections.join(target.select(*keys), keys, "left_semi")

    # Freeze these now: the MERGE statements below change the target table
    rej_no_match = rej_no_match.cache()
    corrections = corrections.cache()
    new_readings = new_readings.cache()
    n_insert = new_readings.join(target.select(*keys), keys, "left_anti").count()
    n_update = corrections.count()
    rej_no_match.count()
    # A reading that is already in Silver counts as a duplicate, not a new row
    dups += new_readings.count() - n_insert
    fixed = new_readings.filter("date_fixed").count()

    # --- Tariff changes -------------------------------------------------------
    tc_events = events.filter("event_type = 'TARIFF_CHANGE'")
    tc_good, tc_rej = validate_tariff_changes(tc_events, customers, tariffs)
    n_tariff = tc_good.count()

    # --- The MERGE statements --------------------------------------------------
    run_lit = run_id
    new_readings.createOrReplaceTempView("src_new_readings")
    corrections.createOrReplaceTempView("src_corrections")
    tc_good.createOrReplaceTempView("src_tariff_changes")

    spark.sql(f"""
        MERGE INTO {t_read} t USING src_new_readings s
        ON t.meter_id = s.meter_id AND t.reading_date = s.reading_date
        WHEN NOT MATCHED THEN INSERT
          (reading_id, meter_id, reading_date, kwh_consumed, reading_type, date_fixed, is_corrected,
           first_run_id, load_run_id)
          VALUES (s.reading_id, s.meter_id, s.reading_date, s.kwh_consumed, s.reading_type,
                  s.date_fixed, false, '{run_lit}', '{run_lit}')
    """)
    spark.sql(f"""
        MERGE INTO {t_read} t USING src_corrections s
        ON t.meter_id = s.meter_id AND t.reading_date = s.reading_date
        WHEN MATCHED THEN UPDATE SET
          t.kwh_consumed = s.kwh_consumed, t.is_corrected = true, t.load_run_id = '{run_lit}'
    """)
    # Every tariff change is kept with its date. Gold uses it for the SCD type 2 history.
    spark.sql(f"""
        MERGE INTO {t_changes} t USING src_tariff_changes s
        ON t.meter_id = s.meter_id AND t.change_date = s.change_date
        WHEN MATCHED THEN UPDATE SET
          t.new_tariff = s.new_tariff, t.event_id = s.event_id, t.load_run_id = '{run_lit}'
        WHEN NOT MATCHED THEN INSERT (meter_id, new_tariff, change_date, event_id, load_run_id)
          VALUES (s.meter_id, s.new_tariff, s.change_date, s.event_id, '{run_lit}')
    """)
    # Silver customers shows the current tariff: the change with the latest date
    spark.sql(f"""
        MERGE INTO {t_cust} t USING (
          SELECT meter_id, max_by(new_tariff, change_date) AS new_tariff FROM {t_changes} GROUP BY meter_id) s
        ON t.meter_id = s.meter_id
        WHEN MATCHED AND t.tariff_type <> s.new_tariff THEN UPDATE SET t.tariff_type = s.new_tariff
    """)

    # --- Rejected rows: one CSV with the reason ----------------------------------
    rejected = (rej_rc.withColumn("new_tariff", F.lit(None).cast("string"))
                .unionByName(rej_no_match.withColumn("new_tariff", F.lit(None).cast("string")))
                .select(F.col("reading_id").alias("event_id"), "event_type", "meter_id",
                        "reading_date", "kwh_consumed", "new_tariff", "reject_reason")
                .unionByName(tc_rej.withColumn("reading_date", F.lit(None).cast("string"))
                             .withColumn("kwh_consumed", F.lit(None).cast("string"))
                             .select("event_id", "event_type", "meter_id", "reading_date",
                                     "kwh_consumed", "new_tariff", "reject_reason"))
                .withColumn("run_id", F.lit(run_id)).cache())
    name = "+".join(p.strip("/").split("/")[-1] for p in source.split(", "))
    (rejected.coalesce(1).write.mode("overwrite").option("header", "true")
        .csv(f"{rejected_root}/incremental/{name}/run_id={run_id}"))
    by_reason = reason_counts(rejected)

    quality = check_quality(glue_context, spark, t_read)
    row = audit_row(run_id, "incremental", source, started, rows_read, dups, by_reason,
                    n_insert, n_update, n_tariff, fixed, quality, execution_id)
    write_audit(spark, f"{cat}.{db}.run_audit", row, full_mode=False)
    print(f"RUN_SUMMARY run_id={run_id} mode=incremental source={source} read={rows_read} "
          f"duplicates={dups} rejected={sum(by_reason.values())} {by_reason} inserted={n_insert} "
          f"updated={n_update} tariff_changes={n_tariff}")


def main():
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark import SparkConf, SparkContext

    required = ["JOB_NAME", "mode", "bronze_bucket", "silver_bucket", "rejected_bucket", "database"]
    if "--execution_id" in sys.argv:  # sent by Step Functions, so it can find this run in run_audit
        required.append("execution_id")
    args = getResolvedOptions(sys.argv, required)
    execution_id = args.get("execution_id", "manual")
    cat = "glue_catalog"
    db = args["database"]

    conf = (
        SparkConf()
        .set("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .set(f"spark.sql.catalog.{cat}", "org.apache.iceberg.spark.SparkCatalog")
        .set(f"spark.sql.catalog.{cat}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog")
        .set(f"spark.sql.catalog.{cat}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
        .set(f"spark.sql.catalog.{cat}.warehouse", f"s3://{args['silver_bucket']}/warehouse/")
        .set("spark.sql.legacy.timeParserPolicy", "CORRECTED")
    )
    sc = SparkContext.getOrCreate(conf)
    glue_context = GlueContext(sc)
    spark = glue_context.spark_session
    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)

    started = datetime.now(timezone.utc)
    run_id = started.strftime("%Y%m%dT%H%M%S")
    bronze_root = f"s3://{args['bronze_bucket']}"
    rejected_root = f"s3://{args['rejected_bucket']}"

    common = (cat, db, run_id, started, execution_id)
    if args["mode"] == "full":
        run_full(glue_context, spark, bronze_root, rejected_root, *common)
    elif args["mode"] == "incremental":
        run_incremental(glue_context, spark, bronze_root, rejected_root, *common)
    else:
        raise ValueError("--mode must be full or incremental")

    job.commit()  # saves the bookmark, only after everything above worked


if __name__ == "__main__":
    main()
