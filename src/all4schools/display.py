"""Receive Android window geometry from the activity's private files directory."""

import json
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, Property, Signal


class DisplayOutline(QObject):
    changed = Signal()

    def __init__(self, path: Path | None, parent: QObject) -> None:
        super().__init__(parent)
        self._path = path
        self._outline = {}
        if path is not None:
            self._watcher = QFileSystemWatcher([str(path.parent)], self)
            self._watcher.directoryChanged.connect(self._read)
            self._read()

    @Property("QVariantMap", notify=changed)
    def outline(self):
        return self._outline

    def _read(self):
        try:
            with self._path.open("rb") as stream:
                outline = json.loads(stream.read(4096))
            corners = outline["corners"]
            if (type(outline["width"]) is not int or outline["width"] <= 0
                    or type(outline["height"]) is not int or outline["height"] <= 0
                    or len(corners) != 4
                    or any(type(corner[key]) is not int for corner in corners for key in ("x", "y", "radius"))
                    or not any(corner["radius"] > 0 for corner in corners)):
                outline = {}
        except (OSError, ValueError, TypeError, KeyError):
            outline = {}
        if outline != self._outline:
            self._outline = outline
            self.changed.emit()
