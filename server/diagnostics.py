"""ASGI receiver for explicitly submitted, allowlisted diagnostic counts."""

import asyncio
import os
from pathlib import Path
import sqlite3

from all4schools import __version__
from all4schools.report_contract import ERROR_CODES, PLATFORMS, version_key

from .report_payload import read_json_submission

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
    elif scope["path"] == "/schema-reports" and os.environ.get("SCHULPLAN_SCHEMA_REPORTS_DB"):
        from .schema_reports import receive_schema_report

        status = await receive_schema_report(scope, receive)
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": b""})


async def receive_report(scope, receive) -> int:
    status, report = await read_json_submission(scope, receive, MAX_REPORT_BYTES)
    if status != 200:
        return status
    try:
        if not isinstance(report, dict) or set(report) != {"code", "version", "platform"}:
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
