# Production web and SSH connections arrive through Cloudflare Tunnel.
resource "digitalocean_firewall" "production" {
  #checkov:skip=CKV_DIO_4:Only ICMP is public. All inbound TCP and UDP are denied.
  name        = "pausatf-prod-v2-fw"
  droplet_ids = [module.wordpress.droplet_id]

  inbound_rule {
    protocol         = "icmp"
    source_addresses = ["0.0.0.0/0"] #tfsec:ignore:AVD-DIG-0001
  }

  dynamic "outbound_rule" {
    for_each = local.firewall_egress
    content {
      protocol              = outbound_rule.value.protocol
      port_range            = outbound_rule.value.ports
      destination_addresses = outbound_rule.value.addresses
    }
  }

  lifecycle {
    prevent_destroy = true

    precondition {
      condition     = var.editor_monitor == null || local.editor_monitor_matches
      error_message = "The observed editor monitor or its Cloudflare DNS destinations differ from the reviewed policy."
    }
  }
}

# Supply the read-only host report during operator and scheduled production plans.
# A bootstrap or recovery plan can inspect the firewall before the host is available.
variable "editor_monitor" {
  description = "Fresh read-only report from the production editor monitor."
  type = object({
    timer_enabled = string
    timer_active  = string
    interval      = string
    addresses     = set(string)
    health_sha256 = string
    probe_sha256  = string
  })
  default = null
}

locals {
  production_egress = jsondecode(file("${path.module}/firewall-egress.json"))
  # The emergency SMTP host allowance is a separate rule in DigitalOcean.
  # The host monitor consumes the combined Gmail destinations in the JSON policy.
  gmail_submission = local.production_egress.gmail_submission
  firewall_egress = merge(
    { for name, rule in local.production_egress : name => rule if name != "gmail_submission" },
    { for name, addresses in {
      gmail_submission       = [for cidr in local.gmail_submission.addresses : cidr if !endswith(cidr, "/32")]
      gmail_submission_hosts = [for cidr in local.gmail_submission.addresses : cidr if endswith(cidr, "/32")]
    } : name => merge(local.gmail_submission, { addresses = addresses }) if length(addresses) > 0 }
  )
  editor_monitor_matches = try(
    var.editor_monitor.timer_enabled == "enabled" &&
    var.editor_monitor.timer_active == "active" &&
    var.editor_monitor.interval == "5min" &&
    var.editor_monitor.health_sha256 == "2e5e3b224f3117ddff0542a42b3b8699a563059006854dd43545bcdb1761b1d3" && # pragma: allowlist secret (deployed script SHA-256)
    var.editor_monitor.probe_sha256 == "0ef8a6068f24ddbddcc3e3717203eb469aabaa9d007bcc1430dffbcaa831669b" &&  # pragma: allowlist secret (deployed script SHA-256)
    local.production_egress.cloudflare_api.protocol == "tcp" &&
    local.production_egress.cloudflare_api.ports == "443" &&
    length(var.editor_monitor.addresses) > 0 &&
    alltrue([for ip in var.editor_monitor.addresses :
      contains(local.production_egress.cloudflare_api.addresses, "${ip}/32")
    ]), false
  )
}
