"""Fixed diagnostic payload shared by the optional client and receiver."""

import json
import sys
import time
import uuid

from .report_contract import ERROR_CODES, PLATFORMS
from .transport import DirectTransport

def platform_name() -> str:
    from PySide6.QtCore import QSysInfo

    product = QSysInfo.productType()
    if product in {"android", "ios"}:
        return product
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")


class DiagnosticClient:
    def __init__(self, url: str, version: str, platform: str) -> None:
        self.url = url
        self.version = version
        self.platform = platform
        self.transport = DirectTransport(url)

    async def send(self, code: str) -> None:
        if code not in ERROR_CODES or self.platform not in PLATFORMS:
            raise ValueError("Only fixed application error codes may be reported")
        await self.transport.post(
            self.url, {"code": code, "version": self.version, "platform": self.platform}
        )


class GlitchTipClient(DiagnosticClient):
    """Send only the fields assembled here, using one random ID per submission."""

    DSN = "https://9e325ad2613f42aa9fa11f8b95c0068a@errors.ops.echteralsfake.me/2"

    def __init__(self, version: str, platform: str):
        super().__init__("https://errors.ops.echteralsfake.me/api/2/envelope/", version, platform)

    async def send(self, code: str) -> None:
        if code not in ERROR_CODES and code != "timetable_load_failed":
            raise ValueError("Unknown application error")
        await self._submit("event", {"message": code, "level": "error", "fingerprint": [code]})

    async def send_timing(self, milliseconds: int) -> None:
        if type(milliseconds) is not int or not 0 <= milliseconds <= 3_600_000:
            raise ValueError("Invalid load duration")
        # Anchor the duration to the send time so the timetable access time stays local.
        end = time.time()
        await self._submit("transaction", {
            "type": "transaction", "transaction": "timetable.load", "spans": [],
            "timestamp": end, "start_timestamp": end - milliseconds / 1000,
            "contexts": {"trace": {"op": "timetable.load", "status": "ok",
                                   "trace_id": uuid.uuid4().hex, "span_id": uuid.uuid4().hex[:16]}},
        })

    async def _submit(self, kind: str, fields: dict) -> None:
        if self.platform not in PLATFORMS:
            raise ValueError("Unknown platform")
        event_id = uuid.uuid4().hex
        event = {"event_id": event_id, "release": self.version, "platform": "python",
                 "tags": {"platform": self.platform}, **fields}
        parts = ({"event_id": event_id, "dsn": self.DSN}, {"type": kind}, event)
        envelope = b"".join(json.dumps(part, separators=(",", ":")).encode() + b"\n" for part in parts)
        async with self.transport.open("POST", self.url, envelope=envelope, timeout=5):
            pass
