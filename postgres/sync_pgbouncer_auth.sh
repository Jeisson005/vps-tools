#!/usr/bin/env bash
set -euo pipefail

# Writes pgbouncer/userlist.txt for the auth_user (POSTGRES_USER).
#
# PgBouncer logs in to Postgres as auth_user to run auth_query and look up the
# SCRAM verifiers of every other user. That login needs the auth_user's real
# password: a SCRAM verifier only works for clients that already authenticated
# to PgBouncer with SCRAM, so a userlist holding just the verifier makes every
# other user fail with "server login failed: wrong password type".
# The file therefore holds a plaintext password: it is created with mode 600
# and owned by the PgBouncer container user, and its content is never printed.

cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "Error: .env not found (cp .env.example .env and set the credentials)." >&2
  exit 1
fi
set -a; source .env; set +a
: "${POSTGRES_USER:?POSTGRES_USER is not set in .env}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is not set in .env}"
: "${POSTGRES_DB:?POSTGRES_DB is not set in .env}"

# pgbouncer.ini names the auth_user and auth_dbname literally: they must match .env.
INI=pgbouncer/pgbouncer.ini
ini_value() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$INI" | tr -d '[:space:]'; }
if [ "$(ini_value auth_user)" != "$POSTGRES_USER" ] || [ "$(ini_value auth_dbname)" != "$POSTGRES_DB" ]; then
  echo "Error: $INI has auth_user=$(ini_value auth_user) and auth_dbname=$(ini_value auth_dbname)," >&2
  echo "       but .env has POSTGRES_USER=$POSTGRES_USER and POSTGRES_DB=$POSTGRES_DB. Make them match." >&2
  exit 1
fi

# Ensure userlist.txt is a file, not a directory created by a bind mount.
mkdir -p pgbouncer
if [ -d pgbouncer/userlist.txt ]; then
  echo "Warning: pgbouncer/userlist.txt is a directory. Removing it..."
  rm -rf pgbouncer/userlist.txt
fi

echo "Checking that '$POSTGRES_USER' can run pgbouncer.get_auth..."
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At \
  -c "SELECT count(*) FROM pgbouncer.get_auth('$POSTGRES_USER');" >/dev/null || {
  echo "Error: pgbouncer.get_auth is not available. Is the db service running and initialized?" >&2
  exit 1
}

# userlist format: "user" "password" (double quotes inside a value are doubled).
escape() { printf '%s' "$1" | sed 's/"/""/g'; }
umask 077
printf '"%s" "%s"\n' "$(escape "$POSTGRES_USER")" "$(escape "$POSTGRES_PASSWORD")" > pgbouncer/userlist.txt

# The container reads the file through a read-only bind mount; give it to the container user.
PGB_UID="$(docker compose run --rm --no-deps -T --entrypoint id pgbouncer -u 2>/dev/null | tr -dc '0-9' || true)"
if [ -n "$PGB_UID" ] && chown "$PGB_UID" pgbouncer/userlist.txt 2>/dev/null; then
  chmod 600 pgbouncer/userlist.txt
else
  echo "Warning: could not chown pgbouncer/userlist.txt to the container user (run with sudo)." >&2
  echo "         Leaving it readable (644) so PgBouncer can start." >&2
  chmod 644 pgbouncer/userlist.txt
fi
echo "Updated pgbouncer/userlist.txt for '$POSTGRES_USER' (content not shown)."

echo "Restarting PgBouncer to apply changes..."
docker compose restart pgbouncer >/dev/null

echo "Verifying a login through PgBouncer..."
for _ in $(seq 1 10); do
  if docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" pgbouncer \
      psql -h 127.0.0.1 -p 5432 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "SELECT 1" >/dev/null 2>&1; then
    echo "Done! PgBouncer authenticates '$POSTGRES_USER' and can look up other users."
    exit 0
  fi
  sleep 2
done
echo "Error: login through PgBouncer failed; check 'docker compose logs pgbouncer'." >&2
exit 1
