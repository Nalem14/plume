"""A book written by several: its folder shared with people of the cloud (js/carnet-share.js, with a folder), the books others invite one to write in, shown on the shelf until they
are put among one's own or refused, and « Ne plus participer » (js/livre.js: invites, leaveIt; js/carnet-store.js: givenDirs, sharedDirs, adoptDir)."""
import json
import time

from PySide6.QtCore import QObject, Signal, Slot

from notes_core import book_model as M
from notes_core.api import ApiError
from notes_core.book_time import fold, t
from qmlvalue import js_property

WRITE = 15          # in a folder: read, change, make, take away


class BookShare(QObject):
    changed = Signal()                      # the invitations
    peopleChanged = Signal(str)             # those of a book (its key)
    found = Signal(str, "QVariantList")     # who the cloud knows by this name
    adopted = Signal(str)                   # a book one was invited to is among one's own: its key

    def __init__(self, books, app, library):
        super().__init__(books)
        self._b, self._app, self._notes = books, app, library
        self._people, self._moving, self._looked, self._invites, self._taken, self._asked, self._given = {}, {}, {}, [], set(), 0, None
        self.left = set()                   # given folders one has just left: off the shelf at once
        self._wanted = ""
        library.stateChanged.connect(self._arrived)
        books.enabledChanged.connect(self._other)

    def _other(self):
        """Another account, or the cloud that now has books"""
        self._given, self._invites, self._people, self._moving, self._looked, self._asked = None, [], {}, {}, {}, 0
        self.changed.emit()

    def _root(self):
        return "/" + str(self._notes._store.meta("notes_path", "Notes")).strip("/") + "/"

    # ---- what was given ------------------------------------------------------------------------------------------------------------------------------------------------------
    def given(self):
        """[{id, path, name, who, edit}], as last known"""
        if self._given is None:
            try:
                self._given = json.loads(self._notes._store.meta("books-given") or "[]")
            except (ValueError, AttributeError):
                self._given = []
        return self._given

    def of(self, n):
        """The folder someone shared this book is in, None for one's own"""
        root, at = self._root(), n.category + "/"
        return next((d for d in self.given() if d["path"].startswith(root) and at.startswith(d["path"][len(root):] + "/")), None)

    @Slot(str, result=str)
    def owner(self, key):
        n = self._b._files.get(key) if self._b._files else None
        d = self.of(n) if n is not None else None
        return d["who"] if d else ""

    @Slot()
    def look(self):
        """On the shelf: what others shared, and the books in it; asked again at most every half minute"""
        if not self._b.enabled or time.monotonic() - self._asked < 30:
            return
        self._again()

    def _again(self):
        self._asked, root, looked = time.monotonic(), self._root(), dict(self._looked)

        def ask(api):
            dirs = api.given()
            for d in dirs:
                if not d["path"].startswith(root) and d["id"] not in looked:
                    try:
                        looked[d["id"]] = api.book_in(d["path"])
                    except ApiError:
                        pass                # looked into again another time
            return dirs, looked

        def then(r):
            dirs, self._looked = r
            if dirs != self.given():
                self._given = dirs
                self._notes._store.set_meta("books-given", json.dumps(dirs, ensure_ascii=False))
                self._b.shelfChanged.emit()
            self.left &= {d["id"] for d in dirs}
            self._taken &= {d["id"] for d in dirs}
            now = [(d, self._looked[d["id"]]) for d in dirs if not d["path"].startswith(root) and self._looked.get(d["id"])]
            if now != self._invites:
                self._invites = now
                self.changed.emit()
        self._notes._job("given", ask, then, quiet=True)

    @js_property(notify=changed)
    def invites(self):
        """[{id, title, sub, cover}] of the books one is invited to"""
        out = []
        for d, text in self._invites:
            if d["id"] not in self._taken:
                n = _Index(text)
                out.append({"id": d["id"], "title": t("invitedTo", n=d["who"], t=M.parse(text).title or t("bookUntitled")), "sub": t("invited_s" if d["edit"] else "invitedRead_s"), "cover": self._b._cover(n)})
        return out

    def _answer(self, id_, work, then):
        self._taken.add(id_)
        self.changed.emit()

        def back():
            self._taken.discard(id_)
            self.changed.emit()
        self._notes._job("share", work, then, undo=back)

    @Slot(str)
    def accept(self, id_):
        """Put among one's books: the folder moves in this account only"""
        got = next((x for x in self._invites if x[0]["id"] == id_), None)
        if got is None:
            return
        d, text = got
        category, name, k = t("books"), d["name"], 2
        there = {fold(n["category"]) for n in self._notes._notes.values()}
        while any(x == fold(f"{category}/{name}") or x.startswith(fold(f"{category}/{name}") + "/") for x in there):
            name, k = f"{d['name']} {k}", k + 1
        root = self._root().strip("/")

        def then(_r):
            self._wanted = str(M.read(text)[0].get("key") or "")
            self._again()
            self._notes.refresh()
        self._answer(id_, lambda api: api.adopt(d["path"], root, category, name), then)

    def _arrived(self):
        """The notes of the book one said yes to are here"""
        if self._wanted and self._b._files:
            n = next((n for n in self._b._files.books() if n.data.get("key") == self._wanted), None)
            if n is not None:
                self._wanted = ""
                self.adopted.emit(n.key)

    @Slot(str)
    def refuse(self, id_):
        self._answer(id_, lambda api: api.unshare(id_), lambda _r: self._again())

    @Slot(str, result=str)
    def leaveAsk(self, key):
        n = self._b._files.get(key)
        return t("bookLeaveAsk", t=M.parse(n.content).title or t("bookUntitled"), n=self.of(n)["who"])

    @Slot(str)
    def leave(self, key):
        """Only this account stops seeing the book, its owner keeps it whole"""
        n = self._b._files.get(key)
        d = self.of(n) if n is not None else None
        if d is None:
            return
        title = M.parse(n.content).title or t("bookUntitled")
        self.left.add(d["id"])
        self._b.shelfChanged.emit()
        self._b.told.emit(t("bookLeft", t=title), 0)

        def back():
            self.left.discard(d["id"])
            self._b.shelfChanged.emit()

        def then(_r):
            self._notes.refresh()
            self._again()
        self._notes._job("share", lambda api: api.unshare(d["id"]), then, undo=back)

    # ---- the people of a book ------------------------------------------------------------------------------------------------------------------------------------------------
    def _path(self, key):
        n = self._b._files.get(key)
        return self._root() + n.category if n is not None else ""

    @Slot(str, result="QVariantMap")
    def sheet(self, key):
        n = self._b._files.get(key)
        return {"title": t("bookShareOf", t=M.parse(n.content).title or t("bookUntitled")), "owner": self.owner(key)}

    @Slot(str, result="QVariantList")
    def people(self, key):
        """[{id, type, with, name, editable, pending}]: what the cloud said, with what is on its way"""
        moving = self._moving.get(key, {})
        rows = [{**r, **(moving.get(r["id"]) or {}), "pending": r["id"] in moving} for r in self._people.get(key, []) if moving.get(r["id"], 0) is not None]
        return rows + [{**r, "pending": True} for i, r in moving.items() if r and i.startswith("new-")]

    def _move(self, key, id_, value):
        """value: the row as it will be, None when it goes, False when it is settled"""
        d = self._moving.setdefault(key, {})
        if value is False:
            d.pop(id_, None)
        else:
            d[id_] = value
        self.peopleChanged.emit(key)

    @Slot(str)
    def load(self, key):
        path = self._path(key)

        def then(rows):
            self._people[key] = rows
            self.peopleChanged.emit(key)
        self._notes._job("shares", lambda api: api.shares(path), then, quiet=True)

    @Slot(str, str)
    def find(self, key, words):
        """People, groups and teams; an address without an account cannot write in a folder"""
        me, taken, q = (self._app.account() or ("", ""))[1], {(r["type"], r["with"]) for r in self.people(key)}, words.strip()

        def ask(api):
            try:
                return api.sharees(q)
            except ApiError:
                return []
        self._notes._job("recipients", ask, lambda rows: self.found.emit(words, [r for r in rows if r["type"] != 4 and (r["type"], r["with"]) not in taken and not (r["type"] == 0 and r["with"] == me)]), quiet=True)

    def _change(self, key, id_, row, work):
        def then(_r):
            self._people[key] = [{**r, **row} if row and r["id"] == id_ else r for r in self._people.get(key, []) if row or r["id"] != id_]
            self._move(key, id_, False)
            self.load(key)
        self._move(key, id_, row)
        self._notes._job("share", work, then, undo=lambda: self._move(key, id_, False))

    @Slot(str, int, str, str, bool)
    def add(self, key, kind, who, name, edit):
        path = self._path(key)
        self._change(key, "new-" + str(time.monotonic_ns()), {"id": "", "type": kind, "with": who, "name": name or who, "editable": edit}, lambda api: api.share(path, kind, who, edit, WRITE))

    @Slot(str, str, bool)
    def setRight(self, key, id_, edit):
        self._change(key, id_, {"editable": edit}, lambda api: api.update_share(id_, edit, WRITE))

    @Slot(str, str)
    def remove(self, key, id_):
        self._change(key, id_, None, lambda api: api.unshare(id_))


class _Index:
    """The index of a book one does not have yet, for its cover"""

    def __init__(self, text):
        self.key, self.id, self.content, self.readonly, self.category = "", None, text, True, ""
        self.data = M.read(text)[0]
