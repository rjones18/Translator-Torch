locals {
  name = "translator-app-${var.environment}"
}

# The container image is the same one the CI smoke test runs; the Lambda Web Adapter inside it
# turns Lambda invocations into HTTP requests for gunicorn.
resource "aws_lambda_function" "app" {
  function_name = local.name
  description   = "Translator Torch: Flask app on Lambda via the Lambda Web Adapter"
  package_type  = "Image"
  image_uri     = "${var.ecr_repository_url}:${var.image_tag}"
  role          = aws_iam_role.lambda.arn
  architectures = ["x86_64"]
  memory_size   = 1024
  timeout       = 30

  # Cost guardrail: at most 10 copies run at once, however much traffic arrives.
  reserved_concurrent_executions = 10

  environment {
    variables = {
      APP_VERSION     = var.image_tag
      LOG_LEVEL       = "info"
      WEB_CONCURRENCY = "1" # Lambda sends one request at a time per instance
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy_attachment.runtime,
  ]
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 14
}

# --------------------------------------------
# Runtime permissions: the three calls the app makes, plus its own logs
# --------------------------------------------
resource "aws_iam_role" "lambda" {
  name = "${local.name}-lambda"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_policy" "runtime" {
  name        = "${local.name}-runtime"
  description = "Translator Torch Lambda: translate, detect languages, synthesize speech, write its logs"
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
      },
      {
        Sid      = "OwnLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.lambda.arn}:*"
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "runtime" {
  role       = aws_iam_role.lambda.name
  policy_arn = aws_iam_policy.runtime.arn
}
