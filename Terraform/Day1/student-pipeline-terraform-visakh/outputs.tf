output "s3_bucket" {
  description = "Data lake bucket name"
  value       = aws_s3_bucket.data_lake.bucket
}

output "lambda_function" {
  description = "Lambda function name"
  value       = aws_lambda_function.ingest.function_name
}

output "lambda_arn" {
  description = "Lambda function ARN"
  value       = aws_lambda_function.ingest.arn
}

output "glue_role_arn" {
  description = "Glue IAM role ARN"
  value       = aws_iam_role.glue_role.arn
}