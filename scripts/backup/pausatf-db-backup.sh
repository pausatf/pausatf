#!/usr/bin/env bash
# Encrypted offsite backup of the managed production DB and legacy data.
# The age recipient is public; the corresponding private key is kept off-host.
set -euo pipefail

readonly RECIP="${BACKUP_AGE_RECIPIENT:-age1et7k772jfxd6ca5rf8395s72y0aqtdvxqf48rer8s7ssg0r6pshsgev0hw}"
readonly DEST="${BACKUP_DEST:-s3://pausatf/backups/prod}"
readonly KEEP="${BACKUP_KEEP:-14}"
readonly BACKUP_DIR="${BACKUP_DIR:-/var/backups/pausatf}"
readonly LEGACY_DIR="${LEGACY_DIR:-/home/somethingwithproof/pausatf-deployment/legacy-data}"
readonly S3CMD_CONFIG="${S3CMD_CONFIG:-/root/.s3cfg}"

mkdir -p "$BACKUP_DIR"
umask 077
DB_ENV_FILE=$(mktemp /run/pausatf-db-backup-env.XXXXXX)
trap 'rm -f -- "$DB_ENV_FILE"' EXIT

if [[ ! -f "$S3CMD_CONFIG" ]] || [[ -L "$S3CMD_CONFIG" ]] || [[ "$(stat -c '%u:%a' "$S3CMD_CONFIG")" != '0:600' ]]; then
  echo "FAIL: s3cmd credentials/config must be a regular root-owned file with mode 0600: $S3CMD_CONFIG" >&2
  exit 1
fi

if [[ ! -d "$LEGACY_DIR" ]] || [[ -z "$(find "$LEGACY_DIR" -mindepth 1 -print -quit)" ]]; then
  echo "FAIL: legacy data directory is missing or empty: $LEGACY_DIR" >&2
  exit 1
fi

mapfile -t WORDPRESS_CONTAINERS < <(docker ps --filter label=com.docker.compose.project=pausatf-prod --filter label=com.docker.compose.service=wordpress --format '{{.ID}}')
if [[ "${#WORDPRESS_CONTAINERS[@]}" -ne 1 ]]; then
  echo "FAIL: expected one production WordPress container; found ${#WORDPRESS_CONTAINERS[@]}" >&2
  exit 1
fi
readonly WORDPRESS_CONTAINER="${WORDPRESS_CONTAINERS[0]}"
DB_HOST_PORT=$(docker exec "$WORDPRESS_CONTAINER" printenv WORDPRESS_DB_HOST)
DB_NAME=$(docker exec "$WORDPRESS_CONTAINER" printenv WORDPRESS_DB_NAME)
DB_USER=$(docker exec "$WORDPRESS_CONTAINER" printenv WORDPRESS_DB_USER)
DB_PASSWORD=$(docker exec "$WORDPRESS_CONTAINER" printenv WORDPRESS_DB_PASSWORD)
printf 'MYSQL_PWD=%s\n' "$DB_PASSWORD" > "$DB_ENV_FILE"
unset DB_PASSWORD
DB_HOST=${DB_HOST_PORT%%:*}
DB_PORT=${DB_HOST_PORT##*:}
[[ "$DB_PORT" == "$DB_HOST_PORT" ]] && DB_PORT=3306

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
DB_OUT="$BACKUP_DIR/prod-db-$STAMP.sql.gz.age"
LEGACY_OUT="$BACKUP_DIR/prod-legacy-$STAMP.tar.gz.age"

docker run --rm --env-file "$DB_ENV_FILE" mysql:8.4 \
  mysqldump --host="$DB_HOST" --port="$DB_PORT" --user="$DB_USER" \
  --ssl-mode=REQUIRED --single-transaction --quick --set-gtid-purged=OFF \
  --no-tablespaces --databases "$DB_NAME" \
  | gzip -9 | age -r "$RECIP" > "$DB_OUT"

DB_SIZE=$(stat -c%s "$DB_OUT")
[[ "$DB_SIZE" -lt 1024 ]] && { echo "FAIL: DB backup too small ($DB_SIZE bytes)" >&2; exit 1; }

tar -C "$LEGACY_DIR" -czf - . | age -r "$RECIP" > "$LEGACY_OUT"
LEGACY_SIZE=$(stat -c%s "$LEGACY_OUT")
[[ "$LEGACY_SIZE" -lt 1024 ]] && { echo "FAIL: legacy backup too small ($LEGACY_SIZE bytes)" >&2; exit 1; }

s3cmd --config="$S3CMD_CONFIG" put --acl-private "$DB_OUT" "$DEST/prod-db-$STAMP.sql.gz.age" >/dev/null
s3cmd --config="$S3CMD_CONFIG" put --acl-private "$LEGACY_OUT" "$DEST/prod-legacy-$STAMP.tar.gz.age" >/dev/null

# Optional invocation receipt: exact uploaded artifacts, independent of runtime.
if [[ -n "${BACKUP_RECEIPT:-}" ]]; then
  export DB_OUT LEGACY_OUT DEST BACKUP_RECEIPT
  python3 - <<'PY'
import hashlib, json, os
from pathlib import Path
artifacts = {}
for kind, variable in [('database', 'DB_OUT'), ('legacy', 'LEGACY_OUT')]:
    p = Path(os.environ[variable])
    with p.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    artifacts[kind] = {'uri': os.environ['DEST'] + '/' + p.name,
                       'bytes': p.stat().st_size, 'sha256': digest}
Path(os.environ['BACKUP_RECEIPT']).write_text(json.dumps(artifacts))
PY
fi

# Keep the newest three local and BACKUP_KEEP remote copies of each artifact type.
# Filenames are generated from fixed prefixes and UTC timestamps, so whitespace is impossible.
# shellcheck disable=SC2012
ls -1t "$BACKUP_DIR"/prod-db-*.sql.gz.age 2>/dev/null | tail -n +4 | xargs -r rm -f
# shellcheck disable=SC2012
ls -1t "$BACKUP_DIR"/prod-legacy-*.tar.gz.age 2>/dev/null | tail -n +4 | xargs -r rm -f
# Standalone remote retention
if [[ ${BACKUP_PRUNE_REMOTE:-true} == true ]]; then
  if [[ ! $KEEP =~ ^[1-9][0-9]*$ ]]; then
    echo "FAIL: BACKUP_KEEP must be a positive integer" >&2
    exit 1
  fi

  # Do not act on partial output from a failed listing or a missing upload.
  listing=$(s3cmd --config="$S3CMD_CONFIG" ls "$DEST/")
  declare -A database=() legacy=()
  # Keep the full key, including trailing whitespace, until the exact filename check.
  record='^[^[:space:]]+[[:space:]]+[^[:space:]]+[[:space:]]+([1-9][0-9]*)[[:space:]]+(.+)$'
  while IFS= read -r line; do
    [[ $line =~ $record ]] || continue
    bytes=${BASH_REMATCH[1]}
    uri=${BASH_REMATCH[2]}
    [[ $uri == "$DEST/"* ]] || continue
    name=${uri#"$DEST/"}
    if [[ $name =~ ^prod-db-[0-9]{8}T[0-9]{6}Z\.sql\.gz\.age$ ]]; then
      database["$name"]=$bytes
    elif [[ $name =~ ^prod-legacy-[0-9]{8}T[0-9]{6}Z\.tar\.gz\.age$ ]]; then
      legacy["$name"]=$bytes
    fi
  done <<< "$listing"

  # Verify both uploads before pruning either artifact type.
  if [[ ${database["prod-db-$STAMP.sql.gz.age"]:-} != "$DB_SIZE" ||
        ${legacy["prod-legacy-$STAMP.tar.gz.age"]:-} != "$LEGACY_SIZE" ]]; then
    echo "FAIL: remote upload missing or size mismatch" >&2
    exit 1
  fi

  prune_old_objects() {
    local old_objects object
    old_objects=$(printf '%s\n' "$@" | LC_ALL=C sort | head -n "-$KEEP")
    while IFS= read -r object; do
      if [[ -n $object && $object != *"-$STAMP."* ]]; then
        s3cmd --config="$S3CMD_CONFIG" del "$DEST/$object" >/dev/null
      fi
    done <<< "$old_objects"
  }
  prune_old_objects "${!database[@]}"
  prune_old_objects "${!legacy[@]}"
fi

echo "OK $STAMP db_size=$DB_SIZE legacy_size=$LEGACY_SIZE uploaded=$DEST/"
