variable "project" {
  type = string
}
variable "environment" {
  type = string
}
variable "private_subnet_ids" {
  type = list(string)
}
variable "rds_sg_id" {
  type = string
}
variable "instance_class" {
  type = string
}
variable "allocated_storage" {
  type = number
}
variable "engine_version" {
  type = string
}
variable "db_name" {
  type = string
}
variable "db_username" {
  type = string
}
variable "backup_retention_days" {
  type = number
}

variable "production_grade" {
  description = "Enable production-grade settings (multi-AZ, deletion protection, final snapshot). Any target can opt in regardless of name."
  type        = bool
  default     = false
}
