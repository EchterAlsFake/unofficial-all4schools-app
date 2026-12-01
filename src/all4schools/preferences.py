"""Persistent presentation preferences shared by the sign-in and student views."""

from PySide6.QtCore import QObject, Property, QLocale, QSettings, Signal


class Appearance(QObject):
    languageChanged = Signal()
    appearanceChanged = Signal()

    def __init__(self, settings: QSettings, parent: QObject) -> None:
        super().__init__(parent)
        self._settings = settings

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        value = self._settings.value("appearance/language", "de", type=str)
        return value if value in ("de", "en") else "de"

    @language.setter
    def language(self, value: str) -> None:
        if value in ("de", "en") and value != self.language:
            self._settings.setValue("appearance/language", value)
            self.languageChanged.emit()

    @property
    def locale(self) -> QLocale:
        return QLocale("en_GB" if self.language == "en" else "de_DE")

    @Property(str, notify=appearanceChanged)
    def theme(self) -> str:
        value = self._settings.value("appearance/theme", "system", type=str)
        return value if value in ("system", "light", "dark") else "system"

    @theme.setter
    def theme(self, value: str) -> None:
        if value in ("system", "light", "dark") and value != self.theme:
            self._settings.setValue("appearance/theme", value)
            self.appearanceChanged.emit()

    @Property(str, notify=appearanceChanged)
    def accent(self) -> str:
        value = self._settings.value("appearance/accent", "purple", type=str)
        return value if value in ("purple", "blue", "teal") else "purple"

    @accent.setter
    def accent(self, value: str) -> None:
        if value in ("purple", "blue", "teal") and value != self.accent:
            self._settings.setValue("appearance/accent", value)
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
