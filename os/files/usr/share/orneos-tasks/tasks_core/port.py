"""Tasks coming in from a file (Todoist, Microsoft To Do, Google Tasks, Reminders, .ics, .csv, .txt), going out to one, and the
page on paper. The reading and the writing of the files are in files.py; the choices are made in the window « import ».
Part of Library (mixin)."""
import html
import threading
import time
import traceback
import urllib.parse
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl

import system
from tasks_core import files, todo
from tasks_core.book import fold, uri_of

FROM = (("todoist", "impTodoist"), ("microsoft", "impMicrosoft"), ("google", "impGoogle"), ("apple", "impApple"), ("file", "impFile"))
COLORS = ("#4F72E8", "#2F9D86", "#B0559D", "#3A93B5", "#F0A202", "#D9512F")
BATCH = 40                       # the window draws between two
NEW, SKIP = "+", "-"
FIELDS = ("title", "notes", "section", "due", "start", "tags", "minutes", "priority", "repeat", "location", "url")


def local(path):
    return QUrl(path).toLocalFile() if str(path).startswith("file:") else str(path)


class Port:
    def _start_port(self):
        self._got = None                 # the tasks read, until they are added
        self._bringing = None            # the import under way

    # ---- in ---------------------------------------------------------------------------------------------------------------
    def do_import(self, paths=None):
        """paths: files dropped on the window, already chosen."""
        w = self.w
        self._got = None
        self.opened.emit("import", {"from": [{"key": k, "label": w.say(t), "how": w.say(t + "How")} for k, t in FROM], "files": [str(p) for p in paths or []]})
        if paths:
            self.do_readFiles(paths)

    def do_readFiles(self, paths):
        """The files chosen, read on a thread → answered("import", {lists: [{name, n, all, into}], found, done, bad})"""
        paths, words, us = [local(p) for p in paths], self.w, self._app.month_first

        def run():
            data, lost = [], []
            for p in paths:
                try:
                    data.append((Path(p).name, Path(p).read_bytes()))
                except OSError:
                    lost.append(Path(p).name)
            try:
                tasks, bad = files.read(data, words, us)
            except Exception:                    # noqa: BLE001 - a file nobody foresaw: said, never a dead window
                traceback.print_exc()
                tasks, bad = [], [n for n, _ in data]
            self._ran.emit(lambda: self._files_read(tasks, bad + lost))
        threading.Thread(target=run, daemon=True).start()

    def _files_read(self, tasks, bad):
        self._got = {}
        for x in tasks:
            self._got.setdefault(x["list"] or self.w.say("listTasks"), []).append(x)
        lists = []
        for name, xs in self._got.items():
            here = next((l for l in self.writables() if fold(l["name"]) == fold(name)), None)
            lists.append({"name": name, "n": sum(1 for x in xs if not x["done"]), "all": len(xs), "into": here["href"] if here else NEW})
        self.answered.emit("import", {"lists": lists, "found": sum(l["n"] for l in lists), "done": sum(l["all"] - l["n"] for l in lists), "bad": bad})

    def read_importFoot(self, into, closed):
        """What the button of the window says for these choices: {n, text, found, done}."""
        n = sum(1 for name, xs in (self._got or {}).items() if into.get(name) != SKIP for x in xs if closed or not x["done"])
        return {"n": n, "text": self.w.count("impGo", n)}

    def menu_importInto(self, now):
        items = [{"label": self.w.say("newList"), "icon": "plus", "value": NEW, "checked": now == NEW}]
        items += [{"label": l["name"], "dot": l["color"] or COLORS[0], "value": l["href"], "checked": now == l["href"]} for l in self.writables()]
        return items + [{"sep": True}, {"label": self.w.say("impSkip"), "icon": "close", "value": SKIP, "checked": now == SKIP}]

    def do_addFiles(self, into, closed):
        """into: {name of a list read: where it goes (href, + a new one, - nowhere)}. answered("importing", {n, of}) as it goes,
        {done: True} at the end."""
        if not self._got or self._store is None or self._bringing:
            return
        wanted = [(name, [x for x in xs if closed or not x["done"]]) for name, xs in self._got.items() if into.get(name) != SKIP]
        wanted, jobs, sections = [(name, xs) for name, xs in wanted if xs], [], {}
        mine = sum(1 for l in self.book.lists.values() if self.book.mine(l))
        for name, xs in wanted:
            href = into.get(name) or NEW
            if href == NEW or href not in self.book.lists:
                href = self._store.create_list(name, COLORS[mine % len(COLORS)])
                mine += 1
            known = {(t.get("title"), t.get("deadline") or "", bool(t.get("closed"))) for t in self._tasks if t["list"] == href}
            up = []
            jobs += [(href, i, x, known, up) for i, x in enumerate(xs)]
            names = [x["section"] for x in xs if x["section"]]
            if names:
                sections[href] = list(dict.fromkeys([*sections.get(href, self.book.sections(href)), *names]))
        self._bringing = {"jobs": jobs, "at": 0, "n": 0, "before": {}, "sections": sections, "last": "", "store": self._store}
        self._bring()

    def _bring(self):
        b = self._bringing
        if self._store is not b["store"]:        # signed out meanwhile
            self._bringing = None
            return
        cut = b["jobs"][b["at"]:b["at"] + BATCH]
        before = self._store.change(lambda: [self._bring_one(b, *job) for job in cut])
        b["before"].update({k: v for k, v in before.items() if k not in b["before"]})
        b["at"] += len(cut)
        self.answered.emit("importing", {"n": b["at"], "of": len(b["jobs"])})
        if b["at"] < len(b["jobs"]):
            QTimer.singleShot(0, self._bring)
        else:
            self._brought(b)

    def _bring_one(self, b, href, i, x, known, up):
        level = min(x["level"], len(up))
        parent = up[level - 1] if level else ""
        if not level and (x["title"], x["due"], bool(x["done"])) in known:      # already here: brought in twice
            up[:] = [None]
            return
        if level and parent is None:             # under one already here: here too
            up[level:] = [None]
            return
        f = {"parent": parent, "sort": i + 1}
        if x.get("ics"):
            key = self._store.add(href, f, ics=x["ics"])
        else:
            f.update({k: x[k] for k in FIELDS if x[k]})
            if f.get("start") and f.get("due") and f["start"][:10] > f["due"][:10]:
                f.pop("start")
            if f.get("repeat") and not f.get("due") and not f.get("start"):
                f["due"] = self.w.today
            if x["done"]:
                f["done_ts"] = todo.epoch(x["done_at"]) if x["done_at"] else int(time.time())
            key = self._store.add(href, f)
        up[level:] = [self._store.task(key)["uid"]]
        b["n"] += 1
        b["last"] = href

    def _brought(self, b):
        self._bringing = self._got = None
        self._reload()
        if b["sections"]:
            self.do_prefs({"sections": {**(self.prefs["sections"] or {}), **{uri_of(h): names for h, names in b["sections"].items()}}})
        if b["before"]:
            self._undo_id += 1
            self._undos[self._undo_id] = (b["before"], None)
            self._last_undo = self._undo_id
            self.said.emit(self.w.count("impAdded", b["n"]), self.w.say("undo"), f"undo:{self._undo_id}")
        else:
            self.said.emit(self.w.count("impAdded", 0), "", "")
        self._changed_here(200)
        self.answered.emit("importing", {"done": True})
        if b["last"]:
            self.do_go({"v": "list", "list": b["last"]})

    # ---- out ------------------------------------------------------------------------------------------------------------------
    def menu_exportAll(self):
        w = self.w
        return [{"label": w.say("exportIcs"), "sub": w.say("exportIcsSub"), "icon": "download", "do": ["exportList", ["", "ics"]]},
                {"label": w.say("exportCsv"), "sub": w.say("exportCsvSub"), "icon": "download", "do": ["exportList", ["", "csv"]]}]

    def do_exportList(self, href, kind):
        """href "": every list."""
        name = self.book.lists[href]["name"] if href in self.book.lists else f"{self.w.say('app')} {self.w.today}"
        self.opened.emit("save", {"name": f"{files.safe_name(name)}.{kind}", "kind": kind, "do": ["saveFile", [[href], [], kind]]})

    def do_exportTask(self, key):
        t = self.book.by_key.get(key)
        if t:                                    # with what is under it
            keys = [key] + [k["key"] for k in self.book.below(t)]
            self.opened.emit("save", {"name": files.safe_name((t.get("title") or self.w.say("untitled"))[:80]) + ".ics", "kind": "ics", "do": ["saveFile", [[], keys, "ics"]]})

    def do_saveFile(self, hrefs, keys, kind, path):
        path = local(path)
        if not path or self._store is None:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        tasks = [t for t in self._tasks if t["key"] in keys or t["list"] in hrefs or hrefs == [""]]
        store, lists = self._store, {l["href"]: l["name"] for l in self._lists}

        def run():
            try:
                if kind == "csv":
                    text = files.to_csv(tasks, lambda h: lists.get(h, ""), self.w)
                else:
                    text = todo.join([(store.task(t["key"]) or {}).get("ics") or "" for t in tasks])
                Path(path).write_text(text, encoding="utf-8", newline="")
                said = (self._app.t["saved_in"].replace("%1", Path(path).name), self._app.t["open_folder"], "folder:" + urllib.parse.quote(str(Path(path).parent)))
            except Exception:                    # noqa: BLE001 - a full disk, a folder that refuses
                traceback.print_exc()
                said = (self._app.t["save_failed"], "", "")
            self._ran.emit(lambda: self.said.emit(*said))
        threading.Thread(target=run, daemon=True).start()

    def do_folder(self, path):
        self._app.openFile(urllib.parse.unquote(path))

    # ---- on paper -----------------------------------------------------------------------------------------------------------------
    def do_print(self):
        """The page shown as a PDF, opened in the reader of the computer: one prints or keeps it from there."""
        from PySide6.QtGui import QFont, QPageSize, QPdfWriter, QTextDocument  # noqa: PLC0415
        folder = system.CACHE / "tasks-print"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for old in folder.glob("*.pdf"):
                old.unlink(missing_ok=True)
            title = str(self._page.get("title") or self.w.say("app"))
            path = folder / f"{files.safe_name(title)[:80]}.pdf"
            doc = QTextDocument()
            font = QFont("Schibsted Grotesk")
            font.setPointSizeF(10.5)
            doc.setDefaultFont(font)
            doc.setHtml(self.paper())
            writer = QPdfWriter(str(path))
            writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            writer.setResolution(144)
            writer.setTitle(title)
            writer.setCreator("Orneos")
            doc.setPageSize(writer.pageLayout().paintRectPixels(144).size().toSizeF())
            doc.print_(writer)
            del writer                           # closes the file
            self._app.openFile(str(path))
        except Exception:                        # noqa: BLE001
            traceback.print_exc()
            self.said.emit(self._app.t["save_failed"], "", "")

    def paper(self):
        """The page shown, as the HTML a QTextDocument lays out."""
        p, out, e = self._page, [], html.escape

        def line(r, small=False):
            meta = "  ".join(m["t"] for m in r.get("meta") or [] if m["t"])
            box = "\u2611" if r.get("done") else "\u2610"
            text = f"<s>{e(r['title'])}</s>" if r.get("done") else f"<b>{e(r['title'])}</b>" if r.get("star") else e(r["title"])
            who = f"  ({e(r['who']['name'])})" if r.get("who") else ""
            pad = 22 * int(r.get("depth") or 0)
            out.append(f"<p style='margin:3px 0 3px {pad}px'><span style='color:{r.get('color') or '#45556E'}'>{box}</span>&nbsp; {text}{who}"
                       + (f"<br><span style='color:#45556E;font-size:8.5pt'>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{e(meta)}</span>" if meta and not small else "") + "</p>")

        def head(text):
            out.append(f"<h3 style='margin:14px 0 4px 0;color:#0F2440'>{e(text)}</h3>")
        out.append(f"<h1 style='margin:0 0 2px 0;color:#0F2440'>{e(str(p.get('title') or ''))}</h1>")
        sub = p.get("sub") or "  ".join(x for x in ((p.get("ring") or {}).get("text"), p.get("load")) if x)
        if sub:
            out.append(f"<p style='margin:0 0 8px 0;color:#45556E'>{e(sub)}</p>")
        if p.get("kind") == "day":
            for ev in self.book.events_of(p["day"]) or []:
                when = "" if ev["day"] else f"{ev['a'] // 60:02d}:{ev['a'] % 60:02d}\u2013{min(ev['b'], 1439) // 60:02d}:{min(ev['b'], 1439) % 60:02d}"
                out.append(f"<p style='margin:2px 0;color:#1A5F7A'>{e(when)}&nbsp; {e(ev['title'] or self.w.say('busy'))}</p>")
        for r in self._rows.rows:
            if r["k"] in ("task", "sub"):
                line(r)
            elif r["k"] in ("head", "done") and r.get("title"):
                head(r["title"])
        for d in p.get("days") or []:
            if "day" in d and (d["tasks"] or d["events"]):
                head(self.w.date(d["day"], weekday=True))
                for ev in d["events"]:
                    out.append(f"<p style='margin:2px 0;color:#1A5F7A'>{e(ev['clock'])}&nbsp; {e(ev['t'])}</p>")
                for r in d["tasks"]:
                    line(r)
        for c in p.get("columns") or []:
            if c["tasks"]:
                head(f"{c['name']} ({c['n']})")
                for r in c["tasks"]:
                    line(r)
        for r in p.get("bars") or []:
            out.append(f"<p style='margin:3px 0'>{e(r['title'])}&nbsp; <span style='color:#45556E'>{e(r['tip'])}</span></p>")
        if p.get("undated"):
            head(self.w.say("noDate"))
            for r in p["undated"]:
                line(r)
        out.append(f"<p style='margin-top:16px;color:#45556E;font-size:8pt'>{e(self.w.say('app'))}, {e(self.w.date(self.w.today, year=True))}</p>")
        return "".join(out)
