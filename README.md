# Unofficial All4Schools client

An independent, mobile-first student app built with Python 3.15, asyncio, and Qt Quick. Choose your school or enter its All4Schools portal address, then sign in with your student account to load your weekly timetable. [School directory and contributions](docs/integration.md#school-directory)

Settings offers German and English, light and dark themes, purple, blue and teal accents, high contrast, and reduced motion. Cancelled and changed lessons have distinct labels. The edge glow shows network activity and stays static with reduced motion.

Opt in to [timetable notifications](docs/notifications.md) in Settings to get local alerts for newly changed or cancelled lessons while signed in.

After a successful school sign-in, choose whether to save it on this device. Android and iOS offer biometric unlock first when available, with an eight-digit PIN or passphrase as a fallback. You can also choose PIN or passphrase only, which is the default on desktop. Schulplan can enable biometrics later under **Settings → School account**.

When biometrics are enabled for a saved account, Schulplan prompts once when you start the app. Cancel the prompt to enter your vault PIN or passphrase.

iOS supports Face ID and Touch ID. On Android, the phone must rate the fingerprint or face sensor as Class 3 to authorize the vault's Keystore key. [Android biometric security classes](https://source.android.com/docs/security/features/biometric)

The app encrypts the username and school password in a local vault using Argon2id and AES-256-GCM. Choose random digits for a PIN, since a copy of the vault allows offline guesses. Biometric unlock protects a copy of the vault key with the Android Keystore or iOS Keychain. The saved account stays tied to its portal. You can sign in to a different school without replacing your saved account.

Remove saved sign-in in Settings to delete the local vault or start over after forgetting the PIN or passphrase. Schulplan stores the vault locally until you remove it. Android uses its no-backup directory and iOS marks the vault directory as excluded from backups. Desktop backup tools may copy the encrypted file.

## Run from source

```sh
uv sync --locked
uv run --no-sync python packaging/patch_qtasyncio.py .venv
uv run --no-sync python packaging/patch_qtasyncio.py .venv --verify
uv run --no-sync all4schools
```

Run `QT_QPA_PLATFORM=offscreen uv run --no-sync pytest` on Linux for the test suite. On PowerShell, set `$env:QT_QPA_PLATFORM = "offscreen"` first.

See [mobile and desktop builds](docs/building.md), [school integration](docs/integration.md), and [optional release services](docs/release-services.md).

This project uses the [GNU Affero General Public License, version 3 or later](LICENSE). All4Schools is a product of C & C Media GmbH. This independent project uses its own interface and assets.
