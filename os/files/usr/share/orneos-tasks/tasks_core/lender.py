"""The task whose card is open, lent to the one Ornis beside (Plume: suite.py), as the panel of the web reads it on the page (ornis-panel.js): its name, what its card says."""
from PySide6.QtCore import QObject, Signal

from ornis_open import Open


def told(library, key):
    """(its name, everything its card shows), in the words of the card"""
    t = library.book.by_key.get(key)
    if t is None:
        return None
    say, card, book = library.w.say, library.card_of(key), library.book
    title = t.get("title") or say("untitled")
    out = ["The task open on the screen, in Orneos Tasks" + (f" (uid {t['uid']}, for the tools of Tasks)" if t.get("uid") else "") + f", in the list « {card['list']} »"
           + ("" if card["edit"] else ", which the account can only read") + ":", "", title, ""]
    if card["up"]:
        out.append(f"{say('subtasks')} < {card['up']['title']}")
    for row in card["rows"]:
        value = f"{row['slider']} %" if row.get("slider") else (row.get("who") or {}).get("name") or ", ".join(row.get("lines") or []) or row.get("raw") or row.get("value") or ""
        if value:
            out.append(f"{row['label']}: {value}" + (f" ({row['sub']})" if row.get("sub") else ""))

    def steps(t, depth):
        for kid in book.kids(t):
            if len(out) < 220 and depth < 6:
                out.append("  " * depth + ("- [x] " if kid.get("closed") else "- [ ] ") + (kid.get("title") or say("untitled")))
                steps(kid, depth + 1)
    if book.kids(t):
        out += ["", say("subtasks") + ":"]
        steps(t, 0)
    if card["notes"].strip():
        out += ["", say("notes") + ":", card["notes"].strip()]
    if card["links"]:
        out += ["", say("links") + ":", *(f"- {x.get('title') or x.get('url') or ''}" + (f" ({x['sub']})" if x.get("sub") else "") for x in card["links"])]
    if card["history"]:
        out += ["", card["history"]]
    return title, "\n".join(out)


class Lender(QObject):
    moved = Signal()                                # another task, or none

    def __init__(self, library):
        super().__init__(library)
        self._library, self.host, self._name = library, None, ""
        library.cardChanged.connect(self._look)
        library.selChanged.connect(self._look)

    def _look(self):
        key = self._library.card.get("key") or ""
        got = told(self._library, key) if key else None
        ident, name = ("task-" + key, got[0]) if got else ("", "")
        if ident == (self.host.id if self.host else "") and name == self._name:
            return
        if not ident:
            self.host = None
        elif self.host is None or self.host.id != ident:
            self.host = Open(ident, "task", "checklist", lambda: told(self._library, key))
        self._name = name
        self.moved.emit()

    def give(self, chat):
        same = chat.lent == (self.host.id if self.host else "")
        chat.attach(self.host)
        if same and self.host:                      # the same one, renamed
            chat.again()
