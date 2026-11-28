variable "environment" {
  description = "Environment name (production, staging, development)"
  type        = string

  validation {
    condition     = contains(["production", "staging", "dev", "development"], var.environment)
    error_message = "Environment must be production, staging, dev, or development."
  }
}

variable "environment_tag" {
  description = "DigitalOcean tag for this environment"
  type        = string
  default     = null
}

variable "additional_tags" {
  description = "Additional tags applied to the droplet and firewall"
  type        = list(string)
  default     = []
}

variable "droplet_name" {
  description = "Explicit droplet name; defaults to pausatf-<environment>"
  type        = string
  default     = null
}

variable "database_cluster_name" {
  description = "Explicit managed database cluster name; defaults to pausatf-<environment>-db"
  type        = string
  default     = null
}

variable "firewall_name" {
  description = "Explicit firewall name; defaults to pausatf-<environment>-firewall"
  type        = string
  default     = null
}

variable "region" {
  description = "DigitalOcean region"
  type        = string
  default     = "sfo2"

  validation {
    condition     = contains(["sfo2", "sfo3", "nyc1", "nyc3"], var.region)
    error_message = "Region must be one of: sfo2, sfo3, nyc1, nyc3."
  }
}

variable "droplet_size" {
  description = "Droplet size slug"
  type        = string
  default     = "s-1vcpu-1gb"

  validation {
    condition     = startswith(var.droplet_size, "s-")
    error_message = "Droplet size must start with 's-' (shared CPU)."
  }
}

variable "droplet_image" {
  description = "Droplet base image"
  type        = string
  default     = "ubuntu-24-04-x64"

  validation {
    condition     = startswith(var.droplet_image, "ubuntu-")
    error_message = "Droplet image must start with 'ubuntu-'."
  }
}

variable "cloud_init_content" {
  description = "Rendered cloud-init user data"
  type        = string
  default     = null
}

variable "ssh_key_fingerprints" {
  description = "List of SSH key IDs/fingerprints for droplet access"
  type        = list(string)
  default     = []
}

variable "database_size" {
  description = "Database cluster size slug"
  type        = string
  default     = "db-s-1vcpu-1gb"

  validation {
    condition     = startswith(var.database_size, "db-s-")
    error_message = "Database size must start with 'db-s-'."
  }
}

variable "create_database" {
  description = "Whether this environment owns a DigitalOcean managed database cluster"
  type        = bool
  default     = true
}

variable "vpc_cidr" {
  description = "VPC IP range in CIDR notation"
  type        = string
  default     = "10.10.0.0/16"
}

variable "alert_emails" {
  description = "Email addresses for monitoring alerts"
  type        = list(string)
  default     = []
}

variable "enable_backups" {
  description = "Enable automated droplet backups"
  type        = bool
  default     = false
}

variable "enable_monitoring" {
  description = "Enable DigitalOcean monitoring agent"
  type        = bool
  default     = true
}

variable "create_reserved_ip" {
  description = "Create a reserved IP in the stack module. Set false if the environment manages its own."
  type        = bool
  default     = true
}

variable "create_vpc" {
  description = "Create a VPC. Set false to use default networking."
  type        = bool
  default     = true
}

variable "vpc_uuid_override" {
  description = "Use an existing VPC UUID instead of creating one. Only used when create_vpc is false."
  type        = string
  default     = null
}

variable "firewall_http_source_cidrs" {
  description = "Source CIDRs for HTTP/HTTPS inbound rules. Defaults to Cloudflare IPs."
  type        = list(string)
  default     = null
}

variable "enable_web_ingress" {
  description = "Create public web firewall rules. Disable when traffic reaches the droplet only through a tunnel."
  type        = bool
  default     = true
}

variable "outbound_tcp_udp_port_range" {
  description = "TCP/UDP egress port range as represented by the existing DigitalOcean firewall."
  type        = string
  default     = "all"
}

variable "enable_monitoring_alerts" {
  description = "Create DigitalOcean monitoring alerts."
  type        = bool
  default     = true
}

variable "ssh_allowed_ips" {
  description = "Explicit source CIDRs allowed to SSH to the droplet"
  type        = list(string)
}

variable "icmp_source_addresses" {
  description = "Source CIDRs allowed to send ICMP to the droplet"
  type        = list(string)
  default     = ["0.0.0.0/0", "::/0"]
}

variable "extra_firewall_rules" {
  description = "Additional inbound firewall rules."
  type = list(object({
    protocol         = string
    port_range       = string
    source_addresses = list(string)
  }))
  default = []
}

variable "databases" {
  description = "List of databases to create in the managed cluster."
  type        = list(string)
  default     = ["wordpress"]
}

variable "database_users" {
  description = "List of database users to create."
  type        = list(string)
  default     = ["wordpress"]
}

variable "create_firewall" {
  description = "Create the shared firewall unless the calling environment owns it."
  type        = bool
  default     = true
}

variable "common_tags" {
  description = "Additional tags shared by the droplet and its managed database."
  type        = list(string)
  default     = []
}
