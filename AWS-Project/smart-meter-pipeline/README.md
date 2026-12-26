# UK Smart Meter Energy Pipeline on AWS

End to end pipeline for UK smart meter readings: a full load of history files, live incremental
loads through Kinesis, a medallion lakehouse with a star schema, and a dashboard. Synthetic data.

## Flow
1. **Full load** (runs once, first): history CSV files in the Bronze bucket, workflow started by hand.
2. **Incremental load**: simulator -> Kinesis -> Firehose, with a Lambda check -> Bronze.
   Broken events go to an SQS dead letter queue with the reason.
3. A new file in Bronze makes **EventBridge** start the **Step Functions** workflow:

| Step | What happens |
|---|---|
| Glue job 1 | The job bookmark finds new files. Validate, remove duplicates, MERGE into Silver. Bad rows go to the Rejected bucket |
| Quality gate | Glue Data Quality checks seven DQDL rules on Silver. If one fails, Gold is not changed |
| Glue job 2 | Builds Gold: `fact_meter_readings`, `dim_customer` (SCD type 2), `dim_tariff`, `dim_date`, with surrogate keys |
| Redshift | Refreshes four materialized views over Gold |
| QuickSight | Refreshes four datasets. The dashboard reads Gold only |
| SNS | Sends a success or a failure email |

Silver and Gold are Apache Iceberg tables in S3, registered in the Glue Data Catalog. One KMS key encrypts the data.

## Folders
- data_generator/ : full load generator and Kinesis stream simulator
- lambda/         : Firehose check, sends broken events to the dead letter queue
- glue/           : `smp_pipeline.py` (Bronze to Silver) and `smp_gold.py` (Silver to Gold)
- terraform/      : infrastructure as code
- redshift/       : external schema, materialized views and dashboard access
- quicksight/     : dashboard as code
- demo/           : `pipeline.py` runs, resets and checks the pipeline
- jenkins/        : Jenkins in Docker; Jenkinsfile holds the stages
- docs/           : screenshots
- archive/v1/     : version 1 Gold views, kept to show how the design changed

## Run order
```
cd terraform && terraform apply                 # streaming stays off
cd .. && .venv/bin/python demo/pipeline.py full # full load, always first
./redshift/deploy_redshift_views.sh             # only after the first full load, needs the Gold tables
.venv/bin/python quicksight/deploy_dashboard.py --user <name>
```
Live load: `terraform apply -var enable_streaming=true` (chargeable), then
`.venv/bin/python data_generator/stream_simulator.py --mode normal --date 2026-12-24`.
A plain `terraform apply` removes the stream again.

In a new environment the first full load stops at the view refresh, because the views do not exist yet.
Deploy the views, then start the full load again.

## Owner
Visakh Pillai - ITC Big Data training project, December 2026
