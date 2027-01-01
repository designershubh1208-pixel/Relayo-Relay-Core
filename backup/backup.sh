#!/bin/bash
set -eu
set -o pipefail

: "${BACKUP_S3_BUCKET:?BACKUP_S3_BUCKET must be set}"
: "${BACKUP_AGE_RECIPIENT:?BACKUP_AGE_RECIPIENT must be set}"

backup_file=$(mktemp "${TMPDIR:-/tmp}/postgres-backup.XXXXXX")
trap 'rm -f "$backup_file"' 0
trap 'exit 1' 1 2 15

filename="task_scheduler-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
pg_dump --no-password --format=custom |
  age --recipient "$BACKUP_AGE_RECIPIENT" --output "$backup_file"

object_key="${BACKUP_S3_PREFIX:+${BACKUP_S3_PREFIX%/}/}${filename}"
destination="s3://${BACKUP_S3_BUCKET}/${object_key}"
if [ -n "${BACKUP_S3_ENDPOINT:-}" ]; then
  aws s3 cp --endpoint-url "$BACKUP_S3_ENDPOINT" --only-show-errors "$backup_file" "$destination"
else
  aws s3 cp --only-show-errors "$backup_file" "$destination"
fi

printf 'Uploaded encrypted PostgreSQL backup to %s\n' "$destination"
