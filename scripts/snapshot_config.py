"""One target allowlist for rotation, monitoring and reporting."""
import json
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


TARGETS = load_targets(Path(__file__).resolve().parents[1] / "config" / "digitalocean.json")

if __name__ == "__main__":
    target = TARGETS[sys.argv[1]]
    for field in ("name", "prefix", "keep"):
        print(f"{field}={target[field]}")
