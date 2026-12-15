#!/usr/bin/env bash
set -euo pipefail
case "$1" in
    development) host=dev.pausatf.org ;;
    staging) host=stage.pausatf.org ;;
    *) exit 2 ;;
esac
for _ in {1..6}; do
    result=$(curl --noproxy '*' --silent --show-error --max-time 10 \
        --resolve "$host:80:127.0.0.1" -o /dev/null -w '%{http_code} %{redirect_url}' \
        "http://$host/") || result=000
    case "$result" in
        '200 '|"301 https://$host/"|"302 https://$host/") exit 0 ;;
    esac
    sleep 5
done
echo "Origin failed its HTTP check for $host" >&2
exit 1
