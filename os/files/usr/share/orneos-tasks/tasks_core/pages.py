"""What each page of Tâches shows, as plain values the QML only draws: the left column, a day and its rule, a week, a list as rows,
as a board or as a timeline, the views across the lists. Made again from the Book after each change. Pure Python, no Qt.

⚠️ The same pages as nextcloud/apps/orneos_tasks/js/{tasks-rows,tasks-lists,tasks-day,tasks-week}.js.
"""
import re

from tasks_core import todo
from tasks_core.book import COLLECTIONS, MOMENTS, SCALE, TILES, board_of, fold, gap, hm, monday, plus, uri_of, weekend
from tasks_core.webwords import WORDS
from tasks_core.words import cap

INK = "#4F72E8"
# view, text, icon, tint (theme.c), what a task dropped on it becomes
TILE = {
    "day": ("today", "", "saffron", "day"), "week": ("week", "calendar", "famCommunicate", ""), "all": ("allTasks", "inbox", "famMedia", ""),
    "important": ("importants", "star", "saffron", "star"), "now": ("underWay", "play", "famDocs", "state:IN-PROCESS"),
    "done": ("doneAll", "done", "famDocs", "state:COMPLETED")}
STATES = (("NEEDS-ACTION", "stTodo"), ("IN-PROCESS", "stNow"), ("COMPLETED", "stDone"))
MANY, MORE, WEEKS = 120, 300, 5
LONG = 8 * 3600                          # a timer that runs longer was probably forgotten
FLAT = {"all": ("allTasksLong", "allEmpty", "inbox"), "important": ("importants", "importantEmpty", "star"), "now": ("underWay", "nowEmpty", "play"),
        "done": ("doneAll", "doneEmpty", "done"), "mail": ("mailToDo", "mailEmpty", "mail"), "tag": ("", "nothingHere", "hash"),
        "who": ("", "nothingHere", "user"), "smart": ("", "smartEmpty", "sort")}


def initials(name):
    w = str(name or "?").strip().split() or ["?"]
    return (w[0][0] + (w[-1][0] if len(w) > 1 else w[0][1:2])).upper()


def hue(uid):
    """One of four tints, the same for a person on every device."""
    k = 0
    for c in str(uid):
        k = (k * 31 + ord(c)) % 997
    return k % 4 + 1


def person(uid, name=""):
    return {"id": uid, "name": name or uid, "initials": initials(name or uid), "hue": hue(uid)}


class Ui:
    """What the page shows, and what only lives while it is open."""
    def __init__(self):
        self.view, self.day, self.list, self.smart, self.tag, self.who = "day", "", "", "", "", ""
        self.open = {}                   # task → its subtasks unfolded here
        self.leaving = {}                # ticked a moment ago: still on screen, struck through
        self.done_open = set()
        self.more = {}
        self.plan = None                 # {day, at, later, say, busy, note, touched}
        self.even = None                 # {moves: [(key, day)], say, busy}
        self.tags, self.mine = [], False         # the filter
        self.timeline = ""               # the monday it starts on


class Pages:
    def __init__(self, book, words, ui, mode, trashed=0, failed=None):
        """mode(tile) → 0 hidden, 1 shown, 2 when not empty; failed: {task: why the cloud refused it}"""
        self.b, self.w, self.ui, self.mode, self.trashed, self.failed = book, words, ui, mode, trashed, failed or {}

    # ---- a task, wherever it shows ----------------------------------------------------------------------------------
    def color(self, t):
        return (self.b.lists.get(t["list"]) or {}).get("color") or INK

    def visible(self, t):
        """Open, or ticked a moment ago."""
        return not t.get("closed") or t["key"] in self.ui.leaving

    def struck(self, t):
        return bool(t.get("closed")) != (t["key"] in self.ui.leaving)

    def unfolded(self, t):
        return self.ui.open.get(t["key"], self.ui.view == "list" and not t.get("hide_subtasks"))

    def timer(self, t):
        """What the window counts by itself, second by second: s seconds spent at `at`, n people at work on it now."""
        if not t.get("work"):
            return None
        now, on = todo.clock(), {w["by"] for w in t["work"] if not w["b"]} if not t.get("closed") else set()
        return {"s": todo.spent(t, now), "at": now, "n": len(on), "mine": self.b.me in on, "text": self.w.dur(todo.spent_minutes(t, now))}

    def _last(self, t):
        return max((w for w in t["work"] if w["by"] == self.b.me), key=lambda w: w["a"], default=None)

    def bar(self, hidden=""):
        """The timer always in sight: the task that runs, else the one paused less than four hours ago, unless put away."""
        mine = [(t, self._last(t)) for t in self.b.every if t.get("work") and not t.get("closed") and self._last(t)]
        on = next((x for x in mine if not x[1]["b"]), None)
        t, last = on or max(mine, key=lambda x: x[1]["b"], default=(None, None))
        if t is None or not on and (todo.clock() - last["b"] >= 4 * 3600 or hidden == f"{t['key']} {last['b']}"):
            return None
        return {"key": t["key"], "title": t.get("title") or self.w.say("untitled"), "timer": self.timer(t), "stop": last["b"],
                "old": bool(on) and todo.clock() - last["a"] >= LONG}

    def worked(self, day):
        """My seconds of a day."""
        a, z, now = todo.epoch(day), todo.epoch(plus(day, 1)), todo.clock()
        return sum(todo.spent({"work": [{"a": max(a, w["a"]), "b": min(z, w["b"] or now), "by": w["by"]} for w in t["work"]
                                        if w["by"] == self.b.me and w["a"] < z and (w["b"] or now) > a]}, now) for t in self.b.every if t.get("work"))

    def meta(self, t, small=False, day="", dates=True, lists=True, up=None):
        """The line under a title: [{i: icon, t: text, c: tone, col: colour, tip}]."""
        b, w, out = self.b, self.w, []

        def put(text="", icon="", tone="", tip="", color=""):
            out.append({"t": text, "i": icon, "c": tone, "tip": tip, "col": color})
        on, late, l = b.day(t), b.late(t), b.lists.get(t["list"]) or {}
        start, due = t.get("start") or "", t.get("deadline") or ""
        at = b.time(t, on) if on else -1
        if up:
            put(up.get("title") or w.say("untitled"), "subtask", "up")
        if t["key"] in self.failed:
            put(w.say("notSent"), "warning", "late", self.failed[t["key"]])
        elif t.get("clash"):
            put(w.say("changedBoth"), "people", "late")
        if late and dates:
            put(w.day(on), "", "late")
        elif on and on != day and dates and not t.get("closed"):
            put(w.day(on))
        if at >= 0 and not late:
            put(hm(at), "", "time")
        if start and due and start[:10] != due[:10] and not late and not small:
            put(w.say("until", d=w.day(due[:10], True)))
        if t.get("cancelled"):
            put(w.say("stCancelled"))
        elif t.get("closed") and t.get("done_ts") and not small:
            put(w.stamp(t["done_ts"]))
        if t.get("minutes") and not small:
            put(w.dur(t["minutes"]))
        kids = b.kids(t)
        if kids:
            put(w.say("nOfM", n=sum(1 for k in kids if k.get("closed")), m=len(kids)), "done")
        if t.get("work") and not (self.timer(t)["n"]):          # while it runs, the row counts it itself
            put(self.timer(t)["text"], "history", "", w.say("wkSpent"))
        if (t.get("pct") or 0) > 1 and not t.get("closed") and not small:
            put(f"{t['pct']}\u00a0%", "", "time")
        if t.get("rrule"):
            text = w.rule(t["rrule"], start or due)
            put("" if small else text, "repeat", "", text)
        if t.get("reminders") and not t.get("closed"):
            put("", "bell")
        if not small:
            if t.get("notes"):
                put("", "note")
            if t.get("location"):
                put(t["location"], "location")
            if t.get("mail"):
                put(re.sub(r"\s*<[^>]*>$", "", t.get("mail_from") or ""), "mail")
            if t.get("links"):
                put(str(len(t["links"])), "link")
            if t.get("cls", "PUBLIC") != "PUBLIC":
                put("", "lock")
        if lists:
            put(l.get("name", ""), "", "list", "", l.get("color") or INK)
        if not small:
            for g in t.get("tags") or []:
                put("#" + g, "", "tag")
        return out

    def row(self, t, small=False, day="", dates=True, lists=True, tree=False, depth=0, length=False):
        b, p = self.b, t.get("priority") or 0
        edit, kids = b.can_edit(t), b.kids(t)
        up = None if tree or depth or small else b.parent(t)
        return {
            "k": "sub" if depth else "task", "key": t["key"], "title": t.get("title") or self.w.say("untitled"), "color": self.color(t), "list": t["list"],
            "done": self.struck(t), "leaving": t["key"] in self.ui.leaving, "cancelled": bool(t.get("cancelled")), "pct": t.get("pct") or 0,
            "star": 0 < p < 5, "mid": 4 < p < 9, "pinned": bool(t.get("flagged")), "meta": self.meta(t, small, day, dates, lists, up),
            "timer": self.timer(t), "minutes": self.w.dur(t["minutes"]) if length and t.get("minutes") else "", "who": person(t["who"], t.get("who_name")) if t.get("who") else None,
            "edit": edit, "tick": b.can_tick(t), "kids": len(kids), "open": bool(kids) and self.unfolded(t), "depth": depth,
            "closed": bool(t.get("closed")), "tomorrow": edit and not t.get("closed") and b.day(t) != plus(b.today, 1),
            "listName": (b.lists.get(t["list"]) or {}).get("name", "")}

    def card(self, t, **more):
        """A small card: a day of the week, a column of a board."""
        return self.row(t, **{"small": True, "dates": False, "lists": False, "length": True, **more})

    def _below(self, t, depth, seen, day):
        out = []
        for k in self.b.kids(t):
            if k["key"] in seen or t.get("hide_done") and k.get("closed") and k["key"] not in self.ui.leaving:
                continue
            seen.add(k["key"])
            out.append(self.row(k, small=True, lists=False, day=day, depth=depth))
            out += self._below(k, depth + 1, seen, day)
        return out

    def group(self, key, name, tasks, empty=False, foot=None, head=None, **o):
        """A titled card of rows: its heading, its rows with the subtasks unfolded under them, what ends it."""
        if not tasks and not empty:
            return []
        most, out = self.ui.more.get(key, MANY), []
        cut = tasks[:most] if len(tasks) > most + 20 else tasks
        for t in cut:
            out.append(self.row(t, **o))
            if out[-1]["open"]:
                out += self._below(t, 1, {t["key"]}, o.get("day", ""))
        if len(cut) < len(tasks):
            out.append({"k": "more", "key": "more-" + key, "group": key, "title": self.w.say("showMore", n=len(tasks) - len(cut))})
        if foot:
            out.append({**foot, "key": f"{foot['k']}-{key}"})
        for i, r in enumerate(out):
            r.update(g=key, first=i == 0, last=i == len(out) - 1)
        title = [{"k": "head", "key": "head-" + key, "g": key, "title": name, "n": len(tasks), "first": False, "last": False, "late": False, "act": "",
                  "sec": "", **(head or {})}] if name else [{"k": "gap", "key": "gap-" + key, "g": key, "first": False, "last": False}]
        return title + out

    def kept(self, tasks):
        tags = [fold(g) for g in self.ui.tags]
        if not tags and not self.ui.mine:
            return tasks
        return [t for t in tasks if (not self.ui.mine or t.get("who") == self.b.me) and all(any(fold(x) == g for x in t.get("tags") or []) for g in tags)]

    # ---- the left column --------------------------------------------------------------------------------------------------
    def counts(self):
        def make():
            b, end = self.b, plus(self.b.today, 6)
            open_, done = b.of_day(b.today)
            todo_ = [t for t in b.tasks if not t.get("closed")]
            by = {}
            for t in b.every:
                if not t.get("closed"):
                    by[t["list"]] = by.get(t["list"], 0) + 1
            return {"day": len(open_), "dayAll": len(open_) + len(done), "dayDone": len(done), "week": sum(1 for t in todo_ if b.day(t) and b.day(t) <= end),
                    "all": len(todo_), "important": sum(1 for t in todo_ if 0 < (t.get("priority") or 0) < 5), "now": sum(1 for t in todo_ if t.get("status") == "IN-PROCESS"),
                    "done": len(b.tasks) - len(todo_), "mail": sum(1 for t in todo_ if t.get("mail")), "stale": len(b.review()), "by": by}
        return self.b.memo("counts", make)

    def tiles(self):
        order = [t for c in self.b.prefs["tiles"] or [] for t in TILES if COLLECTIONS[t] == c]
        return order + [t for t in TILES if t not in order]

    def list_name(self, l):
        name = l.get("name") or ""
        return self.w.say("kanbanName", n=re.sub(r"^Deck: ", "", name)) if board_of(l["href"]) else name

    def faces(self, l, most=3):
        """Who shares a list: its members, or its owner."""
        if l.get("shared"):
            return [person(l.get("owner_uid") or l.get("owner") or "?", l.get("owner"))]
        return [person(s["id"] if s.get("type") == "user" else f"{s.get('type')}/{s['id']}", s.get("name")) for s in (l.get("shares") or [])[:most]]

    def side(self):
        b, w, ui, c = self.b, self.w, self.ui, self.counts()
        folded = b.prefs["folded"] or []
        todo_ = [t for t in b.tasks if not t.get("closed")]
        people = [(p, sum(1 for t in todo_ if t.get("who") == p["id"])) for p in b.people() if p["id"] != b.me]
        return {
            "tiles": [{"v": v, "name": w.say(TILE[v][0]), "icon": TILE[v][1], "tint": TILE[v][2], "drop": TILE[v][3], "n": c[v], "on": ui.view == v}
                      for v in self.tiles() if self.mode(v) == 1 or ui.view == v or self.mode(v) == 2 and c[v] > 0],
            "ring": {"n": c["dayAll"], "k": c["dayDone"]}, "mail": c["mail"], "stale": c["stale"], "folded": list(folded), "trashed": self.trashed,
            "lists": [{"href": l["href"], "uri": uri_of(l["href"]), "name": self.list_name(l), "color": l.get("color") or INK, "n": c["by"].get(l["href"], 0),
                       "board": bool(board_of(l["href"])), "readonly": bool(l["readonly"]), "mine": b.mine(l), "public": bool(l.get("public")),
                       "faces": self.faces(l), "on": ui.view == "list" and ui.list == l["href"]} for l in b.lists.values()],
            "smart": [{"id": q["id"], "name": q["name"], "color": q.get("color") or "", "n": sum(1 for t in todo_ if b.fits(t, q)),
                       "on": ui.view == "smart" and ui.smart == q["id"]} for q in b.prefs["smart"] or []],
            "people": [{**person(p["id"], p["name"]), "title": w.say("givenToN", n=p["name"]), "n": n, "on": ui.view == "who" and ui.who == p["id"]} for p, n in people if n],
            "tags": [{"tag": g["tag"], "on": ui.view == "tag" and fold(ui.tag) == fold(g["tag"])} for g in b.tags() if g["n"]][:14]}

    # ---- a day ----------------------------------------------------------------------------------------------------------------
    def rule(self, day):
        b, now = self.b, self.b.now_minute() if day == self.b.today else -1
        lo, hi = b.span(day)
        hours, events = (hi - lo) // 60, b.events_of(day)
        step = 3 if hours > 14 else 2
        ticks = [{"m": m, "t": hm(m) if (m - lo) // 60 % step == 0 and m < hi and abs(m - now) > 42 else ""} for m in range(lo, hi + 1, 60)]
        shown, ends = [dict(e) for e in events or [] if not e["day"] and e["b"] > lo and e["a"] < hi], []
        for e in shown:                          # appointments at the same time share the height
            lane = next((i for i, end in enumerate(ends) if end <= e["a"]), len(ends))
            ends[lane:lane + 1] = [e["b"]]
            e["lane"] = lane
        for e in shown:
            e["lanes"] = 1 + max(x["lane"] for x in shown if x["a"] < e["b"] and x["b"] > e["a"])
            e["title"] = e["title"] or self.w.say("busy")
            e["clock"], e["tip"] = hm(e["a"]), f"{e['title']}, {hm(e['a'])}-{hm(e['b'])}" + (f", {e['place']}" if e.get("place") else "")
            e["a"], e["b"] = max(lo, e["a"]), min(hi, e["b"])
        plan = self.ui.plan if self.ui.plan and self.ui.plan["day"] == day else None
        moved = {p["key"] for p in plan["at"]} if plan else set()
        open_, done = b.of_day(day)
        blocks = [{"key": t["key"], "m": b.time(t, day), "n": max(b.minutes(t), todo.spent_minutes(t)) if t.get("work") else b.minutes(t), "title": t.get("title") or "", "color": self.color(t), "done": bool(t.get("closed")),
                   "edit": b.can_edit(t), "ghost": False, "tip": f"{t.get('title')}, {hm(b.time(t, day))}, {self.w.dur(b.minutes(t))}"}
                  for t in done + open_ if b.time(t, day) >= 0 and t["key"] not in moved]
        blocks += [{"key": p["key"], "m": p["m"], "n": p["n"], "title": b.by_key[p["key"]].get("title") or "", "color": self.color(b.by_key[p["key"]]), "done": False,
                    "edit": True, "ghost": True, "tip": f"{b.by_key[p['key']].get('title')}, {hm(p['m'])}"} for p in (plan["at"] if plan else []) if p["key"] in b.by_key]
        return {"day": day, "lo": lo, "hi": hi, "now": now, "past": day < b.today, "ticks": ticks, "whole": [e["title"] for e in events or [] if e["day"]][:4],
                "events": shown, "blocks": blocks}

    def day_page(self, ready):
        b, w, ui, day = self.b, self.w, self.ui, self.ui.day
        now, (open_, done) = day == b.today, b.of_day(day)
        rows = b.tops(open_ + [t for t in done if t["key"] in ui.leaving])
        late = b.sort([t for t in rows if b.late(t)], "default") if now else []
        rest = [t for t in rows if t not in late]
        n, k, load = len(open_) + len(done), len(done), sum(b.minutes(t) for t in open_)
        free = round(b.free(day) / 5) * 5 if b.events_of(day) is not None else 0
        by, one, out = b.sort_of("day"), {"day": day}, []
        out += self.group("late", w.say("late"), late, head={"late": True, "act": "lateToday" if any(b.can_edit(t) for t in late) else ""})
        out += self.group("any", w.say("duringDay"), b.sort([t for t in rest if b.time(t, day) < 0], *by), **one)
        for name, a, z in MOMENTS:
            out += self.group(name, w.say(name), sorted((t for t in rest if a <= b.time(t, day) < z), key=lambda t: b.time(t, day)), **one)
        empty = None
        if ready and not b.tasks:
            empty = {"kind": "hello", "title": w.say("helloTitle"), "text": w.say("helloText"), "ring": [6, 0]}
        elif ready and not rows:
            after = b.sort(b.of_day(plus(day, 1))[0], "default")[:1]
            text = w.count("allDoneText", n) if n else w.say("freeDayText")
            if after:
                text += " " + w.say("firstOfNext", t=after[0].get("title") or "", d=w.day(plus(day, 1), True))
            empty = {"kind": "done", "title": w.say("allDone" if n else "freeDay"), "text": text, "ring": [n or 1, n], "go": plus(day, 1),
                     "button": w.say("seeTomorrow" if now else "dayAfter")}
        if k:
            out += self._done("day", w.say("doneToday" if now else "doneThatDay", n=k), b.sort([t for t in done if t["key"] not in ui.leaving], "completed"), False, **one)
        plan = ui.plan if ui.plan and ui.plan["day"] == day else None
        return {"kind": "day", "day": day, "now": now, "title": cap(w.date(day, weekday=True)), "ring": {"n": n, "k": k, "text": f"{k}/{n}"},
                "load": w.dur(load) if load else "", "worked": w.dur(round(self.worked(day) / 60)) if self.worked(day) >= 60 else "", "nothing": w.say("nothingToday" if now else "nothingThatDay"),
                "free": w.dur(free) if day >= b.today and free > 0 else "", "until": w.say("byHour", h=f"{b.prefs['to']}:00"),
                "canPlan": day >= b.today and not plan, "planText": w.say("planDay" if now else "planThatDay"),
                "rule": self.rule(day) if b.prefs["rule"] is not False else None,
                "plan": {"say": plan["say"], "busy": bool(plan.get("busy")), "note": plan.get("note", ""), "some": bool(plan["at"] or plan["later"])} if plan else None,
                "before": plus(day, -1), "after": plus(day, 1), "empty": empty, "capture": True}, out

    def _done(self, key, title, tasks, clear, **o):
        """The done ones, folded under their own line."""
        opened = key in self.ui.done_open
        head = [{"k": "done", "key": "done-" + key, "g": key, "title": title, "open": opened, "clear": clear and opened, "first": False, "last": False}]
        return head + (self.group("d-" + key, "", tasks, **o)[1:] if opened else [])

    # ---- a week --------------------------------------------------------------------------------------------------------------------
    def shown_on(self, day):
        b = self.b
        return b.tops([t for t in b.tasks if self.visible(t) and (b.on_day(t, day) if day == b.today else b.day(t) == day)])

    def week_page(self):
        b, w, ui = self.b, self.w, self.ui
        days, by, even = [plus(ui.day, i) for i in range(7)], b.sort_of("week"), ui.even
        moves = even["moves"] if even else []
        cols = []
        for d in days:
            load, events = b.load(d), b.event_minutes(d)
            tasks = b.sort(self.shown_on(d), *by)
            tasks.sort(key=lambda t: (not b.late(t), b.time(t, d) if b.time(t, d) >= 0 else 1500))
            cols.append({"day": d, "n": int(d[8:]), "name": w.weekday(d, True), "today": d == b.today, "past": d < b.today, "weekend": weekend(d),
                         "load": min(1, load / SCALE), "busy": max(0, min(1 - load / SCALE, events / SCALE)), "full": load > b.room(d),
                         "text": w.dur(load) if load else w.say("free"), "events": [{"t": e["title"] or w.say("busy"), "clock": "" if e["day"] else hm(e["a"]), "color": e["color"]}
                                                                                   for e in b.events_of(d) or []],
                         "tasks": [self.card(t, day=d, dates=d == b.today) for t in tasks],
                         "ghosts": [{"key": k, "title": b.by_key[k].get("title") or "", "from": w.say("fromDay", d=w.day(b.day(b.by_key[k]), True))}
                                    for k, to in moves if to == d and k in b.by_key], "add": w.say("addOn", d=w.day(d, True))})
        undated = b.sort(b.tops([t for t in b.tasks if self.visible(t) and not b.day(t) and not b.parent(t)]), *by)
        most = ui.more.get("undated", 40)
        a, z = days[0], days[-1]
        first = str(int(a[8:])) + ("." if w.lang == "de" else "") if a[:7] == z[:7] else w.date(a)
        title = f"{w.month(int(a[5:7]))} {int(a[8:])}\u2013{int(z[8:])}" if w.lang == "en" and a[:7] == z[:7] else f"{first}\u2013{w.date(z)}" if a[:7] == z[:7] else f"{first} \u2013 {w.date(z)}"
        return {"kind": "week", "day": ui.day, "title": cap(title), "now": ui.day == b.today, "days": cols, "over": any(b.load(d) > b.room(d) for d in days),
                "moving": [k for k, _ in moves], "even": {"say": even.get("say", ""), "busy": bool(even.get("busy")), "some": bool(moves)} if even else None,
                "undated": [self.card(t) for t in undated[:most]], "undatedAll": len(undated), "more": max(0, len(undated) - most),
                "before": plus(ui.day, -7), "after": plus(ui.day, 7), "canEven": any(d >= b.today for d in days)}

    # ---- a list ----------------------------------------------------------------------------------------------------------------------
    def list_page(self, ready):
        b, w, ui, l = self.b, self.w, self.ui, self.b.lists.get(self.ui.list)
        if l is None:
            return {"kind": "gone" if ready else "wait", "title": w.say("listGone"), "text": w.say("listGoneText")}, []
        href, uri, write, board = l["href"], uri_of(l["href"]), not l["readonly"], board_of(l["href"])
        mine = [t for t in b.every if t["list"] == href]
        top = [t for t in mine if not b.parent(t)]
        shown, closed = self.kept([t for t in top if self.visible(t)]), sum(1 for t in mine if t.get("closed"))
        by, secs = b.sort_of("l:" + uri), b.sections(href)
        mode = (b.prefs["modes"] or {}).get(uri) or "list"
        load = sum(t.get("minutes") or 0 for t in mine if not t.get("closed"))
        owner, spent = l.get("owner") or l.get("owner_uid") or "", sum(todo.spent(t) for t in mine if t.get("work"))
        sub = w.count("nTodo", len(mine) - closed) + (f", {w.dur(load)}" if load else "") + \
            (", " + w.say("wkListSpent", d=w.dur(max(1, round(spent / 60)))) if spent else "") + \
            (". " + w.say("fromKanban") if board else "" if b.mine(l) else ". " + w.say("sharedBy", n=owner))
        page = {"kind": "list", "mode": mode, "href": href, "title": self.list_name(l) if not board else re.sub(r"^Deck: ", "", l["name"]), "color": l.get("color") or INK,
                "sub": sub, "ring": {"n": len(mine), "k": closed}, "board": bool(board), "write": write, "mine": b.mine(l), "faces": self.faces(l, 4), "sections": secs,
                "readonly": "" if write or board else w.say("listReadonly") if b.mine(l) else w.say("readOnlyList", n=owner), "owner": owner, "filter": self.filter(),
                "capture": write and mode == "list"}

        def inside(s):
            return b.sort([t for t in shown if (t.get("section") if t.get("section") in secs else "") == s], *by)
        done = b.sort(self.kept([t for t in top if t.get("closed") and t["key"] not in ui.leaving]), *by)
        rows = []
        if mode == "board":
            def column(key, name, tasks, drop, add, sec=""):
                most = ui.more.get("c" + key, 100)
                return {"key": key, "name": name, "n": len(tasks), "tasks": [self.card(t, dates=True) for t in tasks[:most]], "more": max(0, len(tasks) - most),
                        "drop": drop, "add": add and write, "sec": sec, "menu": bool(sec) and write}
            last = b.sort(self.kept([t for t in top if t.get("closed") and t["key"] not in ui.leaving]), "completed")[:60]
            if secs:
                first = inside("")
                cols = [] if board and not first else [column("0", w.say("stTodo"), first, "sec:", True)]
                cols += [column(str(i + 1), s, inside(s), "sec:" + s, True, s) for i, s in enumerate(secs)] + [column("d", w.say("stDone"), last, "state:COMPLETED", False)]
            else:
                cols = [column(f"s{i}", w.say(text), last if status == "COMPLETED" else b.sort([t for t in shown if t.get("status") == status], *by), "state:" + status, i < 2)
                        for i, (status, text) in enumerate(STATES)]
            page.update(columns=cols)
        elif mode == "timeline":
            page.update(self.timeline(l, mine))
        else:
            for i, s in enumerate(["", *secs]):
                tasks = inside(s)
                if s and board and not tasks:
                    continue
                foot = {"k": "add", "title": w.say("addTask"), "sec": s} if write and (s or secs) else {"k": "none", "title": w.say("listEmpty" if write else "nothingHere")} if not tasks else None
                rows += self.group(f"{uri}-{i}", s, tasks, empty=bool(s) or not secs or bool(tasks), foot=foot, head={"sec": s, "act": "section" if write else ""}, lists=False, tree=True)
            if done:
                rows += self._done("l-" + uri, w.say("doneN", n=len(done)), done, write, lists=False, tree=True)
        return page, rows

    def filter(self):
        return {"tags": list(self.ui.tags), "mine": self.ui.mine}

    def timeline(self, l, tasks):
        b, w = self.b, self.w
        start = self.ui.timeline or monday(b.today)
        days = [plus(start, i) for i in range(WEEKS * 7)]
        end, rows, shown = days[-1], [], self.kept([t for t in tasks if self.visible(t)])
        for t in shown:
            a, z = (t.get("start") or t.get("deadline") or "")[:10], (t.get("deadline") or t.get("start") or "")[:10]
            a = min(a, z)
            if a and z >= start and a <= end:
                rows.append((a, z, t))
        rows.sort(key=lambda x: x[:2])
        return {"start": start, "month": cap(w.month(int(start[5:7]))) + " " + start[:4],
                "days": [{"n": int(d[8:]), "l": w.weekday(d)[:1].upper(), "today": d == b.today, "off": weekend(d)} for d in days],
                "bars": [{**self.row(t, small=True, lists=False, dates=False), "a": max(0, gap(start, a)), "z": min(len(days) - 1, gap(start, z)), "cutL": a < start, "cutR": z > end,
                          "tip": w.day(a) if a == z else f"{w.day(a)} \u2192 {w.day(z, True)}"} for a, z, t in rows],
                "undated": [self.card(t) for t in shown if not t.get("start") and not t.get("deadline") and not b.parent(t)][:60]}

    # ---- the views across the lists ------------------------------------------------------------------------------------------------------
    def flat_page(self, ready):
        b, w, ui, v = self.b, self.w, self.ui, self.ui.view
        rule = next((q for q in b.prefs["smart"] or [] if q["id"] == ui.smart), None) if v == "smart" else None
        title, empty, icon = FLAT.get(v, FLAT["all"])
        what = {"smart": ui.smart, "tag": ui.tag, "who": ui.who}.get(v, "")
        found = b.view(v + (":" + what if what else ""))
        if v != "done":                          # the ones just ticked stay a moment where they were
            left = [t for t in b.tasks if t["key"] in ui.leaving and t.get("closed")]
            found = found + left
        found = b.tops(self.kept(found))
        key = "s:" + ui.smart if v == "smart" else v
        by, desc = b.sort_of(key)
        own = key in (b.prefs["sorts"] or {})
        tasks = b.sort(found, "completed" if v == "done" and not own else by, desc)
        most = ui.more.get("flat", 400)
        cut, rows = tasks[:most], []
        if v == "done":
            days = {}
            for t in cut:
                days.setdefault(b.done_day(t), []).append(t)
            for d in sorted(days, reverse=True):
                rows += self.group(d or "x", w.day(d) if d else w.say("doneNoDate"), days[d])
        elif own and by not in ("default", "manual"):
            rows = self.group("flat", "", cut)
        else:
            for l in b.lists.values():
                rows += self.group(uri_of(l["href"]), self.list_name(l), [t for t in cut if t["list"] == l["href"]], lists=False)
        if len(tasks) > most:
            rows.append({"k": "more", "key": "more-flat", "group": "flat", "title": w.say("showMore", n=len(tasks) - most), "g": "flat", "first": True, "last": True})
        name = {"tag": "#" + ui.tag, "smart": rule["name"] if rule else w.say("listGone"),
                "who": w.say("givenToMe") if ui.who == b.me else w.say("givenToN", n=next((p["name"] for p in b.people() if p["id"] == ui.who), ui.who))}.get(v) or w.say(title)
        sub = w.count("nTasksDone" if v == "done" else "nTasks", len(found)) + (". " + w.say("mailLead") if v == "mail" else "")
        none = None if found or not ready else {"kind": "none", "icon": icon, "title": w.say(empty), "text": w.say(empty + "Sub") if empty + "Sub" in WORDS else ""}
        return {"kind": "flat", "title": name, "sub": sub, "empty": none, "filter": self.filter(), "capture": v not in ("done", "mail") and (v != "smart" or bool(rule)),
                "smart": ui.smart if rule else "", "tidy": v == "all" and any(not b.day(t) for t in found), "color": (rule or {}).get("color") or ""}, rows

    def page(self, ready=True):
        """(the page, its rows)."""
        v = self.ui.view
        if v == "day":
            return self.day_page(ready)
        if v == "week":
            return self.week_page(), []
        if v == "list":
            return self.list_page(ready)
        if v in ("review", "trash", "settings"):
            return {"kind": v, "title": self.w.say(v)}, []
        return self.flat_page(ready)

