"""Check the real desktop client's signed metadata path with an isolated repository."""

import asyncio
from datetime import UTC, datetime, timedelta
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from securesystemslib.signer import CryptoSigner
from tuf.api.exceptions import DownloadHTTPError
from tuf.api.metadata import Metadata, MetaFile, Root, Snapshot, TargetFile, Targets, Timestamp
from tuf.ngclient.fetcher import FetcherInterface

from all4schools.releases import InvalidRelease
from all4schools.tuf_releases import TufReleaseClient


@pytest.mark.parametrize(("platform", "arch", "filename"), [
    ("linux", "x86_64", "Planstunde-1.0.1-linux-x86_64.tar.xz"),
    ("windows", "x86_64", "Planstunde-1.0.1-windows-x86_64.zip"),
    ("macos", "arm64", "Planstunde-1.0.1-macos-arm64.dmg"),
])
def test_channel_offer(tmp_path, platform, arch, filename):
    signer = CryptoSigner.generate_ed25519()
    expires = datetime.now(UTC) + timedelta(days=1)
    def signed(role):
        metadata = Metadata(role)
        metadata.sign(signer)
        return metadata.to_bytes()

    root = Root(expires=expires)
    for name in root.roles:
        root.add_key(signer.public_key, name)
    root_bytes = signed(root)
    files = {}

    class Fetcher(FetcherInterface):
        def _fetch(self, url):
            name = Path(urlsplit(url).path).name
            if name not in files:
                raise DownloadHTTPError("Missing", 404)
            yield files[name]

    client = TufReleaseClient("https://example.test/stable", root_bytes, platform, arch, "stable", tmp_path)
    client.fetcher = Fetcher()
    name = f"{platform}/{arch}/installer"
    target = TargetFile.from_data(name, b"example", ["sha256"])
    target.unrecognized_fields["custom"] = dict(app="planstunde", channel="stable", version="1.0.1", filename=filename)

    def serve(sequence, targets):
        data = signed(Targets(version=sequence, expires=expires, targets=targets))
        files[f"{sequence}.targets.json"] = data
        ref = MetaFile.from_data(sequence, data, ["sha256"])
        data = signed(Snapshot(version=sequence, expires=expires, meta={"targets.json": ref}))
        files[f"{sequence}.snapshot.json"] = data
        files["timestamp.json"] = signed(Timestamp(version=sequence, expires=expires,
                                                   snapshot_meta=MetaFile.from_data(sequence, data, ["sha256"])))

    serve(1, {})
    assert asyncio.run(client.check("1.0", "1.0")) is None
    serve(2, {name: target})
    offer = asyncio.run(client.check("1.0", "1.0"))
    assert offer.filename == filename
    assert offer.target_path == f"{platform}/{arch}/{hashlib.sha256(b'example').hexdigest()}.installer"
    assert asyncio.run(client.check("1.0.1", "1.0.1")) is None
    with pytest.raises(InvalidRelease):
        asyncio.run(client.check("1.0", "2.0"))
    target.custom["channel"] = "beta"
    serve(3, {name: target})
    with pytest.raises(InvalidRelease):
        asyncio.run(client.check("1.0", "1.0"))
