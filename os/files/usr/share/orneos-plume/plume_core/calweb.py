"""Agenda as in the browser (nextcloud/apps/orneos_agenda), for the screens of Plume and of Orneos OS: `agenda.web`.

What can be counted is worked out here from the events of this computer (calplan.py), at once and offline: how full the days
are, what is free, the horizon, the year, the planning, where the time goes. What lives in the cloud (polls, booking pages,
links of times sent, trash, sharing, my hours, days away, who looks after my agenda) is asked in the background (calcloud.py),
shown from the last answer meanwhile. The settings are those of the account, the same as in the browser; a copy here, so that
they hold offline and where Orneos Agenda is not open yet.

`rev` moves when a view must read again; the words are those of the browser (calwords.py), in QML through calendar/words.js.
"""
import json
import math
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

from PySide6.QtCore import Property, QBuffer, QIODevice, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QImage, QImageReader

import system

from plume_core import calask, calcloud, calimport, calplan, calwords, ical, mailornis
from plume_core.store import fold
from plume_core.strings import language

PREFS = {"start": "last", "from": 8, "to": 20, "fold": True, "height": "fit", "horizon": True, "first": 1, "minutes": 60, "gap": 0, "meet": False,
         "tasks": True, "cards": True, "suggest": True, "leave": True, "leaveMinutes": 10, "dim": True, "zone2": "", "lastCal": "", "defCal": "",
         "place": "", "team": [], "trips": {}, "asOn": [], "folded": []}
SETTINGS = {"showWeekends": True, "showWeekNr": True, "slotDuration": "00:15:00", "eventLimit": True, "showDeclined": False, "showTasks": True,
            "defaultReminderPartDay": "none", "defaultReminderFullDay": "none", "timezone": "automatic", "appointments": True, "canSubscribe": True,
            "publicCalendars": [], "alarmType": "", "attachmentsFolder": "/Calendar"}
EVERY = {"state": 300, "cals": 60, "polls": 25, "offers": 20, "trash": 15, "profile": 300, "helpers": 60, "hours": 120, "absence": 60}
BUSY_KEEP = 120
LANG = {"fr": "French", "en": "English", "de": "German"}
AI_LIMIT = 14000
# words of a title that say nothing of what it is about
EMPTY = {"avec", "pour", "dans", "point", "reunion", "meeting", "with", "rendez", "vous", "appel", "call", "treffen", "termin"}


def _plain(value):
    """What QML gave, as plain Python (a QJSValue has toVariant)"""
    return value.toVariant() if hasattr(value, "toVariant") else value


def _json(text, start, end):
    a, b = text.find(start), text.rfind(end)
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(text[a:b + 1])
    except ValueError:
        return None


def _clean(text):
    text = re.sub(r"^\s*<think>.*?</think>", "", str(text or ""), flags=re.S).strip()
    m = re.fullmatch(r"```[a-z]*\n(.*)\n```", text, flags=re.S)
    return (m[1] if m else text).strip()


def _day(value):
    m = re.match(r"\d{4}-\d\d-\d\d", str(value or ""))
    try:
        return datetime.fromisoformat(m[0]).date().isoformat() if m else ""
    except ValueError:
        return ""


def _min(value):
    m = re.match(r"(\d{1,2}):(\d\d)", str(value or ""))
    return int(m[1]) * 60 + int(m[2]) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def hm(minutes):
    return f"{minutes // 60}:{minutes % 60:02d}"


class CalWeb(QObject):
    changed = Signal()                          # rev
    said = Signal(str)                          # a sentence for the person
    done = Signal(str, "QVariantMap")           # what one asked is done: (what, its answer)
    failed = Signal(str, str)                   # (what, the sentence)
    found = Signal(int, "QVariantList", str)   # request, the things that answer (find), the sentence when it did not work
    near = Signal(int, "QVariantList")          # request, what the other apps know about a meeting (prepare)
    ornisSaid = Signal(int, "QVariantMap")      # request, the answer already read
    ornisFailed = Signal(int, str, bool)        # request, the sentence, is it the limit
    _main = Signal(object)

    def __init__(self, agenda, store, sync, plume):
        super().__init__(agenda)
        self._agenda, self._store, self._sync, self._plume = agenda, store, sync, plume
        self._rev, self._memo, self._memo_rev = 0, {}, -1
        self._got, self._asked, self._errors, self._busy = {}, {}, {}, set()
        self._people_busy, self._people_wait = {}, {}
        self._ornis, self._stopped = 0, set()
        self._moves = {}
        self._files, self._brought, self._brought_new, self._bringing_tasks, self._brought_as = [], [], 0, False, ()
        kept = store.get("cal_web", None) or {}
        self._prefs = {**PREFS, **(kept.get("prefs") or {})}
        self._settings = {**SETTINGS, **(kept.get("settings") or {})}
        self._zones = None
        self._pages = kept.get("pages") or []
        self._extra = kept.get("cals") or {}    # by address: free, quiet, shares, pub…
        self._hours = kept.get("hours")
        self._open = bool(kept.get("open"))     # is Orneos Agenda open to this account?
        self._moving = None if kept.get("moved") else self._from_plume()
        if self._moving:
            self._prefs.update(self._moving[0])
            self._settings.update(self._moving[1])
        self._main.connect(lambda run: run())
        agenda.changed.connect(self._bump)
        self._busy_timer = QTimer(self)
        self._busy_timer.setSingleShot(True)
        self._busy_timer.setInterval(60)
        self._busy_timer.timeout.connect(self._ask_people)
        self._push_timer = QTimer(self)
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(500)
        self._push_timer.timeout.connect(self._push_prefs)
        self._to_push = {}

    # ---- the frame -----------------------------------------------------------------------------------------
    def _bump(self):
        self._rev += 1
        self.changed.emit()

    @Property(int, notify=changed)
    def rev(self):
        return self._rev

    @Property("QVariantMap", constant=True)
    def words(self):
        i = {"fr": 0, "en": 1, "de": 2}.get(language(), 0)
        return {key: texts[i] for key, texts in calwords.WORDS.items()}

    def _t(self, key, **o):
        i = {"fr": 0, "en": 1, "de": 2}.get(language(), 0)
        text = calwords.WORDS.get(key, (key,) * 3)[i]
        return re.sub(r"\{(\w+)\}", lambda m: str(o.get(m[1], m[0])), text)

    say = _t                                        # for agenda.py: the same words

    def quiet(self, calendar_id):
        """« Agenda muet »: nothing rings for what is in it"""
        return bool((self._extra.get(self._href(calendar_id)) or {}).get("quiet"))

    def _account(self):
        return self._plume.account()

    def _uid(self):
        """My name in the cloud, as my calendars' address says it (one may sign in with an e-mail address)"""
        for r in self._store.query("SELECT href FROM collections WHERE kind = 'calendar' AND shared = 0 ORDER BY id"):
            m = re.search(r"/calendars/([^/]+)/", r["href"])
            if m:
                return urllib.parse.unquote(m[1])
        account = self._account()
        return account[1] if account else ""

    def _cloud(self):
        account = self._account()
        return calcloud.CalCloud(account, self._uid()) if account is not None else None

    def _go(self, what, work, done=None, failed=None):
        """work(cloud) in the background, then done(result) here; a refusal said once in the person's words"""
        remote = self._cloud()

        def end(result, error):
            self._busy.discard(what)
            if error is None:
                if done is not None:
                    done(result)
            elif failed is not None:
                failed(error)
            else:
                self.failed.emit(what, self._t(error))
                self.said.emit(self._t(error))
            self._bump()
        if remote is None:
            QTimer.singleShot(0, lambda: end(None, "errOffline"))
            return

        def run():
            result, error = None, None
            try:
                result = work(remote)
            except calcloud.Refused as refusal:
                error = refusal.why
            except Exception:  # noqa: BLE001 - an answer that is not what was expected: said, never a silent page
                error = "errFailed"
            self._main.emit(lambda: end(result, error))
        self._busy.add(what)
        threading.Thread(target=run, daemon=True, name="plume-agenda-web").start()

    def _from_plume(self):
        """What was chosen in Plume before the settings of Agenda were those of the account: (prefs, settings)"""
        old, prefs, settings = self._plume.prefs, {}, {}
        hours = re.fullmatch(r"(\d+)-(\d+)", str(old.get("cal_work_hours") or ""))
        if hours and int(hours[2]) - int(hours[1]) >= 6:
            prefs["from"], prefs["to"] = int(hours[1]), int(hours[2])
        if old.get("cal_duration") not in (None, 60):
            prefs["minutes"] = int(old["cal_duration"])
        if old.get("cal_zoom") in (44, 76):
            prefs["height"] = "compact" if old["cal_zoom"] == 44 else "large"
        if old.get("cal_workweek") is True:
            settings["showWeekends"] = False
        if str(old.get("cal_reminder") or "").isdigit():
            before = int(old["cal_reminder"])
            settings["defaultReminderPartDay"] = str(-before * 60)
            settings["defaultReminderFullDay"] = str(9 * 3600 if before < 1440 else 9 * 3600 - before // 1440 * 86400)
        return prefs, settings

    def _moved(self, result):
        """The first answer of the account: what was chosen in Plume goes there, where nothing had been chosen"""
        prefs, settings = self._moving
        self._moving = None
        for key, value in prefs.items():
            if (result.get("prefs") or {}).get(key, PREFS[key]) == PREFS[key]:
                self.setPref(key, value)
        for key, value in settings.items():
            if (result.get("settings") or {}).get(key, SETTINGS[key]) == SETTINGS[key]:
                self.setSetting(key, value)

    def _keep(self):
        self._store.set("cal_web", {"prefs": self._prefs, "settings": self._settings, "pages": self._pages, "cals": self._extra,
                                    "hours": self._hours, "open": self._open, "moved": self._moving is None})

    # ---- read from the cloud, the last answer meanwhile ------------------------------------------------------
    def _reader(self, what):
        def trashed(ics):
            if not ics:
                return None
            info = ical.trashed(ics)
            return info
        return {"state": lambda c: c.state(), "cals": lambda c: c.calendars()[0], "polls": lambda c: c.polls(), "offers": lambda c: c.offers(),
                "trash": lambda c: c.trash(trashed), "profile": lambda c: c.profile(), "helpers": lambda c: c.helpers(), "hours": lambda c: c.hours(),
                "absence": lambda c: c.absence()}[what]

    def _read(self, what, force=False):
        now = time.time()
        if what in self._busy or (not force and now - self._asked.get(what, 0) < EVERY[what]):
            return
        self._asked[what] = now

        def done(result):
            self._errors.pop(what, None)
            self._got[what] = result
            if what == "state":
                self._open = True
                self._prefs = {**PREFS, **{k: v for k, v in result["prefs"].items() if k in PREFS}, **self._to_push}
                self._prefs["trips"] = dict(self._prefs.get("trips") or {})
                self._settings = {**SETTINGS, **(result.get("settings") or {})}
                self._pages = result.get("pages") or []
                self._tick_behalf()
                if self._moving:
                    self._moved(result)
            elif what == "cals":
                self._extra = result
            elif what == "hours":
                self._hours = result
            elif what == "profile" and result["owners"] != self._store.get("behalf", None):
                self._store.set("behalf", result["owners"])
                self._agenda.refresh()              # their calendars: listed from now on
            if what in ("state", "cals", "hours"):
                self._keep()

        def failed(error):
            self._errors[what] = error
            if what == "state" and error in ("errGone", "errForbidden"):
                self._open = False
                self._keep()
        self._go(what, self._reader(what), done, failed)

    def _tick_behalf(self):
        """« Au nom de »: the calendars shown are the same as in the browser"""
        on, moved = set(self._prefs.get("asOn") or []), False
        for r in self._store.query("SELECT id, href, enabled FROM collections WHERE behalf != ''"):
            if bool(r["enabled"]) != (r["href"] in on):
                self._store.execute("UPDATE collections SET enabled = ? WHERE id = ?", (int(r["href"] in on), r["id"]))
                moved = True
        if moved:
            self._agenda.refresh()

    def show_behalf(self, href, on):
        self.setPref("asOn", [h for h in self._prefs.get("asOn") or [] if h != href] + ([href] if on else []))

    @Slot()
    def wake(self):
        """Agenda is on screen: what is shared with the browser is read again"""
        for what in ("state", "cals", "hours", "profile"):
            self._read(what)

    @Slot(str)
    def again(self, what):
        self._errors.pop(what, None)
        self._read(what, True)
        self._bump()

    @Slot(str, result="QVariantMap")
    def page(self, what):
        """{state: ready | reading | error, why, list}: a page asked of the cloud"""
        self._read(what)
        if what in self._got:
            return {"state": "ready", "why": "", "list": self._got[what] if self._got[what] is not None else []}
        if what in self._errors:
            return {"state": "error", "why": self._t(self._errors[what]), "list": []}
        return {"state": "reading", "why": "", "list": []}

    @Property(bool, notify=changed)
    def open(self):
        """Polls, booking pages… belong to Orneos Agenda in the cloud: hidden where it is not open to this account"""
        return self._open

    @Property("QVariantList", notify=changed)
    def working(self):
        return sorted(self._busy)

    # ---- the settings of the account ---------------------------------------------------------------------------
    @Property("QVariantMap", notify=changed)
    def prefs(self):
        return self._prefs

    @Property("QVariantMap", notify=changed)
    def settings(self):
        return self._settings

    @Slot(str, "QVariant")
    def setPref(self, key, value):
        value = _plain(value)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if key not in PREFS or self._prefs.get(key) == value:
            return
        self._prefs = {**self._prefs, key: value}
        if self._prefs["to"] - self._prefs["from"] < 6:
            if key == "from":
                self._prefs["to"] = min(24, self._prefs["from"] + 6)
                self._to_push["to"] = self._prefs["to"]
            else:
                self._prefs["from"] = max(0, self._prefs["to"] - 6)
                self._to_push["from"] = self._prefs["from"]
        self._to_push[key] = value
        self._keep()
        self._bump()
        self._push_timer.start()

    def _push_prefs(self):
        if not self._open or not self._to_push:
            self._to_push = {} if not self._open else self._to_push
            return
        sent = dict(self._to_push)

        def done(_):
            for key, value in sent.items():
                if self._to_push.get(key) == value:
                    self._to_push.pop(key, None)
        self._go("prefs", lambda c: c.set_prefs(sent), done, lambda _: None)     # kept here, sent with the next change

    @Slot(str, "QVariant")
    def setSetting(self, key, value):
        value = _plain(value)
        was = self._settings.get(key)
        if key not in SETTINGS or was == value:
            return
        self._settings = {**self._settings, key: value}
        self._keep()
        self._bump()

        def failed(error):
            self._settings = {**self._settings, key: was}
            self._keep()
            self.said.emit(self._t(error))
        if self._open:
            self._go("setting", lambda c: c.set_setting(key, value), None, failed)

    # ---- the days ------------------------------------------------------------------------------------------------
    def _memoize(self, key, make):
        if self._memo_rev != self._rev:
            self._memo, self._memo_rev = {}, self._rev
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def _calendars(self):
        """By id: {href, uri, name, color, free, followed, readonly, shared}"""
        def make():
            out = {}
            for r in self._store.query("SELECT * FROM collections WHERE kind = 'calendar'"):
                extra = self._extra.get(r["href"].rstrip("/") + "/") or {}
                out[r["id"]] = {"id": r["id"], "href": r["href"], "uri": urllib.parse.unquote(r["href"].rstrip("/").split("/")[-1]), "name": r["name"],
                                "color": self._agenda._color(r), "free": bool(extra.get("free")),       # noqa: SLF001
                                "followed": bool(r["readonly"]) and not bool(r["shared"]), "readonly": bool(r["readonly"]), "shared": bool(r["shared"]), "behalf": r["behalf"]}
            return out
        return self._memoize("calendars", make)

    def _items(self, start, n):
        def make():
            cals = self._calendars()
            found = self._agenda.occurrences(start, n)
            for item in found:
                cal = cals.get(item["calendarId"]) or {}
                item["calFree"], item["followed"] = cal.get("free", False), cal.get("followed", False)
                item["calendarName"] = cal.get("name", "")
            return found if self._settings["showDeclined"] else [x for x in found if x.get("myStatus") != "DECLINED"]
        return self._memoize(("items", start, n), make)

    def _days(self, start, n):
        """The days of a range. Read once by blocks of months, so that a week turned costs nothing"""
        first = calplan.monday(start[:8] + "01")
        size = max(98, (calplan.gap(first, start) + n + 13) // 14 * 14)
        return self._memoize(("days", first, size), lambda: calplan.Days(self._items(first, size), ical.local_zone()))

    def _today(self):
        return datetime.now(ical.local_zone()).date().isoformat()

    def _free(self, days, day, least=15):
        return [] if day < self._today() else days.free(day, least, self._prefs["from"] * 60, self._prefs["to"] * 60)

    @Slot(str, int, result="QVariantMap")
    def head(self, start, n):
        """What the days shown hold: {busy, free: how many stretches of two hours or more}"""
        days = self._days(start, n)
        shown = [calplan.plus(start, i) for i in range(n)]
        return {"busy": sum(days.load(d) for d in shown), "free": sum(len(self._free(days, d, 120)) for d in shown if n == 1 or not calplan.weekend(d))}

    @Property("QStringList", notify=changed)
    def mine(self):
        """My addresses: I am not one of « the others »"""
        return sorted(self._sync.addresses)

    @Property(str, constant=True)
    def homeZone(self):
        return getattr(ical.local_zone(), "key", "")

    @Slot(str, str, result=int)
    def zoneShift(self, key, day):
        """How many minutes the clock there is ahead of here, that day at noon"""
        try:
            at = datetime.fromisoformat(day + "T12:00").replace(tzinfo=ical.local_zone())
            return int((at.astimezone(ZoneInfo(key)).utcoffset() - at.utcoffset()).total_seconds() // 60)
        except (ValueError, KeyError, OSError):
            return 0

    @Slot(str, int, result="QVariantList")
    def loads(self, start, n):
        """[{day, load}] of consecutive days"""
        days = self._days(start, n)
        return [{"day": d, "load": days.load(d)} for d in (calplan.plus(start, i) for i in range(n))]

    @Slot(str, result="QVariantMap")
    def horizon(self, anchor):
        """91 days around the one shown: {start, bars: [0–1]}"""
        a = calplan.plus(calplan.monday(anchor), -21)
        days = self._days(a, 91)
        return {"start": a, "bars": [min(1, days.load(calplan.plus(a, i)) / 540) for i in range(91)]}

    @Slot(int, result="QVariantMap")
    def year(self, year):
        """{full: days of 7 hours or more, months: [{first, days: [{day, load, mark, title}]}], marks: [{name, color}]}"""
        def make():
            start = f"{year}-01-01"
            n = calplan.gap(start, f"{year + 1}-01-01")
            days, months, marks, full = self._days(start, n), [], {}, 0
            cals = self._calendars()
            for i in range(n):
                d = calplan.plus(start, i)
                if d.endswith("-01"):
                    months.append({"first": d, "days": []})
                load = days.load(d)
                full += load >= 420
                here = [k for k in days.day(d) if k["allDay"]]
                mark = next((k for k in here if k["followed"]), None) or next((k for k in here if days.first(k) != days.last(k)), None)
                if mark:
                    marks[mark["calendarId"]] = cals.get(mark["calendarId"], {})
                months[-1]["days"].append({"day": d, "load": load, "mark": mark["color"] if mark else "", "title": mark["title"] if mark else ""})
            return {"full": full, "months": months, "marks": [{"name": c.get("name", ""), "color": c.get("color", "")} for c in list(marks.values())[:5]]}
        return self._memoize(("year", year), make)

    @Slot(str, int, result="QVariantList")
    def planning(self, start, n):
        """[{day, load, rows}] of what is to come, with the room between things (calplan.Days.rows) and the tasks due"""
        def make():
            days, out, due = self._days(start, n), [], {}
            for task in self._agenda.tasks(start, n) if self._settings["showTasks"] else []:
                due.setdefault(task["start"][:10], []).append(task)
            for i in range(n):
                d = calplan.plus(start, i)
                rows = days.rows(d, self._prefs["from"] * 60, self._prefs["minutes"])
                for task in due.get(d, []):
                    at = -1 if task["allDay"] else int(task["start"][11:13]) * 60 + int(task["start"][14:16])
                    where = next((k for k, r in enumerate(rows) if r["kind"] == "event" and r["from"] > at), len(rows)) if at >= 0 else sum(r["kind"] == "all" for r in rows)
                    rows.insert(where, {"kind": "task", "item": task, "from": at})
                if rows:
                    out.append({"day": d, "load": days.load(d), "rows": rows})
            return out
        return self._memoize(("planning", start, n, int(time.time() // 60)), make)

    @Slot(str, result="QVariantMap")
    def side(self, day):
        """Beside a day: {count, left, load, free: [[a, z]], sum, best: [a, z], trips: [{…}], next}"""
        days = self._days(day, 1)
        items = [k for k in days.day(day) if not calplan.band(k) and calplan.takes(k)]
        now = time.time()
        left = [k for k in items if k["endTs"] > now] if day == self._today() else items
        free = self._free(days, day)
        return {"count": len(items), "left": len(left), "load": days.load(day), "free": free, "sum": sum(z - a for a, z in free),
                "best": max(free, key=lambda f: f[1] - f[0]) if free else [],
                "trips": [{**k, "leaveTs": k["startTs"] - k["travel"] * 60} for k in left if k.get("travel") and k["startTs"] > now]}

    @Slot(str, int, int, result="QVariantList")
    @Slot(str, int, int, "QVariant", result="QVariantList")
    def freeTimes(self, day, minutes, count, emails=None):
        """[[from, to]] of a day long enough, for the hours proposed under a sentence; for these people too, as far as is known"""
        spans = self._free(self._days(day, 1), day, minutes)
        for a, z in self._busy_all(day, [str(e).lower() for e in _plain(emails) or []]):
            spans = [p for x, y in spans for p in ([[x, y]] if z <= x or a >= y else [[x, a], [z, y]]) if p[1] - p[0] >= minutes]
        return spans[:count]

    @Slot(int, int, result="QVariantList")
    def slots(self, minutes, count):
        """The next free times, in my hours: [{a, z, day, min}] (seconds)"""
        days = self._days(self._today(), 60)
        return days.slots(minutes, count, (self._hours or {}).get("days"))

    def _busy_all(self, day, emails):
        return sorted([a, z] for e in emails for a, z in self._busy_of(e, day) or [])

    @Slot("QVariant", str, result=bool)
    def reading(self, emails, start):
        """Are the days of these people still being asked, for the three weeks that follow?"""
        return any([self._busy_of(str(e).lower(), calplan.plus(start, i)) is False for e in _plain(emails) or [] for i in (0, 7, 14)])

    @Slot(int, str, "QVariant", "QVariant", result="QVariantList")
    def slots3(self, minutes, start, taken, emails):
        """Three days, a time on each: [seconds], none over those already chosen, and free for these people as far as is known"""
        taken, emails = [int(x) for x in _plain(taken) or []], [str(e).lower() for e in _plain(emails) or []]
        start = max(start, calplan.plus(self._today(), 1))
        days = self._days(self._today(), 75)
        busy = {calplan.plus(start, i): self._busy_all(calplan.plus(start, i), emails) for i in range(15 if emails else 0)}
        found = days.slots(minutes, 3 + len(taken), (self._hours or {}).get("days"), start, 15 if emails else 45, 1, busy)
        return [x["a"] for x in found if not any(t < x["z"] and t + minutes * 60 > x["a"] for t in taken)][:3]

    @Slot(result="QVariantList")
    def known(self):
        """The people a sentence can name (« avec Léa »): those met, then the contacts: [{name, email}]"""
        def make():
            out, mine = {}, set(self._sync.addresses)
            for k in self._items(calplan.plus(self._today(), -120), 180):
                for p in k.get("people") or []:
                    if p["name"] and p["email"] not in mine:
                        out.setdefault(p["email"], p["name"])
            for row in self._store.query("SELECT name, emails FROM contacts WHERE emails NOT IN ('', '[]') AND name != '' ORDER BY sort_key LIMIT 2000"):
                for email in json.loads(row["emails"])[:1]:
                    out.setdefault(email.lower(), row["name"])
            return [{"name": name, "email": email} for email, name in list(out.items())[:1500]]
        return self._memoize("known", make)

    @Slot(str, str, int, int, result=int)
    def personFree(self, email, day, a, z):
        """1: free then, 0: busy, -1: not known (or being asked; changed says when)"""
        busy = self._busy_of(email.lower(), day)
        return -1 if busy is None or busy is False else int(not any(x < z and y > a for x, y in busy))

    @Slot(str, result=int)
    def trip(self, place):
        """The minutes I take to go there, once said for this place"""
        return int((self._prefs.get("trips") or {}).get(place.strip()[:120]) or 0) if place else 0

    @Slot(str, result="QVariantList")
    def places(self, text):
        """Where one could go, for the place of an event: my address first, then the places already used, the most frequent first"""
        def make():
            count = {}
            for k in self._items(calplan.plus(self._today(), -400), 600):
                place = " ".join((k.get("location") or "").split())
                if place and not place.lower().startswith(("http://", "https://")):
                    count[place] = count.get(place, 0) + 1
            return sorted(count, key=lambda x: (-count[x], x.casefold()))
        words, mine = fold(text).split(), self._prefs.get("place") or ""
        found = ([mine] if mine else []) + [x for x in self._memoize("places", make) if x != mine]
        return [x for x in found if x != text.strip() and all(w in fold(x) for w in words)][:6]

    @Slot(int, bool, result="QVariantList")
    def alarms(self, calendar_id, all_day):
        """The reminder of a new event of this calendar: [« 10 »], minutes before (all day: before midnight, « -540 » is 9:00)"""
        cal = self.calendar(calendar_id) if calendar_id else {}
        value = cal.get("alarmDay" if all_day else "alarm")
        if value in (None, ""):
            value = self._settings.get("defaultReminderFullDay" if all_day else "defaultReminderPartDay")
        try:
            return [str(-round(int(value) / 60))]
        except (TypeError, ValueError):
            return []

    @Slot("QVariant", "QVariant", str, result="QVariantList")
    def under(self, a, z, but):
        """The titles of what already stands at that moment (seconds)"""
        a, z = int(a), int(z)
        day = datetime.fromtimestamp(a, ical.local_zone()).date().isoformat()
        n = calplan.gap(day, datetime.fromtimestamp(z, ical.local_zone()).date().isoformat()) + 1
        return [k["title"] for k in self._days(day, n).clash(a, z, but)]

    @Slot(result=int)
    def fullDays(self):
        """Days still to come this week with little air left (6 h 30 or more)"""
        today = self._today()
        a = calplan.monday(today)
        days = self._days(a, 7)
        return sum(days.load(d) >= 390 for d in (calplan.plus(a, i) for i in range(7)) if d >= today)

    # ---- a new event, and what is put beside one ---------------------------------------------------------------
    @Property(int, notify=changed)
    def newCalendar(self):
        """Where a new event goes, as in the browser: the calendar chosen in the settings, else the last one used, else the main one"""
        mine = {c["uri"]: i for i, c in self._calendars().items() if not c["readonly"] and not c["behalf"]}
        for uri in (self._prefs.get("defCal"), self._prefs.get("lastCal")):
            if uri and uri in mine:
                return mine[uri]
        return self._agenda.lastCalendar or self._agenda.defaultCalendar

    @Slot(int)
    def used(self, calendar_id):
        uri = self.uriOf(calendar_id)
        if uri and uri != self._prefs.get("lastCal"):
            self.setPref("lastCal", uri)

    @Slot(result="QVariantList")
    def tags(self):
        """The categories already used, the most frequent first; the usual ones while there are few"""
        def make():
            count = {}
            for k in self._items(calplan.plus(self._today(), -200), 400):
                for tag in k.get("tags") or []:
                    count[tag] = count.get(tag, 0) + 1
            used = sorted(count, key=lambda t: (-count[t], t.casefold()))[:16]
            here = {fold(t) for t in used}
            return used + [t for t in self._t("usualTags").split("|") if fold(t) not in here][:max(0, 15 - len(used))]
        return self._memoize("tags", make)

    @Slot(str, str, result=int)
    def find(self, kind, text):
        """Things of the other apps, to put beside an event: found(number, [{title, sub, url, …}], why)"""
        self._ornis += 1
        number, text = self._ornis, text.strip()
        words = fold(text).split()

        def fits(title):
            return all(w in fold(title) for w in words)
        if kind in ("task", "event"):
            if kind == "task":
                remote = self._cloud()
                rows = [{"title": data.get("title") or "", "sub": row["name"] or "",
                         "url": remote.app("orneos_tasks", "/t/" + calcloud.enc(row["uid"])) if remote else "orneos://task/" + row["uid"]} for row, data in self._agenda._task_rows()   # noqa: SLF001
                        if not data.get("done") and fits(data.get("title") or "")][:40]
            else:
                soon = self._agenda.search(text)[:20] if text else sorted(self._items(self._today(), 14), key=lambda k: k["startTs"])[:40]
                rows = [{"title": k["title"], "startTs": k["startTs"], "allDay": k["allDay"], "start": k["start"], "url": self._event_url(k["eventId"], k)} for k in soon]
            QTimer.singleShot(0, lambda: self.found.emit(number, rows, ""))
            return number

        def work(c):
            if kind == "note":
                return [{"title": x.get("title") or "", "sub": x.get("category") or "", "url": c.app("orneos_notes", f"/n/{x['id']}")} for x in c.notes() if fits(x.get("title") or "")][:40]
            if kind == "card":
                return [{"title": x.get("title") or "", "sub": x.get("board") or x.get("boardTitle") or "", "url": c.app("kanban", f"/board/{x.get('boardId')}/card/{x.get('id')}")}
                        for x in c.open_cards(text)][:40]
            if kind == "meet":
                return [x for x in c.rooms() if fits(x["title"])][:40]
            if kind == "folder":
                return c.folder(text or "/")
            return c.search({"mail": "mail", "contact": "contacts", "file": "files"}[kind], text, 30 if kind == "file" else 15) if text else []
        self._go(f"find{number}", work, lambda rows: self.found.emit(number, rows, ""), lambda error: self.found.emit(number, [], self._t(error)))
        return number

    def _event_url(self, event_id, occ=None):
        """The address of an event; of one date of a series, that date (« ?d= », as the web writes it)"""
        day = "" if not occ or not occ.get("recurring") else str(occ["start"])[:10] if occ["allDay"] else str(int(occ["startTs"] * 1000))
        remote = self._cloud()
        rows = self._store.query("SELECT uid FROM events WHERE id = ?", (event_id,))
        return remote.link("/event/" + calcloud.enc(rows[0]["uid"])) + (f"?d={day}" if day else "") if rows and remote else ""

    @Slot(int, result=str)
    def boardUrl(self, board):
        remote = self._cloud()
        return remote.app("kanban", f"/board/{board}") if remote else ""

    @Slot("QVariantList", result=int)
    def sendFiles(self, paths):
        """Files of this computer into the Drive (the folder of the settings): found(number, [{url, name, type, id, path}], why)"""
        self._ornis += 1
        number = self._ornis
        files = [Path(QUrl(str(p)).toLocalFile() if str(p).startswith("file:") else str(p)) for p in paths]

        def work(c):
            return [c.send_file(self._settings.get("attachmentsFolder") or "/Calendar", f.name, mimetypes.guess_type(f.name)[0] or "", f.read_bytes()) for f in files if f.is_file()]
        self._go(f"send{number}", work, lambda rows: self.found.emit(number, rows, ""), lambda error: self.found.emit(number, [], self._t(error)))
        return number

    @Slot("QVariantList", result=int)
    def openFiles(self, files):
        """Links anybody can open, for files whose guests must read them: found(number, [{…, url}], why)"""
        self._ornis += 1
        number, files = self._ornis, [dict(f) for f in files]
        self._go(f"link{number}", lambda c: [{**f, "url": c.share_file(f["path"]) or f["url"]} for f in files],
                 lambda rows: self.found.emit(number, rows, ""), lambda error: self.found.emit(number, [], self._t(error)))
        return number

    # ---- invitations: my own day under each --------------------------------------------------------------------
    @Slot(result="QVariantList")
    def invites(self):
        def make():
            out = []
            for inv in self._agenda.invitations("new"):
                info = self._agenda.details(inv["eventId"], inv["rid"])
                if not info:
                    continue
                day = str(info["start"])[:10]
                days = self._days(day, 1)
                me = next((k for k in days.day(day) if k["eventId"] == inv["eventId"] and k["rid"] == inv["rid"]), None)
                others = [k for k in days.day(day) if calplan.takes(k) and k["eventId"] != inv["eventId"]]
                hits = days.clash(me["startTs"], me["endTs"], me["key"]) if me and not me["allDay"] else []
                length = round((me["endTs"] - me["startTs"]) / 60) if me else 60
                rather = self._free(days, day, length)[:1] if hits else []
                out.append({**inv, "day": day, "notes": info.get("description", ""), "guests": len(info.get("attendees") or []), "meet": info.get("meet", ""),
                            "calendarColor": inv["color"], "span": days.within(me, day) if me and not me["allDay"] else [], "minutes": length,
                            "startTs": me["startTs"] if me else 0, "endTs": me["endTs"] if me else 0,
                            "strip": [{"from": days.within(k, day)[0], "to": days.within(k, day)[1], "title": k["title"], "color": k["ownColor"] or k["color"]}
                                      for k in others if not calplan.band(k)],
                            "bands": [k["title"] for k in others if calplan.band(k)][:2], "hits": [k["title"] for k in hits][:2], "rather": rather[0][0] if rather else -1})
            return out
        return self._memoize("invites", make)

    @Slot(result="QVariantList")
    def waiting(self):
        """What I organise in the next 60 days and still wait an answer for"""
        def make():
            out, seen = [], set()
            mine = set(self._sync.addresses)
            for k in self._items(self._today(), 61):
                if k["eventId"] in seen or not k["movable"] or not k.get("others") or k.get("look") == "cancelled" or k["startTs"] < time.time():
                    continue
                info = self._agenda.details(k["eventId"], k["rid"])
                guests = [g for g in info.get("attendees") or [] if g["email"] not in mine]
                late = [{"email": g["email"], "name": g.get("name") or g["email"]} for g in guests if g.get("status") in ("NEEDS-ACTION", "", None)]
                if late:
                    seen.add(k["eventId"])
                    out.append({**k, "late": late, "yes": sum(g.get("status") == "ACCEPTED" for g in guests)})
            return out[:15]
        return self._memoize("waiting", make)

    # ---- where the time goes ---------------------------------------------------------------------------------------
    def _count(self, a, z):
        def make():
            n = calplan.gap(a, z) + 1
            days, cal, who, what = self._days(a, n), {}, {}, {}
            week, seen = [0] * 7, [0] * 7
            total = {"sum": 0, "others": 0, "meet": 0, "trips": 0, "n": 0, "evening": 0}
            full = None

            def add(table, key, minutes, **x):
                row = table.setdefault(key, {"m": 0, "n": 0, **x})
                row["m"] += minutes
                row["n"] += 1
            for i in range(n):
                d = calplan.plus(a, i)
                load, wd = days.load(d), datetime.fromisoformat(d).weekday()
                seen[wd] += 1
                week[wd] += load
                if load and (full is None or load > full["m"]):
                    full = {"d": d, "m": load}
                for k in days.day(d):
                    if k["allDay"] or not calplan.takes(k) or k["followed"]:
                        continue
                    s = days.within(k, d)
                    m = s[1] - s[0]
                    if m >= 1440:
                        continue
                    total["sum"] += m
                    total["n"] += 1
                    add(cal, k["calendarId"], m, name=k["calendarName"], color=k["color"])
                    people = k.get("people") or []
                    if people or k.get("meet"):
                        total["others"] += m
                    if k.get("meet"):
                        total["meet"] += m
                    if days.first(k) == d:
                        total["trips"] += k.get("travel", 0)
                    total["evening"] += max(0, s[1] - max(s[0], 1200))
                    if len(people) <= 15:
                        for p in people:
                            add(who, p["email"], m, name=p["name"] or p["email"], email=p["email"])
                    add(what, fold(k["title"]), m, name=k["title"], eventId=k["eventId"], rid=k["rid"], start=k["start"])

            def top(table, count):
                return sorted(table.values(), key=lambda x: -x["m"])[:count]
            return {**total, "full": full or {}, "cal": top(cal, 12), "who": top(who, 8), "what": top(what, 8), "wk": [w / s if s else 0 for w, s in zip(week, seen)]}
        return self._memoize(("time", a, z), make)

    @Slot(str, str, result="QVariantMap")
    def time(self, a, z):
        now, n = self._count(a, z), calplan.gap(a, z) + 1
        before = self._count(calplan.plus(a, -n), calplan.plus(a, -1))["sum"]
        return {**now, "before": before, "delta": round((now["sum"] - before) / before * 100) if before else 0}

    # ---- when the others are free ------------------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def often(self):
        """Who I meet most, for one touch in « Trouver un moment »"""
        def make():
            table, mine = {}, set(self._sync.addresses)
            for k in self._items(calplan.plus(self._today(), -120), 180):
                for p in k.get("people") or []:
                    if p["email"] not in mine:
                        row = table.setdefault(p["email"], {"email": p["email"], "name": "", "n": 0})
                        row["n"] += 1
                        row["name"] = row["name"] or p["name"]
            return sorted(table.values(), key=lambda x: -x["n"])[:12]
        return self._memoize("often", make)

    def _ask_people(self):
        client = self._sync.client()
        mine = sorted(a for a in self._sync.addresses if "@" in a)
        wait, self._people_wait = self._people_wait, {}
        zone = ical.local_zone()
        for week, emails in wait.items():
            emails = sorted(emails)
            a = datetime.fromisoformat(week).replace(tzinfo=zone)
            z = datetime.fromisoformat(calplan.plus(week, 7)).replace(tzinfo=zone)

            def run(week=week, emails=emails, a=a, z=z):
                found = None
                for me in mine if client is not None else []:
                    try:
                        found = client.freebusy(me, emails, a.astimezone(timezone.utc), z.astimezone(timezone.utc))
                        break
                    except Exception:  # noqa: BLE001 - not this address of mine, offline, a server without scheduling
                        continue

                def stamp(text):
                    return int(datetime.strptime(text[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).timestamp())

                def done():
                    for email in emails:
                        spans = (found or {}).get(email)
                        self._people_busy[(email, week)] = (time.time(), None if spans is None else [(stamp(x), stamp(y)) for x, y in spans if len(x) >= 15 and len(y) >= 15])
                    self._bump()
                self._main.emit(done)
            threading.Thread(target=run, daemon=True, name="plume-freebusy").start()

    def _busy_of(self, email, day):
        """[[from, to]] minutes; None when the cloud does not know, False while it is asked"""
        week = calplan.monday(day)
        hit = self._people_busy.get((email, week))
        if hit is None or time.time() - hit[0] > BUSY_KEEP:
            self._people_wait.setdefault(week, set()).add(email)
            if not self._busy_timer.isActive():
                self._busy_timer.start()
            if hit is None:
                return False
            self._people_busy[(email, week)] = (time.time(), hit[1])
        if hit[1] is None:
            return None
        days = calplan.Days([], ical.local_zone())
        a, z = days.at(day, 0), days.at(calplan.plus(day, 1), 0)
        return [[0 if x <= a else round((x - a) / 60), 1440 if y >= z else round((y - a) / 60)] for x, y in hit[1] if x < z and y > a]

    @Slot(str, "QVariant", int, str, result="QVariantMap")
    def team(self, day, emails, minutes, but):
        """The working week of a day, everybody side by side, as on the web: {from, to, days, rows: [{email (« »: me), days: [{state: ok | unknown |
        reading, busy: [{a, z, title, color, key}]}]}], common: [{day, a, z}], best: [{day, min, lunch}] (one a day, three at most), starts:
        {day: [the hours it can begin at]}, unknown: how many whose agenda is not known, now: minutes of today, waiting}.
        Monday to Friday, and the days of the week-end one works, or where the event being moved stands.
        but: the event being moved, which does not count against itself"""
        emails = [str(e).lower() for e in (_plain(emails) or [])]
        monday, today = calplan.monday(day), self._today()
        days = self._days(monday, 7)
        week = [calplan.plus(monday, i) for i in range(7)]
        hours = (self._hours or {}).get("days") or {}
        moved = next((k for d in week for k in days.day(d) if k["key"] == but), None) if but else None
        shown = [d for i, d in enumerate(week) if i < 5 or hours.get(calcloud.WEEK[i]) or (moved and days.first(moved) == d)]
        low, high = min(self._prefs["from"], 9) * 60, max(self._prefs["to"], 18) * 60
        mine = []
        for d in shown:
            busy = []
            for k in days.day(d):
                if k["allDay"] or not calplan.takes(k) or k["key"] == but:
                    continue
                a, z = days.within(k, d)
                busy.append({"a": a - (k.get("travel", 0) if days.first(k) == d else 0), "z": z, "title": k["title"], "color": k["ownColor"] or k["color"], "key": k["key"]})
            mine.append({"state": "ok", "busy": busy})
        rows = [{"email": "", "days": mine}]
        for email in emails:
            row = []
            for d in shown:
                busy = self._busy_of(email, d)
                own = days.within(moved, d) if moved and days.first(moved) == d else None
                row.append({"state": "unknown" if busy is None else "reading" if busy is False else "ok",
                            "busy": [{"a": a, "z": z, "title": "", "color": "", "key": ""} for a, z in busy or [] if [a, z] != own]})
            rows.append({"email": email, "days": row})
        common, best, starts = [], [], {}
        for i, d in enumerate(shown):
            if d < today:
                continue
            taken = sorted((b["a"], b["z"]) for r in rows for b in r["days"][i]["busy"])
            here = []
            for s0, e0 in (hours.get(calcloud.WEEK[calplan.gap(monday, d)]) or [] if any(hours.values()) else [[540, 1080]]):
                at, end = max(low, s0, -(-days.now_min // 15) * 15 if d == today else 0), min(high, e0)
                for a, z in taken + [(end, end)]:
                    if min(a, end) - at >= minutes:
                        here.append({"day": d, "a": at, "z": min(a, end)})
                    at = max(at, z)
            common += here
            starts[d] = [m for c in here for m in [c["a"], *range(c["a"] // 30 * 30 + 30, c["z"] - minutes + 1, 30)]]
            if here:
                pick = next((m for c in here for m in range(-(-c["a"] // 30) * 30, c["z"] - minutes + 1, 30)
                             if not 720 <= m < 825 and not (m < 720 and m + minutes > 750)), here[0]["a"])
                best.append({"day": d, "min": pick, "lunch": 720 <= pick < 825})
        return {"from": low, "to": high, "days": shown, "rows": rows, "common": common, "best": best[:3], "starts": starts, "now": days.now_min, "today": today,
                "unknown": sum(any(c["state"] == "unknown" for c in r["days"]) for r in rows),
                "waiting": any(c["state"] == "reading" for r in rows for c in r["days"])}

    # ---- calendars: sharing, public page, their settings ---------------------------------------------------------------
    def _href(self, calendar_id):
        row = self._agenda._collection(calendar_id)     # noqa: SLF001
        return row["href"].rstrip("/") + "/" if row is not None else ""

    @Slot(int, result="QVariantMap")
    def calendar(self, calendar_id):
        self._read("cals")
        extra = self._extra.get(self._href(calendar_id)) or {}
        remote = self._cloud()
        pub = extra.get("pub", "")
        return {"free": False, "quiet": False, "alarm": None, "alarmDay": None, "shares": [], "source": "", "known": bool(extra), **extra,
                "pubUrl": remote.link(f"/p/{pub}") if remote and pub else "", "embed": f'<iframe width="800" height="620" style="border:0" src="{remote.link(f"/embed/{pub}")}"></iframe>' if remote and pub else "",
                "feed": f"{remote.server}/remote.php/dav/public-calendars/{pub}?export" if remote and pub else ""}

    @Slot(int, str, "QVariant")
    def setCalendar(self, calendar_id, key, value):
        """free, quiet, alarm, alarmDay"""
        href, value = self._href(calendar_id), _plain(value)
        if isinstance(value, float):
            value = int(value)
        was = dict(self._extra.get(href) or {})
        self._extra = {**self._extra, href: {**was, key: value}}
        self._bump()

        def failed(error):
            self._extra = {**self._extra, href: was}
            self.said.emit(self._t(error))
        self._go("calendar", lambda c: c.set_calendar(href, {key: value}), lambda _: self._keep(), failed)

    def _calendar_change(self, what, calendar_id, work):
        def run(c):
            work(c, self._href(calendar_id))
            return c.calendars()[0]

        def done(cals):
            self._extra = cals
            self._keep()
            self.done.emit(what, {"calendarId": calendar_id})
        self._go(what, run, done)
        self._bump()                                # « Enregistrement… »

    @Slot(int, str, bool)
    def share(self, calendar_id, who, write):
        self._calendar_change("share", calendar_id, lambda c, href: c.share(href, who, write))

    @Slot(int, str)
    def unshare(self, calendar_id, who):
        self._calendar_change("share", calendar_id, lambda c, href: c.unshare(href, who))

    @Slot(int, bool)
    def publish(self, calendar_id, on):
        self._calendar_change("publish", calendar_id, lambda c, href: c.publish(href, on))

    @Slot(str)
    def sharees(self, text):
        """done("sharees", {text, list})"""
        if len(text.strip()) < 2:
            self.done.emit("sharees", {"text": text, "list": []})
            return
        uid = self._uid()
        self._go("sharees", lambda c: c.sharees(text.strip()),
                 lambda found: self.done.emit("sharees", {"text": text, "list": [x for x in found if not (x["type"] == "user" and x["id"] == uid)]}))

    @Slot("QVariant", str)
    def exportCalendars(self, ids, path):
        """One .ics of these calendars, written on this computer"""
        hrefs = [self._href(int(i)) for i in _plain(ids)]
        if path.startswith("file:"):
            from PySide6.QtCore import QUrl  # noqa: PLC0415
            path = QUrl(path).toLocalFile()

        def run(c):
            text, count = ical.joined([c.export(h) for h in hrefs if h])
            with open(path, "w", encoding="utf-8", newline="") as out:
                out.write(text)
            return count
        self._go("export", run, lambda count: self.done.emit("export", {"count": count, "path": path}))

    @Slot(str)
    def exportAll(self, folder):
        """Each of my calendars in its own .ics, in this folder; a file already there is left alone"""
        root = QUrl(folder).toLocalFile() if folder.startswith("file:") else folder
        mine = [(c["name"], self._href(i)) for i, c in self._calendars().items() if not c["followed"] and not c["behalf"]]

        def run(c):
            for name, href in mine:
                base = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name).strip(" .")[:100] or "Agenda"
                text, n = c.export(href), 1
                while os.path.exists(path := os.path.join(root, base + (f" ({n})" if n > 1 else "") + ".ics")):
                    n += 1
                with open(path, "x", encoding="utf-8", newline="") as out:
                    out.write(text)
            return len(mine)
        self._go("exportAll", run, lambda count: self.done.emit("exportAll", {"count": count}))

    # ---- files brought in: read, shown, then written without a word to anybody --------------------------------
    @Slot("QVariantList", bool)
    def readFiles(self, paths, more):
        """done("read", {files: [{name, label, events, tasks, bad}], events, tasks, twins, one}); more: with those read before"""
        files = [Path(QUrl(str(p)).toLocalFile() if str(p).startswith("file:") else str(p)) for p in paths]
        before = self._files if more else []

        def run():
            found = before + [calimport.read(f) for f in files]

            def end():
                self._files = found
                items = self._file_items()
                here = {r["uid"] for r in self._store.query("SELECT uid FROM events")}
                one = items[0] if len(items) == 1 and not items[0]["todo"] else None
                self.done.emit("read", {
                    "files": [{"name": f["name"], "label": f["label"], "bad": f["bad"], "events": sum(not x["todo"] for x in f["items"]), "tasks": sum(x["todo"] for x in f["items"])} for f in found],
                    "events": sum(not x["todo"] for x in items), "tasks": sum(x["todo"] for x in items), "twins": sum(not x["todo"] and x["uid"] in here for x in items),
                    "one": {"title": one["title"], **self._shown(one["ics"])} if one else {}})
            self._main.emit(end)
        threading.Thread(target=run, daemon=True, name="plume-agenda-read").start()

    def _file_items(self):
        out, seen = [], set()
        for f in self._files:
            for x in f["items"]:
                if (x["todo"], x["uid"]) not in seen:
                    seen.add((x["todo"], x["uid"]))
                    out.append(x)
        return out

    @staticmethod
    def _shown(ics):
        info = ical.details(ics, "", set())
        return {k: info.get(k) or "" for k in ("start", "end", "location", "organizerName", "organizer")} | {"allDay": bool(info.get("allDay"))}

    @Slot(int, str, bool)
    def bringIn(self, calendar_id, name, replace):
        """Into this calendar (0: a new one, called name); replace: what is there already takes what the file says. By small
        lots, so that the window keeps moving: done("importing", {n, k}) then done("imported", {n, k, first, calendarId})"""
        items = self._file_items()
        tasks = [x for x in items if x["todo"]]
        new = not calendar_id
        if new:
            taken = {c["color"].upper() for c in self._calendars().values()}
            colors = ("#4F72E8", "#2F9D86", "#B0559D", "#3A93B5", "#F0A202", "#D9512F", "#7A5CC7", "#5B8C2A")
            self._brought_as = (name.strip() or self._t("imported"), next((c for c in colors if c not in taken), colors[0]), bool(tasks))
            calendar_id = self._agenda.createCalendar(*self._brought_as)
        target = self._agenda._collection(calendar_id)     # noqa: SLF001
        if target is None or target["readonly"]:
            self.failed.emit("imported", self._t("errForbidden"))
            return
        here = {r["uid"]: r["id"] for r in self._store.query("SELECT id, uid FROM events")}
        events = [x for x in items if not x["todo"] and (replace or x["uid"] not in here)]
        self._brought = []                          # what « Annuler » takes back: (collection, href, the text before, the text brought)
        self._brought_new = calendar_id if new else 0
        state = {"at": 0, "n": 0, "first": 0}

        def lot():
            for x in events[state["at"]:state["at"] + 40]:
                old = self._agenda._event(here[x["uid"]]) if x["uid"] in here else None      # noqa: SLF001
                home = self._agenda._collection(old["collection_id"]) if old is not None else target      # noqa: SLF001
                if home is None or home["readonly"]:
                    continue
                safe = re.sub(r"[^\w.@-]", "_", x["uid"], flags=re.A)[:180]
                href = old["href"] if old is not None else target["href"] + safe + ".ics"
                if self._sync.save_event(home["id"], href, x["ics"], old["etag"] if old is not None else "", quiet=True, tell=False):
                    self._brought.append((home["id"], href, old["ics"] if old is not None else "", x["ics"]))
                    state["n"] += 1
                    if x["startTs"] > time.time() - 86400 and (not state["first"] or x["startTs"] < state["first"]):
                        state["first"] = x["startTs"]
            state["at"] += 40
            if state["at"] < len(events):
                self.done.emit("importing", {"n": state["at"], "k": len(events)})
                QTimer.singleShot(0, lot)
                return
            self._files = []
            self._agenda.setEnabled(calendar_id, True)
            self._agenda._bump()                    # noqa: SLF001
            first = state["first"] or max((x["startTs"] for x in events), default=0)
            self.done.emit("imported", {"n": state["n"], "k": len(events), "calendarId": calendar_id, "first": datetime.fromtimestamp(first, ical.local_zone()).date().isoformat() if first else ""})
            self._bringing_tasks = bool(tasks)
            if tasks:
                self._bring_tasks(tasks, target["href"])
        lot()

    def _bring_tasks(self, tasks, href):
        lists = self._agenda.taskLists()

        def run(c):
            home = next((x["href"].rstrip("/") + "/" for x in lists if not x["readonly"] and not x["board"]), "") or href
            for x in tasks:
                safe = re.sub(r"[^\w.@-]", "_", x["uid"], flags=re.A)[:180]
                c.write(home + safe + ".ics", x["ics"])
        self._go("tasks", run)

    @Slot()
    def undoImport(self):
        for home, href, before, _ in reversed(self._brought):
            if before:
                self._sync.save_event(home, href, before, None, quiet=True, tell=False)
            else:
                self._sync.delete("events", home, href, None, quiet=True)
        if self._brought_new > 0:                   # the calendar made for it goes too, unless something else is in it since
            left = self._store.query("SELECT COUNT(*) AS n FROM events WHERE collection_id = ?", (self._brought_new,))[0]["n"]
            self._agenda.setEnabled(self._brought_new, False)
            if not left and not self._bringing_tasks:
                self._agenda.deleteCalendar(self._brought_new)
                self._brought_new = -1
        self._agenda._bump()                        # noqa: SLF001

    @Slot()
    def redoImport(self):
        if self._brought_new == -1:
            self._brought_new = self._agenda.createCalendar(*self._brought_as)
            home = self._agenda._collection(self._brought_new)      # noqa: SLF001
            self._brought = [(home["id"], home["href"] + href.rsplit("/", 1)[-1], before, ics) for _, href, before, ics in self._brought]
        elif self._brought_new:
            self._agenda.setEnabled(self._brought_new, True)
        for home, href, _, ics in self._brought:
            self._sync.save_event(home, href, ics, None, quiet=True, tell=False)
        self._agenda._bump()                        # noqa: SLF001

    @Property("QVariantMap", notify=changed)
    def followed(self):
        """The calendars followed: {address of the source: my calendar}"""
        return {x["source"]: i for i, c in self._calendars().items() for x in (self._extra.get(c["href"].rstrip("/") + "/") or {},) if c["followed"] and x.get("source")}

    @Slot(bool)
    def birthdays(self, on):
        self._go("birthdays", lambda c: c.birthdays(on), lambda _: (self._agenda.refresh(), self.said.emit(self._t("birthdaysComing" if on else "birthdaysOff"))))

    # ---- me ------------------------------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=changed)
    def profile(self):
        """{def, owners}"""
        return self._got.get("profile") or {"def": "", "owners": []}

    @Property("QVariantMap", notify=changed)
    def hours(self):
        return self._hours or {"zone": "", "days": {}}

    @Slot("QVariant")
    def setHours(self, days):
        days = {k: sorted([int(a), int(z)] for a, z in v) for k, v in (_plain(days) or {}).items()}
        if any(z <= a for spans in days.values() for a, z in spans):
            self.failed.emit("hours", self._t("hoursOdd"))
            return
        zone = ical.zone_key()

        def done(_):
            self._hours = {"zone": zone, "days": days}
            self._keep()
            self.said.emit(self._t("hoursKept"))
            self.done.emit("hours", {})
        self._go("hours", lambda c: c.set_hours(days, zone, ical.zone_text(zone)), done)

    @Slot("QVariant")
    def setAbsence(self, fields):
        """{from, to, status, message}, or nothing: back"""
        fields = _plain(fields) or {}
        if fields and not str(fields.get("status") or "").strip():
            fields = {**fields, "status": self._t("awayShortPh")}

        def done(_):
            self._got["absence"] = {"firstDay": fields["from"], "lastDay": fields["to"], "status": fields["status"], "message": fields["message"]} if fields else None
            self.said.emit(self._t("awayKept" if fields else "awayStopped"))
            self.done.emit("absence", {})
            self._agenda.refresh()
        self._go("absence", lambda c: c.set_absence(fields), done)

    @Slot("QVariant")
    def setHelpers(self, people):
        people = [dict(p) for p in _plain(people) or []]
        was = self._got.get("helpers")
        self._got["helpers"] = people
        self._bump()

        def failed(error):
            self._got["helpers"] = was
            self.said.emit(self._t(error))
        self._go("helpers", lambda c: c.set_helpers(people), None, failed)

    @Slot(str)
    def leaveOwner(self, uid):
        self._go("leave", lambda c: c.leave_owner(uid), lambda _: (self._read("profile", True), self._agenda.refresh()))

    @Slot(str)
    def setInviteCalendar(self, uri):
        profile = dict(self.profile)
        self._got["profile"] = {**profile, "def": uri}
        self._bump()
        self._go("default", lambda c: c.set_default(uri))

    @Slot(int, result=str)
    def uriOf(self, calendar_id):
        return (self._calendars().get(calendar_id) or {}).get("uri", "")

    @Slot(int, result=str)
    def davOf(self, calendar_id):
        c = self._cloud()
        return c.server + self._href(calendar_id) if c is not None else ""

    @Slot(str, result=str)
    def davAddress(self, kind):
        c = self._cloud()
        return "" if c is None else c.server + calcloud.DAV + ("/principals/users/" + calcloud.enc(c.uid) + "/" if kind == "apple" else "")

    # ---- the trash -----------------------------------------------------------------------------------------------------
    @Slot(str)
    def restore(self, href):
        item = next((x for x in self._got.get("trash") or [] if x["href"] == href), None)
        if item is None:
            return
        self._without("trash", item)
        self._go("restore", lambda c: c.restore(item), lambda _: (self.said.emit(self._t("restored", t=item["title"] or self._t("untitled"))), self._agenda.refresh(),
                                                                  self._read("trash", True)), self._back("trash", item))

    @Slot(str)
    def purge(self, href):
        """One thing for good, or everything (« »)"""
        items = [x for x in self._got.get("trash") or [] if not href or x["href"] == href]
        self._got["trash"] = [x for x in self._got.get("trash") or [] if x not in items]
        self._bump()

        def run(c):
            left = []
            for item in items:
                try:
                    c.purge(item)
                except calcloud.Refused:
                    left.append(item)
            return left

        def done(left):
            if left:
                self._got["trash"] = left
                self.said.emit(self._t("notErased_one" if len(left) == 1 else "notErased_other", n=len(left)))
            elif not href:
                self.said.emit(self._t("trashEmpty"))
            self._read("trash", True)
        self._go("purge", run, done)

    def _without(self, what, item):
        self._got[what] = [x for x in self._got.get(what) or [] if x is not item]
        self._bump()

    def _back(self, what, item):
        def run(error):
            self._got[what] = [item] + list(self._got.get(what) or [])
            self.said.emit(self._t(error))
        return run

    # ---- polls ---------------------------------------------------------------------------------------------------------
    @Property(int, notify=changed)
    def openPolls(self):
        now = time.time()
        return sum(any(self._ts(d["date"]) > now for d in p.get("dates") or []) for p in self._got.get("polls") or [])

    @staticmethod
    def _ts(text):
        try:
            return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
        except ValueError:
            return 0

    @Slot(result="QVariantMap")
    def polls(self):
        """{state, why, list}: each poll with its dates in order, the best one, my own agenda at each"""
        got = self.page("polls")
        now, out, remote = time.time(), [], self._cloud()
        for p in got["list"]:
            people = [{"id": x.get("id"), "email": (x.get("address") or "").lower(), "name": x.get("name") or x.get("address") or "", "said": x.get("status") == "R",
                       "optional": x.get("attendance") == "O", "url": remote.link("/vote/" + str(x.get("token"))) if remote else ""} for x in p.get("participants") or []]
            votes = {(v.get("participant"), v.get("date")): v.get("vote") for v in p.get("votes") or []}
            dates = []
            for d in sorted(p.get("dates") or [], key=lambda d: self._ts(d["date"])):
                a = self._ts(d["date"])
                day = datetime.fromtimestamp(a, ical.local_zone()).date().isoformat()
                hits = [k for k in self._days(day, 2).clash(a, a + p["duration"] * 60) if not k.get("uid") or k["uid"] != p.get("uuid")]
                said = [votes.get((x["id"], d["id"]), "") for x in people]
                score = sum({"Y": 2, "M": 1, "N": -1}.get(v, 0) * (.5 if x["optional"] else 1) for v, x in zip(said, people)) - (1.5 if hits else 0)
                dates.append({"id": d["id"], "ts": a, "past": a < now, "busy": hits[0]["title"] if hits else "", "votes": said, "score": -99 if a < now else score})
            best = max(dates, key=lambda d: d["score"])["id"] if dates and any(x["said"] for x in people) else -1
            out.append({"id": p["id"], "title": p.get("title") or "", "minutes": p.get("duration") or 30, "place": p.get("location") or "", "note": p.get("description") or "",
                        "people": people, "dates": dates, "best": best, "notify": p.get("responseNotify") is not False, "live": any(not d["past"] for d in dates)})
        return {**got, "list": sorted(out, key=lambda p: not p["live"])}

    @Slot("QVariant")
    def savePoll(self, form):
        """form: {id, title, place, note, meet, minutes, people: [{email, name, optional}], slots: [seconds], notify}"""
        f = _plain(form)
        old = next((p for p in self._got.get("polls") or [] if p["id"] == f.get("id")), None)
        mine = set(self._sync.addresses)
        title = f["title"].strip() or self._t("meetingWith", n=self._plume.profile.get("name", ""))

        def run(c):
            place, note = f["place"].strip(), (f.get("note") or "").strip()
            if f.get("meet") and "/call/" not in place + note:
                url = c.room(title)
                if place and url:
                    note = (note + "\n" if note else "") + "Meet : " + url
                else:
                    place = place or url
            known = {(x.get("address") or "").lower(): x for x in (old or {}).get("participants") or []}
            dates = {self._ts(d["date"]): d for d in (old or {}).get("dates") or []}
            people = []
            for x in f["people"]:
                email = x["email"].lower()
                if email in mine:
                    continue
                k = known.get(email)
                people.append({"@type": "MeetingProposalParticipant", "name": x.get("name") or email, "address": email, "realm": "E", "status": "P",
                               **({key: k[key] for key in ("id", "status", "realm", "token") if key in k} if k else {}), "attendance": "O" if x.get("optional") else "R"})
            body = {"@type": "MeetingProposal", "title": title, "description": note, "location": place, "duration": int(f["minutes"]), "responseNotify": f.get("notify") is not False, "participants": people,
                    "dates": [{"@type": "MeetingProposalDate", "date": datetime.fromtimestamp(int(s), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00"),
                               **({"id": dates[int(s)]["id"]} if int(s) in dates else {})} for s in sorted(f["slots"])]}
            if old:
                body.update(id=old["id"], uuid=old["uuid"])
            c.save_poll(body)
            return c.polls()

        def done(polls):
            self._got["polls"] = polls
            self.done.emit("poll", {})
            self._agenda.refresh()
        self._go("poll", run, done)

    @Slot(int)
    def removePoll(self, ident):
        item = next((p for p in self._got.get("polls") or [] if p["id"] == ident), None)
        if item is not None:
            self._without("polls", item)
            self._go("removePoll", lambda c: c.remove_poll(ident), lambda _: (self.said.emit(self._t("pollGone")), self._agenda.refresh()), self._back("polls", item))

    @Slot(int, int)
    def closePoll(self, ident, date_id):
        poll = next((p for p in self._got.get("polls") or [] if p["id"] == ident), None)
        date = next((d for d in (poll or {}).get("dates") or [] if d["id"] == date_id), None)
        if date is None:
            return

        def done(_):
            self._without("polls", poll)
            self._agenda.refresh()
            self.done.emit("closePoll", {"ts": self._ts(date["date"])})
        self._go("closePoll", lambda c: c.close_poll(ident, date_id, ical.zone_key()), done)

    # ---- booking pages ---------------------------------------------------------------------------------------------------
    @Property(int, notify=changed)
    def pageCount(self):
        return len(self._pages)

    @Slot(result="QVariantList")
    def pages(self):
        self._read("state")
        remote = self._cloud()
        return [{**calcloud.page_to_form(p, ical.zone_key()), "url": remote.link(f"/book/{p.get('token')}") if remote else ""} for p in self._pages]

    @Slot(result="QVariantMap")
    def blankPage(self):
        hours = (self._hours or {}).get("days") or {}
        days = {k: [list(x) for x in hours.get(k) or []] if any(hours.values()) else [[540, 720], [840, 1080]] if i < 5 else [] for i, k in enumerate(calcloud.WEEK)}
        cals = [c for c in self._calendars().values() if not c["readonly"] and not c["shared"]]
        main = next((c["uri"] for c in cals if c["uri"] == "personal"), cals[0]["uri"] if cals else "personal")
        return {"id": 0, "token": "", "url": "", "name": "", "description": "", "location": "", "pub": True, "cal": main, "busy": [c["uri"] for c in cals if not c["free"]],
                "zone": ical.zone_key(), "days": days, "start": 0, "end": 0, "len": 30, "step": 30, "before": 0, "after": self._prefs["gap"], "notice": 1440, "max": 0, "limit": 60,
                "meet": False}

    def _book_times(self, f, day):
        """The times a page gives on a day, as the cloud works them out: [seconds] (the page's own hours and zone, what my
        calendars hold with the time kept before and after, the notice, the first and last dates)"""
        if not day or day < self._today():
            return []
        zone = ZoneInfo(f["zone"] or ical.zone_key())
        now = time.time()
        least, most = now + f["notice"] * 60, now + f["limit"] * 86400 if f["limit"] else float("inf")

        def at(minutes, on=day):
            return int((datetime.fromisoformat(on).replace(tzinfo=timezone.utc) + timedelta(minutes=minutes)).replace(tzinfo=zone).timestamp())
        # the cloud rounds the opening, and the first moment left, to its own grid: the same here
        grid, step = max(5, round(f["step"] / 5) * 5) * 60, max(1, f["step"]) * 60
        start = max(least, f["start"] + f["notice"] * 60 if f["start"] else 0)
        soon = math.ceil(start / grid) * grid if start % step else start
        uris = {*f["busy"], f["cal"]}
        cals = {i for i, c in self._calendars().items() if c["uri"] in uris}
        taken = [(k["startTs"], k["endTs"]) for k in self._items(calplan.plus(day, -1), 3) if k["calendarId"] in cals and calplan.takes(k)]
        out = []
        for a, z in f["days"].get(calcloud.WEEK[datetime.fromisoformat(day).weekday()]) or []:
            opens = at(a, self._today())
            s = max(at(a) + math.ceil(opens / grid) * grid - opens, soon)
            while s + f["len"] * 60 <= at(z):
                e = s + f["len"] * 60
                if s <= most and not (f["start"] and s < f["start"]) and not (f["end"] and e > f["end"]) \
                        and not any(x < e + f["after"] * 60 and y > s - f["before"] * 60 for x, y in taken):
                    out.append(int(s))
                s += step
        return out

    @Slot("QVariant", str, result="QVariantMap")
    def bookMonth(self, form, month):
        """What the client sees of a page: {day: [seconds]} for the days of a month with a time left"""
        f = _plain(form)
        f = {**f, **{k: int(f.get(k) or 0) for k in ("len", "step", "before", "after", "notice", "limit", "start", "end")}}
        found = {}
        for i in range(31):
            day = calplan.plus(month + "-01", i)
            if day[:7] != month:
                break
            times = self._book_times(f, day)
            if times:
                found[day] = times
        return found

    @Slot(str, result="QVariantList")
    def zones(self, text):
        """Time zones whose name holds these words, mine first: [{key, name, gap: « +2:00 »}]"""
        if self._zones is None:
            self._zones = sorted(z for z in available_timezones() if "/" in z and not z.startswith(("Etc/", "SystemV/", "posix/", "right/", "US/", "Brazil/", "Canada/", "Chile/", "Mexico/")))
        words, now, out = fold(text).split(), datetime.now(timezone.utc), []
        for z in ([ical.zone_key()] + [z for z in self._zones if z != ical.zone_key()]):
            name = z.replace("_", " ")
            if all(w in fold(name) for w in words):
                shift = round(now.astimezone(ZoneInfo(z)).utcoffset().total_seconds() / 60)
                out.append({"key": z, "name": name.split("/")[-1], "region": name.split("/")[0], "gap": ("−" if shift < 0 else "+") + hm(abs(shift))})
                if len(out) == 60:
                    break
        return out

    @Slot("QVariant")
    def savePage(self, form):
        """done("page", the page as kept)"""
        f = _plain(form)
        f = {**f, "name": f["name"].strip() or self._t("bookNew")}

        def done(page):
            kept = [p for p in self._pages if p["id"] != page["id"]]
            at = next((i for i, p in enumerate(self._pages) if p["id"] == page["id"]), len(kept))
            self._pages = kept[:at] + [page] + kept[at:]
            self._keep()
            remote = self._cloud()
            self.done.emit("page", {"new": not f.get("id"), "id": page["id"], "token": page.get("token", ""), "url": remote.link(f"/book/{page.get('token')}") if remote else ""})
        self._go("page", lambda c: c.save_page(f), done)

    @Slot(int)
    def removePage(self, ident):
        def done(_):
            self._pages = [p for p in self._pages if p["id"] != ident]
            self._keep()
            self.said.emit(self._t("pageGone"))
            self.done.emit("removePage", {"id": ident})
        self._go("removePage", lambda c: c.remove_page(ident), done)

    @Slot(result=str)
    def profileUrl(self):
        remote = self._cloud()
        return remote.link("/with/" + calcloud.enc(remote.uid)) if remote else ""

    # ---- links of times sent ---------------------------------------------------------------------------------------------
    @Slot(result="QVariantMap")
    def offers(self):
        got, remote, now = self.page("offers"), self._cloud(), time.time()
        return {**got, "list": [{"id": o["id"], "title": o.get("title") or "", "chosen": o.get("chosen") or 0, "who": o.get("who") or "", "expires": o.get("expires") or 0,
                                 "open": not o.get("chosen") and (o.get("expires") or 0) > now, "left": sum(x > now for x in o.get("times") or []),
                                 "url": remote.link(f"/o/{o['token']}") if remote else ""} for o in got["list"]]}

    @Slot("QVariant")
    def addOffer(self, form):
        """form: {title, place, note, meet, minutes, slots: [seconds], calendarId} → done("offer", {url, title, slots})"""
        f = _plain(form)
        uri = self.uriOf(int(f.get("calendarId") or 0)) or "personal"

        def run(c):
            return c.add_offer({"title": f["title"].strip(), "place": f["place"].strip(), "note": (f.get("note") or "").strip(), "minutes": int(f["minutes"]),
                                "url": c.room(f["title"].strip()) if f.get("meet") else "", "times": sorted(int(s) for s in f["slots"]), "calendar": uri, "zone": ical.zone_key()})

        def done(offer):
            remote = self._cloud()
            self._read("offers", True)
            self.done.emit("offer", {"url": remote.link(f"/o/{offer.get('token')}") if remote else "", "title": f["title"], "slots": sorted(int(s) for s in f["slots"])})
        self._go("offer", run, done)

    @Slot(int)
    def removeOffer(self, ident):
        item = next((o for o in self._got.get("offers") or [] if o["id"] == ident), None)
        if item is not None:
            self._without("offers", item)
            self._go("removeOffer", lambda c: c.remove_offer(ident), None, self._back("offers", item))

    # ---- Ornis: it chooses and words; what can be counted is counted here, and checked again on its answer ---------------
    def _ask(self, kind, text, read):
        """One request → its number; ornisSaid with what `read` made of the answer (None: not what was asked)"""
        prompt = calask.ASK[kind].replace("{lang}", LANG.get(language(), "French")) + "\n\n" + text
        return self._run(lambda account, off: _clean(mailornis.ask(account, calask.SYSTEM, prompt, 180, off, app="orneos-agenda")), read)

    def _run(self, work, read):
        self._ornis += 1
        number, account = self._ornis, self._account()

        def fail(sentence, limit=False):
            self._main.emit(lambda: number in self._stopped or self.ornisFailed.emit(number, sentence, limit))
        if account is None:
            QTimer.singleShot(0, lambda: fail(self._t("orOffline")))
            return number

        def run():
            try:
                answer = work(account, lambda: number in self._stopped)
            except mailornis.Stopped as stop:
                if stop.kind == "cancel":
                    return
                if stop.kind == "quota":
                    back = datetime.fromtimestamp(stop.until, ical.local_zone()) if stop.until else None
                    sentence = self._t("orLimit") + (" " + self._t("orBack", when=self._t("dayAt", d=self._day_word(back.date().isoformat()), t=hm(back.hour * 60 + back.minute))) if back else "")
                    fail(sentence, True)
                else:
                    fail(self._t(stop.kind if stop.kind.startswith("photo") else "orOffline" if stop.kind == "offline" else "orFailed"))
                return
            except Exception as error:      # never a wait without an end; nothing of what was asked is written down
                print(f"plume: agenda, Ornis: {type(error).__name__}", file=sys.stderr)
                fail(self._t("orFailed"))
                return

            def end():
                if number in self._stopped:
                    return
                try:
                    result = read(answer) if answer else None
                except Exception:          # an answer of another shape: said, as no answer
                    result = None
                if result is None:
                    self.ornisFailed.emit(number, self._t("orFailed"), False)
                else:
                    self.ornisSaid.emit(number, result)
            self._main.emit(end)
        threading.Thread(target=run, daemon=True, name="plume-agenda-ornis").start()
        return number

    def _day_word(self, day):
        from PySide6.QtCore import QDate, QLocale  # noqa: PLC0415
        k = calplan.gap(self._today(), day)
        return self._t("today" if k == 0 else "tomorrow").lower() if k in (0, 1) else QLocale(self._plume.locale).toString(QDate.fromString(day, "yyyy-MM-dd"), "dddd d MMMM")

    @Slot(int)
    def stop(self, number):
        self._stopped.add(number)

    def _now_line(self):
        now = datetime.now(ical.local_zone())
        return f"Today: {self._en(now.date().isoformat())}, {hm(now.hour * 60 + now.minute)}"

    @staticmethod
    def _en(day):
        return ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[datetime.fromisoformat(day).weekday()] + " " + day

    @staticmethod
    def _line(days, k, day=None):
        w = None if k["allDay"] else days.within(k, day or days.first(k))
        names = ", ".join((p["name"] or p["email"]) for p in (k.get("people") or [])[:12])
        return ((f"{hm(w[0])}-{hm(w[1])}" if w else "all day") + " " + (k["title"] or "Untitled") + (f", at {k['location']}" if k.get("location") else "") + (f", with {names}" if names else ""))

    @Slot(str, result=int)
    def photo(self, path):
        """What is written on a picture (a poster, a timetable), read by the cloud and not kept there: {text}"""
        def work(account, off):
            reader = QImageReader(QUrl(path).toLocalFile() if path.startswith("file:") else path)
            reader.setAutoTransform(True)
            image = reader.read()
            if image.isNull():
                raise mailornis.Stopped("photoType")
            if max(image.width(), image.height()) > 1800:
                image = image.scaled(1800, 1800, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            image.convertToFormat(QImage.Format.Format_RGB32).save(buffer, "JPG", 86)
            url = "/index.php" + calcloud.OWN + "/ornis/photo"
            status, answer = calcloud.upload(account, url, "photo", "photo.jpg", "image/jpeg", bytes(buffer.data().data()))
            if status in (413, 415):
                raise mailornis.Stopped("photoBig" if status == 413 else "photoType")
            if not isinstance(answer, dict) or not answer.get("task"):
                raise mailornis.blocked(account) if status in (402, 429) else mailornis.Stopped("failed" if status else "offline")
            return mailornis.follow(account, answer["task"], 180, off, f"{url}/{int(answer['task'])}")

        def read(text):
            return {"text": text.strip()}
        return self._run(work, read)

    @Slot(result=str)
    def pastedPhoto(self):
        """A picture copied (a screenshot), kept in a file for Ornis to read; « » when there is none"""
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            return ""
        path = system.CACHE / "agenda-pasted.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path) if image.save(str(path)) else ""

    @Slot(str, result=int)
    def extract(self, text):
        """The events of a text (what a photo says, a pasted programme): {list: [{title, day, to, start, end, place, note, repeat, who}]}"""
        def read(answer):
            rows = _json(answer, "[", "]")
            if not isinstance(rows, list):
                return None
            out = []
            for x in rows[:80]:
                day = _day(x.get("day")) if isinstance(x, dict) else ""
                if not day or not x.get("title"):
                    continue
                a, z, to = _min(x.get("start")), _min(x.get("end")), _day(x.get("end_day"))
                if a is not None and z is not None and z <= a and not to:
                    z += 1440
                out.append({"title": str(x["title"]).strip(), "day": day, "to": to if to > day else "", "start": -1 if a is None else a, "end": -1 if a is None or z is None else z,
                            "place": str(x.get("place") or "").strip(), "note": str(x.get("note") or "").strip(), "repeat": x.get("repeat") if x.get("repeat") in ("daily", "weekly", "monthly", "yearly") else "",
                            "who": [str(w) for w in x.get("who") or []][:12] if isinstance(x.get("who"), list) else []})
            return {"list": out}
        return self._ask("extract", "The text:\n" + text[:AI_LIMIT] + "\n\n" + self._now_line(), read)

    @Slot(str, result=int)
    def lighten(self, start):
        """Moves that would calm the week of this day: {say, moves: [{occ, startTs, endTs}]}, each one checked here"""
        today, zone = self._today(), ical.local_zone()
        first = calplan.first(start, self._prefs["first"])
        if calplan.plus(first, 6) < today:
            first = calplan.first(today, self._prefs["first"])
        days = self._days(first, 7)
        shown = [d for d in (calplan.plus(first, i) for i in range(7)) if d >= today and not (calplan.weekend(d) and not days.day(d))]
        items, text, now = [], [], time.time()
        for d in shown:
            text.append(self._en(d) + ":")
            here = [k for k in days.day(d) if not k["allDay"] and calplan.takes(k)]
            for k in here:
                items.append(k)
                text.append(f"  {len(items)}. {self._line(days, k, d)}{' [with others]' if k.get('others') else ' [alone]'}{' [movable]' if k['startTs'] > now and k['movable'] else ''}")
            if not here:
                text.append("  nothing")
            text.append("  Free: " + (", ".join(f"{hm(a)}-{hm(z)}" for a, z in self._free(days, d, 30)) or "none"))

        def read(answer):
            got = _json(answer, "{", "}")
            if not isinstance(got, dict):
                return None
            out, seen = [], set()
            for m in got.get("moves") or []:
                try:
                    k = items[int(m["event"]) - 1]
                except (KeyError, TypeError, ValueError, IndexError):
                    continue
                d, a = _day(m.get("day")), _min(m.get("start"))
                if not d or a is None or k["key"] in seen or d not in shown or not k["movable"]:
                    continue
                at = days.at(d, a)
                end = at + k["endTs"] - k["startTs"]
                if at < time.time() or at == k["startTs"]:
                    continue
                # checked here, not believed: nothing under it, once what moves has left its place
                if any(q["key"] not in seen for q in days.clash(at, end, k["key"])) or any(o["startTs"] < end and o["endTs"] > at for o in out):
                    continue
                seen.add(k["key"])
                out.append({"occ": k, "startTs": at, "endTs": end, "start": datetime.fromtimestamp(at, zone).strftime("%Y-%m-%dT%H:%M"), "end": datetime.fromtimestamp(end, zone).strftime("%Y-%m-%dT%H:%M")})
            return {"say": str(got.get("say") or "").strip(), "moves": out}
        p = self._prefs
        return self._ask("lighten", "\n".join(text) + f"\n\nThe hours of the person: {hm(p['from'] * 60)}-{hm(p['to'] * 60)}\n{self._now_line()}", read)

    @Slot(str, result=int)
    def dayBrief(self, day):
        days = self._days(day, 1)
        items = days.day(day)
        due = [t["title"] for t in self._agenda.tasks(day, 1) if not t["done"]][:15]
        waiting = [k for k in items if k.get("look") == "ask"]
        text = (f"The day: {self._en(day)}\nAppointments:\n" + ("\n".join("- " + self._line(days, k, day) for k in items) or "none")
                + "\nFree: " + (", ".join(f"{hm(a)}-{hm(z)}" for a, z in self._free(days, day, 30)) or "none") + "\nTasks due: " + ("; ".join(due) or "none")
                + "\nInvitations waiting: " + ("; ".join(self._line(days, k, day) for k in waiting) or "none") + "\n" + self._now_line())
        return self._ask("day", text, lambda s: {"say": s})

    @Slot(str, result=int)
    def answer(self, question):
        """A question about my events: {say, items}"""
        today = self._today()
        days = self._days(calplan.plus(today, -120), 300)
        items = [k for k in self._items(calplan.plus(today, -120), 300)]
        items.sort(key=lambda k: abs(calplan.gap(today, days.first(k))))
        room, kept = AI_LIMIT, []
        for k in items:
            room -= len(self._line(days, k)) + 26
            if room < 0:
                break
            kept.append(k)
        kept.sort(key=lambda k: k["startTs"])

        def read(answer):
            m = re.search(r"EVENTS?\s*:\s*([\d,\s]*)\s*$", answer, flags=re.I)
            used = [int(x) for x in re.findall(r"\d+", m[1])] if m else []
            return {"say": re.sub(r"\n?\s*EVENTS?\s*:.*$", "", answer, flags=re.I | re.S).strip(), "items": [kept[i - 1] for i in used if 0 < i <= len(kept)][:5]}
        lines = "\n".join(f"{i + 1}. {self._en(days.first(k))}, {self._line(days, k)}" for i, k in enumerate(kept))
        return self._ask("answer", f"Events:\n{lines}\n\n{self._now_line()}\n\nQuestion: {question[:400]}", read)

    def _about(self, event_id, rid):
        info = self._agenda.details(event_id, rid)
        day = str(info.get("start", ""))[:10]
        days = self._days(day, 2)
        item = next((k for k in days.day(day) if k["eventId"] == event_id and k["rid"] == rid), None) or next((k for k in days.day(day) if k["eventId"] == event_id), None)
        return info, day, days, item

    @Slot(int, str, str, str, str, result=int)
    def reply(self, event_id, rid, status, other, hint):
        """The word that goes with an answer to an invitation: {say}"""
        info, day, days, item = self._about(event_id, rid)
        if item is None:
            return 0
        said = {"ACCEPTED": "yes", "TENTATIVE": "maybe", "DECLINED": "no"}.get(status, "maybe")
        return self._ask("reply", f"The invitation: {info['title']}, {self._en(day)}, {self._line(days, item)}\nFrom: {info.get('organizerName') or info.get('organizer', '')}\nIts notes: "
                         f"{(info.get('description') or 'none')[:800]}\nThe person answers: {said}" + (f"\nThe person proposes instead: {other}" if other else "")
                         + (f"\nWhat the person wants to say: {hint}" if hint else "") + f"\nThe person is called {self._plume.profile.get('name', '')}", lambda s: {"say": s})

    @Slot(int, str, result=int)
    def writeAgenda(self, event_id, rid):
        """The points to deal with in a meeting: {say}"""
        info, day, days, item = self._about(event_id, rid)
        if item is None:
            return 0
        length = "all day" if item["allDay"] else f"{round((item['endTs'] - item['startTs']) / 60)} minutes"
        related = self._related(item, info)

        def read(answer):
            rows = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "- ", row) for row in answer.split("\n") if re.match(r"\s*[-*•\d]", row)]
            return {"say": "\n".join(rows) or answer}
        return self._ask("agenda", f"The meeting: {self._line(days, item)}, {length}\nIts notes: {(info.get('description') or 'none')[:2500]}\n{related}", read)

    @Slot(int, str, "QVariantList", bool, result=int)
    def prepare(self, event_id, rid, mails, ornis):
        """« Préparer »: near(number, rows) with the mails, notes, cards, tasks and past events around a meeting, then what is
        worth knowing before going: {points, ask} (empty without Ornis). mails: the last exchanges with its guests,
        [{title, who, mid}], as Courrier knows them."""
        info, day, days, item = self._about(event_id, rid)
        if item is None:
            return 0
        words, who, past, tasks = self._around(item, info)
        first = fold(re.split(r"[\s@]", who[0]["name"] or who[0]["email"])[0]) if who else ""
        mails = [dict(m) for m in mails][:3]
        remote = self._cloud()

        def fits(title):
            title = fold(title)
            return any(w in title for w in words) or bool(first) and len(first) > 2 and first in title

        def quiet(run):
            try:
                return run()
            except calcloud.Refused:            # an app that does not answer is left out
                return []

        def work(account, off):
            notes = [n for n in quiet(remote.notes) if fits(n.get("title") or "")][:3] if remote else []
            cards = [c for c in quiet(lambda: remote.open_cards(words[0])) if fits(c.get("title") or "")][:3] if remote and words else []
            rows = ([{"kind": "mail", "title": m.get("title") or "", "sub": m.get("who") or "", "mid": m.get("mid") or ""} for m in mails]
                    + [{"kind": "note", "title": n.get("title") or "", "sub": n.get("category") or self._t("aNote"), "url": remote.app("orneos_notes", f"/n/{n['id']}")} for n in notes]
                    + [{"kind": "task", "title": t["title"], "sub": t["listName"], "url": t["url"]} for t in tasks]
                    + [{"kind": "card", "title": c.get("title") or "", "sub": c.get("board") or c.get("boardTitle") or self._t("aCard"),
                        "url": remote.app("kanban", f"/board/{c.get('boardId')}/card/{c.get('id')}")} for c in cards if all(c.get("title") != t["title"] for t in tasks)]
                    + [{"kind": "event", "title": k["title"], "sub": "", "occ": k} for k in past[-2:][::-1]])
            self._main.emit(lambda: number not in self._stopped and self.near.emit(number, rows))
            if not ornis:
                return "{}"
            full = [quiet(lambda n=n: remote.note(n["id"])) or "" for n in notes[:2]]
            told = "\n".join((
                self._guests(who),
                "Past events: " + ("\n  ".join(f"{str(k['start'])[:10]} {k['title']}" + (f" [notes: {was}]" if was else "") for k, was in before) or "none"),
                "Notes: " + ("\n  ".join(n.get("title", "") + (": " + re.sub(r"\n{2,}", "\n", full[i][:1500]) if i < len(full) and full[i] else "") for i, n in enumerate(notes)) or "none"),
                "Open tasks and cards: " + ("; ".join(f"{r['title']} ({r['sub']})" for r in rows if r["kind"] in ("task", "card")) or "none"),
                "Mails: " + ("; ".join(f"{r['title']} ({r['sub']})" for r in rows if r["kind"] == "mail") or "none"),
                "Files: " + (", ".join(a["name"] for a in info.get("attach") or [] if a.get("name")) or "none")))
            prompt = (calask.ASK["brief"].replace("{lang}", LANG.get(language(), "French"))
                      + f"\n\nThe appointment: {self._en(day)}, {self._line(days, item)}\nIts notes: {(info.get('description') or 'none')[:2500]}\n{told}\n{self._now_line()}")
            return _clean(mailornis.ask(account, calask.SYSTEM, prompt, 180, off, app="orneos-agenda"))

        def read(answer):
            got = _json(answer, "{", "}")
            if not isinstance(got, dict):
                return None
            return {k: [str(v).strip() for v in got.get(k) or [] if str(v).strip()][:n] if isinstance(got.get(k) or [], list) else [] for k, n in (("points", 5), ("ask", 3))}
        before = [(k, re.sub(r"\n+", " / ", (self._agenda.details(k["eventId"], k["rid"]).get("description") or "")[:400])) for k in past]
        number = self._ornis + 1                # the one _run is about to give
        return self._run(work, read)

    def _guests(self, who):
        said = {"ACCEPTED": "comes", "DECLINED": "does not come", "TENTATIVE": "maybe"}
        return "Who comes: " + (", ".join(f"{p['name'] or p['email']} ({said.get(p.get('status'), 'no answer yet')})" for p in who) or "nobody else")

    def _around(self, item, info):
        """What this computer knows about a meeting: the words that count in its title, who comes, the ones before, the tasks that speak of it"""
        words = [w for w in re.split(r"\W+", fold(item["title"])) if len(w) > 3 and w not in EMPTY]
        mine = set(self._sync.addresses)
        who = [p for p in info.get("attendees") or [] if p["email"] not in mine]
        emails = {p["email"] for p in who}
        past = [k for k in self._items(calplan.plus(self._today(), -200), 200 + max(0, calplan.gap(self._today(), str(item["start"])[:10])))
                if k["endTs"] <= item["startTs"] and k["key"] != item["key"]
                and (k["eventId"] == item["eventId"] or any(w in fold(k["title"]) for w in words) or emails & {p["email"] for p in k.get("people") or []})]
        past.sort(key=lambda k: k["startTs"])
        tasks = [t for t in self._agenda.openTasks() if any(w in fold(t["title"]) for w in words)][:4]
        return words, who, past[-4:], tasks

    def _related(self, item, info):
        _, who, past, tasks = self._around(item, info)
        return (self._guests(who) + "\nPast events: " + ("; ".join(f"{str(k['start'])[:10]} {k['title']}" for k in past) or "none")
                + "\nOpen tasks: " + ("; ".join(t["title"] for t in tasks) or "none"))
