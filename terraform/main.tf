locals {
  tags = {
    project = "s3-ingest-pipeline"
    managed = "terraform"
  }
}

# Destination bucket: owned by us, locked down, versioned.
resource "aws_s3_bucket" "dest" {
  bucket = var.dest_bucket_name
  tags   = local.tags
}

# Copied objects belong to this bucket's owner, not the provider.
resource "aws_s3_bucket_ownership_controls" "dest" {
  bucket = aws_s3_bucket.dest.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "dest" {
  bucket                  = aws_s3_bucket.dest.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "dest" {
  bucket = aws_s3_bucket.dest.id

  versioning_configuration {
    status = "Enabled"
  }
}

# SSE-S3 keeps cost at zero for the practice project. For production, use SSE-KMS with a
# dedicated key so access can be audited and revoked per key.
resource "aws_s3_bucket_server_side_encryption_configuration" "dest" {
  bucket = aws_s3_bucket.dest.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Refuse any request that isn't over TLS.
data "aws_iam_policy_document" "dest_tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]
    resources = [
      aws_s3_bucket.dest.arn,
      "${aws_s3_bucket.dest.arn}/*",
    ]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "dest" {
  bucket = aws_s3_bucket.dest.id
  policy = data.aws_iam_policy_document.dest_tls_only.json

  depends_on = [aws_s3_bucket_public_access_block.dest]
}

# IRSA role: only the copy job's service account in the cluster can assume it.
data "aws_iam_policy_document" "job_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.eks_oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${var.eks_oidc_issuer}:sub"
      values   = ["system:serviceaccount:${var.k8s_namespace}:${var.k8s_service_account}"]
    }

    condition {
      test     = "StringEquals"
      variable = "${var.eks_oidc_issuer}:aud"
      values   = ["sts.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "copy_job" {
  name               = "s3-copy-job"
  assume_role_policy = data.aws_iam_policy_document.job_trust.json
  tags               = local.tags
}

# Least privilege: read only the provider prefix, write only our prefix.
data "aws_iam_policy_document" "job_access" {
  statement {
    sid       = "ListProviderPrefix"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.source_bucket_name}"]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${var.source_prefix}*"]
    }
  }

  statement {
    sid       = "ReadProviderObjects"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::${var.source_bucket_name}/${var.source_prefix}*"]
  }

  statement {
    sid       = "ListDestPrefix"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.dest.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${var.dest_prefix}*"]
    }
  }

  statement {
    sid       = "WriteDestPrefix"
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${aws_s3_bucket.dest.arn}/${var.dest_prefix}*"]
  }
}

resource "aws_iam_role_policy" "copy_job" {
  name   = "s3-copy-job-access"
  role   = aws_iam_role.copy_job.id
  policy = data.aws_iam_policy_document.job_access.json
}
