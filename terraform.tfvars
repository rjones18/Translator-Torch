ecr_repository_url = "614768946157.dkr.ecr.us-east-1.amazonaws.com/translator-app"

# The public DNS name for the app
domain_name = "translator-app.reggiestestdomain.com"

# The Route 53 hosted zone that owns the domain
route53_zone_name = "reggiestestdomain.com"

# Default VPC. There is no NAT gateway, so tasks run in the public subnets with public IPs;
# their security group only accepts traffic from the load balancer.
vpc_id            = "vpc-91bb47ec"
public_subnet_ids = ["subnet-365af517", "subnet-62addd2f"] # us-east-1a, us-east-1b
task_subnet_ids   = ["subnet-365af517", "subnet-62addd2f"]
image_tag         = "latest"