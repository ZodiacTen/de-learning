resource "aws_glue_catalog_database" "pipeline_db" {
  name = "student_pipeline_db_visakh"
}

resource "aws_s3_object" "etl_script" {
  bucket = aws_s3_bucket.data_lake.id
  key    = "scripts/bronze_to_silver.py"
  source = "${path.module}/scripts/bronze_to_silver.py"
  etag   = filemd5("${path.module}/scripts/bronze_to_silver.py")
}

resource "aws_glue_job" "bronze_to_silver" {
  name     = "bronze-to-silver-visakh"
  role_arn = aws_iam_role.glue_role.arn

  command {
    name            = "pythonshell"
    script_location = "s3://${var.bucket_name}/scripts/bronze_to_silver.py"
    python_version  = "3.9"
  }

  default_arguments = {
    "--BUCKET_NAME" = var.bucket_name
  }

  max_capacity = 0.0625
  timeout      = 10
  tags         = { Project = var.project_name }
  depends_on   = [aws_s3_object.etl_script]
}

resource "aws_glue_crawler" "silver_crawler" {
  name          = "silver-students-crawler-visakh"
  role          = aws_iam_role.glue_role.arn
  database_name = aws_glue_catalog_database.pipeline_db.name
  table_prefix  = "silver_"

  s3_target {
    path = "s3://${var.bucket_name}/silver/students/"
  }
  tags = { Project = var.project_name }
}

resource "aws_glue_trigger" "after_etl" {
  name    = "run-crawler-after-etl-visakh"
  type    = "CONDITIONAL"
  enabled = true

  actions {
    crawler_name = aws_glue_crawler.silver_crawler.name
  }

  predicate {
    conditions {
      job_name = aws_glue_job.bronze_to_silver.name
      state    = "SUCCEEDED"
    }
  }
  tags = { Project = var.project_name }
}