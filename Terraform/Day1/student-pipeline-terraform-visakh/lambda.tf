# Zip the Lambda code automatically
data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = "${path.module}/lambda"
  output_path = "${path.module}/lambda.zip"
}

resource "aws_lambda_function" "ingest" {
  filename         = data.archive_file.lambda_zip.output_path
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256
  function_name    = "call-student-api-visakh"
  role             = aws_iam_role.lambda_role.arn
  handler          = "app.lambda_handler"
  runtime          = "python3.12"
  timeout          = 60

  environment {
    variables = {
      API_BASE_URL = var.api_base_url
      S3_BUCKET    = aws_s3_bucket.data_lake.bucket
    }
  }
}