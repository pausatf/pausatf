"""One target allowlist for rotation, monitoring and reporting."""
import argparse
import json
import math
import os
import re
import sys
from pathlib import Path


def load_targets(path):
    targets = json.loads(path.read_text())
    if set(targets) != {"production", "staging"}:
        raise ValueError("Both environments are required")
    for key in ("name", "prefix"):
        values = [item[key] for item in targets.values()]
        if len(set(values)) != 2 or not all(re.fullmatch("[a-z][a-z0-9-]+", v) for v in values):
            raise ValueError("Expected distinct, safe snapshot targets")
    for item in targets.values():
        if type(item["keep"]) is not int or item["keep"] < 2:
            raise ValueError("Keep at least two backups")
    return targets


def resolve_droplet(droplets, name):
    hosts = [d for d in droplets if d.get("name") == name]
    if len(hosts) != 1 or not re.fullmatch("[1-9][0-9]*", str(hosts[0].get("id"))):
        raise ValueError(f"{name} must identify exactly one Droplet")
    region = hosts[0].get("region")
    slug = region.get("slug") if isinstance(region, dict) else None
    if not isinstance(slug, str) or not re.fullmatch("[a-z0-9-]+", slug):
        raise ValueError(f"{name} has no known Droplet region")
    return str(hosts[0]["id"]), slug


def available_in_region(snapshot, region):
    size = snapshot.get("size_gigabytes")
    regions = snapshot.get("regions")
    return (type(size) in (int, float) and math.isfinite(size) and size > 0
            and isinstance(regions, list) and region in regions)


TARGETS = load_targets(Path(__file__).resolve().parents[1] / "config" / "digitalocean.json")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--resolve", action="store_true", help="Read Droplet inventory on stdin")
    args = parser.parse_args()
    target = TARGETS[args.target]
    if args.resolve:
        droplet_id, region = resolve_droplet(json.load(sys.stdin), target["name"])
        configured = os.getenv("DROPLET_ID")
        if configured and configured != droplet_id:
            print("::warning::Configured ID is stale. Using the unique named Droplet.", file=sys.stderr)
        print(f"id={droplet_id}")
        print(f"region={region}")
    for field in ("name", "prefix", "keep"):
        print(f"{field}={target[field]}")
