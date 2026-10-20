import json
import logging
import re
from typing import Dict, Any, List, Optional
import httpx
import base64
import uuid
import time

logger = logging.getLogger("mcp.google")


class GoogleApiError(RuntimeError):
    """Google API error carrying the HTTP status (needed for 410 GONE sync tokens)."""

    def __init__(self, message: str, status_code: int = 0, payload: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
CAL_SCOPE = "https://www.googleapis.com/auth/calendar"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
CONTACTS_SCOPE = "https://www.googleapis.com/auth/contacts.readonly"
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
DOCS_SCOPE = "https://www.googleapis.com/auth/documents"
PHOTOS_SCOPE = "https://www.googleapis.com/auth/photoslibrary.readonly"

# Scopes solicitados en el flujo OAuth web del panel.
GOOGLE_SCOPES = f"{GMAIL_SCOPE} {CAL_SCOPE} {DRIVE_SCOPE} {CONTACTS_SCOPE} {SHEETS_SCOPE} {DOCS_SCOPE} {PHOTOS_SCOPE}"


class GoogleClient:
    """Minimal Google workspace client (Gmail + Calendar + Drive + Contacts + Sheets + Docs) using OAuth2 refresh tokens."""

    TOKEN_URL = "https://oauth2.googleapis.com/token"
    AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
    CAL_API = "https://www.googleapis.com/calendar/v3"
    DRIVE_API = "https://www.googleapis.com/drive/v3"
    DRIVE_UPLOAD_API = "https://www.googleapis.com/upload/drive/v3/files"
    PEOPLE_API = "https://people.googleapis.com/v1"
    SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
    DOCS_API = "https://docs.googleapis.com/v1/documents"
    PHOTOS_API = "https://photoslibrary.googleapis.com/v1"

    def __init__(self, client_id: str, client_secret: str, refresh_token: str, scope: str = ""):
        self.client_id = client_id or ""
        self.client_secret = client_secret or ""
        self.refresh_token = refresh_token or ""
        self.scope = scope or GOOGLE_SCOPES
        self._access_token = ""
        self._token_expires = 0.0

    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)

    async def _get_access_token(self) -> str:
        if self._access_token and time.time() < self._token_expires - 60:
            return self._access_token
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(self.TOKEN_URL, data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            })
            if res.status_code != 200:
                raise RuntimeError(f"Google token refresh failed ({res.status_code}): {res.text[:300]}")
            data = res.json()
            self._access_token = data.get("access_token", "")
            self._token_expires = time.time() + int(data.get("expires_in", 3600))
            return self._access_token

    async def _request(self, method: str, url: str, *, params: Optional[dict] = None, json_body: Optional[dict] = None, headers: Optional[dict] = None):
        token = await self._get_access_token()
        h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if headers:
            h.update(headers)
        async with httpx.AsyncClient(timeout=30.0) as client:
            res = await client.request(method, url, params=params, json=json_body, headers=h)
            if res.status_code >= 400:
                raise GoogleApiError(
                    f"Google API error ({res.status_code}): {res.text[:500]}",
                    status_code=res.status_code,
                    payload=res.text[:4000],
                )
            return res.json() if res.content else {}

    # ---- Gmail ----
    async def gmail_list(self, query: str = "", max_results: int = 10) -> list:
        data = await self._request(
            "GET", f"{self.GMAIL_API}/users/me/messages",
            params={"q": query, "maxResults": max_results},
        )
        out = []
        for m in data.get("messages", []):
            out.append({"id": m.get("id"), "threadId": m.get("threadId")})
        return out

    async def gmail_get(self, message_id: str, format: str = "full", include_attachments: bool = False) -> dict:
        data = await self._request(
            "GET", f"{self.GMAIL_API}/users/me/messages/{message_id}",
            params={"format": format},
        )
        headers = {}
        for h in data.get("payload", {}).get("headers", []) or []:
            headers[h.get("name", "")] = h.get("value", "")
        body = ""
        if format in ("full", "text"):
            body = self._decode_body(data.get("payload", {}))
        attachments = []
        if include_attachments:
            attachments = await self.gmail_get_attachments(message_id, data.get("payload", {}))
        return {
            "id": data.get("id"),
            "threadId": data.get("threadId"),
            "from": headers.get("From", ""),
            "to": headers.get("To", ""),
            "subject": headers.get("Subject", ""),
            "date": headers.get("Date", ""),
            "snippet": data.get("snippet", ""),
            "body": body[:5000],
            "attachments": attachments,
        }

    async def gmail_send(self, to: str, subject: str, body: str, cc: str = "", bcc: str = "", attachments: Optional[list] = None, from_addr: str = "") -> dict:
        mime = self._build_mime(to, subject, body, cc, bcc, attachments=attachments or [], from_addr=from_addr)
        raw = base64.urlsafe_b64encode(mime.encode("utf-8")).decode("ascii")
        data = await self._request(
            "POST", f"{self.GMAIL_API}/users/me/messages/send",
            json_body={"raw": raw}, headers={"Content-Type": "application/json"},
        )
        return {"id": data.get("id"), "status": "sent"}

    async def gmail_get_attachments(self, message_id: str, payload: dict) -> list:
        """Collect base64 attachments from a Gmail message payload."""
        out = []
        async def walk(part):
            if part.get("filename") and part.get("body", {}).get("attachmentId"):
                att = await self._request("GET", f"{self.GMAIL_API}/users/me/messages/{message_id}/attachments/{part['body']['attachmentId']}")
                out.append({
                    "filename": part.get("filename"),
                    "mimeType": part.get("mimeType", ""),
                    "size": part.get("body", {}).get("size"),
                    "data": att.get("data", ""),
                })
                return
            for p in part.get("parts", []) or []:
                await walk(p)
        await walk(payload)
        return out

    async def gmail_drafts(self) -> list:
        data = await self._request("GET", f"{self.GMAIL_API}/users/me/drafts", params={"maxResults": 20})
        return [{"id": d.get("id"), "message_id": (d.get("message") or {}).get("id")} for d in data.get("drafts", [])]

    async def gmail_draft_create(self, to: str, subject: str, body: str, attachments: Optional[list] = None, from_addr: str = "") -> dict:
        mime = self._build_mime(to, subject, body, "", "", attachments=attachments or [], from_addr=from_addr)
        raw = base64.urlsafe_b64encode(mime.encode("utf-8")).decode("ascii")
        data = await self._request("POST", f"{self.GMAIL_API}/users/me/drafts", json_body={"message": {"raw": raw}})
        return {"id": data.get("id"), "message_id": (data.get("message") or {}).get("id"), "status": "draft"}

    async def gmail_draft_send(self, draft_id: str) -> dict:
        data = await self._request(
            "POST", f"{self.GMAIL_API}/users/me/drafts/send",
            json_body={"id": draft_id}, headers={"Content-Type": "application/json"},
        )
        return {"id": (data.get("message") or {}).get("id", data.get("id")), "status": "sent"}

    async def gmail_draft_delete(self, draft_id: str) -> dict:
        await self._request("DELETE", f"{self.GMAIL_API}/users/me/drafts/{draft_id}")
        return {"id": draft_id, "status": "deleted"}

    async def gmail_sendas_list(self) -> list:
        """List the account's SendAs identities (extra 'send mail as' addresses)."""
        data = await self._request("GET", f"{self.GMAIL_API}/users/me/settings/sendAs")
        return [
            {
                "email": s.get("sendAsEmail", ""),
                "displayName": s.get("displayName", ""),
                "isDefault": bool(s.get("isDefault")),
                "isPrimary": bool(s.get("isPrimary")),
                "replyTo": s.get("replyToAddress", ""),
            }
            for s in data.get("sendAs", [])
        ]

    async def gmail_labels(self) -> list:
        data = await self._request("GET", f"{self.GMAIL_API}/users/me/labels")
        return [{"id": l.get("id"), "name": l.get("name"), "type": l.get("type")} for l in data.get("labels", [])]

    async def gmail_set_read(self, message_id: str, read: bool = True) -> dict:
        body = {"removeLabelIds": ["UNREAD"]} if read else {"addLabelIds": ["UNREAD"]}
        await self._request("POST", f"{self.GMAIL_API}/users/me/messages/{message_id}/modify", json_body=body)
        return {"id": message_id, "read": read}

    async def gmail_thread(self, thread_id: str) -> dict:
        data = await self._request("GET", f"{self.GMAIL_API}/users/me/threads/{thread_id}", params={"format": "full"})
        msgs = []
        for m in data.get("messages", []):
            headers = {}
            for h in m.get("payload", {}).get("headers", []) or []:
                headers[h.get("name", "")] = h.get("value", "")
            msgs.append({
                "id": m.get("id"),
                "from": headers.get("From", ""),
                "subject": headers.get("Subject", ""),
                "snippet": m.get("snippet", ""),
            })
        return {"id": thread_id, "messages": msgs}

    async def gmail_transcribe_attachment(self, message_id: str, attachment_index: int = 0, language: str = "") -> dict:
        import base64
        info = await self._request("GET", f"{self.GMAIL_API}/users/me/messages/{message_id}", params={"format": "full"})
        atts = await self.gmail_get_attachments(message_id, info.get("payload", {}))
        if not atts or attachment_index >= len(atts):
            return {"ok": False, "message": "Adjunto no encontrado."}
        att = atts[attachment_index]
        from ...core.asr import transcribe
        try:
            text = transcribe(base64.urlsafe_b64decode(att["data"] + "=" * (-len(att["data"]) % 4)), filename=att.get("filename") or "audio.m4a", language=language)
        except Exception as e:
            return {"ok": False, "message": f"Error transcribiendo: {e}"}
        return {"ok": True, "text": text, "filename": att.get("filename"), "mimeType": att.get("mimeType")}

    # ---- Calendar ----
    # Google returns at most 2500 events per page. We follow nextPageToken so a
    # semester (or a whole history) is never silently truncated at 20/250 events.
    CAL_MAX_PAGE = 2500
    CAL_MAX_PAGES = 100  # safety valve: 250k events

    @staticmethod
    def _calendar_id(calendar_id: str = "") -> str:
        return (calendar_id or "primary").strip() or "primary"

    @staticmethod
    def _query_time(value: str) -> str:
        """Accept date-only / naive datetimes for query bounds (assume UTC)."""
        v = str(value or "").strip()
        if not v:
            return ""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return v + "T00:00:00Z"
        if "T" not in v and " " in v:
            v = v.replace(" ", "T", 1)
        if "T" in v and not re.search(r"(Z|[+-]\d{2}:?\d{2})$", v):
            v += "Z"
        return v

    @staticmethod
    def _event_time(value: str, time_zone: str = "", all_day: Optional[bool] = None) -> dict:
        v = str(value or "").strip()
        if not v:
            raise ValueError("start/end no puede estar vacío.")
        if all_day is None:
            all_day = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v))
        if all_day:
            return {"date": v[:10]}
        if "T" not in v and " " in v:
            v = v.replace(" ", "T", 1)
        if not time_zone and not re.search(r"(Z|[+-]\d{2}:?\d{2})$", v):
            raise ValueError(
                "start/end debe incluir offset de zona horaria (p. ej. ...T09:00:00-05:00) "
                "o enviar 'time_zone' (p. ej. America/Bogota)."
            )
        out = {"dateTime": v}
        if time_zone:
            out["timeZone"] = time_zone
        return out

    @staticmethod
    def _normalize_attendee(attendee: Any) -> dict:
        if isinstance(attendee, str):
            email = attendee.strip()
            if not email:
                raise ValueError("attendee email vacío.")
            return {"email": email}
        if not isinstance(attendee, dict):
            raise ValueError("attendees debe ser una lista de emails o de objetos.")
        out = {k: v for k, v in attendee.items() if v is not None}
        if not str(out.get("email") or "").strip():
            raise ValueError("Cada attendee debe incluir 'email'.")
        return out

    @staticmethod
    def _reminder_overrides(reminders: Any) -> list:
        if reminders is None:
            return []
        if not isinstance(reminders, (list, tuple)):
            raise ValueError("reminders debe ser una lista de objetos {method, minutes}.")
        out = []
        for item in reminders:
            if isinstance(item, dict):
                method = str(item.get("method") or "popup").strip()
                minutes = int(item.get("minutes", 0))
            else:
                method, minutes = "popup", int(item)
            if method not in ("email", "popup"):
                raise ValueError("reminder.method debe ser 'email' o 'popup'.")
            if minutes < 0 or minutes > 40320:
                raise ValueError("reminder.minutes debe estar entre 0 y 40320 (4 semanas).")
            out.append({"method": method, "minutes": minutes})
        return out[:5]

    def _build_event_body(self, data: Dict[str, Any], partial: bool = False) -> dict:
        """Map snake_case tool arguments to a Google Calendar Events resource."""
        body: Dict[str, Any] = {}

        # Fields that map 1:1 (only sent when explicitly provided).
        simple = {
            "summary": "summary",
            "description": "description",
            "location": "location",
            "color_id": "colorId",
            "event_label_id": "eventLabelId",
            "visibility": "visibility",
            "transparency": "transparency",
            "status": "status",
            "event_type": "eventType",
            "sequence": "sequence",
            "anyone_can_add_self": "anyoneCanAddSelf",
            "guests_can_modify": "guestsCanModify",
            "guests_can_invite_others": "guestsCanInviteOthers",
            "guests_can_see_other_guests": "guestsCanSeeOtherGuests",
        }
        for arg, field in simple.items():
            if arg in data and data[arg] is not None:
                body[field] = data[arg]

        if not partial and data.get("event_id"):
            body["id"] = str(data["event_id"]).strip()

        # All-day vs timed events.
        has_start = "start" in data and data.get("start") is not None
        has_end = "end" in data and data.get("end") is not None
        if not partial and (not has_start or not has_end):
            raise ValueError("Crear un evento requiere 'start' y 'end'.")
        tz = str(data.get("time_zone") or "").strip()
        all_day = data.get("all_day")
        if has_start:
            body["start"] = self._event_time(str(data["start"]), tz, all_day)
        if has_end:
            body["end"] = self._event_time(str(data["end"]), tz, all_day)

        if "recurrence" in data and data["recurrence"] is not None:
            recurrence = data["recurrence"]
            if isinstance(recurrence, str):
                recurrence = [recurrence]
            body["recurrence"] = [str(r) for r in recurrence]
        if "attendees" in data and data["attendees"] is not None:
            body["attendees"] = [self._normalize_attendee(a) for a in data["attendees"]]

        if "use_default_reminders" in data or "reminders" in data:
            use_default = data.get("use_default_reminders")
            if use_default is True:
                body["reminders"] = {"useDefault": True}
            else:
                overrides = self._reminder_overrides(data.get("reminders"))
                body["reminders"] = {"useDefault": False, "overrides": overrides}

        if data.get("add_google_meet"):
            body["conferenceData"] = {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }
        elif data.get("conference_data") is not None:
            body["conferenceData"] = data["conference_data"]

        if data.get("attachments") is not None:
            attachments = []
            for att in data["attachments"]:
                if isinstance(att, str):
                    attachments.append({"fileUrl": att})
                elif isinstance(att, dict):
                    attachments.append({k: v for k, v in att.items() if v is not None})
                else:
                    raise ValueError("attachments debe ser una lista de URLs u objetos.")
            body["attachments"] = attachments

        for arg, field in (
            ("source", "source"),
            ("extended_properties", "extendedProperties"),
            ("focus_time_properties", "focusTimeProperties"),
            ("out_of_office_properties", "outOfOfficeProperties"),
            ("working_location_properties", "workingLocationProperties"),
            ("birthday_properties", "birthdayProperties"),
        ):
            if arg in data and data[arg] is not None:
                body[field] = data[arg]

        if not body:
            raise ValueError("No se enviaron campos para el evento.")
        return body

    @staticmethod
    def _event_to_dict(e: dict) -> dict:
        start = e.get("start") or {}
        end = e.get("end") or {}
        original = e.get("originalStartTime") or {}
        conference = e.get("conferenceData") or {}
        entry_points = conference.get("entryPoints") or []
        meet_link = e.get("hangoutLink", "")
        if not meet_link:
            meet_link = next(
                (ep.get("uri", "") for ep in entry_points if ep.get("entryPointType") == "video"),
                "",
            )
        attendees = []
        for a in e.get("attendees") or []:
            attendees.append({
                "email": a.get("email", ""),
                "display_name": a.get("displayName", ""),
                "response_status": a.get("responseStatus", ""),
                "optional": bool(a.get("optional")),
                "resource": bool(a.get("resource")),
                "organizer": bool(a.get("organizer")),
                "self": bool(a.get("self")),
                "comment": a.get("comment", ""),
                "additional_guests": a.get("additionalGuests", 0),
            })
        return {
            "id": e.get("id", ""),
            "status": e.get("status", ""),
            "html_link": e.get("htmlLink", ""),
            "summary": e.get("summary", ""),
            "description": e.get("description", ""),
            "location": e.get("location", ""),
            "start": start.get("dateTime") or start.get("date", ""),
            "end": end.get("dateTime") or end.get("date", ""),
            "start_date": start.get("date", ""),
            "end_date": end.get("date", ""),
            "all_day": bool(start.get("date")),
            "time_zone": start.get("timeZone", "") or e.get("timeZone", ""),
            "recurrence": e.get("recurrence") or [],
            "recurring_event_id": e.get("recurringEventId", ""),
            "original_start_time": (
                original.get("dateTime") or original.get("date", "")
            ),
            "attendees": attendees,
            "attendee_count": len(attendees),
            "organizer": e.get("organizer") or {},
            "creator": e.get("creator") or {},
            "reminders": e.get("reminders") or {},
            "conference_data": conference,
            "meet_link": meet_link,
            "visibility": e.get("visibility", ""),
            "transparency": e.get("transparency", ""),
            "color_id": e.get("colorId", ""),
            "event_label_id": e.get("eventLabelId", ""),
            "event_type": e.get("eventType", ""),
            "i_cal_uid": e.get("iCalUID", ""),
            "sequence": e.get("sequence", 0),
            "created": e.get("created", ""),
            "updated": e.get("updated", ""),
            "etag": e.get("etag", ""),
            "attachments": e.get("attachments") or [],
            "extended_properties": e.get("extendedProperties") or {},
            "source": e.get("source") or {},
            "guests_can_modify": e.get("guestsCanModify"),
            "guests_can_invite_others": e.get("guestsCanInviteOthers"),
            "guests_can_see_other_guests": e.get("guestsCanSeeOtherGuests"),
        }

    @staticmethod
    def _add_repeated(params: dict, key: str, values: Any):
        if values is None:
            return
        vals = values if isinstance(values, (list, tuple)) else [values]
        vals = [str(v) for v in vals if str(v)]
        if vals:
            params[key] = vals

    async def calendar_events(
        self,
        calendar_id: str = "primary",
        time_min: str = "",
        time_max: str = "",
        max_results: int = 0,
        page_token: str = "",
        sync_token: str = "",
        q: str = "",
        single_events: bool = True,
        order_by: str = "startTime",
        show_deleted: bool = False,
        show_hidden_invitations: bool = False,
        updated_min: str = "",
        event_types: Optional[list] = None,
        i_cal_uid: str = "",
        max_attendees: int = 0,
        private_extended_property: Any = None,
        shared_extended_property: Any = None,
        time_zone: str = "",
    ) -> dict:
        """List events, following every nextPageToken. max_results=0 means ALL."""
        calendar_id = self._calendar_id(calendar_id)
        target = max(0, int(max_results or 0))
        params: Dict[str, Any] = {}

        if sync_token:
            # Incremental sync: these filters are incompatible with syncToken.
            params["syncToken"] = sync_token
            if show_deleted:
                params["showDeleted"] = "true"
        else:
            time_min = self._query_time(time_min)
            time_max = self._query_time(time_max)
            updated_min = self._query_time(updated_min)
            if time_min:
                params["timeMin"] = time_min
            if time_max:
                params["timeMax"] = time_max
            if updated_min:
                params["updatedMin"] = updated_min
            if q:
                params["q"] = q
            if i_cal_uid:
                params["iCalUID"] = i_cal_uid
            if show_deleted:
                params["showDeleted"] = "true"
            self._add_repeated(params, "privateExtendedProperty", private_extended_property)
            self._add_repeated(params, "sharedExtendedProperty", shared_extended_property)

        params["singleEvents"] = "true" if single_events else "false"
        if show_hidden_invitations:
            params["showHiddenInvitations"] = "true"
        if max_attendees:
            params["maxAttendees"] = int(max_attendees)
        if time_zone:
            params["timeZone"] = time_zone
        self._add_repeated(params, "eventTypes", event_types)

        events: list = []
        pages = 0
        next_page = page_token or ""
        next_sync = ""
        truncated = False
        meta: Dict[str, Any] = {}

        while True:
            if next_page:
                params["pageToken"] = next_page
            remaining = target - len(events) if target else self.CAL_MAX_PAGE
            page_size = min(remaining, self.CAL_MAX_PAGE) if target else self.CAL_MAX_PAGE
            if page_size <= 0:
                truncated = bool(next_page)
                break
            params["maxResults"] = page_size
            try:
                data = await self._request(
                    "GET", f"{self.CAL_API}/calendars/{calendar_id}/events", params=params
                )
            except GoogleApiError as e:
                if e.status_code == 410 and sync_token:
                    raise RuntimeError(
                        "El sync_token expiró (410 GONE). Haz una sincronización completa "
                        "sin 'sync_token' y guarda el nuevo 'next_sync_token'."
                    ) from e
                raise
            if pages == 0:
                meta = {
                    "calendar_summary": data.get("summary", ""),
                    "calendar_description": data.get("description", ""),
                    "calendar_time_zone": data.get("timeZone", ""),
                    "access_role": data.get("accessRole", ""),
                    "default_reminders": data.get("defaultReminders") or [],
                }
            events.extend(data.get("items") or [])
            pages += 1
            next_page = data.get("nextPageToken", "") or ""
            if not next_page:
                next_sync = data.get("nextSyncToken", "") or ""
                break
            if target and len(events) >= target:
                truncated = True
                break
            if pages >= self.CAL_MAX_PAGES:
                truncated = True
                break

        # Google only returns nextSyncToken when orderBy is NOT used, so we sort
        # locally instead of asking the API to order the pages.
        if order_by:
            def _sort_key(ev: dict):
                if order_by == "updated":
                    return ev.get("updated", "")
                st = ev.get("start") or {}
                return st.get("dateTime") or st.get("date", "")
            events.sort(key=_sort_key)

        out = dict(meta)
        out.update({
            "calendar_id": calendar_id,
            "count": len(events),
            "events": [self._event_to_dict(e) for e in events],
            "pages": pages,
            "truncated": truncated,
            "next_page_token": next_page if truncated else "",
            "next_sync_token": next_sync,
            "max_results": target or "all",
        })
        return out

    async def calendar_event_get(
        self, event_id: str, calendar_id: str = "primary",
        time_zone: str = "", max_attendees: int = 0,
    ) -> dict:
        if not event_id:
            raise ValueError("event_id es obligatorio.")
        params: Dict[str, Any] = {}
        if time_zone:
            params["timeZone"] = time_zone
        if max_attendees:
            params["maxAttendees"] = int(max_attendees)
        data = await self._request(
            "GET", f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/{event_id}",
            params=params,
        )
        return self._event_to_dict(data)

    @staticmethod
    def _event_write_params(body: dict, send_updates: str = "", conference_data_version: int = 0,
                            max_attendees: int = 0) -> dict:
        params: Dict[str, Any] = {}
        if send_updates:
            params["sendUpdates"] = send_updates
        if conference_data_version or body.get("conferenceData"):
            params["conferenceDataVersion"] = int(conference_data_version or 1)
        if "attachments" in body:
            params["supportsAttachments"] = "true"
        if "eventLabelId" in body:
            params["eventLabelVersion"] = 1
        if max_attendees:
            params["maxAttendees"] = int(max_attendees)
        return params

    async def calendar_event_create(
        self, data: Dict[str, Any], calendar_id: str = "primary",
        send_updates: str = "", conference_data_version: int = 0,
    ) -> dict:
        body = self._build_event_body(data, partial=False)
        params = self._event_write_params(body, send_updates, conference_data_version)
        result = await self._request(
            "POST", f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events",
            params=params, json_body=body,
        )
        out = self._event_to_dict(result)
        out["operation"] = "created"
        return out

    async def calendar_event_update(
        self, event_id: str, data: Dict[str, Any], calendar_id: str = "primary",
        patch: bool = True, send_updates: str = "", conference_data_version: int = 0,
    ) -> dict:
        if not event_id:
            raise ValueError("event_id es obligatorio.")
        body = self._build_event_body(data, partial=True)
        params = self._event_write_params(body, send_updates, conference_data_version)
        method = "PATCH" if patch else "PUT"
        result = await self._request(
            method, f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/{event_id}",
            params=params, json_body=body,
        )
        out = self._event_to_dict(result)
        out["operation"] = "updated"
        return out

    async def calendar_event_delete(
        self, event_id: str, calendar_id: str = "primary", send_updates: str = "",
    ) -> dict:
        if not event_id:
            raise ValueError("event_id es obligatorio.")
        params = {"sendUpdates": send_updates} if send_updates else None
        await self._request(
            "DELETE", f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/{event_id}",
            params=params,
        )
        return {"id": event_id, "calendar_id": self._calendar_id(calendar_id), "status": "deleted"}

    async def calendar_event_move(
        self, event_id: str, destination_calendar_id: str,
        calendar_id: str = "primary", send_updates: str = "",
    ) -> dict:
        if not event_id or not destination_calendar_id:
            raise ValueError("event_id y destination_calendar_id son obligatorios.")
        params: Dict[str, Any] = {"destination": destination_calendar_id}
        if send_updates:
            params["sendUpdates"] = send_updates
        data = await self._request(
            "POST",
            f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/{event_id}/move",
            params=params,
        )
        out = self._event_to_dict(data)
        out["operation"] = "moved"
        out["destination_calendar_id"] = destination_calendar_id
        return out

    async def calendar_event_quick_add(
        self, text: str, calendar_id: str = "primary", send_updates: str = "",
    ) -> dict:
        if not text.strip():
            raise ValueError("text es obligatorio.")
        params: Dict[str, Any] = {"text": text}
        if send_updates:
            params["sendUpdates"] = send_updates
        data = await self._request(
            "POST", f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/quickAdd",
            params=params,
        )
        out = self._event_to_dict(data)
        out["operation"] = "created"
        return out

    async def calendar_event_instances(
        self, event_id: str, calendar_id: str = "primary",
        time_min: str = "", time_max: str = "", max_results: int = 0,
        page_token: str = "", show_deleted: bool = False,
        original_start: str = "", max_attendees: int = 0, time_zone: str = "",
    ) -> dict:
        if not event_id:
            raise ValueError("event_id es obligatorio.")
        target = max(0, int(max_results or 0))
        base: Dict[str, Any] = {}
        time_min = self._query_time(time_min)
        time_max = self._query_time(time_max)
        if time_min:
            base["timeMin"] = time_min
        if time_max:
            base["timeMax"] = time_max
        if show_deleted:
            base["showDeleted"] = "true"
        if original_start:
            base["originalStart"] = original_start
        if max_attendees:
            base["maxAttendees"] = int(max_attendees)
        if time_zone:
            base["timeZone"] = time_zone

        instances: list = []
        pages = 0
        next_page = page_token or ""
        truncated = False
        while True:
            params = dict(base)
            if next_page:
                params["pageToken"] = next_page
            remaining = target - len(instances) if target else self.CAL_MAX_PAGE
            page_size = min(remaining, self.CAL_MAX_PAGE) if target else self.CAL_MAX_PAGE
            if page_size <= 0:
                truncated = bool(next_page)
                break
            params["maxResults"] = page_size
            data = await self._request(
                "GET",
                f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}/events/{event_id}/instances",
                params=params,
            )
            instances.extend(data.get("items") or [])
            pages += 1
            next_page = data.get("nextPageToken", "") or ""
            if not next_page:
                break
            if target and len(instances) >= target:
                truncated = True
                break
            if pages >= self.CAL_MAX_PAGES:
                truncated = True
                break
        return {
            "event_id": event_id,
            "calendar_id": self._calendar_id(calendar_id),
            "count": len(instances),
            "instances": [self._event_to_dict(e) for e in instances],
            "pages": pages,
            "truncated": truncated,
            "next_page_token": next_page if truncated else "",
        }

    # ---- Calendar list / calendars ----
    @staticmethod
    def _calendar_entry_to_dict(c: dict) -> dict:
        return {
            "id": c.get("id", ""),
            "summary": c.get("summary", ""),
            "summary_override": c.get("summaryOverride", ""),
            "description": c.get("description", ""),
            "location": c.get("location", ""),
            "time_zone": c.get("timeZone", ""),
            "color_id": c.get("colorId", ""),
            "background_color": c.get("backgroundColor", ""),
            "foreground_color": c.get("foregroundColor", ""),
            "selected": c.get("selected"),
            "hidden": c.get("hidden"),
            "access_role": c.get("accessRole", ""),
            "primary": bool(c.get("primary")),
            "deleted": bool(c.get("deleted")),
            "default_reminders": c.get("defaultReminders") or [],
            "notification_settings": c.get("notificationSettings") or {},
        }

    async def calendar_list(
        self, max_results: int = 0, page_token: str = "", sync_token: str = "",
        min_access_role: str = "", show_deleted: bool = False, show_hidden: bool = False,
    ) -> dict:
        target = max(0, int(max_results or 0))
        params: Dict[str, Any] = {}
        if sync_token:
            params["syncToken"] = sync_token
            if show_deleted:
                params["showDeleted"] = "true"
        else:
            if min_access_role:
                params["minAccessRole"] = min_access_role
            if show_deleted:
                params["showDeleted"] = "true"
            if show_hidden:
                params["showHidden"] = "true"
        entries: list = []
        pages = 0
        next_page = page_token or ""
        next_sync = ""
        truncated = False
        while True:
            if next_page:
                params["pageToken"] = next_page
            remaining = target - len(entries) if target else 250
            page_size = min(remaining, 250) if target else 250
            if page_size <= 0:
                truncated = bool(next_page)
                break
            params["maxResults"] = page_size
            data = await self._request("GET", f"{self.CAL_API}/users/me/calendarList", params=params)
            entries.extend(data.get("items") or [])
            pages += 1
            next_page = data.get("nextPageToken", "") or ""
            if not next_page:
                next_sync = data.get("nextSyncToken", "") or ""
                break
            if target and len(entries) >= target:
                truncated = True
                break
            if pages >= self.CAL_MAX_PAGES:
                truncated = True
                break
        return {
            "count": len(entries),
            "calendars": [self._calendar_entry_to_dict(c) for c in entries],
            "pages": pages,
            "truncated": truncated,
            "next_page_token": next_page if truncated else "",
            "next_sync_token": next_sync,
        }

    async def calendar_get(self, calendar_id: str = "primary") -> dict:
        data = await self._request("GET", f"{self.CAL_API}/calendars/{self._calendar_id(calendar_id)}")
        return {
            "id": data.get("id", ""),
            "summary": data.get("summary", ""),
            "description": data.get("description", ""),
            "location": data.get("location", ""),
            "time_zone": data.get("timeZone", ""),
            "etag": data.get("etag", ""),
            "conference_properties": data.get("conferenceProperties") or {},
        }

    async def calendar_create_calendar(
        self, summary: str, description: str = "", location: str = "", time_zone: str = "",
    ) -> dict:
        if not summary.strip():
            raise ValueError("summary es obligatorio.")
        body: Dict[str, Any] = {"summary": summary}
        if description:
            body["description"] = description
        if location:
            body["location"] = location
        if time_zone:
            body["timeZone"] = time_zone
        data = await self._request("POST", f"{self.CAL_API}/calendars", json_body=body)
        return {
            "id": data.get("id", ""),
            "summary": data.get("summary", summary),
            "description": data.get("description", ""),
            "location": data.get("location", ""),
            "time_zone": data.get("timeZone", ""),
            "status": "created",
        }

    async def calendar_update_calendar(
        self, calendar_id: str, summary: Optional[str] = None,
        description: Optional[str] = None, location: Optional[str] = None,
        time_zone: Optional[str] = None, patch: bool = True,
    ) -> dict:
        cid = self._calendar_id(calendar_id)
        if cid == "primary":
            raise ValueError("No se puede modificar 'primary'; usa el id real del calendario.")
        body: Dict[str, Any] = {}
        for value, field in ((summary, "summary"), (description, "description"),
                             (location, "location"), (time_zone, "timeZone")):
            if value is not None:
                body[field] = value
        if not body:
            raise ValueError("No hay campos para actualizar.")
        method = "PATCH" if patch else "PUT"
        data = await self._request(method, f"{self.CAL_API}/calendars/{cid}", json_body=body)
        return {
            "id": data.get("id", cid),
            "summary": data.get("summary", ""),
            "description": data.get("description", ""),
            "location": data.get("location", ""),
            "time_zone": data.get("timeZone", ""),
            "status": "updated",
        }

    async def calendar_delete_calendar(self, calendar_id: str) -> dict:
        cid = self._calendar_id(calendar_id)
        if cid == "primary":
            raise ValueError("No se puede borrar el calendario 'primary'.")
        await self._request("DELETE", f"{self.CAL_API}/calendars/{cid}")
        return {"id": cid, "status": "deleted"}

    async def calendar_clear(self, calendar_id: str = "primary") -> dict:
        cid = self._calendar_id(calendar_id)
        await self._request("POST", f"{self.CAL_API}/calendars/{cid}/clear")
        return {"id": cid, "status": "cleared"}

    async def calendar_list_update(
        self, calendar_id: str, default_reminders: Optional[list] = None,
        color_id: Optional[str] = None, selected: Optional[bool] = None,
        hidden: Optional[bool] = None, summary_override: Optional[str] = None,
        background_color: Optional[str] = None, foreground_color: Optional[str] = None,
        color_rgb_format: bool = False,
    ) -> dict:
        """Update a CalendarList entry, including per-calendar default reminders."""
        cid = self._calendar_id(calendar_id)
        body: Dict[str, Any] = {}
        if default_reminders is not None:
            body["defaultReminders"] = self._reminder_overrides(default_reminders)
        if color_id is not None:
            body["colorId"] = color_id
        if selected is not None:
            body["selected"] = bool(selected)
        if hidden is not None:
            body["hidden"] = bool(hidden)
        if summary_override is not None:
            body["summaryOverride"] = summary_override
        if background_color is not None:
            body["backgroundColor"] = background_color
        if foreground_color is not None:
            body["foregroundColor"] = foreground_color
        if not body:
            raise ValueError("No hay campos para actualizar en la lista de calendarios.")
        params = {"colorRgbFormat": "true"} if color_rgb_format or background_color or foreground_color else None
        data = await self._request(
            "PATCH", f"{self.CAL_API}/users/me/calendarList/{cid}",
            params=params, json_body=body,
        )
        return self._calendar_entry_to_dict(data)

    # ---- Free/busy, colors, settings ----
    async def calendar_freebusy(
        self, calendar_ids: Optional[list], time_min: str, time_max: str,
        time_zone: str = "", group_expansion_max: int = 0,
        calendar_expansion_max: int = 0,
    ) -> dict:
        if not time_min or not time_max:
            raise ValueError("time_min y time_max son obligatorios.")
        ids = calendar_ids or ["primary"]
        body: Dict[str, Any] = {
            "timeMin": self._query_time(time_min),
            "timeMax": self._query_time(time_max),
            "items": [{"id": self._calendar_id(c)} for c in ids],
        }
        if time_zone:
            body["timeZone"] = time_zone
        if group_expansion_max:
            body["groupExpansionMax"] = int(group_expansion_max)
        if calendar_expansion_max:
            body["calendarExpansionMax"] = int(calendar_expansion_max)
        data = await self._request("POST", f"{self.CAL_API}/freeBusy", json_body=body)
        return {
            "time_min": data.get("timeMin", body["timeMin"]),
            "time_max": data.get("timeMax", body["timeMax"]),
            "calendars": data.get("calendars") or {},
            "groups": data.get("groups") or {},
            "kind": data.get("kind", ""),
        }

    async def calendar_colors(self) -> dict:
        data = await self._request("GET", f"{self.CAL_API}/colors")
        return {"calendar": data.get("calendar") or {}, "event": data.get("event") or {}}

    async def calendar_settings(self, setting_id: str = "") -> Any:
        if setting_id:
            data = await self._request("GET", f"{self.CAL_API}/users/me/settings/{setting_id}")
            return {"id": data.get("id", setting_id), "value": data.get("value", "")}
        settings: list = []
        page_token = ""
        while True:
            params: Dict[str, Any] = {"maxResults": 250}
            if page_token:
                params["pageToken"] = page_token
            data = await self._request("GET", f"{self.CAL_API}/users/me/settings", params=params)
            settings.extend(data.get("items") or [])
            page_token = data.get("nextPageToken", "") or ""
            if not page_token:
                break
        return {"count": len(settings),
                "settings": [{"id": s.get("id", ""), "value": s.get("value", "")} for s in settings]}

    # ---- ACL (sharing) ----
    async def calendar_acl_list(self, calendar_id: str = "primary") -> dict:
        cid = self._calendar_id(calendar_id)
        rules: list = []
        page_token = ""
        while True:
            params: Dict[str, Any] = {"maxResults": 100}
            if page_token:
                params["pageToken"] = page_token
            data = await self._request("GET", f"{self.CAL_API}/calendars/{cid}/acl", params=params)
            rules.extend(data.get("items") or [])
            page_token = data.get("nextPageToken", "") or ""
            if not page_token:
                break
        return {
            "calendar_id": cid,
            "count": len(rules),
            "rules": [{
                "id": r.get("id", ""),
                "role": r.get("role", ""),
                "scope": r.get("scope") or {},
                "etag": r.get("etag", ""),
            } for r in rules],
        }

    @staticmethod
    def _acl_body(role: str, scope_type: str, scope_value: str) -> dict:
        if role not in ("freeBusyReader", "reader", "writer", "owner"):
            raise ValueError("role debe ser freeBusyReader, reader, writer u owner.")
        if scope_type not in ("user", "group", "domain", "default"):
            raise ValueError("scope_type debe ser user, group, domain o default.")
        scope: Dict[str, Any] = {"type": scope_type}
        if scope_type != "default":
            if not scope_value.strip():
                raise ValueError("scope_value es obligatorio para user/group/domain.")
            scope["value"] = scope_value.strip()
        return {"role": role, "scope": scope}

    async def calendar_acl_add(
        self, calendar_id: str, role: str, scope_type: str, scope_value: str = "",
        send_notifications: bool = False,
    ) -> dict:
        cid = self._calendar_id(calendar_id)
        body = self._acl_body(role, scope_type, scope_value)
        params = {"sendNotifications": "true"} if send_notifications else None
        data = await self._request(
            "POST", f"{self.CAL_API}/calendars/{cid}/acl", params=params, json_body=body
        )
        return {"id": data.get("id", ""), "role": data.get("role", ""),
                "scope": data.get("scope") or {}, "status": "created"}

    async def calendar_acl_update(
        self, calendar_id: str, rule_id: str, role: str, scope_type: str,
        scope_value: str = "", send_notifications: bool = False,
    ) -> dict:
        if not rule_id:
            raise ValueError("rule_id es obligatorio.")
        cid = self._calendar_id(calendar_id)
        body = self._acl_body(role, scope_type, scope_value)
        params = {"sendNotifications": "true"} if send_notifications else None
        data = await self._request(
            "PATCH", f"{self.CAL_API}/calendars/{cid}/acl/{rule_id}", params=params, json_body=body
        )
        return {"id": data.get("id", rule_id), "role": data.get("role", ""),
                "scope": data.get("scope") or {}, "status": "updated"}

    async def calendar_acl_delete(self, calendar_id: str, rule_id: str) -> dict:
        if not rule_id:
            raise ValueError("rule_id es obligatorio.")
        cid = self._calendar_id(calendar_id)
        await self._request("DELETE", f"{self.CAL_API}/calendars/{cid}/acl/{rule_id}")
        return {"id": rule_id, "calendar_id": cid, "status": "deleted"}

    # ---- Push notification channels (events.watch) ----
    async def calendar_watch_events(
        self, calendar_id: str = "primary", address: str = "",
        channel_id: str = "", token: str = "", ttl_seconds: int = 2592000,
        event_types: Optional[list] = None,
    ) -> dict:
        if not address:
            raise ValueError("address es obligatorio (URL HTTPS pública que recibirá los webhooks).")
        cid = self._calendar_id(calendar_id)
        body: Dict[str, Any] = {
            "id": channel_id or uuid.uuid4().hex,
            "type": "web_hook",
            "address": address,
        }
        if token:
            body["token"] = token
        if ttl_seconds:
            # Google Calendar accepts up to 30 days (2592000s) for a watch channel;
            # anything above that is silently clamped.
            body["params"] = {"ttl": str(min(int(ttl_seconds), 2592000))}
        params: Dict[str, Any] = {}
        self._add_repeated(params, "eventTypes", event_types)
        data = await self._request(
            "POST", f"{self.CAL_API}/calendars/{cid}/events/watch",
            params=params or None, json_body=body,
        )
        return {
            "channel_id": data.get("id", body["id"]),
            "resource_id": data.get("resourceId", ""),
            "resource_uri": data.get("resourceUri", ""),
            "token": data.get("token", token),
            "expiration": data.get("expiration", 0),
            "calendar_id": cid,
            "address": address,
            "status": "watching",
        }

    async def calendar_stop_channel(self, channel_id: str, resource_id: str) -> dict:
        if not channel_id or not resource_id:
            raise ValueError("channel_id y resource_id son obligatorios para detener el canal.")
        await self._request(
            "POST", f"{self.CAL_API}/channels/stop",
            json_body={"id": channel_id, "resourceId": resource_id},
        )
        return {"channel_id": channel_id, "status": "stopped"}

    # ---- Drive ----
    async def _request_bytes(self, method: str, url: str, *, params: Optional[dict] = None) -> bytes:
        token = await self._get_access_token()
        h = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.request(method, url, params=params, headers=h)
            if res.status_code >= 400:
                raise RuntimeError(f"Google API error ({res.status_code}): {res.text[:300]}")
            return res.content

    async def drive_list(self, query: str = "", page_size: int = 20, order_by: str = "modifiedTime desc") -> list:
        params: Dict[str, Any] = {
            "pageSize": max(1, min(int(page_size or 20), 100)),
            "orderBy": order_by or "modifiedTime desc",
            "fields": "files(id,name,mimeType,size,modifiedTime,parents,webViewLink)",
        }
        if query:
            params["q"] = query
        data = await self._request("GET", f"{self.DRIVE_API}/files", params=params)
        return [
            {
                "id": f.get("id"),
                "name": f.get("name", ""),
                "mimeType": f.get("mimeType", ""),
                "size": f.get("size"),
                "modifiedTime": f.get("modifiedTime", ""),
                "parents": f.get("parents", []),
                "webViewLink": f.get("webViewLink", ""),
            }
            for f in data.get("files", [])
        ]

    async def drive_get(self, file_id: str) -> dict:
        data = await self._request(
            "GET", f"{self.DRIVE_API}/files/{file_id}",
            params={"fields": "id,name,mimeType,size,modifiedTime,createdTime,parents,owners,webViewLink,webContentLink"},
        )
        return {
            "id": data.get("id"),
            "name": data.get("name", ""),
            "mimeType": data.get("mimeType", ""),
            "size": data.get("size"),
            "modifiedTime": data.get("modifiedTime", ""),
            "createdTime": data.get("createdTime", ""),
            "parents": data.get("parents", []),
            "owners": [o.get("emailAddress", "") for o in data.get("owners", []) or []],
            "webViewLink": data.get("webViewLink", ""),
            "webContentLink": data.get("webContentLink", ""),
        }

    async def drive_download(self, file_id: str) -> dict:
        meta = await self.drive_get(file_id)
        mime = meta.get("mimeType", "")
        # Documentos nativos de Google no admiten alt=media: se exportan.
        export_mime = ""
        if mime == "application/vnd.google-apps.document":
            export_mime = "text/plain"
        elif mime == "application/vnd.google-apps.spreadsheet":
            export_mime = "text/csv"
        elif mime == "application/vnd.google-apps.presentation":
            export_mime = "text/plain"
        try:
            if export_mime:
                raw = await self._request_bytes(
                    "GET", f"{self.DRIVE_API}/files/{file_id}/export", params={"mimeType": export_mime}
                )
                filename = (meta.get("name") or "documento") + ("csv" if export_mime == "text/csv" else ".txt")
            else:
                raw = await self._request_bytes("GET", f"{self.DRIVE_API}/files/{file_id}", params={"alt": "media"})
                filename = meta.get("name") or "archivo"
        except Exception as e:
            return {"ok": False, "message": f"No se pudo descargar: {e}", "meta": meta}
        if len(raw) > 4 * 1024 * 1024:
            return {"ok": False, "message": f"Archivo demasiado grande ({len(raw)} bytes > 4 MB).", "meta": meta, "size": len(raw)}
        return {
            "ok": True,
            "filename": filename,
            "mimeType": export_mime or mime,
            "size": len(raw),
            "data": base64.b64encode(raw).decode("ascii"),
            "meta": meta,
        }

    async def drive_create_folder(self, name: str, parent_id: str = "") -> dict:
        body: Dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            body["parents"] = [parent_id]
        data = await self._request("POST", f"{self.DRIVE_API}/files", params={"fields": "id,name,mimeType"}, json_body=body)
        return {"id": data.get("id"), "name": data.get("name", name), "mimeType": data.get("mimeType", ""), "status": "created"}

    async def drive_upload(self, name: str, data_b64: str = "", content_text: str = "",
                           mime_type: str = "", parent_id: str = "") -> dict:
        metadata: Dict[str, Any] = {"name": name, "mimeType": mime_type or "application/octet-stream"}
        if parent_id:
            metadata["parents"] = [parent_id]
        if not content_text and not data_b64:
            # Sin contenido: solo crea el archivo por metadatos (sirve para
            # Docs/Sheets/Slides nativos y carpetas lógicas).
            data = await self._request("POST", f"{self.DRIVE_API}/files",
                                       params={"fields": "id,name,mimeType,size"}, json_body=metadata)
            return {"id": data.get("id"), "name": data.get("name", name),
                    "mimeType": data.get("mimeType", ""), "size": data.get("size"), "status": "created"}
        if content_text:
            raw = content_text.encode("utf-8")
            metadata["mimeType"] = mime_type or "text/plain"
        else:
            try:
                raw = base64.b64decode(data_b64 + "=" * (-len(data_b64) % 4))
            except Exception as e:
                raise RuntimeError(f"data base64 inválido: {e}")
        if len(raw) > 10 * 1024 * 1024:
            raise RuntimeError(f"Archivo demasiado grande ({len(raw)} bytes > 10 MB).")
        boundary = "vpsmcp" + uuid.uuid4().hex[:12]
        meta_json = json.dumps(metadata).encode("utf-8")
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
            + meta_json + b"\r\n"
            + f"--{boundary}\r\nContent-Type: {metadata['mimeType']}\r\n\r\n".encode()
            + raw + b"\r\n"
            + f"--{boundary}--\r\n".encode()
        )
        token = await self._get_access_token()
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.post(
                self.DRIVE_UPLOAD_API,
                params={"uploadType": "multipart", "fields": "id,name,mimeType,size"},
                content=body,
                headers={"Authorization": f"Bearer {token}", "Content-Type": f'multipart/related; boundary="{boundary}"'},
            )
            if res.status_code >= 400:
                raise RuntimeError(f"Google API error ({res.status_code}): {res.text[:300]}")
            data = res.json() if res.content else {}
        return {"id": data.get("id"), "name": data.get("name", name), "mimeType": data.get("mimeType", ""), "size": data.get("size"), "status": "uploaded"}

    async def drive_delete(self, file_id: str) -> dict:
        await self._request("DELETE", f"{self.DRIVE_API}/files/{file_id}")
        return {"id": file_id, "status": "deleted"}

    # ---- Contacts (People API, solo lectura) ----
    @staticmethod
    def _person_to_dict(p: dict) -> dict:
        names = p.get("names", []) or []
        emails = [e.get("value", "") for e in (p.get("emailAddresses", []) or []) if e.get("value")]
        phones = [t.get("value", "") for t in (p.get("phoneNumbers", []) or []) if t.get("value")]
        orgs = [o.get("name", "") for o in (p.get("organizations", []) or []) if o.get("name")]
        return {
            "resourceName": p.get("resourceName", ""),
            "name": names[0].get("displayName", "") if names else "",
            "emails": emails,
            "phones": phones,
            "organizations": orgs,
        }

    async def contacts_search(self, query: str, page_size: int = 10) -> list:
        data = await self._request(
            "GET", f"{self.PEOPLE_API}/people:searchContacts",
            params={
                "query": query,
                "readMask": "names,emailAddresses,phoneNumbers,organizations",
                "pageSize": max(1, min(int(page_size or 10), 30)),
            },
        )
        return [self._person_to_dict(r.get("person", {})) for r in data.get("results", [])]

    async def contacts_list(self, page_size: int = 20) -> list:
        data = await self._request(
            "GET", f"{self.PEOPLE_API}/people/me/connections",
            params={
                "personFields": "names,emailAddresses,phoneNumbers,organizations",
                "pageSize": max(1, min(int(page_size or 20), 100)),
            },
        )
        return [self._person_to_dict(p) for p in data.get("connections", [])]

    # ---- Sheets ----
    async def sheets_info(self, spreadsheet_id: str) -> dict:
        data = await self._request(
            "GET", f"{self.SHEETS_API}/{spreadsheet_id}",
            params={"fields": "spreadsheetId,properties.title,sheets.properties.title,sheets.properties.gridProperties"},
        )
        return {
            "id": data.get("spreadsheetId"),
            "title": (data.get("properties") or {}).get("title", ""),
            "tabs": [(s.get("properties") or {}).get("title", "") for s in data.get("sheets", [])],
        }

    async def sheets_read(self, spreadsheet_id: str, cell_range: str) -> dict:
        data = await self._request("GET", f"{self.SHEETS_API}/{spreadsheet_id}/values/{cell_range}")
        return {"range": data.get("range", cell_range), "values": data.get("values", [])}

    async def sheets_append(self, spreadsheet_id: str, cell_range: str, values: list) -> dict:
        data = await self._request(
            "POST", f"{self.SHEETS_API}/{spreadsheet_id}/values/{cell_range}:append",
            params={"valueInputOption": "USER_ENTERED"},
            json_body={"majorDimension": "ROWS", "values": values},
        )
        updates = data.get("updates", {}) or {}
        return {"updatedRange": updates.get("updatedRange", ""), "updatedCells": updates.get("updatedCells", 0), "status": "appended"}

    async def sheets_update(self, spreadsheet_id: str, cell_range: str, values: list) -> dict:
        data = await self._request(
            "PUT", f"{self.SHEETS_API}/{spreadsheet_id}/values/{cell_range}",
            params={"valueInputOption": "USER_ENTERED"},
            json_body={"majorDimension": "ROWS", "values": values},
        )
        return {"updatedRange": data.get("updatedRange", ""), "updatedCells": data.get("updatedCells", 0), "status": "updated"}

    # ---- Docs ----
    @staticmethod
    def _doc_to_text(doc: dict) -> str:
        parts = []
        for el in ((doc.get("body") or {}).get("content") or []):
            para = el.get("paragraph") or {}
            for pel in para.get("elements") or []:
                text_run = pel.get("textRun") or {}
                if text_run.get("content"):
                    parts.append(text_run["content"])
        return "".join(parts)

    async def docs_get(self, document_id: str) -> dict:
        data = await self._request("GET", f"{self.DOCS_API}/{document_id}", params={"fields": "documentId,title,body"})
        text = self._doc_to_text(data)
        capped = len(text) > 8000
        return {
            "id": data.get("documentId"),
            "title": data.get("title", ""),
            "chars": len(text),
            "truncated": capped,
            "text": text[:8000] if capped else text,
        }

    async def docs_append(self, document_id: str, text: str) -> dict:
        meta = await self._request("GET", f"{self.DOCS_API}/{document_id}", params={"fields": "body.content.endIndex"})
        content = ((meta.get("body") or {}).get("content") or [])
        end_index = (content[-1].get("endIndex") if content else 2) or 2
        if not text.endswith("\n"):
            text = text + "\n"
        data = await self._request(
            "POST", f"{self.DOCS_API}/{document_id}:batchUpdate",
            json_body={"requests": [{"insertText": {"location": {"index": max(end_index - 1, 1)}, "text": text}}]},
        )
        replies = data.get("replies", []) or []
        return {"id": document_id, "status": "appended", "chars_added": len(text), "replies": len(replies)}

    # ---- Photos (Library API, solo lectura) ----
    @staticmethod
    def _photo_to_dict(m: dict) -> dict:
        meta = m.get("mediaMetadata") or {}
        return {
            "id": m.get("id", ""),
            "description": m.get("description", ""),
            "mimeType": m.get("mimeType", ""),
            "creationTime": meta.get("creationTime", ""),
            "width": meta.get("width", ""),
            "height": meta.get("height", ""),
            "productUrl": m.get("productUrl", ""),
            # baseUrl caduca (~60 min): sirve para ver/descargar la imagen directamente.
            "baseUrl": m.get("baseUrl", ""),
        }

    async def photos_list(self, page_size: int = 20) -> dict:
        data = await self._request(
            "GET", f"{self.PHOTOS_API}/mediaItems",
            params={"pageSize": max(1, min(int(page_size or 20), 100))},
        )
        return {"items": [self._photo_to_dict(m) for m in data.get("mediaItems", [])],
                "nextPageToken": data.get("nextPageToken", "")}

    async def photos_get(self, media_item_id: str) -> dict:
        data = await self._request("GET", f"{self.PHOTOS_API}/mediaItems/{media_item_id}")
        return self._photo_to_dict(data)

    async def photos_search(self, year: int = 0, month: int = 0, day: int = 0,
                            content_category: str = "", media_type: str = "ALL_MEDIA",
                            page_size: int = 20) -> dict:
        body: Dict[str, Any] = {"pageSize": max(1, min(int(page_size or 20), 100))}
        filters: Dict[str, Any] = {}
        if year:
            date: Dict[str, int] = {"year": int(year)}
            if month:
                date["month"] = int(month)
            if day:
                date["day"] = int(day)
            filters["dateFilter"] = {"dates": [date]}
        if content_category:
            filters["contentFilter"] = {"includedContentCategories": [content_category.upper()]}
        if media_type and media_type.upper() != "ALL_MEDIA":
            filters["mediaTypeFilter"] = {"mediaTypes": [media_type.upper()]}
        if filters:
            body["filters"] = filters
        data = await self._request("POST", f"{self.PHOTOS_API}/mediaItems:search", json_body=body)
        return {"items": [self._photo_to_dict(m) for m in data.get("mediaItems", [])],
                "nextPageToken": data.get("nextPageToken", "")}

    async def photos_albums(self, page_size: int = 20) -> dict:
        data = await self._request(
            "GET", f"{self.PHOTOS_API}/albums",
            params={"pageSize": max(1, min(int(page_size or 20), 50))},
        )
        return {"albums": [
            {"id": a.get("id", ""), "title": a.get("title", ""),
             "items": a.get("totalMediaItems", ""), "url": a.get("productUrl", "")}
            for a in data.get("albums", [])
        ]}

    async def test_connection(self) -> Dict[str, Any]:
        try:
            await self._get_access_token()
            return {"ok": True, "message": "Google OAuth token válido.", "details": {}}
        except Exception as e:
            return {"ok": False, "message": f"Error de conexión con Google: {e}", "details": {"error": str(e)}}

    # ---- helpers ----
    @staticmethod
    def _decode_body(payload: dict) -> str:
        parts = []
        if payload.get("body", {}).get("data"):
            parts.append(base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore"))
        for p in payload.get("parts", []) or []:
            if p.get("mimeType") in ("text/plain", "text/html") and p.get("body", {}).get("data"):
                parts.append(base64.urlsafe_b64decode(p["body"]["data"]).decode("utf-8", errors="ignore"))
            else:
                parts.append(GoogleClient._decode_body(p))
        return "\n".join(p for p in parts if p)

    @staticmethod
    def _build_mime(to: str, subject: str, body: str, cc: str = "", bcc: str = "", attachments: Optional[list] = None, from_addr: str = "") -> str:
        import mimetypes
        attachments = attachments or []
        boundary = "vpsmcp" + uuid.uuid4().hex[:12]
        lines = [f"From: {from_addr.strip()}" if from_addr and from_addr.strip() else "From: me", f"To: {to}"]
        if cc:
            lines.append(f"Cc: {cc}")
        if bcc:
            lines.append(f"Bcc: {bcc}")
        lines += [
            "Subject: " + subject[:998],
            "MIME-Version: 1.0",
            f"Content-Type: multipart/mixed; boundary=\"{boundary}\"",
            "",
            f"--{boundary}",
            "Content-Type: text/plain; charset=UTF-8",
            "",
            body,
        ]
        for att in attachments:
            filename = att.get("filename", "archivo")
            mime_type = att.get("mimeType") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
            data = att.get("data", "")
            # Gmail raw expects URL-safe base64.
            try:
                raw_b64 = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            except Exception:
                raw_b64 = data.encode("latin-1", errors="ignore")
            lines += [
                f"--{boundary}",
                f"Content-Type: {mime_type}",
                "Content-Transfer-Encoding: base64",
                f"Content-Disposition: attachment; filename=\"{filename}\"",
                "",
                base64.b64encode(raw_b64).decode(),
            ]
        lines += [f"--{boundary}--", ""]
        return "\r\n".join(lines)
