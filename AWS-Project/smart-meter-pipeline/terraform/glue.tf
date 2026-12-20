# Step 4.1: IAM role, script upload and a first small Glue job.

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

# Access to the four project buckets only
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

# The etag makes Terraform upload the script again whenever the file changes
resource "aws_s3_object" "pipeline_script" {
  bucket = aws_s3_bucket.layer["support"].id
  key    = "glue/smp_pipeline.py"
  source = "${path.module}/../glue/smp_pipeline.py"
  etag   = filemd5("${path.module}/../glue/smp_pipeline.py")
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
    "--mode"                             = "full" # override with --mode incremental per run
    "--bronze_bucket"                    = aws_s3_bucket.layer["bronze"].id
    "--silver_bucket"                    = aws_s3_bucket.layer["silver"].id
    "--rejected_bucket"                  = aws_s3_bucket.layer["rejected"].id
    "--database"                         = aws_glue_catalog_database.main.name
    "--datalake-formats"                 = "iceberg"
    "--enable-continuous-cloudwatch-log" = "true"
  }
}
