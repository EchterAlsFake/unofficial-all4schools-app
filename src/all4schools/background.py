"""Platform controls that keep the live application session available."""

import asyncio
import sys
from typing import Protocol

from .notifications import TrayNotifier, system_tray


class BackgroundMonitor(Protocol):
    async def start(self, title: str, message: str, stop_label: str) -> bool: ...

    def running(self) -> bool: ...

    def hide(self) -> bool: ...

    def stop(self) -> None: ...


class AndroidMonitor:
    def __init__(self) -> None:
        from ctypes import CDLL, c_char_p

        self._native = CDLL("libschulplan_biometrics.so")
        self._native.monitor_start.argtypes = [c_char_p, c_char_p, c_char_p]
        self._native.monitor_status.argtypes = []
        self._native.monitor_hide.argtypes = []
        self._native.monitor_stop.argtypes = []
        self._native.monitor_stop.restype = None

    async def start(self, title: str, message: str, stop_label: str) -> bool:
        if not self._native.monitor_start(title.encode(), message.encode(), stop_label.encode()):
            return False
        for _ in range(50):
            status = self._native.monitor_status()
            if status >= 0:
                return status == 1
            await asyncio.sleep(.1)
        return False

    def running(self) -> bool:
        return self._native.monitor_status() == 1

    def hide(self) -> bool:
        return bool(self._native.monitor_hide())

    def stop(self) -> None:
        self._native.monitor_stop()


class DesktopMonitor:
    def __init__(self, tray) -> None:
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        self._tray = tray
        self._menu = QMenu()
        self._window = None
        self._stop = None
        self._enabled = False
        self._tray.activated.connect(
            lambda reason: self._show() if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                                                     QSystemTrayIcon.ActivationReason.DoubleClick) else None
        )

    def bind(self, window, stop) -> None:
        self._window = window
        self._stop = stop

    def _show(self) -> None:
        if self._window is not None:
            self._window.showNormal()
            self._window.raise_()
            self._window.requestActivate()

    async def start(self, title: str, message: str, stop_label: str) -> bool:
        if self._window is None or not self._tray.isSystemTrayAvailable():
            return False
        self._menu.clear()
        self._menu.addAction("Planstunde", self._show)
        self._menu.addAction(stop_label, self._stop)
        self._tray.setContextMenu(self._menu)
        self._tray.setToolTip(title)
        self._tray.show()
        self._enabled = True
        return True

    def running(self) -> bool:
        return self._enabled and self._tray.isSystemTrayAvailable()

    def hide(self) -> bool:
        if not self.running():
            return False
        self._window.hide()
        return True

    def stop(self) -> None:
        if self._enabled:
            self._tray.hide()
            self._tray.setToolTip("Planstunde")
            self._tray.setContextMenu(None)
            self._enabled = False


def platform_monitor(app, notifier) -> BackgroundMonitor | None:
    try:
        if sys.platform == "android":
            return AndroidMonitor()
        if sys.platform in ("win32", "darwin") or sys.platform.startswith("linux"):
            tray = notifier.tray if isinstance(notifier, TrayNotifier) else system_tray(app)
            return DesktopMonitor(tray)
    except (ImportError, OSError, AttributeError):
        return None
    return None
