from contextlib import asynccontextmanager
import json
import sqlite3

import pytest

from all4schools import __version__
from all4schools.diagnostics import DiagnosticClient
from all4schools.transport import DirectTransport, RequestRejected
from server.diagnostics import application


async def test_transport_refuses_redirects_and_constrains_host(monkeypatch):
    from all4schools import transport

    calls = []

    class Response:
        status_code = 302
        quit_now = None

    class Session:
        @asynccontextmanager
        async def stream(self, method, url, **options):
            calls.append(url)
            assert method == "GET"
            assert options["allow_redirects"] is False
            yield Response()

    class Core:
        def __init__(self, configuration):
            self.session = Session()
            assert configuration.impersonation is None
            assert configuration.verify_ssl is True

        async def __aenter__(self):
            return self

        async def __aexit__(self, *error):
            pass

    monkeypatch.setattr(transport, "BaseCore", Core)
    client = DirectTransport("https://updates.example.test")
    with pytest.raises(ValueError):
        await client.read("https://school.example.test/", limit=20)
    assert calls == []
    with pytest.raises(RequestRejected) as exc:
        await client.read("https://updates.example.test/", limit=20)
    assert exc.value.status == 302
    assert calls == ["https://updates.example.test/"]


async def test_report_client_payload_and_receiver_counts_only(tmp_path, monkeypatch):
    database = tmp_path / "counts.sqlite3"
    monkeypatch.setenv("SCHULPLAN_DIAGNOSTICS_DB", str(database))
    monkeypatch.delenv("SCHULPLAN_REPORT_VERSIONS", raising=False)
    client = DiagnosticClient("https://reports.example.test/diagnostics", __version__, "linux")
    statuses = []

    async def receive_request(payload, *, query=b""):
        body = json.dumps(payload).encode()
        scope = {"type": "http", "method": "POST", "path": "/diagnostics",
                 "query_string": query, "client": ("198.51.100.14", 1234),
                 "headers": [(b"content-type", b"application/json"),
                             (b"content-length", str(len(body)).encode())]}

        async def receive():
            return {"type": "http.request", "body": body}

        async def send(message):
            if "status" in message:
                statuses.append(message["status"])

        await application(scope, receive, send)

    async def post(url, payload):
        assert url == "https://reports.example.test/diagnostics"
        assert payload == {"code": "demo_load_failed", "version": __version__, "platform": "linux"}
        await receive_request(payload)
        await receive_request(payload)
        await receive_request({**payload, "student": "someone"})
        await receive_request(payload, query=b"student=someone")
        await receive_request({**payload, "version": "777.1.0"})

    monkeypatch.setattr(client.transport, "post", post)
    await client.send("demo_load_failed")
    assert statuses == [204, 204, 400, 400, 400]
    with sqlite3.connect(database) as db:
        assert db.execute("select * from diagnostic_counts").fetchall() == [
            ("demo_load_failed", __version__, "linux", 2)
        ]
