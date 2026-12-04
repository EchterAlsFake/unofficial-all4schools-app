# Build Planstunde

The app uses Python 3.15 and Qt for Python 6.12. The repository includes adaptations of the owner's Porn Fetch QtAsyncio and deployment scripts and Android native recipes. The original scripts came from `16f239477516ffc927a1f7d5979c49a61425d2ec`. The owner's adaptations are available under the project's AGPL-3.0-or-later license. The [notice inventory](../packaging/licenses.md) records the third-party sources.

The default Android, iOS and macOS identifier is `me.echteralsfake.planstunde`. The app uses `EchterAlsFake` as its Qt organization and `planstunde.echteralsfake.me` as its organization domain.

## Desktop

Run the app from the uv environment as described in the [README](../README.md). To build a standalone app on the target OS, install its compiler toolchain and run. On Linux, install `patchelf` into the uv environment as well.

```sh
uv pip install Nuitka==4.3.4 ordered-set
uv run --no-sync python packaging/build_desktop.py
```

Builds are staged under `build/desktop/`. The standalone bundle omits Qt's QML debugging plugins. On Linux, if `strip` is available, the builder also removes debug information from the packaged curl wrapper. Check startup, window resizing, file dialogs, shutdown and HTTPS before distributing a build. Sign public installers with the platform's signing tools and include the corresponding source and dependency notices.

Standalone desktop and iOS bundles include `Legal/license.txt` and `Legal/third_party_notices.txt`. On macOS they are in `Contents/Resources/Legal/`. Android APKs include both files in `res/raw/`. The notices identify the application source revision for builds from Git.

## Signed release artifacts

Run **Build and publish Planstunde** from `main`. Choose a version, channel, desktop platforms and publication destination. The optional iOS ARM64 IPA uses the signing environment's provisioning profile. **Build iOS** produces a separate device IPA for re-signing. [Publication instructions](release-services.md#desktop-update-channel).

Add the following secrets to the repository's `signing` environment.

| Target | Secrets |
| --- | --- |
| Windows | `CERTUM_EMAIL` and `CERTUM_OTP` for the SimplySign account and its TOTP seed |
| macOS | `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `APPLE_ID`, `APPLE_APP_PASSWORD` and `APPLE_TEAM_ID` |
| iOS | `IOS_CERT_P12_BASE64` (or `IOS_CERT_12_BASE64`), `IOS_CERT_PASSWORD`, `IOS_PROVISION_PROFILE_BASE64` and `APPLE_TEAM_ID` |

The macOS certificate is a **Developer ID Application** identity. The iOS certificate is an **Apple Distribution** identity authorized by an Ad Hoc or App Store Connect profile for `me.echteralsfake.planstunde`. Ad Hoc profiles authorize installation on the devices listed in the profile. App Store Connect profiles are for submission to Apple. The provisioned iOS IPA stays in Actions unless you select the App Store Connect upload option. The chosen destination controls desktop publication.

**Verify release artifacts** downloads each published file and verifies its SHA-256 checksum. The build calls this workflow automatically. To verify an existing run without rebuilding, dispatch it with that run ID. Windows verifies Authenticode signatures inside the ZIP. macOS verifies the Developer ID signatures and the stapled notarization ticket. iOS checks the app and nested signatures, embedded profile, certificate and entitlements. Linux ships as a checksum-verified archive. Run `python3 packaging/release_artifact.py --verify <archive>` beside the downloaded checksum for an additional local check.

## Android

Use a Linux host with JDK 21, Ant, the Rust toolchain managed by rustup, the Android SDK Platform and Build Tools 36, and NDK r28c. The app targets Android API 36, with API 28 as the minimum. The build takes your matching API 28 wheel pair and patches QtAsyncio inside the target wheel as well as the build environment. The Android recipes build the locked Cryptography version against the bundled OpenSSL for the local vault.

```sh
uv sync --locked
uv pip install 'buildozer @ git+https://github.com/kivy/buildozer.git@fe2a18cfedd28d45329d47eae8545c81c6e8fe9a' cython==3.3.0 jinja2 pkginfo tqdm pip
mkdir -p build/mobile-inputs/android
gh release download 6.12.0-api28 -R EchterAlsFake/PySide6-to-Android \
  -D build/mobile-inputs/android -p '*cp315-cp315-android_aarch64.whl'
uv run --no-sync python packaging/build_android.py \
  --wheels build/mobile-inputs/android --sdk "$ANDROID_SDK_ROOT" --ndk "$ANDROID_NDK_ROOT"
```

To get the ARM64 test APK from GitHub Actions, dispatch **Checks** and select **Build an installable Android ARM64 test APK**. Download the **Planstunde-android-arm64** artifact from that run.

The default local build produces an ARM64 debug APK under `build/android-aarch64/`. Use the x86-64 wheel pair and `--arch x86_64` for an emulator. Use `--dry-run` to check inputs and deployment commands. Install the resulting debug build on a test device with `adb install -r <apk>`. Check startup, timetable navigation, grades, foreground and background transitions, and network behavior.

The Android build keeps Qt libraries reachable from the app's QML imports, Python bindings and Android startup modules. It uses Basic controls for the app and its Qt file dialogs, so the APK can omit the other dialog styles. A verified trimmed wheel is reused when its source, QML imports and packaging scripts match. When adding a Python Qt import or a dynamically loaded plugin, update the runtime roots in [android_runtime.py](../packaging/android_runtime.py) and test the APK.

## iOS

Run **Build iOS** in GitHub Actions to compile the ARM64 device app on macOS with Xcode 26.3. Download the `Planstunde-ios-arm64` artifact for the IPA, checksum and validation report. The IPA is ad-hoc signed for re-signing with your own Apple provisioning. For a build from your Mac, use the steps below.

1. Download both `cp315-cp315-ios_arm64.whl` assets, the Python 3.15.0rc2 XCFramework, the build scripts archive, and `SHA256SUMS` from the [iOS 6.12 release](https://github.com/EchterAlsFake/PySide6-to-iOS/releases/tag/6.12.0-ios15-cp315). The build verifies the pinned manifest and each asset.
2. Install Xcode, Rust via rustup, and the PySide6 `scripts/requirements-ios.txt` host dependencies in the uv environment. Run `uv run --no-sync python packaging/build_ios.py --inputs <release-assets> --bundle-id <your-bundle-id>`. The script takes the iOS CFFI wheel from `uv.lock`, builds the locked curl-cffi wrapper against pinned curl-impersonate and cross-compiles the locked Cryptography extension with static OpenSSL for Argon2id support. Pass `--native <device-extensions>` to supply prebuilt extensions.
3. Open `build/ios/app/deployment/ios_arm64/Planstunde.xcodeproj`, select a provisioning team, and run on the iPhone. Verify startup, HTTPS, Face ID or Touch ID, PIN fallback, and background transitions. Build and retest with a matching stable Python 3.15 kit before public distribution.

The mobile device builds use the owner's [Android](https://github.com/EchterAlsFake/PySide6-to-Android/releases/tag/6.12.0-api28) and [iOS](https://github.com/EchterAlsFake/PySide6-to-iOS/releases/tag/6.12.0-ios15-cp315) artifacts.

Both mobile builds stage the runtime files listed under `tool.pyside6-project.files` in `pyproject.toml`. Add new app resources there when needed. The iOS script verifies vendor wheel hashes against `uv.lock` and reuses matching native downloads on subsequent local builds.

## Update translations

German is the source language. Refresh the English catalog with Qt Linguist, update any new entries in `qml_en.ts`, and regenerate the bundled `qml_en.qm`.

```sh
uv run --no-sync pyside6-lupdate -source-language de -target-language en -locations none \
  -extensions qml,py src/all4schools/qml src/all4schools/app.py src/all4schools/student.py \
  -ts src/all4schools/qml/i18n/qml_en.ts
uv run --no-sync pyside6-lrelease src/all4schools/qml/i18n/qml_en.ts
```

## Upload an iOS build to App Store Connect

Create the iOS app record for `me.echteralsfake.planstunde` in App Store Connect. In the GitHub `signing` environment, set `ASC_KEY_ID`, `ASC_ISSUER_ID` and `ASC_PRIVATE_KEY` (the original PEM contents of the Apple team API key). The key needs upload access. Configure the distribution certificate and the App Store Connect provisioning profile described above.

On `main`, open **Build and publish Planstunde**, enter the store version (for example `1.0.0`) and select **Build, verify and upload iOS to App Store Connect**. This option includes the signed iOS build. Choose **build-only** as the destination to leave the desktop packages in Actions. The upload uses the IPA from the same verified run. After Apple processes it, select the build in App Store Connect and submit it for review there.
