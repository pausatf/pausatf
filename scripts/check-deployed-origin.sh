#!/usr/bin/env bash
set -euo pipefail
case "$1" in
    development) host=dev.pausatf.org ;;
    staging) host=stage.pausatf.org ;;
    *) exit 2 ;;
esac
for _ in {1..6}; do
    result=$(curl --noproxy '*' --silent --show-error --max-time 10 \
        --resolve "$host:443:127.0.0.1" --cacert /etc/ssl/pausatf/fullchain.pem \
        -o /dev/null -w '%{http_code}' "https://$host/") || result=000
    if [[ "$result" == 200 ]]; then
        exit 0
    fi
    sleep 5
done
echo "Origin failed its HTTP check for $host" >&2
exit 1
