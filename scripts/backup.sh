#!/bin/sh
# Runs in the "backup" compose service: one pg_dump a day into ./backups, keeping the newest
# $BACKUP_KEEP. Connection settings come from PGHOST/PGUSER/PGPASSWORD/PGDATABASE.
set -eu
KEEP="${BACKUP_KEEP:-14}"
DIR=/backups

until pg_isready -q; do sleep 5; done
while true; do
  today="$DIR/english_tutor_$(date +%F).dump"
  if [ ! -s "$today" ]; then
    if pg_dump --format=custom --file="$today.tmp" && mv "$today.tmp" "$today"; then
      echo "backup: $(basename "$today") $(du -h "$today" | cut -f1)"
    else
      rm -f "$today.tmp"
      echo "backup: pg_dump failed, retrying in 1 h" >&2
    fi
    # keep the newest $KEEP dumps
    ls -1t "$DIR"/english_tutor_*.dump 2>/dev/null | tail -n "+$((KEEP + 1))" | while read -r old; do
      rm -f "$old"
    done
  fi
  sleep 3600
done
