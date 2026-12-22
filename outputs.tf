output "service_url" {
  description = "API Gateway default URL for Translator Torch"
  value       = aws_apigatewayv2_api.http.api_endpoint
}

output "function_name" {
  value = aws_lambda_function.app.function_name
}

output "custom_domain_url" {
  description = "Custom domain (serving once DNS for the new alias record propagates)"
  value       = "https://${var.domain_name}"
}
