"""Require this week's completed snapshots after Sunday's grace period."""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone

from snapshot_config import TARGETS


def audit(droplets, snapshots, now):
    sunday = (now - timedelta(days=(now.weekday() + 1) % 7)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    if now < sunday + timedelta(hours=13):
        sunday -= timedelta(days=7)
    failed = []
    for target in TARGETS.values():
        name, prefix = target["name"], target["prefix"]
        hosts = [d for d in droplets if d["name"] == name]
        if len(hosts) != 1 or not str(hosts[0]["id"]).isdigit():
            failed.append(f"{name} must identify exactly one Droplet")
            continue
        host = hosts[0]
        region = (host.get("region") or {}).get("slug")
        if not region:
            failed.append(f"{name} has no known Droplet region")
            continue
        times = [
            datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
            for item in snapshots
            if item["resource_type"] == "droplet" and str(item["resource_id"]) == str(host["id"])
            and (item.get("size_gigabytes") or 0) > 0
            and region in (item.get("regions") or [])
            and re.fullmatch(rf"{prefix}-\d{{8}}-\d{{6}}", item["name"])
        ]
        if not any(sunday <= stamp <= now for stamp in times):
            failed.append(f"{name} has no nonempty weekly snapshot in its region since {sunday.date()} UTC")
    return failed


def read_list(resource, *args):
    return json.loads(subprocess.check_output(
        ["doctl", "compute", resource, "list", *args, "--output", "json"], timeout=90))


if __name__ == "__main__":
    problems = audit(read_list("droplet"), read_list("snapshot", "--resource", "droplet"),
                     datetime.now(timezone.utc))
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        raise SystemExit(1)
    print("Production and staging both have current Droplet snapshots.")
