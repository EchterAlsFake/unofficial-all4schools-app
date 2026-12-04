# Optional release services

The default GlitchTip destination is set in the [release configuration](../src/all4schools/release_config.json). The app presents settings for services configured at build time. Update checks, diagnostic submission and experimental schema submissions have separate controls. For ordinary use, school data stays on the device and its school service.

## Desktop update channel

In GitHub Actions, run **Build and publish Planstunde** on `main`. Enter a three-part version such as `1.0.1`, select `stable` or `beta`, then choose the desktop platforms and destination. The workflow embeds that version and channel in the app before packaging.

| Destination | Result |
| --- | --- |
| `build-only` | Download verified binaries and SHA-256 files from the Actions run. |
| `github` | Create a GitHub Release with the selected desktop packages and checksums. |
| `github-and-updates` | Publish the GitHub Release and authorize its exact bytes for the selected update feed. The run verifies the public signed offers after delivery. |

To publish a successful build-only run later, run **Publish a verified Planstunde build** on `main` with its run ID while the artifacts are available. Each version/channel tag is immutable. Choose the feed destination on first publication. Stable tags use `v1.0.1`; Beta uses `v1.0.1-beta`. Build separately for each channel because its URL is embedded. A release must pass verification on every selected platform. An update to a subset of platforms preserves the previous offers for the others.

Windows x64 ships as an Authenticode-signed portable ZIP, Linux x64 as a tar.xz archive and Apple Silicon macOS as a signed and notarized DMG. The optional provisioned iOS IPA stays in Actions for its intended devices. Android uses its separate packaging process.

**What an update check sends.** When update checks are enabled, the desktop client requests TUF metadata from `https://planstunde.echteralsfake.me/repo/planstunde/<channel>/metadata/`. The request goes directly to that host. Installing a direct build supplies the public trust root. The client verifies signatures, expiry, version, product, channel and platform before offering the download. Choosing Download fetches the content-addressed package from the same host and verifies its size and digest before saving it for manual installation. A check or download exposes the connection IP to the host. The update protocol sends no account, school or device ID. [Client implementation](../src/all4schools/tuf_releases.py).

The Acer checks GitHub Releases roughly every three minutes. A separate CI signature authorizes the release version, channel, source commit, run ID and package digests. The Acer verifies the authorization and GitHub asset digests, then publishes one signed snapshot for the selected platforms. It renews metadata daily, including when there are no new releases. The TUF timestamp expires in seven days. [Build workflow](../.github/workflows/build-release.yml) · [Publication workflow](../.github/workflows/publish-release.yml).

Older direct builds can use the original Ed25519 manifest format with `update_url` and `release_public_key`. The app retains that client for builds configured with those fields.

## Diagnostics

Diagnostics default to **Off**. In Settings, **Manual** lets you send the latest fixed error code or a measured foreground timetable load yourself. Existing manual choices stay manual. **Automatic** sends newly occurring fixed error codes and samples roughly 1% of successful, non-demo foreground timetable fetches. Repeated errors of the same kind are limited to one send attempt per minute per app session. Automatic delivery is best effort, with no disk queue or offline replay. Switching modes discards pending timings and cancels outstanding diagnostic requests. These timings describe participating devices and successful fetches. The transaction timestamps are anchored to submission time. Automatic submission usually follows the fetch immediately, so its arrival can reveal approximately when the app was used. Each event includes a fresh random event ID, the app version and platform. Timings also use fresh trace and span IDs. The client sends no school identifier, lesson, portal URL, exception text, login, device identifier, cookies or headers from school requests. Turning off diagnostics clears the pending timing. Errors and transactions go to the operator’s self-hosted GlitchTip at `errors.ops.echteralsfake.me`, configured for 90 days of event retention. The ingress processes the connection IP and strips identifying headers before forwarding the envelope. [Client payload and transport](../src/all4schools/diagnostics.py).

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

The third tab is available with a signed-in student account. Students can test local previews with their current weekly timetable and absence overview. The Lab can also preview substitution notices and the student's own final grades when the school enables the corresponding widgets. It shows each planned request's HTTP method, path and status. Treat reports as potentially personal. The selected feature, field presence and field types can reveal details even after values are removed. Students can copy the preview and paste it into an email to the developer. Copying sends nothing and excludes the pilot receiver’s deletion code. In builds with an upload recipient, students can also review and explicitly send a report directly.

To enable uploads in a pilot build, set `schema_report_url` in the release configuration to your HTTPS `/schema-reports` endpoint. The app shows that destination next to the preview. Set `SCHULPLAN_SCHEMA_REPORTS_DB` to enable that route in the ASGI receiver above, using a separate private SQLite file. Otherwise the app can create local previews. The receiver accepts only allowlisted field names and JSON types. It saves a hash of the one-time deletion code alongside each report and returns the same success status for retries and repeat deletions. The operator can review the `payload` column of the `schema_reports` table privately.

The receiver expires reports after 14 days. Schedule `uv run --no-sync python -m server.schema_reports` with the same database environment variable to purge expired rows during idle periods. Keep this database out of long-lived backups, rate-limit the route at the ingress and apply the same logging controls as for diagnostics. Configure the pilot's privacy notice and operator contact before distributing a build that can send reports. Users can copy the deletion code and use **Delete a sent report** in the tab.
