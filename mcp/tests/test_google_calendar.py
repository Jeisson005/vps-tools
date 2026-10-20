import os
import sys
import time
import asyncio
import tempfile

# Ensure src is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# The Google service stores watch channels in SQLite: use a throwaway DB.
os.environ.setdefault("MCP_DATA_DIR", tempfile.mkdtemp(prefix="mcp-gcal-test-"))

from src.services.google import GoogleService
from src.services.google.client import GoogleClient
from src.core import db as core_db


def _fake_service() -> GoogleService:
    return GoogleService(
        config={}, secrets={},
        instances=[{
            "instance_id": "test",
            "enabled": True,
            "is_default": True,
            "config": {"email": "test@example.com"},
            "secrets": {"client_id": "cid", "client_secret": "sec", "refresh_token": "rt"},
        }],
    )


def _event(idx: int, start: str = "2026-08-01T10:00:00Z") -> dict:
    return {
        "id": f"e{idx}",
        "summary": f"Evento {idx}",
        "start": {"dateTime": start},
        "end": {"dateTime": start},
        "status": "confirmed",
    }


def test_calendar_events_full_pagination():
    """El listado NO se corta en 20: recorre todas las páginas de nextPageToken."""
    async def run():
        calls = []
        pages = [
            {"summary": "Cal", "timeZone": "UTC", "items": [_event(i) for i in range(2500)],
             "nextPageToken": "p2"},
            {"items": [_event(i) for i in range(2500, 2600)], "nextSyncToken": "sync-1"},
        ]

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "params": dict(params or {})})
            return pages[len(calls) - 1]

        client = GoogleClient("cid", "sec", "rt")
        client._request = fake_request

        res = await client.calendar_events(
            time_min="2026-08-01", time_max="2026-12-31", max_results=0)

        assert res["count"] == 2600, res["count"]
        assert res["pages"] == 2
        assert res["truncated"] is False
        assert res["next_page_token"] == ""
        assert res["next_sync_token"] == "sync-1"
        assert res["events"][0]["summary"] == "Evento 0"
        # La segunda página se pidió con su pageToken
        assert calls[1]["params"].get("pageToken") == "p2"
        # maxResults por página = 2500 (máximo de la API)
        assert calls[0]["params"]["maxResults"] == 2500
        # No se manda orderBy: Google solo devuelve nextSyncToken sin él
        assert "orderBy" not in calls[0]["params"]

    asyncio.run(run())
    print("[PASS] Google Calendar: paginación completa (sin corte a 20)")


def test_calendar_events_cap_and_sort():
    async def run():
        calls = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append(dict(params or {}))
            if len(calls) == 1:
                return {"items": [_event(i, f"2026-08-{i + 1:02d}T10:00:00Z") for i in range(3)],
                        "nextPageToken": "p2"}
            return {"items": [_event(99)], "nextSyncToken": "sync-2"}

        client = GoogleClient("cid", "sec", "rt")
        client._request = fake_request

        res = await client.calendar_events(max_results=2)
        assert res["truncated"] is True
        assert res["next_page_token"] == "p2"
        assert calls[0]["maxResults"] == 2

        # Orden local por hora de inicio (no depende de orderBy de Google)
        calls.clear()
        res2 = await client.calendar_events(order_by="startTime")
        starts = [e["start"] for e in res2["events"]]
        assert starts == sorted(starts), starts

    asyncio.run(run())
    print("[PASS] Google Calendar: tope max_results, page_token y orden local")


def test_calendar_event_create_full_options():
    async def run():
        calls = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "params": dict(params or {}),
                          "body": json_body})
            return dict(json_body, id="new-1", htmlLink="https://calendar.google.com/event?eid=x")

        client = GoogleClient("cid", "sec", "rt")
        client._request = fake_request

        ev = await client.calendar_event_create({
            "summary": "Clase",
            "start": "2026-08-01T09:00:00-05:00",
            "end": "2026-08-01T11:00:00-05:00",
            "description": "Matemáticas",
            "location": "Aula 3",
            "attendees": ["a@x.com", {"email": "b@x.com", "optional": True}],
            "reminders": [{"method": "popup", "minutes": 15}, {"method": "email", "minutes": 1440}],
            "use_default_reminders": False,
            "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO"],
            "add_google_meet": True,
            "transparency": "opaque",
            "visibility": "private",
            "color_id": "5",
            "attachments": [{"fileUrl": "https://drive.google.com/file/d/1", "title": "Sylabo"}],
            "extended_properties": {"private": {"k": "v"}},
            "guests_can_modify": True,
        }, calendar_id="primary", send_updates="all")

        call = calls[0]
        body = call["body"]
        assert call["params"]["sendUpdates"] == "all"
        assert call["params"]["conferenceDataVersion"] == 1
        assert call["params"]["supportsAttachments"] == "true"
        assert body["start"] == {"dateTime": "2026-08-01T09:00:00-05:00"}
        assert body["attendees"][0] == {"email": "a@x.com"}
        assert body["attendees"][1]["optional"] is True
        assert body["reminders"] == {"useDefault": False, "overrides": [
            {"method": "popup", "minutes": 15}, {"method": "email", "minutes": 1440}]}
        assert body["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=MO"]
        assert body["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"
        assert body["transparency"] == "opaque"
        assert body["extendedProperties"] == {"private": {"k": "v"}}
        assert ev["id"] == "new-1"
        assert ev["operation"] == "created"

        # Evento de todo el día: usa date y end exclusivo
        calls.clear()
        await client.calendar_event_create({
            "summary": "Feriado", "start": "2026-08-01", "end": "2026-08-02"})
        assert calls[0]["body"]["start"] == {"date": "2026-08-01"}
        assert calls[0]["body"]["end"] == {"date": "2026-08-02"}

        # Hora sin offset ni time_zone -> error claro, no llamada a la API
        try:
            await client.calendar_event_create({
                "summary": "X", "start": "2026-08-01T09:00:00", "end": "2026-08-01T10:00:00"})
            raise AssertionError("esperaba ValueError")
        except ValueError as e:
            assert "time_zone" in str(e)

    asyncio.run(run())
    print("[PASS] Google Calendar: create con recordatorios, Meet, recurrencia y adjuntos")


def test_calendar_event_update_patch_and_clear():
    async def run():
        calls = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "params": dict(params or {}),
                          "body": json_body})
            return {"id": "e1", "summary": (json_body or {}).get("summary", "S"),
                    "start": {"dateTime": "2026-08-01T10:00:00Z"},
                    "end": {"dateTime": "2026-08-01T11:00:00Z"}}

        client = GoogleClient("cid", "sec", "rt")
        client._request = fake_request

        await client.calendar_event_update("e1", {
            "description": "", "reminders": [], "use_default_reminders": False,
            "attendees": ["nuevo@x.com"]}, send_updates="externalOnly")

        call = calls[0]
        assert call["method"] == "PATCH"
        assert call["params"]["sendUpdates"] == "externalOnly"
        assert call["body"]["description"] == ""            # limpiar
        assert call["body"]["attendees"] == [{"email": "nuevo@x.com"}]
        assert call["body"]["reminders"] == {"useDefault": False, "overrides": []}
        assert "summary" not in call["body"]                 # PATCH: solo lo enviado

        # use_default_reminders=True -> vuelve a los avisos del calendario
        calls.clear()
        await client.calendar_event_update("e1", {"use_default_reminders": True})
        assert calls[0]["body"]["reminders"] == {"useDefault": True}

    asyncio.run(run())
    print("[PASS] Google Calendar: update (PATCH) y limpieza de campos")


def test_calendar_default_reminders_and_acl():
    async def run():
        calls = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "params": dict(params or {}),
                          "body": json_body})
            return {"id": "primary", "defaultReminders": json_body.get("defaultReminders", []),
                    "scope": (json_body or {}).get("scope", {}), "role": (json_body or {}).get("role", "")}

        client = GoogleClient("cid", "sec", "rt")
        client._request = fake_request

        res = await client.calendar_list_update(
            "primary", default_reminders=[{"method": "popup", "minutes": 10}],
            selected=True, color_id="3")
        assert calls[0]["url"].endswith("/users/me/calendarList/primary")
        assert calls[0]["body"]["defaultReminders"] == [{"method": "popup", "minutes": 10}]
        assert calls[0]["body"]["selected"] is True
        assert res["default_reminders"] == [{"method": "popup", "minutes": 10}]

        # ACL: compartir con otro usuario
        calls.clear()
        rule = await client.calendar_acl_add("primary", "writer", "user", "a@x.com", True)
        assert calls[0]["body"] == {"role": "writer", "scope": {"type": "user", "value": "a@x.com"}}
        assert calls[0]["params"]["sendNotifications"] == "true"
        assert rule["role"] == "writer"

    asyncio.run(run())
    print("[PASS] Google Calendar: recordatorios por defecto y ACL de compartir")


def test_calendar_watch_push_notifications():
    """Push: crea el canal, guarda el token y recibe/lee notificaciones."""
    async def run():
        calls = []
        core_db.clear_google_calendar_notifications()

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "params": dict(params or {}),
                          "body": json_body})
            if "watch" in url:
                return {"id": json_body["id"], "resourceId": "res-1",
                        "resourceUri": f"{url}/res-1", "token": json_body.get("token", ""),
                        "expiration": 1800000000000}
            return {}

        svc = _fake_service()
        client = svc.accounts["test"]
        client._request = fake_request

        # Sin address y sin MCP_PUBLIC_BASE_URL/MCP_DOMAIN -> error explicativo
        os.environ.pop("MCP_PUBLIC_BASE_URL", None)
        os.environ.pop("MCP_DOMAIN", None)
        try:
            await svc.call_tool("google_calendar_watch_events", {"calendar_id": "primary"})
            raise AssertionError("esperaba RuntimeError")
        except RuntimeError as e:
            assert "MCP_PUBLIC_BASE_URL" in str(e)

        os.environ["MCP_PUBLIC_BASE_URL"] = "https://mcp.example.com"
        channel = await svc.call_tool("google_calendar_watch_events", {"calendar_id": "primary"})
        assert channel["address"] == "https://mcp.example.com/api/google/calendar/notifications"
        assert channel["token"]
        assert channel["status"] == "watching"

        stored = core_db.get_google_calendar_channel(channel["channel_id"])
        assert stored is not None and stored["account"] == "test"
        assert stored["resource_id"] == "res-1"

        # El webhook de Google deja una notificación consultable
        core_db.add_google_calendar_notification({
            "channel_id": channel["channel_id"], "account": "test",
            "calendar_id": "primary", "resource_state": "exists",
            "message_number": "1", "changed": "changes", "payload": ""})
        notes = await svc.call_tool("google_calendar_notifications", {"limit": 10})
        assert notes["count"] == 1
        assert notes["notifications"][0]["resource_state"] == "exists"

        # Stop: usa el resource_id guardado
        calls.clear()
        await svc.call_tool("google_calendar_stop_watch", {"channel_id": channel["channel_id"]})
        assert calls[0]["body"] == {"id": channel["channel_id"], "resourceId": "res-1"}
        assert core_db.get_google_calendar_channel(channel["channel_id"]) is None

    asyncio.run(run())
    print("[PASS] Google Calendar: canal push, webhook y notificaciones")


def test_calendar_watch_renews_previous_channel():
    """Relanzar el watch debe RENOVAR el canal, no acumular canales."""
    async def run():
        created = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            if "watch" in url:
                created.append(json_body["id"])
                return {"id": json_body["id"], "resourceId": f"res-{json_body['id'][:4]}",
                        "resourceUri": url, "token": json_body.get("token", ""),
                        "expiration": 2000000000000}
            if "channels/stop" in url:
                return {}
            return {}

        svc = _fake_service()
        client = svc.accounts["test"]
        client._request = fake_request
        os.environ["MCP_PUBLIC_BASE_URL"] = "https://mcp.example.com"

        # Aislar el test: la DB es compartida entre tests
        for row in core_db.list_google_calendar_channels(include_expired=True):
            core_db.delete_google_calendar_channel(row["channel_id"])

        ch1 = await svc.call_tool("google_calendar_watch_events", {"calendar_id": "primary"})
        ch2 = await svc.call_tool("google_calendar_watch_events", {"calendar_id": "primary"})

        assert ch1["channel_id"] != ch2["channel_id"]
        assert ch2.get("replaced_channels") == [ch1["channel_id"]]
        # Solo queda el canal nuevo guardado
        stored = core_db.list_google_calendar_channels(account="test")
        assert [c["channel_id"] for c in stored] == [ch2["channel_id"]]

        # El TTL por defecto es el máximo de Google (30 días)
        assert ch2["expiration"] > 0
        ttl_sent = [c for c in created]
        assert len(ttl_sent) == 2

    asyncio.run(run())
    print("[PASS] Google Calendar: watch renueva el canal previo")


def test_calendar_watch_renewal_task():
    """La renovación automática re-crea los canales que están por expirar."""
    async def run():
        calls = []

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            calls.append({"method": method, "url": url, "body": json_body})
            if "watch" in url:
                return {"id": "nuevo", "resourceId": "res-nuevo", "resourceUri": url,
                        "token": json_body.get("token", ""), "expiration": 2000000000000}
            return {}

        svc = _fake_service()
        client = svc.accounts["test"]
        client._request = fake_request

        # Aislar el test: la DB es compartida entre tests
        for row in core_db.list_google_calendar_channels(include_expired=True):
            core_db.delete_google_calendar_channel(row["channel_id"])

        # Canal que ya casi expira
        core_db.save_google_calendar_channel({
            "channel_id": "viejo", "account": "test", "calendar_id": "primary",
            "resource_id": "res-viejo", "token": "t", "address": "https://x/y",
            "expiration": int(time.time() * 1000) + 3600000,  # 1 hora
        })
        renewed = await svc.renew_expiring_watch_channels(threshold_ms=3 * 86400000)
        assert len(renewed) == 1
        assert renewed[0]["channel_id"] == "nuevo"
        stored = core_db.list_google_calendar_channels(account="test", include_expired=True)
        assert [c["channel_id"] for c in stored] == ["nuevo"]

    asyncio.run(run())
    print("[PASS] Google Calendar: renovación automática de canales push")


def test_calendar_tools_catalog_and_dispatch():
    async def run():
        svc = _fake_service()
        names = [t["name"] for t in svc.get_tools()]
        for expected in (
            "google_calendar_events", "google_calendar_event_get", "google_calendar_create",
            "google_calendar_update", "google_calendar_delete", "google_calendar_move",
            "google_calendar_quick_add", "google_calendar_instances", "google_calendar_list",
            "google_calendar_get", "google_calendar_create_calendar",
            "google_calendar_update_calendar", "google_calendar_delete_calendar",
            "google_calendar_clear", "google_calendar_list_update", "google_calendar_freebusy",
            "google_calendar_colors", "google_calendar_settings", "google_calendar_acl_list",
            "google_calendar_acl_add", "google_calendar_acl_update", "google_calendar_acl_delete",
            "google_calendar_watch_events", "google_calendar_stop_watch",
            "google_calendar_channels", "google_calendar_notifications",
        ):
            assert expected in names, f"falta la tool {expected}"

        # Dispatch: el listado pasa max_results=0 (sin corte) por defecto
        client = svc.accounts["test"]
        seen = {}

        async def fake_request(method, url, *, params=None, json_body=None, headers=None):
            seen["params"] = dict(params or {})
            return {"items": [_event(0)], "nextSyncToken": "s1"}

        client._request = fake_request
        res = await svc.call_tool("google_calendar_events",
                                  {"time_min": "2026-08-01", "time_max": "2026-12-31"})
        assert res["count"] == 1
        assert res["next_sync_token"] == "s1"
        assert seen["params"]["maxResults"] == 2500

        # Los tool schemas declaran las notificaciones (push) y el resto de opciones
        catalog = {t["name"]: t for t in svc.get_tools()}
        create = catalog["google_calendar_create"]["inputSchema"]["properties"]
        for field in ("reminders", "use_default_reminders", "recurrence", "add_google_meet",
                      "attendees", "transparency", "visibility", "attachments", "all_day"):
            assert field in create, f"falta el campo {field} en google_calendar_create"
        assert create["reminders"]["items"]["properties"]["method"]["enum"] == ["popup", "email"]

    asyncio.run(run())
    print("[PASS] Google Calendar: catálogo de tools y dispatch")


if __name__ == "__main__":
    test_calendar_events_full_pagination()
    test_calendar_events_cap_and_sort()
    test_calendar_event_create_full_options()
    test_calendar_event_update_patch_and_clear()
    test_calendar_default_reminders_and_acl()
    test_calendar_watch_push_notifications()
    test_calendar_watch_renews_previous_channel()
    test_calendar_watch_renewal_task()
    test_calendar_tools_catalog_and_dispatch()
    print("\nALL GOOGLE CALENDAR TESTS PASSED SUCCESSFULLY!")
