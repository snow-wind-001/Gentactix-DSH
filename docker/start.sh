#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
docker info >/dev/null
docker compose up -d --pull missing
for attempt in $(seq 1 90); do
 if docker compose exec -T gentactix python /app/docker/healthcheck.py >/dev/null 2>&1; then
  if ! binding=$(docker compose port gentactix 8080) ||
     ! [[ "$binding" =~ ^[^[:space:]]+:([1-9][0-9]{0,4})$ ]] || (( BASH_REMATCH[1] > 65535 )); then
   printf 'Could not determine the published GenTactix port. Check docker compose port gentactix 8080.\n' >&2
   exit 1
  fi
  url="http://localhost:${BASH_REMATCH[1]}"
  if command -v xdg-open >/dev/null; then xdg-open "$url" >/dev/null 2>&1 & fi
  printf 'GenTactix: %s\n' "$url"
  exit 0
 fi
 sleep 2
done
docker compose logs --tail=80
exit 1
