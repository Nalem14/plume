"""The event whose card is open, lent to the one Ornis beside (suite.py), as the panel of the web reads it on the page (ornis-panel.js): its name, what its card says."""
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal

from ornis_open import Open

STATUS = {"ACCEPTED": "comes", "DECLINED": "does not come", "TENTATIVE": "maybe", "DELEGATED": "delegated", "NEEDS-ACTION": "no answer yet"}


def _when(info):
    try:
        start, end = datetime.fromisoformat(info["start"]), datetime.fromisoformat(info["end"] or info["start"])
    except (KeyError, ValueError):
        return ""
    day = lambda d: f"{('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')[d.weekday()]} {d:%Y-%m-%d}"
    if info.get("allDay"):
        last = max(start, end - timedelta(days=1))
        return day(start) + (f" to {day(last)}" if last.date() != start.date() else "") + ", all day"
    return f"{day(start)}, {start:%H:%M} – " + (f"{end:%H:%M}" if end.date() == start.date() else f"{day(end)} {end:%H:%M}")


def told(info, untitled):
    """(its name, everything its card shows)"""
    title = info.get("title") or untitled
    out = [f"The calendar event open on the screen (uid {info.get('uid', '')}, for the tools of the calendar), in the calendar « {info.get('calendarName', '')} »"
           + (", which the account can only read" if info.get("readonly") else "") + ":", "", title]

    def put(name, value):
        if value:
            out.append(f"{name}: {value}")
    put("When", _when(info))
    put("Status", {"CANCELLED": "cancelled", "TENTATIVE": "to be confirmed"}.get(info.get("status")))
    if info.get("recurring"):
        put("Repeats", (info.get("freq") or "").lower() + (f", every {info['repeat']['interval']}" if (info.get("repeat") or {}).get("interval", 1) != 1 else "") + (" (the occurrence of that day is the one open)" if info.get("rid") else ""))
    put("Place", info.get("location"))
    put("Meet", info.get("meet"))
    who = info.get("organizerName") or info.get("organizer")
    put("Organised by", who and who + (f" <{info['organizer']}>" if info.get("organizerName") and info.get("organizer") else ""))
    if info.get("myStatus") and info.get("canRespond"):
        put("My answer", STATUS.get(info["myStatus"], "no answer yet"))
    if info.get("attendees"):
        out.append("Guests:")
        out += [f"- {p.get('name') or p['email']}" + (f" <{p['email']}>" if p.get("name") else "") + f" ({STATUS.get(p.get('status'), 'no answer yet')}{', optional' if p.get('optional') else ''})" for p in info["attendees"][:80]]
    put("Reminders", ", ".join(f"{m} min before" for m in info.get("alarms") or []))
    put("Tags", ", ".join(info.get("tags") or []))
    put("Address", info.get("url"))
    more = [x.get("title") or x.get("url") or "" for x in info.get("links") or [] if x.get("url") != info.get("meet")] + [x.get("name") or x.get("url") or "" for x in info.get("attach") or []]
    put("Files and links", ", ".join(x for x in more if x))
    if (info.get("description") or "").strip():
        out += ["", "Notes:", info["description"].strip()]
    return title, "\n".join(out)


class Lender(QObject):
    moved = Signal()                                # another event, or none

    def __init__(self, agenda, words, parent=None):
        super().__init__(parent)
        self._agenda, self._words, self.host = agenda, words, None

    def show(self, event_id, rid):
        """The card opens on this event (0: it closes)"""
        ident = f"event-{event_id}-{rid}" if event_id else ""
        if ident == (self.host.id if self.host else ""):
            return

        def read():
            info = self._agenda.details(event_id, rid)
            return told(info, self._words["untitled"]) if info.get("eventId") else None
        self.host = Open(ident, "event", "calendar", read) if ident else None
        self.moved.emit()

    def give(self, chat):
        chat.attach(self.host)
