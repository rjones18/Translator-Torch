terraform {
  # required_version = ">= 1.14.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "translator-torch"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
