"""Student-facing models and the offline demonstration provider."""

from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Protocol

from PySide6.QtCore import QT_TRANSLATE_NOOP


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


class TimetableProvider(Protocol):
    async def timetable(self, week_start: date) -> tuple[Lesson, ...]: ...


class StudentProvider(TimetableProvider, Protocol):
    async def grades(self) -> tuple[Grade, ...]: ...


class DemoProvider:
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
