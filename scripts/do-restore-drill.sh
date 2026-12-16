#!/usr/bin/env bash
# Never boot a production snapshot. Use a blank host with no access to site secrets.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} != --create-disposable || $# != 1 ]]; then
    echo "Use --create-disposable to run one billable drill" >&2
    exit 2
fi
region=nyc1
size=s-1vcpu-2gb
doctl compute size list -o json | jq -e --arg size "$size" --arg region "$region" '
    any(.[]; .slug == $size and .available and (.regions | index($region)) != null
        and (.price_hourly | type == "number") and .price_hourly <= 0.05)' >/dev/null
work=$(mktemp -d)
name="pausatf-drill-$(openssl rand -hex 10)"
tags=()
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    [[ "$GITHUB_RUN_ID" =~ ^[0-9]+$ && "$GITHUB_RUN_ATTEMPT" =~ ^[0-9]+$ ]]
    name="pausatf-drill-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
    tags=(--tag-name pausatf-recovery-drill)
fi
echo "Drill resource name is $name"
key_id=''
droplet_id=''
cleanup() {
    local code=$? kind id found misses
    trap - EXIT
    set +e
    for kind in droplet ssh-key; do
        if [[ "$kind" == droplet ]]; then id="$droplet_id"; else id="$key_id"; fi
        misses=0
        if [[ "$id" =~ ^[0-9]+$ ]]; then
            doctl compute "$kind" delete "$id" --force
        fi
        for _ in {1..6}; do
            if found=$(doctl compute "$kind" list -o json | jq -er --arg name "$name" '
                [.[] | select(.name == $name)] |
                if length == 0 then "absent" elif length == 1 then .[0].id else error("ambiguous name") end'); then
                if [[ "$found" == absent ]]; then
                    misses=$((misses + 1))
                    if [[ "$misses" -ge 3 ]]; then break; fi
                    sleep 5
                    continue
                fi
                misses=0
                if [[ "$id" =~ ^[0-9]+$ && "$found" == "$id" ]]; then
                    doctl compute "$kind" delete "$found" --force
                fi
            fi
            sleep 5
        done
        if [[ "$misses" -lt 3 ]]; then
            echo "::error::Verify cleanup of $kind $name immediately"
            code=1
        else
            echo "Confirmed $kind $name absent"
        fi
    done
    rm -f "$work/key" "$work/key.pub" "$work/hosts" "$work/hosts.old"
    rmdir "$work"
    exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
ssh-keygen -q -t ed25519 -N '' -C "$name" -f "$work/key"
key_id=$(doctl compute ssh-key import "$name" --public-key-file "$work/key.pub" --format ID --no-header)
[[ "$key_id" =~ ^[0-9]+$ ]]
droplet_id=$(doctl compute droplet create "$name" --region "$region" --size "$size" \
    "${tags[@]}" --image ubuntu-24-04-x64 --ssh-keys "$key_id" --format ID --no-header)
[[ "$droplet_id" =~ ^[0-9]+$ ]]
echo "Created temporary Droplet $droplet_id and SSH key $key_id"
for _ in {1..60}; do
    ip=$(doctl compute droplet get "$droplet_id" -o json | jq -r --arg name "$name" '
        .[] | select(.name == $name and .status == "active") | .networks.v4[] | select(.type=="public") | .ip_address')
    if [[ "$ip" =~ ^[0-9.]+$ ]]; then break; fi
    sleep 3
done
[[ "$ip" =~ ^[0-9.]+$ ]]
# Only the generated key and a public synthetic fixture cross this connection.
remote=(ssh -F /dev/null -o BatchMode=yes -o ForwardAgent=no -o IdentitiesOnly=yes
    -o ConnectTimeout=5 -o ServerAliveInterval=10 -o ServerAliveCountMax=3
    -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$work/hosts" -i "$work/key" "root@$ip")
for _ in {1..30}; do
    if "${remote[@]}" true 2>/dev/null; then break; fi
    sleep 3
done
"${remote[@]}" 'timeout 600 bash -se' <<'BOOT'
cloud-init status --wait
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
apt-get -qq install -y docker.io age >/dev/null
systemctl start docker
BOOT
"${remote[@]}" 'timeout 600 bash -se' < mysql-restore-drill.sh
