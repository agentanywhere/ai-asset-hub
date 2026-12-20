variable "name_prefix" {
  type        = string
  description = "Prefix for resource names (e.g. prod-aihub)."
}

variable "vpc_id" {
  type        = string
  description = "VPC where RDS subnet group and security groups are created."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnets for RDS (two AZs recommended)."
}

variable "allowed_security_group_ids" {
  type        = list(string)
  description = "Security groups that may connect to Postgres (EKS nodes, ECS tasks, etc.)."
  default     = []
}

variable "allowed_cidr_blocks" {
  type        = list(string)
  description = "Optional CIDRs allowed to RDS (use sparingly; prefer security groups)."
  default     = []
}

variable "db_name" {
  type        = string
  default     = "aihub"
}

variable "db_username" {
  type        = string
  default     = "aihub"
}

variable "db_password" {
  type        = string
  sensitive   = true
  description = "Master password for RDS instance."
}

variable "db_allocated_storage" {
  type        = number
  default     = 50
}

variable "db_instance_class" {
  type        = string
  default     = "db.t4g.medium"
}

variable "db_multi_az" {
  type        = bool
  default     = false
}

variable "db_deletion_protection" {
  type        = bool
  default     = true
}

variable "skip_final_snapshot" {
  type        = bool
  default     = false
}

variable "s3_force_destroy" {
  type        = bool
  default     = false
  description = "Allow terraform destroy to empty the artifacts bucket."
}

variable "tags" {
  type        = map(string)
  default     = {}
  description = "Tags applied to supported resources."
}
