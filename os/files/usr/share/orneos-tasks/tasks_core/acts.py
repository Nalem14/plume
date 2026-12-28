"""What one does to tasks, wherever they show: tick, another day, a list, a priority, someone, a drop, the order by hand, several
at once, and the menus that offer it. A part of Library (library.py): every change goes through _does, which keeps « Annuler ».

⚠️ The same as nextcloud/apps/orneos_tasks/js/{tasks-rows,tasks-store,tasks-drag}.js, words and rules.
"""
import json

from PySide6.QtCore import QTimer

from tasks_core import todo
from tasks_core.book import board_of, clock_of, fold, hm, monday, plus, uri_of
from tasks_core.pages import INK, person
from tasks_core.words import level

LINGER_MS = 680              # a task just ticked stays that long, struck through; ticked again meanwhile, nothing happened
SEP = {"sep": True}
PRIORITIES = ((1, "prioHigh"), (5, "prioMid"), (9, "prioLow"), (0, "prioNone"))
STATES = (("NEEDS-ACTION", "circle", "stTodo"), ("IN-PROCESS", "play", "stNow"), ("COMPLETED", "done", "stDone"), ("CANCELLED", "close", "stCancelled"))


class Acts:
    # ---- which tasks ---------------------------------------------------------------------------------------------------------
    def _some(self, keys):
        """The tasks of a key or of several, those still there."""
        keys = [keys] if isinstance(keys, str) else keys or []
        return [self.book.by_key[k] for k in keys if k in self.book.by_key]

    def _editable(self, keys):
        """The ones that can be changed; when none can, it is said."""
        some = self._some(keys)
        mine = [t for t in some if self.book.can_edit(t)]
        if some and not mine:
            self._readonly(some[0])
        return mine

    def _readonly(self, t):
        self.said.emit(self.w.say("cardReadonly" if self.book.card(t) else "listReadonly"), "", "")

    def _tell(self, key, **values):
        self.said.emit(self.w.say(key, **values), "", "")

    def _with_below(self, tasks):
        """The tasks and everything under them, each once."""
        out = {}
        for t in tasks:
            for x in (t, *self.book.below(t)):
                out.setdefault(x["key"], x)
        return list(out.values())

    def _set(self, tasks, fields, said=""):
        """Fields put on tasks; fields can be worked out for each."""
        return self._does(lambda: [self._store.edit(t["key"], fields(t) if callable(fields) else fields) for t in tasks], said) if tasks else 0

    def do_set(self, keys, fields, said=""):
        self._set(self._editable(keys), fields, said)

    # ---- done, or not any more -------------------------------------------------------------------------------------------------------
    def do_tick(self, key, now=False):
        t = self.book.by_key.get(key) or self.tasks_now().get(key)
        if t is None:
            return
        if not self.book.can_tick(t):
            self._readonly(t)
            return
        if key in self._ticks:                       # ticked again at once: nothing happened
            self._ticks.pop(key).stop()
            self.ui.leaving.pop(key, None)
            self._draw()
            return
        if t.get("closed"):
            if self.book.card(t):
                self._card_tick(t, False)
            else:
                self._does(lambda: self._untick(t), self.w.say("reopened"))
            return
        self._ring()
        if now:
            self._complete([key])
            return
        self.ui.leaving[key] = 1
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._ticked(key))
        self._ticks[key] = timer
        timer.start(LINGER_MS)
        self._draw()

    def _ticked(self, key):
        timer = self._ticks.pop(key, None)
        if timer:
            timer.deleteLater()
        self.ui.leaving.pop(key, None)
        self._complete([key])

    def _ring(self, long=False):
        if self.prefs["sound"]:
            self.chime.emit(long)

    def _untick(self, t):
        for p in self.book.above(t):
            if p.get("closed"):
                self._store.edit(p["key"], {"status": "NEEDS-ACTION"})
        self._store.edit(t["key"], {"status": "NEEDS-ACTION"})

    def _tick(self, t):
        """→ the next date of a repeating task, or "" """
        store, real, below = self._store, bool(self.prefs["realDates"]), self.book.below(t)
        if store.complete(t["key"], True, real):                 # it moved on to its next date, its steps open again
            for k in below:
                if k.get("closed"):
                    store.edit(k["key"], {"status": "NEEDS-ACTION"})
            now = store.task(t["key"]) or {}
            return (now.get("start") or now.get("deadline") or "")[:10]
        for k in below:
            if not k.get("closed"):
                store.edit(k["key"], {"status": "COMPLETED", "real": real})
        return ""

    def _complete(self, keys, quiet=False):
        """Done, one or several. A card of the Kanban goes through it, with its rights and its « done » column."""
        if self._store is None:
            return
        open_ = [t for t in (self.book.by_key.get(k) or self.tasks_now().get(k) for k in keys) if t and not t.get("closed") and self.book.can_tick(t)]
        cards, tasks = [t for t in open_ if self.book.card(t)], [t for t in open_ if not self.book.card(t)]
        timed = [t for t in tasks if todo.running(t, self.me)]
        seconds, after = todo.spent(tasks[0]) if tasks and tasks[0].get("work") else 0, []

        def said():
            if len(open_) > 1:
                return self.w.count("nDone", len(open_))
            if after:
                return self.w.say("doneNext", d=self.w.day(after[0], True))
            return self.w.say("wkDone", d=self.w.dur(max(1, round(seconds / 60)))) if seconds else self.w.say("doneOne")
        if tasks:
            self._does(lambda: after.extend(d for d in [self._tick(t) for t in tasks] if d), "" if quiet else said)
        for t in cards:
            self._card_tick(t, True)
        if cards and not tasks and not quiet:
            self._tell("doneOne") if len(cards) == 1 else self.said.emit(self.w.count("nDone", len(cards)), "", "")
        if not quiet:
            next((True for t in timed if self._check_long(t["key"])), None)

    def _card_tick(self, t, on):
        _, card = self.book.card(t)
        store, key = self._store, t["key"]
        store.set_local(key, on)
        self._reload()

        def got(answer):
            if store is not self._store:
                return
            status, _ = answer
            if status == 200:
                store.look_again(t["list"])
                self.refresh()
                return
            store.set_local(key, not on)
            self._reload()
            self._tell("cardRefused" if status else "errOffline")
        self.later(lambda _c: self.call("PUT", f"/index.php/apps/kanban/api/cards/{card}/done", {"done": bool(on)}), got)

    def do_doneMany(self, keys):
        self._ring()
        self._unpick()
        self._complete(keys if isinstance(keys, list) else [keys])

    # ---- dates ----------------------------------------------------------------------------------------------------------------------------
    def _to_day(self, tasks, day):
        for t in tasks:
            self._store.edit(t["key"], self.book.fields_for_day(t, day))

    def _day_said(self, tasks, day):
        return self.w.say("dateGone") if not day else self.w.say("nPlanned", n=len(tasks), d=self.w.day(day, True)) \
            if len(tasks) > 1 else self.w.say("plannedFor", d=self.w.day(day, True))

    def do_day(self, keys, day):
        tasks = self._editable(keys)
        if tasks:
            self._does(lambda: self._to_day(tasks, day), self._day_said(tasks, day))

    def do_tomorrow(self, key):
        self.do_day(key, plus(self.w.today, 1))

    def do_date(self, keys, day, time=""):
        """The day and the time chosen in the calendar ("": no date any more)."""
        tasks = self._editable(keys)
        if not tasks:
            return
        first = self.book.day(tasks[0])
        if not time and (not first or self.book.time(tasks[0], first) < 0):
            self.do_day(keys, day)
            return

        def write():
            for t in tasks:
                f = self.book.fields_for_day(t, day)
                self._store.edit(t["key"], f)
                if not day:
                    continue
                now = self._store.task(t["key"]) or t
                due = (now.get("deadline") or "")[:10] == day
                f = {"due" if due else "start": day + ("T" + time if time else "")}
                if due and time and not t.get("reminders") and self.prefs["autoRemind"]:
                    f["alarms"] = [{"rel": "END", "min": 0}]
                self._store.edit(t["key"], f)
        self._does(write, self.w.say("plannedFor", d=self.w.moment(day + ("T" + time if time else ""), True)) if day else self.w.say("dateGone"))

    def do_place(self, key, day, minute, minutes=0):
        t = next(iter(self._editable(key)), None)
        if t:
            minutes = minutes if minutes and minutes != self.book.minutes(t) else 0
            self._does(lambda: self._store.edit(key, self.book.fields_to_place(t, day, minute, minutes)), self.w.say("placedAt", t=hm(minute)))

    def from_agenda(self, action, value):
        """An order of the Agenda: place [{uid, day, minute, minutes}] on its grid ({mark, items}), tick one, or take back a mark"""
        if action == "back":
            self.undo(self._agenda_marks.pop(value, 0))
            return
        if self._store is None:
            return
        if action == "tick":
            key = self._store.by_uid(value)
            if key and self._editable(key):
                self.do_tick(key)
            return
        try:
            order = json.loads(value)
            items = [(self._store.by_uid(str(x["uid"])), str(x["day"]), int(x["minute"]), int(x.get("minutes") or 0)) for x in order["items"]]
        except (ValueError, KeyError, TypeError):
            return

        def write():
            for key, day, minute, minutes in items:
                t = self._store.task(key) if key else None
                if t and self.book.can_edit(t):
                    if minute == -2:                     # out of the agenda: no hour any more
                        self._store.edit(key, self.book.fields_to_unplace(t))
                    elif minute < 0:                     # some time that day
                        self._store.edit(key, self.book.fields_for_day(t, day))
                    else:
                        self._store.edit(key, self.book.fields_to_place(t, day, minute, minutes if minutes != self.book.minutes(t) else 0))
        self._agenda_marks[str(order.get("mark") or "")] = self._does(write)

    def do_unplace(self, key):
        t = next(iter(self._editable(key)), None)
        if t:
            self._set([t], self.book.fields_to_unplace(t), self.w.say("unplaced"))

    def do_length(self, key, minutes):
        """The edge of a block of the rule."""
        plan = self.ui.plan
        ghost = next((p for p in plan["at"] if p["key"] == key), None) if plan else None
        if ghost:
            ghost["n"], plan["touched"] = int(minutes), True
            self._draw()
        else:
            self._set(self._editable(key), {"minutes": int(minutes)}, self.w.say("lasts", d=self.w.dur(minutes)))

    def do_bar(self, key, side, days):
        """A bar of the timeline: the whole of it (m), its start (l) or its end (r), moved by days."""
        t = next(iter(self._editable(key)), None)
        if not t or not days:
            return
        start, due = t.get("start") or "", t.get("deadline") or ""
        a, z = start or due, due or start
        a = a if side == "r" else plus(a, days) + a[10:]
        z = z if side == "l" else plus(z, days) + z[10:]
        if a[:10] > z[:10]:
            a, z = (z, z) if side == "l" else (a, a)
        f = {**({"start": a} if start else {}), **({"due": z} if due else {})} if side == "m" else {"start": a, "due": z}
        self._set([t], f, self.w.say("fromTo", a=self.w.day(a[:10], True), b=self.w.day(z[:10], True)))

    # ---- what else a task holds ------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def starred(t):
        return 0 < (t.get("priority") or 0) < 5

    def do_star(self, keys):
        some = self._some(keys)
        on = bool(some) and all(self.starred(t) for t in some)
        self._set(self._editable(keys), {"priority": 0 if on else 1})

    def do_pin(self, key):
        t = next(iter(self._editable(key)), None)
        if t:
            self._set([t], {"flagged": not t.get("flagged")})

    def do_priority(self, keys, priority):
        self._set(self._editable(keys), {"priority": int(priority)})

    def do_state(self, key, status):
        t = self.book.by_key.get(key)
        if t is None:
            return
        if status == "COMPLETED":
            if not t.get("done"):
                self.do_tick(key, True)
        else:
            self._set(self._editable(key), {"status": status}, self.w.say("stCancelled") if status == "CANCELLED" else "")

    def do_give(self, keys, uid, name=""):
        self._set(self._editable(keys), {"who": uid, "who_name": name}, self.w.say("givenTo", n=name) if uid and uid != self.me else "")

    def do_tag(self, keys, tag):
        """On all of them, or off when all have it."""
        tasks, tag = self._editable(keys), str(tag).strip().lstrip("#").replace(",", "")
        if not tasks or not tag:
            return

        def has(t):
            return any(fold(g) == fold(tag) for g in t.get("tags") or [])
        on = all(has(t) for t in tasks)
        self._set(tasks, lambda t: {"tags": [g for g in t["tags"] if fold(g) != fold(tag)] if on else t["tags"] if has(t) else [*t["tags"], tag]})

    def do_section(self, keys, name):
        self._set(self._editable(keys), {"section": name}, self.w.say("inSection", s=name) if name else "")

    def do_unfold(self, key):
        t = self.book.by_key.get(key)
        if not t:
            return
        on = not self.pages.unfolded(t)
        self.ui.open[key] = on
        if self.ui.view == "list" and self.book.can_edit(t):
            self._store.edit(key, {"hide_subtasks": not on})       # kept with the task: a state of the list, nothing to take back
            self._changed_here(1500)
        else:
            self._draw()

    def do_remove(self, keys):
        """Deleted with what is under them: the cloud is told a few seconds later, « Annuler » costs nothing."""
        tasks = self._editable(keys)
        if not tasks:
            return
        every = [t["key"] for t in self._with_below(tasks)]
        if self._sel in every:
            self.close()
        self._unpick()
        self._hold(every)
        self._does(lambda: self._store.delete(*every), self.w.count("nDeleted", len(every)))

    def do_moveTo(self, keys, href):
        l = self.book.lists.get(href) or self.book.list_of(href)
        tasks = [t for t in self._editable(keys) if l and t["list"] != l["href"]]
        if not tasks:
            return
        self._does(lambda: self._move(tasks, l), self.w.say("movedTo", l=l["name"]))

    def _move(self, tasks, l):
        every, secs, members = self._with_below(tasks), self.book.sections(l["href"]), {m["id"] for m in self.book.members(l)}
        keys = {t["key"] for t in every}
        for t in every:
            if t["list"] == l["href"]:
                continue
            top, f = self.book.parent(t), {}
            if top and top["key"] not in keys:
                f["parent"] = ""
            if t.get("section") and t["section"] not in secs:
                f["section"] = ""
            if t.get("who") and t["who"] not in members:
                f["who"] = ""
            if f:
                self._store.edit(t["key"], f)
            self._store.move(t["key"], l["href"])

    def do_duplicate(self, key):
        t = next(iter(self._editable(key)), None)
        if not t:
            return
        made = {}

        def copy():
            for i, x in enumerate([t, *self.book.below(t)]):
                parent = self.book.parent(x)
                up = self._store.task(made[parent["key"]])["uid"] if parent and parent["key"] in made else x.get("parent") or ""
                made[x["key"]] = self._store.add(t["list"], {"status": "NEEDS-ACTION", "work": [], "parent": up, **({"sort": i} if i else {})}, ics=self._store.task(x["key"])["ics"])
        self._does(copy, self.w.say("duplicated"))

    def do_copyLink(self, key):
        t = self.book.by_key.get(key)
        if t:
            self._copy(self.web("t/" + t["uid"]), self.w.say("linkCopied"))

    # ---- by hand: the order, a drop ------------------------------------------------------------------------------------------------------------------
    def sort_key(self):
        ui = self.ui
        return "l:" + uri_of(ui.list) if ui.view == "list" else "s:" + ui.smart if ui.view == "smart" else ui.view

    def _siblings(self, t):
        up = self.book.parent(t)
        if up:
            return self.book.kids(up)
        return [x for x in self.book.tasks if not x.get("closed") and not self.book.parent(x) and (self.ui.view != "list" or x["list"] == t["list"])]

    def _reorder(self, t, before, siblings, ranks):
        """Between two others. ranks: where each one is now (several can move in one change)."""
        def rank(x):
            return ranks.get(x["key"], self.book.rank(x))

        def put(x, n):
            ranks[x["key"]] = n
            if self.book.can_edit(x):
                self._store.edit(x["key"], {"sort": n})
        row = sorted((x for x in siblings if x is not t), key=lambda x: (rank(x), *self.book.manual(x)[1:]))
        at = row.index(before) if before in row else len(row)
        row.insert(at, t)
        lo = rank(row[at - 1]) if at else None
        hi = rank(row[at + 1]) if at + 1 < len(row) else None
        if lo is not None and hi is not None and hi - lo > 1:
            put(t, int((lo + hi) // 2))
        elif lo is not None and hi is None:
            put(t, int(lo) + 1)
        elif lo is None and hi is not None and hi > 0:
            put(t, int(hi) - 1)
        else:
            n = int(lo) if lo is not None else -1
            for x in row[at:]:
                if x is not t and rank(x) > n:
                    break
                n += 1
                put(x, n)

    def _ordered(self, tasks, order):
        """The tasks put before or after another one, as dropped."""
        other = self.book.by_key.get((order or {}).get("key") or "")
        if other is None:
            return
        row, ranks = [x for x in self.book.sort(self._siblings(other), "manual") if x not in tasks], {}
        if other not in row:
            return
        j = row.index(other) + (1 if order.get("after") else 0)
        before = row[j] if j < len(row) else None
        for t in tasks:
            self._reorder(t, before, [*row, *tasks], ranks)

    def do_nudge(self, key, step):
        """Alt and an arrow: one place up or down among its neighbours."""
        t = next(iter(self._editable(key)), None)
        if not t:
            return
        view = self.sort_key()
        if self.book.sort_of(view)[0] != "manual":
            self._sort(view, "manual", False)
        row = [x for x in self.book.sort(self._siblings(t), "manual") if x.get("section") == t.get("section")]
        i = row.index(t) if t in row else -1
        j = i + step
        if 0 <= i and 0 <= j < len(row):
            before = row[j] if step < 0 else row[j + 1] if j + 1 < len(row) else None
            self._does(lambda: self._reorder(t, before, row, {}))

    def do_drop(self, keys, target, order=None, minutes=0):
        """Tasks let go on something. target: « day:2026-12-24 » (« day: », no date), « rule:<day>:<minute> », « list:<href> »,
        « sec:<name> », « state:<status> », « star », « tag:<name> », « into:<key> »; order: {key, after}: beside which one."""
        kind, _, what = str(target).partition(":")
        plan = self.ui.plan
        ghost = next((p for p in plan["at"] if p["key"] in keys), None) if plan and len(keys) == 1 else None
        if ghost:                                    # a task the plan proposes: only the plan changes
            plan["touched"] = True
            if kind == "rule":
                ghost["m"] = int(what.rpartition(":")[2])
            else:
                plan["at"] = [p for p in plan["at"] if p is not ghost]
                if kind == "day" and what:
                    self.do_day(ghost["key"], what)
            self._draw()
            return
        tasks = self._editable(keys)
        if not tasks:
            return
        if kind == "rule":
            day, _, minute = what.rpartition(":")
            self.do_place(tasks[0]["key"], day, int(minute), minutes)
        elif kind == "day":
            go = [t for t in tasks if self.book.day(t) != what]
            if go:
                self._does(lambda: (self._to_day(go, what), self._ordered(tasks, order)), self._day_said(go, what))
            elif order:
                self._does(lambda: self._ordered(tasks, order))
        elif kind == "list":
            self.do_moveTo([t["key"] for t in tasks], what)
        elif kind == "sec":
            def write():
                for t in tasks:
                    f = {**({"section": what} if t.get("section") != what else {}), **({"status": "NEEDS-ACTION"} if t.get("closed") else {}),
                         **({"parent": ""} if self.book.parent(t) else {})}
                    if f:
                        self._store.edit(t["key"], f)
                self._ordered(tasks, order)
            self._does(write, self.w.say("inSection", s=what) if what and any(t.get("section") != what for t in tasks) else "")
        elif kind == "state":
            if what == "COMPLETED":
                self._ring()
                self._complete([t["key"] for t in tasks])
            else:
                self._does(lambda: ([self._store.edit(t["key"], {"status": what}) for t in tasks if t.get("status") != what], self._ordered(tasks, order)))
        elif kind == "star":
            self._set(tasks, {"priority": 1}, self.w.say("nowImportant"))
        elif kind == "tag":
            self._set(tasks, lambda t: {"tags": [*t["tags"], what]}, self.w.say("tagged", t=what))
        elif kind == "into":
            up = self.book.by_key.get(what)
            under = [t for t in tasks if up and t is not up and t not in self.book.above(up) and t["list"] == up["list"]]
            if under and self.book.can_edit(up):
                self.ui.open[what] = True
                self._set(under, {"parent": up["uid"]}, self.w.say("nowSubOf", t=up.get("title") or ""))
        elif order:
            self._does(lambda: self._ordered(tasks, order))

    # ---- menus -------------------------------------------------------------------------------------------------------------------------------------------
    def menu_when(self, keys):
        w, now, some = self.w, self.w.today, self._some(keys)
        one, sat, next_ = self.book.day(some[0]) if len(some) == 1 else None, plus(monday(now), 5), plus(monday(now), 7)

        def go(icon, label, day, key=""):
            return {"icon": icon, "label": w.say(label), "key": key, "checked": one == day and bool(day), "do": ["day", [keys, day]]}
        return [{"head": w.say("when")}, go("today", "today", now), go("sun", "tomorrow", plus(now, 1), w.weekday(plus(now, 1), True)),
                go("moon", "weekend", sat, w.weekday(sat, True)) if sat > plus(now, 1) else None, go("calendar", "nextWeek", next_, f"{w.weekday(next_, True)} {int(next_[8:])}"),
                {"icon": "search", "label": w.say("pickDate"), "do": ["pickDate", [keys]]}, go("close", "noDate", "") if any(self.book.day(t) for t in some) else None]

    def do_pickDate(self, keys):
        some = self._some(keys)
        if some:
            day = self.book.day(some[0])
            at = self.book.time(some[0], day) if day and len(some) == 1 else -1
            self.opened.emit("date", {"title": self.w.say("when"), "day": day or self.w.today, "time": clock_of(at) if at >= 0 else "",
                                      "clear": any(self.book.day(t) for t in some), "timed": False, "do": ["date", [keys]]})

    def menu_priority(self, keys):
        some = self._some(keys)
        return [{"icon": "flag", "label": self.w.say(name), "checked": bool(some) and all(level(t.get("priority")) == p for t in some), "do": ["priority", [keys, p]]}
                for p, name in PRIORITIES]

    def menu_lists(self, keys, act="moveTo"):
        some = self._some(keys)
        return [{"dot": l["color"] or INK, "label": l["name"], "checked": bool(some) and all(t["list"] == l["href"] for t in some), "do": [act, [keys, l["href"]]]} for l in self.writables()]

    def menu_give(self, keys):
        some = self._some(keys)
        if not some:
            return []
        l = self.book.lists.get(some[0]["list"])
        members = self.book.members(l)
        out = [{"who": person(m["id"], m["name"]), "label": self.w.say("youName", n=m["name"]) if m["me"] else m["name"], "checked": all(t.get("who") == m["id"] for t in some),
                "do": ["give", [keys, m["id"], m["name"]]]} for m in members]
        if any(t.get("who") for t in some):
            out.append({"icon": "close", "label": self.w.say("nobody"), "do": ["give", [keys, ""]]})
        if l and self.book.mine(l) and len(members) < 2:
            out += [SEP, {"icon": "people", "label": self.w.say("shareToGive"), "do": ["share", [l["href"]]]}]
        return out

    def menu_state(self, key):
        t = self.book.by_key.get(key) or {}
        out = [{"icon": icon, "label": self.w.say(name), "checked": t.get("status") == status, "do": ["state", [key, status]]} for status, icon, name in STATES]
        return out + ([SEP, {"icon": "calendar", "label": self.w.say("doneWhen"), "do": ["pickDone", [key]]}] if t.get("done") else [])

    def menu_tags(self, keys):
        """The tags of the tasks first, then the others."""
        some, mine = self._some(keys), {}
        for t in some:
            for g in t.get("tags") or []:
                mine.setdefault(fold(g), g)
        names = [*mine.values(), *(g["tag"] for g in self.book.tags() if fold(g["tag"]) not in mine)]
        return [{"icon": "tag", "label": g, "checked": all(any(fold(x) == fold(g) for x in t.get("tags") or []) for t in some), "do": ["tag", [keys, g]]} for g in names]

    def menu_task(self, key):
        t = self.book.by_key.get(key)
        if t is None:
            return []
        w, b = self.w, self.book
        card, edit, day, l = b.card(t), b.can_edit(t), b.day(t), b.lists.get(t["list"]) or {}
        out, open_ = [], not t.get("closed")

        def one(icon, label, act=None, args=None, key_="", **more):
            return {"icon": icon, "label": w.say(label), "key": key_, **({"do": [act, [key] if args is None else args]} if act else {}), **more}
        if card:
            out.append(one("kanban", "openCard", "openCard"))
        elif edit:
            out += [one("calendar", "when", key_="D", menu=["when", [key]]), one("flag", "priority", key_="P", menu=["priority", [key]]),
                    one("play", "state", menu=["state", [key]]), one("user", "givenToHead", menu=["give", [key]]),
                    one("target", "focus", "focus", key_="F") if open_ else None, one("clock", "wkTitle", menu=["work", [key]]),
                    one("pin", "unpin" if t.get("flagged") else "pin", "pin"),
                    one("clock", "unplace", "unplace") if todo.timed(t.get("start") or "") and b.time(t, day) >= 0 else None,
                    one("ornis", "splitOrnis", "split") if self.ai and open_ else None, SEP,
                    one("folder", "moveToList", key_="L", menu=["lists", [key]]), one("duplicate", "duplicate", "duplicate"), one("kanban", "cardLink", "linkCard", key_="K")]
        out.append(one("link", "copyLink", "copyLink"))
        if day and not board_of(l.get("href")):
            out.append(one("calendar", "seeInAgenda", "agenda", [day]))
        if not card and not edit:
            out.append(one("kanban", "toKanban", "toCard"))
        out.append(one("download", "exportIcs", "exportTask"))
        if edit:
            out += [SEP, one("trash", "delete", "remove", key_=w.say("keyDel"), danger=True)]
        return out

    def menu_picked(self, what, keys):
        """The menus of the bar shown while several are picked: once done, nothing is picked any more."""
        items = {"when": self.menu_when, "list": self.menu_lists, "priority": self.menu_priority, "who": self.menu_give}[what](keys)
        return [{**x, "do": ["then", x["do"]]} if x and "do" in x else x for x in items]

    def menu_several(self, keys):
        """A right click on one of several picked."""
        w = self.w
        return [{"head": w.count("nPicked", len(keys))}, {"icon": "check", "label": w.say("done"), "do": ["doneMany", [keys]]}, {"icon": "calendar", "label": w.say("when"), "menu": ["picked", ["when", keys]]},
                {"icon": "folder", "label": w.say("list"), "menu": ["picked", ["list", keys]]}, {"icon": "flag", "label": w.say("priority"), "menu": ["picked", ["priority", keys]]},
                {"icon": "tag", "label": w.say("tag"), "do": ["askTags", [keys]]}, {"icon": "user", "label": w.say("giveTo"), "menu": ["picked", ["who", keys]]}, {"sep": True},
                {"icon": "trash", "label": w.say("delete"), "key": "Del", "danger": True, "do": ["remove", [keys]]}]

    def do_then(self, name, args):
        getattr(self, "do_" + name)(*args)
        if name != "pickDate":                       # the calendar still needs them
            self._unpick()
            self._draw()
