output "bucket_names" {
  description = "S3 bucket name for each layer"
  value       = { for layer, b in aws_s3_bucket.layer : layer => b.id }
}

output "glue_database" {
  value = aws_glue_catalog_database.main.name
}

output "gold_database" {
  value = aws_glue_catalog_database.gold.name
}

output "glue_job_names" {
  value = [aws_glue_job.pipeline.name, aws_glue_job.gold.name]
}

output "athena_workgroup" {
  value = aws_athena_workgroup.main.name
}
