import asyncio
from datetime import datetime, time, timedelta

from PySide6.QtCore import QSettings

from all4schools.app import AppState, SCHOOL_TZ
from all4schools.notifications import upcoming_changes
from all4schools.student import DemoProvider, Lesson


def test_upcoming_changes_ignore_past_and_prefer_cancellation():
    now = datetime(2026, 12, 1, 8, 30, tzinfo=SCHOOL_TZ)
    today = now.date()
    tomorrow = today + timedelta(days=1)
    lessons = (
        Lesson(today, time(8), time(9), "Past", "", cancelled=True),
        Lesson(today, time(9), time(10), "Room change", "", changed=True),
        Lesson(today, time(9), time(10), "Cancelled", "", cancelled=True),
        Lesson(today, time(10), time(11), "No change", ""),
        Lesson(tomorrow, time(8), time(9), "Changed", "", changed=True),
        Lesson(tomorrow + timedelta(days=1), time(8), time(9), "Later", "", cancelled=True),
    )
    assert upcoming_changes(lessons, now) == {(today, time(9)): "cancelled", (tomorrow, time(8)): "changed"}


async def test_alerts_need_permission_and_a_live_session_and_only_show_new_changes(tmp_path):
    class Notifier:
        allowed = False

        def __init__(self):
            self.sent = []

        async def authorize(self):
            return self.allowed

        async def show(self, title, body, channel):
            self.sent.append((title, body, channel))
            return True

        def dismiss(self):
            pass

    notifier = Notifier()
    demo = DemoProvider()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    state = AppState(demo, settings, notifier=notifier)
    state.setNotificationsEnabled(True)
    await state._tasks["notification-permission"]
    assert not state.notificationsEnabled

    notifier.allowed = True
    state.setNotificationsEnabled(True)
    await state._tasks["notification-permission"]
    assert state.notificationsEnabled and "lesson-alerts" not in state._tasks
    assert settings.allKeys() == ["consent/lessonNotifications"]

    class School:
        lessons = ()

        async def timetable(self, week):
            return self.lessons

    school = School()
    state._set_provider(school)
    await asyncio.sleep(0)
    assert state._notice_weeks
    now = datetime.now(SCHOOL_TZ)
    day = now.date() + timedelta(days=1)
    monday = day - timedelta(days=day.weekday())
    school.lessons = (Lesson(day, time(8), time(9), "Private course name", "Room",
                             teacher="Private teacher name", cancelled=True),)
    await state._load_week(school, monday)
    await state._load_week(school, monday)
    assert len(notifier.sent) == 1
    assert notifier.sent[0][0] == "Unterricht fällt aus" and "08:00" in notifier.sent[0][1]
    assert "Private" not in str(notifier.sent)

    state.setNotificationsEnabled(False)
    school.lessons += (Lesson(day, time(9), time(10), "Other", "", changed=True),)
    await state._load_week(school, monday)
    assert len(notifier.sent) == 1
    await state.close()


async def test_background_monitor_stops_when_its_service_or_portal_session_ends(tmp_path):
    from all4schools.notifications import POLL_SECONDS
    from all4schools.portal import SessionExpired

    class Notifier:
        async def authorize(self):
            return True

        def dismiss(self):
            pass

    class Monitor:
        active = False

        async def start(self, title, message, stop_label):
            self.active = True
            return True

        def running(self):
            return self.active

        def hide(self):
            return self.active

        def stop(self):
            self.active = False

    class School:
        expired = False

        async def timetable(self, week):
            if self.expired:
                raise SessionExpired
            return ()

    assert POLL_SECONDS == 300
    demo = DemoProvider()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monitor = Monitor()
    state = AppState(demo, settings, notifier=Notifier(), monitor=monitor)
    state.setBackgroundMonitoring(True)
    assert not monitor.active
    state.setNotificationsEnabled(True)
    await state._tasks["notification-permission"]
    state.setBackgroundMonitoring(True)
    assert not monitor.active

    school = School()
    state._set_provider(school)
    state.setBackgroundMonitoring(True)
    await state._tasks["background-start"]
    assert state.backgroundMonitoring and state.hideForMonitoring()
    assert settings.allKeys() == ["consent/lessonNotifications"]
    state._mobile_suspended = True
    assert state._can_watch(school)
    monitor.active = False
    await state._monitor_background(school)
    assert not state.backgroundMonitoring and not state.hasProvider

    state.resume()
    state._set_provider(school)
    state.setBackgroundMonitoring(True)
    await state._tasks["background-start"]
    school.expired = True
    await state._load_week(school, datetime.now(SCHOOL_TZ).date())
    assert not monitor.active and not state.hasProvider
    await state.close()
