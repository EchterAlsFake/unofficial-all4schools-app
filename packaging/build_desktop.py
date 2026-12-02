"""Bundle the app with the patched QtAsyncio runtime and local QML assets."""

import argparse
import configparser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from all4schools import APP_NAME, BUNDLE_ID, ORGANIZATION_NAME, __version__
from bundle_licenses import build as build_licenses
from mobile_inputs import QML_FILES, ROOT, stage_app


def strip_linux_runtime(output: Path) -> None:
    # The Linux curl wheel carries DWARF sections much larger than its executable code.
    wrapper = output / f"{APP_NAME}.dist" / "curl_cffi" / "_wrapper.so"
    strip = shutil.which("strip")
    if sys.platform == "linux" and strip and wrapper.is_file():
        before = wrapper.stat().st_size
        subprocess.run([strip, "--strip-debug", wrapper], check=True)
        print(f"Removed {before - wrapper.stat().st_size:,} bytes of curl debug information")


def deploy_app(app: Path, destination: Path, dry_run: bool) -> None:
    metadata = ""
    if sys.platform == "darwin":
        metadata = (
            f" --macos-signed-app-name={BUNDLE_ID} --macos-app-name={APP_NAME}"
            f" --macos-app-version={__version__}"
        )
    elif sys.platform == "win32":
        metadata = (
            f" --company-name={ORGANIZATION_NAME} --product-name={APP_NAME} --file-description={APP_NAME}"
            f" --file-version={__version__} --product-version={__version__}"
            " --assume-yes-for-downloads"
        )
    config = configparser.ConfigParser()
    config["app"] = {"title": APP_NAME, "project_dir": str(app), "input_file": str(app / "main.py"),
                     "icon": "", "project_file": str(app / "pyproject.toml"), "exec_directory": str(destination)}
    config["python"] = {"python_path": sys.executable, "packages": "Nuitka==4.3.4"}
    config["qt"] = {"modules": "Core,Gui,Network,OpenGL,Qml,Quick,QuickControls2,QtAsyncio,Widgets",
                    "qml_files": QML_FILES, "excluded_qml_plugins": "", "plugins": ""}
    config["nuitka"] = {
        "mode": "standalone",
        "macos.permissions": "",
        "extra_args": (
            "--include-package-data=all4schools --include-package=tzdata "
            "--include-package-data=tzdata --noinclude-qt-translations --noinclude-qt-plugins=qmltooling"
            + metadata
        ),
    }
    spec = app / "pysidedeploy.spec"
    with spec.open("w") as handle:
        config.write(handle)

    deploy = shutil.which("pyside6-deploy", path=str(Path(sys.executable).parent))
    if deploy is None:
        raise SystemExit("Run this script with the uv project environment")
    command = [deploy, "-c", spec, "--force", "--no-install",
               "--nuitka-version", "4.3.4"]
    if dry_run:
        command.append("--dry-run")
    env = os.environ.copy()
    # Resolve the staged package, including its channel-specific release configuration.
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(app / "src"), env.get("PYTHONPATH"))))
    subprocess.run(command, cwd=app, env=env, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--channel", choices=("stable", "beta"),
                        help="Package the signed Planstunde direct-release channel")
    args = parser.parse_args()

    patch = [sys.executable, ROOT / "packaging/patch_qtasyncio.py", sys.prefix]
    subprocess.run(patch, check=True)
    subprocess.run([*patch, "--verify"], check=True)

    output = ROOT / "build/desktop"
    app = output / "app"
    stage_app(app)
    if args.channel:
        origin = "https://planstunde.echteralsfake.me"
        root = json.loads((ROOT / "packaging/channels/root.json").read_bytes())
        config = {"update_url": f"{origin}/repo/planstunde/{args.channel}",
                  "tuf_root": root, "channel": args.channel,
                  "glitchtip": True}
        (app / "src/all4schools/release_config.json").write_text(json.dumps(config), encoding="utf-8")
    if args.dry_run:
        deploy_app(app, output, dry_run=True)
        return

    # PySide's deploy command merges into existing output. Use a fresh destination
    # so dependencies removed from a new build cannot linger in the bundle.
    with TemporaryDirectory(dir=output, prefix=".bundle-") as temporary:
        staged = Path(temporary)
        deploy_app(app, staged, dry_run=False)
        strip_linux_runtime(staged)
        name = f"{APP_NAME}.app" if sys.platform == "darwin" else f"{APP_NAME}.dist"
        bundle = staged / name
        if not bundle.is_dir():
            raise SystemExit(f"Build did not create {name}")
        resources = bundle / "Contents/Resources" if sys.platform == "darwin" else bundle
        build_licenses(resources / "Legal", sys.platform)
        if args.channel:
            configs = list(bundle.rglob("all4schools/release_config.json"))
            expected = (app / "src/all4schools/release_config.json").read_bytes()
            if not configs:
                raise SystemExit("Packaged app is missing the update configuration")
            # pyside6-deploy includes both package data and a copy of the src directory.
            for path in configs:
                if path.read_bytes() != expected:
                    path.write_bytes(expected)
            if any(path.read_bytes() != expected for path in configs):
                raise SystemExit("Packaged update channel differs from the staged configuration")
        target = output / name
        previous = staged / "previous"
        if target.exists():
            target.replace(previous)
        try:
            bundle.replace(target)
        except OSError:
            if previous.exists():
                previous.replace(target)
            raise
    print(f"Desktop bundle: {target}")


if __name__ == "__main__":
    main()
