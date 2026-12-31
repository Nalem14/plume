"""« Publier »: the book as it will come out (js/livre-publish.js, -around, -back). The pages are set here (book_paper.py), the files made here (book_epub.py, book_docx.py) and sent nowhere; what a corrected
Word file brings back is shown correction by correction (book_back.py), and waits on this computer until it is finished."""
import json
import re
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import system
from PySide6.QtCore import Property, QBuffer, QByteArray, QIODevice, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage

from notes_core import agenda, book as K_, book_back as B, book_docx as D, book_epub as E, book_md as md, book_model as M, book_press as P, book_text as T, book_time as Z
from notes_core.book_draft import _put
from notes_core.book_js import show
from notes_core.book_sheet import Rows
from notes_core.book_time import nb, t, tn
from qmlvalue import js_property

SHOTS = system.CACHE / "notes-pages"
KIND = {"spell": "spell", "punct": "punct", "phrase": "phrase", "add": "block", "cut": "block", "split": "block", "join": "block", "slant": "slant", "title": "title", "say": "say"}
KINDS = ("spell", "punct", "phrase", "block", "slant", "title", "say")


def local(path):
    return QUrl(path).toLocalFile() if str(path).startswith("file:") else str(path)


class BookPress(QObject):
    changed = Signal()
    laid = Signal("QVariantMap")            # the pages are there: {kind, pages, words, first: [{text, at}], ratio}
    moved = Signal(float)                   # how far the setting is
    made = Signal(str, bool, str)           # a file: which, did it work, where it is
    reviewed = Signal()                     # a corrected file: what is shown changed

    def __init__(self, books, app, library, theme):
        super().__init__(books)
        self._b, self._app, self._notes, self._theme = books, app, library, theme
        self._pool = ThreadPoolExecutor(1, "book-press")
        self._turn, self._pages, self._pics, self._shots = 0, {}, {}, 0
        self._rows, self._review = Rows(self), None

    @property
    def _k(self):
        return self._b._k

    @Slot()
    def shut(self):
        self._turn += 1
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _behind(self, work, then, failed):
        """work() on the thread of the press, the rest here"""
        def run():
            try:
                r = work()
            except Exception as error:  # noqa: BLE001 - said on the page; nothing of the book is in the trace but its shape
                if not isinstance(error, _expected()):
                    traceback.print_exc()
                self._notes._ran.emit(lambda error=error: failed(error))
            else:
                self._notes._ran.emit(lambda: then(r))
        try:
            self._pool.submit(run)
        except RuntimeError:
            pass

    # ---- how it is made --------------------------------------------------------------------------------------------------------------------------------------------------
    @js_property(notify=changed)
    def options(self):
        return {k: v if isinstance(v, str) else v for k, v in P.options(self._k).items()} if self._k is not None and self._k.n is not None else {}

    @Slot(str, result="QVariantList")
    def choices(self, name):
        """[{value, text}] of a setting"""
        from notes_core import book_paper as A  # noqa: PLC0415 - Qt's fonts, only when one publishes
        o = P.options(self._k)
        some = {"size": [(k, t("sz_" + k)) for k in P.SIZES], "font": [(k, A.NAMES[k]) for k in dict.fromkeys([*A.fonts(), o["font"]]) if k in A.NAMES], "lead": [("1.3", t("lead_tight")), ("1.42", t("lead_normal")), ("1.56", t("lead_large"))],
                "ms": [(k, t("ms_" + k)) for k in ("full", "sheet")], "msl": [("1.5", "1.5" if Z.LANG == 1 else "1,5"), ("2", "2")]}
        many = {"margin": ("mg_", ("tight", "normal", "large")), "num": ("num_", ("number", "word", "roman", "none")), "head": ("hd_", ("book", "chapter", "none")), "folio": ("fo_", ("outer", "center", "none")),
                "toc": ("toc_", ("front", "end", "none")), "sep": ("sep_", ("blank", "stars", "ornament"))}
        if name == "body":
            sizes = sorted({8.5, 9, 9.5, 10, 10.5, 11, 11.5, 12, 13, 14, 16, float(o["pt"])})
            return [{"value": show(x), "text": t("pts", n=show(x) if Z.LANG == 1 else show(x).replace(".", ","))} for x in sizes]
        return [{"value": a, "text": b} for a, b in (some.get(name) or [(k, t(many[name][0] + k)) for k in many[name][1]])]

    @Slot(str, str)
    def set(self, name, value):
        """Of the layout, or the ISBN"""
        if name == "isbn":
            def put(B_):
                if str(B_.data.get("isbn") or "") == value.strip():
                    return False
                B_.data["isbn"] = value.strip() or None
            self._k.change(put)
        else:
            P.set_option(self._k, name, value)
        self._b._wrote()
        self.changed.emit()

    @Slot(str, result=bool)
    def isbnRight(self, s):
        return not s.strip() or bool(E.isbn(s))

    @Slot(result=str)
    def isbn(self):
        return str(self._k.data().get("isbn") or "")

    @Slot(result="QVariantMap")
    def left(self):
        """What the column of the formats says of each"""
        k = self._k
        out = {"print": t("fmt_print_s", s=re.sub("^.*, ", "", t("sz_" + P.options(k)["size"]))), **{x: t(f"fmt_{x}_s") for x in ("epub", "ms", "word", "files")}, "around": t("pg_around_s")}
        for x in P.FILE:
            n = M.count(P.page_text(k, x))[0]
            out[x] = tn("wordsN", n, n=nb(n)) if n else t("pgNone")
        n = len(P.sendings(k))
        return {**out, "sending": tn("sdN", n) if n else "", "empty": not P.book(k).chapters}

    @Slot(result="QVariantList")
    def checks(self):
        """What to look at before it goes: [{ok, text, label, page, scene, fix}]"""
        r, ro, out = P.checks(self._k), self._b._ro, []

        def line(text, page="", scene="", label="see", ok=False, fix=False):
            out.append({"ok": ok, "text": text, "label": t(label) if page or fix else "", "page": page, "scene": scene, "fix": fix})
        if not r["title"]:
            line(t("chTitle"), "" if ro else "settings", label="edit")
        if not r["author"]:
            line(t("chAuthor"), "" if ro else "settings", label="edit")
        if r["empty"]:
            line(tn("chEmpty", len(r["empty"])), "plan", r["empty"][0])
        if r["undone"]:
            line(tn("chUndone", len(r["undone"])), "write", r["undone"][0])
        if r["titled"] and r["untitled"]:
            line(tn("chUntitled", len(r["untitled"])), "write", r["untitled"][0])
        if r["loose"]:
            line(tn("chLoose", r["loose"]), "write")
        if r["comments"]:
            line(tn("chComments", r["comments"]), "write", r["remarked"])
        if r["typo"]:
            line(tn("chTypo", r["typo"], n=nb(r["typo"])), "write" if ro else "", r["first"], "see" if ro else "fixAll", fix=not ro)
        else:
            line(t("typoOk"), ok=True)
        return out

    @Slot()
    def fixTypo(self):
        self._b.flush.emit()
        n, back = P.fix_typo(self._k)
        self._b._wrote()
        self._b.sceneChanged.emit("")
        if n:
            self._b._tell(tn("typoDone", n), back)

    @Slot(result=str)
    def part(self):
        """What the machine wrote in this book, for who asks"""
        from notes_core import book_ai as A  # noqa: PLC0415
        o = A.part(self._k)
        return t("aiSome", w=nb(o["words"]), r=nb(o["read"]), q=nb(o["ask"])) if any(o.values()) else t("aiNone")

    # ---- the pictures ----------------------------------------------------------------------------------------------------------------------------------------------------------
    def _wanted(self, X):
        """[(key, its bytes when they are here, or how to ask for them, what is said of it)], in the order of the book"""
        out, seen = [], set()
        for c in X.chapters:
            for s in c.scenes:
                def one(n, s=s):
                    src = n.a.get("src") or ""
                    key = E.picture_key(s.note, src)
                    if n.t != "img" or key in seen:
                        return
                    seen.add(key)
                    row, path = self._notes._notes.get(s.note.key), None
                    if isinstance(key, tuple) and row is not None:
                        url = self._notes._image_url(row, src, fetch=False)
                        path = QUrl(url).toLocalFile() if url else None
                    out.append((key, path, (row["rid"], unquote(src)) if isinstance(key, tuple) and row is not None and row["rid"] else None, n.a.get("alt") or ""))
                P.each(s.nodes, one)
        return out

    def _pictures(self, wanted, api):
        """On the thread of the press: {key: (bytes, QImage)}, {} for what is missing"""
        out = {}
        for key, path, ask, _alt in wanted:
            if key in self._pics:
                out[key] = self._pics[key]
                continue
            data = None
            try:
                data = Path(path).read_bytes() if path else api.attachment(*ask) if ask and api is not None else None
            except Exception:  # noqa: BLE001 - offline, or gone: said once the file is made
                data = None
            image = QImage.fromData(data) if data else QImage()
            out[key] = None if image.isNull() else (data, image)
            if out[key]:
                self._pics[key] = out[key]
        return out

    @staticmethod
    def _bound(wanted, got, where):
        """The pictures as the archives want them: what a reader may not know (WebP, SVG…) becomes a PNG"""
        by, missing = {}, 0
        for i, (key, _p, _a, alt) in enumerate(wanted):
            if not got.get(key):
                by[key] = None
                missing += 1
                continue
            data, image = got[key]
            ext = "png" if data[:2] == b"\x89P" else "jpg" if data[:2] == b"\xff\xd8" else "gif" if data[:2] == b"GI" else ""
            if not ext:
                data, ext = encoded(image, "PNG"), "png"
            by[key] = E.Picture(f"{where}image{i + 1}.{ext}", {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif"}[ext], data, image.width(), image.height(), alt)
        return by, missing

    # ---- the pages ---------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _typescript(self, X):
        return {"contact": P.page_text(self._k, "contact") or X.author, "count": tn("wordsN", X.words, n=nb(X.words)) + "\n" + t("signsN", n=nb(X.signs))}

    @Slot(str)
    def lay(self, kind):
        """The book set in pages, behind; kind: book or ms"""
        from notes_core import book_paper as A  # noqa: PLC0415
        self._b.flush.emit()
        self._turn += 1
        turn, k = self._turn, self._k
        X = P.book(k)
        if not X.chapters:
            return
        wanted, api, more = self._wanted(X), self._notes.api(), self._typescript(X) if kind == "ms" else {}
        last = [0.0]

        def moved(done, of):
            if done / of - last[0] > .04:
                last[0] = done / of
                self._notes._ran.emit(lambda: self.moved.emit(done / of) if turn == self._turn else None)

        def work():
            got = self._pictures(wanted, api)
            return A.lay(X, {key: x[1] if x else None for key, x in got.items()}, kind, moved=moved, stopped=lambda: turn != self._turn, **more)

        def then(r):
            if turn != self._turn or self._k is not k:
                return
            self._pages[kind] = r
            self._shots += 1
            self.laid.emit({"kind": kind, "pages": len(r.pages), "count": tn("pagesN", len(r.pages), n=nb(len(r.pages))) + ", " + tn("wordsN", X.words, n=nb(X.words)), "ratio": r.g.w / r.g.h, "turn": self._shots,
                            "sheets": t("sheetsN", n=nb(max(1, int(X.signs / 1500 + .5)))), "chapters": [{"text": P.entry(X, c), "at": r.first.get(c.key, 1) - 1} for c in X.chapters]})

        def failed(error):
            if not isinstance(error, A.Stopped):
                self._b.told.emit(t("errFailed"), 0)
        self._behind(work, then, failed)

    @Slot(str, int, int, result=str)
    def shot(self, kind, at, height):
        """The picture of a page this high, « » outside the book"""
        from notes_core import book_paper as A  # noqa: PLC0415
        r = self._pages.get(kind)
        if r is None or not 0 <= at < len(r.pages) or height < 20:
            return ""
        path = SHOTS / f"{self._shots}-{kind}-{at}-{height}.png"
        if not path.is_file():
            SHOTS.mkdir(parents=True, exist_ok=True)
            old = sorted(SHOTS.glob("*.png"), key=lambda f: f.stat().st_mtime)
            for f in old[:-60]:
                f.unlink(missing_ok=True)
            A.image(r, at, height).save(str(path), "PNG", 90)
        return QUrl.fromLocalFile(str(path)).toString()

    @Slot(str, int, result=str)
    def sceneAt(self, kind, at):
        """The chapter this page is of (its first scene)"""
        r = self._pages.get(kind)
        return r.pages[at].sec if r is not None and 0 <= at < len(r.pages) else ""

    # ---- the e-book, on the screen -------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(int, float, result="QVariantMap")
    def reader(self, at, size):
        """A chapter as an e-reader shows it: {title, html, chapters}"""
        X = P.book(self._k)
        cs = X.chapters
        if not cs:
            return {"chapters": []}
        at = max(0, min(len(cs) - 1, at))
        s, notes = [], [0]
        no, title = P.heading(X, cs[at])
        c = self._theme.c

        def fn(_id):
            notes[0] += 1
            return f"<sup>{notes[0]}</sup>"

        def img_of(scene):
            row = self._notes._notes.get(scene.note.key)

            def img(n):
                url = self._notes._image_url(row, n.a.get("src") or "") if row is not None and isinstance(E.picture_key(scene.note, n.a.get("src") or ""), tuple) else ""
                return f'<img src="{P.esc(url)}" width="{int(size * 22)}"/>' if url else f"[{P.xml(n.a.get('alt') or '')}]" if n.a.get("alt") else ""
            return img
        s.append(f'<p align="center" style="margin-top:{int(size * 2)}px; margin-bottom:{int(size * 1.6)}px; font-size:{int(size * 1.5)}px; font-weight:600">' + (f'<span style="font-size:{int(size)}px; font-weight:400">{P.xml(no)}</span><br/><br/>' if no else "") + P.xml(title) + "</p>")
        for i, scene in enumerate(cs[at].scenes):
            first = True
            if i:
                s.append(f'<p align="center" style="margin-top:{int(size)}px; margin-bottom:{int(size)}px">{ {"stars": "* * *", "ornament": "—&nbsp;◇&nbsp;—"}.get(X.o["sep"], "&nbsp;")}</p>')
            for n in scene.nodes:
                if isinstance(n, str) or n.t == "p":
                    s.append(f'<p align="justify" style="margin:0; text-indent:{0 if first else int(size * 1.3)}px">' + P.markup([n] if isinstance(n, str) else n.k, fn, img_of(scene)) + "</p>")
                    first = False
                    continue
                first = True
                if n.t == "hr":
                    s.append('<p align="center">* * *</p>')
                elif re.match(r"h[0-9]\Z", n.t):
                    s.append(f'<p style="margin-top:{int(size * 1.4)}px; margin-bottom:{int(size * .6)}px; font-weight:600">' + P.markup(n.k, fn, img_of(scene)) + "</p>")
                else:
                    s.append(P.markup([n], fn, img_of(scene)))
        return {"title": P.entry(X, cs[at]), "html": f'<div style="color:{c["text"]}">' + "".join(s) + "</div>", "at": at, "chapters": [{"value": i, "text": P.entry(X, x)} for i, x in enumerate(cs)], "said": t("pageOf", a=at + 1, n=len(cs))}

    # ---- the files --------------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result=str)
    def fileName(self, which):
        X, today = P.book(self._k), date.today().isoformat()
        return {"print": lambda: P.file_name(X, "", "pdf"), "ms-pdf": lambda: P.file_name(X, t("fmt_ms"), "pdf"), "ms": lambda: P.file_name(X, today, "docx"), "word": lambda: P.file_name(X, today, "docx"), "epub": lambda: P.file_name(X, "", "epub"),
                "md": lambda: P.file_name(X, "", "zip"), "text": lambda: P.file_name(X, "", "txt"), "web": lambda: P.file_name(X, "", "html"), "cover": lambda: P.file_name(X, t("asCover"), "png")}.get(which, lambda: P.file_name(X, t("pg_" + which) + " " + today, "docx"))()

    @Slot(str, str, str)
    def make(self, which, path, cover):
        """which: print, ms-pdf, ms, word, epub, md, text, web, cover, synopsis, back, letter; path: where it goes, « » for the Drive (« Exports », beside the book); cover: the picture of
        the drawn one, or the address of the writer's own"""
        self._b.flush.emit()
        k, name = self._k, self.fileName(which)
        X = P.book(k)
        wanted = self._wanted(X) if which not in ("md", "text", "cover", *P.FILE) else []
        api, more, target = self._notes.api(), self._typescript(X), local(path) if path else ""
        about = P.text(P.parse(P.page_text(k, "back")))[:2000] if which == "epub" and P.page_text(k, "back") else ""
        page = P.parse(P.page_text(k, which)) if which in P.FILE else None
        dir_, root = k.dir + "/" + t("bookExports"), self._store().meta("notes_path", "Notes")
        id_, kept = uuid.uuid4().hex[:16], D.base(X) if which == "word" else None

        def work():
            missing = 0
            if which in ("print", "ms-pdf"):
                data = self._pdf(X, wanted, api, "ms" if which == "ms-pdf" else "book", more if which == "ms-pdf" else {}, name[:-4])
            elif which in ("ms", "word"):
                pics, missing = self._bound(wanted, self._pictures(wanted, api), "media/")
                data = E.zipped(D.files(X, pics, "ms", **more) if which == "ms" else D.files(X, pics, "word", id_=id_, kept=kept))
            elif which in P.FILE:
                data = E.zipped(D.alone(X, t("pg_" + which), page))
            elif which == "epub":
                pics, missing = self._bound(wanted, self._pictures(wanted, api), "images/")
                data = E.zipped(E.files(X, pics, self._cover(cover, api), about))
            elif which == "web":
                pics, missing = self._bound(wanted, self._pictures(wanted, api), "")
                data = E.web(X, pics).encode("utf-8", "replace")
            elif which == "md":
                data = E.zipped(P.as_files(X))
            elif which == "text":
                data = ("\ufeff" + P.as_text(X)).encode("utf-8", "replace")
            else:
                c = self._cover(cover, api)
                if c is None:
                    raise OSError
                data = c[2]
            if target:
                Path(target).write_bytes(data)
                return missing, target
            if api is None:
                raise OSError
            api.mkdir(root, dir_)
            api.put_file(root.strip("/") + "/" + dir_ + "/" + name, data)
            return missing, ""

        def then(r):
            missing, where = r
            if which == "word":
                self._keep("sent", ([{"id": id_, "base": kept}] + (self._kept("sent") or []))[:5])
            self.made.emit(which, True, where)
            self._b.told.emit(t("inDrive", d=t("bookExports")) if not where else t("saved"), 0)
            if missing:
                self._b.told.emit(tn("picsMissing", missing), 0)

        def failed(_error):
            self.made.emit(which, False, "")
            self._b.told.emit(t("errFailed"), 0)
        self._behind(work, then, failed)

    def _store(self):
        return self._notes._store

    def _pdf(self, X, wanted, api, kind, more, title):
        from notes_core import book_paper as A  # noqa: PLC0415
        got = self._pictures(wanted, api)
        r = A.lay(X, {key: x[1] if x else None for key, x in got.items()}, kind, **more)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        A.pdf(r, buffer, title)
        buffer.close()
        return bytes(data)

    def _cover(self, cover, api):
        """(extension, type, bytes), None without one"""
        data = None
        try:
            if cover.startswith("file:"):
                data = Path(local(cover)).read_bytes()
            elif cover and api is not None and isinstance(self._k.n.id, int):
                data = api.attachment(self._k.n.id, unquote(cover))
        except Exception:  # noqa: BLE001 - offline: the book goes without its cover
            return None
        image = QImage.fromData(data) if data else QImage()
        if image.isNull():
            return None
        if data[:2] == b"\x89P":
            return "png", "image/png", data
        return "jpg", "image/jpeg", data if data[:2] == b"\xff\xd8" else encoded(image, "JPG")

    @Slot(result=str)
    def coverPath(self):
        """Where the picture of the drawn cover is put for a moment; « » when it is the writer's own picture"""
        c = K_.cover_of(self._k.n)
        if not re.match(r"[a-z]+ [a-z]+\Z", c):
            return ""
        SHOTS.mkdir(parents=True, exist_ok=True)
        return str(SHOTS / "cover.png")

    @Slot(result=str)
    def ownCover(self):
        return K_.cover_of(self._k.n)

    # ---- the pages around the text, the publisher's file -------------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result=str)
    def pageText(self, which):
        return P.page_text(self._k, which)

    @Slot(str, str)
    def setPage(self, which, text):
        if text.strip() != P.page_text(self._k, which):
            P.set_page(self._k, which, text.strip())
            self._b._wrote()

    @Slot(str, str, result="QVariantMap")
    def length(self, which, text):
        words, signs = M.count(text)
        return {"text": t("pgLen", w=nb(words), s=nb(signs)), "over": which == "back" and signs > 1100}

    @Slot(result=str)
    def rightsModel(self):
        return t("pgModel_t", a=str(self._k.data().get("author") or t("author")), y=date.today().year)

    @Slot(str, str)
    def takeDraft(self, which, text):
        """The first draft of Ornis at the end of the page: these are its words, and they are counted"""
        was = P.page_text(self._k, which)
        P.set_page(self._k, which, (was + "\n\n" if was else "") + text.strip())
        self._b.ornis.wroteWords(M.count(text)[0])
        self._b._wrote()
        self._b.told.emit(t("pgTaken"), 0)

    # ---- where it was sent ------------------------------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def sendings(self):
        return [{**x, "whenSaid": Z.say(x["when"]) if x["when"] else "", "backSaid": Z.say(x["back"]) if x["back"] else ""} for x in P.sendings(self._k)]

    @Slot("QVariantList")
    def setSendings(self, rows):
        P.set_sendings(self._k, [{f: str(x.get(f) or "") for f in ("who", "when", "state", "mail", "back", "note")} for x in rows])
        self._b._wrote()

    @Slot(result="QVariantList")
    def sentStates(self):
        return [{"value": k, "text": t("sd_" + k)} for k in P.STATES]

    @Slot(str, result="QVariantMap")
    def letterTo(self, mail):
        s = "\n\n".join(md.plain(x) for x in re.split(r"\n{2,}", P.page_text(self._k, "letter")))[:6000]
        return {"email": mail, "subject": M.parse(self._k.n.content).title or t("bookUntitled"), "body": s}

    @Slot(result=str)
    def inTwoMonths(self):
        d = date.today() + timedelta(days=61)
        return d.isoformat()

    @Slot(str, str)
    def remind(self, who, iso):
        """A task on that day: to write to them again"""
        k = self._k
        title = M.parse(k.n.content).title or t("bookUntitled")
        when, about, name = datetime.fromisoformat(iso), self._b._desk._ref(k.n.key), self._app.t["tasks_list"]
        self._notes._job("link", lambda api: agenda.add_task(api, t("sdRemindOf", n=who, t=title)[:250], when, True, about, False, name), lambda _link: self._b.told.emit(t("sdReminded", d=Z.say(iso)), 0))

    # ---- a corrected Word file comes back -------------------------------------------------------------------------------------------------------------------------------------------------------
    def _kept(self, what):
        try:
            return json.loads(self._store().meta(f"book-{what}:{self._k.data().get('key')}") or "null")
        except ValueError:
            return None

    def _keep(self, what, value):
        self._store().set_meta(f"book-{what}:{self._k.data().get('key')}", json.dumps(value, ensure_ascii=False))

    @Slot(result=str)
    def waiting(self):
        """« relu.docx : 12 à voir », of a review not finished"""
        w = self._kept("back")
        return t("wordRest", f=w["name"], n=w["left"]) if w and w.get("left") else ""

    @Slot(str)
    def openWord(self, path):
        path, k = local(path), self._k
        if not path.lower().endswith(".docx"):
            self._b.told.emit(t("bkBad"), 0)
            return
        self._b.told.emit(t("bkReading"), 0)
        self._b.flush.emit()
        sent, now = self._kept("sent") or [], D.base(P.book(k))

        def work():
            doc = B.read(Path(path).read_bytes())
            base = doc.base or next((x["base"] for x in sent if x["id"] == doc.id), None) if doc.base or doc.id else None
            lost = base is None
            base = base or now
            return doc, base, lost, B.compare(base, doc)

        def then(r):
            doc, base, lost, found = r
            if self._k is not k:
                return
            if found.scenes < 1 or not found.changes and len(found.lost) > len(base["scenes"]) * .6:
                self._b.told.emit(t("bkOther"), 0)
            elif not found.changes and not found.remarks:
                self._b.told.emit(t("bkSame"), 0)
            else:
                self._start({"name": Path(path).name, "base": base, "none": lost and not doc.tracked, "doc": doc.kept(), "done": {}, "left": len(found.changes) + len(found.remarks)}, found)
        self._behind(work, then, lambda _error: self._b.told.emit(t("bkBad"), 0))

    @Slot()
    def resumeWord(self):
        w = self._kept("back")
        if w:
            self._start(w, B.compare(w["base"], B.Document.again(w["doc"])))

    def _start(self, w, found):
        self._review = _Review(self, w, found)
        self._review.save()
        self._review.draw()
        self.reviewed.emit()

    @Property(QObject, constant=True)
    def corrections(self):
        return self._rows

    @js_property(notify=reviewed)
    def review(self):
        """{} without one: {name, left, sub, part, kinds: [{value, text}], only, many, warn: [text], ro}"""
        return self._review.head() if self._review is not None and self._review.k is self._k else {}

    @Slot(str)
    def onlyKind(self, kind):
        self._review.only = kind
        self._review.draw()

    @Slot(str, bool)
    def decide(self, id_, yes):
        self._review.decide(id_, yes)

    @Slot(str)
    def takeBack(self, id_):
        self._review.take_back(id_)

    @Slot(str)
    def takeMany(self, scene):
        """Every correction shown, or those of a scene"""
        self._review.many(scene)

    @Slot(bool)
    def leaveReview(self, over):
        if self._review is not None:
            self._review.save(over)
        self._review = None
        self._rows.set([])
        self.reviewed.emit()


class _Review:
    """The corrections of a file, in the order of the book: each one taken or left"""

    def __init__(self, press, w, found):
        self.p, self.w, self.k, self.found, self.only, self.backs, self.gone = press, w, press._k, found, "all", {}, set()
        at = {s.key: i for i, s in enumerate(M.scenes(self.k.read()))}
        self.all = [("c" + str(x.id), x) for x in found.changes] + [(r["id"], r) for r in found.remarks]
        for id_, x in self.all:
            if not isinstance(x, dict):
                x.done = w["done"].get(id_, 0)
        self.all.sort(key=lambda y: (at.get(self.key(y[1]), 10 ** 6), self.kind(y[1]) != "title", self.kind(y[1]) == "say"))

    @staticmethod
    def kind(x):
        return "say" if isinstance(x, dict) else x.kind

    @staticmethod
    def key(x):
        return x["key"] if isinstance(x, dict) else x.key

    def done(self, id_):
        return self.w["done"].get(id_, 0)

    def mark(self, id_, x, value):
        if value:
            self.w["done"][id_] = value
        else:
            self.w["done"].pop(id_, None)
        if not isinstance(x, dict):
            x.done = value

    def shown(self):
        return [y for y in self.all if self.only == "all" or KIND[self.kind(y[1])] == self.only]

    def open(self, kind="all"):
        return [y for y in self.all if not self.done(y[0]) and (kind == "all" or KIND[self.kind(y[1])] == kind)]

    def save(self, over=False):
        self.w["left"] = len(self.open())
        self.p._keep("back", None if over else self.w)

    def head(self):
        left, took, off = len(self.open()), sum(v > 0 for v in self.w["done"].values()), sum(v < 0 for v in self.w["done"].values())
        kinds = [x for x in KINDS if any(KIND[self.kind(y[1])] == x for y in self.all)]
        many = len([y for y in self.open(self.only) if y[0] not in self.gone])
        warn = ([tn("bkLost", len(self.found.lost))] if self.found.lost else []) + ([t("bkNoBase")] if self.w.get("none") else [])
        return {"name": self.w["name"], "left": left, "sub": tn("bkLeft", left, n=nb(left)) if left else t("bkDone") + ". " + t("bkDone_s", a=nb(took), r=nb(off)), "part": 1 - left / max(1, len(self.all)), "only": self.only, "many": many, "warn": warn, "ro": self.p._b._ro,
                "kinds": [{"value": "all", "text": f"{t('bk_all')} {left}"}] + [{"value": x, "text": f"{t('bk_' + x)} {len(self.open(x))}"} for x in kinds],
                "all": t("bkAllOf", n=nb(many)) if self.only == "all" else t("bkAllKind", k=t("bk_" + self.only).lower()), "close": t("bkCloseAsk", n=tn("bkLeft", left, n=nb(left)).lower()) if left else "", "after": t("bkDone_s", a=nb(took + many), r=nb(off))}

    def draw(self):
        B_, rows, cur = self.k.read(), [], None
        for id_, x in self.shown():
            key, kind = self.key(x), self.kind(x)
            if key != cur:
                cur, f = key, M.find(B_, key)
                n = len([y for y in self.shown() if self.key(y[1]) == key and not self.done(y[0]) and y[0] not in self.gone])
                rows.append({"key": "s" + key, "scene": key, "head": t("chapterN", n=f.number) + (", " + f.chapter.title if f.chapter.title else "") if f else "", "sub": K_.title_of(f.scene) if f else "", "many": t("bkAllOf", n=n) if n > 1 else ""})
            rows.append(self.row(id_, x, kind))
        self.p._rows.set(rows)

    def row(self, id_, x, kind):
        done, gone = self.done(id_), id_ in self.gone
        out = {"key": id_, "scene": self.key(x), "head": "", "kind": kind, "done": done, "gone": gone, "undo": done < 0 or id_ in self.backs, "note": "", "html": "", "who": "", "when": "", "text": "", "copy": "", "find": "",
               "said": t("bkInMargin" if done > 0 else "bkDropped") if done and kind == "say" else t("bkTook" if done > 0 else "bkKept") if done else ""}
        if kind == "say":
            d = B.moment(x["at"])
            return {**out, "who": x["author"] or "Word", "when": self.p._app.long(int(d.timestamp())) if d else "", "text": x["text"], "quote": x["quote"], "find": x["quote"]}
        y, c = B.show(x), self.p._theme.c
        red, green = f'<s><font color="{c["danger"]}">%s</font></s>', f'<b><font color="{c["okInk"]}">%s</font></b>'

        def e(s):
            return md.esc(s)
        if kind == "title":
            html = red % e(y["old"]) + " " + green % e(y["now"])
        elif kind in ("split", "join"):
            html = e(y["before"]) + " " + (green if kind == "split" else red) % "¶" + " " + e(y["after"])
        elif kind == "slant":
            html = e(y["before"]) + (f'<i><font color="{c["okInk"]}">{e(y["old"])}</font></i>' if x.on else f'<font color="{c["okInk"]}">{e(y["old"])}</font>') + e(y["after"])
        else:
            alone = kind in ("add", "cut")
            gap = " " if y["old"] and y["now"] and not re.match("[.,;:!?…]", y["now"]) else ""
            html = ("" if alone else e(y["before"])) + (red % e(y["old"]) if y["old"] else "") + gap + (green % e(y["now"]) if y["now"] else "") + ("" if alone else e(y["after"]))
        note = {"title": "bkTitle", "split": "bkSplit", "join": "bkJoin", "slant": "bkOn" if x.on else "bkOff", "add": "bkAdd", "cut": "bkCut"}.get(kind)
        find = re.sub(r"^\S*\s", "", y["before"].removeprefix("… ")[-40:]) + y["old"]
        return {**out, "note": t(note) if note else "", "html": html, "copy": y["now"], "find": find if len(find) > 3 else "", "quote": ""}

    # ---- in the text --------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _note(self, key):
        f = M.find(self.k.read(), key)
        return f.scene.note if f else None

    def _tidy(self, was, s):
        """The words of a correction follow the typography of a scene that keeps to it"""
        o = {"dialogue": True, **self.k.data()}
        return s if T.faults(was, o) else T.clean(s, o)

    def _take(self, xs):
        """Some of them, each scene written once → (those taken, what undoes them)"""
        got, backs, by = [], [], {}
        for id_, x in xs:
            if self.kind(x) == "title":
                f = M.find(self.k.read(), x.key)
                if f is None:
                    self.gone.add(id_)
                    continue

                def put(Q, x=x):
                    g = M.find(Q, x.key)
                    if g is None or g.chapter.title == x.new:
                        return False
                    g.chapter.title = x.new
                backs.append(self.k.change(put) or (lambda: None))
                got.append((id_, x))
            else:
                by.setdefault(self.key(x), []).append((id_, x))
        for key, l in by.items():
            n = self._note(key)
            if n is None or n.readonly:
                self.gone |= {id_ for id_, _x in l}
                continue
            s, plain, mine = n.text, False, []
            for id_, x in l:
                y = B.remark(s, x) if isinstance(x, dict) else B.apply(s, x)
                if y is None:
                    self.gone.add(id_)
                    continue
                s, plain = y, plain or not isinstance(x, dict)
                if not isinstance(x, dict):
                    x.done = 1
                mine.append((id_, x))
            if mine:
                backs.append(_put(self.k, n.key, n.content, M.with_scene(n.content, text=self._tidy(n.text, s) if plain else s)))
                got += mine
        for id_, x in got:
            self.mark(id_, x, 1)
        self.k.read()
        return got, lambda: [b() for b in reversed(backs)]

    def _after(self):
        self.p._b._wrote()
        self.p._b.sceneChanged.emit("")
        self.save()
        self.draw()
        self.p.reviewed.emit()

    def _find(self, id_):
        return next((y for y in self.all if y[0] == id_), None)

    def decide(self, id_, yes):
        y = self._find(id_)
        if y is None or self.done(id_):
            return
        self.p._b.flush.emit()
        if yes:
            got, back = self._take([y])
            if got:
                self.backs[id_] = back
        else:
            self.gone.discard(id_)
            self.mark(id_, y[1], -1)
        self._after()

    def take_back(self, id_):
        y = self._find(id_)
        if y is None:
            return
        if self.done(id_) > 0:
            back = self.backs.pop(id_, None)
            if back is None:
                return
            back()
            self.k.read()
        self.mark(id_, y[1], 0)
        self._after()

    def many(self, scene):
        self.p._b.flush.emit()
        xs = [y for y in self.shown() if not self.done(y[0]) and y[0] not in self.gone and (not scene or self.key(y[1]) == scene)]
        got, back = self._take(xs)
        self._after()
        if not got:
            return

        def undo():
            back()
            for id_, x in got:
                self.mark(id_, x, 0)
            QTimer.singleShot(0, self._after)
        self.p._b._tell(t("bkTookN", n=nb(len(got))), undo)


def encoded(image, kind):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, kind, 90)
    return bytes(data)


def _expected():
    from notes_core.api import ApiError  # noqa: PLC0415
    from notes_core.book_paper import Stopped  # noqa: PLC0415
    return OSError, ApiError, B.Broken, Stopped


__all__ = ["BookPress"]
