import os
import time
import uuid
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from ..base import BaseMcpService
from ...core.db import (
    clear_google_calendar_notifications,
    delete_google_calendar_channel,
    get_google_calendar_channel,
    list_google_calendar_channels,
    list_google_calendar_notifications,
    save_google_calendar_channel,
)
from .client import GoogleClient
from .tools import GOOGLE_TOOLS

logger = logging.getLogger("mcp.google")


class GoogleService(BaseMcpService):
    """Google workspace connector (Gmail + Calendar + Drive + Contacts + Sheets + Docs + Photos) supporting multiple accounts."""

    service_id: str = "google"
    name: str = "Google Workspace (Gmail + Calendar + Drive + Docs + Sheets + Contacts + Photos)"
    description: str = "Gmail, Calendar, Drive, Docs, Sheets, Contacts and Photos via OAuth2, with multiple accounts."
    supports_instances: bool = True

    def __init__(self, config, secrets, enabled=True, instances=None):
        super().__init__(config, secrets, enabled)
        self.accounts: Dict[str, GoogleClient] = {}
        self.default_account_id = ""
        self.reload_accounts(instances or [])

    @staticmethod
    def _build_client(cfg: Dict[str, Any], sec: Dict[str, str]) -> GoogleClient:
        return GoogleClient(
            client_id=sec.get("client_id", ""),
            client_secret=sec.get("client_secret", ""),
            refresh_token=sec.get("refresh_token", ""),
            scope=sec.get("scope", ""),
        )

    def reload_accounts(self, instances: List[Dict[str, Any]]):
        self.accounts = {}
        self.default_account_id = ""
        for inst in instances or []:
            if not inst.get("enabled", True):
                continue
            iid = inst.get("instance_id")
            if not iid:
                continue
            self.accounts[iid] = self._build_client(inst.get("config", {}), inst.get("secrets", {}))
            if inst.get("is_default"):
                self.default_account_id = iid
        if not self.default_account_id and self.accounts:
            self.default_account_id = next(iter(self.accounts))

    def get_account_summary(self) -> List[Dict[str, Any]]:
        out = []
        for iid, cli in self.accounts.items():
            out.append({
                "instance_id": iid,
                "name": "",
                "enabled": True,
                "is_default": iid == self.default_account_id,
                "configured": cli.is_configured(),
                "base_url": "",
                "user_email": "",
                "fingerprint": "",
                "has_private_key": False,
                "has_passphrase": bool(cli.client_secret),
                "has_secrets": cli.is_configured(),
            })
        return out

    def get_account_schema(self) -> Dict[str, Any]:
        return {
            "service_id": "google",
            "label": "Google (Gmail + Calendar + Drive + Docs + Sheets + Contacts + Photos)",
            "config": [
                {"key": "email", "label": "Cuenta de Google (email)", "type": "text", "required": True,
                 "placeholder": "tu@gmail.com"},
            ],
            "secrets": [
                {"key": "client_id", "label": "OAuth 2.0 Client ID", "type": "text", "required": True},
                {"key": "client_secret", "label": "OAuth 2.0 Client Secret", "type": "password", "required": True},
                {"key": "refresh_token", "label": "Refresh Token (OAuth) — o usa «Conectar con Google»", "type": "textarea", "required": False,
                 "placeholder": "1//0xxxx... (se rellena solo al conectar)"},
                {"key": "scope", "label": "Scopes (opcional)", "type": "text", "required": False,
                 "placeholder": "https://www.googleapis.com/auth/gmail.modify https://www.googleapis.com/auth/calendar https://www.googleapis.com/auth/drive ..."},
            ],
        }

    def _resolve_client(self, account: Optional[str]) -> GoogleClient:
        if not account:
            account = self.default_account_id
        client = self.accounts.get(account or "")
        if not client:
            raise RuntimeError(
                f"Cuenta Google '{account}' no existe. Cuentas disponibles: {list(self.accounts.keys()) or '(ninguna)'}"
            )
        return client

    def is_configured(self) -> bool:
        return bool(self.accounts) and any(c.is_configured() for c in self.accounts.values())

    def get_tools(self) -> List[Dict[str, Any]]:
        if not self.enabled or not self.is_configured():
            return []
        import copy
        account_ids = list(self.accounts.keys())
        tools = []
        for tool in copy.deepcopy(GOOGLE_TOOLS):
            props = tool.get("inputSchema", {}).get("properties", {})
            acc_prop = props.get("account")
            if acc_prop and account_ids:
                acc_prop["enum"] = account_ids
                if self.default_account_id:
                    acc_prop.setdefault("default", self.default_account_id)
            tools.append(tool)
        return tools

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        if not self.enabled or not self.is_configured():
            raise RuntimeError("Google service is not enabled or not fully configured.")

        args = dict(arguments or {})
        account = args.pop("account", None)

        if tool_name == "google_list_accounts":
            return self.get_account_summary()

        client = self._resolve_client(account)

        if tool_name == "google_gmail_list":
            return await client.gmail_list(query=args.get("query", ""), max_results=int(args.get("max_results") or 10))
        if tool_name == "google_gmail_get":
            return await client.gmail_get(args.get("message_id"), format=args.get("format") or "full", include_attachments=bool(args.get("include_attachments")))
        if tool_name == "google_gmail_send":
            return await client.gmail_send(
                to=args.get("to", ""), subject=args.get("subject", ""), body=args.get("body", ""),
                cc=args.get("cc", ""), bcc=args.get("bcc", ""), attachments=args.get("attachments"),
                from_addr=args.get("from", "") or "",
            )
        if tool_name == "google_gmail_drafts":
            return await client.gmail_drafts()
        if tool_name == "google_gmail_draft_create":
            return await client.gmail_draft_create(
                to=args.get("to", ""), subject=args.get("subject", ""), body=args.get("body", ""),
                attachments=args.get("attachments"), from_addr=args.get("from", "") or "",
            )
        if tool_name == "google_gmail_draft_send":
            return await client.gmail_draft_send(args.get("draft_id", ""))
        if tool_name == "google_gmail_draft_delete":
            return await client.gmail_draft_delete(args.get("draft_id", ""))
        if tool_name == "google_gmail_labels":
            return await client.gmail_labels()
        if tool_name == "google_gmail_sendas_list":
            return await client.gmail_sendas_list()
        if tool_name == "google_gmail_set_read":
            return await client.gmail_set_read(args.get("message_id", ""), bool(args.get("read", True)))
        if tool_name == "google_gmail_thread":
            return await client.gmail_thread(args.get("thread_id", ""))
        if tool_name == "google_gmail_transcribe_attachment":
            return await client.gmail_transcribe_attachment(args.get("message_id", ""), int(args.get("attachment_index") or 0), args.get("language", ""))
        account_id = account or self.default_account_id
        if tool_name == "google_calendar_events":
            return await client.calendar_events(
                calendar_id=args.get("calendar_id") or "primary",
                time_min=args.get("time_min", ""), time_max=args.get("time_max", ""),
                time_zone=args.get("time_zone", ""),
                max_results=int(args.get("max_results") or 0),
                page_token=args.get("page_token", ""),
                sync_token=args.get("sync_token", ""),
                q=args.get("q", ""),
                single_events=bool(args.get("single_events", True)),
                order_by=args.get("order_by") or "startTime",
                show_deleted=bool(args.get("show_deleted")),
                show_hidden_invitations=bool(args.get("show_hidden_invitations")),
                updated_min=args.get("updated_min", ""),
                event_types=args.get("event_types"),
                i_cal_uid=args.get("i_cal_uid", ""),
                max_attendees=int(args.get("max_attendees") or 0),
                private_extended_property=args.get("private_extended_property"),
                shared_extended_property=args.get("shared_extended_property"),
            )
        if tool_name == "google_calendar_event_get":
            return await client.calendar_event_get(
                args.get("event_id", ""), calendar_id=args.get("calendar_id") or "primary",
                time_zone=args.get("time_zone", ""),
                max_attendees=int(args.get("max_attendees") or 0),
            )
        if tool_name == "google_calendar_create":
            data = {k: v for k, v in args.items()
                    if k not in ("calendar_id", "send_updates")}
            return await client.calendar_event_create(
                data, calendar_id=args.get("calendar_id") or "primary",
                send_updates=args.get("send_updates", ""),
            )
        if tool_name == "google_calendar_update":
            data = {k: v for k, v in args.items()
                    if k not in ("event_id", "calendar_id", "patch", "send_updates")}
            return await client.calendar_event_update(
                args.get("event_id", ""), data,
                calendar_id=args.get("calendar_id") or "primary",
                patch=bool(args.get("patch", True)),
                send_updates=args.get("send_updates", ""),
            )
        if tool_name == "google_calendar_delete":
            return await client.calendar_event_delete(
                args.get("event_id", ""), calendar_id=args.get("calendar_id") or "primary",
                send_updates=args.get("send_updates", ""),
            )
        if tool_name == "google_calendar_move":
            return await client.calendar_event_move(
                args.get("event_id", ""), args.get("destination_calendar_id", ""),
                calendar_id=args.get("calendar_id") or "primary",
                send_updates=args.get("send_updates", ""),
            )
        if tool_name == "google_calendar_quick_add":
            return await client.calendar_event_quick_add(
                args.get("text", ""), calendar_id=args.get("calendar_id") or "primary",
                send_updates=args.get("send_updates", ""),
            )
        if tool_name == "google_calendar_instances":
            return await client.calendar_event_instances(
                args.get("event_id", ""), calendar_id=args.get("calendar_id") or "primary",
                time_min=args.get("time_min", ""), time_max=args.get("time_max", ""),
                max_results=int(args.get("max_results") or 0),
                page_token=args.get("page_token", ""),
                show_deleted=bool(args.get("show_deleted")),
                original_start=args.get("original_start", ""),
                max_attendees=int(args.get("max_attendees") or 0),
                time_zone=args.get("time_zone", ""),
            )
        if tool_name == "google_calendar_list":
            return await client.calendar_list(
                max_results=int(args.get("max_results") or 0),
                page_token=args.get("page_token", ""),
                sync_token=args.get("sync_token", ""),
                min_access_role=args.get("min_access_role", ""),
                show_deleted=bool(args.get("show_deleted")),
                show_hidden=bool(args.get("show_hidden")),
            )
        if tool_name == "google_calendar_get":
            return await client.calendar_get(args.get("calendar_id") or "primary")
        if tool_name == "google_calendar_create_calendar":
            return await client.calendar_create_calendar(
                summary=args.get("summary", ""), description=args.get("description", ""),
                location=args.get("location", ""), time_zone=args.get("time_zone", ""),
            )
        if tool_name == "google_calendar_update_calendar":
            return await client.calendar_update_calendar(
                args.get("calendar_id") or "primary",
                summary=args.get("summary"), description=args.get("description"),
                location=args.get("location"), time_zone=args.get("time_zone"),
                patch=bool(args.get("patch", True)),
            )
        if tool_name == "google_calendar_delete_calendar":
            return await client.calendar_delete_calendar(args.get("calendar_id") or "primary")
        if tool_name == "google_calendar_clear":
            return await client.calendar_clear(args.get("calendar_id") or "primary")
        if tool_name == "google_calendar_list_update":
            return await client.calendar_list_update(
                args.get("calendar_id") or "primary",
                default_reminders=args.get("default_reminders"),
                color_id=args.get("color_id"), selected=args.get("selected"),
                hidden=args.get("hidden"), summary_override=args.get("summary_override"),
                background_color=args.get("background_color"),
                foreground_color=args.get("foreground_color"),
                color_rgb_format=bool(args.get("color_rgb_format")),
            )
        if tool_name == "google_calendar_freebusy":
            return await client.calendar_freebusy(
                calendar_ids=args.get("calendar_ids"),
                time_min=args.get("time_min", ""), time_max=args.get("time_max", ""),
                time_zone=args.get("time_zone", ""),
                group_expansion_max=int(args.get("group_expansion_max") or 0),
                calendar_expansion_max=int(args.get("calendar_expansion_max") or 0),
            )
        if tool_name == "google_calendar_colors":
            return await client.calendar_colors()
        if tool_name == "google_calendar_settings":
            return await client.calendar_settings(args.get("setting_id", ""))
        if tool_name == "google_calendar_acl_list":
            return await client.calendar_acl_list(args.get("calendar_id") or "primary")
        if tool_name == "google_calendar_acl_add":
            return await client.calendar_acl_add(
                args.get("calendar_id") or "primary", args.get("role", ""),
                args.get("scope_type", ""), args.get("scope_value", ""),
                send_notifications=bool(args.get("send_notifications")),
            )
        if tool_name == "google_calendar_acl_update":
            return await client.calendar_acl_update(
                args.get("calendar_id") or "primary", args.get("rule_id", ""),
                args.get("role", ""), args.get("scope_type", ""), args.get("scope_value", ""),
                send_notifications=bool(args.get("send_notifications")),
            )
        if tool_name == "google_calendar_acl_delete":
            return await client.calendar_acl_delete(
                args.get("calendar_id") or "primary", args.get("rule_id", ""))
        if tool_name == "google_calendar_watch_events":
            address = (args.get("address") or "").strip()
            token = (args.get("token") or "").strip()
            # A channel is only accepted by the webhook if it has a secret token,
            # so always generate one when the caller did not provide it.
            if not token:
                token = uuid.uuid4().hex
            if not address:
                base = (os.environ.get("MCP_PUBLIC_BASE_URL") or "").strip().rstrip("/")
                if not base:
                    domain = (os.environ.get("MCP_DOMAIN") or "").strip()
                    base = f"https://{domain}" if domain else ""
                if not base:
                    raise RuntimeError(
                        "Falta 'address' y MCP_PUBLIC_BASE_URL/MCP_DOMAIN no están configurados. "
                        "Google exige una URL HTTPS pública para las notificaciones push."
                    )
                address = f"{base}/api/google/calendar/notifications"

            calendar_id = args.get("calendar_id") or "primary"

            # Renovar: si ya hay un canal vivo para esta cuenta+calendario, se
            # para antes de crear el nuevo. Asi relanzar la tool renueva en vez
            # de acumular canales (cada canal tiene su propia ventana de TTL).
            replaced = []
            for row in list_google_calendar_channels(account=account_id):
                if row.get("calendar_id") != calendar_id:
                    continue
                try:
                    await client.calendar_stop_channel(
                        row["channel_id"], row.get("resource_id", ""))
                except Exception:
                    pass  # el canal puede haber expirado ya
                delete_google_calendar_channel(row["channel_id"])
                replaced.append(row["channel_id"])

            channel = await client.calendar_watch_events(
                calendar_id=calendar_id,
                address=address, channel_id=args.get("channel_id", ""),
                token=token, ttl_seconds=int(args.get("ttl_seconds") or 2592000),
                event_types=args.get("event_types"),
            )
            channel["account"] = account_id
            save_google_calendar_channel(channel)
            if replaced:
                channel["replaced_channels"] = replaced
            return channel
        if tool_name == "google_calendar_stop_watch":
            channel_id = args.get("channel_id", "")
            resource_id = args.get("resource_id", "")
            stored = get_google_calendar_channel(channel_id)
            if stored:
                if stored.get("account") and stored["account"] != account_id:
                    raise RuntimeError(
                        f"El canal '{channel_id}' pertenece a la cuenta '{stored['account']}', "
                        f"no a '{account_id}'."
                    )
                resource_id = resource_id or stored.get("resource_id", "")
            result = await client.calendar_stop_channel(channel_id, resource_id)
            delete_google_calendar_channel(channel_id)
            return result
        if tool_name == "google_calendar_channels":
            channels = list_google_calendar_channels(
                account=account_id, include_expired=bool(args.get("include_expired")))
            now_ms = int(time.time() * 1000)
            for row in channels:
                exp = int(row.get("expiration") or 0)
                if exp:
                    row["expires_at"] = datetime.fromtimestamp(
                        exp / 1000, datetime.timezone.utc).isoformat()
                    row["expires_in_hours"] = round((exp - now_ms) / 3600000, 1)
                    row["expired"] = exp <= now_ms
                else:
                    row["expires_at"] = ""
                    row["expires_in_hours"] = None
                    row["expired"] = False
            return {"count": len(channels), "channels": channels}
        if tool_name == "google_calendar_notifications":
            limit = int(args.get("limit") or 50)
            notifications = list_google_calendar_notifications(
                account=account_id, channel_id=args.get("channel_id", ""), limit=limit)
            cleared = 0
            if args.get("clear"):
                cleared = clear_google_calendar_notifications(
                    account=account_id, channel_id=args.get("channel_id", ""))
            return {"count": len(notifications), "notifications": notifications,
                    "cleared": cleared}
        if tool_name == "google_drive_list":
            return await client.drive_list(
                query=args.get("query", ""), page_size=int(args.get("page_size") or 20),
                order_by=args.get("order_by") or "modifiedTime desc",
            )
        if tool_name == "google_drive_get":
            return await client.drive_get(args.get("file_id", ""))
        if tool_name == "google_drive_download":
            return await client.drive_download(args.get("file_id", ""))
        if tool_name == "google_drive_create_folder":
            return await client.drive_create_folder(args.get("name", ""), parent_id=args.get("parent_id") or "")
        if tool_name == "google_drive_upload":
            return await client.drive_upload(
                args.get("name", ""), data_b64=args.get("data", "") or "",
                content_text=args.get("content_text", "") or "",
                mime_type=args.get("mime_type", "") or "", parent_id=args.get("parent_id") or "",
            )
        if tool_name == "google_drive_delete":
            return await client.drive_delete(args.get("file_id", ""))
        if tool_name == "google_contacts_search":
            return await client.contacts_search(args.get("query", ""), page_size=int(args.get("page_size") or 10))
        if tool_name == "google_contacts_list":
            return await client.contacts_list(page_size=int(args.get("page_size") or 20))
        if tool_name == "google_sheets_info":
            return await client.sheets_info(args.get("spreadsheet_id", ""))
        if tool_name == "google_sheets_read":
            return await client.sheets_read(args.get("spreadsheet_id", ""), args.get("range", ""))
        if tool_name == "google_sheets_append":
            return await client.sheets_append(args.get("spreadsheet_id", ""), args.get("range", ""), args.get("values") or [])
        if tool_name == "google_sheets_update":
            return await client.sheets_update(args.get("spreadsheet_id", ""), args.get("range", ""), args.get("values") or [])
        if tool_name == "google_docs_get":
            return await client.docs_get(args.get("document_id", ""))
        if tool_name == "google_docs_append":
            return await client.docs_append(args.get("document_id", ""), args.get("text", ""))
        if tool_name == "google_photos_list":
            return await client.photos_list(page_size=int(args.get("page_size") or 20))
        if tool_name == "google_photos_get":
            return await client.photos_get(args.get("media_item_id", ""))
        if tool_name == "google_photos_search":
            return await client.photos_search(
                year=int(args.get("year") or 0), month=int(args.get("month") or 0), day=int(args.get("day") or 0),
                content_category=args.get("content_category") or "", media_type=args.get("media_type") or "ALL_MEDIA",
                page_size=int(args.get("page_size") or 20),
            )
        if tool_name == "google_photos_albums":
            return await client.photos_albums(page_size=int(args.get("page_size") or 20))
        raise ValueError(f"Unknown Google tool: '{tool_name}'")

    async def test_connection(self) -> Dict[str, Any]:
        if self.default_account_id and self.default_account_id in self.accounts:
            return await self.accounts[self.default_account_id].test_connection()
        if self.accounts:
            return await next(iter(self.accounts.values())).test_connection()
        return {"ok": False, "message": "No hay cuentas Google configuradas.", "details": {}}

    async def renew_expiring_watch_channels(self, threshold_ms: int = 3 * 86400000) -> List[Dict[str, Any]]:
        """Renew Google Calendar push channels that are close to expiring.

        Google caps a Calendar watch channel at 30 days; without renewal the
        push notifications would simply stop. Each channel keeps its address and
        account, and gets a fresh secret token.
        """
        now_ms = int(time.time() * 1000)
        renewed: List[Dict[str, Any]] = []
        for row in list_google_calendar_channels(include_expired=True):
            expiration = int(row.get("expiration") or 0)
            if expiration and expiration - now_ms > threshold_ms:
                continue
            account = row.get("account") or ""
            client = self.accounts.get(account)
            if not client:
                continue
            calendar_id = row.get("calendar_id") or "primary"
            address = row.get("address") or ""
            if not address:
                continue
            try:
                old = get_google_calendar_channel(row["channel_id"])
                if old and old.get("resource_id"):
                    try:
                        await client.calendar_stop_channel(row["channel_id"], old["resource_id"])
                    except Exception:
                        pass
                token = uuid.uuid4().hex
                channel = await client.calendar_watch_events(
                    calendar_id=calendar_id, address=address, channel_id="",
                    token=token, ttl_seconds=2592000)
                channel["account"] = account
                delete_google_calendar_channel(row["channel_id"])
                save_google_calendar_channel(channel)
                renewed.append({
                    "calendar_id": calendar_id,
                    "account": account,
                    "channel_id": channel["channel_id"],
                    "expires_at": datetime.fromtimestamp(
                        int(channel.get("expiration") or 0) / 1000,
                        timezone.utc).isoformat() if channel.get("expiration") else "",
                })
            except Exception as e:
                logger.warning(
                    "No se pudo renovar el canal push %s de %s: %s",
                    row.get("channel_id"), account, e)
        return renewed

    async def test_account(self, account: str) -> Dict[str, Any]:
        return await self._resolve_client(account).test_connection()
