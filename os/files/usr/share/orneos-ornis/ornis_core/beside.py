"""What the page open beside Ornis lends it (js/ornis-panel.js and js/ornis-chat.js on the web). There is one Ornis, the panel of Ctrl+J, never another beside it: an app that knows more
about what it shows (a book, a note) lends it with attach(host), and what it does itself shows here too, as turns of the conversation (aside).

host: an object with
    id, own           what is open; own: it has a conversation of its own, found again when one comes back to it
    label()           its name, as in about()
    about()           → {label, small, kind, icon, face, ph, stay, menu(item), ready, take(q), back(), text, max} or None: what goes with the questions
                      stay: it stays joined after a question; back(): what takes its place once it has gone, or is taken away
                      ready(q, before, status, done, failed) → stop: what is looked up for this very question; done(text joined), failed(stopped)
                      take(q): the page answers itself (a character of a book)
    welcome(about)    the sentence of a new conversation ("" : Ornis's own)
    ideas(about)      → [{text, icon, act}] or None (Ornis's own); act: a click calls let(item) instead of asking
    let(item)         the click on such an idea
    links(text)       an answer about it, its own links in it
    follow(link)      → True when the link was one of them
"""
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

KEPT = 40                        # the pages whose conversation is found again


def label_of(text) -> str:
    """As ornis_chat.about_block writes it: the label of a question read from the cloud is compared with it"""
    return " ".join(str(text or "").replace("]", ")").split())[:160]


class Aside:
    """A turn the page makes itself: its row is given again as it changes, then it ends"""

    def __init__(self, chat, key, sid, after, at, row, stop):
        self._chat, self.key, self.sid, self.after, self.at, self.row, self.stop = chat, key, sid, after, at, dict(row), stop

    def put(self, row):
        self.row = dict(row)
        self._chat._aside_moved(self)

    def end(self):
        self._chat._end_aside(self)


class Beside(QObject):
    hostChanged = Signal()          # what the page lends: its welcome, its ideas
    besideWanted = Signal()         # the page has something to show here: the panel opens
    besideLeft = Signal()           # a link was followed into the page: on a small window the panel steps aside
    focusWanted = Signal()          # the message box, to write in
    viewsChanged = Signal()

    def __init__(self):
        super().__init__()
        self._host, self._about, self._dropped, self._asked_of = None, None, "", ""
        self._asides, self._aside, self._aside_n = [], None, 0
        self._turn_view = self._face_view = None
        self._looking, self._settle_due, self._linked = "", False, {}

    # ---- what is lent --------------------------------------------------------------------------------------------------------------------------------------------
    def attach(self, host):
        """What the page shows, or None when it is left"""
        was = self._host
        if host is None and was is None:
            return
        same = host is not None and was is not None and host.id == was.id
        self._host = host
        a = self._about
        if a and host is not None and a.get("page"):              # what the module shows around it (the days of the Agenda) gives it its place
            a = self._about = None
        if a and a.get("host") and (host is None or a["host"] != host.id or same and a.get("stay") and not a.get("back")):
            self._about = None
        self._linked = {}
        if not same:
            self._dropped = ""
            # what the page left said here was not a conversation of the cloud's (a character of the book…)
            if not self._current and not self._messages and self._here() and not self.occupied:
                self.open("")
        if self.panelShown and not same:
            self.settle()
        elif self.panelShown:
            self.offer()
        self._host_moved()

    @property
    def lent(self):
        """The id of what is lent, "" when nothing is"""
        return self._host.id if self._host is not None else ""

    def _host_moved(self):
        self.filesChanged.emit()
        self.hostChanged.emit()
        self._rows_later()

    @property
    def _blank(self):
        return not self._current and not self._messages and not self._here()

    def _kept(self):
        return dict(self._app.pref("ornis_of") or {})

    def _keep(self, turn):
        """The conversation of a book, found again there"""
        a, sid = turn.get("about") or {}, turn["session"]
        if a.get("host"):
            self._asked_of = a["host"]
        if a.get("own") and sid:
            kept = self._kept()
            if kept.get(a["host"]) != sid:
                kept.pop(a["host"], None)
                kept[a["host"]] = sid
                self._app.setPref("ornis_of", dict(list(kept.items())[-KEPT:]))

    def settle(self):
        """The conversation of what is open, or a new one; what one is writing or reading the answer of is left alone"""
        h = self._host
        if h is not None and h.own and not self.occupied and not self._drafts.get(self._current, "").strip():
            was = self._kept().get(h.id, "")
            if was and self._state != "ready":
                self._settle_due = True                 # the list of the conversations is on its way
            elif was != self._current or not was:
                known = was if any(s["id"] == was for s in self._sessions) else ""
                if known or self._current:
                    self.open(known)
        self.offer()

    def offer(self):
        """What is open goes with the next question"""
        h = self._host
        if h is None or self._about or self._dropped == h.id or not h.own and not self._blank and self._asked_of == h.id:
            return
        self._about = self._join(h.about())
        self._host_moved()

    def _join(self, about):
        return dict(about, host=self._host.id, own=self._host.own) if about and self._host is not None else dict(about) if about else None

    def again(self, force=False):
        """What the page lends has other words now (its role, its name)"""
        h, a = self._host, self._about
        if h is None:
            return
        if force:
            self._dropped = ""
        if not a or a.get("host") == h.id and not a.get("back"):
            self._about = None
            if self.panelShown:
                self.offer()
        self._linked = {}
        self._host_moved()

    def lend(self, about, fresh=False):
        """Something for a moment (a passage to ask about, a character to talk to); fresh: in a new conversation"""
        self._wanted()
        if fresh and not self._blank:
            self.open("")
        self._about = self._join(about)
        self._host_moved()
        self.focusWanted.emit()

    def start(self):
        """A new conversation about what is open"""
        self._wanted()
        self.newChat()
        self.focusWanted.emit()

    def _wanted(self):
        if not self.panelShown:
            self.besideWanted.emit()

    def _next_about(self, about):
        """What stays joined once a question has gone"""
        if not about:
            return None
        return about if about.get("stay") else self._join(about["back"]()) if about.get("back") else None

    @Slot()
    def dropAbout(self):
        """Its cross: what was lent for a moment gives its place back, the rest goes"""
        a, self._about = self._about, None
        if a and a.get("back"):
            self._about = self._join(a["back"]())
        elif a:
            self._dropped = a.get("host") or ""
        self._host_moved()

    @Slot(QObject)
    def aboutMenu(self, item):
        a = self._about or {}
        if a.get("menu"):
            a["menu"](item)

    def _mine(self):
        a = self._about
        return a if a and self._host is not None and a.get("host") == self._host.id else None

    @Property(str, notify=hostChanged)
    def hostLead(self):
        return self._host.welcome(self._mine()) or "" if self._host is not None else ""

    @Property("QVariantList", notify=hostChanged)
    def hostIdeas(self):
        return self._host.ideas(self._mine()) or [] if self._host is not None else []

    @Slot(QObject)
    def hostLet(self, item):
        if self._host is not None:
            self._host.let(item)

    @Slot(str, result=bool)
    def followLink(self, link):
        if self._host is None or not self._host.follow(link):
            return False
        self.besideLeft.emit()
        return True

    # ---- the turns the page makes itself: shown, not kept in the cloud -------------------------------------------------------------------------------------------
    def set_views(self, turn, face):
        """How the page draws them, and the face of what it lends (QML components)"""
        self._turn_view, self._face_view = turn, face
        self.viewsChanged.emit()

    @Property(QObject, notify=viewsChanged)
    def turnView(self):
        return self._turn_view

    @Property(QObject, notify=viewsChanged)
    def faceView(self):
        return self._face_view

    def aside(self, row, stop):
        """→ Aside, or None while Ornis writes"""
        self._wanted()
        if self._busy:
            self.problem.emit(self._t["aside_busy"])
            return None
        if self._aside is not None:
            self._end_aside(self._aside, True)
        h = self._host
        if h is not None and h.own and self._current and self._kept().get(h.id) != self._current:
            self.open("")
        self.offer()
        self._aside_n += 1
        last = self._messages[-1]["id"] if self._messages else ""
        a = Aside(self, f"aside-{self._aside_n}", self._current, None if self._loading else last, len(self._messages), row, stop)
        self._asides.append(a)
        self._aside = a
        self.changed.emit()
        self.streamChanged.emit()
        return a

    def _aside_moved(self, aside):
        if aside.sid == self._current:
            self._rows_later()
            self.streamChanged.emit()       # the view follows it

    def _end_aside(self, aside, stopped=False):
        if stopped and self._aside is aside:
            aside.stop()
        if self._aside is not aside:
            return
        self._aside = None
        self.streamChanged.emit()
        self.changed.emit()
        if not stopped:
            QTimer.singleShot(0, self._send_later)

    def _leave_asides(self, session_id):
        """Another conversation opens"""
        if self._aside is not None and self._aside.sid != session_id:
            self._end_aside(self._aside, True)
        if not session_id:
            self._asides = [a for a in self._asides if a.sid]

    def _here(self):
        return [a for a in self._asides if a.sid == self._current]

    def _with_asides(self, rows):
        """Each one after the message that was the last when it was made"""
        for a in self._here():
            at = -1
            if a.after:
                at = next((i for i, m in enumerate(rows) if m["id"] == a.after), min(a.at, len(rows)) - 1)
            while at + 1 < len(rows) and rows[at + 1]["role"] == "aside":
                at += 1
            rows.insert(at + 1, {"id": a.key, "role": "aside", "content": "", "turn": a.row})
        return rows

    def _linked_rows(self, rows):
        """The answers about what is open, with the links of its page"""
        h = self._host
        label, mine = label_of(h.label()) if h is not None and any(m.get("about") for m in rows) else "", False
        for m in rows:
            if m["role"] == "human":
                mine = bool(label) and label_of(m.get("about")) == label
            elif mine and m["role"] == "assistant" and m["content"]:
                if m["content"] not in self._linked:
                    self._linked[m["content"]] = h.links(m["content"])
                m["shown"] = self._linked[m["content"]]
        return rows

    # ---- what is looked up for a question, before it goes ---------------------------------------------------------------------------------------------------------
    def _prepare(self, turn, go):
        """The passages of the book that speak of it… then the question goes"""
        def status(text):
            if self._turn is turn:
                self._looking = text
                self.streamChanged.emit()

        def over():
            turn["halt"] = None
            if self._turn is turn:
                self._looking = ""

        def done(text):
            over()
            if turn["who"] != self._who:                  # another account meanwhile
                return
            turn["sent"], turn["ready"] = turn["make"](text), None
            turn["local"]["signs"] = turn["sent"]
            go()

        def failed(stopped):
            over()
            if turn["who"] != self._who:
                return
            if not stopped:
                self._unsent_.emit(turn, "failed")
                return
            # stopped before it had gone: it comes back in the box
            self._messages = [m for m in self._messages if m["id"] != turn["local"]["id"]]
            self._give_back(turn)
            self.changed.emit()
        had = [m for m in self._messages if m["id"] != turn["local"]["id"]]
        since = next((i for i in range(len(had) - 1, -1, -1) if had[i].get("compact")), 0)
        turn["halt"] = turn["ready"](turn["text"], had[since:], status, done, failed)
