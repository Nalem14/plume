"""What Notes lends to the one Ornis, the panel beside it (ornis_core/beside.py): the note open, with its text as it is when one asks (js/carnet-note.js, lend), or the book open
(book_lend.py). Plume gives its panel (suite.py), the window of Notes its own (side.py); without either, chat is None and what needs it says so."""
from PySide6.QtCore import QObject, Signal, Slot


class NoteHost:
    own = False

    def __init__(self, lender, key):
        self._l, self.key, self.id = lender, key, "note-" + key

    def _note(self):
        d = self._l.notes.detail(self.key)
        return d if d and not d.get("trashed") else None

    def label(self):
        d = self._note()
        return (d["title"] if d else "") or self._l.t["untitled"]

    def about(self):
        d, one = self._note(), self._l.chosen(self.key)
        if d is None or not one and not d["content"].strip():
            return None
        said = " ".join(one.split())
        return {"label": self.label(), "small": f"« {said[:60]}{'…' if len(said) > 60 else ''} »" if one else "", "icon": "note", "kind": "selection" if one else "note", "max": 45000,
                "ready": lambda q, before, status, done, failed: self._read(one, d, done)}

    def _read(self, one, was, done):
        """Its text now, not when it was opened"""
        self._l.lookAsked.emit()
        d = self._note() or was
        done("A note of Orneos Notes, open on the screen" + (f" (note id {d['rid']}, for the tools of Notes)" if d.get("rid") else "") + (f", in the folder {d['folder']}" if d["folder"] else "")
             + (f".\nThe question is about this passage of it:\n{one}\n\nThe whole note:" if one else ":") + "\n\n" + d["content"][:40000])
        return lambda: None

    def welcome(self, _about):
        return ""

    def ideas(self, _about):
        return [{"text": self._l.t[k], "icon": i} for k, i in (("beside_summary", "ornis"), ("beside_mail", "mail"), ("beside_todo", "checklist"))]

    def let(self, _item):
        pass

    def links(self, text):
        return text

    def follow(self, _link):
        return False


class Lender(QObject):
    moved = Signal()                 # another note, another book, or none
    lookAsked = Signal()             # what is typed goes in the note, before it is read
    closed = Signal()                # the button of the window alone, while the panel is open
    missing = Signal(str)            # no panel of Ornis here: said

    def __init__(self, app, library, books):
        super().__init__(library)
        self.notes, self.t, self._books = library, app.t, books
        self.host = None
        self.find = lambda: None     # the conversation of the panel: suite.py, side.py
        self._chosen = ("", "")
        self._what, self._views = "", None
        books.ornis.lender = self

    @property
    def chat(self):
        """The one Ornis, or None (said)"""
        chat = self.find()
        if chat is None:
            self.missing.emit(self.t["beside_missing"])
        return chat

    def give(self, chat):
        """What is open, lent to the panel"""
        if self._views and chat.turnView is not self._views[0]:
            chat.set_views(*self._views)
        chat.attach(self.host)

    @Slot("QVariant", "QVariant")
    def setViews(self, turn, face):
        """How BookMode.qml draws a turn of the page, and the face of what is lent"""
        self._views = (turn, face)
        self.moved.emit()

    @Slot(str, result=bool)
    def follow(self, link):
        """A scene named in a turn: on a small window the panel steps aside"""
        chat = self.find()
        return chat is not None and chat.followLink(link)

    def chosen(self, key):
        return self._chosen[1] if self._chosen[0] == key else ""

    @Slot(str)
    def show(self, what):
        """note:<key>, book:<key>, or "" """
        if what == self._what:
            return
        self._what = what
        kind, _, key = what.partition(":")
        self._chosen = ("", "")
        self.host = NoteHost(self, key) if kind == "note" and key else self._books.ornis.host() if kind == "book" and key else None
        self.moved.emit()

    @Slot(str, str)
    def choose(self, key, text):
        """The passage chosen in the note, or what it holds changed"""
        text = text.strip()
        self._chosen = (key, text if len(text) >= 20 else "")
        self.again()

    @Slot()
    def again(self, force=False):
        chat = self.find()
        if chat is not None and self.host is not None:
            chat.again(force)

    @Slot(result=bool)
    def ask(self):
        """« Poser une question à cette note »: Ornis beside, on a new conversation"""
        chat = self.find()
        if chat is None or self.host is None:
            return False
        chat.start()
        return True

    @Slot(result=bool)
    def toggle(self):
        """The button of the book, in the window of Notes alone"""
        chat = self.chat
        if chat is None:
            return False
        if chat.panelShown:
            self.closed.emit()
        else:
            chat.besideWanted.emit()
            chat.focusWanted.emit()
        return True
