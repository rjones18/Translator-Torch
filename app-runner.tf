module "translator_apprunner" {
  source = "git::https://github.com/rjones18/AWS-APPRUNNER-TERRAFORM-MODULE.git?ref=v1.0.1"

  name = "translator-app-${var.environment}"

  image_identifier = "${var.ecr_repository_url}:${var.image_tag}"
  container_port   = 8080

  cpu    = "1024" # 1 vCPU
  memory = "2048" # 2 GB RAM

  # Terraform deploys an exact commit; pushes to the registry never deploy on their own.
  auto_deployments_enabled = false

  health_check_path = "/healthz"

  env = {
    APP_VERSION = var.image_tag
    LOG_LEVEL   = "info"
  }

  tags = {
    Project     = "translator-torch"
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# --------------------------------------------
# Runtime permissions: exactly the three calls the app makes
# --------------------------------------------
resource "aws_iam_policy" "apprunner_translate" {
  name        = "translator-${var.environment}-apprunner-translate"
  description = "Allow the Translator Torch App Runner instance role to translate, detect languages and synthesize speech"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "TranslateDetectSpeak"
        Effect = "Allow"
        Action = [
          "translate:TranslateText",
          # Translate calls Comprehend on the caller's behalf when the source language is "auto".
          "comprehend:DetectDominantLanguage",
          "polly:SynthesizeSpeech",
        ]
        Resource = "*"
      }
    ]
  })
}

locals {
  apprunner_instance_role_name = regex("role/(.+)$", module.translator_apprunner.instance_role_arn)[0]
}

resource "aws_iam_role_policy_attachment" "apprunner_translate_attach" {
  role       = local.apprunner_instance_role_name
  policy_arn = aws_iam_policy.apprunner_translate.arn
}
