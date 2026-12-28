#!/bin/sh
set -eu
umask 077
if [ ! -w "${DATA_DIR:-/app/data}" ]; then
    echo 'DATA_DIR must be writable by the configured runtime UID/GID. See docs/DEPLOYMENT.md; existing ownership is never changed automatically.' >&2
    exit 1
fi
exec "$@"
