# Redshift Serverless serves the dashboard
#   Gold star schema (Iceberg in S3) -> external schema -> materialized views -> QuickSight
#   Redshift stores only the dashboard totals. It cannot read Silver.

variable "quicksight_cidr" {
  description = "IP range that QuickSight uses in eu-west-2 (AWS documentation)"
  type        = string
  default     = "35.177.218.0/27"
}

# ---------- Network: a small VPC used only by Redshift ----------

locals {
  redshift_subnets = {
    "eu-west-2a" = "10.40.1.0/24"
    "eu-west-2b" = "10.40.2.0/24"
    "eu-west-2c" = "10.40.3.0/24"
  }
}

resource "aws_vpc" "redshift" {
  cidr_block           = "10.40.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "${var.prefix}-redshift-vpc" }
}

resource "aws_internet_gateway" "redshift" {
  vpc_id = aws_vpc.redshift.id
  tags   = { Name = "${var.prefix}-redshift-igw" }
}

resource "aws_subnet" "redshift" {
  for_each = local.redshift_subnets

  vpc_id            = aws_vpc.redshift.id
  availability_zone = each.key
  cidr_block        = each.value
  tags              = { Name = "${var.prefix}-redshift-${each.key}" }
}

resource "aws_route_table" "redshift" {
  vpc_id = aws_vpc.redshift.id
  tags   = { Name = "${var.prefix}-redshift-rt" }

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.redshift.id
  }
}

resource "aws_route_table_association" "redshift" {
  for_each = aws_subnet.redshift

  subnet_id      = each.value.id
  route_table_id = aws_route_table.redshift.id
}

# The firewall: only the QuickSight range can reach the Redshift port
resource "aws_security_group" "redshift" {
  name        = "${var.prefix}-redshift-sg"
  description = "Allow QuickSight to reach Redshift"
  vpc_id      = aws_vpc.redshift.id

  ingress {
    description = "QuickSight eu-west-2"
    from_port   = 5439
    to_port     = 5439
    protocol    = "tcp"
    cidr_blocks = [var.quicksight_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------- Role: read the Gold database and the Gold bucket only ----------

data "aws_iam_policy_document" "redshift_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["redshift.amazonaws.com", "redshift-serverless.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "redshift" {
  name               = "${var.prefix}-redshift-role"
  assume_role_policy = data.aws_iam_policy_document.redshift_trust.json
}

data "aws_iam_policy_document" "redshift_access" {
  statement {
    sid = "ReadCatalog"
    actions = [
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetPartition",
      "glue:GetPartitions",
    ]
    resources = [
      "arn:aws:glue:${local.arn_base}:catalog",
      "arn:aws:glue:${local.arn_base}:database/${aws_glue_catalog_database.gold.name}",
      "arn:aws:glue:${local.arn_base}:table/${aws_glue_catalog_database.gold.name}/*",
    ]
  }

  statement {
    sid     = "ReadGold"
    actions = ["s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation"]
    resources = [
      aws_s3_bucket.layer["gold"].arn,
      "${aws_s3_bucket.layer["gold"].arn}/*",
    ]
  }
}

resource "aws_iam_role_policy" "redshift_access" {
  name   = "${var.prefix}-redshift-access"
  role   = aws_iam_role.redshift.id
  policy = data.aws_iam_policy_document.redshift_access.json
}

# ---------- Redshift Serverless ----------

# Namespace = database, users and permissions
resource "aws_redshiftserverless_namespace" "main" {
  namespace_name        = "${var.prefix}-ns"
  db_name               = "smartmeter"
  admin_username        = "smp_admin"
  manage_admin_password = true # AWS keeps the password in Secrets Manager
  iam_roles             = [aws_iam_role.redshift.arn]
  default_iam_role_arn  = aws_iam_role.redshift.arn
}

# Workgroup = compute, charged only while queries run
resource "aws_redshiftserverless_workgroup" "main" {
  workgroup_name      = "${var.prefix}-rs-wg"
  namespace_name      = aws_redshiftserverless_namespace.main.namespace_name
  base_capacity       = 4 # smallest size
  max_capacity        = 8 # limits automatic scaling
  publicly_accessible = true
  subnet_ids          = [for s in aws_subnet.redshift : s.id]
  security_group_ids  = [aws_security_group.redshift.id]

  depends_on = [aws_route_table_association.redshift]
}

# Cost guard: queries stop for the day after 8 RPU-hours
resource "aws_redshiftserverless_usage_limit" "daily" {
  resource_arn  = aws_redshiftserverless_workgroup.main.arn
  usage_type    = "serverless-compute"
  amount        = 8
  period        = "daily"
  breach_action = "deactivate"
}

output "redshift_workgroup" {
  value = aws_redshiftserverless_workgroup.main.workgroup_name
}

output "redshift_endpoint" {
  value = aws_redshiftserverless_workgroup.main.endpoint[0].address
}

output "redshift_admin_secret_arn" {
  value = aws_redshiftserverless_namespace.main.admin_password_secret_arn
}
