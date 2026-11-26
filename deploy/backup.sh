#!/usr/bin/env bash
# NADHIR database backup: a consistent SQLite copy, kept 14 days on the server and,
# when BACKUP_BUCKET is set, uploaded to S3 (the bucket deletes copies after 90 days).
# Run nightly by nadhir-backup.timer; run by hand before risky changes:  bash deploy/backup.sh [label]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${BACKUP_DIR:-$HOME/nadhir-backups}"
LABEL="${1:-nightly}"
FILE="$DIR/nadhir-$(date -u +%F)-$LABEL.db"
mkdir -p "$DIR"
sqlite3 "$ROOT/dashboard/backend/nadhir.db" ".backup '$FILE'"
sqlite3 "$FILE" "PRAGMA integrity_check" | grep -qx ok || { echo "backup $FILE failed its integrity check" >&2; exit 1; }
find "$DIR" -name "nadhir-*.db" -mtime +14 -delete
echo "backup: $FILE ($(du -h "$FILE" | cut -f1))"
if [ -n "${BACKUP_BUCKET:-}" ]; then
  # The server's IAM role may only upload to s3://$BACKUP_BUCKET/nadhir/ (no keys on the server).
  aws s3 cp "$FILE" "s3://$BACKUP_BUCKET/nadhir/$(basename "$FILE")" --only-show-errors
  echo "uploaded: s3://$BACKUP_BUCKET/nadhir/$(basename "$FILE")"
fi
