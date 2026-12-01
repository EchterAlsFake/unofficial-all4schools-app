"""Stage a clean mobile source tree and patch checked target wheel sources."""

import base64
import csv
import hashlib
import io
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import tomllib
from zipfile import ZipFile

from patch_qtasyncio import EnvironmentInfo, build_changes, verify_sources

ROOT = Path(__file__).resolve().parents[1]
QML_FILES = ",".join(
    path.relative_to(ROOT).as_posix()
    for path in sorted((ROOT / "src/all4schools/qml").glob("*.qml"))
)


def sha256(file: Path) -> str:
    with file.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify_asset(file: Path, manifest: Path) -> str:
    hashes = {name.strip(): digest for digest, name in
              (line.split(maxsplit=1) for line in manifest.read_text().splitlines() if line.strip())}
    actual = sha256(file)
    if actual != hashes.get(file.name):
        raise SystemExit(f"Checksum missing or incorrect for {file.name}")
    return actual


def stage_app(app: Path) -> None:
    app.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "main.py", app / "main.py")
    shutil.copyfile(ROOT / "pyproject.toml", app / "pyproject.toml")
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")
    shutil.copyfile(ROOT / "README.md", app / "README.md")
    package = Path("src/all4schools")
    source = app / package
    if source.exists():
        shutil.rmtree(source)
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for name in config["tool"]["pyside6-project"]["files"]:
        path = Path(name)
        if not path.is_relative_to(package):
            continue
        original = (ROOT / path).resolve()
        if not original.is_relative_to((ROOT / package).resolve()):
            raise SystemExit(f"App file is outside the runtime source tree: {path}")
        target = app / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)


def patch_wheel(wheel: Path, target: Path, *, include: set[str] | None = None) -> None:
    modules = ("PySide6/__init__.py", "PySide6/QtAsyncio/events.py",
               "PySide6/QtAsyncio/futures.py", "PySide6/QtAsyncio/tasks.py")
    with TemporaryDirectory() as temporary, ZipFile(wheel) as original:
        root = Path(temporary)
        initializer, events, futures, tasks = (Path(original.extract(name, root)) for name in modules)
        environment = EnvironmentInfo(root, Path(sys.executable), root, "6.12.0", (3, 15, 0),
                                      events, futures, tasks, initializer)
        changed = {}
        for change in build_changes(environment, force=False):
            change.path.write_text(change.modified, encoding="utf-8")
            changed[change.path.relative_to(root).as_posix()] = change.modified.encode()
        if errors := verify_sources(environment):
            raise SystemExit("\n".join(errors))

        record = next(name for name in original.namelist() if name.endswith(".dist-info/RECORD"))
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        for row in csv.reader(io.StringIO(original.read(record).decode())):
            if include is not None and row[0] not in include:
                continue
            if row[0] in changed:
                data = changed[row[0]]
                digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
                row = [row[0], f"sha256={digest}", str(len(data))]
            writer.writerow(row)
        changed[record] = output.getvalue().encode()
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        try:
            with ZipFile(partial, "w") as updated:
                for member in original.infolist():
                    if include is not None and member.filename not in include:
                        continue
                    if member.filename in changed:
                        updated.writestr(member, changed[member.filename])
                    else:
                        with original.open(member) as source, updated.open(member, "w") as dest:
                            shutil.copyfileobj(source, dest)
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
