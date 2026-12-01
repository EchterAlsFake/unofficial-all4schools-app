"""Bundle the app with the patched QtAsyncio runtime and local QML assets."""

import argparse
import configparser
from pathlib import Path
import shutil
import subprocess
import sys

from mobile_inputs import QML_FILES, ROOT, stage_app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    patch = [sys.executable, ROOT / "packaging/patch_qtasyncio.py", sys.prefix]
    subprocess.run(patch, check=True)
    subprocess.run([*patch, "--verify"], check=True)

    output = ROOT / "build/desktop"
    app = output / "app"
    stage_app(app)
    config = configparser.ConfigParser()
    config["app"] = {"title": "Schulplan", "project_dir": str(app), "input_file": str(app / "main.py"),
                     "icon": "", "project_file": str(app / "pyproject.toml"), "exec_directory": str(output)}
    config["python"] = {"python_path": sys.executable, "packages": "Nuitka==4.3.4"}
    config["qt"] = {"modules": "Core,Gui,Network,OpenGL,Qml,Quick,QuickControls2,QtAsyncio,Widgets",
                    "qml_files": QML_FILES, "excluded_qml_plugins": "", "plugins": ""}
    config["nuitka"] = {
        "mode": "standalone",
        "macos.permissions": "",
        "extra_args": (
            "--include-package-data=all4schools --include-package=tzdata "
            "--include-package-data=tzdata --noinclude-qt-translations"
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
    if args.dry_run:
        command.append("--dry-run")
    subprocess.run(command, cwd=app, check=True)


if __name__ == "__main__":
    main()
