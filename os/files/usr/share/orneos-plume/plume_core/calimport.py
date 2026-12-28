"""Files brought into Agenda: .ics, jCal (RFC 7265) and xCal (RFC 6321), cut into one calendar object per event or task,
as nextcloud/apps/orneos_agenda/js/agenda-calendars.js does in the browser. Nothing is written here."""
import json
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from icalendar import Calendar

from plume_core import ical

BIGGEST = 40_000_000
XCAL = "{urn:ietf:params:xml:ns:icalendar-2.0}"
DATED = re.compile(r"^(dtstart|dtend|due|exdate|rdate|recurrence-id)$", re.I)


def _esc(text):
    return str(text).replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def _value(kind, value):
    if kind in ("date", "date-time", "time"):
        return re.sub(r"^(\d{8})(T\d{4})$", r"\g<1>\g<2>00", re.sub(r"[-:]", "", str(value)))
    if kind == "recur" and isinstance(value, dict):
        return ";".join(f"{k.upper()}=" + ",".join(re.sub(r"[-:]", "", str(x)) if k.lower() == "until" else str(x) for x in (v if isinstance(v, list) else [v]))
                        for k, v in value.items())
    if kind == "period":
        return re.sub(r"[-:]", "", "/".join(map(str, value if isinstance(value, list) else [value])))
    if kind in ("text", "unknown"):
        return _esc(value)
    return str(value).upper() if kind == "boolean" else str(value)


def _line(name, params, kind, values):
    out = name.upper()
    for key, value in (params or {}).items():
        items = [str(v) for v in (value if isinstance(value, list) else [value])]
        out += f";{key.upper()}=" + ",".join('"' + v.replace('"', "'") + '"' if re.search("[:;,]", v) else v for v in items)
    if kind == "date" and DATED.match(name) or kind == "date-time" and name.lower() == "trigger":
        out += ";VALUE=" + kind.upper()
    return out + ":" + (";" if name.lower() in ("geo", "request-status") else ",").join(_value(kind, v) for v in values)


def _jcal(node):
    name, props, kids = node[0], node[1] if len(node) > 1 else [], node[2] if len(node) > 2 else []
    rows = [f"BEGIN:{name.upper()}"]
    for p in props:
        rows.append(_line(p[0], p[1], p[2], [";".join(map(str, v)) if isinstance(v, list) and p[2] != "period" else v for v in p[3:]]))
    for kid in kids:
        rows += _jcal(kid)
    return rows + [f"END:{name.upper()}"]


def _xcal(el):
    name = el.tag.replace(XCAL, "").upper()
    rows = [f"BEGIN:{name}"]
    for p in el.find(XCAL + "properties") or []:
        params, values = {}, []
        for kid in p:
            if kid.tag == XCAL + "parameters":
                params = {q.tag.replace(XCAL, ""): [v.text or "" for v in q] for q in kid}
            else:
                values.append(kid)
        if not values:
            continue
        kind = values[0].tag.replace(XCAL, "")
        if kind == "recur":
            rule = {}
            for q in values[0]:
                rule.setdefault(q.tag.replace(XCAL, ""), []).append(q.text or "")
            values = [rule]
        else:
            values = [[q.text or "" for q in v] if kind == "period" else v.text or "" for v in values]
        rows.append(_line(p.tag.replace(XCAL, ""), params, kind, values))
    for kid in el.find(XCAL + "components") or []:
        rows += _xcal(kid)
    return rows + [f"END:{name}"]


def to_ics(text):
    text = text.lstrip("\ufeff").strip()
    if text.startswith("["):
        found = json.loads(text)
        return "\r\n".join("\r\n".join(_jcal(c)) for c in ([found] if isinstance(found[0], str) else found)) + "\r\n"
    if text.startswith("<"):
        if "<!DOCTYPE" in text[:4000].upper() or "<!ENTITY" in text.upper():
            raise ValueError("not a calendar")                # entities that swell: never in a calendar
        return "\r\n".join("\r\n".join(_xcal(c)) for c in ET.fromstring(text).iter(XCAL + "vcalendar")) + "\r\n"
    return text


def decode(raw):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def cut(text):
    """(the calendar's own name, [{uid, todo, ics, title, startTs}]): one object per uid, with the time zones"""
    out, order, name = {}, [], ""
    for part in re.split(r"(?=BEGIN:VCALENDAR)", text, flags=re.I):
        cal = ical.parse(part) if part.strip() else None
        if cal is None:
            continue
        name = name or str(cal.get("X-WR-CALNAME") or "")
        zones = {str(z.get("TZID")): z for z in cal.walk("VTIMEZONE")}
        for comp in cal.subcomponents:
            if comp.name not in ("VEVENT", "VTODO") or comp.name == "VEVENT" and "DTSTART" not in comp:
                continue
            uid = str(comp.get("UID") or "")
            if not uid:
                uid = str(uuid.uuid4())
                comp.add("UID", uid)
            if "DTSTAMP" not in comp:
                comp.add("DTSTAMP", datetime.now(timezone.utc))
            key = (comp.name, uid)
            if key not in out:
                out[key] = {"uid": uid, "todo": comp.name == "VTODO", "comps": [], "zones": {}}
                order.append(key)
            out[key]["comps"].append(comp)
            out[key]["zones"].update(zones)
    items = []
    for key in order:
        x = out[key]
        whole = Calendar()
        whole.add("PRODID", ical.PRODID)
        whole.add("VERSION", "2.0")
        body = b"".join(c.to_ical() for c in x["comps"]).decode()
        for tzid, zone in x["zones"].items():
            if tzid in body:
                whole.add_component(zone)
        for comp in x["comps"]:
            whole.add_component(comp)
        ics = whole.to_ical().decode()
        info = None if x["todo"] else ical.index(ics, set())
        if x["todo"] or info is not None:
            items.append({"uid": x["uid"], "todo": x["todo"], "ics": ics, "title": str(x["comps"][0].get("SUMMARY") or ""), "startTs": info["start_ts"] if info else 0})
    return name, items


def read(path):
    """{name, label, items, bad}"""
    base = re.sub(r"\.[^.]+$", "", path.name)
    try:
        if path.stat().st_size > BIGGEST:
            raise ValueError("too big")
        name, items = cut(to_ics(decode(path.read_bytes())))
    except (OSError, ValueError, KeyError, IndexError, TypeError, ET.ParseError):
        name, items = "", []
    return {"name": path.name, "label": name or base, "items": items, "bad": not items}
