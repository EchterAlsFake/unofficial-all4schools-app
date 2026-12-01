# Optional release services

The source build starts with an empty [release configuration](../src/all4schools/release_config.json). The app presents settings for services configured at build time. Update checks and diagnostic submission require independent consent. School data stays on the device and its school service.

## Desktop update channel

Add `update_url` and `release_public_key` to the release configuration. Use an HTTPS base URL and the base64 encoding of the raw 32-byte Ed25519 public key. Keep the private key offline. This channel is for direct desktop builds. Mobile store builds use store updates.

- Upload the signed native installer at `packages/<filename>`.
- Run `uv run --no-sync python packaging/sign_release.py <installer> --key <offline-pem> --version <x.y.z> --platform <linux|windows|macos> --arch <x86_64|arm64> --output <manifest>`.
- Publish the manifest at `metadata/<platform>-<arch>.json` after the installer is available. Refresh metadata within its 30-day validity window. The app remembers the highest verified version, checks the signature, expiry, target, and package hash, and saves verified downloads for normal installation.

## Diagnostics

Set `diagnostics_url` to the HTTPS address of the `/diagnostics` receiver. The server only stores aggregate counts for known app versions, platform names, and fixed error codes. Each submission is initiated by the user.

Run the ASGI receiver behind your HTTPS ingress. This command binds it to the local loopback interface.

```sh
SCHULPLAN_DIAGNOSTICS_DB=/var/lib/schulplan/diagnostics.sqlite3 \
SCHULPLAN_REPORT_VERSIONS=0.1.0 \
uv run --with uvicorn uvicorn server.diagnostics:application \
  --host 127.0.0.1 --port 8810 --no-access-log --lifespan off --no-proxy-headers
```

Configure the ingress and any intermediaries to serve these paths without retaining request logs, IP addresses, request headers, or query strings. Client IPs are processed transiently to serve the HTTPS connection. Verify the running configuration with a test device before enabling either service in distributed builds.
