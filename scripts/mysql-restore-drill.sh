#!/usr/bin/env bash
# Exercise a logical backup and a fresh MySQL data directory, without site data.
set -euo pipefail
image=mysql:8.4@sha256:32e5836cf9530d670b55a27114f647c7d6bca27efacb87b47f83b41e7362c378
work=$(mktemp -d)
db="pa-recovery-${work##*.}"
cleanup() {
    docker rm -fv "$db" >/dev/null 2>&1 || true
    rm -f "$work/dump.gz" "$work/checksum"
    rmdir "$work"
}
trap cleanup EXIT
start_mysql() {
    docker run -d --name "$db" --network none -e MYSQL_ALLOW_EMPTY_PASSWORD=yes "$image" >/dev/null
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
docker exec -i "$db" mysql -uroot <<'SQL'
CREATE DATABASE rehearsal CHARACTER SET utf8mb4;
CREATE TABLE rehearsal.wp_options (option_name varchar(100) PRIMARY KEY, option_value text NOT NULL);
INSERT INTO rehearsal.wp_options VALUES ('home','https://example.invalid'),('siteurl','https://example.invalid');
CREATE TABLE rehearsal.wp_posts (ID bigint PRIMARY KEY, post_title text NOT NULL);
INSERT INTO rehearsal.wp_posts VALUES (1,'Pacific'),(2,'Races');
SQL
docker exec "$db" mysqldump -uroot --single-transaction --databases rehearsal | gzip > "$work/dump.gz"
sha256sum "$work/dump.gz" > "$work/checksum"
docker rm -fv "$db" >/dev/null
start_mysql
sha256sum -c "$work/checksum"
gzip -dc "$work/dump.gz" | docker exec -i "$db" mysql -uroot
docker exec "$db" mysql -uroot -Nse 'CHECK TABLE rehearsal.wp_options, rehearsal.wp_posts' |
    awk '$3 != "status" || $4 != "OK" { exit 1 } END { if (NR != 2) exit 1 }'
[[ "$(docker exec "$db" mysql -uroot -Nse 'SELECT GROUP_CONCAT(post_title ORDER BY ID) FROM rehearsal.wp_posts')" == Pacific,Races ]]
[[ "$(docker exec "$db" mysql -uroot -Nse "SELECT COUNT(*) FROM rehearsal.wp_options WHERE option_value='https://example.invalid'")" == 2 ]]
echo 'MySQL restore verified in a fresh data directory.'
