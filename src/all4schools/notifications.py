"""Private, local timetable alerts and platform notification adapters."""

import asyncio
from collections.abc import Iterable
from datetime import datetime, timedelta
import shutil
import subprocess
import sys
from typing import Protocol

from .student import Lesson

POLL_SECONDS = 5 * 60


def upcoming_changes(lessons: Iterable[Lesson], now: datetime) -> dict:
    """Group overlapping portal records by start time, with cancellation taking priority."""
    changes = {}
    tomorrow = now.date() + timedelta(days=1)
    for lesson in lessons:
        if not now.date() <= lesson.day <= tomorrow:
            continue
        if datetime.combine(lesson.day, lesson.starts, now.tzinfo) <= now:
            continue
        key = (lesson.day, lesson.starts)
        if lesson.cancelled:
            changes[key] = "cancelled"
        elif lesson.changed:
            changes.setdefault(key, "changed")
    return changes


class Notifier(Protocol):
    async def authorize(self) -> bool: ...

    async def show(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> bool: ...

    def dismiss(self) -> None: ...


async def _authorization(status) -> bool:
    # Mobile permission callbacks arrive on the native UI thread.
    for _ in range(600):
        value = status()
        if value >= 0:
            return value == 1
        await asyncio.sleep(0.1)
    return False


class AndroidNotifier:
    def __init__(self) -> None:
        from ctypes import CDLL, c_char_p

        self._native = CDLL("libschulplan_biometrics.so")
        self._native.notices_request.argtypes = []
        self._native.notices_status.argtypes = []
        self._native.notices_show.argtypes = [c_char_p, c_char_p, c_char_p]
        self._native.absence_notices_show.argtypes = [c_char_p, c_char_p, c_char_p]
        self._native.notices_dismiss.argtypes = []
        self._native.notices_dismiss.restype = None

    async def authorize(self) -> bool:
        return bool(self._native.notices_request()) and await _authorization(self._native.notices_status)

    async def show(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> bool:
        show = self._native.absence_notices_show if kind == "absences" else self._native.notices_show
        return bool(show(title.encode(), message.encode(), channel.encode()))

    def dismiss(self) -> None:
        self._native.notices_dismiss()


class IOSNotifier:
    def __init__(self) -> None:
        import _schulplan_biometrics

        self._native = _schulplan_biometrics

    async def authorize(self) -> bool:
        self._native.request_notices()
        return await _authorization(self._native.notice_status)

    async def show(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> bool:
        return self._native.show_notice(title, message, kind)

    def dismiss(self) -> None:
        self._native.dismiss_notices()


class LinuxNotifier:
    def __init__(self, executable: str):
        self._executable = executable

    async def authorize(self) -> bool:
        return True

    async def show(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> bool:
        result = await asyncio.to_thread(
            subprocess.run, [self._executable, "--app-name=Planstunde", "--icon=appointment-new", "--", title, message],
            timeout=5, capture_output=True, check=False,
        )
        return result.returncode == 0

    def dismiss(self) -> None:
        pass


def system_tray(app):
    from PySide6.QtWidgets import QStyle, QSystemTrayIcon

    if not QSystemTrayIcon.isSystemTrayAvailable():
        raise OSError("The system tray is unavailable")
    icon = QSystemTrayIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation), app)
    icon.setToolTip("Planstunde")
    return icon


class TrayNotifier:
    def __init__(self, app):
        self.tray = system_tray(app)
        if not self.tray.supportsMessages():
            raise OSError("Desktop notifications are unavailable")

    async def authorize(self) -> bool:
        return True

    async def show(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> bool:
        self.tray.show()
        self.tray.showMessage(title, message)
        return True

    def dismiss(self) -> None:
        self.tray.hide()


def platform_notifier(app) -> Notifier | None:
    try:
        if sys.platform == "android":
            return AndroidNotifier()
        if sys.platform == "ios":
            return IOSNotifier()
        if sys.platform in ("win32", "darwin"):
            return TrayNotifier(app)
        if sys.platform.startswith("linux") and (executable := shutil.which("notify-send")):
            return LinuxNotifier(executable)
    except (ImportError, OSError, AttributeError):
        return None
    return None
