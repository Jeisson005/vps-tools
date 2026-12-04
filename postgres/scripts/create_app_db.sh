#!/usr/bin/env bash
# ==============================================================================
# create_app_db.sh - One database + one login role per application
#
# Usage: APP_DB_PASSWORD=<password> bash scripts/create_app_db.sh <name>
#        bash scripts/create_app_db.sh <name>      # generates a password
#
# Creates role <name> (LOGIN, no superuser) and database <name> owned by it,
# and revokes CONNECT from PUBLIC so other apps' roles cannot open it.
# Idempotent: re-running keeps the data and only resets the password.
# A generated password is written to ./<name>.db-password (mode 600, gitignored
# by *.db-password) and never printed; move it to Passbolt or the app's .env.
#
# The app then connects with (from a container on the apps network):
#   postgres://<name>:<password>@vps-pgbouncer:5432/<name>?sslmode=disable
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="${1:?usage: create_app_db.sh <name>}"
[[ "$NAME" =~ ^[a-z][a-z0-9_]{1,40}$ ]] || { echo "Error: name must match ^[a-z][a-z0-9_]{1,40}$" >&2; exit 1; }
[[ -f .env ]] || { echo "Error: .env not found" >&2; exit 1; }
set -a; . ./.env; set +a
case "$NAME" in postgres|template0|template1|"${POSTGRES_DB}"|"${POSTGRES_USER}"|pgbouncer)
  echo "Error: '$NAME' is reserved" >&2; exit 1;; esac

PASSWORD="${APP_DB_PASSWORD:-}"
if [[ -z "$PASSWORD" ]]; then
  PASSWORD="$(openssl rand -hex 24)"
  umask 077
  printf '%s\n' "$PASSWORD" > "./${NAME}.db-password"
  echo "[+] Generated password saved to $(pwd)/${NAME}.db-password (not printed)"
fi

# Values go in as psql variables (:'pw'), so they are quoted by psql itself.
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v app="$NAME" -v pw="$PASSWORD" -v admindb="$POSTGRES_DB" -q <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'app')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'app', :'pw') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'app', :'app')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'app') \gexec
SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', :'app') \gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO %I', :'app', :'app') \gexec
-- The admin databases are not for apps either (superusers keep access).
SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', :'admindb') \gexec
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;
SQL
echo "[+] Database '$NAME' ready (role '$NAME'). Host: vps-pgbouncer:5432 on network ${POSTGRES_APPS_NETWORK:-postgres-apps}"
