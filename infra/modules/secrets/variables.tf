variable "project" {
  type = string
}
variable "environment" {
  type = string
}
variable "database_url" {
  type      = string
  sensitive = true
}
variable "jwt_secret_key" {
  type      = string
  sensitive = true
}
variable "default_admin_password" {
  type      = string
  sensitive = true
}
variable "anthropic_api_key" {
  type      = string
  sensitive = true
  default   = ""
}
