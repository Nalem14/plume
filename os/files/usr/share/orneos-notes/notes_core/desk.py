"""The desk around the notes: the home (what one writes at once, the ruler of the days, the notes as cards), the journal (one
page a day), the margin (each remark level with its line: comments, linked tasks and events, dates found here without any AI),
and what the account shares with Notes on the web: colour, paper and letters of a note, preferences.

library.py keeps the notes and their sync; this one reads and changes them through it. The rules (which date is shown, how
the first line becomes a title, what a card says) are those of the web app: change both together.
"""
import calendar
import difflib
import html
import re
import time
from datetime import date, datetime, timedelta

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor

import links as chips
from notes_core import agenda, comments, dates, follow, markdown
from notes_core.api import ApiError
from notes_core.reach import Reach
from qtext import units, whole

COLORS = ("klein", "vdg", "safran", "teal", "prune")
PREFS = {"start": "home", "view": "cards", "spot": True, "margin": True, "cleanVoice": True, "paper": "plain", "font": "sans",
         "checkedLast": False, "width": "normal", "sort": "modified", "group": True, "spell": True, "size": 17, "folded": []}
# what this window already kept for itself under another name
LOCAL = {"sort": "sort", "group": "group_dates", "spell": "spell"}
SPOTS = 12
AUDIO = re.compile(r"\.(webm|ogg|oga|opus|mp3|m4a|wav|aac)(\?|$)", re.I)
MONTHS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "septembre": 9,
          "octobre": 10, "novembre": 11, "decembre": 12, "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
          "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12, "januar": 1,
          "februar": 2, "marz": 3, "juni": 6, "juli": 7, "oktober": 10, "dezember": 12}
SHORT = {"fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."),
         "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
         "de": ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez.")}
TITLE_LINE = re.compile(r"^\s{0,3}#{1,6}\s")


def plain(value):
    """A value from QML as a Python one."""
    return value.toVariant() if hasattr(value, "toVariant") else value


def _shown(line):
    return comments.without_refs(markdown.plain(line)).strip()


def rows(text):
    """The lines of a note that say something: [{pos, end, line, text, task, done, first, level}] (Qt positions: an emoji
    counts for two). task: a checklist item; first: its title."""
    out, at, first, inside, front = [], 0, True, False, False
    lines = units(text).split("\n")
    if lines and lines[0].strip() == "---" and "---" in (x.strip() for x in lines[1:]):
        front = True
    for i, line in enumerate(lines):
        start, at = at, at + len(line) + 1
        if front:
            front = i == 0 or line.strip() != "---"
            continue
        if markdown.FENCE.match(line):
            inside = not inside
            continue
        if inside:
            continue
        said = _shown(whole(line))
        if not said:
            continue
        check, head = markdown.CHECK.match(line), re.match(r"^\s{0,3}(#{1,6})\s", line)
        out.append({"pos": start, "end": start + len(line), "line": i, "text": said, "task": bool(check),
                    "done": bool(check and check.group(2) in "xX"), "first": first, "level": len(head.group(1)) if head else 0})
        first = False
    return out


def find_line(lines, words):
    """The line a link was made from, found again by its words (the same, else the closest that holds them)."""
    if not words:
        return None
    for test in (lambda t: t == words, lambda t: t[:300] == words, lambda t: len(words) > 5 and words in t, lambda t: len(t) > 5 and t in words):
        for line in lines:
            if test(line["text"]):
                return line
    return None


def day_of(note):
    """The day of a page of the journal, read in its title whatever its language; None for the other notes."""
    if not re.match(r"^(Journal|Tagebuch)(/|$)", note["category"] or ""):
        return None
    said = dates._flat(markdown.title_of(note["content"]) or note["title"])
    iso = re.search(r"(\d{4})-(\d\d)-(\d\d)", said)
    try:
        if iso:
            return date(int(iso[1]), int(iso[2]), int(iso[3]))
        m = re.search(r"(\d{1,2})\.?\s+([a-z]+)\.?\s+(\d{4})", said)
        if m:
            return date(int(m[3]), MONTHS[m[2]], int(m[1]))
        m = re.search(r"([a-z]+)\s+(\d{1,2}),?\s+(\d{4})", said)
        return date(int(m[3]), MONTHS[m[1]], int(m[2])) if m else None
    except (KeyError, ValueError):
        return None


def digest(content):
    """What a card shows: its sentences (its subtitles and tables when there is nothing else), its boxes, its recording."""
    body = comments.split(content)[0]
    text, rest, checks, title, size, audio = [], [], [], False, 0, ""
    for i, line in markdown.lines_outside_code(body):
        check = markdown.CHECK.match(line)
        if check and _shown(line):
            checks.append({"line": i, "on": check.group(2) in "xX", "text": _shown(line)})
        for m in markdown.LINK.finditer(line):
            if not audio and AUDIO.search(m.group(3)) and markdown.is_attachment(m.group(3)):
                audio = m.group(3)
        if not title:
            title = bool(_shown(line))
            continue
        said = "" if check or size > 260 else _shown(markdown.IMAGE.sub(" ", line))
        if said:
            (rest if re.match(r"^\s*(\||#{1,6}\s)", line) else text).append(said)
            size += len(said)
    return {"text": " ".join(text or rest)[:260], "checks": checks, "audio": audio}


def noted(text, list_title):
    """What was typed in the sheet of the home, as a note: a list gets its title, a first line its room."""
    text = re.sub(r"\n- \[ \]\s*$", "", text.strip())
    if not text or text == "- [ ]":
        return ""
    if re.match(r"- \[", text):
        return f"# {list_title}\n\n{text}\n"
    first, sep, rest = text.partition("\n")
    return first + ("\n" + sep + rest if sep and not rest.startswith("\n") else sep + rest) + "\n"


class Desk(Reach):
    prefsChanged = Signal()
    homeChanged = Signal()
    looksChanged = Signal()
    marginChanged = Signal(str)                      # a note's margin has something new (its key)
    eventsReady = Signal(str, "QVariantList")        # a day (ISO), its events

    def __init__(self, app, library):
        super().__init__()
        self._app, self._notes = app, library
        self._looks, self._prefs, self._events = {}, {}, {}
        self._busy = set()                           # links whose task is being written in the cloud
        self._cards = {}                             # the Kanban cards that name a note, as last read
        self._digests = {}                           # what a card says of a text, kept as long as the text is the same
        library.look = self.look                     # a PDF has the letters and the paper of its note
        library.changed.connect(self._read)
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.homeChanged)
        self._read()

    @staticmethod
    def shown(line):
        return _shown(line)

    @property
    def store(self):
        return self._notes._store

    def _read(self):
        looks = self.store.looks() if self.store else {}
        prefs = {**PREFS, **{k: v for k, v in (self.store.shared_prefs() if self.store else {}).items() if k in PREFS}}
        if looks != self._looks:
            self._looks = looks
            self.looksChanged.emit()
        if prefs != self._prefs:
            self._prefs = prefs
            for name, local in LOCAL.items():
                if self.store and name in self.store.shared_prefs():
                    self._app.setPref(local, prefs[name])
            self.prefsChanged.emit()
        self._later.start()

    # ---- preferences and looks -------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=prefsChanged)
    def prefs(self):
        return self._prefs

    @Slot(str, "QVariant")
    def setPref(self, name, value):
        value = plain(value)
        if name not in PREFS or self.store is None or self._prefs.get(name) == value:
            return
        self.store.set_shared_pref(name, value)
        self._read()
        self._notes._soon.start()

    @Slot(str, result="QVariantMap")
    def look(self, key):
        """{color, paper, font, size}: the note's own, else the account's usual ones."""
        own = self._looks.get(key, {})
        return {"color": own.get("color", ""), "paper": own.get("paper") or self._prefs["paper"], "font": own.get("font") or self._prefs["font"],
                "size": own.get("size") or self._prefs["size"], "own": bool(own.get("paper") or own.get("font") or own.get("size"))}

    @Slot("QVariantList", "QVariantMap")
    def setLook(self, keys, patch):
        if self.store is None:
            return
        for key in plain(keys):
            self.store.set_look(key, plain(patch))
        self._read()
        self._notes._soon.start()

    # ---- the home --------------------------------------------------------------------------------------------------
    @Property(str, notify=homeChanged)
    def today(self):
        return self.dayTitle(date.today().isoformat())

    @Slot(str, result=str)
    def dayTitle(self, iso):
        """« Mercredi 23 décembre »"""
        d = date.fromisoformat(iso)
        t = self._app.t
        week, month = t["weekdays"].split(",")[d.weekday()], t["months_long"].split(",")[d.month - 1]
        year = "" if d.year == date.today().year else f" {d.year}"
        if self._app.lang == "en":
            return f"{week}, {month} {d.day}{',' + year if year else ''}"
        words = f"{week}, {d.day}. {month}{year}" if self._app.lang == "de" else f"{week} {d.day} {month}{year}"
        return words[:1].upper() + words[1:]

    @Slot(result=str)
    def dateWords(self):
        """« mercredi 23 décembre 2026 », to write in a note."""
        words = self.dayTitle(date.today().isoformat())
        year = str(date.today().year)
        return f"{words}, {year}" if self._app.lang == "en" else f"{words if self._app.lang == 'de' else words[:1].lower() + words[1:]} {year}"

    def counts(self):
        """How many notes were made or changed each day."""
        out = {}
        for n in self._notes._notes.values():
            days = {datetime.fromtimestamp(at).date() for at in (n["created"], n["modified"]) if at}
            for d in days:
                out[d] = out.get(d, 0) + 1
        return out

    @Property("QVariantList", notify=homeChanged)
    def ruler(self):
        """The last seven weeks and today: [{iso, n, monday, today, label, tip}]."""
        now, counts, out = date.today(), self.counts(), []
        d = now - timedelta(days=49 + now.weekday())
        months = SHORT.get(self._app.lang, SHORT["fr"])
        while d <= now:
            n = counts.get(d, 0)
            label = ""
            if d == now:
                label = self._app.t["today_low"]
            elif d.weekday() == 0 and (now - d).days > 5:
                short = months[d.month - 1]
                label = f"{short} {d.day}" if self._app.lang == "en" else f"{d.day}. {short}" if self._app.lang == "de" else f"{d.day} {short}"
            out.append({"iso": d.isoformat(), "n": min(n, 6), "monday": d.weekday() == 0, "today": d == now, "label": label,
                        "tip": self.dayTitle(d.isoformat()) + (" : " if self._app.lang == "fr" else ": ")
                        + (self._app.plural("notes_count", n) if n else self._app.t["no_notes_day"])})
            d += timedelta(days=1)
        return out

    @Property("QVariantList", notify=homeChanged)
    def cards(self):
        """The notes of the list shown, as the home draws them: the list's rows, with their words, boxes, colour and group."""
        out = []
        for row in self._notes._items:
            n = self._notes._notes.get(row["key"])
            if n is None:
                continue
            kept = self._digests.get(n["key"])
            if kept is None or kept[0] is not n["content"] and kept[0] != n["content"]:
                kept = self._digests[n["key"]] = (n["content"], digest(n["content"]))
            d = kept[1]
            boxes = d["checks"]
            if self._prefs["checkedLast"]:
                boxes = [c for c in boxes if not c["on"]] + [c for c in boxes if c["on"]]
            few = boxes[:4 if d["text"] else 7]
            out.append({**row, "text": d["text"], "boxes": few, "more": len(boxes) - len(few), "audio": d["audio"],
                        "total": len(boxes), "done": sum(c["on"] for c in boxes), "color": self._looks.get(row["key"], {}).get("color", ""),
                        "group": self._app.t["pinned"] if row["pinned"] else self._app.t["others" if self._prefs["sort"] == "title" else "recent"]})
        return out

    @Property(int, notify=homeChanged)
    def untidy(self):
        """How many notes « Ranger avec Ornis » would look at."""
        return len(self._notes.untidy())

    @Slot("QVariantList")
    def tidy(self, rows):
        """What was accepted of « Ranger avec Ornis »: [{key, folder, tags}]."""
        rows = [plain(row) for row in plain(rows)]
        for row in rows:
            n = self._notes._notes.get(row["key"])
            if n is None:
                continue
            content = n["content"]
            for tag in row.get("tags") or []:
                content = markdown.add_tag(content, tag)
            if content != n["content"]:
                self.store.edit(row["key"], content=content)
            if row.get("folder"):
                self._notes.moveTo([row["key"]], row["folder"])
        self._notes._changed_here()
        self._notes.done.emit("tidied", True, self._app.plural("tidied", len(rows)))

    @Slot(str, int, bool)
    def tick(self, key, line, on):
        """A box ticked from a card."""
        n = self._notes._notes.get(key)
        if not n or n["readonly"]:
            return
        lines = n["content"].split("\n")
        if 0 <= line < len(lines) and markdown.CHECK.match(lines[line]):
            lines[line] = re.sub(r"\[[ xX]\]", "[x]" if on else "[ ]", lines[line], count=1)
            self._notes.setContent(key, "\n".join(lines))
            self._notes.noteUpdated.emit(key)

    @Slot(str, result=str)
    def capture(self, text):
        """« Noter »: what was typed becomes a note of the folder (or the tag) shown; its key, "" when nothing was."""
        now = datetime.now()
        day = self._app._day(now).rsplit(" ", 1)[0].rstrip(",")
        content = noted(text, self._app.t["list_of"].replace("%1", day))
        folder = self._notes.folder
        if not content or self.store is None:
            return ""
        if folder.startswith("tag:"):
            content = markdown.add_tag(content, folder[4:])
        key = self.store.create(content, folder[7:] if folder.startswith("folder:") else "")
        self._notes._changed_here()
        return key

    # ---- the journal -------------------------------------------------------------------------------------------------
    def _pages(self):
        out = {}
        for n in self._notes._notes.values():
            d = day_of(n)
            if d and (d not in out or out[d]["modified"] < n["modified"]):
                out[d] = n
        return out

    @Slot(str, result="QVariantList")
    def journal(self, iso):
        """The pages from this day back: [{iso, title, key, content}], this day first even when it is still blank."""
        first, pages = date.fromisoformat(iso), self._pages()
        days = sorted({d for d in pages if d <= first} | {first}, reverse=True)
        return [{"iso": d.isoformat(), "title": self.dayTitle(d.isoformat()), "key": pages[d]["key"] if d in pages else "",
                 "content": markdown.body(comments.split(pages[d]["content"])[0]) if d in pages else "",
                 "today": d == date.today()} for d in days[:120]]

    @Slot(int, int, result="QVariantList")
    def month(self, year, month):
        """The weeks of a month: [{iso, day, other (of another month), n, today, page}]."""
        counts, pages, now = self.counts(), self._pages(), date.today()
        return [{"iso": d.isoformat(), "day": d.day, "other": d.month != month, "n": min(5, counts.get(d, 0)), "today": d == now, "page": d in pages}
                for d in calendar.Calendar().itermonthdates(year, month)]

    @Slot(int, int, result=str)
    def monthName(self, year, month):
        name = self._app.t["months_long"].split(",")[month - 1]
        return f"{name[:1].upper()}{name[1:]} {year}"

    @Slot(str, result=str)
    def openDay(self, iso):
        """The page of a day to write in, made when it is not there; its key."""
        d = date.fromisoformat(iso)
        found = self._pages().get(d)
        if found:
            return found["key"]
        if self.store is None:
            return ""
        title = self._app.t["daily_title"].replace("%1", self._app._day(d))
        key = self.store.create(f"# {title}\n\n", self._app.t["daily_folder"])
        self._notes._changed_here()
        return key

    @Slot(str, result="QVariantList")
    def notesOf(self, iso):
        """The notes made or changed that day, without the journal's own page."""
        d, out = date.fromisoformat(iso), []
        for n in self._notes._notes.values():
            at = next((x for x in (n["modified"], n["created"]) if x and datetime.fromtimestamp(x).date() == d), 0)
            if at and not day_of(n):
                out.append({"key": n["key"], "title": markdown.title_of(n["content"]) or self._app.t["untitled"], "at": at, "time": self._clock(datetime.fromtimestamp(at))})
        return sorted(out, key=lambda n: -n["at"])[:12]

    def _clock(self, moment):
        return self._app.short(int(moment.timestamp())) if moment.date() == date.today() else moment.strftime("%H:%M") if self._app.lang != "en" else moment.strftime("%I:%M %p").lstrip("0").lower()

    @Slot(str, result="QVariantList")
    def events(self, iso):
        """The day's events as last read; read again behind (eventsReady)."""
        kept = self._events.get(iso)
        if kept is None or time.monotonic() - kept[0] > 120:
            self._events[iso] = (time.monotonic(), kept[1] if kept else [])
            day = datetime.fromisoformat(iso)

            def then(found):
                now = datetime.now()
                said = [{"title": e["title"] or self._app.t["untitled_event"], "place": e["place"], "time": self._app.t["all_day"] if e["allDay"] else self._clock(e["start"]),
                         "now": not e["allDay"] and e["end"] > now and (e["start"] - now).total_seconds() < 3600 and e["start"].date() == now.date()} for e in found]
                self._events[iso] = (time.monotonic(), said)
                self.eventsReady.emit(iso, said)
            self._notes._job("events", lambda api: agenda.events(api, day), then, quiet=True)
        return self._events[iso][1]

    # ---- the margin ----------------------------------------------------------------------------------------------------
    @Slot(str, str, result="QVariantList")
    def margin(self, key, text):
        """What sits beside the lines of this text (as it is in the window now), in their order: [{id, kind, pos, …}] with kind
        comment | task | reminder | event | card | mail | room | link | date."""
        n = self._notes._notes.get(key)
        if n is None:
            return []
        look, lines, out, used = self._looks.get(key, {}), rows(text), [], set()
        me = self._app.account()[1] if self._app.account() else ""
        here = units(text)
        for thread in comments.threads(n["content"]):
            pos = here.find(f"[^{thread['id']}]")
            if pos >= 0:
                out.append({"id": "c:" + thread["id"], "kind": "comment", "pos": pos, "ref": thread["id"],
                            "items": [{**i, "mine": i["uid"] == me, "when": self._app.short(i["at"]) if i["at"] else "",
                                       "name": self._app.t["you"] if i["uid"] == me else (i["name"] or self._app.t["someone"]).split(" ")[0]} for i in thread["items"]]})
        for card in self._cards.get(key, []):
            out.append({"id": "k:" + str(card["id"]), "kind": "card", "pos": 0, "title": f"« {card['title']} »" + (f", {card['where']}" if card["where"] else ""),
                        "ref": card["url"], "done": False, "lineDone": False, "isTask": False, "when": self._app.short(card["due"]) if card["due"] else "", "card": True})
        for link in look.get("links", []):
            line = find_line(lines, link.get("line", ""))
            if line is None:
                continue
            if link["kind"] in ("task", "event", "reminder"):
                used.add(line["pos"])
            at = datetime.fromtimestamp(link["at"] if isinstance(link["at"], (int, float)) else int(link["at"])) if str(link.get("at") or "").isdigit() else None
            out.append({"id": "l:" + link["id"], "ref_id": link["id"], "kind": link["kind"], "pos": line["pos"], "title": link.get("title", ""), "ref": link.get("ref", ""),
                        "done": bool(link.get("done")), "lineDone": line["done"], "isTask": line["task"], "at": int(at.timestamp()) if at else 0, "when": self._say(at, at.hour == 0 and at.minute == 0) if at else ""})
        if self._prefs["spot"] and not n["readonly"]:
            hidden, today, spots = set(look.get("hidden", [])), date.today(), 0
            for line in lines:
                if spots >= SPOTS or line["pos"] in used or line["first"] or line["done"] or len(line["text"]) < 6:
                    continue
                found = dates.find(line["text"], None, self._app.lang)
                if not found or found["at"].date() < today or found["weak"] and not line["task"]:
                    continue
                mark = dates.key(line["text"])
                if mark in hidden:
                    continue
                spots += 1
                out.append({"id": "s:" + mark, "kind": "date", "pos": line["pos"], "mark": mark, "isTask": line["task"], "at": int(found["at"].timestamp()),
                            "allDay": found["all_day"], "title": dates.without(line["text"], found), "line": line["text"][:300],
                            "when": self._say(found["at"], found["all_day"])})
        return sorted(out, key=lambda x: x["pos"])

    def _say(self, at, all_day):
        """« jeu. 7 janv., 09:00 »"""
        t = self._app.t
        week, month = t["weekdays"].split(",")[at.weekday()][:3], SHORT.get(self._app.lang, SHORT["fr"])[at.month - 1]
        year = "" if at.year == date.today().year else f" {at.year}"
        day = f"{week}, {month} {at.day}{year}" if self._app.lang == "en" else f"{week}., {at.day}. {month}{year}" if self._app.lang == "de" else f"{week}. {at.day} {month}{year}"
        return day if all_day else f"{day}, {self._clock(at) if at.date() != date.today() else self._app.short(int(at.timestamp()))}"

    @Slot(str, str, result="QVariantMap")
    def place(self, text, quote):
        """Where words quoted from a note are in its text (Qt positions): {start, end}, end 0 when only their line was found."""
        here, words = units(text), units(comments.without_refs(quote))
        where, said_, last = [], [], 0                         # the text without the marks of its comments, and where each letter is
        for m in list(comments.REF.finditer(here)) + [None]:
            until = m.start() if m else len(here)
            said_.append(here[last:until])
            where += range(last, until)
            last = m.end() if m else until
        at = "".join(said_).find(words)
        if words and at >= 0:
            return {"start": where[at], "end": where[at + len(words) - 1] + 1}
        said = _shown(quote)
        line = next((x for x in rows(text) if said and said in x["text"]), None)
        return {"start": line["pos"], "end": 0} if line else {}

    @Slot(str, str, str, result=str)
    def diff(self, before, after, color):
        """What changes between two short texts, word by word, as rich text: struck out, then what replaces it in this colour."""
        a, b, out = re.split(r"(\s+)", before), re.split(r"(\s+)", after), []
        for kind, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            old, new = html.escape("".join(a[i:j])), html.escape("".join(b[k:m]))
            out.append(new if kind == "equal" else (f"<s>{old}</s> " if old.strip() else old) + (f'<b><font color="{html.escape(color)}">{new}</font></b>' if new.strip() else new))
        return "".join(out)

    @Slot(str, str, str, result=str)
    def reworded(self, before, after, color):
        """The same for a passage as it is in the note, on several lines"""
        return self.diff(comments.bare(before).strip(), after.strip(), color).replace("\n", "<br>")

    @Slot(str, str, str, result="QVariantList")
    def changes(self, before, after, color):
        """A whole text beside what Ornis makes of it, line by line: [{kind: same | here (gone) | other (new), text} or {kind: "changed", rich}]"""
        a, b, out, i, j = comments.bare(before).strip("\n").split("\n"), after.split("\n"), [], 0, 0
        for x, y in [*follow.pairs(a, b), (len(a), len(b))]:
            out += [{"kind": "here", "text": t} for t in a[i:x] if t.strip()] + [{"kind": "other", "text": t} for t in b[j:y] if t.strip()]
            if x < len(a):
                out.append({"kind": "same", "text": a[x]} if a[x] == b[y] else {"kind": "changed", "rich": self.diff(a[x], b[y], color)})
            i, j = x + 1, y + 1
        return out

    @Slot("QVariant", str)
    def tintLinks(self, document, color):
        """The links of a text shown from Markdown take the app's colour (Qt gives them its own blue), its sources bolder."""
        doc = document.textDocument()
        block, found = doc.begin(), []
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                piece = it.fragment()
                if piece.charFormat().isAnchor():
                    found.append((piece.position(), piece.length(), piece.charFormat().anchorHref().startswith("cite:")))
                it += 1
            block = block.next()
        cursor = QTextCursor(doc)
        for at, length, cite in found:
            look = QTextCharFormat()
            look.setForeground(QColor(color))
            look.setFontUnderline(not cite)
            if cite:
                look.setFontWeight(QFont.Weight.DemiBold)
            cursor.setPosition(at)
            cursor.setPosition(at + length, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(look)

    @Slot(str, str, result=int)
    def linePos(self, text, words):
        """Where the line that says these words begins (0 when it is no longer there)."""
        line = find_line(rows(text), words)
        return line["pos"] if line else 0

    @Slot(str, int, result="QVariantMap")
    def lineAt(self, text, pos):
        """The line of a note at a position, as a link of the margin names it: {text, title, at, allDay} (at 0: no date said)."""
        found = [x for x in rows(text) if x["pos"] <= pos <= x["end"]] or rows(text)[:1]
        if not found:
            return {}
        said = found[0]["text"]
        day = dates.find(said, None, self._app.lang)
        return {"text": said, "title": dates.without(said, day) if day else said, "at": int(day["at"].timestamp()) if day else 0, "allDay": bool(day and day["all_day"])}

    @Slot(result="QVariantList")
    def reminders(self):
        """The usual times of a reminder: [{text, at}]."""
        t, now = self._app.t, datetime.now()
        eve = now.replace(hour=18, minute=0, second=0, microsecond=0)
        morning = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
        monday = morning + timedelta(days=(7 - morning.weekday()) % 7)
        out = [(t["remind_hour"], (now + timedelta(hours=1)).replace(second=0, microsecond=0))]
        if now.hour < 17:
            out.append((t["remind_tonight"], eve))
        out.append((t["remind_tomorrow"], morning))
        if monday != morning:
            out.append((t["remind_week"], monday))
        return [{"text": text, "at": int(at.timestamp()), "when": self._say(at, False)} for text, at in out]

    @Slot(str, int, int, result=int)
    def moment(self, iso, hour, minute):
        """A day and a time chosen, in seconds."""
        return int(datetime.combine(date.fromisoformat(iso), datetime.min.time()).replace(hour=hour, minute=minute).timestamp())

    def _ref(self, key):
        n = self.store.note(key) or self._notes._notes[key]      # the store knows its address first, just after it was sent
        address = f"{self._notes._server()}/apps/notes/note/{n['rid']}" if n["rid"] else ""
        return {"title": markdown.title_of(n["content"]) or self._app.t["untitled"], "url": address} if address else None

    def _link(self, key, link, line, said):
        """A link kept in the note's data, told with « Annuler »."""
        link = {"id": f"p{time.time_ns():x}", **link, "line": line[:300]}
        self.store.set_look(key, {"links": self._looks.get(key, {}).get("links", []) + [link]})
        self._read()
        self._notes._soon.start()
        self.marginChanged.emit(key)
        self._notes.done.emit("link", True, self._app.t[said])

    @Slot(str, str, str, int, bool, bool)
    def makeTask(self, key, line, title, at, all_day, alarm):
        """A line becomes a task (or a reminder): at 0 for none."""
        when, about, name = datetime.fromtimestamp(at) if at else None, self._ref(key), self._app.t["tasks_list"]
        self._notes._job("link", lambda api: agenda.add_task(api, title[:250], when, all_day, about, alarm, name),
                         lambda link: self._link(key, link, line, "reminder_added" if alarm else "task_added"))

    @Slot(str, "QVariantList")
    def sendTasks(self, key, items):
        """Several tasks at once (the open boxes, what Ornis found): each linked to its line, as « En faire une tâche » does.
        items: words, or {title, due, who, line}. Without the network, the app Tâches takes them."""
        about = self._ref(key) if self.store and key in self._notes._notes and self._notes.online else None
        rows_ = [plain(x) for x in plain(items)]
        if not about:
            self._notes.sendToTasks(key, rows_)
            return
        name, wanted = self._app.t["tasks_list"], []
        for x in rows_:
            x = {"title": x, "line": x} if isinstance(x, str) else dict(x)
            title = str(x.get("title") or "").strip()
            said = str(x.get("line") or "")
            due = dates.find(said, None, self._app.lang) if said else None
            when = datetime.fromisoformat(str(x["due"])[:10]) if re.match(r"\d{4}-\d\d-\d\d", str(x.get("due") or "")) else due["at"] if due else None
            if due and title == said:
                title = dates.without(said, due)
            if title:
                wanted.append((title + (f" ({x['who']})" if x.get("who") else ""), when, bool(x.get("due")) or not due or due["all_day"], said))

        def make(api):
            made = []
            try:
                for title, when, all_day, said in wanted:
                    made.append((agenda.add_task(api, title[:250], when, all_day, about, False, name), said))
            except ApiError:
                if not made:
                    raise
            return made

        def then(made):
            links = [{"id": f"p{time.time_ns():x}{i}", **link, "line": said[:300]} for i, (link, said) in enumerate(made)]
            self.store.set_look(key, {"links": self._looks.get(key, {}).get("links", []) + links})
            self._read()
            self._notes._soon.start()
            self.marginChanged.emit(key)
            missing = len(wanted) - len(made)
            self._notes.done.emit("tasks", not missing, self._app.t["error_server"] if missing else self._app.plural("tasks_sent", len(made)))
        if wanted:
            self._notes._job("link", make, then)

    @Slot(str, str, str, int, bool)
    def makeEvent(self, key, line, title, at, all_day):
        about, name = self._ref(key), self._app.t["calendar_personal"]
        self._notes._job("link", lambda api: agenda.add_event(api, title[:250], datetime.fromtimestamp(at), all_day, about, name),
                         lambda link: self._link(key, link, line, "event_added"))

    @Slot(str, str)
    def unlink(self, key, ref):
        """The remark leaves the margin; the task or the event stays where it is."""
        kept = [x for x in self._looks.get(key, {}).get("links", []) if x["id"] != ref]
        self.setLook([key], {"links": kept})
        self.marginChanged.emit(key)

    @Slot(str, str)
    def ignoreDate(self, key, mark):
        self.setLook([key], {"hidden": self._looks.get(key, {}).get("hidden", []) + [mark]})
        self.marginChanged.emit(key)

    @Slot(str, str, bool)
    def lineTicked(self, key, ref, done):
        """The box of a line linked to a task was ticked: the task too."""
        link = next((x for x in self._looks.get(key, {}).get("links", []) if x["id"] == ref), None)
        if link is None or link["kind"] != "task" or bool(link.get("done")) == done or ref in self._busy:
            return
        self._busy.add(ref)

        def then(_done):
            self._busy.discard(ref)
            self._mark(key, ref, done)
            self._notes.done.emit("link", True, self._app.t["task_done_there" if done else "task_open_there"])
        self._notes._job("link", lambda api: agenda.task_done(api, link["ref"], done), then, undo=lambda: self._busy.discard(ref))

    def _mark(self, key, ref, done):
        found = [{**x, "done": done} if x["id"] == ref else x for x in self._looks.get(key, {}).get("links", [])]
        self.setLook([key], {"links": [{k: v for k, v in x.items() if v is not False} for x in found]})
        self.marginChanged.emit(key)

    @Slot(str)
    def follow(self, key):
        """At the opening of a note: its linked tasks as they are in the cloud (the box of the line follows), and the Kanban
        cards that name it."""
        about = self._ref(key) if self.store and self._notes._notes.get(key) and self._notes.online else None
        if about:
            def kept(cards):
                if cards != self._cards.get(key, []):
                    self._cards[key] = cards
                    self.marginChanged.emit(key)
            self._notes._job("link", lambda api: agenda.cards_of(api, about["url"]), kept, quiet=True)
        tasks = [x for x in self._looks.get(key, {}).get("links", []) if x["kind"] == "task" and x.get("ref")]
        if not tasks or not self._notes.online:
            return

        def ask(api):
            out = {}
            for link in tasks:
                try:
                    out[link["id"]] = agenda.task_done(api, link["ref"])
                except ApiError as error:
                    if error.status == 0:
                        raise
            return out

        def then(states):
            for link in tasks:
                done = states.get(link["id"])
                if done is None or done == bool(link.get("done")):
                    continue
                n = self._notes._notes.get(key)
                line = find_line(rows(n["content"]), link.get("line", "")) if n else None
                self._mark(key, link["id"], done)
                if line and line["task"] and line["done"] != done:
                    self.tick(key, line["line"], done)
        self._notes._job("link", ask, then, quiet=True)

    # ---- comments ------------------------------------------------------------------------------------------------------
    def _comment(self, key, change):
        n = self._notes._notes.get(key)
        if n and not n["readonly"] and self.store:
            self.store.edit(key, content=change(n["content"]))
            self._notes._changed_here()
            self._notes.noteUpdated.emit(key)
            self.marginChanged.emit(key)

    def _me(self):
        profile = self._app.profile
        profile = profile.toVariant() if hasattr(profile, "toVariant") else profile
        return self._app.account()[1], (profile or {}).get("name") or self._app.account()[1]

    @Slot(str, int, str)
    def comment(self, key, pos, text):
        """A remark at this place of the text (a Qt position, in the text of the window: saved just before)."""
        if not text.strip() or not self._app.account():
            return
        uid, name = self._me()

        def change(content):
            at = len(whole(units(comments.split(content)[0])[:max(0, pos)]))
            return comments.add(content, at, uid, name, text)[0]
        self._comment(key, change)

    @Slot(str, str, str)
    @Slot(str, str, str, int)
    def reply(self, key, ref, text, index=-1):
        if text.strip() and self._app.account():
            uid, name = self._me()
            self._comment(key, lambda content: comments.reply(content, ref, uid, name, text, index))

    @Slot(str, str, int)
    def dropReply(self, key, ref, index):
        self._comment(key, lambda content: comments.drop(content, ref, index))

    @Slot(str, str)
    def resolve(self, key, ref):
        self._comment(key, lambda content: comments.resolve(content, ref))
