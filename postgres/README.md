# Postgres + PgBouncer

Postgres stack in Docker with PgBouncer, intended to be easy to run in a VPS.

## Getting Started (First Install)

Follow these steps to get the database running for the first time:

1. **Configure Environment**:
   ```bash
   cp .env.example .env
   # Ensure pgbouncer/userlist.txt exists as a file to prevent Docker creating it as a folder
   mkdir -p pgbouncer && touch pgbouncer/userlist.txt
   ```
   Edit `.env` and set your `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`.

2. **Start the Stack**:
   ```bash
   docker compose up -d
   ```
   This will initialize the database and create the `pgbouncer.get_auth` secure function.
   The first boot restarts Postgres once while it initializes (longer with the PostGIS image).
   Wait until it is done before the next step:
   ```bash
   until docker compose logs db | grep -q "init process complete" && docker compose exec -T db pg_isready -q; do sleep 3; done
   ```

3. **Synchronize PgBouncer Auth**:
   PgBouncer logs in as `POSTGRES_USER` (the `auth_user`) to look up the other users'
   SCRAM verifiers, so it needs that user's real password:
   ```bash
   sudo bash sync_pgbouncer_auth.sh
   ```
   This script writes `pgbouncer/userlist.txt` with the password from `.env` (mode 600, owned by
   the PgBouncer container user, never printed), restarts PgBouncer and verifies the login.
   Run it again whenever you change `POSTGRES_PASSWORD`.
   `auth_user` and `auth_dbname` in `pgbouncer/pgbouncer.ini` must match `POSTGRES_USER` and
   `POSTGRES_DB`; the script stops if they don't.

   > Storing only the SCRAM verifier there is not enough: PgBouncer can reuse a verifier only for
   > a client that already authenticated with SCRAM, so every user other than `auth_user` fails
   > with `server login failed: wrong password type`.

4. **Verify Connectivity**:
   - Direct: `docker compose exec db psql -U your_user -d your_db`
   - Via PgBouncer: `psql -h 127.0.0.1 -p 5432 -U your_user -d your_db`

## One database per application

This Postgres is shared: every app gets its own database and its own login role,
and cannot open the others' databases (CONNECT is revoked from PUBLIC).

```bash
# Generates the password into ./<name>.db-password (mode 600, never printed)
bash scripts/create_app_db.sh myapp
# Or reuse a password the app already has in its own .env
APP_DB_PASSWORD="$MYAPP_DB_PASSWORD" bash scripts/create_app_db.sh myapp
```

Apps in Docker join the shared network (`POSTGRES_APPS_NETWORK`, default `postgres-apps`)
and connect through PgBouncer:

```yaml
services:
  app:
    environment:
      DATABASE_URL: postgres://myapp:${MYAPP_DB_PASSWORD}@vps-pgbouncer:5432/myapp?sslmode=disable
    networks: [default, postgres-apps]
networks:
  postgres-apps:
    external: true
```

PgBouncer runs in transaction mode: drivers that use unnamed prepared statements
(lib/pq, psycopg, node-postgres) work as is; an app that needs session features
(LISTEN/NOTIFY, advisory locks across statements) uses `vps-postgres:5432` instead.
PgBouncer's host port listens on `127.0.0.1` by default (`PGBOUNCER_BIND`): Docker-published
ports bypass ufw.

## Available Commands

### Backups (one dump per database)

Backups are written to `BACKUP_DIR` (default: `./backups`, i.e. `vps-tools/postgres/backups/`).

- `bash scripts/backup_dbs.sh`
  Creates one `.dump` per database (custom format).
- Optional `.env` vars:
  - `BACKUP_DIR=./backups`
  - `RETENTION_DAYS=14`
  - `BACKUP_EXCLUDE_DBS=postgres` (comma-separated)

### Off-site copies in S3 (daily + monthly)
- `bash scripts/backup_to_s3.sh`
  Runs `backup_dbs.sh` and uploads this run's dumps to
  `s3://$S3_BACKUP_BUCKET/$S3_BACKUP_PREFIX/diario/`, and on day `S3_MONTHLY_DAY` also to `.../mensual/`.
- Retention is a lifecycle rule in the bucket (e.g. `diario/` 7 or 30 days, `mensual/` 365 days).
  The host only needs `s3:PutObject` on its prefix: it cannot read or delete old copies.
- Credentials: an EC2 instance role (set metadata hop limit to 2 so containers reach it) or,
  on hosts without roles (Lightsail), `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` in `.env`.
- Keep few local copies (`RETENTION_DAYS=3`) and skip internal DBs (`BACKUP_EXCLUDE_DBS=postgres,pgdatabase`).
- Cron: `15 3 * * * /path/to/vps-tools/postgres/scripts/backup_to_s3.sh >> /path/to/vps-tools/postgres/backups/s3.log 2>&1`

### Cleanup (delete dumps older than N days)
- `RETENTION_DAYS=30 bash scripts/cleanup_backups.sh`

## Cron examples
- Backup daily:
  - `15 3 * * * cd /path/to/vps-tools/postgres && bash scripts/backup_dbs.sh >> backups/cron.log 2>&1`
- Cleanup daily (older than 30 days):
  - `30 3 * * * cd /path/to/vps-tools/postgres && RETENTION_DAYS=30 bash scripts/cleanup_backups.sh >> backups/cleanup.log 2>&1`

## Notes
- Prefer dumping from `db` (direct Postgres), not through PgBouncer.
- For production: store backups off-host and test restores.