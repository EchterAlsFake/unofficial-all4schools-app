"""Student-facing models and the offline demonstration provider."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Protocol, runtime_checkable
from zoneinfo import ZoneInfo

from PySide6.QtCore import QT_TRANSLATE_NOOP


SCHOOL_TZ = ZoneInfo("Europe/Berlin")

@dataclass(frozen=True)
class Lesson:
    day: date
    starts: time
    ends: time
    subject: str
    room: str
    note: str = ""
    teacher: str = ""
    cancelled: bool = False
    changed: bool = False


@dataclass(frozen=True)
class Grade:
    subject: str
    assessment: str
    value: str
    day: date


@dataclass(frozen=True)
class Absence:
    id: int
    starts: datetime
    ends: datetime
    subject: str
    status: int
    delay: int | None = None
    kind: int | None = None
    subject_id: int | None = None


@dataclass(frozen=True)
class AbsenceSummaryRules:
    lessons_per_day: int
    pending_as: int | None = None
    subject_ids: frozenset[int] = frozenset()
    school_year: tuple[date, date] | None = None

    def totals(self, rows: tuple[Absence, ...]) -> dict[str, tuple[int, int]]:
        counts = {-1: 0, 0: 0, 1: 0, 2: 0}
        for row in rows:
            if row.kind == 0 and (not self.subject_ids or row.subject_id in self.subject_ids):
                counts[-1] += 1
                if row.status in (0, 1, 2):
                    counts[row.status] += 1
        if self.pending_as is not None:
            counts[self.pending_as] += counts[0]
        return {str(status): divmod(count, self.lessons_per_day) for status, count in counts.items()}


@dataclass(frozen=True)
class AbsenceOverview:
    day: tuple[Absence, ...]
    week: tuple[Absence, ...]
    semester: tuple[Absence, ...]
    semester_id: int | None


@runtime_checkable
class AbsenceProvider(Protocol):
    async def absences(self, day: date) -> AbsenceOverview: ...

    async def absences_in_range(self, first: date, last: date) -> tuple[Absence, ...]: ...


@runtime_checkable
class AbsenceSummaryProvider(Protocol):
    async def absence_summary_rules(self) -> AbsenceSummaryRules | None: ...


class TimetableProvider(Protocol):
    async def timetable(self, week_start: date) -> tuple[Lesson, ...]: ...


class StudentProvider(TimetableProvider, Protocol):
    async def grades(self) -> tuple[Grade, ...]: ...


class DemoProvider:
    @staticmethod
    def _absences(day: date) -> tuple[Absence, ...]:
        return (
            Absence(1, datetime.combine(day, time(8)), datetime.combine(day, time(8, 45)),
                    QT_TRANSLATE_NOOP("DemoProvider", "Mathematik"), 0, kind=0),
            Absence(2, datetime.combine(day - timedelta(days=1), time(9, 50)),
                    datetime.combine(day - timedelta(days=1), time(10, 35)),
                    QT_TRANSLATE_NOOP("DemoProvider", "Deutsch"), 1, kind=0),
            Absence(3, datetime.combine(day - timedelta(days=8), time(11, 35)),
                    datetime.combine(day - timedelta(days=8), time(12, 20)),
                    QT_TRANSLATE_NOOP("DemoProvider", "Englisch"), 2, delay=8, kind=1),
        )

    async def absences(self, day: date) -> AbsenceOverview:
        rows = self._absences(day)
        monday = day - timedelta(days=day.weekday())
        return AbsenceOverview((rows[0],), tuple(row for row in rows if row.starts.date() >= monday), rows, 1)

    async def absences_in_range(self, first: date, last: date) -> tuple[Absence, ...]:
        today = datetime.now(SCHOOL_TZ).date()
        return tuple(row for row in self._absences(today) if first <= row.starts.date() <= last)

    async def timetable(self, week_start: date) -> tuple[Lesson, ...]:
        tuesday = week_start + timedelta(days=1)
        thursday = week_start + timedelta(days=3)
        friday = week_start + timedelta(days=4)
        return (
            Lesson(week_start, time(8), time(9, 30), QT_TRANSLATE_NOOP("DemoProvider", "Mathematik"), "B 204"),
            Lesson(week_start, time(9, 50), time(11, 20), QT_TRANSLATE_NOOP("DemoProvider", "Deutsch"), "A 101"),
            Lesson(week_start, time(11, 35), time(12, 20), QT_TRANSLATE_NOOP("DemoProvider", "Englisch"), "B 105", QT_TRANSLATE_NOOP("DemoProvider", "Raum geändert"), changed=True),
            Lesson(week_start, time(13, 0), time(13, 45), QT_TRANSLATE_NOOP("DemoProvider", "Physik"), "C 101", cancelled=True),
            Lesson(tuesday, time(8), time(9, 30), QT_TRANSLATE_NOOP("DemoProvider", "Biologie"), "C 302"),
            Lesson(tuesday, time(10), time(11, 30), QT_TRANSLATE_NOOP("DemoProvider", "Geschichte"), "A 105"),
            Lesson(thursday, time(9), time(10, 30), QT_TRANSLATE_NOOP("DemoProvider", "Informatik"), "C 102"),
            Lesson(friday, time(8), time(9, 30), QT_TRANSLATE_NOOP("DemoProvider", "Englisch"), "B 105"),
        )

    async def grades(self) -> tuple[Grade, ...]:
        return (
            Grade(QT_TRANSLATE_NOOP("DemoProvider", "Deutsch"), QT_TRANSLATE_NOOP("DemoProvider", "Textanalyse"), "2", date(2026, 11, 12)),
            Grade(QT_TRANSLATE_NOOP("DemoProvider", "Mathematik"), QT_TRANSLATE_NOOP("DemoProvider", "Lineare Funktionen"), "1−", date(2026, 11, 16)),
            Grade(QT_TRANSLATE_NOOP("DemoProvider", "Mathematik"), QT_TRANSLATE_NOOP("DemoProvider", "Kurztest"), "2+", date(2026, 11, 23)),
            Grade(QT_TRANSLATE_NOOP("DemoProvider", "Englisch"), QT_TRANSLATE_NOOP("DemoProvider", "Leseverständnis"), "2", date(2026, 11, 24)),
        )
