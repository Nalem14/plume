"""The fields of an event Agenda of the web has too (nextcloud/apps/orneos_agenda/js/agenda-ics.js), read and written the
same way: the trip kept before it (X-ORNEOS-TRAVEL), time kept for oneself (X-ORNEOS-FOCUS), what it is linked to
(X-ORNEOS-LINK), its own colour, categories, status, visibility, whether it takes time, its files, every kind of reminder,
an invitation its guests cannot pass on. Used by ical.py; nothing here knows the cache nor the window.
"""
import re
from datetime import datetime, timedelta, timezone

from icalendar import Alarm, vUri

TEXTS = {"url": "URL", "eventColor": "COLOR", "counter": "X-ORNEOS-COUNTER"}
ROOMS = ("ROOM", "RESOURCE")


def _list(value):
    return [] if value is None else value if isinstance(value, list) else [value]


def _text(event, key):
    value = event.get(key)
    return str(value[0] if isinstance(value, list) else value) if value is not None else ""


def _address(value):
    return str(value).lower().removeprefix("mailto:").strip()


def tags(event):
    found = []
    for entry in _list(event.get("CATEGORIES")):
        for value in getattr(entry, "cats", [entry]):
            value = str(value).strip()
            if value and value not in found:
                found.append(value)
    return found


def travel(event):
    try:
        return max(0, min(1440, int(_text(event, "X-ORNEOS-TRAVEL") or 0)))
    except ValueError:
        return 0


def look(event, my_addresses):
    """How it is drawn: solid with others, light alone, ask (not answered), maybe, declined, cancelled."""
    status = _text(event, "STATUS").upper()
    if status == "CANCELLED":
        return "cancelled"
    others, mine = [], ""
    organizer = _address(event["ORGANIZER"]) if "ORGANIZER" in event else ""
    for guest in _list(event.get("ATTENDEE")):
        email = _address(guest)
        if email in my_addresses:
            mine = str(guest.params.get("PARTSTAT", "NEEDS-ACTION")).upper()
        elif str(guest.params.get("CUTYPE", "")).upper() not in ROOMS:
            others.append((email, str(guest.params.get("CN", "")), str(guest.params.get("PARTSTAT", "NEEDS-ACTION")).upper()))
    if organizer and organizer not in my_addresses and all(o[0] != organizer for o in others):
        others.insert(0, (organizer, str(event["ORGANIZER"].params.get("CN", "")), "ACCEPTED"))
    run = not organizer or organizer in my_addresses
    if mine == "DECLINED" or (others and run and all(o[2] == "DECLINED" for o in others)):
        kind = "declined"
    elif mine == "NEEDS-ACTION" and not run:
        kind = "ask"
    elif mine == "TENTATIVE" or status == "TENTATIVE":
        kind = "maybe"
    else:
        kind = "solid" if others else "light"
    return kind, others


def brief(event, my_addresses):
    """What a view needs of it, beside the times: cheap, asked for every date on screen."""
    found = look(event, my_addresses)
    kind, others = found if isinstance(found, tuple) else (found, [])
    return {
        "look": kind, "people": [{"email": o[0], "name": o[1] or o[0]} for o in others[:16]], "others": len(others),
        "travel": travel(event), "free": _text(event, "TRANSP").upper() == "TRANSPARENT", "focus": _text(event, "X-ORNEOS-FOCUS") == "1",
        "ownColor": _text(event, "COLOR"), "tags": tags(event),
        "note": " ".join(re.sub(r"<[^>]{1,200}>", " ", _text(event, "DESCRIPTION")[:600]).split())[:180],
    }


def reminders(event):
    """Every reminder: [{before (minutes; negative: after), end (counted from the end), at (ISO, a fixed moment), action, index}]."""
    found = []
    for index, sub in enumerate(event.walk("VALARM")):
        trigger = sub.get("TRIGGER")
        if trigger is None:
            continue
        action = str(sub.get("ACTION", "DISPLAY")).upper()
        entry = {"index": index, "action": action, "before": 0, "end": False, "at": ""}
        if isinstance(trigger.dt, timedelta):
            entry["before"] = int(-trigger.dt.total_seconds() // 60)
            entry["end"] = str(trigger.params.get("RELATED", "START")).upper() == "END"
        elif isinstance(trigger.dt, datetime):
            entry["at"] = trigger.dt.astimezone().strftime("%Y-%m-%dT%H:%M")
        found.append(entry)
    return found


def files(event):
    found = []
    for value in _list(event.get("ATTACH")):
        params = getattr(value, "params", {})
        url = str(value).strip()
        if str(params.get("VALUE", "")).upper() == "BINARY" or re.match(r"(data|cid):", url, re.I) or not url:
            continue
        found.append({"url": url, "name": str(params.get("X-NC-FILE-NAME") or params.get("FILENAME") or ""),
                      "type": str(params.get("FMTTYPE") or ""), "id": str(params.get("X-NC-FILE-ID") or params.get("MANAGED-ID") or "")})
    return found


def links(event):
    return [{"url": str(v).strip(), "title": str(getattr(v, "params", {}).get("X-TITLE", "")), "kind": str(getattr(v, "params", {}).get("X-KIND", ""))}
            for v in _list(event.get("X-ORNEOS-LINK")) if str(v).strip()]


def full(event, my_addresses):
    out = brief(event, my_addresses)
    out.update({
        "url": _text(event, "URL"), "status": _text(event, "STATUS").upper() or "CONFIRMED", "cls": _text(event, "CLASS").upper() or "PUBLIC",
        "eventColor": out["ownColor"], "reminders": reminders(event), "attach": files(event), "links": links(event),
        "counter": _text(event, "X-ORNEOS-COUNTER"), "closed": _text(event, "X-NC-INVITATION-FORWARDING").upper() == "FALSE",
    })
    return out


# ---- writing ---------------------------------------------------------------------------------------------
def _set(event, key, value):
    event.pop(key, None)
    if value:
        event.add(key, value)


def _alarm(entry, title):
    alarm = Alarm()
    action = str(entry.get("action") or "DISPLAY").upper()
    alarm.add("ACTION", action)
    alarm.add("DESCRIPTION", title or "Orneos")
    if action == "EMAIL":
        alarm.add("SUMMARY", title or "Orneos")
    if entry.get("at"):
        alarm.add("TRIGGER", datetime.fromisoformat(str(entry["at"])).astimezone(timezone.utc), parameters={"VALUE": "DATE-TIME"})
    else:
        alarm.add("TRIGGER", timedelta(minutes=-int(entry.get("before") or 0)), parameters={"RELATED": "END"} if entry.get("end") else None)
    return alarm


def put(event, fields):
    """Fields onto one VEVENT: only the keys given are touched. True when something of it was."""
    touched = False
    for field, key in TEXTS.items():
        if field in fields:
            _set(event, key, str(fields[field] or "").strip())
            touched = True
    if "status" in fields:
        _set(event, "STATUS", str(fields["status"] or "CONFIRMED"))
    if "cls" in fields:
        _set(event, "CLASS", "" if fields["cls"] in ("", "PUBLIC") else str(fields["cls"]))
    if "free" in fields:
        _set(event, "TRANSP", "TRANSPARENT" if fields["free"] else "OPAQUE")
    if "travel" in fields:
        _set(event, "X-ORNEOS-TRAVEL", str(int(fields["travel"])) if fields["travel"] else "")
    if "focus" in fields:
        _set(event, "X-ORNEOS-FOCUS", "1" if fields["focus"] else "")
    if "closed" in fields:
        _set(event, "X-NC-INVITATION-FORWARDING", "FALSE" if fields["closed"] else "")
    if "tags" in fields:
        _set(event, "CATEGORIES", [str(t) for t in fields["tags"] if str(t).strip()])
    if "links" in fields:
        event.pop("X-ORNEOS-LINK", None)
        for link in fields["links"]:
            value = vUri(str(link["url"]))
            if link.get("kind"):
                value.params["X-KIND"] = str(link["kind"])
            if link.get("title"):
                value.params["X-TITLE"] = re.sub(r'["\r\n]', " ", str(link["title"]))
            event.add("X-ORNEOS-LINK", value, encode=0)
    if "attach" in fields:
        before = {str(v).strip(): v for v in _list(event.get("ATTACH"))}
        event.pop("ATTACH", None)
        for item in fields["attach"]:
            value = before.get(str(item["url"]))
            if value is None:
                value = vUri(str(item["url"]))
                name = re.sub(r'["\r\n]', " ", str(item.get("name") or ""))
                for key, text in (("FMTTYPE", item.get("type")), ("FILENAME", name), ("X-NC-FILE-NAME", name), ("X-NC-FILE-ID", item.get("id"))):
                    if text:
                        value.params[key] = str(text)
            event.add("ATTACH", value, encode=0)
    if "reminders" in fields:
        old = [s for s in event.subcomponents if s.name == "VALARM"]
        event.subcomponents = [s for s in event.subcomponents if s.name != "VALARM"]
        title = str(fields.get("title") or event.get("SUMMARY", "") or "")
        for entry in fields["reminders"]:
            entry = dict(entry)
            index = int(entry.get("index", -1))
            # one kept as it was: its own text, its sound, its repetition
            event.add_component(old[index] if 0 <= index < len(old) else _alarm(entry, title))
    if "roles" in fields:
        roles = {str(k).lower(): str(v) for k, v in dict(fields["roles"]).items()}
        for guest in _list(event.get("ATTENDEE")):
            if _address(guest) in roles:
                guest.params["ROLE"] = roles[_address(guest)]
    return touched
