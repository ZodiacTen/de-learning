# Orchestration and alerts: one Step Functions workflow controls the whole run
#   new file in Bronze -> EventBridge -> Step Functions:
#   Glue job 1 -> read run result -> new data? -> quality passed? -> Glue job 2
#   -> refresh materialized views -> refresh dashboard datasets -> success email
#   Any failure -> failure email. Gold keeps the last good data.

variable "alert_email" {
  description = "Email address that receives pipeline alerts"
  type        = string
  default     = "visakh.pillai@informationtechconsultants.co.uk"
}

variable "reject_rate_threshold" {
  description = "The email warns when a run rejects more than this percentage of rows"
  type        = number
  default     = 10
}

data "aws_caller_identity" "current" {}

locals {
  arn_base = "${var.region}:${data.aws_caller_identity.current.account_id}"

  # The dashboard totals (Redshift) and the datasets that show them (QuickSight)
  views    = ["mv_daily_usage", "mv_usage_by_tariff", "mv_customer_summary", "mv_pipeline_health"]
  datasets = [for n in ["daily-usage", "usage-by-tariff", "customer-summary", "pipeline-health"] : "${var.prefix}-${n}"]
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
    resources = [aws_glue_job.pipeline.arn, aws_glue_job.gold.arn]
  }

  statement {
    sid       = "ResetBookmark" # AWS allows no narrower resource for this action
    actions   = ["glue:ResetJobBookmark"]
    resources = ["*"]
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
    sid       = "RefreshViews"
    actions   = ["redshift-data:ExecuteStatement"]
    resources = [aws_redshiftserverless_workgroup.main.arn]
  }

  statement {
    sid       = "CheckRefresh" # AWS allows no narrower resource for this action
    actions   = ["redshift-data:DescribeStatement"]
    resources = ["*"]
  }

  statement {
    sid       = "RedshiftLogin"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_redshiftserverless_namespace.main.admin_password_secret_arn]
  }

  statement {
    sid       = "RefreshDashboard"
    actions   = ["quicksight:CreateIngestion", "quicksight:DescribeIngestion"]
    resources = [for d in local.datasets : "arn:aws:quicksight:${local.arn_base}:dataset/${d}/ingestion/*"]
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

  # Two files can start two runs. The second one waits until the Glue job is free.
  wait_for_glue = [{
    ErrorEquals     = ["Glue.ConcurrentRunsExceededException"]
    IntervalSeconds = 30
    MaxAttempts     = 40
    BackoffRate     = 1
  }]

  # Redshift can drop a connection while it wakes up, so a failed refresh is tried two more times
  retry_refresh = [{ ErrorEquals = ["States.ALL"], IntervalSeconds = 30, MaxAttempts = 2, BackoffRate = 1 }]

  pipeline_definition = {
    Comment = "Smart meter pipeline: Bronze to Silver to Gold to dashboard, with a quality gate"
    StartAt = "FullOrIncremental"
    States = {
      FullOrIncremental = {
        Type = "Choice"
        Choices = [
          { Variable = "$.mode", StringEquals = "full", Next = "ResetBookmark" },
          { Variable = "$.mode", StringEquals = "incremental", Next = "CleanToSilverIncremental" },
        ]
        Default = "InvalidInput"
      }

      InvalidInput = {
        Type  = "Fail"
        Error = "InvalidInput"
        Cause = "mode must be full or incremental"
      }

      # A full load starts again from zero, so the memory of loaded files is cleared
      ResetBookmark = {
        Type       = "Task"
        Resource   = "arn:aws:states:::aws-sdk:glue:resetJobBookmark"
        Parameters = { JobName = aws_glue_job.pipeline.name }
        ResultPath = null
        Catch = [
          # Nothing to reset before the first incremental run
          { ErrorEquals = ["Glue.EntityNotFoundException"], ResultPath = null, Next = "CleanToSilverFull" },
          local.on_error[0],
        ]
        Next = "CleanToSilverFull"
      }

      CleanToSilverFull = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = aws_glue_job.pipeline.name
          Arguments = {
            "--mode"                = "full"
            "--job-bookmark-option" = "job-bookmark-disable"
            "--execution_id.$"      = "$$.Execution.Name"
          }
        }
        ResultPath = null
        Retry      = local.wait_for_glue
        Catch      = local.on_error
        Next       = "QueryRunResult"
      }

      CleanToSilverIncremental = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = aws_glue_job.pipeline.name
          Arguments = {
            "--mode"                = "incremental"
            "--job-bookmark-option" = "job-bookmark-enable"
            "--execution_id.$"      = "$$.Execution.Name"
          }
        }
        ResultPath = null
        Retry      = local.wait_for_glue
        Catch      = local.on_error
        Next       = "QueryRunResult"
      }

      QueryRunResult = {
        Type     = "Task"
        Resource = "arn:aws:states:::athena:startQueryExecution"
        Parameters = {
          "QueryString.$" = "States.Format('SELECT rows_read, quality_result, run_id, rows_inserted, rows_updated, tariff_changes, rows_rejected, reject_rate_pct, CASE WHEN reject_rate_pct > ${var.reject_rate_threshold} THEN \\'HIGH, please check the rejected bucket\\' ELSE \\'normal\\' END, quality_failed_rules FROM ${var.glue_database_name}.run_audit WHERE execution_id = \\'{}\\'', $$.Execution.Name)"
          WorkGroup       = aws_athena_workgroup.main.name
        }
        ResultPath = "$.query"
        Catch      = local.on_error
        Next       = "ReadRunResult"
      }

      # Row 0 holds the column names, row 1 holds the values
      ReadRunResult = {
        Type       = "Task"
        Resource   = "arn:aws:states:::athena:getQueryResults"
        Parameters = { "QueryExecutionId.$" = "$.query.QueryExecutionId" }
        ResultSelector = {
          "rows_read.$"     = "States.StringToJson($.ResultSet.Rows[1].Data[0].VarCharValue)"
          "quality.$"       = "$.ResultSet.Rows[1].Data[1].VarCharValue"
          "run_id.$"        = "$.ResultSet.Rows[1].Data[2].VarCharValue"
          "inserted.$"      = "$.ResultSet.Rows[1].Data[3].VarCharValue"
          "updated.$"       = "$.ResultSet.Rows[1].Data[4].VarCharValue"
          "tariffs.$"       = "$.ResultSet.Rows[1].Data[5].VarCharValue"
          "rejected.$"      = "$.ResultSet.Rows[1].Data[6].VarCharValue"
          "reject_rate.$"   = "$.ResultSet.Rows[1].Data[7].VarCharValue"
          "reject_status.$" = "$.ResultSet.Rows[1].Data[8].VarCharValue"
          "failed_rules.$"  = "$.ResultSet.Rows[1].Data[9]"
          views             = local.views
          datasets          = local.datasets
        }
        ResultPath = "$.run"
        # The query needs a few seconds, so ask again until the result is ready
        Retry = [{ ErrorEquals = ["Athena.InvalidRequestException"], IntervalSeconds = 3, MaxAttempts = 20, BackoffRate = 1 }]
        Catch = local.on_error
        Next  = "NewDataFound"
      }

      NewDataFound = {
        Type    = "Choice"
        Choices = [{ Variable = "$.run.rows_read", NumericGreaterThan = 0, Next = "QualityRulesPassed" }]
        Default = "StopSafely"
      }

      StopSafely = { Type = "Succeed", Comment = "No new files, so nothing is loaded twice" }

      QualityRulesPassed = {
        Type    = "Choice"
        Choices = [{ Variable = "$.run.quality", StringEquals = "PASSED", Next = "BuildGold" }]
        Default = "QualityFailed"
      }

      QualityFailed = {
        Type = "Pass"
        Parameters = {
          "Cause.$" = "States.Format('Data quality rules failed in run {}: {}. Gold and the dashboard keep the last good data.', $.run.run_id, $.run.failed_rules.VarCharValue)"
        }
        ResultPath = "$.error"
        Next       = "NotifyFailure"
      }

      BuildGold = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName   = aws_glue_job.gold.name
          Arguments = { "--mode.$" = "$.mode" }
        }
        ResultPath = null
        Retry      = local.wait_for_glue
        Catch      = local.on_error
        Next       = "RefreshViews"
      }

      RefreshViews = {
        Type           = "Map"
        ItemsPath      = "$.run.views"
        ItemSelector   = { "view.$" = "$$.Map.Item.Value" }
        MaxConcurrency = 4
        ItemProcessor = {
          StartAt = "StartViewRefresh"
          States = {
            StartViewRefresh = {
              Type     = "Task"
              Resource = "arn:aws:states:::aws-sdk:redshiftdata:executeStatement"
              Parameters = {
                WorkgroupName = aws_redshiftserverless_workgroup.main.workgroup_name
                Database      = aws_redshiftserverless_namespace.main.db_name
                SecretArn     = aws_redshiftserverless_namespace.main.admin_password_secret_arn
                "Sql.$"       = "States.Format('REFRESH MATERIALIZED VIEW gold.{}', $.view)"
              }
              Next = "WaitForView"
            }
            WaitForView = { Type = "Wait", Seconds = 3, Next = "CheckView" }
            CheckView = {
              Type       = "Task"
              Resource   = "arn:aws:states:::aws-sdk:redshiftdata:describeStatement"
              Parameters = { "Id.$" = "$.Id" }
              Next       = "IsViewReady"
            }
            IsViewReady = {
              Type = "Choice"
              Choices = [
                { Variable = "$.Status", StringEquals = "FINISHED", Next = "ViewReady" },
                { Variable = "$.Status", StringEquals = "FAILED", Next = "ViewFailed" },
                { Variable = "$.Status", StringEquals = "ABORTED", Next = "ViewFailed" },
              ]
              Default = "WaitForView"
            }
            ViewReady  = { Type = "Succeed" }
            ViewFailed = { Type = "Fail", Error = "ViewRefreshFailed", CausePath = "States.Format('Redshift view refresh ended with status {}', $.Status)" }
          }
        }
        ResultPath = null
        Retry      = local.retry_refresh
        Catch      = local.on_error
        Next       = "RefreshDashboards"
      }

      # Four datasets at the same time
      RefreshDashboards = {
        Type           = "Map"
        ItemsPath      = "$.run.datasets"
        ItemSelector   = { "dataset.$" = "$$.Map.Item.Value" }
        MaxConcurrency = 4
        ItemProcessor = {
          StartAt = "StartDatasetRefresh"
          States = {
            StartDatasetRefresh = {
              Type     = "Task"
              Resource = "arn:aws:states:::aws-sdk:quicksight:createIngestion"
              Parameters = {
                AwsAccountId    = data.aws_caller_identity.current.account_id
                "DataSetId.$"   = "$.dataset"
                "IngestionId.$" = "States.UUID()"
              }
              ResultSelector = { "id.$" = "$.IngestionId" }
              ResultPath     = "$.refresh"
              Next           = "WaitForDataset"
            }
            WaitForDataset = { Type = "Wait", Seconds = 5, Next = "CheckDataset" }
            CheckDataset = {
              Type     = "Task"
              Resource = "arn:aws:states:::aws-sdk:quicksight:describeIngestion"
              Parameters = {
                AwsAccountId    = data.aws_caller_identity.current.account_id
                "DataSetId.$"   = "$.dataset"
                "IngestionId.$" = "$.refresh.id"
              }
              ResultSelector = { "status.$" = "$.Ingestion.IngestionStatus" }
              ResultPath     = "$.check"
              Next           = "IsDatasetReady"
            }
            IsDatasetReady = {
              Type = "Choice"
              Choices = [
                { Variable = "$.check.status", StringEquals = "COMPLETED", Next = "DatasetReady" },
                { Variable = "$.check.status", StringEquals = "FAILED", Next = "DatasetFailed" },
                { Variable = "$.check.status", StringEquals = "CANCELLED", Next = "DatasetFailed" },
              ]
              Default = "WaitForDataset"
            }
            DatasetReady  = { Type = "Succeed" }
            DatasetFailed = { Type = "Fail", Error = "DatasetRefreshFailed", Cause = "A QuickSight dataset refresh failed" }
          }
        }
        ResultPath = null
        Retry      = local.retry_refresh
        Catch      = local.on_error
        Next       = "NotifySuccess"
      }

      NotifySuccess = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "Smart meter pipeline: SUCCESS"
          "Message.$" = "States.Format('The {} load finished and the dashboard is up to date. Run {}: {} records read, {} readings added, {} corrected, {} tariff changes, {} rejected. Reject rate {} percent ({}). All data quality rules passed.', $.mode, $.run.run_id, $.run.rows_read, $.run.inserted, $.run.updated, $.run.tariffs, $.run.rejected, $.run.reject_rate, $.run.reject_status)"
        }
        End = true
      }

      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "Smart meter pipeline: FAILED"
          "Message.$" = "States.Format('The pipeline stopped. Input: {} Reason: {}', States.JsonToString($$.Execution.Input), $.error.Cause)"
        }
        Next = "PipelineFailed"
      }

      PipelineFailed = {
        Type  = "Fail"
        Error = "PipelineFailed"
        Cause = "A step or a quality rule failed. An email was sent."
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

# ---------- EventBridge: a new file in Bronze starts the workflow ----------

variable "enable_file_trigger" {
  description = "Start the workflow when a new file arrives under stream/ in the Bronze bucket"
  type        = bool
  default     = true
}

resource "aws_s3_bucket_notification" "bronze" {
  bucket      = aws_s3_bucket.layer["bronze"].id
  eventbridge = true
}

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

resource "aws_cloudwatch_event_rule" "new_file" {
  name        = "${var.prefix}-new-bronze-file"
  description = "A new stream file in Bronze starts the incremental load"
  state       = var.enable_file_trigger ? "ENABLED" : "DISABLED"
  event_pattern = jsonencode({
    source      = ["aws.s3"]
    detail-type = ["Object Created"]
    detail = {
      bucket = { name = [aws_s3_bucket.layer["bronze"].id] }
      object = { key = [{ prefix = "stream/" }] }
    }
  })
}

resource "aws_cloudwatch_event_target" "new_file" {
  rule     = aws_cloudwatch_event_rule.new_file.name
  arn      = aws_sfn_state_machine.pipeline.arn
  role_arn = aws_iam_role.events.arn
  input    = jsonencode({ mode = "incremental" })
}

output "state_machine_arn" {
  value = aws_sfn_state_machine.pipeline.arn
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
