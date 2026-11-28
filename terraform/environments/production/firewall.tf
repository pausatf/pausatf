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
    for_each = local.production_egress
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
# An unavailable monitor must remain visible while an operator repairs connectivity.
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
  editor_monitor_matches = try(
    var.editor_monitor.timer_enabled == "enabled" &&
    var.editor_monitor.timer_active == "active" &&
    var.editor_monitor.interval == "5min" &&
    var.editor_monitor.health_sha256 == "2ac894b657ac1bd197b5770b619b54623b6f96a6a3e1339cd4687110bb53fb75" && # pragma: allowlist secret (deployed script SHA-256)
    var.editor_monitor.probe_sha256 == "009966dbc97074806ac0039a727f52db5ba03c4ddeeb8a4d968805c71c328ad6" &&  # pragma: allowlist secret (deployed script SHA-256)
    local.production_egress.cloudflare_api.protocol == "tcp" &&
    local.production_egress.cloudflare_api.ports == "443" &&
    length(var.editor_monitor.addresses) > 0 &&
    alltrue([for ip in var.editor_monitor.addresses :
      contains(local.production_egress.cloudflare_api.addresses, "${ip}/32")
    ]), false
  )
}

check "wordpress_editor_monitor" {
  assert {
    condition     = local.editor_monitor_matches
    error_message = "Supply a fresh production editor-monitor report. Verify the timer, installed scripts and Cloudflare API addresses against the reviewed configuration."
  }
}
