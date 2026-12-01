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
            "GetAll": [{"id": 10, "to": "2026-08-01"}],
            "GetScheduleFilterData": self.filter_response,
            "GetScheduleCached": self.schedule,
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
