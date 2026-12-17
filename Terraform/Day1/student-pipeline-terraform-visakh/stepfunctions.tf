resource "aws_sfn_state_machine" "pipeline" {
  name     = "${var.project_name}-orchestrator"
  role_arn = aws_iam_role.sfn_role.arn

  definition = jsonencode({
    Comment = "Student Data Pipeline Orchestrator"
    StartAt = "IngestData"
    States = {
      IngestData = {
        Type       = "Task"
        Resource   = "arn:aws:states:::lambda:invoke"
        Parameters = { FunctionName = aws_lambda_function.ingest.function_name }
        Next       = "WaitForFile"
        Catch      = [{ ErrorEquals = ["States.ALL"], Next = "NotifyFailure" }]
      }
      WaitForFile = { Type = "Wait", Seconds = 60, Next = "TransformToSilver" }
      TransformToSilver = {
        Type       = "Task"
        Resource   = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = { JobName = aws_glue_job.bronze_to_silver.name }
        Next       = "NotifySuccess"
        Catch      = [{ ErrorEquals = ["States.ALL"], Next = "NotifyFailure" }]
      }
      NotifySuccess = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.notifications.arn
          Message  = "Pipeline completed! Silver layer updated."
        }
        End = true
      }
      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.notifications.arn
          Message  = "Pipeline FAILED! Check CloudWatch logs."
        }
        End = true
      }
    }
  })
  tags = { Project = var.project_name }
}