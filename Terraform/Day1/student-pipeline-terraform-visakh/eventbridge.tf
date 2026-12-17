resource "aws_cloudwatch_event_rule" "daily_pipeline" {
  name                = "${var.project_name}-daily"
  schedule_expression = "rate(1 day)"
  tags                = { Project = var.project_name }
}

resource "aws_cloudwatch_event_target" "sfn_target" {
  rule     = aws_cloudwatch_event_rule.daily_pipeline.name
  arn      = aws_sfn_state_machine.pipeline.arn
  role_arn = aws_iam_role.eventbridge_role.arn
}