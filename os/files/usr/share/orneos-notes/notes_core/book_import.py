"""A manuscript becomes a book: js/livre-import.js in Python (os/tests/notes/booktwin.py compares what both make of the same files). Word,
OpenDocument, RTF, ePub, a web page, Markdown, a plain text, a Scrivener project, or one file per chapter: all of it is read here, on this
computer, into the same list of blocks (`read`); the chapters and the scenes are then cut out of it (`cut`), shown before anything is made.
Nothing is left out in silence: what does not follow (pictures, remarks) is said."""
import io
import posixpath
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser

from notes_core import book_md as md, book_model as M
from notes_core.book_js import SPACE_SET, head, rtrim, rx, size, trim
from notes_core.book_time import fold, t

NB = "\u00a0"
MOST = 400 * 1024 * 1024                          # what an archive may hold once opened


class Broken(Exception):
    """str(): what to say to the person"""


# ---- text with its italics → Markdown ----------------------------------------------------------------------------------------
def esc(s):
    s = re.sub(r"([\\*_`\[\]~])", r"\\\1", s)
    return re.sub(r"<(?=[a-zA-Z/!])", r"\\<", s).replace("==", "=\\=")


def _head(s):
    """What begins a paragraph is a sign of the text, not of Markdown (« - Bonjour », « 1984. », « # »)"""
    s = rx(r"^(#{1,6}|[-+>])(?=\s|$)").sub(lambda m: "\\" + m[1], s, count=1)
    return rx(r"^(\d{1,9})([.)])(?=\s|$)").sub(lambda m: m[1] + "\\" + m[2], s, count=1)


class Seg:
    __slots__ = ("s", "b", "i", "x", "raw")

    def __init__(self, s, b=False, i=False, x=False, raw=False):
        self.s, self.b, self.i, self.x, self.raw = s, bool(b), bool(i), bool(x), raw

    @property
    def k(self):
        return "raw" if self.raw else ("b" if self.b else "") + ("i" if self.i else "") + ("x" if self.x else "")


_EDGES = rx(r"^([\s\u00a0\u202f]*)([\s\S]*?)([\s\u00a0\u202f]*)$")
_SOUND = rx(r"[\p{L}\p{N}]")
_SIGNS = rx(r"^[^\p{L}\p{N}]+")
_SIGNS_END = rx(r"[^\p{L}\p{N}]+$")


def inline(segs):
    """→ one line. The signs of emphasis stay out of the spaces, and out of the signs that would keep them from being read"""
    out = []
    for g in segs:
        if not g.s:
            continue
        if out and out[-1].k == g.k:
            out[-1].s += g.s
        else:
            out.append(Seg(g.s, g.b, g.i, g.x, g.raw))
    # a space or a sign alone between two words in italics is in italics
    i = 1
    while i < len(out) - 1:
        if not trim(out[i].s) and out[i - 1].k == out[i + 1].k and not out[i].raw and not out[i - 1].raw:
            out[i - 1].s += out[i].s + out[i + 1].s
            del out[i:i + 2]
        else:
            i += 1
    done = []
    for i, g in enumerate(out):
        if g.raw:
            done.append(g.s)
            continue
        if not g.k:
            done.append(esc(g.s))
            continue
        a, s, z = _EDGES.match(g.s).groups()
        before, after = out[i - 1].s[-1:] if i else " ", out[i + 1].s[:1] if i + 1 < len(out) else " "
        if not a and _SOUND.match(before):
            p = _SIGNS.match(s)
            if p:
                a, s = p[0], s[p.end():]
        if not z and _SOUND.match(after):
            p = _SIGNS_END.search(s)
            if p:
                z, s = p[0], s[:p.start()]
        if not s:
            done.append(esc(g.s))
            continue
        w, y, cross = ("**" if g.b else "") + ("*" if g.i else ""), ("*" if g.i else "") + ("**" if g.b else ""), "~~" if g.x else ""
        done.append(esc(a) + cross + w + re.sub(r" *\n", lambda _m: y + "  \n" + w, esc(s)) + y + cross + esc(z))
    text = re.sub(r"[ \t]*\n", "  \n", "".join(done))
    return re.sub(r"^(?:[ \t\u00a0]|  \n)+|(?:[ \t]|  \n)+\Z", "", text)


class Block:
    """k: h (a title, l: its level), p (s: its Markdown, t: its words), gap, sep, page, scene"""
    __slots__ = ("k", "l", "t", "s", "c", "li", "sum", "top")

    def __init__(self, k, l=0, t="", s="", c=False, li=False, sum="", top=False):
        self.k, self.l, self.t, self.s, self.c, self.li, self.sum, self.top = k, l, t, s, c, li, sum, top


_MARK = rx(r"^(?:[*#~•·⁂◊❦❧§✦★☙=_]{1,12}|[-–—]{3,}|[oO°]{3})$")


def mark(s):
    """« * * * », « ⁂ », « ~ », « ——— »: a line that only parts two scenes"""
    return bool(_MARK.match("".join(c for c in s if c not in SPACE_SET)))


class Doc:
    """A document being read: what comes in, block after block"""

    def __init__(self):
        self.title = self.author = self.language = self.name = self.file = ""
        self.blocks, self.notes, self.cards, self.pics, self.remarks, self.many, self.scriv, self.left = [], {}, [], 0, 0, 0, False, False

    def add(self, k, **o):
        self.blocks.append(Block(k, **o))

    def para(self, segs, level=0, center=False, quote=False, list_="", numbered=False):
        plain = trim(rx(r"\s+").sub(" ", "".join("" if g.raw else g.s for g in segs)))
        raw = any(g.raw for g in segs)
        some = plain or raw
        if level:
            if some or numbered:
                self.add("h", l=level, t=plain)
            return
        if not some:
            self.add("gap")
            return
        if mark(plain) and not raw:
            self.add("sep")
            return
        s = inline(segs)
        self.add("p", s=list_ + s if list_ else re.sub(r"^", "> ", s, flags=re.M) if quote else _head(s), t=plain, c=bool(center), li=bool(list_))


# ---- XML, whatever its prefixes ------------------------------------------------------------------------------------------------
def _xml(data):
    try:
        if isinstance(data, bytes):
            data = data.decode("utf-8", "replace")
        data = re.sub(r"^\ufeff?\s*<\?xml[^>]*\?>", "", data)
        if re.search(r"<!ENTITY", data):               # no file of a text needs its own entities: they only serve to blow up
            raise Broken(t("impBroken"))
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise Broken(t("impBroken")) from error


def _n(el):
    tag = el.tag
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _at(el, name):
    if el is not None:
        for k, v in el.attrib.items():
            if k.rsplit("}", 1)[-1] == name:
                return v
    return None


def _kids(el, name=""):
    return [] if el is None else [c for c in el if not name or _n(c) == name]


def _kid(el, name):
    return next(iter(_kids(el, name)), None)


def _all(el, name):
    return [] if el is None else [x for x in el.iter() if x is not el and _n(x) == name]


def _text(el):
    return "".join(el.itertext()) if el is not None else ""


def _said(el, name):
    x = _all(el, name)
    return trim(_text(x[0])) if x else ""


def _lang(s):
    return s[:2].lower() if rx(r"^[a-z]{2}", "i").match(s or "") else ""


class Box:
    """The files of an archive"""

    def __init__(self, data):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            infos = [i for i in self.zip.infolist() if not i.is_dir()]
        except (zipfile.BadZipFile, OSError, ValueError) as error:
            raise Broken(t("impBroken")) from error
        if sum(i.file_size for i in infos) > MOST:
            raise Broken(t("impBroken"))
        self.names = {re.sub(r"^\.?/", "", i.filename): i for i in infos}

    def get(self, name):
        info = self.names.get(name)
        if info is None:
            return None
        try:
            return self.zip.read(info)
        except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError) as error:
            raise Broken(t("impBroken")) from error


# ---- Word ------------------------------------------------------------------------------------------------------------------------
_HEADING = rx(r"^(?:heading|titre|überschrift|título|titolo) (\d)$")
_WALK = {"hyperlink", "ins", "moveTo", "smartTag", "fldSimple", "sdt", "sdtContent", "customXml", "dir", "bdo"}


def _docx(data):
    z, D, styles, nums, abs_ = Box(data), Doc(), {}, {}, {}
    main = z.get("word/document.xml")
    if not main:
        raise Broken(t("impBroken"))
    doc, st, nx = _xml(main), z.get("word/styles.xml"), z.get("word/numbering.xml")
    if st:
        st = _xml(st)
        for s in _all(st, "style"):
            styles[_at(s, "styleId")] = {"name": (_at(_kid(s, "name"), "val") or "").lower(), "on": _at(_kid(s, "basedOn"), "val"), "p": _kid(s, "pPr"),
                                         "r": _kid(s, "rPr"), "type": _at(s, "type"), "d": _at(s, "default")}
        base = _all(st, "docDefaults")
        base = _all(base[0], "lang") if base else []
        D.language = _lang(_at(base[0], "val") if base else "")
    if nx:
        nx = _xml(nx)
        for a in _all(nx, "abstractNum"):
            abs_[_at(a, "abstractNumId")] = {_at(v, "ilvl"): (_at(_kid(v, "numFmt"), "val"), _at(_kid(v, "lvlText"), "val") or "") for v in _kids(a, "lvl")}
        for n in _kids(nx, "num"):
            nums[_at(n, "numId")] = abs_.get(_at(_kid(n, "abstractNumId"), "val"), {})
    usual = next((k for k, s in styles.items() if s["type"] == "paragraph" and s["d"] == "1"), None)

    def up(id_, fn):
        """A property, on the paragraph or on the styles it follows"""
        k = 0
        while id_ and id_ in styles and k < 12:
            k += 1
            v = fn(styles[id_])
            if v is not None:
                return v
            id_ = styles[id_]["on"]
        return None

    def flag(rp, name):
        x = _kid(rp, name)
        return None if x is None else _at(x, "val") not in ("0", "false", "off", "none")

    def level(p, id_):
        o = _at(_kid(p, "outlineLvl"), "val")
        if o is not None:
            return int(o) + 1 if int(o) < 9 else 0

        def of(s):
            m, v = _HEADING.match(s["name"]), _at(_kid(s["p"], "outlineLvl"), "val")
            if m:
                return int(m[1])
            if v is not None:
                return int(v) + 1 if int(v) < 9 else 0
            return {"title": -1, "subtitle": -2}.get(s["name"])
        return up(id_, of) or 0

    class Out(list):
        page = False

    def run(r, base, out, in_note):
        rp = _kid(r, "rPr")
        id_ = _at(_kid(rp, "rStyle"), "val")

        def get(n):
            v = flag(rp, n)
            if v is None:
                v = up(id_, lambda s: flag(s["r"], n))
            return bool(base.get(n)) if v is None else v
        if get("vanish"):
            return
        b, i, x = get("b"), get("i") or get("u"), get("strike")

        def put(s, raw=False):
            if s:
                out.append(Seg(s, raw=True) if raw else Seg(s, b, i, x))
        for c in r:
            n = _n(c)
            if n == "t":
                put(_text(c).replace("\n", " "))
            elif n in ("tab", "ptab"):
                put(" ")
            elif n == "noBreakHyphen":
                put("\u2011")
            elif n == "cr":
                put("\n")
            elif n == "br":
                if _at(c, "type") == "page":
                    out.page = True
                elif _at(c, "type") != "column":
                    put("\n")
            elif n in ("footnoteReference", "endnoteReference") and not in_note:
                if _at(c, "customMarkFollows") != "1":
                    put(f"[^{'f' if n[0] == 'f' else 'e'}{_at(c, 'id')}]", True)
            elif n in ("drawing", "pict", "object"):
                D.pics += 1
            elif n == "AlternateContent":
                D.pics += bool(_all(c, "drawing") or _all(c, "pict"))
            elif n == "commentReference":
                D.remarks += 1

    def runs(p, base, out, in_note=False):
        shown = [True]

        def walk(el):
            for c in el:
                n = _n(c)
                if n == "r":
                    fc = _kid(c, "fldChar")
                    if fc is not None:
                        shown[0] = _at(fc, "fldCharType") != "begin"
                    elif shown[0]:
                        run(c, base, out, in_note)
                elif n in _WALK:
                    walk(c)
        walk(p)
        return out

    def para(p):
        pp = _kid(p, "pPr")
        id_ = _at(_kid(pp, "pStyle"), "val") or usual
        name = styles[id_]["name"] if id_ in styles else ""
        if rx(r"^(toc|table of|tm|verzeichnis) ?").match(name):
            return
        lv = level(pp, id_)
        base = {n: False if lv else up(id_, lambda s, n=n: flag(s["r"], n)) for n in ("b", "i", "strike", "vanish", "u")}
        if flag(pp, "pageBreakBefore") or up(id_, lambda s: flag(s["p"], "pageBreakBefore")):
            D.add("page")
        out = runs(p, base, Out())
        jc = _at(_kid(pp, "jc"), "val") or up(id_, lambda s: _at(_kid(s["p"], "jc"), "val"))
        np = _kid(pp, "numPr")
        num = _at(_kid(np, "numId"), "val") if np is not None else up(id_, lambda s: _at(_kid(_kid(s["p"], "numPr"), "numId"), "val"))
        il = (_at(_kid(np, "ilvl"), "val") if np is not None else None) or (str(lv - 1) if lv > 0 else "0")
        n = (nums[num].get(il) or nums[num].get("0")) if num and num != "0" and num in nums else None
        first = False
        if out.page:                                        # a page break before the text or after it
            rs = _kids(p, "r")
            b = next((i for i, x in enumerate(rs) if any(_at(y, "type") == "page" for y in _all(x, "br"))), -1)
            first = not any(i < b and _all(x, "t") for i, x in enumerate(rs))
            if first:
                D.add("page")
        if lv == -1 and not D.title:
            D.title = trim("".join(g.s for g in out))
        elif lv < 0:
            D.para(out, center=True)
        elif lv:
            D.para(out, level=lv, numbered=bool(n) and n[0] not in ("none", "bullet"))
        elif n and n[0] == "bullet" and out:
            _dash(D, out, "" if trim(n[1]) in ("-", "–", "—", "\uf02d", "\u2212") else "- ")
        elif n and n[0] != "none" and out:
            D.para(out, list_="1. ")
        else:
            D.para(out, center=jc == "center", quote=bool(rx(r"^(quote|intense quote|block text|citation)").match(name)))
        if out.page and not first:
            D.add("page")
        sect = _kid(pp, "sectPr")
        if sect is not None and _at(_kid(sect, "type"), "val") != "continuous":
            D.add("page")

    def body(el):
        for c in el if el is not None else ():
            n = _n(c)
            if n == "p":
                para(c)
            elif n == "sdt":
                g = _all(_kid(c, "sdtPr"), "docPartGallery")
                if not g or not rx(r"table of contents|tables", "i").search(_at(g[0], "val") or ""):
                    body(_kid(c, "sdtContent"))
            elif n == "tbl":
                _table(D, [[" ".join(y for y in (inline(runs(p, {}, Out())) for p in _kids(x, "p")) if y) for x in _kids(r, "tc")] for r in _all(c, "tr")])
            elif n in ("ins", "moveTo", "customXml"):
                body(c)
    for tag, file, name in (("f", "word/footnotes.xml", "footnote"), ("e", "word/endnotes.xml", "endnote")):
        x = z.get(file)
        for n in _all(_xml(x), name) if x else ():
            if _at(n, "type") in (None, "", "normal"):
                D.notes[tag + str(_at(n, "id"))] = " ".join(y for y in (inline(runs(p, {}, Out(), True)) for p in _kids(n, "p")) if y)
    core = z.get("docProps/core.xml")
    if core:
        core = _xml(core)
        D.author, D.language, D.name = _said(core, "creator"), _lang(_said(core, "language")) or D.language, _said(core, "title")
    body(next(iter(_all(doc, "body")), None))
    return D


def _dash(D, segs, list_):
    """Word turns a dialogue written with dashes into a list: it is a dialogue again"""
    if list_:
        D.para(segs, list_=list_)
    else:
        D.para([Seg("—" + NB), *segs])


def _table(D, rows):
    rows = [r for r in rows if any(r)]
    if not rows:
        return
    if len(rows) == 1 and len(rows[0]) == 1:
        D.add("p", s=_head(rows[0][0]), t=rows[0][0])
        return

    def line(r):
        return "| " + " | ".join(rx(r"\s*\n\s*").sub(" ", c.replace("|", "\\|")) for c in r) + " |"
    D.add("p", s="\n".join([line(rows[0]), "|" + "---|" * len(rows[0]), *map(line, rows[1:])]), t=" ".join(" ".join(r) for r in rows))


# ---- OpenDocument ------------------------------------------------------------------------------------------------------------------
_THROUGH = {"a", "ruby", "ruby-base", "meta", "bookmark-ref", "reference-ref", "sequence", "page-number", "date", "time", "title", "author-name", "placeholder",
            "conditional-text", "variable-get", "user-field-get"}


def _odt(data):
    z, D, sty, lists, count, later = Box(data), Doc(), {}, {}, [0], []
    main = z.get("content.xml")
    if not main:
        raise Broken(t("impBroken"))
    doc, st, meta = _xml(main), z.get("styles.xml"), z.get("meta.xml")
    st = _xml(st) if st else None
    for x in (st, doc):
        if x is None:
            continue
        for s in _all(x, "style"):
            tp, pp = _kid(s, "text-properties"), _kid(s, "paragraph-properties")
            w, i, u, k, al = _at(tp, "font-weight"), _at(tp, "font-style"), _at(tp, "text-underline-style"), _at(tp, "text-line-through-style"), _at(pp, "text-align")
            sty[_at(s, "name")] = {"name": (_at(s, "display-name") or _at(s, "name") or "").lower(), "on": _at(s, "parent-style-name"),
                                   "b": (w == "bold" or w.isdigit() and int(w) >= 600) if w else None, "i": i != "normal" if i else u != "none" if u else None,
                                   "x": k != "none" if k else None, "c": True if al == "center" else False if al else None,
                                   "page": True if _at(pp, "break-before") == "page" else None}
        for s in _all(x, "list-style"):
            lists[_at(s, "name")] = next(iter(s), None)

    def up(id_, k):
        n = 0
        while id_ and id_ in sty and n < 12:
            n += 1
            if sty[id_][k] is not None:
                return sty[id_][k]
            id_ = sty[id_]["on"]
        return None

    def names(id_):
        n, out = 0, []
        while id_ and id_ in sty and n < 12:
            n += 1
            out.append(sty[id_]["name"].replace("_20_", " "))
            id_ = sty[id_]["on"]
        return "|".join(out)

    def segs(el, g, out):
        def say(s):
            if s:
                out.append(Seg(re.sub(r"[ \t\r\n]+", " ", s), *g))
        say(el.text)
        for c in el:
            n = _n(c)
            if n == "s":
                out.append(Seg(" ", *g))
            elif n == "tab":
                out.append(Seg(" "))
            elif n == "line-break":
                out.append(Seg("\n", *g))
            elif n == "span":
                id_ = _at(c, "style-name")
                segs(c, tuple(g[j] if up(id_, k) is None else up(id_, k) for j, k in enumerate("bix")), out)
            elif n == "note":
                count[0] += 1
                k = f"n{count[0]}"
                D.notes[k] = " ".join(inline(segs(p, (False,) * 3, [])) for p in _all(_kid(c, "note-body"), "p"))
                out.append(Seg(f"[^{k}]", raw=True))
            elif n == "annotation":
                D.remarks += 1
            elif n == "frame":
                D.pics += bool(_all(c, "image"))
                later.extend(_all(c, "text-box"))
            elif n in _THROUGH:
                segs(c, g, out)
            say(c.tail)
        return out

    def body(el, list_=None):
        for c in el if el is not None else ():
            n, id_ = _n(c), _at(c, "style-name")
            if n in ("p", "h"):
                if up(id_, "page"):
                    D.add("page")
                lv, nm = (int(_at(c, "outline-level") or 0) or 1) if n == "h" else 0, names(id_)
                tl = not lv and rx(r"(^|\|)(title|titre principal|titel)(\||$)").search(nm)
                out = segs(c, (False,) * 3 if lv or tl else tuple(bool(up(id_, k)) for k in "bix"), [])
                if tl and not D.title:
                    D.title = trim("".join(g.s for g in out))
                elif lv:
                    D.para(out, level=lv)
                elif list_ is not None:
                    _dash(D, out, list_)
                else:
                    D.para(out, center=bool(up(id_, "c")), quote=bool(rx(r"(^|\|)(quotations?|citation)").search(nm)))
                boxes, later[:] = list(later), []
                for b in boxes:
                    body(b)
            elif n == "list":
                ls = lists.get(id_)
                b = _at(ls, "bullet-char")
                m = "1. " if ls is not None and _n(ls) == "list-level-style-number" else "" if b in ("-", "–", "—", "\u2212") else "- " if list_ is None else list_
                for i in c:
                    body(i, m)
            elif n == "table":
                _table(D, [[" ".join(inline(segs(p, (False,) * 3, [])) for p in _all(x, "p")) for x in _kids(r, "table-cell")] for r in _all(c, "table-row")])
            elif n in ("section", "index-body", "numbered-paragraph") and _n(el) != "table-of-content":
                body(c, list_)
    if meta:
        meta = _xml(meta)
        D.author, D.name, D.language = _said(meta, "initial-creator") or _said(meta, "creator"), _said(meta, "title"), _lang(_said(meta, "language"))
    if not D.language and st is not None:
        D.language = _lang(next((x for x in (_at(y, "language") for y in _all(st, "text-properties")) if x and x != "none"), ""))
    body(_kid(_kid(doc, "body"), "text"))
    return D


# ---- a web page, and the pages of an ePub ----------------------------------------------------------------------------------------------
class El:
    """An element of a page. kids: El or text"""
    __slots__ = ("tag", "attrs", "kids", "up")

    def __init__(self, tag, attrs=None, up=None):
        self.tag, self.attrs, self.kids, self.up = tag, attrs or {}, [], up

    def text(self):
        out, todo = [], [self]
        while todo:
            x = todo.pop()
            if isinstance(x, str):
                out.append(x)
            else:
                todo.extend(reversed(x.kids))
        return "".join(out)

    def all(self, *tags):
        out, todo = [], list(reversed(self.kids))
        while todo:
            x = todo.pop()
            if isinstance(x, El):
                if x.tag in tags:
                    out.append(x)
                todo.extend(reversed(x.kids))
        return out

    def els(self):
        return [x for x in self.kids if isinstance(x, El)]


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"address", "article", "aside", "blockquote", "body", "center", "dd", "div", "dl", "dt", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
         "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "table", "ul"}
HEADS = {"title", "meta", "link", "style", "script", "base", "head", "template", "noscript"}


class _Page(HTMLParser):
    """A page as a tree, with what a browser closes by itself (a paragraph by the next one, an item by the next one)"""

    def __init__(self, xhtml=False):
        super().__init__(convert_charrefs=True)
        self.xhtml = xhtml
        self.root = El("html")
        self.head = El("head", up=self.root)
        self.body = El("body", up=self.root)
        self.root.kids = [self.head, self.body]
        self.at, self.inside = self.head, False

    def _close(self, tags, until):
        x = self.at
        while x is not None and x is not self.root and x.tag not in until:
            if x.tag in tags:
                self.at = x.up
                return
            x = x.up

    def _open_body(self):
        if not self.inside:
            self.inside, self.at = True, self.body

    def handle_starttag(self, tag, attrs):
        tag, attrs = tag.rsplit(":", 1)[-1], {k: v or "" for k, v in attrs}
        if tag == "html":
            self.root.attrs.update(attrs)
            return
        if tag == "head":
            return
        if tag == "body":
            self._open_body()
            self.body.attrs.update(attrs)
            return
        if not self.inside and tag not in HEADS and self.at.tag not in ("title", "style", "script"):
            self._open_body()
        if not self.xhtml:
            if tag in BLOCK or tag == "table":
                self._close({"p"}, {"body", "td", "th", "button", "object"})
            if tag == "li":
                self._close({"li"}, {"ul", "ol", "body"})
            elif tag in ("dd", "dt"):
                self._close({"dd", "dt"}, {"dl", "body"})
            elif tag in ("td", "th"):
                self._close({"td", "th"}, {"tr", "table", "body"})
            elif tag == "tr":
                self._close({"td", "th"}, {"tr", "table", "body"})
                self._close({"tr"}, {"table", "body"})
        x = El(tag, attrs, self.at)
        self.at.kids.append(x)
        if tag not in VOID:
            self.at = x

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.xhtml and tag.rsplit(":", 1)[-1] not in VOID:
            self.handle_endtag(tag)
        elif tag in ("svg", "path", "image"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.rsplit(":", 1)[-1]
        if tag in ("html", "body"):
            return
        if tag == "head":
            self._open_body()
            return
        x = self.at
        while x is not None and x not in (self.root, self.body, self.head):
            if x.tag == tag:
                self.at = x.up
                return
            x = x.up
        if tag == "p" and not self.xhtml:
            self.body.kids.append(El("p", up=self.body)) if self.at is self.body else self.at.kids.append(El("p", up=self.at))

    def handle_data(self, data):
        if self.at.tag in ("title", "style", "script"):
            self.at.kids.append(data)
            return
        if not self.inside:
            if not data.strip():
                return
            self._open_body()
        if self.at.kids and isinstance(self.at.kids[-1], str):
            self.at.kids[-1] += data
        else:
            self.at.kids.append(data)


def _tree(s, xhtml=False):
    p = _Page(xhtml)
    try:
        p.feed(s)
        p.close()
    except (AssertionError, ValueError) as error:       # what HTMLParser cannot follow
        raise Broken(t("impBroken")) from error
    return p


_SPACES = re.compile(r"[ \t\r\n\f]+")


def _page(tree, D):
    css = {}
    for s in tree.root.all("style"):
        for c, r in re.findall(r"\.([\w-]+)\s*\{([^}]*)\}", s.text()):
            css[c] = css.get(c, "") + ";" + r

    def look(el, g):
        s, n = ";".join(css.get(c, "") for c in (el.attrs.get("class") or "").split()) + ";" + (el.attrs.get("style") or ""), el.tag
        b, i, x, c = g
        i = i or n in ("i", "em", "cite", "dfn", "var")
        b = b or n in ("b", "strong")
        x = x or n in ("s", "del", "strike")
        m = re.search(r"font-style\s*:\s*(\w+)", s, re.I)
        if m:
            i = m[1].lower() != "normal"
        m = re.search(r"font-weight\s*:\s*(\w+)", s, re.I)
        if m:
            b = "bold" in m[1].lower() or m[1].isdigit() and int(m[1]) >= 600
        return b, i, x, c or bool(re.search(r"text-align\s*:\s*center", s, re.I)) or el.attrs.get("align") == "center" or n == "center"

    def walk(el, g, quote=False, list_=""):
        line = []

        def out():
            if any(x.raw or trim(x.s) for x in line):
                D.para(list(line), center=g[3], quote=quote, list_=list_)
            line.clear()

        def inner(c, y):
            for x in c.kids:
                if isinstance(x, str):
                    line.append(Seg(_SPACES.sub(" ", x), *y[:3]))
                elif x.tag == "br":
                    line.append(Seg("\n", *y[:3]))
                elif x.tag in ("img", "svg"):
                    D.pics += 1
                elif x.tag not in ("script", "style"):
                    inner(x, look(x, y))
        for c in el.kids:
            if isinstance(c, str):
                s = _SPACES.sub(" ", c)
                s = s if line else s.removeprefix(" ")
                if s or line:
                    line.append(Seg(s, *g[:3]))
                continue
            n, y = c.tag, look(c, g)
            if n in ("script", "style", "title", "head", "nav", "template") or "hidden" in c.attrs:
                continue
            if n == "br":
                line.append(Seg("\n", g[0], g[1]))
            elif n in ("img", "svg"):
                D.pics += 1
            elif n == "hr":
                out()
                D.add("page" if re.search(r"page-break|break-(before|after)", c.attrs.get("style") or "") else "sep")
            elif re.match(r"h[1-6]\Z", n):
                out()
                D.para([Seg(c.text())], level=int(n[1]))
            elif n == "table":
                out()
                _table(D, [[esc(trim(rx(r"\s+").sub(" ", x.text()))) for x in r.els()] for r in c.all("tr")])
            elif n == "p" and not trim(c.text()) and not c.all("img", "svg"):
                out()
                D.add("gap")
            elif n in BLOCK:
                out()
                walk(c, y, quote or n == "blockquote", ("1. " if el.tag == "ol" else "- ") if n == "li" else list_ if n == "p" else "")
            elif c.all("p", "div", "h1", "h2", "h3", "h4", "blockquote"):
                out()
                walk(c, y, quote, list_)
            else:
                inner(c, y)
        out()
    walk(tree.body, (False, False, False, False))


def _html(data):
    D, tree = Doc(), _tree(decode(data))
    ti = tree.root.all("title")
    D.name, D.language = trim(rx(r"\s+").sub(" ", ti[0].text())) if ti else "", _lang(tree.root.attrs.get("lang", ""))
    _page(tree, D)
    return D


def _epub(data):
    z, D = Box(data), Doc()
    c = z.get("META-INF/container.xml")
    root = _all(_xml(c), "rootfile") if c else []
    path = _at(root[0], "full-path") if root else None
    opf = path and z.get(path)
    if not opf:
        raise Broken(t("impBroken"))
    opf, dir_ = _xml(opf), posixpath.dirname(path) + "/" if "/" in path else ""
    if "META-INF/encryption.xml" in z.names and "META-INF/rights.xml" in z.names:
        raise Broken(t("impLocked"))

    def where(ref, base):
        out = []
        for x in (base + urllib.parse.unquote(ref.split("#")[0])).split("/"):
            if x == "..":
                out = out[:-1]
            elif x and x != ".":
                out.append(x)
        return "/".join(out)
    items, named, seen = {}, {}, set()
    for i in _all(opf, "item"):
        items[_at(i, "id")] = {"path": where(_at(i, "href") or "", dir_), "type": _at(i, "media-type") or "", "props": _at(i, "properties") or ""}
    D.title, D.author, D.language = _said(opf, "title"), _said(opf, "creator"), _lang(_said(opf, "language"))
    for r in _all(opf, "reference"):
        if _at(r, "type") in ("cover", "toc", "title-page", "copyright-page"):
            seen.add(where(_at(r, "href") or "", dir_))
    ncx = next((i for i in items.values() if "ncx" in i["type"]), None)
    nav = next((i for i in items.values() if re.search(r"\bnav\b", i["props"])), None)
    page = nav and z.get(nav["path"])
    toc = ncx and z.get(ncx["path"])
    if page:
        for n in _tree(page.decode("utf-8", "replace"), True).body.all("nav"):
            for a in n.all("a"):
                if "href" in a.attrs:
                    named.setdefault(where(a.attrs["href"], re.sub(r"[^/]*\Z", "", nav["path"])), trim(a.text()))
    elif toc:
        for n in _all(_xml(toc), "navPoint"):
            src = _all(n, "content")
            named.setdefault(where(_at(src[0], "src") or "" if src else "", re.sub(r"[^/]*\Z", "", ncx["path"])), _said(n, "text"))
    for r in _all(opf, "itemref"):
        i = items.get(_at(r, "idref"))
        if not i or i is nav or _at(r, "linear") == "no" or "html" not in i["type"]:
            continue
        b = z.get(i["path"])
        if not b:
            continue
        tree = _tree(b.decode("utf-8", "replace"), True)
        ty = " ".join(f"{e.attrs.get('epub:type') or ''} {e.attrs.get('role') or ''}" for e in [tree.body, *tree.body.els()[:2]])
        if i["path"] in seen and len(rx(r"\s+").split(trim(tree.body.text()))) < 400 or re.search(r"\b(toc|cover|titlepage|copyright-page|landmarks)\b", ty):
            continue
        D.add("page")
        from_ = len(D.blocks)
        _page(tree, D)
        if named.get(i["path"]) and not any(x.k == "h" for x in D.blocks[from_:]):
            D.blocks.insert(from_, Block("h", l=0, t=named[i["path"]]))
    # a chapter only named in the contents is one like those that say their name
    ls, best = {}, 1
    for k, b in enumerate(D.blocks):
        if b.k == "h" and b.l and k and D.blocks[k - 1].k == "page":
            ls[b.l] = ls.get(b.l, 0) + 1
            if ls[b.l] > ls.get(best, 0):
                best = b.l
    for b in D.blocks:
        if b.k == "h" and not b.l:
            b.l = best
    return D


# ---- text and Markdown ---------------------------------------------------------------------------------------------------------------------
def _cp1252(data):
    """windows-1252 as browsers read it: the five empty places are control characters"""
    return "".join(bytes((b,)).decode("cp1252") if b not in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else chr(b) for b in data) if any(b in data for b in (0x81, 0x8D, 0x8F, 0x90, 0x9D)) \
        else data.decode("cp1252")


def decode(data):
    if data[:2] == b"\xff\xfe":
        return data[2:].decode("utf-16-le", "replace")
    if data[:2] == b"\xfe\xff":
        return data[2:].decode("utf-16-be", "replace")
    try:
        return data.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError:
        return _cp1252(data)


_PIC = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def markdown(s):
    D, code, cur = Doc(), False, []
    data, body = M.read(re.sub(r"\r\n?", "\n", s))
    D.name = data["title"] if isinstance(data.get("title"), str) else ""
    D.author = data["author"] if isinstance(data.get("author"), str) else ""
    D.language = _lang(str(data.get("language") or data.get("lang") or ""))

    def out():
        if not cur:
            return
        x = rtrim("\n".join(cur))
        cur.clear()
        if mark(x.replace("\\", "")):
            D.add("sep")
            return
        pics = len(_PIC.findall(x))
        if pics:
            D.pics += pics
            x = trim(_PIC.sub("", x))
        if x:
            D.add("p", s=x, t=md.plain(x), li=bool(rx(r"^([-*+]|\d+[.)])\s").match(x)))
    blank, ls = 0, body.split("\n")
    for i, line in enumerate(ls):
        if rx(r"^\s*(```|~~~)").match(line):
            code = not code
            cur.append(line)
            continue
        if code:
            cur.append(line)
            continue
        if not trim(line):
            out()
            blank += 1
            if blank == 3:
                D.add("gap")
            continue
        blank = 0
        m = rx(r"^\s{0,3}(#{1,6})(?:\s+(.*?))?\s*#*\s*$").match(line)
        if m:
            out()
            if not m[2]:
                D.add("sep")
            else:
                D.add("h", l=len(m[1]), t=md.plain("# " + m[2]))
            continue
        if len(cur) == 1 and rx(r"^(=+|-+)\s*$").match(line) and not mark(cur[0]):
            D.add("h", l=1 if line[0] == "=" else 2, t=md.plain(cur.pop()))
            continue
        if mark(line.replace("\\", "")):
            out()
            D.add("sep")
            continue
        m = rx(r"^\[\^([^\]\s]+)\]:\s*(.*)$").match(line)
        if m:
            out()
            tx, j = m[2], i + 1
            while j < len(ls) and re.match(r"( {2,}|\t)\S", ls[j]):
                tx += " " + trim(ls[j])
                ls[j] = ""
                j += 1
            D.notes["m" + m[1]] = tx
            continue
        cur.append(line)
    out()
    for b in D.blocks:
        if b.s:
            b.s = rx(r"\[\^([^\]\s]+)\]").sub(lambda m: f"[^m{m[1]}]" if "m" + m[1] in D.notes else m[0], b.s)
    return D


def plain(s):
    """A plain text: one line per paragraph, or lines cut at a width with an empty line between the paragraphs"""
    D, text = Doc(), re.sub(r"\r\n?", "\n", s).replace("\f", "\n\f\n")
    ps, ls = re.split(r"\n[ \t]*\n", text), [x for x in re.split(r"\r?\n", s) if trim(x)]
    # in a paragraph of several lines, all but the last are nearly as long as the others: they were cut at a width
    full = short = 0
    for p in ps:
        for x in trim(p).split("\n")[:-1]:
            if 40 < size(x) < 100:
                full += 1
            else:
                short += 1
    wrapped, spaced, blank = full > 1 and full > short * 4, sum(bool(trim(p)) for p in ps) > len(ls) * .6, 0
    if not wrapped and not spaced:
        ps = text.split("\n")
    for p in ps:
        if re.match(r"\s*\f\s*\Z", p):
            D.add("page")
            continue
        if not trim(p):
            blank += 1
            D.add("gap")
            continue
        if p.startswith("\n") and (wrapped or spaced):
            D.add("gap")
        if wrapped:
            D.para([Seg(re.sub(r"[ \t]*\n[ \t]*", " ", trim(p)))])
        else:
            for x in p.split("\n"):
                if x.strip(" \t") == "\f":
                    D.add("page")
                elif trim(x):
                    D.para([Seg(trim(x))])
    for b in D.blocks:
        if b.s:
            b.s = rx(r"""(^|[\s(«“"'’—-])\\_([^_\n]{1,300}?)\\_(?=$|[\s.,;:!?)»”"'’…-])""").sub(lambda m: f"{m[1]}*{m[2]}*", b.s)
    return D


# ---- RTF, which Scrivener writes ----------------------------------------------------------------------------------------------------------------
_PAGES = {65001: "utf-8", 10000: "mac-roman", 932: "shift_jis", 936: "gbk"}
_SKIP = set("fonttbl colortbl listtable listoverridetable revtbl rsidtbl generator themedata header footer headerl headerr headerf footerl footerr footerf fldinst "
            "xmlnstbl private filetbl datafield latentstyles".split())
_TYPED = {"tab": " ", "emdash": "—", "endash": "–", "lquote": "‘", "rquote": "’", "ldblquote": "“", "rdblquote": "”", "bullet": "•"}
_WORD = re.compile(r"\\(?:([a-zA-Z]{1,32})(-?[0-9]+)? ?|'([0-9a-fA-F]{2})|([^a-zA-Z]))", re.S)
_PLAIN = re.compile(r"[^\\{}\r\n]+")


class _Group:
    __slots__ = ("b", "i", "x", "skip", "uc", "dest", "name", "sn", "sl", "star", "note")

    def __init__(self, of=None):
        for k, v in (("b", False), ("i", False), ("x", False), ("skip", False), ("uc", 1), ("dest", ""), ("name", ""), ("sn", 0), ("sl", 0), ("star", False), ("note", None)):
            setattr(self, k, getattr(of, k) if of else v)


def rtf(s):
    """s: the file, a character per byte (latin-1)"""
    D, stack, g, line, bytes_, heads = Doc(), [], _Group(), [], bytearray(), {}
    st = {"l": 0, "c": False, "s": 0, "page": "cp1252", "skip": 0, "notes": 0, "list": "", "info": "", "high": ""}

    def add(x):
        x = re.sub("[\u0000-\u0008\u000b-\u001f]", "", x)
        if g.dest == "style":
            g.name += x
        elif g.dest in ("title", "author"):
            st["info"] += x
        elif g.dest == "list":
            st["list"] += x
        elif not g.skip:
            (g.note[1] if g.note else line).append(Seg(x, g.b, g.i, g.x))

    def flush():
        if bytes_:
            data = bytes(bytes_)
            bytes_.clear()
            page = st["page"]
            try:
                add(_cp1252(data) if page == "cp1252" else data.decode(page, "replace"))
            except LookupError:
                add(_cp1252(data))

    def end():
        flush()
        lv, m = st["l"] or heads.get(st["s"], 0), trim(st["list"])
        st["list"] = ""
        for q in line:
            q.s = re.sub(r"<!?\$Scr_[^>]*>", "", q.s)
        if lv:
            D.para(line, level=lv)
        elif m and line:
            if m in ("-", "–", "—", "\u2212"):
                _dash(D, line, "")
            else:
                D.para(line, list_="1. " if m[0].isdigit() else "- ")
        else:
            D.para(line, center=st["c"])
        line.clear()
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "{":
            flush()
            stack.append(g)
            g = _Group(g)
            i += 1
            if g.dest == "styles":
                g.dest, g.name, g.sn, g.sl = "style", "", 0, 0
            continue
        if c == "}":
            flush()
            was, g = g, stack.pop() if stack else g
            if was.dest == "style" and g.dest == "styles":
                m = rx(r"^\s*(?:heading|titre|überschrift) (\d)", "i").match(was.name)
                if m or was.sl:
                    heads[was.sn] = int(m[1]) if m else was.sl
            if was.dest == "title" and g.dest != "title":
                D.name, st["info"] = trim(st["info"]), ""
            if was.dest == "author" and g.dest != "author":
                D.author, st["info"] = trim(st["info"]), ""
            if was.note and not g.note:
                D.notes[was.note[0]] = trim(rx(r"\s*\n\s*").sub(" ", inline(was.note[1])))
            i += 1
            continue
        if c in "\r\n":
            i += 1
            continue
        if c != "\\":
            if st["skip"]:
                st["skip"] -= 1
                i += 1
                continue
            m = _PLAIN.match(s, i)
            flush()
            if m[0].isascii():
                add(m[0])
            else:
                bytes_.extend(m[0].encode("latin-1", "replace"))
            i = m.end()
            continue
        w = _WORD.match(s, i, i + 60)
        if not w:
            i += 1
            continue
        i = w.end()
        if w[3]:
            if st["skip"]:
                st["skip"] -= 1
            else:
                bytes_.append(int(w[3], 16))
            continue
        flush()
        if w[4]:
            y = w[4]
            if y == "~":
                add(NB)
            elif y == "_":
                add("\u2011")
            elif y == "*":
                g.star = True
            elif y in "\\{}":
                if st["skip"]:
                    st["skip"] -= 1
                else:
                    add(y)
            elif y in "\r\n":
                end()
            continue
        k, v = w[1], None if w[2] is None else int(w[2])
        on = v != 0
        if g.star:
            g.star = False
            if k not in ("shppict", "listtext", "pntext"):
                g.skip = True
                if k != "cs":
                    g.dest = "none"
                D.remarks += k == "annotation"
                continue
        if k in _SKIP:
            g.skip, g.dest = True, "none"
        elif k == "stylesheet":
            g.skip, g.dest = True, "styles"
        elif k == "info":
            g.skip, g.dest = True, "info"
        elif g.dest == "info" and k in ("title", "author"):
            g.dest, st["info"] = k, ""
        elif g.dest == "info" and k in ("creatim", "revtim", "printim", "operator", "company", "subject", "keywords", "doccomm", "comment"):
            g.dest = "none"
        elif k in ("pict", "object"):
            D.pics += not g.skip
            g.skip, g.dest = True, "none"
        elif k in ("listtext", "pntext"):
            g.dest, st["list"] = "list", ""
        elif k == "footnote" and not g.skip:
            st["notes"] += 1
            line.append(Seg(f"[^r{st['notes']}]", raw=True))
            g.note = (f"r{st['notes']}", [])
            g.b = g.i = g.x = False
        elif k == "ansicpg":
            st["page"] = _PAGES.get(v, f"cp{v}")
        elif k == "mac":
            st["page"] = "mac-roman"
        elif k == "uc":
            g.uc = v or 0
        elif k == "u":
            code = (v or 0) + 65536 if (v or 0) < 0 else v or 0
            if 0xD800 <= code < 0xDC00:                   # the first half of an emoji: with the second
                st["high"] = code
            elif 0xDC00 <= code < 0xE000 and st["high"]:
                add(chr(0x10000 + ((st["high"] - 0xD800) << 10) + code - 0xDC00))
                st["high"] = ""
            else:
                add(chr(code) if code < 0x110000 else "\ufffd")
            st["skip"] = g.uc
        elif k in ("par", "sect"):
            if g.note:
                g.note[1].append(Seg(" "))
            elif not g.skip:
                end()
                if k == "sect":
                    D.add("page")
        elif k == "line":
            add("\n")
        elif k == "page":
            if line:
                end()
            D.add("page")
        elif k == "pard":
            st["l"], st["c"], st["s"] = 0, False, 0
        elif k == "plain":
            g.b = g.i = g.x = False
        elif k == "b":
            g.b = on
        elif k in ("i", "ul"):
            g.i = on
        elif k == "ulnone":
            g.i = False
        elif k == "strike":
            g.x = on
        elif k == "v":
            g.skip = on
        elif k == "qc":
            st["c"] = True
        elif k in ("ql", "qr", "qj"):
            st["c"] = False
        elif k == "s":
            if g.dest == "style":
                g.sn = v
            else:
                st["s"] = v
        elif k == "outlinelevel":
            if g.dest == "style":
                g.sl = (v or 0) + 1
            else:
                st["l"] = v + 1 if v is not None and v < 9 else 0
        elif k in _TYPED:
            add(_TYPED[k])
    flush()
    if any(trim(x.s) for x in line):
        end()
    return D


# ---- a Scrivener project: its binder gives the parts, the chapters, the scenes and their summaries ------------------------------------------------
def _scriv(files):
    """files: [(name, read())]"""
    top = next(f for f in files if f[0].lower().endswith(".scrivx"))
    root = re.sub(r"[^/]*\Z", "", top[0])
    by = {n[len(root):].lower(): read_ for n, read_ in files if n.startswith(root)}

    def get(*names):
        for name in names:
            f = by.get(name.lower())
            if f:
                return f()
        return None
    doc, D, count = _xml(top[1]()), Doc(), [0]
    D.name, D.scriv = re.sub(r"\.scrivx\Z", "", top[0].split("/")[-1], flags=re.I), True

    def parts(id_):
        return (get(f"Files/Data/{id_}/content.rtf", f"Files/Docs/{id_}.rtf"), get(f"Files/Data/{id_}/synopsis.txt", f"Files/Docs/{id_}_synopsis.txt"))

    def item(el):
        return {"id": _at(el, "UUID") or _at(el, "ID"), "type": _at(el, "Type") or "", "title": trim(_text(_kid(el, "Title"))), "kids": _kids(_kid(el, "Children"), "BinderItem")}

    def body(data, d):
        if not data:
            return []
        x = rtf(data.decode("latin-1"))
        count[0] += 1
        tag, out = f"s{count[0]}", []
        d.notes.update({tag + n: v for n, v in x.notes.items()})
        d.pics += x.pics
        d.remarks += x.remarks
        for q in x.blocks:
            q.s = re.sub(r"\[\^(r[0-9]+)\]", lambda m: f"[^{tag}{m[1]}]", q.s)
            if q.k != "page":
                out.append(Block("p", s="**" + esc(q.t) + "**", t=q.t) if q.k == "h" else q)
        return out

    def draft(el, depth):
        """depth: how many folders are above it in the draft"""
        x = item(el)
        folder, (text, sum_) = bool(x["kids"]) or "Folder" in x["type"], parts(x["id"])
        bs, sum_ = body(text, D), trim(decode(sum_)) if sum_ else ""
        if folder:
            D.add("h", l=min(6, depth + 1), t=x["title"], sum=sum_)
        if any(q.k == "p" for q in bs) or not folder:
            D.add("scene", t="" if folder else x["title"], sum="" if folder else sum_, top=depth == 0 and not folder)
            D.blocks += bs
        for c in x["kids"]:
            draft(c, depth + 1)

    def cards(el, kind):
        """The folders of characters, of places, of research: each paper becomes a card of the book"""
        x = item(el)
        g = "person" if rx(r"^(characters?|personnages?|figuren|charaktere)$", "i").match(x["title"]) else "place" if rx(r"^(places?|locations?|lieux|orte|schauplätze)$", "i").match(x["title"]) else kind
        if x["type"] == "Text":
            d, (text, sum_) = Doc(), parts(x["id"])
            s, sum_ = "\n\n".join(q.s for q in body(text, d) if q.s), trim(decode(sum_)) if sum_ else ""
            D.pics += d.pics
            s = rx(r"\[\^\w+\]").sub("", s)
            if s or sum_ or g != "research":
                D.cards.append({"kind": g, "title": x["title"], "text": s, "summary": sum_})
        for c in x["kids"]:
            cards(c, g)
    binder = _all(doc, "Binder")
    for el in _kids(binder[0], "BinderItem") if binder else ():
        x = item(el)
        if x["type"] == "DraftFolder":
            for c in x["kids"]:
                draft(c, 0)
        elif x["type"] != "TrashFolder" and not rx(r"^(template sheets|front matter|modèles)", "i").match(x["title"]):
            cards(el, "research")
    return D


# ---- whatever was given ----------------------------------------------------------------------------------------------------------------------------
GOOD = rx(r"\.(docx|docm|dotx|odt|ott|epub|x?html?|rtf|md|markdown|mdown|fountain|txt|text)$", "i")
_OTHER = {"doc": "impOther_doc", "wps": "impOther_doc", "pages": "impOther_pages", "gdoc": "impOther_gdoc", "pdf": "impOther_pdf"}


def _one(name, read_):
    file = name.split("/")[-1]
    ext = file.rsplit(".", 1)[-1].lower()
    if ext in ("docx", "docm", "dotx"):
        D = _docx(read_())
    elif ext in ("odt", "ott", "fodt"):
        D = _odt(read_())
    elif ext == "epub":
        D = _epub(read_())
    elif re.match(r"x?html?\Z", ext):
        D = _html(read_())
    elif ext == "rtf":
        D = rtf(read_().decode("latin-1"))
    elif ext in ("md", "markdown", "mdown", "fountain"):
        D = markdown(decode(read_()))
    elif ext in ("txt", "text"):
        D = plain(decode(read_()))
    else:
        raise Broken(t(_OTHER.get(ext, "impUnknown"), f=file))
    D.file = re.sub(r"\.[^.]+\Z", "", file)
    return D


def natural(name):
    """« chapitre 2 » before « chapitre 10 »"""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"[0-9]+|[^0-9]+", fold(name))]


def read(files):
    """files: [(name with its folder, a function that gives its bytes)]: one manuscript, a chapter per file, a Scrivener project, a zip → one document"""
    fs = []
    for name, read_ in files:
        if name.lower().endswith(".zip"):
            z = Box(read_())
            fs += [(n, lambda n=n, z=z: z.get(n)) for n in z.names]
        else:
            fs.append((name, read_))
    if any(n.lower().endswith(".scrivx") for n, _r in fs):
        return _scriv(fs)
    good = sorted((f for f in fs if GOOD.search(f[0]) and not re.search(r"(^|/)[.~]", f[0])), key=lambda f: natural(f[0]))
    if not good:
        return _one(*fs[0]) if fs else Doc()
    if len(good) == 1:
        return _one(*good[0])
    # a chapter per file: the name of the file is the chapter's when the text has none
    D = Doc()
    D.many = len(good)
    for i, d in enumerate(_one(*f) for f in good):
        tag = f"d{i}"
        D.notes.update({tag + k: v for k, v in d.notes.items()})
        for b in d.blocks:
            if b.s:
                b.s = rx(r"\[\^(\w+)\]").sub(lambda m: f"[^{tag}{m[1]}]" if m[1] in d.notes else m[0], b.s)
        hs = [b for b in d.blocks if b.k == "h"]
        top = min([b.l for b in hs] + [9])
        # one heading at the top of the file: the chapter's; none, or several: the file is the chapter
        one = sum(b.l == top for b in hs) == 1
        for b in hs:
            b.l = min(6, b.l - top + (1 if one else 2))
        if not one:
            d.blocks.insert(0, Block("h", l=1, t=d.title or trim(rx(r"^[\d\s._-]+(?=\D)").sub("", d.file, count=1).replace("_", " "))))
        D.blocks += d.blocks
        D.pics += d.pics
        D.remarks += d.remarks
        D.author, D.language = D.author or d.author, D.language or d.language
    return D


# the language it is written in, from its little words; what the file says when they do not tell (many say English for any text)
_SMALL = {"fr": "le la les et est une des dans que qui il elle pas sur avec", "en": "the and of to was she he in that his her with not you had", "de": "der die und das nicht ein sie er ist den mit von war auf ich",
          "es": "el los las y que en una con por del se no su para", "it": "il che di non un gli per con era della si una sono", "pt": "o os que não uma com ele ela do da em para seu",
          "nl": "de het een en van niet dat hij zij was op te met ik"}


def language(D):
    n = {}
    for w in rx(r"[^\p{L}]+").split(" ".join(b.t for b in [b for b in D.blocks if b.k == "p"][:400]).lower()):
        n[w] = n.get(w, 0) + 1
    best = sorted(((sum(n.get(w, 0) for w in ws.split(" ")), lang) for lang, ws in _SMALL.items()), key=lambda x: -x[0])
    return best[0][1] if best[0][0] > 12 and best[0][0] > best[1][0] * 1.4 else D.language


# ---- the chapters and the scenes -------------------------------------------------------------------------------------------------------------------------
_W1 = ("(?:un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|premier|première|one|two|three|four|five|"
       "six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|"
       "elf|zwölf)")
_NUM = r"(?:\d{1,3}|[ivxlc]{1,7}|" + _W1 + r"(?:[- ](?:et[- ])?" + _W1 + r")*)(?![\p{L}\p{N}])"
_CHAP0 = r"^(?:chapitre|chapter|kapitel|chap\.?|capítulo|capitolo)\s+" + _NUM
CHAP = rx(_CHAP0 + r"\s*(?:[:.—–-]\s*(.*))?$", "i")
CHAPH = rx(_CHAP0 + r"\s*[:.—–-]?\s*(.*)$", "i")
CHAP2 = rx(r"^(?:\d{1,3}\.\s*|(?:erstes|zweites|drittes|viertes|fünftes|sechstes|siebtes|achtes|neuntes|zehntes)\s+)kapitel$", "i")
PART = rx(r"^(?:(?:partie|part|teil|livre|book|buch|tome|parte)\s+" + _NUM + r"|(?:première|deuxième|seconde|troisième|quatrième|cinquième|dernière) partie"
          r"|(?:erster|zweiter|dritter|vierter) teil)\s*(?:[:.—–-]\s*(.*))?$", "i")
ALONE = rx(r"^(?:prologue|épilogue|epilogue|prolog|epilog|avant-propos|préface|preface|vorwort|nachwort|postface|introduction|einleitung|conclusion|interlude|entracte|remerciements"
           r"|acknowledg(?:e)?ments|danksagung)$", "i")
BARE = rx(r"^(?:\d{1,3}|[IVXLC]{1,7})\.?$")


def title(s):
    """« Chapitre 3 : Le départ » → « Le départ »; « Chapitre 3 » → "" (the book numbers its chapters itself)"""
    s = trim(s or "")
    m = CHAPH.match(s) or PART.match(s)
    if m:
        return trim(m[1] or "")
    if BARE.match(s) or CHAP2.match(s):
        return ""
    return head(rx(r"\s+").sub(" ", rx(r"^(?:\d{1,3}|[IVX]|[IVXLC]{2,7})\s*[.):–—-]\s+(?=\S)").sub("", s, count=1)), 200)


class Ways:
    """Where the chapters may begin, and where a scene may be cut: [(value, how many)], and the best guess"""
    __slots__ = ("chapters", "scenes", "title", "chapter", "scene")


def _said_as(b):
    return CHAP.match(b.t) or CHAP2.match(b.t) or PART.match(b.t) or ALONE.match(b.t)


def ways(D):
    hs, words, gaps, seps, pages, ps, in_text, plain_, bare = {}, 0, 0, 0, 0, 0, False, 0, 0
    last_p = max((i for i, b in enumerate(D.blocks) if b.k == "p"), default=-1)
    follow, after = [None] * len(D.blocks), None                       # the next block that is not an empty line
    for i in range(len(D.blocks) - 1, -1, -1):
        follow[i] = after
        if D.blocks[i].k != "gap":
            after = D.blocks[i]
    for i, b in enumerate(D.blocks):
        if b.k == "h":
            hs[b.l] = hs.get(b.l, 0) + 1
            in_text = False
        elif b.k == "p":
            ps += 1
            in_text = True
            if size(b.t) < 90 and not b.li and _said_as(b):
                words += 1
                plain_ += 1
            elif BARE.match(b.t):
                bare += 1
                plain_ += 1
        elif b.k == "sep":
            seps += 1
        elif b.k == "gap":
            if in_text and follow[i] is not None and follow[i].k == "p" and D.blocks[i - 1].k != "gap":
                gaps += 1
        elif b.k == "page" and i and i < last_p:
            pages += 1
    ls, w = sorted(hs), Ways()
    top, w.chapters, w.scenes, w.title = ls[0] if ls else None, [], [], None
    if words < 1 or words + bare < 2:
        plain_ = 0
    if words == 0 and bare > 2:
        plain_ = bare
    # a single heading of the highest level at the very beginning, with others under it, is the title of the book
    if len(ls) > 1 and hs[top] == 1 and not D.scriv and not D.many:
        f = next(i for i, b in enumerate(D.blocks) if b.k == "h")
        h = D.blocks[f]
        if h.l == top and not any(b.k == "p" and len(rx(r"\s+").split(b.t)) > 30 for b in D.blocks[:f]) and not CHAP.match(h.t) and not PART.match(h.t) \
                and not (D.title and fold(D.title) != fold(h.t)):
            w.title = h
            ls.pop(0)
    w.chapters = [(f"h{x}", hs[x]) for x in ls]
    if plain_:
        w.chapters.append(("word", plain_))
    if pages:
        w.chapters.append(("page", pages + 1))
    w.chapters.append(("none", 1))
    best = ls[0] if ls else None
    if len(ls) > 1:
        def called(x, how):
            return sum(b.k == "h" and b.l == x and bool(how.match(b.t)) for b in D.blocks)
        by = next((x for x in ls if called(x, CHAP) >= max(1, hs[x] * .4)), None)
        if by:
            best = by
        elif called(ls[0], PART) >= max(1, hs[ls[0]] * .4) or hs[ls[0]] <= 8 and hs[ls[1]] >= hs[ls[0]] * 3 and _between(D, ls[0]):
            best = ls[1]
    w.chapter = f"h{best}" if best else "word" if plain_ else "page" if pages > 1 else "none"
    if best and plain_ > hs[best] * 2 and plain_ > 3:
        w.chapter = "word"
    under = next((x for x in ls if x > (best or 9)), None)
    binder = sum(b.k == "scene" for b in D.blocks)
    if D.scriv and binder:
        w.scenes.append(("scene", binder))
    if seps:
        w.scenes.append(("sep", seps))
    if under:
        w.scenes.append(("h", hs[under]))
    if gaps:
        w.scenes.append(("gap", gaps))
    w.scenes.append(("none", 0))
    w.scene = w.scenes[0][0]
    if w.scene == "gap" and not gaps < ps * .2:
        w.scene = "none"
    return w


def _between(D, a):
    """Nothing is written between a part and its first chapter: these are parts"""
    after, n = False, 0
    for x in D.blocks:
        if x.k == "h":
            after = x.l == a
        elif x.k == "p" and after:
            n += len(rx(r"\s+").split(x.t))
    return n < 400


class CutScene:
    __slots__ = ("title", "summary", "ps", "text", "words")

    def __init__(self, title="", summary=""):
        self.title, self.summary, self.ps, self.text, self.words = title, summary, [], "", 0


class CutChapter:
    __slots__ = ("title", "scenes", "raw", "before", "summary")

    def __init__(self, title, raw=""):
        self.title, self.scenes, self.raw, self.before, self.summary = title, [], raw, False, ""


class CutPart:
    __slots__ = ("title", "chapters")

    def __init__(self, title):
        self.title, self.chapters = title, []


class Cut:
    """parts, how many words, scenes and chapters; front: what is before the first chapter and was left aside (fronts: its lines)"""

    def __init__(self):
        self.parts, self.words, self.scenes, self.chapters, self.front, self.fronts = [], 0, 0, 0, "", []


def cut(D, chapter, scene, title_block=None):
    lv, B, used = int(chapter[1]) if re.match(r"h[0-9]\Z", chapter) else 0, Cut(), set()
    part = chap = sc = None
    fresh = False
    last_p = max((i for i, b in enumerate(D.blocks) if b.k == "p"), default=-1)

    def to_part(s):
        nonlocal part, chap, sc
        part, chap, sc = CutPart(s), None, None
        B.parts.append(part)

    def to_chap(s, raw=""):
        nonlocal chap, sc, fresh
        if part is None:
            to_part("")
        chap, sc, fresh = CutChapter(s, raw), None, True
        part.chapters.append(chap)

    def to_scene(**o):
        nonlocal sc
        if chap is None:
            to_chap("")
            chap.before = True
        if sc is not None and not sc.ps and not sc.title and not sc.summary:
            for k, v in o.items():
                setattr(sc, k, v)
            return
        sc = CutScene(**o)
        chap.scenes.append(sc)

    def put(b):
        nonlocal fresh
        if sc is None:
            to_scene()
        sc.ps.append(b)
        fresh = False

    def part_or_chapter(b):
        return PART.match(b.t) and not CHAP.match(b.t)
    if chapter == "none":
        to_chap("")
        fresh = False
    for i, b in enumerate(D.blocks):
        if b is title_block:
            continue
        if b.k == "h":
            if lv and b.l < lv:
                to_part(title(b.t) or ("" if PART.match(b.t) or CHAP.match(b.t) else b.t))
                part.title = part.title or b.t
            elif lv and b.l == lv:
                if fresh and chap and not chap.title and not chap.scenes and chap.raw and not CHAP.match(b.t) and not BARE.match(b.t) and not PART.match(b.t):
                    chap.title = title(b.t)
                elif part_or_chapter(b):
                    to_part(title(b.t) or b.t)
                else:
                    to_chap(title(b.t), b.t)
                    chap.summary = b.sum or chap.summary
            elif scene == "h" and lv and b.l > lv:
                to_scene(title=title(b.t) or b.t)
                fresh = False
            elif scene == "h" and not lv:
                to_scene(title=b.t)
            elif b.t:
                put(Block("p", s="**" + esc(b.t) + "**", t=b.t))
            continue
        if b.k == "scene":
            if b.top and lv != 0 and scene == "scene":
                to_chap(b.t)
                to_scene(summary=b.sum)
            elif scene == "scene":
                to_scene(title=b.t, summary=b.sum)
            elif sc is not None and sc.ps:
                sc.ps.append(Block("sep"))
            fresh = False
            continue
        if b.k == "page":
            if chapter == "page" and i < last_p and not (chap and fresh):
                to_chap("")
            continue
        if b.k == "p" and chapter == "word" and size(b.t) < 90:
            if part_or_chapter(b):
                to_part(title(b.t) or b.t)
                continue
            if CHAP.match(b.t) or CHAP2.match(b.t) or ALONE.match(b.t) or BARE.match(b.t):
                to_chap(title(b.t), b.t)
                continue
            # the title on the line under « Chapitre 3 »
            if fresh and chap and not chap.title and not chap.scenes and b.c and size(b.t) < 70:
                chap.title = b.t
                continue
        if b.k == "p":
            put(b)
        elif b.k == "sep":
            if sc is not None and sc.ps:
                if scene in ("none", "h"):
                    sc.ps.append(Block("sep"))
                else:
                    to_scene()
        elif b.k == "gap" and scene == "gap" and sc is not None and sc.ps:
            to_scene()
    # the title page: a few words before the first chapter, said and not kept as a chapter
    first = B.parts[0].chapters[0] if B.parts and B.parts[0].chapters else None
    if first and first.before and chapter != "none" and sum(len(p.chapters) for p in B.parts) > 1:
        ps = [p for s in first.scenes for p in s.ps]
        tx = trim(" ".join(p.t for p in ps))
        if len(rx(r"\s+").split(tx)) <= 40:
            B.front, B.fronts = tx, [p for p in ps if p.t]
            B.parts[0].chapters.pop(0)
            if not B.parts[0].chapters and not B.parts[0].title:
                B.parts.pop(0)

    for p in B.parts:
        for c in p.chapters:
            for s in c.scenes:
                while s.ps and s.ps[-1].k == "sep":
                    s.ps.pop()
                defs, text = [], "".join(("" if not i else "\n" if b.li and s.ps[i - 1].li else "\n\n") + ("---" if b.k == "sep" else b.s) for i, b in enumerate(s.ps))

                def number(m, defs=defs):
                    k = m[1]
                    if k not in D.notes:
                        return m[0]
                    if k in used:
                        return ""
                    used.add(k)
                    defs.append(f"[^{len(defs) + 1}]: {D.notes[k]}")
                    return f"[^{len(defs)}]"
                text = rx(r"\[\^(\w+)\]").sub(number, text)
                s.text = text + ("\n\n" + "\n".join(defs) if defs else "") + ("\n" if text else "")
                s.words = M.count(text)[0]
                B.words += s.words
            c.scenes = [s for s in c.scenes if s.text or s.title or s.summary]
            if c.summary and c.scenes and not c.scenes[0].summary:
                c.scenes[0].summary = c.summary
            B.scenes += len(c.scenes)
            B.chapters += 1
    B.parts = [p for p in B.parts if p.title or p.chapters]
    return B


def guess_title(D, w, B):
    """What the book is called, from what the file says of itself"""
    named = D.title or (w.title.t if w.title else "") or (B.fronts[0].t if B.fronts else "") or D.name or ("" if D.many else D.file) or ""
    return head(rx(r"\s+").sub(" ", rx(r"\.(docx?|odt|rtf|epub|txt|md|html?)$", "i").sub("", named)), 200)
