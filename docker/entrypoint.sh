#!/bin/sh
# Run Fintrack as an unprivileged user matching the NAS volume owner.
# PUID/PGID follow the linuxserver.io convention Synology users know.
set -e

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

if [ "$(id -u)" = "0" ]; then
    if ! getent group fintrack >/dev/null 2>&1; then
        groupadd -o -g "$PGID" fintrack
    fi
    if ! id fintrack >/dev/null 2>&1; then
        useradd -o -u "$PUID" -g "$PGID" -M -d /data -s /usr/sbin/nologin fintrack
    fi

    mkdir -p /data/overrides
    # Seed the documented override example on first run so it is easy to find.
    if [ ! -e /data/overrides/holdings.example.json ]; then
        cp /app/holdings.example.json /data/overrides/holdings.example.json || true
    fi
    # Seed a live overrides file too (starter geographic weights for WEBN/SPYI)
    # so geographic charts work out of the box. Users edit this file directly;
    # an existing file is never touched.
    if [ ! -e /data/overrides/holdings.json ]; then
        cp /app/holdings.example.json /data/overrides/holdings.json || true
    fi
    chown -R "$PUID:$PGID" /data

    exec gosu fintrack "$@"
fi

exec "$@"
