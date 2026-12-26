# Random suffix keeps bucket names unique worldwide without using the account ID.
resource "random_id" "suffix" {
  byte_length = 3
}

locals {
  # bronze = raw files, silver = clean Iceberg tables, gold = star schema (Iceberg), rejected = bad rows,
  # support = Glue and Lambda code plus Athena query results
  layers = toset(["bronze", "silver", "gold", "rejected", "support"])
}

resource "aws_s3_bucket" "layer" {
  for_each = local.layers

  bucket        = "${var.prefix}-${each.key}-${random_id.suffix.hex}"
  force_destroy = true # lets terraform destroy remove buckets that still contain files
}

resource "aws_s3_bucket_public_access_block" "layer" {
  for_each = aws_s3_bucket.layer

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "layer" {
  for_each = aws_s3_bucket.layer

  bucket = each.value.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.data.arn
    }
    bucket_key_enabled = true # far fewer calls to KMS, so lower cost
  }
}

resource "aws_glue_catalog_database" "main" {
  name        = var.glue_database_name
  description = "Smart meter pipeline: Silver Iceberg tables (cleaning layer)"
}

resource "aws_glue_catalog_database" "gold" {
  name        = "${var.prefix_db}_gold_db"
  description = "Smart meter pipeline: Gold star schema, the only layer the dashboard reads"
}
