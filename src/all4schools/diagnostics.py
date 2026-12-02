"""Fixed diagnostic payload shared by the optional client and receiver."""

import sys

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
