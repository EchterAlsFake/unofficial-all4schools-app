import base64
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import hashlib
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest

from all4schools.releases import InvalidRelease, ReleaseClient, verify_release, version_key

NOW = datetime.now(UTC)
PACKAGE = b"demo installer"


def signed_release(**overrides):
    key = Ed25519PrivateKey.generate()
    claims = {
        "filename": "Planstunde.exe", "version": "0.2.0", "platform": "windows", "arch": "x86_64",
        "expires": (NOW + timedelta(days=1)).isoformat(),
        "sha256": hashlib.sha256(PACKAGE).hexdigest(), "size": len(PACKAGE),
    }
    claims.update(overrides)
    payload = json.dumps(claims).encode()
    envelope = {
        "payload": base64.b64encode(payload).decode(),
        "signature": base64.b64encode(key.sign(payload)).decode(),
    }
    return json.dumps(envelope).encode(), key.public_key().public_bytes_raw()


def test_release_version_without_patch_number():
    envelope, key = signed_release(version="1.0")
    release = verify_release(envelope, key, "windows", "x86_64", NOW)
    assert release.version == "1.0"
    assert version_key("0.9.9") < version_key(release.version) == version_key("1.0.0") < version_key("1.0.1")


@pytest.mark.parametrize("overrides", [
    {"filename": "../Planstunde.exe"},
    {"filename": "Planstunde.apk"},
    {"expires": NOW.isoformat()},
    {"arch": "arm64"},
    {"size": True},
])
def test_reject_invalid_signed_metadata(overrides):
    envelope, key = signed_release(**overrides)
    with pytest.raises(InvalidRelease):
        verify_release(envelope, key, "windows", "x86_64", NOW)


def test_tampered_payload_rejected():
    envelope, key = signed_release()
    claims = json.loads(envelope)
    claims["payload"] = base64.b64encode(b'{"version":"9.9.9"}').decode()
    with pytest.raises(InvalidRelease):
        verify_release(json.dumps(claims).encode(), key, "windows", "x86_64", NOW)


async def test_update_rollback_integrity_and_cleanup(tmp_path):
    envelope, key = signed_release()
    client = ReleaseClient("https://updates.example.test", key, "windows", "x86_64")

    class PackageResponse:
        data = b"demo modified!"

        async def aiter_content(self):
            yield self.data

    response = PackageResponse()

    class InMemoryTransport:
        async def read(self, url, *, limit):
            assert url.endswith("/metadata/windows-x86_64.json")
            return envelope

        @asynccontextmanager
        async def open(self, method, url, *, timeout):
            assert method == "GET"
            assert timeout == 300
            assert url.endswith("/packages/Planstunde.exe")
            yield response

    client.transport = InMemoryTransport()
    with pytest.raises(InvalidRelease, match="older"):
        await client.check("0.1.0", "0.3.0")
    assert await client.check("0.2.0", "0.2.0") is None
    release = await client.check("0.1.0", "0.1.0")
    with pytest.raises(InvalidRelease):
        await client.download(release, tmp_path)
    assert not list(tmp_path.iterdir())
    response.data = PACKAGE
    existing = tmp_path / release.filename
    existing.write_bytes(b"existing user file")
    with pytest.raises(FileExistsError):
        await client.download(release, tmp_path)
    assert existing.read_bytes() == b"existing user file"
    existing.unlink()
    file = await client.download(release, tmp_path)
    assert file.read_bytes() == PACKAGE
