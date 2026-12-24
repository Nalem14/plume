"""The lists themselves: made, named, shared, published, ordered, emptied, brought back from the trash; their sections, their
models, one's own smart lists; how each one is sorted and shown; the settings. A part of Library (library.py).

⚠️ The same as nextcloud/apps/orneos_tasks/js/{tasks-lists,tasks-windows,tasks-settings}.js, words and rules.
"""
import json
import re
import urllib.parse
import uuid
from datetime import datetime

from tasks_core import todo
from tasks_core.book import COLLECTIONS, SORTS, TILES, board_of, fold, gap, monday, plus, uri_of
from tasks_core.pages import INK, MANY, MORE, TILE, person
from tasks_core.words import cap

COLORS = ("#4F72E8", "#2F9D86", "#B0559D", "#3A93B5", "#F0A202", "#D9512F", "#7A5AE0", "#5E8C31", "#C2456A", "#6B7890")
MODELS = ("groceries", "trip", "project", "move", "event")
SORT_ICONS = {"default": "inbox", "manual": "drag", "due": "calendar", "start": "play", "priority": "flag", "title": "listBullet", "tags": "tag",
              "created": "history", "modified": "edit", "completed": "done"}
SORT_ORDER = ("default", "manual", "due", "start", "priority", "title", "tags", "created", "modified", "completed")
START = (("day", "today"), ("last", "lastView"), ("week", "week"), ("all", "allTasks"), ("important", "importants"), ("now", "underWay"))
MORNINGS = ("06:00", "06:30", "07:00", "07:30", "08:00", "08:30", "09:00", "09:30", "10:00")
SEP = {"sep": True}


def model(text):
    """« # section », « task ~30 » (minutes): the models of the app, in the texts."""
    section, out = "", []
    for line in text.split("\n"):
        if line.startswith("#"):
            section = line[1:].strip()
            continue
        m = re.search(r"\s*~(\d+)$", line)
        out.append({"title": line[:m.start()] if m else line, "section": section, "minutes": int(m.group(1)) if m else 0, "level": 0, "tags": [],
                    "priority": 0, "day": None})
    return out


class Lists:
    def _start_lists(self):
        self._bin, self._keep_days = {"read": False, "items": []}, 0
        self._mail = None                 # « À faire » of the mails, as the cloud keeps it: {enabled, list}

    # ---- the settings of the account ------------------------------------------------------------------------------------------
    def _wished(self, changed):
        if changed:
            self._rebuild()
            self._soon.start()

    def do_prefs(self, fields):
        if self.wishes:
            self._wished(self.wishes.set_prefs(fields))

    def do_setting(self, key, value):
        """Kept by the Tasks app of the cloud."""
        if self.wishes:
            self._wished(self.wishes.set_setting(key, value))

    def _pref_in(self, name, key, value):
        """One entry of a preference that holds several (the modes, the sections)."""
        self.do_prefs({name: {**(self.prefs[name] or {}), key: value}})

    def _follow_prefs(self, old, new):
        """A list made here got its address in the cloud: what was set for it follows."""
        prefs, fields = self.prefs, {}
        for name in ("sections", "modes"):
            if old in (prefs[name] or {}):
                fields[name] = {new if k == old else k: v for k, v in prefs[name].items()}
        if "l:" + old in (prefs["sorts"] or {}):
            fields["sorts"] = {"l:" + new if k == "l:" + old else k: v for k, v in prefs["sorts"].items()}
        if any(old in (q.get("lists") or []) for q in prefs["smart"] or []):
            fields["smart"] = [{**q, "lists": [new if u == old else u for u in q.get("lists") or []]} for q in prefs["smart"]]
        if fields:
            self.wishes.set_prefs(fields)
        if self.wishes.settings.get("defaultCalendarId") == old:
            self.wishes.set_setting("defaultCalendarId", new)

    # ---- how a page is sorted, shown, filtered -----------------------------------------------------------------------------------
    def _sort(self, view, by, desc=False):
        self._pref_in("sorts", view, {"by": by, "desc": bool(desc)})

    def do_sort(self, view, by, desc=False):
        self._sort(view, by if by in SORTS else "default", desc)

    def menu_sort(self, view=""):
        """The order of a page, then (on the page itself) what is shown of it."""
        w, own, view = self.w, not view, view or self.sort_key()
        by, desc = self.book.sort_of(view)
        out = [{"head": w.say("sortBy")}]
        out += [{"icon": SORT_ICONS[s], "label": w.say("by_" + s), "checked": by == s, "do": ["sort", [view, s, not desc if by == s and s != "manual" else False]]} for s in SORT_ORDER]
        if by != "manual":
            out.append({"icon": "sort", "label": w.say("reversed"), "checked": desc, "do": ["sort", [view, by, not desc]]})
        if own and self.ui.view not in ("day", "week"):
            tags = self.book.tags()
            out += [SEP, {"head": w.say("filter")}, {"icon": "tag", "label": w.say("byTag"), "menu": ["filterTags", []]} if tags else None,
                    {"icon": "user", "label": w.say("givenToMe"), "checked": self.ui.mine, "do": ["filterMine", []]},
                    {"icon": "close", "label": w.say("noFilter"), "do": ["noFilter", []]} if self.ui.tags or self.ui.mine else None]
        return out

    def menu_filterTags(self):
        on = [fold(g) for g in self.ui.tags]
        return [{"icon": "tag", "label": g["tag"], "checked": fold(g["tag"]) in on, "stay": True, "do": ["filterTag", [g["tag"]]]} for g in self.book.tags()[:40]]

    def do_filterTag(self, tag):
        kept = [g for g in self.ui.tags if fold(g) != fold(tag)]
        self.ui.tags = kept if len(kept) < len(self.ui.tags) else [*self.ui.tags, tag]
        self._draw()

    def do_filterMine(self):
        self.ui.mine = not self.ui.mine
        self._draw()

    def do_noFilter(self):
        self.ui.tags, self.ui.mine = [], False
        self._draw()

    def _set_mode(self, uri, mode):
        if self.wishes and mode in ("list", "board", "timeline"):
            self._pref_in("modes", uri, mode)

    def do_mode(self, mode):
        self._set_mode(uri_of(self.ui.list), mode)
        self._draw(True)

    def do_timeline(self, days):
        self.ui.timeline = plus(self.ui.timeline or monday(self.w.today), int(days)) if days else ""
        self._draw()

    def do_more(self, group):
        start = 400 if group == "flat" else 40 if group == "undated" else 100 if self.ui.view == "list" and group[:1] == "c" and "-" not in group else MANY
        self.ui.more[group] = self.ui.more.get(group, start) + MORE
        self._draw()

    def do_showDone(self, key):
        self.ui.done_open ^= {key}
        self._draw()

    def do_fold(self, part):
        """A part of the left column."""
        folded = list(self.prefs["folded"] or [])
        self.do_prefs({"folded": [f for f in folded if f != part] if part in folded else [*folded, part]})

    # ---- the menu of a list -------------------------------------------------------------------------------------------------------
    def _list(self, href):
        return self.book.lists.get(href) or self.book.list_of(uri_of(href))

    def _of_list(self, href):
        return [t for t in self.book.every if t["list"] == href]

    def menu_list(self, href):
        l, w = self._list(href), self.w
        if not l:
            return []
        board, write, mine = board_of(href), not l["readonly"], self.book.mine(l)
        own = [x["href"] for x in self.book.lists.values() if self.book.mine(x) and not board_of(x["href"])]

        def one(icon, label, act, args=None, **more):
            return {"icon": icon, "label": w.say(label), "do": [act, [href] if args is None else args], **more}
        if board:
            out = [one("kanban", "openBoard", "openBoard")]
        else:
            out = [one("edit", "nameColor", "editList") if mine else None, one("people", "share", "share"), one("plus", "newSection", "newSection") if write else None,
                   one("star", "makeDefault", "makeDefault") if write and self.default_list() != href else None,
                   one("chevronUp", "moveUp", "nudgeList", [href, -1]) if mine and own.index(href) > 0 else None,
                   one("chevronDown", "moveDown", "nudgeList", [href, 1]) if mine and own.index(href) < len(own) - 1 else None,
                   one("duplicate", "asTemplate", "askTemplate") if write else None, SEP]
        out += [one("link", "copyListLink", "copyListLink"), one("download", "exportIcs", "exportList", [href, "ics"]), one("download", "exportCsv", "exportList", [href, "csv"]),
                one("pdf", "print", "printList")]
        if write:
            out += [SEP, one("done", "clearDone", "clearDone") if any(t.get("closed") for t in self._of_list(href)) else None]
        if not board:
            out.append(one("trash", "delList" if mine else "leaveList", "askDelList", danger=True))
        return out

    def do_printList(self, href):
        self.do_go({"v": "list", "list": href, "keep": True})
        self.do_print()

    def do_openBoard(self, href=""):
        self._app.openCloud(f"/index.php/apps/kanban/board/{board_of(href or self.ui.list)}")

    def do_copyListLink(self, href):
        self._copy(self.web(self.list_path(href)), self.w.say("linkCopied"))

    def do_askAccess(self):
        l = self._list(self.ui.list)
        if l:
            self._copy(self.web(self.list_path(l["href"])), self.w.say("askAccessCopied", n=l.get("owner") or l.get("owner_uid") or ""))

    def do_makeDefault(self, href):
        l = self._list(href)
        if l:
            self.do_setting("defaultCalendarId", uri_of(l["href"]))
            self._tell("isDefault", l=l["name"])

    def do_clearDone(self, href=""):
        done = [t["key"] for t in self._of_list(href or self.ui.list) if t.get("closed")]
        if done:
            self.opened.emit("confirm", {"title": self.w.say("clearDone"), "text": self.w.count("clearDoneText", len(done)), "label": self.w.say("delete"), "danger": True,
                                         "do": ["remove", [done]]})

    def do_addIn(self, section="", status="", day=""):
        """A task to add in a column of a board, a section, a day of the week."""
        ctx = {"list": self.ui.list} if self.ui.view == "list" else {}
        if section:
            ctx["section"] = section
        if status == "IN-PROCESS":
            ctx["status"] = status
        if day:
            ctx["due"] = day
        self.opened.emit("add", {"text": "", "ctx": ctx})

    # ---- a list: its name, its colour, its order ---------------------------------------------------------------------------------------
    def _models(self):
        return [{"name": self.w.say("tpl_" + m), "own": False, "tasks": model(self.w.say(f"tpl_{m}_tasks"))} for m in MODELS] \
            + [{"name": x.get("name") or "", "own": True, "tasks": x.get("tasks") or []} for x in self.prefs["templates"] or []]

    def _new_color(self):
        return COLORS[sum(1 for l in self.book.all_lists if self.book.mine(l) and not board_of(l["href"])) % len(COLORS)]

    def do_newList(self, name="", then=None):
        """then: what to do with the list made, its address given last."""
        self.opened.emit("list", {"href": "", "name": name, "color": self._new_color(), "models": self._models(), "then": then})

    def do_editList(self, href):
        l = self._list(href)
        if l:
            self.opened.emit("list", {"href": l["href"], "name": l["name"], "color": l["color"] or INK, "models": []})

    def read_model(self, tasks):
        """What a model holds, by section."""
        out, section = [], ""
        for x in tasks:
            if x.get("section") and x["section"] != section:
                section = x["section"]
                out.append({"head": section})
            out.append({"text": x["title"], "level": int(x.get("level") or 0), "dur": self.w.dur(x["minutes"]) if x.get("minutes") else ""})
        return out

    def read_nameTaken(self, href, name):
        return any(l["href"] != href and self.book.mine(l) and not board_of(l["href"]) and fold(l["name"]) == fold(name.strip()) for l in self.book.all_lists)

    def do_saveList(self, href, name, color, tasks=None, then=None):
        """A list made or changed. tasks: those of the model chosen."""
        name = " ".join(str(name).split())
        if not name or self._store is None:
            return
        if href:
            self._store.edit_list(href, name, color)
            self._changed_here()
            return
        made = self._store.create_list(name, color)
        self._reload()
        if tasks:
            self._pour(made, tasks)
        self._changed_here()
        if then:
            getattr(self, "do_" + then[0])(*then[1], made)
        else:
            self.do_go({"v": "list", "list": made})

    def _pour(self, href, tasks):
        up = []

        def write():
            for i, x in enumerate(tasks):
                level = int(x.get("level") or 0)
                f = {"title": x["title"], "section": x.get("section") or "", "minutes": x.get("minutes") or 0, "tags": x.get("tags") or [], "priority": x.get("priority") or 0, "sort": i + 1}
                if x.get("day") is not None:
                    f["due"] = plus(self.w.today, x["day"])
                if level and len(up) >= level:
                    f["parent"] = up[level - 1]
                key = self._store.add(href, f)
                up[level:] = [self._store.task(key)["uid"]]
        self._does(write)
        secs = list(dict.fromkeys(x["section"] for x in tasks if x.get("section")))
        if secs:
            self._pref_in("sections", uri_of(href), secs)

    def do_askTemplate(self, href):
        l = self._list(href)
        if l:
            self.opened.emit("ask", {"title": self.w.say("asTemplate"), "text": self.w.say("templateLead"), "value": l["name"], "do": ["saveTemplate", [href]]})

    def do_saveTemplate(self, href, name):
        now, secs, out = self.w.today, ["", *self.book.sections(href)], []

        def go(t, level):
            due = t.get("deadline") or ""
            out.append({"title": t.get("title") or "", "section": t.get("section") or "", "minutes": t.get("minutes") or 0, "level": level,
                        "day": gap(now, due[:10]) if due and due >= now else None, "tags": t.get("tags") or [], "priority": t.get("priority") or 0})
            if level < 5:
                for k in self.book.kids(t):
                    go(k, level + 1)
        top = [t for t in self._of_list(href) if not self.book.parent(t) and not t.get("closed")]
        for t in sorted(top, key=lambda t: (secs.index(t["section"]) if t.get("section") in secs else 0, *self.book.manual(t))):
            go(t, 0)
        if not out:
            self._tell("templateEmpty")
            return
        self.do_prefs({"templates": [x for x in self.prefs["templates"] or [] if x.get("name") != name] + [{"name": name, "tasks": out[:200]}]})
        self._tell("templateSaved")

    def do_delTemplate(self, name):
        self.do_prefs({"templates": [x for x in self.prefs["templates"] or [] if x.get("name") != name]})

    def _order_lists(self, hrefs):
        self._store.reorder_lists(hrefs)
        self._changed_here()

    def _own_lists(self):
        return [l["href"] for l in self.book.all_lists if self.book.mine(l) and not board_of(l["href"])]

    def do_nudgeList(self, href, step):
        own = self._own_lists()
        if href in own:
            i = own.index(href)
            j = max(0, min(len(own) - 1, i + int(step)))
            if i != j:
                own.insert(j, own.pop(i))
                self._order_lists(own)

    def do_dropList(self, href, before="", after=False):
        """A list dragged in the left column, beside another one."""
        own = self._own_lists()
        if href not in own or before == href:
            return
        own.remove(href)
        own.insert(own.index(before) + (1 if after else 0) if before in own else len(own), href)
        self._order_lists(own)

    def do_askDelList(self, href):
        l = self._list(href)
        if not l:
            return
        mine, n = self.book.mine(l), len(self._of_list(href))
        self.opened.emit("confirm", {"title": self.w.say("delList" if mine else "leaveList"), "label": self.w.say("delete" if mine else "leave"), "danger": True,
                                     "text": self.w.count("delListText", n, l=l["name"]) if mine else self.w.say("leaveListText", l=l["name"]), "do": ["delList", [href]]})

    def do_delList(self, href):
        l = self._list(href)
        if not l or self._store is None:
            return
        if self.ui.view == "list" and self.ui.list == l["href"]:
            self.do_go({"v": "day"})
        mine, fresh = self.book.mine(l), l["href"].startswith("local:")
        self._store.delete_list(l["href"])
        self._changed_here()
        self.said.emit(self.w.say("listDeleted" if mine else "listLeft", l=l["name"]), self.w.say("undo") if mine and not fresh else "", "unlist:" + l["href"])

    def do_unlist(self, href):
        """« Annuler » a list deleted: kept when the cloud was not told yet, else taken out of its trash."""
        store = self._store
        if store is None:
            return
        if store.keep_list(href):
            self._changed_here(200)
            return
        uri = uri_of(href)

        def job(client):
            found = next((x for x in client.trash(self._home()) if x["list"] and uri_of(x["href"]) == uri), None)
            if found:
                client.restore(self._home(), found["href"])
        self.later(job, lambda _: self.refresh(), lambda e: self.said.emit(self.why(e), "", ""), pool=True)

    # ---- sections ----------------------------------------------------------------------------------------------------------------------------
    def _set_sections(self, href, names):
        self._pref_in("sections", uri_of(href), names)

    def _add_section(self, href, name):
        name = " ".join(str(name).split())
        if name and name not in self.book.sections(href):
            self._set_sections(href, [*self.book.sections(href), name])
        return name

    def do_newSection(self, href="", keys=None):
        """keys: the tasks to put in it."""
        href = href or self.ui.list
        if keys is None and (self.ui.view != "list" or self.ui.list != href):
            self.do_go({"v": "list", "list": href})
        self.opened.emit("ask", {"title": self.w.say("newSection"), "value": "", "hint": self.w.say("sectionName"), "label": self.w.say("create"),
                                 "do": ["addSection", [href, keys or []]]})

    def do_addSection(self, href, keys, name):
        name = self._add_section(href, name)
        if name and keys:
            self.do_section(keys, name)

    def menu_section(self, href, name):
        w, all_ = self.w, self.book.sections(href)
        i = all_.index(name) if name in all_ else 0
        return [{"icon": "edit", "label": w.say("rename"), "do": ["askSection", [href, name]]},
                {"icon": "chevronUp", "label": w.say("moveUp"), "do": ["moveSection", [href, name, -1]]} if i else None,
                {"icon": "chevronDown", "label": w.say("moveDown"), "do": ["moveSection", [href, name, 1]]} if i < len(all_) - 1 else None,
                {"icon": "trash", "label": w.say("delSection"), "sub": w.say("delSectionSub"), "danger": True, "do": ["delSection", [href, name]]}]

    def do_askSection(self, href, name):
        self.opened.emit("ask", {"title": self.w.say("rename"), "value": name, "hint": self.w.say("sectionName"), "do": ["renameSection", [href, name]]})

    def _in_section(self, href, name):
        return [t for t in self._of_list(href) if t.get("section") == name]

    def do_renameSection(self, href, old, new):
        new, all_ = " ".join(str(new).split()), self.book.sections(href)
        if new and new != old and new not in all_:
            tasks = self._in_section(href, old)
            self._set_sections(href, [new if s == old else s for s in all_])
            self._does(lambda: [self._store.edit(t["key"], {"section": new}) for t in tasks])

    def do_moveSection(self, href, name, step):
        all_ = list(self.book.sections(href))
        if name in all_:
            i = all_.index(name)
            all_.insert(max(0, i + int(step)), all_.pop(i))
            self._set_sections(href, all_)

    def do_delSection(self, href, name):
        all_, tasks = list(self.book.sections(href)), self._in_section(href, name)
        self._set_sections(href, [s for s in all_ if s != name])
        n = self._does(lambda: [self._store.edit(t["key"], {"section": ""}) for t in tasks], self.w.say("sectionGone"))
        if n:
            self._with_undo(n, lambda: self._set_sections(href, all_))
        else:
            self.said.emit(self.w.say("sectionGone"), self.w.say("undo"), "sections:" + json.dumps([href, all_]))

    def do_sections(self, kept):
        """« Annuler » of an empty section deleted."""
        self._set_sections(*json.loads(kept))

    # ---- sharing ------------------------------------------------------------------------------------------------------------------------------------
    def do_share(self, href=""):
        l = self._list(href or self.ui.list)
        if l:
            self.opened.emit("share", {"href": l["href"]})

    def read_share(self, href):
        l, w = self._list(href), self.w
        if not l:
            return {}
        owner = person(self.me, self.book.my_name) if self.book.mine(l) else person(l.get("owner_uid") or l.get("owner") or "?", l.get("owner"))
        return {"href": l["href"], "title": w.say("shareName", l=l["name"]), "mine": self.book.mine(l), "owner": owner, "note": w.say("sharedNote", n=owner["name"]),
                "public": self.web("p/" + l["public"]) if l.get("public") else "",
                "members": [{**person(s["id"] if s.get("type") == "user" else f"{s.get('type')}/{s['id']}", s.get("name")), "principal": s["principal"], "group": s.get("type") != "user",
                             "sub": self._share_kind(s.get("type")), "write": not s.get("readOnly"), "right": w.say("canRead" if s.get("readOnly") else "canEdit")} for s in l.get("shares") or []]}

    def _share_kind(self, kind):
        return "" if kind == "user" else self.w.say("aGroup" if kind == "group" else "aTeam")

    def menu_right(self, href, principal, write):
        w = self.w
        return [{"icon": "edit", "label": w.say("canEdit"), "checked": write, "do": ["shareWith", [href, principal, True]]},
                {"icon": "eye", "label": w.say("canRead"), "checked": not write, "do": ["shareWith", [href, principal, False]]}, SEP,
                {"icon": "close", "label": w.say("unshare"), "danger": True, "do": ["unshare", [href, principal]]}]

    def _shared(self, href, job):
        """A change of the sharing, in the cloud at once: nothing of it can wait for the network."""
        if href.startswith("local:"):
            self.refresh()
            self._tell("errOffline" if not self._online else "syncing")
            self.answered.emit("share", {"href": href})
            return
        store = self._store

        def done(_):
            if store is self._store:
                self.refresh()
            self.answered.emit("share", {"href": href})

        def failed(error):
            self.said.emit(self.why(error), "", "")
            self.answered.emit("share", {"href": href})
        self.later(job, done, failed, pool=True)

    def do_shareWith(self, href, principal, write=True):
        self._shared(href, lambda c: c.share(href, principal, not write))

    def do_unshare(self, href, principal):
        self._shared(href, lambda c: c.unshare(href, principal))

    def do_publish(self, href, on):
        self._shared(href, lambda c: c.publish(href, bool(on)))

    def do_copyText(self, text):
        self._copy(text, self.w.say("linkCopied"))

    def do_sharees(self, href, text):
        """Accounts, groups and teams for these words (the cloud's own search, so its rules of who sees whom)."""
        text = text.strip()
        if len(text) < 2:
            self.answered.emit("sharees", {"q": text, "found": []})
            return
        base = "/ocs/v2.php/apps/files_sharing/api/v1/sharees?format=json&perPage=12&lookup=false&search=" + urllib.parse.quote(text, safe="")

        def job(_client):
            out, seen = [], set()
            for kinds, more in ((("users", "groups"), "&itemType=file&shareType[]=0&shareType[]=1"), (("circles",), "&itemType=principals")):
                status, body = self.call("GET", base + more)
                data = ((body or {}).get("ocs") or {}).get("data") if status == 200 and isinstance(body, dict) else None
                if not isinstance(data, dict):
                    continue
                for part in (data.get("exact") or {}, data):
                    for kind in kinds:
                        for x in (part.get(kind) if isinstance(part, dict) else None) or []:
                            ref = str((x.get("value") or {}).get("shareWith") or "")
                            principal = f"principals/{kind}/{urllib.parse.quote(ref, safe='')}"
                            if not ref or principal in seen or kind == "users" and ref == self.me:
                                continue
                            seen.add(principal)
                            type_ = kind[:-1]
                            out.append({**person(ref if kind == "users" else f"{type_}/{ref}", x.get("label") or ref), "principal": principal, "group": kind != "users", "type": type_, "ref": ref,
                                        "sub": self._share_kind(type_) or x.get("shareWithDisplayNameUnique") or ""})
            return out

        def got(found):
            l = self._list(href) or {}
            has = {(s.get("type"), s["id"]) for s in l.get("shares") or []}
            self.answered.emit("sharees", {"q": text, "found": [x for x in found if (x["type"], x["ref"]) not in has]})
        self.later(job, got, lambda e: self.answered.emit("sharees", {"q": text, "found": [], "error": self.why(e)}))

    # ---- one's own smart lists ---------------------------------------------------------------------------------------------------------------------------
    def do_newSmart(self):
        self.opened.emit("smart", {"fresh": True, "q": {"id": uuid.uuid4().hex[:12], "name": "", "color": "", "lists": [], "tags": [], "match": "all", "due": "", "priority": 0,
                                                       "minutes": 0, "who": "", "text": "", "flagged": False}})

    def do_editSmart(self, id_=""):
        q = next((q for q in self.prefs["smart"] or [] if q["id"] == (id_ or self.ui.smart)), None)
        if q:
            self.opened.emit("smart", {"fresh": False, "q": {"color": "", "lists": [], "tags": [], "match": "all", "due": "", "priority": 0, "minutes": 0, "who": "", "text": "", "flagged": False, **q}})

    def menu_smart(self, id_):
        return [{"icon": "edit", "label": self.w.say("editSmart"), "do": ["editSmart", [id_]]}, {"icon": "sort", "label": self.w.say("sortBy"), "menu": ["sort", ["s:" + id_]]}, SEP,
                {"icon": "trash", "label": self.w.say("delSmart"), "danger": True, "do": ["delSmart", [id_]]}]

    def read_smart(self, q):
        """What the window says of it: the choices of each field and how many tasks fit."""
        w, any_ = self.w, self.w.say("whatever")
        lists = [l for l in self.book.lists.values()]
        return {"fit": w.count("nFit", sum(1 for t in self.book.tasks if not t.get("closed") and self.book.fits(t, q))),
                "lists": [{"value": uri_of(l["href"]), "label": l["name"], "dot": l["color"] or INK, "checked": uri_of(l["href"]) in q["lists"]} for l in lists],
                "listsText": w.both([(self.book.list_of(u) or {"name": u})["name"] for u in q["lists"]]) if q["lists"] else w.say("allLists"),
                "tags": [{"value": g["tag"], "label": g["tag"], "icon": "tag", "checked": g["tag"] in q["tags"]} for g in self.book.tags()[:40]] or [{"head": w.say("noTags")}],
                "tagsText": "  ".join("#" + g for g in q["tags"]) or any_,
                "due": [{"value": v, "text": t} for v, t in (("", any_), ("late", w.say("late")), ("now", w.say("canStart")), ("today", w.say("today")), ("week", w.say("in7Days")),
                                                             ("month", w.say("in30Days")), ("some", w.say("withDate")), ("none", w.say("noDate")))],
                "minutes": [{"value": 0, "text": any_}, *({"value": m, "text": w.say("orLess", d=w.dur(m))} for m in (5, 10, 15, 30, 45, 60, 120))],
                "priority": [{"value": 0, "text": any_}, {"value": 1, "text": w.say("prioHigh")}, {"value": 5, "text": w.say("prioMidUp")}, {"value": 9, "text": w.say("prioAny")}],
                "who": [{"value": "", "text": any_}, *({"value": p["id"], "text": w.say("you") if p["id"] == self.me else p["name"]} for p in self.book.people())],
                "match": [{"value": "all", "text": w.say("matchAll")}, {"value": "any", "text": w.say("matchAny")}]}

    def do_saveSmart(self, q):
        q = {**q, "name": " ".join(str(q.get("name") or "").split())}
        if not q["name"]:
            return
        kept = list(self.prefs["smart"] or [])
        self.do_prefs({"smart": [q if x["id"] == q["id"] else x for x in kept] if any(x["id"] == q["id"] for x in kept) else [*kept, q]})
        self.do_go({"v": "smart", "smart": q["id"]})

    def do_delSmart(self, id_):
        kept = list(self.prefs["smart"] or [])
        self._smart_was = kept
        self.do_prefs({"smart": [x for x in kept if x["id"] != id_]})
        if self.ui.view == "smart" and self.ui.smart == id_:
            self.do_go({"v": "all"})
        self.said.emit(self.w.say("smartGone"), self.w.say("undo"), "smartBack:")

    def do_smartBack(self):
        self.do_prefs({"smart": self._smart_was})

    # ---- the trash --------------------------------------------------------------------------------------------------------------------------------------------
    def _home(self):
        return self._store.meta("home")

    def _bin_lead(self):
        return self.w.count("trashKeep", self._keep_days) if self._keep_days else self.w.say("trashLead")

    def do_readBin(self):
        store = self._store
        if store is None:
            return
        self._bin = {"read": False, "items": self._bin["items"]}
        self.binChanged.emit()

        def job(client):
            home = self._home()
            if not home:
                home, _ = client.homes()
            items = client.trash(home)
            self._keep_days = client.keep_days or self._keep_days
            return items

        def got(items):
            if store is self._store:
                names = {uri_of(l["href"]): l["name"] for l in self.book.all_lists}
                self._bin = {"read": True, "items": [{
                    "href": x["href"], "list": x["list"], "title": x["title"] or self.w.say("untitled"),
                    "name": self.w.say("listNamed", l=x["title"]) if x["list"] else x["title"] or self.w.say("untitled"),
                    "sub": ("" if x["list"] else (names.get(x["from"]) or x["from"]) + ", ") + self.w.say("deletedOn", d=self.w.moment(todo.stamp_of(datetime.fromtimestamp(x["at"])), True))}
                    for x in items]}
                self.binChanged.emit()

        def failed(error):
            self._bin = {"read": True, "items": self._bin["items"], "error": self.why(error)}
            self.binChanged.emit()
            self.said.emit(self.why(error), "", "")
        self.later(job, got, failed, pool=True)

    def _off_bin(self, href):
        self._bin = {**self._bin, "items": [x for x in self._bin["items"] if x["href"] != href]}
        self.binChanged.emit()

    def do_restore(self, href):
        def done(_):
            self._off_bin(href)
            self._tell("restored")
            self.refresh()
        self.later(lambda c: c.restore(self._home(), href), done, lambda e: self.said.emit(self.why(e), "", ""), pool=True)

    def do_askPurge(self, href):
        x = next((x for x in self._bin["items"] if x["href"] == href), None)
        if x:
            self.opened.emit("confirm", {"title": self.w.say("delForever"), "text": self.w.say("delForeverText", t=x["title"]), "label": self.w.say("delete"), "danger": True, "do": ["purge", [[href]]]})

    def do_askEmptyBin(self):
        items = self._bin["items"]
        if items:
            self.opened.emit("confirm", {"title": self.w.say("emptyBin"), "text": self.w.count("emptyBinText", len(items)), "label": self.w.say("emptyBin"), "danger": True,
                                         "do": ["purge", [[x["href"] for x in items]]]})

    def do_purge(self, hrefs):
        """Gone for good, one after the other: what the cloud refuses stays shown."""
        items = [x for x in self._bin["items"] if x["href"] in hrefs]

        def job(client):
            for x in items:
                client.purge(x["href"], x["list"])
                self._ran.emit(lambda h=x["href"]: self._off_bin(h))
        self.later(job, None, lambda e: self.said.emit(self.why(e), "", ""), pool=True)

    # ---- the settings page ---------------------------------------------------------------------------------------------------------------------------------------
    def _tile_mode(self, tile):
        return self.wishes.mode(tile) if self.wishes else 1

    @staticmethod
    def _hour(m):
        return f"{int(m)}:00"

    def _day_name(self, n):
        return cap(self.w.weekday(plus("2024-01-07", int(n))))

    def _all_day(self):
        return str(self.book.settings.get("allDay") or "").lower() in ("1", "true")

    def do_readMailTodos(self):
        def got(answer):
            status, body = answer
            if status == 200 and isinstance(body, dict):
                self._mail = {"enabled": bool(body.get("enabled")), "list": str(body.get("list") or "")}
                self.changed.emit()
        self.later(lambda _c: self.call("GET", "/index.php/apps/orneos/api/mail-todos/settings"), got)

    def do_mailTodos(self, fields):
        """The mails « À faire »: on or off, and the list they go to. The cloud's, for every device."""
        def got(answer):
            status, body = answer
            if status == 200 and isinstance(body, dict):
                self._mail = {"enabled": bool(body.get("enabled")), "list": str(body.get("list") or "")}
                self.changed.emit()
                self.refresh()
            else:
                self._tell("errOffline" if status == 0 else "errFailed")
                self.changed.emit()
        self.later(lambda _c: self.call("PUT", "/index.php/apps/orneos/api/mail-todos/settings", fields), got)

    def read_settings(self):
        """[{id, title, rows: [{label, sub, value, menu | on, do | button, icon, do}]}]"""
        w, p, app = self.w, self.prefs, self._app
        default = self.book.lists.get(self.default_list()) or {}

        def pick(label, sub, value, *menu):
            return {"label": w.say(label), "sub": w.say(sub) if sub else "", "value": value, "menu": list(menu)}

        def switch(key, label, sub=""):
            return {"label": w.say(label), "sub": w.say(sub) if sub else "", "switch": True, "on": bool(p[key]), "do": ["prefs", [{key: not p[key]}]]}

        def here(key, label, sub=""):
            """A choice of this computer only."""
            return {"label": app.t[label], "sub": app.t[sub] if sub else "", "switch": True, "on": bool(app.pref(key)), "do": ["here", [key, not app.pref(key)]]}

        def button(label, sub, icon, text, act, *args):
            return {"label": w.say(label), "sub": sub, "button": w.say(text), "icon": icon, "do": [act, list(args)]}
        start = dict(START)
        out = [{"id": "daily", "title": w.say("setDaily"), "rows": [
            pick("setStart", "", w.say(start.get(p["start"], "today")), "setting", ["start"]), pick("setDefault", "setDefaultSub", default.get("name") or w.say("none"), "defaultList", []),
            pick("setMinutes", "setMinutesSub", w.dur(p["minutes"]), "setting", ["minutes"]),
            {"label": w.say("setHours"), "sub": w.say("setHoursSub"), "value": self._hour(p["from"]), "menu": ["setting", ["from"]], "value2": self._hour(p["to"]), "menu2": ["setting", ["to"]]},
            {"label": w.say("setAllDay"), "sub": w.say("setAllDaySub"), "switch": True, "on": self._all_day(), "do": ["setting", ["allDay", not self._all_day()]]},
            switch("realDates", "setReal", "setRealSub"), switch("rule", "setRule", "setRuleSub"), switch("sound", "setSound")]}]
        modes = {0: "colHidden", 1: "colShown", 2: "colAuto"}
        out.append({"id": "side", "title": w.say("setSide"), "rows": [
            *({"label": w.say(TILE[t][0]), "sub": "", "value": w.say(modes[self._tile_mode(t)]), "menu": ["tile", [t]]} for t in self.pages.tiles()), switch("kanban", "setKanban", "setKanbanSub")]})
        out.append({"id": "remind", "title": w.say("reminders"), "rows": [
            here("notify", "notify", "notify_lead"), here("badge", "badge"), switch("remind", "setRemind", "setRemindSub"), switch("autoRemind", "setAuto", "setAutoSub"),
            switch("remindMail", "setMail", "setMailSub"), pick("setMorning", "setMorningSub", p["morning"].lstrip("0") if p["morning"] else w.say("never"), "setting", ["morning"]),
            pick("review", "setReviewSub", w.say("never") if p["review"] < 0 else self._day_name(p["review"]), "setting", ["review"])]})
        shown, mail = len(self.book.shown_agendas()), self._mail
        apps = [pick("agendasShown", "setAgendasSub", w.count("nAgendas", shown), "agendas", [])] if self.book.agendas else []
        if mail:
            apps.append({"label": w.say("setTodos"), "sub": w.say("setTodosSub"), "switch": True, "on": mail["enabled"], "do": ["mailTodos", [{"enabled": not mail["enabled"]}]]})
            if mail["enabled"]:
                apps.append(pick("setTodosList", "", (self.book.list_of(mail["list"]) or default or {"name": w.say("none")})["name"], "mailList", []))
        if apps:
            out.append({"id": "apps", "title": w.say("setApps"), "rows": apps})
        out.append({"id": "data", "title": w.say("setData"), "rows": [
            button("importTitle", w.say("setImportSub"), "import", "choose", "import"), {**button("exportAll", w.say("exportAllSub"), "export", "download", ""), "menu": ["exportAll", []]},
            button("trash", self._bin_lead(), "trash", "open", "go", {"v": "trash"})]})
        return out

    def do_here(self, key, value):
        self._app.setPref(key, value)
        self.changed.emit()
        if key == "badge":
            self.badge.emit(self.pages.counts()["day"])

    def menu_setting(self, key):
        w, p = self.w, self.prefs
        values = {"start": [(k, w.say(t)) for k, t in START], "minutes": [(m, w.dur(m)) for m in (5, 10, 15, 20, 30, 45, 60, 90, 120)], "from": [(h, self._hour(h)) for h in range(5, 13)],
                  "to": [(h, self._hour(h)) for h in range(16, 25)], "morning": [("", w.say("never")), *((h, h.lstrip("0")) for h in MORNINGS)],
                  "review": [(-1, w.say("never")), *((n, self._day_name(n)) for n in (1, 2, 3, 4, 5, 6, 0))]}[key]
        return [{"label": label, "checked": p[key] == v, "do": ["prefs", [{key: v}]]} for v, label in values]

    def menu_defaultList(self):
        now = self.default_list()
        return [{"dot": l["color"] or INK, "label": l["name"], "checked": l["href"] == now, "do": ["setting", ["defaultCalendarId", uri_of(l["href"])]]} for l in self.writables()]

    def menu_mailList(self):
        now = (self._mail or {}).get("list")
        return [{"dot": l["color"] or INK, "label": l["name"], "checked": uri_of(l["href"]) == now, "do": ["mailTodos", [{"list": uri_of(l["href"])}]]} for l in self.writables()]

    def menu_tile(self, tile):
        """A card of the left column: shown, only when it holds something, hidden; its place."""
        w, order, now = self.w, self.pages.tiles(), self._tile_mode(tile)
        i = order.index(tile)
        return [{"icon": icon, "label": w.say(label), "sub": w.say("colAutoSub") if mode == 2 else "", "checked": now == mode, "do": ["tile", [tile, mode]]}
                for mode, label, icon in ((1, "colShown", "eye"), (2, "colAuto", "sort"), (0, "colHidden", "eyeOff"))] \
            + [SEP, {"icon": "chevronUp", "label": w.say("moveUp"), "do": ["moveTile", [tile, -1]]} if i else None,
               {"icon": "chevronDown", "label": w.say("moveDown"), "do": ["moveTile", [tile, 1]]} if i < len(order) - 1 else None]

    def do_tile(self, tile, mode):
        if self.wishes and tile in TILES:
            self._wished(self.wishes.set_mode(tile, int(mode)))

    def do_moveTile(self, tile, step):
        order = list(self.pages.tiles())
        i = order.index(tile)
        order.insert(max(0, i + int(step)), order.pop(i))
        self.do_prefs({"tiles": [COLLECTIONS[t] for t in order]})
