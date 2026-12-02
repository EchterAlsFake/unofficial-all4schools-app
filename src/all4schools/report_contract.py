"""Shared diagnostic codes and release version syntax."""

import re

ERROR_CODES = frozenset({"demo_load_failed", "update_check_failed", "update_download_failed"})
PLATFORMS = frozenset({"android", "ios", "linux", "macos", "windows"})


_VERSION = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(?:\.(0|[1-9][0-9]{0,5}))?")


def version_key(version: str) -> tuple[int, int, int]:
    match = _VERSION.fullmatch(version) if isinstance(version, str) else None
    if match is None:
        raise ValueError("Expected a numeric release version")
    return int(match[1]), int(match[2]), int(match[3] or 0)
