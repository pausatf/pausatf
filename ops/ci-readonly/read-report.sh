#!/usr/bin/env bash
# Read one report with the constrained CI key on a GitHub Linux runner.
set -euo pipefail
case "${1:-}" in
  wp-versions|editor-monitor) ;;
  *) echo "Unknown production report" >&2; exit 2 ;;
esac
: "${PROD_CI_SSH_KEY:?}" "${PROD_HOST:?}" "${PROD_SSH_KNOWN_HOSTS:?}"
: "${TUNNEL_SERVICE_TOKEN_ID:?}" "${TUNNEL_SERVICE_TOKEN_SECRET:?}"
umask 077
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
version=2026.10.7
checksum=1f99fb518b83dec2ba8d870a7cc991d82a77e6196295a3d2754ba17ab9f91872
curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 -o "$dir/cloudflared" \
  "https://github.com/cloudflare/cloudflared/releases/download/$version/cloudflared-linux-amd64"
echo "$checksum  $dir/cloudflared" | sha256sum --check --status
chmod 0700 "$dir/cloudflared"
printf '%s\n' "$PROD_CI_SSH_KEY" > "$dir/key"
printf '%s\n' "$PROD_SSH_KNOWN_HOSTS" > "$dir/known_hosts"
ssh -o BatchMode=yes -o ConnectTimeout=30 -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o "UserKnownHostsFile=$dir/known_hosts" -o "ProxyCommand=$dir/cloudflared access ssh --hostname %h" \
  -i "$dir/key" "github-deploy@$PROD_HOST" "$1"
