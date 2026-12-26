# Streaming ingestion
#   simulator -> Kinesis stream -> Firehose (+ Lambda check) -> Bronze bucket
#                                              broken events -> SQS dead letter queue
#
# Only the Kinesis stream and the Firehose delivery stream are switched on and
# off by enable_streaming, because the Kinesis shard is charged per hour.
#   terraform apply -var enable_streaming=true    create them
#   terraform apply                               remove them (default is false)

variable "enable_streaming" {
  description = "Create the Kinesis stream and Firehose delivery stream (the shard costs money per hour)"
  type        = bool
  default     = false
}

locals {
  stream_name   = "${var.prefix}-meter-events"
  firehose_name = "${var.prefix}-meter-delivery"
  lambda_name   = "${var.prefix}-meter-transform"
}

# ---------- Lambda transform ----------

data "archive_file" "transform" {
  type        = "zip"
  source_file = "${path.module}/../lambda/meter_transform/lambda_function.py"
  output_path = "${path.module}/build/meter_transform.zip"
}

resource "aws_s3_object" "transform_code" {
  bucket      = aws_s3_bucket.layer["support"].id
  key         = "lambda/meter_transform.zip"
  source      = data.archive_file.transform.output_path
  source_hash = data.archive_file.transform.output_md5
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "transform" {
  name               = "${local.lambda_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "transform_logs" {
  role       = aws_iam_role.transform.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_cloudwatch_log_group" "transform" {
  name              = "/aws/lambda/${local.lambda_name}"
  retention_in_days = 7
}

resource "aws_lambda_function" "transform" {
  function_name = local.lambda_name
  role          = aws_iam_role.transform.arn
  runtime       = "python3.12"
  handler       = "lambda_function.lambda_handler"
  timeout       = 60
  memory_size   = 128

  s3_bucket        = aws_s3_object.transform_code.bucket
  s3_key           = aws_s3_object.transform_code.key
  source_code_hash = data.archive_file.transform.output_base64sha256

  environment {
    variables = { DLQ_URL = aws_sqs_queue.dlq.url }
  }

  depends_on = [aws_cloudwatch_log_group.transform, aws_iam_role_policy_attachment.transform_logs]
}

# ---------- Dead letter queue: broken events with the reason ----------

resource "aws_sqs_queue" "dlq" {
  name                      = "${var.prefix}-meter-events-dlq"
  message_retention_seconds = 1209600 # 14 days, the maximum
  kms_master_key_id         = aws_kms_key.data.arn
}

data "aws_iam_policy_document" "transform_dlq" {
  statement {
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.dlq.arn]
  }
}

resource "aws_iam_role_policy" "transform_dlq" {
  name   = "${local.lambda_name}-dlq"
  role   = aws_iam_role.transform.id
  policy = data.aws_iam_policy_document.transform_dlq.json
}

# Emails the data team when broken events are waiting in the queue
resource "aws_cloudwatch_metric_alarm" "dlq" {
  alarm_name          = "${var.prefix}-broken-events-waiting"
  alarm_description   = "Broken meter events are waiting in the dead letter queue"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.dlq.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# ---------- Kinesis stream (provisioned, 1 shard) ----------

resource "aws_kinesis_stream" "meter_events" {
  count = var.enable_streaming ? 1 : 0

  name             = local.stream_name
  retention_period = 24

  stream_mode_details {
    stream_mode = "PROVISIONED"
  }
  shard_count = 1
}

# ---------- Firehose ----------

resource "aws_cloudwatch_log_group" "firehose" {
  name              = "/aws/kinesisfirehose/${local.firehose_name}"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_stream" "firehose_s3" {
  name           = "S3Delivery"
  log_group_name = aws_cloudwatch_log_group.firehose.name
}

data "aws_iam_policy_document" "firehose_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["firehose.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "firehose" {
  name               = "${local.firehose_name}-role"
  assume_role_policy = data.aws_iam_policy_document.firehose_assume.json
}

data "aws_iam_policy_document" "firehose_access" {
  count = var.enable_streaming ? 1 : 0

  statement {
    sid = "ReadKinesis"
    actions = [
      "kinesis:DescribeStream",
      "kinesis:GetShardIterator",
      "kinesis:GetRecords",
      "kinesis:ListShards",
    ]
    resources = [aws_kinesis_stream.meter_events[0].arn]
  }

  statement {
    sid = "WriteBronze"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:GetBucketLocation",
      "s3:GetObject",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads",
      "s3:PutObject",
    ]
    resources = [
      aws_s3_bucket.layer["bronze"].arn,
      "${aws_s3_bucket.layer["bronze"].arn}/*",
    ]
  }

  statement {
    sid       = "InvokeTransform"
    actions   = ["lambda:InvokeFunction", "lambda:GetFunctionConfiguration"]
    resources = [aws_lambda_function.transform.arn, "${aws_lambda_function.transform.arn}:*"]
  }

  statement {
    sid       = "WriteLogs"
    actions   = ["logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.firehose.arn}:*"]
  }
}

resource "aws_iam_role_policy" "firehose_access" {
  count = var.enable_streaming ? 1 : 0

  name   = "${local.firehose_name}-access"
  role   = aws_iam_role.firehose.id
  policy = data.aws_iam_policy_document.firehose_access[0].json
}

resource "aws_kinesis_firehose_delivery_stream" "meter" {
  count = var.enable_streaming ? 1 : 0

  name        = local.firehose_name
  destination = "extended_s3"

  kinesis_source_configuration {
    kinesis_stream_arn = aws_kinesis_stream.meter_events[0].arn
    role_arn           = aws_iam_role.firehose.arn
  }

  extended_s3_configuration {
    role_arn   = aws_iam_role.firehose.arn
    bucket_arn = aws_s3_bucket.layer["bronze"].arn

    # One folder per run, named by the run_name that the Lambda hands over.
    prefix              = "stream/!{partitionKeyFromLambda:run_name}/"
    error_output_prefix = "errors/!{firehose:error-output-type}/"

    # Dynamic partitioning needs a buffer of at least 64 MB or 60 seconds.
    # Our volume is tiny, so the 60 second timer decides when files appear.
    buffering_size     = 64
    buffering_interval = 60

    dynamic_partitioning_configuration {
      enabled        = true
      retry_duration = 300
    }

    processing_configuration {
      enabled = true

      processors {
        type = "Lambda"
        parameters {
          parameter_name  = "LambdaArn"
          parameter_value = "${aws_lambda_function.transform.arn}:$LATEST"
        }
      }
    }

    cloudwatch_logging_options {
      enabled         = true
      log_group_name  = aws_cloudwatch_log_group.firehose.name
      log_stream_name = aws_cloudwatch_log_stream.firehose_s3.name
    }
  }

  depends_on = [aws_iam_role_policy.firehose_access]
}
