output "backend_repo_url" {
  value = aws_ecr_repository.this["${var.project}-backend"].repository_url
}
output "frontend_repo_url" {
  value = aws_ecr_repository.this["${var.project}-frontend"].repository_url
}
