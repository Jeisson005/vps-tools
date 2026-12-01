# 📦 Automated VPS Backup to Google Drive

Encrypted, deduplicated, incremental backups of the VPS with **restic**, stored in **Google Drive** through **Rclone**, with consistent dumps of every running Docker database and a daily/weekly/monthly retention policy.

> The previous full-archive GPG backup (`scripts/backup.sh`) is kept as **legacy** (see the end of this file). The daily job is `scripts/restic_backup.sh`.

---

## 🎯 Key Features

1. **Home & config backup:** `$HOME` (projects, configs, `.env` files, SSH keys). Heavy caches, `node_modules/`, virtualenvs, `.git/` and rotated logs are skipped (`config/exclude.list`, shared with the legacy script).
2. **Database dumps detected by image, not by name** (`scripts/db_dumps.sh`):
   * MySQL / MariaDB / Percona → `mariadb-dump`/`mysqldump --all-databases --single-transaction`
   * PostgreSQL / PostGIS / pgvector → `pg_dumpall`
   * MongoDB → `mongodump --archive --gzip`
   * Redis / Valkey → `redis-cli --rdb`
   * Credentials come from each container's own environment (`MYSQL_ROOT_PASSWORD`, `POSTGRES_USER`, …); nothing is stored here.
   * Every dump is validated (gzip + end-of-dump marker). A failed dump sends a Telegram alert even if the file backup succeeded.
3. **Incremental + deduplicated:** only changed chunks are uploaded each night; every snapshot is still a full point-in-time view.
4. **Encrypted end to end:** the restic repository is encrypted with `BACKUP_ENCRYPTION_KEY` (or `RESTIC_PASSWORD`). **Keep that key in your password manager** — without it nothing can be restored.
5. **Retention:** 7 daily, 4 weekly, 12 monthly snapshots. On Sundays: `prune` + `check --read-data-subset=2%` (rotating integrity verification).

---

## 🚀 Quick Setup

```bash
./scripts/setup_rclone.sh          # once: link Google Drive as remote "gdrive"
./scripts/install_restic.sh        # restic + jq
cp .env.example .env && chmod 600 .env && nano .env   # BACKUP_ENCRYPTION_KEY, RCLONE_REMOTE, Telegram
./scripts/restic_backup.sh manual  # first run: initialises the repo and uploads everything
```

Repository location: `rclone:gdrive:vps-tools-restic` (override with `RESTIC_REPOSITORY`).

---

## 💻 Usage

Load the environment once per shell to use restic directly:

```bash
cd ~/vps-tools/backup
set -a; source <(grep -vE '^(UID|EUID|PPID)=' .env); set +a
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-rclone:gdrive:vps-tools-restic}"
export RESTIC_PASSWORD="${RESTIC_PASSWORD:-$BACKUP_ENCRYPTION_KEY}"
alias r='restic -o rclone.args="serve restic --stdio --drive-use-trash=false --tpslimit 8"'
```

| Task | Command |
|---|---|
| List snapshots | `r snapshots` |
| Browse a snapshot | `r ls latest /home/jeisson/projects` |
| Restore one file/folder | `r restore latest --target /tmp/restore --include /home/jeisson/vps-tools/nginx/.env` |
| Restore a DB dump | `r restore latest --target /tmp/restore --include /var/tmp/vps-backups/db_dumps` |
| Mount all snapshots (FUSE) | `mkdir /tmp/rmnt && r mount /tmp/rmnt` |
| Full integrity check | `r check --read-data` (downloads everything; slow) |

Restoring a MySQL/MariaDB dump: `zcat mysql_<container>.sql.gz | docker exec -i <container> sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot'`.
PostgreSQL: `zcat pg_<container>.sql.gz | docker exec -i <container> psql -U postgres`.

---

## ⏰ Cron Scheduling

```cron
30 3 * * * /path/to/vps-tools/backup/scripts/restic_backup.sh >> /path/to/vps-tools/cron/logs/backup_$(date +\%Y\%m).log 2>&1
```

---

## 🗄️ Legacy: full GPG archives (`scripts/backup.sh`)

The original script builds a full `tar.gz` of `$HOME` every night, encrypts it with GPG AES-256 and uploads it to `vps-tools-backups/{daily,monthly,manual}/`. It is no longer scheduled. Existing archives can still be listed, tested and restored:

```bash
./scripts/restore.sh list
./scripts/restore.sh test backup_daily_20260830_030000.tar.gz.gpg
./scripts/restore.sh restore backup_daily_20260830_030000.tar.gz.gpg /tmp/restore_dest
```
