output "service_url" {
  description = "App Runner default URL for Translator Torch"
  value       = "https://${module.translator_apprunner.service_url}"
}

output "service_arn" {
  value = module.translator_apprunner.service_arn
}

output "custom_domain_url" {
  description = "Custom domain (live once App Runner validates the certificate)"
  value       = "https://${var.domain_name}"
}
