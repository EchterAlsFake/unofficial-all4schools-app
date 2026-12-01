"""Verification for the opt-in direct distribution channel."""

import base64
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from .transport import DirectTransport, https_origin


_VERSION = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(?:\.(0|[1-9][0-9]{0,5}))?")
_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_METADATA = 32 * 1024
MAX_PACKAGE = 512 * 1024 * 1024
PACKAGE_SUFFIXES = {"linux": {".appimage", ".deb", ".rpm"}, "windows": {".exe", ".msi"}, "macos": {".dmg", ".pkg"}}


def version_key(version: str) -> tuple[int, int, int]:
    match = _VERSION.fullmatch(version) if isinstance(version, str) else None
    if match is None:
        raise ValueError("Expected a numeric release version")
    return int(match[1]), int(match[2]), int(match[3] or 0)


class InvalidRelease(ValueError):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    filename: str
    sha256: str
    size: int
    expires: datetime


def verify_release(
    envelope: bytes, public_key: bytes, platform: str, arch: str, now: datetime
) -> Release:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        signed = json.loads(envelope)
        payload = base64.b64decode(signed["payload"], validate=True)
        signature = base64.b64decode(signed["signature"], validate=True)
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, payload)
        manifest = json.loads(payload)
        version = manifest["version"]
        version_key(version)
        expires = datetime.fromisoformat(manifest["expires"])
        filename = manifest["filename"]
        digest = manifest["sha256"]
        size = manifest["size"]
        if (
            manifest["platform"] != platform
            or manifest["arch"] != arch
            or expires <= now
            or not _FILENAME.fullmatch(filename)
            or Path(filename).suffix.lower() not in PACKAGE_SUFFIXES[platform]
            or not _SHA256.fullmatch(digest)
            or type(size) is not int
            or not 0 < size <= MAX_PACKAGE
        ):
            raise ValueError("Invalid package metadata")
    except (ValueError, TypeError, KeyError, InvalidSignature) as exc:
        raise InvalidRelease("Release metadata could not be verified") from exc
    return Release(version, filename, digest, size, expires)


class ReleaseClient:
    def __init__(self, base_url: str, key: bytes, platform: str, arch: str) -> None:
        https_origin(base_url)
        self.base_url = base_url.rstrip("/")
        self.key = key
        self.platform = platform
        self.arch = arch
        self.transport = DirectTransport(base_url)

    async def check(self, current: str, newest_seen: str) -> Release | None:
        url = f"{self.base_url}/metadata/{self.platform}-{self.arch}.json"
        envelope = await self.transport.read(url, limit=MAX_METADATA)
        release = verify_release(envelope, self.key, self.platform, self.arch, datetime.now(UTC))
        if version_key(release.version) < version_key(newest_seen):
            raise InvalidRelease("Release metadata is older than a previously verified release")
        if version_key(release.version) <= version_key(current):
            return None
        return release

    async def download(self, release: Release, directory: Path) -> Path:
        if release.expires <= datetime.now(UTC):
            raise InvalidRelease("The release metadata has expired")
        url = f"{self.base_url}/packages/{quote(release.filename)}"
        digest = hashlib.sha256()
        remaining = release.size
        destination = directory / release.filename
        temporary_path = None
        try:
            async with self.transport.open("GET", url, timeout=300) as response:
                with NamedTemporaryFile(dir=directory, prefix=".all4schools-", delete=False) as target:
                    temporary_path = Path(target.name)
                    async for chunk in response.aiter_content():
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise InvalidRelease("Downloaded package exceeds the signed size")
                        digest.update(chunk)
                        target.write(chunk)
            if remaining or digest.hexdigest() != release.sha256:
                raise InvalidRelease("Downloaded package failed verification")
            destination.hardlink_to(temporary_path)
            return destination
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
