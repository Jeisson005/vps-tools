# VPS TOOLS

Project to configure a VPS with multiple tools ready to use with Docker Compose.

Contains:
- [setup/](setup/) — Initial VPS provisioning, security hardening, swap, and Docker installation
- [desktop/](desktop/) — Remote Desktop (XFCE4, KasmVNC HTML5 Web Desktop, XRDP)
- [headscale/](headscale/) — Self-hosted Headscale (open-source Tailscale control server) with Headscale-UI web dashboard
- [headscale-node/](headscale-node/) — Automated Tailscale node client connector with Exit Node routing support
- [vpn-gateways/](vpn-gateways/) — Third-party VPNs (OpenVPN, AnyConnect/Fortinet/GlobalProtect, WireGuard) published to the Headscale mesh, one container per VPN
- [backup/](backup/) — Incremental encrypted backups (restic) of $HOME + every Docker database to Google Drive, with Telegram alerts
- [nginx/](nginx/) — Nginx reverse proxy, TLS (Certbot), and API Key/Basic Auth protection
- [rustdesk/](rustdesk/) — RustDesk Self-Hosted Server (hbbs, hbbr) + host client
- [postgres/](postgres/) — Postgres database + PgBouncer connection pooler
- [redis/](redis/) — Redis in-memory cache and key-value store
- [mongodb/](mongodb/) — MongoDB document database
- [beszel/](beszel/) — Host & per-container monitoring (Beszel hub + agent) with history and Telegram alerts
- [cron/](cron/) — Automatic maintenance tasks, log cleanup, and examples

## AI Assistant

The AI assistant (Hermes, OpenCode, skills, MCP gateway, bash-mcp, Steel browser, Sentinel and the monthly security audit) lives in its own private repo, **ai-assistant**, cloned next to this one at `~/ai-assistant`. vps-tools provides the infrastructure it runs on (nginx + TLS, `desktop/`, cron maintenance).

---

License: GNU AGPLv3 (see [LICENSE](LICENSE)).  
Copyright (C) 2025-2026 Jeisson Piñeros / Artic Company SAS.
