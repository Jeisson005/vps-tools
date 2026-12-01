# 📈 Beszel — Host & Container Monitoring

Lightweight monitoring hub ([beszel.dev](https://beszel.dev)) with a local agent: CPU, RAM, disk, network, load and **per-container** usage, with history and Telegram alerts.

- **Hub** `beszel` → web UI at `https://beszel.<domain>` (nginx, TLS) and `127.0.0.1:8090`.
- **Agent** `beszel-agent` → host network, reads `/var/run/docker.sock` (read-only), talks to the hub over a **unix socket** (`data/socket/`), so no agent port is exposed.

## Install

```bash
cp .env.example .env && nano .env      # BESZEL_DOMAIN, BESZEL_APP_URL, BESZEL_ADMIN_EMAIL
./scripts/install.sh                   # idempotent
```

`install.sh`:
1. generates the admin password (stored in `.env`) and starts the hub,
2. reads the hub public key → `BESZEL_AGENT_KEY` and starts the agent,
3. registers this host (`/beszel_socket/beszel.sock`),
4. configures Telegram (token/chat from `.env`, or the **urgent** bot in `~/ai-assistant/sentinel/.env`) and sends a test message,
5. creates the alerts below.

Nginx + TLS:

```bash
cd ../nginx
bash scripts/site_add.sh --domain beszel.your-domain.com --upstream beszel:8090
bash scripts/certbot_init.sh beszel.your-domain.com
bash scripts/enable_https.sh beszel.your-domain.com
bash scripts/reload_nginx.sh
```

## Alerts vs. `cron/check_*.sh`

The cron scripts stay as the **early warning** (85% RAM/disk, load, CPU steal, memory pressure). Beszel only alerts on **sustained, severe** situations to avoid duplicate pings:

| Alert | Default | Env |
|---|---|---|
| CPU | ≥ 95% for 15 min | `ALERT_CPU`, `ALERT_CPU_MIN` |
| Memory | ≥ 92% for 10 min | `ALERT_MEMORY`, `ALERT_MEMORY_MIN` |
| Disk | ≥ 90% for 10 min | `ALERT_DISK`, `ALERT_DISK_MIN` |

Change them in the UI (bell icon on the system) or in `.env` for new installs. A hub on the same host cannot report that host being down: use an external check for that.
