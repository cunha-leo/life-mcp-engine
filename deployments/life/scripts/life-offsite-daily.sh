#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
/usr/local/sbin/life-offsite-backup
STAMP="$(sed -n 's/^timestamp=//p' /var/log/life-mcp-offsite/last-success)"
[[ "$STAMP" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || exit 21
PACKDIR=/root/life-mcp-backups/offsite-packages
CRYPTDIR=/root/life-mcp-backups/encrypted-local
mkdir -p "$PACKDIR"
chmod 700 "$PACKDIR"
REL="$(find "$CRYPTDIR" -type f -printf '%T@ %P\n' | sort -rn | head -1 | cut -d' ' -f2-)"
test -n "$REL" && test -f "$CRYPTDIR/$REL"
DEST="$PACKDIR/LIFE-DB-ENCRYPTED-$STAMP.tar"
tar -cf "$DEST" -C "$CRYPTDIR" "$REL"
sha256sum "$DEST" | awk '{print $1}' > "$DEST.sha256"
chmod 600 "$DEST" "$DEST.sha256"
test "$(tar -tf "$DEST" | wc -l)" -eq 1
printf 'OFFSITE_PACKAGE_READY name=%s bytes=%s\n' "$(basename "$DEST")" "$(stat -c %s "$DEST")"
