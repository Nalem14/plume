"""The line where one types a task: what is understood of it, the list it goes to, several lines at once, what the other apps
send (Notes, Plume, KRunner). A part of Library (library.py).

⚠️ The same as nextcloud/apps/orneos_tasks/js/{tasks-capture,tasks-windows}.js (read, mix, context, many), words and rules.
"""
import re

import links
from tasks_core import parse, todo
from tasks_core.book import fold, uri_of
from tasks_core.pages import INK, person
from tasks_core.words import level

PRIO = {1: "prioHigh", 5: "prioMid", 9: "prioLow"}
AT_TIME = [{"rel": "END", "min": 0}]             # « Rappel à l'heure de la tâche »


class Capture:
    # ---- what a view gives to a task made in it --------------------------------------------------------------------------------
    def context(self):
        ui, today = self.ui, self.w.today
        v = ui.view
        if v == "day":
            return {"due": ui.day or today}
        if v == "list":
            l = self.book.lists.get(ui.list)
            return {"list": l["href"]} if l and not l["readonly"] else {}
        if v == "important":
            return {"priority": 1}
        if v == "now":
            return {"status": "IN-PROCESS"}
        if v == "tag":
            return {"tags": [ui.tag]}
        if v == "who":
            return self._giving(ui.who)
        return self._smart_context() if v == "smart" else {}

    def _giving(self, who):
        """Given to someone: in a list they are in, the default one first."""
        lists = self.writables()
        lists.sort(key=lambda l: l["href"] != self.default_list())
        l = next((l for l in lists if any(m["id"] == who for m in self.book.members(l))), None)
        p = next((p for p in self.book.people() if p["id"] == who), None)
        return {"list": l["href"], "who": who, "who_name": p["name"] if p else who} if l else {}

    def _smart_context(self):
        """What a smart list asks, so that the task made in it stays in it."""
        q = next((q for q in self.prefs["smart"] or [] if q["id"] == self.ui.smart), None)
        if not q:
            return {}
        out = self._giving(q["who"]) if q.get("who") else {}
        l = next((l for l in self.writables() if uri_of(l["href"]) in (q.get("lists") or [])), None)
        if l:
            out["list"] = l["href"]
        if q.get("tags"):
            out["tags"] = q["tags"][:1]
        if q.get("due") in ("late", "today", "week", "month", "some"):
            out["due"] = self.w.today
        for k in ("priority", "minutes", "flagged"):
            if q.get(k):
                out[k] = q[k]
        return out

    # ---- the words → a task ------------------------------------------------------------------------------------------------------------
    def understood(self, text, keep=(), ctx=None):
        """{title, fields, x (parse), list, who}. keep: the kinds of words the person took back."""
        keep, w = list(keep or []), self.w

        def go(kept):
            return parse.parse(text, w.lang, self.book.moment, kept, self._app.month_first)
        x, l, who = go(keep), None, None
        if x["list"]:
            if x["sign"] == "@":
                who = self.near(self.book.people(), x["list"])
            if not who:
                l = self.near(self.writables(), x["list"])
            if not who and not l:
                x = go([*keep, "list"])
        f = {"title": x["title"]}
        m = re.search(r"(?:^|\s)(https?://\S+)", x["title"])
        if m:
            f["title"] = " ".join(x["title"].replace(m.group(1), "", 1).split()) or re.sub(r"/$", "", re.sub(r"^https?://(www\.)?", "", m.group(1)))
            if links.parse(m.group(1))[0] == "card":
                f["links"] = [{"url": m.group(1), "title": ""}]
                if not re.search(r"\s", x["title"].strip()):
                    f["title"], f["unnamed"] = w.say("kind_card"), True
            else:
                f["url"] = m.group(1)
        if x["due"]:
            f["due"] = x["due"]
        if x["repeat"]:
            rule = todo.REPEATS.get(x["repeat"], x["repeat"])
            due = f.get("due") or (ctx or {}).get("due") or w.today
            f["repeat"] = rule
            f["due"] = f["start"] = next(iter(todo.next_dates(rule, due, todo.add(due, -1), 1)), due)
        if x["minutes"]:
            f["minutes"] = x["minutes"]
        if x["priority"]:
            f["priority"] = x["priority"]
        if x["tags"]:
            f["tags"] = list(x["tags"])
        if l:
            f["list"] = l["href"]
        if who:
            f.update(who=who["id"], who_name=who["name"])
        if todo.timed(f.get("due") or "") and self.prefs["autoRemind"]:
            f["alarms"] = AT_TIME
        return {"title": f["title"], "fields": f, "x": x, "list": l, "who": who}

    @staticmethod
    def mix(fields, ctx):
        """What the view gives, under what was typed."""
        ctx = ctx or {}
        out = {**ctx, **fields}
        if ctx.get("tags"):
            out["tags"] = [*ctx["tags"], *(fields.get("tags") or [])]
        if fields.get("list") and fields["list"] != ctx.get("list"):
            out.pop("section", None)
            out.pop("parent", None)
        return out

    def _add(self, fields):
        """A task in the copy (inside a change). → its key"""
        f = dict(fields)
        f.pop("unnamed", None)
        href = self._list_for_new(f.pop("list", ""))
        ics, uid = f.pop("ics", None), f.pop("uid", None)
        if f.get("repeat") and not f.get("due") and not f.get("start"):
            f["due"] = self.w.today
        if "sort" not in f and not ics:                    # several made in the same second keep their order
            ranks = self.__dict__.setdefault("_ranks", {})
            rank = int(todo.clock()) - 978307200
            if rank <= ranks.get(href, 0):
                rank = f["sort"] = ranks[href] + 1
            ranks[href] = rank
        return self._store.add(href, f, uid=uid, ics=ics)

    # ---- what the line shows as one types --------------------------------------------------------------------------------------------------
    def read_line(self, text, keep=None, ctx=None, chosen=""):
        """{spans: [[from, to]], chips: [{kind, icon, tint, label}], dest: {name, color} or None}"""
        ctx = self.context() if ctx is None else ctx
        r = self.understood(text, keep, ctx)
        w, f, x, chips = self.w, r["fields"], r["x"], []

        def chip(kinds, icon, tint, label):
            chips.append({"kinds": kinds, "icon": icon, "tint": tint, "label": label})
        if x["due"]:
            chip(["day", "time"] if todo.timed(x["due"]) else ["day"], "calendar", "famCommunicate", w.moment(f["due"]))
        if x["repeat"]:
            chip(["repeat"], "repeat", "famMedia", w.rule(f["repeat"], f["due"]))
        if x["minutes"]:
            chip(["minutes"], "clock", "famDocs", w.dur(f["minutes"]))
        if x["priority"]:
            chip(["priority"], "flag", "danger", w.say(PRIO[level(f["priority"])]))
        for g in x["tags"]:
            chip(["tags"], "tag", "saffron", g)
        if r["who"]:
            chip(["list"], "user", "famSpace", r["who"]["name"])
        if r["list"]:
            chip(["list"], "listBullet", "famCommunicate", r["list"]["name"])
        dest = None
        if not r["list"] and not ctx.get("parent") and len(self.writables()) > 1:
            l = self.book.lists.get(chosen) or self.book.lists.get(ctx.get("list") or "") or self.book.lists.get(self.default_list())
            dest = {"name": l["name"], "color": l["color"] or INK, "href": l["href"]} if l else None
        return {"spans": [s[:2] for s in x["spans"] if s[2] != "list" or r["who"] or r["list"]], "chips": chips, "dest": dest, "title": r["title"]}

    def read_suggest(self, text, at):
        """#, @ and / as they are typed: the tags, people, lists that fit. {from, items: [{label, word, icon | dot | who}]}"""
        m = re.search(r"(?:^|\s)([#@/])([\w-]*)$", text[:at])
        if not m:
            return {}
        sign, f = m.group(1), fold(m.group(2))

        def has(name):
            return fold(name).startswith(f) or any(p.startswith(f) for p in re.split(r"[\s-]+", fold(name)))

        def word(name):
            return sign + re.sub(r"\s+", "-", name.strip())
        items = [{"label": g["tag"], "word": word(g["tag"]), "icon": "tag"} for g in self.book.tags() if has(g["tag"])][:7] if sign == "#" else \
            [{"label": p["name"], "word": word(p["name"]), "who": person(p["id"], p["name"])} for p in self.book.people() if has(p["name"])][:7] if sign == "@" else \
            [{"label": l["name"], "word": word(l["name"]), "dot": l["color"] or INK} for l in self.writables() if has(l["name"])][:8]
        if not items or len(items) == 1 and items[0]["word"][1:] == m.group(2):
            return {}
        return {"from": at - len(m.group(2)) - 1, "items": items}

    def menu_into(self, now=""):
        """« Dans quelle liste ? » of the line: the choice comes back to it (value)."""
        now, default = now or self.default_list(), self.default_list()
        l = self.book.lists.get(now)
        return [{"head": self.w.say("inThis")}, *({"dot": x["color"] or INK, "label": x["name"], "checked": x["href"] == now, "value": x["href"]} for x in self.writables())] \
            + ([{"sep": True}, {"icon": "star", "label": self.w.say("alwaysIn", l=l["name"]), "do": ["makeDefault", [now]]}] if l and now != default else [])

    # ---- added --------------------------------------------------------------------------------------------------------------------------------------
    def do_add(self, text, keep=None, ctx=None, chosen=""):
        ctx = self.context() if ctx is None else ctx
        r = self.understood(text, keep, ctx)
        if not r["title"] or self._store is None:
            return ""
        f = self.mix(r["fields"], ctx)
        if chosen and not r["fields"].get("list"):
            f = self.mix({**r["fields"], "list": chosen}, ctx)
        made = []
        self._does(lambda: made.append(self._add(f)))
        self._last_undo = 0                               # Ctrl+Z after typing takes back what was changed before, not the task just made
        key = made[0] if made else ""
        t = self.book.by_key.get(key)
        if t is None:
            return ""
        if f.get("links") and links.parse(f["links"][0]["url"])[0] == "card":
            self._name_card(key, bool(r["fields"].get("unnamed")))
        l = self.book.lists.get(t["list"]) or {}
        day = t["start"] if todo.timed(t.get("start") or "") else t.get("deadline") or t.get("start")
        self.said.emit(self.w.say("addedIn", l=l.get("name", ""), d=self.w.moment(day, True) if day else self.w.say("noDateLow")), self.w.say("open"), "open:" + key)
        return key

    def do_addSub(self, key, text):
        """« Ajouter une étape »: one, or several lines pasted."""
        t = next(iter(self._editable(key)), None)
        lines = [re.sub(r"^\s*(?:[-*+•]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", "", s).strip() for s in str(text).splitlines()]
        lines = [s for s in lines if s]
        if not t or not lines:
            return
        self.ui.open[key] = True
        at = max((self.book.rank(k) for k in self.book.kids(t)), default=0)
        self._does(lambda: [self._add({**self.understood(s)["fields"], "list": t["list"], "parent": t["uid"], "sort": at + i + 1}) for i, s in enumerate(lines)])

    # ---- several to check before they are added --------------------------------------------------------------------------------------------------------
    def do_paste(self, text, ctx=None):
        """Several lines pasted in the line: a window shows what they become."""
        found = self.read_lines(text, ctx)
        if found["items"]:
            self.opened.emit("many", {"text": text, "ctx": self.context() if ctx is None else ctx, **found})

    def read_lines(self, text, ctx=None):
        ctx, items, stack = self.context() if ctx is None else ctx, [], []
        for line in [s for s in str(text).splitlines() if s.strip()][:300]:
            pad = len(re.match(r"[ \t]*", line).group(0).replace("\t", "    "))
            while stack and stack[-1] >= pad:
                stack.pop()
            deep = min(5, len(stack))
            stack.append(pad)
            done = bool(re.match(r"\s*(?:[-*+•]\s+)?\[[xX]\]", line))
            r = self.understood(re.sub(r"^\s*(?:[-*+•–]|\d+[.)])?\s*(?:\[[ xX]\]\s*)?", "", line), None, ctx)
            if not r["title"]:
                continue
            f = r["fields"]
            items.append({"title": r["title"], "due": f.get("due") or "", "list": f.get("list") or ctx.get("list") or "", "who": person(r["who"]["id"], r["who"]["name"]) if r["who"] else None,
                          "tags": f.get("tags") or [], "minutes": f.get("minutes") or 0, "priority": f.get("priority") or 0, "level": deep, "off": done,
                          "fields": {k: v for k, v in f.items() if k in ("url", "links", "repeat", "start", "alarms")}})
        return {"items": [self.shown_item(x) for x in items], "title": self.w.count("pasteN", len(items))}

    def shown_item(self, x):
        """A task to come, with what its line says."""
        w, l = self.w, self.book.lists.get(x.get("list") or "") or self.book.lists.get(self.default_list()) or {}
        said = [{"dot": l.get("color") or INK, "t": l.get("name", "")}, {"t": w.moment(x["due"]) if x.get("due") else w.say("noDate")}]
        who = (x.get("who") or {}).get("name") or x.get("who_said")
        if who:
            said.append({"i": "user", "t": who})
        if x.get("minutes"):
            said.append({"t": w.dur(x["minutes"])})
        if x.get("priority"):
            said.append({"t": w.say(PRIO[level(x["priority"])]), "c": "late"})
        said += [{"t": "#" + g, "c": "tag"} for g in x.get("tags") or []]
        return {"level": 0, "off": False, "fields": {}, **x, "color": l.get("color") or INK, "meta": said}

    def read_items(self, items, i=-1, field="", value=None):
        """The lines of the window after one of them changed."""
        items = [dict(x) for x in items]
        if 0 <= i < len(items):
            x = items[i]
            if field == "who":
                p = next((p for p in self.book.members(self.book.lists.get(x.get("list") or self.default_list())) if p["id"] == value), None)
                x["who"], x["who_said"] = person(p["id"], p["name"]) if p else None, ""
            else:
                x[field] = value
        n = sum(1 for x in items if not x.get("off"))
        return {"items": [self.shown_item(x) for x in items], "n": n, "add": self.w.count("addN", n), "addTasks": self.w.count("addTasksN", n)}

    def menu_item(self, i, x):
        """The menu of one line: the choices come back to the window (value: [line, field, value], or what to ask)."""
        w = self.w
        return [{"icon": "edit", "label": w.say("title"), "value": [i, "ask", x["title"]]}, {"icon": "calendar", "label": w.say("due"), "value": [i, "date", x.get("due") or ""]},
                {"icon": "folder", "label": w.say("list"), "menu": ["itemList", [i, x.get("list") or ""]]}, {"icon": "user", "label": w.say("givenToHead"), "menu": ["itemWho", [i, x.get("list") or ""]]}]

    def menu_itemList(self, i, now):
        return [{"dot": l["color"] or INK, "label": l["name"], "checked": l["href"] == now, "value": [i, "list", l["href"]]} for l in self.writables()]

    def menu_itemWho(self, i, href):
        l = self.book.lists.get(href or self.default_list())
        return [{"who": person(m["id"], m["name"]), "label": m["name"], "value": [i, "who", m["id"]]} for m in self.book.members(l)] + [{"icon": "close", "label": self.w.say("nobody"), "value": [i, "who", ""]}]

    def do_addMany(self, items, ctx=None, linked=None):
        """The lines kept, added at once. linked: what they come from (a mail)."""
        on = [x for x in items if not x.get("off")]
        if not on or self._store is None:
            return
        up, ctx = [], self.context() if ctx is None else ctx

        def write():
            for x in on:
                f = self.mix({**(x.get("fields") or {}), "title": x["title"]}, ctx)
                if x.get("due"):
                    f["due"] = x["due"]
                    if todo.timed(x["due"]) and self.prefs["autoRemind"]:
                        f["alarms"] = AT_TIME
                if x.get("list"):
                    if f.get("list") and f["list"] != x["list"]:
                        f.pop("section", None)
                    f["list"] = x["list"]
                who = x.get("who")
                if who and any(m["id"] == who["id"] for m in self.book.members(self.book.lists.get(f.get("list") or self.default_list()))):
                    f.update(who=who["id"], who_name=who["name"])
                if x.get("tags"):
                    f["tags"] = [*(ctx.get("tags") or []), *x["tags"]]
                for k in ("minutes", "priority"):
                    if x.get(k):
                        f[k] = x[k]
                if linked:
                    f["links"] = [*(f.get("links") or []), *linked]
                deep = int(x.get("level") or 0)
                if deep and len(up) >= deep:
                    f["parent"], f["list"] = up[deep - 1]
                key = self._add(f)
                t = self._store.task(key)
                up[deep:] = [(t["uid"], t["list"])]
        self._does(write, self.w.count("nAdded", len(on)))

    def do_addAsOne(self, text, ctx=None):
        """The lines pasted as one task: the first one, the others in its notes."""
        lines = str(text).strip().splitlines()
        f = self.mix({"title": re.sub(r"^\s*[-*+•]\s+", "", lines[0]), "notes": "\n".join(lines[1:]).strip()}, self.context() if ctx is None else ctx)
        made = []
        self._does(lambda: made.append(self._add(f)))
        if made:
            self.do_open(made[0])

    # ---- from the other apps -----------------------------------------------------------------------------------------------------------------------------------
    def quickAdd(self, text, keep=()):
        """KRunner, « --add »: read like the line, whatever the page. → its key"""
        r = self.understood(text, keep, {})
        if not r["title"] or self._store is None:
            return ""
        made = []
        self._does(lambda: made.append(self._add(r["fields"])))
        return made[0] if made else ""

    def add_from_outside(self, items):
        """--add-json from Notes, KRunner or Plume: [{title, due, note, noteTitle, notes, list, priority, flagged, url, links}]. → the keys made"""
        keys, wanted = [], []
        for item in items:
            if not isinstance(item, dict) or not str(item.get("title") or "").strip():
                continue
            f = {"title": str(item["title"]).strip(), "list": str(item.get("list") or "")}
            if item.get("due"):
                f["due"] = str(item["due"])[:16]
                if todo.timed(f["due"]) and self.prefs["autoRemind"]:
                    f["alarms"] = AT_TIME
            if item.get("note"):
                f["note"] = str(item["note"])
                if item.get("noteTitle"):
                    f["notes"] = self._app.t["from_note"].replace("%1", str(item["noteTitle"]))
            for k in ("notes", "url"):
                if item.get(k):
                    f[k] = str(item[k])
            if str(item.get("priority")) in ("1", "5", "9"):
                f["priority"] = int(item["priority"])
            if item.get("flagged"):
                f["flagged"] = True
            # a mail, a note or a task it comes from (Plume's « Créer une tâche »): in its links, a click opens it
            found = [{"url": str(l["url"]), "title": str(l.get("title") or "") or links.describe(str(l["url"]))["title"]}
                     for l in (item.get("links") or []) if isinstance(l, dict) and links.is_link(str(l.get("url") or ""))]
            if found:
                f["links"] = found
            wanted.append(f)
        if wanted and self._store is not None:
            self._does(lambda: keys.extend(self._add(f) for f in wanted))
        return keys

    def do_dropLinks(self, payload, target=""):
        """Mails, notes, files dropped among the tasks: one new task each, named after it, linked to it. target: where, as for a task."""
        ctx = self.context()
        kind, _, what = str(target).partition(":")
        ctx = {**ctx, **({"due": what} if kind == "day" and what else {"list": what} if kind == "list" else {"section": what} if kind == "sec" and what else
                         {"tags": [what]} if kind == "tag" else {"priority": 1} if kind == "star" else {})}
        wanted = []
        for item in links.decode(payload):
            title = item.get("title") or links.describe(item["url"])["title"]
            if title and links.parse(item["url"])[0] != "task":
                wanted.append(self.mix({"title": title, "links": [{"url": item["url"], "title": title}]}, ctx))
        if wanted and self._store is not None:
            self._does(lambda: [self._add(f) for f in wanted], self.w.count("nAdded", len(wanted)))

    # ---- « Ranger » --------------------------------------------------------------------------------------------------------------------------------------------------
    def undated(self):
        b = self.book
        return b.sort([t for t in b.tasks if not t.get("closed") and not b.day(t) and not b.parent(t) and b.can_edit(t)], "created")[:40]

    def do_tidy(self):
        tasks = self.undated()
        if not tasks:
            self._tell("noUndated")
            return
        if self.ai:
            self.opened.emit("tidy", {"text": self.w.count("tidyReads", len(tasks))})

    def tidy_item(self, x):
        """One proposal, as its line says it."""
        w, t = self.w, self.book.by_key.get(x["key"]) or {}
        l = self.book.lists.get(x.get("list") or "")
        said = [{"i": "arrow", "t": l["name"]}] if l else []
        said += [{"i": "calendar", "t": w.day(x["day"])}] if x.get("day") else []
        said += [{"i": "clock", "t": w.dur(x["minutes"])}] if x.get("minutes") else []
        said += [{"t": "#" + g, "c": "tag"} for g in x.get("tags") or []]
        return {"off": False, **x, "title": t.get("title") or "", "color": self.pages.color(t) if t else INK, "meta": said}

    def do_tidied(self, items):
        """What was kept of the proposals: another list, a day, tags, a length."""
        on = [(self.book.by_key[x["key"]], x) for x in items if not x.get("off") and x["key"] in self.book.by_key]

        def write():
            for t, x in on:
                f = {}
                if x.get("minutes"):
                    f["minutes"] = x["minutes"]
                if x.get("tags"):
                    f["tags"] = [*(t.get("tags") or []), *x["tags"]]
                if x.get("day"):
                    f["due"] = x["day"]
                if f:
                    self._store.edit(t["key"], f)
                l = self.book.lists.get(x.get("list") or "")
                if l and l["href"] != t["list"]:
                    self._move([t], l)
        self._does(write, self.w.count("tidied", len(on)))
