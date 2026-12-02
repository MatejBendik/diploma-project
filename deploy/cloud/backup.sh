#!/bin/sh
set -eu
umask 077

directory="${CLOUD_BACKUP_DIR:?Set CLOUD_BACKUP_DIR to a mounted off-VM destination}"
mountpoint -q "$directory"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
temporary=$(mktemp "$directory/.mais-$stamp.XXXXXX")
trap 'rm -f "$temporary"' EXIT HUP INT TERM
pg_dump --dbname="${CLOUD_BACKUP_DATABASE:-mais}" --format=custom --no-owner --no-acl \
    --exclude-table-data=cloud_run_diagnostics --file="$temporary"
pg_restore --list "$temporary" >/dev/null
mv "$temporary" "$directory/mais-$stamp.dump"
