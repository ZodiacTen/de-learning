# Athena workgroup, used by the workflow check on run_audit and for quick queries. Query results always go to the support bucket,
# and one query cannot scan more than 100 MB (cost control).
resource "aws_athena_workgroup" "main" {
  name          = "${var.prefix}-wg"
  description   = "Smart meter pipeline: workflow checks and quick SQL queries"
  force_destroy = true # lets terraform destroy remove the workgroup with its query history

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 104857600 # 100 MB

    result_configuration {
      output_location = "s3://${aws_s3_bucket.layer["support"].id}/athena-results/"

      encryption_configuration {
        encryption_option = "SSE_KMS"
        kms_key_arn       = aws_kms_key.data.arn
      }
    }
  }
}
