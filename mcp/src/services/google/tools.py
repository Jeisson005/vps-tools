_ACCOUNT = {
    "type": "string",
    "description": "Nombre/alias de la cuenta Google a usar. Omitir para usar la cuenta principal. "
                   "Ver cuentas con 'google_list_accounts'.",
}

_CALENDAR_ID = {
    "type": "string",
    "description": "Calendar id (default 'primary'). Discover ids with 'google_calendar_list'.",
}
_EVENT_ID = {"type": "string", "description": "Calendar event id."}
_TIME_ZONE = {
    "type": "string",
    "description": "IANA time zone (e.g. America/Bogota, Europe/Madrid).",
}
_SEND_UPDATES = {
    "type": "string",
    "enum": ["all", "externalOnly", "none"],
    "description": "Whether Google sends invitation updates/emails (default none).",
}
_ATTENDEES = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "email": {"type": "string"},
            "displayName": {"type": "string"},
            "optional": {"type": "boolean"},
            "responseStatus": {"type": "string", "enum": ["needsAction", "declined", "tentative", "accepted"]},
            "resource": {"type": "boolean"},
            "comment": {"type": "string"},
            "additionalGuests": {"type": "integer"},
        },
        "required": ["email"],
    },
    "description": "Attendees (objects with email + optional displayName/optional/responseStatus). Plain email strings are also accepted.",
}
_REMINDERS = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "method": {"type": "string", "enum": ["popup", "email"], "description": "popup = push/local notification; email = email reminder."},
            "minutes": {"type": "integer", "description": "Minutes before the event start (0-40320)."},
        },
        "required": ["method", "minutes"],
    },
    "description": "Custom event reminders/notifications (max 5). Example: [{'method':'popup','minutes':15},{'method':'email','minutes':1440}].",
}

# Full event feature set shared by create/update. Explicit keys in each tool
# schema override these defaults.
_EVENT_FIELDS = {
    "calendar_id": _CALENDAR_ID,
    "send_updates": _SEND_UPDATES,
    "summary": {"type": "string", "description": "Event title."},
    "description": {"type": "string", "description": "Event description (HTML allowed). Empty string clears it on update."},
    "location": {"type": "string", "description": "Free-form location."},
    "start": {"type": "string", "description": "RFC3339 datetime with offset (or pass time_zone). For all-day use 'YYYY-MM-DD'."},
    "end": {"type": "string", "description": "RFC3339 datetime. For all-day use the EXCLUSIVE end date ('YYYY-MM-DD')."},
    "all_day": {"type": "boolean", "description": "Force all-day (true) or timed (false). Auto-detected from a date-only value."},
    "time_zone": _TIME_ZONE,
    "attendees": _ATTENDEES,
    "reminders": _REMINDERS,
    "use_default_reminders": {"type": "boolean", "description": "true = use the calendar's default reminders. false + reminders=[] = no notifications."},
    "recurrence": {"type": "array", "items": {"type": "string"}, "description": "RFC5545 lines, e.g. ['RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=16']."},
    "add_google_meet": {"type": "boolean", "description": "Create a Google Meet conference for the event."},
    "conference_data": {"type": "object", "description": "Advanced raw ConferenceData (normally use add_google_meet)."},
    "visibility": {"type": "string", "enum": ["default", "public", "private", "confidential"]},
    "transparency": {"type": "string", "enum": ["opaque", "transparent"], "description": "opaque = busy; transparent = free."},
    "status": {"type": "string", "enum": ["confirmed", "tentative"], "description": "Event status (cancelled is done by deleting)."},
    "color_id": {"type": "string", "description": "Event color id (see google_calendar_colors)."},
    "event_label_id": {"type": "string", "description": "Newer event label id (supersedes color_id)."},
    "event_type": {"type": "string", "enum": ["default", "focusTime", "outOfOffice", "workingLocation", "birthday"], "description": "Special event type (immutable after creation)."},
    "attachments": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "fileUrl": {"type": "string"},
                "title": {"type": "string"},
                "mimeType": {"type": "string"},
            },
            "required": ["fileUrl"],
        },
        "description": "File attachments (Drive links). Empty array clears them.",
    },
    "source": {"type": "object", "description": "Source object: {title, url}."},
    "extended_properties": {"type": "object", "description": "Extended properties: {private: {...}, shared: {...}}."},
    "guests_can_modify": {"type": "boolean"},
    "guests_can_invite_others": {"type": "boolean"},
    "guests_can_see_other_guests": {"type": "boolean"},
    "anyone_can_add_self": {"type": "boolean"},
    "sequence": {"type": "integer"},
    "focus_time_properties": {"type": "object"},
    "out_of_office_properties": {"type": "object"},
    "working_location_properties": {"type": "object"},
    "birthday_properties": {"type": "object"},
    "event_id": {"type": "string", "description": "Optional custom event id (base32hex, 5-1024 chars)."},
    "account": _ACCOUNT,
}

GOOGLE_TOOLS = [
    {
        "name": "google_list_accounts",
        "description": "List the configured Google accounts (vaults) managed by this gateway. Returns account id, whether it is the default, the account email and scopes, WITHOUT exposing tokens. Use this to discover the 'account' values you can pass to the other google tools.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "google_gmail_list",
        "description": "List Gmail messages of an account (subject, from, snippet, id).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Gmail search query (e.g. 'from:user@x.com', 'is:unread', 'subject:factura')."},
                "max_results": {"type": "integer", "description": "Max results to return (default 10)."},
                "account": _ACCOUNT,
            }
        },
    },
    {
        "name": "google_gmail_get",
        "description": "Get a full Gmail message (body text, headers, attachments) by message id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string", "description": "Gmail message id."},
                "format": {"type": "string", "enum": ["full", "metadata", "text"], "description": "Return format (default full)."},
                "include_attachments": {"type": "boolean", "description": "Also return attachment content (base64)."},
                "account": _ACCOUNT,
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "google_gmail_send",
        "description": "Send an email from the account (requires 'send as' permission). IMPORTANT: Ask the user for explicit confirmation before sending.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email(s), comma separated."},
                "subject": {"type": "string"},
                "body": {"type": "string", "description": "Plain text or HTML body."},
                "from": {"type": "string", "description": "SendAs identity to send from (see google_gmail_sendas_list). Omit = default identity."},
                "cc": {"type": "string"},
                "bcc": {"type": "string"},
                "attachments": {"type": "array", "items": {"type": "object", "properties": {"filename": {"type": "string"}, "mimeType": {"type": "string"}, "data": {"type": "string", "description": "File content base64."}}, "required": ["filename", "data"]}, "description": "Attachments to include."},
                "account": _ACCOUNT,
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "google_gmail_drafts",
        "description": "List Gmail drafts.",
        "inputSchema": {"type": "object", "properties": {"account": _ACCOUNT}},
    },
    {
        "name": "google_gmail_draft_create",
        "description": "Save an email as a draft in Gmail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "from": {"type": "string", "description": "SendAs identity for the draft (see google_gmail_sendas_list). Omit = default identity."},
                "attachments": {"type": "array", "items": {"type": "object", "properties": {"filename": {"type": "string"}, "data": {"type": "string"}}, "required": ["filename", "data"]}},
                "account": _ACCOUNT,
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "google_gmail_draft_send",
        "description": "Send a saved Gmail draft.",
        "inputSchema": {
            "type": "object",
            "properties": {"draft_id": {"type": "string"}, "account": _ACCOUNT},
            "required": ["draft_id"],
        },
    },
    {
        "name": "google_gmail_draft_delete",
        "description": "Delete a Gmail draft (does not affect sent mail). IMPORTANT: Ask the user for explicit confirmation before deleting.",
        "inputSchema": {
            "type": "object",
            "properties": {"draft_id": {"type": "string"}, "account": _ACCOUNT},
            "required": ["draft_id"],
        },
    },
    {
        "name": "google_gmail_labels",
        "description": "List Gmail labels.",
        "inputSchema": {"type": "object", "properties": {"account": _ACCOUNT}},
    },
    {
        "name": "google_gmail_sendas_list",
        "description": "List the account's SendAs identities (extra 'send mail as' addresses and which is default).",
        "inputSchema": {"type": "object", "properties": {"account": _ACCOUNT}},
    },
    {
        "name": "google_gmail_set_read",
        "description": "Mark a Gmail message as read or unread.",
        "inputSchema": {
            "type": "object",
            "properties": {"message_id": {"type": "string"}, "read": {"type": "boolean", "description": "true=read, false=unread"}, "account": _ACCOUNT},
            "required": ["message_id"],
        },
    },
    {
        "name": "google_gmail_thread",
        "description": "Get a full Gmail thread (conversation) by thread id.",
        "inputSchema": {
            "type": "object",
            "properties": {"thread_id": {"type": "string"}, "account": _ACCOUNT},
            "required": ["thread_id"],
        },
    },
    {
        "name": "google_gmail_transcribe_attachment",
        "description": "Transcribe an audio attachment of a Gmail message using the configured ASR (same backend as Hermes by default).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "attachment_index": {"type": "integer", "description": "Index of the attachment (0-based)."},
                "language": {"type": "string"},
                "account": _ACCOUNT,
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "google_calendar_events",
        "description": "List calendar events in a time range with FULL pagination: it follows every nextPageToken, so a whole semester is never truncated at 20/250 events. max_results=0 (default) means ALL events. Also supports free-text search, recurrence expansion, event types, incremental sync (sync_token) and returns pagination + next_sync_token metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "time_min": {"type": "string", "description": "Lower bound (RFC3339 or date-only 'YYYY-MM-DD', assumed UTC). Events ending after this are included."},
                "time_max": {"type": "string", "description": "Upper bound (RFC3339 or date-only 'YYYY-MM-DD', assumed UTC)."},
                "time_zone": {"type": "string", "description": "IANA time zone for the response (e.g. America/Bogota)."},
                "max_results": {"type": "integer", "default": 0, "description": "Total cap across all pages. 0 = ALL (recommended for semester analysis)."},
                "page_token": {"type": "string", "description": "Continuation token from a previous call's next_page_token."},
                "sync_token": {"type": "string", "description": "Incremental sync token from next_sync_token. Returns only changes since then; do not combine with time_min/time_max/q/order_by."},
                "q": {"type": "string", "description": "Free-text search in summary, description, location and attendees."},
                "single_events": {"type": "boolean", "default": True, "description": "Expand recurring events into individual instances (default true, best for analysis)."},
                "order_by": {"type": "string", "enum": ["startTime", "updated"], "description": "Orden de los eventos (default startTime). Se aplica localmente para no perder el next_sync_token."},
                "show_deleted": {"type": "boolean", "description": "Include cancelled events (needed for incremental sync deletions)."},
                "show_hidden_invitations": {"type": "boolean"},
                "updated_min": {"type": "string", "description": "Only events modified after this RFC3339 timestamp."},
                "event_types": {"type": "array", "items": {"type": "string", "enum": ["birthday", "default", "focusTime", "fromGmail", "outOfOffice", "workingLocation"]}, "description": "Filter by event type."},
                "i_cal_uid": {"type": "string", "description": "Find an event by its iCalendar UID."},
                "max_attendees": {"type": "integer", "description": "Max attendees returned per event."},
                "private_extended_property": {"type": "array", "items": {"type": "string"}, "description": "Filters like 'key=value' (private extended properties)."},
                "shared_extended_property": {"type": "array", "items": {"type": "string"}, "description": "Filters like 'key=value' (shared extended properties)."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_calendar_event_get",
        "description": "Get one calendar event by id (full details: attendees, reminders, recurrence, Meet link, attachments, extended properties).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": _EVENT_ID,
                "calendar_id": _CALENDAR_ID,
                "time_zone": _TIME_ZONE,
                "max_attendees": {"type": "integer"},
                "account": _ACCOUNT,
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "google_calendar_create",
        "description": "Create a calendar event with the full Google Calendar feature set: all-day/timed, attendees, recurrence (RRULE), custom reminders (popup = push/local notification, email), default reminders, Google Meet, visibility, busy/free, colors, attachments, guest permissions and extended properties. IMPORTANT: Ask the user for explicit confirmation before creating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                **_EVENT_FIELDS,
                "summary": {"type": "string", "description": "Event title."},
                "start": {"type": "string", "description": "RFC3339 datetime with offset (or pass time_zone). For all-day use 'YYYY-MM-DD'."},
                "end": {"type": "string", "description": "RFC3339 datetime. For all-day use the EXCLUSIVE end date ('YYYY-MM-DD')."},
            },
            "required": ["summary", "start", "end"],
        },
    },
    {
        "name": "google_calendar_update",
        "description": "Update an existing event (PATCH by default) with the same options as google_calendar_create: times, recurrence, attendees, reminders/notifications, Meet, visibility, attachments, etc. Empty string / [] clears a field. IMPORTANT: Ask the user for explicit confirmation before modifying.",
        "inputSchema": {
            "type": "object",
            "properties": {
                **_EVENT_FIELDS,
                "event_id": _EVENT_ID,
                "patch": {"type": "boolean", "default": True, "description": "true = PATCH (only provided fields); false = PUT (full replacement)."},
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "google_calendar_delete",
        "description": "Delete a calendar event by id. IMPORTANT: Ask the user for explicit confirmation before deleting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": _EVENT_ID,
                "calendar_id": _CALENDAR_ID,
                "send_updates": _SEND_UPDATES,
                "account": _ACCOUNT,
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "google_calendar_move",
        "description": "Move an event to another calendar. IMPORTANT: Ask the user for explicit confirmation before moving.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": _EVENT_ID,
                "calendar_id": _CALENDAR_ID,
                "destination_calendar_id": {"type": "string", "description": "Target calendar id."},
                "send_updates": _SEND_UPDATES,
                "account": _ACCOUNT,
            },
            "required": ["event_id", "destination_calendar_id"],
        },
    },
    {
        "name": "google_calendar_quick_add",
        "description": "Create an event from natural language (e.g. 'Almuerzo mañana 12:30-13:30'). IMPORTANT: Ask the user for explicit confirmation before creating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Natural-language event description including date/time."},
                "calendar_id": _CALENDAR_ID,
                "send_updates": _SEND_UPDATES,
                "account": _ACCOUNT,
            },
            "required": ["text"],
        },
    },
    {
        "name": "google_calendar_instances",
        "description": "List all instances of a recurring event in a time range (full pagination; max_results=0 means all). Useful to analyze one recurring class/meeting across a semester.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": _EVENT_ID,
                "calendar_id": _CALENDAR_ID,
                "time_min": {"type": "string", "description": "RFC3339 or date-only."},
                "time_max": {"type": "string", "description": "RFC3339 or date-only."},
                "time_zone": _TIME_ZONE,
                "max_results": {"type": "integer", "default": 0, "description": "0 = all instances."},
                "page_token": {"type": "string"},
                "show_deleted": {"type": "boolean"},
                "original_start": {"type": "string", "description": "RFC3339 original start of an instance."},
                "max_attendees": {"type": "integer"},
                "account": _ACCOUNT,
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "google_calendar_list",
        "description": "List the calendars in the account's calendar list (id, summary, time zone, access role, colors, selected/hidden, default reminders). Use it to discover calendar ids. Full pagination.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_results": {"type": "integer", "default": 0, "description": "0 = all calendars."},
                "page_token": {"type": "string"},
                "sync_token": {"type": "string"},
                "min_access_role": {"type": "string", "enum": ["freeBusyReader", "reader", "writer", "owner"]},
                "show_deleted": {"type": "boolean"},
                "show_hidden": {"type": "boolean"},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_calendar_get",
        "description": "Get metadata of a calendar by id (summary, description, location, time zone, conference properties).",
        "inputSchema": {
            "type": "object",
            "properties": {"calendar_id": _CALENDAR_ID, "account": _ACCOUNT},
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_create_calendar",
        "description": "Create a secondary calendar. IMPORTANT: Ask the user for explicit confirmation before creating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "description": {"type": "string"},
                "location": {"type": "string"},
                "time_zone": _TIME_ZONE,
                "account": _ACCOUNT,
            },
            "required": ["summary"],
        },
    },
    {
        "name": "google_calendar_update_calendar",
        "description": "Update a secondary calendar's metadata. IMPORTANT: Ask the user for explicit confirmation before modifying.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "summary": {"type": "string"},
                "description": {"type": "string"},
                "location": {"type": "string"},
                "time_zone": _TIME_ZONE,
                "patch": {"type": "boolean", "default": True},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_delete_calendar",
        "description": "Delete a secondary calendar and ALL its events. Cannot delete 'primary'. IMPORTANT: Ask the user for explicit confirmation before deleting.",
        "inputSchema": {
            "type": "object",
            "properties": {"calendar_id": _CALENDAR_ID, "account": _ACCOUNT},
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_clear",
        "description": "Delete ALL events from a calendar without deleting the calendar. IMPORTANT: Ask the user for explicit confirmation before clearing.",
        "inputSchema": {
            "type": "object",
            "properties": {"calendar_id": _CALENDAR_ID, "account": _ACCOUNT},
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_list_update",
        "description": "Update a calendar-list entry: per-calendar default reminders/notifications (popup = push/local notification, email), color, selected/hidden and summary override. default_reminders applies to all events that use the calendar defaults. IMPORTANT: Ask the user for explicit confirmation before modifying.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "default_reminders": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "method": {"type": "string", "enum": ["popup", "email"]},
                            "minutes": {"type": "integer", "description": "Minutes before the event (0-40320)."},
                        },
                        "required": ["method", "minutes"],
                    },
                    "description": "Default notifications for the calendar. Empty array = no default notifications.",
                },
                "color_id": {"type": "string", "description": "Calendar color id (see google_calendar_colors)."},
                "selected": {"type": "boolean"},
                "hidden": {"type": "boolean"},
                "summary_override": {"type": "string"},
                "background_color": {"type": "string", "description": "Hex color like #0B8043 (requires color_rgb_format)."},
                "foreground_color": {"type": "string", "description": "Hex color like #FFFFFF."},
                "color_rgb_format": {"type": "boolean", "description": "Use RGB color fields instead of color_id."},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_freebusy",
        "description": "Query free/busy availability for one or more calendars in a time range (Google Calendar freeBusy).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_ids": {"type": "array", "items": {"type": "string"}, "description": "Calendar ids (default ['primary'])."},
                "time_min": {"type": "string", "description": "RFC3339 or date-only."},
                "time_max": {"type": "string", "description": "RFC3339 or date-only."},
                "time_zone": _TIME_ZONE,
                "group_expansion_max": {"type": "integer"},
                "calendar_expansion_max": {"type": "integer"},
                "account": _ACCOUNT,
            },
            "required": ["time_min", "time_max"],
        },
    },
    {
        "name": "google_calendar_colors",
        "description": "Get the valid Google Calendar color definitions (calendar and event color ids + hex values).",
        "inputSchema": {"type": "object", "properties": {"account": _ACCOUNT}},
    },
    {
        "name": "google_calendar_settings",
        "description": "List Google Calendar user settings (timezone, locale, week start, etc.) or get one setting by id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "setting_id": {"type": "string", "description": "Setting id (e.g. timezone, locale, weekStart). Omit to list all."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_calendar_acl_list",
        "description": "List the sharing ACL rules of a calendar (who has freeBusyReader/reader/writer/owner access).",
        "inputSchema": {
            "type": "object",
            "properties": {"calendar_id": _CALENDAR_ID, "account": _ACCOUNT},
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_acl_add",
        "description": "Share a calendar by adding an ACL rule. IMPORTANT: Ask the user for explicit confirmation before sharing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "role": {"type": "string", "enum": ["freeBusyReader", "reader", "writer", "owner"]},
                "scope_type": {"type": "string", "enum": ["user", "group", "domain", "default"]},
                "scope_value": {"type": "string", "description": "Email/domain; omit for type 'default'."},
                "send_notifications": {"type": "boolean"},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id", "role", "scope_type"],
        },
    },
    {
        "name": "google_calendar_acl_update",
        "description": "Update an existing ACL rule (role/scope). IMPORTANT: Ask the user for explicit confirmation before changing permissions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "rule_id": {"type": "string", "description": "ACL rule id (see google_calendar_acl_list)."},
                "role": {"type": "string", "enum": ["freeBusyReader", "reader", "writer", "owner"]},
                "scope_type": {"type": "string", "enum": ["user", "group", "domain", "default"]},
                "scope_value": {"type": "string"},
                "send_notifications": {"type": "boolean"},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id", "rule_id", "role", "scope_type"],
        },
    },
    {
        "name": "google_calendar_acl_delete",
        "description": "Remove an ACL rule (revoke access). IMPORTANT: Ask the user for explicit confirmation before revoking access.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "rule_id": {"type": "string"},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id", "rule_id"],
        },
    },
    {
        "name": "google_calendar_watch_events",
        "description": "Create a push-notification channel for events (events.watch). Google requires a public HTTPS address with domain verification. Calling it again RENEWs the channel (stops the previous one for that calendar and creates a new one), so use it to refresh before the expiration shown by google_calendar_channels. The channel is stored locally; incoming notifications are read with google_calendar_notifications.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": _CALENDAR_ID,
                "address": {"type": "string", "description": "HTTPS webhook URL. Omit to use MCP_PUBLIC_BASE_URL (or https://MCP_DOMAIN) + /api/google/calendar/notifications."},
                "channel_id": {"type": "string", "description": "Unique channel id (UUID). Omit to auto-generate."},
                "token": {"type": "string", "description": "Secret echoed by Google in X-Goog-Channel-Token. Auto-generated if omitted; the webhook rejects any notification without a valid token."},
                "ttl_seconds": {"type": "integer", "default": 2592000, "description": "Channel lifetime in seconds. Google Calendar caps this at 2592000 (30 days); the default is the maximum."},
                "event_types": {"type": "array", "items": {"type": "string", "enum": ["birthday", "default", "focusTime", "fromGmail", "outOfOffice", "workingLocation"]}},
                "account": _ACCOUNT,
            },
            "required": ["calendar_id"],
        },
    },
    {
        "name": "google_calendar_stop_watch",
        "description": "Stop a push-notification channel (channels.stop). resource_id is looked up from the stored channel if omitted.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "string"},
                "resource_id": {"type": "string", "description": "Optional; taken from the stored channel when omitted."},
                "account": _ACCOUNT,
            },
            "required": ["channel_id"],
        },
    },
    {
        "name": "google_calendar_channels",
        "description": "List the push-notification channels stored by this gateway (id, calendar, resource id, expiration, webhook address).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_expired": {"type": "boolean", "description": "Include channels whose TTL already expired."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_calendar_notifications",
        "description": "Read push notifications received from Google Calendar. A notification only says that something changed: use google_calendar_events with a sync_token (or a full date range) to fetch the actual changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "string", "description": "Filter by channel."},
                "limit": {"type": "integer", "default": 50},
                "clear": {"type": "boolean", "description": "Delete the returned notifications after reading."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_drive_list",
        "description": "List Google Drive files (id, name, mimeType, size). Supports Drive search queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Drive search query (e.g. \"name contains 'factura'\", \"mimeType='application/pdf'\"). Empty = recent files."},
                "page_size": {"type": "integer", "description": "Max results (1-100, default 20)."},
                "order_by": {"type": "string", "description": "Order (default 'modifiedTime desc')."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_drive_get",
        "description": "Get Google Drive file metadata by file id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string", "description": "Drive file id."},
                "account": _ACCOUNT,
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "google_drive_download",
        "description": "Download a Google Drive file (base64, max 4 MB). Google Docs/Sheets/Slides are auto-exported to text/CSV.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string", "description": "Drive file id."},
                "account": _ACCOUNT,
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "google_drive_create_folder",
        "description": "Create a folder in Google Drive. IMPORTANT: Ask the user for explicit confirmation before creating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Folder name."},
                "parent_id": {"type": "string", "description": "Parent folder id (optional)."},
                "account": _ACCOUNT,
            },
            "required": ["name"],
        },
    },
    {
        "name": "google_drive_upload",
            "description": "Upload text or base64 content to Google Drive (max 10 MB). Without content, creates an empty native file (e.g. mime_type application/vnd.google-apps.spreadsheet). IMPORTANT: Ask the user for explicit confirmation before uploading.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "File name in Drive."},
                "content_text": {"type": "string", "description": "Plain text content (alternative to data)."},
                "data": {"type": "string", "description": "File content base64 (alternative to content_text)."},
                "mime_type": {"type": "string", "description": "MIME type (e.g. text/plain, application/pdf)."},
                "parent_id": {"type": "string", "description": "Parent folder id (optional)."},
                "account": _ACCOUNT,
            },
            "required": ["name"],
        },
    },
    {
        "name": "google_drive_delete",
        "description": "Move a Google Drive file to trash by file id. IMPORTANT: Ask the user for explicit confirmation before deleting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string", "description": "Drive file id."},
                "account": _ACCOUNT,
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "google_contacts_search",
        "description": "Search Google contacts by name, email or phone (returns name, emails, phones).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search text (e.g. 'juan', 'acme.com')."},
                "page_size": {"type": "integer", "description": "Max results (1-30, default 10)."},
                "account": _ACCOUNT,
            },
            "required": ["query"],
        },
    },
    {
        "name": "google_contacts_list",
        "description": "List Google contacts (name, emails, phones).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "integer", "description": "Max results (1-100, default 20)."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_sheets_info",
        "description": "Get spreadsheet title and tab names by spreadsheet id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string", "description": "Spreadsheet id (from its URL)."},
                "account": _ACCOUNT,
            },
            "required": ["spreadsheet_id"],
        },
    },
    {
        "name": "google_sheets_read",
        "description": "Read cell values from a Google Sheet range (e.g. 'Hoja1!A1:D20').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string", "description": "Spreadsheet id (from its URL)."},
                "range": {"type": "string", "description": "A1 notation range (e.g. 'Hoja1!A1:D20')."},
                "account": _ACCOUNT,
            },
            "required": ["spreadsheet_id", "range"],
        },
    },
    {
        "name": "google_sheets_append",
        "description": "Append rows to a Google Sheet. IMPORTANT: Ask the user for explicit confirmation before writing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {"type": "string", "description": "A1 notation range to append to (e.g. 'Hoja1!A:D')."},
                "values": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}, "description": "Rows to append (e.g. [[\"a\",\"b\"],[\"c\",\"d\"]])."},
                "account": _ACCOUNT,
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "google_sheets_update",
        "description": "Overwrite a Google Sheet range with new values. IMPORTANT: Ask the user for explicit confirmation before writing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {"type": "string", "description": "A1 notation range to overwrite (e.g. 'Hoja1!A1:B2')."},
                "values": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}, "description": "New values."},
                "account": _ACCOUNT,
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "google_docs_get",
        "description": "Read a Google Doc as plain text by document id (truncated at 8000 chars).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string", "description": "Document id (from its URL)."},
                "account": _ACCOUNT,
            },
            "required": ["document_id"],
        },
    },
    {
        "name": "google_docs_append",
        "description": "Append text at the end of a Google Doc. IMPORTANT: Ask the user for explicit confirmation before writing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string", "description": "Document id (from its URL)."},
                "text": {"type": "string", "description": "Text to append."},
                "account": _ACCOUNT,
            },
            "required": ["document_id", "text"],
        },
    },
    {
        "name": "google_photos_list",
        "description": "List recent Google Photos (id, description, date, view/download URLs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "integer", "description": "Max results (1-100, default 20)."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_photos_get",
        "description": "Get a Google Photo by media item id (metadata + view/download URLs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media_item_id": {"type": "string", "description": "Media item id."},
                "account": _ACCOUNT,
            },
            "required": ["media_item_id"],
        },
    },
    {
        "name": "google_photos_search",
        "description": "Search Google Photos by date, content category and media type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "year": {"type": "integer", "description": "Year (e.g. 2025)."},
                "month": {"type": "integer", "description": "Month 1-12 (optional)."},
                "day": {"type": "integer", "description": "Day 1-31 (optional)."},
                "content_category": {"type": "string", "description": "Category (e.g. PEOPLE, PETS, FOOD, TRAVEL, RECEIPTS, SCREENSHOTS, SELFIES, LANDSCAPES, DOCUMENTS)."},
                "media_type": {"type": "string", "enum": ["ALL_MEDIA", "PHOTO", "VIDEO"], "description": "Media type (default ALL_MEDIA)."},
                "page_size": {"type": "integer", "description": "Max results (1-100, default 20)."},
                "account": _ACCOUNT,
            },
        },
    },
    {
        "name": "google_photos_albums",
        "description": "List Google Photos albums (id, title, item count).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "integer", "description": "Max results (1-50, default 20)."},
                "account": _ACCOUNT,
            },
        },
    },
]
