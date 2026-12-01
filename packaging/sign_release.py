"""Sign metadata for a desktop installer using an offline Ed25519 key."""

import argparse
import base64
from datetime import UTC, datetime, timedelta
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from all4schools.releases import PACKAGE_SUFFIXES, verify_release


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--platform", choices=PACKAGE_SUFFIXES, required=True)
    parser.add_argument("--arch", choices=("x86_64", "arm64"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    key = load_pem_private_key(args.key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error("Use an Ed25519 release signing key")
    now = datetime.now(UTC)
    with args.installer.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    payload = json.dumps({
        "filename": args.installer.name, "sha256": digest, "size": args.installer.stat().st_size,
        "version": args.version, "platform": args.platform, "arch": args.arch,
        "expires": (now + timedelta(days=30)).isoformat(),
    }, sort_keys=True, separators=(",", ":")).encode()
    envelope = json.dumps({
        "payload": base64.b64encode(payload).decode(),
        "signature": base64.b64encode(key.sign(payload)).decode(),
    }).encode()
    verify_release(envelope, key.public_key().public_bytes_raw(), args.platform, args.arch, now)
    args.output.write_bytes(envelope + b"\n")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
