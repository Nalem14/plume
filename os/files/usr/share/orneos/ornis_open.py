"""One thing open on a page, lent to the one Ornis beside it (ornis_core/beside.py: what a host is): the task of Tâches (tasks_core/lender.py), the event of Agenda
(plume_core/lender.py). Its name goes on the box while its card is open; its text is read when a question goes, not when the card opened."""


class Open:
    own = False                                     # no conversation of its own

    def __init__(self, ident, kind, icon, read):
        """read() → (its name, its text), or None once it is gone"""
        self.id, self._kind, self._icon, self._read = ident, kind, icon, read

    def label(self):
        got = self._read()
        return got[0] if got else ""

    def about(self):
        got = self._read()
        return {"label": got[0], "small": "", "kind": self._kind, "icon": self._icon, "max": 20000,
                "ready": lambda _q, _before, _status, done, _failed: self._now(got, done)} if got else None

    def _now(self, was, done):
        done((self._read() or was)[1])
        return lambda: None

    def welcome(self, _about):
        return ""

    def ideas(self, _about):
        return None                                 # those of the module (Main.qml of Plume)

    def let(self, _item):
        pass

    def links(self, text):
        return text

    def follow(self, _link):
        return False
