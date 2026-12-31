#!/usr/bin/env bash
# Private socket, no TCP listeners. Requires PostgreSQL binaries and a non-root user.
set -euo pipefail
if ! command -v initdb >/dev/null; then
    export PATH="$(pg_config --bindir):$PATH"
fi
directory=$(mktemp -d)
initdb -D "$directory/data" -A trust --locale=C -E UTF8 >/dev/null
pg_ctl -D "$directory/data" -o "-k $directory -h ''" -l "$directory/log" start
trap 'pg_ctl -D "$directory/data" stop' EXIT
export PM_TEST_DSN="host=$directory dbname=postgres user=$(id -un)"
python -m pytest cloud -q
