# Credentials come from the environment (AWS_PROFILE on your Mac, a role in Jenkins).
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "smart-meter-pipeline"
      owner   = "visakh"
    }
  }
}
