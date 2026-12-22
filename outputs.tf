output "custom_domain_url" {
  description = "Public URL for Translator Torch"
  value       = "https://${var.domain_name}"
}

output "alb_dns_name" {
  description = "Load balancer DNS name (its certificate is for the custom domain, so use that URL in a browser)"
  value       = module.translator_ecs.alb_dns_name
}

output "cluster_name" {
  value = "${local.name}-cluster"
}

output "service_name" {
  value = module.translator_ecs.service_name
}
