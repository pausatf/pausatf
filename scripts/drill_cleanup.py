"""Recover abandoned Actions drills in the dedicated DigitalOcean team."""
import argparse
import json
import re
import subprocess
import time
from datetime import datetime, timezone

TAG = "pausatf-recovery-drill"
NAME = re.compile(r"pausatf-drill-([1-9][0-9]*)-([1-9][0-9]*)")
WORKFLOW = ".github/workflows/do-restore-drill.yml"


def read(*args):
    return json.loads(subprocess.check_output(args, timeout=60))


def completed(match, run, now):
    if (str(run["id"]) != match[1] or str(run["run_attempt"]) != match[2]
            or run["path"] != WORKFLOW or run["head_branch"] != "main"
            or run["event"] != "workflow_dispatch" or run["status"] != "completed"):
        return False
    stop = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
    return (now - stop).total_seconds() >= 3600


def owned(kind, item):
    if not NAME.fullmatch(item["name"]) or not str(item["id"]).isdigit():
        return False
    if kind == "droplet":
        return TAG in item["tags"]
    key = item["public_key"].split()
    return len(key) == 3 and key[0] == "ssh-ed25519" and key[2] == item["name"]


def inventory(kind):
    return read("doctl", "compute", kind, "list", "--output", "json")


def recover(kind, apply):
    items = inventory(kind)
    for item in items:
        match = NAME.fullmatch(item["name"])
        if not match:
            continue
        if not owned(kind, item) or sum(v["name"] == item["name"] for v in items) != 1:
            raise ValueError("Ambiguous drill ownership. Inspect the isolated team.")
        path = f"repos/pausatf/pausatf/actions/runs/{int(match[1])}/attempts/{int(match[2])}"
        if not completed(match, read("gh", "api", path), datetime.now(timezone.utc)):
            continue
        print(f"Expired {kind} from drill {match[1]} attempt {match[2]}")
        if not apply:
            continue
        ident = str(int(item["id"]))
        current = [v for v in inventory(kind) if str(v["id"]) == ident]
        if len(current) != 1 or current[0]["name"] != item["name"] or not owned(kind, current[0]):
            raise ValueError("Resource ownership changed")
        subprocess.run(["doctl", "compute", kind, "delete", ident, "--force"], check=True, timeout=90)
        for _ in range(6):
            if not any(str(v["id"]) == ident for v in inventory(kind)):
                break
            time.sleep(5)
        else:
            raise RuntimeError("Drill resource still present after cleanup")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    options = parser.parse_args()
    for resource in ("droplet", "ssh-key"):
        recover(resource, options.apply)
