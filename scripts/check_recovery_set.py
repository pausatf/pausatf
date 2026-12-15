"""Offline preflight for a private, downloaded production recovery set."""
import argparse
import hashlib
import json
import re
from pathlib import Path

SET_FILES = {"deployment.tar.gz.age", "host-config.tar.gz.age", "media-inventory.json"}
ARTIFACTS = {"database", "legacy"} | SET_FILES
DATABASE_URI = re.compile(r"(s3://[^/\s]+(?:/.*)?)/prod-db-([0-9]{8}T[0-9]{6}Z)\.sql\.gz\.age")
SET_URI = re.compile(r"(s3://pausatf/backups/recovery/sets/[0-9]{8}T[0-9]{6}Z)/media-inventory\.json")


# The backup wrapper stores both images under the same age recipient keyset.
IMAGE_REFERENCE = re.compile(
    r"(pausatf-wordpress|pausatf-mail) sha256:(?P<digest>[0-9a-f]{64}) "
    r"s3://pausatf/backups/recovery/images/(?P<keyset>[0-9a-f]{16})/"
    r"image-(?P=digest)\.tar\.gz\.age"
)


def verify_images(images):
    if not isinstance(images, list) or len(images) != 2:
        raise ValueError("Expected two recovery image references")
    containers = set()
    keysets = set()
    for entry in images:
        match = IMAGE_REFERENCE.fullmatch(entry) if isinstance(entry, str) else None
        if not match:
            raise ValueError("Invalid recovery image reference")
        containers.add(match[1])
        keysets.add(match["keyset"])
    if len(containers) != 2 or len(keysets) != 1:
        raise ValueError("Inconsistent recovery image references")


def verify_receipts(artifacts):
    if not isinstance(artifacts, dict) or set(artifacts) != ARTIFACTS:
        raise ValueError("Incomplete recovery set")
    for name, receipt in artifacts.items():
        if (not isinstance(receipt, dict) or not isinstance(receipt.get("uri"), str)
                or type(receipt.get("bytes")) is not int or not isinstance(receipt.get("sha256"), str)):
            raise ValueError(f"Invalid receipt for {name}")

    # The DB job can finish minutes before the wrapper chooses the set timestamp.
    db = DATABASE_URI.fullmatch(artifacts["database"]["uri"])
    if not db or artifacts["legacy"]["uri"] != f"{db[1]}/prod-legacy-{db[2]}.tar.gz.age":
        raise ValueError("Inconsistent database and legacy receipts")
    group = SET_URI.fullmatch(artifacts["media-inventory.json"]["uri"])
    if not group or any(artifacts[name]["uri"] != f"{group[1]}/{name}" for name in SET_FILES):
        raise ValueError("Inconsistent recovery set receipts")


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if not isinstance(manifest, dict):
        raise ValueError("Invalid recovery manifest")
    artifacts = manifest.get("artifacts")
    verify_receipts(artifacts)
    verify_images(manifest.get("images"))
    for name in ARTIFACTS:
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing local backup artifact {name}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if path.stat().st_size != artifacts[name]["bytes"] or digest != artifacts[name]["sha256"]:
            raise ValueError(f"Integrity check failed for {name}")
    media = json.loads((folder / "media-inventory.json").read_bytes())
    if not isinstance(media, dict):
        raise ValueError("Invalid uploads inventory")
    entries = media.get("inventory")
    count = media.get("objects")
    if not isinstance(entries, dict) or not entries or type(count) is not int or count != len(entries):
        raise ValueError("Incomplete uploads inventory")
    for name, entry in entries.items():
        version = entry.get("destination_version") if isinstance(entry, dict) else None
        if not name.strip() or not isinstance(version, str) or version.strip() in ("", "null"):
            raise ValueError("Missing independent uploads version")
    return len(entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    count = verify(parser.parse_args().folder)
    print(f"Verified artifact hashes and {count} media references. Image and media restore still required.")
