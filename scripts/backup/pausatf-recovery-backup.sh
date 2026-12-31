#!/usr/bin/env bash
# Supplements the existing encrypted DB/legacy backup with code and configuration.
set -euo pipefail
umask 077
exec 9>/run/lock/pausatf-recovery-backup.lock
flock -n 9 || exit 1
readonly ROOT=/home/somethingwithproof/pausatf-deployment
readonly RECIPIENTS=/etc/pausatf-backup-recipients.txt
KEYSET=$(sha256sum "$RECIPIENTS" | cut -c1-16)
readonly DEST=s3://pausatf/backups/recovery
readonly STATE=/var/lib/pausatf-ops
mkdir -p "$STATE"
install -d -o root -g root -m 0700 /var/backups/pausatf
work=$(mktemp -d /var/backups/pausatf/recovery.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
# Scoped Spaces keys can list and read objects but not their ACL or the bucket
# policy. `s3cmd info` asks for both and exits 77 for an object that exists.
# An empty successful prefix listing means a cache miss. A failed listing
# (even after partial output) must abort the backup instead of replacing an image.
remote_bytes() {
  local listing line bytes=""
  local record='^[^[:space:]]+[[:space:]]+[^[:space:]]+[[:space:]]+([^[:space:]]+)[[:space:]]+(.+)$'
  listing=$(s3cmd ls "$1") || return 1
  while IFS= read -r line; do
    [[ $line =~ $record && ${BASH_REMATCH[2]} == "$1" ]] || continue
    [[ -z $bytes ]] || return 1
    bytes=${BASH_REMATCH[1]}
    [[ $bytes =~ ^[1-9][0-9]*$ ]] || return 1
  done <<< "$listing"
  printf '%s' "$bytes"
}

verify_size() {
  local actual
  actual=$(remote_bytes "$1") || return 1
  if [[ -z $actual || $actual != "$2" ]]; then
    echo "FAIL: missing recovery object or size mismatch: ${1##*/}" >&2
    return 1
  fi
}

upload_checked() {
  local bytes
  bytes=$(stat -c%s "$1")
  [[ $bytes != 0 ]]
  s3cmd put --acl-private "$1" "$2" >/dev/null
  verify_size "$2" "$bytes"
}

# Recovery sets and their database objects share the 45-day Spaces lifecycle.
# Count-based pruning could delete objects still referenced by retained sets.
BACKUP_PRUNE_REMOTE=false BACKUP_RECEIPT="$work/database-receipt.json" /usr/local/sbin/pausatf-db-backup.sh
# The media backup is installed out of band and is not tracked in this repository.
# Check after the database backup so that one still runs without it.
missing=()
for required in /usr/local/sbin/pausatf-media-backup \
  /etc/systemd/system/pausatf-media-backup.service \
  /etc/systemd/system/pausatf-media-backup.timer \
  /var/lib/pausatf-ops/media-backup-success.json; do
  [[ -f $required ]] || missing+=("$required")
done
if (( ${#missing[@]} )); then
  echo "FAIL: media backup files are missing: ${missing[*]}" >&2
  exit 1
fi
stamp=$(date -u +%Y%m%dT%H%M%SZ)
install -m 600 /var/lib/pausatf-ops/media-backup-success.json "$work/media-inventory.json"
python3 - "$work/media-inventory.json" <<'PY'
import json
import sys
import time

with open(sys.argv[1], "rb") as source:
    media = json.load(source)
completed = media.get("completed_at") if isinstance(media, dict) else None
now = time.time()
if type(completed) not in (int, float) or not now - 108000 <= completed <= now:
    raise SystemExit("Media backup is stale or has an invalid completion time")
entries = media.get("inventory")
count = media.get("objects")
if not isinstance(entries, dict) or not entries or type(count) is not int or count != len(entries):
    raise SystemExit("Incomplete uploads inventory")
for name, entry in entries.items():
    version = entry.get("destination_version") if isinstance(entry, dict) else None
    if not name.strip() or not isinstance(version, str) or version.strip() in ("", "null"):
        raise SystemExit("Missing independent uploads version")
PY
# Uploads are in versioned Spaces, not this archive. Do not traverse their FUSE mount.
mkdir "$work/deployment"
rsync -a --exclude='/wp-content/uploads' --exclude='/logs' --exclude='/legacy-data' \
  --exclude='/.git' --exclude='/wp-content/cache' "$ROOT/" "$work/deployment/"
tar -C "$work/deployment" -czf - . | age -R "$RECIPIENTS" > "$work/deployment.tar.gz.age"
# Credentials remain encrypted and private in object storage.
tar -C / -czf - etc/ssl/pausatf etc/pausatf etc/apparmor.d/pausatf-wordpress \
  etc/docker/daemon.json etc/cron.d/pausatf-wpcron \
  etc/systemd/system/pausatf-db-backup.service etc/systemd/system/pausatf-db-backup.timer etc/systemd/system/pausatf-db-backup.service.d \
  usr/local/sbin/pausatf-db-backup.sh usr/local/sbin/pausatf-recovery-backup \
  usr/local/sbin/pausatf-media-backup etc/systemd/system/pausatf-media-backup.service etc/systemd/system/pausatf-media-backup.timer \
  var/lib/docker/volumes/pausatf_prod_wordpress_core/_data/wp-config.php \
  root/.s3cfg | age -R "$RECIPIENTS" > "$work/host-config.tar.gz.age"
for container in pausatf-wordpress pausatf-mail; do
  image=$(docker inspect --format '{{.Image}}' "$container")
  if [[ ! $image =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "FAIL: invalid image ID for $container" >&2
    exit 1
  fi
  filename="image-${image#sha256:}.tar.gz.age"
  cached_bytes=$(remote_bytes "$DEST/images/$KEYSET/$filename")
  if [[ -z $cached_bytes ]]; then
    docker image save "$image" | gzip -1 | age -R "$RECIPIENTS" > "$work/$filename"
    upload_checked "$work/$filename" "$DEST/images/$KEYSET/$filename"
    rm -f -- "$work/$filename"
  fi
  printf '%s %s %s\n' "$container" "$image" "$DEST/images/$KEYSET/$filename" >> "$work/images.txt"
done
for artifact in deployment.tar.gz.age host-config.tar.gz.age media-inventory.json; do
  upload_checked "$work/$artifact" "$DEST/sets/$stamp/$artifact"
done
export stamp DEST STATE work
python3 - <<'PY'
import hashlib, json, os, re, time
from pathlib import Path
artifacts=json.loads((Path(os.environ['work'])/'database-receipt.json').read_text())
if not isinstance(artifacts, dict) or set(artifacts) != {'database', 'legacy'}:
    raise SystemExit('Database backup did not provide both invocation artifacts')

# Reject receipts that would fail offline preflight before publishing a recovery point.
for artifact in artifacts.values():
    if not isinstance(artifact, dict):
        raise SystemExit('Invalid database artifact receipt')
    uri, size, digest = artifact.get('uri'), artifact.get('bytes'), artifact.get('sha256')
    if (not isinstance(uri, str) or any(c in uri for c in '\r\n\t')
            or type(size) is not int or size <= 0
            or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)):
        raise SystemExit('Invalid database artifact receipt')

# Match the database invocation, not the later recovery set timestamp.
db = re.fullmatch(r'(s3://[^/\s]+(?:/.*)?)/prod-db-([0-9]{8}T[0-9]{6}Z)\.sql\.gz\.age',
                  artifacts['database']['uri'])
if not db or artifacts['legacy']['uri'] != f'{db[1]}/prod-legacy-{db[2]}.tar.gz.age':
    raise SystemExit('Inconsistent database and legacy receipts')

with (Path(os.environ['work']) / 'database-sizes').open('w') as sizes:
    for artifact in artifacts.values():
        print(artifact['bytes'], artifact['uri'], sep='\t', file=sizes)
for name in ['deployment.tar.gz.age','host-config.tar.gz.age','media-inventory.json']:
    p=Path(os.environ['work'])/name
    artifacts[name]={'uri':os.environ['DEST']+'/sets/'+os.environ['stamp']+'/'+name,'bytes':p.stat().st_size,'sha256':hashlib.file_digest(p.open('rb'),'sha256').hexdigest()}
manifest={'completed_at':time.time(),'artifacts':artifacts,'images':(Path(os.environ['work'])/'images.txt').read_text().splitlines(),'uploads':'s3://pausatf-static/uploads/','uploads_recovery':'Independent private copy with exact version IDs in media-inventory.json; noncurrent versions retained 60 days.','uploads_backup':'s3://pausatf/backups/uploads/'}
(Path(os.environ['work'])/'manifest.json').write_text(json.dumps(manifest,indent=2))
PY
while IFS=$'\t' read -r bytes uri; do
  verify_size "$uri" "$bytes"
done < "$work/database-sizes"
upload_checked "$work/manifest.json" "$DEST/sets/$stamp/manifest.json"
# Publish freshness only after every artifact and the manifest reached offsite storage.
install -m 600 "$work/manifest.json" "$STATE/backup-success.json.tmp"
mv "$STATE/backup-success.json.tmp" "$STATE/backup-success.json"
echo "Complete recovery backup uploaded: $stamp"
