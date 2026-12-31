"""The drafts of a book, as their page shows them: kept as it was one day, read again, compared scene by scene with another state, put back in part or whole
(js/livre-drafts.js). The files and what is done with them: book_draft.py. Everything here can be undone."""
import re
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Slot

from notes_core import book_draft as D, book_md as md, book_model as M, book_time as Z
from notes_core.book_js import squash
from notes_core.book_time import nb, t, tn


def day(at):
    d = date.fromtimestamp(at)
    return Z.say(d.isoformat())


class BookDrafts(QObject):
    changed = Signal()

    def __init__(self, books, app, library, theme):
        super().__init__(books)
        self._b, self._app, self._notes, self._theme = books, app, library, theme

    @property
    def _k(self):
        return self._b._k

    # ---- the drafts -------------------------------------------------------------------------------------------------------------------------------------------
    def notes(self):
        """The last one first"""
        return sorted(self._k.notes("draft"), key=lambda n: (-D._whole(n.data.get("made")), -n.modified)) if self._k is not None else []

    def _named(self, n):
        return n.title or t("untitled")

    def _find(self, key):
        return next((n for n in self.notes() if n.data.get("key") == key), None) if key else None

    def _next(self):
        ds = self.notes()
        numbers = [int(m[0]) for m in (re.search(r"[0-9]+", self._named(n)) for n in ds) if m]
        return t("drN", n=max([len(ds), *numbers]) + 1)

    @Slot(result=str)
    def nextName(self):
        return self._next()

    def make(self, name):
        """Kept now; its number comes from the cloud a moment later"""
        k = self._k
        n = k.make("draft", D.write(D.now(k), name or self._next(), int(time.time()), k.folder_of("draft")))
        k.read()
        return n

    @Slot(str)
    def keep(self, name):
        self._b.flush.emit()
        n = self.make(squash(name))
        self._b._wrote()
        self._b._tell(t("drKept"), lambda: self._k.files.remove([n.key]))

    @Slot(result="QVariantMap")
    def page(self):
        """The drafts, one under the other, the book as it is above them"""
        k, ds = self._k, self.notes()
        w = k.total()[0]
        out = {"now": "", "rows": [], "ro": self._b._ro}
        if ds:
            last = D._whole(ds[0].data.get("words"))
            more, name = w - last, self._named(ds[0])
            out["now"] = tn("wordsN", w, n=nb(w)) + ", " + (t("drSince" if more > 0 else "drLess", n=nb(abs(more)), t=name) if more else t("drEven", t=name))
        for n in ds:
            words, who = D._whole(n.data.get("words")), self._b.readers.names_of(n)
            out["rows"].append({"key": n.data.get("key"), "name": self._named(n), "given": who,
                                "sub": ", ".join(x for x in (day(D._whole(n.data.get("made")) or n.modified), tn("wordsN", words, n=nb(words)), t("drGiven", n=who) if who else "") if x)})
        return out

    @Slot(str, str)
    def rename(self, key, name):
        n = self._find(key)
        if n is not None and squash(name):
            self._k.rename(n, squash(name))
            self._b._wrote()

    @Slot(str)
    def drop(self, key):
        n = self._find(key)
        if n is not None:
            self._b._with_hold(lambda: self._k.files.remove([n.key]))
            self._b._wrote()
            self._b._tell(t("drGone"), lambda: self._k.files.restore([n.key]))

    @Slot(str)
    def takeAll(self, key):
        """The whole book as it was; what it is now is kept as a draft first"""
        n, k = self._find(key), self._k
        if n is None:
            return
        self._b.flush.emit()
        name = self._named(n)
        kept = self.make(t("drBefore", t=name))
        back, _cut, _gone = self._b._with_hold(lambda: D.put_all(k, D.read(n.content)))
        self._b._wrote()
        self._b.sceneChanged.emit("")

        def undo():
            back()
            k.files.remove([kept.key])
        self._b._tell(t("drAllDone", t=name), undo)

    @Slot(str, str)
    def export(self, key, path):
        """The text alone, as anyone would send it"""
        n = self._find(key)
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        out = ["# " + (M.parse(self._k.n.content).title or t("bookUntitled"))]
        for p in D.read(n.content).parts:
            if p.title:
                out.append("# " + p.title)
            for c in p.chapters:
                out += ["## " + c.title, "\n\n* * *\n\n".join(x for x in (D.bare(s.text) for s in c.scenes) if x)]
        try:
            Path(path).write_text("\n\n".join(x for x in out if x) + "\n", encoding="utf-8")
        except OSError:
            self._b.saved.emit(False, "")
        else:
            self._b.saved.emit(True, path)

    @Slot(str, result=str)
    def fileName(self, key):
        n = self._find(key)
        return re.sub(r'[\\/:*?"<>|]', " ", self._named(n)).strip() + ".md" if n is not None else ""

    # ---- what has changed --------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def states(self):
        return [{"value": "", "text": t("drNow")}] + [{"value": n.data.get("key"), "text": self._named(n)} for n in self.notes()]

    def _state(self, key):
        n = self._find(key)
        return D.read(n.content) if n is not None else D.now(self._k)

    @Slot(str, str, result="QVariantMap")
    def compare(self, a, b):
        """From one state to another (« » for the book as it is): {sum, rows: [{key, state, tag, name, where, delta, can}]}"""
        self._b.flush.emit()
        rows = D.compare(self._state(a), self._state(b))
        o = D.total(rows)
        said = [tn("drS_" + x, o[x], n=nb(o[x])) for x in ("changed", "new", "gone", "moved") if o[x]]
        if o["words"]:
            said.append(t("drMore" if o["words"] > 0 else "drFewer", n=nb(abs(o["words"]))))
        out = []
        for r in rows:
            if r.state == "same" and not r.moved:
                continue
            y = r.b or r.a
            tag = r.state if r.state != "same" else "moved"
            name = y.scene.title or md.plain(D.bare(y.scene.text).split("\n")[0])[:70] or t("chapterNone")
            out.append({"key": r.key, "state": r.state, "tag": tag, "tagSaid": t("drR_" + tag), "name": name, "delta": ("+" if r.words > 0 else "−") + nb(abs(r.words)) if r.words else "",
                        "where": t("chapterN", n=y.number) + (", " + y.chapter.title if y.chapter.title else "") + (". " + t("drWas", n=r.a.number) if r.moved and r.a else ""),
                        "take": not self._b._ro and not b and bool(a) and r.a is not None and r.state in ("changed", "gone"), "open": r.b is not None and not b})
        return {"sum": ", ".join(said) if out else t("drSame"), "rows": out}

    @Slot(str, str, str, result="QVariantList")
    def changes(self, a, b, key):
        """The changes of one scene, as one reads them: [{kind: same | skip | diff | gone | new, text}]"""
        x, y = D.find(self._state(a), key), D.find(self._state(b), key)
        ds, out = D.changes(x.scene.text if x else "", y.scene.text if y else ""), []

        def shown(p):
            return md.esc(md.plain(p) or p).replace("\n", "<br>")
        for i, d in enumerate(ds):
            if d[0] == "=":
                first, last, v = int(i > 0), int(i < len(ds) - 1), d[1]
                if len(v) <= first + last + 1:
                    out += [{"kind": "same", "text": shown(p)} for p in v]
                    continue
                if first:
                    out.append({"kind": "same", "text": shown(v[0])})
                out.append({"kind": "skip", "text": tn("drSkip", len(v) - first - last)})
                if last:
                    out.append({"kind": "same", "text": shown(v[-1])})
            elif d[0] == "~":
                out.append({"kind": "diff", "text": self._b.ornis.diff(md.plain(d[1]) or d[1], md.plain(d[2]) or d[2]).replace("\n", "<br>")})
            else:
                out += [{"kind": "gone" if d[0] == "-" else "new", "text": shown(p)} for p in d[1]]
        return out

    @Slot(str, str)
    def take(self, a, key):
        """One scene as it was in this draft"""
        n = self._find(a)
        self._b.flush.emit()
        back = D.put_scene(self._k, D.read(n.content), key)
        if back is None:
            return
        self._b._wrote()
        self._b.sceneChanged.emit(key)
        self._b._tell(t("drTaken", t=self._named(n)), back)

    # ---- one draft, read ------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, int, result="QVariantMap")
    def chapter(self, key, at):
        """A chapter of a draft: {name, chapters: [text], at, part, number, title, scenes: [Markdown]}"""
        n = self._find(key)
        if n is None:
            return {}
        cs = D.chapters(D.read(n.content))
        out = {"name": self._named(n), "chapters": [{"value": i, "text": f"{no}. {c.title or t('chapterNone')}"} for i, (c, _p, no) in enumerate(cs)], "at": at, "part": "", "number": "", "title": "", "scenes": []}
        if 0 <= at < len(cs):
            c, part, no = cs[at]
            out.update(part=part, number=t("chapterN", n=no), title=c.title, scenes=[self._pieces(s) for s in c.scenes if D.bare(s.text)])
        return out

    def _pieces(self, s):
        """Its text and its pictures, which are beside the file of the scene"""
        n = self._k.card(s.key)
        row, out, at, text = self._notes._notes.get(n.key) if n is not None else None, [], 0, D.bare(s.text)
        for m in re.finditer(r"!\[[^\]\n]*\]\(<?([^)>\n]*)>?\)", text):
            if text[at:m.start()].strip():
                out.append({"text": text[at:m.start()].strip(), "image": ""})
            url = self._notes._image_url(row, m[1]) if row else ""
            if url:
                out.append({"text": "", "image": url})
            at = m.end()
        if text[at:].strip():
            out.append({"text": text[at:].strip(), "image": ""})
        # set in as in a book: every paragraph but the first
        for i, x in enumerate(out):
            x["text"] = _INDENT.sub("\\1\u2003", x["text"])
        return out


_INDENT = re.compile(r"(\n\n)(?![-*+] |[>#|`\s]|[0-9]+[.)] )")


__all__ = ["BookDrafts"]
