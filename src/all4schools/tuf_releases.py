"""Desktop TUF channel with the same verified-download interaction as legacy builds."""

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
import hashlib
from pathlib import Path
import threading
from urllib.parse import urlsplit

from tuf.api.exceptions import DownloadHTTPError
from tuf.api.metadata import Metadata
from tuf.ngclient import Updater
from tuf.ngclient.fetcher import FetcherInterface
import urllib3

from .releases import InvalidRelease, MAX_PACKAGE, PACKAGE_SUFFIXES, Release, _FILENAME, version_key
from .transport import https_origin


class OriginFetcher(FetcherInterface):
    def __init__(self, base: str):
        self.origin = https_origin(base)

    def _fetch(self, url: str) -> Iterator[bytes]:
        if https_origin(url) != self.origin:
            raise InvalidRelease("Unexpected release origin")
        with urllib3.PoolManager() as http:
            with http.request("GET", url, preload_content=False, redirect=False,
                              retries=False, timeout=urllib3.Timeout(connect=10, read=30),
                              headers={"Accept-Encoding": "identity"}) as response:
                if response.status != 200:
                    raise DownloadHTTPError("Release request failed", response.status)
                yield from response.stream(65536, decode_content=False)


@dataclass(frozen=True)
class TufRelease(Release):
    target_path: str


class TufReleaseClient:
    def __init__(self, base: str, root: bytes, platform: str, arch: str, channel: str, cache: Path):
        if channel not in {"stable", "beta"} or urlsplit(base).query:
            raise ValueError("Invalid release channel")
        self.base = base.rstrip("/") + "/"
        self.fetcher = OriginFetcher(self.base)
        self.root = root
        self.platform = platform
        self.arch = arch
        self.channel = channel
        self.cache = cache / channel / hashlib.sha256(self.base.encode()).hexdigest()[:16]
        self.lock = threading.Lock()

    def _offer(self) -> TufRelease | None:
        with self.lock:
            self.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
            client = Updater(str(self.cache), self.base + "metadata/", fetcher=self.fetcher,
                             bootstrap=self.root)
            client.refresh()
            path = f"{self.platform}/{self.arch}/installer"
            target = client.get_targetinfo(path)
            if target is None:
                return None
            data = target.custom or {}
            filename = data.get("filename", "")
            if (data.get("app") != "planstunde" or data.get("channel") != self.channel
                    or not isinstance(filename, str) or not _FILENAME.fullmatch(filename)
                    or not filename.lower().endswith(tuple(PACKAGE_SUFFIXES[self.platform]))
                    or not 0 < target.length <= MAX_PACKAGE):
                raise InvalidRelease("Unexpected installer identity")
            version_key(data.get("version"))
            digest = target.hashes["sha256"]
            root = Metadata.from_file(str(self.cache / "root.json")).signed
            if root.consistent_snapshot:
                path = f"{self.platform}/{self.arch}/{digest}.installer"
            expires = min(Metadata.from_file(str(self.cache / f"{role}.json")).signed.expires
                          for role in ("targets", "snapshot", "timestamp"))
            return TufRelease(data["version"], filename, digest, target.length, expires, path)

    async def check(self, current: str, newest_seen: str) -> TufRelease | None:
        offer = await asyncio.to_thread(self._offer)
        if offer is None:
            return None
        if version_key(offer.version) < version_key(newest_seen):
            raise InvalidRelease("Release older than previously verified version")
        return offer if version_key(offer.version) > version_key(current) else None

    async def download(self, release: TufRelease, directory: Path) -> Path:
        fresh = await asyncio.to_thread(self._offer)
        if fresh is None or (fresh.version, fresh.filename, fresh.sha256, fresh.size) != (
                release.version, release.filename, release.sha256, release.size):
            raise InvalidRelease("Release changed after the offer")
        from .transport import DirectTransport
        from .releases import download_verified
        return await download_verified(DirectTransport(self.base), self.base + "targets/" + fresh.target_path,
                                       fresh, directory)
