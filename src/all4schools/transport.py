"""Direct, bounded HTTPS requests via eaf_base_api's owned async session."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import urlsplit

from base_api import BaseCore
from base_api.modules.config import RuntimeConfig
from curl_cffi.requests import Response

network_observer = ContextVar[Callable[[int], None] | None]("network_observer", default=None)


class RequestRejected(Exception):
    def __init__(self, status: int | None = None) -> None:
        self.status = status
        super().__init__("HTTPS request failed")


def https_origin(url: str) -> tuple[str, int]:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or any(char.isspace() or char == "\\" for char in url)
    ):
        raise ValueError("Expected an HTTPS URL without credentials or fragments")
    port = parsed.port
    if port == 0:
        raise ValueError("Expected a valid HTTPS port")
    return parsed.hostname, port if port is not None else 443


class DirectTransport:
    def __init__(self, origin: str) -> None:
        self.origin = https_origin(origin)

    @asynccontextmanager
    async def open(
        self, method: str, url: str, *, payload: dict[str, Any] | None = None,
        timeout: int = 20, bearer: str | None = None, envelope: bytes | None = None,
    ) -> AsyncIterator[Response]:
        if https_origin(url) != self.origin:
            raise ValueError("Request must stay on the configured origin")

        config = RuntimeConfig()
        config.impersonation = None
        config.verify_ssl = True
        config.trust_env = False
        config.timeout = timeout
        core = BaseCore(configuration=config)
        headers = {"Accept-Encoding": "identity"}
        if envelope is not None:
            headers["Content-Type"] = "application/x-sentry-envelope"
        if bearer is not None:
            headers["Authorization"] = f"Bearer {bearer}"

        observer = network_observer.get()
        if observer:
            observer(1)
        try:
            # BaseCore.request adds automatic challenge handling. Use its HTTPS session directly.
            async with core:
                session = core.session
                assert session is not None
                async with session.stream(
                    method, url, json=payload, allow_redirects=False,
                    **({"content": envelope} if envelope is not None else {}),
                    headers=headers,
                ) as response:
                    try:
                        if not 200 <= response.status_code < 300:
                            raise RequestRejected(response.status_code)
                        yield response
                    finally:
                        # Stop libcurl before its stream context waits for the transfer.
                        if response.quit_now is not None:
                            response.quit_now.set()
        finally:
            if observer:
                observer(-1)

    async def check_connection(self, url: str) -> None:
        # Even a redirect or a server that rejects HEAD proves that TLS connected.
        try:
            async with self.open("HEAD", url, timeout=8):
                pass
        except RequestRejected as exc:
            if exc.status is None:
                raise

    async def read(self, url: str, *, limit: int) -> bytes:
        return await self.request_bytes("GET", url, limit=limit)

    async def request_bytes(
        self, method: str, url: str, *, limit: int,
        payload: dict[str, Any] | None = None, bearer: str | None = None,
    ) -> bytes:
        data = bytearray()
        async with self.open(method, url, payload=payload, bearer=bearer) as response:
            async for chunk in response.aiter_content():
                if len(data) + len(chunk) > limit:
                    raise RequestRejected()
                data.extend(chunk)
        return bytes(data)

    async def post(self, url: str, payload: dict[str, str]) -> None:
        async with self.open("POST", url, payload=payload) as response:
            if response.status_code != 204:
                raise RequestRejected(response.status_code)
