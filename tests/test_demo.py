import asyncio
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtAsyncio import QAsyncioEventLoop
from PySide6.QtCore import QMetaObject, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QGuiApplication

from all4schools import app as client
from all4schools.app import AppState, run_gui
from all4schools.schools import LEGACY_PORTAL
from all4schools.student import DemoProvider


def settings_at(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "state.ini"), QSettings.Format.IniFormat)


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


def test_qml_runs_on_patched_qt_loop(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    state = AppState(DemoProvider(), settings_at(tmp_path))

    def exercise_window():
        window, = app.topLevelWindows()
        assert window.title() == "Schulplan"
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
