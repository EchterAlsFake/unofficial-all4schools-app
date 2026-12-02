"""Build Planstunde with the pinned Python 3.15 Android wheel pair."""

import argparse
import configparser
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from xml.etree import ElementTree
from zipfile import ZipFile

from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from all4schools import APP_NAME, BUNDLE_ID, __version__
from bundle_licenses import build as build_licenses, verify_package
from mobile_inputs import QML_FILES, ROOT, patch_wheel, sha256, stage_app, verify_asset
from patch_android_deploy import P4A_REVISION
from android_runtime import ANDROID_ABIS, BOOTSTRAP_MODULES, qml_imports, select_android_wheel

P4A_RUNTIME_PATCH = ROOT / "packaging" / "android" / "runtime.patch"
PACKAGE_DOMAIN, _, PACKAGE_NAME = BUNDLE_ID.rpartition(".")


def stage_launcher_assets(directory: Path) -> None:
    logo = ROOT / "packaging/android/planstunde.svg"
    svg = ElementTree.parse(logo).getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    background = svg.find("svg:rect", namespace).attrib["fill"]
    _, _, width, height = svg.attrib["viewBox"].split()
    android = "http://schemas.android.com/apk/res/android"
    resources = directory / "res"
    for folder in ("drawable", "values", "mipmap-anydpi-v26"):
        (resources / folder).mkdir(parents=True, exist_ok=True)

    foreground = ElementTree.Element("vector", {
        "xmlns:android": android, "android:width": f"{width}dp", "android:height": f"{height}dp",
        "android:viewportWidth": width, "android:viewportHeight": height,
    })
    for shape in svg.findall("svg:path", namespace):
        ElementTree.SubElement(foreground, "path", {
            "android:fillColor": shape.attrib["fill"], "android:pathData": shape.attrib["d"],
        })
    ElementTree.ElementTree(foreground).write(resources / "drawable/schulplan_launcher.xml", encoding="utf-8")
    (resources / "values/schulplan_launcher.xml").write_text(
        f'<resources><color name="schulplan_launcher_background">{background}</color></resources>\n',
        encoding="utf-8",
    )
    (resources / "mipmap-anydpi-v26/icon.xml").write_text(
        f'<adaptive-icon xmlns:android="{android}">\n'
        '    <background android:drawable="@color/schulplan_launcher_background"/>\n'
        '    <foreground android:drawable="@drawable/schulplan_launcher"/>\n'
        '    <monochrome android:drawable="@drawable/schulplan_launcher"/>\n'
        '</adaptive-icon>\n',
        encoding="utf-8",
    )

    renderer = QSvgRenderer(str(logo))
    if not renderer.isValid():
        raise SystemExit(f"Could not render the launcher artwork in {logo}")
    image = QImage(432, 432, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    for name in ("icon.png", "presplash.jpg"):
        if not image.save(str(directory / name)):
            raise SystemExit(f"Could not write {directory / name}")


def prepare_p4a(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(directory)]
    if not (directory / ".git").is_dir():
        subprocess.run([*git, "init", "--quiet"], check=True)
    revision = subprocess.run(
        [*git, "rev-parse", "--verify", "HEAD"], capture_output=True, text=True,
    ).stdout.strip()
    if revision and revision != P4A_REVISION:
        raise SystemExit(f"Unexpected python-for-android revision in {directory}")
    if not revision:
        subprocess.run([*git, "-c", "http.version=HTTP/1.1", "fetch", "--depth", "1",
                        "https://github.com/kivy/python-for-android.git", P4A_REVISION], check=True)
        subprocess.run([*git, "checkout", "--detach", P4A_REVISION], check=True)
    applied_patch = directory / ".git" / "schulplan-runtime.patch"
    if subprocess.run([*git, "apply", "--reverse", "--check", P4A_RUNTIME_PATCH],
                      capture_output=True).returncode:
        if applied_patch.is_file():
            subprocess.run([*git, "apply", "--reverse", applied_patch], check=True)
        subprocess.run([*git, "apply", P4A_RUNTIME_PATCH], check=True)
    shutil.copyfile(P4A_RUNTIME_PATCH, applied_patch)


def refresh_qt_cache(app: Path, wheel: Path, original: Path, abi: str) -> None:
    platform = app / ".buildozer" / "android" / "platform" / f"build-{abi}"
    marker = platform / "schulplan-qt-runtime.sha256"
    with wheel.open("rb") as source:
        fingerprint = hashlib.file_digest(source, "sha256")
    fingerprint.update(Path(__file__).with_name("patch_android_deploy.py").read_bytes())
    fingerprint.update(P4A_RUNTIME_PATCH.read_bytes())
    digest = fingerprint.hexdigest()
    if marker.is_file() and marker.read_text() == digest:
        return
    install = platform / "build" / "python-installs" / PACKAGE_NAME / abi
    for package in (install / "PySide6", *install.glob("pyside6-*.dist-info")):
        if package.is_dir():
            shutil.rmtree(package)
    libraries = platform / "build" / "libs_collections" / PACKAGE_NAME / abi
    with ZipFile(original) as archive:
        for name in archive.namelist():
            member = Path(name)
            if (member.parent == Path("PySide6/Qt/lib")
                    or member.parent == Path("PySide6") and member.name.endswith(".abi3.so")
                    or member.name.startswith("libplugins_platforms_qtforandroid_")):
                (libraries / member.name).unlink(missing_ok=True)
    distribution = platform / "dists" / PACKAGE_NAME
    if distribution.is_dir():
        shutil.rmtree(distribution)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(digest)


def prepare_android_wheel(original: Path, digest: str, target: Path, ndk: Path, abi: str) -> None:
    imports = qml_imports(ROOT / path for path in QML_FILES.split(","))
    inputs = [digest, abi, *sorted(imports)]
    inputs.extend(sha256(Path(__file__).with_name(name)) for name in (
        "build_android.py", "android_runtime.py", "mobile_inputs.py", "patch_qtasyncio.py",
    ))
    key = hashlib.sha256("\n".join(inputs).encode()).hexdigest()
    marker = target.with_suffix(".sha256")
    if marker.is_file() and target.is_file() and marker.read_text().split() == [key, sha256(target)]:
        print(f"Reusing trimmed Qt wheel for {abi}", flush=True)
        return
    with ZipFile(original) as wheel:
        include = select_android_wheel(wheel, imports, ndk, abi)
    patch_wheel(original, target, include=include)
    marker.write_text(f"{key} {sha256(target)}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--ndk", type=Path, required=True)
    parser.add_argument("--ant", type=Path, help="Ant installation root")
    parser.add_argument("--arch", choices=("aarch64", "x86_64"), default="aarch64")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and importlib.util.find_spec("pip") is None:
        parser.error("Install pip in the build environment for Buildozer")
    for directory in (args.sdk, args.ndk):
        if not directory.is_dir():
            parser.error(f"Toolchain directory does not exist: {directory}")

    android_jar = args.sdk / "platforms" / "android-36" / "android.jar"
    if not android_jar.is_file() or not (args.sdk / "build-tools" / "36.0.0" / "aidl").is_file():
        parser.error("Install Android SDK Platform 36 and Build Tools 36.0.0")
    ant = shutil.which("ant")
    ant_root = args.ant or (Path(ant).resolve().parent.parent if ant else None)
    if ant_root is None or not (ant_root / "bin" / "ant").is_file():
        parser.error("Install Ant or supply its installation root with --ant")

    wheels = [args.wheels.resolve() / f"{name}-6.12.0-6.12.0-cp315-cp315-android_{args.arch}.whl"
              for name in ("pyside6", "shiboken6")]
    manifest = ROOT / "packaging/android/wheels.sha256"
    digest = verify_asset(wheels[0], manifest)
    verify_asset(wheels[1], manifest)
    working = ROOT / "build" / f"android-{args.arch}"
    patched = working / "inputs" / wheels[0].name
    abi = ANDROID_ABIS[args.arch]
    prepare_android_wheel(wheels[0], digest, patched, args.ndk, abi)
    app = working / "app"
    if not args.dry_run:
        refresh_qt_cache(app, patched, wheels[0], abi)
    stage_app(app)
    branding = working / "launcher"
    stage_launcher_assets(branding)
    build_licenses(branding / "res/raw", "android")

    pins = {item["name"]: item["version"] for item in tomllib.loads(
        (ROOT / "uv.lock").read_text()
    )["package"]}
    requirements = ("certifi", "cffi", "cachetools", "cryptography", "curl-cffi", "eaf-base-api", "tenacity", "tzdata")
    config = configparser.ConfigParser()
    config["app"] = {"title": APP_NAME, "project_dir": str(app), "input_file": str(app / "main.py"),
                     "icon": str(branding / "icon.png"), "project_file": str(app / "pyproject.toml"),
                     "exec_directory": str(working)}
    config["python"] = {"python_path": sys.executable, "android_packages": "buildozer,cython==3.3.0"}
    config["qt"] = {"modules": ",".join(BOOTSTRAP_MODULES),
                    "qml_files": QML_FILES, "excluded_qml_plugins": ""}
    config["android"] = {
        "package_name": PACKAGE_NAME, "package_domain": PACKAGE_DOMAIN,
        "ant_path": str(ant_root.resolve()),
        "version": __version__,
        "presplash": str(branding / "presplash.jpg"),
        "launcher_resources": str(branding / "res"),
        "requirements": ",".join([*(f"{name.replace('-', '_')}=={pins[name]}" for name in requirements),
                                  "schulplan_biometrics"]),
        "biometrics_java": str(ROOT / "packaging/android/java"),
        "plugins": "platforms_qtforandroid",
        "extra_recipes_dir": str(ROOT / "packaging/android/recipes"),
        "wheel_pyside": str(patched), "wheel_shiboken": str(wheels[1]),
    }
    if not args.dry_run:
        p4a = working / "p4a"
        prepare_p4a(p4a)
        config["android"]["p4a_source"] = str(p4a)
    recipe_dir = working / "recipes"
    recipe_dir.mkdir(exist_ok=True)
    config["buildozer"] = {
        "mode": "debug", "arch": args.arch, "sdk_path": str(args.sdk.resolve()),
        "ndk_path": str(args.ndk.resolve()), "recipe_dir": str(recipe_dir), "jars_dir": "", "local_libs": "",
    }
    spec = app / "pysidedeploy.spec"
    with spec.open("w") as handle:
        config.write(handle)

    for name in ("patch_qtasyncio.py", "patch_android_deploy.py"):
        patch = [sys.executable, str(ROOT / "packaging" / name), sys.prefix]
        subprocess.run(patch, check=True)
        subprocess.run([*patch, "--verify"], check=True)
    deploy = shutil.which("pyside6-android-deploy", path=str(Path(sys.executable).parent))
    if deploy is None:
        raise SystemExit("Run this script with the uv project environment")
    command = [deploy, "-c", str(spec), "--no-install", "--keep-deployment-files", "--force"]
    if args.dry_run:
        command.append("--dry-run")
    # Buildozer includes the complete environment in its failure messages.
    allowed_environment = (
        "HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "JAVA_HOME", "ANDROID_HOME",
        "ANDROID_SDK_ROOT", "ANDROID_NDK_ROOT", "GRADLE_USER_HOME", "CARGO_HOME", "RUSTUP_HOME",
    )
    environment = {key: os.environ[key] for key in allowed_environment if key in os.environ}
    environment["VIRTUAL_ENV"] = sys.prefix
    environment["PYTHONUNBUFFERED"] = "1"
    subprocess.run(command, cwd=app, env=environment, check=True)
    if not args.dry_run:
        verify_package(working / f"{PACKAGE_NAME}-{__version__}-{abi}-debug.apk")


if __name__ == "__main__":
    main()
