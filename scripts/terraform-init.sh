#!/usr/bin/env bash
# Retry only transient initialization failures. Leave plan and apply untouched.
set -euo pipefail
for delay in 5 15 0; do
  if output=$(terraform init -input=false -no-color 2>&1); then
    printf '%s\n' "$output"
    exit 0
  fi
  if [[ $delay == 0 ]] || ! grep -Eiq 'timed out|timeout exceeded|context deadline exceeded|connection reset|temporary failure|503 Service Unavailable' <<< "$output"; then
    printf '%s\n' "$output" >&2
    exit 1
  fi
  echo "::warning::Terraform initialization temporarily unavailable. Retrying in ${delay}s."
  sleep "$delay"
done
