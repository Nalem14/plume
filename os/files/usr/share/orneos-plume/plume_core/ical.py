"""Events for Plume: index one calendar object for the cache, expand its occurrences over a range, and
build or edit it (recurrences, single-occurrence changes, invitations, reminders).

An object is one iCalendar resource: a master VEVENT and, for a recurring event, the occurrences that
were changed (RECURRENCE-ID). Edits keep every property Plume does not know, so nothing written by the
cloud or another client is lost. Times are written in the session's time zone, with its VTIMEZONE.
"""
import os
import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
import meeting
from plume_core import icalmore
from plume_core.store import fold
from icalendar import Alarm, Calendar, Event, Timezone, TimezoneDaylight, TimezoneStandard, vCalAddress, vRecur, vUri

PRODID = "-//Orneos//Plume//FR"
MAX_OCCURRENCES = 1000


def zone_key():
    tz = os.environ.get("TZ", "").lstrip(":")
    if "/" in tz:
        return tz
    path = os.path.realpath("/etc/localtime")
    if "zoneinfo/" in path:
        return path.split("zoneinfo/", 1)[1]
    try:                                    # Windows: no /etc/localtime, Qt knows the IANA name
        from PySide6.QtCore import QTimeZone  # noqa: PLC0415
        key = bytes(QTimeZone.systemTimeZoneId().data()).decode()
    except ImportError:
        key = ""
    return key if "/" in key else "UTC"


def local_zone():
    try:
        return ZoneInfo(zone_key())
    except Exception:
        return timezone.utc


def zone_text(key):
    """The VTIMEZONE of a zone, as text (the hours of work are kept with it)"""
    return vtimezone(key).to_ical().decode()


def trashed(ics):
    """What a thing of the trash was: {title, start, allDay}; None when it cannot be read"""
    try:
        cal = Calendar.from_ical(ics)
    except ValueError:
        return None
    for comp in cal.walk():
        if comp.name in ("VEVENT", "VTODO"):
            when = comp.get("DTSTART") or comp.get("DUE")
            start = getattr(when, "dt", None)
            return {"title": str(comp.get("SUMMARY", "")), "start": start.isoformat() if start is not None else "", "allDay": start is not None and not isinstance(start, datetime)}
    return None


def joined(files):
    """Several calendars as one: (text, how many events)"""
    out, zones, count = Calendar(), set(), 0
    out.add("PRODID", "-//Orneos//Agenda//FR")
    out.add("VERSION", "2.0")
    for raw in files:
        for comp in Calendar.from_ical(raw).subcomponents:
            if comp.name == "VTIMEZONE":
                if str(comp.get("TZID")) in zones:
                    continue
                zones.add(str(comp.get("TZID")))
            count += comp.name in ("VEVENT", "VTODO") and "RECURRENCE-ID" not in comp
            out.add_component(comp)
    return out.to_ical().decode(), count


# ---- reading ---------------------------------------------------------------------------------------------
def parse(ics):
    try:
        return Calendar.from_ical(ics)
    except Exception:
        return None


# Reading the same object again (each redraw of a week reads every series) costs a parse of ~1.5 ms: the parsed
# calendars are kept by their text, read only (writing parses its own copy). The views never wait for them twice.
_READ = {}
_READ_MAX = 4000


def _read(ics):
    cal = _READ.get(ics)
    if cal is None and ics not in _READ:
        cal = parse(ics)
        if len(_READ) >= _READ_MAX:
            for key in list(_READ)[:_READ_MAX // 4]:
                _READ.pop(key, None)
        _READ[ics] = cal
    return cal


def _events(cal):
    return [c for c in cal.walk("VEVENT")] if cal is not None else []


def _master(events):
    return next((e for e in events if "RECURRENCE-ID" not in e), events[0] if events else None)


def _when(value, tz):
    """iCalendar DATE or DATE-TIME → (aware datetime in tz, all_day). Floating times are local."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz), False
    if isinstance(value, date):
        return datetime.combine(value, time(), tz), True
    return None, False


def _span(event, tz):
    """(start, end, all_day) of one VEVENT, end defaulting per RFC 5545."""
    if "DTSTART" not in event:
        return None, None, False
    start, all_day = _when(event.decoded("DTSTART"), tz)
    if start is None:
        return None, None, False
    if "DTEND" in event:
        end, _ = _when(event.decoded("DTEND"), tz)
    elif "DURATION" in event:
        end = start + event.decoded("DURATION")
    else:
        end = start + (timedelta(days=1) if all_day else timedelta())
    if end is None or end < start:
        end = start
    return start, end, all_day


def _rid_key(value, tz):
    moment, all_day = _when(value, tz)
    if moment is None:
        return ""
    return moment.strftime("%Y%m%d") if all_day else moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _rule_set(master, start, all_day):
    """dateutil rruleset of the master's RRULE, RDATE and EXDATE, anchored on start (RDATE alone: a list of dates,
    the start among them)."""
    rule = dict(master["RRULE"]) if "RRULE" in master else {"FREQ": ["DAILY"], "COUNT": [1]}
    anchor = start.replace(tzinfo=None) if all_day else start
    until = rule.get("UNTIL")
    if until:
        value = until[0]
        if all_day:
            value = value.date() if isinstance(value, datetime) else value
            rule["UNTIL"] = [datetime.combine(value, time(23, 59, 59))]
        elif isinstance(value, datetime):
            value = value if value.tzinfo else value.replace(tzinfo=start.tzinfo)
            rule["UNTIL"] = [value.astimezone(timezone.utc)]
        else:
            rule["UNTIL"] = [datetime.combine(value, time(23, 59, 59), start.tzinfo).astimezone(timezone.utc)]
    text = vRecur(rule).to_ical().decode()
    rules = rrulestr(f"RRULE:{text}", dtstart=anchor, forceset=True, ignoretz=False)

    def moments(prop):
        values = master.get(prop)
        if values is None:
            return []
        values = values if isinstance(values, list) else [values]
        found = []
        for entry in values:
            for item in getattr(entry, "dts", []):
                moment, _ = _when(item.dt, start.tzinfo)
                if moment is not None:
                    found.append(moment.replace(tzinfo=None) if all_day else moment)
        return found

    for moment in moments("EXDATE"):
        rules.exdate(moment)
    for moment in moments("RDATE"):
        rules.rdate(moment)
    return rules


def index(ics, my_addresses=()):
    """Columns for the cache: uid, title, start/end timestamps, recurring, pending invitation."""
    tz = local_zone()
    events = _events(_read(ics))
    master = _master(events)
    if master is None:
        return None
    start, end, all_day = _span(master, tz)
    if start is None:
        return None
    recurring = "RRULE" in master or "RDATE" in master
    last = end
    if recurring:
        last = None
        rule = master.get("RRULE")
        if rule is None or "UNTIL" in rule or "COUNT" in rule:
            try:
                occurrences = list(_rule_set(master, start, all_day))
                if occurrences:
                    tail = occurrences[-1]
                    tail = tail.replace(tzinfo=tz) if tail.tzinfo is None else tail
                    last = tail + (end - start)
            except Exception:
                last = None
    for override in events:
        if override is not master:
            o_start, o_end, _ = _span(override, tz)
            if o_start is not None:
                start = min(start, o_start)
                if last is not None:
                    last = max(last, o_end)
    pending = any(_my_status(e, my_addresses) == "NEEDS-ACTION" for e in events) if my_addresses else False
    return {
        "uid": str(master.get("UID", "")),
        "title": str(master.get("SUMMARY", "")),
        "start_ts": int(start.timestamp()),
        "end_ts": int(last.timestamp()) if last is not None else None,
        "recurring": recurring,
        "pending": pending,
    }


def priority_marks(priority):
    """A task's priority as Tâches shows it: iCalendar says 1 for the highest, 9 for the lowest, 0 for none."""
    priority = int(priority or 0)
    return "" if not priority else "!!!" if priority < 5 else "!!" if priority == 5 else "!"


def search_text(ics):
    """An object's text to look words up in: folded (no accents, lower case), its broken lines joined."""
    text = (ics or "").replace("\r\n ", "").replace("\n ", "").replace("\\,", ",").replace("\\;", ";").replace("\\n", " ")
    return fold(text)


def _address(value):
    return str(value).lower().removeprefix("mailto:").strip()


def _attendees(event):
    values = event.get("ATTENDEE")
    if values is None:
        return []
    return values if isinstance(values, list) else [values]


def _my_status(event, my_addresses):
    for attendee in _attendees(event):
        if _address(attendee) in my_addresses:
            return str(attendee.params.get("PARTSTAT", "NEEDS-ACTION")).upper()
    return ""


def _call(event):
    """(link, provider) of the event's video call: Google Meet, Teams, Zoom, Orneos Meet… (meeting.py)."""
    return meeting.in_event(lambda key: str(event.get(key, "") or ""))


def _meet_link(event):
    return _call(event)[0]


def _occurrence(event, start, end, all_day, rid, recurring, my_addresses):
    my_status = _my_status(event, my_addresses)
    return {
        "rid": rid,
        "uid": str(event.get("UID", "")),
        "title": str(event.get("SUMMARY", "")) or "",
        "location": str(event.get("LOCATION", "") or ""),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "startTs": start.timestamp(),
        "endTs": end.timestamp(),
        "allDay": all_day,
        "recurring": recurring,
        "cancelled": str(event.get("STATUS", "")).upper() == "CANCELLED",
        "myStatus": my_status,
        "meet": _meet_link(event),
        "meetName": _call(event)[1],
        "alarms": sorted({m for m in (_simple_alarm(sub) for sub in event.walk("VALARM")) if m is not None}),
        "organizer": _address(event["ORGANIZER"]) if "ORGANIZER" in event else "",
        **icalmore.brief(event, my_addresses),
    }


def occurrences(ics, range_start, range_end, my_addresses=(), cancelled=False):
    """Occurrences overlapping [range_start, range_end) (aware datetimes), in the session's zone. cancelled: those called
    off too (the views show them struck out)."""
    tz = local_zone()
    events = _events(_read(ics))
    master = _master(events)
    if master is None:
        return []
    overrides = {}
    for event in events:
        if event is not master and "RECURRENCE-ID" in event:
            overrides[_rid_key(event.decoded("RECURRENCE-ID"), tz)] = event
    start, end, all_day = _span(master, tz)
    if start is None:
        return []
    duration = end - start
    found = []
    recurring = "RRULE" in master or "RDATE" in master
    if recurring:
        try:
            rules = _rule_set(master, start, all_day)
        except Exception:
            rules = None
        if rules is not None:
            lo, hi = range_start - duration, range_end
            if all_day:
                lo, hi = lo.astimezone(tz).replace(tzinfo=None), hi.astimezone(tz).replace(tzinfo=None)
            for count, moment in enumerate(rules.between(lo, hi, inc=True)):
                if count >= MAX_OCCURRENCES:
                    break
                moment = moment.replace(tzinfo=tz) if moment.tzinfo is None else moment.astimezone(tz)
                rid = _rid_key(moment.date() if all_day else moment, tz)
                if rid in overrides:
                    continue
                o_end = moment + duration
                if o_end > range_start or (o_end == moment and moment >= range_start):
                    found.append(_occurrence(master, moment, o_end, all_day, rid, True, my_addresses))
    elif end > range_start and start < range_end or (start == end and range_start <= start < range_end):
        # one date of a series, the only one here with the others asked: it is told apart by its date
        rid = _rid_key(master.decoded("RECURRENCE-ID"), tz) if "RECURRENCE-ID" in master else ""
        found.append(_occurrence(master, start, end, all_day, rid, recurring, my_addresses))
    for rid, event in overrides.items():
        o_start, o_end, o_all_day = _span(event, tz)
        if o_start is not None and (o_end > range_start and o_start < range_end):
            item = _occurrence(event, o_start, o_end, o_all_day, rid, True, my_addresses)
            found.append(item)
    return found if cancelled else [item for item in found if not item["cancelled"]]


# ---- reminders: the ones Plume edits are "N minutes before the start" shown on screen; any other (an e-mail,
# a fixed date, after the end) is kept as it is --------------------------------------------------------------
def _simple_alarm(sub):
    """Minutes before the start (negative: after it, like 9:00 on the day of an all-day event), or None."""
    trigger = sub.get("TRIGGER")
    if trigger is None or not isinstance(trigger.dt, timedelta):
        return None
    if str(trigger.params.get("RELATED", "START")).upper() != "START":
        return None
    if str(sub.get("ACTION", "DISPLAY")).upper() not in ("DISPLAY", "AUDIO"):
        return None
    return int(-trigger.dt.total_seconds() // 60)


def _zone_times(event, start, end, all_day):
    """"HH:MM – HH:MM" of the event in its own time zone, when that is not the session's ("" otherwise)."""
    key = _tzid(event)
    if not key or all_day or start is None:
        return ""
    try:
        zone = ZoneInfo(key)
    except Exception:
        return ""
    return start.astimezone(zone).strftime("%H:%M") + " – " + end.astimezone(zone).strftime("%H:%M")


def _tzid(event, which="DTSTART"):
    start = event.get(which)
    value = start.dt if start is not None else None
    if isinstance(value, datetime) and value.tzinfo is not None:
        key = getattr(value.tzinfo, "key", None) or str(start.params.get("TZID", ""))
        return key if key and key != zone_key() else ""
    return ""


# ---- repetition: what the editor shows and writes ---------------------------------------------------------
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
EDITABLE_PARTS = {"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "COUNT", "UNTIL", "WKST"}


def repeat_info(rule, start=None):
    """The RRULE as the editor sees it: {freq, interval, byday, monthly ("day"/"weekday"), nth, count, until,
    editable, text}. editable is False for a rule the editor cannot show (it is then kept as it is)."""
    if rule is None:
        return {"freq": "", "interval": 1, "byday": [], "monthly": "day", "nth": 0, "count": 0, "until": "",
                "editable": True, "text": ""}
    def first(key, default=None):
        value = rule.get(key)
        return value[0] if isinstance(value, list) and value else (value if value not in (None, []) else default)
    freq = str(first("FREQ", "")).upper()
    byday = [str(d).upper() for d in (rule.get("BYDAY") or [])]
    editable = set(k.upper() for k in rule.keys()) <= EDITABLE_PARTS and freq in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
    monthly, nth = "day", 0
    plain = [d for d in byday if d in DAYS]
    if freq == "WEEKLY":
        editable = editable and len(plain) == len(byday)
    elif freq == "MONTHLY" and byday:
        m = re.fullmatch(r"([+-]?\d)(MO|TU|WE|TH|FR|SA|SU)", byday[0]) if len(byday) == 1 else None
        if m and -1 <= int(m.group(1)) <= 5 and int(m.group(1)) != 0:
            monthly, nth, plain = "weekday", int(m.group(1)), [m.group(2)]
        else:
            editable = False
    elif byday:
        editable = editable and freq == "DAILY" and len(plain) == len(byday)
    if "BYMONTHDAY" in rule:
        days = rule.get("BYMONTHDAY") or []
        editable = editable and freq == "MONTHLY" and len(days) == 1 and start is not None and int(days[0]) == start.day
    until = first("UNTIL")
    if isinstance(until, datetime):
        until = (until if until.tzinfo else until.replace(tzinfo=local_zone())).astimezone(local_zone()).date()
    return {
        "freq": freq, "interval": int(first("INTERVAL", 1) or 1), "byday": plain, "monthly": monthly, "nth": nth,
        "count": int(first("COUNT", 0) or 0), "until": until.isoformat() if isinstance(until, date) else "",
        "editable": editable, "text": vRecur(rule).to_ical().decode(),
    }


def _until_value(day, start):
    """UNTIL for the last day `day` (a date): a DATE for an all-day series, else the end of that local day in
    UTC (a floating series keeps a floating UNTIL)."""
    if not isinstance(start, datetime):
        return day
    end = datetime.combine(day, time(23, 59, 59))
    if start.tzinfo is None:
        return end
    return end.replace(tzinfo=start.tzinfo).astimezone(timezone.utc)


def build_rule(repeat, start):
    """vRecur from the editor's repeat {freq, interval, byday, monthly, nth, count, until}, or None."""
    freq = str(repeat.get("freq") or "").upper()
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None
    rule = {"FREQ": freq}
    interval = int(repeat.get("interval") or 1)
    if interval > 1:
        rule["INTERVAL"] = interval
    days = [d for d in (repeat.get("byday") or []) if d in DAYS]
    if freq == "WEEKLY" and days:
        weekday = DAYS[start.weekday()]
        if days != [weekday]:
            rule["BYDAY"] = sorted(set(days), key=DAYS.index)
    elif freq == "DAILY" and days and len(days) < 7:
        rule["BYDAY"] = sorted(set(days), key=DAYS.index)
    elif freq == "MONTHLY" and repeat.get("monthly") == "weekday":
        nth = int(repeat.get("nth") or 0) or ((start.day - 1) // 7 + 1)
        rule["BYDAY"] = [f"{nth}{DAYS[start.weekday()]}"]
    count = int(repeat.get("count") or 0)
    until = str(repeat.get("until") or "")
    if count > 0:
        rule["COUNT"] = count
    elif until:
        rule["UNTIL"] = _until_value(date.fromisoformat(until[:10]), start)
    return vRecur(rule)


def details(ics, rid="", my_addresses=()):
    """Everything the event card and the editor need, for the master or one occurrence."""
    tz = local_zone()
    events = _events(_read(ics))
    master = _master(events)
    if master is None:
        return {}
    event = master
    if rid:
        for candidate in events:
            if "RECURRENCE-ID" in candidate and _rid_key(candidate.decoded("RECURRENCE-ID"), tz) == rid:
                event = candidate
    start, end, all_day = _span(event, tz)
    if event is master and rid and start is not None:
        moment = (datetime.strptime(rid, "%Y%m%d").replace(tzinfo=tz) if len(rid) == 8
                  else datetime.strptime(rid, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(tz))
        start, end = moment, moment + (end - start)
    rule = master.get("RRULE")
    freq = str(rule.get("FREQ", [""])[0]) if rule is not None else ""
    organizer = event.get("ORGANIZER")
    alarms, others = [], 0
    for sub in event.walk("VALARM"):
        minutes = _simple_alarm(sub)
        if minutes is None:
            others += 1
        elif str(minutes) not in alarms:
            alarms.append(str(minutes))
    people = []
    for attendee in _attendees(event):
        people.append({
            "email": _address(attendee),
            "name": str(attendee.params.get("CN", "")),
            "status": str(attendee.params.get("PARTSTAT", "NEEDS-ACTION")).upper(),
            "optional": str(attendee.params.get("ROLE", "")).upper() == "OPT-PARTICIPANT",
            "role": str(attendee.params.get("ROLE", "") or "REQ-PARTICIPANT").upper(),
            "type": str(attendee.params.get("CUTYPE", "") or "INDIVIDUAL").upper(),
            "lost": str(attendee.params.get("SCHEDULE-STATUS", "")).strip('"')[:2] in ("3.", "5."),      # the invitation did not reach them
        })
    return {
        "uid": str(master.get("UID", "")),
        "rid": rid,
        "title": str(event.get("SUMMARY", "") or ""),
        "location": str(event.get("LOCATION", "") or ""),
        "description": str(event.get("DESCRIPTION", "") or ""),
        "start": start.isoformat() if start else "",
        "end": end.isoformat() if end else "",
        "allDay": all_day,
        "freq": freq,
        "recurring": rule is not None,
        "repeat": repeat_info(rule, start),
        "alarm": alarms[0] if alarms else "",
        "alarms": alarms,
        "otherAlarms": others,
        "tzid": _tzid(event),
        "zoneTimes": _zone_times(event, start, end, all_day),
        "organizer": _address(organizer) if organizer is not None else "",
        "organizerName": str(organizer.params.get("CN", "")) if organizer is not None else "",
        "attendees": people,
        "myStatus": _my_status(event, my_addresses),
        "meet": _meet_link(event),
        "meetName": _call(event)[1],
        **icalmore.full(event, my_addresses),
    }


# ---- writing ---------------------------------------------------------------------------------------------
def vtimezone(key, year=None):
    """VTIMEZONE for key, with yearly rules read from the zone's transitions of the current year."""
    tz = ZoneInfo(key)
    year = year or datetime.now().year
    comp = Timezone()
    comp.add("TZID", key)
    transitions = []
    day = datetime(year, 1, 1, 12, tzinfo=tz)
    previous = day.utcoffset()
    for _ in range(366):
        nxt = (day.astimezone(timezone.utc) + timedelta(days=1)).astimezone(tz)
        if nxt.utcoffset() != previous:
            instant = day.astimezone(timezone.utc)
            for _hour in range(25):
                instant += timedelta(hours=1)
                if instant.astimezone(tz).utcoffset() != previous:
                    break
            transitions.append((instant, previous, instant.astimezone(tz).utcoffset()))
            previous = nxt.utcoffset()
        day = nxt
    if not transitions:
        std = TimezoneStandard()
        std.add("DTSTART", datetime(1970, 1, 1))
        std.add("TZOFFSETFROM", previous)
        std.add("TZOFFSETTO", previous)
        std.add("TZNAME", datetime.now(tz).tzname() or key)
        comp.add_component(std)
        return comp
    for instant, before, after in transitions:
        wall = (instant + before).replace(tzinfo=None)
        sub = TimezoneDaylight() if after > before else TimezoneStandard()
        month_days = ((wall.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
        nth = -1 if wall.day + 7 > month_days else (wall.day - 1) // 7 + 1
        weekday = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"][wall.weekday()]
        sub.add("DTSTART", datetime.combine(_nth_weekday(1970, wall.month, wall.weekday(), nth), wall.time()))
        sub.add("TZOFFSETFROM", before)
        sub.add("TZOFFSETTO", after)
        sub.add("TZNAME", instant.astimezone(tz).tzname() or key)
        sub.add("RRULE", {"FREQ": "YEARLY", "BYMONTH": wall.month, "BYDAY": f"{nth}{weekday}"})
        comp.add_component(sub)
    return comp


def _nth_weekday(year, month, weekday, nth):
    """The nth (1-based, or -1 for the last) given weekday of a month: the first onset of a zone rule."""
    if nth > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))
    last = (date(year, month, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _parse_local(value, all_day, zone=""):
    """"2026-10-22T12:30" or "2026-10-22" from the editor → date or aware datetime in the session's zone (or the one said)."""
    moment = datetime.fromisoformat(value)
    if all_day:
        return moment.date()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(zone) if zone else local_zone())
    return moment.astimezone(ZoneInfo(zone) if zone else local_zone())


def _set_times(event, fields):
    all_day = bool(fields.get("allDay"))
    zone = str(fields.get("zone") or "")            # its hours are those of there, and stay so
    start = _parse_local(fields["start"], all_day, zone)
    end = _parse_local(fields.get("end") or fields["start"], all_day, str(fields.get("zoneEnd") or zone))
    if all_day and end <= start:
        end = start + timedelta(days=1)
    if not all_day and end < start:
        end = start
    # the same times as before: left as they are, in their own time zone (a meeting set in New York stays
    # at 9:00 there, through the changes of summer time on both sides)
    tz = local_zone()
    before, after, was_all_day = _span(event, tz)
    if before is not None and was_all_day == all_day:
        same = (before.date() == start and after.date() == end) if all_day else (before == start and after == end)
        if same and (not zone or zone == _tzid(event)):
            return
    was = _tzid(event)
    if was and not zone and not all_day:            # moved from here: still a meeting of there
        try:
            start, end = start.astimezone(ZoneInfo(was)), end.astimezone(ZoneInfo(was))
        except Exception:  # noqa: BLE001 - a zone unknown here
            pass
    for key in ("DTSTART", "DTEND", "DURATION"):
        event.pop(key, None)
    event.add("DTSTART", start)
    event.add("DTEND", end)


def _set_text(event, key, value):
    event.pop(key, None)
    if value:
        event.add(key, value)


def _set_meet(event, url):
    """The Orneos Meet room of the event in CONFERENCE, as the cloud's Agenda writes it (since 6.7): a room
    taken away leaves it too, or it would come back from there. A Teams or Google conference stays."""
    if meeting.find(url)[1] != "Orneos Meet":
        url = ""
    values = event.get("CONFERENCE")
    values = [] if values is None else values if isinstance(values, list) else [values]
    kept = [v for v in values if meeting.find(str(v))[1] != "Orneos Meet"]
    if url:
        conference = vUri(url)
        conference.params["VALUE"] = "URI"
        conference.params["LABEL"] = "Orneos Meet"
        conference.params["FEATURE"] = ["AUDIO", "VIDEO", "CHAT"]
        kept.append(conference)
    event.pop("CONFERENCE", None)
    for value in kept:
        event.add("CONFERENCE", value, encode=0)


def _apply(event, fields, me):
    """Fields of the editor onto one VEVENT (only the keys present are touched)."""
    if "title" in fields:
        _set_text(event, "SUMMARY", fields["title"].strip())
    if "location" in fields:
        _set_text(event, "LOCATION", fields["location"].strip())
    if "description" in fields:
        _set_text(event, "DESCRIPTION", fields["description"].strip())
    if "meet" in fields:
        _set_meet(event, str(fields["meet"] or "").strip())
    if "start" in fields:
        _set_times(event, fields)
    if "alarms" in fields or "alarm" in fields:
        wanted = fields["alarms"] if "alarms" in fields else [fields["alarm"]]
        minutes = []
        for value in wanted or []:
            if str(value) not in ("", "-1", "None"):
                try:
                    if int(value) not in minutes:
                        minutes.append(int(value))
                except (TypeError, ValueError):
                    pass
        # only the reminders Plume shows are replaced: an e-mail, a fixed date… stay
        for sub in list(event.subcomponents):
            if sub.name == "VALARM" and _simple_alarm(sub) is not None:
                event.subcomponents.remove(sub)
        for value in minutes:
            alarm = Alarm()
            alarm.add("ACTION", "DISPLAY")
            alarm.add("DESCRIPTION", fields.get("title") or str(event.get("SUMMARY", "")))
            alarm.add("TRIGGER", timedelta(minutes=-value))
            event.add_component(alarm)
    icalmore.put(event, {k: v for k, v in fields.items() if k != "roles"})
    if "attendees" in fields:
        current = {_address(a): a for a in _attendees(event)}
        event.pop("ATTENDEE", None)
        names = {str(k).lower(): str(v) for k, v in (fields.get("guestNames") or {}).items()}
        optional = {str(e).lower() for e in fields.get("optional") or []}
        wanted = [e.strip().lower() for e in fields["attendees"] if e and "@" in e]
        for email in wanted:
            attendee = current.get(email)
            if attendee is None:
                attendee = vCalAddress(f"mailto:{email}")
                attendee.params["PARTSTAT"] = "NEEDS-ACTION"
                attendee.params["RSVP"] = "TRUE"
                attendee.params["CUTYPE"] = "INDIVIDUAL"
            if names.get(email) and names[email] != email and "CN" not in attendee.params:
                attendee.params["CN"] = names[email]
            if "optional" in fields:
                attendee.params["ROLE"] = "OPT-PARTICIPANT" if email in optional else "REQ-PARTICIPANT"
            elif "ROLE" not in attendee.params:
                attendee.params["ROLE"] = "REQ-PARTICIPANT"
            event.add("ATTENDEE", attendee, encode=0)
        if wanted and "ORGANIZER" not in event and me.get("email"):
            organizer = vCalAddress(f"mailto:{me['email']}")
            if me.get("name"):
                organizer.params["CN"] = me["name"]
            event.add("ORGANIZER", organizer, encode=0)
        if not wanted:
            event.pop("ORGANIZER", None)
    if "roles" in fields:
        icalmore.put(event, {"roles": fields["roles"]})
    event.pop("DTSTAMP", None)
    event.add("DTSTAMP", datetime.now(timezone.utc))
    seq = int(event.get("SEQUENCE", 0) or 0)
    event.pop("SEQUENCE", None)
    event.add("SEQUENCE", seq + 1)


def _ensure_zone(cal):
    for key in {zone_key()} | {_tzid(e, k) for e in cal.walk("VEVENT") for k in ("DTSTART", "DTEND")} - {""}:
        _add_zone(cal, key)


def _add_zone(cal, key):
    if key == "UTC":
        return
    for comp in cal.walk("VTIMEZONE"):
        if str(comp.get("TZID")) == key:
            return
    try:
        cal.subcomponents.insert(0, vtimezone(key))
    except Exception:
        pass


def new_event(fields, me=None):
    """(uid, ics) of a new event from the editor's fields."""
    uid = f"{uuid.uuid4()}"
    cal = Calendar()
    cal.add("PRODID", PRODID)
    cal.add("VERSION", "2.0")
    cal.add("CALSCALE", "GREGORIAN")
    event = Event()
    event.add("UID", uid)
    event.add("CREATED", datetime.now(timezone.utc))
    _apply(event, fields, me or {})
    rule = _wanted_rule(fields, event)
    if rule is not None:
        event.add("RRULE", rule)
    cal.add_component(event)
    _ensure_zone(cal)
    return uid, cal.to_ical().decode()


def _exception(cal, master, rid, tz):
    """The occurrence of this day on its own (RECURRENCE-ID): the one already there, or a copy of the series added to cal"""
    target = next((e for e in _events(cal) if "RECURRENCE-ID" in e and _rid_key(e.decoded("RECURRENCE-ID"), tz) == rid), None)
    if target is not None or master is None:
        return target
    target = Event()
    for key, value in master.property_items(recursive=False):
        if key not in ("BEGIN", "END", "RRULE", "RDATE", "EXDATE", "RECURRENCE-ID", "DTSTART", "DTEND", "DURATION"):
            target.add(key, value, encode=0)
    origin = _rid_value(rid, master, tz)
    start, end, _ = _span(master, tz)
    target.add("RECURRENCE-ID", origin)
    target.add("DTSTART", origin)
    target.add("DTEND", origin + (end - start) if isinstance(origin, datetime) else origin + timedelta(days=max(1, (end - start).days)))
    cal.add_component(target)
    return target


def _series(events):
    """The object the dates of a series come from; None when only some of its dates are here (asked to two of them)."""
    return next((e for e in events if "RECURRENCE-ID" not in e), None)


def update_event(ics, fields, rid="", scope="all", me=None):
    """Edited ics. scope "this" changes one occurrence (RECURRENCE-ID), "all" the whole series, moved as that one is."""
    cal = parse(ics)
    events = _events(cal)
    master = _series(events)
    tz = local_zone()
    if master is None:                      # only some dates of a series are here: the one meant, never another
        target = (_exception(cal, None, rid, tz) if rid else None) or events[0]
        _change(target, {k: v for k, v in fields.items() if k not in ("repeat", "freq", "rrule")}, me)
    elif rid and scope == "this" and ("RRULE" in master or "RDATE" in master):
        _change(_exception(cal, master, rid, tz), {k: v for k, v in fields.items() if k not in ("repeat", "freq", "rrule")}, me)
    else:
        _whole(cal, master, rid, fields, me)
    _ensure_zone(cal)
    return cal.to_ical().decode()


def _change(event, fields, me):
    """_apply; at another time, everybody has to answer again (except who organises, and the rooms)"""
    tz = local_zone()
    was = _span(event, tz)
    _apply(event, fields, me or {})
    if was[0] is None or _span(event, tz) == was:
        return
    organizer = _address(event["ORGANIZER"]) if "ORGANIZER" in event else ""
    for attendee in _attendees(event):
        if _address(attendee) != organizer and str(attendee.params.get("CUTYPE", "")).upper() not in ("ROOM", "RESOURCE"):
            attendee.params["PARTSTAT"] = "NEEDS-ACTION"


# ---- everything of a series that names a date follows its start (as js/agenda-ics.js does: a change goes in both) ----
_NOT_TEXT = ("start", "end", "allDay", "zone", "zoneEnd", "repeat", "freq", "rrule", "status", "guestNames", "optional", "roles")


def _wall(value, zone):
    """The hour of a clock of there, without its zone"""
    if isinstance(value, datetime):
        return value.astimezone(zone).replace(tzinfo=None) if value.tzinfo else value
    return datetime.combine(value, time())


def _home_zone(event):
    key = _tzid(event)
    try:
        return ZoneInfo(key) if key else local_zone()
    except Exception:  # noqa: BLE001 - a zone unknown here
        return local_zone()


def _dates_of(event, key):
    """The dates left out of a series (EXDATE), or added to it (RDATE)"""
    values = event.get(key)
    if values is None:
        return []
    return [item.dt[0] if isinstance(item.dt, tuple) else item.dt
            for entry in (values if isinstance(values, list) else [values]) for item in getattr(entry, "dts", [])]


def _put_dates(event, key, values):
    event.pop(key, None)
    for value in values:
        event.add(key, value)


def _really(event, fields):
    """Of the fields given, those that change something here (the editor gives them all)"""
    def shape(one):
        for key in ("DTSTAMP", "SEQUENCE", "LAST-MODIFIED"):
            one.pop(key, None)
        return one.to_ical()
    out = {}
    before = shape(Event.from_ical(event.to_ical()))
    for key, value in fields.items():
        if key in _NOT_TEXT:
            continue
        if key == "alarms" and {str(v) for v in value or []} == {str(m) for m in (_simple_alarm(a) for a in event.subcomponents if a.name == "VALARM") if m is not None}:
            continue
        one = {key: value} | ({k: fields[k] for k in ("guestNames", "optional", "roles") if k in fields} if key == "attendees" else {})
        copy = Event.from_ical(event.to_ical())
        _apply(copy, one, {})
        if shape(copy) != before:
            out.update(one)
    return out


def _same_rule(fields, master):
    """The editor gives the repetition as it was: it is not a wish about it"""
    if "rrule" in fields:
        return False
    repeat, rule = fields.get("repeat"), master.get("RRULE")
    if not isinstance(repeat, dict):
        return not fields.get("freq") or (rule is not None and str(rule.get("FREQ", [""])[0]).upper() == str(fields["freq"]).upper()) if "freq" in fields else True
    if repeat.get("keep"):
        return True
    start = master.decoded("DTSTART")
    one, two = build_rule(repeat, start), build_rule(repeat_info(rule, start), start) if rule is not None else None
    return (one is None and two is None) or (one is not None and two is not None and repeat_info(rule, start)["editable"] and one.to_ical() == two.to_ical())


def _shift_rule(rule, was, now):
    """The weekdays (or the day of the month) of a rule follow a start moved by whole days"""
    days = (now - was).days
    byday = [str(d).upper() for d in rule.get("BYDAY") or []]
    if not days:
        return
    freq = str((rule.get("FREQ") or [""])[0]).upper()
    if freq == "WEEKLY" and byday:
        rule["BYDAY"] = [DAYS[now.weekday()]] if len(byday) == 1 else [DAYS[(DAYS.index(d[-2:]) + days) % 7] for d in byday]
        return
    if len(byday) == 1 and len(byday[0]) > 2:
        nth = -1 if byday[0].startswith("-") or now.day > 28 else (now.day - 1) // 7 + 1
        rule["BYDAY"] = [f"{nth}{DAYS[now.weekday()]}"]
    if len(rule.get("BYMONTHDAY") or []) == 1:
        rule["BYMONTHDAY"] = [now.day]
    if freq == "YEARLY" and len(rule.get("BYMONTH") or []) == 1:
        rule["BYMONTH"] = [now.month]


def _shift_until(rule, master, go, day, old, new):
    """The end of a rule, when the series moved: never before its last date, and written as its start is"""
    until = (rule.get("UNTIL") or [None])[0]
    if until is None:
        return
    start, _, was_day = _span(master, local_zone())
    bare = Event.from_ical(master.to_ical())
    bare.pop("EXDATE", None)
    bare.pop("RDATE", None)
    moments = list(_rule_set(bare, start, was_day))
    last = go(_wall(moments[-1] if moments else start, old) if not was_day else (moments[-1] if moments else start.replace(tzinfo=None)))
    whole = was_day or not isinstance(until, datetime)
    end = datetime.combine(until.date() if isinstance(until, datetime) else until, time(23, 59, 59)) if whole else _wall(until, old)
    late = max(end, last)
    if day:
        rule["UNTIL"] = [late.date()]
    elif whole or end < last:
        rule["UNTIL"] = [datetime.combine(late.date(), time(23, 59, 59), new).astimezone(timezone.utc)]


def _whole(cal, master, rid, fields, me):
    """The whole series: its start moves as the date rid was moved, its length is the one given"""
    tz = local_zone()
    fields = dict(fields)
    start, end, was_day = _span(master, tz)
    others = [e for e in _events(cal) if e is not master and "RECURRENCE-ID" in e]
    repeats = "RRULE" in master or "RDATE" in master
    own = not _same_rule(fields, master)
    if repeats and not own:
        for key in ("repeat", "freq"):
            fields.pop(key, None)
    texts = _really(master, fields) if others else {}
    rule = None
    if repeats and "start" in fields:
        day, zone = bool(fields.get("allDay")), str(fields.get("zone") or "")
        old = tz if was_day else _home_zone(master)
        new = ZoneInfo(zone) if zone else tz if was_day else old
        first, last = _parse_local(fields["start"], day, zone), _parse_local(fields.get("end") or fields["start"], day, str(fields.get("zoneEnd") or zone))
        length = max(last - first, timedelta(days=1) if day else timedelta())
        here, there = _wall(_rid_value(rid, master, tz) if rid else master.decoded("DTSTART"), old), _wall(first, new)
        shift = there - here if day == was_day else timedelta(days=(there.date() - here.date()).days)

        def go(wall):
            return wall + shift if day == was_day else datetime.combine(wall.date() + shift, there.time())

        def write(wall):
            return wall.date() if day else wall.replace(tzinfo=new)

        moved = bool(shift) or day != was_day or (not day and str(new) != str(old))
        head = _wall(master.decoded("DTSTART"), old)
        for event in others:
            origin = event.decoded("RECURRENCE-ID")
            o_start, o_end, o_day = _span(event, tz)
            if o_start is None:
                continue
            target = go(_wall(origin, old))
            put = None
            if o_day == was_day and o_start == _when(origin, tz)[0] and o_end - o_start == end - start:
                put = target                # only its words were changed: it keeps the hour of the series
            elif o_day != day:
                put = datetime.combine(o_start.date(), time() if day else target.time())
            if put is not None:
                for key in ("DTSTART", "DTEND", "DURATION"):
                    event.pop(key, None)
                event.add("DTSTART", write(put))
                event.add("DTEND", write(put) + length if day else (write(put).astimezone(timezone.utc) + length).astimezone(new))
            if moved:
                event.pop("RECURRENCE-ID", None)
                event.add("RECURRENCE-ID", write(target))
        if "RRULE" in master and not own:
            rule = vRecur(dict(master["RRULE"]))
            _shift_rule(rule, head.date(), go(head).date())
            if moved:
                _shift_until(rule, master, go, day, old, new)
        if moved:
            for key in ("EXDATE", "RDATE"):
                _put_dates(master, key, [write(go(_wall(value, old))) for value in _dates_of(master, key)])
        begin = write(go(head))
        fields["start"] = begin.isoformat()
        fields["end"] = (begin + length if day else (begin.astimezone(timezone.utc) + length).astimezone(new)).isoformat()
    _change(master, fields, me)
    if rule is not None:
        master.pop("RRULE", None)
        master.add("RRULE", rule)
    if own:
        _set_rule(master, fields)
        if repeats and "RRULE" not in master:   # no longer repeated: one date is left
            _put_dates(master, "EXDATE", [])
            _put_dates(master, "RDATE", [])
            for event in others:
                cal.subcomponents.remove(event)
            others = []
    if texts:
        for event in others:
            _apply(event, texts, me or {})


def _wanted_rule(fields, event):
    """The RRULE the editor asks for (None: no repetition). "repeat" (full) wins over "freq" (simple)."""
    start = event.decoded("DTSTART") if "DTSTART" in event else None
    if fields.get("rrule"):                 # as a sentence says it (« FREQ=WEEKLY;BYDAY=MO »)
        return vRecur.from_ical(str(fields["rrule"]))
    if isinstance(fields.get("repeat"), dict):
        return build_rule(fields["repeat"], start) if start is not None else None
    if fields.get("freq"):
        return vRecur({"FREQ": fields["freq"]})
    return None


def _set_rule(master, fields):
    repeat = fields.get("repeat")
    if "rrule" in fields:
        master.pop("RRULE", None)
        if fields["rrule"]:
            master.add("RRULE", _wanted_rule(fields, master))
        return
    if isinstance(repeat, dict):
        if repeat.get("keep"):
            return
        rule = _wanted_rule(fields, master)
        master.pop("RRULE", None)
        if rule is not None:
            master.add("RRULE", rule)
        return
    if "freq" in fields:
        rule = master.get("RRULE")
        if fields["freq"]:
            if rule is None or str(rule.get("FREQ", [""])[0]) != fields["freq"]:
                master.pop("RRULE", None)
                master.add("RRULE", {"FREQ": fields["freq"]})
        else:
            master.pop("RRULE", None)


# ---- "this and the following ones": the series ends before the occurrence, a new one starts there --------
def _plain_moments(master, start, all_day, limit):
    """The RRULE's moments (EXDATE ignored, as COUNT counts them) before limit."""
    rule = dict(master["RRULE"])
    rule.pop("UNTIL", None)                 # only the moments before limit count, which is before any UNTIL
    text = vRecur(rule).to_ical().decode()
    anchor = start.replace(tzinfo=None) if all_day else start
    stop = limit.replace(tzinfo=None) if all_day and isinstance(limit, datetime) else limit
    found = 0
    for moment in rrulestr(f"RRULE:{text}", dtstart=anchor, ignoretz=False):
        if moment >= stop:
            break
        found += 1
    return found


def _end_before(master, rid, tz):
    """(master with its RRULE ended just before the occurrence rid, how many came before) or (None, 0)."""
    start, _, all_day = _span(master, tz)
    origin = _rid_value(rid, master, tz)
    limit = datetime.combine(origin, time()) if not isinstance(origin, datetime) else origin
    before = _plain_moments(master, start, all_day, limit)
    if before == 0:
        return None, 0
    rule = dict(master["RRULE"])
    rule.pop("COUNT", None)
    rule.pop("UNTIL", None)
    dtstart = master.decoded("DTSTART")
    if isinstance(origin, datetime):
        last = origin - timedelta(seconds=1)
        rule["UNTIL"] = last.astimezone(timezone.utc) if getattr(dtstart, "tzinfo", None) else last.astimezone(tz).replace(tzinfo=None)
    else:
        rule["UNTIL"] = origin - timedelta(days=1)
    master.pop("RRULE", None)
    master.add("RRULE", rule)
    return master, before


def _later(event, origin, tz):
    """True for an override at or after the occurrence origin."""
    moment, _ = _when(event.decoded("RECURRENCE-ID"), tz)
    limit, _ = _when(origin, tz)
    return moment is not None and limit is not None and moment >= limit


def _alive(cal):
    """Whether a date is left of it"""
    cal = parse(cal.to_ical())              # as it will be read: a rule just written does not hold its values the same way
    tz = local_zone()
    events = _events(cal)
    master = _series(events)
    if len(events) > (master is not None):
        return True
    if master is None:
        return False
    if "RRULE" not in master and "RDATE" not in master:
        return True
    start, _, all_day = _span(master, tz)
    try:
        return next(iter(_rule_set(master, start, all_day)), None) is not None
    except Exception:  # noqa: BLE001 - a rule nobody can read: it stays
        return True


def _keep_dates(master, keep):
    for key in ("EXDATE", "RDATE"):
        if key in master:
            _put_dates(master, key, [value for value in _dates_of(master, key) if keep(value)])


def _cut_before(cal, master, rid, tz):
    """The series ended just before rid: its rule, the dates left out or added, its changed dates. False when nothing
    is left of it before."""
    start, _, _ = _span(master, tz)
    origin = _rid_value(rid, master, tz)
    limit = _when(origin, tz)[0]
    if limit <= start:
        return False
    if "RRULE" in master and _end_before(master, rid, tz)[0] is None:
        return False
    _keep_dates(master, lambda value: _when(value, tz)[0] < limit)
    for event in _events(cal):
        if event is not master and "RECURRENCE-ID" in event and _later(event, origin, tz):
            cal.subcomponents.remove(event)
    return _alive(cal)


def end_series(ics, rid):
    """ics of the series ended before the occurrence rid (its later changes removed), or None when nothing comes
    before it (the whole series goes)."""
    cal = parse(ics)
    tz = local_zone()
    master = _series(_events(cal))
    if master is None or ("RRULE" not in master and "RDATE" not in master):
        return None
    return cal.to_ical().decode() if _cut_before(cal, master, rid, tz) else None


def split_series(ics, rid, fields, me=None):
    """(old ics, new uid, new ics): the series ends before rid, a new one starts there with its later changes, then takes
    the editor's fields as a whole series does. None when nothing comes before rid."""
    cal, new = parse(ics), parse(ics)
    tz = local_zone()
    master, head = _series(_events(cal)), _series(_events(new))
    if master is None or ("RRULE" not in master and "RDATE" not in master):
        return None
    start, end, all_day = _span(master, tz)
    origin = _rid_value(rid, master, tz)
    limit = _when(origin, tz)[0]
    counted = "RRULE" in master and "COUNT" in master["RRULE"]
    before = _plain_moments(master, start, all_day, datetime.combine(origin, time()) if not isinstance(origin, datetime) else origin) if counted else 0
    if not _cut_before(cal, master, rid, tz):
        return None
    uid = str(uuid.uuid4())
    for event in _events(new):
        if event is not head and not _later(event, origin, tz):
            new.subcomponents.remove(event)
            continue
        event.pop("UID", None)
        event.add("UID", uid)
    _keep_dates(head, lambda value: _when(value, tz)[0] >= limit)
    for key in ("DTSTART", "DTEND", "DURATION", "SEQUENCE", "CREATED"):
        head.pop(key, None)
    head.add("CREATED", datetime.now(timezone.utc))
    head.add("DTSTART", origin)
    head.add("DTEND", origin + (end - start) if isinstance(origin, datetime) else origin + timedelta(days=max(1, (end - start).days)))
    if counted:
        rule = vRecur(dict(head["RRULE"]))
        rule["COUNT"] = [max(1, int(rule["COUNT"][0]) - before)]
        head.pop("RRULE", None)
        head.add("RRULE", rule)
    _whole(new, head, rid, fields, me)
    _ensure_zone(new)
    master.pop("DTSTAMP", None)
    master.add("DTSTAMP", datetime.now(timezone.utc))
    return cal.to_ical().decode(), uid, new.to_ical().decode()


def _rid_value(rid, master, tz):
    if len(rid) == 8:
        return datetime.strptime(rid, "%Y%m%d").date()
    moment = datetime.strptime(rid, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    start = master.decoded("DTSTART")
    if isinstance(start, datetime) and start.tzinfo is not None:
        return moment.astimezone(start.tzinfo)
    return moment.astimezone(tz)


def delete_occurrence(ics, rid):
    """ics without one occurrence (EXDATE on the series, its override removed), or None when nothing is left."""
    cal = parse(ics)
    tz = local_zone()
    events = _events(cal)
    master = _series(events)
    for event in events:
        if event is not master and "RECURRENCE-ID" in event and _rid_key(event.decoded("RECURRENCE-ID"), tz) == rid:
            cal.subcomponents.remove(event)
    if master is not None:
        master.add("EXDATE", _rid_value(rid, master, tz))
    return cal.to_ical().decode() if _alive(cal) else None


# What says when an event is: changed here and there, only one of the two can be right
_TIMES = ("DTSTART", "DTEND", "DURATION", "RRULE", "RDATE", "EXDATE")
_STAMPS = ("DTSTAMP", "LAST-MODIFIED", "CREATED", "SEQUENCE", "UID", "RECURRENCE-ID")


def _facts(event):
    """{what: [(name, value)]}: the properties of an event in the groups a change is about (its times together,
    each guest apart, its reminders together, every other property by itself)."""
    out = {}
    for name in event:
        if name in _STAMPS:
            continue
        values = event[name] if isinstance(event[name], list) else [event[name]]
        for value in values:
            key = "times" if name in _TIMES else f"guest:{_address(value)}" if name == "ATTENDEE" else name
            out.setdefault(key, []).append((name, value))
    for sub in event.subcomponents:
        out.setdefault("alarms" if sub.name == "VALARM" else "sub:" + sub.name, []).append(("", sub))
    return out


def _text_of(facts):
    def one(name, value):
        if not name:
            return value.to_ical()
        params = getattr(value, "params", {})
        raw = value.to_ical()
        return (name, tuple(sorted((k, str(v)) for k, v in params.items())), raw if isinstance(raw, bytes) else str(raw).encode())
    return sorted((one(n, v) for n, v in facts or []), key=repr)


def merge(base, mine, theirs):
    """The object changed here (base → mine) and in the cloud (base → theirs, a guest's answer most often): both
    changes in one, or "" when they are about the same thing."""
    tz = local_zone()

    def by_rid(ics):
        return {(_rid_key(e.decoded("RECURRENCE-ID"), tz) if "RECURRENCE-ID" in e else ""): e for e in _events(parse(ics))}
    out = parse(theirs)
    was, here, there = by_rid(base), by_rid(mine), by_rid(theirs)
    if out is None or not was or not here or not there:
        return ""
    result = {(_rid_key(e.decoded("RECURRENCE-ID"), tz) if "RECURRENCE-ID" in e else ""): e for e in _events(out)}
    for rid in set(was) | set(here):
        if rid not in here:                          # an occurrence as the others again, here
            if rid in there and _differs(was[rid], there[rid]):
                return ""
            if rid in result:
                out.subcomponents.remove(result[rid])
            continue
        if rid not in was:                           # an occurrence changed here only
            if rid in there:
                if _differs(here[rid], there[rid]):
                    return ""
            else:
                out.add_component(here[rid])
            continue
        if not _differs(was[rid], here[rid]):
            continue
        if rid not in there:
            return ""
        old, new, other = _facts(was[rid]), _facts(here[rid]), _facts(there[rid])
        event = result[rid]
        for key in set(old) | set(new):
            before, after, cloud = _text_of(old.get(key)), _text_of(new.get(key)), _text_of(other.get(key))
            if before == after or after == cloud:
                continue
            if cloud != before:
                return ""
            _put_facts(event, key, new.get(key) or [])
        stamp = max(int(here[rid].get("SEQUENCE", 0)), int(there[rid].get("SEQUENCE", 0)))
        for name, value in (("DTSTAMP", datetime.now(timezone.utc)), ("SEQUENCE", stamp)):
            event.pop(name, None)
            event.add(name, value)
    _ensure_zone(out)
    return out.to_ical().decode()


def _differs(one, other):
    a, b = _facts(one), _facts(other)
    return any(_text_of(a.get(k)) != _text_of(b.get(k)) for k in set(a) | set(b))


def _put_facts(event, key, facts):
    """The properties of this group replaced in event by those of facts, as they are written."""
    if key == "alarms" or key.startswith("sub:"):
        name = "VALARM" if key == "alarms" else key[4:]
        event.subcomponents = [s for s in event.subcomponents if s.name != name] + [s for _, s in facts]
        return
    if key.startswith("guest:"):
        kept = event.get("ATTENDEE") or []
        kept = [a for a in (kept if isinstance(kept, list) else [kept]) if f"guest:{_address(a)}" != key]
        event.pop("ATTENDEE", None)
        values = [("ATTENDEE", a) for a in kept] + facts
    else:
        for name in (_TIMES if key == "times" else (key,)):
            event.pop(name, None)
        values = facts
    for name, value in values:
        event.add(name, value, encode=0)


def set_status(ics, my_addresses, status, rid="", note="", counter=None):
    """Answer an invitation: ACCEPTED, TENTATIVE or DECLINED, on every occurrence or on one (rid), with a word for who
    organises it (the cloud puts it in its answer). counter: the time I asked for instead, kept on the event."""
    cal = parse(ics)
    events = _events(cal)
    master = _master(events)
    if rid and _series(events) is None:         # asked to some dates of a series only: this one
        events = [_exception(cal, None, rid, local_zone()) or events[0]]
    elif rid and master is not None and ("RRULE" in master or "RDATE" in master):
        events = [_exception(cal, master, rid, local_zone())]
    for event in events:
        for attendee in _attendees(event):
            if _address(attendee) in my_addresses:
                attendee.params["PARTSTAT"] = status
                attendee.params.pop("RSVP", None)
                attendee.params.pop("X-RESPONSE-COMMENT", None)
                said = " ".join(str(note or "").replace('"', "'").split())[:250]
                if said:
                    attendee.params["X-RESPONSE-COMMENT"] = said
        if counter is not None:
            event.pop("X-ORNEOS-COUNTER", None)
            if counter:
                event.add("X-ORNEOS-COUNTER", counter)
        event.pop("DTSTAMP", None)
        event.add("DTSTAMP", datetime.now(timezone.utc))
    _ensure_zone(cal)
    return cal.to_ical().decode()


# ---- invitations received by mail (iMIP, RFC 6047) -------------------------------------------------------
def invitation(ics, my_addresses=()):
    """What the calendar part of a mail says: its method (REQUEST, CANCEL, REPLY…), the event, and for a
    reply, who answered what. {} when it holds no event."""
    cal = parse(ics)
    master = _master(_events(cal))
    if master is None or "DTSTART" not in master:
        return {}
    info = details(ics, "", my_addresses)
    info["method"] = str(cal.get("METHOD", "") or "PUBLISH").upper()
    info["sequence"] = int(master.get("SEQUENCE", 0) or 0)
    info["cancelled"] = info["method"] == "CANCEL" or str(master.get("STATUS", "")).upper() == "CANCELLED"
    info["replier"] = {}
    if info["method"] == "REPLY" and info["attendees"]:
        info["replier"] = info["attendees"][0]
    return info


def invitation_text(info):
    """The invitation in a few lines, for Ornis (it reads the event's real times, not only the mail)."""
    if not info:
        return ""
    lines = ["[Calendar invitation attached]", f"Title: {info.get('title', '')}"]
    if info.get("allDay"):
        lines.append(f"Date: {info.get('start', '')[:10]} (all day)")
    else:
        lines.append(f"Start: {info.get('start', '')[:16].replace('T', ' ')}  End: {info.get('end', '')[:16].replace('T', ' ')} "
                     f"(local time, {zone_key()})")
    for key, label in (("location", "Location"), ("organizer", "Organizer"), ("meet", "Online meeting")):
        if info.get(key):
            lines.append(f"{label}: {info[key]}")
    return "\n".join(lines)


def join(ics, address, name=""):
    """An invitation passed on to me: I join its guests, to be able to answer (as on the web, Mail 6.0)."""
    cal = parse(ics)
    for event in _events(cal):
        if any(_address(a) == address.lower() for a in _attendees(event)):
            continue
        guest = vCalAddress(f"mailto:{address}")
        guest.params.update({"CN": name or address, "ROLE": "REQ-PARTICIPANT", "PARTSTAT": "NEEDS-ACTION", "RSVP": "TRUE"})
        event.add("ATTENDEE", guest, encode=0)
    return cal.to_ical().decode()


def forwardable(ics):
    """False when who organises it refuses that the invitation is passed on."""
    return not any(str(e.get("X-NC-INVITATION-FORWARDING", "")).upper() == "FALSE" for e in _events(parse(ics)))


def stored_copy(ics, client_scheduled=False):
    """The calendar object kept from an invitation: no METHOD (a stored object has none). client_scheduled:
    Plume answers the organizer by mail itself (an address the cloud does not know as mine), so the cloud
    must not (SCHEDULE-AGENT=CLIENT on the organizer, RFC 6638)."""
    cal = parse(ics)
    out = Calendar()
    out.add("PRODID", PRODID)
    out.add("VERSION", "2.0")
    for comp in cal.subcomponents:
        if comp.name in ("VTIMEZONE", "VEVENT"):
            if comp.name == "VEVENT" and client_scheduled and "ORGANIZER" in comp:
                comp["ORGANIZER"].params["SCHEDULE-AGENT"] = "CLIENT"
            out.add_component(comp)
    return out.to_ical().decode()


def client_scheduled(ics):
    """True when Plume (not the cloud) answers this event's organizer."""
    for event in _events(_read(ics)):
        organizer = event.get("ORGANIZER")
        if organizer is not None and str(organizer.params.get("SCHEDULE-AGENT", "")).upper() == "CLIENT":
            return True
    return False


def sequence(ics):
    master = _master(_events(_read(ics)))
    return int(master.get("SEQUENCE", 0) or 0) if master is not None else 0


def reply(ics, my_address, status, name="", rid="", note=""):
    """iTIP REPLY of my answer to the organizer: one ATTENDEE (me) per VEVENT (only the occurrence answered: rid)."""
    cal, tz = parse(ics), local_zone()
    out = Calendar()
    out.add("PRODID", PRODID)
    out.add("VERSION", "2.0")
    out.add("METHOD", "REPLY")
    for zone in cal.walk("VTIMEZONE"):
        out.add_component(zone)
    for event in _events(cal):
        if rid and not ("RECURRENCE-ID" in event and _rid_key(event.decoded("RECURRENCE-ID"), tz) == rid):
            continue
        answer = Event()
        for key in ("UID", "RECURRENCE-ID", "SEQUENCE", "DTSTART", "DTEND", "DURATION", "SUMMARY", "ORGANIZER"):
            if key in event:
                answer.add(key, event[key], encode=0)
        if "ORGANIZER" in answer:
            answer["ORGANIZER"].params.pop("SCHEDULE-AGENT", None)
        attendee = vCalAddress(f"mailto:{my_address}")
        for existing in _attendees(event):
            if _address(existing) == my_address.lower():
                attendee.params.update({k: v for k, v in existing.params.items() if k in ("CN", "ROLE", "CUTYPE")})
        if name and "CN" not in attendee.params:
            attendee.params["CN"] = name
        attendee.params["PARTSTAT"] = status
        answer.add("ATTENDEE", attendee, encode=0)
        answer.add("DTSTAMP", datetime.now(timezone.utc))
        if note:
            answer.add("COMMENT", note)
        out.add_component(answer)
    return out.to_ical().decode()
