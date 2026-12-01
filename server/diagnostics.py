"""ASGI receiver for explicitly submitted, allowlisted diagnostic counts."""

import asyncio
import json
import os
from pathlib import Path
import re
import sqlite3

from all4schools import __version__
from all4schools.diagnostics import ERROR_CODES, PLATFORMS
from all4schools.releases import version_key

MAX_REPORT_BYTES = 256


def add_count(database: Path, code: str, version: str, platform: str) -> None:
    connection = sqlite3.connect(database)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS diagnostic_counts (
                    code TEXT, version TEXT, platform TEXT, count INTEGER NOT NULL,
                    PRIMARY KEY (code, version, platform)
                )
            """)
            connection.execute("""
                INSERT INTO diagnostic_counts VALUES (?, ?, ?, 1)
                ON CONFLICT (code, version, platform) DO UPDATE SET count = count + 1
            """, (code, version, platform))
    finally:
        connection.close()


async def application(scope, receive, send):
    if scope["type"] != "http":
        return
    status = 404
    if scope["path"] == "/diagnostics":
        status = 405
        if scope["method"] == "POST":
            status = await receive_report(scope, receive)
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": b""})


async def receive_report(scope, receive) -> int:
    headers = dict(scope["headers"])
    if headers.get(b"content-type") != b"application/json":
        return 415
    if scope["query_string"] or any(key in headers for key in (b"cookie", b"authorization")):
        return 400
    length = headers.get(b"content-length", b"")
    if not re.fullmatch(rb"[0-9]{1,3}", length) or not 0 < int(length) <= MAX_REPORT_BYTES:
        return 413
    content = bytearray()
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return 400
        content.extend(message.get("body", b""))
        if len(content) > int(length):
            return 413
        if not message.get("more_body"):
            break
    if len(content) != int(length):
        return 400

    try:
        report = json.loads(content)
        if set(report) != {"code", "version", "platform"}:
            return 400
        code = report["code"]
        version = report["version"]
        platform = report["platform"]
        if code not in ERROR_CODES or platform not in PLATFORMS:
            return 400
        version_key(version)
        versions = os.environ.get("SCHULPLAN_REPORT_VERSIONS", __version__).split(",")
        if version not in versions:
            return 400
    except (ValueError, TypeError):
        return 400

    database = Path(os.environ.get("SCHULPLAN_DIAGNOSTICS_DB", "diagnostics.sqlite3"))
    try:
        await asyncio.to_thread(add_count, database, code, version, platform)
    except sqlite3.Error:
        return 503
    return 204
