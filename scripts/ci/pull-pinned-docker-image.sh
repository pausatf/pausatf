#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || -z $1 ]]; then
  printf 'Usage: %s IMAGE\n' "$0" >&2
  exit 2
fi

image=$1
max_attempts=4

for ((attempt = 1; attempt <= max_attempts; attempt++)); do
  if output=$(docker pull --quiet "$image" 2>&1); then
    printf '%s\n' "$output"
    exit 0
  else
    result=$?
    printf '%s\n' "$output" >&2
  fi

  if [[ $output != *toomanyrequests* && $output != *"Rate exceeded"* ]]; then
    exit "$result"
  fi

  if (( attempt == max_attempts )); then
    printf 'Docker registry rate limit persisted after %d attempts.\n' "$max_attempts" >&2
    exit "$result"
  fi

  delay=$((attempt * 20))
  printf 'Docker registry rate limited pull; retrying in %d seconds (%d/%d).\n' \
    "$delay" "$attempt" "$max_attempts" >&2
  sleep "$delay"
done
