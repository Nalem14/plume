"""A reading of a whole book by Ornis: it goes on while one writes, stops and starts again where it was (js/livre-ai.js, A.start). What was found in the scenes read again takes
the place of what was still open there; what was decided stays decided. The same work already done on the same text is not asked twice (kept on this computer with the notes).
The work is written as generators that give the questions (`Ask`) and get the answers: who runs them (books.py with the network behind, the tests at once) sends the text back."""
import json
from datetime import date

from notes_core import book_ai as A, book_checks as Q, book_md as md, book_model as M
from notes_core.book_js import head, size
from notes_core.book_time import t
from qtext import units, whole

VERSION = 1


class Refused(Exception):
    """stopped: by the person; else a sentence to show"""
    def __init__(self, message="", stopped=False, quota=False):
        super().__init__(message)
        self.message, self.stopped, self.quota = message, stopped, quota


class Ask:
    """A question: the answer is {text, windows}"""
    def __init__(self, messages, most):
        self.messages, self.most = messages, most


class Leave:
    """May it go on, although it takes a good part of the limits: rest and left, from 0 to 1. The answer is True or False"""
    def __init__(self, rest, left):
        self.rest, self.left = rest, left


class Together:
    """Some generators at the same time"""
    def __init__(self, *work):
        self.work = work


def run(work, serve, done, failed):
    """Drives a generator. serve(Ask or Leave, answer(value), refuse(error)) answers now or later, on this thread"""
    def forward(send, value):
        try:
            asked = send(value)
        except StopIteration as end:
            done(end.value)
            return
        except Refused as error:
            failed(error)
            return
        if isinstance(asked, Together):
            left, over = [len(asked.work)], [False]

            def one(_value):
                left[0] -= 1
                if not left[0] and not over[0]:
                    forward(work.send, None)

            def bad(error):
                if not over[0]:
                    over[0] = True
                    forward(work.throw, error)
            for w in asked.work:
                run(w, serve, one, bad)
            return
        serve(asked, lambda value: forward(work.send, value), lambda error: forward(work.throw, error))
    forward(work.send, None)


def keep(K, fn, patch=None):
    """fn(list) → the new list of what was found; patch: what goes with it in the note's metadata"""
    n = A.note(K)
    was = n.content if n is not None else M.write("", {"book": "review", "key": M.new_key()}, "# " + t("bookReview") + "\n\n")
    text = M.write(was, patch or {}, "# " + t("bookReview") + "\n\n" + A.write_found(fn(A.read_found(M.read(was)[1]))))
    if n is None:
        K.files.create(text, K.dir)
    elif text != was:
        K.files.write(n.key, text)


def decide(K, ids, state):
    keep(K, lambda l: [{**x, "state": state} if x["id"] in ids else x for x in l])


def used(K, what, n=1):
    if K.n is None or K.n.readonly:
        return
    o = A.part(K)
    o[what] += n

    def put(B):
        B.data["ai"] = A.part_said(o)
    K.change(put)


class Reading:
    """state: reading | asking | stopped | done. kept(name) and keeps(name, value): what this computer remembers of the readings of this book; tell(): something moved"""

    def __init__(self, K, passes, keys, kept, keeps, tell, ask_first=True):
        self.K, self.passes, self.keys, self._kept, self._keeps, self.tell, self._ask_first = K, [p for p in A.PASSES if p in passes], keys, kept, keeps, tell, ask_first
        self.state, self.stop, self.error, self.quota = "reading", False, "", False
        self.done = self.total = self.found = self.words = self.calls = 0
        self.share = self.expected = 0.0
        self.left, self._before, self._weighed = None, None, False
        self._boxes, self._touched, self.sums, self._facts, self._seen = {}, set(), {}, [], set()
        self._lang, self._book_lang = A.lang(), A.lang(K.data().get("language"))
        self._units, self._close = A.pack(K, keys), [p for p in A.CLOSE if p in passes]
        notes = "coh" in passes or "str" in passes
        self._book, self._of, self._first = A.book(K), A.labels(K), True
        # the facts of the whole book are needed to compare, even when only some chapters are read again
        self._notes = (self._units if keys is None else A.pack(K)) if notes else []
        self.total = (len(self._units) if self._close else 0) + len(self._notes) + (2 if "coh" in passes else 0) + (1 if "str" in passes else 0)
        self.words = sum(size(u["text"]) for u in self._units)

    # ---- small steps -----------------------------------------------------------------------------------------------------------------------------------
    def _step(self):
        self.done += 1
        self.tell()

    def _call(self, text, task, most):
        r = yield Ask(A.reading(self._book, text, task), most)
        w = next((x for x in r["windows"] if x.get("id") == "week"), next(iter(r["windows"]), None))
        if w:
            if self._before is not None and w["used"] >= self._before:
                self.share += w["used"] - self._before
                self.calls += 1
            self._before, self.left = w["used"], 1 - w["used"]
        return r["text"]

    def _cached(self, name, sig, make):
        if name not in self._boxes:
            try:
                box = json.loads(self._kept(name) or "null")
            except ValueError:
                box = None
            self._boxes[name] = box["all"] if isinstance(box, dict) and box.get("v") == VERSION else {}
        self._touched.add((name, sig))
        box = self._boxes[name]
        if sig in box:
            return box[sig]
        answer = yield from make()
        if answer:
            box[sig] = answer
            self._save(name)
        return answer

    def _save(self, name):
        self._keeps(name, json.dumps({"v": VERSION, "all": self._boxes[name]}, ensure_ascii=False))

    def _sweep(self):
        """The answers on texts that are no longer in the book go away"""
        for name, box in self._boxes.items():
            gone = [g for g in box if (name, g) not in self._touched]
            for g in gone:
                del box[g]
            if gone:
                self._save(name)

    def _add(self, fresh, keys, passes):
        self.found += len(fresh)

        def put(l):
            decided = {x["id"] for x in l if x["state"]}
            return [x for x in l if x["state"] == "kept" or not (x["key"] in keys and x["pass"] in passes)] + [x for x in fresh if x["id"] not in decided]
        keep(self.K, put)
        self.tell()

    def _weigh(self):
        """After the first readings, one knows what the whole will take"""
        if self._weighed or not self.calls or self.done < min(3, self.total):
            return
        self._weighed = True
        rest = self.share / self.calls * (self.total - self.done)
        self.expected = rest
        if not self._ask_first or rest < .12 and rest < (self.left or 1) * .5:
            return
        self.state = "asking"
        self.tell()
        if not (yield Leave(rest, self.left)):
            self.stop = True
            raise Refused(stopped=True)
        self.state = "reading"
        self.tell()

    def _text(self, key):
        f = M.find(self.K.read(), key)
        return f.scene.note.text if f and f.scene.note is not None else ""

    # ---- the readings -------------------------------------------------------------------------------------------------------------------------------
    def _close_read(self, u):
        task = A.PROMPTS["close:" + ",".join(self._close)].replace("{lang}", self._lang).replace("{book}", self._book_lang)
        s = yield from self._cached("close", A.hashed(task + u["sig"]), lambda: self._call(u["text"], task, 6000))
        fresh = [k for k in u["keys"] if k not in self._seen]
        self._seen.update(u["keys"])
        self._add(A.sift(self.K, u["keys"], A.lines(s), self._close), fresh, self._close)
        self._step()
        yield from self._weigh()

    def _note_read(self, u):
        task, key, of = A.fill("facts", lang=self._lang), self._of[1], self._of[0]
        s = yield from self._cached("facts", A.hashed(task + u["sig"]), lambda: self._call(u["text"], task, 7000))
        for x in A.lines(s):
            k = key.get(A.label(x.get("s")))
            if not k:
                continue
            if x.get("sum"):
                self.sums[k] = {"sum": head(A.one(x["sum"]), 300), "ten": A.ten(x.get("ten"))}
            elif x.get("v"):
                self._facts.append({"key": k, "l": of[k], "n": A.one(x.get("n")), "v": A.one(x["v"]), "q": A.one(x.get("q"))})
        self._step()
        yield from self._weigh()

    def _lanes(self, units_, read):
        """Two at a time: the first one alone, so that the others find its beginning still warm"""
        todo = list(units_)

        def go():
            while todo:
                if self.stop:
                    raise Refused(stopped=True)
                yield from read(todo.pop(0))
        if self._first and todo:
            self._first = False
            yield from read(todo.pop(0))
        if self.stop:
            raise Refused(stopped=True)
        if todo:
            yield Together(go(), go())

    def _order(self):
        full = A.book(self.K, {k: f"{x['sum']} (tension about {x['ten']}/10)" for k, x in self.sums.items()})
        task, key = A.fill("order", lang=self._lang), self._of[1]

        def ask():
            return (yield Ask([A.said(full + "\n\n---\n\n" + task)], 3000))["text"]
        s = yield from self._cached("order", A.hashed(task + full), ask)
        out = []
        for x in A.lines(s):
            k = key.get(A.label(x.get("s")))
            if k and A.one(x.get("t")):
                out.append(finding(Q.name_of("str", k, A.show(x["t"])), "str", k, head(A.one(x["t"]), 140), head(A.one(x.get("d")), 700)))
        self._add(out[:9], [s.key for s in M.scenes(self.K.read())], ["str"])
        self._step()

    def _cross(self):
        at = {s.key: i for i, s in enumerate(M.scenes(self.K.read()))}
        facts = sorted(self._facts, key=lambda f: at.get(f["key"], 0))
        if len(facts) < 2:
            self.done += 2
            self.tell()
            return
        task = A.PROMPTS["cross"].replace("{lang}", self._lang).replace("{facts}", "\n".join(f"{i + 1}. [{f['l']}] {f['n']}: {f['v']}" for i, f in enumerate(facts)))
        s = yield from self._cached("cross", A.hashed(task + self._book), lambda: self._call("", task, 4000))
        self._step()

        def fact(v):
            v = A.number(v)
            return facts[int(v) - 1] if v == int(v) and 1 <= v <= len(facts) else None
        pairs = []
        for x in A.lines(s):
            a, b = fact(x.get("a")), fact(x.get("b"))
            if b is None:
                a, b = None, a
            if b is not None and A.one(x.get("t")):
                pairs.append({"a": a, "b": b, "t": A.one(x["t"]), "d": A.one(x.get("d"))})
        pairs, kept = pairs[:20], []
        if pairs:
            told = "\n\n".join(f"{i + 1}. {c['t']}: {c['d']}" + (f"\n[{c['a']['l']}] …{self._around(c['a'])}…" if c["a"] else "") + f"\n[{c['b']['l']}] …{self._around(c['b'])}…" for i, c in enumerate(pairs))
            prove = A.PROMPTS["prove"].replace("{lang}", self._lang).replace("{list}", told)
            s, real = (yield from self._cached("prove", A.hashed(prove + self._book), lambda: self._call("", prove, 2500))), {}
            for x in A.lines(s):
                if x.get("real") is True or x.get("real") == "true":
                    real[A.number(x.get("n"))] = A.one(x.get("d"))
            sure = [{**c, "d": real[i + 1] or c["d"]} if i + 1 in real else None for i, c in enumerate(pairs)]
            for i, c in enumerate(sure):
                if c and not any(y and y["b"]["key"] == c["b"]["key"] and (y["a"] or {}).get("key") == (c["a"] or {}).get("key") and Q.flat(y["b"]["q"]) == Q.flat(c["b"]["q"]) for y in sure[:i]):
                    kept.append(c)
        self._add([{**finding(Q.name_of("coh", c["b"]["q"], c["a"]["q"] if c["a"] else ""), "coh", c["b"]["key"], head(c["t"], 140), head(c["d"], 500), self._held(c["b"])),
                    "key2": c["a"]["key"] if c["a"] else "", "quote2": self._held(c["a"]) if c["a"] else ""} for c in kept], [s.key for s in M.scenes(self.K.read())], ["coh"])
        self._step()

    def _held(self, f):
        return f["q"] if f["q"] and Q.locate(self._text(f["key"]), f["q"]) else ""

    def _around(self, f):
        x = self._text(f["key"])
        p = f["q"] and Q.locate(x, f["q"])
        return md.plain(A.rx(r"\s+").sub(" ", whole(units(x)[max(0, p.from_ - 320):p.to + 320]) if p else f["v"]))

    def work(self):
        """All of it, as a generator"""
        self.tell()
        if self._close:
            yield from self._lanes(self._units, self._close_read)
        if self._notes:
            yield from self._lanes(self._notes, self._note_read)
        if "coh" in self.passes:
            yield from self._cross()
        if "str" in self.passes:
            yield from self._order()
        self.finished()

    def finished(self):
        K = self.K
        self.state, self.done = "done", self.total
        if self.keys is None:
            self._sweep()
        used(K, "read")
        n = A.note(K)
        had = dict((A.show(s) + " ").split(" ")[:2] for s in M.as_list(n.data.get("seen"))) if n is not None else {}
        for u in self._units:
            for k in u["keys"]:
                had[k] = A.hashed(self._text(k))
        keep(K, lambda l: l, {"on": date.today().isoformat(), "passes": list(self.passes), "seen": [f"{k} {v}" for k, v in had.items() if M.find(K.read(), k)]})
        self.tell()

    def failed(self, error):
        self.state, self.error, self.quota, self.stop = "stopped", "" if error.stopped else error.message or t("orFailed"), error.quota, True
        self.tell()


def finding(id_, pass_, key, title, say, quote=""):
    return {"id": id_, "pass": pass_, "key": key, "title": title, "say": say, "quote": quote, "fix": "", "key2": "", "quote2": "", "state": ""}


__all__ = ["Ask", "Leave", "Reading", "Refused", "Together", "decide", "keep", "run", "used"]
