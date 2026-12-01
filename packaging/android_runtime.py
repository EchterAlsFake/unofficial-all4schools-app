"""Select the Qt runtime files required by the Android client."""

from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
import re
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

PYSIDE = PurePosixPath("PySide6")
QT = PYSIDE / "Qt"
QML = QT / "qml"
QT_LIBRARIES = QT / "lib"
# Shiboken imports QtNetwork when initializing the QtQml Python binding.
PYTHON_BINDINGS = ("QtCore", "QtGui", "QtNetwork", "QtQml")
BOOTSTRAP_MODULES = ("Core", "Gui", "Network", "OpenGL", "Qml", "Quick", "QuickControls2")
ANDROID_ABIS = {"aarch64": "arm64-v8a", "x86_64": "x86_64"}
QML_IMPORT = re.compile(r"^\s*import\s+([A-Za-z][\w.]*)\b", re.MULTILINE)
QML_DEPENDENCY = re.compile(r"^\s*(?:depends|(?:default )?import)\s+([A-Za-z][\w.]*)\b", re.MULTILINE)
# Android uses Basic for the app and for generic Qt Quick dialog controls.
OTHER_STYLES = frozenset({"+Fusion", "+Imagine", "+Material", "+Universal", "+FluentWinUI3"})


def qml_imports(source: Iterable[Path]) -> frozenset[str]:
    return frozenset(name for path in source for name in QML_IMPORT.findall(path.read_text(encoding="utf-8")))


def qml_files(wheel: ZipFile, names: set[PurePosixPath], imports: frozenset[str]) -> set[PurePosixPath]:
    modules = {}
    for member in names:
        if member.name == "qmldir" and member.is_relative_to(QML):
            text = wheel.read(str(member)).decode()
            if declaration := re.search(r"^module\s+(\S+)", text, re.MULTILINE):
                modules[declaration[1]] = member.parent
    module_dirs = set(modules.values())
    grouped = defaultdict(set)
    for member in names:
        if member.is_relative_to(QML) and member.suffix != ".qmltypes":
            for parent in member.parents:
                if parent in module_dirs:
                    parts = member.relative_to(parent).parts
                    if "designer" not in parts and OTHER_STYLES.isdisjoint(parts):
                        grouped[parent].add(member)
                    break
    pending = set(imports)
    seen = set()
    keep = set()
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        if module not in modules:
            raise ValueError(f"Android Qt wheel is missing required QML module {module}")
        for member in grouped[modules[module]]:
            keep.add(member)
            if member.name == "qmldir":
                pending.update(QML_DEPENDENCY.findall(wheel.read(str(member)).decode()))
            elif member.suffix == ".qml":
                pending.update(QML_IMPORT.findall(wheel.read(str(member)).decode()))
    return keep


def library_closure(
    wheel: ZipFile,
    qt_libraries: dict[str, PurePosixPath],
    roots: set[PurePosixPath],
    readelf: Path,
) -> set[PurePosixPath]:
    pending = {path for path in roots if path.suffix == ".so"}
    libraries = set()
    with TemporaryDirectory() as temporary:
        binary = Path(temporary) / "library.so"
        while pending:
            member = pending.pop()
            if member in libraries:
                continue
            libraries.add(member)
            binary.write_bytes(wheel.read(str(member)))
            dynamic = subprocess.check_output([readelf, "--dynamic", binary], text=True)
            dependencies = re.findall(r"\(NEEDED\).*?\[([^]]+)\]", dynamic)
            pending.update(qt_libraries[name] for name in dependencies if name in qt_libraries)
    return libraries


def select_android_wheel(wheel: ZipFile, imports: frozenset[str], ndk: Path, abi: str) -> set[str]:
    names = {PurePosixPath(info.filename) for info in wheel.infolist() if not info.is_dir()}
    qt_libraries = {member.name: member for member in names
                    if member.parent == QT_LIBRARIES and member.suffix == ".so"}
    keep = qml_files(wheel, names, imports)
    keep.update(PYSIDE / f"{module}.abi3.so" for module in PYTHON_BINDINGS)
    keep.update(PYSIDE / library for library in ("libpyside6.abi3.so", "libpyside6qml.abi3.so"))
    keep.update(QT_LIBRARIES / f"libQt6{module}_{abi}.so" for module in BOOTSTRAP_MODULES)
    keep.add(QT / "plugins" / "platforms" / f"libplugins_platforms_qtforandroid_{abi}.so")
    absent = keep - names
    if absent:
        raise ValueError(f"Android Qt wheel is missing required files: {', '.join(map(str, sorted(absent)))}")
    readelf = next(ndk.glob("toolchains/llvm/prebuilt/*/bin/llvm-readelf"), None)
    if readelf is None:
        raise ValueError(f"Android NDK llvm-readelf was not found in {ndk}")
    libraries = library_closure(wheel, qt_libraries, keep, readelf)
    keep.update(libraries)
    for member in libraries:
        if member.parent != QT_LIBRARIES:
            continue
        metadata = member.with_name(f"{member.stem.removeprefix('lib')}-android-dependencies.xml")
        if metadata in names:
            keep.add(metadata)
            for jar in ElementTree.fromstring(wheel.read(str(metadata))).iter("jar"):
                keep.add(PYSIDE / jar.attrib["file"])
    keep.add(PYSIDE / "jar" / "Qt6AndroidBindings.jar")
    keep.update(member for member in names if member.parent == PYSIDE and member.suffix == ".py"
                or member.is_relative_to(PYSIDE / "QtAsyncio")
                or member.is_relative_to(PYSIDE / "support")
                or member == QT / "libexec" / "qt.conf"
                or member.parts[0].endswith(".dist-info"))
    keep.update(QT / "translations" / f"{module}_{lang}.qm"
                for module in ("qt", "qtbase", "qtdeclarative") for lang in ("de", "en")
                if QT / "translations" / f"{module}_{lang}.qm" in names)
    return {str(member) for member in keep}
