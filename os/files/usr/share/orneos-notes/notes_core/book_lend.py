"""What an open book lends to the one Ornis (js/livre-ornis.js, L.lend): its plan and the passages found for each question, what one may begin with, its role in the menu, the scenes an
answer names; a passage or a character for a moment."""
from notes_core import book as K_, book_ai as A, book_ask as W, book_md as md, book_model as M, book_reading as R
from notes_core.book_time import t


def ideas(k, here=""):
    """Three questions of this book"""
    f, people = M.find(k.read(), here) if here else None, k.cards("person")
    top = max(people, key=lambda x: len(k.where(x.data.get("key")))) if people else None
    out = [t("orQ_scene", n=f.number) if f and f.scene.note is not None and f.scene.note.count[0] else "", t("orQ_threads"), t("orQ_person", n=K_.short(top.title or t("untitled"))) if top else "", t("orQ_promise")]
    return [x for x in out if x][:3]


class BookHost:
    """o: BookOrnis; k: the book, as long as it is the one open"""
    own = True

    def __init__(self, o, k):
        self._o, self._k, self.id = o, k, "book-" + k.key

    def label(self):
        return A.label_of(self._k)

    def about(self):
        o, k = self._o, self._k
        if not o.on:
            return None
        return {"label": self.label(), "small": t("orRoleWrite" if A.role(k) == "write" else "orRoleRead"), "kind": "book", "icon": "books", "face": {"cover": o.cover()}, "ph": t("orPh"), "stay": True,
                "menu": lambda item: o.menuAsked.emit(item, "role"), "ready": self._ready()}

    def _ready(self, key="", passage=""):
        o, k = self._o, self._k

        def ready(q, before, status, done, failed):
            told = o.told()
            stop = o.stop_()

            def found(text):
                for m in told:
                    m["told"] = True
                done(text)
                o.used()
            R.run(W.found(k, q, before, key or o.here, passage, [o.shown(m) for m in told], status), o.serve(stop), found, lambda error: failed(error.stopped))
            return stop.halt
        return ready

    def passage(self, key, words):
        """A passage of the book, for one question"""
        said = A.one(md.plain(words))
        return {"label": self.label(), "small": "« " + said[:60] + ("…" if len(said) > 60 else "") + " »", "kind": "passage", "icon": "text", "ph": t("do_askPh"), "back": self.about, "ready": self._ready(key, words)}

    def speaker(self, x, until):
        """A character: their card, and what they have lived up to that scene; they do not know the rest of the book"""
        o, k = self._o, self._k
        f, talk = M.find(k.read(), until) if until else None, W.Talk(k, x, until)
        name = x.title or t("untitled")
        return {"label": t("talkingTo", n=name), "small": t("talkUntil", n=f.number) if f else t("talkEnd"), "kind": "person", "icon": "contacts", "face": o.face(x), "ph": t("talkPh", n=K_.short(name)), "stay": True,
                "who": x, "until": until, "back": self.about, "menu": lambda item: o.menuAsked.emit(item, "until"), "take": lambda q: o.speak(q, x, talk)}

    def welcome(self, about):
        x = (about or {}).get("who")
        return t("talkLead", n=x.title or t("untitled")) + " " + t("talkNote") if x is not None else t("orLead" if self._o.on else "orOffLead")

    def ideas(self, about):
        if not self._o.on:
            return [{"text": t("orLet"), "icon": "sliders", "act": True}]
        if (about or {}).get("who") is not None:
            return [{"text": t(f"talkQ{i}"), "icon": "chat"} for i in range(1, 5)]
        return [{"text": x, "icon": "chat"} for x in ideas(self._k, self._o.here)]

    def let(self, item):
        self._o.menuAsked.emit(item, "role")

    def links(self, text):
        return self._o.links(text, self._k)

    def follow(self, link):
        if not link.startswith("scene:"):
            return False
        self._o.followed.emit(link)
        return True
