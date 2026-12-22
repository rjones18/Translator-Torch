locals {
  name = "translator-app-${var.environment}"
}

module "translator_ecs" {
  source = "git::https://github.com/rjones18/AWS-ECS-TERRAFORM-MODULE.git?ref=v1.1.0"

  name = local.name

  vpc_id             = var.vpc_id
  public_subnet_ids  = var.public_subnet_ids
  private_subnet_ids = var.task_subnet_ids
  assign_public_ip   = var.assign_public_ip

  image          = "${var.ecr_repository_url}:${var.image_tag}"
  container_port = 8080

  desired_count = 1
  cpu           = 256 # 0.25 vCPU: the app mostly waits on Translate/Polly
  memory        = 512

  health_check_path = "/healthz"

  env = {
    APP_VERSION = var.image_tag
    LOG_LEVEL   = "info"
    AWS_REGION  = var.region
  }

  enable_https           = true
  redirect_http_to_https = true
  acm_certificate_arn    = aws_acm_certificate_validation.app.certificate_arn

  tags = {
    Project     = "translator-torch"
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# --------------------------------------------
# Runtime permissions: exactly the three calls the app makes
# --------------------------------------------
resource "aws_iam_policy" "runtime" {
  name        = "${local.name}-runtime"
  description = "Translator Torch tasks: translate, detect languages, synthesize speech"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "TranslateDetectSpeak"
      Effect = "Allow"
      Action = [
        "translate:TranslateText",
        # Translate calls Comprehend on the caller's behalf when the source language is "auto".
        "comprehend:DetectDominantLanguage",
        "polly:SynthesizeSpeech",
      ]
      Resource = "*"
    }]
  })
}

# The module creates the task role as "<name>-ecs-task" but doesn't output it, so attach by name.
resource "aws_iam_role_policy_attachment" "runtime" {
  role       = "${local.name}-ecs-task"
  policy_arn = aws_iam_policy.runtime.arn

  depends_on = [module.translator_ecs]
}
