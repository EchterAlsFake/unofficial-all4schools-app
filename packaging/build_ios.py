"""Generate the Planstunde ARM64 Xcode project with the verified Python 3.15 kit."""

import argparse
import configparser
import hashlib
import json
from pathlib import Path
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tomllib

from all4schools import APP_NAME, BUNDLE_ID, __version__
from bundle_licenses import build as build_licenses
from build_ios_native import prepare_native
from mobile_inputs import QML_FILES, ROOT, patch_wheel, stage_app, verify_asset

IOS_MANIFEST_HASH = "6b8d8de1e6bd31b2c6e7b8d458eae9c6b4032a58a668f7d12cfb4eed64ca3c56"
IOS_RESOURCES = ROOT / "packaging" / "ios"


def build_biometrics(xcframework: Path, vendor: Path) -> None:
    sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
    subprocess.run([
        "xcrun", "--sdk", "iphoneos", "clang", "-target", "arm64-apple-ios15.0",
        "-isysroot", sdk, "-O2", "-fobjc-arc", "-dynamiclib", "-undefined", "dynamic_lookup",
        "-I", str(xcframework / "ios-arm64/Python.framework/Headers"),
        str(IOS_RESOURCES / "biometrics.m"),
        "-framework", "Foundation", "-framework", "Security", "-framework", "LocalAuthentication",
        "-framework", "UserNotifications",
        "-Wl,-exported_symbol,_PyInit__schulplan_biometrics",
        "-o", str(vendor / "_schulplan_biometrics.cpython-315-iphoneos.so"),
    ], check=True)


def stage_dependencies(vendor: Path, native: Path) -> None:
    pins = {item["name"]: item for item in tomllib.loads(
        (ROOT / "uv.lock").read_text()
    )["package"]}
    dependencies = ("cachetools", "certifi", "eaf-base-api", "pycparser", "tenacity", "tzdata",
                    "cffi", "cryptography", "curl-cffi")
    requirements = vendor.with_name("ios-vendor-requirements.txt")
    requirements.write_text("\n".join(
        f"{name}=={pins[name]['version']} "
        + " ".join(f"--hash={wheel['hash']}" for wheel in pins[name]["wheels"])
        for name in dependencies
    ) + "\n", encoding="utf-8")
    subprocess.run(
        ["uv", "pip", "install", "--no-deps", "--only-binary", ":all:", "--require-hashes",
         "--target", str(vendor), "--requirements", str(requirements)],
        check=True,
    )
    # Keep the host wheels' Python modules and replace their native code with the device extensions.
    for extension in vendor.rglob("*.so"):
        extension.unlink()
    host_dylibs = vendor / "curl_cffi" / ".dylibs"
    if host_dylibs.exists():
        shutil.rmtree(host_dylibs)
    for filename in ("_cffi_backend.cpython-315-iphoneos.so", "curl_cffi/_wrapper.cpython-315-iphoneos.so",
                     "cryptography/hazmat/bindings/_rust.abi3.so"):
        source = native / filename
        report = subprocess.check_output(["xcrun", "vtool", "-show-build", str(source)], text=True)
        if not re.search(r"^\s*platform IOS\s*$", report, re.MULTILINE):
            raise SystemExit(f"Expected an iOS device extension: {source}")
        subprocess.run(["lipo", str(source), "-verify_arch", "arm64"], check=True)
        shutil.copyfile(source, vendor / filename)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="Verified release wheel and tool archives")
    parser.add_argument("--native", type=Path,
                        help="Use prebuilt device extensions instead of building them locally")
    parser.add_argument("--bundle-id", default=BUNDLE_ID)
    args = parser.parse_args()
    if sys.platform != "darwin" or shutil.which("xcodebuild") is None:
        parser.error("Xcode on macOS is required")

    inputs = args.inputs.resolve()
    manifest = inputs / "SHA256SUMS"
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != IOS_MANIFEST_HASH:
        raise SystemExit("Unrecognized iOS release manifest")
    wheel = inputs / "pyside6-6.12.0-6.12.0-cp315-cp315-ios_arm64.whl"
    shiboken = inputs / "shiboken6-6.12.0-6.12.0-cp315-cp315-ios_arm64.whl"
    runtime = inputs / "python-3.15.0rc2-iOS-XCframework.tar.gz"
    tools = inputs / "PySide6-to-iOS-build-scripts.tar.gz"
    for item in (wheel, shiboken, runtime, tools):
        verify_asset(item, manifest)

    working = ROOT / "build" / "ios"
    working.mkdir(parents=True, exist_ok=True)
    shutil.unpack_archive(runtime, working, filter="data")
    shutil.unpack_archive(tools, working, filter="data")
    xcframework = working / "Python.xcframework"
    if not xcframework.is_dir():
        raise SystemExit("Python.xcframework is missing")
    native_wheel = working / "inputs" / wheel.name
    patch_wheel(wheel, native_wheel)
    app = working / "app"
    stage_app(app)
    build_licenses(app / "Legal", "ios", xcframework / "lib/python3.15/LICENSE.txt")
    vendor = working / "vendor"
    if vendor.exists():
        shutil.rmtree(vendor)
    native = args.native.resolve() if args.native else prepare_native(working / "native", xcframework)
    stage_dependencies(vendor, native)
    build_biometrics(xcframework, vendor)

    helper = working / "PySide6-to-iOS/scripts/patch-ios-deploy.py"
    subprocess.run([sys.executable, helper, "--python", sys.executable], check=True)
    subprocess.run([sys.executable, ROOT / "packaging/patch_ios_deploy.py"], check=True)
    config = configparser.ConfigParser()
    config["app"] = {"title": APP_NAME, "project_dir": str(app), "input_file": str(app / "main.py"),
                     "icon": "", "project_file": str(app / "pyproject.toml")}
    config["qt"] = {"modules": "Core,Gui,Network,OpenGL,Qml,Quick,QuickControls2,QuickDialogs2",
                    "qml_files": QML_FILES}
    config["ios"] = {"bundle_id": args.bundle_id, "deployment_target": "15.0", "version": __version__,
                     "wheel_pyside": str(native_wheel), "wheel_shiboken": str(shiboken),
                     "xcframework_path": str(xcframework)}
    spec = app / "pysidedeploy.spec"
    with spec.open("w") as handle:
        config.write(handle)
    deploy = Path(sys.executable).parent / "pyside6-ios-deploy"
    subprocess.run([deploy, "-c", spec], cwd=app, check=True)

    output = app / "deployment" / "ios_arm64"
    project = output / f"{APP_NAME}.xcodeproj" / "project.pbxproj"
    text = project.read_text()
    pattern = r'(/\* Copy Python Packages \*/ = \{.*?shellScript = )("(?:\\.|[^"\\])*");'
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit("Generated iOS bundle copy phase was not found")
    framework_script = shlex.quote(str(xcframework / "build" / "utils.sh"))
    framework_path = shlex.quote(os.path.relpath(xcframework, output))
    shell = (
        f'set -e\nrsync -a {shlex.quote(str(app / "src") + "/")} "$CODESIGNING_FOLDER_PATH/src/"\n'
        f'rsync -a {shlex.quote(str(app / "Legal") + "/")} "$CODESIGNING_FOLDER_PATH/Legal/"\n'
        f'cp {shlex.quote(str(app / "main.py"))} "$CODESIGNING_FOLDER_PATH/main.py"\n'
        f'rsync -a {shlex.quote(str(vendor) + "/")} "$CODESIGNING_FOLDER_PATH/packages/"\n'
        f'cp -R {shlex.quote(str(IOS_RESOURCES / "de.lproj"))} {shlex.quote(str(IOS_RESOURCES / "en.lproj"))} "$CODESIGNING_FOLDER_PATH/"\n'
        f'. {framework_script}\n'
        'export EXPANDED_CODE_SIGN_IDENTITY="${EXPANDED_CODE_SIGN_IDENTITY:--}"\n'
        'export EXPANDED_CODE_SIGN_IDENTITY_NAME="${EXPANDED_CODE_SIGN_IDENTITY_NAME:-ad-hoc}"\n'
        f'process_dylibs {framework_path} packages\n'
    )
    project.write_text(text[:match.start(2)] + json.dumps(shell) + text[match.end(2):])
    plist = output / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(CFBundleDisplayName=APP_NAME, CFBundleIdentifier=args.bundle_id,
                CFBundleShortVersionString=__version__,
                CFBundleVersion=os.environ.get("PLANSTUNDE_IOS_BUILD_NUMBER", __version__),
                CFBundleLocalizations=["de", "en"],
                NSLocalNetworkUsageDescription="Planstunde benötigt Zugriff, um dein Schulportal zu erreichen, wenn es im lokalen Netzwerk liegt.",
                NSFaceIDUsageDescription="Entsperre deinen gespeicherten Schulzugang mit Face ID.")
    plist.write_bytes(plistlib.dumps(info))
    print(project.parent)


if __name__ == "__main__":
    main()
