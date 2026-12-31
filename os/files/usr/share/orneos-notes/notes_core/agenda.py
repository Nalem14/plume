"""Tasks and events of the cloud (CalDAV), as Notes on the web writes them: the task or the event made from a line of a
note, a reminder, the state of a linked task, the events of a day for the journal. One Api, on a worker thread."""
import json
import re
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from notes_core.api import ApiError

D, CAL = "DAV:", "urn:ietf:params:xml:ns:caldav"


def _utc(when):
    return when.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _ics(text):
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line):
    """Lines of at most 75 octets (RFC 5545)."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > 74:
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    return "\r\n ".join([*out, cur])


def calendars(api):
    """[{href, uri, name, write, events, tasks}], the personal one first."""
    home = f"/remote.php/dav/calendars/{urllib.parse.quote(api.user)}/"
    body = (f'<d:propfind xmlns:d="{D}" xmlns:c="{CAL}"><d:prop><d:displayname/><d:resourcetype/>'
            "<c:supported-calendar-component-set/><d:current-user-privilege-set/></d:prop></d:propfind>")
    status, _, raw = api._dav("PROPFIND", home, body, {"Depth": "1"})
    if status != 207:
        raise ApiError(status, "calendars")
    out = []
    for r in ET.fromstring(raw).findall(f"{{{D}}}response"):
        if r.find(f".//{{{D}}}resourcetype/{{{CAL}}}calendar") is None:
            continue
        href = (r.findtext(f"{{{D}}}href") or "").rstrip("/") + "/"
        comps = [c.get("name") for c in r.iter(f"{{{CAL}}}comp")]
        uri = href.rstrip("/").rsplit("/", 1)[-1]
        rights = r.find(f".//{{{D}}}current-user-privilege-set")
        write = rights is not None and any(rights.find(f".//{{{D}}}{p}") is not None for p in ("write", "all"))
        out.append({"href": href, "uri": uri, "name": r.findtext(f".//{{{D}}}displayname") or uri, "write": write,
                    "events": not comps or "VEVENT" in comps, "tasks": not comps or "VTODO" in comps})
    return sorted(out, key=lambda c: (c["uri"] != "personal", c["name"].lower()))


def _target(api, task, name):
    """Where to write; made when the account has none, at the address Tasks and Ornis use too."""
    ok = [c for c in calendars(api) if c["write"] and c["tasks" if task else "events"]]
    found = next((c for c in ok if not c["events"]), None) if task else None
    if found or ok:
        return (found or ok[0])["href"]
    href = f"/remote.php/dav/calendars/{urllib.parse.quote(api.user)}/{'taches' if task else 'personal'}/"
    comps = ("" if task else '<c:comp name="VEVENT"/>') + '<c:comp name="VTODO"/>'
    title = name.replace("&", "&amp;").replace("<", "&lt;")
    status, _, _ = api._dav("MKCALENDAR", href, f'<?xml version="1.0" encoding="utf-8"?><c:mkcalendar xmlns:d="{D}" xmlns:c="{CAL}"><d:set><d:prop>'
                            f"<d:displayname>{title}</d:displayname><c:supported-calendar-component-set>{comps}"
                            "</c:supported-calendar-component-set></d:prop></d:set></c:mkcalendar>")
    if status not in (201, 405):
        raise ApiError(status, "calendar")
    return href


def _put(api, folder, uid, lines):
    text = "\r\n".join(_fold(x) for x in ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Orneos//Notes//FR", *lines, "END:VCALENDAR"]) + "\r\n"
    status, _, _ = api.request("PUT", folder + uid + ".ics", text, {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})
    if status not in (201, 204):
        raise ApiError(status, "calendar")
    return folder + uid + ".ics"


def _about(note):
    return ["DESCRIPTION:" + _ics(note["title"] + "\n" + note["url"]), "URL:" + note["url"]] if note else []


def add_task(api, title, at=None, all_day=True, note=None, alarm=False, name="Tâches"):
    """A task (a reminder with an alarm) → the link kept in the note's margin."""
    folder, uid, now = _target(api, True, name), uuid.uuid4().hex[:12] + "-notes", _utc(datetime.now(timezone.utc))
    lines = ["BEGIN:VTODO", "UID:" + uid, "DTSTAMP:" + now, "CREATED:" + now, "SUMMARY:" + _ics(title), "STATUS:NEEDS-ACTION"]
    if at:
        lines.append("DUE;VALUE=DATE:" + at.strftime("%Y%m%d") if all_day else "DUE:" + _utc(at))
    lines += _about(note)
    if alarm and at:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics(title), "TRIGGER;RELATED=END:PT0S", "END:VALARM"]
    ref = _put(api, folder, uid, [*lines, "END:VTODO"])
    return {"kind": "reminder" if alarm else "task", "ref": ref, "title": title, **({"at": int(at.timestamp())} if at else {})}


def add_event(api, title, at, all_day=False, note=None, name="Personnel", minutes=60):
    folder, uid, now = _target(api, False, name), uuid.uuid4().hex[:12] + "-notes", _utc(datetime.now(timezone.utc))
    end = at + (timedelta(days=1) if all_day else timedelta(minutes=minutes))
    lines = ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + now, "CREATED:" + now, "SUMMARY:" + _ics(title)]
    lines += [f"DTSTART;VALUE=DATE:{at:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"] if all_day else ["DTSTART:" + _utc(at), "DTEND:" + _utc(end)]
    ref = _put(api, folder, uid, [*lines, *_about(note), "END:VEVENT"])
    return {"kind": "event", "ref": ref, "title": title, "at": int(at.timestamp())}


def task_done(api, ref, done=None):
    """Is this task done; with done, says so in the cloud too."""
    status, headers, raw = api.request("GET", ref, None, {"Accept": "text/calendar"})
    if status >= 400:
        raise ApiError(status, "task")
    text = raw.decode("utf-8", "replace")
    now = bool(re.search(r"^(STATUS:COMPLETED|COMPLETED:)", text, re.M))
    if done is None or now == done:
        return now
    text = re.sub(r"(?m)^(STATUS|COMPLETED|PERCENT-COMPLETE)[:;][^\r\n]*(\r?\n[ \t][^\r\n]*)*\r?\n", "", text)
    state = f"STATUS:COMPLETED\r\nPERCENT-COMPLETE:100\r\nCOMPLETED:{_utc(datetime.now(timezone.utc))}\r\n" if done else "STATUS:NEEDS-ACTION\r\n"
    text = text.replace("END:VTODO", state + "END:VTODO", 1)
    extra = {"If-Match": headers["etag"]} if headers.get("etag") else {}
    status, _, _ = api.request("PUT", ref, text, {"Content-Type": "text/calendar; charset=utf-8", **extra})
    if status >= 400:
        raise ApiError(status, "task")
    return done


def cards_of(api, url):
    """The Kanban cards that name this note: [{id, title, where, url, due}]."""
    status, _, raw = api.request("GET", "/index.php/apps/kanban/api/linked?url=" + urllib.parse.quote(url, safe=""))
    if status >= 400:
        raise ApiError(status, "cards")
    out = []
    for c in (json.loads(raw) or [])[:6]:
        due = str(c.get("due") or "")
        try:
            due = int(due) if due.isdigit() else int(datetime.fromisoformat(due.replace("Z", "+00:00")).timestamp()) if due else 0
        except ValueError:
            due = 0
        out.append({"id": c["cardId"], "title": c.get("title") or "", "where": ", ".join(x for x in (c.get("board"), c.get("stack") or c.get("column")) if isinstance(x, str) and x),
                    "url": c.get("url") or "", "due": due})
    return out


def remove(api, ref):
    status, _, _ = api.request("DELETE", ref)
    if status >= 400 and status != 404:
        raise ApiError(status, "calendar")


def _date(params, value):
    m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z)?)?", value)
    if not m:
        return None
    when = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 0), int(m[5] or 0))
    return when.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None) if m[7] else when


def parse_events(text):
    text, out = re.sub(r"\r?\n[ \t]", "", text), []
    for ev in re.findall(r"BEGIN:VEVENT.*?END:VEVENT", text, re.S):
        got = {m[1]: (m[2], m[3].strip()) for m in reversed(list(re.finditer(r"(?m)^([A-Z-]+)([^:\r\n]*):(.*)$", ev)))}
        start = _date(*got["DTSTART"]) if "DTSTART" in got else None
        if start is None or "CANCELLED" in got.get("STATUS", ("", ""))[1]:
            continue
        all_day = "T" not in got["DTSTART"][1]
        end = _date(*got["DTEND"]) if "DTEND" in got else None

        def words(name):
            return re.sub(r"\\([,;\\])", r"\1", re.sub(r"\\n", " ", got.get(name, ("", ""))[1], flags=re.I))
        out.append({"title": words("SUMMARY"), "place": words("LOCATION"), "url": got.get("URL", ("", ""))[1] or words("DESCRIPTION"), "start": start, "allDay": all_day,
                    "end": end or start + (timedelta(days=1) if all_day else timedelta())})
    return out


def events(api, day, days=1):
    """The events of a day (a datetime at midnight, local time) or of several from it, repeats included."""
    first, last = day.astimezone(), (day + timedelta(days=days)).astimezone()
    span = f'start="{_utc(first)}" end="{_utc(last)}"'
    body = (f'<?xml version="1.0"?><c:calendar-query xmlns:d="{D}" xmlns:c="{CAL}"><d:prop><c:calendar-data><c:expand {span}/></c:calendar-data></d:prop>'
            f'<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range {span}/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
    out = []
    for cal in calendars(api):
        if not cal["events"]:
            continue
        status, _, raw = api._dav("REPORT", cal["href"], body, {"Depth": "1"})
        if status != 207:
            continue
        for data in ET.fromstring(raw).iter(f"{{{CAL}}}calendar-data"):
            out += [e for e in parse_events(data.text or "") if e["start"] < day + timedelta(days=days) and (e["end"] > day or e["start"] >= day)]
    return sorted(out, key=lambda e: (not e["allDay"], e["start"]))
