"""Security tests for the public Google Calendar push webhook.

The route /api/google/calendar/notifications MUST be public (Google cannot send
Basic Auth), so it is protected by the per-channel secret token instead. These
tests assert that:
  - an unknown channel id is rejected
  - a known channel id with a wrong token is rejected
  - a known channel id with the correct token is accepted
  - unknown channel and wrong token are indistinguishable (no oracle)
  - oversized bodies are rejected before being read
"""
import os
import sys
import asyncio
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("MCP_DATA_DIR", tempfile.mkdtemp(prefix="mcp-gcal-webhook-test-"))
os.environ["MCP_ADMIN_PASSWORD"] = "test"
os.environ["MCP_API_KEY"] = ""

from fastapi.testclient import TestClient
from src.main import app
from src.core import db as core_db


def _seed_channel(channel_id="chan-abc", token="secreto-de-32-hex-0123456789abcd"):
    core_db.save_google_calendar_channel({
        "channel_id": channel_id, "account": "primary", "calendar_id": "primary",
        "resource_id": "res-1", "token": token,
        "address": "https://mcp.example.com/api/google/calendar/notifications",
        "expiration": int(__import__("time").time() * 1000) + 86400000,
    })
    return channel_id, token


def test_webhook_rejects_bad_requests():
    client = TestClient(app)
    channel_id, token = _seed_channel()
    core_db.clear_google_calendar_notifications()

    # 1) Canal desconocido -> rechazado
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": "no-existe",
                             "X-Goog-Channel-Token": token})
    assert r.status_code == 404, r.status_code

    # 2) Canal conocido pero token incorrecto -> rechazado
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id,
                             "X-Goog-Channel-Token": "token-incorrecto"})
    assert r.status_code == 404, r.status_code

    # 3) Sin token -> rechazado
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id})
    assert r.status_code == 404, r.status_code

    # 4) Token vacío / genérico -> rechazado
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id, "X-Goog-Channel-Token": ""})
    assert r.status_code == 404, r.status_code

    # 5) Nada de lo anterior debe haber escrito notificaciones
    assert core_db.list_google_calendar_notifications(account="primary") == []

    # 6) Token correcto -> aceptado y registrado
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id,
                             "X-Goog-Channel-Token": token,
                             "X-Goog-Resource-State": "exists",
                             "X-Goog-Message-Number": "42",
                             "X-Goog-Changed": "changes"})
    assert r.status_code == 204, r.status_code
    notes = core_db.list_google_calendar_notifications(account="primary")
    assert len(notes) == 1
    assert notes[0]["resource_state"] == "exists"
    assert notes[0]["message_number"] == "42"

    # 7) Sin Content-Length no se rompe (body vacío)
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id,
                             "X-Goog-Channel-Token": token},
                    content=b"")
    assert r.status_code == 204, r.status_code

    # 8) GET no debe devolver nada (solo POST)
    r = client.get("/api/google/calendar/notifications")
    assert r.status_code in (404, 405), r.status_code

    # 9) Cuerpo gigante -> rechazado por Content-Length antes de leerlo
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id,
                             "X-Goog-Channel-Token": token,
                             "Content-Length": str(200 * 1024)},
                    content=b"x" * 1024)
    assert r.status_code in (413, 400), r.status_code

    print("[PASS] Webhook de Calendar: token obligatorio, sin oráculo y body acotado")


def test_webhook_token_is_not_leaked_in_responses():
    client = TestClient(app)
    channel_id, token = _seed_channel("chan-leak", "token-ultra-secreto-1234567890")
    r = client.post("/api/google/calendar/notifications",
                    headers={"X-Goog-Channel-ID": channel_id,
                             "X-Goog-Channel-Token": "incorrecto"})
    assert "token-ultra-secreto-1234567890" not in r.text
    assert "secreto" not in r.text.lower()
    print("[PASS] Webhook de Calendar: no filtra el token en las respuestas")


if __name__ == "__main__":
    test_webhook_rejects_bad_requests()
    test_webhook_token_is_not_leaked_in_responses()
    print("\nALL GOOGLE CALENDAR WEBHOOK SECURITY TESTS PASSED SUCCESSFULLY!")
