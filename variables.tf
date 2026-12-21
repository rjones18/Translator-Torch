variable "region" {
  type    = string
  default = "us-east-1"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "ecr_repository_url" {
  description = "ECR repository the pipeline pushes to, without a tag."
  type        = string
}

variable "image_tag" {
  description = "Image tag to deploy: the commit SHA. The pipeline passes -var image_tag=<sha>; tags are immutable so every deploy is traceable to a commit."
  type        = string
}

variable "domain_name" {
  description = "Custom domain for the App Runner service, e.g. translator-app.example.com"
  type        = string
}

variable "route53_zone_name" {
  description = "Route 53 hosted zone that owns domain_name, e.g. example.com"
  type        = string
}
