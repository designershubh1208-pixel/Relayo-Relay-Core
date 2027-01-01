#!/bin/sh
set -eu

interval=${BACKUP_INTERVAL_SECONDS:-86400}
case "$interval" in
  ''|*[!0-9]*|0)
    echo "BACKUP_INTERVAL_SECONDS must be a positive integer" >&2
    exit 1
    ;;
esac

trap 'exit 0' 1 2 15
while :; do
  started=$(date +%s)
  if ! /usr/local/bin/backup.sh; then
    echo "PostgreSQL backup failed; the next attempt will run after the configured interval" >&2
  fi

  elapsed=$(($(date +%s) - started))
  wait_seconds=$((interval - elapsed))
  if [ "$wait_seconds" -lt 1 ]; then
    wait_seconds=1
  fi
  sleep "$wait_seconds" &
  wait "$!" || :
done
