# One encryption key for all project data (S3 buckets, dead letter queue, Athena results).
# Every role that reads or writes the data needs permission to use this key.
resource "aws_kms_key" "data" {
  description             = "Smart meter pipeline: encrypts all project data"
  enable_key_rotation     = true
  deletion_window_in_days = 7
}

resource "aws_kms_alias" "data" {
  name          = "alias/${var.prefix}-data"
  target_key_id = aws_kms_key.data.key_id
}

data "aws_iam_policy_document" "use_data_key" {
  statement {
    sid       = "UseDataKey"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.data.arn]
  }
}

resource "aws_iam_role_policy" "use_data_key" {
  for_each = {
    glue      = aws_iam_role.glue.id
    states    = aws_iam_role.states.id
    redshift  = aws_iam_role.redshift.id
    firehose  = aws_iam_role.firehose.id
    transform = aws_iam_role.transform.id
  }

  name   = "${var.prefix}-use-data-key"
  role   = each.value
  policy = data.aws_iam_policy_document.use_data_key.json
}
