"""Ornis in the Book mode: what is sent, word for word as on the web (book_prompts.py is written from it), and how it is read back. Ornis reads, searches and asks; it never
writes in the text by itself. Everything sent begins with what does not change (the instructions, then the book as it was when the work began) and ends with what is asked:
the model reads that beginning again for almost nothing. What it quotes is looked for in the text, and dropped when it is not there. Compared with js/livre-ai.js and
js/livre-ornis.js on the same books by os/tests/notes/booktwin.py. ⚠️ Neither a question, nor an answer, nor a text is ever written to a log.
"""
import json
import math
import re
import unicodedata
from functools import lru_cache

from notes_core import book_checks as Q, book_md as md, book_model as M, book_text as T, book_time as Z
from notes_core.book_js import head, order, rounded, rx, show, size, squash, trim
from notes_core.book_prompts import PROMPTS
from notes_core.book_time import t
from qtext import units, whole

SYSTEM = PROMPTS["SYSTEM"]
LANGS = {"fr": "French", "en": "English", "de": "German", "es": "Spanish", "it": "Italian", "nl": "Dutch", "pt": "Portuguese"}
PASSES = ("str", "coh", "voi", "ryt", "sty", "typ")
CLOSE = ("voi", "ryt", "sty", "typ")
ROLES = ("off", "read", "write")
READS, WRITES = ("reader", "showit", "check", "word", "ask5"), ("shorter", "other", "next")


def lang(code=None):
    """The language of the person, for what is said to them; the one of the book, for what is quoted or proposed"""
    return LANGS.get(str(code or ("fr", "en", "de")[Z.LANG])[:2], "French")


def fill(which, /, **values):
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), PROMPTS[which])


def one(s):
    return "" if s is None else squash(show(s))


def tail(s, n):
    """.slice(-n)"""
    u = units(s)
    return s if len(u) <= n else whole(u[-n:])


def fold(s):
    """C.fold"""
    return re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", str(s or ""))).lower()


def role(K):
    r = K.data().get("ornis")
    return r if r in ROLES else "read"


def part(K):
    """What Ornis had to do with the book, in numbers only, kept in its index: readings, questions, words of its own put in the text (publishers ask for it)"""
    out = {"read": 0, "ask": 0, "words": 0}
    for s in M.as_list(K.data().get("ai")):
        m = re.match(r"(read|ask|words) ([0-9]+)\Z", show(s))
        if m:
            out[m[1]] = int(m[2])
    return out


def part_said(o):
    return [f"{k} {v}" for k, v in o.items() if v]


# ---- the book, as it is told to the model ---------------------------------------------------------------------------------------------------------------
def labels(K):
    """({key: « 7.2 »}, and back)"""
    of, key = {}, {}
    for i, c in enumerate(M.chapters(K.read())):
        for j, s in enumerate(c.scenes):
            name = f"{i + 1}.{j + 1}"
            of[s.key] = name
            key[name] = s.key
    return of, key


def label(x):
    """What the model wrote for a scene, without its brackets"""
    return re.sub(r"[\[\]]", "", show(x or ""))


_KEYED = re.compile(r"(k[0-9a-f]{10})\s+([\s\S]*)\Z")
_TIED = re.compile(r"(k[0-9a-f]{10})\s*([\s\S]*)\Z")


def _by_key(xs):
    """In an order that does not move when a card is renamed"""
    return sorted(xs, key=lambda x: order(show(x.data.get("key"))))


def book(K, sums=None):
    """The plan and the cards. Written once at the beginning of a work, and sent as it is until its end"""
    d, B, (of, _key), out = K.data(), K.read(), labels(K), []

    def name(r):
        return one(K.name_of(r))

    def bits(items):
        return "; ".join(x for x in items if x)

    def facts(x):
        said = []
        for s in M.as_list(x.data.get("facts"))[:24]:
            m = _KEYED.match(show(s))
            said.append(one(m[2]) + (f" [{of[m[1]]}]" if m[1] in of else "") if m else one(s))
        return " | ".join(said)

    def card(x, items):
        free = head(one(x.text), 500)
        out.append("- " + bits([one(x.title), *items, "notes of the author: " + free if free else ""]))

    def said(before, v):
        return before + one(v) if v else ""
    out += ["# THE BOOK", "Title: " + (one(B.title) or "none yet"), "Kind: " + (one(d.get("kind")) or "not said") + ". Written in " + lang(d.get("language")) + "."]
    if one(B.intro):
        out.append("The author about it: " + head(one(B.intro), 1500))
    people = _by_key(K.cards("person"))
    if people:
        out += ["", "## Characters"]
        for x in people:
            c = x.data
            ties = []
            for s in M.as_list(c.get("links")):
                m = _TIED.match(show(s))
                if m and K.card(m[1]):
                    ties.append(name(m[1]) + ": " + one(m[2]))
            card(x, [said("also called ", c.get("aliases")), one(c.get("role")), "born " + show(c["born"]) if c.get("born") else "", "died " + show(c["died"]) if c.get("died") else "",
                     said("wants: ", c.get("want")), said("fears: ", c.get("fear")), said("voice: ", c.get("voice")), said("hides: ", c.get("hidden")), "facts: " + facts(x) if facts(x) else "", ", ".join(ties)])
    places = _by_key(K.cards("place"))
    if places:
        out += ["", "## Places"]
        for x in places:
            c = x.data
            card(x, [one(c.get("role")), one(c.get("looks")), said("sounds: ", c.get("sounds")), "facts: " + facts(x) if facts(x) else ""])
    threads = _by_key(K.cards("thread"))
    if threads:
        out += ["", "## Threads"]
        for x in threads:
            c = x.data
            card(x, [one(c.get("role")), said("at stake: ", c.get("stake")), said("ends: ", c.get("end"))])
    secrets = _by_key(K.cards("secret"))
    if secrets:
        out += ["", "## Secrets, and who learns them when"]
        for x in secrets:
            known = []
            for s in M.as_list(x.data.get("known")):
                p = [*show(s).split(" "), ""]
                known.append(("the reader" if p[0] == "reader" else name(p[0]) or "?") + ": " + ("from the start" if p[1] == "start" else f"[{of[p[1]]}]" if p[1] in of else "?"))
            card(x, [", ".join(known)])
    out += ["", "## Plan"]
    k = 0
    for p in B.parts:
        if p.title:
            out.append("### " + one(p.title))
        for c in p.chapters:
            k += 1
            out.append(f"Chapter {k}" + (": " + one(c.title) if c.title else ""))
            for j, s in enumerate(c.scenes):
                n = s.note
                x = n.data if n is not None else {}
                told = one(x.get("summary")) or (sums or {}).get(s.key, "")
                words = n.count[0] if n is not None else 0
                out.append(f"[{k}.{j + 1}] " + bits([one(s.title) or (one(n.title) if n is not None else ""), "seen by " + name(x["pov"]) if x.get("pov") else "", said("when: ", x.get("date")),
                                                     "where: " + name(x["place"]) if x.get("place") else "", "present: " + ", ".join(name(r) for r in M.as_list(x.get("who"))) if M.as_list(x.get("who")) else "",
                                                     f"{words} words" if words else "not written yet", f"tension {show(x['tension'])}/10" if x.get("tension") is not None else "", "summary: " + told if told else ""]))
    return "\n".join(out)


def text(n):
    """The text of a scene as it is read: without the marks of comments, its paragraphs apart"""
    return trim(re.sub(r"\n{3,}", "\n\n", md.bare(n.text)))


def pack(K, keys=None, room=22000):
    """The scenes put together in readings of a good size, whole: [{keys, text, from, to, sig}]; a very long scene is read in parts"""
    of, out, cur = labels(K)[0], [], None

    def flush():
        nonlocal cur
        if cur:
            cur["sig"] = hashed(cur["text"])
            out.append(cur)
            cur = None
    for s in M.scenes(K.read()):
        if s.note is None or keys is not None and s.key not in keys:
            continue
        x = text(s.note)
        if not x:
            continue
        parts, title = _cut(x, room * 1.35), _title(s)
        for i, p in enumerate(parts):
            chunk = f"[{of[s.key]}] {title}" + (f" (part {i + 1} of {len(parts)})" if len(parts) > 1 else "") + "\n\n" + p
            if cur and (cur["size"] + size(chunk) > room or len(parts) > 1):
                flush()
            if not cur:
                cur = {"keys": [], "text": "", "from": s.key, "size": 0}
            cur["keys"].append(s.key)
            cur["to"] = s.key
            cur["text"] += ("\n\n\n" if cur["text"] else "") + chunk
            cur["size"] = size(cur["text"])
            if len(parts) > 1:
                flush()
    flush()
    return out


def _title(s):
    from notes_core.book import title_of  # noqa: PLC0415 - book.py is the one that needs the rest
    return title_of(s)


def _cut(x, most):
    if size(x) <= most:
        return [x]
    n = math.ceil(size(x) / most)
    room, out = size(x) / n * 1.02, [""]
    for p in x.split("\n\n"):
        last = out[-1]
        if last and size(last) + size(p) > room and len(out) < n + 1:
            out.append(p)
        else:
            out[-1] = last + "\n\n" + p if last else p
    return out


def _base36(n):
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
    return out or "0"


@lru_cache(maxsize=4000)
def hashed(s):
    a, b = 5381, 52711
    for c in reversed(memoryview(s.encode("utf-16-le", "surrogatepass")).cast("H")):
        a = (a * 33 ^ c) & 0xFFFFFFFF
        b = (b * 31 ^ c) & 0xFFFFFFFF
    return _base36(a) + _base36(b)


_BULLET, _OPEN, _CLOSED = rx(r"^[-*]\s+"), rx(r"^\[\s*(?=\{)"), rx(r",$|\}\s*\]$")


def lines(s):
    """One JSON object per line, whatever is around; a line that is not one is skipped (the last may be cut)"""
    out, s = [], str(s or "")
    for x in s.split("\n"):
        x = _CLOSED.sub(lambda m: "}" if m[0][0] == "}" else "", _OPEN.sub("", _BULLET.sub("", trim(x), count=1), count=1), count=1)
        if not x.startswith("{"):
            continue
        try:
            v = json.loads(x)
        except ValueError:
            continue
        if isinstance(v, dict):
            out.append(v)
    if not out:
        a, b = s.find("["), s.rfind("]")
        if a >= 0 and b > a:
            try:
                out = [x for x in json.loads(s[a:b + 1]) if isinstance(x, dict)]
            except ValueError:
                out = []
    return out


def number(v):
    """+v || 0"""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v if v == v else 0
    try:
        return float(trim(v)) if isinstance(v, str) and trim(v) else 0
    except ValueError:
        return 0


def ten(v):
    return max(0, min(10, rounded(number(v))))


# ---- what was found: a note of the book, a line for each thing ------------------------------------------------------------------------------------------
_MARK = re.compile(r"<!--\s*(\{[\s\S]*?\})\s*-->")
_SPECIAL = re.compile(r"([\\*_`\[\]~<>#])")


def _safe(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("-", "\\u002d").replace("<", "\\u003c").replace(">", "\\u003e")


def _esc(s):
    return _SPECIAL.sub(r"\\\1", one(s))


@lru_cache(maxsize=64)
def _found(body):
    out = []
    for p in re.split(r"\n{2,}", body):
        m = _MARK.search(p)
        if not m:
            continue
        try:
            o = json.loads(m[1])
        except ValueError:
            continue
        if not o.get("i") or not o.get("k") or o.get("p") not in PASSES:
            continue
        out.append({"id": show(o["i"]), "pass": o["p"], "key": show(o["k"]), "title": one(o.get("t")), "say": one(o.get("d")), "quote": one(o.get("q")), "fix": one(o.get("f")), "key2": o.get("k2") or "",
                    "quote2": one(o.get("q2")), "state": "done" if re.match(r"- \[x\]", trim(p), re.I) else "kept" if o.get("s") == "kept" else ""})
    return out


def read_found(body):
    return [dict(x) for x in _found(str(body or ""))]


def write_found(found):
    out = []
    for x in found:
        o = {"i": x["id"], "k": x["key"], "p": x["pass"], "t": x["title"]}
        for k, f in (("d", "say"), ("q", "quote"), ("f", "fix"), ("k2", "key2"), ("q2", "quote2")):
            if x.get(f):
                o[k] = x[f]
        if x.get("state") == "kept":
            o["s"] = "kept"
        out.append(f"- [{'x' if x.get('state') == 'done' else ' '}] " + _esc(x["title"]) + (". " + _esc(x["say"]) if x.get("say") else "")
                   + (" (« " + _esc(head(x["quote"], 80)) + " »)" if x.get("quote") else "") + " <!-- " + _safe(o) + " -->")
    return "\n\n".join(out) + "\n"


def note(K):
    return next(iter(K.notes("review")), None)


def found(K):
    n = note(K)
    return read_found(M.read(n.content)[1]) if n is not None else []


_WORD = rx(r"[\p{L}\p{N}]+")


def _bits(s):
    return len(_WORD.findall(s))


def sift(K, keys, objs, passes):
    """What the model said, kept only when it holds: the words are in one of the scenes it read, the correction changes something"""
    texts, seen, out = [], set(), []
    for k in keys:
        f = M.find(K.read(), k)
        if f and f.scene.note is not None:
            texts.append((k, f.scene.note.text))
    data = {"dialogue": True, **K.data()}
    for x in objs:
        p, q, f = show(x.get("p") or "")[:3], one(x.get("q")), one(x.get("f"))
        if p not in passes or not q or not one(x.get("t")) and not f:
            continue
        s = next(((k, s) for k, s in texts if Q.locate(s, q)), None)
        if s is None or Q.locate(s[1], q).near:
            continue
        if f:
            f = trim(T.clean(f, data))
            if Q.flat(f) == Q.flat(q) and _bits(f) == _bits(q):
                f = ""
                if p == "typ":
                    continue
            if size(f) > size(q) * 3 + 60:
                f = ""
        elif p == "typ" and not one(x.get("d")):
            continue
        id_ = Q.name_of(p, q)
        if id_ in seen:
            continue
        seen.add(id_)
        out.append({"id": id_, "pass": p, "key": s[0], "title": head(one(x.get("t")), 140) or t("rvMistake"), "say": head(one(x.get("d")), 420), "quote": head(q, 600), "fix": f, "key2": "", "quote2": "", "state": ""})
    return out


def changed(K):
    """Scenes written or changed since they were last read by Ornis: their keys; None when it never read the book"""
    n = note(K)
    if n is None:
        return None
    had = dict((show(s) + " ").split(" ")[:2] for s in M.as_list(n.data.get("seen")))
    return [s.key for s in M.scenes(K.read()) if s.note is not None and s.note.count[0] and had.get(s.key) != hashed(s.note.text)]


# ---- a question: the passages that speak of it are looked for on the device ---------------------------------------------------------------------------------------
_APART = rx(r"[^\p{L}\p{N}]+")


@lru_cache(maxsize=4000)
def _paragraphs(content_text):
    """[(as it is compared, as it is shown)] of a scene"""
    out = []
    for p in re.split(r"\n\n+", content_text):
        out.append((" " + _APART.sub(" ", fold(p)) + " ", md.plain(p.replace("\n", " "))))
    return out


def passages(K, terms, most, only=None):
    """The paragraphs that share most words with these: [{key, l, text, near}], in the order of the book"""
    words = [w for w in (trim(re.sub("[’']", " ", fold(show(w)))) for w in terms) if size(w) > 1]
    if not words:
        return []
    of, out, length = labels(K)[0], [], 0
    for i, s in enumerate(M.scenes(K.read())):
        if s.note is None or only is not None and s.key not in only:
            continue
        ps = _paragraphs(text(s.note))
        for j, (f, p) in enumerate(ps):
            n = 0
            for r, w in enumerate(words):
                if " " + (whole(units(w)[:-2]) if size(w) > 6 else w) in f:
                    n += (3 if r < 3 else 2) + (2 if w.find(" ") > 0 else 0)
            if n:
                out.append({"key": s.key, "l": of[s.key], "text": p, "near": tail(ps[j - 1][1], 160) if j else "", "n": n, "i": i * 10000 + j})
    kept = []
    for x in sorted(out, key=lambda x: (-x["n"], x["i"])):
        if length > most:
            break
        x["text"] = head(x["text"], 1400)
        length += size(x["text"]) + size(x["near"]) + 20
        kept.append(x)
    return sorted(kept, key=lambda x: x["i"])


def shown(ps):
    return "\n\n".join(f"[{p['l']}] " + (f"(…{p['near']}) " if p["near"] else "") + p["text"] for p in ps)


# ---- what is asked -----------------------------------------------------------------------------------------------------------------------------------------
def said(content):
    return {"role": "user", "content": content}


def answered(content):
    return {"role": "assistant", "content": content}


def reading(book_, text_, task):
    """A reading of the text, or of the notes taken on it"""
    return [said(book_ + ("\n\n# THE TEXT\n\n" + text_ if text_ else "") + "\n\n---\n\n" + task)]


def role_said(K):
    return PROMPTS["TEXT"].replace("{book}", lang(K.data().get("language"))) if role(K) == "write" else PROMPTS["NOTEXT"]


def asked(K, question, here):
    of = labels(K)[0].get(here or "")
    return question + (fill("here", here=of) if of else "")


def looks(K, answer):
    """What the model wants to read before it answers: (scenes read whole, passages)"""
    o = next(iter(lines(answer)), {})
    key = labels(K)[1]
    full = [key[x] for x in (label(s) for s in M.as_list(o.get("scenes"))) if x in key][:3]
    return full, passages(K, [show(w) for w in M.as_list(o.get("words"))][:12], 8000 if full else 15000)


def sign(plan):
    """What tells that a conversation already has this plan (the words written since do not matter)"""
    return "(plan " + hashed(re.sub(r"; [0-9]+ words", "", plan)) + ")"


def label_of(K):
    """The name of the book as it is joined to a question"""
    return head(re.sub(r"[\]\n]", " ", K.n.title or t("untitled")), 120)


def terms(plan, q, talk):
    """What to look for in the text, for a question"""
    return [said(plan + PROMPTS["questions"]), answered("Understood."), said((PROMPTS["talk"].replace("{talk}", talk) if talk else "") + PROMPTS["TERMS"] + q)]


def joined(K, plan, has, done, at, passage, full, ps):
    """What goes with a question on the book: its plan (once), what was just done, the passage or the scene one is at, what was found"""
    of, scenes = labels(K)[0], []
    for k in full:
        f = M.find(K.read(), k)
        s = text(f.scene.note) if f and f.scene.note is not None else ""
        if s:
            scenes.append(fill("whole", scene=of[k]) + head(s, 24000))
    where, near = of.get(at or ""), shown(ps)
    out = [fill("open", sign=sign(plan), lang=lang(), role=role_said(K)), "" if has else plan + "\n\n"]
    if done:
        lead, one_ = PROMPTS["done"].split("\n", 1)
        out.append(lead + "\n" + "\n\n".join(one_.strip().replace("{asked}", a).replace("{shown}", head(one(b), 1800)) for a, b in done) + "\n\n")
    if passage:
        out.append(fill("about" if where else "aboutBare", scene=where, passage=head(md.plain(passage), 12000)))
    elif where:
        out.append(fill("at", here=where))
    out.append(fill("foundBoth" if scenes and ps else "foundWhole" if scenes else "found" if ps else "foundNone", full="\n\n".join(scenes), near=near))
    return "".join(out)


def portrait(K, x, until):
    """A character one can talk to: their card, and what they have lived up to that scene; they do not know the rest of the book"""
    from notes_core.book import facts  # noqa: PLC0415
    d, every, of, k = x.data, M.scenes(K.read()), labels(K)[0], x.data.get("key")
    end = next((i for i, s in enumerate(every) if s.key == until), -1) if until else len(every) - 1
    lived, length = [], 0
    for s in reversed(every[:end + 1]):
        if s.note is None or not Q.is_in(s.note, k):
            continue
        tx = text(s.note)
        if not tx or length > 60000:
            continue
        tx = tail(tx, 20000)
        length += size(tx)
        lived.append(f"[{of[s.key]}] {_title(s)}\n\n{tx}")
    lived.reverse()
    knows = []
    for s in K.cards("secret"):
        for r in M.as_list(s.data.get("known")):
            p = [*show(r).split(" "), ""]
            at = next((i for i, y in enumerate(every) if y.key == p[1]), -1)
            if p[0] == k and (p[1] == "start" or 0 <= at <= end):
                knows.append(s.title or t("untitled"))
                break
    others = []
    for y in K.cards("person"):
        if y.key == x.key:
            continue
        ky = y.data.get("key")
        ties = [show(s) for s in M.as_list(d.get("links"))] + [ky + show(s)[len(k):] if show(s).startswith(k) else "" for s in M.as_list(y.data.get("links"))]
        tie = ", ".join(one(s[len(ky):]) for s in ties if s.startswith(ky))
        others.append("- " + (y.title or t("untitled")) + (": " + tie if tie else ": " + one(y.data["role"]) if y.data.get("role") else ""))
    values = {"{name}": x.title or t("untitled"), "text": x.text, "knows": "; ".join(knows)}

    def field(m):
        v = values.get(m[2], d.get(m[2]))
        return f"{m[1]}: {one(v)}\n" if v else ""
    out = re.sub(r"\{f:([^:]*):(\{name\}|\w+)\}", field, PROMPTS["portrait"].replace("- {fact}\n", "{facts}"))
    fields = {"facts": "".join(f"- {words}\n" for _k, words, _raw in facts(x)), "others": "\n".join(others), "lived": "\n\n\n".join(lived) or PROMPTS["livedNone"], "name": x.title or t("untitled"),
              "book": lang(K.data().get("language"))}
    # what is put there is not read again
    return re.sub(r"\{(facts|others|lived|name|book)\}", lambda m: fields[m[1]], out)


_LONG, _CAPITAL = rx(r"[\p{L}]{5,}"), rx(r"^\p{Lu}")


def on_passage(K, book_, k, words, what, free=""):
    """What to make of a passage: (messages, signs of the answer, does it propose texts)"""
    of, f = labels(K)[0], M.find(K.read(), k)
    tx = text(f.scene.note) if f and f.scene.note is not None else ""
    p, offers = Q.locate(tx, words), what in ("correct", "free", *WRITES)
    around = words
    if p:
        u = units(tx)
        around = whole(u[max(0, p.from_ - 2500):p.from_] + "⟦" + u[p.from_:p.to] + "⟧" + u[p.to:p.to + 1200])
    task = (PROMPTS["free"].replace("{free}", free) if free else PROMPTS["do:" + what]).replace("{lang}", lang()).replace("{book}", lang(K.data().get("language")))
    near = []
    if what in ("check", "word"):
        ws = list(dict.fromkeys(_LONG.findall(md.plain(words))))
        ws.sort(key=lambda w: (not _CAPITAL.match(w), -size(w)))
        near = passages(K, ws[:10], 12000, {s.key for s in M.scenes(K.B) if s.key != k})
    content = fill("passageNear" if near else "passage", near=shown(near), scene=of.get(k, "?"), around=around, task=task)
    return [said(book_ + "\n\n---\n\n" + content)], min(8000, 800 + size(words) * 2) if offers else 1500, offers


def proposed(answer, words):
    """The texts it proposes for a passage: [{f, d}]"""
    out = [{"f": trim(re.sub("[⟦⟧]", "", show(x["f"]))), "d": one(x.get("d"))} for x in lines(answer) if x.get("f")]
    return [x for x in out if x["f"] and x["f"] != words]


def stuck(K, n):
    """A scene that does not move"""
    k, every, of = n.data.get("key"), M.scenes(K.read()), labels(K)[0]
    i = next((i for i, s in enumerate(every) if s.key == k), -1)
    before = tail(text(every[i - 1].note), 2500) if i > 0 and every[i - 1].note is not None else ""
    return [said(book(K) + "\n\n---\n\n" + fill("stuckAfter" if before else "stuck", before=before, scene=of.get(k, "?"), text=tail(text(n), 9000) or PROMPTS["stuckNone"], lang=lang()))]


def what_if(K, wonder):
    return [said(book(K) + fill("whatif", wonder=wonder, lang=lang()))]


def about_card(K, x, ps):
    """What the text says of a character or of a place, that a later scene could contradict"""
    return [said(book(K) + fill("card:" + x.kind, name=x.title or t("untitled"), near=shown(ps), book=lang(K.data().get("language"))))]


def about_readers(K, told):
    return [said(book(K) + fill("readers", said=head(told, 120000), lang=lang()))]


def around_book(K, which):
    """The synopsis, the back cover, the letter: a first draft"""
    return [said(book(K) + "\n\n---\n\n" + fill("around:" + which, book=lang(T.lang(K.data()))))]


__all__ = ["CLOSE", "PASSES", "ROLES", "SYSTEM", "book", "changed", "found", "hashed", "labels", "lines", "pack", "passages", "read_found", "sift", "write_found"]
