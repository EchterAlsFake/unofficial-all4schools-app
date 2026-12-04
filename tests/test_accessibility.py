from contextlib import asynccontextmanager
import asyncio
import json
from pathlib import Path
from datetime import datetime, timedelta

from PySide6.QtAsyncio import QAsyncioEventLoop
from PySide6.QtCore import QObject, QPointF, QSettings, QTimer, Qt, QUrl
from PySide6.QtGui import QAccessible, QColor, QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlProperty
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest

from all4schools import transport
from all4schools.app import AppState, SCHOOL_TZ, run_gui
from all4schools.biometrics import BiometricError, BiometricVault, Result
from all4schools.preferences import SUBJECT_COLORS
from all4schools.schema_reports import report_requests
from all4schools.schools import LEGACY_PORTAL
from all4schools.student import AbsenceSummaryRules, DemoProvider
from all4schools.vault import CredentialVault


def find_item(parent, name):
    if parent.objectName() == name:
        return parent
    if isinstance(parent, QQuickItem):
        for child in parent.childItems():
            if found := find_item(child, name):
                return found
    return None


def test_accessibility_settings_and_language_switch_in_qml(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings_path = str(tmp_path / "appearance.ini")
    state = AppState(DemoProvider(), QSettings(settings_path, QSettings.Format.IniFormat))
    state._login_error = "Die Anmeldung wurde unterbrochen."
    observed = {}

    def choose_language(window, name):
        window.setProperty("page", 2)
        choice = window.findChild(QObject, name)
        choice.forceActiveFocus(Qt.FocusReason.TabFocusReason)
        observed[f"{name}_focus"] = choice.property("visualFocus")
        background = choice.property("background")
        observed[f"{name}_outline"] = QQmlProperty.read(background, "border.width")
        observed[f"{name}_fill"] = choice.property("filled")
        QTest.keyClick(window, Qt.Key.Key_Space)
        window.setProperty("page", 0)

    def change_settings():
        window, = app.topLevelWindows()
        window.setWidth(320)
        window.setHeight(700)
        choose_language(window, "englishChoice")
        window.setProperty("page", 2)
        teal = find_item(window.contentItem(), "accent-teal")
        teal.forceActiveFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(window, Qt.Key.Key_Space)
        observed["teal_selection"] = (teal.property("active"), teal.property("filled"))
        window.setProperty("page", 0)
        state.appearance.theme = "dark"
        state.appearance.highContrast = True
        state.appearance.reduceMotion = True
        state.chooseDay(0)
        state._network_activity(1)
        QTimer.singleShot(330, lambda: inspect_and_close(window))

    def inspect_and_close(window):
        try:
            edge = window.findChild(QObject, "activityEdge")
            observed["edge"] = (edge.property("showing"), edge.property("reducedMotion"), edge.property("pulse"))
            observed["network_label_removed"] = window.findChild(QObject, "networkStatus") is None
            observed["background"] = window.color().name()
            observed["weekday"] = state.days[0]["label"]
            observed["login_error"] = state.loginError
            for name in ("changedLesson", "cancelledLesson"):
                card = find_item(window.contentItem(), name)
                accessible = QAccessible.queryAccessibleInterface(card)
                observed[name] = (accessible.text(QAccessible.Text.Name), accessible.text(QAccessible.Text.Description))
            choose_language(window, "germanChoice")
            card = find_item(window.contentItem(), "cancelledLesson")
            observed["german_cancelled"] = QAccessible.queryAccessibleInterface(card).text(QAccessible.Text.Name)
            observed["german_login_error"] = state.loginError
            observed["german_weekday"] = state.days[0]["label"]
        finally:
            state._network_activity(-1)
            window.close()

    QTimer.singleShot(140, change_settings)
    assert asyncio.run(run_gui(app, state), loop_factory=lambda: QAsyncioEventLoop(app)) == 0
    assert observed["englishChoice_focus"] and observed["germanChoice_focus"]
    assert observed["englishChoice_outline"] == 1 and observed["germanChoice_outline"] == 2
    assert not observed["englishChoice_fill"] and not observed["germanChoice_fill"]
    assert observed["teal_selection"] == (True, False)
    assert observed["background"] == "#000000"
    assert observed["weekday"] == "Mon"
    assert observed["login_error"] == "Sign-in was interrupted."
    assert observed["changedLesson"] == ("Changed, English. 11:35 to 12:20. B 105. Room changed", "")
    assert observed["cancelledLesson"] == ("Cancelled, Physics. 13:00 to 13:45. C 101", "")
    assert observed["edge"] == (True, True, 0.35)
    assert observed["network_label_removed"]
    assert observed["german_cancelled"] == "Ausfall, Physik. 13:00 bis 13:45. C 101"
    assert observed["german_login_error"] == "Die Anmeldung wurde unterbrochen."
    assert observed["german_weekday"] == "Mo."
    restored = AppState(DemoProvider(), QSettings(settings_path, QSettings.Format.IniFormat))
    assert restored.appearance.language == "de"
    assert restored.appearance.theme == "dark"
    assert restored.appearance.accent == "teal"
    assert restored.appearance.highContrast and restored.appearance.reduceMotion


@pytest.mark.parametrize("mobile", [False, True])
def test_saved_login_shows_validation_and_signed_out_navigation(tmp_path, mobile):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    requests = []

    async def authenticate(origin, username, password):
        assert origin == LEGACY_PORTAL
        requests.append(username)
        return DemoProvider()

    class Device:
        method = "faceID"

        def available(self):
            return True

    state = AppState(DemoProvider(), settings, authenticate=authenticate,
                     vault=CredentialVault(tmp_path / "saved.vault"),
                     biometrics=BiometricVault(tmp_path / "biometric", Device()) if mobile else None)
    assert state.selectSchool(LEGACY_PORTAL)

    async def check_form():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        window.setWidth(320)
        window.setHeight(650)

        def item(name):
            return find_item(window.contentItem(), name)

        def press(control):
            control.forceActiveFocus()
            QTest.keyClick(window, Qt.Key.Key_Space)

        try:
            assert item("homeTab").property("text") == "Schulkonto"
            settings_tab = item("settingsTab")
            assert settings_tab.isVisible() and settings_tab.mapToScene(QPointF()).y() > 580
            press(settings_tab)
            assert window.property("page") == 2 and item("englishChoice").isVisible()
            assert "Schulportal öffnen" not in {child.property("text") for child in window.findChildren(QObject)}
            press(item("homeTab"))
            assert window.property("page") == 0
            assert {"Demo ausprobieren", "Schulportal öffnen"}.isdisjoint(
                child.property("text") for child in window.findChildren(QObject)
            )

            item("portalUsername").setProperty("text", "student@example.test")
            item("portalPassword").setProperty("text", "school password")
            button = item("portalSignInButton")
            assert button.isEnabled() and button.property("text") == "Anmelden"
            assert not item("skipSavedLogin").isVisible()
            press(button)
            await state._tasks["login"]
            assert state.offerSavedLogin and requests == ["student@example.test"]
            assert not item("portalPassword").property("text")

            phrase = item("vaultPassphrase")
            confirmation = item("confirmPassphrase")
            hint = item("passphraseHint")
            assert not phrase.isVisible() and item("skipSavedLogin").isVisible()
            pin_only = item("saveWithPinOnly")
            assert pin_only.isVisible() == mobile
            assert button.property("text") == ("Mit Face ID schützen" if mobile else "PIN oder Passphrase festlegen")
            press(button)
            assert item("signInCard").property("saveMethod") == ("biometric" if mobile else "secret")
            if mobile:
                QTest.keyClick(window, Qt.Key.Key_Escape)
                assert pin_only.isVisible()
                press(pin_only)

            assert phrase.isVisible() and not item("portalPassword").isVisible()
            assert not state.loginBusy
            assert not button.isEnabled() and not button.property("filled")
            assert hint.isVisible() and "8-stellige PIN" in hint.property("text")
            phrase.setProperty("text", "tenletters")
            confirmation.setProperty("text", "tenletters")
            assert not button.isEnabled() and "15 Zeichen" in hint.property("text")
            assert not state.loginBusy and not state.savedLogin

            phrase.setProperty("text", "0428619")
            assert "Ziffern" in hint.property("text")
            phrase.setProperty("text", "12341234")
            assert "Wiederholungsmuster" in hint.property("text") and not button.isEnabled()
            phrase.setProperty("text", "winter birch river pebble")
            assert hint.property("text") == "Passphrase ist gültig."
            phrase.setProperty("text", "04286195")
            confirmation.setProperty("text", "")
            assert hint.property("text") == "PIN ist gültig." and not button.isEnabled()
            confirmation.setProperty("text", "04286196")
            confirmation_hint = item("confirmationHint")
            assert confirmation_hint.isVisible() and not button.isEnabled()
            state.appearance.language = "en"
            assert confirmation_hint.property("text") == "The confirmation does not match."
            confirmation.setProperty("text", "04286195")
            assert confirmation_hint.property("text") == "The confirmation matches."
            assert button.isEnabled() and button.property("filled")
            confirmation.setProperty("text", "")
            assert not button.isEnabled() and not button.property("filled")
            press(item("skipSavedLogin"))
            assert state.hasProvider and not state.savedLogin and not phrase.property("text")
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_form(), loop_factory=lambda: QAsyncioEventLoop(app))


@pytest.mark.parametrize("outcome", [None, Result.CANCELLED, Result.SUCCESS])
def test_saved_biometric_login_prompts_once_on_startup(tmp_path, outcome):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    vault = CredentialVault(tmp_path / "saved.vault")
    encrypted, key = vault.encrypt_for_biometrics("student@example.test", "school password", "04286195")
    vault.save(encrypted)
    requests = []
    prompts = []

    class Device:
        method = "faceID"

        def available(self):
            return True

        async def authorize(self, enroll, data, prompt):
            prompts.append((enroll, data))
            if outcome == Result.CANCELLED:
                raise BiometricError(outcome)
            return key

    async def authenticate(origin, username, password):
        assert origin == LEGACY_PORTAL
        requests.append((username, password))
        return DemoProvider()

    sidecar = tmp_path / "saved.biometric"
    if outcome is not None:
        sidecar.write_bytes(b"device-wrapped-key")
    state = AppState(DemoProvider(), settings, authenticate=authenticate, vault=vault,
                     biometrics=BiometricVault(sidecar, Device()))

    async def check_startup():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        try:
            if app.applicationState() != Qt.ApplicationState.ApplicationActive:
                app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
            if task := state._tasks.get("login"):
                await task
            assert prompts == ([] if outcome is None else [(False, b"device-wrapped-key")])
            if outcome == Result.SUCCESS:
                assert state.hasProvider and requests == [("student@example.test", "school password")]
                state.signOut()
            else:
                assert not state.hasProvider and not requests
                assert find_item(window.contentItem(), "vaultPassphrase").isVisible()
            app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)
            app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
            await asyncio.sleep(0)
            assert len(prompts) == int(outcome is not None)
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_startup(), loop_factory=lambda: QAsyncioEventLoop(app))


def test_school_onboarding_supports_directory_and_manual_url(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    calls = []

    async def authenticate(portal, username, password):
        calls.append((portal, username, password))
        return DemoProvider()

    state = AppState(DemoProvider(), settings, authenticate=authenticate)

    async def check_picker():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        window.setWidth(340)
        window.setHeight(700)

        def item(name):
            return find_item(window.contentItem(), name)

        def press(name):
            control = item(name)
            assert control.isVisible() and control.isEnabled()
            control.forceActiveFocus()
            QTest.keyClick(window, Qt.Key.Key_Space)

        try:
            assert item("schoolPicker").isVisible() and not item("portalUsername").isVisible()
            item("schoolSearch").setProperty("text", "Liborius")
            assert item("school-sis.a4.school") is None
            press("school-edith-stein-schulstiftung.a4.school")
            assert state.schoolPortal == LEGACY_PORTAL and item("portalUsername").isVisible()
            item("portalUsername").setProperty("text", "draft student")
            item("portalPassword").setProperty("text", "draft password")
            press("changeSchool")
            assert not item("portalUsername").property("text") and not item("portalPassword").property("text")
            press("manualSchool")
            item("schoolUrl").setProperty("text", "http://school.example.test")
            assert not item("useSchoolUrl").isEnabled()
            item("schoolUrl").setProperty("text", "school.example.test/Modules/Login.aspx#/login")
            assert item("schoolUrlFeedback").property("text") == "https://school.example.test/"
            press("useSchoolUrl")
            assert state.schoolPortal == settings.value("school/portal") == "https://school.example.test/"
            assert item("changeSchool").property("text") == "school.example.test" and not calls
            item("portalUsername").setProperty("text", "student")
            item("portalPassword").setProperty("text", "school password")
            press("portalSignInButton")
            await state._tasks["login"]
            assert calls == [("https://school.example.test/", "student", "school password")]
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_picker(), loop_factory=lambda: QAsyncioEventLoop(app))


def test_subject_colors_are_editable_across_days_and_languages(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    path = str(tmp_path / "appearance.ini")
    state = AppState(DemoProvider(), QSettings(path, QSettings.Format.IniFormat))

    async def check_colors():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        window.resize(320, 620)
        state.chooseDay(0)
        state.appearance.language = "en"
        window.setProperty("page", 2)

        def press(name):
            control = find_item(window.contentItem(), name)
            assert control is not None and control.isVisible()
            control.forceActiveFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(window, Qt.Key.Key_Space)

        try:
            press("subjectColorsSetting")
            press("subjectColor-Biologie")  # Tuesday's subject is available on Monday.
            assert find_item(window.contentItem(), "subjectSwatch-red").property("text") == "Red"
            press("subjectSwatch-teal")
            press("subjectColor-Physik")
            press("subjectSwatch-blue")
            assert window.findChild(QObject, "subjectColorsDialog").property("title") == "Subject colors"
            QTest.keyClick(window, Qt.Key.Key_Escape)
            window.setProperty("page", 0)
            card = find_item(window.contentItem(), "cancelledLesson")
            assert QAccessible.queryAccessibleInterface(card).text(QAccessible.Text.Name) == "Cancelled, Physics. 13:00 to 13:45. C 101"
            marker = find_item(card, "lessonSubjectColor")
            assert marker.property("color").alpha() == 255
            state.chooseDay(1)
            assert (state.lessons[0]["subject"], state.lessons[0]["color"]) == ("Biology", "teal")
            state.appearance.language = "de"
            state.moveWeek(1)
            await state._tasks["week"]
            state.chooseDay(1)
            assert (state.lessons[0]["subject"], state.lessons[0]["color"]) == ("Biologie", "teal")
            window.setProperty("page", 2)
            press("subjectColorsSetting")
            press("subjectColor-Biologie")
            press("subjectSwatch-default")
            assert state.lessons[0]["color"] == ""
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_colors(), loop_factory=lambda: QAsyncioEventLoop(app))
    restored = AppState(DemoProvider(), QSettings(path, QSettings.Format.IniFormat))
    assert restored.appearance.subject_color("", "Physik") == "blue"
    assert restored.appearance.subject_color("", "Biologie") == ""
    school = "https://school.example.test/"
    assert restored.appearance.subject_color(school, "Physik") == ""
    assert not restored.appearance.set_subject_color(school, "Physik", "invalid value")


def test_absences_screen_has_localized_period_status_and_date_filters(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    today = datetime.now(SCHOOL_TZ).date()

    class DaySummaryProvider(DemoProvider):
        async def absence_summary_rules(self):
            return AbsenceSummaryRules(2, pending_as=2, school_year=(today - timedelta(days=30), today))

    state = AppState(DaySummaryProvider(), QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat))

    async def check_absences():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        window.resize(320, 620)
        state.appearance.language = "en"

        def item(name):
            return find_item(window.contentItem(), name)

        def press(name):
            control = item(name)
            assert control is not None and control.isVisible() and control.isEnabled()
            control.forceActiveFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(window, Qt.Key.Key_Space)

        try:
            press("absencesTab")
            pending_summary = state._tasks["absence-summary"]
            await state._tasks["absences"]
            await pending_summary
            await asyncio.sleep(0)
            page = item("absencesPage")
            assert page.isVisible()
            assert item("absenceStatus-0").property("text") == "Pending (1)"
            assert item("absenceDayTotal").property("text") == "1 day"
            press("absenceStatus-2")
            assert item("absenceRow").property("status") == "Unexcused"
            assert item("absenceDayTotal").property("text") == "1 day"
            press("absencePeriod-day")
            assert item("absenceRow") is None
            assert item("absenceDayTotal").property("text") == "1 missed lesson"
            press("absenceStatus--1")
            assert item("absenceRow").property("status") == "Pending"
            press("absencePeriod-range")
            assert not item("applyAbsenceRange").isEnabled()
            assert not item("absenceDaySummary").isVisible()
            press("absenceSchoolYear")
            await state._tasks["absences"]
            assert len(state.absenceLists["range"]) == 3
            assert item("absenceDayTotal").property("text") == "1 day"
            item("absenceFrom").setProperty("text", today.isoformat())
            item("absenceUntil").setProperty("text", (today - timedelta(days=1)).isoformat())
            assert not item("applyAbsenceRange").isEnabled()
            item("absenceUntil").setProperty("text", today.isoformat())
            press("applyAbsenceRange")
            await state._tasks["absences"]
            assert state.absenceLists["range"][0]["subject"] == "Mathematics"
            state._set_provider(None)
            assert not page.isVisible() and state.absenceLists == {} and state.absenceSummary == {}
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_absences(), loop_factory=lambda: QAsyncioEventLoop(app))


@pytest.mark.parametrize("pilot", [False, True])
def test_schema_lab_requires_an_explicit_preview_and_review(tmp_path, pilot):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    events = []
    started = asyncio.Event()
    finish = asyncio.Event()

    class StudentPortal(DemoProvider):
        async def collect_schema(self, endpoint, progress):
            events.append(endpoint)
            (_, scope), (_, settings), (_, data) = report_requests(endpoint)
            progress(scope, "cached", None)
            progress(settings, "received", None)
            progress(data, "running", None)
            started.set()
            await finish.wait()
            progress(data, "received", None)
            return {"Title": ["string"]}

    class Receiver:
        url = "https://reports.example.test/schema-reports"

        async def send(self, report):
            events.append(report)

    state = AppState(DemoProvider(), QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat),
                     schema_reports=Receiver() if pilot else None)
    state.provider = StudentPortal()
    state.appearance.language = "en"

    async def check_lab():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.14)
        window, = app.topLevelWindows()
        window.resize(320, 620)

        def item(name):
            return find_item(window.contentItem(), name)

        def press(name):
            control = item(name)
            assert control is not None and control.isVisible() and control.isEnabled()
            control.forceActiveFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(window, Qt.Key.Key_Space)

        try:
            assert [entry["page"] for entry in QQmlProperty.read(window, "destinations").toVariant()] == [0, 3, 4, 2]
            press("schemaLabTab")
            assert item("schemaPrivacyWarning").property("text") == "A report can reveal private details."
            assert not item("schemaPrepare").isVisible() and events == []
            press("schemaEndpoint-replacement-notices")
            assert item("schemaRequestPath-2").property("text") == "GET /api//api/ReplacementHints/GetForDashboardWidget"
            assert item("schemaRequestStatus-2").property("text") == "Waiting"
            assert events == [] and not item("schemaCopy").isVisible()
            assert not state.copySchemaReport()
            press("schemaPrepare")
            await asyncio.wait_for(started.wait(), .5)
            assert item("schemaRequestStatus-0").property("text") == "Reused from this session"
            assert item("schemaRequestStatus-2").property("text") == "Requesting…"
            finish.set()
            await state._tasks["schema-report"]
            assert events == ["replacement-notices"]
            assert item("schemaRequestStatus-2").property("text") == "Response received"
            assert not item("schemaSend").isEnabled()
            readout = json.loads(item("schemaPreview").property("text"))
            assert readout["fields"] == {"Title": ["string"]}
            assert "receipt" not in readout
            press("schemaCopy")
            assert app.clipboard().text() == item("schemaPreview").property("text")
            assert item("schemaCopyFeedback").isVisible()
            assert events == ["replacement-notices"]
            state.sendSchemaReport(False)
            assert "schema-report" not in state._tasks
            if pilot:
                press("schemaReviewConsent")
                press("schemaSend")
                await state._tasks["schema-report"]
                assert events == ["replacement-notices", {**readout, "receipt": state._schema_draft["receipt"]}]
                assert not item("schemaSend").isVisible()
            else:
                assert not item("schemaSend").isVisible()
            press("schemaEndpoint-final-grades")
            assert not item("schemaCopy").isVisible() and not state.copySchemaReport()
            assert not item("schemaCopyFeedback").isVisible()
            state._set_provider(None)
            assert state.schemaReport["preview"] == "" and item("schemaLabTab") is None
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(check_lab(), loop_factory=lambda: QAsyncioEventLoop(app))


def luminance(color):
    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return sum(
        linear(channel) * weight
        for channel, weight in zip((color.redF(), color.greenF(), color.blueF()), (0.2126, 0.7152, 0.0722), strict=True)
    )


@pytest.mark.parametrize("dark, high_contrast", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("accent", ["purple", "blue", "teal"])
def test_theme_text_and_control_contrast(dark, high_contrast, accent):
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlEngine()
    qml = Path(transport.__file__).parent / "qml" / "Theme.qml"
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(qml)))
    theme = component.createWithInitialProperties({"dark": dark, "highContrast": high_contrast, "accentChoice": accent})
    assert theme is not None
    text = (
        ("ink", "paper"), ("ink", "card"), ("ink", "hover"), ("ink", "selection"),
        ("muted", "paper"), ("muted", "card"), ("muted", "hover"),
        ("accentInk", "accent"), ("accentInk", "accentHover"), ("accentInk", "accentPressed"),
        ("successInk", "card"), ("cancelledInk", "card"), ("cancelledInk", "hover"),
        ("cancelledInk", "cancelledSurface"), ("changedInk", "changedSurface"),
        ("ink", "cancelledSurface"), ("ink", "changedSurface"),
        ("muted", "cancelledSurface"), ("muted", "changedSurface"),
    )
    controls = (
        ("line", "paper"), ("line", "card"), ("line", "hover"),
        ("accent", "paper"), ("accent", "card"), ("accentHover", "card"), ("accentPressed", "card"),
    )
    for minimum, pairs in ((7 if high_contrast else 4.5, text), (3, controls)):
        for foreground, background in pairs:
            colors = [theme.property(name) for name in (foreground, background)]
            assert all(color.isValid() for color in colors)
            first, second = sorted(map(luminance, colors))
            assert (second + 0.05) / (first + 0.05) >= minimum, (foreground, background)

    subject_colors = theme.property("subjectColors").toVariant()
    assert {color["value"] for color in subject_colors} == SUBJECT_COLORS
    for shade in subject_colors:
        for surface in ("card", "cancelledSurface", "changedSurface", "selection", "hover"):
            first, second = sorted(map(luminance, (QColor(shade["ink"]), theme.property(surface))))
            assert (second + 0.05) / (first + 0.05) >= 3, (shade["value"], surface)


async def test_network_activity_tracks_parallel_requests_and_cancellation(tmp_path, monkeypatch):
    started = [asyncio.Event(), asyncio.Event()]
    allow_finish = [asyncio.Event(), asyncio.Event()]

    class Response:
        status_code = 200
        quit_now = None

        async def aiter_content(self):
            yield b"ok"

    class Core:
        def __init__(self, configuration):
            self.session = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        @asynccontextmanager
        async def stream(self, method, url, **options):
            index = int(url[-1])
            started[index].set()
            await allow_finish[index].wait()
            yield Response()

    monkeypatch.setattr(transport, "BaseCore", Core)
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    state = AppState(DemoProvider(), settings)
    transitions = []
    state.networkChanged.connect(lambda: transitions.append(state.networkActive))
    client = transport.DirectTransport("https://example.com")
    state._start("first", client.read("https://example.com/0", limit=20))
    state._start("second", client.read("https://example.com/1", limit=20))
    await asyncio.gather(*(asyncio.wait_for(event.wait(), timeout=1) for event in started))
    assert transitions == [True]
    first = state._tasks["first"]
    state._cancel("first")
    with pytest.raises(asyncio.CancelledError):
        await first
    assert state.networkActive
    second = state._tasks["second"]
    allow_finish[1].set()
    await second
    assert transitions == [True, False]
    await state.close()


@pytest.mark.parametrize("width,height", [(320, 568), (393, 852), (852, 393)])
def test_large_text_navigation_and_reading_order(tmp_path, width, height):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    state = AppState(DemoProvider(), settings)

    async def exercise():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.15)
        window, = app.topLevelWindows()
        window.resize(width, height)
        window.setProperty("page", 2)
        try:
            switch = window.findChild(QObject, "largeTextSwitch")
            switch.forceActiveFocus()
            QTest.keyClick(window, Qt.Key.Key_Space)
            assert window.property("textScale") >= 2
            assert settings.value("appearance/largeText", type=bool)
            for theme in ("light", "dark"):
                state.appearance.theme = theme
                window.setProperty("page", 0)
                state.chooseDay(0)
                await asyncio.sleep(.08)
                scroll = window.findChild(QObject, "timetableScroll")
                assert scroll.height() >= 48
                card = find_item(window.contentItem(), "changedLesson")
                interface = QAccessible.queryAccessibleInterface(card)
                assert "11:35 bis 12:20. B 105. Raum geändert" in interface.text(QAccessible.Text.Name)
                assert interface.childCount() == 0
                assert not window.grabWindow().isNull()
                window.setProperty("page", 3)
                await asyncio.sleep(.08)
                row = find_item(window.contentItem(), "absenceRow")
                assert row and row.isVisible()
                assert row.width() <= window.width()
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(exercise(), loop_factory=lambda: QAsyncioEventLoop(app))


def test_ios_checks_connection_before_showing_credentials(tmp_path, monkeypatch):
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings = QSettings(str(tmp_path / "ios.ini"), QSettings.Format.IniFormat)
    calls = []

    async def authenticate(*args):
        pytest.fail("A connection check must never submit a login")

    async def check(transport, url):
        calls.append(url)
        if len(calls) <= 2:
            raise OSError("Unreachable")

    monkeypatch.setattr(transport.DirectTransport, "check_connection", check)
    state = AppState(DemoProvider(), settings, authenticate=authenticate)
    state._prepare_connection = True
    assert state.selectSchool(LEGACY_PORTAL)

    async def exercise():
        gui = asyncio.create_task(run_gui(app, state))
        await asyncio.sleep(.15)
        window, = app.topLevelWindows()
        window.resize(320, 568)
        field = window.findChild(QObject, "portalUsername")
        button = window.findChild(QObject, "portalSignInButton")
        try:
            assert not field.isVisible() and button.property("text") == "Verbindung prüfen"
            state.signIn("student", "school password")
            assert not state.loginBusy
            for expected in (False, True):
                button.forceActiveFocus()
                QTest.keyClick(window, Qt.Key.Key_Space)
                assert state.checkingPortal and not button.isEnabled()
                await state._tasks["portal-check"]
                await asyncio.sleep(0)
                assert field.isVisible() == expected
                assert bool(state.loginError) != expected
            assert calls == [LEGACY_PORTAL] * 3 and not state.needsPortalConnection
            assert button.property("text") == "Anmelden"
            assert state.selectSchool("other.example.test") and state.needsPortalConnection
        finally:
            window.close()
            assert await gui == 0

    asyncio.run(exercise(), loop_factory=lambda: QAsyncioEventLoop(app))
