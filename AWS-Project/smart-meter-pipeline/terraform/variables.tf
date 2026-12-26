variable "region" {
  description = "AWS region for all resources"
  type        = string
  default     = "eu-west-2"
}

variable "prefix" {
  description = "Naming prefix for all resources"
  type        = string
  default     = "smp-visakh"
}

variable "prefix_db" {
  description = "Naming prefix for databases (underscores only)"
  type        = string
  default     = "smp_visakh"
}

variable "glue_database_name" {
  description = "Glue Data Catalog database (underscores only, Athena does not allow hyphens)"
  type        = string
  default     = "smp_visakh_db"
}
