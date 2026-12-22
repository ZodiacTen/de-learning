# Phase 5: orchestration and alerts
#   Step Functions runs the Glue job -> Athena reads the reject rate -> SNS emails problems
#   EventBridge holds a daily schedule, created switched off

variable "alert_email" {
  description = "Email address that receives pipeline alerts"
  type        = string
  default     = "visakh.pillai@informationtechconsultants.co.uk"
}

variable "reject_rate_threshold" {
  description = "Send an alert when a run rejects more than this percentage of rows"
  type        = number
  default     = 10
}

data "aws_caller_identity" "current" {}

locals {
  arn_base = "${var.region}:${data.aws_caller_identity.current.account_id}"
}

# ---------- SNS alerts ----------

resource "aws_sns_topic" "alerts" {
  name = "${var.prefix}-alerts"
}

# AWS sends a confirmation email. Alerts arrive only after the link is clicked.
resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# ---------- Role for the state machine ----------

data "aws_iam_policy_document" "states_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "states" {
  name               = "${var.prefix}-states-role"
  assume_role_policy = data.aws_iam_policy_document.states_trust.json
}

data "aws_iam_policy_document" "states_access" {
  statement {
    sid       = "RunGlueJob"
    actions   = ["glue:StartJobRun", "glue:GetJobRun", "glue:GetJobRuns", "glue:BatchStopJobRun"]
    resources = [aws_glue_job.pipeline.arn]
  }

  statement {
    sid = "RunAthenaQuery"
    actions = [
      "athena:StartQueryExecution",
      "athena:StopQueryExecution",
      "athena:GetQueryExecution",
      "athena:GetQueryResults",
      "athena:GetDataCatalog",
    ]
    resources = [
      aws_athena_workgroup.main.arn,
      "arn:aws:athena:${local.arn_base}:datacatalog/AwsDataCatalog",
    ]
  }

  statement {
    sid     = "ReadCatalog"
    actions = ["glue:GetDatabase", "glue:GetTable", "glue:GetPartitions"]
    resources = [
      "arn:aws:glue:${local.arn_base}:catalog",
      "arn:aws:glue:${local.arn_base}:database/${var.glue_database_name}",
      "arn:aws:glue:${local.arn_base}:table/${var.glue_database_name}/run_audit",
    ]
  }

  statement {
    sid     = "ReadSilver"
    actions = ["s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation"]
    resources = [
      aws_s3_bucket.layer["silver"].arn,
      "${aws_s3_bucket.layer["silver"].arn}/*",
    ]
  }

  statement {
    sid = "AthenaResults"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:ListBucket",
      "s3:GetBucketLocation",
      "s3:AbortMultipartUpload",
      "s3:ListMultipartUploadParts",
    ]
    resources = [
      aws_s3_bucket.layer["support"].arn,
      "${aws_s3_bucket.layer["support"].arn}/athena-results/*",
    ]
  }

  statement {
    sid       = "SendAlerts"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }
}

resource "aws_iam_role_policy" "states_access" {
  name   = "${var.prefix}-states-access"
  role   = aws_iam_role.states.id
  policy = data.aws_iam_policy_document.states_access.json
}

# ---------- State machine ----------

locals {
  # Any failed step goes to the failure email
  on_error = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "NotifyFailure" }]

  pipeline_definition = {
    Comment = "Run the Glue pipeline, check data quality, send alerts"
    StartAt = "CheckMode"
    States = {
      CheckMode = {
        Type = "Choice"
        Choices = [
          {
            And = [
              { Variable = "$.mode", IsPresent = true },
              { Variable = "$.mode", StringEquals = "full" },
            ]
            Next = "RunFullLoad"
          },
          {
            And = [
              { Variable = "$.mode", IsPresent = true },
              { Variable = "$.mode", StringEquals = "incremental" },
              { Variable = "$.stream_path", IsPresent = true },
            ]
            Next = "RunIncrementalLoad"
          },
        ]
        Default = "InvalidInput"
      }

      InvalidInput = {
        Type  = "Fail"
        Error = "InvalidInput"
        Cause = "mode must be full, or incremental with a stream_path"
      }

      RunFullLoad = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName   = aws_glue_job.pipeline.name
          Arguments = { "--mode" = "full" }
        }
        ResultPath = "$.glue"
        Catch      = local.on_error
        Next       = "ReadRejectRate"
      }

      RunIncrementalLoad = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = aws_glue_job.pipeline.name
          Arguments = {
            "--mode"          = "incremental"
            "--stream_path.$" = "$.stream_path"
          }
        }
        ResultPath = "$.glue"
        Catch      = local.on_error
        Next       = "ReadRejectRate"
      }

      ReadRejectRate = {
        Type     = "Task"
        Resource = "arn:aws:states:::athena:startQueryExecution.sync"
        Parameters = {
          QueryString = "SELECT reject_rate_pct, run_id, rows_rejected, rows_read FROM ${var.glue_database_name}.run_audit ORDER BY started_at DESC LIMIT 1"
          WorkGroup   = aws_athena_workgroup.main.name
        }
        ResultPath = "$.query"
        Catch      = local.on_error
        Next       = "GetQueryResult"
      }

      GetQueryResult = {
        Type       = "Task"
        Resource   = "arn:aws:states:::athena:getQueryResults"
        Parameters = { "QueryExecutionId.$" = "$.query.QueryExecution.QueryExecutionId" }
        ResultPath = "$.result"
        Catch      = local.on_error
        Next       = "ExtractValues"
      }

      # Row 0 holds the column names, row 1 holds the values
      ExtractValues = {
        Type = "Pass"
        Parameters = {
          "reject_rate.$"   = "States.StringToJson($.result.ResultSet.Rows[1].Data[0].VarCharValue)"
          "run_id.$"        = "$.result.ResultSet.Rows[1].Data[1].VarCharValue"
          "rows_rejected.$" = "$.result.ResultSet.Rows[1].Data[2].VarCharValue"
          "rows_read.$"     = "$.result.ResultSet.Rows[1].Data[3].VarCharValue"
        }
        Next = "CheckRejectRate"
      }

      CheckRejectRate = {
        Type = "Choice"
        Choices = [{
          Variable           = "$.reject_rate"
          NumericGreaterThan = var.reject_rate_threshold
          Next               = "NotifyHighRejectRate"
        }]
        Default = "QualityOk"
      }

      QualityOk = { Type = "Succeed" }

      NotifyHighRejectRate = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "Smart meter pipeline: high reject rate"
          "Message.$" = "States.Format('Run {} rejected {} of {} rows ({} percent). The alert threshold is ${var.reject_rate_threshold} percent. Check the rejected bucket for the reasons.', $.run_id, $.rows_rejected, $.rows_read, $.reject_rate)"
        }
        End = true
      }

      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "Smart meter pipeline: FAILED"
          "Message.$" = "States.Format('The pipeline failed. Input: {} Error: {}', States.JsonToString($$.Execution.Input), $.error.Cause)"
        }
        Next = "PipelineFailed"
      }

      PipelineFailed = {
        Type  = "Fail"
        Error = "PipelineFailed"
        Cause = "A step failed. An email alert was sent."
      }
    }
  }
}

resource "aws_sfn_state_machine" "pipeline" {
  name       = "${var.prefix}-orchestrator"
  role_arn   = aws_iam_role.states.arn
  definition = jsonencode(local.pipeline_definition)

  depends_on = [aws_iam_role_policy.states_access]
}

# ---------- EventBridge schedule (switched off) ----------

data "aws_iam_policy_document" "events_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "events" {
  name               = "${var.prefix}-events-role"
  assume_role_policy = data.aws_iam_policy_document.events_trust.json
}

data "aws_iam_policy_document" "events_access" {
  statement {
    actions   = ["states:StartExecution"]
    resources = [aws_sfn_state_machine.pipeline.arn]
  }
}

resource "aws_iam_role_policy" "events_access" {
  name   = "${var.prefix}-events-access"
  role   = aws_iam_role.events.id
  policy = data.aws_iam_policy_document.events_access.json
}

resource "aws_cloudwatch_event_rule" "daily" {
  name                = "${var.prefix}-daily-run"
  description         = "Daily incremental run, switched off to avoid Glue cost"
  schedule_expression = "cron(0 6 * * ? *)" # 06:00 UTC
  state               = "DISABLED"
}

resource "aws_cloudwatch_event_target" "daily" {
  rule     = aws_cloudwatch_event_rule.daily.name
  arn      = aws_sfn_state_machine.pipeline.arn
  role_arn = aws_iam_role.events.arn
  input    = jsonencode({ mode = "incremental", stream_path = "stream/normal_2026-12-23/" })
}

output "state_machine_arn" {
  value = aws_sfn_state_machine.pipeline.arn
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
