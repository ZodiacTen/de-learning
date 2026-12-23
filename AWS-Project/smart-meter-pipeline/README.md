# UK Smart Meter Energy Pipeline on AWS

End to end streaming and batch data pipeline for UK smart meter energy readings.

## Architecture (summary)
- Full load: Python history generator -> S3 Bronze (CSV)
- Incremental load: Python stream simulator -> Kinesis Data Streams -> Firehose (Lambda transform) -> S3 Bronze (JSON)
- Processing: Step Functions -> Glue PySpark job -> S3 Silver (Iceberg MERGE) + Rejected records
- Serving: Glue Data Catalog -> Redshift Serverless (star schema and Gold views, no data copied) -> Amazon QuickSight dashboard
- Checks and fallback: Athena Gold views
- Operations: CloudWatch, SNS alerts, Terraform (IaC), Jenkins CI/CD

## Folders
- data_generator/ : full load generator and Kinesis stream simulator
- terraform/      : infrastructure as code
- lambda/         : Firehose transformation function
- glue/           : Glue PySpark job
- athena/         : Athena Gold views (checks and fallback)
- redshift/       : external schema, star schema and Gold views
- quicksight/     : dashboard as code (SPICE datasets, theme, analysis, dashboard)
- jenkins/        : Jenkins in Docker (image, configuration, start script); Jenkinsfile holds the stages
- docs/           : plan, architecture diagram, screenshots
- demo/           : file and dashboard refresh script for the live incremental load
- presentation/   : slides

## Owner
Visakh Pillai - ITC Big Data training project, December 2026
