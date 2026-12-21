resource "aws_apprunner_custom_domain_association" "this" {
  domain_name          = var.domain_name
  service_arn          = module.translator_apprunner.service_arn
  enable_www_subdomain = false
}

# App Runner only returns the certificate validation records after the association exists, so
# Terraform can't plan these on a fresh deploy. The pipeline creates the association first with
# a targeted apply (only when it isn't in state yet), then runs the full plan.
locals {
  apprunner_cert_validation_records = {
    for r in aws_apprunner_custom_domain_association.this.certificate_validation_records : r.name => r
  }
}

resource "aws_route53_record" "apprunner_cert_validation" {
  for_each = local.apprunner_cert_validation_records

  zone_id = data.aws_route53_zone.this.zone_id
  name    = each.value.name
  type    = each.value.type
  ttl     = 300
  records = [each.value.value]
}

resource "aws_route53_record" "apprunner_domain" {
  zone_id = data.aws_route53_zone.this.zone_id
  name    = var.domain_name
  type    = "CNAME"
  ttl     = 300
  records = [aws_apprunner_custom_domain_association.this.dns_target]
}
