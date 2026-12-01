"""Allowlisted response shapes shared by the experiment and its receiver."""

from dataclasses import dataclass
from collections.abc import Callable
import re
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit

from .transport import DirectTransport, RequestRejected

SCHEMA_VERSION = 1
MAX_REPORT_BYTES = 4096
STUDENT_SCOPE_ROUTE = "/api/Schedule/GetScheduleFilterData"
DASHBOARD_ROUTE = "/Api/DashboardCommon/GetDashboardConfiguration"
SCHEDULE_ROUTE = "/api/Schedule/GetScheduleCached"
ABSENCES_ROUTE = "/Api/DashboardSchedule/getAbsencesList"
RequestProgress = Callable[[str, str, int | None], None]
_TYPES = {type(None): "null", bool: "boolean", int: "integer", float: "number",
          str: "string", dict: "object", list: "array"}
_RECEIPT = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class SchemaEndpoint:
    route: str
    fields: tuple[str, ...]
    widget: str = ""
    method: str = "GET"
    lists: tuple[str, ...] = ()

    def field_names(self) -> set[str]:
        if not self.lists:
            return set(self.fields)
        return set(self.lists) | {f"{name}[].{field}" for name in self.lists for field in self.fields}


ENDPOINTS = {
    "replacement-notices": SchemaEndpoint(
        "/api/ReplacementHints/GetForDashboardWidget", ("Text", "Title"), widget="replacementHintWidget",
    ),
    "final-grades": SchemaEndpoint(
        "/Api/Dashboard/StudentGrade/GetSubjectsFinalGrade",
        ("finalGrade", "finalGradeRounded", "gradeHidden", "subjectCode", "subjectColor", "subjectName"),
        widget="gradeStudent",
    ),
    "timetable": SchemaEndpoint(
        SCHEDULE_ROUTE, ("start", "end", "SubjectName", "RoomName", "TeacherName", "TeacherFullName",
                         "Comment", "SubComment", "SubState", "HasManualChanges"),
        method="POST", lists=("lessons", "cancellation"),
    ),
    "absences": SchemaEndpoint(
        ABSENCES_ROUTE, ("lessonStart", "lessonEnd", "subjectName", "status", "type", "delayInMinutes"),
        lists=("absencesDay", "absencesWeek", "absencesSemester"),
    ),
}


@runtime_checkable
class SchemaReportProvider(Protocol):
    async def collect_schema(self, endpoint: str, progress: RequestProgress | None = None) -> dict[str, list[str]]: ...


def report_requests(endpoint: str) -> list[tuple[str, str]]:
    target = ENDPOINTS[endpoint]
    steps = [("GET", STUDENT_SCOPE_ROUTE)]
    if target.widget:
        steps.append(("GET", DASHBOARD_ROUTE))
    steps.append((target.method, target.route))
    return steps


def _record_types(fields: tuple[str, ...], response: object) -> dict[str, list[str]]:
    if not isinstance(response, list):
        raise ValueError("Expected a list from the student endpoint")
    types_by_field = {name: set() for name in fields}
    for row in response[:64]:
        if not isinstance(row, dict):
            raise ValueError("Expected student endpoint records")
        for name, types in types_by_field.items():
            if name in row:
                types.add(_TYPES[type(row[name])])
    return {name: sorted(types) for name, types in types_by_field.items() if types}


def project_fields(endpoint: str, response: object) -> dict[str, list[str]]:
    target = ENDPOINTS[endpoint]
    if not target.lists:
        return _record_types(target.fields, response)
    if not isinstance(response, dict):
        raise ValueError("Expected a JSON object from the student endpoint")
    fields = {}
    for name in target.lists:
        if name in response:
            value = response[name]
            fields[name] = [_TYPES[type(value)]]
            if isinstance(value, list):
                fields.update({f"{name}[].{field}": types
                               for field, types in _record_types(target.fields, value).items()})
    return fields


def valid_receipt(receipt: object) -> bool:
    return isinstance(receipt, str) and _RECEIPT.fullmatch(receipt) is not None


def valid_report(report: object, *, local: bool = False) -> bool:
    keys = {"version", "endpoint", "fields"}
    if not local:
        keys.add("receipt")
    if not isinstance(report, dict) or set(report) != keys:
        return False
    endpoint = report["endpoint"]
    fields = report["fields"]
    return (
        type(report["version"]) is int and report["version"] == SCHEMA_VERSION
        and isinstance(endpoint, str) and endpoint in ENDPOINTS and (local or valid_receipt(report["receipt"]))
        and isinstance(fields, dict) and bool(fields) and set(fields).issubset(ENDPOINTS[endpoint].field_names())
        and all(isinstance(types, list) and 1 <= len(types) <= len(_TYPES)
                and all(isinstance(kind, str) and kind in _TYPES.values() for kind in types)
                and types == sorted(set(types)) for types in fields.values())
    )


class SchemaReportClient:
    def __init__(self, url: str) -> None:
        if urlsplit(url).query or urlsplit(url).path != "/schema-reports":
            raise ValueError("Expected the HTTPS address of the schema report receiver")
        self.transport = DirectTransport(url)
        self.url = url

    async def send(self, report: dict) -> None:
        if not valid_report(report):
            raise ValueError("Invalid schema report")
        await self.transport.post(self.url, report)

    async def delete(self, receipt: str) -> None:
        if not valid_receipt(receipt):
            raise ValueError("Invalid deletion code")
        async with self.transport.open("DELETE", self.url, payload={"receipt": receipt}) as response:
            if response.status_code != 204:
                raise RequestRejected(response.status_code)
