# Data lake bucket
resource "aws_s3_bucket" "data_lake" {
  bucket        = var.bucket_name
  force_destroy = true # Allows terraform destroy to delete non-empty bucket

  tags = {
    Project = var.project_name
  }
}

# Enable EventBridge notifications (for auto-triggering Glue in Day 13)
resource "aws_s3_bucket_notification" "eventbridge" {
  bucket      = aws_s3_bucket.data_lake.id
  eventbridge = true
}