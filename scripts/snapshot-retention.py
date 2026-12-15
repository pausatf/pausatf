#!/usr/bin/env python3
"""Select old snapshots only after the replacement is visible in the API."""

import argparse
import json
import re
import sys
from datetime import datetime

from snapshot_config import available_in_region


def creation_time(snapshot):
    raw = snapshot.get("created_at")
    if not isinstance(raw, str):
        raise ValueError("Missing snapshot creation time")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing snapshot timezone")
    return stamp


def candidates(snapshots, droplet_id, completed_name, keep=7, name_prefix="prod-nightly", *, region):
    if keep < 1 or not re.fullmatch("[1-9][0-9]*", str(droplet_id)):
        raise ValueError("A numeric droplet ID and positive retention are required")
    if not re.fullmatch("[a-z0-9-]+", region):
        raise ValueError("Missing or invalid Droplet region")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name_prefix):
        raise ValueError("A lowercase snapshot name prefix is required")
    if not isinstance(snapshots, list) or any(not isinstance(s, dict) for s in snapshots):
        raise ValueError("Expected a JSON list of snapshot objects")
    name_pattern = re.compile(rf"{re.escape(name_prefix)}-\d{{8}}-\d{{6}}")
    owned = [
        s for s in snapshots
        if s.get("resource_type") == "droplet"
        and str(s.get("resource_id")) == str(droplet_id)
        and name_pattern.fullmatch(s.get("name", ""))
    ]
    replacements = [s for s in owned if s["name"] == completed_name]
    if len(replacements) != 1 or not available_in_region(replacements[0], region):
        raise ValueError("Expected one nonempty replacement in the Droplet region; refusing to prune")
    ids = [str(s["id"]) for s in owned]
    if len(set(ids)) != len(ids) or not all(re.fullmatch("[1-9][0-9]*", value) for value in ids):
        raise ValueError("Invalid or duplicate snapshot ID; refusing to prune")
    owned_ids = set(ids)
    if sum(str(s.get("id")) in owned_ids for s in snapshots) != len(ids):
        raise ValueError("Snapshot ID has ambiguous ownership; refusing to prune")
    # A partial or transferred snapshot cannot displace the last usable backup.
    usable = [s for s in owned if available_in_region(s, region)]
    ordered = sorted(usable, key=creation_time, reverse=True)
    if ordered[0]["name"] != completed_name:
        raise ValueError("Replacement is not the newest usable snapshot; refusing to prune")
    return [str(s["id"]) for s in ordered[keep:]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--droplet-id", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--completed-name", required=True)
    parser.add_argument("--keep", type=int, default=7)
    parser.add_argument("--name-prefix", default="prod-nightly")
    args = parser.parse_args()
    try:
        selected = candidates(
            json.load(sys.stdin),
            args.droplet_id,
            args.completed_name,
            args.keep,
            args.name_prefix,
            region=args.region,
        )
    except (ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Snapshot retention failed closed: {exc}\n")
    if selected:
        print("\n".join(selected))
