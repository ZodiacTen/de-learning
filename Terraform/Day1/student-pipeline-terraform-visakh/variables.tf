variable "region" {
  description = "AWS region"
  default     = "eu-west-2"
}

variable "sso_profile" {
  description = "AWS SSO profile name"
  default     = "aws-data-engineering-visakh"
}

variable "bucket_name" {
  description = "S3 data lake bucket name"
  type        = string
}

variable "api_base_url" {
  description = "URL of your Flask API"
  type        = string
}

variable "notification_email" {
  description = "Email for pipeline notifications"
  type        = string
}

variable "project_name" {
  description = "Project name prefix for resources"
  default     = "student-pipeline-visakh"
}