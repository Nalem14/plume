"""Word, back: the file is read with its tracked changes and its remarks, or simply as it was rewritten; every change is found again in its scene and shown alone, to be taken or
left. A scene that was written in meanwhile keeps what was written: only the words of the change are touched (js/livre-docx.js). Compared with it by os/tests/notes/booktwin.py."""
import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from functools import lru_cache
from xml.etree import ElementTree

from notes_core import book_checks as Q, book_md as md
from notes_core.book_ai import fold
from notes_core.book_docx import OWN
from notes_core.book_js import rx, size, trim
from qtext import units, whole


class Broken(Exception):
    """Not a file this can read"""


# ---- the file ------------------------------------------------------------------------------------------------------------------------------------------------------
def _xml(data):
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data:
        raise Broken
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError:
        raise Broken from None


def _name(el):
    return el.tag.rpartition("}")[2] if isinstance(el.tag, str) else ""


def _at(el, name):
    if el is None:
        return None
    return next((v for k, v in el.attrib.items() if k.rpartition("}")[2] == name), None)


def _kids(el, name=""):
    return [c for c in el if not name or _name(c) == name] if el is not None else []


def _kid(el, name):
    return next(iter(_kids(el, name)), None)


def _all(el, name):
    return [c for c in el.iter() if _name(c) == name and c is not el] if el is not None else []


def _text(el):
    return "".join(el.itertext())


def _on(rp, name):
    x = _kid(rp, name)
    return None if x is None else _at(x, "val") not in ("0", "false", "off", "none")


class Para:
    """t: its text, i: where the italics are, notes: the numbers called in it, key: the scene it is marked for, chap: the chapter it is the title of"""
    def __init__(self, t="", i=None, notes=None, key="", chap="", head=False):
        self.t, self.i, self.notes, self.key, self.chap, self.head = t, i if i is not None else [], notes if notes is not None else [], key, chap, head

    def put(self, s, slanted):
        if not s:
            return
        if slanted:
            if self.i and self.i[-1][1] == len(self.t):
                self.i[-1][1] += len(s)
            else:
                self.i.append([len(self.t), len(self.t) + len(s)])
        self.t += s


class Document:
    def __init__(self):
        self.now, self.was, self.tracked, self.base, self.id, self.remarks, self.notes = [], [], 0, None, "", [], {}

    def kept(self):
        """What a review needs to go on another day, as JSON"""
        return {"now": [{"t": p.t, "i": p.i, "key": p.key, "chap": p.chap, "head": p.head, "notes": p.notes} for p in self.now], "remarks": [{k: r[k] for k in ("author", "at", "text", "quote", "para", "key")} for r in self.remarks], "notes": self.notes}

    @classmethod
    def again(cls, o):
        doc = cls()
        doc.now, doc.remarks, doc.notes = [Para(p["t"], p["i"], p["notes"], p["key"], p["chap"], p["head"]) for p in o["now"]], o["remarks"], o["notes"]
        return doc


_MARK, _SCENE = re.compile(r"(?:[*#~•·⁂◊❦❧§✦★☙=_]{1,12}|[-–—]{3,}|[oO°]{3})\Z"), re.compile(r"(scene|chapter)_(k[0-9a-f]{10})\Z")
_HEADS = re.compile(r"(heading|titre|überschrift|título|titolo) [12]\Z|(title|titre|titel|subtitle|sous-titre|untertitel|author|contact|count)\Z")
LIMIT = 200 * 1024 * 1024


def read(data):
    """The bytes of a .docx → Document"""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = {re.sub(r"^\.?/", "", n): n for n in z.namelist()}
        if "word/document.xml" not in names or sum(i.file_size for i in z.infolist()) > LIMIT:
            raise Broken

        def part(name):
            return _xml(z.read(names[name])) if name in names else None
        R, styles, said = Document(), {}, {}
        for name in names:
            if re.match(r"customXml/item[0-9]+\.xml\Z", name) and R.base is None:
                try:
                    d = part(name)
                    if d.tag == "{" + OWN + "}livre":
                        R.base = json.loads(_text(d))
                        R.id = R.base.get("id") or ""
                except (Broken, ValueError, AttributeError):          # somebody else's part
                    R.base = None
        document, sheet, foot, comments, custom = (part(n) for n in ("word/document.xml", "word/styles.xml", "word/footnotes.xml", "word/comments.xml", "docProps/custom.xml"))
    except (zipfile.BadZipFile, KeyError, RuntimeError, OSError, NotImplementedError):
        raise Broken from None
    for p in _all(custom, "property"):
        if _at(p, "name") == "OrneosLivre":
            R.id = trim(_text(p))
    for s in _all(sheet, "style"):
        styles[_at(s, "styleId")] = {"name": (_at(_kid(s, "name"), "val") or "").lower(), "on": _at(_kid(s, "basedOn"), "val"), "i": _on(_kid(s, "rPr"), "i"), "lvl": _at(_kid(_kid(s, "pPr"), "outlineLvl"), "val")}
    for c in _all(comments, "comment"):
        said[_at(c, "id")] = {"author": _at(c, "author") or "", "at": _at(c, "date") or "", "text": trim("\n".join("".join(_text(x) for x in _all(p, "t")) for p in _kids(c, "p")))}
    _Reader(R, styles, said).body(next(iter(_all(document, "body")), None), foot)
    return R


class _Reader:
    """b: the paragraph as it is now, a: as it was (without what was added, with what was taken off)"""
    def __init__(self, R, styles, said):
        self.R, self.styles, self.said, self.a, self.b, self.cur, self.open, self.live = R, styles, said, Para(), Para(), "", {}, []

    def _up(self, id_, k):
        n = 0
        while id_ and id_ in self.styles and n < 12:
            n += 1
            if self.styles[id_][k] is not None:
                return self.styles[id_][k]
            id_ = self.styles[id_]["on"]
        return None

    def _put(self, s, slanted, how, into):
        """how: 0 there before and after, 1 added, -1 taken off"""
        a, b = into or (self.a, self.b)
        if how >= 0:
            b.put(s, slanted)
            if not into:
                for k in self.live:
                    self.open[k]["quote"] += s
        if how <= 0:
            a.put(s, slanted)

    def _close(self, id_):
        if id_ in self.live:
            self.live.remove(id_)
        c = self.open.get(id_)
        if c is None and id_ in self.said:
            c = self.open[id_] = {"quote": "", "para": len(self.R.now), "key": self.cur, **self.said[id_]}
        if c is not None and not c.get("done"):
            c["done"] = True
            self.R.remarks.append(c)

    def _runs(self, p, base, into=None):
        field, shown = 0, True

        def run(c, how):
            nonlocal field, shown
            f = _kid(c, "fldChar")
            if f is not None:
                kind = _at(f, "fldCharType")
                field, shown = (field + 1, False) if kind == "begin" else (field, True) if kind == "separate" else (max(0, field - 1), True)
                return
            if not shown:
                return
            rp = _kid(c, "rPr")
            slanted, change = _on(rp, "i"), _kid(rp, "rPrChange")
            if slanted is None:
                slanted = self._up(_at(_kid(rp, "rStyle"), "val"), "i")
            slanted = bool(base if slanted is None else slanted)
            old = bool(_on(_kid(change, "rPr"), "i")) if change is not None else slanted
            if _on(rp, "vanish"):
                return
            if change is not None and old != slanted:
                self.R.tracked += 1
            for x in c:
                k = _name(x)
                s = (_text(x).replace("\n", " ") if k in ("t", "delText") else " " if k in ("tab", "ptab") else "\u2011" if k == "noBreakHyphen" else "\n" if k == "cr" or k == "br" and _at(x, "type") not in ("page", "column") else "")
                if s:
                    if old == slanted:
                        self._put(s, slanted, how, into)
                    else:
                        if how >= 0:
                            self._put(s, slanted, 1, into)
                        if how <= 0:
                            self._put(s, old, -1, into)
                elif k == "footnoteReference" and not into:
                    if how >= 0:
                        self.b.notes.append(_at(x, "id"))
                    if how <= 0:
                        self.a.notes.append(_at(x, "id"))
                elif k == "commentReference" and not into:
                    self._close(_at(x, "id"))

        def walk(el, how):
            for c in el:
                n = _name(c)
                if n == "bookmarkStart":
                    m = _SCENE.match(_at(c, "name") or "")
                    if m and not into:
                        if m[1] == "scene":
                            self.cur = self.a.key = self.b.key = m[2]
                        else:
                            self.a.chap = self.b.chap = m[2]
                elif n == "commentRangeStart" and not into:
                    id_ = _at(c, "id")
                    if id_ in self.said:
                        self.open[id_] = {"quote": "", "para": len(self.R.now), "key": self.cur, **self.said[id_]}
                        self.live.append(id_)
                elif n == "commentRangeEnd":
                    self._close(_at(c, "id"))
                elif n in ("ins", "moveTo", "del", "moveFrom"):
                    self.R.tracked += 1
                    walk(c, 1 if n in ("ins", "moveTo") else -1)
                elif n in ("hyperlink", "smartTag", "fldSimple", "sdt", "sdtContent", "customXml", "dir", "bdo"):
                    walk(c, how)
                elif n == "r":
                    run(c, how)
        walk(p, 0)

    def _para(self, p):
        pp = _kid(p, "pPr")
        id_, level = _at(_kid(pp, "pStyle"), "val"), _at(_kid(pp, "outlineLvl"), "val")
        name = self.styles[id_]["name"] if id_ in self.styles else ""
        if level is None:
            level = self._up(id_, "lvl")
        head = level is not None and level.isdigit() and int(level) < 2 or bool(_HEADS.match(name))
        if head:
            self.cur = ""
        self._runs(p, bool(self._up(id_, "i")))
        a, b, rp = self.a, self.b, _kid(pp, "rPr")
        a.head = b.head = head
        added = _kid(rp, "ins") is not None or _kid(rp, "moveTo") is not None
        gone = _kid(rp, "del") is not None or _kid(rp, "moveFrom") is not None
        b.key, a.key = b.key or self.cur, a.key or self.cur
        if gone:
            self.R.tracked += 1
        else:
            self.R.now.append(b)
            self.b = Para()
        if added:
            self.R.tracked += 1
        else:
            self.R.was.append(a)
            self.a = Para()

    def body(self, el, foot):
        def walk(el):
            for c in el if el is not None else []:
                n = _name(c)
                if n == "p":
                    self._para(c)
                elif n == "sdt":
                    walk(_kid(c, "sdtContent"))
                elif n in ("tbl", "tr", "tc", "ins", "moveTo", "customXml"):
                    walk(c)
        walk(el)
        if self.b.t:
            self.R.now.append(self.b)
        if self.a.t:
            self.R.was.append(self.a)
        for n in _all(foot, "footnote"):
            if _at(n, "type") not in (None, "", "normal"):
                continue
            into = (Para(), Para())
            for i, p in enumerate(_kids(n, "p")):
                if i:
                    self._put(" ", False, 0, into)
                self._runs(p, False, into)
            self.R.notes[_at(n, "id")] = trim(into[1].t)


# ---- which paragraph is which ----------------------------------------------------------------------------------------------------------------------------------------------
_WORDS, _LETTER = rx(r"[\p{L}\p{N}]+"), rx(r"[\p{L}\p{N}]")


@lru_cache(maxsize=20000)
def _words(s):
    return _WORDS.findall(s.lower())


@lru_cache(maxsize=60000)
def alike(a, b):
    if a == b:
        return 1
    x, y = _words(a), _words(b)
    if not x or not y:
        return 1 if Q.flat(a) == Q.flat(b) else 0
    n, k = {}, 0
    for w in x:
        n[w] = n.get(w, 0) + 1
    for w in y:
        if n.get(w):
            n[w] -= 1
            k += 1
    d = 2 * k / (len(x) + len(y))
    if len(x) < 6 and len(y) < 6 and d < .8:
        d = max(d, 1 - far(a.lower(), b.lower()) / max(size(a), size(b)) - .12)
    return d


def far(a, b):
    """Letters to change to go from one to the other"""
    a, b = units(a), units(b)
    if abs(len(a) - len(b)) > 24:
        return max(len(a), len(b))
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        d, p[0] = p[0], i
        for j, y in enumerate(b, 1):
            d, p[j] = p[j], min(p[j] + 1, p[j - 1] + 1, d + (x != y))
    return p[-1]


def align(A, B):
    """Two lists of texts → [[i, i2, j, j2]] in order: 1-1, 1-2, 2-1, and what is on one side only (i == i2 or j == j2)"""
    from notes_core.book_draft import _steady  # noqa: PLC0415
    fa, fb, at, seen, out = [Q.flat(s) for s in A], [Q.flat(s) for s in B], {}, {}, []
    for i, s in enumerate(fa):
        at[s] = -1 if s in at else i
    for s in fb:
        seen[s] = seen.get(s, 0) + 1
    pairs = [(at[s], j) for j, s in enumerate(fb) if size(s) > 7 and seen[s] == 1 and at.get(s, -1) >= 0]
    keep = _steady([p[0] for p in pairs])                    # the longest run of sure pairs that keeps the order

    def gap(i0, i1, j0, j1):
        n, m = i1 - i0, j1 - j0
        if not n and not m:
            return
        if n and m and n * m > 90000:
            h = n // 2
            g = int(m * h / n + .5)
            gap(i0, i0 + h, j0, j0 + g)
            gap(i0 + h, i1, j0 + g, j1)
            return
        if not n or not m:
            out.extend([x, x + 1, j0, j0] for x in range(i0, i1))
            out.extend([i1, i1, x, x + 1] for x in range(j0, j1))
            return
        S, W = [[0.0] * (m + 1) for _ in range(n + 1)], [[0] * (m + 1) for _ in range(n + 1)]
        for a in range(n, -1, -1):
            for b in range(m, -1, -1):
                if a == n and b == m:
                    continue
                best, way = -1, 0
                if a < n:
                    best, way = S[a + 1][b], 1
                if b < m and S[a][b + 1] > best:
                    best, way = S[a][b + 1], 2
                if a < n and b < m:
                    one = alike(A[i0 + a], B[j0 + b])
                    if one > .4 and S[a + 1][b + 1] + one > best:
                        best, way = S[a + 1][b + 1] + one, 3
                    if one > .15:
                        if b + 1 < m and one < .97:
                            v = alike(A[i0 + a], B[j0 + b] + " " + B[j0 + b + 1])
                            if v > one + .08 and v > .6 and S[a + 1][b + 2] + v * 1.05 > best:
                                best, way = S[a + 1][b + 2] + v * 1.05, 4
                        if a + 1 < n and one < .97:
                            v = alike(A[i0 + a] + " " + A[i0 + a + 1], B[j0 + b])
                            if v > one + .08 and v > .6 and S[a + 2][b + 1] + v * 1.05 > best:
                                best, way = S[a + 2][b + 1] + v * 1.05, 5
                S[a][b], W[a][b] = best, way
        a = b = 0
        while a < n or b < m:
            w = W[a][b]
            da, db = {1: (1, 0), 2: (0, 1), 3: (1, 1), 4: (1, 2), 5: (2, 1)}[w]
            out.append([i0 + a, i0 + a + da, j0 + b, j0 + b + db])
            a, b = a + da, b + db
    i = j = 0
    for p in [p for k, p in enumerate(pairs) if k in keep] + [(len(A), len(B))]:
        gap(i, p[0], j, p[1])
        if p[0] < len(A):
            out.append([p[0], p[0] + 1, p[1], p[1] + 1])
        i, j = p[0] + 1, p[1] + 1
    return out


# ---- what changed: each change alone -----------------------------------------------------------------------------------------------------------------------------------------
class Tok:
    """w: a word or a sign, s: the space before it, br: it opens a paragraph, i: in italics"""
    __slots__ = ("w", "s", "br", "i")

    def __init__(self, w, s, br, i):
        self.w, self.s, self.br, self.i = w, s, br, i


def _toks(ps):
    """ps: [(text, italics)]"""
    out = []
    for k, (text, slants) in enumerate(ps):
        at, sp, fresh = 0, "", bool(k)
        for w in md.words(text):
            n = size(w)
            if trim(w) == "":
                sp += w
            else:
                out.append(Tok(w, sp, fresh, any(r[0] <= at and r[1] >= at + n for r in slants)))
                sp, fresh = "", False
            at += n
    return out


def _sign(x):
    return Q.flat(x.w) or x.w


def _kind(a, b):
    wa, wb = [x.w for x in a if _LETTER.search(x.w)], [x.w for x in b if _LETTER.search(x.w)]
    if " ".join(wa) == " ".join(wb):
        return "punct"
    if "".join(wa).lower() == "".join(wb).lower():
        return "spell"
    if wa and wb and len(wa) <= 3 and len(wb) <= 3:
        p, q = " ".join(wa).lower(), " ".join(wb).lower()
        d, most = far(p, q), max(size(p), size(q))
        if d <= 2 and d < most * .6 or d <= 4 and most > 9 and fold(p)[:4] == fold(q)[:4]:
            return "spell"
    return "phrase"


class Group:
    """A paragraph (or two) before and after, with the changes between them"""
    def __init__(self, key, at, a, b, prev):
        self.key, self.at, self.a, self.b, self.prev, self.list = key, at, a, b, prev, []


class Change:
    """kind: spell | punct | phrase | add | cut | split | join | slant | title; a, b: [from, to] in the words of its group; done: 1 taken, -1 left"""
    def __init__(self, id_, key, kind, G=None, a=None, b=None, old="", new="", on=None):
        self.id, self.key, self.kind, self.G, self.a, self.b, self.old, self.new, self.on, self.done = id_, key, kind, G, a, b, old, new, on, 0


class Result:
    def __init__(self, changes, remarks, lost, scenes):
        self.changes, self.remarks, self.lost, self.scenes = changes, remarks, lost, scenes


def compare(base, doc):
    """base: what went (book_docx.base), doc: what read() gave"""
    out, lost = [], []
    text = [p for p in doc.now if trim(p.t) and not p.head and not _MARK.match(rx(r"[\s\u00a0\u202f]+").sub("", p.t))]
    known, marked = {s["key"] for s in base["scenes"]}, {}
    for p in text:
        if p.key:
            marked.setdefault(p.key, []).append(p)
    free = {s["key"] for s in base["scenes"] if s["key"] not in marked}
    stray, of = [p for p in text if not p.key or p.key not in known], {s["key"]: marked[s["key"]] for s in base["scenes"] if s["key"] in marked}
    # a mark that was lost: its paragraphs are looked for among those that have none, or were taken by the scene before
    if free:
        A, owner, ss = [], [], base["scenes"]
        for k, s in enumerate(ss):
            if s["key"] in free or k + 1 < len(ss) and ss[k + 1]["key"] in free:
                for p in s["paras"]:
                    A.append(p["t"])
                    owner.append(s["key"])
                stray += of.pop(s["key"], [])
        here = {id(p) for p in stray}
        stray, cur = [p for p in text if id(p) in here], ""
        for i, i2, j, j2 in align(A, [p.t for p in stray]):
            if i < i2:
                cur = owner[i]
            for n in range(j, j2):
                k = cur or (owner[0] if owner else "")
                if k:
                    of.setdefault(k, []).append(stray[n])

    def push(G, kind, a, b, on=None):
        x = Change(len(out) + 1, G.key, kind, G, a, b, on=on)
        G.list.append(x)
        out.append(x)

    def pair(G):
        i = j = 0
        h, hs, same = None, [], []
        for op, v in md.diff([_sign(x) for x in G.a], [_sign(x) for x in G.b]):
            n = len(v)
            if op == "=":
                same += [(i + k, j + k) for k in range(n)]
                i, j, h = i + n, j + n, None
                continue
            if h is None:
                h = ([i, i], [j, j])
                hs.append(h)
            if op == "-":
                i += n
                h[0][1] = i
            else:
                j += n
                h[1][1] = j

        def kind(x):
            return _kind(G.a[x[0][0]:x[0][1]], G.b[x[1][0]:x[1][1]])
        l = []                                               # two changes parted by one small word are one change of phrase
        for x in hs:
            p = l[-1] if l else None
            if p and x[0][0] - p[0][1] <= 1 and x[1][0] - p[1][1] <= 1 and (x[0][0] == p[0][1] or size(G.a[p[0][1]].w) < 4) and kind(p) == "phrase" == kind(x):
                p[0][1], p[1][1] = x[0][1], x[1][1]
            else:
                l.append(x)
        todo, run = [[x[0][0], kind(x), x[0], x[1], None] for x in l], None
        ends = {x[0][1] for x in l}
        for i, j in same:
            x, y = G.a[i], G.b[j]
            if x.br != y.br:
                todo.append([i, "split" if y.br else "join", [i, i], [j, j], None])
            elif not x.br and bool(x.s) != bool(y.s) and i and i not in ends and _LETTER.search(x.w) and _LETTER.search(G.a[i - 1].w):
                todo.append([i, "spell", [i, i + 1], [j, j + 1], None])
            if x.i != y.i and _LETTER.search(x.w):
                if run and run[2][1] >= i - 1 and run[4] == y.i:
                    run[2][1], run[3][1] = i + 1, j + 1
                else:
                    run = [i, "slant", [i, i + 1], [j, j + 1], y.i]
                    todo.append(run)
        for _at_, k, a, b, on in sorted(todo, key=lambda x: x[0]):
            push(G, k, a, b, on)
    for s in base["scenes"]:
        now, paras = of.get(s["key"]), s["paras"]
        if not now:
            if paras:
                lost.append(s["key"])
            continue
        if s["key"] in free and not any(alike(p.t, q["t"]) > .5 for p in now for q in paras):
            lost.append(s["key"])
            continue
        before = None
        for i, i2, j, j2 in align([p["t"] for p in paras], [p.t for p in now]):
            G = Group(s["key"], i / max(1, len(paras)), _toks([(p["t"], p.get("i") or []) for p in paras[i:i2]]), _toks([(p.t, _js_places(p)) for p in now[j:j2]]), before)
            before = G
            if i == i2:
                push(G, "add", [0, 0], [0, len(G.b)])
            elif j == j2:
                push(G, "cut", [0, len(G.a)], [0, 0])
            else:
                pair(G)
        # the notes, in the order they are called
        called = [doc.notes.get(k) or "" for p in now for k in p.notes]
        if len(called) == len(s.get("notes") or []):
            for t_, c in zip(s.get("notes") or [], called):
                if Q.flat(t_) != Q.flat(c) and alike(t_, c) > .3:
                    pair(Group(s["key"], 1, _toks([(t_, [])]), _toks([(c, [])]), None))
    for c in base.get("chapters") or []:
        p = next((x for x in doc.now if x.chap == c["key"]), None)
        t_ = trim(rx(r"\s+").sub(" ", p.t.split("\n")[-1])) if p else ""
        if t_ and c["title"] and Q.flat(t_) != Q.flat(c["title"]) and size(t_) < 200:
            out.append(Change(len(out) + 1, c["key"], "title", old=c["title"], new=t_))
    remarks = []
    for i, r in enumerate([r for r in doc.remarks if r["text"]]):
        p = doc.now[r["para"]] if r["para"] < len(doc.now) else None
        key = r["key"] or (p.key if p else "")
        if key not in known:
            key = next((k for k, l in of.items() if any(x is p for x in l)), "")
        remarks.append({"id": f"r{i}", "key": key, "author": r["author"], "at": r["at"], "text": r["text"], "quote": trim(rx(r"\s+").sub(" ", r["quote"])), "near": p.t if p else ""})
    return Result(out, remarks, lost, len(base["scenes"]) - len(lost))


def _js_places(p):
    """Its italics, counted as JavaScript does (an emoji is two), as in what went"""
    if p.t.isascii() or size(p.t) == len(p.t):
        return p.i
    return [[size(p.t[:a]), size(p.t[:b])] for a, b in p.i]


# ---- one change, told and done -------------------------------------------------------------------------------------------------------------------------------------------------
def _said(G, a, z, x):
    """The words of a group as they are now: a change taken shows its new words, the others the old ones"""
    out, i = [], a
    while i < z:
        c = next((y for y in G.list if y is not x and y.done > 0 and y.a[0] == i and (y.a[1] > i or y.b[1] > y.b[0]) and y.kind not in ("split", "join", "slant")), None)
        if c:
            out += G.b[c.b[0]:c.b[1]]
            if c.a[1] == i:
                out.append(G.a[i])
                i += 1
            else:
                i = c.a[1]
            continue
        out.append(G.a[i])
        i += 1
    return out


def _join(l):
    return "".join(((" " if x.br else x.s) if i else "") + x.w for i, x in enumerate(l))


def _md(s):
    return re.sub(r"([\\*_`\[\]~])", r"\\\1", s)


def show(x):
    """What is shown: {before, old, now, after}, the words around it"""
    if x.kind == "title":
        return {"before": "", "old": x.old, "now": x.new, "after": ""}
    G, a, z = x.G, max(0, x.a[0] - 14), min(len(x.G.a), x.a[1] + 12)
    left, right, old, now = _said(G, a, x.a[0], x), _said(G, x.a[1], z, x), G.a[x.a[0]:x.a[1]], G.b[x.b[0]:x.b[1]]
    more = " …" if z < len(G.a) else ""
    if x.kind in ("split", "join"):
        return {"before": ("… " if a else "") + _join(left), "old": "", "now": "¶", "after": _join(right) + more}
    first = next(iter(old or now), None)
    return {"before": ("… " if a else "") + _join(left) + ((" " if first.br else first.s) if left and first else ""), "old": _join(old), "now": _join(now), "after": (right[0].s if right else "") + _join(right) + more}


def _nearest(raw, q, at, only=False):
    """The place nearest to where it should be, sure enough"""
    l, f = [], Q.locate(raw, q)
    while f and not f.near and len(l) < 40:
        l.append(f)
        f = Q.locate(raw, q, f.from_ + 1)
    if not l or only and len(l) > 1:
        return None
    return min(l, key=lambda p: abs(p.from_ / len(raw) - at))


def _slanted(l):
    s, on = "", False
    for i, x in enumerate(l):
        if on and (not x.i or x.br):
            s, on = s + "*", False
        s += ("\n\n" if x.br else x.s) if i else ""
        if x.i and not on:
            s, on = s + "*", True
        s += _md(x.w)
    return re.sub(r"(?m)^([-+>#])(?=\s)", r"\\\1", s + ("*" if on else ""))


def apply(text, x):
    """→ the new text of the scene, or None when the passage is not there any more"""
    if x.kind == "title":
        return None
    G, raw = x.G, units(text)
    done = {"add": _add, "cut": _cut, "split": _parted, "join": _parted, "slant": _slant}.get(x.kind, _words_in)(raw, x, G)
    return None if done is None else whole(done)


def _add(raw, x, G):
    text, p = units(_slanted(G.b)), G.prev
    while p and any(y.kind == "cut" and y.done > 0 or y.kind == "add" and y.done <= 0 for y in p.list):
        p = p.prev
    if not p:
        return text + "\n\n" + raw
    tail = _said(p, max(0, len(p.a) - 9), len(p.a), None) + [w for y in p.list if y.done > 0 and y.a[0] == len(p.a) == y.a[1] for w in p.b[y.b[0]:y.b[1]]] if p.a else p.b[-9:]
    f = _nearest(raw, _join(tail), G.at)
    if not f:
        return None
    e = raw.find("\n\n", f.to)
    if e < 0:
        e = len(rx(r"\s+$").sub("", raw))
    return raw[:e] + "\n\n" + text + raw[e:]


def _cut(raw, x, G):
    c = _nearest(raw, _join(_said(G, 0, len(G.a), x)), G.at)
    if not c:
        return None
    s, z = raw.rfind("\n\n", 0, c.from_ + 2), raw.find("\n\n", c.to)
    s, z = max(0, s), len(raw) if z < 0 else z
    return raw[:s] + raw[z:] if s else raw[z:].lstrip("\n")


def _parted(raw, x, G):
    for n in (7, 4, 2):
        l, q = _join(_said(G, max(0, x.a[0] - n), x.a[0], x)), _join(_said(G, x.a[0], min(len(G.a), x.a[0] + n), x))
        f = _nearest(raw, l + " " + q, G.at)
        g = Q.locate(raw, l, f.from_) if f else None
        h = Q.locate(raw, q, g.to) if g else None
        if h:
            keep = rx(r"\s+").sub("", raw[g.to:h.from_])
            return raw[:g.to] + keep + ("\n\n" if x.kind == "split" else " ") + raw[h.from_:]
    return None


def _slant(raw, x, G):
    m, l, r = _join(_said(G, x.a[0], x.a[1], x)), _join(_said(G, max(0, x.a[0] - 5), x.a[0], x)), _join(_said(G, x.a[1], min(len(G.a), x.a[1] + 5), x))
    f = _nearest(raw, " ".join(s for s in (l, m, r) if s), G.at)
    if not f:
        return None
    g = Q.locate(raw, l, f.from_) if l else None
    if l and not g:
        return None
    q = Q.locate(raw, m, g.to if g else f.from_)
    if not q:
        return None
    mid = raw[q.from_:q.to]
    if x.on:
        return raw[:q.from_] + "*" + re.sub(r"(^|[^\\])\*", r"\1", mid) + "*" + raw[q.to:]
    a, z = re.sub(r"[*_]\Z", "", raw[:q.from_]), re.sub(r"\A[*_]", "", raw[q.to:])
    return None if len(a) == q.from_ and len(z) == len(raw) - q.to else a + mid + z


def _words_in(raw, x, G):
    """The change with the words around it, fewer and fewer of them when the passage was written in meanwhile"""
    for k, n in enumerate((9, 5, 3, 1)):
        l, q = _said(G, max(0, x.a[0] - n), x.a[0], x), _said(G, x.a[1], min(len(G.a), x.a[1] + n), x)
        old, now, nx = G.a[x.a[0]:x.a[1]], [Tok(_md(w.w), w.s, False, w.i) for w in G.b[x.b[0]:x.b[1]]], q
        if q and x.b[1] < len(G.b):
            nx = [Tok(q[0].w, G.b[x.b[1]].s, q[0].br, q[0].i), *q[1:]]
        if not l and not q and k:
            continue
        before = _join(l + old + q)
        f = _nearest(raw, before, G.at, k > 1)
        if not f:
            continue
        r = Q.swap(whole(raw), before, _join(l + now + nx), from_=f.from_)
        if r is not None and units(r) != raw:
            return units(r)
    return None


_TAIL = re.compile(r"\n*(\[\^comment-[\w-]+\]:[\s\S]*)\Z")


def remark(text, r, id_=""):
    """A remark of the file, in the margin of its scene, as the editor writes the comments of a note"""
    raw = units(text)
    f = _nearest(raw, r["quote"], .5) if r["quote"] else None
    if not f and r["near"]:
        f = _nearest(raw, whole(units(r["near"])[:400]), .5)
    ref, body, tail, m = "comment-" + (id_ or uuid.uuid4().hex)[:8], raw, "", _TAIL.search(raw)
    if m and trim(md.bare(raw)) == trim(re.sub(r"\[\^comment-[\w-]+\](?!:)", "", raw[:m.start()])):
        body, tail = raw[:m.start()], trim(m[1]) + "\n"
    if f:
        to = min(f.to, len(body))
    else:
        to = body.find("\n\n")
        to = len(body) if to < 0 else to
    who = trim(re.sub(r"[*\n]", " ", r["author"] or "Word")) or "Word"
    said = "\n".join("      " + x for x in r["text"].split("\n"))
    return whole(body[:to] + f"[^{ref}]" + rx(r"\s+$").sub("", body[to:]) + "\n\n" + tail + f"[^{ref}]:\n    - @{who} *({_stamp(r['at'])})*\n" + units(said) + "\n")


def moment(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.astimezone()
    except ValueError:
        return None


def _stamp(s):
    d = (moment(s) or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


__all__ = ["Broken", "Document", "align", "apply", "compare", "moment", "read", "remark", "show"]
