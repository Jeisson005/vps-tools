# 📦 Automated VPS Backup to Google Drive

Encrypted, deduplicated, incremental backups of the VPS with **restic**, stored in **Google Drive** through **Rclone**, with consistent dumps of every running Docker database and a daily/weekly/monthly retention policy.

---

## 🎯 Key Features

1. **Home & config backup:** `$HOME` (projects, configs, `.env` files, SSH keys). Heavy caches, `node_modules/`, virtualenvs, `.git/` and rotated logs are skipped (`config/exclude.list`).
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

## 💻 Restore (`scripts/restore.sh`)

Loads `.env` by itself; restores go to `/var/tmp/restore-<stamp>` (never in place).

| Task | Command |
|---|---|
| List snapshots | `./scripts/restore.sh list` |
| Browse a snapshot | `./scripts/restore.sh ls latest /home/jeisson/projects` |
| Restore one file/folder | `./scripts/restore.sh restore 56efd76a /home/jeisson/vps-tools/nginx/.env` |
| Restore the DB dumps | `./scripts/restore.sh dumps [snapshot]` (prints how to load each one) |
| Browse every snapshot by date (FUSE) | `./scripts/restore.sh mount` |
| Integrity check | `./scripts/restore.sh check` |
| Any restic command | `./scripts/restore.sh restic stats --mode raw-data` |

`<snapshot>` is an id from `list` or `latest`. DB dumps live in the snapshots under `~/.local/state/vps-tools/db-dumps/`.

---

## ⏰ Cron Scheduling

```cron
30 3 * * * /path/to/vps-tools/backup/scripts/restic_backup.sh >> /path/to/vps-tools/cron/logs/backup_$(date +\%Y\%m).log 2>&1
```

---

## 🗄️ Old GPG archives (before 2026-12)

Before restic, full `tar.gz.gpg` archives were uploaded to `gdrive:vps-tools-backups/{daily,monthly}/` (script removed; see git history). To open one while they still exist:

```bash
rclone copy gdrive:vps-tools-backups/daily/<file>.tar.gz.gpg /var/tmp/
gpg --decrypt /var/tmp/<file>.tar.gz.gpg | tar -xz -C /var/tmp/old-restore   # passphrase: BACKUP_ENCRYPTION_KEY
```
