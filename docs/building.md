# Build Schulplan

The app uses Python 3.15 and Qt for Python 6.12. The repository includes adaptations of the owner's Porn Fetch QtAsyncio and deployment scripts and Android native recipes. The original scripts came from `16f239477516ffc927a1f7d5979c49a61425d2ec`. Preserve Qt and dependency notices and confirm rights to redistribute the reused helpers and native dependencies before releasing a binary.

## Desktop

Run the app from the uv environment as described in the [README](../README.md). To build a standalone app on the target OS, install its compiler toolchain and run. On Linux, install `patchelf` into the uv environment as well.

```sh
uv pip install Nuitka==4.3.4 ordered-set
uv run --no-sync python packaging/build_desktop.py
```

Builds are staged under `build/desktop/`. Open the packaged app and check the three pages, width changes, shutdown, and HTTPS with a configured test update endpoint. For public builds, sign the installer with the platform's signing tools and include the corresponding source, dependency license notices, and installation information required by the licenses.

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

The default produces an ARM64 debug APK under `build/android-aarch64/`. Use the x86-64 wheel pair and `--arch x86_64` for an emulator. Use `--dry-run` to check inputs and deployment commands. Install the resulting debug build on a test device with `adb install -r <apk>`. Check startup, timetable navigation, grades, foreground and background transitions, and network behavior.

The Android build keeps Qt libraries reachable from the app's QML imports, Python bindings and Android startup modules. When adding a Python Qt import or a dynamically loaded plugin, update the runtime roots in [android_runtime.py](../packaging/android_runtime.py) and test the resulting APK on a device.

## iOS

Run **Build iOS** in GitHub Actions to compile the ARM64 device app on macOS with Xcode 26.3. Download the `Schulplan-ios-arm64` artifact for the IPA, checksum and validation report. The IPA is ad-hoc signed for re-signing with your own Apple provisioning. For a build from your Mac, use the steps below.

1. Download both `cp315-cp315-ios_arm64.whl` assets, the Python 3.15.0rc2 XCFramework, the build scripts archive, and `SHA256SUMS` from the [iOS 6.12 release](https://github.com/EchterAlsFake/PySide6-to-iOS/releases/tag/6.12.0-ios15-cp315). The build verifies the pinned manifest and each asset.
2. Install Xcode, Rust via rustup, and the PySide6 `scripts/requirements-ios.txt` host dependencies in the uv environment. Run `uv run --no-sync python packaging/build_ios.py --inputs <release-assets> --bundle-id <your-bundle-id>`. The script takes the iOS CFFI wheel from `uv.lock`, builds the locked curl-cffi wrapper against pinned curl-impersonate and cross-compiles the locked Cryptography extension with static OpenSSL for Argon2id support. Pass `--native <device-extensions>` to supply prebuilt extensions.
3. Open `build/ios/app/deployment/ios_arm64/Schulplan.xcodeproj`, select a provisioning team, and run on the iPhone. Verify startup, HTTPS, Face ID or Touch ID, PIN fallback, and background transitions. Build and retest with a matching stable Python 3.15 kit before public distribution.

The mobile device builds use the owner's [Android](https://github.com/EchterAlsFake/PySide6-to-Android/releases/tag/6.12.0-api28) and [iOS](https://github.com/EchterAlsFake/PySide6-to-iOS/releases/tag/6.12.0-ios15-cp315) artifacts.

## Update translations

German is the source language. Refresh the English catalog with Qt Linguist, update any new entries in `qml_en.ts`, and regenerate the bundled `qml_en.qm`.

```sh
uv run --no-sync pyside6-lupdate -source-language de -target-language en -locations none \
  -extensions qml,py src/all4schools/qml src/all4schools/app.py src/all4schools/student.py \
  -ts src/all4schools/qml/i18n/qml_en.ts
uv run --no-sync pyside6-lrelease src/all4schools/qml/i18n/qml_en.ts
```
