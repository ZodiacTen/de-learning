# UK Smart Meter Energy Pipeline on AWS

End to end streaming and batch data pipeline for UK smart meter energy readings.

## Architecture (summary)
- Full load: Python history generator -> S3 Bronze (CSV)
- Incremental load: Python stream simulator -> Kinesis Data Streams -> Firehose (Lambda transform) -> S3 Bronze (JSON)
- Processing: Step Functions -> Glue PySpark job -> S3 Silver (Iceberg MERGE) + Rejected records
- Serving: Glue Data Catalog -> Athena Gold views -> Amazon QuickSight dashboard
- Operations: CloudWatch, SNS alerts, Terraform (IaC), Jenkins CI/CD

## Folders
- data_generator/ : full load generator and Kinesis stream simulator
- terraform/      : infrastructure as code
- lambda/         : Firehose transformation function
- glue/           : Glue PySpark job
- athena/         : Gold layer SQL views
- docs/           : plan, architecture diagram, screenshots
- presentation/   : slides

## Owner
Visakh Pillai - ITC Big Data training project, December 2026
