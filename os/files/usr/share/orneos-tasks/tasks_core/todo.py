"""Tasks as the cloud keeps them: one VTODO per iCalendar object, in the lists (calendars) of the account.

Read for the window (index), written from the window's fields (new, update), completed (a repeating task
moves on to its next date and leaves a completed copy behind, as on macOS), and merged property by property
when it changed both here and elsewhere (merge). Edits keep every property Tâches does not know, so nothing
the cloud, a phone or Thunderbird wrote is lost.

⚠️ The same rules as Tâches on the web (nextcloud/apps/orneos_tasks/js/tasks-ics.js), function by function: a change
goes in both. Pure Python, no library: the text is cut into a tree, changed there, and written again.

A date of the window is a text in local time: « 2026-12-24 » (the day) or « 2026-12-24T18:00 »; they compare as they are.
A start with a time and a due date without one cannot live together in a VTODO (both DATE or both DATE-TIME, or the cloud
refuses the task): the day is then written as 23:59 for a due date, 00:00 for a start, and read back as a day. Timed dates
are written in UTC (no VTIMEZONE to keep in step).

The same properties as the cloud's Tasks app: X-APPLE-SORT-ORDER (manual order), X-PINNED (pinned), RELATED-TO
(subtasks), CATEGORIES (tags), PRIORITY (1 high: the star, 5 medium, 9 low). Ours: X-ORNEOS-MAIL (the Message-ID of a mail
tagged « À faire »), X-ORNEOS-MAIL-FROM, X-ORNEOS-NOTE (the id of a note of Notes), X-ORNEOS-LINK (one per linked mail,
note or task, its title in X-TITLE: links.py), X-ORNEOS-SECTION, X-ORNEOS-DURATION (DURATION and DUE exclude each other),
X-ORNEOS-ASSIGNEE (who it is given to), X-ORNEOS-MOVED (how many times it was put off), X-ORNEOS-WORK (the timer: one per
stretch, « start/end » in UTC, no end while it runs, who in X-BY).

Reminders: relative to the due date (RELATED=END) or to the start, so they follow it; for an all-day task they ring at
DAY_HOUR (9:00: PT9H the same day, -PT15H the day before), never at midnight. A reminder at a precise moment is an
absolute TRIGGER, possible without a date.
"""
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PRODID = "-//Orneos//Taches//FR"
VERSION = 2                     # of the index kept in the store: read again from the texts when it changes
VOLATILE = {"DTSTAMP", "LAST-MODIFIED", "SEQUENCE"}
REPEATS = {
    "DAILY": "FREQ=DAILY",
    "WEEKDAYS": "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR",
    "WEEKLY": "FREQ=WEEKLY",
    "BIWEEKLY": "FREQ=WEEKLY;INTERVAL=2",
    "MONTHLY": "FREQ=MONTHLY",
    "YEARLY": "FREQ=YEARLY",
}
DAY_HOUR = 9                    # all-day reminders ring then
WEEK = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


_zones = {}


def local_zone():
    tz = os.environ.get("TZ", "").lstrip(":")
    if "/" not in tz:
        path = os.path.realpath("/etc/localtime")
        tz = path.split("zoneinfo/", 1)[1] if "zoneinfo/" in path else ""
    if "/" not in tz:                       # Windows: no /etc/localtime, Qt knows the IANA name
        try:
            from PySide6.QtCore import QTimeZone  # noqa: PLC0415
            tz = bytes(QTimeZone.systemTimeZoneId().data()).decode()
        except ImportError:
            tz = "UTC"
    if tz not in _zones:
        try:
            _zones[tz] = ZoneInfo(tz)
        except Exception:  # noqa: BLE001 - an unknown name
            _zones[tz] = timezone.utc
    return _zones[tz]


# ---- text ⇄ tree -------------------------------------------------------------------------------------------
class Comp:
    """A component: its name, its properties [key, head (« NAME;PARAM=x »), raw value], the components inside."""
    __slots__ = ("n", "p", "c")

    def __init__(self, n, p=None, c=None):
        self.n, self.p, self.c = n, p if p is not None else [], c if c is not None else []


def _unfold(ics):
    text = re.sub(r"\n[ \t]", "", str(ics or "").replace("\r\n", "\n").replace("\r", "\n"))
    return [line for line in text.split("\n") if line]


def _split(line):
    quoted = False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ":" and not quoted:
            return line[:i], line[i + 1:]
    return line, ""


def parse(ics):
    """The VCALENDAR of a text, or None."""
    top = Comp("")
    stack = [top]
    for line in _unfold(ics):
        head, value = _split(line)
        key = head.split(";", 1)[0].upper()
        if key == "BEGIN":
            comp = Comp(value.strip().upper())
            stack[-1].c.append(comp)
            stack.append(comp)
        elif key == "END":
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].p.append([key, head, value])
    return next((c for c in top.c if c.n == "VCALENDAR"), None)


def _fold(line):
    """iCalendar lines are cut at 75 octets (RFC 5545), never inside a character."""
    if len(line.encode()) <= 75:
        return line
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > 74:
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    return "\r\n ".join([*out, cur])


def _lines(comp):
    out = ["BEGIN:" + comp.n] + [p[1] + ":" + p[2] for p in comp.p]
    for sub in comp.c:
        out += _lines(sub)
    return out + ["END:" + comp.n]


def text_of(cal):
    return "\r\n".join(_fold(line) for line in _lines(cal)) + "\r\n"


def _unesc(value):
    return re.sub(r"\\([nN;,\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), str(value))


def _esc(value):
    return re.sub(r"\r?\n", r"\\n", str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,"))


def _all(comp, key):
    return [p for p in comp.p if p[0] == key]


def _one(comp, key):
    return next((p for p in comp.p if p[0] == key), None)


def _text(comp, key):
    p = _one(comp, key)
    return _unesc(p[2]).strip() if p else ""


def _param(p, name):
    m = re.search(";" + name + r'=("([^"]*)"|[^;:]*)', p[1], re.I) if p else None
    return (m.group(2) if m.group(2) is not None else m.group(1)) if m else ""


def _drop(comp, *keys):
    comp.p = [p for p in comp.p if p[0] not in keys]


def _set(comp, key, value, head=None):
    """Puts a property at the place of the old one, or takes it off when there is no value."""
    if value is None or value == "":
        _drop(comp, key)
        return
    at = next((i for i, p in enumerate(comp.p) if p[0] == key), -1)
    prop = [key, head or key, str(value)]
    if at >= 0:
        comp.p[at] = prop
        comp.p = [p for i, p in enumerate(comp.p) if p[0] != key or i == at]
    else:
        comp.p.append(prop)


def _todo(cal):
    """The task itself: the one without RECURRENCE-ID when the object also holds its exceptions."""
    if cal is None:
        return None
    found = [c for c in cal.c if c.n == "VTODO"]
    return next((c for c in found if not _one(c, "RECURRENCE-ID")), found[0] if found else None)


# ---- dates ---------------------------------------------------------------------------------------------------
def timed(value):
    return len(value or "") > 10


def stamp_of(moment):
    return moment.strftime("%Y-%m-%dT%H:%M")


def when(value):
    """« 2026-12-24T18:00 » or « 2026-12-24 » → naive local datetime, None for anything else (31 February)."""
    try:
        if len(value or "") >= 16:
            return datetime.fromisoformat(value[:16])
        return datetime.combine(date.fromisoformat((value or "")[:10]), datetime.min.time())
    except (TypeError, ValueError):
        return None


def clean(value):
    """The date as the window writes one, "" when it is not one (Ornis, another program)."""
    value = str(value or "").strip().replace(" ", "T")
    moment = when(value)
    return "" if moment is None else stamp_of(moment) if len(value) >= 16 else moment.strftime("%Y-%m-%d")


def add(value, days=0, minutes=0):
    moment = when(value) + timedelta(days=days, minutes=minutes)
    return stamp_of(moment) if timed(value) else moment.strftime("%Y-%m-%d")


def diff(a, b):
    """Days from a to b."""
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def epoch(value):
    """A date of the window → seconds."""
    moment = when(value)
    return int(moment.replace(tzinfo=local_zone()).timestamp()) if moment else 0


def _utc(value):
    """« 2026-12-24T18:00 » (local) → 20261224T170000Z."""
    return when(value).replace(tzinfo=local_zone()).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _utc_epoch(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc).strftime("%Y%m%dT%H%M%SZ")


WINDOWS = {"Romance Standard Time": "Europe/Paris", "W. Europe Standard Time": "Europe/Berlin",
           "Central Europe Standard Time": "Europe/Budapest", "Central European Standard Time": "Europe/Warsaw",
           "GMT Standard Time": "Europe/London", "Eastern Standard Time": "America/New_York",
           "Central Standard Time": "America/Chicago", "Pacific Standard Time": "America/Los_Angeles", "UTC": "UTC"}
_named = {}


def _zone(name):
    if name not in _named:
        wanted = WINDOWS.get(name) or re.sub(r"^.*?([A-Z][A-Za-z_]+/[A-Za-z_/+-]+)$", r"\1", name)
        try:
            _named[name] = ZoneInfo(wanted)
        except Exception:  # noqa: BLE001 - a zone nobody knows: local time
            _named[name] = None
    return _named[name] or local_zone()


def _moment(prop):
    """A date property → (its text in local time, aware local datetime), or None."""
    m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?", prop[2].strip()) if prop else None
    if not m:
        return None
    try:
        if m.group(4) is None:
            day = datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=local_zone())
            return day.strftime("%Y-%m-%d"), day
        tz = timezone.utc if m[7] else _zone(_param(prop, "TZID")) if _param(prop, "TZID") else local_zone()
        moment = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), min(59, int(m[6] or 0)), tzinfo=tz).astimezone(local_zone())
    except (ValueError, OverflowError):
        return None
    return stamp_of(moment), moment


def _epoch(prop):
    found = _moment(prop)
    return int(found[1].timestamp()) if found else 0


def minutes_of(value):
    """A DURATION in minutes, None when it is not one."""
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", str(value or "").strip())
    if not m:
        return None
    w, d, h, mi, s = (int(m.group(i) or 0) for i in range(2, 7))
    total = w * 10080 + d * 1440 + h * 60 + mi + (s / 60 if s else 0)
    return -total if m.group(1) == "-" else total


def duration(minutes):
    sign, a = "-" if minutes < 0 else "", abs(round(minutes))
    d, h, m = a // 1440, a % 1440 // 60, a % 60
    clock = ("T" + (f"{h}H" if h else "") + (f"{m}M" if m or not h else "")) if h or m or not d else ""
    return sign + "P" + (f"{d}D" if d else "") + clock


# ---- the timer -------------------------------------------------------------------------------------------------------
def clock():
    """Now, in seconds (the tests stop it)."""
    return int(datetime.now().timestamp())


def _stretch(head, value):
    m = re.fullmatch(r"(\d{8}T\d{6}Z)(?:/(\d{8}T\d{6}Z)?)?", value.strip())
    a, b = (_epoch(["", "", m[1]]), _epoch(["", "", m[2]]) if m[2] else 0) if m else (0, 0)
    return {"a": a, "b": max(a, b) if m[2] else 0, "by": _param(["", head, ""], "X-BY")} if a else None


def _stretch_line(w):
    by = re.sub(r'["\r\n]', "'", str(w.get("by") or ""))
    return ["X-ORNEOS-WORK", "X-ORNEOS-WORK" + (f';X-BY="{by}"' if by else ""), _utc_epoch(w["a"]) + ("/" + _utc_epoch(w["b"]) if w["b"] else "")]


def _in_time(work):
    return sorted(work, key=lambda w: (w["a"], w["by"]))


def _put_work(comp, work):
    _drop(comp, "X-ORNEOS-WORK")
    comp.p += [_stretch_line(w) for w in work]


def running(t, by=None):
    return any(not w["b"] and by in (None, w["by"]) for w in t.get("work") or [])


def spent(t, now=None, by=None):
    """Seconds spent, of one person or of everyone. Two devices started offline by the same person count once."""
    now, last, total = clock() if now is None else now, {}, 0
    for w in _in_time(t.get("work") or []):
        if by in (None, w["by"]):
            a, b = max(w["a"], last.get(w["by"], 0)), w["b"] or max(now, w["a"])
            if b > a:
                total += b - a
                last[w["by"]] = b
    return total


def spent_minutes(t, now=None):
    return max(1, int(spent(t, now) / 60 + .5)) if t.get("work") else 0


def real(t, now=None):
    """(start, end) as they really were: from the first start, for as long as was worked (pauses left out), or None."""
    work = _in_time(t.get("work") or [])
    if not work:
        return None
    start = stamp_of(datetime.fromtimestamp(work[0]["a"]))
    return start, add(start, 0, spent_minutes(t, now))


def _past(due, at):
    return bool(due) and due < at[:len(due)]


def begin(t, now=None, by="", always=False):
    """The fields of a timer started now. Only the first start writes a date, and only where none was planned (or for today,
    or just about now): another plan is kept and offer() proposes. Going on after a pause changes no date."""
    now = clock() if now is None else now
    f, at = {"work": [*t["work"], {"a": now, "b": 0, "by": by}]}, stamp_of(datetime.fromtimestamp(now))
    if t["status"] != "IN-PROCESS":
        f["status"] = "IN-PROCESS"
    if t["work"] or t["rrule"] or _past(t["deadline"], at):
        return f
    start = t["start"]
    if not start or always or start in (at[:10], t["deadline"]) or (timed(start) and abs(epoch(start) - now) <= 600):
        f["start"] = at
    return f


def halt(t, now=None, by=None):
    """Paused: the stretches of one person (of everyone without `by`) end now."""
    now = clock() if now is None else now
    return {"work": [w if w["b"] or by not in (None, w["by"]) else {**w, "b": max(now, w["a"])} for w in t["work"]]}


def offer(t, now=None):
    """What could still be put right: {start, due} where the planned dates are not the real ones, or None."""
    r = real(t, now)
    if not r or t["rrule"] or t["cancelled"] or (not t["closed"] and _past(t["deadline"], r[0])):
        return None
    f = {**({"start": r[0]} if t["start"] != r[0] else {}), **({"due": r[1]} if t["done"] and t["deadline"] != r[1] else {})}
    return f or None


def rework(t, work, now=None):
    """The stretches corrected by hand: the dates that came from the timer follow, the others stay."""
    now = clock() if now is None else now
    f = {"work": _in_time(work)}
    was, r = real(t, now), real(f, now)
    if not was or not r or t["rrule"]:
        return f
    if t["start"] == was[0] != r[0]:
        f["start"] = r[0]
    if t["closed"] and t["deadline"] == was[1] != r[1]:
        f["due"] = r[1]
    return f


def _settle(comp, was, always):
    """A timed task finished (or open again): the timer stops, and the real end is written where no due date was given."""
    now, t = clock(), _read(comp)
    if t["closed"] and running(t):
        _put_work(comp, halt(t, now)["work"])
        t = _read(comp)
    r = real(t, now)
    if not r or t["rrule"]:
        return
    if t["done"] and not was["closed"]:
        if always:
            _dates(comp, *r)
        elif not t["deadline"] and (not t["start"] or t["start"][:10] <= r[1][:10]):
            _dates(comp, t["start"] if t["start"] and t["start"] <= r[1] else r[0], r[1])
    elif not t["closed"] and was["closed"] and t["deadline"] == r[1]:
        _dates(comp, t["start"], "")


# ---- read ------------------------------------------------------------------------------------------------------
def _reminders(comp):
    """[{action, at | rel ('START' | 'END') and min, place, again {n, min}, src}] of the reminders."""
    out = []
    for alarm in comp.c:
        trigger = _one(alarm, "TRIGGER") if alarm.n == "VALARM" else None
        if trigger is None:
            continue
        one = {"action": (_text(alarm, "ACTION") or "DISPLAY").upper(), "src": "\n".join(_lines(alarm))}
        if re.match(r"\d{8}T", trigger[2]):
            moment = _moment(trigger)
            if moment is None:
                continue
            one["at"] = moment[0]
        else:
            one["rel"] = "END" if _param(trigger, "RELATED").upper() == "END" else "START"
            one["min"] = minutes_of(trigger[2])
            if one["min"] is None:
                continue
        # « when I get there » of Apple's Reminders: a place, and a date of 1976 that means nothing
        if _one(alarm, "X-APPLE-PROXIMITY") or one.get("at", "9") < "1980":
            spot = _one(alarm, "X-APPLE-STRUCTURED-LOCATION")
            one["place"] = _param(spot, "X-TITLE") or True
        again, every = _text(alarm, "REPEAT"), minutes_of(_text(alarm, "DURATION"))
        if again.isdigit() and int(again) > 0 and every and every > 0:
            one["again"] = {"n": int(again), "min": every}
        out.append(one)
    return out


def rings(start, due, reminders):
    """[{"before": minutes before the task's date | None, "at": epoch}]: every time the reminders of a task ring. For an
    all-day task, a trigger between midnight and one hour before it (older versions, apps that mean « that day ») rings
    at DAY_HOUR: a reminder at midnight is never what was meant."""
    out = []
    for a in reminders:
        if a.get("place"):
            continue
        before = None
        if a.get("at"):
            at = epoch(a["at"])
        else:
            base = (due or start) if a["rel"] == "END" or not start else start
            if not base:
                continue
            if base == (due or start):
                before = int(-a["min"])
            if timed(base):
                at = int(epoch(base) + a["min"] * 60)
            else:           # by the clock of that day, also when it has 23 or 25 hours
                moment = when(base) + timedelta(minutes=DAY_HOUR * 60 if -60 <= a["min"] <= 0 else a["min"])
                at = int(moment.replace(tzinfo=local_zone()).timestamp())
        out.append({"before": before, "at": at})
        for i in range(1, min(20, a["again"]["n"]) + 1 if a.get("again") else 1):
            out.append({"before": None, "at": int(at + i * a["again"]["min"] * 60), "again": True})
    return sorted(out, key=lambda r: r["at"])


def _number(comp, key, default):
    m = re.match(r"\s*([+-]?\d+)", _text(comp, key))
    return int(m.group(1)) if m else default


def _tags(comp):
    out = []
    for p in _all(comp, "CATEGORIES"):
        for part in re.findall(r"(?:\\.|[^,\\])+", p[2]):
            tag = _unesc(part).strip()
            if tag and tag not in out:
                out.append(tag)
    return out


def _links(comp):
    return [{"url": _unesc(p[2]).strip(), "title": _param(p, "X-TITLE")} for p in _all(comp, "X-ORNEOS-LINK") if p[2].strip()]


def _repeat_key(rule):
    rule = rule.replace(";WKST=MO", "")
    return "" if not rule else next((k for k, v in REPEATS.items() if v == rule), "CUSTOM")


def _read(comp):
    s, e = _moment(_one(comp, "DTSTART")), _moment(_one(comp, "DUE"))
    start, due = s[0] if s else "", e[0] if e else ""
    if timed(due) and due[11:] == "23:59":
        due = due[:10]
    if timed(start) and e and timed(e[0]) and start[11:] == "00:00" and start != e[0]:
        start = start[:10]
    status, completed = _text(comp, "STATUS").upper(), _epoch(_one(comp, "COMPLETED"))
    pct = max(0, min(100, _number(comp, "PERCENT-COMPLETE", 0)))
    cancelled = status == "CANCELLED"
    done = not cancelled and (status == "COMPLETED" or bool(completed) or pct == 100)
    minutes = minutes_of(_text(comp, "X-ORNEOS-DURATION"))
    if minutes is None:
        minutes = minutes_of(_text(comp, "DURATION"))
    if minutes is None and s and e and timed(s[0]) and timed(e[0]) and timed(due) and 0 < (e[1] - s[1]).total_seconds() <= 28800:
        minutes = round((e[1] - s[1]).total_seconds() / 60)
    who = _one(comp, "X-ORNEOS-ASSIGNEE")
    parent = next((p for p in _all(comp, "RELATED-TO") if _param(p, "RELTYPE").upper() in ("", "PARENT")), None)
    reminders = _reminders(comp)
    main = due or start
    rule = _text(comp, "RRULE")
    alarms = rings(start, due, reminders)
    return {
        "uid": _text(comp, "UID"),
        "title": " ".join(_text(comp, "SUMMARY").split()),
        "notes": _text(comp, "DESCRIPTION"),
        # its date as the rest of the desktop reads it: the due date, else the start
        "due": main, "due_ts": epoch(main), "all_day": bool(main) and not timed(main),
        "start": start, "deadline": due, "minutes": int(minutes or 0),
        "done": done, "done_ts": completed, "cancelled": cancelled, "closed": done or cancelled,
        "status": "CANCELLED" if cancelled else "COMPLETED" if done else "IN-PROCESS" if status == "IN-PROCESS" else "NEEDS-ACTION",
        "pct": 100 if done else pct,
        "priority": max(0, min(9, _number(comp, "PRIORITY", 0))),
        "flagged": _text(comp, "X-PINNED").lower() == "true",
        "parent": _unesc(parent[2]).strip() if parent else "",
        "sort": _number(comp, "X-APPLE-SORT-ORDER", None),
        "tags": _tags(comp), "cls": (_text(comp, "CLASS") or "PUBLIC").upper(),
        "url": _text(comp, "URL"), "location": _text(comp, "LOCATION"),
        "alarms": alarms, "alarm": alarm_key(alarms, bool(main) and not timed(main)), "reminders": reminders,
        "repeat": _repeat_key(rule), "rrule": rule,
        "mail": _text(comp, "X-ORNEOS-MAIL"), "mail_from": _text(comp, "X-ORNEOS-MAIL-FROM"), "note": _text(comp, "X-ORNEOS-NOTE"),
        "section": _text(comp, "X-ORNEOS-SECTION"), "who": _unesc(who[2]).strip() if who else "", "who_name": _param(who, "X-NAME"),
        "links": _links(comp), "moved": _number(comp, "X-ORNEOS-MOVED", 0),
        "work": _in_time([w for w in (_stretch(p[1], p[2]) for p in _all(comp, "X-ORNEOS-WORK")) if w]),
        "created": _epoch(_one(comp, "CREATED")), "modified": _epoch(_one(comp, "LAST-MODIFIED")) or _epoch(_one(comp, "DTSTAMP")),
        "hide_subtasks": _text(comp, "X-OC-HIDESUBTASKS") == "1", "hide_done": _text(comp, "X-OC-HIDECOMPLETEDSUBTASKS") == "1",
    }


def index(ics):
    """What the window, the store and the reminders need of one object, or None."""
    comp = _todo(parse(ics))
    return _read(comp) if comp is not None else None


def alarm_key(alarms, all_day=False):
    """The simple choice for the reminder: "" none, "0" at the time (the day itself, at DAY_HOUR, for an
    all-day task), "15" or "60" minutes before, "1440" the day before, "custom" anything else (an exact
    moment, several reminders, another delay)."""
    if not alarms:
        return ""
    if len(alarms) > 1 or alarms[0]["before"] is None:
        return "custom"
    before = alarms[0]["before"]
    if all_day:
        # minutes before midnight of the day: PT9H is -540 (that day), -PT15H is 900 (the day before)
        return "0" if -1440 < before <= 60 else "1440" if 60 < before <= 1440 else "custom"
    return str(before) if before in (0, 15, 60, 1440) else "custom"


def simple_alarm(key, all_day):
    """The reminder a simple choice means, None for « none » or a moment that is not one."""
    key = str(key or "")
    if key.startswith("at:"):
        at = clean(key[3:])
        return {"action": "DISPLAY", "at": at if timed(at) else at + "T09:00"} if at else None
    if not key.lstrip("-").isdigit():
        return None
    minutes = int(key)
    if all_day:
        return {"action": "DISPLAY", "rel": "END", "min": DAY_HOUR * 60 - (1440 if minutes >= 1440 else 0)}
    return {"action": "DISPLAY", "rel": "END", "min": -minutes}


# ---- write -----------------------------------------------------------------------------------------------------
def _stamp(comp):
    now = _utc_now()
    _set(comp, "LAST-MODIFIED", now)
    _set(comp, "DTSTAMP", now)
    _set(comp, "SEQUENCE", _number(comp, "SEQUENCE", 0) + 1)


def _set_date(comp, key, value, as_timed):
    if not value:
        _drop(comp, key)
        return
    full = value if timed(value) else value + ("T23:59" if key == "DUE" else "T00:00") if as_timed else ""
    if full:
        _set(comp, key, _utc(full))
    else:
        _set(comp, key, value.replace("-", ""), key + ";VALUE=DATE")


def _dates(comp, start, due):
    if start and due and due < start[:len(due)]:         # the cloud refuses a due date before the start
        due = start if timed(due) and timed(start) else start[:10]
    as_timed = timed(start) or timed(due)
    _set_date(comp, "DTSTART", start, as_timed)
    _set_date(comp, "DUE", due, as_timed)
    _drop(comp, "DURATION")


def _alarm_comp(a, title):
    if a.get("src"):
        return parse("BEGIN:VCALENDAR\n" + a["src"] + "\nEND:VCALENDAR").c[0]
    comp = Comp("VALARM")
    action = str(a.get("action") or "DISPLAY")
    _set(comp, "ACTION", action)
    _set(comp, "DESCRIPTION", _esc(title or "Rappel"))
    if action == "EMAIL":
        _set(comp, "SUMMARY", _esc(title or "Rappel"))
    if a.get("at"):
        _set(comp, "TRIGGER", _utc(a["at"]), "TRIGGER;VALUE=DATE-TIME")
    else:
        _set(comp, "TRIGGER", duration(int(a["min"])), "TRIGGER;RELATED=" + (a.get("rel") or "END"))
    if a.get("again"):
        _set(comp, "REPEAT", int(a["again"]["n"]))
        _set(comp, "DURATION", duration(int(a["again"]["min"])))
    return comp


def _set_done(comp, done):
    _drop(comp, "COMPLETED", "PERCENT-COMPLETE")
    if done:
        _set(comp, "STATUS", "COMPLETED")
        _set(comp, "PERCENT-COMPLETE", 100)
        _set(comp, "COMPLETED", _utc_now())
    else:
        _set(comp, "STATUS", "NEEDS-ACTION")


def _turned(alarms, was, now):
    """A time given or taken away: each reminder keeps its meaning (that day ⇄ at the time)."""
    def turn(m):
        if timed(now):
            return 0 if m > 0 else m // 1440 * 1440
        return DAY_HOUR * 60 if m > -1440 else m + DAY_HOUR * 60 if m % 1440 == 0 else m
    if timed(was) == timed(now):
        return None
    return [a if a.get("at") or turn(a["min"]) == a["min"] else {"action": a["action"], "rel": a["rel"], "min": turn(a["min"])}
            for a in alarms]


PLAIN = {"location": "LOCATION", "section": "X-ORNEOS-SECTION", "mail": "X-ORNEOS-MAIL", "mail_from": "X-ORNEOS-MAIL-FROM",
         "note": "X-ORNEOS-NOTE"}


def _apply(comp, f):
    """The fields of the window (those of index; `due` is the due date, `alarm` a simple choice, `alarms` a list of
    reminders, `repeat` a preset or a rule, `done`, `status`, `pct`) put on the task."""
    f = dict(f)
    was = _read(comp)
    if "title" in f:
        _set(comp, "SUMMARY", _esc(" ".join(str(f["title"] or "").split())))
    for key, prop in PLAIN.items():
        if key in f:
            _set(comp, prop, _esc(str(f[key] or "").strip()))
    if "notes" in f:
        _set(comp, "DESCRIPTION", _esc(str(f["notes"] or "").rstrip()))
        _drop(comp, "X-ALT-DESC")
    if "url" in f:
        _set(comp, "URL", str(f["url"] or "").strip())
    if "priority" in f:
        _set(comp, "PRIORITY", int(f["priority"] or 0) or None)
    if "flagged" in f:
        _set(comp, "X-PINNED", "true" if f["flagged"] else None)
    if "cls" in f:
        _set(comp, "CLASS", f["cls"])
    if "sort" in f:
        _set(comp, "X-APPLE-SORT-ORDER", round(float(f["sort"])))
    if "hide_subtasks" in f:
        _set(comp, "X-OC-HIDESUBTASKS", "1" if f["hide_subtasks"] else "0")
    if "hide_done" in f:
        _set(comp, "X-OC-HIDECOMPLETEDSUBTASKS", "1" if f["hide_done"] else "0")
    if "minutes" in f:
        _set(comp, "X-ORNEOS-DURATION", duration(int(f["minutes"])) if f["minutes"] else None)
        _drop(comp, "DURATION")
    if "moved" in f:
        _set(comp, "X-ORNEOS-MOVED", int(f["moved"] or 0) or None)
    if "who" in f:
        name = re.sub(r'["\r\n]', "'", str(f.get("who_name") or ""))
        _set(comp, "X-ORNEOS-ASSIGNEE", _esc(f["who"]) if f["who"] else None, f'X-ORNEOS-ASSIGNEE;X-NAME="{name}"' if name else None)
    if "work" in f:
        _put_work(comp, f["work"] or [])
    if "parent" in f:
        comp.p = [p for p in comp.p if p[0] != "RELATED-TO" or _param(p, "RELTYPE").upper() not in ("", "PARENT")]
        if f["parent"]:
            comp.p.append(["RELATED-TO", "RELATED-TO;RELTYPE=PARENT", _esc(f["parent"])])
    if "tags" in f:
        tags = {}
        for tag in f["tags"] or []:
            tag = str(tag).strip().lstrip("#")
            if tag:
                tags.setdefault(tag.lower(), tag)          # « Travail » and « travail »: once
        _set(comp, "CATEGORIES", ",".join(_esc(t) for t in tags.values()))
    if "links" in f:
        _drop(comp, "X-ORNEOS-LINK")
        for link in f["links"] or []:
            url = re.sub(r"[\r\n]", "", str(link.get("url") or "")).strip()
            title = re.sub(r'["\r\n]', "'", str(link.get("title") or "").strip())
            if url:
                comp.p.append(["X-ORNEOS-LINK", "X-ORNEOS-LINK" + (f';X-TITLE="{title}"' if title else ""), url])
    if "start" in f or "due" in f:
        start = clean(f["start"]) if "start" in f else was["start"]
        due = clean(f["due"]) if "due" in f else was["deadline"]
        if "due" in f and "start" not in f:
            # a repeating task whose start and due date are the same thing (both are written): they move together
            if was["start"] and was["start"] == was["deadline"]:
                start = due
            if start and due and due < start[:len(due)]:
                start = due
        _dates(comp, start, due)
        if not start and not due:
            _drop(comp, "RRULE")                 # nothing left to repeat from; the reminders relative to the date go with it
            if "alarms" not in f and "alarm" not in f:
                comp.c = [a for a in comp.c if a.n != "VALARM" or re.match(r"\d{8}T", (_one(a, "TRIGGER") or ["", "", ""])[2])]
        elif "alarms" not in f and "alarm" not in f and was["reminders"] and was["due"]:
            turned = _turned(was["reminders"], was["due"], due or start)
            if turned is not None:
                f["alarms"] = turned
    if "repeat" in f and str(f["repeat"] or "") != "CUSTOM":
        key = str(f["repeat"] or "").removeprefix("RRULE:")
        rule = REPEATS.get(key) or (key if key.startswith("FREQ=") else "")
        _set(comp, "RRULE", rule)
        if rule and _one(comp, "DTSTART") is None:
            due = _one(comp, "DUE")
            if due:
                _set(comp, "DTSTART", due[2], re.sub(r"^DUE", "DTSTART", due[1], flags=re.I))
            else:
                _set_date(comp, "DTSTART", datetime.now().strftime("%Y-%m-%d"), False)
    if "alarm" in f and str(f["alarm"] or "") != "custom":
        now = _read(comp)
        one = simple_alarm(f["alarm"], now["all_day"])
        f["alarms"] = [one] if one and (one.get("at") or now["due"]) else []
    if "alarms" in f:
        title = _text(comp, "SUMMARY")
        comp.c = [a for a in comp.c if a.n != "VALARM"] + [_alarm_comp(a, title) for a in f["alarms"] or []]
    if "pct" in f:
        pct = round(float(f["pct"] or 0))
        if pct >= 100:
            _set_done(comp, True)
        else:
            _drop(comp, "COMPLETED")
            _set(comp, "PERCENT-COMPLETE", pct or None)
            _set(comp, "STATUS", "IN-PROCESS" if pct else "NEEDS-ACTION")
    if "done" in f:
        _set_done(comp, bool(f["done"]))
    if "status" in f:
        if f["status"] == "COMPLETED":
            _set_done(comp, True)
        elif f["status"] == "CANCELLED":
            _drop(comp, "COMPLETED")
            _set(comp, "STATUS", "CANCELLED")
        elif f["status"] == "IN-PROCESS":
            pct = round(float(f["pct"])) if "pct" in f else was["pct"]
            _drop(comp, "COMPLETED")
            _set(comp, "PERCENT-COMPLETE", 99 if pct >= 100 else pct or 1)
            _set(comp, "STATUS", "IN-PROCESS")
        else:
            _set_done(comp, False)
    if f.get("done_ts"):
        _set_done(comp, True)
        _set(comp, "COMPLETED", _utc_epoch(f["done_ts"]))
    if f.get("created"):
        _set(comp, "CREATED", _utc_epoch(f["created"]))
    if _one(comp, "X-ORNEOS-WORK") and ("status" in f or "pct" in f or "done" in f or f.get("done_ts")):
        _settle(comp, was, bool(f.get("real")))


def _calendar(*comps):
    return Comp("VCALENDAR", [["VERSION", "VERSION", "2.0"], ["PRODID", "PRODID", PRODID]], list(comps))


def new(fields, uid=None):
    """(uid, ics) of a new task from the window's fields."""
    uid = uid or str(uuid.uuid4())
    comp = Comp("VTODO")
    _set(comp, "UID", uid)
    _set(comp, "CREATED", _utc_now())
    _set(comp, "STATUS", "NEEDS-ACTION")
    _apply(comp, fields)
    _stamp(comp)
    return uid, text_of(_calendar(comp))


def update(ics, fields):
    cal = parse(ics)
    comp = _todo(cal)
    if comp is None:
        return ics
    before = _lines(comp)
    _apply(comp, fields)
    if _lines(comp) == before:
        return ics                      # nothing changed: nothing to send
    _stamp(comp)
    return text_of(cal)


def copy(ics, fields=None, uid=None):
    """(uid, ics): the same task under another identity (a duplicate, the done copy a repeating one leaves)."""
    cal = parse(ics)
    comp = _todo(cal)
    if comp is None:
        return new(fields or {}, uid)
    uid = uid or str(uuid.uuid4())
    cal.c = [c for c in cal.c if c.n != "VTODO" or c is comp]
    _set(comp, "UID", uid)
    _drop(comp, "RECURRENCE-ID")
    _set(comp, "CREATED", _utc_now())
    _apply(comp, fields or {})
    _stamp(comp)
    return uid, text_of(cal)


# ---- repeating ---------------------------------------------------------------------------------------------------
def rule_parts(rule):
    """{"FREQ": "WEEKLY", "INTERVAL": "2", "BYDAY": "MO,TH", …} of an RRULE (without « RRULE: »), in order."""
    out = {}
    for part in str(rule or "").removeprefix("RRULE:").split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            out[key.strip().upper()] = value.strip()
    return out


def rule_text(parts):
    known = ["FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS", "COUNT", "UNTIL", "WKST"]
    keys = known + [k for k in parts if k not in known]
    return ";".join(f"{k}={parts[k]}" for k in keys if parts.get(k) and not (k == "INTERVAL" and str(parts[k]) == "1"))


def _ints(value):
    return [int(v) for v in str(value or "").split(",") if re.fullmatch(r"\s*[+-]?\d+\s*", v)]


def _month_end(y, m):
    return (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day


def next_dates(rule, start, after, most=1):
    """The dates of a rule from `start`, after `after` (texts): at most `most`. In wall-clock time, as people mean it."""
    r = rule_parts(rule)
    freq, step = r.get("FREQ", ""), max(1, int(r["INTERVAL"]) if r.get("INTERVAL", "").isdigit() else 1)
    out, clock, first = [], start[10:] if timed(start) else "", date.fromisoformat(start[:10])
    until = "9999"
    if r.get("UNTIL"):
        end = _moment(["", "", r["UNTIL"]])
        if end:
            until = end[0] if timed(end[0]) and clock else end[0][:10] + "T99"
    days = [(int(m.group(1) or 0), WEEK.index(m.group(2))) for m in
            (re.fullmatch(r"([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)", v.strip()) for v in r.get("BYDAY", "").split(",")) if m]
    month_days, months, positions = _ints(r.get("BYMONTHDAY")), _ints(r.get("BYMONTH")), _ints(r.get("BYSETPOS"))
    week_start = WEEK.index(r["WKST"]) if r.get("WKST") in WEEK else 0
    left = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else 10 ** 9

    def nth(begin, length):
        found = []
        for i in range(length):
            day = begin + timedelta(days=i)
            if any(d == day.weekday() and (not n or (i // 7 + 1 == n if n > 0 else (length - 1 - i) // 7 + 1 == -n)) for n, d in days):
                found.append(day)
        return found

    def month(y, m):
        length = _month_end(y, m)
        got = nth(date(y, m, 1), length) if days else None
        if month_days:
            kept = [length + 1 + v if v < 0 else v for v in month_days]
            got = [d for d in got if d.day in kept] if got is not None else [date(y, m, v) for v in sorted(kept) if 1 <= v <= length]
        return got if got is not None else [date(y, m, first.day)] if first.day <= length else []

    for i in range(4000):
        if left <= 0:
            break
        found = []
        try:
            if freq == "DAILY":
                day = first + timedelta(days=i * step)
                if (not days or any(d == day.weekday() for _, d in days)) and (not month_days or day.day in month_days):
                    found = [day]
            elif freq == "WEEKLY":
                begin = first - timedelta(days=(first.weekday() - week_start) % 7) + timedelta(weeks=i * step)
                found = [begin + timedelta(days=k) for k in sorted((d - week_start) % 7 for d in ([d for _, d in days] or [first.weekday()]))]
            elif freq == "MONTHLY":
                at = first.month - 1 + i * step
                found = month(first.year + at // 12, at % 12 + 1)
            elif freq == "YEARLY":
                year = first.year + i * step
                if year > 9000:
                    break
                if days and not months:
                    found = nth(date(year, 1, 1), (date(year + 1, 1, 1) - date(year, 1, 1)).days)
                else:
                    found = [d for m in (sorted(months) or [first.month]) for d in month(year, m)]
            else:
                return out
        except (ValueError, OverflowError):              # past the year 9999
            break
        if months and freq != "YEARLY":
            found = [d for d in found if d.month in months]
        if positions:
            found = sorted({found[p - 1 if p > 0 else len(found) + p] for p in positions if (0 < p <= len(found)) or (p < 0 and -p <= len(found))})
        for day in found:
            if day < first:
                continue
            text = day.isoformat() + clock
            if text > until or left <= 0:
                return out
            left -= 1
            if text > after:
                out.append(text)
                if len(out) >= most:
                    return out
    return out


def complete(ics, done=True, real=False):
    """(ics, copy): the task completed (or open again). A repeating one moves to its next date instead, and
    copy is the completed occurrence to keep (a new object). copy is None otherwise; the last time, it is done for good."""
    cal = parse(ics)
    comp = _todo(cal)
    if comp is None:
        return ics, None
    t = _read(comp)
    anchor = t["due"]
    if done and t["rrule"] and anchor:
        parts = rule_parts(t["rrule"])
        count = int(parts["COUNT"]) if parts.get("COUNT", "").isdigit() else 0
        first = t["start"] or anchor
        # from Monday to Wednesday every week: it is the start that follows the rule, the whole moves by one turn
        before = add(first, 0, -1) if timed(first) else add(first, -1)
        origin = anchor if first == anchor or anchor in next_dates(t["rrule"], first, before, 400) else first
        rule = rule_text({**parts, "COUNT": ""}) if count else t["rrule"]
        following = [] if count == 1 else next_dates(rule, first, origin)
        if following:
            days = diff(origin, following[0])

            def shift(value):
                return add(value, days) if value else ""
            _, kept = copy(ics, {"repeat": "", "alarms": [], "status": "COMPLETED", "start": t["start"], "due": t["deadline"], "real": real})
            if count > 1:
                parts["COUNT"] = str(count - 1)          # the dates move on, so the count left goes down with them
            _apply(comp, {"start": shift(t["start"]), "due": shift(t["deadline"]), "status": "NEEDS-ACTION", "work": [],
                          # a reminder at a precise moment comes back with the next turn too
                          "alarms": [dict(a, at=shift(a["at"]), src=None) if a.get("at") and not a.get("place") else a for a in t["reminders"]]})
            _set(comp, "RRULE", rule_text(parts))
            _stamp(comp)
            return text_of(cal), kept
    _apply(comp, {"done": done, "real": real})
    _stamp(comp)
    return text_of(cal), None


# ---- merge (changed here and elsewhere) --------------------------------------------------------------------
def _props(ics):
    comp = _todo(parse(ics))
    if comp is None:
        return None
    out = {}
    for key, head, value in comp.p:
        out.setdefault(key, []).append(head + ":" + value)
    alarms = [line for a in comp.c if a.n == "VALARM" for line in _lines(a)]
    if alarms:
        out["VALARM"] = alarms
    return out


ASK = {"SUMMARY": "title", "DUE": "deadline", "DTSTART": "start", "DESCRIPTION": "notes", "STATUS": "status", "RRULE": "rrule",
       "PRIORITY": "priority", "LOCATION": "location", "X-ORNEOS-ASSIGNEE": "who"}


def _merge_work(b, o, th):
    """The stretches of both sides: started here, stopped there, removed anywhere. Stopped twice: the first time counts."""
    def by(lines):
        found = [_stretch(*_split(line)) for line in lines or []]
        return {(w["a"], w["by"]): w for w in found if w}
    b, o, th, out = by(b), by(o), by(th), []
    for key in {**b, **o, **th}:
        x, y, z = b.get(key), o.get(key), th.get(key)
        if x and not (y and z):
            continue
        if not (y and z):
            out.append(y or z)
        elif x and y["b"] == x["b"]:
            out.append(z)
        elif x and z["b"] == x["b"]:
            out.append(y)
        else:
            out.append(z if not y["b"] else y if not z["b"] or y["b"] <= z["b"] else z)
    return _in_time(out)


def merge_both(base, ours, theirs):
    """(ics, clash): what changed here on top of the cloud's text. The same thing changed on both sides keeps the value
    from here, and what the other side had is said: clash = [{field, theirs, name}] (the window offers it)."""
    b, o, th = _props(base or "") or {}, _props(ours), _props(theirs)
    cal = parse(theirs)
    comp = _todo(cal)
    if o is None or comp is None:
        return ours, []
    clash, seen, mine, auto, moment = [], _read(comp), index(ours), set(), clock()
    mine_real, seen_real = real(mine, moment), real(seen, moment)
    for key in list(b) + [k for k in o if k not in b]:
        if key in VOLATILE or o.get(key) == b.get(key):
            continue
        if key == "X-ORNEOS-WORK":
            _put_work(comp, _merge_work(b.get(key), o.get(key), th.get(key)))
            continue
        field = ASK.get(key)
        # both dates come from the timer, started on two devices: nothing to ask, the first start and the whole time count
        if field in ("start", "deadline") and th.get(key) != b.get(key) and mine_real and seen_real:
            at = 0 if field == "start" else 1
            if mine[field] == mine_real[at] and seen[field] == seen_real[at]:
                auto.add(field)
                continue
        if field and th.get(key) != b.get(key) and th.get(key) != o.get(key) and str(seen[field]) != str(mine[field]):
            one = {"field": field, "theirs": seen[field]}
            if field == "who":
                one["name"] = seen["who_name"]
            clash.append(one)
        if key == "VALARM":
            fresh = parse("BEGIN:VCALENDAR\n" + "\n".join(o[key]) + "\nEND:VCALENDAR").c if o.get(key) else []
            comp.c = [c for c in comp.c if c.n != "VALARM"] + fresh
            continue
        _drop(comp, key)
        for line in o.get(key) or []:
            head, value = _split(line)
            comp.p.append([key, head, value])
    # one side may have moved the start and the other the due date: put back in an order the cloud accepts
    now = _read(comp)
    found = real(now, moment)
    start = found[0] if found and "start" in auto else now["start"]
    due = found[1] if found and "deadline" in auto else now["deadline"]
    if (start and due) or auto:
        _dates(comp, start, due)
    _stamp(comp)
    return text_of(cal), clash


def merge(base, ours, theirs):
    return merge_both(base, ours, theirs)[0]


# ---- files, events -------------------------------------------------------------------------------------------------
def join(texts):
    """Several tasks in one file (export)."""
    return text_of(_calendar(*[c for t in texts for c in (parse(t) or Comp("")).c if c.n == "VTODO"]))


def cut(ics):
    """A file cut into its tasks (import)."""
    cal = parse(ics)
    return [text_of(_calendar(c)) for c in cal.c if c.n == "VTODO"] if cal else []


def events(ics):
    """The events of a REPORT with expand: [{title, place, uid, start, end (local texts), start_ts, end_ts, day, free}].
    `day`: all day long, its end is the day after the last one."""
    cal = parse(ics)
    out = []
    for comp in cal.c if cal else []:
        if comp.n != "VEVENT" or _text(comp, "STATUS").upper() == "CANCELLED":
            continue
        a, e = _moment(_one(comp, "DTSTART")), _moment(_one(comp, "DTEND"))
        if not a:
            continue
        day, length = not timed(a[0]), minutes_of(_text(comp, "DURATION"))
        end = e[1] if e else a[1] + timedelta(minutes=length if length is not None else 1440 if day else 0)
        out.append({"title": _text(comp, "SUMMARY"), "place": _text(comp, "LOCATION"), "uid": _text(comp, "UID"), "day": day,
                    "start": a[0], "end": end.strftime("%Y-%m-%d") if day else stamp_of(end), "start_ts": int(a[1].timestamp()),
                    "end_ts": int(end.timestamp()), "free": _text(comp, "TRANSP").upper() == "TRANSPARENT"})
    return out


def next_alarm(row, after):
    """The next reminder of an open task after `after` (epoch), or 0."""
    if row.get("done") or row.get("cancelled"):
        return 0
    times = [a["at"] for a in row.get("alarms") or [] if a["at"] > after]
    return min(times) if times else 0
