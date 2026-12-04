import asyncio
import json

from PySide6.QtCore import QSettings, QUrl
import pytest

from all4schools.app import AppState
from all4schools.preferences import read_settings_backup
from all4schools.student import DemoProvider


PORTAL = "https://school.example.test/"


@pytest.fixture
def apps(tmp_path):
    states = []
    for name in ("sender", "receiver"):
        settings = QSettings(str(tmp_path / f"{name}.ini"), QSettings.Format.IniFormat)
        states.append(AppState(DemoProvider(), settings))
    return states


async def finish_transfer(state):
    await state._tasks["settings-transfer"]
    await asyncio.sleep(0)
    assert not state.settingsTransferBusy


async def test_settings_transfer_restores_only_portable_preferences(tmp_path, apps):
    sender, receiver = apps
    sender.appearance.language = "en"
    sender.appearance.theme = "dark"
    sender.appearance.accent = "teal"
    sender.appearance.highContrast = True
    sender.appearance.largeText = True
    sender.appearance.reduceMotion = True
    sender.appearance.set_subject_color(PORTAL, "Biologie", "green")
    sender.settings.setValue("school/portal", PORTAL)
    sender.settings.setValue("services/diagnostics", True)
    sender.settings.setValue("consent/lessonNotifications", True)
    sender.settings.setValue("consent/absenceNotifications", True)
    receiver.settings.setValue("school/portal", "https://other.example.test/")
    receiver.settings.setValue("services/updates", True)
    receiver.appearance.set_subject_color(PORTAL, "Chemie", "gold")

    path = tmp_path / "Planstunde settings.json"
    url = QUrl.fromLocalFile(str(path))
    sender.exportSettings(url)
    await finish_transfer(sender)
    text = path.read_text()
    assert PORTAL not in text and "Biologie" not in text
    assert json.loads(text).keys() == {"format", "version", "appearance", "subjectColors"}

    receiver.readSettingsImport(url)
    await finish_transfer(receiver)
    assert receiver.settingsImportReady
    assert receiver.appearance.theme == "system"
    receiver.discardSettingsImport()
    assert not receiver.settingsImportReady and receiver.appearance.theme == "system"

    receiver.readSettingsImport(url)
    await finish_transfer(receiver)
    receiver.applySettingsImport()
    assert not receiver.settingsImportReady and not receiver.settingsTransferError
    assert receiver.appearance.settings_backup() == sender.appearance.settings_backup()
    assert receiver.appearance.subject_color(PORTAL, "Biologie") == "green"
    assert receiver.appearance.subject_color(PORTAL, "Chemie") == ""
    assert receiver.settings.value("school/portal") == "https://other.example.test/"
    assert receiver.settings.value("services/updates", type=bool)
    assert not receiver.settings.contains("services/diagnostics")
    assert not receiver.settings.contains("consent/lessonNotifications")
    assert not receiver.settings.contains("consent/absenceNotifications")
    await sender.close()
    await receiver.close()


@pytest.mark.parametrize("changes", [
    {"version": 2},
    {"version": True},
    {"appearance": {"language": "en"}},
    {"school": PORTAL},
    {"subjectColors": {"Biologie": "green"}},
    {"subjectColors": {"a" * 64: "unknown"}},
    {"subjectColors": {"a" * 64: {}}},
])
async def test_invalid_settings_are_rejected_before_application(tmp_path, apps, changes):
    _, state = apps
    before = state.appearance.settings_backup()
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps({**before, **changes}))
    state.readSettingsImport(QUrl.fromLocalFile(str(path)))
    await finish_transfer(state)
    assert not state.settingsImportReady and state.settingsTransferError
    state.applySettingsImport()
    assert state.appearance.settings_backup() == before
    await state.close()


def test_settings_import_rejects_non_document_urls_and_oversized_files(tmp_path):
    with pytest.raises(OSError):
        read_settings_backup(QUrl("https://example.test/Planstunde.json"))
    path = tmp_path / "oversized.json"
    path.write_bytes(b" " * (257 * 1024))
    with pytest.raises(ValueError):
        read_settings_backup(QUrl.fromLocalFile(str(path)))


def test_legacy_appearance_without_large_text(tmp_path, apps):
    sender, _ = apps
    backup = sender.appearance.settings_backup()
    del backup["appearance"]["largeText"]
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(backup))
    assert read_settings_backup(QUrl.fromLocalFile(str(path)))["appearance"]["largeText"] is False
