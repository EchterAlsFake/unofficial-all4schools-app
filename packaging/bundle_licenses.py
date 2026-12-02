"""Write the project license and third-party notices into standalone packages."""

import argparse
from importlib.metadata import distribution
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "packaging/licenses"
REPOSITORY = "https://github.com/EchterAlsFake/unofficial-all4schools-app"
QT_PACKAGES = {"pyside6-addons", "pyside6-essentials", "shiboken6"}
LICENSE = "license.txt"
NOTICES = "third_party_notices.txt"


def verify(license_text: bytes, notices: bytes) -> None:
    if license_text != (ROOT / "LICENSE").read_bytes():
        raise ValueError("Bundled Planstunde license differs from LICENSE")
    for marker in (b"CPython", b"PySide6", b"eaf-base-api "):
        if marker not in notices:
            raise ValueError(f"Missing third-party notice section: {marker!r}")
    for name in ("Qt-attributions.txt", "LGPL-3.0.txt", "GPL-3.0.txt", "curl-impersonate/LICENSE_CURL"):
        if (TEXTS / name).read_text(encoding="utf-8").encode() not in notices:
            raise ValueError(f"Missing or incomplete third-party license: {name}")


def build(directory: Path, target: str, python_license: Path | None = None) -> None:
    # Packaging is run in the locked build environment. Only follow runtime dependencies.
    from packaging.markers import Marker

    packages = {p["name"]: p for p in tomllib.loads((ROOT / "uv.lock").read_text())["package"]}
    pending = ["planstunde"]
    names = set()
    while pending:
        name = pending.pop()
        if name in names:
            continue
        names.add(name)
        for dep in packages[name].get("dependencies", []):
            if "marker" not in dep or Marker(dep["marker"]).evaluate({"sys_platform": target}):
                pending.append(dep["name"])

    source = REPOSITORY
    if (ROOT / ".git").exists():
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        source = f"{REPOSITORY}/tree/{revision}"
    sections = [
        f"Planstunde source and build instructions\n{source}\nSee docs/building.md and uv.lock.",
        "Qt, PySide6 and Shiboken 6.12.0\nCopyright The Qt Company Ltd. and contributors.\n"
        "Qt modules and their bundled components retain their respective licenses.\n"
        "https://download.qt.io/archive/qt/6.12/6.12.0/\n"
        "https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.12.0",
    ]
    if python_license is None:
        candidates = [Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt"]
        python_license = next((p for p in candidates if p.is_file()), None)
        if python_license is None:
            raise FileNotFoundError("Unable to locate the CPython runtime license")
    sections.append("CPython\nhttps://www.python.org/downloads/source/\n" + python_license.read_text(encoding="utf-8"))
    for name in sorted(names - {"planstunde"}):
        pkg = distribution(name)
        if pkg.version != packages[name]["version"]:
            raise ValueError(f"Install the locked version of {name} before packaging")
        sections.append(f"{name} {pkg.version}\nhttps://pypi.org/project/{name}/{pkg.version}/")
        if name in QT_PACKAGES:
            continue  # These wheels omit the texts; Qt's notices are supplied below.
        files = [f for f in pkg.files or () if f.name.lower().startswith(
            ("license", "licence", "notice", "copying", "copyright")
        ) or ".dist-info/licenses/" in str(f)]
        if not files:
            raise ValueError(f"Missing license files for {name}")
        for f in sorted(files):
            sections.append(f"{f}\n" + Path(pkg.locate_file(f)).read_text(encoding="utf-8"))

    if target not in {"android", "ios"}:
        nuitka = distribution("Nuitka")
        for filename in ("LICENSE-RUNTIME.txt", "NOTICE.txt"):
            f = next(f for f in nuitka.files if f.name == filename)
            content = Path(nuitka.locate_file(f)).read_text(encoding="utf-8")
            sections.append(f"Nuitka {nuitka.version} / {filename}\n{content}")
    for f in sorted(TEXTS.rglob("*")):
        if f.name == "python-for-android.txt" and target != "android":
            continue
        if f.name in {"ICU-73.txt", "GCC-runtime-exception.txt"} and target != "linux":
            continue
        if f.is_file():
            sections.append(f"{f.relative_to(TEXTS).as_posix()}\n" + f.read_text(encoding="utf-8"))

    directory.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "LICENSE", directory / LICENSE)
    (directory / NOTICES).write_text("\n\n".join(sections) + "\n", encoding="utf-8", newline="\n")
    verify((directory / LICENSE).read_bytes(), (directory / NOTICES).read_bytes())


def verify_package(path: Path) -> None:
    if path.is_dir():
        verify((path / LICENSE).read_bytes(), (path / NOTICES).read_bytes())
    elif path.name.endswith(".tar.xz"):
        with tarfile.open(path, "r|xz") as archive:
            wanted = {f"Planstunde.dist/Legal/{name}" for name in (LICENSE, NOTICES)}
            docs = {}
            for entry in archive:
                if entry.name in wanted and entry.isfile():
                    docs[entry.name] = archive.extractfile(entry).read()
            verify(docs["Planstunde.dist/Legal/" + LICENSE], docs["Planstunde.dist/Legal/" + NOTICES])
    else:
        prefix = {".ipa": "Payload/Planstunde.app/Legal/", ".apk": "res/raw/",
                  ".zip": "Planstunde.dist/Legal/"}[path.suffix]
        with ZipFile(path) as archive:
            verify(archive.read(prefix + LICENSE), archive.read(prefix + NOTICES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the license and notices in a built package.")
    parser.add_argument("path", type=Path)
    verify_package(parser.parse_args().path)
