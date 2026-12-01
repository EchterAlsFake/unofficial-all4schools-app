"""Read the signed-in student's timetable from the school portal."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
import json
import re
from urllib.parse import urlencode

from .schema_reports import (ABSENCES_ROUTE, DASHBOARD_ROUTE, ENDPOINTS, SCHEDULE_ROUTE, STUDENT_SCOPE_ROUTE,
                             RequestProgress, project_fields)
from .schools import normalize_portal
from .student import SCHOOL_TZ, Absence, AbsenceOverview, AbsenceSummaryRules, Lesson
from .transport import DirectTransport, RequestRejected

_MAX_CONTEXT = 512 * 1024
_MAX_TIMETABLE = 4 * 1024 * 1024
_TOKEN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


class AuthenticationRejected(Exception):
    """The portal declined the sign-in request."""


class SessionExpired(Exception):
    """The portal requires the student to sign in again."""


class StudentAccessUnavailable(Exception):
    """The account has no usable student timetable context."""


class PortalDataError(ValueError):
    """The portal response has an unexpected format."""


@dataclass(frozen=True)
class Semester:
    id: int
    ends: date


@dataclass(frozen=True)
class StudentScope:
    student_id: int
    starts: date
    ends: date


def object_data(value: object) -> dict:
    if not isinstance(value, dict):
        raise PortalDataError("Expected an object")
    return value


def records(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise PortalDataError("Expected an array")
    return [object_data(record) for record in value]


def positive_id(value: object) -> int:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    if type(value) is not int or value <= 0:
        raise PortalDataError("Expected a positive identifier")
    return value


def optional_id(value: object) -> int | None:
    try:
        return positive_id(value)
    except PortalDataError:
        return None


def local_datetime(value: object) -> datetime:
    try:
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
        elif type(value) in (int, float):
            parsed = datetime.fromtimestamp(value / 1000, UTC)
        else:
            raise TypeError
        return parsed.astimezone(SCHOOL_TZ) if parsed.tzinfo else parsed.replace(tzinfo=SCHOOL_TZ)
    except (TypeError, ValueError, OverflowError, OSError) as exc:
        raise PortalDataError("Invalid timetable timestamp") from exc


def to_wire_date(day: date) -> str:
    midnight = datetime.combine(day, time.min, SCHOOL_TZ)
    return midnight.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def text_field(record: dict, name: str) -> str:
    value = record.get(name)
    return value.strip() if isinstance(value, str) else ""


def decode_lessons(data: object, first_day: date, next_week: date) -> tuple[Lesson, ...]:
    timetable = object_data(data)
    scheduled = records(timetable.get("lessons"))
    cancellations = timetable.get("cancellation")
    cancelled = records(cancellations) if cancellations is not None else []
    result = {}
    for cancelled_status, entries in ((False, scheduled), (True, cancelled)):
        for record in entries:
            comment = text_field(record, "Comment")
            if cancelled_status and "(HIDDEN)" in comment:
                continue
            starts = local_datetime(record.get("start"))
            ends = local_datetime(record.get("end"))
            if not first_day <= starts.date() < next_week:
                continue
            if starts >= ends:
                raise PortalDataError("Lesson must end after it starts")
            subject = text_field(record, "SubjectName") or text_field(record, "SubjectCode")
            room = text_field(record, "RoomName")
            teacher = text_field(record, "TeacherFullName") or text_field(record, "TeacherName")
            note = " · ".join(filter(None, dict.fromkeys((comment, text_field(record, "SubComment")))))
            identifier = record.get("Id")
            key = (starts, ends, identifier if type(identifier) in (int, str) else None, subject, room)
            substitution = record.get("SubState")
            changed = (type(substitution) is int and substitution == 1
                       or record.get("HasManualChanges") is True)
            result[key] = Lesson(
                starts.date(), starts.time(), ends.time(), subject, room, note, teacher,
                cancelled=cancelled_status, changed=changed and not cancelled_status,
            )
    return tuple(result.values())


def decode_absences(data: object) -> tuple[Absence, ...]:
    result = {}
    for record in records(data):
        identifier = positive_id(record.get("id"))
        starts = local_datetime(record.get("lessonStart"))
        ends = local_datetime(record.get("lessonEnd"))
        status = record.get("status")
        delay = record.get("delayInMinutes")
        if ends < starts or type(status) is not int:
            raise PortalDataError("Invalid absence record")
        if delay is not None and (type(delay) is not int or delay < 0):
            raise PortalDataError("Invalid absence delay")
        kind = record.get("type")
        absence = Absence(
            identifier, starts, ends, text_field(record, "subjectName"), status, delay,
            kind if type(kind) is int else None, optional_id(record.get("subjectId")),
        )
        if identifier in result and result[identifier] != absence:
            raise PortalDataError("Conflicting absence records")
        result[identifier] = absence
    return tuple(sorted(result.values(), key=lambda row: row.starts, reverse=True))


def dashboard_widgets(data: dict):
    widgets = data.get("widgets") or []
    if isinstance(widgets, str):
        widgets = json.loads(widgets)
    for group in records(widgets):
        yield from records(group.get("widgets") or [])


def absence_summary_widget(data: dict) -> dict:
    for widget in dashboard_widgets(data):
        view = widget.get("view")
        if (widget.get("id") == "absenceStudent" and isinstance(view, dict)
                and view.get("value") in ("list", "summary") and optional_id(widget.get("lessonsPerDay"))):
            return widget
    return {}


def decode_token(body: bytes) -> str:
    try:
        token = body.decode().strip()
        if token.startswith('"'):
            token = json.loads(token)
    except ValueError as exc:
        raise AuthenticationRejected from exc
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        raise AuthenticationRejected
    return token


def api_url(portal: str, path: str, **query: int | str) -> str:
    # Match the portal's restUrl plus its leading-slash route.
    url = f"{portal}api/{path}"
    return f"{url}?{urlencode(query)}" if query else url


class PortalTimetable:
    def __init__(self, portal: str, transport: DirectTransport, token: str) -> None:
        self._portal = portal
        self._transport = transport
        self._token = token
        self._school_id = None
        self._semesters = ()
        self._student_scopes: dict[int, StudentScope] = {}

    @classmethod
    async def sign_in(cls, portal: str, username: str, password: str) -> "PortalTimetable":
        portal = normalize_portal(portal)
        transport = DirectTransport(portal)
        try:
            body = await transport.request_bytes(
                "POST", api_url(portal, "/Api/Authorization/JwtAuth"), limit=32 * 1024,
                payload={"Username": username, "Password": password, "Pin": None},
            )
        except RequestRejected as exc:
            if exc.status in (400, 401, 403):
                raise AuthenticationRejected from exc
            raise
        session = cls(portal, transport, decode_token(body))
        await session._load_context()
        return session

    async def _json(
        self, path: str, *, payload: dict | None = None,
        limit: int = _MAX_CONTEXT, progress: RequestProgress | None = None, **query: int | str,
    ) -> object:
        method = "POST" if payload is not None else "GET"
        if progress:
            progress(path, "running", None)
        try:
            body = await self._transport.request_bytes(
                method, api_url(self._portal, path, **query), limit=limit, payload=payload, bearer=self._token,
            )
            try:
                result = json.loads(body)
            except ValueError as exc:
                raise PortalDataError("Expected a JSON response") from exc
        except RequestRejected as exc:
            if progress:
                progress(path, "failed", exc.status)
            if exc.status == 401:
                raise SessionExpired from exc
            if exc.status == 403:
                raise StudentAccessUnavailable from exc
            raise
        except Exception:
            if progress:
                progress(path, "failed", None)
            raise
        if progress:
            progress(path, "received", None)
        return result

    async def _load_context(self) -> None:
        schools = records(await self._json("/Api/AppUser/GetSchoolsAndSettingsForCurrentUser"))
        school_ids = [positive_id(school.get("id")) for school in schools]
        if not school_ids:
            raise StudentAccessUnavailable
        school = school_ids[0]
        if len(school_ids) > 1:
            profile = object_data(await self._json("/Api/AppUser/GetUserInfo"))
            favourite = profile.get("favouriteSchoolId")
            if favourite:
                favourite_id = positive_id(favourite)
                if favourite_id in school_ids:
                    school = favourite_id
        semesters = records(await self._json("/Api/Semester/GetAll", schoolId=school))
        if not semesters:
            raise StudentAccessUnavailable
        self._school_id = school
        self._semesters = tuple(sorted(
            (Semester(positive_id(item.get("id")), local_datetime(item.get("to")).date())
             for item in semesters), key=lambda item: item.ends,
        ))

    async def _student_scope(self, semester_id: int, progress: RequestProgress | None = None) -> StudentScope:
        if semester_id in self._student_scopes:
            if progress:
                progress(STUDENT_SCOPE_ROUTE, "cached", None)
            return self._student_scopes[semester_id]
        filters = object_data(await self._json(STUDENT_SCOPE_ROUTE, semesterId=semester_id, progress=progress))
        role = filters.get("userType")
        if type(role) is not int or role != 1:
            raise StudentAccessUnavailable
        students = records(filters.get("students"))
        if len(students) != 1:
            raise StudentAccessUnavailable
        scope = StudentScope(
            positive_id(students[0].get("id")),
            local_datetime(filters.get("semesterFrom")).date(),
            local_datetime(filters.get("semesterTo")).date(),
        )
        if scope.starts > scope.ends:
            raise PortalDataError("Invalid semester dates")
        self._student_scopes[semester_id] = scope
        return scope

    def _semester_for(self, day: date) -> Semester | None:
        return next((item for item in self._semesters if item.ends >= day), None)

    async def timetable(self, week_start: date) -> tuple[Lesson, ...]:
        next_week = week_start + timedelta(days=7)
        semester = self._semester_for(week_start)
        if semester is None:
            return ()
        scope = await self._student_scope(semester.id)
        if scope.starts >= next_week or scope.ends < week_start:
            return ()
        timetable = await self._schedule_response(scope, week_start)
        return decode_lessons(timetable, week_start, next_week)

    async def _schedule_response(
        self, scope: StudentScope, week_start: date, progress: RequestProgress | None = None,
    ) -> object:
        payload = {
            "schoolId": self._school_id,
            "studentId": scope.student_id,
            "from": to_wire_date(week_start),
            "to": to_wire_date(week_start + timedelta(days=7)),
            "getShortNames": False,
            "getAbsences": False,
        }
        return await self._json(SCHEDULE_ROUTE, payload=payload, limit=_MAX_TIMETABLE, progress=progress)

    async def absences(self, day: date) -> AbsenceOverview:
        semester = self._semester_for(day)
        if semester is None:
            return AbsenceOverview((), (), (), None)
        scope = await self._student_scope(semester.id)
        dashboard = object_data(await self._absences_response(day))
        return AbsenceOverview(
            decode_absences(dashboard.get("absencesDay")), decode_absences(dashboard.get("absencesWeek")),
            decode_absences(dashboard.get("absencesSemester")), semester.id if scope.starts <= day else None,
        )

    async def _absences_response(self, day: date, progress: RequestProgress | None = None) -> object:
        return await self._json(ABSENCES_ROUTE, progress=progress,
                                day=day.isoformat(), schoolId=self._school_id, certIncluded="true", delayIncluded="true")

    async def absences_in_range(self, first: date, last: date) -> tuple[Absence, ...]:
        semester = self._semester_for(datetime.now(SCHOOL_TZ).date())
        if semester is None:
            raise StudentAccessUnavailable
        await self._student_scope(semester.id)
        result = await self._json(
            "/Api/DashboardSchedule/getAbsencesTimes", schoolId=self._school_id, limit=_MAX_TIMETABLE,
            certIncluded="true", delayIncluded="true", **{"from": first.isoformat(), "to": last.isoformat()},
        )
        return decode_absences(result)

    async def absence_summary_rules(self) -> AbsenceSummaryRules | None:
        configuration = await self._dashboard_configuration()
        widget = absence_summary_widget(configuration)
        if not widget:
            return None
        pending = object_data(widget.get("openStatus") or {}).get("value")
        rules = AbsenceSummaryRules(positive_id(widget["lessonsPerDay"]),
                                    1 if pending == "excused" else 2 if pending == "unexcused" else None)
        exam = object_data(widget.get("qpExamId") or {}).get("value")
        if exam not in (None, ""):
            scope = object_data(await self._json(
                "/api/DashboardSchedule/getSubjectIdsForQpExam", id=positive_id(exam), schoolId=self._school_id,
            ))
            subjects = scope.get("subjectIds")
            if not isinstance(subjects, list):
                raise PortalDataError("Expected an array of subject identifiers")
            rules = replace(rules, subject_ids=frozenset(map(positive_id, subjects)))
        else:
            try:
                scope = object_data(await self._json(
                    "/api/DashboardSchedule/getCurrentSchoolYear", schoolId=self._school_id,
                ))
            except Exception:
                # The date shortcut is optional when no subject scope is required.
                return rules
        try:
            first = local_datetime(scope.get("schoolyearFrom")).date()
            last = local_datetime(scope.get("schoolyearTo")).date()
        except PortalDataError:
            return rules
        return replace(rules, school_year=(first, last)) if first <= last else rules

    async def _dashboard_configuration(self, progress: RequestProgress | None = None) -> dict:
        return object_data(await self._json(
            DASHBOARD_ROUTE, schoolId=self._school_id, configId="null", progress=progress,
        ))

    async def collect_schema(self, endpoint: str, progress: RequestProgress | None = None) -> dict[str, list[str]]:
        target = ENDPOINTS[endpoint]
        today = datetime.now(SCHOOL_TZ).date()
        semester = self._semester_for(today)
        if semester is None:
            raise StudentAccessUnavailable
        scope = await self._student_scope(semester.id, progress)
        if not scope.starts <= today <= scope.ends:
            raise StudentAccessUnavailable
        if target.widget:
            dashboard = await self._dashboard_configuration(progress)
            if not any(widget.get("id") == target.widget for widget in dashboard_widgets(dashboard)):
                raise StudentAccessUnavailable
        if endpoint == "timetable":
            response = await self._schedule_response(scope, today - timedelta(days=today.weekday()), progress)
        elif endpoint == "absences":
            response = await self._absences_response(today, progress)
        else:
            response = await self._json(target.route, schoolId=self._school_id, limit=256 * 1024, progress=progress)
        return project_fields(endpoint, response)
