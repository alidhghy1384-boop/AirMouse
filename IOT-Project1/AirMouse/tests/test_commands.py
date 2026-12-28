import pytest

import config
from database.db import GestureLog


@pytest.fixture
def command_db(tmp_path):
    log = GestureLog(tmp_path / "commands.db")
    yield log
    log.close()


def test_command_queue_is_claimed_once_and_completed(command_db):
    other_connection = GestureLog(command_db.path)
    try:
        command = command_db.enqueue_command("copy")
        assert command["status"] == "pending"

        claimed = other_connection.claim_command()
        assert claimed["id"] == command["id"]
        assert claimed["status"] == "processing"
        assert other_connection.claim_command() is None

        assert other_connection.complete_command(claimed["id"], {"ok": True})
        finished = command_db.get_command(command["id"])
        assert finished["status"] == "done"
        assert finished["result"]["result"] == {"ok": True}
    finally:
        other_connection.close()


def test_dashboard_command_api_validates_and_returns_status(command_db, monkeypatch):
    from dashboard.app import app

    monkeypatch.setattr(config, "DB_PATH", command_db.path)
    monkeypatch.setattr(config, "DASHBOARD_COMMANDS_ENABLED", True)
    client = app.test_client()

    assert client.post("/api/commands", json={"action": "not_real"}).status_code == 400
    response = client.post("/api/commands", json={"action": "paste"})
    assert response.status_code == 202
    command_id = response.get_json()["command"]["id"]
    assert command_db.get_command(command_id)["action"] == "paste"
    assert client.get("/api/commands").get_json()["items"][0]["id"] == command_id

    claimed = command_db.claim_command()
    command_db.complete_command(claimed["id"])
    latest = client.get("/api/commands").get_json()["items"][0]
    assert latest["status"] == "done"


def test_remote_commands_are_denied_by_default(command_db, monkeypatch):
    from dashboard.app import app

    monkeypatch.setattr(config, "DB_PATH", command_db.path)
    monkeypatch.setattr(config, "DASHBOARD_COMMANDS_ENABLED", True)
    monkeypatch.setattr(config, "DASHBOARD_COMMANDS_ALLOW_REMOTE", False)
    client = app.test_client()
    response = client.post(
        "/api/commands", json={"action": "copy"},
        environ_base={"REMOTE_ADDR": "192.168.1.20"},
    )
    assert response.status_code == 403


def test_dashboard_can_disable_command_endpoint(command_db, monkeypatch):
    from dashboard.app import app

    monkeypatch.setattr(config, "DB_PATH", command_db.path)
    monkeypatch.setattr(config, "DASHBOARD_COMMANDS_ENABLED", False)
    client = app.test_client()
    assert client.post("/api/commands", json={"action": "copy"}).status_code == 404


def test_standalone_shortcut_page_and_dashboard_link(command_db, monkeypatch):
    from dashboard.app import app

    monkeypatch.setattr(config, "DB_PATH", command_db.path)
    client = app.test_client()
    response = client.get("/shortcuts")
    assert response.status_code == 200
    page = response.data
    assert b'data-action="copy"' in page
    assert b'data-action="air_draw"' in page
    assert b"/api/commands" in page
    assert b"Ctrl+Alt+C" in page
    assert b'href="/shortcuts"' in client.get("/").data
