"""Qt Quick entry point and application state presented to QML."""

import asyncio
import base64
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import copy_context
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import platform
import secrets
import sys
import time
from urllib.parse import urlsplit

from PySide6.QtAsyncio import QAsyncioEventLoop
from PySide6.QtCore import (
    QCoreApplication, QDate, QLocale, QObject, Property, QSettings, QStandardPaths,
    QT_TRANSLATE_NOOP, Qt, QUrl, Signal, Slot,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from . import APP_DOMAIN, APP_NAME, BUNDLE_ID, ORGANIZATION_NAME, __version__
from .background import BackgroundMonitor, DesktopMonitor, platform_monitor
from .biometrics import BiometricError, BiometricVault, Prompt, Result, platform_biometrics
from .diagnostics import DiagnosticClient, GlitchTipClient, platform_name
from .display import DisplayOutline
from .notifications import POLL_SECONDS, Notifier, platform_notifier, upcoming_changes
from .portal import (
    SCHOOL_TZ,
    AuthenticationRejected,
    PortalTimetable,
    SessionExpired,
    StudentAccessUnavailable,
    api_url,
)
from .preferences import Appearance, UnsupportedSettingsVersion, read_settings_backup, write_settings_backup
from .releases import PACKAGE_SUFFIXES, ReleaseClient, version_key
from .schema_reports import (
    ENDPOINTS, SCHEMA_VERSION, SchemaReportClient, SchemaReportProvider, report_requests, valid_receipt, valid_report,
)
from .schools import SCHOOLS, normalize_portal, portal_host, school_name
from .student import (
    Absence, AbsenceOverview, AbsenceProvider, AbsenceSummaryProvider, AbsenceSummaryRules,
    DemoProvider, StudentProvider, TimetableProvider,
)
from .transport import DirectTransport, RequestRejected, network_observer
from .vault import CredentialVault, VaultUnlockError, is_pin, unlock_secret_problem


def release_services() -> tuple[ReleaseClient | None, DiagnosticClient | None, SchemaReportClient | None]:
    configured = json.loads(Path(__file__).with_name("release_config.json").read_text())
    platform_id = platform_name()
    update_url = configured.get("update_url")
    report_url = configured.get("diagnostics_url")
    updates = None
    if update_url and platform_id in PACKAGE_SUFFIXES:
        parsed = urlsplit(update_url)
        if parsed.query:
            raise ValueError("The update URL must not contain a query")
        machine = platform.machine().lower()
        arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
        if "tuf_root" in configured:
            from .tuf_releases import TufReleaseClient

            cache = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
            updates = TufReleaseClient(update_url, json.dumps(configured["tuf_root"]).encode(),
                                       platform_id, arch, configured.get("channel", "stable"),
                                       Path(cache) / "update-metadata")
        else:
            key = base64.b64decode(configured["release_public_key"], validate=True)
            if len(key) != 32:
                raise ValueError("Expected a raw Ed25519 release public key")
            updates = ReleaseClient(update_url, key, platform_id, arch)
    if report_url and urlsplit(report_url).query:
        raise ValueError("The diagnostics URL must not contain a query")
    reports = DiagnosticClient(report_url, __version__, platform_id) if report_url else None
    if configured.get("glitchtip"):
        reports = GlitchTipClient(__version__, platform_id)
    schema_url = configured.get("schema_report_url")
    return updates, reports, SchemaReportClient(schema_url) if schema_url else None


class AppState(QObject):
    timetableChanged = Signal()
    absencesChanged = Signal()
    gradesChanged = Signal()
    servicesChanged = Signal()
    demoErrorChanged = Signal()
    accountChanged = Signal()
    loginChanged = Signal()
    networkChanged = Signal()
    notificationsChanged = Signal()
    settingsTransferChanged = Signal()
    schemaReportChanged = Signal()

    def __init__(
        self,
        provider: StudentProvider,
        settings: QSettings,
        updates: ReleaseClient | None = None,
        reports: DiagnosticClient | None = None,
        *,
        authenticate: Callable[[str, str, str], Awaitable[TimetableProvider]] | None = None,
        vault: CredentialVault | None = None,
        biometrics: BiometricVault | None = None,
        notifier: Notifier | None = None,
        monitor: BackgroundMonitor | None = None,
        schema_reports: SchemaReportClient | None = None,
    ) -> None:
        super().__init__()
        self._demo_provider = provider
        self._authenticate = authenticate
        self._prepare_connection = sys.platform == "ios"
        self._vault = vault
        self._biometrics = biometrics
        self._notifier = notifier
        self._monitor = monitor
        self._background_monitoring = False
        self._notice_status = ""
        self._mobile_suspended = False
        self._notices_seen = set()
        self._notice_weeks = {}
        self._timetable_request = asyncio.Lock()
        self._absence_request = asyncio.Lock()
        self._absence_notice: tuple[int, dict[int, Absence]] | None = None
        self._pending_login: tuple[TimetableProvider, str, str] | None = None
        self.provider: TimetableProvider | None = provider if authenticate is None else None
        self.settings = settings
        self._school_portal = self.schoolUrlPreview(settings.value("school/portal", "", type=str)) or self.savedSchoolPortal
        self._appearance = Appearance(settings, self)
        android_files = os.environ.get("ANDROID_PRIVATE") if sys.platform == "android" else None
        self._display = DisplayOutline(Path(android_files) / "display-outline.json" if android_files else None, self)
        self._network_requests = 0
        self.updates = updates
        self.reports = reports
        self.schema_reports = schema_reports
        self._schema_draft: dict | None = None
        self._schema_steps: list[dict] = []
        self._schema_status = ""
        self._schema_error = False
        self._schema_sent = False
        today = datetime.now(SCHOOL_TZ).date()
        self._week = today - timedelta(days=today.weekday())
        self._selected = today
        self._lessons = ()
        self._grades = ()
        self._absence_groups: dict[str, tuple[Absence, ...]] = {}
        self._absence_errors: dict[str, str] = {}
        self._absence_summary_rules: AbsenceSummaryRules | None = None
        self._demo_error = False
        self._login_error = ""
        self._vault_message = ""
        self._biometric_message = ""
        self._biometric_fallback = False
        self._timetable_error = ""
        self._pending_settings: dict | None = None
        self._settings_transfer_status = ""
        self._settings_transfer_error = False
        self._update_status = ""
        self._update_detail = ""
        self._report_status = ""
        self._latest_error = ""
        self._report_generation = 0
        self._auto_error_times: dict[str, float] = {}
        self._load_ms: int | None = None
        self._release = None
        self._tasks: dict[str, asyncio.Task] = {}
        self._retiring: set[asyncio.Task] = set()
        self._closing = False

    @Property(str, notify=timetableChanged)
    def weekLabel(self):
        sunday = self._week + timedelta(days=6)
        locale = self._appearance.locale
        start = locale.toString(self._qdate(self._week), "d MMM")
        end = locale.toString(self._qdate(sunday), "d MMM yyyy")
        return f"{start} – {end}"

    @staticmethod
    def _qdate(day: date) -> QDate:
        return QDate(day.year, day.month, day.day)

    @Property(QObject, constant=True)
    def appearance(self):
        return self._appearance

    @Property(QObject, constant=True)
    def display(self):
        return self._display

    @Property(bool, notify=networkChanged)
    def networkActive(self):
        return self._network_requests > 0

    @Property(bool, constant=True)
    def notificationsAvailable(self):
        return self._notifier is not None

    @Property(bool, notify=notificationsChanged)
    def notificationsEnabled(self):
        return self.notificationsAvailable and self._consent("consent/lessonNotifications")

    @Property(bool, notify=notificationsChanged)
    def absenceNotificationsEnabled(self):
        return self.notificationsAvailable and self._consent("consent/absenceNotifications")

    @Property(bool, notify=notificationsChanged)
    def anyNotificationsEnabled(self):
        return self.notificationsEnabled or self.absenceNotificationsEnabled

    @Property(bool, notify=notificationsChanged)
    def notificationsBusy(self):
        return self._active("notification-permission")

    @Property(str, notify=notificationsChanged)
    def notificationStatus(self):
        return self.tr(self._notice_status) if self._notice_status else ""

    @Property(bool, constant=True)
    def backgroundMonitoringAvailable(self):
        return self._monitor is not None

    @Property(bool, notify=notificationsChanged)
    def backgroundMonitoring(self):
        return self._background_monitoring

    @Property(bool, notify=notificationsChanged)
    def backgroundMonitoringBusy(self):
        return self._active("background-start")

    def _network_activity(self, delta: int) -> None:
        was_active = self.networkActive
        self._network_requests += delta
        if self.networkActive != was_active and not self._closing:
            self.networkChanged.emit()

    def _display_text(self, text: str) -> str:
        return QCoreApplication.translate("DemoProvider", text) if self.demoMode and text else text

    @Property("QVariantList", notify=timetableChanged)
    def days(self):
        days = [self._week + timedelta(days=index) for index in range(7)]
        locale = self._appearance.locale
        return [
            {"label": locale.dayName(day.isoweekday(), QLocale.FormatType.ShortFormat),
             "weekday": locale.dayName(day.isoweekday(), QLocale.FormatType.LongFormat),
             "title": locale.toString(self._qdate(day), "dddd, d. MMMM" if self._appearance.language == "de" else "dddd, d MMMM"),
             "accessible": locale.toString(self._qdate(day), QLocale.FormatType.LongFormat),
             "date": day.day, "selected": day == self._selected}
            for day in days
        ]

    @Property("QVariantList", notify=timetableChanged)
    def lessons(self):
        return [
            {"starts": item.starts.strftime("%H:%M"), "ends": item.ends.strftime("%H:%M"),
             "subject": self._display_text(item.subject) or self.tr("Unterricht"),
             "color": self._appearance.subject_color(self._subject_color_scope, item.subject) if item.subject else "",
             "room": item.room, "note": self._display_text(item.note),
             "teacher": item.teacher, "cancelled": item.cancelled, "changed": item.changed}
            for item in self._lessons if item.day == self._selected
        ]

    @property
    def _subject_color_scope(self) -> str:
        return "" if self.demoMode else self._school_portal

    @Property("QVariantList", notify=timetableChanged)
    def subjectOptions(self):
        subjects = {item.subject for item in self._lessons if item.subject}
        options = [
            {"subject": subject, "name": self._display_text(subject),
             "color": self._appearance.subject_color(self._subject_color_scope, subject)}
            for subject in subjects
        ]
        return sorted(options, key=lambda option: option["name"].casefold())

    @Slot(str, str)
    def setSubjectColor(self, subject: str, color: str) -> None:
        if (self.hasProvider and subject and any(item.subject == subject for item in self._lessons)
                and self._appearance.set_subject_color(self._subject_color_scope, subject, color)):
            self.timetableChanged.emit()

    @Property("QVariantList", notify=gradesChanged)
    def grades(self):
        locale = self._appearance.locale
        return [
            {"subject": self._display_text(item.subject), "assessment": self._display_text(item.assessment),
             "value": item.value, "date": locale.toString(self._qdate(item.day), "d MMM yyyy")}
            for item in self._grades
        ]

    @Property(bool, notify=accountChanged)
    def absencesAvailable(self):
        return isinstance(self.provider, AbsenceProvider)

    @Property(bool, notify=accountChanged)
    def schemaLabAvailable(self):
        return isinstance(self.provider, SchemaReportProvider)

    @Property(str, constant=True)
    def schemaReportDestination(self):
        return self.schema_reports.url if self.schema_reports else ""

    @Property("QVariantMap", notify=schemaReportChanged)
    def schemaReport(self):
        return {
            "busy": self._active("schema-report"),
            "preview": self._schema_preview(),
            "requests": self._schema_steps,
            "sent": self._schema_sent,
            "error": self._schema_error,
            "status": self.tr(self._schema_status) if self._schema_status else "",
        }

    def _schema_preview(self) -> str:
        if not self._schema_draft:
            return ""
        # The pilot receiver's deletion code belongs only to the sender.
        return json.dumps({key: self._schema_draft[key] for key in ("version", "endpoint", "fields")}, indent=2)

    @Slot(result=bool)
    def copySchemaReport(self) -> bool:
        preview = self._schema_preview()
        if not preview or self._active("schema-report"):
            return False
        QGuiApplication.clipboard().setText(preview)
        return True

    def _schema_message(self, message: str, *, error: bool = False) -> None:
        self._schema_status = message
        self._schema_error = error
        self.schemaReportChanged.emit()

    @Slot(str, result=bool)
    def selectSchemaReport(self, endpoint: str) -> bool:
        if (endpoint in ENDPOINTS and isinstance(self.provider, SchemaReportProvider)
                and not self._active("schema-report")):
            self._schema_steps = [
                {"route": route, "signature": f"{method} {api_url('/', route)}", "status": "waiting", "http": None}
                for method, route in report_requests(endpoint)
            ]
            self.discardSchemaReport()
            return True
        return False

    @Slot(str)
    def prepareSchemaReport(self, endpoint: str) -> None:
        if self.selectSchemaReport(endpoint):
            self._start("schema-report", self._collect_schema_report(self.provider, endpoint))

    def _schema_progress(self, route: str, status: str, http_status: int | None) -> None:
        for step in self._schema_steps:
            if step["route"] == route:
                step.update(status=status, http=http_status)
                self.schemaReportChanged.emit()
                break

    async def _collect_schema_report(self, provider: SchemaReportProvider, endpoint: str) -> None:
        self._schema_message(QT_TRANSLATE_NOOP("AppState", "Abfragen an das Schulportal laufen …"))
        try:
            fields = await provider.collect_schema(endpoint, self._schema_progress)
        except SessionExpired:
            self._session_expired(provider)
            return
        except StudentAccessUnavailable:
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Diese Funktion ist für dein Schulkonto nicht verfügbar."),
                                 error=True)
            return
        except Exception:
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Die Vorschau konnte nicht erstellt werden."), error=True)
            return
        finally:
            if self.provider is provider:
                for step in self._schema_steps:
                    if step["status"] == "waiting":
                        step["status"] = "skipped"
                self.schemaReportChanged.emit()
        if self.provider is not provider:
            return
        if not fields:
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Das Schulportal hat keine Daten für einen Bericht geliefert."))
            return
        draft = {"version": SCHEMA_VERSION, "endpoint": endpoint, "fields": fields}
        local = self.schema_reports is None
        if not local:
            draft["receipt"] = secrets.token_hex(16)
        if not valid_report(draft, local=local):
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Die Vorschau konnte nicht erstellt werden."), error=True)
            return
        self._schema_draft = draft
        self._schema_message(QT_TRANSLATE_NOOP("AppState", "Berichtsvorschau ist bereit."))

    @Slot()
    def discardSchemaReport(self) -> None:
        if not self._active("schema-report"):
            self._schema_draft = None
            self._schema_sent = False
            self._schema_message("")

    @Slot(bool)
    def sendSchemaReport(self, reviewed: bool) -> None:
        if (reviewed and self.schemaLabAvailable and self.schema_reports and self._schema_draft
                and not self._schema_sent and not self._active("schema-report")):
            self._start("schema-report", self._submit_schema_report(self._schema_draft))

    async def _submit_schema_report(self, draft: dict) -> None:
        self._schema_message(QT_TRANSLATE_NOOP("AppState", "Bericht wird gesendet …"))
        try:
            await self.schema_reports.send(draft)
        except Exception:
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Der Server hat den Versand nicht bestätigt. Bewahre den Löschcode auf."),
                                 error=True)
            return
        if self._schema_draft is draft:
            self._schema_sent = True
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Bericht gesendet. Bewahre den Löschcode auf, wenn du den Bericht später löschen möchtest."))

    @Slot()
    def copySchemaReceipt(self) -> None:
        if self._schema_draft and "receipt" in self._schema_draft:
            QGuiApplication.clipboard().setText(self._schema_draft["receipt"])

    @Slot(str)
    def deleteSchemaReport(self, receipt: str) -> None:
        code = receipt.strip()
        if (self.schemaLabAvailable and self.schema_reports and valid_receipt(code)
                and not self._active("schema-report")):
            self._start("schema-report", self._delete_schema_report(code))

    async def _delete_schema_report(self, receipt: str) -> None:
        self._schema_message(QT_TRANSLATE_NOOP("AppState", "Löschung wird angefragt …"))
        try:
            await self.schema_reports.delete(receipt)
        except Exception:
            self._schema_message(QT_TRANSLATE_NOOP("AppState", "Der Server hat die Löschung nicht bestätigt."), error=True)
            return
        if self._schema_draft and self._schema_draft.get("receipt") == receipt:
            self._schema_draft = None
            self._schema_sent = False
        self._schema_message(QT_TRANSLATE_NOOP("AppState", "Der Server hat die Löschanfrage bestätigt."))

    @Property(bool, notify=absencesChanged)
    def absencesBusy(self):
        return self._active("absences")

    @Property("QVariantMap", notify=absencesChanged)
    def absenceErrors(self):
        return {key: self.tr(message) for key, message in self._absence_errors.items()}

    @Property("QVariantMap", notify=absencesChanged)
    def absenceLists(self):
        locale = self._appearance.locale
        return {
            group: [
                {"subject": self._display_text(row.subject) or self.tr("Unterricht"),
                 "day": locale.toString(self._qdate(row.starts.date()), "dddd, d MMM yyyy"),
                 "time": f"{row.starts:%H:%M} – {row.ends:%H:%M}",
                 "delay": row.delay or 0, "status": row.status}
                for row in rows
            ]
            for group, rows in self._absence_groups.items()
        }

    @Property("QVariantMap", notify=absencesChanged)
    def absenceSummary(self):
        rules = self._absence_summary_rules
        if rules is None:
            return {}
        return {
            "lessonsPerDay": rules.lessons_per_day,
            "schoolYear": [day.isoformat() for day in rules.school_year] if rules.school_year else [],
            "pendingAs": rules.pending_as if rules.pending_as is not None else -1,
            "filteredSubjects": bool(rules.subject_ids),
            "periods": {
                group: {status: {"days": days, "lessons": lessons}
                        for status, (days, lessons) in rules.totals(rows).items()}
                for group, rows in self._absence_groups.items()
            },
        }

    @Slot(str, str, result=bool)
    def validAbsenceRange(self, first: str, last: str) -> bool:
        start = QDate.fromString(first, Qt.DateFormat.ISODate)
        end = QDate.fromString(last, Qt.DateFormat.ISODate)
        return start.isValid() and end.isValid() and start <= end

    @Slot()
    def loadAbsences(self) -> None:
        if self.absencesAvailable and not self.absencesBusy:
            self._absence_errors.pop("overview", None)
            self._start("absences", self._fetch_absences(self.provider))
        if isinstance(self.provider, AbsenceSummaryProvider) and not self._active("absence-summary"):
            self._start("absence-summary", self._fetch_absence_summary_rules(self.provider))

    @Slot(str, str)
    def loadAbsencesInRange(self, first: str, last: str) -> None:
        if self.absencesAvailable and not self.absencesBusy and self.validAbsenceRange(first, last):
            start = QDate.fromString(first, Qt.DateFormat.ISODate).toPython()
            end = QDate.fromString(last, Qt.DateFormat.ISODate).toPython()
            self._absence_errors.pop("range", None)
            self._absence_groups.pop("range", None)
            self._start("absences", self._fetch_absences(self.provider, (start, end)))

    @Property(bool, notify=demoErrorChanged)
    def demoError(self):
        return self._demo_error

    @Property(bool, notify=accountChanged)
    def hasProvider(self):
        return self.provider is not None

    @Property(bool, notify=accountChanged)
    def demoMode(self):
        return self.provider is self._demo_provider

    @Property(bool, constant=True)
    def loginAvailable(self):
        return self._authenticate is not None

    @Property(str, notify=loginChanged)
    def schoolPortal(self):
        return self._school_portal

    @Property(str, notify=loginChanged)
    def schoolHost(self):
        return portal_host(self._school_portal)

    @Property(str, notify=loginChanged)
    def schoolName(self):
        return school_name(self._school_portal)

    @Property("QVariantList", notify=loginChanged)
    def schoolOptions(self):
        choices = [dict(name=school["name"], url=school["url"], host=portal_host(school["url"]),
                        search=" ".join([school["name"], school["url"], *school.get("aliases", [])]).casefold())
                   for school in SCHOOLS]
        saved = self.savedSchoolPortal
        if saved and all(choice["url"] != saved for choice in choices):
            host = portal_host(saved)
            choices.insert(0, dict(name=host, url=saved, host=host, search=host.casefold()))
        return choices

    @Property(bool, notify=loginChanged)
    def loginBusy(self):
        return self._active("login")

    @Property(str, notify=loginChanged)
    def loginError(self):
        return self.tr(self._login_error) if self._login_error else ""

    @Property(bool, constant=True)
    def vaultAvailable(self):
        return self.loginAvailable and self._vault is not None

    @Property(bool, notify=loginChanged)
    def hasSavedAccount(self):
        return self.vaultAvailable and self._vault.exists

    @Property(str, notify=loginChanged)
    def savedSchoolPortal(self):
        return self._vault.portal if self.vaultAvailable else ""

    @Property(str, notify=loginChanged)
    def savedSchoolName(self):
        return school_name(self.savedSchoolPortal)

    @Property(bool, notify=loginChanged)
    def savedLogin(self):
        return bool(self._school_portal and self._school_portal == self.savedSchoolPortal)

    @Property(bool, notify=loginChanged)
    def offerSavedLogin(self):
        return self._pending_login is not None

    @Property(str, notify=loginChanged)
    def vaultMessage(self):
        return self.tr(self._vault_message) if self._vault_message else ""

    @Property(bool, notify=loginChanged)
    def biometricsAvailable(self):
        return self.savedLogin and self._biometrics is not None and self._biometrics.available

    @Property(bool, notify=loginChanged)
    def onboardingBiometrics(self):
        # A new enrollment uses the native store's only biometric key. Keep an
        # existing enrollment intact until the user explicitly saves an update.
        return (self.offerSavedLogin and not self.savedBiometrics
                and self._biometrics is not None and self._biometrics.available)

    @Property(bool, notify=loginChanged)
    def savedBiometrics(self):
        return self.hasSavedAccount and self._biometrics is not None and self._biometrics.enabled

    @Property(bool, notify=loginChanged)
    def biometricsEnabled(self):
        return self.savedLogin and self.savedBiometrics

    @Property(bool, notify=loginChanged)
    def biometricFallback(self):
        return self._biometric_fallback

    @Property(str, notify=loginChanged)
    def biometricMethod(self):
        if (self.savedLogin or self.offerSavedLogin) and self._biometrics is not None:
            return self._biometrics.method
        return "generic"

    @Property(bool, notify=loginChanged)
    def biometricsBusy(self):
        return "biometrics" in self._tasks

    @Property(str, notify=loginChanged)
    def biometricMessage(self):
        return self.tr(self._biometric_message) if self._biometric_message else ""

    @Property(bool, notify=timetableChanged)
    def timetableBusy(self):
        return self._active("week")

    @Property(str, notify=timetableChanged)
    def timetableError(self):
        return self.tr(self._timetable_error) if self._timetable_error else ""

    @Property(bool, constant=True)
    def updatesAvailable(self):
        return self.updates is not None

    @Property(bool, constant=True)
    def reportingAvailable(self):
        return self.reports is not None

    def _consent(self, key: str) -> bool:
        return self.settings.value(key, False, type=bool)

    @Property(bool, notify=servicesChanged)
    def updateConsent(self):
        return self._consent("services/updates")

    @Property(bool, notify=servicesChanged)
    def reportConsent(self):
        return self.diagnosticMode != "off" if self.performanceAvailable else self._consent("services/diagnostics")

    @Property(str, notify=servicesChanged)
    def diagnosticMode(self):
        if not self.performanceAvailable:
            return "off"
        default = "manual" if self._consent("services/glitchtip") else "off"
        mode = self.settings.value("services/glitchtipMode", default, type=str)
        return mode if mode in {"manual", "automatic"} else "off"

    @Property(bool, constant=True)
    def performanceAvailable(self):
        return isinstance(self.reports, GlitchTipClient)

    @Property(int, notify=servicesChanged)
    def loadMilliseconds(self):
        return self._load_ms if self._load_ms is not None else -1

    @Property(bool, notify=servicesChanged)
    def reportBusy(self):
        return "report" in self._tasks

    @Property(str, notify=servicesChanged)
    def updateStatus(self):
        return self.tr(self._update_status).replace("%1", self._update_detail) if self._update_status else ""

    @Property(str, notify=servicesChanged)
    def reportStatus(self):
        return self.tr(self._report_status) if self._report_status else ""

    @Property(bool, notify=servicesChanged)
    def updateBusy(self):
        return "update" in self._tasks

    @Property(bool, notify=servicesChanged)
    def updateReady(self):
        return self._release is not None

    @Property(bool, notify=servicesChanged)
    def canReport(self):
        return bool(self._latest_error) and "report" not in self._tasks

    @Property(QUrl, constant=True)
    def settingsExportLocation(self):
        documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        directory = Path(documents) if documents and Path(documents).is_dir() else Path.home()
        return QUrl.fromLocalFile(str(directory / "Planstunde-settings.json"))

    @Property(bool, notify=settingsTransferChanged)
    def settingsTransferBusy(self):
        return self._active("settings-transfer")

    @Property(bool, notify=settingsTransferChanged)
    def settingsImportReady(self):
        return self._pending_settings is not None

    @Property(str, notify=settingsTransferChanged)
    def settingsTransferStatus(self):
        return self.tr(self._settings_transfer_status) if self._settings_transfer_status else ""

    @Property(bool, notify=settingsTransferChanged)
    def settingsTransferError(self):
        return self._settings_transfer_error

    def _transfer_feedback(self, message: str, *, error: bool = False) -> None:
        self._settings_transfer_status = message
        self._settings_transfer_error = error
        self.settingsTransferChanged.emit()

    @Slot(QUrl)
    def exportSettings(self, url: QUrl) -> None:
        if not self.settingsTransferBusy and not self.settingsImportReady:
            self._transfer_feedback("")
            self._start("settings-transfer", self._export_settings(url, self._appearance.settings_backup()))

    async def _export_settings(self, url: QUrl, backup: dict) -> None:
        try:
            await asyncio.to_thread(write_settings_backup, url, backup)
        except (OSError, ValueError):
            self._transfer_feedback(
                QT_TRANSLATE_NOOP("AppState", "Datei konnte nicht gespeichert werden. Wähle einen anderen Speicherort."),
                error=True,
            )
        else:
            self._transfer_feedback(QT_TRANSLATE_NOOP("AppState", "Einstellungsdatei gespeichert."))

    @Slot(QUrl)
    def readSettingsImport(self, url: QUrl) -> None:
        if not self.settingsTransferBusy and not self.settingsImportReady:
            self._transfer_feedback("")
            self._start("settings-transfer", self._read_settings_import(url))

    async def _read_settings_import(self, url: QUrl) -> None:
        try:
            self._pending_settings = await asyncio.to_thread(read_settings_backup, url)
        except UnsupportedSettingsVersion:
            self._transfer_feedback(
                QT_TRANSLATE_NOOP("AppState", "Diese Dateiversion wird nicht unterstützt. Prüfe, ob ein App-Update verfügbar ist."),
                error=True,
            )
        except (OSError, ValueError):
            self._transfer_feedback(
                QT_TRANSLATE_NOOP("AppState", "Datei konnte nicht gelesen werden. Wähle eine gültige Planstunde-Einstellungsdatei."),
                error=True,
            )

    @Slot()
    def applySettingsImport(self) -> None:
        backup, self._pending_settings = self._pending_settings, None
        if backup is None:
            return
        try:
            self._appearance.restore_settings(backup)
        except OSError:
            self._transfer_feedback(QT_TRANSLATE_NOOP("AppState", "Importierte Einstellungen konnten nicht gespeichert werden."),
                                    error=True)
        else:
            self.timetableChanged.emit()
            self._transfer_feedback(QT_TRANSLATE_NOOP("AppState", "Einstellungen übernommen."))

    @Slot()
    def discardSettingsImport(self) -> None:
        self._pending_settings = None
        self.settingsTransferChanged.emit()

    def _active(self, key: str) -> bool:
        task = self._tasks.get(key)
        return task is not None and task not in self._retiring

    def _start(self, key: str, coroutine: Coroutine) -> None:
        if self._closing:
            coroutine.close()
            return
        self._cancel(key)
        context = copy_context()
        context.run(network_observer.set, self._network_activity)
        task = asyncio.create_task(coroutine, name=key, context=context)
        self._tasks[key] = task
        changed = {
            "login": self.loginChanged,
            "portal-check": self.loginChanged,
            "biometrics": self.loginChanged,
            "week": self.timetableChanged,
            "absences": self.absencesChanged,
            "absence-summary": self.absencesChanged,
            "schema-report": self.schemaReportChanged,
            "notification-permission": self.notificationsChanged,
            "background-start": self.notificationsChanged,
            "lesson-alerts": self.notificationsChanged,
            "settings-transfer": self.settingsTransferChanged,
        }.get(key, self.servicesChanged)
        changed.emit()

        def finished(done: asyncio.Task) -> None:
            self._retiring.discard(done)
            if self._tasks.get(key) is done:
                del self._tasks[key]
                if not self._closing:
                    changed.emit()

        task.add_done_callback(finished)

    def _cancel(self, key: str) -> None:
        if task := self._tasks.get(key):
            self._retiring.add(task)
            task.cancel()

    def suspend(self) -> None:
        if sys.platform in ("android", "ios"):
            self._mobile_suspended = True
            if not self.backgroundMonitoring:
                self._cancel("lesson-alerts")
        self._cancel("biometrics")
        if self.loginBusy:
            self._cancel("login")
            if not self.offerSavedLogin:
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Die Anmeldung wurde unterbrochen.")
                self.loginChanged.emit()
        if self._pending_login is not None:
            self._finish_sign_in(self._pending_login[0])
        if "update" in self._tasks:
            self._cancel("update")
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Der Updatevorgang wurde unterbrochen.")
        if "report" in self._tasks:
            self._cancel("report")
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Der Versand wurde unterbrochen.")
        self.servicesChanged.emit()

    def resume(self) -> None:
        if self._mobile_suspended:
            self._mobile_suspended = False
            self._watch_for_changes()
        self.loginChanged.emit()

    async def close(self) -> None:
        self._closing = True
        self._pending_login = None
        self._stop_background_monitoring()
        tasks = self._retiring.union(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self._notifier is not None:
            self._notifier.dismiss()
        self.provider = None
        self._absence_groups.clear()
        self._absence_summary_rules = None
        self._absence_notice = None
        self._schema_draft = None
        self._schema_steps = []
        self.settings.sync()

    async def _load_week(self, provider: TimetableProvider, week: date, *, automatic: bool = False) -> None:
        async with self._timetable_request:
            await self._fetch_week(provider, week, automatic)

    async def _fetch_week(self, provider: TimetableProvider, week: date, automatic: bool) -> None:
        mode = self.diagnosticMode
        generation = self._report_generation
        measure = not automatic and not self.demoMode and (
            mode == "manual" or (mode == "automatic" and secrets.randbelow(100) == 0)
        )
        started = time.monotonic() if measure else None
        try:
            lessons = await provider.timetable(week)
        except SessionExpired:
            self._session_expired(provider)
            return
        except StudentAccessUnavailable:
            if not automatic and self.provider is provider and self._week == week:
                self._timetable_error = QT_TRANSLATE_NOOP("AppState", "Für dieses Schulkonto ist kein Schülerstundenplan verfügbar.")
                self.timetableChanged.emit()
            return
        except Exception:
            if not automatic and self.provider is provider and self._week == week:
                if self.demoMode:
                    self._show_demo_error()
                else:
                    if self.performanceAvailable:
                        self._record_error("timetable_load_failed")
                        self.servicesChanged.emit()
                    self._timetable_error = QT_TRANSLATE_NOOP("AppState", "Der Stundenplan konnte nicht geladen werden.")
                    self.timetableChanged.emit()
            return
        if self.provider is not provider:
            return
        if self._week == week:
            if started is not None and generation == self._report_generation:
                duration = round((time.monotonic() - started) * 1000)
                if mode == "manual":
                    self._load_ms = duration if duration <= 3_600_000 else None
                    self.servicesChanged.emit()
                elif duration <= 3_600_000 and not self._active("auto-timing"):
                    self._start("auto-timing", self._send_automatic(self.reports.send_timing, duration))
            self._lessons = sorted(lessons, key=lambda item: item.starts)
            self._timetable_error = ""
            self.timetableChanged.emit()
        if self.notificationsEnabled and self._can_watch(provider):
            await self._notify_of_changes(week, lessons)

    def _session_expired(self, provider: TimetableProvider) -> None:
        if self.provider is provider:
            self._set_provider(None)
            self._login_error = QT_TRANSLATE_NOOP("AppState", "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.")
            self.loginChanged.emit()

    async def _fetch_absences(
        self, provider: AbsenceProvider, dates: tuple[date, date] | None = None, *, automatic: bool = False,
    ) -> None:
        async with self._absence_request:
            if self.provider is not provider or (automatic and not self._can_watch_absences(provider)):
                return
            group = "range" if dates else "overview"
            try:
                if dates:
                    rows = await provider.absences_in_range(*dates)
                else:
                    overview = await provider.absences(datetime.now(SCHOOL_TZ).date())
            except SessionExpired:
                self._session_expired(provider)
                return
            except Exception as exc:
                if self.provider is provider and not automatic:
                    unavailable = isinstance(exc, StudentAccessUnavailable) or (
                        isinstance(exc, RequestRejected) and exc.status in (404, 405)
                    )
                    self._absence_errors[group] = (
                        QT_TRANSLATE_NOOP("AppState", "Für dieses Schulkonto ist keine Fehlzeitenübersicht verfügbar.")
                        if unavailable else QT_TRANSLATE_NOOP("AppState", "Die Fehlzeiten konnten nicht geladen werden.")
                    )
                    self.absencesChanged.emit()
                return
            if self.provider is not provider:
                return
            if dates:
                self._absence_groups["range"] = rows
            else:
                self._absence_groups.update(day=overview.day, week=overview.week, semester=overview.semester)
            self._absence_errors.pop(group, None)
            self.absencesChanged.emit()
            if not dates and self._can_watch_absences(provider):
                await self._notify_of_absence_changes(overview)

    async def _fetch_absence_summary_rules(self, provider: AbsenceSummaryProvider) -> None:
        try:
            rules = await provider.absence_summary_rules()
        except Exception:
            return
        if self.provider is provider:
            self._absence_summary_rules = rules
            self.absencesChanged.emit()

    @Slot(bool)
    def setNotificationsEnabled(self, enabled: bool) -> None:
        self._set_notification_consent("consent/lessonNotifications", enabled)

    @Slot(bool)
    def setAbsenceNotificationsEnabled(self, enabled: bool) -> None:
        self._set_notification_consent("consent/absenceNotifications", enabled)

    def _set_notification_consent(self, key: str, enabled: bool) -> None:
        if not self.notificationsAvailable or self.notificationsBusy or enabled == self._consent(key):
            return
        self._notice_status = ""
        if enabled:
            self._start("notification-permission", self._enable_notifications(key))
        else:
            self.settings.setValue(key, False)
            if not self.notificationsEnabled:
                self._notice_weeks.clear()
                self._notices_seen.clear()
            if not self.absenceNotificationsEnabled:
                self._absence_notice = None
            if not self.anyNotificationsEnabled:
                self._reset_notice_watch()
            self.notificationsChanged.emit()

    async def _enable_notifications(self, key: str) -> None:
        try:
            granted = await self._notifier.authorize()
        except Exception:
            granted = False
        if granted:
            self.settings.setValue(key, True)
            self._cancel("lesson-alerts")
            self._watch_for_changes()
        else:
            self._notice_status = QT_TRANSLATE_NOOP("AppState", "Erlaube Benachrichtigungen in den Systemeinstellungen.")
        self.notificationsChanged.emit()

    def _can_watch(self, provider: TimetableProvider | None) -> bool:
        return (provider is not None and provider is self.provider and not self.demoMode
                and (not self._mobile_suspended or self.backgroundMonitoring)
                and (self.notificationsEnabled
                     or self.absenceNotificationsEnabled and isinstance(provider, AbsenceProvider)))

    def _can_watch_absences(self, provider: TimetableProvider | None) -> bool:
        return self.absenceNotificationsEnabled and isinstance(provider, AbsenceProvider) and self._can_watch(provider)

    @Slot(bool)
    def setBackgroundMonitoring(self, enabled: bool) -> None:
        if not self.backgroundMonitoringAvailable or enabled == self.backgroundMonitoring:
            return
        if not enabled:
            self._stop_background_monitoring()
        elif self._can_watch(self.provider) and not self.backgroundMonitoringBusy:
            self._notice_status = ""
            self._start("background-start", self._start_background_monitoring(self.provider))

    async def _start_background_monitoring(self, provider: TimetableProvider) -> None:
        try:
            started = await self._monitor.start(
                self.tr("Planstunde prüft auf Änderungen"),
                self.tr("Die Überwachung läuft bis zum Ende deiner Schulsitzung."),
                self.tr("Hintergrundprüfung beenden"),
            )
        except Exception:
            started = False
        if started and self.provider is provider and self.anyNotificationsEnabled:
            self._background_monitoring = True
            self._watch_for_changes()
            self._start("background-status", self._monitor_background(provider))
        else:
            self._monitor.stop()
            self._notice_status = QT_TRANSLATE_NOOP("AppState", "Die Überwachung im Hintergrund konnte nicht gestartet werden.")
        self.notificationsChanged.emit()

    async def _monitor_background(self, provider: TimetableProvider) -> None:
        while self.backgroundMonitoring and self._monitor.running():
            await asyncio.sleep(2)
        if self.backgroundMonitoring:
            self._stop_background_monitoring()
            if self._mobile_suspended and self.provider is provider:
                self._set_provider(None)

    def _stop_background_monitoring(self) -> None:
        active = self.backgroundMonitoring or self.backgroundMonitoringBusy
        if not active:
            return
        self._background_monitoring = False
        for key in ("background-start", "background-status"):
            if self._tasks.get(key) is not asyncio.current_task():
                self._cancel(key)
        self._monitor.stop()
        if self._mobile_suspended:
            self._cancel("lesson-alerts")
        self.notificationsChanged.emit()

    @Slot(result=bool)
    def hideForMonitoring(self) -> bool:
        return self.backgroundMonitoring and self._monitor.hide()

    def _watch_for_changes(self) -> None:
        if self._can_watch(self.provider) and not self._active("lesson-alerts"):
            self._start("lesson-alerts", self._poll_school(self.provider))

    def _reset_notice_watch(self) -> None:
        self._stop_background_monitoring()
        self._cancel("lesson-alerts")
        self._notice_weeks.clear()
        self._notices_seen.clear()
        self._absence_notice = None
        if self._notifier is not None:
            self._notifier.dismiss()

    async def _poll_school(self, provider: TimetableProvider) -> None:
        while self._can_watch(provider):
            if self.notificationsEnabled:
                today = datetime.now(SCHOOL_TZ).date()
                monday = today - timedelta(days=today.weekday())
                weeks = (monday, monday + timedelta(days=7)) if today.weekday() == 6 else (monday,)
                for week in weeks:
                    if self.notificationsEnabled and self._can_watch(provider):
                        await self._load_week(provider, week, automatic=True)
            if self._can_watch_absences(provider):
                await self._fetch_absences(provider, automatic=True)
            await asyncio.sleep(POLL_SECONDS)

    async def _notify_of_changes(self, week: date, lessons) -> None:
        now = datetime.now(SCHOOL_TZ)
        monday = now.date() - timedelta(days=now.weekday())
        if week != monday and not (now.weekday() == 6 and week == monday + timedelta(days=7)):
            return
        changes = upcoming_changes(lessons, now)
        previous = self._notice_weeks.get(week)
        self._notice_weeks = {key: value for key, value in self._notice_weeks.items() if key >= monday}
        self._notice_weeks[week] = changes
        self._notices_seen = {key for key in self._notices_seen if key[0][0] >= now.date()}
        if previous is None:
            return
        fresh = {(key, kind) for key, kind in changes.items() if previous.get(key) != kind}
        fresh -= self._notices_seen
        if not fresh:
            return
        self._notices_seen.update(fresh)
        if len(fresh) == 1:
            (day, starts), kind = next(iter(fresh))
            title = (self.tr("Unterricht fällt aus") if kind == "cancelled"
                     else self.tr("Unterricht wurde geändert"))
            day_label = self.appearance.locale.toString(self._qdate(day), "ddd, d. MMM")
            message = f"{day_label} · {starts:%H:%M}"
        else:
            title = self.tr("%1 Änderungen im Stundenplan").replace("%1", str(len(fresh)))
            message = self.tr("Öffne Planstunde für weitere Informationen.")
        await self._show_school_notice(title, message, self.tr("Stundenplanänderungen"))

    async def _notify_of_absence_changes(self, overview: AbsenceOverview) -> None:
        if overview.semester_id is None:
            self._absence_notice = None
            return
        current = {row.id: row for row in overview.semester}
        previous = self._absence_notice
        self._absence_notice = (overview.semester_id, current)
        if previous is None or previous[0] != overview.semester_id:
            return
        before = previous[1]
        added = current.keys() - before.keys()
        removed = before.keys() - current.keys()
        changed = {key for key in before.keys() & current.keys() if before[key] != current[key]}
        count = len(added) + len(removed) + len(changed)
        if count == 0:
            return
        if count > 1:
            title = self.tr("%1 Änderungen bei Fehlzeiten").replace("%1", str(count))
        elif added:
            title = self.tr("Neue Fehlzeit erfasst")
        elif removed:
            title = self.tr("Fehlzeit entfernt")
        else:
            key = next(iter(changed))
            title = (self.tr("Fehlzeit entschuldigt") if before[key].status != 1 and current[key].status == 1
                     else self.tr("Fehlzeit geändert"))
        await self._show_school_notice(
            title, self.tr("Öffne Planstunde für weitere Informationen."), self.tr("Fehlzeitenänderungen"), kind="absences",
        )

    async def _show_school_notice(self, title: str, message: str, channel: str, *, kind: str = "timetable") -> None:
        try:
            sent = await self._notifier.show(title, message, channel, kind=kind)
        except Exception:
            sent = False
        if not sent:
            self._notice_status = QT_TRANSLATE_NOOP("AppState", "Die Systembenachrichtigung konnte nicht angezeigt werden.")
            self.notificationsChanged.emit()
        elif self._notice_status:
            self._notice_status = ""
            self.notificationsChanged.emit()

    async def _load_grades(self) -> None:
        try:
            grades = await self._demo_provider.grades()
        except Exception:
            if self.demoMode:
                self._show_demo_error()
            return
        if not self.demoMode:
            return
        self._grades = sorted(grades, key=lambda item: (item.subject, -item.day.toordinal()))
        self.gradesChanged.emit()

    def _record_error(self, code: str) -> None:
        self._latest_error = code
        if self.diagnosticMode != "automatic":
            return
        now = time.monotonic()
        last = self._auto_error_times.get(code)
        if last is None or now - last >= 60:
            self._auto_error_times[code] = now
            self._start("auto-error-" + code, self._send_automatic(self.reports.send, code))

    async def _send_automatic(self, send, value) -> None:
        try:
            if self.diagnosticMode == "automatic":
                await send(value)
        except Exception:
            # Delivery is best effort. Never report a failure of diagnostics itself.
            pass

    def _show_demo_error(self) -> None:
        self._demo_error = True
        self._record_error("demo_load_failed")
        self.demoErrorChanged.emit()
        self.servicesChanged.emit()

    @Slot()
    def load(self):
        if self.provider is None:
            return
        self._demo_error = False
        self.demoErrorChanged.emit()
        self._request_week()
        if self.demoMode:
            self._start("grades", self._load_grades())

    def _request_week(self):
        if self.provider is not None:
            self._timetable_error = ""
            self._start("week", self._load_week(self.provider, self._week))

    def _set_provider(self, provider: TimetableProvider | None) -> None:
        if self.provider is not provider:
            self._reset_notice_watch()
            self._load_ms = None
            self.servicesChanged.emit()
        for key in ("week", "grades", "absences", "absence-summary", "schema-report"):
            if self._tasks.get(key) is not asyncio.current_task():
                self._cancel(key)
        self.provider = provider
        today = datetime.now(SCHOOL_TZ).date()
        self._week = today - timedelta(days=today.weekday())
        self._selected = today
        self._lessons = ()
        self._grades = ()
        self._absence_groups.clear()
        self._absence_errors.clear()
        self._absence_summary_rules = None
        self._schema_draft = None
        self._schema_steps = []
        self._schema_sent = False
        self._schema_status = ""
        self._schema_error = False
        self._demo_error = False
        self._timetable_error = ""
        self.accountChanged.emit()
        self.timetableChanged.emit()
        self.absencesChanged.emit()
        self.schemaReportChanged.emit()
        self.gradesChanged.emit()
        self.demoErrorChanged.emit()
        self._watch_for_changes()

    @Slot(str, result=str)
    def unlockSecretStatus(self, secret: str):
        return unlock_secret_problem(secret) or ("pin" if is_pin(secret) else "passphrase")

    @Slot(str, result=str)
    def schoolUrlPreview(self, value: str) -> str:
        try:
            return normalize_portal(value)
        except ValueError:
            return ""

    @Property(bool, notify=loginChanged)
    def needsPortalConnection(self):
        return bool(self._prepare_connection and self._school_portal and not self.savedLogin
                    and self.settings.value("school/connectedPortal", "") != self._school_portal)

    @Property(bool, notify=loginChanged)
    def checkingPortal(self):
        return self._active("portal-check")

    @Slot()
    def checkPortal(self):
        if self.needsPortalConnection and not self.checkingPortal and not self.hasProvider:
            self._login_error = ""
            self._start("portal-check", self._check_portal(self._school_portal))

    async def _check_portal(self, portal: str) -> None:
        transport = DirectTransport(portal)
        for attempt in range(2):
            try:
                await transport.check_connection(portal)
            except Exception:
                if self._school_portal != portal:
                    return
                if attempt == 0:
                    # iOS can reject the first connection while the permission sheet is open.
                    await asyncio.sleep(1)
                    continue
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Schulportal nicht erreichbar. Prüfe deine Verbindung. Falls du den lokalen Netzwerkzugriff abgelehnt hast, kannst du ihn in den iPhone-Einstellungen für Planstunde erlauben.")
            else:
                if self._school_portal == portal:
                    self.settings.setValue("school/connectedPortal", portal)
            return

    @Slot(str, result=bool)
    def selectSchool(self, value: str) -> bool:
        if self.hasProvider or self.offerSavedLogin or self.loginBusy or self.biometricsBusy:
            return False
        portal = self.schoolUrlPreview(value)
        if not portal:
            return False
        self._cancel("portal-check")
        self._school_portal = portal
        self.settings.setValue("school/portal", portal)
        self._login_error = ""
        self._vault_message = ""
        self._biometric_fallback = False
        self.loginChanged.emit()
        return True

    @Slot(str, str)
    def signIn(self, username: str, password: str):
        username = username.strip()
        if (self.loginAvailable and self._school_portal and not self.needsPortalConnection and not self.hasProvider and not self.offerSavedLogin
                and not self.loginBusy and not self.biometricsBusy and username and password):
            self._login_error = ""
            self._biometric_fallback = False
            self._vault_message = ""
            self._start("login", self._sign_in(self._school_portal, username, password))

    @Slot()
    def skipSavedLogin(self):
        if self._pending_login is not None and not self.loginBusy:
            self._finish_sign_in(self._pending_login[0])

    @Slot(str, bool)
    def saveLogin(self, secret: str, biometric: bool):
        if self._pending_login is None or self.loginBusy or self.biometricsBusy:
            return
        self._vault_message = ""
        if unlock_secret_problem(secret):
            self._vault_message = QT_TRANSLATE_NOOP("AppState", "Wähle eine gültige 8-stellige PIN oder eine Passphrase mit mindestens 15 Zeichen.")
            self.loginChanged.emit()
            return
        if biometric and not self.onboardingBiometrics:
            self._vault_message = QT_TRANSLATE_NOOP("AppState", "Biometrisches Entsperren ist gerade nicht verfügbar.")
            self.loginChanged.emit()
            return
        self._start("login", self._save_login(secret, biometric))

    async def _save_login(self, secret: str, biometric: bool) -> None:
        provider, username, password = self._pending_login
        portal = self._school_portal
        try:
            if biometric:
                encrypted, key = await asyncio.to_thread(
                    self._vault.encrypt_for_biometrics, username, password, secret, portal=portal,
                )
                del username, password, secret
                await self._biometrics.enable(key, self._biometric_prompt(enrolling=True))
                del key
            else:
                encrypted = await asyncio.to_thread(self._vault.encrypt, username, password, secret, portal=portal)
                del username, password, secret
                if self.savedBiometrics:
                    self._biometrics.remove()
            try:
                self._vault.save(encrypted)
            except OSError:
                if biometric:
                    self._biometrics.remove()
                raise
        except BiometricError as exc:
            self._vault_message = self._biometric_problem(exc)
        except Exception:
            self._vault_message = QT_TRANSLATE_NOOP("AppState", "Der Zugang konnte nicht gespeichert werden. Versuche es erneut oder fahre ohne Speichern fort.")
        else:
            self._finish_sign_in(provider)
            return
        self.loginChanged.emit()

    def _finish_sign_in(self, provider: TimetableProvider) -> None:
        self._pending_login = None
        self._biometric_fallback = False
        self._vault_message = ""
        self._set_provider(provider)
        self.load()
        self.loginChanged.emit()

    @Slot(str)
    def unlockLogin(self, secret: str):
        if (self.savedLogin and not self.hasProvider and not self.offerSavedLogin
                and not self.loginBusy and not self.biometricsBusy and secret):
            self._login_error = ""
            self._vault_message = ""
            self._start("login", self._unlock_login(self._school_portal, secret))

    async def _unlock_login(self, portal: str, secret: str) -> None:
        try:
            username, password = await asyncio.to_thread(self._vault.unlock, secret, portal=portal)
        except VaultUnlockError:
            self._login_error = QT_TRANSLATE_NOOP("AppState", "Der Tresor konnte nicht entsperrt werden. Prüfe deine PIN oder Passphrase oder melde dich mit dem Schulpasswort an.")
        except Exception:
            self._login_error = QT_TRANSLATE_NOOP("AppState", "Der gespeicherte Zugang konnte nicht gelesen werden.")
        else:
            del secret
            await self._sign_in(portal, username, password, unlocked=True)
            return
        self.loginChanged.emit()

    def _biometric_prompt(self, enrolling: bool) -> Prompt:
        return Prompt(
            "Planstunde",
            self.tr("Biometrisches Entsperren für deinen Tresor einrichten") if enrolling
            else self.tr("Deinen gespeicherten Schulzugang entsperren"),
            self.tr("Abbrechen"),
        )

    @staticmethod
    def _biometric_problem(error: BiometricError) -> str:
        if error.result == Result.CANCELLED:
            return QT_TRANSLATE_NOOP("AppState", "Einrichtung abgebrochen.")
        return QT_TRANSLATE_NOOP("AppState", "Biometrisches Entsperren ist gerade nicht verfügbar.")

    @Slot(str)
    def enableBiometrics(self, secret: str):
        if (not secret or self.offerSavedLogin or self.loginBusy or self.biometricsBusy
                or self.biometricsEnabled or not self.biometricsAvailable):
            return
        self._biometric_message = ""
        self._vault_message = ""
        self._start("biometrics", self._enable_biometrics(secret))

    async def _enable_biometrics(self, secret: str) -> None:
        try:
            key = await asyncio.to_thread(self._vault.biometric_key, secret, portal=self._school_portal)
            del secret
            await self._biometrics.enable(key, self._biometric_prompt(enrolling=True))
        except VaultUnlockError:
            self._biometric_message = QT_TRANSLATE_NOOP("AppState", "Prüfe deine Tresor-PIN oder Passphrase.")
        except BiometricError as exc:
            self._biometric_message = self._biometric_problem(exc)
        except Exception:
            self._biometric_message = QT_TRANSLATE_NOOP("AppState", "Biometrisches Entsperren konnte nicht eingerichtet werden.")

    @Slot()
    def disableBiometrics(self):
        if not self.biometricsEnabled or self.offerSavedLogin or self.loginBusy or self.biometricsBusy:
            return
        self._biometric_message = ""
        self._vault_message = ""
        try:
            self._biometrics.remove()
        except OSError:
            self._biometric_message = QT_TRANSLATE_NOOP("AppState", "Biometrisches Entsperren konnte nicht deaktiviert werden.")
        self.loginChanged.emit()

    @Slot()
    def unlockBiometrically(self):
        if self.hasProvider or self.offerSavedLogin or self.loginBusy or self.biometricsBusy or not self.biometricsEnabled:
            return
        self._login_error = ""
        self._biometric_fallback = False
        self._vault_message = ""
        self._start("login", self._unlock_biometrically(self._school_portal))

    async def _unlock_biometrically(self, portal: str) -> None:
        try:
            key = await self._biometrics.unlock(self._biometric_prompt(enrolling=False))
            username, password = await asyncio.to_thread(self._vault.unlock_with_biometrics, key, portal=portal)
            del key
        except Exception as exc:
            self._biometric_fallback = True
            if isinstance(exc, BiometricError) and exc.result == Result.CANCELLED:
                return
            if isinstance(exc, VaultUnlockError) or (isinstance(exc, BiometricError) and exc.result == Result.INVALIDATED):
                try:
                    self._biometrics.remove()
                except OSError:
                    pass
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Entsperre den Tresor mit PIN oder Passphrase. Danach kannst du die Biometrie erneut einrichten.")
            else:
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Biometrisches Entsperren ist gerade nicht verfügbar. Verwende deine PIN oder Passphrase.")
        else:
            await self._sign_in(portal, username, password, unlocked=True)
        self.loginChanged.emit()

    @Slot()
    def forgetLogin(self):
        if not self.vaultAvailable or self.offerSavedLogin or self.loginBusy or self.biometricsBusy:
            return
        try:
            if self._biometrics is not None and self._biometrics.enabled:
                self._biometrics.remove()
            self._vault.remove()
        except OSError:
            self._vault_message = QT_TRANSLATE_NOOP("AppState", "Der gespeicherte Zugang konnte nicht gelöscht werden.")
        else:
            self._vault_message = QT_TRANSLATE_NOOP("AppState", "Der gespeicherte Zugang wurde gelöscht.")
            self._login_error = ""
            self._biometric_message = ""
        self.loginChanged.emit()

    async def _sign_in(self, portal: str, username: str, password: str, *, unlocked: bool = False) -> None:
        try:
            provider = await self._authenticate(portal, username, password)
        except (AuthenticationRejected, SessionExpired):
            self._login_error = (
                QT_TRANSLATE_NOOP("AppState", "Das Schulportal hat den gespeicherten Zugang abgelehnt. Melde dich mit deinem aktuellen Schulpasswort an.")
                if unlocked else
                QT_TRANSLATE_NOOP("AppState", "Anmeldung abgelehnt. Prüfe deine Zugangsdaten oder nutze das Schulportal.")
            )
        except StudentAccessUnavailable:
            self._login_error = QT_TRANSLATE_NOOP("AppState", "Für dieses Schulkonto ist kein Schülerstundenplan verfügbar.")
        except RequestRejected as exc:
            if exc.status == 429:
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Zu viele Anfragen. Bitte versuche es später erneut.")
            else:
                self._login_error = QT_TRANSLATE_NOOP("AppState", "Die Anmeldung ist im Schulportal möglich.")
        except Exception:
            self._login_error = QT_TRANSLATE_NOOP("AppState", "Die Anmeldung konnte nicht abgeschlossen werden.")
        else:
            if self._school_portal != portal:
                return
            if self.vaultAvailable and not unlocked:
                self._pending_login = (provider, username, password)
            else:
                self._finish_sign_in(provider)
                return
        self.loginChanged.emit()

    @Slot()
    def signOut(self):
        if self.loginAvailable and not self.biometricsBusy:
            self._cancel("login")
            self._pending_login = None
            self._login_error = ""
            self._biometric_fallback = False
            self._vault_message = ""
            self._set_provider(None)
            self.loginChanged.emit()

    @Slot(int)
    def chooseDay(self, index):
        if 0 <= index < 7:
            self._selected = self._week + timedelta(days=index)
            self.timetableChanged.emit()

    @Slot(int)
    def moveWeek(self, direction):
        if self.provider is not None and direction in (-1, 1):
            offset = timedelta(weeks=direction)
            self._week += offset
            self._selected += offset
            self._lessons = ()
            self.timetableChanged.emit()
            self._request_week()

    @Slot(bool)
    def setUpdateConsent(self, enabled):
        if self.updates is None:
            return
        self.settings.setValue("services/updates", enabled)
        if enabled:
            self.checkUpdates()
        else:
            self._cancel("update")
            self._release = None
            self._update_status = ""
        self.servicesChanged.emit()

    @Slot(bool)
    def setReportConsent(self, enabled):
        if self.reports is None:
            return
        if self.performanceAvailable:
            self.setDiagnosticMode("manual" if enabled else "off")
            return
        self.settings.setValue("services/diagnostics", enabled)
        if not enabled:
            self._load_ms = None
            self._cancel("report")
            self._report_status = ""
        self.servicesChanged.emit()

    @Slot(str)
    def setDiagnosticMode(self, mode):
        if not self.performanceAvailable or mode not in {"off", "manual", "automatic"} or mode == self.diagnosticMode:
            return
        self.settings.setValue("services/glitchtipMode", mode)
        # Older builds only understand manual consent. Revocation must reach them too.
        self.settings.setValue("services/glitchtip", mode == "manual")
        self._report_generation += 1
        self._load_ms = None
        self._report_status = ""
        self._auto_error_times.clear()
        for key in list(self._tasks):
            if key == "report" or key.startswith("auto-"):
                self._cancel(key)
        self.servicesChanged.emit()

    @Slot()
    def checkUpdates(self):
        if self.updates and self.updateConsent and "update" not in self._tasks:
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Suche nach Updates …")
            self._release = None
            self._start("update", self._check_updates())
            self.servicesChanged.emit()

    async def _check_updates(self) -> None:
        try:
            channel = getattr(self.updates, "channel", None)
            newest_key = f"updates/{channel}/newest" if channel else "updates/newest"
            newest = self.settings.value(newest_key, __version__, type=str)
            if version_key(newest) < version_key(__version__):
                newest = __version__
            release = await self.updates.check(__version__, newest)
            if not self.updateConsent:
                return
            self._release = release
            if release:
                self.settings.setValue(newest_key, release.version)
                self._update_status = QT_TRANSLATE_NOOP("AppState", "Version %1 ist verfügbar.")
                self._update_detail = release.version
            else:
                self._update_status = QT_TRANSLATE_NOOP("AppState", "Die App ist auf dem aktuellen Stand.")
        except Exception:
            self._record_error("update_check_failed")
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Die Updateprüfung ist fehlgeschlagen.")
        self.servicesChanged.emit()

    @Slot()
    def downloadUpdate(self):
        if self._release and self.updateConsent and "update" not in self._tasks:
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Paket wird heruntergeladen und geprüft …")
            self._start("update", self._download_update())
            self.servicesChanged.emit()

    async def _download_update(self) -> None:
        try:
            directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            if not directory:
                raise OSError("No download directory available")
            destination = Path(directory)
            destination.mkdir(parents=True, exist_ok=True)
            package = await self.updates.download(self._release, destination)
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Geprüftes Paket in Downloads gespeichert: %1")
            self._update_detail = package.name
            self._release = None
        except Exception:
            self._record_error("update_download_failed")
            self._update_status = QT_TRANSLATE_NOOP("AppState", "Das Updatepaket konnte nicht gespeichert oder geprüft werden.")
        self.servicesChanged.emit()

    @Slot()
    def sendTiming(self):
        if self.diagnosticMode == "manual" and self._load_ms is not None and not self.reportBusy:
            self._start("report", self._send_timing(self._load_ms))

    async def _send_timing(self, duration: int) -> None:
        try:
            await self.reports.send_timing(duration)
            if self._load_ms == duration:
                self._load_ms = None
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Ladezeit gesendet.")
        except Exception:
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Ladezeit konnte nicht gesendet werden.")
        self.servicesChanged.emit()

    @Slot()
    def sendReport(self):
        if self.reports and self.reportConsent and self.diagnosticMode != "automatic" and self.canReport:
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Fehlercode wird gesendet …")
            self._start("report", self._send_report(self._latest_error))
            self.servicesChanged.emit()

    async def _send_report(self, error_code: str) -> None:
        try:
            await self.reports.send(error_code)
            if self._latest_error == error_code:
                self._latest_error = ""
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Fehlercode gesendet.")
        except Exception:
            self._report_status = QT_TRANSLATE_NOOP("AppState", "Der Fehlercode konnte nicht gesendet werden.")
        self.servicesChanged.emit()


async def run_gui(app: QGuiApplication, state: AppState) -> int:
    closed = asyncio.Event()
    app.lastWindowClosed.connect(closed.set)
    engine = QQmlApplicationEngine()
    engine.quit.connect(closed.set)

    def apply_language():
        # Qt unloads the active translator for the source language when given an empty string.
        engine.setUiLanguage("" if state.appearance.language == "de" else state.appearance.language)

    apply_language()
    engine.setInitialProperties({"backend": state})
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("qml") / "Main.qml")))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    android = sys.platform == "android"
    mobile = android or sys.platform == "ios"
    restore_android_window = False
    startup_unlock_pending = state.biometricsEnabled and not state.hasProvider

    def refresh_system_font():
        window.setProperty("systemFont", app.font())

    app.fontChanged.connect(refresh_system_font)
    app.fontDatabaseChanged.connect(refresh_system_font)

    def background_changed():
        if not state.backgroundMonitoring and not window.isVisible():
            closed.set()

    desktop_monitor = isinstance(state._monitor, DesktopMonitor)
    if desktop_monitor:
        state._monitor.bind(window, lambda: state.setBackgroundMonitoring(False))
        state.notificationsChanged.connect(background_changed)

    def language_changed():
        apply_language()
        state.timetableChanged.emit()
        state.absencesChanged.emit()
        state.schemaReportChanged.emit()
        state.gradesChanged.emit()
        state.loginChanged.emit()
        state.servicesChanged.emit()
        state.notificationsChanged.emit()
        state.settingsTransferChanged.emit()

    def unlock_at_startup(application_state):
        nonlocal startup_unlock_pending
        if (startup_unlock_pending and application_state == Qt.ApplicationState.ApplicationActive
                and window.isVisible()):
            startup_unlock_pending = False
            if window.property("page") == 0:
                state.unlockBiometrically()

    def application_state_changed(application_state):
        nonlocal restore_android_window
        if (application_state == Qt.ApplicationState.ApplicationSuspended
                or mobile and application_state == Qt.ApplicationState.ApplicationHidden):
            if android and window.isVisible():
                # The foreground service keeps Qt running while Android removes
                # its drawing surface. Release the native window and keep its QML state.
                restore_android_window = True
                window.destroy()
            state.suspend()
        elif application_state == Qt.ApplicationState.ApplicationActive:
            refresh_system_font()
            state.resume()
            if restore_android_window:
                restore_android_window = False
                window.show()
                window.requestUpdate()
            unlock_at_startup(application_state)

    app.applicationStateChanged.connect(application_state_changed)
    state.appearance.languageChanged.connect(language_changed)
    state.load()
    unlock_at_startup(app.applicationState())
    state.checkUpdates()
    try:
        await closed.wait()
    finally:
        if desktop_monitor:
            state.notificationsChanged.disconnect(background_changed)
        app.fontChanged.disconnect(refresh_system_font)
        app.fontDatabaseChanged.disconnect(refresh_system_font)
        app.applicationStateChanged.disconnect(application_state_changed)
        state.appearance.languageChanged.disconnect(language_changed)
        app.lastWindowClosed.disconnect(closed.set)
        await state.close()
    return 0


def application_storage(app: QGuiApplication) -> tuple[QSettings, Path | None]:
    desktop = sys.platform not in ("android", "ios")
    legacy_directory = ""
    if desktop:
        app.setOrganizationName("UnofficialAll4Schools")
        app.setOrganizationDomain("")
        app.setApplicationName("Schulplan")
        legacy_directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)

    app.setOrganizationName(ORGANIZATION_NAME)
    app.setOrganizationDomain(APP_DOMAIN)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(BUNDLE_ID)

    settings = QSettings()
    if desktop and not settings.value("migration/schulplanSettings", False, type=bool):
        legacy = QSettings("UnofficialAll4Schools", "Schulplan")
        legacy.setFallbacksEnabled(False)
        for key in legacy.allKeys():
            if not settings.contains(key):
                settings.setValue(key, legacy.value(key))
        settings.setValue("migration/schulplanSettings", True)

    local_directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    directory = Path(local_directory) if local_directory else None
    if sys.platform == "android":
        # The Qt Android bootstrap provides Context.getFilesDir() in ANDROID_PRIVATE.
        files = os.environ.get("ANDROID_PRIVATE")
        directory = Path(files).parent / "no_backup" if files else None
    vault_file = Path("credentials") / "school-account.vault"
    vault_path = directory / vault_file if directory is not None else None
    if legacy_directory and (vault_path is None or not vault_path.exists()):
        legacy_vault = Path(legacy_directory) / vault_file
        if legacy_vault.is_file():
            # Keep the existing encrypted file as the sole copy of the account.
            vault_path = legacy_vault
    return settings, vault_path


def main() -> int:
    if sys.platform == "android":
        os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    if sys.platform not in ("android", "ios"):
        from PySide6.QtWidgets import QApplication

        app = QApplication(sys.argv)
    else:
        app = QGuiApplication(sys.argv)
    settings, vault_path = application_storage(app)
    app.setQuitOnLastWindowClosed(False)
    updates, reports, schema_reports = release_services()
    vault = CredentialVault(vault_path) if vault_path is not None else None
    biometrics = platform_biometrics(vault.path) if vault is not None else None
    notifier = platform_notifier(app)
    state = AppState(DemoProvider(), settings, updates, reports, authenticate=PortalTimetable.sign_in,
                     vault=vault, biometrics=biometrics, notifier=notifier, monitor=platform_monitor(app, notifier),
                     schema_reports=schema_reports)
    return asyncio.run(run_gui(app, state), loop_factory=lambda: QAsyncioEventLoop(app))
