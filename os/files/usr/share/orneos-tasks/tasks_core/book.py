"""What the tasks mean, worked out from the copy: when a task shows, how long the day is, what fits where, the orders, the
smart lists, the sections, who a task can be given to, what drags on, the plan of a day and of a week. Nothing is written
here and nothing is drawn: Library makes a new Book each time something changed, and keeps what was worked out in it until
then. Pure Python, no Qt.

⚠️ The same rules as Tâches on the web (nextcloud/apps/orneos_tasks/js/tasks-store.js, tasks-day.js, tasks-week.js,
tasks-review.js), name for name: a change goes in both.

A task is a row of todo.index with its key and its list. Days are texts (« 2026-12-24 »), times of a day are minutes.
"""
import math
import re
import unicodedata
from datetime import date, datetime, timedelta

from tasks_core import todo

# the settings of Tâches kept on the account, the same on every device (nextcloud/apps/orneos_tasks/lib/Service/Prefs.php)
PREFS = {
    "start": "day", "minutes": 30, "from": 8, "to": 20, "rule": True, "kanban": True, "offline": True, "autoRemind": True,
    "sound": False, "realDates": False, "remind": True, "remindMail": False, "morning": "", "review": -1, "calsOff": [], "folded": [], "tiles": [],
    "autoCols": [], "modes": {}, "sorts": {}, "sections": {}, "smart": [], "templates": [],
}
SORTS = ("default", "manual", "due", "start", "priority", "title", "created", "modified", "completed", "tags")
TILES = ("day", "week", "all", "important", "now", "done")
# the name of each in the settings of the cloud's Tasks app, which keeps whether it is shown
COLLECTIONS = {"day": "today", "week": "week", "all": "all", "important": "starred", "now": "current", "done": "completed"}
SOME = {"un-jour", "someday", "irgendwann", "peut-etre"}         # « Un jour », as a tag every app reads
FULL, OFF, SCALE = 360, 120, 480                                 # a full week day, a full day of the weekend, the whole bar
BOARD = re.compile(r"(?:^|--)board-(\d+)$")
STACK = re.compile(r"^deck-stack-(\d+)$")
CARD = re.compile(r"^deck-card-(\d+)$")
MOMENTS = (("morning", 0, 720), ("afternoon", 720, 1080), ("evening", 1080, 1440))


def fold(text):
    """Lower case, without accents, « œ » and « ß » as two letters; every other alphabet stays (dropped, a search in
    Greek or Cyrillic found every task)."""
    text = str(text or "")
    if text.isascii():
        return text.lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).casefold().replace("œ", "oe").replace("æ", "ae")


def natural(text):
    """« Étape 2 » before « Étape 10 », accents and capitals aside."""
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.findall(r"\d{1,15}|\D+", fold(text)))


def plus(day, days):
    return (date.fromisoformat(day[:10]) + timedelta(days=days)).isoformat()


def gap(a, b):
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def monday(day):
    return plus(day, -date.fromisoformat(day[:10]).weekday())


def weekend(day):
    return date.fromisoformat(day[:10]).weekday() >= 5


def minutes_of(value):
    return int(value[11:13]) * 60 + int(value[14:16])


def clock_of(minute):
    """The minute of a day as it is written: 18:05."""
    return f"{minute // 60:02d}:{minute % 60:02d}"


def hm(minute):
    """The minute of a day as it is read: 9:05."""
    return f"{int(minute) // 60}:{round(minute) % 60:02d}"


def uri_of(href):
    return str(href or "").rstrip("/").rsplit("/", 1)[-1]


def board_of(href):
    """The board of the Kanban behind a list, 0 for any other."""
    m = BOARD.search(uri_of(href))
    return int(m.group(1)) if m else 0


class Book:
    def __init__(self, tasks=(), lists=(), prefs=None, settings=None, me="", my_name="", agendas=(), events=None, stacks=None,
                 now=None):
        """lists: rows of the store ({href, name, color, readonly, shared, owner, owner_uid, shares, …}); events: {monday:
        [event]} of the agenda (todo.events), a week that is not there is not known yet; stacks: {board: {stack id: order}}."""
        self.prefs = {**PREFS, **(prefs or {})}
        self.settings = settings or {}
        self.me, self.my_name = me, my_name or me
        self.agendas, self.events, self.orders = list(agendas), events if events is not None else {}, stacks or {}
        self._fixed_now = now                            # the tests' own time
        self.moment = now or datetime.now()
        self.today = self.moment.date().isoformat()
        self.all_lists = sorted(lists, key=lambda l: bool(board_of(l["href"])))
        self.lists = {l["href"]: l for l in self.all_lists if self.prefs["kanban"] is not False or not board_of(l["href"])}
        self._memo = {}
        self._stacks = {}
        self.every, self.tasks, self.by_key = [], [], {}
        for t in tasks:
            l = self.lists.get(t["list"])
            if l is None:
                continue
            if board_of(l["href"]):
                m = STACK.match(t.get("uid") or "")
                if m:
                    self._stacks.setdefault(l["href"], []).append(
                        {"uid": t["uid"], "id": int(m.group(1)), "name": re.sub(r"^List : ", "", t.get("title") or "")})
                    continue
            self.every.append(t)
            self.by_key[t["key"]] = t
        for href, stacks_ in self._stacks.items():
            order = self.orders.get(str(board_of(href))) or {}
            stacks_.sort(key=lambda k: (order.get(str(k["id"]), 0), k["id"]))
        for t in self.every:                             # the stacks of a board are its sections
            if board_of(t["list"]):
                t["section"] = next((k["name"] for k in self._stacks.get(t["list"], []) if k["uid"] == t.get("parent")), "")
        # the tasks of every view. The cards without a date stay in their board: they would bury the rest
        self.tasks = [t for t in self.every if not board_of(t["list"]) or t.get("due")]
        self._up = {(t["list"], t["uid"]): t for t in self.every if t.get("uid")}
        self._kids = {}
        for t in self.every:
            parent = self._up.get((t["list"], t["parent"])) if t.get("parent") else None
            if parent is not None and parent is not t:
                self._kids.setdefault(parent["key"], []).append(t)
        for kids in self._kids.values():
            kids.sort(key=self.manual)

    def memo(self, key, make):
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def now_minute(self):
        now = self._fixed_now or datetime.now()
        return now.hour * 60 + now.minute

    # ---- lists, people, sections -------------------------------------------------------------------------------
    def list_of(self, uri):
        return next((l for l in self.all_lists if uri_of(l["href"]) == uri), None)

    def mine(self, l):
        return not l.get("shared")

    def stacks(self, href):
        return self._stacks.get(href, [])

    def sections(self, href):
        """The sections of a list: those kept in their order, then those the tasks name (a phone, another member)."""
        def make():
            if board_of(href):
                return list(dict.fromkeys(k["name"] for k in self.stacks(href)))
            kept = list((self.prefs["sections"] or {}).get(uri_of(href)) or [])
            named = {t["section"] for t in self.tasks if t["list"] == href and t.get("section") and not t.get("closed")}
            return kept + sorted(named - set(kept), key=natural)
        return self.memo(("sections", href), make)

    def members(self, l):
        """Who a task of this list can be given to: its members."""
        out = [{"id": self.me, "name": self.my_name, "me": True}]
        if l:
            if l.get("shared") and l.get("owner_uid"):
                out.append({"id": l["owner_uid"], "name": l.get("owner") or l["owner_uid"], "me": False})
            for s in l.get("shares") or []:
                if s.get("type") == "user" and all(o["id"] != s["id"] for o in out):
                    out.append({"id": s["id"], "name": s.get("name") or s["id"], "me": False})
        return out

    def people(self):
        def make():
            out = {}
            for l in self.lists.values():
                for m in self.members(l):
                    out.setdefault(m["id"], m)
            for t in self.tasks:
                if t.get("who"):
                    out.setdefault(t["who"], {"id": t["who"], "name": t.get("who_name") or t["who"], "me": False})
            return list(out.values())
        return self.memo("people", make)

    def tags(self):
        """[{tag, n (open), all}], the most used first."""
        def make():
            found = {}
            for t in self.tasks:
                for tag in t.get("tags") or []:
                    one = found.setdefault(tag.lower(), {"tag": tag, "n": 0, "all": 0})
                    one["all"] += 1
                    one["n"] += 0 if t.get("closed") else 1
            return sorted(found.values(), key=lambda x: (-x["n"], -x["all"], natural(x["tag"])))
        return self.memo("tags", make)

    # ---- the family of a task ------------------------------------------------------------------------------------
    def kids(self, t):
        return self._kids.get(t["key"], [])

    def parent(self, t):
        found = self._up.get((t["list"], t["parent"])) if t.get("parent") else None
        return found if found is not t else None

    def below(self, t):
        """Every task below, however deep (a loop in the file does not hang the window)."""
        out, seen, left = [], {t["key"]}, list(self.kids(t))
        while left:
            k = left.pop(0)
            if k["key"] not in seen:
                seen.add(k["key"])
                out.append(k)
                left = self.kids(k) + left
        return out

    def above(self, t):
        out, at = [], self.parent(t)
        while at is not None and at is not t and at not in out:
            out.append(at)
            at = self.parent(at)
        return out

    def tops(self, tasks):
        """The ones not already shown under a parent of the same rows."""
        keys = {t["key"] for t in tasks}
        return [t for t in tasks if not any(p["key"] in keys for p in self.above(t)) or any(t in self.above(p) for p in self.above(t))]

    def card(self, t):
        """(board id, card id) of a card of the Kanban, None for any other task."""
        m, board = CARD.match(t.get("uid") or ""), board_of(t.get("list"))
        return (board, int(m.group(1))) if m and board else None

    def can_edit(self, t):
        l = self.lists.get(t["list"])
        return bool(l) and not l["readonly"] and (t.get("cls", "PUBLIC") == "PUBLIC" or self.mine(l))

    def can_tick(self, t):
        return self.can_edit(t) or self.card(t) is not None

    # ---- days: when a task shows -----------------------------------------------------------------------------------
    def day(self, t):
        """The day it belongs to: where it was placed when that is still to come, else its due date, else its start.
        "" without a date."""
        start, due = t.get("start") or "", t.get("deadline") or ""
        return start[:10] if start and start[:10] >= self.today else due[:10] or start[:10]

    def late(self, t):
        day = self.day(t)
        # begun with the timer, without a due date: under way, not late
        return not t.get("closed") and bool(day) and day < self.today and not (t.get("work") and not t.get("deadline"))

    def time(self, t, day):
        """Its time that day, in minutes (-1: some time in the day)."""
        begun = todo.real(t)[0] if t.get("done") and t.get("work") else ""
        for value in (begun, t.get("start") or "", t.get("deadline") or ""):
            if todo.timed(value) and value[:10] == day:
                return minutes_of(value)
        return -1

    def minutes(self, t):
        if t.get("done") and t.get("work"):
            return todo.spent_minutes(t)
        return t.get("minutes") or self.prefs["minutes"] or 30

    def on_day(self, t, day):
        """On a day's page: due or placed that day; today, also what is late and what has begun."""
        mine = self.day(t)
        if day != self.today:
            return mine == day
        return bool(mine) and (mine <= day or (bool(t.get("start")) and t["start"][:10] <= day))

    def done_day(self, t):
        return datetime.fromtimestamp(t["done_ts"]).date().isoformat() if t.get("done_ts") else ""

    def of_day(self, day):
        """The day's tasks: (open, done)."""
        def make():
            open_, done = [], []
            for t in self.tasks:
                if not t.get("closed"):
                    if self.on_day(t, day) and not (not t.get("due") and self.parent(t)):
                        open_.append(t)
                elif t.get("done") and self.done_day(t) == day:
                    done.append(t)
            return open_, done
        return self.memo(("day", day), make)

    # ---- orders ----------------------------------------------------------------------------------------------------
    def rank(self, t):
        """Where it was put by hand; never moved: by its creation (seconds since 2001), as the cloud's Tasks app does."""
        return t["sort"] if t.get("sort") is not None else (t.get("created") or 978307200) - 978307200

    def manual(self, t):
        return self.rank(t), t.get("created") or 0, natural(t.get("title"))

    def _when(self, value, end):
        return (1, "") if not value else (0, value if todo.timed(value) else value + ("T24:00" if end else "T00:00"))

    def sort(self, tasks, by="default", desc=False):
        """Pinned first, closed last, then the order asked."""
        prio = lambda t: t.get("priority") or 10                                    # noqa: E731
        due = lambda t: self._when(t.get("deadline"), True)                         # noqa: E731
        start = lambda t: self._when(t.get("start"), False)                         # noqa: E731
        title = lambda t: natural(t.get("title"))                                   # noqa: E731
        keys = {"default": lambda t: (due(t), prio(t), start(t), self.manual(t)), "manual": self.manual,
                "due": lambda t: (due(t), prio(t), title(t)), "start": lambda t: (start(t), due(t), title(t)),
                "priority": lambda t: (prio(t), due(t), title(t)), "title": title, "created": lambda t: -(t.get("created") or 0),
                "modified": lambda t: -(t.get("modified") or 0), "completed": lambda t: -(t.get("done_ts") or 0),
                "tags": lambda t: (not t.get("tags"), natural(",".join(t.get("tags") or [])), due(t), title(t))}
        out = sorted(tasks, key=lambda t: t["key"])
        out.sort(key=keys.get(by) or keys["default"], reverse=bool(desc))
        out.sort(key=lambda t: (not t.get("flagged"), bool(t.get("closed"))))
        return out

    def sort_of(self, view):
        one = (self.prefs["sorts"] or {}).get(view)
        if one:
            return one["by"], bool(one.get("desc"))
        by = self.settings.get("sortOrder")
        return by if by in SORTS else "default", str(self.settings.get("sortDirection") or "0") in ("1", "True", "true")

    # ---- one's own smart lists, the search ---------------------------------------------------------------------------
    def fits(self, t, q):
        day, now, tests = self.day(t), self.today, []
        if q.get("lists") and uri_of(t["list"]) not in q["lists"]:
            return False
        if q.get("tags"):
            mine = {x.lower() for x in t.get("tags") or []}
            tests.append(any(str(x).lower() in mine for x in q["tags"]))
        if q.get("due"):
            start, due = t.get("start") or "", t.get("deadline") or ""
            tests.append(bool({
                "late": day and day < now, "today": day and day <= now, "week": day and day <= plus(now, 6),
                "month": day and day <= plus(now, 30), "none": not day, "some": bool(day),
                "now": not start or start[:10] < now or (start <= self.moment.strftime("%Y-%m-%dT%H:%M") if todo.timed(start) else start == now)
                or (due and due[:10] < now)}.get(q["due"], False)))
        if q.get("priority"):
            tests.append(0 < (t.get("priority") or 0) <= {9: 9, 5: 5, 1: 4}.get(int(q["priority"]), 9))
        if q.get("minutes"):
            tests.append(0 < (t.get("minutes") or 0) <= int(q["minutes"]))
        if q.get("who"):
            tests.append(t.get("who") == q["who"])
        if q.get("flagged"):
            tests.append(bool(t.get("flagged")))
        if q.get("text"):
            tests.append(fold(q["text"]) in fold(f"{t.get('title')} {t.get('notes')}"))
        return True if not tests else any(tests) if q.get("match") == "any" else all(tests)

    def search(self, words, most=60):
        """Every word somewhere in the task, its title first, the open ones before."""
        words, found = fold(words).split(), []
        for t in self.every if words else []:
            title = fold(t.get("title"))
            rest = fold(" ".join([t.get("notes") or "", " ".join("#" + g for g in t.get("tags") or []), t.get("location") or "",
                                  t.get("who_name") or "", t.get("section") or ""]))
            named = fold(self.lists[t["list"]]["name"])
            score = 0 if t.get("closed") else 6
            for w in words:
                at = title.find(w)
                if at < 0 and w not in rest and w not in named:
                    break
                score += 12 if at == 0 else 7 if at > 0 else 1
            else:
                found.append((-score, -(t.get("modified") or 0), t["key"], t))
        return [t for *_, t in sorted(found, key=lambda x: x[:3])[:most]]

    def view(self, view):
        """The tasks of a flat view (« all », « important », « now », « done », « mail », « tag:x », « who:x », « smart:id »)."""
        kind, _, what = view.partition(":")
        if kind == "smart":
            rule = next((s for s in self.prefs["smart"] or [] if s["id"] == what), None)
            return [t for t in self.tasks if rule and not t.get("closed") and self.fits(t, rule)]
        tests = {"all": lambda t: True, "important": lambda t: 0 < (t.get("priority") or 0) < 5, "mail": lambda t: bool(t.get("mail")),
                 "now": lambda t: t.get("status") == "IN-PROCESS",
                 "tag": lambda t: what.lower() in [x.lower() for x in t.get("tags") or []], "who": lambda t: t.get("who") == what}
        if kind == "done":
            return [t for t in self.tasks if t.get("closed")]
        test = tests.get(kind, lambda t: False)
        return [t for t in self.tasks if not t.get("closed") and test(t)]

    # ---- dates, moved as one means it ----------------------------------------------------------------------------------
    def fields_for_day(self, t, day):
        """To another day ("": no date any more). A due date moves; a place on the day's rule was for that day and is
        given back."""
        was, start, due = self.day(t), t.get("start") or "", t.get("deadline") or ""
        if not day:
            return {"start": "", "due": ""}
        if was == day:
            return {}
        f, placed = {}, todo.timed(start) and start[:10] == was
        if was and was <= self.today and day > was:
            f["moved"] = (t.get("moved") or 0) + 1

        def at(value):
            return day + value[10:]
        if not start and not due:
            return {**f, "due": day}
        if start and start == due:
            return {**f, "start": at(due), "due": at(due)}
        if not start:
            return {**f, "due": at(due)}
        if not due:
            return {**f, "start": at(start)} if t.get("rrule") else {**f, "start": "", "due": day}
        if start[:10] == was and due[:10] > day:                      # begins another day, due as before
            return {**f, "start": day if placed else at(start)}
        span = gap(start, due)
        f["due"] = at(due)
        f["start"] = "" if placed and not t.get("rrule") else plus(day, -span) + start[10:] if span > 0 else at(start)
        if f["start"][:10] > day:
            f["start"] = ""
        return f

    def fields_to_place(self, t, day, minute, minutes=0):
        """Placed on the day's rule: it begins then, and lasts what it lasts. Its due date stays, unless it is already past."""
        f = {"start": day + "T" + clock_of(int(minute))}
        if minutes or not t.get("minutes"):
            f["minutes"] = minutes or self.minutes(t)
        if t.get("deadline") and t["deadline"][:10] < day:
            f["due"] = day
        return f

    def fields_to_unplace(self, t):
        day, due = self.day(t), t.get("deadline") or ""
        f = {"start": (due or day) if t.get("rrule") else ""}
        if not due:
            f["due"] = day
        return f

    # ---- the agenda ------------------------------------------------------------------------------------------------------
    def shown_agendas(self):
        return [a for a in self.agendas if a.get("enabled", True) and a["uri"] not in (self.prefs["calsOff"] or [])]

    def events_of(self, day):
        """The events of a day: [{title, a, b (minutes), day, place, free, color}], None while they are not known."""
        week = self.events.get(monday(day))
        if week is None:
            return None if self.agendas else []

        def make():
            shown = {a["uri"]: a for a in self.shown_agendas()}
            lo = todo.epoch(day)
            hi = todo.epoch(plus(day, 1))
            out = []
            for e in week:
                if e.get("cal") not in shown or not (e["start_ts"] < hi and (e["end_ts"] > lo or e["start_ts"] == lo)):
                    continue
                a = max(0, round((e["start_ts"] - lo) / 60))
                b = min(1440, round((e["end_ts"] - lo) / 60))
                out.append({"title": e["title"], "place": e.get("place", ""), "uid": e.get("uid", ""), "a": a, "b": b, "free": bool(e.get("free")),
                            "day": bool(e.get("day")) or a == 0 and b >= 1440, "color": shown[e["cal"]].get("color") or "#5B6B82"})
            return sorted(out, key=lambda e: (e["a"], -e["b"]))
        return self.memo(("events", day), make)

    def busy(self, day):
        return [(e["a"], e["b"]) for e in self.events_of(day) or [] if not e["day"] and not e["free"]]

    @staticmethod
    def _sum(spans, lo, hi):
        total, at = 0, lo
        for a, b in sorted(spans):
            a, b = max(a, at), min(b, hi)
            if b > a:
                total += b - a
                at = b
        return total

    def event_minutes(self, day):
        return self._sum(self.busy(day), 0, 1440)

    def free(self, day):
        """Free minutes of a day, from now when it is today."""
        lo, hi = max(self.prefs["from"] * 60, self.now_minute() if day == self.today else 0), self.prefs["to"] * 60
        return 0 if day < self.today or hi <= lo else hi - lo - self._sum(self.busy(day), lo, hi)

    def slots(self, day, extra=()):
        """[(540, 630), …]: the free stretches of a day."""
        at, hi, out = max(self.prefs["from"] * 60, math.ceil(self.now_minute() / 5) * 5 if day == self.today else 0), self.prefs["to"] * 60, []
        for a, b in sorted([*self.busy(day), *extra]):
            if a - at >= 10:
                out.append((at, min(a, hi)))
            at = max(at, b)
        if hi - at >= 10:
            out.append((at, hi))
        return [s for s in out if s[1] > s[0]]

    def span(self, day):
        """The hours of the day's rule: those of the settings, wider when something of the day is outside."""
        lo, hi = self.prefs["from"] * 60, self.prefs["to"] * 60
        for t in [*self.of_day(day)[0], *self.of_day(day)[1]]:
            m = self.time(t, day)
            if m >= 0:
                lo, hi = min(lo, m), max(hi, m + 30)
        for a, b in self.busy(day):
            if b - a < 600:
                lo, hi = min(lo, a), max(hi, b)
        return lo // 60 * 60, min(1440, math.ceil(hi / 60) * 60)

    # ---- « Organiser ma journée » ------------------------------------------------------------------------------------------
    def to_place(self, day):
        """What a plan of the day places: what has no time yet, and what is late."""
        open_ = self.of_day(day)[0]
        keys = {t["key"] for t in open_}
        found = [t for t in open_ if self.can_edit(t) and not ((self.parent(t) or {}).get("key") in keys)
                 and (self.time(t, day) < 0 or self.late(t))]
        return sorted(self.sort(found, "default"), key=lambda t: (not self.late(t), t.get("priority") or 10))

    def _fixed(self, day, order):
        keys = {t["key"] for t in order}
        return [(m, m + self.minutes(t)) for t in self.of_day(day)[0] if t["key"] not in keys for m in [self.time(t, day)] if m >= 0]

    def fill(self, day, order, minutes=None):
        """order: the tasks; minutes: {key: length} given by Ornis. → {at: [{key, m, n}], later: [key]}"""
        lo = max(self.prefs["from"] * 60, math.ceil(self.now_minute() / 15) * 15 if day == self.today else 0)
        end = min(18 * 60, self.prefs["to"] * 60) if lo < 17 * 60 else self.prefs["to"] * 60
        busy, at, later = self.busy(day) + self._fixed(day, order), [], []
        if not any(a < 13.5 * 60 and b > 12.5 * 60 for a, b in busy):
            busy.append((750, 795))                                   # time to eat, when nothing says when
        for t in order:
            n, s, found = int((minutes or {}).get(t["key"]) or self.minutes(t)), lo, False
            for _ in range(200):
                if s + n > end:
                    break
                clash = next((b for b in busy if s < b[1] and s + n > b[0]), None)
                if clash is None:
                    found = True
                    break
                s = math.ceil(clash[1] / 15) * 15
            if found:
                at.append({"key": t["key"], "m": s, "n": n})
                busy.append((s, s + n))
            else:
                later.append(t["key"])
        return {"at": at, "later": later}

    def plan_until(self, day):
        """The hour a plan of this day stops at."""
        lo = max(self.prefs["from"] * 60, self.now_minute() if day == self.today else 0)
        return min(18, self.prefs["to"]) if lo < 17 * 60 else self.prefs["to"]

    # ---- the week, « Équilibrer » ----------------------------------------------------------------------------------------------
    def room(self, day):
        return OFF if weekend(day) else FULL

    def _open_on(self, day):
        def make():
            return [t for t in self.tasks if not t.get("closed") and (self.on_day(t, day) if day == self.today else self.day(t) == day)]
        return self.memo(("open", day), make)

    def load(self, day):
        return sum(self.minutes(t) for t in self._open_on(day))

    def left(self, day):
        """What the tasks of a day may take, its appointments past two hours counted."""
        return max(0, self.room(day) - max(0, self.event_minutes(day) - 120))

    def movable(self, day):
        return [t for t in self.tops(self._open_on(day)) if self.can_edit(t) and self.time(t, day) < 0]

    def share(self, days, asked=()):
        """The moves of a week. asked: [(task, day)] Ornis proposes, kept where it holds; then, while a day is still too
        full, its least urgent tasks go to the lightest day that can take them. → ([(task, day)], what Ornis said holds)"""
        load, moves = {d: self.load(d) for d in days}, []

        def go(t, d, e):
            load[d] -= self.minutes(t)
            load[e] += self.minutes(t)
            moves.append((t, e))

        def fits(t, d, e):
            """Before its deadline (a start and an end: the end), not onto a weekend from a week day, only where it fits."""
            last = t["deadline"][:10] if t.get("start") and t.get("deadline") else "9999"
            return e > d and e <= last and not (weekend(e) and not weekend(d)) and load[e] + self.minutes(t) <= self.left(e)

        def seen(t):
            return any(m[0] is t for m in moves)

        def urgent(t):
            return 0 < (t.get("priority") or 0) < 5
        for t, day in asked:
            d = next((x for x in days if any(m is t for m in self.movable(x))), None)
            if d and day in load and load[d] > self.left(d) and not seen(t) and not urgent(t) and fits(t, d, day):
                go(t, d, day)
        kept = len(moves)
        for d in days:
            mine = [t for t in self.movable(d) if not self.late(t) and not urgent(t) and not seen(t)]
            for t in sorted(reversed(self.sort(mine, "priority")), key=lambda t: -self.minutes(t)):
                if load[d] <= self.left(d):
                    break
                best = sorted((e for e in days if fits(t, d, e)), key=lambda e: load[e])
                if best:
                    go(t, d, best[0])
        return moves, bool(moves) and len(moves) == kept == len(asked)

    def over(self, day):
        return self.load(day) > self.left(day)

    # ---- « Faire le point » -------------------------------------------------------------------------------------------------------
    def age(self, t):
        return max(0, gap(datetime.fromtimestamp(t["created"]).date().isoformat(), self.today)) if t.get("created") else 0

    def stale(self, t):
        """Late, put off again and again, or left without a date for two weeks."""
        if t.get("closed") or not self.can_edit(t) or any(fold(g) in SOME for g in t.get("tags") or []) or self.above(t):
            return False
        day = self.day(t)
        if day:
            return gap(day, self.today) >= 3 or (t.get("moved") or 0) >= 3
        return self.age(t) >= 14 and self.moment.timestamp() - (t.get("modified") or 0) > 7 * 86400 and t.get("status") != "IN-PROCESS"

    def review(self):
        def weight(t):
            return (1000 + gap(self.day(t), self.today) if self.late(t) else 0) + (t.get("moved") or 0) * 40 + self.age(t)
        return self.memo("review", lambda: sorted((t for t in self.tasks if self.stale(t)), key=lambda t: -weight(t)))

    def light_day(self, t):
        """The first day of the next two weeks with room for it."""
        need = self.minutes(t)
        for i in range(1, 14):
            day = plus(self.today, i)
            if not weekend(day) and sum(self.minutes(x) for x in self.tasks if not x.get("closed") and self.day(x) == day) + need <= 240 \
                    and self.event_minutes(day) <= 300:
                return day
        return plus(monday(self.today), 7)
