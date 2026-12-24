"""The day and the week as one works on them: « Organiser ma journée », « Équilibrer », « Faire le point », the timer of a task and
« Se concentrer ». A part of Library (library.py). Nothing a plan proposes is written before « Adopter ».

⚠️ The same as nextcloud/apps/orneos_tasks/js/{tasks-day,tasks-week,tasks-review,tasks-work,tasks-focus}.js, words and rules.
"""
from datetime import date, datetime

from tasks_core import todo
from tasks_core.book import gap, hm, minutes_of, plus, uri_of
from tasks_core.ornis import DAYS
from tasks_core.pages import INK, person
from tasks_core.words import cap

LONG = 8 * 3600              # a timer that runs longer was probably forgotten
KEEP_S = 600                 # a focus that ended less than ten minutes ago is taken up again


class Stop:
    """Told to Ornis when its answer is no longer wanted."""
    def __init__(self):
        self.now = False


class Plans:
    def _start_plans(self):
        self._run = None             # « Faire le point »: {q: [key], i, tips: {key: {busy, text}}}
        self._focus = None           # {key, end, left, all, pause, mine, rung}
        self._focus_shown = {}

    def _stop_plans(self):
        for x in (self.ui.plan, self.ui.even):
            if x and x.get("stop"):
                x["stop"].now = True
        if self._focus:
            self._keep_focus()       # the timer goes on in the task; the dial is taken up again at the next start

    @property
    def ai(self):
        return self.ornis is not None and self.ornis.usable

    # ---- « Organiser ma journée » ---------------------------------------------------------------------------------------------------
    def _quote(self, t):
        return "« " + (t.get("title") or "") + " »"

    def _until(self, day):
        return f"{self.book.plan_until(day)}:00"

    def _waits(self, plan):
        """What waits, always from the plan itself: Ornis only explains the order."""
        later = [self.book.by_key[k] for k in plan["later"] if k in self.book.by_key]
        if len(later) == 1:
            return self.w.say("planLater", t=self._quote(later[0]), h=self._until(plan["day"]))
        return self.w.say("planLaterN", n=len(later), h=self._until(plan["day"])) if later else ""

    def _plan_words(self, plan):
        first = self.book.by_key.get(min(plan["at"], key=lambda p: p["m"])["key"]) if plan["at"] else None
        out = [self.w.count("planPlaced", len(plan["at"])) if plan["at"] else self.w.say("planFull")]
        if first:
            out.append(self.w.say("planLate" if self.book.late(first) else "planImportant" if self.starred(first) else "planFirst", t=self._quote(first)))
        return " ".join(x for x in [*out, self._waits(plan)] if x)

    def do_plan(self, day=""):
        day, b = day or self.ui.day or self.w.today, self.book
        tasks = b.to_place(day)
        if not tasks:
            self._tell("planNothing" if b.of_day(day)[0] else "planEmpty")
            return
        plan = self.ui.plan = {"day": day, "touched": False, "stop": Stop(), "note": "", "busy": False, "minutes": {}, **b.fill(day, tasks)}
        plan["say"] = self._plan_words(plan)
        if self.ai and self._online:
            plan["busy"] = True
            keys = {t["key"] for t in tasks}
            fixed = [(m, m + b.minutes(t)) for t in b.of_day(day)[0] if t["key"] not in keys for m in [b.time(t, day)] if m >= 0]

            def got(x):
                if self.ui.plan is not plan:
                    return
                plan["busy"] = False
                if not plan["touched"]:
                    order = [self.book.by_key[k] for k in [*x["order"], *x["later"]] if k in self.book.by_key]
                    plan.update(self.book.fill(day, order, x["minutes"]), minutes=x["minutes"])
                    plan["say"] = " ".join(s for s in (x["say"], self._waits(plan)) if s) if x["say"] else self._plan_words(plan)
                self._draw()

            def failed(error):
                if self.ui.plan is plan:
                    plan["busy"], plan["note"] = False, error.message if error.quota else ""
                    self._draw()
            self.ornis.plan(b, tasks[:40], [f"{hm(a)}-{hm(z)}" for a, z in b.slots(day, fixed)], [f"{hm(a)}-{hm(z)}" for a, z in b.busy(day)], plan["stop"], got, failed)
        self._draw()

    def do_noplan(self):
        if self.ui.plan:
            self.ui.plan["stop"].now = True
            self.ui.plan = None
            self._draw()

    def do_okplan(self):
        plan = self.ui.plan
        if not plan:
            return
        plan["stop"].now, self.ui.plan = True, None

        def write():
            for p in plan["at"]:
                t = self.book.by_key.get(p["key"])
                if t:
                    told = p["n"] != self.book.minutes(t) or p["key"] in plan["minutes"]
                    self._store.edit(p["key"], self.book.fields_to_place(t, plan["day"], p["m"], p["n"] if told else 0))
            self._to_day([self.book.by_key[k] for k in plan["later"] if k in self.book.by_key], plus(plan["day"], 1))
        if not self._does(write, self.w.say("planDone")):
            self._draw()
        self._ring()

    def do_lateToday(self):
        today = self.w.today
        self.do_day([t["key"] for t in self.book.of_day(today)[0] if self.book.late(t) and self.book.can_edit(t)], today)

    def menu_day(self):
        w, rule = self.w, self.prefs["rule"] is not False
        return [{"icon": "eye", "label": w.say("hideRule" if rule else "showRule"), "do": ["prefs", [{"rule": not rule}]]},
                {"icon": "calendar", "label": w.say("agendasShown"), "menu": ["agendas", []]} if self.book.agendas else None,
                {"icon": "sort", "label": w.say("sortBy"), "menu": ["sort", ["day"]]}, {"icon": "calendar", "label": w.say("otherDay"), "do": ["otherDay", []]},
                {"sep": True}, {"icon": "history", "label": w.say("review"), "do": ["go", [{"v": "review"}]]}, {"icon": "pdf", "label": w.say("printDay"), "do": ["print", []]}]

    def menu_agendas(self):
        off = self.prefs["calsOff"] or []
        return [{"dot": a.get("color") or INK, "label": a["name"], "checked": a["uri"] not in off, "stay": True, "do": ["agendaShown", [a["uri"]]]}
                for a in self.book.agendas if a.get("enabled", True)]

    def do_agendaShown(self, uri):
        off = self.prefs["calsOff"] or []
        self.do_prefs({"calsOff": [u for u in off if u != uri] if uri in off else [*off, uri]})

    def do_otherDay(self):
        self.opened.emit("date", {"title": self.w.say("otherDay"), "day": self.ui.day or self.w.today, "time": "", "clear": False, "timed": False, "noTime": True,
                                  "do": ["showDay", []]})

    def do_showDay(self, day, _time=""):
        if day:
            self.do_go({"v": "day", "day": day})

    # ---- « Équilibrer » ----------------------------------------------------------------------------------------------------------------------
    def _even(self, days, asked=(), say=""):
        moves, kept = self.book.share(days, asked)
        text = say if say and kept else self.w.count("evenAlone", len(moves)) if moves else \
            self.w.say("evenStuck" if any(self.book.over(d) for d in days) else "evenNothing")
        self.ui.even = {"moves": [(t["key"], d) for t, d in moves], "say": text, "busy": False, "stop": Stop()}
        self._draw()

    def do_even(self):
        b = self.book
        days = [d for d in (plus(self.ui.day, i) for i in range(7)) if d >= b.today]
        if not days:
            return
        if not self.ai or not self._online or not any(b.over(d) for d in days):
            self._even(days)
            return
        even = self.ui.even = {"busy": True, "moves": [], "say": "", "stop": Stop()}
        self._draw()

        def got(x):
            if self.ui.even is even:
                self._even(days, [(self.book.by_key[k], d) for k, d in x["moves"] if k in self.book.by_key], x["say"])

        def failed(error):
            if self.ui.even is even:
                self._even(days)
                if error.quota:
                    self.said.emit(error.message, "", "")
        self.ornis.balance(b, [{"day": d, "minutes": b.load(d), "busy": b.event_minutes(d), "room": round(b.left(d)), "full": b.over(d), "tasks": b.movable(d)} for d in days],
                           even["stop"], got, failed)

    def do_noeven(self):
        if self.ui.even:
            self.ui.even["stop"].now = True
            self.ui.even = None
            self._draw()

    def do_okeven(self):
        even, self.ui.even = self.ui.even, None
        moves = [(self.book.by_key[k], d) for k, d in (even or {}).get("moves") or [] if k in self.book.by_key]
        if not self._does(lambda: [self._to_day([t], d) for t, d in moves], self.w.count("nMoved", len(moves))):
            self._draw()

    # ---- « Faire le point » ------------------------------------------------------------------------------------------------------------------------
    def _review_open(self):
        self._run = {"q": [t["key"] for t in self.book.review()[:20]], "i": 0, "tips": {}}

    def _review_close(self):
        self._run = None

    def _reviewed(self):
        """The task under review, the ones gone or done elsewhere left out."""
        run = self._run
        while run and run["i"] < len(run["q"]) and (run["q"][run["i"]] not in self.book.by_key or self.book.by_key[run["q"][run["i"]]].get("closed")):
            run["q"].pop(run["i"])
        return self.book.by_key[run["q"][run["i"]]] if run and run["i"] < len(run["q"]) else None

    def _review_page(self):
        w, b = self.w, self.book
        if self._run is None:
            self._review_open()
        t, run = self._reviewed(), self._run
        n = len(run["q"])
        if t is None:
            return {"end": {"ring": [max(1, n), max(1, n)], "title": w.say("reviewDone" if n else "reviewNone"), "text": w.say("reviewDoneText" if n else "reviewNoneText"), "back": run["i"] > 0}}
        age, day, light, minutes = b.age(t), b.day(t), b.light_day(t), t.get("minutes") or 0
        why = [w.count("createdAgo", age) if age else w.say("createdToday"), w.count("lateBy", gap(day, b.today)) if b.late(t) else "" if day else w.say("withoutDate"),
               w.count("putOff", t["moved"]) if t.get("moved") else ""]
        hint = ("ornis", w.say("hintBig", d=w.dur(minutes))) if minutes >= 120 and not b.kids(t) else ("play", w.say("hintQuick", d=w.dur(minutes))) \
            if minutes and minutes <= 15 and b.free(b.today) > 30 else ("history", w.say("hintMoved")) if (t.get("moved") or 0) >= 3 else ("calendar", w.say("hintDay", d=w.day(light, True)))
        tip, l = run["tips"].get(t["key"]), b.lists.get(t["list"]) or {}
        return {"task": {"key": t["key"], "title": t.get("title") or w.say("untitled"), "list": l.get("name", ""), "color": l.get("color") or INK, "why": ", ".join(x for x in why if x) + ".",
                         "note": (t.get("notes") or "")[:180]}, "i": run["i"], "n": n, "of": w.say("nOfM", n=run["i"] + 1, m=n), "icon": "ornis" if tip else hint[0],
                "hint": (w.say("thinking") if tip["busy"] else tip["text"]) if tip else hint[1], "ask": self.ai and not tip, "today": b.today, "light": light,
                "lightName": cap(w.weekday(light))}

    def do_review(self, what, day="", time=""):
        t = self._reviewed()
        if t is None:
            return
        key, w, at = t["key"], self.w, self._run["i"]

        def next_(fn, said):
            self._run["i"] += 1
            n = self._does(fn, said)
            if n:                                   # « Annuler » comes back to it
                self._with_undo(n, lambda: self._run and self._run.update(i=at))
            else:
                self._draw()
        if what == "day":
            def write():
                self._to_day([t], day)
                self._store.edit(key, {"moved": 0, **({"due": f"{day}T{time}"} if time else {})})
            next_(write, w.say("plannedFor", d=w.day(day, True)))
        elif what == "pick":
            self.opened.emit("date", {"title": t.get("title") or "", "day": plus(self.w.today, 7), "time": "", "clear": False, "timed": False, "do": ["review", ["day"]]})
        elif what == "some":
            next_(lambda: self._store.edit(key, {"due": "", "start": "", "tags": [*t["tags"], w.say("someTag")]}), w.say("putSome"))
        elif what == "done":
            self._ring()
            next_(lambda: self._tick(t), w.say("doneOne"))
        elif what == "keep":
            next_(lambda: self._store.edit(key, {"moved": 0, "created": t.get("created"), "notes": t.get("notes") or ""}), "")
        elif what == "del":
            every = [x["key"] for x in self._with_below([t])]
            self._hold(every)
            next_(lambda: self._store.delete(*every), w.count("nDeleted", len(every)))
        elif what == "split":
            self.do_open(key)
            self.do_split(key)

    def do_reviewBack(self):
        if self._run:
            self._run["i"] = max(0, self._run["i"] - 1)
            self._draw()

    def do_reviewAsk(self):
        t, run = self._reviewed(), self._run
        if t is None or not self.ai:
            return
        tip = run["tips"][t["key"]] = {"busy": True, "text": ""}
        self._draw()

        def got(text):
            tip.update(busy=False, text=text)
            self._draw()

        def failed(error):
            run["tips"].pop(t["key"], None)
            self._draw()
            self.said.emit(error.message, "", "")
        days = [plus(self.w.today, i) for i in range(6)]
        self.ornis.advise(self.book, t, ", ".join(f"{d} ({DAYS[date.fromisoformat(d).weekday()]}): {self.book.free(d)} min" for d in days), got, failed)

    # ---- the timer of a task ------------------------------------------------------------------------------------------------------------------------------
    def _last(self, t):
        return max((x for x in t.get("work") or [] if x["by"] == self.me), key=lambda x: x["a"], default=None)

    def _running(self):
        """Mine that run (one, unless two devices were offline)."""
        return [t for t in self.book.every if t.get("work") and not t.get("closed") and todo.running(t, self.me)]

    def _bar_now(self):
        return None if self._focus else self.pages.bar(self._app.pref("work_hidden") or "")

    def do_work(self, key):
        t = self.book.by_key.get(key)
        if t is None:
            return
        if t.get("work") and todo.running(t, self.me):
            self._pause(t)
        else:
            self._begin(t)

    def _begin(self, t, quiet=False):
        if t.get("closed") or t.get("work") and todo.running(t, self.me):
            return
        if not self.book.can_edit(t):
            self._readonly(t)
            return
        others, first, now = [x for x in self._running() if x is not t and self.book.can_edit(x)], not t.get("work"), todo.clock()

        def write():
            for x in others:
                self._store.edit(x["key"], todo.halt(x, now, self.me))
            self._store.edit(t["key"], todo.begin(t, now, self.me, bool(self.prefs["realDates"])))
        self._does(write, "" if quiet or not others else self.w.say("wkSwitched", t=others[0].get("title") or ""))
        if quiet or next((True for x in others if self._check_long(x["key"])), False):
            return
        t = self.book.by_key.get(t["key"]) or t
        found = todo.offer(t) if first else None
        if found and "start" in found and t.get("start"):
            self.said.emit(self.w.say("wkPlanned", d=self.w.moment(t["start"], True)), self.w.say("wkUseNow"), "workUse:" + t["key"])

    def _pause(self, t):
        if t.get("work") and todo.running(t, self.me):
            self._does(lambda: self._store.edit(t["key"], todo.halt(t, None, self.me)))
            self._app.setPref("work_hidden", "")
            self._check_long(t["key"])

    def _check_long(self, key):
        """Left running all night: said when it stops, with what puts it right."""
        last = self._last(self.book.by_key.get(key) or {})
        if not last or not last["b"] or last["b"] - last["a"] < LONG:
            return False
        self.said.emit(self.w.say("wkLong", d=self.w.dur(round((last["b"] - last["a"]) / 60))), self.w.say("wkFix"), "workEdit:" + key)
        return True

    def do_workUse(self, key):
        """The real dates take the place of the planned ones."""
        t = self.book.by_key.get(key)
        found = todo.offer(t) if t else None
        if found:
            self._set(self._editable(key), found, self.w.say("wkUsed"))

    def do_workHide(self, key):
        last = self._last(self.book.by_key.get(key) or {})
        if last:
            self._app.setPref("work_hidden", f"{key} {last['b']}")
            self._draw()

    def menu_work(self, key):
        t = self.book.by_key.get(key)
        if t is None:
            return []
        on = bool(t.get("work")) and todo.running(t, self.me)
        return [None if t.get("closed") else {"icon": "pause" if on else "play", "label": self.w.say(self._work_label(t)), "key": "C", "do": ["work", [key]]},
                {"icon": "history", "label": self.w.say("wkEdit"), "do": ["workEdit", [key]]}]

    def _work_label(self, t):
        return "wkStart" if not t.get("work") else "wkPause" if todo.running(t, self.me) else "wkResume"

    def _work_card(self, t):
        """The block of the task's card, None when there is nothing to say of it."""
        w, edit, work = self.w, self.book.can_edit(t), t.get("work") or []
        if not work and (not edit or t.get("closed")):
            return None
        now, minutes, open_ = todo.clock(), t.get("minutes") or 0, not t.get("closed")
        on, seconds = bool(work) and open_ and todo.running(t), todo.spent(t, now) if work else 0
        real = todo.real(t, now)
        said = ""
        if real and not open_:
            a, z = real
            said = f"{w.moment(a)} – {w.clock(z) if a[:10] == z[:10] else w.moment(z, True)}"
        elif real:
            said = w.say("wkBegun", d=w.moment(real[0], True))
        offer = todo.offer(t, now) if edit and work else None
        return {"timer": self.pages.timer(t), "edit": edit, "open": open_, "any": bool(work), "label": w.say(self._work_label(t)),
                "sub": w.say("wkLead") if not work else w.say("wkSpent") if not open_ else w.say("wkSince", t=w.clock(todo.stamp_of(datetime.fromtimestamp(max(x["a"] for x in work))))) if on
                else w.say("paused"), "of": w.say("wkOf", d=w.dur(minutes)) if minutes else "", "limit": minutes * 60, "over": bool(minutes) and seconds > minutes * 60, "said": said,
                "use": w.say("wkUseStart" if open_ else "wkUseDates") if offer else ""}

    # ---- the time put right by hand
    def do_workEdit(self, key):
        t = next(iter(self._editable(key)), None)
        if t:
            self.opened.emit("work", {"key": key, "rows": self._work_rows([dict(x) for x in t.get("work") or []])})

    def _work_rows(self, work):
        names, several, now = {p["id"]: p["name"] for p in self.book.people()}, len({x["by"] for x in work}) > 1, todo.clock()
        rows = []
        for x in work:
            a, b = todo.stamp_of(datetime.fromtimestamp(x["a"])), todo.stamp_of(datetime.fromtimestamp(x["b"])) if x["b"] else ""
            rows.append({**x, "day": a[:10], "dayName": self.w.day(a[:10]), "from": a[11:16], "to": b[11:16], "dur": self.w.dur(max(1, round((x["b"] - x["a"]) / 60))) if b else "",
                         "who": person(x["by"], names.get(x["by"], "")) if several else None})
        return {"rows": rows, "total": self.w.say("wkTotal", d=self.w.dur(max(1 if work else 0, round(todo.spent({"work": sorted(work, key=lambda x: x["a"])}, now) / 60))))}

    @staticmethod
    def _plain_work(rows):
        return [{"a": int(x["a"]), "b": int(x["b"]), "by": x["by"]} for x in rows]

    def read_work(self, key, rows, what="", i=-1, value=""):
        """The window's lines after one change: « add », « del », or a field (day, from, to, dur) of the line i."""
        work, now, t = self._plain_work(rows), int(todo.clock()), self.book.by_key.get(key) or {}
        if what == "add":
            end = now if not work or all(x["b"] for x in work) else min(x["a"] for x in work)
            work.append({"a": end - (self.book.minutes({**t, "done": False}) if t else 30) * 60, "b": end, "by": self.me})
        elif what == "del":
            work.pop(i)
        elif what and value:
            x = work[i]
            day, clock = todo.stamp_of(datetime.fromtimestamp(x["a"]))[:10], todo.stamp_of(datetime.fromtimestamp(x["a"]))[11:16]
            length = x["b"] - x["a"]
            if what == "day":
                x["a"] = todo.epoch(f"{value}T{clock}")
                x["b"] = x["a"] + length if x["b"] else 0
            elif what == "from":
                x["a"] = todo.epoch(f"{day}T{value}")
            elif what == "to":
                x["b"] = todo.epoch(f"{todo.stamp_of(datetime.fromtimestamp(x['b']))[:10]}T{value}")
                if x["b"] <= x["a"]:
                    x["b"] = todo.epoch(f"{day}T{value}")
                if x["b"] <= x["a"]:
                    x["b"] += 86400
            elif what == "dur" and self.w.read_dur(value):
                x["b"] = x["a"] + self.w.read_dur(value) * 60
            x["a"] = min(x["a"], now - 60)
            if x["b"]:
                x["b"] = min(now, x["a"] + 60 if x["b"] <= x["a"] else x["b"])
        return self._work_rows(work)

    def do_workSave(self, key, rows):
        t = next(iter(self._editable(key)), None)
        if t:
            self._set([t], todo.rework(t, self._plain_work(rows)), self.w.say("wkSaved"))

    # ---- « Se concentrer » -----------------------------------------------------------------------------------------------------------------------------------------
    def do_focus(self, key):
        t = self.book.by_key.get(key)
        if t is None or t.get("closed"):
            return
        if self._focus:
            self.do_focusEnd()
        n, now = min(120, self.book.minutes(t)) * 60, todo.clock()
        self._focus = {"key": key, "all": n, "end": now + n, "left": n, "pause": False, "mine": not (t.get("work") and todo.running(t, self.me)), "rung": False}
        self._keep_focus()
        if self.book.can_edit(t):
            self._begin(t, True)
        self._draw()

    def _resume_focus(self):
        """Taken up again after a restart, unless it ended more than ten minutes ago."""
        kept = self._app.pref("focus") or {}
        t = self.book.by_key.get(kept.get("key") or "")
        if t and not t.get("closed") and (kept.get("pause") or kept.get("end", 0) > todo.clock() - KEEP_S):
            self._focus = {"rung": False, **kept}
            self._draw()
        elif kept and self._state == "ready":
            self._app.setPref("focus", {})

    def _keep_focus(self):
        f = self._focus
        self._app.setPref("focus", {k: f[k] for k in ("key", "end", "left", "all", "pause", "mine")} if f else {})

    def _left(self):
        f = self._focus
        return f["left"] if f["pause"] else max(0, round(f["end"] - todo.clock()))

    def do_focusEnd(self):
        f = self._focus
        if not f:
            return
        t, self._focus = self.book.by_key.get(f["key"]), None
        self._keep_focus()
        if f["mine"] and t and not t.get("closed"):
            self._pause(t)
        self._draw()

    def do_focusPause(self):
        f = self._focus
        t = self.book.by_key.get(f["key"]) if f else None
        if not t:
            return
        if f["pause"]:
            f["end"], f["pause"] = todo.clock() + f["left"], False
        else:
            f["left"], f["pause"] = self._left(), True
        self._keep_focus()
        if self.book.can_edit(t):
            self._pause(t) if f["pause"] else self._begin(t, True)
        self._draw()

    def do_focusMore(self):
        f = self._focus
        if f:
            f["all"] += 300
            f["rung"] = False
            if f["pause"]:
                f["left"] += 300
            else:
                f["end"] = max(todo.clock(), f["end"]) + 300
            self._keep_focus()
            self._draw()

    def do_focusDone(self):
        if self._focus:
            key, self._focus["mine"] = self._focus["key"], False
            self.do_focusEnd()
            self.do_tick(key, True)

    def do_focusRung(self):
        """The dial reached zero: said once."""
        if self._focus and not self._focus["rung"]:
            self._focus["rung"] = True
            self._ring(True)

    def _focus_check(self):
        """What the dial shows, after each change: the window counts the seconds by itself."""
        f, shown = self._focus, {}
        t = self.book.by_key.get(f["key"]) if f else None
        if f and (t is None or t.get("closed") and f["key"] not in self.ui.leaving):
            if self._state != "ready":
                return
            self._focus, f = None, None
            self._keep_focus()
        if f:
            l = self.book.lists.get(t["list"]) or {}
            shown = {"key": t["key"], "title": t.get("title") or self.w.say("untitled"), "list": l.get("name", ""), "note": (t.get("notes") or "")[:1200], "end": f["end"], "left": f["left"],
                     "all": f["all"], "pause": f["pause"], "until": self.w.say("untilHour", t=hm(minutes_of(todo.stamp_of(datetime.fromtimestamp(f["end"]))))),
                     "steps": [self.pages.row(k, small=True, lists=False, dates=False) for k in self.book.kids(t)]}
        if shown != self._focus_shown:
            self._focus_shown = shown
            self.focusChanged.emit()

    # ---- the address of a page, for the other apps
    def web(self, path=""):
        return "https://tasks.orneos.eu/" + path if self._on_orneos() else f"{self._server()}/apps/orneos_tasks/{path}"

    def list_path(self, href):
        from urllib.parse import quote
        return "l/" + quote(uri_of(href), safe="")
