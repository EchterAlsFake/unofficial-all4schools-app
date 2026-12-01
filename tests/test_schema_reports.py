from contextlib import asynccontextmanager
import json
import sqlite3
from types import SimpleNamespace

from server.diagnostics import application
from server import schema_reports as receiver

from all4schools.schema_reports import SchemaReportClient, project_fields


async def test_schema_only_submission_retry_deletion_and_expiry(tmp_path, monkeypatch):
    database = tmp_path / "schema.sqlite3"
    monkeypatch.setenv("SCHULPLAN_SCHEMA_REPORTS_DB", str(database))
    report = {
        "version": 1,
        "endpoint": "replacement-notices",
        "fields": project_fields("replacement-notices", [
            {"Title": "Private name", "Text": {"private key": "private value"}, "another secret key": 5},
            {"Title": None, "Text": ["private list item"]},
        ]),
        "receipt": "07" * 16,
    }
    assert report["fields"] == {"Text": ["array", "object"], "Title": ["null", "string"]}

    async def request(method, value, *, headers=()):
        body = json.dumps(value).encode()
        scope = {"type": "http", "method": method, "path": "/schema-reports", "query_string": b"",
                 "client": ("198.51.100.27", 1234), "headers": [
                     (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), *headers,
                 ]}
        messages = []

        async def receive():
            return {"type": "http.request", "body": body}

        async def send(message):
            messages.append(message)

        await application(scope, receive, send)
        return messages[0]["status"]

    client = SchemaReportClient("https://reports.example.test/schema-reports")

    async def post(url, payload):
        assert url == client.url and payload == report
        assert await request("POST", payload) == 204

    @asynccontextmanager
    async def delete(method, url, *, payload):
        assert url == client.url and method == "DELETE" and payload == {"receipt": report["receipt"]}
        yield SimpleNamespace(status_code=await request(method, payload))

    monkeypatch.setattr(client.transport, "post", post)
    monkeypatch.setattr(client.transport, "open", delete)
    await client.send(report)
    await client.send(report)
    assert await request("POST", report | {"fields": {"Title": ["string"]}}) == 409
    assert await request("POST", report | {"fields": {"unknown key": ["string"]}}) == 400
    assert await request("POST", report | {"fields": {"Title": ["student name"]}}) == 400
    assert await request("POST", report, headers=[(b"authorization", b"Bearer private")]) == 400
    with sqlite3.connect(database) as connection:
        digest, payload = connection.execute("SELECT receipt_hash, payload FROM schema_reports").fetchone()
        assert len(digest) == 64 and report["receipt"] not in digest
        assert json.loads(payload) == {key: value for key, value in report.items() if key != "receipt"}
    await client.delete(report["receipt"])
    await client.delete(report["receipt"])
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT payload FROM schema_reports").fetchall() == []
    await client.send(report)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE schema_reports SET expires_at = 0")
    receiver.update_reports(database, "PURGE")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT payload FROM schema_reports").fetchall() == []
    monkeypatch.delenv("SCHULPLAN_SCHEMA_REPORTS_DB")
    assert await request("POST", report) == 404
