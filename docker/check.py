"""A disposable Compose project. Never seed or remove the actual installation."""

import base64
import http.client
import json
import os
import secrets
import socket
import tempfile
from pathlib import Path
from urllib.parse import quote

import manage as app


def test_storage(state):
    host = "freshbos.example.com"
    cookie = ""

    def request(path, body=None, binary=False):
        nonlocal cookie
        conn = http.client.HTTPConnection("127.0.0.1", state["port"], timeout=15)
        headers = {
            "Host": host,
            "Origin": "https://" + host,
            "Content-Type": "application/json",
        }
        if cookie:
            headers["Cookie"] = cookie
        conn.request(
            "POST" if body else "GET", path, json.dumps(body) if body else None, headers
        )
        response = conn.getresponse()
        content = response.read()
        conn.close()
        assert response.status in (200, 201), (path, response.status, content[:120])
        for key, value in response.getheaders():
            if key.lower() == "set-cookie" and value.startswith("freshbos_session="):
                assert "secure" in value.lower()
                cookie = value.split(";")[0]
        return content if binary else json.loads(content)

    request(
        "/api/auth/login",
        {"identifier": "owner@example.com", "password": os.environ["SMOKE_PASSWORD"]},
    )
    assert cookie
    expense = request(
        "/api/expenses", {"vendor": "Acme Inc.", "amount": "1.23", "date": "2026-01-15"}
    )
    receipt = b"%PDF-1.7\n% temporary test data\n%%EOF"
    upload = request(
        "/api/files/upload",
        {
            "filename": "receipt.pdf",
            "base64": base64.b64encode(receipt).decode(),
            "expenseSourceId": expense["data"]["sourceId"],
        },
    )
    path = "/api/files/" + quote(upload["data"]["sourceId"], safe="") + "/content"

    def verify():
        assert request("/api/auth/session")["authenticated"]
        clients = request("/api/resources/clients")["data"]
        assert any(row["organization"] == "Example Client Co." for row in clients)
        assert request(path, binary=True) == receipt

    app.compose(state, "up", "-d", "--force-recreate", "--wait", "--no-build")
    verify()
    print("Session, client and file persisted across recreation.", flush=True)
    app.backup(state)
    app.restore(state, next(app.BACKUPS.glob("*.tar.gz")))
    verify()
    print("Restored session, client and identical file from backup.", flush=True)


def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as directory:
        app.PROJECT = "freshbos-test-" + secrets.token_hex(6)
        app.HOME = Path(directory)
        app.ENV = app.HOME / "test.env"
        app.STATE = app.HOME / "state.json"
        app.BACKUPS = app.HOME / "backups"
        os.environ["SMOKE_PASSWORD"] = "test-" + secrets.token_hex(20)
        app.init()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        state = {
            "port": port,
            "volume": app.PROJECT + "_data",
            "url": "https://freshbos.example.com",
        }
        app.save(state)
        try:
            app.start(state)
            with open("scripts/smoke.mjs", "rb") as smoke:
                app.compose(
                    state,
                    "exec",
                    "-T",
                    "-e",
                    "SMOKE_PASSWORD",
                    "freshbos",
                    "sh",
                    "-c",
                    'SMOKE_SETUP_TOKEN="$SETUP_TOKEN" node --input-type=module - http://localhost:8787',
                    stdin=smoke,
                )
            test_storage(state)
        finally:
            current = json.loads(app.STATE.read_text())
            app.compose(current, "down", "--volumes", "--rmi", "local")
            if current["volume"] != state["volume"]:
                app.run("docker", "volume", "rm", state["volume"])


if __name__ == "__main__":
    main()
