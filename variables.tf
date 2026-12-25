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
  description = "Custom domain for the app, e.g. translator-app.example.com"
  type        = string
}

variable "route53_zone_name" {
  description = "Route 53 hosted zone that owns domain_name, e.g. example.com"
  type        = string
}

# ------------------
# Networking (VPC)
# ------------------
variable "vpc_id" {
  description = "VPC for the load balancer and tasks."
  type        = string
}

variable "public_subnet_ids" {
  description = "Public subnets for the load balancer (at least two Availability Zones)."
  type        = list(string)
}

variable "task_subnet_ids" {
  description = "Subnets for the Fargate tasks. Public subnets with public IPs avoid NAT gateway costs; the tasks' security group only admits the load balancer."
  type        = list(string)
}

variable "assign_public_ip" {
  description = "Give tasks a public IP so they can reach ECR and AWS APIs without a NAT gateway. Set false if task_subnet_ids are private subnets behind NAT."
  type        = bool
  default     = true
}
