from pathlib import Path
from zipfile import ZipFile

import pytest


def test_debug_apk_embeds_license_and_runtime_notices(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "packaging"))
    from bundle_licenses import build, verify_package

    raw = tmp_path / "res/raw"
    build(raw, "android")
    apk = tmp_path / "planstunde.apk"
    with ZipFile(apk, "w") as archive:
        for path in raw.iterdir():
            archive.write(path, path.relative_to(tmp_path))
    verify_package(apk)
    assert (raw / "license.txt").read_bytes() == (root / "LICENSE").read_bytes()
    notices = (raw / "third_party_notices.txt").read_text(encoding="utf-8")
    assert "Kivy Team" in notices
    assert "tuf 7." not in notices

    with ZipFile(apk, "w") as archive:
        archive.write(raw / "license.txt", "res/raw/license.txt")
        archive.writestr("res/raw/third_party_notices.txt", b"CPython, PySide6, eaf-base-api ")
    with pytest.raises(ValueError, match="incomplete third-party license"):
        verify_package(apk)
