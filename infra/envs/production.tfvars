# Non-secret, environment-specific values for PRODUCTION.
# Secrets are passed at apply time via TF_VAR_* in the pipeline.

aws_region  = "us-east-1"
environment = "production"

vpc_cidr      = "10.30.0.0/16"
instance_type = "t3.medium"

db_instance_class        = "db.t4g.small"
db_allocated_storage     = 50
db_engine_version        = "16.4"
db_name                  = "udumulas_lms"
db_username              = "lms_admin"
db_backup_retention_days = 14

admin_ingress_cidr = "0.0.0.0/0"

cors_origins     = "https://your-domain.example.com"
production_grade = true
