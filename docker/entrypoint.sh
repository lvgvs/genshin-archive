#!/bin/sh
# Starts as root only long enough to make /data writable, then drops to PUID:PGID.
set -e
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DATA_DIR"
  if [ "$(stat -c %u "$DATA_DIR")" != "$PUID" ]; then
    chown -R "$PUID:$PGID" "$DATA_DIR"
  fi
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups genshin-archive "$@"
fi
exec genshin-archive "$@"
