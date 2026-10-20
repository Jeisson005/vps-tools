# MCP Gateway (Modular Model Context Protocol Server & Admin Panel)

Lightweight, modular **Model Context Protocol (MCP)** Gateway and Admin Dashboard for Linux VPS. Encapsulates multiple APIs and services into isolated subroutes (e.g. `/passbolt`) and a unified catalog (`/unified`), starting with **Passbolt Password Manager**.

---

## 1. Overview & Architecture

```
                  ┌────────────────────────────────────────────────────────┐
                  │                   AI Clients / LLMs                    │
                  │   (Cursor, Claude Desktop, Open WebUI, OpenCode, etc.) │
                  └───────────────────────────┬────────────────────────────┘
                                              │  Streamable HTTP / SSE
                                              ▼
                                ┌───────────────────────────┐
                                │      Nginx (TLS + Auth)   │
                                │   https://mcp.jeisson.top │
                                └─────────────┬─────────────┘
                                              │
                                              ▼
                  ┌────────────────────────────────────────────────────────┐
                  │                 MCP GATEWAY (FastAPI)                  │
                  │  - Admin Web UI (Vanilla JS, 0 MB SSR, <50KB bundle)   │
                  │  - Subroute Routing (/passbolt, /unified, /sse)        │
                  │  - Universal Schema Sanitizer (Gemini / Claude / GPT)  │
                  │  - SQLite Database (<100KB, WAL mode, AES encrypted)   │
                  └───────────────┬────────────────────────┬───────────────┘
                                  │                        │
                     ┌────────────▼─────────┐    ┌─────────▼────────────┐
                     │   Service: Passbolt  │    │   Future Services    │
                     │ - GPG Auth & Decrypt │    │ - Docker / System    │
                     │ - Secret Search & Read│   │ - WireGuard / Headscale│
                     └──────────────────────┘    └──────────────────────┘
```

### Key Architectural Highlights
- **Ultra-Low Memory Footprint:** Built with Python 3.11 + FastAPI and Vanilla JS. Requires **no** heavy Node/React SSR runtime and **no** external database service. The entire container consumes only **~40–50 MB of RAM**.
- **Isolated Subroutes:**
  - `https://mcp.jeisson.top/passbolt` (Streamable-HTTP & SSE): Exposes *only* Passbolt tools.
  - `https://mcp.jeisson.top/unified` (or `/mcp`, `/sse`): Aggregated endpoint with all active tools.
  - `https://mcp.jeisson.top/admin`: Modern, responsive Admin Web Panel.
- **Learnings from `bash-mcp` (Strict Schema Sanitization):**
  - Completely strips `$schema: "http://json-schema.org/draft-07/schema#"`.
  - Removes restrictive `additionalProperties: false` that cause strict LLM parsers (like Google Gemini) to fail.
  - Unwraps `anyOf` / `oneOf` unions into clean, explicit types.
  - Drops redundant output schemas to prevent context-window bloat.
  - Transparent `Mcp-Session-Id` management for both stateless and stateful clients.
- **SQLite Persistence & Encrypted Secrets:**
  - Stored in `./data/mcp.db`.
  - GPG private keys and passphrases are encrypted at rest using AES-GCM / Fernet derived from `MCP_MASTER_KEY`.

---

## 2. Quick Start & Deployment

### 1. Installation
```bash
cd vps-tools/mcp
sudo bash scripts/install.sh
```
This will:
1. Generate `.env` with cryptographically secure random values for `MCP_ADMIN_PASSWORD`, `MCP_API_KEY`, and `MCP_MASTER_KEY`.
2. Ensure the `nginx_default` Docker network exists.
3. Build and launch the `mcp-gateway` container on `127.0.0.1:8005`.

### 2. Service Management
```bash
# Check service status and healthcheck
bash scripts/status.sh

# Run JSON-RPC protocol compliance test
bash scripts/test_mcp.sh

# Stop the service
bash scripts/stop.sh

# Rebuild and update
bash scripts/update.sh
```

---

## 3. Web Admin Dashboard

Open `http://127.0.0.1:8005/admin` (or `https://mcp.jeisson.top/admin` once configured behind Nginx).

### Features:
1. **Accounts Manager multi-cuenta (para cualquier servicio):**
   - Gestiona **una o varias cuentas** por servicio (Passbolt, Google, Microsoft 365) desde el panel, con campos dinámicos según el servicio y un **nombre/etiqueta** opcional por cuenta.
   - Añadir / editar / eliminar cuentas; cada cuenta guarda sus credenciales cifradas (clave GPG, OAuth tokens, etc.).
   - Marcar una cuenta como **principal** (se usa cuando los agentes no especifican `account`).
   - **"Probar Conexión Live"** por cuenta sin reiniciar.
2. **Interactive Tool Tester & Inspector:**
   - Execute tool calls directly from your browser (`passbolt_search_resources`, `passbolt_get_secret`, etc.) and view raw JSON-RPC 2.0 responses.
3. **Client Configuration Snippets:**
   - Real-time generated JSON configurations ready to copy into Cursor, Claude Desktop, and Open WebUI.
4. **Audit Logs:**
   - Visual inspection of tool executions, configuration updates, and error traces.
2. **Interactive Tool Tester & Inspector:**
   - Execute tool calls directly from your browser (`passbolt_search_resources`, `passbolt_get_secret`, etc.) and view raw JSON-RPC 2.0 responses.
3. **Client Configuration Snippets:**
   - Real-time generated JSON configurations ready to copy into Cursor, Claude Desktop, and Open WebUI.
4. **Audit Logs:**
   - Visual inspection of tool executions, configuration updates, and error traces.

---

## 4. Passbolt MCP Tools Catalog

| Tool Name | Description | Arguments |
| :--- | :--- | :--- |
| `passbolt_search_resources` | Search credentials by name, URI, username, or keyword. Returns metadata and UUIDs **without** exposing plaintext passwords in search results. | `query` (str), `folder_id` (optional str), `limit` (int, default 20), `account` (optional str) |
| `passbolt_get_secret` | Retrieves and decrypts the password/credential for a specific resource UUID using the configured GPG private key. | `resource_id` (str, required), `account` (optional str) |
| `passbolt_list_folders` | Inspects folder hierarchy to find categorized secrets. | `parent_id` (optional str), `account` (optional str) |
| `passbolt_list_accounts` | Lists the configured Passbolt accounts (id, default flag, email, server) so agents can discover valid `account` values. | none |

> **Multi-cuenta:** todas las herramientas aceptan un parámetro opcional `account` (nombre/alias de la
> cuenta). Si se omite se usa la **cuenta principal**; si solo hay una cuenta, esa se usa automáticamente.
> Las cuentas se gestionan en el panel (Servicio → Cuentas). Cada servicio expone además una tool
> `*_list_accounts()` para descubrir las cuentas disponibles.

## 4b. Servicios incluidos (multi-instancia)

| Service | Subroute | Tools | Credenciales por cuenta |
| :--- | :--- | :--- | :--- |
| `passbolt` | `/passbolt` | `passbolt_*` | clave GPG + passphrase |
| `clickup` | `/clickup` | `clickup_*` | Personal API Token (`pk_...`) |
| `trello` | `/trello` | `trello_*` | API Key + Token (`trello.com/power-ups/admin`) |
| `notebooklm` | `/notebooklm` | `notebooklm_*` | Auth JSON (`storage_state.json` de notebooklm-py) |
| `google` | `/google` | `google_gmail_*`, `google_calendar_*` | OAuth2 vía panel («Conectar con Google»; refresh token automático) |
| `microsoft` | `/microsoft` | `outlook_mail_*`, `outlook_calendar_*`, `teams_*`, `onedrive_*` | OAuth2 vía panel («Conectar con Microsoft»; Entra ID + refresh token automático) |
| `telegram` | `/telegram` | `telegram_send_message`, `telegram_list_chats`, ... | MTProto (api_id/api_hash) + login por código |
| `whatsapp` | `/whatsapp` | `whatsapp_send_message`, `whatsapp_list_chats`, ... | bridge Baileys (por teléfono, link por QR) |

> **WhatsApp:** la cuenta **solo pide el número de teléfono**. El bridge Baileys se provee **un contenedor por
> cuenta** en el host (el contenedor MCP no tiene Node). La dirección se deriva automáticamente
> (`http://127.0.0.1:<puerto>` con puerto estable por cuenta). Automatizado:
> ```
> # 1) una vez: construir la imagen y, en el host, instalar el timer systemd
> bash mcp/scripts/whatsapp_bridge_provision.sh build
> sudo cp mcp/templates/whatsapp-bridges.{service,timer} /etc/systemd/system/
>   # ajusta {{VPS_TOOLS_DIR}} y {{WHATSAPP_USER}}
> sudo systemctl daemon-reload && sudo systemctl enable --now whatsapp-bridges.timer
> ```
> El timer ejecuta el `provision.sh reconcile` cada 60s: al añadir una cuenta levanta su contenedor
> `wa-<cuenta>`, al quitarla lo elimina, y autorrepara si alguno se cae. Manual: `... provision.sh {build|list|stop-all}`.
> El puerto del bridge se publica **solo en `127.0.0.1`** (variable `WHATSAPP_BRIDGE_HOST`,
> por defecto `127.0.0.1`): el gateway lo consume por la red Docker (nombre `wa-<slug>`), los
> agentes del host por `http://127.0.0.1:<puerto>`, y **nunca** queda accesible desde Internet.
> Para otro host, setea `WHATSAPP_BRIDGE_HOST`.
> **Telegram:** en el panel pon `api_id`/`api_hash` (de my.telegram.org) y el teléfono; luego llama
> `telegram_request_code` → `telegram_sign_in(code)` para guardar la sesión.

> **Google y Microsoft 365:** se conectan desde el panel con «Conectar con Google/Microsoft»
> (flujo OAuth web; el refresh token queda cifrado en SQLite). Microsoft necesita una app de
> Entra ID con redirect URI `https://<tu-dominio>/api/admin/services/microsoft/oauth/callback`;
> `tenant_id` acepta `common`/`consumers` (cuentas personales) u `organizations`/el GUID del
> tenant (corporativas, incluye scopes de Teams). En cuentas personales solo se piden correo,
> calendario, OneDrive y `User.Read`. El callback debe quedar exento de Basic Auth en nginx
> (ver `nginx/README.md`, sección 5).

> Los agentes los consumen todos desde el endpoint **unificado** `/unified` (o `/mcp`).

## 4b-bis. ClickUp MCP Tools Catalog

| Tool Name | Description | Arguments |
| :--- | :--- | :--- |
| `clickup_list_accounts` | Lists configured ClickUp accounts (id, default flag) WITHOUT exposing tokens. | none |
| `clickup_list_workspaces` | Lists accessible Workspaces (teams): id, name, members. Start here to get `team_id`. | `account` (optional) |
| `clickup_list_spaces` | Lists Spaces in a Workspace. | `team_id`, `archived` (opt), `account` (opt) |
| `clickup_get_space` / `clickup_create_space` / `clickup_update_space` / `clickup_delete_space` | Full Space CRUD. | ids + `name`, `color`, `private`, `archived` |
| `clickup_list_folders` / `clickup_create_folder` | Folders in a Space (each with its lists). | `space_id`, `name` |
| `clickup_list_lists` | Lists in a Folder (`folder_id`) or folderless Lists in a Space (`space_id`). | `folder_id` or `space_id` |
| `clickup_get_list` / `clickup_create_list` / `clickup_update_list` / `clickup_delete_list` | Full List CRUD. | ids + `name`, `content`, `status` |
| `clickup_list_tasks` | Tasks in a List (id, name, status, assignees, due, url; 100/page). | `list_id`, `page`, `include_closed`, `subtasks` |
| `clickup_get_task` | Full task detail (description, custom fields, subtasks, url). | `task_id` |
| `clickup_create_task` | Create a task (`name` required; `status`, `priority` 1-4, `assignees`, `tags`, `due_date` ms, `parent` for subtasks). | `list_id`, `name`, ... |
| `clickup_update_task` | Update a task (`name`, `description`, `status`, `priority`, `due_date`, `assignees: {add, rem}`, `archived`). | `task_id`, ... |
| `clickup_delete_task` | Delete a task. | `task_id` |
| `clickup_list_task_comments` / `clickup_create_task_comment` / `clickup_update_task_comment` / `clickup_delete_task_comment` | Full comment CRUD. List returns 25/page (newest first) plus a `next_page` hint; update edits text, reassigns (`assignee`) or resolves (`resolved`). | `task_id`, `comment_id`, `comment_text`, `assignee`, `resolved` |

> **Multi-cuenta:** igual que los demás servicios, todas aceptan `account` opcional (alias de la cuenta;
> `clickup_list_accounts` para descubrirlas). Cada cuenta guarda su Personal API Token (`pk_...`,
> ClickUp → Settings → Apps → API Token) cifrado en SQLite. Aislamiento por subruta: `/clickup`.

> **Comentarios (comportamiento real verificado en vivo):** el `POST` devuelve un cuerpo mínimo
> (`id`/`hist_id`/`date`/`version`) y el `PUT` devuelve `{}`, así que `clickup_create_task_comment`
> relee el comentario y `clickup_update_task_comment` acepta `task_id` opcional para devolver el
> estado real (sin él, responde `{id, status: updated, updated_fields}`). `resolved: true` solo
> aplica si el comentario tiene `assignee` (comentarios 2.0). No existe `GET /comment/{id}` (405).
> El listado devuelve **25 por página** (más nuevos primero) y la paginación exige `start`
> (timestamp ms) **+** `start_id` (id del último comentario) juntos; el propio listado incluye la
> pista `next_page`. Las respuestas en hilo no están en el CRUD (existe `GET /task/{id}/comment/threaded`).

### 4b-ter2. Trello MCP Tools Catalog

| Tool Name | Description | Arguments |
| :--- | :--- | :--- |
| `trello_list_accounts` | Lists configured Trello accounts (id, default flag) WITHOUT exposing key/token. | none |
| `trello_get_user` | User owning the token (id, fullName, username). | `account` (opt) |
| `trello_list_boards` | Boards visible to the account (id, name, url). Start here to get `board_id`. | `filter` (open/closed/all/starred), `account` |
| `trello_get_board` | Single board + its open lists + members. | `board_id` |
| `trello_create_board` | Create a board (with default lists). | `name`, `desc` (opt) |
| `trello_list_lists` | Lists on a board (id, name, pos). | `board_id`, `filter` |
| `trello_create_list` / `trello_update_list` | Create / rename-archive a List. | `board_id`+`name` / `list_id`+`name`/`closed` |
| `trello_list_cards` | Cards of a List (`list_id`) or a whole Board (`board_id`). | `list_id` or `board_id`, `filter` |
| `trello_get_card` | Full card (desc, members, checklists, attachments, recent comments). | `card_id` |
| `trello_create_card` | Create a card (`name` required; `desc`, `due` ISO 8601, `pos`, `member_ids`, `label_ids`). | `list_id`, `name`, ... |
| `trello_update_card` | Update/move a card (`name`, `desc`, `due`, `dueComplete`, `idList`, `pos`, `member_ids`, `label_ids`, `closed`). | `card_id`, ... |
| `trello_archive_card` | Archive a card. | `card_id` |
| `trello_delete_card` | PERMANENTLY delete a card (cannot be undone). | `card_id` |
| `trello_delete_board` | PERMANENTLY delete a board with all its content. | `board_id` |
| `trello_archive_list` | Archive a List AND all its cards (the API has no list delete; plain archive leaves cards active). | `list_id` |
| `trello_list_labels` / `trello_create_label` / `trello_update_label` / `trello_delete_label` | Label CRUD (colors: green, yellow, orange, red, purple, blue, sky, lime, pink, black). Assign via `label_ids`. | ids + `name`/`color` |
| `trello_create_checklist` / `trello_create_checkitem` / `trello_update_checkitem` / `trello_delete_checklist` | Checklist write ops: create, add item, complete/incomplete + rename, delete (read already in `trello_get_card`). | ids + `name`/`state` |
| `trello_list_card_comments` / `trello_create_card_comment` / `trello_update_card_comment` / `trello_delete_card_comment` | Full comment CRUD. | `card_id`, `comment_id`, `text`/`limit` |
| `trello_add_attachment_url` / `trello_delete_attachment` | Attach link / remove attachment (listing in `trello_get_card`; no binary upload). | `card_id`, `url`/`attachment_id` |
| `trello_list_custom_fields` / `trello_set_custom_field` | Custom field defs + set value (text/number/checkbox/date/list). Defs are created in Trello UI and require paid Standard+. | `board_id` / `card_id`+`field_id` |
| `trello_list_board_members` | Board members (id, fullName, username) to resolve assignee IDs. | `board_id` |
| `trello_search` | Keyword search (case-insensitive; index lags minutes for new cards; archived included unless `include_closed=false`). | `query`, limits, `include_closed` |

> **Comportamiento real de la API (verificado en vivo):**
> - `trello_get_board` incluye listas abiertas + miembros (el filtro `members` solo acepta `all/normal/...`, nunca booleano).
> - Las listas NO tienen borrado permanente en la API: `trello_archive_list` archiva lista + tarjetas.
> - Archivar no borra; el buscador incluye archivadas (usa `include_closed=false` para excluirlas).
> - Portadas (`cover`): la API responde 200 pero ignora el color — solo desde la UI de Trello.
> - Los errores del gateway nunca exponen `key`/`token` (redactados).

> **Credenciales:** cada cuenta guarda `api_key` + `api_token` cifrados en SQLite.
> Key: crea un Power-Up en `trello.com/power-ups/admin` → API Key. Token: visita
> `https://trello.com/1/authorize?expiration=never&scope=read,write&response_type=token&key=TU_KEY`
> y autorízalo. Pega ambos en el panel (Servicio → Trello → Añadir cuenta) y pulsa
> **Probar Conexión Live**. Aislamiento por subruta: `/trello`. Agregado al endpoint
> **unificado** `/unified`.

### 4b-ter. NotebookLM (Gemini Notebook) MCP Tools Catalog

Basado en el proyecto recomendado **`teng-lin/notebooklm-py`** (API no oficial, la única
opción con MCP real para NotebookLM de consumidor; Google solo ofrece API oficial para
NotebookLM Enterprise en GCP). El gateway lo envuelve vía CLI (`notebooklm --json`) con un
perfil aislado por cuenta (`<data>/notebooklm/profiles/<cuenta>/`), **sin navegador en el
contenedor**: la autenticación se pega una vez en el panel.

| Tool Name | Description | Arguments |
| :--- | :--- | :--- |
| `notebooklm_list_accounts` | Cuentas configuradas (sin exponer cookies). | none |
| `notebooklm_auth_check` | Valida la sesión Google con test live. | `account` (opt) |
| `notebooklm_list_notebooks` | Lista notebooks (id, título). | `limit`, `account` |
| `notebooklm_create_notebook` / `notebooklm_rename_notebook` / `notebooklm_delete_notebook` | CRUD de notebooks. | `title` / `notebook_id`+`new_title` / `notebook_id` |
| `notebooklm_describe_notebook` | Metadata + lista de fuentes. | `notebook_id` |
| `notebooklm_list_sources` / `notebooklm_get_source` | Fuentes (id, título, tipo, estado). | `notebook_id`, `limit`/`status`, `source_id` |
| `notebooklm_fulltext_source` | Texto indexado (truncado con `truncated`+`char_count`). | `notebook_id`, `source_id`, `max_chars` |
| `notebooklm_search_sources` | Búsqueda por pasajes con ranking. | `notebook_id`, `query`, `limit` |
| `notebooklm_add_source_url` / `notebooklm_add_source_text` | Añadir URL/YouTube o texto pegado. | `notebook_id`, `url`/`text`+`title` |
| `notebooklm_ask` | Pregunta grounded con citas (RAG sin gastar tokens del agente). Soporta `source_ids` y `conversation_id`. | `notebook_id`, `question`, ... |
| `notebooklm_history` / `notebooklm_suggest_prompts` | Historial Q&A y prompts sugeridos. | `notebook_id`, `limit` |

> **Configuración 100% desde el panel** (Servicio → NotebookLM → Añadir cuenta):
> `email` + `auth_json` (contenido de `storage_state.json`).
> Cómo obtenerlo **una vez en tu PC** (no en el VPS):
> ```
> uv tool install "notebooklm-py[browser]"
> notebooklm login   # o: notebooklm login --browser-cookies chrome
> cat ~/.notebooklm/profiles/default/storage_state.json   # ← pega esto en auth_json
> ```
> Luego en el panel pulsa **Probar Conexión Live** (`notebooklm_auth_check`).
> Aislamiento por subruta: `/notebooklm`. Agregado al endpoint **unificado** `/unified`.
>
> **Límites honestos v1:** solo lectura + Q&A + añadir URL/texto. Sin generación Studio
> (audio/video/slides/quiz — son trabajos largos con binarios; usa el CLI local para eso),
> sin subida de ficheros PDF (pégalo como texto o súbelo en la web y pregunta vía `ask`).
> API no oficial: Google puede cambiar endpoints sin aviso; si `ask` falla con AUTH,
> re-genera el `auth_json` (las cookies caducan en 2-4 semanas).

### 4c. WhatsApp MCP — capacidades

**Cuenta:** solo el número de teléfono. El bridge Baileys vive en un **contenedor por cuenta** (`wa-<slug>`)
en la misma red Docker que el gateway, con **persistencia total** en su volumen (`<session>/`):

#### Mensajes y chats
- `whatsapp_list_chats` → lista **todos** los chats con datos (union del buffer en vivo + historial en disco).
- `whatsapp_get_messages(chat_id, limit)` → mensajes recientes (cae al historial si el chat no está en memoria).
- `whatsapp_get_history(chat_id, limit)` → **historial real desde disco** (`history/<jid>.jsonl`), sobrevive reinicios.
- `whatsapp_get_deleted(chat_id, limit)` → **solo los mensajes borrados** del chat, con su contenido
  (`deleted: true`). Solo funciona con mensajes que ya estaban guardados **antes** de ser borrados.
- `whatsapp_status`, `whatsapp_list_accounts`, `whatsapp_get_group_info`.

#### Media (leer, enviar, transcribir)
- `whatsapp_get_media(message_id)` → devuelve `{size, mimetype, url}` y `base64` **solo si ≤ 4 MB**.
  - Para media grande devuelve un **enlace de descarga**: `http://127.0.0.1:<puerto>/download?id=<id>`
    (el agente lo baja con `curl`). Servido por el bridge `GET /download`.
- `whatsapp_send_media(chat_id, media_type, base64, caption, filename)` → imagen/video/audio/nota de voz/documento/sticker.
- `whatsapp_transcribe_media(message_id, language)` → transcribe audio/voz con el **ASR compartido**
  (por defecto local `faster-whisper`, modelo `base`, **el mismo que usa Hermes**; configurable vía
  `MCP_ASR_PROVIDER/MODEL/BASE_URL/API_KEY/LANGUAGE`).

#### Persistencia
- **Todo lo enviado/recibido se guarda**: metadatos+texto en `history/<jid>.jsonl` y **media en `media/<id>.<ext>`**
  (imágenes, audio/voz, video, PDF, documentos, stickers).
- **Límite**: `WHATSAPP_HISTORY_LIMIT` (default **100 000** líneas por chat). Al podar, **se borra la media**
  de los mensajes que salen para limitar disco. El buffer en memoria es `WHATSAPP_MESSAGE_LIMIT` (default 10 000).

#### Mensajes especiales
- **Stickers** → se detectan (`sticker`), se persisten (webp) y se descargan.
- **Notas de video / video** → se detectan como `video` y se persisten (mp4); se pueden transcribir si traen audio.
- **Mensajes / fotos de "ver una vez" (view-once) y temporales (ephemeral)** → se **detectan** el tipo y se muestra
  su caption, pero **NO se persiste la media** (WhatsApp no permite re-descargarla tras verla una vez;
  el bridge falla limpiamente en `whatsapp_get_media`).
- **Borrados** → cuando el remitente elimina un mensaje ("eliminar para todos"), se **marca**
  (`deleted: true`) pero **nunca se borra** del historial. `whatsapp_get_deleted` los trae con su contenido.
  - El propio mensaje de protocolo REVOKE **no se guarda** como mensaje (antes aparecía como "mensaje vacío").
  - Limitaciones honestas: solo se marcan mensajes **ya guardados** al momento del borrado; el borrado "solo para mí" del remitente es invisible.
- **Ediciones** → no se procesan (queda la versión original).

### 4d. Capacidades de Telegram / Google / Outlook
- **Telegram**: `telegram_get_media`, `telegram_send_media` (foto/video/audio/voz/video-note/archivo),
  `telegram_transcribe_media`; `get_messages` indica el tipo de media.
- **Google (Gmail)**: adjuntos en `google_gmail_get`/`_send`, borradores (`google_gmail_drafts`,
  `google_gmail_draft_create/send`), etiquetas (`google_gmail_labels`), leído/no leído (`google_gmail_set_read`),
  hilos (`google_gmail_thread`), transcribir adjunto (`google_gmail_transcribe_attachment`).
- **Outlook (Graph)**: adjuntos en `outlook_mail_get`/`_send`, leído/no leído (`outlook_mail_set_read`),
  borradores (`outlook_drafts`, `outlook_draft_create`, `outlook_draft_send`, `outlook_draft_delete`),
  carpetas (`outlook_folders`), transcribir adjunto (`outlook_mail_transcribe_attachment`).
- **OneDrive**: `onedrive_list`, `onedrive_get`, `onedrive_download`, `onedrive_upload`, `onedrive_delete`.
- **Teams**: `teams_*` solo funciona en cuentas corporativas/escolares con licencia; con cuentas
  personales las tools se ocultan automáticamente y cualquier llamada devuelve un mensaje explicativo.
- La transcripción de todas usa el **mismo ASR que Hermes** por defecto.

### 4e. Google Calendar MCP — catálogo completo (paginado + notificaciones)

> **Antes** `google_calendar_events` se cortaba en 20 eventos y no existía paginación.
> **Ahora** recorre **todas** las páginas de `nextPageToken` (hasta 2500 por petición), con
> orden local y `nextSyncToken` para sincronización incremental.

| Tool Name | Description | Arguments |
| :--- | :--- | :--- |
| `google_calendar_events` | Lista eventos en un rango con **paginación completa** (sin corte a 20). Devuelve `count`, `pages`, `truncated`, `next_page_token`, `next_sync_token`. | `time_min`, `time_max`, `time_zone`, `max_results` (0 = todos), `page_token`, `sync_token`, `q`, `single_events`, `order_by`, `show_deleted`, `event_types`, `updated_min`, `i_cal_uid`, `max_attendees`, `private_extended_property`, `shared_extended_property` |
| `google_calendar_event_get` | Un evento completo (asistentes, recordatorios, recurrencia, Meet, adjuntos). | `event_id`, `calendar_id`, `time_zone`, `max_attendees` |
| `google_calendar_create` | Crea evento con todo el juego de opciones: todo el día/hora, asistentes, **recordatorios (push `popup` / `email`)**, `use_default_reminders`, recurrencia (RRULE), Google Meet, visibilidad, ocupado/libre, color, etiquetas, adjuntos, permisos de invitados, propiedades extendidas. | `summary`, `start`, `end` (obligatorios) + `all_day`, `time_zone`, `attendees`, `reminders`, `recurrence`, `add_google_meet`, `visibility`, `transparency`, `color_id`, `attachments`, `send_updates`, ... |
| `google_calendar_update` | Actualiza un evento (PATCH por defecto). Cadena vacía / `[]` limpia el campo. | `event_id` + los mismos campos de create |
| `google_calendar_delete` / `google_calendar_move` / `google_calendar_quick_add` | Borrar, mover a otro calendario, crear desde texto natural. | `event_id`, `destination_calendar_id`, `text`, `send_updates` |
| `google_calendar_instances` | Instancias de un evento recurrente (paginación completa). | `event_id`, `time_min`, `time_max`, `max_results`, `original_start` |
| `google_calendar_list` / `google_calendar_get` / `google_calendar_create_calendar` / `google_calendar_update_calendar` / `google_calendar_delete_calendar` / `google_calendar_clear` | Gestión de calendarios (descubrir ids, crear/borrar, vaciar eventos). | `calendar_id`, `summary`, `description`, `location`, `time_zone` |
| `google_calendar_list_update` | Entrada de la lista de calendarios: **recordatorios por defecto del calendario** (`popup`/`email`), color, visible/oculto, `summaryOverride`. | `calendar_id`, `default_reminders`, `color_id`, `selected`, `hidden` |
| `google_calendar_freebusy` | Disponibilidad libre/ocupado de uno o varios calendarios. | `calendar_ids`, `time_min`, `time_max`, `time_zone` |
| `google_calendar_colors` / `google_calendar_settings` | Paleta de colores válidos y ajustes del usuario (zona horaria, locale, inicio de semana). | `setting_id` |
| `google_calendar_acl_list/_add/_update/_delete` | Compartir el calendario (roles `freeBusyReader`/`reader`/`writer`/`owner`). | `calendar_id`, `rule_id`, `role`, `scope_type`, `scope_value` |
| `google_calendar_watch_events` / `google_calendar_stop_watch` / `google_calendar_channels` / `google_calendar_notifications` | **Notificaciones push** (`events.watch`): crea el canal, lo detiene y lista los avisos recibidos. | `calendar_id`, `address`, `ttl_seconds`, `channel_id`, `limit`, `clear` |

> **Notificaciones push (push real de Google):**
> 1. `google_calendar_watch_events` crea el canal. Si no pasas `address`, usa
>    `MCP_PUBLIC_BASE_URL + /api/google/calendar/notifications` (debe ser HTTPS público y
>    **verificado por Google** en el proyecto de la API).
> 2. El webhook entra en `POST /api/google/calendar/notifications` (exento de Basic Auth en
>    nginx) y se guarda en SQLite.
> 3. El aviso solo dice "algo cambió": se leen con `google_calendar_notifications` y luego
>    `google_calendar_events` con `sync_token` para traer los cambios reales.
>
> **Ciclo de vida del canal:** Google da a cada canal un TTL propio. El *default* de la API
> son 7 días, pero el **máximo de Calendar es 30 días** (`ttl_seconds=2592000`, que es el
> default de nuestra tool). Al expirar, Google deja de entregar avisos: el calendario sigue
> funcionando, solo se apaga el push. Por eso:
> - Relanzar `google_calendar_watch_events` **renueva** (para el canal anterior y crea uno
>   nuevo con token nuevo) en vez de acumular canales.
> - El gateway **renueva solo**: una tarea en background comprueba cada 12 h los canales que
>   quedan a menos de 3 días de expirar y los recrea. No hay que hacer nada a mano.
> - `google_calendar_channels` muestra `expires_at` y `expires_in_hours` de cada canal.
>
> **Seguridad del webhook:** la ruta es pública por necesidad (Google no puede mandar Basic
> Auth), así que se protege con un **token secreto por canal** (`X-Goog-Channel-Token`):
> - token ausente, incorrecto o canal desconocido → `404` (misma respuesta en todos los casos,
>   para no filtrar qué canales existen);
> - comparación del token en **tiempo constante** (`secrets.compare_digest`);
> - el cuerpo se limita a 64 KB antes de leerlo, y se guarda como máximo 4 KB;
> - solo se acepta `POST` (`GET` → 405) y el token **nunca** se devuelve en las respuestas.

---

## 5. Connecting AI Clients

### Method 1: Cursor & Claude Desktop (`mcpServers`)

Add the following to your `~/.cursor/mcp.json` or `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "vps-passbolt": {
      "url": "https://mcp.jeisson.top/passbolt/sse",
      "headers": {
        "Authorization": "Bearer YOUR_MCP_API_KEY"
      }
    },
    "vps-unified": {
      "url": "https://mcp.jeisson.top/unified/sse",
      "headers": {
        "Authorization": "Bearer YOUR_MCP_API_KEY"
      }
    }
  }
}
```

### Method 2: Open WebUI (Internal Docker Network)

In **Open WebUI > Settings > Tools / Function Calling > Add MCP Server**:
* **Name:** `VPS MCP Gateway`
* **URL:** `http://mcp-gateway:8000/unified/sse`
* **Type:** `sse`
* **Headers:** `Authorization: Bearer YOUR_MCP_API_KEY`

---

## 6. Security Best Practices

1. **Dedicated Service Account in Passbolt:**
   - Do **not** use your personal administrator account. Create a dedicated bot user (e.g. `ai-agent@yourdomain.com`) in Passbolt and only grant it read/share permissions to the specific folders the agent needs.
2. **Encryption at Rest:**
   - All passphrases and private keys are saved encrypted in SQLite using AES-GCM / Fernet.
3. **Password Protection:**
   - Change `MCP_ADMIN_PASSWORD` in `.env` immediately if not using the automatically generated password.
4. **Token Leakage Prevention:**
   - `passbolt_search_resources` strictly omits secret payloads to prevent filling LLM context windows or leaking passwords during exploratory searches. Plaintext secrets are only decrypted when `passbolt_get_secret` is explicitly called for a given resource ID.
