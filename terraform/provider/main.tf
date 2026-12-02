# Apply this in the PROVIDER's AWS account, not ours.
# It grants our copy job role read access to the provider prefix, and nothing else.

variable "region" {
  type    = string
  default = "eu-west-1"
}

variable "source_bucket_name" {
  type = string
}

variable "source_prefix" {
  type    = string
  default = "incoming/"
}

variable "copy_job_role_arn" {
  description = "ARN from our account's terraform output copy_job_role_arn"
  type        = string
}

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

data "aws_iam_policy_document" "grant_read" {
  statement {
    sid       = "AllowCopyJobList"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.source_bucket_name}"]

    principals {
      type        = "AWS"
      identifiers = [var.copy_job_role_arn]
    }

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${var.source_prefix}*"]
    }
  }

  statement {
    sid       = "AllowCopyJobRead"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::${var.source_bucket_name}/${var.source_prefix}*"]

    principals {
      type        = "AWS"
      identifiers = [var.copy_job_role_arn]
    }
  }
}

resource "aws_s3_bucket_policy" "provider_grant" {
  bucket = var.source_bucket_name
  policy = data.aws_iam_policy_document.grant_read.json
}
