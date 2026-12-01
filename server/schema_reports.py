"""Stores submitted field types for review and accepts deletion by code."""

import asyncio
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

from all4schools.schema_reports import MAX_REPORT_BYTES, valid_receipt, valid_report

from .report_payload import read_json_submission

RETENTION_SECONDS = 14 * 24 * 3600
MAX_PENDING_REPORTS = 10000


def update_reports(database: Path, method: str, report: dict | None = None) -> int:
    now = int(time.time())
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS schema_reports (
                receipt_hash TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL,
                payload TEXT NOT NULL
            )
        """)
        connection.execute("DELETE FROM schema_reports WHERE expires_at <= ?", (now,))
        if report is None:
            return 204
        receipt_hash = hashlib.sha256(report["receipt"].encode("ascii")).hexdigest()
        if method == "DELETE":
            connection.execute("DELETE FROM schema_reports WHERE receipt_hash = ?", (receipt_hash,))
            return 204

        payload = json.dumps({key: value for key, value in report.items() if key != "receipt"}, sort_keys=True)
        previous = connection.execute(
            "SELECT payload FROM schema_reports WHERE receipt_hash = ?", (receipt_hash,),
        ).fetchone()
        if previous is not None:
            return 204 if previous[0] == payload else 409
        if connection.execute("SELECT count(*) FROM schema_reports").fetchone()[0] >= MAX_PENDING_REPORTS:
            return 503
        connection.execute("INSERT INTO schema_reports VALUES (?, ?, ?)",
                           (receipt_hash, now + RETENTION_SECONDS, payload))
        return 204


async def receive_schema_report(scope, receive) -> int:
    database = os.environ.get("SCHULPLAN_SCHEMA_REPORTS_DB")
    if not database:
        return 404
    method = scope["method"]
    if method not in ("POST", "DELETE"):
        return 405
    status, report = await read_json_submission(scope, receive, MAX_REPORT_BYTES)
    if status != 200:
        return status
    if method == "POST":
        accepted = valid_report(report)
    else:
        accepted = isinstance(report, dict) and set(report) == {"receipt"} and valid_receipt(report["receipt"])
    if not accepted:
        return 400
    try:
        return await asyncio.to_thread(update_reports, Path(database), method, report)
    except sqlite3.Error:
        return 503


if __name__ == "__main__":
    update_reports(Path(os.environ["SCHULPLAN_SCHEMA_REPORTS_DB"]), "PURGE")
