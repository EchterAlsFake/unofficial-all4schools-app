<p align="center">
  <img src="packaging/android/planstunde.svg" width="84" alt="Planstunde icon">
</p>
<h1 align="center">Planstunde</h1>
<p align="center">Check your timetable, substitutions and absences with your All4Schools account.</p>

<p align="center">
  <a href="https://github.com/EchterAlsFake/unofficial-all4schools-app/actions/workflows/checks.yml"><img src="https://github.com/EchterAlsFake/unofficial-all4schools-app/actions/workflows/checks.yml/badge.svg" alt="Build and test checks"></a>
  <a href=".python-version"><img src="https://img.shields.io/badge/Python-3.15-3776AB?logo=python&amp;logoColor=white" alt="Python 3.15"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-6a48ad" alt="AGPL 3.0 or later"></a>
</p>

<p align="center">
  <a href="#run-from-source">Run from source</a> ·
  <a href="docs/integration.md#school-directory">School directory</a> ·
  <a href="docs/building.md">Build for your device</a> ·
  <a href="#privacy">Privacy</a>
</p>

<table align="center">
  <tr><th>Android</th><th>Desktop</th></tr>
  <tr>
    <td valign="top"><img src="docs/images/timetable-android.webp" width="232" alt="Planstunde on Android showing a daily agenda with a room change and a cancellation"></td>
    <td valign="top"><img src="docs/images/timetable-desktop.webp" width="590" alt="Planstunde on desktop showing the weekly sidebar and Monday’s agenda"></td>
  </tr>
</table>

<p align="center"><sub>Both screenshots use fictional school data.</sub></p>

## 🗓️ What you can do

- **See what changed.** Check today’s lessons, room changes, substitutions and cancellations. On a wider screen, keep the week open beside the day’s agenda.
- **Check your absences.** See missed lessons, late arrivals and excuse status. When your school provides the calculation rules, Planstunde also shows missed days.
- **Get local alerts.** Opt in to [notifications](docs/notifications.md) for timetable and absence changes.
- **Make it yours.** Choose German or English, light or dark mode, high contrast, reduced motion and your own subject colors. Use **Settings → Transfer settings** to move appearance settings to another device.

Pick your school from the list or enter the portal URL supplied by your school. The features available to you depend on what your school enables. **API Lab** is an optional tool for investigating those differences. [Add a school to the directory](docs/integration.md#school-directory).

## Run from source

Install [uv](https://docs.astral.sh/uv/), then run these commands from the repository root. Qt Quick renders the UI and Python 3.15 runs the app.

```sh
uv sync --locked
uv run --no-sync python packaging/patch_qtasyncio.py .venv
uv run --no-sync planstunde
```

The [build guide](docs/building.md) covers standalone desktop builds, Android APKs and the iOS workflow. On Linux, run the tests with `QT_QPA_PLATFORM=offscreen uv run --no-sync python -m pytest`. On PowerShell, set `$env:QT_QPA_PLATFORM = "offscreen"` before running the test command.

## Privacy

Planstunde connects directly to your school portal. Saving your sign-in is optional. The local vault uses Argon2id and AES-256-GCM. It can open with a PIN or passphrase, or with device biometrics on supported Android and iOS devices. You can remove the saved sign-in from Settings. [Portal access and saved sign-in](docs/integration.md).

Diagnostics, update checks and API Lab submissions have separate controls. API Lab previews stay local in the default build. [Optional services](docs/release-services.md).

## 📁 Repository map

| Path | What’s there |
| --- | --- |
| [`src/all4schools/`](src/all4schools/) | App state, portal client, vault, and QML screens in `qml/` |
| [`packaging/`](packaging/) | Desktop, Android and iOS build scripts and native integrations |
| [`server/`](server/) | Receivers for optional diagnostics and API Lab reports |
| [`tests/`](tests/) | Portal, vault, notification and UI tests using synthetic data |
| [`docs/`](docs/) | Setup, builds and feature documentation |

## License

Planstunde is an independent project. All4Schools is a product of C & C Media GmbH. Planstunde is licensed under the [GNU Affero General Public License, version 3 or later](LICENSE).


## How the server handles data

School sign-in and timetable requests go to the selected school's portal. The [portal client](src/all4schools/portal.py) and [account storage documentation](docs/integration.md) describe that path.

Diagnostics default to Off. Manual and Automatic reporting use the same [GlitchTip payloads](src/all4schools/diagnostics.py). The [service documentation](docs/release-services.md#diagnostics) describes consent, timetable sampling and retention. The legacy [receiver and SQLite schema](server/diagnostics.py) show the counter that an accepted aggregate report increments. The [contract](src/all4schools/report_contract.py) defines the permitted categories. The [container build](server/Containerfile) shows the process arguments, including the access-log setting.

The separate [schema-report implementation](server/schema_reports.py) supports receipt-based deletion when an operator enables that endpoint. The deployed aggregate diagnostics service exposes only the counts endpoint. Donation processing is planned.
