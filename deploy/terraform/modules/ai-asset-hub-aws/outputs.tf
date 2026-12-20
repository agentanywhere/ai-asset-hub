output "rds_address" {
  description = "RDS hostname for asyncpg/sqlalchemy URL host segment."
  value       = aws_db_instance.this.address
}

output "rds_port" {
  value = aws_db_instance.this.port
}

output "rds_database_name" {
  value = aws_db_instance.this.db_name
}

output "rds_username" {
  value = aws_db_instance.this.username
}

output "rds_security_group_id" {
  value       = aws_security_group.rds.id
  description = "Attach to compute SG rules if you add nodes later."
}

output "artifact_bucket_id" {
  value       = aws_s3_bucket.artifacts.id
  description = "S3 bucket for Hub artifacts (configure MINIO_* or app S3 SDK path per deployment)."
}

output "artifact_bucket_arn" {
  value = aws_s3_bucket.artifacts.arn
}

output "api_s3_policy_arn" {
  value       = aws_iam_policy.api_s3.arn
  description = "Attach to IRSA role / ECS task role for the API."
}

output "database_url_asyncpg_template" {
  description = "Example DATABASE_URL; substitute password at runtime (do not commit)."
  value       = "postgresql+asyncpg://${aws_db_instance.this.username}:<PASSWORD>@${aws_db_instance.this.address}:${aws_db_instance.this.port}/${aws_db_instance.this.db_name}"
  sensitive   = false
}
