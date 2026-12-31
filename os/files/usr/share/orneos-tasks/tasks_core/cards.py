"""The card of a task, beside the page: everything it holds, edited where it is read, its steps, its notes, its links to the other
apps, the cards of the Kanban it is linked to, what changed on both sides; and the windows that open from it (dates, reminders,
repeating, tags, links). A part of Library (library.py).

⚠️ The same as nextcloud/apps/orneos_tasks/js/{tasks-card,tasks-windows}.js, words and rules.
"""
import html
import json
import re
import time
import urllib.parse
from datetime import datetime

from PySide6.QtCore import QByteArray, QMimeData, Slot
from PySide6.QtGui import QGuiApplication

import cloud
import links
import system
from tasks_core import todo
from tasks_core.book import fold, monday, plus
from tasks_core.pages import INK, person
from tasks_core.plans import Stop
from tasks_core.words import WEEK, cap, ints, last_of, level, nth_of, nth_rule

SEP = {"sep": True}
CLS = (("PUBLIC", "clsPublic"), ("CONFIDENTIAL", "clsBusy"), ("PRIVATE", "clsPrivate"))
PRIO = {0: "prioNone", 1: "prioHigh", 5: "prioMid", 9: "prioLow"}
# kind, icon, where the cloud searches it ("" = known here)
LINKS = (("mail", "mail", "mail"), ("note", "note", ""), ("file", "document", "files"), ("event", "calendar", "calendar"), ("meet", "video", ""), ("card", "kanban", "search-deck-card-board"),
         ("contact", "user", "contacts"), ("task", "done", ""))
ICON = {k: i for k, i, _ in LINKS} | {"photo": "image"}
OURS = re.compile(r"^(?:/|orneos:|https://(?:[a-z-]+\.)?(?:orneos\.eu|cloud\.bucaille-thommy\.fr)/)")
KIND = ((r"/apps/orneos/mail/|/apps/(?:mail|inbox)(?:/|$)|//mail\.orneos\.eu/", "mail"), (r"/apps/notes/(?:#/)?note/|/apps/orneos_notes/|//notes\.orneos\.eu/", "note"),
        (r"/apps/(?:tasks|orneos_tasks)/|//tasks\.orneos\.eu/", "task"), (r"/apps/(?:kanban|deck)/|//kanban\.orneos\.eu/", "card"), (r"/call/|/apps/(?:spreed|meet)|//meet\.orneos\.eu/", "meet"),
        (r"/apps/calendar|//(?:agenda|calendar)\.orneos\.eu/", "event"), (r"/apps/contacts|//contacts\.orneos\.eu/", "contact"),
        (r"/f/\d+|/apps/(?:files|photos|memories)|/s/|//(?:drive|photos)\.orneos\.eu/", "file"))
ACTIONS = (("DISPLAY", "aNotif"), ("EMAIL", "aMail"), ("AUDIO", "aSound"))
FIELDS = {"title", "notes", "location", "url"}


def link_kind(url):
    kind = links.parse(url)[0]
    if kind or not OURS.match(url):
        return kind
    return next((k for pattern, k in KIND if re.search(pattern, url)), "")


def card_id(url):
    m = re.search(r"/card/(\d+)", url) if link_kind(url) == "card" else None
    return int(m.group(1)) if m else 0


def openable(url):
    """An address one can open: « example.com/page » takes its https://."""
    if re.match(r"(?i)(https?:|mailto:|tel:|webcal:|orneos:|/(?!/))", url):
        return url
    return "https://" + url if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", url) else ""


# ---- the notes of a task: a little Markdown, as blocks ----------------------------------------------------------------------------
def _inline(text):
    kept = []

    def keep(markup):
        kept.append(markup)
        return f"\0{len(kept) - 1}\0"

    def link(url, label):
        return keep(f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>')
    text = re.sub(r"`([^`\n]+)`", lambda m: keep(f"<code>{html.escape(m.group(1))}</code>"), text)
    text = re.sub(r"\[([^\]\n]+)\]\(((?:https?|mailto|tel|orneos):[^)\s]+)\)", lambda m: link(m.group(2), m.group(1)), text)
    text = re.sub(r"(?:https?|orneos)://[^\s<>\"'\0]+[^\s<>\"'.,;:!?)\0]", lambda m: link(m.group(0), re.sub(r"^https?://(www\.)?", "", m.group(0))), text)
    text = html.escape(text)
    text = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"<b>\2</b>", text)
    text = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])|(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])", lambda m: f"<i>{m.group(1) or m.group(2)}</i>", text)
    text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<s>\1</s>", text)
    return re.sub("\0(\\d+)\0", lambda m: kept[int(m.group(1))], text)


def blocks(text):
    """[{k: p | h | li | ol | ck | quote | pre | hr, t: rich text, n, line, on}]"""
    out, para, code, n = [], [], None, 0

    def flush():
        if para:
            out.append({"k": "p", "t": "<br>".join(_inline(x) for x in para)})
            para.clear()
    for i, line in enumerate(str(text or "").split("\n")):
        if code is not None:
            if line.startswith("```"):
                out.append({"k": "pre", "t": "\n".join(code)})
                code = None
            else:
                code.append(line)
            continue
        head, tick = re.match(r"#{1,6}\s+(.+)", line), re.match(r"\s*[-*+]\s+\[([ xX])\]\s+(.*)", line)
        item = re.match(r"\s*(?:([-*+])|\d+[.)])\s+(.*)", line)
        if line.startswith("```"):
            flush()
            code = []
        elif head:
            flush()
            out.append({"k": "h", "t": _inline(head.group(1))})
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line):
            flush()
            out.append({"k": "hr", "t": ""})
        elif tick:
            flush()
            out.append({"k": "ck", "t": _inline(tick.group(2)), "line": i, "on": tick.group(1) != " "})
        elif item:
            flush()
            n = n + 1 if not item.group(1) and out and out[-1]["k"] == "ol" else 1
            out.append({"k": "li" if item.group(1) else "ol", "t": _inline(item.group(2)), "n": n})
        elif line.startswith(">"):
            flush()
            out.append({"k": "quote", "t": _inline(line[1:].strip())})
        elif not line.strip():
            flush()
        else:
            para.append(line)
    if code is not None:
        out.append({"k": "pre", "t": "\n".join(code)})
    flush()
    return out


class Cards:
    def _start_cards(self):
        self._ghosts = None              # « Découper »: {key, busy, items: [{title, minutes, off}], stop}
        self._forget_cards()

    def _forget_cards(self):
        self._boards = None              # what the Kanban says of the cards linked to the task open
        self._board_links = None         # the links of a card of the Kanban, kept by the board
        self._open_cards = None          # the cards one can link to: {at, list}

    def _book_made(self):
        """The book was made again: nothing here is kept from the one before."""

    def _leave_card(self):
        if self._ghosts:
            self._ghosts["stop"].now = True
        self._ghosts = None

    # ---- what the card shows ------------------------------------------------------------------------------------------------------------
    def _card_now(self):
        return self.card_of(self._sel)

    def card_of(self, key):
        t = self.book.by_key.get(key) if key else None
        if t is None:
            return {}
        b, w = self.book, self.w
        l, edit, card, day, up = b.lists.get(t["list"]) or {"name": "", "href": ""}, b.can_edit(t), b.card(t), b.day(t), b.parent(t)
        kids, now = b.kids(t), w.today
        next_ = plus(monday(now), 7)
        out = {
            "key": t["key"], "title": t.get("title") or "", "row": self.pages.row(t, small=True, lists=False, dates=False), "list": l["name"], "color": l.get("color") or INK, "edit": edit,
            "closed": bool(t.get("closed")), "star": self.starred(t), "note": "" if edit else w.say("cardNote" if card else "readOnlyTask"), "board": bool(card),
            "failed": self.pages.failed.get(t["key"], ""), "up": {"key": up["key"], "title": up.get("title") or w.say("untitled")} if up else None,
            "days": [{"day": d, "label": label, "on": day == d} for d, label in ((now, w.say("today")), (plus(now, 1), w.say("tomorrow")), (next_, cap(w.weekday(next_))), ("", w.say("noDate")))]
            if edit else [],
            "work": self._work_card(t), "rows": self._card_rows(t, l, edit, card), "pct": t.get("pct") or 0, "notes": t.get("notes") or "", "blocks": blocks(t.get("notes")),
            "kids": [self.pages.row(k, small=True, lists=False, depth=1, length=True) for k in kids if not (t.get("hide_done") and k.get("closed") and k["key"] not in self.ui.leaving)],
            "kidsText": w.say("nOfM", n=sum(1 for k in kids if k.get("closed")), m=len(kids)) if kids else "", "anyDone": any(k.get("closed") for k in kids), "hideDone": bool(t.get("hide_done")),
            "canSplit": self.ai and edit and not t.get("closed"), "ghosts": self._ghosts_now(t), "links": self._shown_links(t, edit, card),
            "clash": [self._clash_row(i, c, t) for i, c in enumerate(t.get("clash") or [])], "history": self._history(t)}
        return out

    def _history(self, t):
        w, out = self.w, []
        if t.get("created"):
            out.append(w.say("createdOn", d=w.stamp(t["created"], True)))
        if (t.get("modified") or 0) - (t.get("created") or 0) > 60:
            out.append(w.say("changedOn", d=w.stamp(t["modified"], True)))
        if t.get("moved"):
            out.append(w.count("putOff", t["moved"]))
        return "\n".join(out)

    def _card_rows(self, t, l, edit, card):
        """[{id, icon, label, value | lines | who, none, do | menu | field}], in the order of the web."""
        w, b, out = self.w, self.book, []
        key, start, due = t["key"], t.get("start") or "", t.get("deadline") or ""

        def put(id_, icon, label, value="", do=None, menu=None, none="addIt", **more):
            row = {"id": id_, "icon": icon, "label": w.say(label), "value": value or "", "none": "" if value or more.get("lines") or more.get("who") else w.say(none if edit else "none"), **more}
            if edit and do:
                row["do"] = do
            if edit and menu:
                row["menu"] = menu
            out.append(row)
        put("due", "calendar", "due", (w.moment(due) if todo.timed(due) else w.say("allDayOf", d=w.day(due))) if due else "", do=["askDate", [key, "due"]])
        put("start", "play", "start", w.moment(start) if start else "", do=["askDate", [key, "start"]])
        put("minutes", "clock", "duration", w.dur(t["minutes"]) if t.get("minutes") else "", menu=["minutes", [key]])
        put("alarms", "bell", "reminders", lines=[w.alarm(a, start, due) for a in t.get("reminders") or []], do=["askAlarms", [key]])
        put("repeat", "repeat", "repeat", w.rule(t["rrule"], start or due) if t.get("rrule") else "", do=["askRepeat", [key]], none="never")
        put("priority", "flag", "priority", w.say(PRIO[level(t["priority"])]) if t.get("priority") else "", menu=["priority", [key]], none="prioNone")
        state = w.say("stCancelled") if t.get("cancelled") else w.say("stDone") if t.get("done") else w.say("stNow") if t.get("status") == "IN-PROCESS" else w.say("stTodo")
        put("state", "done", "state", state, menu=["state", [key]], sub=w.stamp(t["done_ts"]) if t.get("done") and t.get("done_ts") else "")
        out.append({"id": "pct", "icon": "circle", "label": w.say("progress"), "slider": t.get("pct") or 0, "edit": edit})
        who = person(t["who"], t.get("who_name")) if t.get("who") else None
        put("who", "user", "givenToHead", who={**who, "name": w.say("you") if t["who"] == self.me else who["name"]} if who else None, menu=["give", [key]])
        put("tags", "tag", "tags", "  ".join("#" + g for g in t.get("tags") or []), do=["askTags", [[key]]])
        if b.sections(t["list"]) or t.get("section"):
            put("section", "listBullet", "section", t.get("section"), menu=["sectionOf", [key]], none="noneF")
        put("location", "location", "place", t.get("location"), field="location", hint=w.say("placePh"))
        put("url", "globe", "url", re.sub(r"^https?://(www\.)?", "", t.get("url") or ""), field="url", hint=w.say("urlPh"), raw=t.get("url") or "", href=openable(t.get("url") or ""))
        cards = [x for x in t.get("links") or [] if card_id(x["url"])]
        if not card and self.prefs["kanban"] is not False and (edit or cards):
            known = {x["cardId"]: x for x in self._on_boards(t)}
            put("kanban", "kanban", "cardRow", ", ".join((known.get(card_id(x["url"])) or {}).get("title") or x.get("title") or w.say("kind_card") for x in cards),
                do=None if cards else ["linkCard", [key]], menu=["cards", [key]] if cards else None, none="cardAdd")
        shared, cls = bool(l.get("shares")) or bool(l.get("shared")), t.get("cls") or "PUBLIC"
        put("class", "lock", "visibility", w.say(dict(CLS).get(cls, "clsPrivate")) if shared or cls != "PUBLIC" else "", menu=["class", [key]], none="clsPublic")
        return out

    # ---- both sides changed it ------------------------------------------------------------------------------------------------------------------
    def _said(self, field, value):
        w = self.w
        if field in ("due", "deadline", "start"):
            return w.moment(value, True) if value else w.say("noDate")
        if field == "status":
            return w.say({"COMPLETED": "stDone", "IN-PROCESS": "stNow", "CANCELLED": "stCancelled"}.get(value, "stTodo"))
        if field == "priority":
            return w.say(PRIO[level(value)])
        if field == "rrule":
            return w.rule(value) if value else w.say("never")
        return " ".join(str(value or w.say("none")).split())[:60]

    CLASH = {"deadline": "due", "notes": "note", "location": "place"}

    def _clash_row(self, i, c, t):
        field = c["field"]
        name = "f_" + self.CLASH.get(field, field)
        return {"i": i, "text": self.w.say("clashText", f=self.w.say(name)), "mine": self._said(field, t.get("who_name") or t.get("who") if field == "who" else t.get(field)),
                "theirs": self._said(field, c.get("name") or c["theirs"] if field == "who" else c["theirs"])}

    def do_clash(self, key, i, mine):
        """Which one to keep, field by field."""
        t = self.book.by_key.get(key)
        if not t or not 0 <= i < len(t.get("clash") or []):
            return
        c, rest = t["clash"][i], [x for j, x in enumerate(t["clash"]) if j != i]
        if not mine:
            field = {"deadline": "due", "rrule": "repeat"}.get(c["field"], c["field"])
            self._store.edit(key, {"who": c["theirs"], "who_name": c.get("name") or ""} if field == "who" else {field: c["theirs"]})
        self._store.settle(key, rest)
        self._changed_here()

    # ---- what the cloud refused ----------------------------------------------------------------------------------------------------------------------
    def do_resend(self, key):
        self._store.refused.pop(key, None)
        self._draw()
        self.refresh()

    def do_askGiveUp(self, key):
        self.opened.emit("confirm", {"title": self.w.say("discard"), "text": self.w.say("discardText"), "label": self.w.say("discard"), "danger": True, "do": ["giveUp", [key]]})

    def do_giveUp(self, key):
        """As the cloud has it; a task it never had goes."""
        self._store.discard(key)
        self._changed_here()

    # ---- typed in the card ---------------------------------------------------------------------------------------------------------------------------------
    def do_text(self, key, field, value):
        """The title, the notes, the place, the address, a moment after they were typed: nothing to take back, one types it again."""
        t = self.book.by_key.get(key)
        if t and field in FIELDS and self.book.can_edit(t) and (field != "title" or str(value).strip()):
            if self._store.edit(key, {field: value}):
                self._changed_here(1500)

    def do_pct(self, key, value):
        t = next(iter(self._editable(key)), None)
        if t and int(value) >= 100:
            if not t.get("done"):
                self.do_tick(key, True)
        elif t:
            self._set([t], {"pct": int(value)})

    def do_noteTick(self, key, line):
        t = next(iter(self._editable(key)), None)
        rows = (t.get("notes") or "").split("\n") if t else []
        if 0 <= line < len(rows):
            rows[line] = re.sub(r"\[([ xX])\]", lambda m: "[x]" if m.group(1) == " " else "[ ]", rows[line], count=1)
            self._set([t], {"notes": "\n".join(rows)})

    def do_hideDone(self, key):
        t = self.book.by_key.get(key)
        if t and self.book.can_edit(t):
            self._store.edit(key, {"hide_done": not t.get("hide_done")})
            self._changed_here(1500)

    # ---- its dates -----------------------------------------------------------------------------------------------------------------------------------------------
    def do_askDate(self, key, field):
        t = next(iter(self._editable(key)), None)
        if not t:
            return
        start, due = t.get("start") or "", t.get("deadline") or ""
        now = start if field == "start" else due
        self.opened.emit("date", {"title": self.w.say(field), "day": (now or (due if field == "start" else start) or self.w.today)[:10], "time": now[11:16] if todo.timed(now) else "", "clear": bool(now),
                                  "timed": str(self.book.settings.get("allDay", "")).lower() in ("false", "0"), "do": ["dateOf", [key, field]]})

    def read_month(self, month):
        """A month for the window of the date: six weeks of days, with how many tasks each already has."""
        w, first = self.w, month + "-01"
        start = plus(first, -datetime.fromisoformat(first).weekday())
        days = [plus(start, i) for i in range(42)]
        near = datetime.fromisoformat(w.today).weekday()
        soon = [(w.today, "today"), (plus(w.today, 1), "tomorrow"), (plus(w.today, 5 - near), "weekend") if near < 4 else None, (plus(w.today, 7 - near), "nextWeek")]
        return {"title": cap(f"{w.month(int(month[5:]))} {month[:4]}"), "heads": [cap(w.weekday(d, True))[:1] for d in WEEK], "quick": [{"day": q[0], "text": w.say(q[1])} for q in soon if q],
                "before": plus(first, -1)[:7], "after": plus(first, 31)[:7],
                "days": [{"day": d, "d": int(d[8:]), "in": d[:7] == month, "off": datetime.fromisoformat(d).weekday() > 4, "today": d == w.today, "n": len(self.book.of_day(d)[0]), "tip": w.day(d)} for d in days]}

    def read_when(self, text):
        """« vendredi 14 h » → {day, time}, {} when no date is said."""
        due = self.understood(text, None, {})["fields"].get("due") or ""
        return {"day": due[:10], "time": due[11:16]} if due else {}

    def do_dateOf(self, key, field, day, clock=""):
        t = next(iter(self._editable(key)), None)
        if not t:
            return
        value, due = day + ("T" + clock if day and clock else ""), t.get("deadline") or ""
        f = {field: value}
        if field == "start" and value and due and due < value[:len(due)]:
            f["due"] = value
        if field == "due" and clock and not t.get("reminders") and self.prefs["autoRemind"] and not todo.timed(due):
            f["alarms"] = [{"rel": "END", "min": 0}]
        self._set([t], f)

    def menu_minutes(self, key):
        t, w = self.book.by_key.get(key) or {}, self.w
        return [{"icon": "clock", "label": w.dur(m), "checked": t.get("minutes") == m, "do": ["set", [key, {"minutes": m}]]} for m in (5, 10, 15, 30, 45, 60, 90, 120, 180, 240)] \
            + [SEP, {"icon": "edit", "label": w.say("otherDur"), "do": ["askMinutes", [key]]}, {"icon": "close", "label": w.say("noDur"), "do": ["set", [key, {"minutes": 0}]]} if t.get("minutes") else None]

    def do_askMinutes(self, key):
        t = self.book.by_key.get(key) or {}
        self.opened.emit("ask", {"title": self.w.say("duration"), "value": self.w.dur(t["minutes"]) if t.get("minutes") else "", "hint": self.w.say("durPh"), "do": ["minutesText", [key]]})

    def do_minutesText(self, key, text):
        minutes = self.w.read_dur(text)
        if minutes:
            self._set(self._editable(key), {"minutes": minutes})
        elif text.strip():
            self._tell("durBad")

    def do_pickDone(self, key):
        t = next(iter(self._editable(key)), None)
        if t:
            at = todo.stamp_of(datetime.fromtimestamp(t.get("done_ts") or todo.clock()))
            self.opened.emit("date", {"title": self.w.say("doneWhen"), "day": at[:10], "time": at[11:16], "clear": False, "timed": True, "past": True, "do": ["doneAt", [key]]})

    def do_doneAt(self, key, day, clock=""):
        if day:
            self._set(self._editable(key), {"done_ts": int(min(todo.clock(), todo.epoch(f"{day}T{clock or '12:00'}")))})

    # ---- its section, who sees it --------------------------------------------------------------------------------------------------------------------------------------
    def menu_sectionOf(self, key):
        t, w = self.book.by_key.get(key) or {}, self.w
        return [{"icon": "close", "label": w.say("noneF"), "checked": not t.get("section"), "do": ["section", [key, ""]]},
                *({"icon": "listBullet", "label": s, "checked": t.get("section") == s, "do": ["section", [key, s]]} for s in self.book.sections(t.get("list") or "")),
                SEP, {"icon": "plus", "label": w.say("newSection"), "do": ["newSection", [t.get("list") or "", [key]]]}]

    def menu_class(self, key):
        t = self.book.by_key.get(key) or {}
        mine = self.book.mine(self.book.lists.get(t.get("list")) or {})
        return [{"icon": "eye" if c == "PUBLIC" else "lock", "label": self.w.say(name), "checked": t.get("cls") == c, "off": not mine, "do": ["set", [key, {"cls": c}]]} for c, name in CLS]

    # ---- its tags --------------------------------------------------------------------------------------------------------------------------------------------------------------
    def do_askTags(self, keys):
        if self._editable(keys):
            self.opened.emit("tags", {"keys": keys})

    def read_tags(self, keys, text=""):
        """The tags that fit what is typed, those of the tasks first; what is typed itself when it is a new one."""
        typed = text.strip().lstrip("#").replace(",", "")
        f = fold(typed)
        found = [x for x in self.menu_tags(keys) if not f or f in fold(x["label"])][:12]
        if typed and not any(fold(x["label"]) == f for x in found):
            found.append({"icon": "plus", "label": self.w.say("createTag", t=typed), "do": ["tag", [keys, typed]]})
        return found or [{"head": self.w.say("noTags")}]

    # ---- its reminders -----------------------------------------------------------------------------------------------------------------------------------------------------------
    def do_askAlarms(self, key):
        if self._editable(key):
            self.opened.emit("alarms", {"key": key})

    def read_alarms(self, key, own=None):
        t, w = self.book.by_key.get(key) or {}, self.w
        start, due, now = t.get("start") or "", t.get("deadline") or "", t.get("reminders") or []
        base, rel = due or start, "END" if due else "START"
        choices = [0, -10, -30, -60, -120, -1440, -2880] if todo.timed(base) else [540, 540 - 1440, 1080 - 1440, 540 - 2880, 540 - 10080] if base else []
        out = {"rows": [{"text": w.alarm({**a, "action": ""}, start, due), "place": bool(a.get("place")), "action": a["action"] if a.get("action") in dict(ACTIONS) else "DISPLAY",
                         "again": w.say("againN", n=a["again"]["n"], d=w.dur(a["again"]["min"])) if a.get("again") else ""} for a in now],
               "none": "" if now else w.say("noAlarms" if base else "remindNoDate"), "dated": bool(base), "both": bool(start and due), "rel": rel, "actions": [{"value": k, "text": w.say(n)} for k, n in ACTIONS],
               "choices": [{"text": w.alarm({"rel": rel, "min": m}, start, due), "alarm": {"rel": rel, "min": m}} for m in choices],
               "whole": {"END": not todo.timed(due or start), "START": not todo.timed(start or due)}}
        return out

    def _alarms(self, key, change):
        t = next(iter(self._editable(key)), None)
        if t:
            self._set([t], {"alarms": change(list(t.get("reminders") or []))})

    def do_addAlarm(self, key, a):
        def same(x):
            return x.get("at") == a["at"] if a.get("at") else not x.get("at") and (x.get("min"), x.get("rel")) == (a["min"], a["rel"])
        self._alarms(key, lambda now: now if any(same(x) for x in now) else [*now, a])

    def do_offAlarm(self, key, i):
        self._alarms(key, lambda now: [a for j, a in enumerate(now) if j != i])

    def do_alarmHow(self, key, i, action):
        """A notification, an e-mail, a sound."""
        self._alarms(key, lambda now: [{k: v for k, v in {**a, "action": action}.items() if k != "src"} if j == i else a for j, a in enumerate(now)])

    def do_askAlarmAt(self, key):
        t = self.book.by_key.get(key) or {}
        base = (t.get("deadline") or t.get("start") or self.w.today)[:10]
        self.opened.emit("date", {"title": self.w.say("atMoment"), "day": max(base, self.w.today), "time": f"{min(23, datetime.now().hour + 1):02d}:00", "clear": False, "timed": True, "do": ["alarmAt", [key]]})

    def do_alarmAt(self, key, day, clock=""):
        if day:
            self.do_addAlarm(key, {"at": f"{day}T{clock or '09:00'}"})

    # ---- its repeating ----------------------------------------------------------------------------------------------------------------------------------------------------------------
    def do_askRepeat(self, key):
        t = next(iter(self._editable(key)), None)
        if t:
            self.opened.emit("repeat", {"key": key, "f": self._rule_fields(t)})

    def _rule_base(self, t):
        return (t.get("start") or t.get("deadline") or self.w.today)[:10]

    def _rule_fields(self, t):
        """The rule of a task as the fields of the window; `odd`: these fields cannot say it, it stays as it came until one of them changes."""
        base, was = self._rule_base(t), todo.rule_parts(t.get("rrule"))
        days, big = [d for d in (was.get("BYDAY") or "").split(",") if d], was.get("FREQ") in ("MONTHLY", "YEARLY")
        nth, code = nth_rule(was) if big else None, WEEK[datetime.fromisoformat(base).weekday()]
        month_days = [d for d in ints(was.get("BYMONTHDAY")) if d == -1 or 0 < d < 32] if big and not days else []
        until = todo.index("BEGIN:VCALENDAR\nBEGIN:VTODO\nUID:x\nDUE:" + was["UNTIL"] + "\nEND:VTODO\nEND:VCALENDAR") if was.get("UNTIL") else None
        return {"freq": was.get("FREQ", ""), "k": max(1, int(was["INTERVAL"])) if str(was.get("INTERVAL") or "").isdigit() else 1, "days": [d for d in days if d in WEEK], "mode": "nth" if big and days else "day",
                "md": month_days or [int(base[8:])], "p": nth[0] if nth else -1 if last_of(base) and nth_of(base) > 4 else nth_of(base), "on": nth[1] if nth else code,
                "mo": ints(was.get("BYMONTH")) if big and was.get("BYMONTH") else [int(base[5:7])], "end": "count" if was.get("COUNT") else "until" if was.get("UNTIL") else "",
                "count": int(was["COUNT"]) if str(was.get("COUNT") or "").isdigit() else 10, "until": (until or {}).get("due", "")[:10] or plus(base, 90), "dirty": False,
                "odd": big and (nth is None if days else len(ints(was.get("BYMONTHDAY"))) != len(month_days))}

    def _built(self, t, f):
        """The rule those fields say."""
        if not f["dirty"]:
            return t.get("rrule") or ""
        if not f["freq"]:
            return ""
        base, was, out = self._rule_base(t), todo.rule_parts(t.get("rrule")), {"FREQ": f["freq"], "INTERVAL": str(f["k"])}
        if f["freq"] == "WEEKLY" and f["days"]:
            out["BYDAY"] = ",".join(d for d in WEEK if d in f["days"])
        elif f["freq"] in ("MONTHLY", "YEARLY"):
            year = f["freq"] == "YEARLY"
            if f["odd"]:
                out.update({k: was[k] for k in ("BYMONTH", "BYDAY", "BYMONTHDAY", "BYSETPOS", "BYYEARDAY", "BYWEEKNO") if was.get(k)})
            else:
                sets, months = {"ANY": WEEK, "WORK": WEEK[:5], "WEND": WEEK[5:]}, sorted(f["mo"])
                if f["mode"] == "nth":
                    if f["on"] in sets:
                        out.update(BYDAY=",".join(sets[f["on"]]), BYSETPOS=str(f["p"]))
                    else:
                        out["BYDAY"] = f"{f['p']}{f['on']}"
                elif not year or f["md"] != [int(base[8:])] or months != [int(base[5:7])]:
                    out["BYMONTHDAY"] = ",".join(str(d) for d in sorted(f["md"], key=lambda d: (d < 0, d)))
                if year and (f["mode"] == "nth" or "BYMONTHDAY" in out):
                    out["BYMONTH"] = ",".join(str(m) for m in months)
        if f["end"] == "count":
            out["COUNT"] = str(f["count"])
        elif f["end"] == "until":
            out["UNTIL"] = datetime.utcfromtimestamp(todo.epoch(plus(f["until"], 1)) - 1).strftime("%Y%m%dT%H%M%SZ") if todo.timed(t.get("start") or t.get("deadline") or "") else f["until"].replace("-", "")
        if was.get("WKST"):
            out["WKST"] = was["WKST"]
        return todo.rule_text(out)

    def read_repeat(self, key, f):
        t, w = self.book.by_key.get(key) or {}, self.w
        base, rule = self._rule_base(t), self._built(t, f)
        code = WEEK[datetime.fromisoformat(base).weekday()]
        quick = ["", "FREQ=DAILY", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", "FREQ=WEEKLY;BYDAY=" + code, f"FREQ=MONTHLY;BYMONTHDAY={int(base[8:])}", "FREQ=YEARLY"]
        dates = todo.next_dates(rule, t.get("start") or t.get("deadline") or base, "", 4) if rule else []
        return {"rule": rule, "base": base, "says": w.rule(rule, base) if rule else "", "next": w.say("nextDates", d=w.both([w.day(d[:10], True) for d in dates])) if dates else w.say("noDates" if rule else "repeatLead"),
                "quick": [{"rule": q, "text": w.rule(q, base) if q else w.say("never"), "on": rule == q} for q in quick], "code": code, "days": [{"d": d, "text": cap(w.weekday(d, True).rstrip(".")), "tip": w.weekday(d)} for d in WEEK],
                "months": [{"m": m, "text": cap(w.month(m, True).rstrip(".")), "tip": w.month(m)} for m in range(1, 13)], "last": w.say("lastShort"),
                "freqs": [{"value": v, "text": w.say(n)} for v, n in (("", "never"), ("DAILY", "days"), ("WEEKLY", "weeks"), ("MONTHLY", "months"), ("YEARLY", "years"))],
                "modes": [{"value": "day", "text": w.say("byDays")}, {"value": "nth", "text": w.say("byRank")}], "ranks": [{"value": p, "text": w.rank(p)} for p in (1, 2, 3, 4, 5, -2, -1)],
                "ons": [{"value": k, "text": w.set_name(k)} for k in (*WEEK, "ANY", "WORK", "WEND")], "ends": [{"value": "", "text": w.say("never")}, {"value": "until", "text": w.say("onADate")}, {"value": "count", "text": w.say("afterTimes")}]}

    def read_quickRule(self, key, rule):
        """The fields of one of the ready-made rules."""
        t = self.book.by_key.get(key) or {}
        base, r = self._rule_base(t), todo.rule_parts(rule)
        return {**self._rule_fields({**t, "rrule": ""}), "freq": r.get("FREQ", ""), "k": 1, "days": [d for d in (r.get("BYDAY") or "").split(",") if d], "mode": "day", "md": [int(base[8:])], "mo": [int(base[5:7])],
                "odd": False, "end": "", "dirty": True}

    def do_repeat(self, key, f):
        t = next(iter(self._editable(key)), None)
        rule = self._built(t, f) if t else ""
        if t and rule != (t.get("rrule") or ""):
            base = self._rule_base(t)
            self._set([t], {"repeat": rule, **({"start": base, "due": base} if rule and not t.get("start") and not t.get("deadline") else {})})

    # ---- split with Ornis -------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _ghosts_now(self, t):
        g = self._ghosts
        if not g or g["key"] != t["key"]:
            return None
        n = sum(1 for x in g["items"] if not x["off"])
        return {"busy": g["busy"], "items": [{**x, "length": self.w.dur(x["minutes"]) if x["minutes"] else ""} for x in g["items"]], "n": n, "add": self.w.count("addN", n)}

    def do_split(self, key):
        t = next(iter(self._editable(key)), None)
        if not t or not self.ai:
            return
        if self._sel != key:
            self.do_open(key)
        self._leave_card()
        g = self._ghosts = {"key": key, "busy": True, "items": [], "stop": Stop()}
        self._draw()

        def got(items):
            if self._ghosts is g:
                g.update(busy=False, items=[{**x, "off": False} for x in items])
                if not items:
                    self._ghosts = None
                    self._tell("splitNothing")
                self._draw()

        def failed(error):
            if self._ghosts is g:
                self._ghosts = None
                self._draw()
                self.said.emit(error.message, "", "")
        self.ornis.split(self.book, t, g["stop"], got, failed)

    def do_ghost(self, i):
        g = self._ghosts
        if g and 0 <= i < len(g["items"]):
            g["items"][i]["off"] = not g["items"][i]["off"]
            self._draw()

    def do_ghostNo(self):
        self._leave_card()
        self._draw()

    def do_ghostOk(self):
        g, self._ghosts = self._ghosts, None
        t = self.book.by_key.get(g["key"]) if g else None
        if not t:
            return
        items, at = [x for x in g["items"] if not x["off"]], max((self.book.rank(k) for k in self.book.kids(t)), default=0)
        self.ui.open[t["key"]] = True
        self._does(lambda: [self._add({"title": x["title"], "minutes": x["minutes"], "list": t["list"], "parent": t["uid"], "sort": max(0, at) + i + 1}) for i, x in enumerate(items)],
                   self.w.count("nAdded", len(items)))

    # ---- links ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _server(self):
        account = self._app.account()
        return account[0].rstrip("/") if account else ""

    def _on_orneos(self):
        return bool(re.search(r"//([a-z-]+\.)*(orneos\.eu|cloud\.bucaille-thommy\.fr)$", self._server()))

    def _copy(self, text, said=""):
        QGuiApplication.clipboard().setText(text)
        if said:
            self.said.emit(said, "", "")

    def _link_row(self, l, i=-1, fixed=False, sub=""):
        url, kind = l["url"], link_kind(l["url"])
        name = l.get("title") or links.describe(url)["title"] or re.sub(r"^https?://(www\.)?", "", url)
        host = re.match(r"https?://([^/]+)", url)
        return {"url": url, "title": name, "sub": sub or (self.w.say("kind_" + kind) if kind else host.group(1) if host else ""), "icon": ICON.get(kind, "globe"), "i": i, "fixed": fixed, "card": None}

    def _shown_links(self, t, edit, card):
        out, known, has = [], {x["cardId"]: x for x in self._on_boards(t)}, t.get("links") or []
        if t.get("mail") and not any(link_kind(x["url"]) == "mail" for x in has):
            out.append(self._link_row({"url": links.mail_url(t["mail"]), "title": t.get("title")}, fixed=True, sub=t.get("mail_from") or ""))
        if t.get("note"):
            out.append(self._link_row({"url": "orneos://note/" + urllib.parse.quote(t["note"], safe="@.-_")}, fixed=True))
        for i, x in enumerate(has):
            row, on = self._link_row(x, i, not edit), known.get(card_id(x["url"]))
            out.append({**row, "title": on["title"], "sub": f"{on['board']} › {on['column']}", "card": self._board_card(on)} if on else row)
        # an address written in the notes by an older Plume: a link too
        inline = [u for u in links.split_text(t.get("notes") or "")[1] if u not in {x["url"] for x in has}] if not card else []
        out += [self._link_row({"url": u}, fixed=True) for u in inline]
        return out + [self._link_row(x, fixed=True, sub=x.get("sub") or "") for x in (self._links_of_card(t, card) if card else [])]

    def _board_card(self, x):
        """Where a card is and what everyone's tasks add up to on it."""
        time_, now = x.get("time") or None, todo.clock()
        out = {"color": "#" + str(x.get("color") or "4F72E8").lstrip("#"), "done": bool(x.get("done")), "pct": -1, "time": "", "tip": "", "by": []}
        if time_:
            if time_.get("pct") is not None:
                out["pct"] = int(time_["pct"])
            by = time_.get("by") or []
            if by:
                seconds = (time_.get("s") or 0) + (time_.get("run") or 0) * (now - x["at"])
                out.update(time=self.w.dur(max(1, round(seconds / 60))), by=[person(p["uid"], p.get("name")) for p in by[:3]],
                           tip=self.w.say("cardTime") + " : " + ", ".join((self.w.say("you") if p["uid"] == self.me else p.get("name") or p["uid"]) + " " + self.w.dur(max(1, round(p["s"] / 60))) for p in by))
        return out

    def _on_boards(self, t):
        """What the boards say of the cards linked to the task open; asked again once it is saved, and every minute."""
        ids = [i for i in (card_id(x["url"]) for x in t.get("links") or []) if i]
        if not ids or t["key"] != self._sel or not t.get("href"):
            return []
        mark, was = json.dumps([t["key"], ids, bool(t.get("pending"))]), self._boards
        if not was or was["mark"] != mark or time.time() - was["at"] > 60:
            now = self._boards = {"key": t["key"], "mark": mark, "at": time.time(), "list": was["list"] if was and was["key"] == t["key"] else []}
            path = "/apps/tasks/#/calendars/x/tasks/" + urllib.parse.quote(t["href"].rsplit("/", 1)[-1], safe="")

            def got(answer):
                status, body = answer
                if self._boards is now and status == 200 and isinstance(body, list):
                    now["list"] = [{**x, "at": todo.clock()} for x in body if isinstance(x, dict) and x.get("cardId")]
                    self._draw()
            if not t.get("pending"):
                self.later(lambda _c: self.call("GET", "/index.php/apps/kanban/api/linked?url=" + urllib.parse.quote(path, safe="")), got)
        return self._boards["list"]

    def _links_of_card(self, t, card):
        """The links of a card of the Kanban are the board's."""
        if not self._board_links or self._board_links["key"] != t["key"]:
            mine = self._board_links = {"key": t["key"], "list": []}

            def got(answer):
                status, body = answer
                if status == 200 and isinstance(body, list):
                    mine["list"] = [x for x in body if isinstance(x, dict) and x.get("url")]
                    self._draw()
            self.later(lambda _c: self.call("GET", f"/index.php/apps/kanban/api/cards/{card[1]}/links"), got)
        return self._board_links["list"]

    def do_openLink(self, url):
        """A task opens here, a mail in Plume, a note in Notes, anything else in the browser."""
        kind, ref = links.parse(url)
        if kind == "task" and self.resolve(ref):
            self.do_open(self.resolve(ref))
        elif kind:
            links.open_link(url)
        elif openable(url):
            url = openable(url)
            cloud.open_url(cloud.cloud_link(url) if url.startswith("/") else url)

    def do_openCard(self, key=""):
        t = self.book.by_key.get(key or self._sel)
        card = self.book.card(t) if t else None
        if card:
            self._app.openCloud(f"/index.php/apps/kanban/board/{card[0]}/card/{card[1]}")

    def do_agenda(self, day):
        """The day in the agenda: Plume's when it is here."""
        if system.has_app("calendar") or system.in_process("calendar"):
            system.launch("calendar", "--date=" + day)
        else:
            self._app.openCloud(f"/index.php/apps/calendar/timeGridDay/{day}")

    def _put_links(self, key, items, said="linked"):
        t = next(iter(self._editable(key)), None)
        if not t:
            return False
        now = t.get("links") or []
        known = {x["url"] for x in now} | {links.task_url(self._server(), t.get("href"), t.get("uid", ""))}
        fresh = [{"url": x["url"], "title": x.get("title") or links.describe(x["url"])["title"]} for x in items if x["url"] not in known]
        if fresh:
            self._set([t], {"links": [*now, *fresh]}, self.w.say(said))
        return bool(fresh)

    def do_addLink(self, key, url, title=""):
        self._put_links(key, [{"url": url, "title": title}])

    def do_unlink(self, key, i):
        t = next(iter(self._editable(key)), None)
        if t:
            self._set([t], {"links": [x for j, x in enumerate(t.get("links") or []) if j != i]}, self.w.say("unlinked"))

    def menu_link(self, key):
        w = self.w
        return [{"head": w.say("linkTo")}, *({"icon": icon, "label": w.say("kind_" + kind), "do": ["linkCard", [key]] if kind == "card" else ["askLink", [key, kind]]} for kind, icon, _ in LINKS),
                SEP, {"icon": "link", "label": w.say("anAddress"), "do": ["askAddress", [key]]}]

    def do_askAddress(self, key):
        self.opened.emit("ask", {"title": self.w.say("anAddress"), "value": "", "hint": "https://", "label": self.w.say("add"), "do": ["address", [key]]})

    def do_address(self, key, url):
        url = url.strip()
        url = url if re.match(r"(?i)[a-z]+:", url) else "https://" + url
        if re.match(r"(?i)(https?|mailto|tel|orneos|webcal):\S+$", url):
            self._put_links(key, [{"url": url, "title": ""}])
        else:
            self._tell("badAddress")

    def do_askLink(self, key, kind):
        if self._editable(key):
            self.opened.emit("link", {"key": key, "kind": kind, "title": self.w.say("kind_" + kind), "hint": self.w.say("find_" + kind), "icon": ICON[kind]})

    def do_findLinks(self, key, kind, text):
        """What to link: mails, notes, conversations and tasks from this computer first, the cloud's search for the others."""
        text, provider = text.strip(), next(p for k, _, p in LINKS if k == kind)
        own = links.task_url(self._server(), (self.book.by_key.get(key) or {}).get("href"), "")

        def answer(rows, error=""):
            self.answered.emit("links", {"kind": kind, "q": text, "rows": rows, "say": error or (self.w.say("typeToFind") if rows is None else "" if rows else self.w.say("nothingFound"))})
        if kind in links.KINDS:
            rows = [{"url": x["url"], "title": x["title"], "sub": x.get("sub") or ""} for x in links.search(text, self._server(), (kind,), 12) if x["url"] != own]
            if rows or kind == "task" or not provider and not text:
                answer(rows)
                return
        if provider and len(text) < 2:
            answer(None)
            return

        def job(_client):
            if provider:
                return self.call("GET", f"/ocs/v2.php/search/providers/{provider}/search?format=json&limit=8&term={urllib.parse.quote(text, safe='')}")
            return self.call("GET", "/index.php/apps/notes/api/v1/notes?exclude=content" if kind == "note" else "/ocs/v2.php/apps/spreed/api/v4/room?format=json")

        def got(result):
            status, body = result
            if status != 200:
                answer([], self.w.say("errOffline" if status == 0 else "errFailed"))
                return
            data = (body.get("ocs") or {}).get("data") if isinstance(body, dict) else body
            if provider:
                entries = data.get("entries") if isinstance(data, dict) else []
                answer([{"title": x.get("title") or "", "sub": x.get("subline") or "", "url": urllib.parse.urljoin(self._server() + "/", x.get("resourceUrl") or "")} for x in entries or []])
            elif kind == "note":
                found = sorted((x for x in data or [] if fold(text) in fold(f"{x.get('title')} {x.get('category')}")), key=lambda x: -(x.get("modified") or 0))[:12]
                answer([{"title": x["title"], "sub": x.get("category") or "", "url": links.note_url(self._server(), x["id"])} for x in found])
            else:
                found = sorted((x for x in data or [] if fold(text) in fold(x.get("displayName"))), key=lambda x: -(x.get("lastActivity") or 0))[:12]
                answer([{"title": x["displayName"], "sub": "", "url": links.meet_url(self._server(), x["token"])} for x in found])
        self.later(job, got)

    # ---- the cards of the Kanban -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _card_url(self, x):
        return f"{self._server()}/apps/kanban/board/{x['boardId']}/card/{x['id']}"

    def _with_cards(self, then, failed=None):
        """then(the cards one can link to), kept a minute: the window finds them as one types."""
        kept = self._open_cards
        if kept and time.time() - kept["at"] < 60:
            then(kept["list"])
            return

        def got(answer):
            status, body = answer
            if status == 200 and isinstance(body, list):
                self._open_cards = {"at": time.time(), "list": [x for x in body if isinstance(x, dict) and x.get("id")]}
                then(self._open_cards["list"])
            elif failed:
                failed(self.w.say("errOffline" if status == 0 else "errFailed"))
        self.later(lambda _c: self.call("GET", "/index.php/apps/kanban/api/cards/open"), got)

    def do_linkCard(self, key):
        if self._editable(key):
            self.opened.emit("card", {"key": key})

    def do_findCards(self, key, text=""):
        """What looks like the task first, then one's own cards, then the last ones changed."""
        t, w, text = self.book.by_key.get(key) or {}, self.w, text.strip()
        has = {card_id(x["url"]) for x in t.get("links") or []}

        def words(s):
            return [x for x in re.split(r"[^\w]+", fold(s)) if len(x) > 3]

        def row(x):
            return {"id": x["id"], "boardId": x["boardId"], "title": x["title"], "sub": f"{x.get('board', '')} › {x.get('column', '')}", "color": "#" + str(x.get("color") or "4F72E8").lstrip("#")}

        def answer(groups, say=""):
            self.answered.emit("cards", {"q": text, "groups": [{"title": w.say(n) if n else "", "rows": [row(x) for x in xs]} for n, xs in groups if xs], "say": say})

        def show(cards, far=()):
            free = [x for x in cards if x["id"] not in has]
            if text:
                parts = fold(text).split()
                found = [x for x in free if all(p in fold(f"{x['title']} {x.get('board')} {x.get('column')}") for p in parts)]
                found = (found + [x for x in far if x["id"] not in has and all(y["id"] != x["id"] for y in free)])[:30]
                answer([("", found)], "" if found else w.say("nothingFound"))
                return found
            mine, home = words(t.get("title") or ""), fold((self.book.lists.get(t.get("list")) or {}).get("name"))

            def like(x):
                there = set(words(x["title"]))
                return 2 * sum(1 for y in mine if y in there) + (1 if len(home) > 3 and fold(x.get("board")) == home else 0)
            near = sorted((x for x in free if like(x) > 1), key=lambda x: -like(x))[:3]
            rest = [x for x in free if x not in near]
            answer([("cardNear", near), ("cardMine", [x for x in rest if x.get("mine")][:8]), ("cardLast", [x for x in rest if not x.get("mine")][:12])],
                   "" if free else w.say("nothingFound" if cards else "noBoards"))
            return free

        def got(cards):
            show(cards)
            if len(text) > 1 and len(cards) >= 300:              # those at hand are not all of them
                self.later(lambda _c: self.call("GET", "/index.php/apps/kanban/api/cards/open?q=" + urllib.parse.quote(text, safe="")),
                           lambda a: show(cards, a[1]) if a[0] == 200 and isinstance(a[1], list) else None)
        self._with_cards(got, lambda say: answer([], say))

    def do_takeCard(self, key, card):
        t = self.book.by_key.get(key)
        if t and not any(card_id(x["url"]) == card["id"] for x in t.get("links") or []):
            self._set(self._editable(key), {"links": [*(t.get("links") or []), {"url": self._card_url(card), "title": card["title"]}]}, self.w.say("cardLinked", c=card["title"]))

    def _name_card(self, key, whole):
        """The address of a card was typed: it is a link of the task, called by its name (and the task too, with nothing else typed)."""
        def got(cards):
            t = self.book.by_key.get(key)
            x = next((x for x in cards if t and x["id"] in {card_id(y["url"]) for y in t.get("links") or []}), None)
            if x:
                self._store.edit(key, {"links": [{"url": self._card_url(x), "title": x["title"]} if card_id(y["url"]) == x["id"] else y for y in t["links"]],
                                       **({"title": x["title"]} if whole and t.get("title") == self.w.say("kind_card") else {})})
                self._changed_here()
        self._with_cards(got)

    def menu_cards(self, key):
        t, w = self.book.by_key.get(key) or {}, self.w
        on = [(i, x) for i, x in enumerate(t.get("links") or []) if card_id(x["url"])]
        return [*({"icon": "kanban", "label": w.say("openIt", t=x.get("title") or w.say("kind_card")), "do": ["openLink", [x["url"]]]} for _, x in on), SEP,
                {"icon": "plus", "label": w.say("cardOther"), "do": ["linkCard", [key]]}, *({"icon": "close", "label": w.say("cardOff", t=x.get("title") or w.say("kind_card")), "do": ["unlink", [key, i]]} for i, x in on)]

    def do_toCard(self, key):
        """A task made a card of the Kanban: the window asks the board and the column."""
        if key not in self.book.by_key:
            return
        self.opened.emit("toCard", {"key": key})

        def got(answer):
            status, body = answer
            boards = [{"value": b["id"], "text": b.get("title") or ""} for b in body if not b.get("archived") and not b.get("deletedAt") and (b.get("permissions") or {}).get("PERMISSION_EDIT")] \
                if status == 200 and isinstance(body, list) else []
            last = self._app.pref("board")
            self.answered.emit("boards", {"rows": boards, "last": last if any(b["value"] == last for b in boards) else boards[0]["value"] if boards else 0,
                                          "say": "" if boards else self.w.say("noBoards" if status == 200 else "errOffline" if status == 0 else "errFailed")})
        self.later(lambda _c: self.call("GET", "/index.php/apps/deck/boards"), got)

    def do_readStacks(self, board):
        def got(answer):
            status, body = answer
            rows = sorted((s for s in body if isinstance(s, dict)), key=lambda s: s.get("order") or 0) if status == 200 and isinstance(body, list) else []
            self.answered.emit("stacks", {"board": board, "rows": [{"value": s["id"], "text": s.get("title") or ""} for s in rows]})
        self.later(lambda _c: self.call("GET", f"/index.php/apps/deck/stacks/{int(board)}"), got)

    def do_makeCard(self, key, board, stack, remove=False):
        t = self.book.by_key.get(key)
        if not t:
            return
        steps = "\n".join(f"- [{'x' if k.get('closed') else ' '}] {k.get('title')}" for k in self.book.kids(t))
        body = {"title": (t.get("title") or "")[:255], "stackId": int(stack), "type": "plain", "order": 999, "description": "\n\n".join(x for x in (t.get("notes") or "", steps) if x)}
        self._app.setPref("board", int(board))

        def got(answer):
            status, made = answer
            if status != 200 or not isinstance(made, dict) or not made.get("id"):
                self._tell("errOffline" if status == 0 else "errFailed")
                self.answered.emit("made", {"ok": False})
                return
            self._open_cards = None
            url = self._card_url({"boardId": int(board), "id": made["id"]})
            if remove:
                self.do_remove([key])
            else:
                self._set(self._editable(key), {"links": [*(t.get("links") or []), {"url": url, "title": t.get("title") or ""}]})
            self.answered.emit("made", {"ok": True})
            self.said.emit(self.w.say("cardMade"), self.w.say("open"), "openLink:" + url)
        self.later(lambda _c: self.call("POST", "/index.php/apps/deck/cards", body), got)

    # ---- dragged, copied: a task is a link for the other apps -----------------------------------------------------------------------------------------------------------------------------------------------
    def _as_links(self, keys):
        server = self._server()
        return [{"url": links.task_url(server, t.get("href"), t.get("uid", "")), "kind": "task", "title": t.get("title") or ""} for t in self._some(keys)]

    @Slot("QVariant", result="QVariantMap")
    def dragData(self, keys):
        """A dragged task: its key for the lists and the order, a link for a note, another task or elsewhere."""
        keys = [str(k) for k in (keys.toVariant() if hasattr(keys, "toVariant") else keys)]
        items, data = self._as_links(keys), {"orneos/tasks": ",".join(keys)}
        if items:
            data.update({links.MIME: links.encode(items), "text/plain": "\n".join(i["url"] for i in items)})
        return data

    def read_dragged(self, keys):
        """What the small card under the pointer says, and what the places need: the list they are of, how long they take."""
        tasks = self._some(keys)
        if not tasks:
            return {"title": "", "list": "", "minutes": 30}
        lists = {t["list"] for t in tasks}
        return {"title": tasks[0].get("title") or self.w.say("untitled") if len(tasks) == 1 else self.w.count("nTasks", len(tasks)),
                "list": lists.pop() if len(lists) == 1 else "", "minutes": self.book.minutes(tasks[0])}

    def do_copyTasks(self, keys):
        items = self._as_links(keys)
        if items:
            data = QMimeData()
            data.setData(links.MIME, QByteArray(links.encode(items).encode()))
            data.setText("\n".join(i["url"] for i in items))
            QGuiApplication.clipboard().setMimeData(data)
            self._tell("linkCopied")

    @Slot(str, str, result=bool)
    def addLinks(self, key, payload):
        """Mails, notes or tasks dropped on a task: linked to it."""
        return self._put_links(key, links.decode(payload))

    @Slot(str, result=bool)
    def pasteLinks(self, key):
        """Ctrl+V on a task: what was copied from another app, linked to it."""
        data = QGuiApplication.clipboard().mimeData()
        if data is None:
            return False
        if data.hasFormat(links.MIME):
            return self._put_links(key, links.decode(bytes(data.data(links.MIME).data())))
        text = data.text().strip() if data.hasText() else ""
        found = links.decode(text) or ([{"url": text}] if re.fullmatch(r"https?://\S+", text) else [])
        return self._put_links(key, found)

    # ---- « Rechercher, agir » ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def read_find(self, text=""):
        """The lines of the palette: tasks, lists, actions."""
        w, b, s = self.w, self.book, text.strip()
        f = fold(s)
        tasks = b.search(s, 9) if s else sorted((t for t in b.tasks if not t.get("closed")), key=lambda t: -(t.get("modified") or 0))[:5]
        out = [{"head": w.say("tasks" if s else "recent")}] if tasks else [{"head": w.say("noTaskFits")}] if s else []
        for t in tasks:
            l, day = b.lists.get(t["list"]) or {}, b.day(t)
            out.append({**({"icon": "done"} if t.get("closed") else {"dot": l.get("color") or INK}), "label": t.get("title") or w.say("untitled"), "done": bool(t.get("closed")),
                        "sub": ", ".join(x for x in (l.get("name"), w.day(day, True) if day else "") if x), "do": ["open", [t["key"]]]})
        lists = [l for l in b.lists.values() if not s or f in fold(l["name"])][:4]
        smart = [q for q in self.prefs["smart"] or [] if s and f in fold(q["name"])][:3]
        tags = [g["tag"] for g in b.tags() if s and f.lstrip("#") in fold(g["tag"])][:4]
        if lists or smart or tags:
            out += [{"head": w.say("lists")}, *({"dot": l["color"] or INK, "label": self.pages.list_name(l), "do": ["go", [{"v": "list", "list": l["href"]}]]} for l in lists),
                    *({"icon": "sort", "label": q["name"], "do": ["go", [{"v": "smart", "smart": q["id"]}]]} for q in smart), *({"icon": "tag", "label": "#" + g, "do": ["go", [{"v": "tag", "tag": g}]]} for g in tags)]
        run = self.pages.bar("")
        acts = [("plus", "newTask", ["focusLine", []], "N"), ("ornis", "addOrnis", ["askOrnis", ["text"]], "") if self.ai else None, ("ornis", "planDay", ["planToday", []], ""), ("history", "review", ["go", [{"v": "review"}]], ""),
                ("today", "goToday", ["go", [{"v": "day"}]], ""), ("calendar", "goWeek", ["go", [{"v": "week"}]], ""), ("inbox", "allTasksLong", ["go", [{"v": "all"}]], ""),
                ("pause" if run["timer"]["mine"] else "play", "wkPause" if run["timer"]["mine"] else "wkResume", ["work", [run["key"]]], "") if run else None, ("play", "underWay", ["go", [{"v": "now"}]], ""),
                ("done", "doneAll", ["go", [{"v": "done"}]], ""), ("listBullet", "newList", ["newList", []], ""), ("sort", "newSmart", ["newSmart", []], ""), ("import", "importTitle", ["import", []], ""),
                ("settings", "settings", ["go", [{"v": "settings"}]], ""), ("info", "shortcuts", ["showKeys", []], "?")]
        acts = [a for a in acts if a and (not s or f in fold(w.say(a[1])))][:6 if s else 8]
        if acts:
            out += [{"head": w.say("actions")}, *({"icon": i, "label": w.say(n), "do": do, "key": k} for i, n, do, k in acts)]
        if s:
            out.append({"icon": "plus", "label": w.say("addThis", t=s), "do": ["addText", [s]]})
        return out

    def do_focusLine(self):
        self.opened.emit("line", {})

    def do_addText(self, text):
        self.opened.emit("add", {"text": text, "ctx": None})

    def do_showKeys(self):
        self.opened.emit("keys", {"rows": self.read_keys()})

    def do_planToday(self):
        self.do_go({"v": "day"})
        self.do_plan(self.w.today)

    KEYS = (("N", "kNew"), ("Ctrl+K", "kSearch"), ("↑ ↓", "kMove"), ("Enter", "kOpen"), ("Space", "kDone"), ("D", "kWhen"), ("T", "kToday"), ("L", "kList"), ("P", "kPrio"), ("S", "kStar"), ("K", "cardLink"),
            ("C", "kWork"), ("F", "kFocus"), ("X", "kPick"), ("Alt+↑ ↓", "kOrder"), ("Del", "kDelete"), ("Ctrl+Z", "kUndo"), ("?", "kKeys"))

    def read_keys(self):
        named = {"Enter": "keyEnter", "Space": "keySpace", "Del": "keyDel"}
        return [{"key": self.w.say(named[k]) if k in named else k, "text": self.w.say(text)} for k, text in self.KEYS]

    # ---- « Ajouter avec Ornis » ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def do_askOrnis(self, mode="text", text="", linked=None):
        if self.ai:
            self.opened.emit("ornis", {"mode": mode, "text": text, "links": linked or [], "ctx": self.context()})
        elif text:
            self.do_paste(text)

    def _ornis_window(self, what, call):
        """An answer of Ornis for a window: answered(what, …) or its error."""
        self._asking = stop = Stop()

        def got(found):
            if not stop.now:
                self.answered.emit(what, {"ok": True, "found": found})

        def failed(error):
            if not stop.now:
                self.answered.emit(what, {"ok": False, "say": error.message})
        call(stop, got, failed)

    def do_stopOrnis(self):
        if getattr(self, "_asking", None):
            self._asking.now = True

    def do_ornisRead(self, text):
        """A text → the tasks in it."""
        self._ornis_window("read", lambda stop, got, failed: self.ornis.extract(self.book, self.writables(), text, stop, lambda items: got([self.shown_item(x) for x in items]), failed))

    def do_ornisPhoto(self, path):
        self._ornis_window("photo", lambda stop, got, failed: self.ornis.photo(path, stop, got, failed))

    def do_ornisTidy(self):
        tasks = self.undated()
        self._ornis_window("tidy", lambda stop, got, failed: self.ornis.tidy(self.book, tasks, self.writables(), stop, lambda items: got([self.tidy_item(x) for x in items]), failed))
