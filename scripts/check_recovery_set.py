"""Offline preflight for a private, downloaded production recovery set."""
import argparse
import hashlib
import json
from pathlib import Path

ARTIFACTS = {"database", "legacy", "deployment.tar.gz.age", "host-config.tar.gz.age", "media-inventory.json"}


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    artifacts = manifest["artifacts"]
    if set(artifacts) != ARTIFACTS or not manifest["images"]:
        raise ValueError("Incomplete recovery set")
    for name in ARTIFACTS:
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing local backup artifact {name}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if path.stat().st_size != artifacts[name]["bytes"] or digest != artifacts[name]["sha256"]:
            raise ValueError(f"Integrity check failed for {name}")
    media = json.loads((folder / "media-inventory.json").read_bytes())
    entries = media["inventory"]
    if not entries or len(entries) != media["objects"]:
        raise ValueError("Incomplete uploads inventory")
    if not all(isinstance(v.get("destination_version"), str) and
               v["destination_version"].strip() not in ("", "null") for v in entries.values()):
        raise ValueError("Missing independent uploads version")
    return len(entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    count = verify(parser.parse_args().folder)
    print(f"Verified artifact hashes and {count} media references. Image and media restore still required.")
