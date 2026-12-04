import asyncio
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtAsyncio import QAsyncioEventLoop
from PySide6.QtCore import QMetaObject, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QGuiApplication

from all4schools import APP_DOMAIN, APP_NAME, BUNDLE_ID, ORGANIZATION_NAME, __version__, app as client
from all4schools.app import AppState, run_gui
from all4schools.schools import LEGACY_PORTAL
from all4schools.student import DemoProvider


def settings_at(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "state.ini"), QSettings.Format.IniFormat)


def test_desktop_rename_keeps_settings_and_encrypted_vault(tmp_path, monkeypatch):
    app = QGuiApplication.instance() or QGuiApplication([])
    setters = (app.setApplicationName, app.setApplicationDisplayName, app.setApplicationVersion,
               app.setOrganizationName, app.setOrganizationDomain, app.setDesktopFileName)
    original = (app.applicationName(), app.applicationDisplayName(), app.applicationVersion(),
                app.organizationName(), app.organizationDomain(), app.desktopFileName())
    settings = settings_at(tmp_path)
    legacy = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    legacy.setValue("appearance/language", "en")
    legacy.setValue("appearance/theme", "light")
    settings.setValue("appearance/theme", "dark")
    legacy_vault = tmp_path / "Schulplan" / "credentials" / "school-account.vault"
    legacy_vault.parent.mkdir(parents=True)
    legacy_vault.write_bytes(b"synthetic encrypted file")
    monkeypatch.setattr(client, "QSettings", lambda *args: legacy if args else settings)
    monkeypatch.setattr(client.QStandardPaths, "writableLocation",
                        lambda _location: str(tmp_path / app.applicationName()))
    try:
        migrated, path = client.application_storage(app)
        assert (app.applicationName(), app.applicationDisplayName(), app.applicationVersion(),
                app.organizationName(), app.organizationDomain(), app.desktopFileName()) == (
                    APP_NAME, APP_NAME, __version__, ORGANIZATION_NAME, APP_DOMAIN, BUNDLE_ID,
                )
        assert migrated.value("appearance/language") == "en"
        assert migrated.value("appearance/theme") == "dark"
        assert path == legacy_vault
        assert path.read_bytes() == b"synthetic encrypted file"

        migrated.remove("appearance/language")
        path.unlink()
        migrated, path = client.application_storage(app)
        assert not migrated.contains("appearance/language")
        assert path == tmp_path / APP_NAME / "credentials" / "school-account.vault"
        assert not path.exists()
    finally:
        for setter, value in zip(setters, original):
            setter(value)


async def test_demo_data_and_week_navigation(tmp_path):
    state = AppState(DemoProvider(), settings_at(tmp_path))
    state.load()
    await asyncio.sleep(0)
    assert state.grades
    week = state.weekLabel
    state.chooseDay(0)
    assert state.lessons[0]["subject"] == "Mathematik"
    state.chooseDay(2)
    assert state.lessons == []
    state.moveWeek(-1)
    state.chooseDay(6)
    await asyncio.sleep(0)
    assert state.weekLabel != week
    assert state.lessons == []
    await state.close()


async def test_optional_services_require_consent_and_explicit_report(tmp_path):
    calls = []
    check_started = asyncio.Event()
    check_cancelled = asyncio.Event()

    class Updates:
        async def check(self, current, newest):
            calls.append("check")
            check_started.set()
            try:
                await asyncio.Future()
            finally:
                check_cancelled.set()

    class Reports:
        async def send(self, code):
            calls.append(code)

    state = AppState(DemoProvider(), settings_at(tmp_path), Updates(), Reports())
    state._show_demo_error()
    state.checkUpdates()
    state.sendReport()
    await asyncio.sleep(0)
    assert calls == []

    state.setUpdateConsent(True)
    await check_started.wait()
    state.setUpdateConsent(False)
    await check_cancelled.wait()
    assert state.updateStatus == ""

    state.setReportConsent(True)
    await asyncio.sleep(0)
    assert calls == ["check"]
    state.sendReport()
    await asyncio.sleep(0)
    assert calls == ["check", "demo_load_failed"]
    await state.close()


async def test_timetable_timing_needs_new_consent_and_an_explicit_send(tmp_path):
    from unittest.mock import AsyncMock
    from all4schools.diagnostics import GlitchTipClient

    settings = settings_at(tmp_path)
    settings.setValue("services/diagnostics", True)
    reports = GlitchTipClient(__version__, "linux")
    reports.send_timing = AsyncMock()
    state = AppState(DemoProvider(), settings, reports=reports)
    provider = DemoProvider()  # A separate provider stands in for a signed-in school.
    state.provider = provider
    await state._fetch_week(provider, state._week, False)
    assert not state.reportConsent and state.loadMilliseconds == -1
    state.setReportConsent(True)
    await state._fetch_week(provider, state._week, True)
    assert state.loadMilliseconds == -1
    await state._fetch_week(provider, state._week, False)
    duration = state.loadMilliseconds
    assert duration >= 0
    reports.send_timing.assert_not_awaited()
    state.sendTiming()
    await state._tasks["report"]
    reports.send_timing.assert_awaited_once_with(duration)
    assert state.loadMilliseconds == -1
    await state._fetch_week(provider, state._week, False)
    state.setReportConsent(False)
    state.sendTiming()
    assert state.loadMilliseconds == -1
    reports.send_timing.assert_awaited_once()
    await state.close()


def test_qml_runs_on_patched_qt_loop(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    state = AppState(DemoProvider(), settings_at(tmp_path))

    def exercise_window():
        window, = app.topLevelWindows()
        assert window.title() == "Planstunde"
        window.setWidth(330)
        window.setProperty("page", 1)
        window.setWidth(1000)
        window.setProperty("page", 2)
        window.close()

    QTimer.singleShot(100, exercise_window)
    assert asyncio.run(run_gui(app, state), loop_factory=lambda: QAsyncioEventLoop(app)) == 0
    assert len(state.grades) == 4


def test_android_restores_existing_window_on_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(client, "sys", SimpleNamespace(platform="android"))
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    state = AppState(DemoProvider(), settings_at(tmp_path))

    async def exercise_window():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.1)
        window, = app.topLevelWindows()
        try:
            window.setProperty("page", 2)
            app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)
            assert window.isVisible()
            for _ in range(2):
                app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationSuspended)
                app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationHidden)
                assert not window.isVisible() and state._mobile_suspended
                assert not gui.done()
                app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
                assert window.isVisible() and not state._mobile_suspended
                assert window.property("page") == 2
        finally:
            window.show()
            window.close()
            await gui

    asyncio.run(exercise_window(), loop_factory=lambda: QAsyncioEventLoop(app))


def test_qml_submits_credentials_and_clears_password(tmp_path):
    calls = []
    passwords_after_submit = []
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)

    async def sign_in(origin, username, password):
        assert origin == LEGACY_PORTAL
        calls.append((username, password))
        return DemoProvider()

    state = AppState(DemoProvider(), settings_at(tmp_path), authenticate=sign_in)
    assert state.selectSchool(LEGACY_PORTAL)

    def exercise_form():
        window, = app.topLevelWindows()
        try:
            card = window.findChild(QObject, "signInCard")
            username = card.findChild(QObject, "portalUsername")
            password = card.findChild(QObject, "portalPassword")
            username.setProperty("text", " demo-user ")
            password.setProperty("text", "Synthetic Password ")
            QMetaObject.invokeMethod(card, "submit")
            passwords_after_submit.append(password.property("text"))
        finally:
            QTimer.singleShot(30, window.close)

    QTimer.singleShot(100, exercise_form)
    assert asyncio.run(run_gui(app, state), loop_factory=lambda: QAsyncioEventLoop(app)) == 0
    assert calls == [("demo-user", "Synthetic Password ")]
    assert passwords_after_submit == [""]


async def test_automatic_reports_need_separate_consent_and_do_not_replay(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    from all4schools.diagnostics import GlitchTipClient

    settings = settings_at(tmp_path)
    settings.setValue("services/glitchtip", True)
    reports = GlitchTipClient(__version__, "linux")
    reports.send = AsyncMock()
    reports.send_timing = AsyncMock()
    state = AppState(DemoProvider(), settings, reports=reports)
    provider = DemoProvider()
    state.provider = provider
    assert state.diagnosticMode == "manual"
    state._show_demo_error()
    state.setDiagnosticMode("automatic")
    assert AppState(DemoProvider(), settings, reports=reports).diagnosticMode == "automatic"
    await asyncio.sleep(0)
    reports.send.assert_not_awaited()

    state._show_demo_error()
    await state._tasks["auto-error-demo_load_failed"]
    state._show_demo_error()
    reports.send.assert_awaited_once_with("demo_load_failed")

    monkeypatch.setattr("all4schools.app.secrets.randbelow", lambda _: 1)
    await state._fetch_week(provider, state._week, False)
    monkeypatch.setattr("all4schools.app.secrets.randbelow", lambda _: 0)
    await state._fetch_week(provider, state._week, True)
    assert "auto-timing" not in state._tasks
    await state._fetch_week(provider, state._week, False)
    await state._tasks["auto-timing"]
    reports.send_timing.assert_awaited_once()
    assert state.loadMilliseconds == -1

    reports.send.reset_mock()
    state._record_error("update_check_failed")
    pending = state._tasks["auto-error-update_check_failed"]
    state.setDiagnosticMode("off")
    await asyncio.gather(pending, return_exceptions=True)
    state._show_demo_error()
    await asyncio.sleep(0)
    reports.send.assert_not_awaited()
    assert not state.reportConsent
    assert not settings.value("services/glitchtip", type=bool)
    await state.close()


async def test_load_started_before_automatic_consent_change_is_discarded(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    from all4schools.diagnostics import GlitchTipClient

    reports = GlitchTipClient(__version__, "linux")
    reports.send_timing = AsyncMock()
    state = AppState(DemoProvider(), settings_at(tmp_path), reports=reports)
    provider = DemoProvider()
    state.provider = provider
    assert state.diagnosticMode == "off"
    state.setDiagnosticMode("automatic")
    monkeypatch.setattr("all4schools.app.secrets.randbelow", lambda _: 0)
    async def slow_load(week):
        state.setDiagnosticMode("off")
        state.setDiagnosticMode("automatic")
        return []
    monkeypatch.setattr(provider, "timetable", slow_load)
    await state._fetch_week(provider, state._week, False)
    await asyncio.sleep(0)
    reports.send_timing.assert_not_awaited()
    await state.close()


async def test_school_connection_recovers_after_permission_prompt(tmp_path, monkeypatch):
    state = AppState(DemoProvider(), settings_at(tmp_path))
    state.provider = None
    state._prepare_connection = True
    assert state.selectSchool(LEGACY_PORTAL)
    calls = []

    async def probe(transport, portal):
        calls.append(portal)
        if len(calls) == 1:
            raise OSError("permission pending")

    monkeypatch.setattr(client.DirectTransport, "check_connection", probe)
    state.checkPortal()
    state.checkPortal()
    await state._tasks["portal-check"]
    assert calls == [LEGACY_PORTAL, LEGACY_PORTAL]
    assert not state.needsPortalConnection and not state.loginError
    await state.close()
