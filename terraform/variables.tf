variable "region" {
  description = "AWS region for our account resources"
  type        = string
  default     = "eu-west-1"
}

variable "dest_bucket_name" {
  description = "Our destination bucket (must be globally unique)"
  type        = string
}

variable "source_bucket_name" {
  description = "Provider's bucket we copy from (lives in the provider account)"
  type        = string
}

variable "source_prefix" {
  description = "Only copy keys under this prefix, e.g. incoming/"
  type        = string
  default     = "incoming/"
}

variable "dest_prefix" {
  description = "Prefix written under in our bucket, e.g. trials/"
  type        = string
  default     = "trials/"
}

variable "eks_oidc_issuer" {
  description = "EKS OIDC issuer without https://, e.g. oidc.eks.eu-west-1.amazonaws.com/id/XXXX"
  type        = string
}

variable "eks_oidc_provider_arn" {
  description = "ARN of the IAM OIDC provider for the EKS cluster"
  type        = string
}

variable "k8s_namespace" {
  description = "Namespace the copy job runs in"
  type        = string
  default     = "ingest"
}

variable "k8s_service_account" {
  description = "Service account the copy job uses (IRSA)"
  type        = string
  default     = "s3-copy-job"
}
