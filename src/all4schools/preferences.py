"""Persistent presentation preferences shared by the sign-in and student views."""

from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from PySide6.QtCore import QFile, QFileDevice, QIODevice, QObject, Property, QLocale, QSaveFile, QSettings, Signal, QUrl


SUBJECT_COLORS = frozenset(("red", "orange", "gold", "green", "teal", "blue", "purple", "pink"))
LANGUAGES = ("de", "en")
THEMES = ("system", "light", "dark")
ACCENTS = ("purple", "blue", "teal")
_SUBJECT_ID = re.compile(r"[0-9a-f]{64}")
_BACKUP_FORMAT = "schulplan-settings"
_BACKUP_VERSION = 1
_BACKUP_LIMIT = 256 * 1024
_APPEARANCE_FIELDS = {
    "language": LANGUAGES, "theme": THEMES, "accent": ACCENTS, "highContrast": (), "reduceMotion": (), "largeText": (),
}


class UnsupportedSettingsVersion(ValueError):
    pass


def _backup_filename(url: QUrl) -> str:
    if url.isLocalFile() and url.toLocalFile():
        return url.toLocalFile()
    if sys.platform == "android" and url.scheme() == "content" and url.host():
        return url.toString(QUrl.ComponentFormattingOption.FullyEncoded)
    raise OSError("Expected a document selected in the system file picker")


def read_settings_backup(url: QUrl) -> dict:
    file = QFile(_backup_filename(url))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError("Could not open settings file")
    try:
        data = bytes(file.read(_BACKUP_LIMIT + 1))
        if file.error() != QFileDevice.FileError.NoError:
            raise OSError("Could not read settings file")
    finally:
        file.close()
    if len(data) > _BACKUP_LIMIT:
        raise ValueError("Settings file is too large")
    try:
        backup = json.loads(data)
    except RecursionError as exc:
        raise ValueError("Settings file is nested too deeply") from exc
    if not isinstance(backup, dict) or backup.get("format") != _BACKUP_FORMAT:
        raise ValueError("Unrecognized settings file")
    version = backup.get("version")
    if type(version) is not int:
        raise ValueError("Invalid settings file version")
    if version != _BACKUP_VERSION:
        raise UnsupportedSettingsVersion
    appearance = backup.get("appearance")
    # Version 1 backups predate the optional large-text preference.
    if isinstance(appearance, dict):
        appearance.setdefault("largeText", False)
    colors = backup.get("subjectColors")
    if (backup.keys() != {"format", "version", "appearance", "subjectColors"}
            or not isinstance(appearance, dict) or appearance.keys() != _APPEARANCE_FIELDS.keys()
            or not isinstance(colors, dict)):
        raise ValueError("Incomplete settings file")
    for key, choices in _APPEARANCE_FIELDS.items():
        value = appearance[key]
        if (value not in choices if choices else type(value) is not bool):
            raise ValueError(f"Invalid value for {key}")
    if any(not _SUBJECT_ID.fullmatch(key) or not isinstance(color, str) or color not in SUBJECT_COLORS
           for key, color in colors.items()):
        raise ValueError("Invalid subject color")
    return backup


def write_settings_backup(url: QUrl, backup: dict) -> None:
    data = (json.dumps(backup, indent=2, ensure_ascii=False) + "\n").encode()
    if len(data) > _BACKUP_LIMIT:
        raise ValueError("Settings file is too large")
    file = QSaveFile(_backup_filename(url))
    # Mobile pickers may grant access to one document but not its parent directory.
    file.setDirectWriteFallback(sys.platform in ("android", "ios"))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Could not open settings destination")
    if file.write(data) != len(data):
        file.cancelWriting()
        raise OSError("Could not write settings file")
    if not file.commit():
        raise OSError("Could not save settings file")


class Appearance(QObject):
    languageChanged = Signal()
    appearanceChanged = Signal()

    def __init__(self, settings: QSettings, parent: QObject) -> None:
        super().__init__(parent)
        self._settings = settings

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        value = self._settings.value("appearance/language", "de", type=str)
        return value if value in LANGUAGES else "de"

    @language.setter
    def language(self, value: str) -> None:
        if value in LANGUAGES and value != self.language:
            self._settings.setValue("appearance/language", value)
            self.languageChanged.emit()

    @property
    def locale(self) -> QLocale:
        return QLocale("en_GB" if self.language == "en" else "de_DE")

    @Property(str, notify=appearanceChanged)
    def theme(self) -> str:
        value = self._settings.value("appearance/theme", "system", type=str)
        return value if value in THEMES else "system"

    @theme.setter
    def theme(self, value: str) -> None:
        if value in THEMES and value != self.theme:
            self._settings.setValue("appearance/theme", value)
            self.appearanceChanged.emit()

    @Property(str, notify=appearanceChanged)
    def accent(self) -> str:
        value = self._settings.value("appearance/accent", "purple", type=str)
        return value if value in ACCENTS else "purple"

    @accent.setter
    def accent(self, value: str) -> None:
        if value in ACCENTS and value != self.accent:
            self._settings.setValue("appearance/accent", value)
            self.appearanceChanged.emit()

    @staticmethod
    def _subject_color_key(portal: str, subject: str) -> str:
        # Keep the school and subject labels out of the stored preference keys.
        subject_id = sha256(f"{portal}\0{subject}".encode()).hexdigest()
        return f"subjectColors/{subject_id}"

    def subject_color(self, portal: str, subject: str) -> str:
        value = self._settings.value(self._subject_color_key(portal, subject), "", type=str)
        return value if value in SUBJECT_COLORS else ""

    def set_subject_color(self, portal: str, subject: str, value: str) -> bool:
        if (value and value not in SUBJECT_COLORS) or value == self.subject_color(portal, subject):
            return False
        key = self._subject_color_key(portal, subject)
        if value:
            self._settings.setValue(key, value)
        else:
            self._settings.remove(key)
        return True

    @Property(bool, notify=appearanceChanged)
    def largeText(self) -> bool:
        return self._settings.value("appearance/largeText", False, type=bool)

    @largeText.setter
    def largeText(self, value: bool) -> None:
        if value != self.largeText:
            self._settings.setValue("appearance/largeText", value)
            self.appearanceChanged.emit()

    @Property(bool, notify=appearanceChanged)
    def highContrast(self) -> bool:
        return self._settings.value("appearance/highContrast", False, type=bool)

    @highContrast.setter
    def highContrast(self, value: bool) -> None:
        if value != self.highContrast:
            self._settings.setValue("appearance/highContrast", value)
            self.appearanceChanged.emit()

    @Property(bool, notify=appearanceChanged)
    def reduceMotion(self) -> bool:
        return self._settings.value("appearance/reduceMotion", False, type=bool)

    @reduceMotion.setter
    def reduceMotion(self, value: bool) -> None:
        if value != self.reduceMotion:
            self._settings.setValue("appearance/reduceMotion", value)
            self.appearanceChanged.emit()

    def settings_backup(self) -> dict:
        colors = {}
        self._settings.beginGroup("subjectColors")
        try:
            for key in sorted(self._settings.childKeys()):
                color = self._settings.value(key, "", type=str)
                if _SUBJECT_ID.fullmatch(key) and color in SUBJECT_COLORS:
                    colors[key] = color
        finally:
            self._settings.endGroup()
        return {
            "format": _BACKUP_FORMAT,
            "version": _BACKUP_VERSION,
            "appearance": {key: getattr(self, key) for key in _APPEARANCE_FIELDS},
            "subjectColors": colors,
        }

    def restore_settings(self, backup: dict) -> None:
        previous = self.settings_backup()
        self._store_settings(backup)
        if self._settings.status() != QSettings.Status.NoError:
            self._store_settings(previous)
            raise OSError("Could not save imported settings")
        if previous["appearance"]["language"] != self.language:
            self.languageChanged.emit()
        if previous["appearance"] != backup["appearance"]:
            self.appearanceChanged.emit()

    def _store_settings(self, backup: dict) -> None:
        for key, value in backup["appearance"].items():
            self._settings.setValue(f"appearance/{key}", value)
        self._settings.remove("subjectColors")
        for key, value in backup["subjectColors"].items():
            self._settings.setValue(f"subjectColors/{key}", value)
        self._settings.sync()
