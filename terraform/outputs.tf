output "dest_bucket" {
  value = aws_s3_bucket.dest.bucket
}

output "copy_job_role_arn" {
  description = "Set as the eks.amazonaws.com/role-arn annotation on the service account"
  value       = aws_iam_role.copy_job.arn
}
