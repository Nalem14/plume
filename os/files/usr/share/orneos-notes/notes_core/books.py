"""The Book mode as its pages see it (qml/book/): the shelf, the book that is open and everything its pages ask or change. The rules are in book.py and
book_*.py, the same as on the web; here they become rows for the window, each change with what undoes it.

`told` says what was just done, with the number of what undoes it (`undo`). What a scene holds in its field and has not saved yet is asked for
first (`flush`) before anything moves, cuts or joins."""
import os
import re
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from notes_core import agenda, book as K, book_checks as Q, book_import as I, book_js, book_md as md, book_model as M, book_page as P, book_text as T, book_time as Z, comments
from notes_core.book_sheet import PageHelper, Rows
from notes_core.book_strings import STRINGS
from notes_core.book_time import nb, t, tn
from qmlvalue import js_property

FIELDS = {"person": ("want", "fear", "voice", "hidden"), "place": ("looks", "sounds"), "thread": ("stake", "end"), "research": ()}
LANGS = {"fr": ("Français", "French", "Französisch"), "en": ("Anglais", "English", "Englisch"), "de": ("Allemand", "German", "Deutsch"), "es": ("Espagnol", "Spanish", "Spanisch"),
         "it": ("Italien", "Italian", "Italienisch"), "pt": ("Portugais", "Portuguese", "Portugiesisch"), "nl": ("Néerlandais", "Dutch", "Niederländisch")}
UNDO_KEPT = 40


def plain(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def whole(v):
    """A number of QML as Python's"""
    return int(v) if isinstance(v, float) and v.is_integer() else v


class Books(QObject):
    enabledChanged = Signal()
    shelfChanged = Signal()
    changed = Signal()                          # something of the open book
    mineChanged = Signal()                      # the words of the day, the goal, what was left for the next time
    flush = Signal()                            # the fields write what they hold, now
    sceneChanged = Signal(str)                  # the text of a scene changed other than by its field (its key in the book)
    told = Signal(str, int)                     # what was done; the number that undoes it, 0 for none
    gone = Signal()                             # the open book is no longer there
    readDone = Signal("QVariant")               # a manuscript was read: what it holds
    readFailed = Signal(str)
    sessionsReady = Signal("QVariantList", str) # the sessions of the calendar about this book, or why not
    saved = Signal(bool, str)

    def __init__(self, app, library, desk, theme):
        super().__init__()
        self._app, self._notes, self._desk, self._theme = app, library, desk, theme
        Z.set_language(app.lang)
        self._files = self._store = None
        self._k = None
        self._was_on = False
        self._undos, self._undo_at = {}, 0
        self._column, self._blocks, self._grid = Rows(self), Rows(self), Rows(self)
        self._cur, self._folds = "", {}
        self._sheets = {}                       # scene: (what its field was given or wrote last, the text of the file then)
        self._session = 0                       # words written since the window opened (a sprint counts from here)
        self._read = None                       # (document, ways) being imported
        self._asked = 0
        self._said_once = {}
        self.changed.connect(lambda: self._said_once.pop("changed", None))
        self.mineChanged.connect(lambda: self._said_once.pop("mineChanged", None))
        self._soon = QTimer(self, singleShot=True, interval=0)
        self._soon.timeout.connect(self._look)
        self._tidy = QTimer(self, singleShot=True, interval=2500)
        self._tidy.timeout.connect(self._tidy_now)
        library.changed.connect(self._later)
        library.stateChanged.connect(self._later)
        desk.looksChanged.connect(self.mineChanged)
        from notes_core.book_ornis import BookOrnis  # noqa: PLC0415 - it needs what is above
        from notes_core.book_drafts import BookDrafts  # noqa: PLC0415
        from notes_core.book_publish import BookPress  # noqa: PLC0415
        from notes_core.book_readers import BookReaders  # noqa: PLC0415
        from notes_core.book_share import BookShare  # noqa: PLC0415
        self._drafts, self._readers = BookDrafts(self, app, library, theme), None
        self._ornis = BookOrnis(self, app, library, theme)
        self._readers = BookReaders(self, app, library)
        self._press = BookPress(self, app, library, theme)
        self._share = BookShare(self, app, library)
        self._look()

    @Property(QObject, constant=True)
    def ornis(self):
        return self._ornis

    @Property(QObject, constant=True)
    def drafts(self):
        return self._drafts

    @Property(QObject, constant=True)
    def readers(self):
        return self._readers

    @Property(QObject, constant=True)
    def press(self):
        return self._press

    @Property(QObject, constant=True)
    def share(self):
        return self._share

    def _once(self, signal, name, make):
        """What a property says, the same until its signal: a page reads it for each word it shows"""
        kept = self._said_once.setdefault(signal, {})
        if name not in kept:
            kept[name] = make()
        return kept[name]

    # ---- what the window is told -----------------------------------------------------------------------------------------------------
    def _bind(self):
        store = self._notes._store
        if store is not self._store:
            self._store = store
            self._files = K.Files(store, self._url) if store else None
            self._k = None
            if store:
                store.note_url = self._url
        return self._files

    def _url(self, rid):
        return f"{self._notes._server().rstrip('/')}/index.php/apps/notes/note/{int(rid)}"

    def _later(self):
        if self._files:
            self._files.forget()
        self._soon.start()

    def _look(self):
        files = self._bind()
        on = self.enabled
        if on != self._was_on:
            self._was_on = on
            self.enabledChanged.emit()
        if not files or not on:
            return
        self._keep_both()
        self.shelfChanged.emit()
        k = self._k
        if k is None:
            return
        if k.n is None or k.n.kind != "book":
            self._k = None
            self.gone.emit()
            return
        k.read()
        self._draw()
        self.changed.emit()
        self._tidy.start()

    def _keep_both(self):
        """Passages changed on two devices at once: both are in the text, said once"""
        both, self._store.both = sum(n for _k, n in self._store.both), []
        if both:
            self.told.emit(tn("keptBoth", both), 0)

    def _tidy_now(self):
        if self._k is not None and self._k.tidy():
            self._wrote()

    def _wrote(self):
        """The store changed here: the lists follow, and it goes to the cloud a moment later"""
        self._notes._changed_here()
        if self._files:
            self._files.forget()
        if self._k is not None:
            self._k.read()
            self._draw()
        self.changed.emit()

    def _tell(self, text, undo=None):
        number = 0
        if undo:
            self._undo_at += 1
            number = self._undo_at
            self._undos[number] = undo
            self._undos.pop(number - UNDO_KEPT, None)
        self.told.emit(text, number)

    @Slot(int)
    def undo(self, number):
        fn = self._undos.pop(number, None)
        if fn is None:
            return
        self.flush.emit()
        fn()
        self._release()
        self._wrote()
        self.sceneChanged.emit("")

    def _hold(self, keys):
        """Deleted a moment ago: not sent while « Annuler » shows"""
        for key in keys:
            self._notes._held.setdefault(key, {})
        self._store.hold = tuple(self._notes._held)
        self._notes._release.start(9000)

    def _release(self):
        self._notes._held.clear()
        self._store.hold = ()

    def _with_hold(self, fn):
        """What fn deletes waits for « Annuler »"""
        before = {n.key for n in self._files.all()}
        result = fn()
        self._hold([k for k in before - {n.key for n in self._files.all()}])
        return result

    @Property(bool, notify=enabledChanged)
    def enabled(self):
        store = self._notes._store
        return bool(store and store.books_open)

    @js_property(constant=True)
    def t(self):
        return {k: v[Z.LANG] for k, v in STRINGS.items()}

    @Slot(str, "QVariant", result=str)
    def say(self, key, values):
        return t(key, **{k: whole(v) for k, v in (plain(values) or {}).items()})

    @Slot(str, int, result=str)
    @Slot(str, int, "QVariant", result=str)
    def count(self, key, n, values=None):
        """« 3 scènes »"""
        return tn(key, n, **{"n": nb(n), **{k: whole(v) for k, v in (plain(values) or {}).items()}})

    @Slot(float, result=str)
    def nb(self, n):
        return nb(n)

    @Slot(QObject, result=QObject)
    def helper(self, parent):
        """The look of one scene on the sheet"""
        return PageHelper(self._theme, parent)

    # ---- the shelf ----------------------------------------------------------------------------------------------------------------------
    def _words(self, n):
        return sum(x.count[0] for x in self._files.within(n) if x.kind == "scene")

    def _cover(self, n):
        c = K.cover_of(n)
        m = re.match(r"([a-z]+) ([a-z]+)\Z", c)
        title, author = M.parse(n.content).title or t("book"), str(n.data.get("author") or "")
        if not m or m[1] not in K.DRAWN:
            row = self._notes._notes.get(n.key)
            image = self._notes._image_url(row, c) if row else ""
            return {"kind": "picture" if image else next(iter(K.DRAWN)), "image": image, "title": title, "author": author, "tint": "klein", "raw": c}     # drawn until it is here
        return {"kind": m[1], "tint": m[2], "title": title, "author": author, "image": "", "raw": c}

    def _said(self, n):
        k = n.data.get("kind")
        return t("kind_" + k) if k in K.KINDS and k != "other" else ""

    @Slot(result="QVariantList")
    def shelf(self):
        if not self._files:
            return []
        out = []
        for n in self._files.books():
            w, goal = self._words(n), int(book_js.num(n.data.get("target") or 0))
            given = self._share.of(n)
            if given and given["id"] in self._share.left:
                continue
            who = given["who"] if given else ""
            out.append({"key": n.key, "given": who, "title": M.parse(n.content).title or t("bookUntitled"), "cover": self._cover(n), "readonly": n.readonly, "part": min(1, w / goal) if goal else -1,
                        "aim": t("ofTarget", n=nb(goal)) if goal else "",
                        "sub": ", ".join(x for x in (self._said(n), tn("wordsN", w, n=nb(w)), t("bookOf", n=who) if who else "") if x)})
        return out

    @Slot(result="QVariant")
    def resume(self):
        """On the home: the book being written, one click from its last sentence; null without one"""
        if not self._files or not self.enabled:
            return None
        n = next(iter(self._files.books()), None)
        if n is None:
            return None
        k, mine = K.Open(self._files, n.key), self._store.book(n.key)
        last = mine.get("last") or {}
        f, w, said = M.find(k.B, last.get("key")), k.total()[0], ""
        if f and f.scene.note is not None:
            ps = [p for p in re.split(r"\n{2,}", f.scene.note.text) if p.strip()]
            said = md.plain(ps[max(0, min(len(ps) - 1, int(last.get("at") or 0) // 100000))]) if ps else ""
            if len(said) > 170:
                said = "… " + re.sub(r"^\S*\s", "", said[-160:])
        return {"key": n.key, "scene": f.scene.key if f else "", "title": k.title, "cover": self._cover(n), "said": said,
                "sub": ". ".join(x for x in (self._chapter(f) if f else "", tn("wordsN", w, n=nb(w))) if x)}

    @staticmethod
    def _chapter(f):
        """« Chapitre 3, La vase »"""
        return t("chapterN", n=f.number) + (", " + f.chapter.title if f.chapter.title else "")

    @js_property(constant=True)
    def choices(self):
        """Of the settings of a book: kinds, languages, quotes, covers, colours"""
        return {"kinds": [{"value": k, "text": t("kind_" + k)} for k in K.KINDS], "languages": [{"value": k, "text": v[Z.LANG]} for k, v in LANGS.items()],
                "quotes": [{"value": "", "text": t("quotesAuto")}] + [{"value": k, "text": f"{q[0]} abc {q[1]}"} for k, q in T.QUOTES.items()],
                "drawn": [{"value": k, "text": t("cov_" + k)} for k in K.DRAWN], "tints": [{"value": k, "text": t("tint_" + k)} for k in K.TINTS],
                "colors": [{"value": k, "text": t("tint_" + k)} for k in K.COLORS], "states": [t(k) for k in K.STATUS]}

    @Slot("QVariant", result="QVariantMap")
    def create(self, o):
        """{title, kind, language} → {key, scene}"""
        o = plain(o)
        name = self._desk._me()[1]
        index, scene = self._files.new_book(book_js.squash(str(o.get("title") or "")), {"kind": None if o.get("kind") == "other" else o.get("kind"), "author": name},
                                            lang=o.get("language") or self._app.lang)
        self._wrote()
        return {"key": index.key, "scene": scene.data["key"]}

    @Slot(str, result="QVariantMap")
    def settings(self, key):
        n = self._files.get(key)
        d, mine = n.data, self._store.book(key)
        return {"title": M.parse(n.content).title, "author": str(d.get("author") or ""), "subtitle": str(d.get("subtitle") or ""), "kind": d.get("kind") or "other",
                "language": T.lang(d), "quotes": d.get("quotes") or "", "target": int(book_js.num(d.get("target") or 0)), "goal": K.goal(mine), "rest": mine.get("rest") or [], "ornis": d.get("ornis") if d.get("ornis") in ("off", "write") else "read",
                "cover": self._cover(n), "readonly": n.readonly}

    @Slot(str, "QVariant")
    def setSettings(self, key, o):
        o = plain(o)
        k = K.Open(self._files, key)

        def change(B):
            B.title = book_js.squash(str(o["title"]))
            for name in ("author", "subtitle", "kind", "language", "quotes", "target", "cover"):
                v = o.get(name)
                v = int(max(0, book_js.num(v))) if name == "target" else "" if name == "kind" and v == "other" else v.strip() if isinstance(v, str) else v
                # taken off when it is empty: an index without it says nothing (None: the file loses the line)
                B.data[name] = v or None
            if o.get("ornis") and o["ornis"] != (B.data.get("ornis") or "read"):
                B.data["ornis"] = o["ornis"]
            return True
        k.change(change)
        self._store.set_book(key, {"goal": max(0, min(20000, int(book_js.num(o.get("goal"))))), "rest": [int(d) for d in o.get("rest") or []] or None})
        self._desk._read()
        self._wrote()
        self.mineChanged.emit()

    @Slot(str, str, result=str)
    def setPicture(self, key, path):
        """A picture of this computer for the cover: beside the index, its address"""
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        try:
            data = Path(path).read_bytes()
        except OSError:
            return ""
        kind = {"png": "image/png", "webp": "image/webp", "gif": "image/gif"}.get(path.rsplit(".", 1)[-1].lower(), "image/jpeg")
        ref = self._store.add_upload(key, os.path.basename(path), data, kind)
        # the address of the picture follows it when it goes up (store._send_uploads changes it in the file)
        return ref

    @Slot(str)
    def remove(self, key):
        """The book, its scenes and its cards, to the trash"""
        n = self._files.get(key)
        keys, title = [key] + [x.key for x in self._files.within(n) if x.kind and not x.readonly], M.parse(n.content).title or t("bookUntitled")
        self.flush.emit()
        if self._k is not None and self._k.key == key:
            self._k = None
        self._files.remove(keys)
        self._hold(keys)
        self._wrote()
        self._tell(t("bookGone", t=title), lambda: self._files.restore(keys))
        book = str(n.data.get("key") or "")
        # its links go with it, once it can no longer come back
        QTimer.singleShot(9600, lambda: self._files.get(key) is None and book and self._readers.forget(book))

    @Slot(str, result=str)
    def removeAsk(self, key):
        n = self._files.get(key)
        scenes = sum(x.kind == "scene" for x in self._files.within(n))
        return t("bookDeleteAsk", t=M.parse(n.content).title or t("bookUntitled"), n=tn("scenesN", scenes), w=nb(self._words(n)))

    @Slot(str, result=str)
    def textName(self, key):
        n = self._files.get(key)
        return re.sub(r'[\\/:*?"<>|]', " ", M.parse(n.content).title or t("bookUntitled")).strip() + ".md"

    @Slot(str, str)
    def saveText(self, key, path):
        """The book as one text: always one click away, whatever happens to us"""
        self.flush.emit()
        k = K.Open(self._files, key)
        out, i = ["# " + k.title], 0
        for p in k.B.parts:
            if p.title:
                out.append("# " + p.title)
            for c in p.chapters:
                i += 1
                out.append("## " + (c.title or t("chapterN", n=i)))
                out.append("\n\n* * *\n\n".join(x for x in (s.note.text.strip() for s in c.scenes if s.note is not None) if x))
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        try:
            Path(path).write_text("\n\n".join(x for x in out if x) + "\n", encoding="utf-8")
            self.saved.emit(True, path)
        except OSError:
            self.saved.emit(False, path)

    @Slot(str, result=str)
    def address(self, key):
        """The book in the cloud (to share its folder, to send its link)"""
        n = self._files.get(key)
        return f"/apps/orneos_notes/book/{n.id}" if n is not None and isinstance(n.id, int) else ""

    # ---- the notes outside: what belongs to a book, a note put in one ----------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def placeOf(self, key):
        """Where a note is in its book: {book, page, key}; {} when it is not in one"""
        n = self._files.get(key) if self._files and self.enabled else None
        kind = n.kind if n else ""
        if not kind:
            return {}
        if kind == "book":
            return {"book": n.key, "page": "today", "key": ""}
        b = self._files.book_of(n)
        page = {"scene": "write", "person": "world", "place": "world", "thread": "world", "secret": "world", "research": "world"}.get(kind)
        return {"book": b.key, "page": page, "key": n.data.get("key", "")} if b and page else {}

    @Slot(result="QVariantList")
    def writable(self):
        """The books a note can be put in: [{key, title}]"""
        if not self._files or not self.enabled:
            return []
        return [{"key": n.key, "title": M.parse(n.content).title or t("bookUntitled")} for n in self._files.books() if not n.readonly][:12]

    @Slot(str, str, str)
    def put(self, key, book, kind):
        """A note of elsewhere becomes a scene of a book, a paper of its research, a passage kept aside"""
        k, n = K.Open(self._files, book), self._files.get(key)
        if n is None or n.readonly:
            return
        was, folder, own = n.content, n.category, M.new_key()
        self._files.write(key, M.write(was, {"book": kind, "key": own}))
        self._files.move(key, k.folder_of(kind))
        back = None
        if kind == "scene":
            def add(B):
                if M.find(B, own):
                    return False
                every = M.chapters(B)
                M.add_scene(B, M.Scene(own, n.id if isinstance(n.id, int) else 0, self._files.get(key).title), every[-1] if every else None)
                return True
            back = k.change(add)

        def undo():
            if back:
                back()
            self._files.write(key, was)
            self._files.move(key, folder)
        self._wrote()
        self._tell(t("putIn", t=k.title), undo)

    # ---- the open book ------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result=bool)
    def open(self, key):
        self._bind()
        n = self._files.get(key) if self._files else None
        if n is None or n.kind != "book":
            return False
        if self._k is None or self._k.key != key:
            self._k = K.Open(self._files, key)
            self._cur, self._folds, self._sheets = "", {}, {}
            self._column.set([])
            self._blocks.set([])
        self._draw()
        self.changed.emit()
        self.mineChanged.emit()
        return True

    @Slot()
    def close(self):
        self.flush.emit()
        self._k = None

    @Property(str, notify=changed)
    def key(self):
        return self._k.key if self._k is not None else ""

    @js_property(notify=changed)
    def head(self):
        return self._once('changed', 'head', self._head_now)

    def _head_now(self):
        k = self._k
        if k is None or k.n is None:
            return {}
        w, s = k.total()
        n = k.n
        return {"key": k.key, "title": k.title, "words": w, "sub": tn("wordsN", w, n=nb(w)), "cover": self._cover(n), "readonly": n.readonly, "scenes": len(M.scenes(k.B)), "signs": s,
                "chapters": len(M.chapters(k.B)), "lang": T.lang(k.data()), "quotes": T.quotes(k.data()), "target": int(book_js.num(k.data().get("target") or 0)), "bad": len(Z.checks(k)),
                "cuts": len(k.notes("cut")), "address": self.address(k.key), "local": not isinstance(n.id, int)}

    @property
    def _ro(self):
        return self._k is None or self._k.n is None or self._k.n.readonly

    @Slot(result="QVariantList")
    def layers(self):
        return [{"value": a, "text": b} for a, b in self._k.layers()] if self._k is not None else []

    @Slot(str, "QVariant", result="QVariantList")
    def edge(self, layer, hits):
        hits = plain(hits)
        return K.edge(self._k, layer or "state", set(hits) if hits is not None else None) if self._k is not None else []

    @Slot(str, result="QVariantMap")
    def about(self, key):
        """What the edge says of a scene under the pointer"""
        f = M.find(self._k.read(), key) if self._k is not None else None
        if f is None:
            return {}
        n = f.scene.note
        d, w = n.data if n is not None else {}, n.count[0] if n is not None else 0
        return {"title": K.title_of(f.scene), "sub": " · ".join(x for x in (self._chapter(f), self._k.name_of(d.get("pov")) if d.get("pov") else "", Z.say(d["date"]) if d.get("date") else "",
                                                                           tn("wordsN", w, n=nb(w)) if w else t("stIdea")) if x), "summary": str(d.get("summary") or "")}

    # ---- mine: the days, the goal, the ideas, how it is shown -----------------------------------------------------------------------------------
    def _mine(self):
        return self._store.book(self._k.key) if self._k is not None and self._store else {}

    def _set_mine(self, patch):
        if self._k is None:
            return
        self._store.set_book(self._k.key, patch)
        self._desk._read()
        self._notes._soon.start()
        self.mineChanged.emit()

    @js_property(notify=mineChanged)
    def view(self):
        return self._once('mineChanged', 'view', self._view_now)

    def _view_now(self):
        """How the pages are shown (the same on the web)"""
        return self._mine().get("view") or {}

    @Slot(str, "QVariant")
    def setView(self, name, value):
        value = plain(value)
        v = {k: x for k, x in {**self.view, name: None if value in (None, "") else str(whole(value))}.items() if x is not None}
        if v != self.view:
            self._set_mine({"view": v or None})

    @js_property(notify=mineChanged)
    def day(self):
        return self._once('mineChanged', 'day', self._day_now)

    def _day_now(self):
        """The words of today, and what the pages say of it"""
        mine = self._mine()
        today, goal = K.last_days(mine, 1)[0][1], K.goal(mine)
        return {"words": today, "goal": goal, "said": nb(today), "unit": tn("wordsToday", today), "tip": t("goalOf", g=nb(goal)) if goal else t("goalSet"), "part": min(1, today / goal) if goal else 0,
                "done": bool(goal) and today >= goal, "session": self._session, "word": mine.get("word") or "", "last": (mine.get("last") or {}).get("key", ""), "at": (mine.get("last") or {}).get("at", 0)}

    @Slot(int)
    def wrote(self, words):
        """Words typed or dictated (a paste, a cut, what comes from elsewhere is not writing)"""
        if self._k is None or not words:
            return
        self._session += words
        self._store.set_book(self._k.key, wrote={datetime.now().date().isoformat(): words})
        self._desk._read()
        self.mineChanged.emit()

    @Slot(result="QVariantMap")
    def today(self):
        """The page of the day"""
        k, mine = self._k, self._mine()
        every, last = M.scenes(k.read()), mine.get("last") or {}
        f = M.find(k.B, last.get("key")) if last else None
        if f is None:
            s = next((x for x in reversed(every) if x.note is not None and x.note.count[0]), every[0] if every else None)
            f = M.find(k.B, s.key) if s else None
        s, said = f.scene if f else None, ""
        if s and s.note is not None:
            ps = [x for x in (md.plain(p) for p in re.split(r"\n{2,}", md.bare(s.note.text))) if x]
            at = int(last.get("at") or 0) // 100000 if last.get("key") == s.key else len(ps) - 1
            p = ps[max(0, min(len(ps) - 1, at))] if ps else ""
            said = p[-230:]
            if said != p:
                i = re.search(r"[.!?…]\s", said)
                said = said[i.start() + 2:] if i and i.start() < 150 else "… " + said[said.find(" ") + 1:]
            said = said or str(s.note.data.get("summary") or "")
        w, target = k.total()[0], int(book_js.num(k.data().get("target") or 0))
        days, goal, end = K.last_days(mine, 30), K.goal(mine), K.end_day(mine, w, target)
        most = max([x for _d, x in days] + [goal * 1.15, 100])
        date = ""
        if end:
            date = Z.t("endAt", d=f"{end.day}{'.' if Z.LANG == 2 else ''} {Z.MONTHS[Z.LANG][end.month - 1]}" + (f" {end.year}" if end.year != datetime.now().year else ""))
        return {"scene": s.key if s else "", "where": t("youWere" if said else "youStart", c=self._chapter(f)) if f else "", "said": said or t("firstLine"), "blank": not said, "word": mine.get("word") or "",
                "many": len(every) > 1, "todos": self._todos(), "words": days[-1][1], "goal": goal, "goalAt": goal / most if goal else 0,
                "days": [{"part": x / most, "ok": bool(goal) and x >= goal, "tip": Z.cap(Z.say_full((d - datetime(1970, 1, 1).date()).days)) + (" : " if Z.LANG == 0 else ": ") + tn("wordsN", x, n=nb(x))} for d, x in days],
                "sofar": " ".join(x for x in (t("writtenOf", n=nb(w), g=nb(target)) if target else tn("writtenSoFar", w, n=nb(w)), date + " " + t("restCounts") if date else "") if x), "target": target,
                "unit": t("wordsOf", g=nb(goal)) if goal else tn("wordsToday", days[-1][1]), "ideas": [{"id": i.get("id"), "text": i.get("text"), "when": self._app.short(i.get("at") or 0)} for i in mine.get("ideas") or []]}

    def _todos(self):
        """What the other pages have for today: [{icon, text, sub, page}]"""
        out, j, n = [], self._ornis.reading, self._ornis.open
        if j.get("state") in ("reading", "asking"):
            out.append({"icon": "ornis", "text": j["text"], "sub": j["short"], "page": "review"})
        elif n:
            out.append({"icon": "ornis", "text": tn("rvOpen", n), "sub": t("rvOpen_s"), "page": "review"})
        said = self._readers.head["todo"]
        if said:
            out.append({"icon": "chat", **said, "page": "readers"})
        return out

    @Slot(int)
    def setGoal(self, words):
        self._set_mine({"goal": max(0, min(20000, words))})

    @Slot(result=str)
    def goalSaid(self):
        end = K.end_day(self._mine(), self._k.total()[0], int(book_js.num(self._k.data().get("target") or 0)))
        return t("endAt", d=f"{end.day}{'.' if Z.LANG == 2 else ''} {Z.MONTHS[Z.LANG][end.month - 1]} {end.year}") if end else t("goalLead")

    @Slot(str)
    def setWord(self, text):
        """What one leaves for oneself, for the next time"""
        was = self._mine().get("word")
        self._set_mine({"word": text.strip()[:1000] or None})
        if was and not text.strip():
            self._tell(t("wordGone"), lambda: self._set_mine({"word": was}))

    @Slot(str, int)
    def setPlace(self, key, at):
        last = self._mine().get("last") or {}
        if key and (last.get("key"), last.get("at")) != (key, at):
            self._set_mine({"last": {"key": key, "at": at, "on": int(time.time())}})

    @Slot(str)
    def addIdea(self, text):
        if text.strip():
            self._set_mine({"ideas": [{"id": M.new_key(), "text": text.strip()[:2000], "at": int(time.time())}, *(self._mine().get("ideas") or [])]})

    @Slot(str)
    def dropIdea(self, id_):
        was = self._mine().get("ideas") or []
        self._set_mine({"ideas": [i for i in was if i.get("id") != id_] or None})
        self._tell(t("ideaGone"), lambda: self._set_mine({"ideas": was}))

    @Slot(str, int)
    def placeIdea(self, id_, chapter):
        """An idea becomes a scene of this chapter, its words as what happens there"""
        was = self._mine().get("ideas") or []
        idea = next((i for i in was if i.get("id") == id_), None)
        if idea is None:
            return
        x, back = self._k.add_scene(M.chapters(self._k.read())[chapter], data={"summary": book_js.squash(idea["text"])})
        self._set_mine({"ideas": [i for i in was if i is not idea] or None})
        self._wrote()

        def undo():
            back()
            self._set_mine({"ideas": was})
        self._tell(t("ideaPlaced", n=M.find(self._k.B, x.data["key"]).number), undo)

    @Slot()
    def loadSessions(self):
        """The sessions of the next three weeks in the calendar (read behind: sessionsReady)"""
        k = self._k
        if k is None or not isinstance(k.n.id, int):
            self.sessionsReady.emit([], "")
            return
        needle, day = f"/book/{k.n.id}", datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        def then(found):
            mine = [e for e in found if re.search(re.escape(needle) + r"(?!\d)", e.get("url") or "") and e["end"] > datetime.now()][:5]
            self.sessionsReady.emit([{"title": e["title"], "when": Z.cap(self._desk._say(e["start"], e["allDay"]))} for e in mine], "")
        self._notes._job("sessions", lambda api: agenda.events(api, day, 21), then, quiet=True, undo=lambda: self.sessionsReady.emit([], t("noSessionYet")))

    @Slot(int)
    def addSession(self, at):
        """An appointment with oneself, 45 minutes"""
        k, when, name = self._k, datetime.fromtimestamp(at), self._app.t["calendar_personal"]
        about = {"title": k.title, "url": f"{self._notes._server().rstrip('/')}/apps/orneos_notes/book/{k.n.id}/write"} if isinstance(k.n.id, int) else None
        title = t("sessionOf", t=k.title)

        def then(_made):
            self._tell(t("sessionSet", d=self._desk._say(when, False)))
            self.loadSessions()
        self._notes._job("event", lambda api: agenda.add_event(api, title[:250], when, False, about, name, 45), then)

    # ---- the column and the chapter on the sheet ---------------------------------------------------------------------------------------------------
    @Property(QObject, constant=True)
    def column(self):
        return self._column

    @Property(QObject, constant=True)
    def blocks(self):
        return self._blocks

    @Property(QObject, constant=True)
    def grid(self):
        return self._grid

    @Property(str, notify=changed)
    def cur(self):
        return self._cur

    @Slot(str, result=bool)
    def go(self, key):
        """The scene one is in; the sheet shows its chapter"""
        k = self._k
        if k is None:
            return False
        f = M.find(k.read(), key)
        if f is None:
            loose = next((n for n in k.B.loose if n.data.get("key") == key), None)
            if loose is None:
                return False
            self.adopt(key)
            f = M.find(k.read(), key)
        was = M.find(k.B, self._cur)
        if was is None or was.chapter is not f.chapter:
            self._folds = {}
        self._cur = key
        self._draw()
        self.changed.emit()
        return True

    @Slot(int)
    def fold(self, chapter):
        """A chapter of the column opened or shut"""
        c = M.chapters(self._k.B)[chapter]
        self._folds[chapter] = not self._open_chapter(c)
        self._draw()

    def _open_chapter(self, c):
        f = M.find(self._k.B, self._cur)
        return self._folds.get(c.no, bool(f and f.chapter is c))

    def _scene_row(self, s, i):
        n = s.note
        d, w = n.data if n is not None else {}, n.count[0] if n is not None else 0
        return {"key": s.key, "title": K.title_of(s), "own": n.title if n is not None else s.title, "status": K.status(n), "words": nb(w) if w else "", "color": self._k.color(d["pov"]) if d.get("pov") else "", "at": i, "here": n is not None}

    def _draw(self):
        """The rows of the column and of the sheet follow the book; what did not change stays where it is"""
        k = self._k
        if k is None:
            return
        B, rows, i = k.read(), [], 0
        many, f = len(B.parts) > 1 or bool(B.parts and B.parts[0].title), M.find(B, self._cur)
        every = len(M.chapters(B))
        for pi, p in enumerate(B.parts):
            if many:
                w = k.total([s for c in p.chapters for s in c.scenes])[0]
                rows.append({"kind": "part", "key": f"p{pi}", "title": p.title or t("partNone"), "own": p.title, "words": nb(w) if w else "", "part": pi, "parts": len(B.parts), "last": p.chapters[-1].no if p.chapters else -1})
            for ci, c in enumerate(p.chapters):
                i += 1
                w, open_ = k.total(c.scenes)[0], self._open_chapter(c)
                rows.append({"kind": "chapter", "key": f"c{c.scenes[0].key if c.scenes else i}", "n": i, "chapter": c.no, "title": c.title or t("chapterNone"), "own": c.title, "words": nb(w) if w else "",
                             "here": bool(f and f.chapter is c), "open": open_, "scenes": len(c.scenes), "first": c.scenes[0].key if c.scenes else "", "chapters": every, "begins": ci == 0 and bool(p.title)})
                if open_:
                    rows += [{"kind": "scene", "chapter": c.no, "on": s.key == self._cur, **self._scene_row(s, j)} for j, s in enumerate(c.scenes)]
        if B.loose:
            rows.append({"kind": "loose", "key": "loose", "title": t("looseScenes")})
            rows += [{"kind": "adopt", "key": "l" + str(n.data.get("key")), "scene": str(n.data.get("key")), "title": K.title_of(n)} for n in B.loose]
        self._column.set(rows)
        self._blocks.set([{"key": s.key, "note": s.note.key if s.note is not None else "", **self._sep(s, j), "readonly": s.note is None or s.note.readonly} for j, s in enumerate(f.chapter.scenes)] if f else [])
        self._grid.set(self._grid_rows(B))

    def _sep(self, s, i):
        """What stands above a scene on the sheet"""
        n = s.note
        d = n.data if n is not None else {}
        bits = [K.short(self._k.name_of(d["pov"])) if d.get("pov") else "", Z.say(d["date"]) if d.get("date") else "", self._k.name_of(d["place"]) if d.get("place") else ""]
        return {"first": i == 0, "status": K.status(n), "color": self._k.color(d["pov"]) if d.get("pov") else "", "summary": str(d.get("summary") or ""),
                "sep": " · ".join(x for x in (n.title if n is not None else s.title, ", ".join(x for x in bits if x)) if x) or t("sceneN", n=i + 1)}

    @js_property(notify=changed)
    def chapter(self):
        return self._once('changed', 'chapter', self._chapter_now)

    def _chapter_now(self):
        """The chapter on the sheet"""
        f = M.find(self._k.read(), self._cur) if self._k is not None and self._cur else None
        if f is None:
            return {}
        every = M.chapters(self._k.B)
        after = every[f.number] if f.number < len(every) else None
        return {"at": f.chapter.no, "said": t("chapterN", n=f.number), "title": f.chapter.title, "last": f.chapter.scenes[-1].key, "next": after.scenes[0].key if after and after.scenes else "",
                "nextTitle": f"{f.number + 1}. {after.title or t('chapterNone')}" if after else "", "isLast": after is None}

    # ---- a scene in its field ----------------------------------------------------------------------------------------------------------------------------
    def _scene(self, key):
        f = M.find(self._k.read(), key) if self._k is not None else None
        return f.scene.note if f else None

    @Slot(str, result=str)
    def sheet(self, key):
        """The text of a scene as it is on the sheet"""
        n = self._scene(key)
        if n is None:
            return ""
        shown = P.shown(n.text)
        self._sheets[key] = (shown, n.text)
        return shown

    @Slot(str, result=bool)
    def stale(self, key):
        """The scene changed other than by its field"""
        n, had = self._scene(key), self._sheets.get(key)
        return n is not None and had is not None and had[1] != n.text

    @Slot(str)
    def copy(self, text):
        """To the clipboard, to the sign, as it is read elsewhere: paragraphs parted by an empty line"""
        QGuiApplication.clipboard().setText(text.replace("\n", "\n\n").replace("\u2028", "\n"))

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot(str, result=str)
    def pasted(self, text):
        """What was copied elsewhere, as it is on a sheet"""
        return P.shown(text.replace("\r\n", "\n").replace("\r", "\n"))

    @Slot(str, str, str, result=str)
    def write(self, key, sheet, was):
        """What a field holds; was: what it started from. What came from elsewhere meanwhile is joined to it, never asked about: → the text the field
        should now hold (the same when nothing came)"""
        n = self._scene(key)
        if n is None or n.readonly:
            return sheet
        with self._store.lock:
            row = self._store.note(n.key)
            if row is None:
                return sheet
            content = row["content"]
            now, had, new = M.scene(content)[1], self._sheets.get(key), sheet
            if had is not None and had == (was, now) or P.shown(now) == was:
                text = P.written(sheet, now)
            else:
                # three states of the text alone, then its comments again
                body, tail = comments.split(now)
                base = comments.split(had[1])[0] if had is not None and had[0] == was else P.written(was, body)
                text = M.join(base, P.written(sheet, base), body)[0]
                text = comments.join(text, tail) if tail else text
                new = P.shown(text)
            self._sheets[key] = (new, text)
            if text != now:
                self._store.edit(n.key, content=M.with_scene(content, text=text))
        if text != now:
            self._wrote_scene(n.key)
        return new

    def _wrote_scene(self, key):
        """One text changed: the lists of the notes need not be made again (a book is hundreds of them)"""
        row = self._store.note(key)
        self._notes._notes[key] = row
        self._files.forget()
        self._notes.stateChanged.emit()          # (which looks at the book again)
        self._notes._soon.start()

    @Slot(str, result="QVariantMap")
    def state(self, key):
        """What is said above the sheet: {kind: ok | busy | offline | readonly, text}"""
        n = self._scene(key)
        if n is None:
            return {"kind": "ok", "text": ""}
        if n.readonly or self._ro:
            return {"kind": "readonly", "text": t("readOnly")}
        if not self._notes.online:
            return {"kind": "offline", "text": t("keptHere")}
        row = self._store.note(n.key)
        return {"kind": "busy", "text": t("saving")} if row and row["pending"] else {"kind": "ok", "text": t("saved")}

    @Slot(str, str, result=int)
    def words(self, _key, sheet):
        return M.count(sheet.replace(P.BREAK, "\n"))[0]

    @Slot(str, str, result="QVariantMap")
    def locate(self, sheet, quote):
        """Where words are on the sheet: {start, end}, {} when they are not there"""
        f = Q.locate(sheet, quote)
        return {"start": f.from_, "end": f.to} if f else {}

    # ---- scenes and chapters made, moved, cut, joined ------------------------------------------------------------------------------------------------------
    @Slot(int, str, result=str)
    def addScene(self, chapter, after):
        """After a scene, or at the end of a chapter (-1: the one shown) → its key"""
        self.flush.emit()
        cs = M.chapters(self._k.read())
        x, _undo = self._k.new_scene(cs[chapter] if 0 <= chapter < len(cs) else None, after, self._cur)
        self._cur = x.data["key"]
        self._wrote()
        return self._cur

    @Slot(int, result=str)
    def addChapter(self, after):
        self.flush.emit()
        cs, was = M.chapters(self._k.read()), self._cur
        x, back = self._k.new_chapter(cs[after] if 0 <= after < len(cs) else None)
        self._cur = x.data["key"]
        self._wrote()

        def undo():
            back()
            self._cur = was
        self._tell(t("chapterMade"), undo)
        return self._cur

    @Slot(str, int, result=str)
    def splitScene(self, key, position):
        """The scene cut at this place of the sheet; what follows is the next scene → its key"""
        self.flush.emit()
        n = self._scene(key)
        text = comments.split(n.text)[0]
        at = P.in_file(n.text, position)
        before, after = text[:at], text[at:]
        # cut inside a paragraph: it is two
        if before.strip() and after.strip() and not before.endswith("\n\n"):
            self._store.edit(n.key, content=M.with_scene(n.content, text=comments.join(before.rstrip() + "\n\n" + after.lstrip(), comments.split(n.text)[1])))
            self._files.forget()
        paragraphs = len([x for x in re.split(r"\n{2,}", before.strip("\n")) if x.strip()])
        if not after.strip() or not paragraphs:
            return self.addScene(-1, key)
        y, back = self._k.split(key, paragraphs)
        self._cur = y.data["key"]
        self._wrote()
        self.sceneChanged.emit(key)

        def undo():
            back()
            self._store.edit(n.key, content=M.with_scene(self._store.note(n.key)["content"], text=n.text))
            self._cur = key
        self._tell(t("sceneCut"), undo)
        return self._cur

    @Slot(str, result=str)
    def uniteScene(self, key):
        """Joined to the one before it → the key of the scene that holds both"""
        self.flush.emit()
        done = self._with_hold(lambda: self._k.unite(key))
        if not done:
            return ""
        a, back = done
        self._cur = a.data["key"]
        self._wrote()
        self.sceneChanged.emit(self._cur)

        def undo():
            back()
            self._cur = key
        self._tell(t("sceneUnited"), undo)
        return self._cur

    @Slot(str, result=str)
    def removeScene(self, key):
        """→ the scene to show next"""
        self.flush.emit()
        every = M.scenes(self._k.read())
        i = next((i for i, s in enumerate(every) if s.key == key), -1)
        if i < 0:
            return self._cur
        title, after = K.title_of(every[i]), every[i + 1] if i + 1 < len(every) else every[i - 1] if i else None
        back = self._with_hold(lambda: self._k.remove_scene(key))
        if self._cur == key:
            self._cur = after.key if after else M.scenes(self._k.read())[0].key
        self._wrote()

        def undo():
            back()
            self._cur = key
        self._tell(t("sceneGone", t=title), undo)
        return self._cur

    @Slot(str)
    def adopt(self, key):
        """A scene no chapter holds: back in the one shown"""
        k = self._k
        n = next((x for x in k.read().loose if x.data.get("key") == key), None)
        if n is None:
            return
        f = M.find(k.B, self._cur)
        back = k.change(lambda B: M.add_scene(B, M.Scene(key, n.id if isinstance(n.id, int) else 0, n.title), k.same(B, f.chapter) if f else None))
        self._cur = key
        self._wrote()
        self._tell(t("sceneBack"), back)

    @Slot(str, int, int)
    def moveScene(self, key, chapter, at):
        """at: before the scene at this place, -1 at the end"""
        self.flush.emit()
        k = self._k
        f = M.find(k.read(), key)
        back = k.move_scene(key, M.chapters(k.B)[chapter], None if at < 0 else at)
        if not back:
            return
        title, to = K.title_of(f.scene), M.find(k.B, key)
        self._wrote()
        self._tell(t("sceneMoved", t=title, n=to.number if to else ""), back)

    @Slot(int, int, bool)
    def moveChapter(self, chapter, to, below):
        self.flush.emit()
        cs = M.chapters(self._k.read())
        back = self._k.move_chapter(cs[chapter], cs[to], below) if 0 <= to < len(cs) and to != chapter else None
        if back:
            self._folds = {}
            self._wrote()
            self._tell(t("chapterMoved"), back)

    @Slot(int, str)
    def renameChapter(self, chapter, title):
        cs = M.chapters(self._k.read())
        if 0 <= chapter < len(cs) and self._k.rename_chapter(cs[chapter], book_js.squash(title)):
            self._wrote()

    @Slot(int)
    def uniteChapter(self, chapter):
        self.flush.emit()
        back = self._k.unite_chapter(M.chapters(self._k.read())[chapter])
        if back:
            self._folds = {}
            self._wrote()
            self._tell(t("chapterUnited"), back)

    @Slot(int, result=str)
    def dropChapterAsk(self, chapter):
        """What is said before a chapter that holds words goes; "" when there is nothing to ask"""
        c = M.chapters(self._k.read())[chapter]
        w = self._k.total(c.scenes)[0]
        return tn("chapterDeleteAsk", len(c.scenes), n=len(c.scenes), w=nb(w)) if w else ""

    @Slot(int, result=str)
    def dropChapter(self, chapter):
        self.flush.emit()
        k = self._k
        cs = M.chapters(k.read())
        if len(cs) == 1:
            k.new_chapter(cs[0])
            cs = M.chapters(k.read())
        c, rest = cs[chapter], [x for x in cs if x.no != chapter and x.scenes]
        f, was = M.find(k.B, self._cur), self._cur
        back = self._with_hold(lambda: k.drop_chapter(c))
        if f is None or f.chapter is c:
            after = next((x for x in rest if x.no > chapter), rest[-1] if rest else None)
            self._cur = after.scenes[0].key if after else ""
        self._folds = {}
        self._wrote()

        def undo():
            back()
            self._cur = c.scenes[0].key if c.scenes else was
        self._tell(t("chapterGone"), undo)
        return self._cur

    @Slot(int, str)
    def renamePart(self, part, title):
        def change(B):
            if part >= len(B.parts):
                return False
            B.parts[part].title = book_js.squash(title)
            return True
        if self._k.change(change):
            self._wrote()

    @Slot(int, str)
    def beginPart(self, chapter, title):
        k = self._k
        c = M.chapters(k.read())[chapter]
        back = k.change(lambda B: M.add_part(B, book_js.squash(title), k.same(B, c)))
        if back:
            self._wrote()
            self._tell(t("partMade"), back)

    @Slot(int)
    def dropPart(self, part):
        back = self._k.change(lambda B: M.drop_part(B, B.parts[part]))
        if back:
            self._wrote()
            self._tell(t("partGone"), back)

    @Slot(result="QVariantList")
    def places(self):
        """Every chapter, for a menu: [{head}, {chapter, text, on}]"""
        out, i = [], 0
        for p in self._k.read().parts:
            if p.title:
                out.append({"head": p.title, "chapter": -1, "text": ""})
            for c in p.chapters:
                i += 1
                out.append({"head": "", "chapter": c.no, "text": f"{i}. {c.title or t('chapterNone')}"})
        return out

    @Slot(result="QVariantList")
    def scenes(self):
        """Every scene, for a menu: [{key, text, chapter}]"""
        return [{"key": s.key, "text": K.title_of(s), "chapter": k} for s, _c, _p, k in M.each(self._k.read())]

    @Slot(str, int, result=str)
    def beside(self, key, by):
        """The scene before or after this one"""
        every = [s.key for s in M.scenes(self._k.read())]
        i = every.index(key) + by if key in every else 0
        return every[i] if 0 <= i < len(every) else ""

    @Slot(str, result=str)
    def link(self, key):
        """The address of a scene, to paste elsewhere"""
        n = self._k.n
        address = f"{self._notes._server().rstrip('/')}/apps/orneos_notes/book/{n.id}/write/{key}" if isinstance(n.id, int) else ""
        if address:
            QGuiApplication.clipboard().setText(address)
        return address

    # ---- the card of a scene -----------------------------------------------------------------------------------------------------------------------------------
    def _chip(self, ref):
        x = self._k.card(ref)
        return {"ref": str(ref), "name": self._k.name_of(ref) or "…", "color": self._k.color(ref), "key": M.ref_key(ref), "there": x is not None}

    @Slot(str, result="QVariantMap")
    def card(self, key):
        n = self._scene(key)
        if n is None:
            return {}
        d, f, w = n.data, M.find(self._k.B, key), n.count

        def say(k):
            return str(d.get(k) if d.get(k) is not None else "")
        pov = self._k.name_of(d["pov"]) if d.get("pov") else ""
        return {"key": key, "note": n.key, "title": n.title, "shown": K.title_of(n), "number": f.number, "readonly": n.readonly or self._ro, "status": K.status(n), "tension": whole(d["tension"]) if type(d.get("tension")) in (int, float) else -1,
                "pov": [self._chip(r) for r in M.as_list(d.get("pov"))], "who": [self._chip(r) for r in M.as_list(d.get("who"))], "place": [self._chip(r) for r in M.as_list(d.get("place"))], "threads": [self._chip(r) for r in M.as_list(d.get("threads"))],
                "date": Z.say(d["date"]) if d.get("date") else "", "iso": say("date") if re.match(r"\d{4}-\d\d-\d\d\Z", say("date")) else "", "summary": say("summary"), "goal": say("goal"), "obstacle": say("obstacle"), "outcome": say("outcome"),
                "wants": t("wantsOf", n=K.short(pov)) if pov else t("wants"), "lang": T.lang(self._k.data()),
                "size": f"{tn('wordsN', w[0], n=nb(w[0]))}, {t('signsN', n=nb(w[1]))}, {t('readIn', n=T.minutes(w[0]))}"}

    @Slot(str, str, "QVariant")
    def setCard(self, key, field, value):
        """One field of the card of a scene; "" or null takes it off"""
        n, value = self._scene(key), plain(value)
        if n is None or n.readonly:
            return
        if field == "title":
            if book_js.squash(str(value or "")) != n.title:
                self.flush.emit()
                self._k.rename(n, book_js.squash(str(value or "")))
                self._wrote()
            return
        if field == "date":
            value = Z.read_day(value) if value else None
        elif isinstance(value, str):
            value = value.strip()
        elif isinstance(value, float):
            value = whole(value)
        patch = {field: value if value != "" else None}
        if n.data.get(field) == patch[field] or patch[field] is None and n.data.get(field) in (None, ""):
            return
        self.flush.emit()
        self._k.set(self._scene(key), patch)
        self._wrote()

    @Slot(str, str, str)
    def addRef(self, key, field, ref):
        """Someone, a place or a thread is in the scene; the point of view is someone there too"""
        n = self._scene(key)
        if n is None:
            return
        self.flush.emit()
        n, one = self._scene(key), field in ("pov", "place")
        had = M.as_list(n.data.get(field))
        patch = {field: ref if one else [r for r in had if M.ref_key(r) != M.ref_key(ref)] + [ref]}
        if field == "pov":
            who = M.as_list(n.data.get("who"))
            if not any(M.ref_key(r) == M.ref_key(ref) for r in who):
                patch["who"] = who + [ref]
        self._k.set(n, patch)
        self._wrote()

    @Slot(str, str, str)
    def dropRef(self, key, field, ref):
        self.flush.emit()
        n = self._scene(key)
        rest = [r for r in M.as_list(n.data.get(field)) if M.ref_key(r) != M.ref_key(ref)]
        self._k.set(n, {field: (rest[0] if rest else None) if field in ("pov", "place") else rest})
        self._wrote()

    @Slot(str, str, result="QVariantList")
    def find_cards(self, kind, words):
        """The cards of a kind whose name holds these words: [{ref, name, sub, color}]"""
        f = Z.fold(words.strip())
        return [{"ref": M.ref(x.data["key"], x.title), "name": x.title, "sub": str(x.data.get("role") or ""), "color": self._k.color(x.data["key"])}
                for x in self._k.cards(kind) if not f or f in Z.fold(x.title + " " + str(x.data.get("aliases") or ""))][:40]

    @Slot(str, str, result=str)
    def newCard(self, kind, name):
        """→ its reference"""
        x = self._k.new_card(kind, book_js.squash(name))
        self._wrote()
        return M.ref(x.data["key"], x.title)

    # ---- the margin of the sheet: comments, tasks ------------------------------------------------------------------------------------------------------------------
    @Slot(str, str, result="QVariantList")
    def margin(self, key, sheet):
        """What sits beside the lines of a scene (places on the sheet)"""
        n = self._scene(key)
        return sorted([x for x in self._desk.margin(n.key, sheet) if x["kind"] != "date"] + self._ornis.of_scene(key, sheet) + self._readers.margin(key, sheet), key=lambda x: x["pos"]) if n is not None else []

    @Slot(str, int, str)
    def comment(self, key, position, text):
        """A remark at this place of the sheet"""
        if not text.strip():
            return
        self.flush.emit()
        n = self._scene(key)
        uid, name = self._desk._me()
        at = len(n.content) - len(n.text) + P.in_file(n.text, position)
        self._files.write(n.key, comments.add(n.content, at, uid, name, text)[0])
        self._after_remark(key)

    def _after_remark(self, key):
        self._wrote()
        self.sceneChanged.emit(key)

    @Slot(str, str, str, int)
    def reply(self, key, ref, text, index):
        self.flush.emit()
        self._desk.reply(self._scene(key).key, ref, text, index)
        self._after_remark(key)

    @Slot(str, str, int)
    def dropReply(self, key, ref, index):
        self.flush.emit()
        self._desk.dropReply(self._scene(key).key, ref, index)
        self._after_remark(key)

    @Slot(str, str)
    def resolve(self, key, ref):
        self.flush.emit()
        n = self._scene(key)
        was = n.content
        self._desk.resolve(n.key, ref)
        self._after_remark(key)
        self._tell(self._app.t["resolved_done"], lambda: self._files.write(n.key, M.join_note(self._files.get(n.key).content, was, self._files.get(n.key).content)[0]))

    # ---- its versions -----------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def version(self, content):
        """An earlier version of the file of a scene, as one reads it"""
        text = M.scene(content)[1]
        w = M.count(text)[0]
        return {"text": re.sub(r"[*_~]", "", P.shown(md.bare(text))), "words": tn("wordsN", w, n=nb(w))}

    @Slot(str, str)
    def versionBack(self, key, content):
        """The text of an earlier version, with the card as it is now"""
        self.flush.emit()
        n = self._scene(key)
        was = n.content
        self._files.write(n.key, M.with_scene(was, text=M.scene(content)[1]))
        self._after_remark(key)
        self._tell(t("versionIsBack"), lambda: self._files.write(n.key, was))

    # ---- the cuttings --------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, int, int, str)
    def cutAway(self, key, start, end, sheet):
        """A passage taken off the text is kept, and knows where it came from (the field takes it off itself)"""
        said = sheet[start:end]
        if not said.strip():
            return
        n = self._scene(key)
        text = P.written(said, "").strip()
        before = book_js.squash(md.plain(sheet[max(0, start - 120):start].replace(P.BREAK, " ").replace("\n", " ")))[-60:].strip()
        title = re.sub(r"([\\*_`\[\]~#])", r"\\\1", " ".join(book_js.squash(md.plain(said.replace("\n", " "))).split(" ")[:7]))
        x = self._k.make("cut", M.write("", {"book": "cut", "key": M.new_key(), "from": M.ref(key, K.title_of(n)), "after": before or None, "on": datetime.now().date().isoformat()}, f"# {title}\n\n{text}\n"))
        self._wrote()
        number_text = n.text

        def undo():
            self._files.remove([x.key])
            self._store.edit(n.key, content=M.with_scene(self._store.note(n.key)["content"], text=number_text))
        self._tell(t("cutKept"), undo)

    @Slot(result="QVariantList")
    def cuts(self):
        out = []
        for n in sorted(self._k.notes("cut"), key=lambda x: -x.modified):
            f = M.find(self._k.B, M.ref_key(n.data.get("from")))
            w = n.count[0]
            out.append({"key": n.key, "text": P.shown(md.bare(n.text)), "there": bool(f), "scene": f.scene.key if f else "",
                        "sub": ", ".join(x for x in (t("fromScene", t=K.title_of(f.scene), n=f.number) if f else "", tn("wordsN", w, n=nb(w))) if x)})
        return out

    @Slot(str, bool, int, result="QVariantMap")
    def putBack(self, note, there, position):
        """Back in the text: after the words it followed, or at this place of the scene one is in → {scene, at}"""
        return self._back(note, M.ref_key(self._files.get(note).data.get("from")) if there else self._cur, there, position)

    @Slot(str, str, result="QVariantMap")
    def putIn(self, note, scene):
        """In a scene one chooses: after the words it followed when they are there, else at its end"""
        return self._back(note, scene, True, 0)

    def _back(self, note, key, there, position):
        self.flush.emit()
        x = self._files.get(note)
        n = self._scene(key)
        if n is None:
            return {}
        text, was = comments.split(x.text)[0].strip(), n.text
        body, tail = comments.split(was)
        f = Q.locate(body, str(x.data.get("after") or "")) if there and x.data.get("after") else None
        at = f.to if f else len(body.rstrip()) if there else P.in_file(was, position)
        many = "\n\n" in text or not f
        if many:                                        # paragraphs of their own, after the one of this place
            end = body.find("\n\n", at)
            at = len(body.rstrip()) if end < 0 else end
            new = (body[:at].rstrip("\n") + "\n\n" if body[:at].strip() else "") + text + "\n\n" + body[at:].lstrip("\n")
        else:
            new = body[:at] + " " + text + body[at:]
        new = new.rstrip("\n") + "\n"
        self._files.write(n.key, M.with_scene(n.content, text=comments.join(new, tail) if tail else new))
        self._files.remove([note])
        self._hold([note])
        self._cur = key
        self._wrote()
        self.sceneChanged.emit(key)

        def undo():
            self._files.restore([note])
            self._files.write(n.key, M.with_scene(self._files.get(n.key).content, text=was))
        self._tell(t("cutBack"), undo)
        return {"scene": key, "at": P.on_sheet(self._scene(key).text, new.find(text[:40]) + len(text))}

    @Slot(str)
    def dropCut(self, note):
        self._files.remove([note])
        self._hold([note])
        self._wrote()
        self._tell(t("cutGone"), lambda: self._files.restore([note]))

    # ---- the plan --------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def cards(self):
        """The plan as cards: the chapters, their scenes"""
        out, k = [], self._k
        for p in k.read().parts:
            for ci, c in enumerate(p.chapters):
                w, rows = k.total(c.scenes)[0], []
                for i, s in enumerate(c.scenes):
                    d, sw = s.note.data if s.note is not None else {}, s.note.count[0] if s.note is not None else 0
                    rows.append({**self._scene_row(s, i), "summary": str(d.get("summary") or ""), "tension": whole(d["tension"]) if type(d.get("tension")) in (int, float) else -1, "chapter": c.no,
                                 "foot": ", ".join(x for x in (K.short(k.name_of(d["pov"])) if d.get("pov") else "", Z.say(d["date"]) if d.get("date") else "", tn("wordsN", sw, n=nb(sw)) if sw else "") if x)})
                out.append({"chapter": c.no, "n": c.no + 1, "title": c.title or t("chapterNone"), "own": c.title, "words": nb(w) if w else "", "part": p.title if not ci else "", "partAt": k.B.parts.index(p), "parts": len(k.B.parts),
                            "begins": not ci, "scenes": rows, "chapters": len(M.chapters(k.B)), "lastOfPart": p.chapters[-1].no, "first": c.scenes[0].key if c.scenes else ""})
        return out

    def _grid_rows(self, B):
        out, i = [], 0
        for pi, p in enumerate(B.parts):
            if p.title:
                out.append({"kind": "part", "key": f"p{pi}", "title": p.title})
            for c in p.chapters:
                i += 1
                out.append({"kind": "chapter", "key": f"c{i}", "n": i, "title": c.title or t("chapterNone")})
                for j, s in enumerate(c.scenes):
                    if s.note is None:
                        continue
                    d = s.note.data
                    out.append({"kind": "scene", **self._scene_row(s, j), "pov": K.short(self._k.name_of(d["pov"])) if d.get("pov") else "", "date": Z.say(d["date"]) if d.get("date") else "",
                                "goal": str(d.get("goal") or ""), "obstacle": str(d.get("obstacle") or ""), "outcome": str(d.get("outcome") or ""), "tension": whole(d["tension"]) if type(d.get("tension")) in (int, float) else -1})
        return out

    @Slot(str, result="QVariantMap")
    def threads(self, kind):
        """What crosses the chapters (« thread », or « person »): {chapters: [title], rows: [{key, name, color, cells: [{n, wrote}], from, to}], said}"""
        k = self._k
        cs, rows, said = M.chapters(k.read()), [], []
        for x in k.cards(kind):
            key, cells = x.data.get("key"), []
            for c in cs:
                inside = [s for s in c.scenes if s.note is not None and Q.is_in(s.note, key)]
                cells.append({"n": len(inside), "wrote": any(K.status(s.note) for s in inside)})
            on = [i for i, c in enumerate(cells) if c["n"]]
            hole = max(((b - a, a, b) for a, b in zip(on, on[1:])), key=lambda h: h[0], default=(0, 0, 0))
            if kind == "thread" and len(on) == 1 and len(cs) > 3 and on[0] < len(cs) - 1:
                said.append(t("threadOnce", t=x.title, n=on[0] + 1))
            elif hole[0] > max(4, len(cs) * .25):
                said.append(t("threadHole", t=x.title, a=hole[1] + 1, b=hole[2] + 1))
            rows.append({"key": key, "name": x.title, "color": k.color(key), "cells": cells, "from": on[0] if on else -1, "to": on[-1] if on else -1})
        return {"chapters": [c.title or t("chapterNone") for c in cs], "rows": rows, "said": " ".join([t("threadsHow"), *said[:4]])}

    @Slot(int, str, result="QVariantList")
    def crossing(self, chapter, card):
        """The scenes of a chapter, with whether this card is there: [{key, title, on}]"""
        c = M.chapters(self._k.read())[chapter]
        return [{"key": s.key, "title": K.title_of(s), "on": Q.is_in(s.note, card)} for s in c.scenes if s.note is not None]

    @Slot(str, str)
    def flip(self, key, card):
        self.flush.emit()
        f, x = M.find(self._k.read(), key), self._k.card(card)
        if f and x is not None:
            self._k.flip(f.scene, x)
            self._wrote()

    # ---- the world --------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _face(self, x):
        photo = next(iter(M.as_list(x.data.get("photos"))), "")
        row = self._notes._notes.get(x.key)
        letter = re.sub(r"^(le |la |les |l’|l'|the |der |die |das )", "", x.title or t("untitled"), flags=re.I)[:1].upper() or "?"
        return {"letter": letter, "color": self._k.color(x.data.get("key")) if x.kind != "research" else "", "photo": self._notes._image_url(row, str(photo)) if photo and row else "", "icon": "folder" if x.kind == "research" else ""}

    @Slot(result="QVariantList")
    def world(self):
        """The cards by kind: [{kind, title, rows: [{key, name, sub, face}]}]"""
        out = []
        for kind, title in (("person", "people"), ("place", "places"), ("thread", "planThreads"), ("research", "research")):
            rows = []
            for x in self._k.cards(kind):
                n = len(self._k.where(x.data.get("key"))) if kind != "research" else 0
                rows.append({"key": x.data.get("key"), "name": x.title or t("untitled"), "face": self._face(x), "sub": "" if kind == "research" else str(x.data.get("role") or "") or (tn("scenesN", n) if n else t("nowhereYet"))})
            out.append({"kind": kind, "title": t(title), "rows": rows})
        return out

    @Slot(result=int)
    def secretsCount(self):
        return len(self._k.cards("secret"))

    def _source(self, key, quote=""):
        """« ch. 7 », which opens the scene there"""
        f = M.find(self._k.read(), key) if key else None
        return {"scene": key, "text": t("chShort", n=f.number), "tip": (f.chapter.title + ", " if f.chapter.title else "") + K.title_of(f.scene), "find": quote} if f else None

    @Slot(str, result="QVariantMap")
    def fiche(self, key):
        """A card of the world, whole"""
        k = self._k
        x = k.card(key) if k is not None else None
        if x is None:
            return {}
        d, kind, ro = x.data, x.kind, x.readonly or self._ro
        o = {"key": key, "note": x.key, "kind": kind, "name": x.title, "face": self._face(x), "role": str(d.get("role") or ""), "readonly": ro, "color": k.color(key), "lang": T.lang(k.data())}
        if kind == "research":
            return {**o, "text": P.shown(md.bare(x.text))}
        at, every = k.where(key), M.scenes(k.B)
        chs = [M.find(k.B, s.key).number for s in at]
        pov = [s for s in at if M.ref_key(s.note.data.get("pov")) == key]
        line = t("nowhereYet") if not at else ", ".join(y for y in (tn("scenesOf", len(at), n=len(at), m=len(every)), t("inChapterN", n=chs[0]) if chs[0] == chs[-1] else t("fromTo", a=chs[0], b=chs[-1]),
                                                                    t("povWords", w=nb(k.total(pov)[0])) if pov else "") if y)
        row = self._notes._notes.get(x.key)
        photos = [{"ref": str(p), "url": self._notes._image_url(row, str(p)) if row else ""} for p in M.as_list(d.get("photos"))]
        return {**o, "line": line, "fields": [{"name": f, "label": t("f_" + f), "value": str(d.get(f) if d.get(f) is not None else "")} for f in FIELDS[kind]],
                "facts": [{"text": text, "raw": raw, "source": self._source(where, "" if len(text) > 12 else text)} for where, text, raw in K.facts(x)], "born": Z.say(d["born"]) if d.get("born") else "",
                "died": Z.say(d["died"]) if d.get("died") else "", "aliases": str(d.get("aliases") or ""), "notes": x.text.strip(), "photos": photos,
                "ties": [{"a": a, "b": b, "text": words, "raw": raw, "other": k.name_of(b if a == key else a), "otherKey": b if a == key else a} for a, b, words, raw in (k.links(key) if kind == "person" else [])],
                "goes": [{"title": K.title_of(s), "summary": str(s.note.data.get("summary") or ""), "source": self._source(s.key)} for s in at] if kind == "thread" else [],
                "missing": [] if ro else [{"scene": s.key, "title": K.title_of(s), "quote": q, "source": self._source(s.key, k.names(x)[0])} for s, q in k.unnoted(x)[:12]]}

    @Slot(str, str, "QVariant")
    def setFiche(self, key, field, value):
        x, value = self._k.card(key), plain(value)
        if x is None or x.readonly:
            return
        value = value.strip() if isinstance(value, str) else value
        if field == "name":
            if value and value != x.title:
                self._k.rename(x, book_js.squash(value))
        elif field == "notes":
            if value == x.text.strip():
                return
            self._files.write(x.key, M.with_scene(x.content, text=value + "\n" if value else ""))
        else:
            if field in ("born", "died"):
                value = Z.read_day(value)
            if str(x.data.get(field) if x.data.get(field) is not None else "") == str(value or ""):
                return
            self._k.set(x, {field: value or None})
        self._wrote()

    @Slot(str, str, result=bool)
    def addFact(self, key, text):
        return self._fact(key, text, "")

    def _fact(self, key, text, scene):
        x, text = self._k.card(key), book_js.squash(text)[:300]
        raw, had = f"{scene} {text}" if scene else text, M.as_list(x.data.get("facts"))
        if not text or raw in had:
            return False
        back = self._k.set(x, {"facts": had + [raw]})
        self._wrote()
        self._tell(t("factKept", n=x.title), back)
        return True

    @Slot(str, str, str)
    def keepFact(self, key, scene, text):
        """A passage chosen in the text goes on a card, with its scene"""
        self._fact(key, text, scene)

    @Slot(str, str)
    def dropFact(self, key, raw):
        x = self._k.card(key)
        back = self._k.set(x, {"facts": [f for f in M.as_list(x.data.get("facts")) if str(f) != raw]})
        self._wrote()
        self._tell(t("factGone"), back)

    @Slot(str, str)
    def noteThere(self, key, scene):
        """Named in a scene: it is there ("" for all of them)"""
        self.flush.emit()
        x = self._k.card(key)
        for s, _q in self._k.unnoted(x):
            if not scene or s.key == scene:
                self._k.note_there(s, x)
        self._wrote()

    @Slot(str, str)
    def notThere(self, key, scene):
        x = self._k.card(key)
        self._k.set(x, {"notin": M.as_list(x.data.get("notin")) + [scene]})
        self._wrote()

    @Slot(str)
    def dropCard(self, key):
        x = self._k.card(key)
        self._files.remove([x.key])
        self._hold([x.key])
        self._wrote()
        self._tell(t("cardGone", n=x.title), lambda: self._files.restore([x.key]))

    @Slot(str, "QVariantList")
    def addPhotos(self, key, paths):
        x, refs = self._k.card(key), []
        for path in plain(paths):
            ref = self.setPicture(x.key, str(path.toString() if hasattr(path, "toString") else path))
            if ref:
                refs.append(ref)
        if refs:
            self._k.set(x, {"photos": M.as_list(x.data.get("photos")) + refs})
            self._wrote()

    @Slot(str, str)
    def dropPhoto(self, key, ref):
        x = self._k.card(key)
        back = self._k.set(x, {"photos": [p for p in M.as_list(x.data.get("photos")) if str(p) != ref]})
        self._wrote()
        self._tell(t("photoOff"), back)

    @Slot(str, str, str, str, str)
    def setTie(self, a, b, words, was_a, was_raw):
        """A tie between two people; was: the one it takes the place of; b empty: it goes"""
        if was_raw:
            x = self._k.card(was_a)
            self._k.set(x, {"links": [s for s in M.as_list(x.data.get("links")) if str(s) != was_raw]})
        if b:
            x = self._k.card(a)
            self._k.set(x, {"links": M.as_list(x.data.get("links")) + [f"{b} {book_js.squash(words)}"]})
        self._wrote()

    @Slot(result="QVariantMap")
    def ties(self):
        """{people: [{key, name, letter, color}], links: [{a, b, text, raw}]}"""
        links, ps = self._k.links(), self._k.cards("person")
        on = {k for x in links for k in x[:2]}
        shown = [x for x in ps if x.data.get("key") in on or len(ps) <= 12]
        return {"people": [{"key": x.data.get("key"), "name": x.title, "letter": self._face(x)["letter"], "color": self._k.color(x.data.get("key"))} for x in shown], "all": len(ps),
                "links": [{"a": a, "b": b, "text": w, "raw": raw} for a, b, w, raw in links]}

    @staticmethod
    def _known(x):
        out = {}
        for s in M.as_list(x.data.get("known")):
            m = re.match(r"(reader|k[0-9a-f]{10}) (start|k[0-9a-f]{10})\Z", str(s))
            if m:
                out[m[1]] = m[2]
        return out

    @Slot(result="QVariantMap")
    def secrets(self):
        """Who knows what, since which scene: {people: [{key, name, color}], rows: [{key, name, cells: [{who, text, bad, at}]}], odd}"""
        k = self._k
        ps = sorted(k.cards("person"), key=lambda x: -len(k.where(x.data.get("key"))))[:12]
        rows, odd = [], []
        for x in k.cards("secret"):
            known, cells = self._known(x), []
            for p in [None, *ps]:
                who = p.data.get("key") if p is not None else "reader"
                at = known.get(who, "")
                f = M.find(k.B, at) if at and at != "start" else None
                away = bool(f and p is not None and f.scene.note is not None and not Q.is_in(f.scene.note, who))
                if away:
                    odd.append(t("learnsAway", n=K.short(p.title), s=x.title, c=f.number))
                cells.append({"who": who, "name": p.title if p is not None else t("theReader"), "at": at, "bad": away, "color": k.color(who) if p is not None else "klein",
                              "text": t("fromStart") if at == "start" else t("chShort", n=f.number) if f else "…" if at else t("doesNotKnow")})
            rows.append({"key": x.data.get("key"), "name": x.title, "cells": cells})
        return {"people": [{"key": p.data.get("key"), "name": K.short(p.title), "color": k.color(p.data.get("key"))} for p in ps], "rows": rows, "odd": odd}

    @Slot(str, str, str)
    def learn(self, secret, who, at):
        """at: a scene, « start », or "" for never"""
        x = self._k.card(secret)
        known = self._known(x)
        known.pop(who, None)
        if at:
            known[who] = at
        self._k.set(x, {"known": [f"{a} {b}" for a, b in known.items()]})
        self._wrote()

    # ---- the time ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def time(self, only):
        """The book as it is read and as it took place"""
        k = self._k
        every = [s for s in M.scenes(k.read()) if s.note is not None]
        dated, read, none = Z.order(every)
        ps, lang = Z.periods(dated), T.lang(k.data())
        bad = {c.scene.key for c in Z.checks(k)}
        people = sorted(((sum(Q.is_in(s.note, x.data.get("key")) for s in every), x) for x in k.cards("person")), key=lambda y: -y[0])
        shown, gap, room, most, stack = [], min(64, 260 / (len(ps) - 1)) if len(ps) > 1 else 0, 0, 1, {}
        W, left, pos = 1180, 40, {}
        room = W - 80 - gap * (len(ps) - 1)
        span = sum(math_sqrt(p.to - p.from_ + 1) for p in ps) or 1
        weights = [max(.5 * len(p.list) / max(1, len(dated)) + .5 * math_sqrt(p.to - p.from_ + 1) / span, .09) for p in ps]
        rows = []
        for p, weight in zip(ps, weights):
            w = weight / sum(weights) * room

            def at(v, p=p, x0=left, w=w):
                return x0 + (w / 2 if p.to == p.from_ else 10 + (w - 20) * (v - p.from_) / (p.to - p.from_))
            shown.append({"x": left, "w": w, "years": Z.years(p), "ticks": [{"x": at(min(n, p.to)), "label": label} for n, label in Z.ticks(p, max(1, int(w // 74))) if at(min(n, p.to)) <= left + w - 30]})
            last = ""
            for x in p.list:
                u = at(min(p.to, x.when.mid))
                slot = int(u / 9 + .5)
                stack[slot] = stack.get(slot, 0) + 1
                most = max(most, stack[slot])
                pos[x.scene.key] = {"u": u, "k": stack[slot] - 1, "a": at(x.when.from_), "b": at(x.when.to), "wide": x.when.to > x.when.from_}
                d, f = Z.say(x.scene.note.data.get("date")), M.find(k.B, x.scene.key)
                rows.append({"key": x.scene.key, "years": Z.years(p) if x is p.list[0] else "", "date": "" if d == last else d, "weekday": Z.weekday(x.when.from_) if d != last and x.when.d and not x.when.own else "",
                             "color": k.color(x.scene.note.data.get("pov")) if x.scene.note.data.get("pov") else "", "title": K.title_of(x.scene), "summary": str(x.scene.note.data.get("summary") or ""), "chapter": t("chShort", n=f.number),
                             "off": bool(only) and not Q.is_in(x.scene.note, only)})
                last = d
            left += w + gap
        lines, before = [], None
        for s in every:
            f = M.find(k.B, s.key)
            lines.append({"key": s.key, "color": k.color(s.note.data.get("pov")) if s.note.data.get("pov") else "", "idea": not K.status(s.note), "n": f.number if f.chapter is not before and (len(every) < 70 or f.number % 5 == 1) else 0,
                          "pos": pos.get(s.key), "bad": s.key in bad, "off": bool(only) and not Q.is_in(s.note, only), "title": K.title_of(s), "date": Z.say(s.note.data["date"]) if s.note.data.get("date") else ""})
            before = f.chapter
        back, far, was = 0, None, None
        for x in read:
            if was and not x.when.own and not was.when.own and x.when.to < was.when.from_:
                back += 1
                by = was.when.from_ - x.when.to
                far = (by, x) if far is None or by > far[0] else far
            was = x
        said = tn("backN", back, n=back, c=M.find(k.B, far[1].scene.key).number, d=Z.say(far[1].scene.note.data.get("date"))) if far else ""
        offs, seen = [], set()
        for x in dated:
            if x.when.d and not x.when.own and Z.holiday(x.when, lang) and x.when.from_ not in seen and len(offs) < 12:
                seen.add(x.when.from_)
                offs.append({"text": Z.cap(Z.say_full(x.when.from_)), "sub": t("dayOff_" + lang), "source": self._source(x.scene.key)})
        return {"dated": len(dated), "people": [{"key": x.data.get("key"), "name": K.short(x.title), "color": k.color(x.data.get("key")), "tip": t("layWho", n=x.title)} for n, x in people if n][:6] if dated else [],
                "periods": shown, "lines": lines, "step": min(13, 210 / most), "rows": rows, "back": said, "calendar": any(x.when.d for x in dated), "offs": offs, "ages": self._ages(dated),
                "checks": [{"id": c.id, "scene": c.scene.key, "text": c.text, "source": self._source(c.scene.key, c.find or "")} for c in Z.checks(k)],
                "undated": tn("noDateN", len(none)) if none and not self._ro else "", "none": [{"scene": s.key, "title": K.title_of(s), "said": str(s.note.data.get("date") or ""), "source": self._source(s.key)} for s in none[:60]] if not self._ro else []}

    def _ages(self, dated):
        k, dated, out = self._k, [x for x in dated if not x.when.own], []
        ps = Z.periods(dated)
        for x in k.cards("person") if dated else ():
            d = x.data
            b, said = Z.read(d.get("born")), []
            if b and not b.own:
                for p in ps:
                    mine = [y for y in p.list if Q.is_in(y.scene.note, d.get("key"))]
                    if mine:
                        a, z = Z.age(d["born"], mine[0].when.from_), Z.age(d["born"], mine[-1].when.to)
                        if a >= 0:
                            said.append(t("ageIn", a=a if a == z else f"{a}-{z}", y=Z.years(p)))
            if b or not self._ro:
                out.append({"key": d.get("key"), "name": x.title, "ages": ", ".join(said) or ("" if not b or b.own else Z.say(d.get("born"))), "ask": not b, "born": str(d.get("born") or "")})
        return out[:20]

    @Slot(str, str)
    def fine(self, key, id_):
        """« C’est voulu »: never said again of this scene"""
        n = self._scene(key)
        back = self._k.set(n, {"fine": M.as_list(n.data.get("fine")) + [id_]})
        self._wrote()
        self._tell(t("leftSo"), back)

    # ---- any scene, any card, any word ----------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result="QVariantList")
    def find(self, words):
        """[{kind: scene | card kind, key, title, sub, find}]"""
        k, q = self._k, words.strip()
        f, hits, cards = Z.fold(q), [], []
        for s, c, _p, n in M.each(k.read()):
            if s.note is None:
                continue
            text, title = s.note.text, K.title_of(s)
            p = Z.fold(text).find(f) if f else -1
            if not f or f in Z.fold(title) or p >= 0:
                a = max(0, p - 34)
                hits.append({"kind": "scene", "key": s.key, "title": f"{n}. {title}", "sub": ("…" if a else "") + book_js.squash(md.plain(text[a:p + len(q) + 60].replace("\n", " "))) if p >= 0 else c.title, "find": q if p >= 0 else ""})
        for x in k.notes() if f else ():
            if x.kind != "scene" and (f in Z.fold(x.title + " " + str(x.data.get("aliases") or "")) or f in Z.fold(x.text)):
                cards.append({"kind": x.kind, "key": x.data.get("key") or "", "note": x.key, "title": x.title, "sub": t("kindOf_" + x.kind) if "kindOf_" + x.kind in STRINGS else "", "find": ""})
        return hits[:30 if f else 12] + cards[:12]

    # ---- a manuscript --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot("QVariantList")
    def read(self, paths):
        """Files, a folder (a Scrivener project is one), a zip: read behind, then readDone or readFailed"""
        files = []
        for path in plain(paths):
            path = str(path.toString() if hasattr(path, "toString") else path)
            path = Path(QUrl(path).toLocalFile() if path.startswith("file:") else path)
            if path.is_dir():
                files += [(str(x.relative_to(path.parent)).replace(os.sep, "/"), x.read_bytes) for x in sorted(path.rglob("*")) if x.is_file()]
            elif path.is_file():
                files.append((path.name, path.read_bytes))
        self._asked += 1
        asked = self._asked

        def run():
            try:
                D = I.read([(n, r if callable(r) else lambda r=r: r) for n, r in files])
                if not any(b.k in ("p", "scene") for b in D.blocks):
                    raise I.Broken(t("nothingToImport"))
                w = I.ways(D)
                done = (D, w, I.cut(D, w.chapter, w.scene, w.title))
            except I.Broken as error:
                message = str(error)
                self._notes._ran.emit(lambda: self._read_failed(asked, message))
                return
            except Exception:  # noqa: BLE001 - a file of elsewhere: it is said, nothing else stops
                traceback.print_exc()
                self._notes._ran.emit(lambda: self._read_failed(asked, t("impBroken")))
                return
            self._notes._ran.emit(lambda: self._read_done(asked, *done))
        self._notes._fetch.submit(run)

    def _read_failed(self, asked, message):
        if asked == self._asked:
            self.readFailed.emit(message)

    def _read_done(self, asked, D, w, cut):
        if asked != self._asked:
            return
        self._read = (D, w)
        name = self._desk._me()[1] if self._app.account() else ""
        author = D.author if D.author and not re.match(r"(unknown|auteur|user|utilisateur|microsoft|windows user)", D.author, re.I) else name

        def chapters(v, n):
            return tn("impH", n, l=v[1], n=n) if v[0] == "h" else t("impNoChapter") if v == "none" else t("impWord" if v == "word" else "impPage", n=n)

        def scenes(v, n):
            return t("impNoScene") if v == "none" else t({"sep": "impSep", "gap": "impGap", "h": "impHead", "scene": "impBinder"}[v], n=n)
        self.readDone.emit({"title": I.guess_title(D, w, cut), "author": author[:150], "chapter": w.chapter, "scene": w.scene, "chapters": [{"value": v, "text": chapters(v, n)} for v, n in w.chapters],
                            "scenes": [{"value": v, "text": scenes(v, n)} for v, n in w.scenes], **self._tree(D, cut)})

    def _tree(self, D, B):
        rows, i = [], 0
        for p in B.parts:
            if p.title:
                rows.append({"part": p.title, "n": 0, "title": "", "said": "", "words": ""})
            for c in p.chapters:
                i += 1
                w, said = sum(s.words for s in c.scenes), md.plain(c.scenes[0].text.split("\n\n")[0]) if c.scenes else ""
                if len(rows) < 600:
                    rows.append({"part": "", "n": i, "title": c.title or t("chapterN", n=i), "said": said[:140], "words": nb(w) + (f" · {len(c.scenes)}" if len(c.scenes) > 1 else "")})
        parts = tn("partsN", len(B.parts), n=len(B.parts)) if len(B.parts) > 1 or B.parts and B.parts[0].title else ""
        left = [t("impFront", s=B.front[:160]) if B.front else "", tn("impPics", D.pics) if D.pics else "", tn("impRemarks", D.remarks) if D.remarks else "", tn("impCards", len(D.cards)) if D.cards else ""]
        return {"rows": rows, "words": tn("wordsN", B.words, n=nb(B.words)), "sum": ", ".join(x for x in (parts, tn("chaptersN", B.chapters, n=B.chapters), tn("scenesN", B.scenes, n=B.scenes)) if x),
                "left": " ".join(x for x in left if x), "ok": B.scenes > 0}

    @Slot(str, str, result="QVariantMap")
    def recut(self, chapter, scene):
        D, w = self._read
        return self._tree(D, I.cut(D, chapter, scene, w.title))

    @Slot(str, str, str, str, str, result="QVariantMap")
    def bring(self, chapter, scene, title, author, into):
        """The manuscript as a new book, or at the end of one → {key, scene}; the cloud receives it behind"""
        D, w = self._read
        cut = I.cut(D, chapter, scene, w.title)
        K_ = K.Open(self._files, into) if into else None
        index, first, back = K.bring(self._files, D, cut, title, author, K_, self._app.lang)
        self._read = None
        self._wrote()

        def undo():
            back()
            if not into and self._k is not None and self._k.key == index.key:
                self._k = None
                self.gone.emit()
        self._tell(t("impDone", n=tn("scenesN", cut.scenes, n=cut.scenes), t=M.parse(index.content).title or t("bookUntitled")), undo)
        return {"key": index.key, "scene": first.data["key"] if first else ""}


def math_sqrt(x):
    return x ** .5
