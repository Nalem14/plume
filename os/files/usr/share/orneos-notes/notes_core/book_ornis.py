"""Ornis and a book. There is one Ornis, the panel beside (ornis_core/beside.py): the book is lent to it (book_lend.py), and what is done here shows there as turns: on a passage, a
stuck scene, an « and if… », a character who answers. Then the readings of the whole book, the remarks and what is made of
them, the cards and the plan filled from the text. What is asked and what is kept of the answers: book_ai.py, book_ask.py, book_reading.py. These turns stay in memory, but for what a
reading found: a note of the book. ⚠️ Neither a question, nor an answer, nor a text is ever written to a log."""
import re
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from notes_core import book as K, book_ai as A, book_ask as W, book_checks as Q, book_md as md, book_model as M, book_reading as R, book_time as Z, comments
from notes_core.api import Api, ApiError
from notes_core.book_js import squash
from notes_core.book_lend import BookHost
from notes_core.book_time import nb, t, tn
from notes_core.ornis import _clean, _limit_message
from qmlvalue import js_property

DEEP = ("coh", "str")


def plain(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


class Stop:
    """A work given up: its connection is cut at once"""

    def __init__(self):
        self.now, self.conn = False, None

    def halt(self):
        self.now = True
        conn = self.conn
        if conn is not None and conn.sock is not None:
            try:
                conn.sock.shutdown(2)
            except OSError:
                pass


class BookOrnis(QObject):
    changed = Signal()                      # what Ornis may do here
    menuAsked = Signal(QObject, str)        # the menu of what is lent, under this item: role, until
    followed = Signal(str)                  # a scene an answer names
    readingChanged = Signal()
    foundChanged = Signal()
    leaveAsked = Signal(str, str)           # may a reading go on, although it takes a good part of the limits: a title, a sentence
    cardChanged = Signal(str)
    planMoved = Signal(int, int)            # « fill from the text »: read, out of
    planReady = Signal("QVariantList", str)
    marked = Signal("QVariant")             # the scenes « and if… » would change
    drafted = Signal(str, str, bool, str)   # the synopsis…: which, the text so far, is it done, why it failed

    def __init__(self, books, app, library, theme):
        super().__init__(books)
        self._b, self._app, self._notes, self._theme = books, app, library, theme
        self._pool = ThreadPoolExecutor(4, "book-ornis")
        self.lender = None                  # lender.py: where the one Ornis is
        self._log, self._id, self._of, self._here, self._host = [], 0, "", "", None
        self._jobs, self._leave, self._cards, self._plan, self._draft = {}, None, {}, None, None
        self._reviewed, self._counted, self._counting = {}, set(), set()
        self._soon = QTimer(self, singleShot=True, interval=250)
        self._soon.timeout.connect(self._moved)
        books.changed.connect(self._look)
        library.stateChanged.connect(self._reviewed.clear)

    # ---- small things ---------------------------------------------------------------------------------------------------------------------------------
    @property
    def _k(self):
        return self._b._k

    def _look(self):
        self._reviewed.clear()
        key = self._k.key if self._k is not None else ""
        if key != self._of:
            self._of = key
            # the book is left: what was offered for it can no longer be put in it from the conversation
            for m in self._log:
                m["row"]["left"] = True
                m["halt"]()
                self._draw(m)
            self._log, self._here = [], ""
            self._cards = {}
            self.readingChanged.emit()
        self.changed.emit()
        self.foundChanged.emit()

    @Slot()
    def shut(self):
        """The app closes: nothing goes on behind it"""
        for stop in [self._plan, self._draft] + [j.wire for j in self._jobs.values()]:
            if stop is not None:
                stop.halt()
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- one call, its answer as it is written ---------------------------------------------------------------------------------------------------------
    def _serve(self, stop, on_text=None):
        """What gives a generator its answers (book_reading.run): the network behind, the rest here"""
        def serve(asked, answer, refuse):
            if isinstance(asked, R.Leave):
                self._ask_leave(asked, answer)
                return
            account, shown = self._app.account(), getattr(asked, "shown", lambda s: s)
            live = on_text if getattr(asked, "live", False) else None

            def back(fn, value):
                self._notes._ran.emit(lambda: self._guard(fn, value))

            def run():
                try:
                    r = self._ask(account, asked, stop, (lambda s: self._notes._ran.emit(lambda: live(shown(_clean(s))))) if live else lambda s: None)
                except R.Refused as error:
                    back(refuse, error)
                except Exception:  # noqa: BLE001 - an answer nobody could read: said as a failure (never what it was about)
                    back(refuse, R.Refused(t("orFailed")))
                else:
                    back(answer, r)
            try:
                self._pool.submit(run)
            except RuntimeError:                 # the app is closing
                pass
        return serve

    @staticmethod
    def _guard(fn, value):
        try:
            fn(value)
        except Exception:  # noqa: BLE001 - said in the terminal, where it can be seen; the page stays
            traceback.print_exc()

    def _ask(self, account, asked, stop, on_text):
        if account is None:
            raise R.Refused(t("orOffline"))
        busy = blinks = 0
        while True:
            if stop.now:
                raise R.Refused(stopped=True)
            try:
                r = Api(account).book_ornis({"system": A.SYSTEM, "messages": asked.messages, "max": asked.most}, stop, on_text)
                text = _clean(r["text"])
                if text:
                    return {"text": text, "windows": r["windows"]}
                error = ApiError(0, "cut")
            except ApiError as e:
                error = e
            if stop.now:
                raise R.Refused(stopped=True)
            # all the places are taken for a moment, or the network blinked before the first word
            if error.status == 409 and busy < 20:
                busy += 1
                self._wait(stop, 1.5 + busy * .5)
                continue
            if error.status == 0 and not getattr(error, "began", False) and blinks < 2:
                blinks += 1
                self._wait(stop, 2.5)
                continue
            if error.status in (402, 429):
                raise R.Refused(_limit_message(account) or t("orLimit"), quota=True)
            raise R.Refused(t("orOffline" if error.status == 0 else "orTooLong" if error.status == 413 else "orFailed"))

    @staticmethod
    def _wait(stop, seconds):
        end = time.time() + seconds
        while time.time() < end and not stop.now:
            time.sleep(.05)

    # ---- what it may do in this book -------------------------------------------------------------------------------------------------------------------------
    @Property(bool, notify=changed)
    def on(self):
        return self._k is not None and self._k.n is not None and A.role(self._k) != "off"

    @Property(str, notify=changed)
    def role(self):
        return A.role(self._k) if self._k is not None else "read"

    @Slot(str)
    def setRole(self, role):
        was = A.role(self._k)
        if role not in A.ROLES or role == was:
            return
        self._put_role(role)
        if role == "off":
            self._b._tell(t("orOff"), lambda: self._put_role(was))

    def _put_role(self, role):
        self._k.change(lambda B: B.data.__setitem__("ornis", role))
        self._b._wrote()
        if self.lender is not None:
            self.lender.again(True)

    @Slot(str, result=str)
    def part(self, key):
        """What Ornis had to do with a book, for its settings"""
        n = self._b._files.get(key)
        o = A.part(_Data(n)) if n is not None else {}
        return t("orPart", r=o["read"], a=o["ask"], w=nb(o["words"])) if any(o.values()) else ""

    # ---- what is lent to the one Ornis (book_lend.py) -------------------------------------------------------------------------------------------------------------
    def host(self):
        k = self._k
        if k is None:
            return None
        if self._host is None or self._host._k is not k:
            self._host = BookHost(self, k)
        return self._host

    @property
    def _chat(self):
        return self.lender.chat if self.lender is not None else None

    @Property(str)
    def here(self):
        """The scene one is in"""
        return self._here

    @here.setter
    def here(self, key):
        self._here = key

    def cover(self):
        return self._b.head.get("cover") or {}

    def face(self, x):
        return self._b._face(x)

    def serve(self, stop):
        return self._serve(stop)

    @staticmethod
    def stop_():
        return Stop()

    def used(self):
        self._soon.start()

    def told(self):
        """The turns made here that the conversation does not know of yet: the next question says them"""
        return [m for m in self._log if not m.get("told") and not m["row"]["busy"] and not m["row"]["error"] and m["x"] is None][-4:]

    @staticmethod
    def shown(m):
        """(what was asked, what is on the screen)"""
        r = m["row"]
        if m.get("offers"):
            text = "\n".join(x["f"] + "\n" + x["d"] for x in m["offers"])
        elif m.get("whatif"):
            text = "\n".join([m["whatif"]["head"], r["said"]] + [x["title"] + " : " + x["d"] for x in r["scenes"]])
        else:
            text = m["raw"] or r["said"]
        return m["asked"], text

    @Slot(str)
    def talkTo(self, key):
        """With this character, as the last scene they are in leaves them"""
        at = self._k.where(key)
        self.talkUntil(key, at[-1].key if at else "")

    @Slot(str, str)
    def talkUntil(self, key, until):
        chat, x = self._chat, self._k.card(key)
        if chat is not None and x is not None:
            chat.lend(self.host().speaker(x, until), True)

    @js_property(notify=changed)
    def speaking(self):
        """Whom one talks to: {key, until}, or {}"""
        chat = self.lender.find() if self.lender is not None else None
        a = getattr(chat, "_about", None) or {}
        return {"key": a["who"].data.get("key"), "until": a["until"]} if a.get("who") is not None else {}

    def speak(self, q, x, talk):
        self._turn(q, "", lambda status: talk.speak(q), self._answer, x)

    def _draw(self, m):
        m["late"].stop()
        m["hold"].put(dict(m["row"]))

    def _turn(self, me, quote, work, show, x=None):
        """A turn of the conversation: what is said, then the work; show(answer) → what its line becomes; x: the character who answers"""
        chat = self._chat
        if chat is None:
            return
        self._b.flush.emit()
        stop = Stop()
        self._id += 1
        k = self._k
        m = {"row": self._blank(self._id, me=me, quote=quote, wait=t("orThinks"), busy=True, person=x is not None, ro=self._b._ro), "asked": me, "x": x, "k": k, "raw": "", "halt": stop.halt}
        m["late"] = QTimer(self, singleShot=True, interval=45)
        m["late"].timeout.connect(lambda: self._draw(m))
        m["hold"] = chat.aside(m["row"], stop.halt)
        if m["hold"] is None:
            return
        self._log.append(m)

        def status(s):
            m["row"]["wait"] = s
            self._draw(m)

        def text(s):
            if not stop.now:
                m["row"]["text"] = m["raw"] = s
                if not m["late"].isActive():
                    m["late"].start()

        def over():
            m["row"]["busy"] = False
            self._draw(m)
            m["hold"].end()

        def done(value):
            m["raw"] = value if isinstance(value, str) else ""
            m["row"].update(show(value, m))
            over()
            R.used(k, "ask")
            self._soon.start()

        def failed(error):
            if not error.stopped:
                m["row"]["error"] = error.message
            elif not m["row"]["text"]:
                m["row"]["error"] = t("orStopped")
            else:
                m["row"]["html"] = self.links(m["row"]["text"], k)
            over()
        R.run(work(status), self._serve(stop, text), done, failed)

    @staticmethod
    def _blank(key, **o):
        return {"key": str(key), "me": "", "quote": "", "text": "", "html": "", "wait": "", "error": "", "busy": False, "offers": [], "said": "", "scenes": [], "head": [], "wonder": "", "used": -1, "kept": False, "left": False, "person": False, "ro": False, **o}

    def _answer(self, value, m):
        return {"text": value, "html": self.links(value, m["k"])}

    def links(self, text, k):
        """The answer's Markdown, the scenes it names as links to the words quoted just before them"""
        key = A.labels(k)[1]
        out = []
        for block in re.split(r"(\n+)", text):
            def put(m, block=block):
                said = []
                for name in re.findall(r"[0-9]+\.[0-9]+", m[0]):
                    if name not in key:
                        continue
                    quote = re.search(r"[«“\"„]\s*([^«»“”\"„]{4,200}?)\s*[»”\"“][^«»“”\"]{0,24}\Z", md.plain(block[:m.start()]))
                    f = M.find(k.B, key[name])
                    held = quote and f and f.scene.note is not None and Q.locate(f.scene.note.text, quote[1])
                    said.append(f"[{t('chShort', n=f.number)}](scene:{key[name]}{':' + quote_url(quote[1]) if held else ''})")
                return " ".join(said)
            out.append(re.sub(r"\[[0-9]+\.[0-9]+(?:\s*[,;–-]\s*[0-9]+\.[0-9]+)*\]", put, block))
        return re.sub(r"!\[", r"!\\[", "".join(out))

    @Slot(str, result=str)
    def plainText(self, id_):
        m = self._message(id_)
        return "\n".join(md.plain(x) for x in m["raw"].split("\n")) if m else ""

    def _message(self, id_):
        return next((m for m in self._log if m["row"]["key"] == id_), None)

    @Slot(str)
    def keepSaid(self, id_):
        """What a character said, on their card"""
        m, k = self._message(id_), self._k
        x = k.card(m["x"].data.get("key")) if m is not None and m["x"] is not None else None
        if x is None or x.readonly:
            return
        was = x.content
        k.files.write(x.key, M.with_scene(was, text=(x.text.strip() + "\n\n" + (f"« {m['asked']} »\n" if m["asked"] else "") + m["raw"].strip() + "\n").strip() + "\n"))
        m["row"]["kept"] = True
        self._b._wrote()
        self._draw(m)
        self._b._tell(t("talkKept", n=x.title or t("untitled")), lambda: k.files.write(x.key, was))

    # ---- on a passage ------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def deeds(self):
        """What can be asked of a passage: [{what, text, sub}], {} where a line goes"""
        out = [self._deed("ask"), self._deed("correct"), {}] + [self._deed(x) for x in A.READS] + [{}]
        return out + ([self._deed(x) for x in A.WRITES] + [{"what": "free", "text": t("do_free"), "sub": ""}] if self.role == "write" else [{"what": "allow", "text": t("orAllowWrite"), "sub": t("orAllowWrite_s")}])

    @staticmethod
    def _deed(what):
        return {"what": what, "text": t("do_" + what), "sub": t(f"do_{what}_s")}

    @Slot(str, str, str, str)
    def passage(self, key, words, what, free):
        """words: as they are on the sheet"""
        words = comments.bare(words.replace("\n", "\n\n").replace("\u2028", "\n")).strip()
        if not words:
            return
        if len(words) > 12000:
            self._b.told.emit(t("orTooLong"), 0)
            return
        k = self._k
        if what == "ask":
            chat = self._chat
            if chat is not None:
                chat.lend(self.host().passage(key, words))
            return
        one = squash(words)

        def show(value, m):
            if "text" in value:
                m["raw"] = value["text"]
                return self._answer(value["text"], m)
            m.update(scene=key, words=words, what=what)
            if not value["offers"]:
                return {"said": t("doNothing")}
            m["offers"] = value["offers"]
            return {"offers": [{"diff": "" if what == "next" else self.diff(md.plain(re.sub(r"\n+", "\n", words)), md.plain(re.sub(r"\n+", "\n", x["f"]))).replace("\n", "<br>"), "text": x["f"] if what == "next" else "", "say": x["d"],
                                "use": t("doAdd" if what == "next" else "doReplace")} for x in value["offers"]]}
        self._turn(free or t("do_" + what), md.plain(one)[:180] + ("…" if len(one) > 180 else ""), lambda status: W.passage(k, key, words, what, free), show)

    @Slot(str, int)
    def use(self, id_, i):
        """A text it proposes, in the place of the passage (or after it)"""
        m = self._message(id_)
        if m is None or not m.get("offers"):
            return
        self._b.flush.emit()
        f, words = m["offers"][i]["f"], m["words"]
        now = words + ("\n\n" if "\n\n" in f or re.match("[—–]", f) else " ") + f if m["what"] == "next" else f
        back = W.replace(self._k, m["scene"], words, now, m["what"] != "correct")
        if back is None:
            self._b.told.emit(t("rvMoved"), 0)
            return
        m["row"]["used"] = i
        self._after(m["scene"])
        self._draw(m)

        def undo():
            back()
            m["row"]["used"] = -1
            self._draw(m)
        self._b._tell(t("doReplaced"), undo)

    @Slot(str, int, result=str)
    def offer(self, id_, i):
        m = self._message(id_)
        return m["offers"][i]["f"] if m and m.get("offers") else ""

    def _after(self, scene):
        self._b._wrote()
        self._b.sceneChanged.emit(scene)

    def _moved(self):
        self._b._wrote()

    @Slot(str, str, result=str)
    def diff(self, a, b):
        c = self._theme.c
        return md.diff_words(a, b, f'<s><font color="{c["danger"]}">%s</font></s>', f'<b><font color="{c["okInk"]}">%s</font></b>')

    @Slot(str)
    def stuck(self, key):
        """A scene that does not move"""
        k, f = self._k, M.find(self._k.read(), key)
        if f and f.scene.note is not None:
            self._turn(t("stuck"), K.title_of(f.scene), lambda status: W.stuck(k, k.files.get(f.scene.note.key)), self._answer)

    # ---- and if… -----------------------------------------------------------------------------------------------------------------------------------------------
    @Slot(str)
    def whatIf(self, wonder):
        k = self._k

        def work(status):
            status(t("whatIfLooks"))
            return W.what_if(k, wonder)

        def show(value, m):
            m["whatif"] = value
            rows = []
            for x in value["scenes"]:
                f = M.find(k.B, x["key"])
                rows.append({"title": K.title_of(f.scene), "d": x["d"], "how": x["how"], "source": self._b._source(x["key"])})
            self.marked.emit([x["key"] for x in value["scenes"]] or None)
            return {"head": self.linked(value["head"]), "said": tn("whatIfN", len(rows)) if rows else t("whatIfNone"), "scenes": rows, "wonder": wonder}
        self._turn(wonder, "", work, show)

    @Slot(str)
    def keepWhatIf(self, id_):
        m, k = self._message(id_), self._k
        if m is None or not m.get("whatif"):
            return
        v, out = m["whatif"], []
        for x in v["scenes"]:
            f = M.find(k.B, x["key"])
            out.append(f"- [ ] {t('chapterN', n=f.number)}, {K.title_of(f.scene)} : {x['d']}")
        x = k.make("research", M.write("", {"book": "research", "key": M.new_key()}, "# " + re.sub(r"([\\*_`\[\]~#])", r"\\\1", m["asked"]) + "\n\n" + (v["head"] + "\n\n" if v["head"] else "") + "\n".join(out) + "\n"))
        m["row"]["kept"] = True
        self._b._wrote()
        self._draw(m)
        self._b._tell(t("whatIfKept"), lambda: k.files.remove([x.key]))

    @Slot(str, result="QVariantList")
    def linked(self, s):
        """A sentence with the scenes it names: [{text} or {source}]"""
        return [x if "text" in x else {"source": self._b._source(x["scene"])} for x in W.linked(self._k, s)]

    # ---- a card filled from the text ---------------------------------------------------------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def card(self, key):
        """{state: '' | busy | bad, n, said, found: [{v, q, source}]}; can: is it offered here"""
        x = self._k.card(key) if self._k is not None else None
        st = self._cards.get(key) or {"state": "", "n": 0, "said": "", "found": []}
        return {"can": x is not None and self.on and not self._b._ro and x.kind in ("person", "place"), "state": st["state"], "n": st["n"], "said": st["said"],
                "found": [{"v": y["v"], "q": y["q"], "source": self._b._source(y["key"], y["q"])} for y in st["found"]]}

    @Slot(str)
    def readCard(self, key):
        self._b.flush.emit()
        k = self._k
        x = k.card(key)
        n = len(W.card_passages(k, x))
        if not n:
            self._b.told.emit(t("cardReadNone", n=x.title or t("untitled")), 0)
            return
        st = self._cards[key] = {"state": "busy", "n": n, "said": "", "found": []}
        self.cardChanged.emit(key)

        def done(found):
            st.update(state="", found=found, said="" if found else t("cardReadNothing"))
            self.cardChanged.emit(key)
            R.used(k, "ask")
            self._soon.start()

        def failed(error):
            st.update(state="bad", said=error.message or t("orFailed"))
            self.cardChanged.emit(key)
        R.run(W.card_read(k, x), self._serve(Stop()), done, failed)

    @Slot(str, int, bool)
    def settleCard(self, key, i, keep):
        """i: -1 for all of them"""
        st = self._cards.get(key)
        if not st:
            return
        some = st["found"] if i < 0 else st["found"][i:i + 1]
        st["found"] = [y for y in st["found"] if y not in some]
        if keep:
            k, x = self._k, self._k.card(key)
            had = M.as_list(x.data.get("facts"))
            k.set(x, {"facts": had + [s for s in (f"{y['key']} {y['v'][:300]}" for y in some) if s not in had]})
            self._b._wrote()
        self.cardChanged.emit(key)

    # ---- the plan filled from the text --------------------------------------------------------------------------------------------------------------------------
    @Slot(result=bool)
    def fillPlan(self):
        """Every scene without a summary, a tension or a point of view (all of them when none lacks any) is read"""
        self._b.flush.emit()
        k = self._k
        some = [s for s in M.scenes(k.read()) if s.note is not None and s.note.count[0] > 30]
        bare = [s for s in some if not s.note.data.get("summary") or s.note.data.get("tension") is None or not s.note.data.get("pov")]
        if not some:
            self._b.told.emit(t("rvNothing"), 0)
            return False
        stop = self._plan = Stop()

        def done(rows):
            self._read_rows = rows
            R.used(k, "read")
            self._soon.start()
            if not stop.now:
                self.planReady.emit([{"key": x["key"], "title": f"{x['n']}. " + K.title_of(M.find(k.B, x["key"]).scene), "summary": x["summary"], "bits": x["bits"]} for x in rows], "" if rows else t("orFailed"))

        def failed(error):
            if not error.stopped:
                self.planReady.emit([], error.message or t("orFailed"))
        R.run(W.from_text(k, [s.key for s in bare or some], lambda i, n: self.planMoved.emit(i, n)), self._serve(stop), done, failed)
        return True

    @Slot()
    def leavePlan(self):
        if self._plan is not None:
            self._plan.halt()

    @Slot("QVariantMap")
    def applyPlan(self, kept):
        """{scene: its summary as corrected}, of those that are kept"""
        k, backs = self._k, []
        for x in self._read_rows:
            if x["key"] not in kept:
                continue
            p, v = dict(x["patch"]), squash(str(kept[x["key"]]))
            if v != x["was"]:
                p["summary"] = v
            f = M.find(k.read(), x["key"])
            if p and f and f.scene.note is not None:
                backs.append(k.set(f.scene.note, p))
        self._b._wrote()
        self._b._tell(tn("fromTextDone", len(backs)), lambda: [b() for b in backs])

    # ---- the readings of the book --------------------------------------------------------------------------------------------------------------------------------------
    def _job(self):
        return self._jobs.get(self._k.data().get("key")) if self._k is not None and self._k.n is not None else None

    @js_property(notify=readingChanged)
    def reading(self):
        """{} without one: {state: reading | asking | stopped, text, sub, part}"""
        j = self._job()
        if j is None or j.state == "done" or j.state == "stopped" and not j.error and j.done >= j.total:
            return {}
        if j.state == "stopped":
            return {"state": "stopped", "text": j.error or t("rvStopped"), "sub": t("rvStoppedAt", n=j.done, m=j.total), "part": 0}
        return {"state": j.state, "text": t("rvReading"), "sub": " ".join(x for x in (tn("rvFoundSoFar", j.found), t("rvShareSoFar", p=self._share(j.share)) if j.expected else "", t("rvWriteOn")) if x),
                "short": t("rvStoppedAt", n=j.done, m=j.total), "part": max(.02, j.done / max(1, j.total))}

    @staticmethod
    def _share(x):
        p = x * 100
        return t("lessThanOne") if p < 1 else f"{Q.rounded(p)} %"

    @Slot(str, result="QVariantList")
    def scopes(self, here):
        """What can be read: [{value, text, sub}], the first one is proposed"""
        k = self._k
        every = [s for s in M.scenes(k.read()) if s.note is not None and s.note.count[0]]
        if not every:
            return []
        changed, f = A.changed(k), M.find(k.B, here) if here else None
        out = [{"value": "all", "text": t("rvWhole"), "sub": tn("wordsN", k.total()[0], n=nb(k.total()[0]))}]
        if changed and len(changed) < len(every):
            out.insert(0, {"value": "changed", "text": t("rvChanged"), "sub": tn("scenesN", len(changed))})
        if f:
            out.append({"value": "here:" + here, "text": t("chapterN", n=f.number), "sub": f.chapter.title})
        return out

    def _keys(self, scope):
        k = self._k
        if scope == "all":
            return None
        if scope == "changed":
            return A.changed(k)
        f = M.find(k.read(), scope[5:])
        return [s.key for s in f.chapter.scenes] if f else None

    @Slot("QVariantList", str, result="QVariantMap")
    def weigh(self, passes, scope):
        """What a reading will take, as far as one knows before it: {text, can}"""
        k, keys, passes = self._k, self._keys(scope), plain(passes)
        signs = {s.key: s.note.count[1] for s in M.scenes(k.read()) if s.note is not None}
        some, whole_ = sum(n for key, n in signs.items() if keys is None or key in keys), sum(signs.values())
        read = (some if any(p in A.CLOSE for p in passes) else 0) + (whole_ if any(p in DEEP for p in passes) else 0)
        try:
            per = float(self._notes._store.meta("ornis-per") or 0)
        except ValueError:
            per = 0
        return {"text": tn("rvMinutes", max(1, Q.rounded(read / 22000 * .22))) + " " + (t("rvShare", p=self._share(per * read)) if per else t("rvShareLater")), "can": read > 0}

    @Slot("QVariantList", str)
    def read(self, passes, scope):
        self._begin(plain(passes), self._keys(scope))

    @Slot()
    def resume(self):
        """Where it stopped: what was read is not asked again"""
        j = self._job()
        if j is not None:
            self._begin(j.passes, j.keys)

    @Slot()
    def halt(self):
        j = self._job()
        if j is not None:
            j.stop = True
            j.wire.halt()
            if self._leave is not None and j.state == "asking":
                self.goOn(False)

    def _begin(self, passes, keys):
        old = self._job()
        if old is not None and old.state in ("reading", "asking") or not passes:
            return
        self._b.flush.emit()
        k, store, id_, wire = self._k, self._notes._store, self._k.data().get("key"), Stop()

        def tell():
            self.readingChanged.emit()
            self._soon.start()
        j = R.Reading(k, passes, keys, lambda name: store.meta(f"book-ai:{id_}:{name}"), lambda name, v: store.set_meta(f"book-ai:{id_}:{name}", v), tell)
        j.wire = wire
        self._jobs[id_] = j

        def over(_value=None):
            if j.share and j.words:
                store.set_meta("ornis-per", j.share / max(j.words, 22000 * (j.calls or 1)))
            self._moved()
            self._b.told.emit((tn("rvDone", j.found) if j.found else t("rvDoneNone")) if j.state == "done" else j.error, 0) if j.state == "done" or j.error else None

        def failed(error):
            j.failed(error)
            wire.halt()
            over()
        R.run(j.work(), self._serve(wire), over, failed)

    def _ask_leave(self, asked, answer):
        self._leave = answer
        left = asked.left if asked.left is not None else 1
        if asked.rest > left:
            self.leaveAsked.emit(t("rvTooMuch"), t("rvTooMuch_s", p=self._share(asked.rest), l=self._share(left)))
        else:
            self.leaveAsked.emit(t("rvTakes", p=self._share(asked.rest)), t("rvTakes_s"))

    @Slot(bool)
    def goOn(self, yes):
        answer, self._leave = self._leave, None
        if answer:
            self._guard(answer, yes)

    # ---- the remarks ---------------------------------------------------------------------------------------------------------------------------------------------------
    def _remarks(self, **o):
        """The same answer until something changes"""
        name = tuple(sorted(o.items()))
        if name not in self._reviewed:
            self._reviewed[name] = W.remarks(self._k, **o)
        return self._reviewed[name]

    @Property(int, notify=foundChanged)
    def open(self):
        """What Ornis found that waits for a decision"""
        k = self._k
        return sum(not x["state"] and W.holds(k, x) for x in A.found(k)) if k is not None and k.n is not None and self.on else 0

    def _count(self):
        """What is counted on this computer takes a moment the first time in a long book (then only the scenes that change): behind → is it there"""
        k = self._k
        if k.key in self._counted or k.total()[0] < 8000:
            return True
        if k.key not in self._counting:
            self._counting.add(k.key)
            still = _Still(k)

            def run():
                try:
                    Q.every(still)
                finally:
                    self._notes._ran.emit(lambda: (self._counted.add(still.key), self._counting.discard(still.key), self.foundChanged.emit()))
            self._pool.submit(run)
        return False

    @Slot(str, str, int, result="QVariantMap")
    def review(self, pass_, only, most):
        """The page of a reading; pass_: « » for the first one that has something"""
        k = self._k
        if not self._count():
            return {"wait": True, "pass": pass_, "passes": [{"value": p, "text": t("ps_" + p), "sub": t(f"ps_{p}_s"), "n": 0} for p in A.PASSES], "title": t("ps_" + (pass_ or "str")), "sub": "", "rows": [], "past": [], "hits": []}
        left, past = self._remarks()
        by = {p: [x for x in left if x["pass"] == p] for p in A.PASSES}
        if pass_ not in A.PASSES:
            pass_ = next((p for p in A.PASSES if by[p]), "str")
        mine, n, on = by[pass_], A.note(k) if self.on else None, self.on
        d = n.data if n is not None else {}
        since = A.changed(k) or [] if n is not None else []
        if n is not None and d.get("on"):
            sub = t("rvLast", d=_day(d["on"])) + (" " + tn("rvSince", len(since)) if since else "")
        else:
            sub = t("rvNever" if on else "rvOff")
        shown = [x for x in mine if not only or x["key"] == only]
        fixes = [x for x in mine if x["fix"] or x.get("all")]
        f = M.find(k.B, only) if only else None
        out = {"pass": pass_, "passes": [{"value": p, "text": t("ps_" + p), "sub": t(f"ps_{p}_s"), "n": len(by[p])} for p in A.PASSES], "title": t("ps_" + pass_), "sub": sub, "on": on, "ro": self._b._ro, "note": n is not None,
               "rows": [self._remark(x) for x in shown[:most]], "more": max(0, len(shown) - most), "hits": list(dict.fromkeys(x["key"] for x in mine)), "count": len(mine), "only": t("chapterN", n=f.number) + ", " + K.title_of(f.scene) if f else "",
               "fixAll": len(fixes) if pass_ == "typ" and len(mine) > 1 and len([x for x in mine if x["fix"]]) > 1 and not self._b._ro else 0,
               "none": t("rvNone" if n is not None or pass_ in ("ryt", "sty") else "rvNoneYet"), "none_s": t("rvNoneAsk" if on and n is None else "rvNone_s"),
               "past": [{"id": x["id"], "title": x["title"], "sub": t("leftSo" if x["state"] == "kept" else "rvSettledOne") + (" · " + x["quote"][:120] if x["quote"] else ""), "source": self._b._source(x["key"], x["quote"] if x["state"] == "kept" else "")} for x in past if x["pass"] == pass_]}
        if pass_ == "ryt":
            out["tension"] = any(s.note is not None and s.note.data.get("tension") is not None for s in M.scenes(k.B))
        if pass_ == "sty":
            words = Q.habits(k, 14)
            top = max((n_ for _w, n_, _p in words), default=1)
            out["habits"] = [{"word": w, "n": n_, "part": n_ / top, "sub": t("rvEvery", n=nb(per))} for w, n_, per in words]
        return out

    def _remark(self, x):
        f = M.find(self._k.B, x["key"])
        sample = x.get("sample")
        return {"id": x["id"], "pass": x["pass"], "scene": x["key"], "title": x["title"], "say": self.linked(x["say"]) if x["say"] and x["say"] != x["title"] else [], "ornis": bool(x.get("ornis")), "fix": bool(x["fix"]), "all": bool(x.get("all")),
                "diff": self.diff(x["quote"], x["fix"]) if x["fix"] else self.diff(sample[0][:400], sample[1][:400]) if sample else "", "quote": "" if x["fix"] else x["quote"], "source": self._b._source(x["key"], x["quote"]) if f else None,
                "quote2": x["quote2"], "source2": self._b._source(x["key2"], x["quote2"]) if x["key2"] else None, "find": x["quote"] or x.get("find") or ""}

    def of_scene(self, key, sheet):
        """In the margin of a scene: what Ornis found there, still open (what is counted here is on the page: it would fill the margin)"""
        if self._k is None or not self.on:
            return []
        out = []
        for x in self._remarks(key=key, ornis_only=True)[0][:30]:
            p = Q.locate(sheet, x["quote"]) if x["quote"] else None
            out.append({"id": "o" + x["id"], "kind": "ornis", "pos": p.from_ if p else 0, "end": p.to if p else 0, "remark": self._remark(x)})
        return out

    def _find(self, id_, key):
        left, past = self._remarks()
        return next((x for x in left + past if x["id"] == id_ and (not key or x["key"] == key)), None)

    @Slot(str, str, str)
    def settle(self, id_, key, how):
        """Corrected ('done') or as wanted ('kept'), one remark"""
        self._b.flush.emit()
        x = self._find(id_, key)
        if x is None:
            return
        back = W.settle(self._k, x, how)
        if back is None:
            self._b.told.emit(t("rvMoved"), 0)
            return
        self._after(x["key"])
        self._b._tell(t("leftSo" if how == "kept" else "rvFixed" if x["fix"] or x.get("all") else "rvSettledOne"), back)

    @Slot(str)
    def reopen(self, id_):
        R.decide(self._k, [id_], "")
        self._b._wrote()

    @Slot(str)
    def fixAll(self, pass_):
        self._b.flush.emit()
        k, backs, ids = self._k, [], []
        for x in [x for x in self._remarks()[0] if x["pass"] == pass_ and (x["fix"] or x.get("all"))]:
            back = W.correct(k, x)
            if back:
                backs.append(back)
            if x.get("ornis"):
                ids.append(x["id"])
        if ids:
            R.decide(k, ids, "done")
        self._after("")

        def undo():
            for b in reversed(backs):
                b()
            if ids:
                R.decide(k, ids, "")
        self._b._tell(tn("rvFixedAll", len(backs)), undo)

    @Slot(str, result="QVariantMap")
    def places(self, word):
        """Every place a word is in"""
        out = W.places(self._k, word)
        return {"title": t("rvWord", w=word, n=len(out)), "rows": [{**x, "n": t("chShort", n=x["n"])} for x in out]}

    # ---- a first draft of the publisher's file ------------------------------------------------------------------------------------------------------------------------------
    @Slot(str)
    def draft(self, which):
        self._b.flush.emit()
        if self._draft is not None:
            self._draft.halt()
        k, stop = self._k, Stop()
        self._draft = stop

        def done(text):
            R.used(k, "ask")
            self._soon.start()
            if not stop.now:
                self.drafted.emit(which, text, True, "")

        def failed(error):
            if not error.stopped:
                self.drafted.emit(which, "", True, error.message or t("orFailed"))
        R.run(W.draft(k, which), self._serve(stop, lambda s: None if stop.now else self.drafted.emit(which, s, False, "")), done, failed)

    @Slot()
    def dropDraft(self):
        if self._draft is not None:
            self._draft.halt()

    @Slot(int)
    def wroteWords(self, n):
        """Words of Ornis put in the book"""
        R.used(self._k, "words", n)
        self._soon.start()


class _Still:
    """A book as it is now, read from another thread"""
    def __init__(self, k):
        self.key, self._d, self._b, self._cards = k.key, dict(k.data()), k.read(), {x: k.cards(x) for x in ("person", "place", "thread", "secret")}

    def data(self):
        return self._d

    def read(self):
        return self._b

    def cards(self, kind):
        return self._cards.get(kind, [])


class _Data:
    """The metadata alone, for what only reads it"""
    def __init__(self, n):
        self.data = lambda: n.data


def _day(iso):
    """« 30 décembre »"""
    m = re.match(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", str(iso))
    return f"{int(m[3])}{'.' if Z.LANG == 2 else ''} {Z.MONTHS[Z.LANG][int(m[2]) - 1]}" if m else str(iso)


def quote_url(s):
    from urllib.parse import quote  # noqa: PLC0415
    return quote(s, safe="")


__all__ = ["BookOrnis"]
