"""The conversations with Ornis about a book, and what the pages do with its answers (js/livre-ornis.js, js/livre-review.js). Each piece of work is a generator (book_reading.py):
it gives what is asked, gets the answer, and returns what is shown. Nothing goes in the book without being shown first and chosen."""
import re

from notes_core import book_ai as A, book_checks as Q, book_md as md, book_model as M, book_reading as R, book_text as T, book_time as Z, comments
from notes_core.book_js import head, rx, size, trim
from notes_core.book_time import t, tn



def found(K, q, before, here="", passage="", done=(), status=lambda s: None):
    """What is joined to a question asked in Ornis's panel: the plan (once for a conversation), what the book asks of Ornis, the passages found for it.
    before: the conversation so far, [{role, content, signs}] (signs: the plans it already has); done: what the pages showed there since, [(asked, shown)]"""
    plan = A.book(K)
    mark = A.sign(plan)
    has = any(mark in m.get("signs", "") for m in before if m["role"] == "human")
    talk = "\n".join(("The author: " if m["role"] == "human" else "You: ") + head(A.one(re.sub(r"\s*\[Plume · [\s\S]*\Z", "", m["content"])), 700) for m in before[-4:])
    status(t("orLooks"))
    try:
        r = yield R.Ask(A.terms(plan, A.asked(K, q, here), talk), 400)
        full, ps = A.looks(K, r["text"])
    except R.Refused as error:
        if error.stopped:
            raise
        full, ps = [], A.passages(K, _WORDS.findall(md.plain(q))[:10], 15000)
    if ps or full:
        status(tn("orReads", len(ps) + len(full)))
    R.used(K, "ask")
    return A.joined(K, plan, has, done, here, passage, full, ps)


_WORDS = rx(r"[\p{L}]{4,}")


class Talk:
    """A conversation with a character of the book, as they are at the end of a scene (until)"""

    def __init__(self, K, who, until=""):
        self.K, self.who, self.until, self.sent = K, who, until, None

    def speak(self, q):
        if self.sent is None:
            self.sent = [A.said(A.portrait(self.K, self.who, self.until)), A.answered("Understood.")]
        r = yield live(R.Ask(self.sent + [A.said(q)], 900))
        self.sent += [A.said(q), A.answered(r["text"])]
        return r["text"]


def live(ask):
    """Its answer is shown as it is written"""
    ask.live = True
    return ask


def passage(K, key, words, what, free=""):
    """→ {text} or {offers: [{f, d}]}"""
    messages, most, offers = A.on_passage(K, A.book(K), key, words, what, free)
    r = yield R.Ask(messages, most) if offers else live(R.Ask(messages, most))
    if offers:
        l = A.proposed(r["text"], words)
        if l or not free or any(x.get("f") for x in A.lines(r["text"])):
            return {"offers": l}
    return {"text": r["text"]}


def stuck(K, n):
    return (yield live(R.Ask(A.stuck(K, n), 1500)))["text"]


def what_if(K, wonder):
    """→ {head, scenes: [{key, how, d}]}"""
    key = A.labels(K)[1]
    l = A.lines((yield R.Ask(A.what_if(K, wonder), 3500))["text"])
    top = next((x for x in l if not x.get("s") and x.get("d")), None)
    out = []
    for x in l:
        k = key.get(A.label(x.get("s")))
        if k and x.get("d"):
            out.append({"key": k, "how": x["how"] if x.get("how") in ("small", "big", "gone") else "small", "d": A.one(x["d"])})
    return {"head": A.one(top["d"]) if top else "", "scenes": out}


def card_passages(K, x):
    return A.passages(K, K.names(x), 42000)


def card_read(K, x):
    """What the text says of it that its card does not → [{key, v, q}], each one found again in its scene"""
    from notes_core.book import facts  # noqa: PLC0415
    ps = card_passages(K, x)
    if not ps:
        return []
    r = yield R.Ask(A.about_card(K, x, ps), 2500)
    key, had, out = A.labels(K)[1], {A.fold(w) for _k, w, _raw in facts(x)}, []
    for y in A.lines(r["text"]):
        k, v, q = key.get(A.label(y.get("s"))), A.one(y.get("v")), A.one(y.get("q"))
        if not k or not v or A.fold(v) in had:
            continue
        f = M.find(K.read(), k)
        if f and f.scene.note is not None and Q.locate(f.scene.note.text, q):
            out.append({"key": k, "v": v, "q": q})
    return out


def who(K, name, kind="person"):
    """Whom a name is, among the cards"""
    f = A.fold(A.one(name))
    return next((x for x in K.cards(kind) if any(A.fold(n) == f for n in K.names(x))), None) if f else None


def from_text(K, keys, moved=lambda n, m: None):
    """The plan filled from the text → [{key, summary, was, patch, bits}], shown before anything is written"""
    units_, book, key, told = A.pack(K, keys), A.book(K), A.labels(K)[1], {}
    for i, u in enumerate(units_):
        moved(i, len(units_))
        r = yield R.Ask(A.reading(book, u["text"], A.fill("facts", lang=A.lang(K.data().get("language")))), 7000)
        for x in A.lines(r["text"]):
            k = key.get(A.label(x.get("s")))
            if k and x.get("sum"):
                told[k] = x
    out = []
    for k in keys:
        x, f = told.get(k), M.find(K.read(), k)
        if not x or not f or f.scene.note is None:
            continue
        c, p, bits = f.scene.note.data, {}, []
        pov, at, has = who(K, x.get("pov")), who(K, x.get("where"), "place"), {M.ref_key(r) for r in M.as_list(c.get("who"))}
        more = list({y.key: y for y in (who(K, n) for n in M.as_list(x.get("who"))) if y is not None and y.data.get("key") not in has}.values())

        def ref(y):
            return M.ref(y.data.get("key"), y.title)
        if not c.get("pov") and pov is not None:
            p["pov"] = ref(pov)
            bits.append(t("layPov") + " : " + pov.title)
        if more:
            p["who"] = M.as_list(c.get("who")) + [ref(y) for y in more]
            bits.append(t("present") + " : " + ", ".join(y.title for y in more))
        if not c.get("place") and at is not None:
            p["place"] = ref(at)
            bits.append(t("where") + " : " + at.title)
        if c.get("tension") is None and x.get("ten") is not None:
            p["tension"] = A.ten(x["ten"])
            bits.append(t("tension") + f" : {p['tension']}")
        if not c.get("date") and A.one(x.get("when")):
            p["date"] = head(Z.read_day(A.one(x["when"])), 80)
            bits.append(t("when") + " : " + Z.say(p["date"]))
        out.append({"key": k, "n": f.number, "summary": A.one(c.get("summary")) or A.one(x["sum"]), "was": str(c.get("summary") or ""), "patch": p, "bits": " · ".join(bits)})
    return out


def about_readers(K, told, names):
    """What the readers say, together. Their names stay here: each one is a letter for Ornis, and has their name again in the answer"""
    marks = [(n, f"READER_{chr(65 + i % 26)}" + (str(i // 26) if i > 25 else "")) for i, n in enumerate(names)]
    for n, k in sorted(marks, key=lambda x: -size(x[0])):
        told = told.replace(n, k)

    def named(s):
        for n, k in sorted(marks, key=lambda x: -len(x[1])):
            s = s.replace(k, n)
        return s
    ask = live(R.Ask(A.about_readers(K, told), 1800))
    ask.shown = named
    return named((yield ask)["text"])


def draft(K, which):
    """The synopsis, the back cover or the letter: a first draft beside the page"""
    return trim(T.clean(trim((yield live(R.Ask(A.around_book(K, which), 3000)))["text"]), K.data()))


# ---- the remarks of a book, from this computer and from Ornis ------------------------------------------------------------------------------------------------
def _text(K, key):
    f = M.find(K.read(), key)
    return f.scene.note.text if f and f.scene.note is not None else None


def holds(K, x):
    """Is what it quotes still in the text"""
    s = _text(K, x["key"])
    return s is not None and (not x["quote"] or Q.locate(s, x["quote"]) is not None)


def _counted(K):
    """What is counted on this computer, as Ornis's remarks are written; again only when something changed"""
    return K.files.once(("checks", K.key), lambda: [{"id": x.id, "pass": x.pass_, "key": x.key, "title": x.title, "say": x.say, "quote": x.quote, "fix": x.fix, "key2": "", "quote2": "", "state": "",
                                                     "all": bool(x.all), "sample": x.sample, "find": x.find} for x in Q.every(K)])


def on(K):
    return A.role(K) != "off"


def remarks(K, pass_="", key="", ornis_only=False, ornis=True):
    """([to look at, in the order of the book], [settled])"""
    at, left, past = {s.key: i for i, s in enumerate(M.scenes(K.read()))}, [], []

    def mine(x):
        return (not pass_ or x["pass"] == pass_) and (not key or x["key"] == key) and x["key"] in at
    if ornis and on(K):
        for x in A.found(K):
            if not mine(x):
                continue
            if x["state"]:
                past.append({**x, "ornis": True})
            elif holds(K, x):
                left.append({**x, "ornis": True})
    if not ornis_only:
        by = {}
        for y in left:
            if y["quote"]:
                by.setdefault(y["key"], []).append(Q.flat(y["quote"]))
        for x in _counted(K):
            if mine(x) and not (x["quote"] and any(Q.flat(x["quote"]) in q for q in by.get(x["key"], []))):
                left.append(x)
                if x["quote"]:
                    by.setdefault(x["key"], []).append(Q.flat(x["quote"]))

    def place(x):
        if x["quote"]:
            p = Q.locate(_text(K, x["key"]), x["quote"])
            return p.from_ if p else None
        return None
    many = {}
    for x in left:
        many.setdefault(x["key"], []).append(x)
    out = []
    for k in sorted(many, key=lambda k: at[k]):
        out += _in_place(many[k], place)
    return out, past


def _in_place(xs, place):
    """Those that quote the text by where they are in it, the others where they came (as the web's sort leaves them)"""
    where = [place(x) if len(xs) > 1 else None for x in xs]
    out = []
    for x, p in zip(xs, where):
        i = len(out)
        while i > 0 and p is not None and out[i - 1][1] is not None and out[i - 1][1] > p:
            i -= 1
        out.insert(i, (x, p))
    return [x for x, _p in out]


def correct(K, x):
    """Corrected in its scene; → what undoes it, or None when the passage is not there any more"""
    f = M.find(K.read(), x["key"])
    n = f.scene.note if f else None
    if n is None or n.readonly:
        return None
    was = n.content
    s = T.clean(n.text, {"dialogue": True, **K.data()}) if x.get("all") else Q.swap(n.text, x["quote"], x["fix"])
    return put(K, n.key, was, s)


def put(K, key, was, text):
    """This text in a scene → what puts the one before back, over what was written since"""
    if text is None or text == M.scene(was)[1]:
        return None
    now = M.with_scene(was, text=text)
    K.files.write(key, now)
    K.read()

    def back():
        n = K.files.get(key)
        if n is not None:
            K.files.write(key, M.join_note(now, was, n.content)[0])
            K.read()
    return back


def settle(K, x, how):
    """Settled: corrected ('done') or as wanted ('kept') → what undoes it; None when the passage moved"""
    back = None
    if how == "done" and (x["fix"] or x.get("all")):
        back = correct(K, x)
        if back is None:
            return None
    if x.get("ornis"):
        R.decide(K, [x["id"]], how)

        def undo():
            if back:
                back()
            R.decide(K, [x["id"]], "")
        return undo
    if how == "done":
        return back
    f = M.find(K.read(), x["key"])
    n = f.scene.note if f else None
    if n is None:
        return None
    K.set(n, {"fine": M.as_list(n.data.get("fine")) + [x["id"]]})

    def undo_():
        m = K.files.get(n.key)
        K.set(m, {"fine": [y for y in M.as_list(m.data.get("fine")) if y != x["id"]]})
    return undo_


def replace(K, key, was, now, own=False):
    """What a passage is replaced by → what undoes it, or None; own: these are words of Ornis (publishers ask how many)"""
    f = M.find(K.read(), key)
    n = f.scene.note if f else None
    if n is None or n.readonly:
        return None
    now = trim(T.clean(now, {"dialogue": True, **K.data()}))
    i = n.text.find(was)
    s = n.text[:i] + now + n.text[i + len(was):] if i >= 0 else Q.swap(n.text, was, now, near=True)
    back = put(K, n.key, n.content, s) if s else None
    if back and own:
        R.used(K, "words", M.count(now)[0])
    return back


_LABEL = re.compile(r"\[(\d+\.\d+)\]")


def linked(K, s):
    """[7.2] in a sentence: [{text}, {scene, n}]"""
    key, out, at = A.labels(K)[1], [], 0
    for m in _LABEL.finditer(str(s)):
        if m.start() > at:
            out.append({"text": s[at:m.start()]})
        if m[1] in key:
            out.append({"scene": key[m[1]], "n": int(m[1].split(".")[0])})
        at = m.end()
    if at < len(s):
        out.append({"text": s[at:]})
    return out


def places(K, word):
    """Every place a word of the text is in: [{scene, n, before, word, after, find}]"""
    r = rx(r"(?<![\p{L}\p{N}])" + r"[\s\u00a0’']+".join(re.escape(w) for w in word.split(" ")) + r"(?![\p{L}\p{N}])", "i")
    out = []
    for s in M.scenes(K.read()):
        if s.note is None:
            continue
        p, f = md.plain(rx(r"\s+").sub(" ", md.bare(s.note.text))), M.find(K.B, s.key)
        for m in r.finditer(p):
            if len(out) >= 300:
                return out
            a, b = max(0, m.start() - 46), m.end()
            out.append({"scene": s.key, "n": f.number, "before": ("…" if a else "") + p[a:m.start()], "word": m[0], "after": p[b:b + 60] + "…", "find": trim(p[max(0, m.start() - 14):b + 14])})
    return out


__all__ = ["Talk", "about_readers", "card_read", "comments", "correct", "draft", "from_text", "holds", "passage", "remarks", "replace", "settle", "stuck", "what_if"]
