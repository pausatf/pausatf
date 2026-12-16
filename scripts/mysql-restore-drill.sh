#!/usr/bin/env bash
# Rehearse the encrypted database and legacy backups using only synthetic data.
set -euo pipefail
image=mysql:8.4@sha256:32e5836cf9530d670b55a27114f647c7d6bca27efacb87b47f83b41e7362c378
umask 077
work=$(mktemp -d "${TMPDIR:-/tmp}/pausatf-restore.XXXXXXXX")
db=''
cleanup() {
    local result=$?
    if [[ -n $db ]]; then
        docker rm -fv "$db" >/dev/null || result=1
    fi
    rm -f "$work/identity" "$work/checksum" "$work/database.sql.gz.age" \
        "$work/legacy.tar.gz.age" "$work/truncated.age" "$work/legacy/results.bin" || result=1
    if [[ -d $work/legacy ]]; then
        rmdir "$work/legacy" || result=1
    fi
    rmdir "$work" || result=1
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

# Keep the private identity on the drill host and pass only synthetic data to MySQL.
age-keygen -o "$work/identity" 2>&1 | sed '/^Public key: /d'
recipient=$(age-keygen -y "$work/identity")
decrypt() {
    age -d -i "$work/identity" "$1"
}

# Use incompressible bytes so the archive spans more than one age payload chunk.
mkdir "$work/legacy"
dd if=/dev/urandom of="$work/legacy/results.bin" bs=1024 count=96 2>/dev/null
expected=$(sha256sum < "$work/legacy/results.bin")
COPYFILE_DISABLE=1 tar -C "$work/legacy" -czf - . | age -r "$recipient" > "$work/legacy.tar.gz.age"
rm "$work/legacy/results.bin"

start_mysql() {
    db=$(docker run -d --network none -e MYSQL_ALLOW_EMPTY_PASSWORD=yes "$image")
    for _ in {1..100}; do
        if docker exec "$db" mysql -h127.0.0.1 -uroot -e 'SELECT 1' >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    echo "MySQL did not become ready" >&2
    return 1
}
start_mysql
docker exec -i "$db" mysql --default-character-set=utf8mb4 -uroot <<'SQL'
CREATE DATABASE rehearsal CHARACTER SET utf8mb4;
CREATE TABLE rehearsal.wp_options (option_name varchar(100) PRIMARY KEY, option_value text NOT NULL);
INSERT INTO rehearsal.wp_options VALUES ('home','https://example.invalid'),('siteurl','https://example.invalid');
CREATE TABLE rehearsal.wp_posts (ID bigint PRIMARY KEY, post_title text NOT NULL);
INSERT INTO rehearsal.wp_posts VALUES (1,'Pacific'),(2,'Café 🏃');
SQL
docker exec "$db" mysqldump -h127.0.0.1 -uroot \
    --ssl-mode=REQUIRED --single-transaction --quick --set-gtid-purged=OFF \
    --no-tablespaces --databases rehearsal | gzip -9 | age -r "$recipient" > "$work/database.sql.gz.age"
sha256sum "$work/database.sql.gz.age" "$work/legacy.tar.gz.age" > "$work/checksum"
docker rm -fv "$db" >/dev/null
db=''

sha256sum -c "$work/checksum"
decrypt "$work/legacy.tar.gz.age" | tar -C "$work/legacy" -xzf -
[[ $(sha256sum < "$work/legacy/results.bin") == "$expected" ]]

# An incomplete final chunk must fail even if earlier chunks were readable.
size=$(wc -c < "$work/legacy.tar.gz.age")
head -c "$((size - 1))" "$work/legacy.tar.gz.age" > "$work/truncated.age"
if decrypt "$work/truncated.age" >/dev/null 2>&1; then
    echo 'Unexpectedly decrypted a truncated archive' >&2
    exit 1
fi
echo 'Encrypted legacy restore and truncation checks passed.'

start_mysql
schemas=$(docker exec "$db" mysql -uroot -Nse "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='rehearsal'")
[[ $schemas == 0 ]]
decrypt "$work/database.sql.gz.age" | gzip -dc | docker exec -i "$db" mysql -uroot
docker exec "$db" mysql -uroot -Nse 'CHECK TABLE rehearsal.wp_options, rehearsal.wp_posts' |
    awk '$3 != "status" || $4 != "OK" { exit 1 } END { if (NR != 2) exit 1 }'
posts=$(docker exec "$db" mysql --default-character-set=utf8mb4 -uroot -Nse \
    "SELECT GROUP_CONCAT(ID, '=', post_title ORDER BY ID) FROM rehearsal.wp_posts")
[[ $posts == '1=Pacific,2=Café 🏃' ]]
options=$(docker exec "$db" mysql -uroot -Nse \
    "SELECT GROUP_CONCAT(option_name, '=', option_value ORDER BY option_name) FROM rehearsal.wp_options")
[[ $options == 'home=https://example.invalid,siteurl=https://example.invalid' ]]
echo 'MySQL restore verified in a fresh data directory.'
