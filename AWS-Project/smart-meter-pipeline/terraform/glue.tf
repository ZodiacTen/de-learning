# Glue job 1 (Bronze to Silver) and Glue job 2 (Silver to Gold), with their shared role.

data "aws_iam_policy_document" "glue_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["glue.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "glue" {
  name               = "${var.prefix}-glue-role"
  assume_role_policy = data.aws_iam_policy_document.glue_trust.json
}

# AWS managed policy: Glue Data Catalog access and CloudWatch logs
resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

# Access to the project buckets only
data "aws_iam_policy_document" "glue_s3" {
  statement {
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [for b in aws_s3_bucket.layer : b.arn]
  }
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for b in aws_s3_bucket.layer : "${b.arn}/*"]
  }
}

resource "aws_iam_role_policy" "glue_s3" {
  name   = "${var.prefix}-glue-s3-access"
  role   = aws_iam_role.glue.id
  policy = data.aws_iam_policy_document.glue_s3.json
}

# The hash makes Terraform upload the script again whenever the file changes
resource "aws_s3_object" "pipeline_script" {
  bucket      = aws_s3_bucket.layer["support"].id
  key         = "glue/smp_pipeline.py"
  source      = "${path.module}/../glue/smp_pipeline.py"
  source_hash = filemd5("${path.module}/../glue/smp_pipeline.py")
}

resource "aws_glue_job" "pipeline" {
  name              = "${var.prefix}-pipeline"
  role_arn          = aws_iam_role.glue.arn
  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = 2  # the minimum for Spark
  timeout           = 15 # minutes: stops a stuck run, keeps cost low
  max_retries       = 0

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${aws_s3_bucket.layer["support"].id}/${aws_s3_object.pipeline_script.key}"
  }

  default_arguments = {
    "--mode"                             = "full"                 # override with --mode incremental per run
    "--job-bookmark-option"              = "job-bookmark-disable" # Step Functions enables it for incremental runs
    "--bronze_bucket"                    = aws_s3_bucket.layer["bronze"].id
    "--silver_bucket"                    = aws_s3_bucket.layer["silver"].id
    "--rejected_bucket"                  = aws_s3_bucket.layer["rejected"].id
    "--database"                         = aws_glue_catalog_database.main.name
    "--datalake-formats"                 = "iceberg"
    "--enable-continuous-cloudwatch-log" = "true"
  }
}

resource "aws_s3_object" "gold_script" {
  bucket      = aws_s3_bucket.layer["support"].id
  key         = "glue/smp_gold.py"
  source      = "${path.module}/../glue/smp_gold.py"
  source_hash = filemd5("${path.module}/../glue/smp_gold.py")
}

resource "aws_glue_job" "gold" {
  name              = "${var.prefix}-gold"
  description       = "Silver to Gold: star schema with surrogate keys and SCD type 2"
  role_arn          = aws_iam_role.glue.arn
  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  timeout           = 15
  max_retries       = 0

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${aws_s3_bucket.layer["support"].id}/${aws_s3_object.gold_script.key}"
  }

  default_arguments = {
    "--mode"                             = "incremental"
    "--gold_bucket"                      = aws_s3_bucket.layer["gold"].id
    "--silver_database"                  = aws_glue_catalog_database.main.name
    "--gold_database"                    = aws_glue_catalog_database.gold.name
    "--datalake-formats"                 = "iceberg"
    "--enable-continuous-cloudwatch-log" = "true"
  }
}
