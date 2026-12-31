# PAUSATF WordPress Stack Module
# Shared infrastructure: VPC + Droplet + Managed DB + Firewall + Reserved IP + Monitoring

terraform {
  required_version = ">= 1.10.0"

  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.76"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.17"
    }
  }
}

# Cloudflare IP ranges — used to restrict HTTP/S inbound to CF edge only
data "cloudflare_ip_ranges" "current" {}

# VPC — optional; staging uses default networking
resource "digitalocean_vpc" "this" {
  count       = var.create_vpc ? 1 : 0
  name        = "pausatf-${var.environment}-vpc"
  region      = var.region
  ip_range    = var.vpc_cidr
  description = "${title(var.environment)} VPC for PAUSATF infrastructure"
}

data "digitalocean_vpc" "existing" {
  count = var.create_vpc ? 0 : 1
  id    = var.vpc_uuid_override
}

locals {
  vpc_id = var.create_vpc ? digitalocean_vpc.this[0].id : data.digitalocean_vpc.existing[0].id
  http_source_cidrs = var.firewall_http_source_cidrs != null ? var.firewall_http_source_cidrs : concat(
    data.cloudflare_ip_ranges.current.ipv4_cidrs,
    data.cloudflare_ip_ranges.current.ipv6_cidrs
  )

  environment_tag = coalesce(var.environment_tag, var.environment)
}

# Reserved IP — survives droplet rebuilds
resource "digitalocean_reserved_ip" "this" {
  count  = var.create_reserved_ip ? 1 : 0
  region = var.region

  lifecycle {
    prevent_destroy = true
  }
}

resource "digitalocean_reserved_ip_assignment" "this" {
  count      = var.create_reserved_ip ? 1 : 0
  ip_address = digitalocean_reserved_ip.this[0].ip_address
  droplet_id = digitalocean_droplet.this.id
}

# Droplet
#tfsec:ignore:digitalocean-compute-use-ssh-keys
resource "digitalocean_droplet" "this" {
  #checkov:skip=CKV_DIO_2:ssh_keys wired via var.ssh_key_fingerprints
  name   = coalesce(var.droplet_name, "pausatf-${var.environment}")
  region = var.region
  size   = var.droplet_size
  image  = var.droplet_image

  vpc_uuid = local.vpc_id

  tags = concat(["pausatf", local.environment_tag, "web", "wordpress"], var.additional_tags, var.common_tags)

  monitoring = var.enable_monitoring
  ipv6       = false
  backups    = var.enable_backups

  ssh_keys = var.ssh_key_fingerprints

  user_data = var.cloud_init_content

  # Replacing the droplet loses the WordPress files on its disk. prevent_destroy
  # only accepts a literal, so staging and dev are protected too.
  lifecycle {
    create_before_destroy = true
    prevent_destroy       = true
    ignore_changes = [
      user_data,
      ssh_keys,
    ]
  }
}

# Managed Database — MySQL 8.4 LTS
module "database" {
  count  = var.create_database ? 1 : 0
  source = "../../modules/digitalocean/database"

  name           = coalesce(var.database_cluster_name, "pausatf-${var.environment}-db")
  engine         = "mysql"
  engine_version = "8.4"
  size           = var.database_size
  region         = var.region
  environment    = var.environment

  vpc_uuid = local.vpc_id

  trusted_sources = [
    {
      type  = "droplet"
      value = tostring(digitalocean_droplet.this.id)
    }
  ]

  databases      = var.databases
  database_users = var.database_users

  tags = concat(["pausatf", local.environment_tag], var.common_tags)
}

moved {
  from = module.database
  to   = module.database[0]
}

# Firewall — HTTP/S source CIDRs are configurable (defaults to Cloudflare-only)
#checkov:skip=CKV_DIO_4:Ingress sources are computed from restricted Cloudflare and administrator CIDRs; Checkov cannot evaluate the dynamic rule blocks.
# The only unrestricted inbound traffic is ICMP ping; web and SSH sources are restricted.
#trivy:ignore:DIG-0001
#trivy:ignore:DIG-0003
resource "digitalocean_firewall" "this" {
  count = var.create_firewall ? 1 : 0
  name  = coalesce(var.firewall_name, "pausatf-${var.environment}-firewall")

  droplet_ids = [digitalocean_droplet.this.id]

  dynamic "inbound_rule" {
    for_each = var.enable_web_ingress ? ["80", "443"] : []
    content {
      protocol         = "tcp"
      port_range       = inbound_rule.value
      source_addresses = local.http_source_cidrs
    }
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = var.ssh_allowed_ips
  }

  inbound_rule {
    protocol         = "icmp"
    source_addresses = var.icmp_source_addresses #tfsec:ignore:AVD-DIG-0001
  }

  dynamic "inbound_rule" {
    for_each = var.extra_firewall_rules
    content {
      protocol         = inbound_rule.value.protocol
      port_range       = inbound_rule.value.port_range
      source_addresses = inbound_rule.value.source_addresses
    }
  }

  # Outbound access supports OS/plugin updates, external API requests, and backups.
  # Keep rules protocol/port specific while allowing internet destinations.
  outbound_rule {
    protocol              = "icmp"
    destination_addresses = ["0.0.0.0/0", "::/0"] #tfsec:ignore:AVD-DIG-0003
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = var.outbound_tcp_udp_port_range
    destination_addresses = ["0.0.0.0/0", "::/0"] #tfsec:ignore:AVD-DIG-0003
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = var.outbound_tcp_udp_port_range
    destination_addresses = ["0.0.0.0/0", "::/0"] #tfsec:ignore:AVD-DIG-0003
  }

  # Nonproduction firewalls retain their existing live outbound policy.
  lifecycle {
    ignore_changes = [outbound_rule]
  }
}

moved {
  from = digitalocean_firewall.this
  to   = digitalocean_firewall.this[0]
}

# Monitoring Alerts — disabled for non-production by default
resource "digitalocean_monitor_alert" "cpu_high" {
  count = var.enable_monitoring_alerts ? 1 : 0
  alerts {
    email = var.alert_emails
  }
  window      = "5m"
  type        = "v1/insights/droplet/cpu"
  compare     = "GreaterThan"
  value       = 80
  enabled     = true
  entities    = [digitalocean_droplet.this.id]
  description = "${title(var.environment)} CPU > 80% for 5 minutes"
}

resource "digitalocean_monitor_alert" "memory_high" {
  count = var.enable_monitoring_alerts ? 1 : 0
  alerts {
    email = var.alert_emails
  }
  window      = "5m"
  type        = "v1/insights/droplet/memory_utilization_percent"
  compare     = "GreaterThan"
  value       = 85
  enabled     = true
  entities    = [digitalocean_droplet.this.id]
  description = "${title(var.environment)} memory > 85% for 5 minutes"
}

resource "digitalocean_monitor_alert" "disk_high" {
  count = var.enable_monitoring_alerts ? 1 : 0
  alerts {
    email = var.alert_emails
  }
  window      = "5m"
  type        = "v1/insights/droplet/disk_utilization_percent"
  compare     = "GreaterThan"
  value       = 75
  enabled     = true
  entities    = [digitalocean_droplet.this.id]
  description = "${title(var.environment)} disk > 75% utilization"
}

# State migration: resources that gained count require moved blocks
moved {
  from = digitalocean_vpc.this
  to   = digitalocean_vpc.this[0]
}

moved {
  from = digitalocean_monitor_alert.cpu_high
  to   = digitalocean_monitor_alert.cpu_high[0]
}

moved {
  from = digitalocean_monitor_alert.memory_high
  to   = digitalocean_monitor_alert.memory_high[0]
}

moved {
  from = digitalocean_monitor_alert.disk_high
  to   = digitalocean_monitor_alert.disk_high[0]
}
