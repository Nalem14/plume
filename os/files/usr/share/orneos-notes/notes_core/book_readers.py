"""The readers of a book: each one has a link to a draft that no longer moves (the cloud serves its page), and what they say of it comes back here, gathered by passage and found
again in the text of today (js/livre-readers.js, lib/Service/Readers.php). What was last received stays on this computer with the notes."""
import json
import re
import time
from datetime import date

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from notes_core import book_ai as A, book_ask as W, book_draft as D, book_model as M, book_text as T, book_time as Z
from notes_core.api import ApiError
from notes_core.book_checks import locate
from notes_core.book_groups import GOOD, MOODS, digest, groups, of_scene
from notes_core.book_js import squash, whole_number
from notes_core.book_time import t, tn
from qmlvalue import js_property

EVERY = 61000



def day(iso):
    """« 1er février »"""
    m = re.match(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", str(iso or ""))
    if not m:
        return ""
    n = int(m[3])
    return f"{'1er' if n == 1 and Z.LANG == 0 else n}{'.' if Z.LANG == 2 else ''} {Z.MONTHS[Z.LANG][int(m[2]) - 1]}"


class BookReaders(QObject):
    changed = Signal()
    ready = Signal("QVariantMap")           # a link was made: {name, email, link, subject, body}
    refused = Signal(str)                   # the invitation could not be made, why

    def __init__(self, books, app, library):
        super().__init__(books)
        self._b, self._app, self._notes = books, app, library
        self._data, self._asked, self._grouped = {}, {}, None
        self._every = QTimer(self, interval=EVERY)
        self._every.timeout.connect(lambda: self.load(False))
        books.changed.connect(self._look)
        self._for = ""

    @property
    def _k(self):
        return self._b._k

    def _key(self):
        return self._k.data().get("key") if self._k is not None and self._k.n is not None else ""

    def _look(self):
        self._grouped = None
        key = self._key()
        if key != self._for:
            self._for = key
            self.changed.emit()
            if key:
                self.load(False)
        elif key and self._box()["remarks"]:
            self.changed.emit()                  # the text changed: what they quote may be elsewhere

    def _box(self):
        key = self._key()
        if key and key not in self._data:
            try:
                d = json.loads(self._notes._store.meta("readers-" + key) or "{}")
            except ValueError:
                d = {}
            self._data[key] = {"readers": d.get("readers") or [], "remarks": d.get("remarks") or [], "off": ""}
        return self._data.get(key) or {"readers": [], "remarks": [], "off": ""}

    def _store(self, key, d):
        self._data[key] = d
        self._notes._store.set_meta("readers-" + key, json.dumps({"readers": d["readers"], "remarks": d["remarks"]}, ensure_ascii=False))
        self._grouped = None
        self.changed.emit()
        self._b.ornis.foundChanged.emit()        # the margins

    def _call(self, method, path, body, then, failed):
        """A request behind, its answer here"""
        api = self._notes.api()

        def run():
            try:
                if api is None:
                    raise ApiError(0, "offline")
                r = api.mine(method, "/books/" + path, body)
            except ApiError as error:
                self._notes._ran.emit(lambda: failed(error))
            except Exception:  # noqa: BLE001 - an answer that is not one
                self._notes._ran.emit(lambda: failed(ApiError(502)))
            else:
                self._notes._ran.emit(lambda: then(r))
        self._notes._fetch.submit(run)

    def _why(self, error):
        self._b.told.emit(t("orOffline" if error.status == 0 else "errFailed"), 0)

    # ---- what the cloud has --------------------------------------------------------------------------------------------------------------------------------------
    @Slot(bool)
    def load(self, now):
        """Asked again after a minute, or now; what this computer kept until then. Never fails: « off » says why"""
        key = self._key()
        if not key or not isinstance(self._k.n.id, int) or not self._notes._store:
            return
        at = self._asked.get(key, 0)
        if not now and time.time() - at < 60:
            return
        self._asked[key] = time.time()

        def then(d):
            box = self._data.get(key) or self._box()
            if not isinstance(d, dict) or [box["readers"], box["remarks"]] == [d.get("readers"), d.get("remarks")] and not box["off"]:
                return
            self._store(key, {"readers": d.get("readers") or [], "remarks": d.get("remarks") or [], "off": ""})

        def failed(error):
            self._asked[key] = 0
            box, off = self._data.get(key) or self._box(), "rdOffline" if error.status == 0 else "rdOff"
            if box["off"] != off:
                box["off"] = off
                self.changed.emit()
        self._call("GET", key + "/readers", None, then, failed)

    @Slot(bool)
    def watch(self, on):
        """While one looks at them"""
        if on:
            self._every.start()
            self.load(True)
        else:
            self._every.stop()

    def forget(self, key):
        """A book deleted: its links with it"""
        self._data.pop(key, None)
        self._call("DELETE", key + "/readers", None, lambda r: None, lambda e: None)

    def link(self, r):
        server = self._notes._server().rstrip("/")
        return f"{server}/index.php/apps/orneos_notes/r/{r['token']}"

    # ---- what is shown -------------------------------------------------------------------------------------------------------------------------------------------------
    def _groups(self):
        if self._grouped is None and self._k is not None:
            self._grouped = groups(self._k, self._box())
        return self._grouped or []

    @js_property(notify=changed)
    def head(self):
        """{count: what waits, readers: how many, off, todo}"""
        if self._k is None or self._k.n is None:
            return {"count": 0, "readers": 0, "off": "", "todo": {}}
        box = self._box()
        left = [g for g in self._groups() if not g["state"]]
        n = sum(not m["state"] for g in left for m in g["remarks"])
        return {"count": len(left), "readers": len(box["readers"]), "off": t(box["off"]) if box["off"] else "", "shut": box["off"] == "rdOff" and not box["readers"],
                "todo": {"text": tn("rdTodos", n), "sub": t("rdTodos_s", n=len(left)) if len(left) > 1 else t("rdTodos_s1")} if n else {}}

    def names_of(self, note):
        """Who was given this draft"""
        l = [r["name"] for r in self._box()["readers"] if r.get("draft") == note.id]
        return ", ".join(l[:2]) + f" + {len(l) - 2}" if len(l) > 3 else ", ".join(l)

    def _draft(self, r):
        return next((x for x in self._k.notes("draft") if x.id == r.get("draft")), None)

    def _sizes(self, r):
        x = self._draft(r)
        if x is None:
            return []
        out = [(c.title, sum(M.count(s.text)[0] for s in c.scenes)) for c, _p, _n in written(D.read(x.content))]
        return out[:r["upto"]] if r.get("upto") else out

    def _ago(self, at):
        s = self._app.long(at)
        return s[:1].lower() + s[1:]

    def _status(self, r, many):
        """(what is said, is it late)"""
        n = r["far"] // 1000
        gone = (date.today() - date.fromtimestamp(r["seen"])).days if r.get("seen") else 0
        if r.get("closed"):
            return t("rdShut"), False
        if not r.get("seen"):
            return t("rdUnseen") + (". " + t("rdLate", d=day(r["due"])) if r.get("due") else ""), False
        if r.get("ended"):
            return t("rdDone", w=self._ago(r["ended"])), False
        if gone >= 8:
            return t("rdStop", n=n, d=gone), True
        return Z.cap(t("rdSeen", w=self._ago(r["seen"]), n=r.get("chapter") or 1, m=many or "?")), False

    def _band(self, r, sizes):
        """Its chapters: [{part: how much of it is read, wide, tip, said}]"""
        n, part, on = r["far"] // 1000, r["far"] % 1000 / 999, {}
        for m in self._box()["remarks"]:
            if m["reader"] == r["id"] and m["kind"] == "note":
                on[m["chapter"]] = on.get(m["chapter"], 0) + 1
        whole_ = sum(max(w, 1) for _t, w in sizes)
        out, read = [], 0
        for i, (title, w) in enumerate(sizes):
            f = 1 if r.get("ended") or i + 1 < n else part if i + 1 == n else 0
            read += f * max(w, 1)
            out.append({"part": f, "wide": max(w, whole_ / len(sizes) / 4), "said": on.get(i + 1, 0), "tip": f"{i + 1}" + (". " + title if title else "") + (", " + tn("rdSaid", on[i + 1]) if i + 1 in on else "")})
        return out, t("rdProgress", n=r["name"], p=A.rounded(read / whole_ * 100)) if whole_ else ""

    @Slot(int, str, result="QVariantMap")
    def page(self, only, show):
        """The page: who, what several say, by passage (show: open | todo | done), their answers"""
        k, box = self._k, self._box()
        by, gs = {r["id"]: r for r in box["readers"]}, self._groups()
        who = []
        for r in box["readers"]:
            sizes = self._sizes(r)
            said, late = self._status(r, len(sizes))
            band, tip = self._band(r, sizes)
            draft = self._draft(r)
            who.append({"id": r["id"], "name": r["name"], "said": said, "late": late, "closed": bool(r.get("closed")), "seen": bool(r.get("seen")), "band": band, "tip": tip, "draft": draft.title if draft is not None else "", "email": r.get("email") or ""})
        mine = [g for g in gs if not only or only in [r["id"] for r in g["who"]]]
        kinds = {"open": [g for g in mine if not g["state"]], "todo": [g for g in mine if g["state"] == "todo"], "done": [g for g in mine if g["state"] in ("fixed", "kept")]}
        some = any(m["kind"] == "note" for m in box["remarks"])
        return {"who": who, "off": t(box["off"]) if box["off"] else "", "some": some, "only": by[only]["name"] if only in by else "", "ro": self._b._ro, "back": self._again(gs), "digest": some and self._b.ornis.on and not self._b._ro,
                "tabs": [{"value": x, "text": t("rdF_" + x) + (f" {len(kinds[x])}" if kinds[x] else "")} for x in ("open", "todo", "done")], "rows": [self._group(g, by, len(box["readers"])) for g in kinds.get(show, [])],
                "none": t({"open": "rdNoOpen", "todo": "rdNoTodo", "done": "rdNoDone"}[show]), "answers": self._answers(only, by)}

    def _again(self, gs):
        """What several say"""
        out, stop = [], {}
        for g in gs:
            if g["state"]:
                continue
            f = M.find(self._k.B, g["key"])
            c = f.number if f else g["number"]
            for m in MOODS:
                n = len({x["reader"] for x in g["remarks"] if x.get("mood") == m})
                if n > 1:
                    out.append({"n": n, "bad": m not in GOOD, "text": t("rdBackLove", c=c, n=n) if m == "love" else t("rdBackLost", c=c, n=n, m=t("rdMood_" + m)), "group": g["id"]})
        for r in self._box()["readers"]:
            if not r.get("closed") and r.get("seen") and not r.get("ended") and (date.today() - date.fromtimestamp(r["seen"])).days >= 8:
                c = r["far"] // 1000
                stop[c] = stop.get(c, 0) + 1
        out += [{"n": n + .5, "bad": True, "text": t("rdBackStop", n=n, c=c), "group": ""} for c, n in stop.items() if n > 1]
        return sorted(out, key=lambda x: (-x["n"], not x["bad"]))[:5]

    def _group(self, g, by, many):
        f, n = M.find(self._k.B, g["key"]) if g["key"] else None, len(g["who"])
        quote = g["quote"]
        find = quote.split("\n")[0]
        find = re.sub(r"\s+\S*\Z", "", find[:90]) if len(find) > 90 else find
        return {"id": g["id"], "head": t("rdMood_" + g["mood"]) if g["mood"] else t("rdRemark"), "who": [r["name"] for r in g["who"]], "count": t("rdOf", n=n, m=many) if n > 1 else t("rdOne"), "good": g["good"], "state": g["state"],
                "source": self._b._source(g["key"], find if g["f"] else "") if f else None, "quote": re.sub(r"\s+\S*\Z", "", quote[:400]) + "…" if len(quote) > 420 else quote, "where": t("chapterN", n=g["number"]),
                "warn": t("rdSceneGone") if g["key"] and not f else t("rdMovedOn") if g["key"] and not g["f"] else "", "said": t("rdSt_" + g["state"]) if g["state"] else "",
                "remarks": [{"id": x["id"], "name": by[x["reader"]]["name"], "mood": t("rdMood_" + x["mood"]) if x.get("mood") and (len(g["remarks"]) > 1 or not x.get("text")) else "", "text": x.get("text") or "", "reply": x.get("reply") or ""} for x in g["remarks"]]}

    def _answers(self, only, by):
        out = {}
        for m in self._box()["remarks"]:
            if m["kind"] == "answer" and m["reader"] in by and (not only or m["reader"] == only):
                out.setdefault(m["quote"], []).append(m)
        return [{"question": q, "rows": [{"name": by[m["reader"]]["name"], "where": t("chShort", n=m["chapter"]), "text": m["text"]} for m in sorted(l, key=lambda m: (m["chapter"], m["id"]))]} for q, l in out.items()]

    def margin(self, key, sheet):
        """What they say of a scene, in its margin"""
        if self._k is None or self._k.n is None:
            return []
        out = []
        for m in of_scene(self._k, self._box(), key)[:30]:
            p = locate(sheet, m["quote"])
            out.append({"id": f"r{m['id']}", "kind": "reader", "pos": p.from_ if p else 0, "end": p.to if p else 0, "name": m["who"], "text": m["text"] or m["mood"], "n": m["id"]})
        return out

    # ---- what the writer decides ----------------------------------------------------------------------------------------------------------------------------------------------
    def _decide(self, ids, change, then=None):
        """At once here, then in the cloud; put back when it could not be said there"""
        key, box, was = self._key(), self._box(), {}
        for m in box["remarks"]:
            if m["id"] in ids:
                was[m["id"]] = dict(m)
                m.update(change)
        self._store(key, box)

        def failed(error):
            for m in box["remarks"]:
                if m["id"] in was:
                    m.update(was[m["id"]])
            self._store(key, box)
            self._why(error)
        self._call("PUT", "remarks", {"ids": list(ids), **change}, lambda r: then() if then else None, failed)
        return was

    @Slot(str, str)
    def settle(self, group, state):
        """A passage: '' again, todo, fixed, kept"""
        g = next((g for g in self._groups() if g["id"] == group), None)
        if g is not None:
            self._set([m["id"] for m in g["remarks"]], state, t("rdSt_" + state) if state else t("rdF_open"))

    @Slot(int, str)
    def settleOne(self, id_, state):
        """One remark, from the margin"""
        self._set([id_], state, t("leftSo" if state == "kept" else "rvSettledOne"))

    def _set(self, ids, state, said):
        was = self._decide(ids, {"state": state})

        def undo():
            for s in {m["state"] for m in was.values()}:
                self._decide([k for k, m in was.items() if m["state"] == s], {"state": s})
        self._b._tell(said, undo)

    @Slot(int, str)
    def reply(self, id_, text):
        self._decide([id_], {"reply": text.strip()[:2000]}, lambda: self._b.told.emit(t("rdReplied"), 0))

    @Slot(str)
    def task(self, group):
        """A task of its own for a passage"""
        g = next((g for g in self._groups() if g["id"] == group), None)
        k = self._k
        if g is None:
            return
        title = M.parse(k.n.content).title or t("bookUntitled")
        q = "« " + (re.sub(r"\s+\S*\Z", "", g["quote"][:56]) + "…" if len(g["quote"]) > 60 else g["quote"]) + " »" if g["quote"] else t("rdMood_" + g["mood"]) if g["mood"] else t("rdRemark")
        f = M.find(k.read(), g["key"]) if g["key"] else None
        self._b.flush.emit()
        if f is None or f.scene.note is None:
            self._b.told.emit(t("rdSceneGone"), 0)
            return
        self._b._desk.makeTask(f.scene.note.key, g["quote"].split("\n")[0], t("rdTaskIs", t=title, q=q), 0, True, False)
        self._b.told.emit(t("rdTasked"), 0)
        if g["state"] != "todo":
            self._decide([m["id"] for m in g["remarks"]], {"state": "todo"})

    @Slot()
    def ask(self):
        """What comes back with several of them, said by Ornis (without their names)"""
        k, box, o = self._k, self._box(), self._b.ornis
        told, names = digest(k, box), [r["name"] for r in box["readers"]]
        o._turn(t("rdDigest"), "", lambda status: W.about_readers(k, told, names), o._answer)

    # ---- an invitation -------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(int, str, result="QVariantMap")
    def form(self, id_, draft):
        """What the invitation begins with; id_: a reader to change; draft: the key of the one it is made from"""
        k, box = self._k, self._box()
        r = next((x for x in box["readers"] if x["id"] == id_), None)
        last = box["readers"][-1] if box["readers"] else {}
        ds = [x for x in self._b.drafts.notes() if written(D.read(x.content))]
        now = written(D.now(k))
        what = ([] if r or not now else [{"value": "", "text": t("rdToday")}]) + [{"value": x.data.get("key"), "text": x.title or t("untitled")} for x in ds]
        if not what:
            return {"none": t("rdNothing")}
        chosen = next((x.data.get("key") for x in ds if x.id == r["draft"]), "") if r else draft

        def question(name, usual):
            was = r[name] if r else last.get(name)
            return {"on": bool(was) if was is not None else True, "text": was or t(usual)}
        return {"id": id_, "name": r["name"] if r else "", "email": r.get("email") or "" if r else "", "what": what, "chosen": chosen, "upto": r["upto"] if r else 0, "due": r.get("due") or "" if r else "", "dueSaid": day(r.get("due")) if r else "",
                "each": question("each", "rdEachIs"), "end": question("end", "rdEndIs"), "mark": bool((r or last).get("mark"))}

    @Slot(str, result="QVariantList")
    def upto(self, draft):
        """Up to which chapter: of a draft, « » for the book as it is"""
        x = next((x for x in self._b.drafts.notes() if x.data.get("key") == draft), None) if draft else None
        cs = written(D.read(x.content) if x is not None else D.now(self._k))
        return [{"value": 0, "text": t("rdAll")}] + [{"value": i + 1, "text": t("rdUptoCh", n=i + 1) + (", " + c.title if c.title else "")} for i, (c, _p, _n) in enumerate(cs[:-1])]

    @Slot(str, result=str)
    def daySaid(self, iso):
        return day(iso)

    @Slot("QVariantMap")
    def invite(self, o):
        """{id, name, email, draft, upto, due, each, end, mark}"""
        k, name = self._k, squash(str(o.get("name") or ""))
        if not name:
            self.refused.emit(t("rdNeedName"))
            return
        if not self._notes.online:
            self.refused.emit(t("rdNeedNet"))
            return
        self._b.flush.emit()
        note = next((x for x in self._b.drafts.notes() if x.data.get("key") == o.get("draft")), None) if o.get("draft") else None
        made = note is None
        if made:
            note = self._b.drafts.make("")
            self._b._wrote()
        id_, book, end = int(o.get("id") or 0), self._key(), time.time() + 90
        d = k.data()

        def failed(error):
            if made:
                k.files.remove([note.key])
                self._b._wrote()
            self.refused.emit(t("rdNeedNet" if error.status == 0 else "rdMany" if error.status == 409 else "rdOff" if error.status == 503 else "errFailed"))

        def then(x):
            box = self._box()
            if id_:
                box["readers"] = [x if y["id"] == x["id"] else y for y in box["readers"]]
            else:
                box["readers"].append(x)
            box["off"] = ""
            self._store(book, box)
            self.ready.emit({} if id_ else {**self._letter(x, False), "name": x["name"], "email": x.get("email") or "", "link": self.link(x)})

        def send():
            # the draft in the cloud: its number is what the link reads
            n = k.files.get(note.key)
            if n is None or not isinstance(n.id, int):
                if time.time() > end:
                    failed(ApiError(0))
                else:
                    QTimer.singleShot(250, send)
                return
            body = {"name": name[:80], "email": str(o.get("email") or "").strip()[:190], "draft": n.id, "upto": whole_number(o.get("upto")), "due": str(o.get("due") or ""), "each": squash(str(o.get("each") or ""))[:300],
                    "end": squash(str(o.get("end") or ""))[:300], "mark": bool(o.get("mark")), "title": M.parse(k.n.content).title or t("bookUntitled"), "subtitle": str(d.get("subtitle") or ""), "author": self._author(),
                    "lang": T.lang(d), "index": k.n.id if isinstance(k.n.id, int) else 0}
            self._call("PUT" if id_ else "POST", f"readers/{id_}" if id_ else book + "/readers", {"reader": body}, then, failed)
        send()

    def _author(self):
        return str(self._k.data().get("author") or "") or self._b._desk._me()[1]

    def _letter(self, r, nudge):
        o = {"n": r["name"], "t": M.parse(self._k.n.content).title or t("bookUntitled"), "u": self.link(r), "a": self._author(), "d": t("rdBodyDue", d=day(r["due"])) if r.get("due") else ""}
        return {"subject": t("rdNudgeS" if nudge else "rdSubject", **o), "body": t("rdNudgeB" if nudge else "rdBody", **o)}

    def _reader(self, id_):
        return next((r for r in self._box()["readers"] if r["id"] == id_), None)

    @Slot(int, result="QVariantMap")
    def letter(self, id_):
        """The message that goes with the link of a reader, or reminds them of it"""
        r = self._reader(id_)
        return {**self._letter(r, bool(r.get("seen"))), "email": r.get("email") or "", "link": self.link(r)} if r else {}

    @Slot(int, "QVariantMap", str)
    def change(self, id_, change, told):
        """closed, draft (the key of one)"""
        change = dict(change)
        if "draft" in change:
            x = next((x for x in self._b.drafts.notes() if x.data.get("key") == change["draft"]), None)
            if x is None or not isinstance(x.id, int):
                return
            change["draft"] = x.id
        key = self._key()

        def then(x):
            box = self._box()
            box["readers"] = [x if y["id"] == x["id"] else y for y in box["readers"]]
            self._store(key, box)
            if told:
                self._b.told.emit(told, 0)
        self._call("PUT", f"readers/{id_}", {"reader": change}, then, self._why)

    @Slot(int)
    def drop(self, id_):
        key = self._key()

        def then(_r):
            box = self._box()
            box["readers"] = [y for y in box["readers"] if y["id"] != id_]
            box["remarks"] = [m for m in box["remarks"] if m["reader"] != id_]
            self._store(key, box)
            self._b.told.emit(t("rdDropped"), 0)
        self._call("DELETE", f"readers/{id_}", None, then, self._why)

    @Slot(int, result=str)
    def address(self, id_):
        r = self._reader(id_)
        return self.link(r) if r else ""


def written(S):
    """The chapters of a draft that have something to read, as the server counts them"""
    return [x for x in D.chapters(S) if any(re.sub(r"<!--[\s\S]*?-->", "", D.bare(s.text)).strip() for s in x[0].scenes)]


__all__ = ["BookReaders"]
