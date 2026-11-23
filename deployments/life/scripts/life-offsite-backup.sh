#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
exec 9>/run/lock/life-offsite-backup.lock
flock -n 9 || { echo "SKIP_ALREADY_RUNNING"; exit 0; }
export RCLONE_CONFIG=/root/.config/rclone/rclone.conf
ROOT=/root/life-mcp-backups
REPORT=/var/log/life-mcp-offsite
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP="$ROOT/offsite_life_mcp_db_${STAMP}.dump"
RESTORED="$ROOT/offsite_restore_test_${STAMP}.dump"
DBTMP="life_offsite_check_$(date -u +%s)"
REMOTE="life-db-crypt:life_mcp_db/${STAMP}"
mkdir -p "$ROOT" "$REPORT"
chmod 700 "$REPORT"
DBCONTAINER="$(docker ps --format '{{.Names}}' | grep -m1 '^ai-hub_life-mcp-db[.]')"
if [[ -z "$DBCONTAINER" ]]; then echo "ERROR_NO_DB_CONTAINER"; exit 10; fi
cleanup() {
  docker exec "$DBCONTAINER" dropdb --if-exists -U postgres "$DBTMP" >/dev/null 2>&1 || true
  rm -f "$RESTORED"
  if [[ -f "$DUMP" ]]; then rm -f "$DUMP"; fi
}
trap cleanup EXIT
docker exec "$DBCONTAINER" pg_dump -U postgres -d life_mcp_db -Fc > "$DUMP"
test "$(stat -c %s "$DUMP")" -gt 50000
docker exec -i "$DBCONTAINER" pg_restore -l < "$DUMP" >/dev/null
HASH="$(sha256sum "$DUMP" | awk '{print $1}')"
SIZE="$(stat -c %s "$DUMP")"
rclone copyto "$DUMP" "$REMOTE/life_mcp_db.dump" --retries 3 --low-level-retries 5 --transfers 1 --checkers 2 --log-level ERROR
rclone copyto "$REMOTE/life_mcp_db.dump" "$RESTORED" --retries 3 --low-level-retries 5 --log-level ERROR
test "$(sha256sum "$RESTORED" | awk '{print $1}')" = "$HASH"
docker exec "$DBCONTAINER" createdb -U postgres "$DBTMP"
docker exec -i "$DBCONTAINER" pg_restore -U postgres -d "$DBTMP" --exit-on-error < "$RESTORED"
COUNT="$(docker exec "$DBCONTAINER" psql -X -U postgres -d "$DBTMP" -At -c "select count(*) from life.recovery_packages")"
test "$COUNT" -ge 6
printf '%s\n' "timestamp=${STAMP}" "status=VERIFIED_RESTORE" "sha256=${HASH}" "bytes=${SIZE}" "recovery_packages=${COUNT}" "remote=${REMOTE}" > "$REPORT/last-success"
chmod 600 "$REPORT/last-success"
printf 'OFFSITE_BACKUP_VERIFIED timestamp=%s bytes=%s packages=%s\n' "$STAMP" "$SIZE" "$COUNT"
