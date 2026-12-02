# Optional release services

The default GlitchTip destination is set in the [release configuration](../src/all4schools/release_config.json). The app presents settings for services configured at build time. Update checks, diagnostic submission and experimental schema submissions have separate controls. For ordinary use, school data stays on the device and its school service.

## Desktop update channel

Add `update_url` and `release_public_key` to the release configuration. Use an HTTPS base URL and the base64 encoding of the raw 32-byte Ed25519 public key. Keep the private key offline. This channel is for direct desktop builds. Mobile store builds use store updates.

- Upload the signed native installer at `packages/<filename>`.
- Run `uv run --no-sync python packaging/sign_release.py <installer> --key <offline-pem> --version <x.y.z> --platform <linux|windows|macos> --arch <x86_64|arm64> --output <manifest>`.
- Publish the manifest at `metadata/<platform>-<arch>.json` after the installer is available. Refresh metadata within its 30-day validity window. The app remembers the highest verified version, checks the signature, expiry, target, and package hash, and saves verified downloads for normal installation.

## Diagnostics

With `"glitchtip": true`, the app offers two manual submissions. After opting in under Settings, send the latest fixed error code or the displayed duration of a successful foreground timetable load. Only the duration is measured. A timing is anchored to its submission time. Each event includes a fresh random event ID, the app version and platform. Timings also use fresh trace and span IDs. The client sends no school identifier, lesson, portal URL, exception text, login, device identifier, cookies or headers from school requests. Turning off diagnostics clears the pending timing. Errors and transactions go to the operator’s self-hosted GlitchTip at `errors.ops.echteralsfake.me`, configured for 90 days of event retention. The ingress processes the connection IP and strips identifying headers before forwarding the envelope. [Client payload and transport](../src/all4schools/diagnostics.py).

For the legacy aggregate receiver, omit `glitchtip` and set `diagnostics_url` to the HTTPS address of the `/diagnostics` receiver. The server only stores aggregate counts for known app versions, platform names, and fixed error codes. Each submission is initiated by the user.

Run the ASGI receiver behind your HTTPS ingress. This command binds it to the local loopback interface.

```sh
SCHULPLAN_DIAGNOSTICS_DB=/var/lib/schulplan/diagnostics.sqlite3 \
SCHULPLAN_REPORT_VERSIONS=1.0 \
uv run --with uvicorn uvicorn server.diagnostics:application \
  --host 127.0.0.1 --port 8810 --no-access-log --lifespan off --no-proxy-headers
```

Configure the ingress and any intermediaries to serve these paths without retaining request logs, IP addresses, request headers, or query strings. Client IPs are processed transiently to serve the HTTPS connection. Verify the running configuration with a test device before enabling either service in distributed builds.

## Experimental API Lab

The third tab is available with a signed-in student account. Students can test local previews with their current weekly timetable and absence overview. The Lab can also preview substitution notices and the student's own final grades when the school enables the corresponding widgets. It shows each planned request's HTTP method, path and status. Treat reports as potentially personal. The selected feature, field presence and field types can reveal details even after values are removed. A user must review and explicitly send each report in builds with an upload recipient.

To enable uploads in a pilot build, set `schema_report_url` in the release configuration to your HTTPS `/schema-reports` endpoint. The app shows that destination next to the preview. Set `SCHULPLAN_SCHEMA_REPORTS_DB` to enable that route in the ASGI receiver above, using a separate private SQLite file. Otherwise the app can create local previews. The receiver accepts only allowlisted field names and JSON types. It saves a hash of the one-time deletion code alongside each report and returns the same success status for retries and repeat deletions. The operator can review the `payload` column of the `schema_reports` table privately.

The receiver expires reports after 14 days. Schedule `uv run --no-sync python -m server.schema_reports` with the same database environment variable to purge expired rows during idle periods. Keep this database out of long-lived backups, rate-limit the route at the ingress and apply the same logging controls as for diagnostics. Configure the pilot's privacy notice and operator contact before distributing a build that can send reports. Users can copy the deletion code and use **Delete a sent report** in the tab.
