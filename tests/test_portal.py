import asyncio
from datetime import date, time
import json
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QSettings
import pytest

from all4schools import portal
from all4schools.app import AppState
from all4schools.portal import (
    AuthenticationRejected,
    PortalDataError,
    PortalTimetable,
    SessionExpired,
    StudentAccessUnavailable,
)
from all4schools.schools import LEGACY_PORTAL
from all4schools.schema_reports import ABSENCES_ROUTE, SCHEDULE_ROUTE, STUDENT_SCOPE_ROUTE, valid_report
from all4schools.student import DemoProvider, Lesson
from all4schools.transport import RequestRejected

WEEK = date(2026, 7, 6)
TOKEN = "synthetic.test.token"
SCHEDULE = {
    "lessons": [
        {"Id": 1, "start": "2026-07-06T06:00:00Z", "end": "2026-07-06T06:45:00Z",
         "SubjectName": "Mathematik", "TeacherName": "Testperson", "RoomName": "A1"},
        {"Id": 2, "start": "2026-07-07T07:00:00", "end": "2026-07-07T07:45:00",
         "SubjectCode": "PHY", "RoomName": None},
    ],
    "cancellation": [
        {"Id": 1, "start": "2026-07-06T06:00:00Z", "end": "2026-07-06T06:45:00Z",
         "SubjectName": "Mathematik", "TeacherName": "Testperson", "RoomName": "A1", "Comment": "Fällt aus"},
        {"Id": 3, "Comment": "(HIDDEN)"},
    ],
}


TEST_PORTAL = "https://second-school.example.test/"


class PortalTransport:
    def __init__(self):
        self.calls = []
        self.token = TOKEN
        self.filter_response = {
            "userType": 1, "students": [{"id": 70}],
            "semesterFrom": "2026-03-01", "semesterTo": "2026-08-01",
        }
        self.failure = None
        self.schedule = SCHEDULE
        self.semesters = [{"id": 10, "to": "2026-08-01"}]
        self.absences = {"absencesDay": [], "absencesWeek": [], "absencesSemester": []}
        self.absence_range = []
        self.dashboard = {"widgets": "[]"}
        self.school_year = {"schoolyearFrom": "2025-08-01", "schoolyearTo": "2026-07-31"}
        self.exam_scope = self.school_year | {"subjectIds": [20]}
        self.final_grades = []

    async def request_bytes(self, method, url, *, limit, payload=None, bearer=None):
        parsed = urlsplit(url)
        assert parsed.hostname == urlsplit(TEST_PORTAL).hostname
        assert parsed.path.startswith("/api//")
        path = parsed.path.rsplit("/", 1)[-1]
        self.calls.append((method, path, parse_qs(parsed.query), payload, bearer))
        if path == "JwtAuth":
            assert bearer is None
            if self.failure:
                raise self.failure
            return self.token.encode()
        assert bearer == TOKEN
        responses = {
            "GetSchoolsAndSettingsForCurrentUser": [{"id": 5}, {"id": 8}],
            "GetUserInfo": {"favouriteSchoolId": 8},
            "GetAll": self.semesters,
            "GetScheduleFilterData": self.filter_response,
            "GetScheduleCached": self.schedule,
            "getAbsencesList": self.absences,
            "getAbsencesTimes": self.absence_range,
            "GetDashboardConfiguration": self.dashboard,
            "getCurrentSchoolYear": self.school_year,
            "getSubjectIdsForQpExam": self.exam_scope,
            "GetSubjectsFinalGrade": self.final_grades,
        }
        response = responses[path]
        if isinstance(response, Exception):
            raise response
        return json.dumps(response).encode()


@pytest.fixture
def transport(monkeypatch):
    fake = PortalTransport()

    def for_portal(origin):
        assert origin == TEST_PORTAL
        return fake

    monkeypatch.setattr(portal, "DirectTransport", for_portal)
    return fake


async def test_sign_in_and_load_only_the_returned_student(transport):
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password ")
    assert transport.calls[0] == (
        "POST", "JwtAuth", {}, {"Username": "demo-account", "Password": "demo-password ", "Pin": None}, None
    )
    assert transport.calls[3][2] == {"schoolId": ["8"]}
    assert await backend.timetable(date(2027, 1, 4)) == ()
    assert await backend.timetable(date(2026, 1, 12)) == ()
    assert transport.calls[-1][1] == "GetScheduleFilterData"
    timetable = await backend.timetable(WEEK)
    assert timetable == (
        Lesson(WEEK, time(8), time(8, 45), "Mathematik", "A1", "Fällt aus", "Testperson", True),
        Lesson(date(2026, 7, 7), time(7), time(7, 45), "PHY", ""),
    )
    assert transport.calls[-2][2] == {"semesterId": ["10"]}
    assert transport.calls[-1] == (
        "POST", "GetScheduleCached", {},
        {"schoolId": 8, "studentId": 70, "from": "2026-07-05T22:00:00.000Z",
         "to": "2026-07-12T22:00:00.000Z", "getShortNames": False, "getAbsences": False},
        TOKEN,
    )
    await backend.timetable(date(2026, 7, 13))
    assert sum(call[1] == "GetScheduleFilterData" for call in transport.calls) == 1


async def test_absence_overview_and_range_are_scoped_to_the_signed_in_student(transport):
    transport.semesters = [{"id": 10, "to": "2099-12-31"}]
    transport.filter_response["semesterTo"] = "2099-12-31"
    record = {"id": 9, "lessonStart": "2026-07-06T06:00:00Z", "lessonEnd": "2026-07-06T06:45:00Z",
              "subjectName": "Mathematik", "status": 1, "delayInMinutes": 8, "comment": "Stay private"}
    transport.absences = {"absencesDay": [record], "absencesWeek": [record], "absencesSemester": [record]}
    transport.absence_range = [record, record]
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    overview = await backend.absences(WEEK)
    assert overview.semester_id == 10 and overview.day == overview.week == overview.semester
    row, = overview.semester
    assert row.starts.time() == time(8) and row.status == 1 and row.delay == 8
    assert not hasattr(row, "comment")
    assert transport.calls[-1] == (
        "GET", "getAbsencesList", {"day": [WEEK.isoformat()], "schoolId": ["8"],
                                  "certIncluded": ["true"], "delayIncluded": ["true"]}, None, TOKEN
    )
    assert await backend.absences_in_range(WEEK, WEEK) == overview.day
    assert transport.calls[-1] == (
        "GET", "getAbsencesTimes", {"from": [WEEK.isoformat()], "to": [WEEK.isoformat()], "schoolId": ["8"],
                                   "certIncluded": ["true"], "delayIncluded": ["true"]}, None, TOKEN
    )


async def test_incomplete_absence_snapshot_is_an_error(transport):
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    transport.absences.pop("absencesSemester")
    with pytest.raises(PortalDataError):
        await backend.absences(WEEK)


@pytest.mark.parametrize("view", ["summary", "list"])
async def test_absence_day_summary_follows_the_dashboard_rules(transport, view):
    transport.dashboard = {"widgets": json.dumps([{"widgets": [{
        "id": "absenceStudent", "view": {"value": view}, "lessonsPerDay": "2",
        "openStatus": {"value": "unexcused"}, "qpExamId": {"value": "42"},
    }]}])}
    record = {"lessonStart": "2026-07-06T08:00:00", "lessonEnd": "2026-07-06T08:45:00",
              "type": 0, "subjectId": 20, "status": 0}
    transport.absences["absencesSemester"] = [
        record | {"id": 1}, record | {"id": 2, "status": 2}, record | {"id": 3, "status": 1},
        record | {"id": 4, "type": 1, "delayInMinutes": 8}, record | {"id": 5, "subjectId": 21},
    ]
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    overview = await backend.absences(WEEK)
    rules = await backend.absence_summary_rules()
    assert rules.school_year == (date(2025, 8, 1), date(2026, 7, 31))
    assert rules.totals(overview.semester) == {"-1": (1, 1), "0": (0, 1), "1": (0, 1), "2": (1, 0)}
    assert len(overview.semester) == 5
    assert transport.calls[-2:] == [
        ("GET", "GetDashboardConfiguration", {"schoolId": ["8"], "configId": ["null"]}, None, TOKEN),
        ("GET", "getSubjectIdsForQpExam", {"schoolId": ["8"], "id": ["42"]}, None, TOKEN),
    ]


async def test_absence_day_summary_requires_a_school_rule_but_can_work_without_school_year_dates(transport):
    transport.dashboard = {"widgets": [{"widgets": [{
        "id": "absenceStudent", "view": {"value": "summary"}, "lessonsPerDay": "0",
    }]}]}
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    assert await backend.absence_summary_rules() is None
    transport.dashboard["widgets"][0]["widgets"][0]["lessonsPerDay"] = "4"
    transport.school_year = RequestRejected(404)
    rules = await backend.absence_summary_rules()
    assert rules.lessons_per_day == 4 and rules.school_year is None
    assert transport.calls[-1] == ("GET", "getCurrentSchoolYear", {"schoolId": ["8"]}, None, TOKEN)


async def test_schema_report_only_queries_the_configured_student_widget(transport):
    transport.semesters = [{"id": 10, "to": "2099-12-31"}]
    transport.filter_response.update(semesterFrom="2000-01-01", semesterTo="2099-12-31")
    transport.final_grades = [
        {"subjectName": "Synthetic subject", "finalGrade": 2.5, "gradeHidden": False,
         "sensitive name as a key": "test"},
        {"finalGrade": None, "finalGradeRounded": "test"},
    ]
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    with pytest.raises(StudentAccessUnavailable):
        await backend.collect_schema("final-grades")
    assert not any(call[1] == "GetSubjectsFinalGrade" for call in transport.calls)
    transport.dashboard = {"widgets": json.dumps([{"widgets": [{"id": "gradeStudent"}]}])}
    assert await backend.collect_schema("final-grades") == {
        "finalGrade": ["null", "number"], "finalGradeRounded": ["string"],
        "gradeHidden": ["boolean"], "subjectName": ["string"],
    }
    assert transport.calls[-1] == ("GET", "GetSubjectsFinalGrade", {"schoolId": ["8"]}, None, TOKEN)


async def test_schema_lab_projects_the_current_schedule_and_absences(transport):
    transport.semesters = [{"id": 10, "to": "2099-12-31"}]
    transport.filter_response.update(semesterFrom="2000-01-01", semesterTo="2099-12-31")
    transport.absences["absencesSemester"] = [{"subjectName": "Private class", "delayInMinutes": None,
                                              "student identity as a key": 2}]
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    activity = []

    def progress(*args):
        activity.append(args)

    schedule = await backend.collect_schema("timetable", progress)
    assert schedule["lessons[].SubjectName"] == ["string"] and schedule["cancellation"] == ["array"]
    assert transport.calls[-1][0:2] == ("POST", "GetScheduleCached")
    assert transport.calls[-1][3]["studentId"] == 70
    assert activity == [(STUDENT_SCOPE_ROUTE, "running", None), (STUDENT_SCOPE_ROUTE, "received", None),
                        (SCHEDULE_ROUTE, "running", None), (SCHEDULE_ROUTE, "received", None)]
    activity.clear()
    absences = await backend.collect_schema("absences", progress)
    assert absences == {"absencesDay": ["array"], "absencesWeek": ["array"], "absencesSemester": ["array"],
                        "absencesSemester[].subjectName": ["string"], "absencesSemester[].delayInMinutes": ["null"]}
    assert valid_report({"version": 1, "endpoint": "absences", "fields": absences}, local=True)
    assert transport.calls[-1][0:2] == ("GET", "getAbsencesList")
    assert activity == [(STUDENT_SCOPE_ROUTE, "cached", None), (ABSENCES_ROUTE, "running", None),
                        (ABSENCES_ROUTE, "received", None)]
    activity.clear()
    transport.absences = RequestRejected(503)
    with pytest.raises(RequestRejected):
        await backend.collect_schema("absences", progress)
    assert activity[-1] == (ABSENCES_ROUTE, "failed", 503)


@pytest.mark.parametrize("filter_response", [
    {"userType": 2, "students": [{"id": 70}]},
    {"userType": 1, "students": [{"id": 70}, {"id": 71}]},
    {"userType": 1, "students": []},
    RequestRejected(403),
])
async def test_unavailable_student_access_stops_before_timetable(transport, filter_response):
    transport.filter_response = filter_response
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    with pytest.raises(StudentAccessUnavailable):
        await backend.timetable(WEEK)
    assert all(call[1] != "GetScheduleCached" for call in transport.calls)


async def test_rejected_credentials_have_no_retry_or_context_requests(transport):
    transport.failure = RequestRejected(401)
    with pytest.raises(AuthenticationRejected):
        await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    assert len(transport.calls) == 1


async def test_json_wrapped_token_and_session_expiry(transport):
    transport.token = json.dumps(TOKEN)
    transport.schedule = RequestRejected(401)
    backend = await PortalTimetable.sign_in(TEST_PORTAL, "demo-account", "demo-password")
    with pytest.raises(SessionExpired):
        await backend.timetable(WEEK)


def test_unexpected_timetable_shape_is_an_error():
    with pytest.raises(PortalDataError):
        portal.decode_lessons({"lessons": None}, WEEK, date(2026, 7, 13))


async def test_app_clears_live_data_when_the_session_expires(tmp_path):
    class LiveTimetable:
        expired = False

        async def timetable(self, week):
            if self.expired:
                raise SessionExpired
            return (Lesson(week, time(8), time(9), "Testunterricht", "A1"),)

    live = LiveTimetable()

    async def sign_in(origin, username, password):
        assert origin == LEGACY_PORTAL
        assert (username, password) == ("demo-account", "demo-password ")
        return live

    settings = QSettings(str(tmp_path / "state.ini"), QSettings.Format.IniFormat)
    state = AppState(DemoProvider(), settings, authenticate=sign_in)
    assert state.selectSchool(LEGACY_PORTAL)
    state.load()
    assert not state.hasProvider
    state.signIn(" demo-account ", "demo-password ")
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert state.hasProvider and not state.demoMode
    state.chooseDay(0)
    assert state.lessons[0]["subject"] == "Testunterricht"
    assert state.grades == []

    live.expired = True
    state.load()
    await asyncio.sleep(0)
    assert not state.hasProvider
    assert state.lessons == []
    assert "abgelaufen" in state.loginError
    assert settings.allKeys() == ["school/portal"]
    await state.close()


def test_timetable_change_flags_and_cancellation_precedence():
    base = {"start": "2026-07-06T06:00:00Z", "end": "2026-07-06T06:45:00Z", "RoomName": "A1"}
    data = {
        "lessons": [
            {**base, "SubjectName": "Substitution", "SubState": 1},
            {**base, "SubjectName": "Room change", "HasManualChanges": True},
            {**base, "SubjectName": "Regular", "SubComment": "A note without a change flag"},
        ],
        "cancellation": [{**base, "SubjectName": "Cancelled", "SubState": 1, "HasManualChanges": True}],
    }
    assert [(lesson.subject, lesson.cancelled, lesson.changed)
            for lesson in portal.decode_lessons(data, WEEK, date(2026, 7, 13))] == [
        ("Substitution", False, True),
        ("Room change", False, True),
        ("Regular", False, False),
        ("Cancelled", True, False),
    ]
