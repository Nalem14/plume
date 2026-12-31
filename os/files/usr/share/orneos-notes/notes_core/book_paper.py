"""The paper: the book set in pages by Qt's own text engine (js/livre-paper.js does it with the browser's). A chapter is laid out once in a column as wide as the page; its lines
are kept as they fell: a page is a list of lines, so what is shown and what is saved as a PDF are the same pages, line for line. Two lines at least of a paragraph on each
side of a page, notes at the foot, chapters on the right-hand page, folios, running heads. A chapter that did not change is not set again. Everything is counted in CSS pixels
(96 an inch), and drawn FINE times larger so that no letter is rounded to a pixel."""
import math
import re
import unicodedata
from collections import OrderedDict

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen, QTextCharFormat, QTextLayout, QTextOption

from notes_core import book_press as P
from notes_core.book_epub import picture_key
from notes_core.book_js import rx, trim
from qtext import units

MM, PT, FINE = 96 / 25.4, 96 / 72, 16
FONTS = {"literata": ("Literata",), "georgia": ("Georgia", "Gelasio"), "times": ("Times New Roman", "Liberation Serif", "Tinos", "Nimbus Roman", "Times"), "garamond": ("EB Garamond", "Garamond", "Apple Garamond", "Adobe Garamond Pro"),
         "palatino": ("Palatino Linotype", "Palatino", "Book Antiqua", "URW Palladio L", "P052"), "baskerville": ("Baskerville", "Libre Baskerville", "Baskerville Old Face")}
NAMES = {"literata": "Literata", "georgia": "Georgia", "times": "Times New Roman", "garamond": "Garamond", "palatino": "Palatino", "baskerville": "Baskerville"}
SHY = "\u00ad"
_have = {}


def family(name):
    """The one this computer really has, « » without any"""
    if name not in _have:
        there = set(QFontDatabase.families())
        _have[name] = next((f for f in FONTS.get(name, ()) if f in there), "")
    return _have[name]


def fonts():
    return [k for k in FONTS if family(k)]


# ---- the page: its size, its margins, how many lines it holds -------------------------------------------------------------------------------------------------------------
class Shape:
    def __init__(self, o, kind="book"):
        self.kind, self.single, self.just = kind, kind == "ms", kind != "ms"
        if self.single:
            s, wide = P.SIZES["a4"], o["ms"] == "sheet"
            self.pt, lh, self.font = 12, 12 * PT * (2 if wide else P.num(o["msl"]) or 1.5), "times"
            self.inner = self.outer = 47 if wide else 25
            self.top, self.bottom = (40, 35) if wide else (27, 22)
        else:
            s, k = P.SIZES[o["size"]], {"tight": .82, "large": 1.22}.get(o["margin"], 1)
            self.pt, lh, self.font = o["pt"], o["pt"] * PT * (P.num(o["lead"]) or 1.42), o["font"]
            self.inner, self.outer = max(12.5, s[0] * .135 * k), max(9, s[0] * .108 * k)
            self.top, self.bottom = max(13, s[1] * .088 * k), max(14, s[1] * .098 * k)
        self.lh = P_round(lh * 64) / 64
        self.size, self.w, self.h, self.em = s, s[0] * MM, s[1] * MM, self.pt * PT
        self.col = math.floor(self.w - (self.inner + self.outer) * MM)
        self.lines = math.floor((self.h - (self.top + self.bottom) * MM) / self.lh)
        self.box = self.lines * self.lh


def P_round(x):
    return math.floor(x + .5)


# ---- words cut at the end of a line, for the languages that cut by syllables -----------------------------------------------------------------------------------------------
VOWELS = set("aàâäáãeéèêëiîïíìoôöóòõuùûüúyÿœæ")
_TOGETHER, _WORD = re.compile(r"(?:[bcdfgkptv][rl]|ch|ph|th|gn|qu|gu|sh|ll|rr)\Z"), rx(r"[\p{L}]{7,}")


def syllables(w):
    """Conservative: three letters before and after, never a name, never a doubt"""
    if len(w) < 7 or any(unicodedata.category(c) != "Ll" for c in w):
        return w
    out, last, i = "", 0, 1
    while i < len(w) - 2:
        if w[i - 1] not in VOWELS:
            i += 1
            continue
        j = i
        while j < len(w) and w[j] not in VOWELS:
            j += 1
        if j == i or j >= len(w):
            i += 1
            continue
        k = j - i
        at = i if k == 1 else j - 2 if _TOGETHER.match(w[j - 2:j]) else j - 1
        if w[j] == "u" and w[j - 1] == "q":
            at = min(at, j - 1)
        if at - last < 2 or at < 3 and at != 2 or len(w) - at < 3 or re.match(r"(?:es|ent|e)\Z", w[j:]):
            i = j + 1
            continue
        if at < 2:
            i += 1
            continue
        out += w[last:at] + SHY
        last = at
        i = j + 1
    return out + w[last:]


# ---- what goes in the column: a list of pieces, each made of lines or of one block --------------------------------------------------------------------------------------------
class Piece:
    """runs: [(text, marks, number of a note)]; cls: p | q | li | sub | pre | n | sepl | fig | tab | hd | tr; before, after: empty lines around it; keep: never the last of a page"""
    __slots__ = ("runs", "cls", "text", "before", "after", "keep", "sep", "mark", "v", "first", "cap", "n", "layout", "at", "notes", "data", "no", "hidden", "width", "x", "font", "lh")

    def __init__(self, runs, cls, text=False, before=0, after=0, keep=False, sep="", mark="", v=0, first=False, data=None, no=0):
        self.runs, self.cls, self.text, self.before, self.after, self.keep, self.sep, self.mark, self.v, self.first, self.data, self.no = runs, cls, text, before, after, keep, sep, mark, v, first, data, no
        self.cap, self.n, self.layout, self.at, self.notes, self.hidden, self.width, self.x, self.font, self.lh = "", 1, None, [], [], False, 0, 0, None, 0

    def shown(self):
        """The same one, its white line become a star (at the edge of a page it would not be seen)"""
        p = Piece(self.runs, self.cls, before=self.before, after=self.after, sep=self.sep)
        return p


STYLES = {"em": "i", "i": "i", "strong": "b", "b": "b", "s": "s", "u": "u", "code": "c"}


def _runs(nodes, notes, marks=()):
    """(text, marks, number of the note called there); notes(id) → its number"""
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append((n, marks, 0))
        elif n.t == "br":
            out.append(("\u2028", marks, 0))
        elif n.t == "fn":
            no = notes(n.a["id"]) if notes else 0
            if no:
                out.append((str(no), (*marks, "sup"), no))
        elif n.t != "img":
            k = STYLES.get(n.t)
            inner = tuple(m for m in marks if m != "i") if k == "i" and "i" in marks else (*marks, k) if k and k not in marks else marks
            box = [(("☑ " if n.a["done"] else "☐ "), marks, 0)] if "done" in n.a else []
            out += box + _runs(n.k, notes, inner)
    return out


def pieces(X, g, scenes, notes, no):
    """notes: filled with (number, nodes) of what is called"""
    out, fresh, call, o = [], True, None, X.o

    def number(id_):
        notes.append((len(notes) + 1, call.notes.get(id_, [])))
        return len(notes)

    def text(nodes, cls, **more):
        nonlocal fresh
        runs = _runs(nodes, number)
        if not trim("".join(r[0] for r in runs)):
            for p in _pictures(nodes):
                figure(p, [])
            return
        out.append(Piece(runs, cls, text=True, first=cls == "p" and (fresh or bool(out) and out[-1].cls not in ("p", "pre")), **more))
        fresh = False
        for p in _pictures(nodes):
            figure(p, [])

    def figure(n, caption):
        nonlocal fresh
        out.append(Piece(_runs(caption, number, ("i",)), "fig", before=.5, after=.5, data=(picture_key(call.note, n.a.get("src") or "") if call.note is not None else n.a.get("src"), n.a.get("alt") or "")))
        fresh = True

    def sep(kind):
        nonlocal fresh
        if not out or out[-1].sep:
            return
        blank = kind == "blank"
        p = Piece([], "sepl", before=0 if blank else .5, after=0 if blank else .5, sep="#" if g.kind == "ms" else "* * *" if kind == "stars" else "ornament" if kind == "ornament" else "*")
        p.hidden = blank and g.kind != "ms"
        out.append(p)
        fresh = True

    def walk(nodes, q, level):
        nonlocal fresh
        for n in nodes:
            if isinstance(n, str):
                if trim(n):
                    text([n], q or "p")
            elif n.t == "p":
                text(n.k, q or "p")
            elif re.match(r"h[0-9]\Z", n.t):
                text(n.k, "sub", before=1, keep=True, after=.5)
                fresh = True
            elif n.t == "hr":
                sep(o["sep"])
            elif n.t in ("blockquote", "details") or n.t == "div" and n.a.get("class") == "callout":
                at = len(out)
                walk(n.k, "q", level)
                if len(out) > at:
                    out[at].before = max(out[at].before, .5)
                    out[-1].after = .5
                fresh = True
            elif n.t in ("ul", "ol"):
                start = int(n.a.get("start") or 1)
                for i, li in enumerate(n.k):
                    sub = [x for x in li.k if not isinstance(x, str) and x.t in ("ul", "ol")]
                    own = [x for x in li.k if isinstance(x, str) or x not in sub]
                    mark = ("☑" if li.a["done"] else "☐") if "done" in li.a else f"{start + i}." if n.t == "ol" else "•"
                    if trim(P.text(own)):
                        text(own, "li", mark=mark, v=level + 1, before=.5 if not i and not level else 0)
                    walk(sub, "", level + 1)
                    if not level and i == len(n.k) - 1 and out:
                        out[-1].after = .5
                fresh = True
            elif n.t == "pre":
                text([P.text(n.k)], "pre", before=.5, after=.5)
                fresh = True
            elif n.t == "summary":
                text(n.k, "sub", keep=True)
            elif n.t == "img":
                figure(n, [])
            elif n.t == "figure":
                caption = [x for x in n.k if not isinstance(x, str) and x.t == "figcaption"]
                for p in _pictures(n.k):
                    figure(p, caption[0].k if caption else [])
            elif n.t == "table":
                rows, sizes = [], []
                P.each([n], lambda r: rows.append(r) if r.t == "tr" else None)
                for r in rows:
                    for j, c in enumerate(r.k):
                        if j == len(sizes):
                            sizes.append(4)
                        sizes[j] = max(sizes[j], min(46, len(P.text(c.k))))
                total = sum(sizes) or 1
                for i, r in enumerate(rows):
                    out.append(Piece([], "tab", before=0 if i else .5, after=.5 if i == len(rows) - 1 else 0, keep=not i,
                                     data=[(sizes[j] / total, _runs(c.k, number, ("b",) if c.t == "th" else ()), c.a.get("style") or "") for j, c in enumerate(r.k)]))
                fresh = True
            else:
                walk(n.k, q, level)
    for i, s in enumerate(scenes):
        if i:
            sep(o["sep"])
        call = s
        walk(s.nodes, "", 0)
    if P.num(o["drop"]) and no and g.kind != "ms" and out and out[0].text and out[0].cls == "p" and out[0].first and not out[0].runs[0][1]:
        s = out[0].runs[0][0]
        if rx(r"^\p{L}(?=[\p{L}’'])").match(s):
            out[0].cap = s[0].upper()
            out[0].runs[0] = (s[1:], (), 0)
    return out


def _pictures(nodes):
    out = []
    P.each(nodes, lambda n: out.append(n) if n.t == "img" else None)
    return out


# ---- the lines, as they fall ------------------------------------------------------------------------------------------------------------------------------------------------------
class Setter:
    """Measures the pieces with the fonts of the book; pics: {key: QImage or None}"""

    def __init__(self, X, g, pics):
        self.X, self.g, self.pics = X, g, pics
        self.name = family(g.font) or "Literata"
        self.hyphens = g.just and P.num(X.o["hyph"]) and X.lang in ("fr", "es", "it", "pt")
        self._fonts = {}

    def font(self, size, marks=(), spacing=0.0):
        """size: in CSS px"""
        key = (round(size * FINE), tuple(sorted(marks)), spacing)
        if key not in self._fonts:
            f = QFont("Courier New" if "c" in marks else self.name)
            f.setStyleHint(QFont.StyleHint.Courier if "c" in marks else QFont.StyleHint.Serif)
            f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
            f.setPixelSize(max(1, round(size * FINE * (.88 if "c" in marks else 1))))
            f.setItalic("i" in marks)
            f.setWeight(QFont.Weight.Bold if "b" in marks else QFont.Weight.DemiBold if "d" in marks else QFont.Weight.Normal)
            f.setStrikeOut("s" in marks)
            f.setUnderline("u" in marks)
            if spacing:
                f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing * FINE)
            self._fonts[key] = f
        return self._fonts[key]

    def layout(self, runs, size, width, align=Qt.AlignmentFlag.AlignLeft, indent=0.0, base=(), hyphens=False, cap=0.0, spacing=0.0):
        """The text in lines this wide (CSS px): (QTextLayout, [(from, to) of each line, in the text])"""
        text, formats, at = "", [], 0
        for s, marks, _no in runs:
            if hyphens and "c" not in marks and "sup" not in marks:
                s = _WORD.sub(lambda m: syllables(m[0]), s)
            if not s:
                continue
            n = len(units(s))
            if marks:
                f, r = QTextCharFormat(), QTextLayout.FormatRange()
                f.setFont(self.font(size * (.68 if "sup" in marks else 1), (*base, *[m for m in marks if m != "sup"]), spacing))
                if "sup" in marks:
                    f.setBaselineOffset(46)
                r.start, r.length, r.format = at, n, f
                formats.append(r)
            text += s
            at += n
        out = QTextLayout(text, self.font(size, base, spacing))
        option = QTextOption(align)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        out.setTextOption(option)
        out.setFormats(formats)
        lines, k = [], 0
        out.beginLayout()
        while True:
            line = out.createLine()
            if not line.isValid():
                break
            left = cap if k < 2 and cap else indent if not k else 0.0
            line.setLineWidth(max(20, width - left) * FINE)
            line.setPosition(QPointF(left * FINE, 0))
            lines.append((line.textStart(), line.textStart() + line.textLength()))
            k += 1
        out.endLayout()
        return out, lines

    def measure(self, p):
        """Its lines, or how many it takes"""
        g, em = self.g, self.g.em
        p.lh = g.lh
        if p.text:
            size, x, width, indent, align, base = em, 0.0, g.col, 0.0, Qt.AlignmentFlag.AlignJustify if g.just else Qt.AlignmentFlag.AlignLeft, ()
            if p.cls == "p":
                indent = 0.0 if p.first else 1.35 * em if g.just else 12.5 * MM
            elif p.cls == "q":
                size = .94 * em
                x, width = 1.35 * size, g.col - 2.7 * size
            elif p.cls == "li":
                x, width, align = 1.6 * em * p.v, g.col - 1.6 * em * p.v, Qt.AlignmentFlag.AlignLeft
            elif p.cls == "sub":
                base, align = ("d",), Qt.AlignmentFlag.AlignLeft
            elif p.cls == "pre":
                size, base, align = .98 * em, ("c",), Qt.AlignmentFlag.AlignLeft
            elif p.cls == "n":
                size, p.lh = .82 * em, g.lh * .8
            cap = 0.0
            if p.cap:
                cap = QFontMetricsF(self.font(2.13 * g.lh)).horizontalAdvance(p.cap) / FINE + .06 * 2.13 * g.lh
            p.layout, p.at = self.layout(p.runs, size, width, align, indent, base, bool(self.hyphens) and p.cls in ("p", "q", "n"), cap)
            p.n, p.x, p.width, p.font = max(1, len(p.at)), x, width, self.font(size, base)
            # which note is called on which line
            p.notes, at = [[] for _ in range(p.n)], 0
            for s, _marks, no in p.runs:
                n = len(units(_WORD.sub(lambda m: syllables(m[0]), s) if self.hyphens and p.cls in ("p", "q", "n") and "c" not in _marks and "sup" not in _marks else s))
                if no:
                    p.notes[next((i for i, (a, b) in enumerate(p.at) if a <= at < b), p.n - 1)].append(no)
                at += n
            return p
        if p.cls == "fig":
            image = self.pics.get(p.data[0])
            height = 0.0
            if image is not None and image.width():
                k = min(1, g.col / image.width(), (g.box - 3 * g.lh) / image.height())
                p.width, height = image.width() * k, image.height() * k
            if p.runs:
                p.layout, p.at = self.layout(p.runs, .84 * em, g.col, Qt.AlignmentFlag.AlignHCenter)
                p.font = self.font(.84 * em, ("i",))
            p.x = height
            p.n = max(1, math.ceil((height + len(p.at) * g.lh) / g.lh * 2 - .05) / 2)
        elif p.cls == "tab":
            size, cells = .88 * em, []
            for part, runs, style in p.data:
                w = g.col * part
                align = Qt.AlignmentFlag.AlignRight if "right" in style else Qt.AlignmentFlag.AlignHCenter if "center" in style else Qt.AlignmentFlag.AlignLeft
                cells.append((*self.layout(runs, size, w - size, align), w))
            p.layout, p.font, p.n = cells, self.font(size), max([1, *(len(c[1]) for c in cells)])
        elif p.cls == "hd":
            self._title(p)
        return p

    def _title(self, p):
        """data: (the line above, the title, is it a part)"""
        g, (no, title, part) = self.g, p.data
        k, size = (1, g.em) if g.kind == "ms" else (2, 1.9 * g.em) if part else (1.5, 1.5 * g.em)
        base = () if g.kind == "ms" else ("d",)
        width = g.col
        layout, lines = self.layout([(title, (), 0)], size, width, Qt.AlignmentFlag.AlignHCenter, base=base)
        if len(lines) > 1:                                          # lines of about the same length
            lo, hi = g.col * .3, float(g.col)
            for _ in range(8):
                mid = (lo + hi) / 2
                if len(self.layout([(title, (), 0)], size, mid, base=base)[1]) > len(lines):
                    lo = mid
                else:
                    hi = mid
            width = min(g.col, hi + 1)
            layout, lines = self.layout([(title, (), 0)], size, width, Qt.AlignmentFlag.AlignHCenter, base=base)
        p.layout, p.at, p.width, p.font, p.x = layout, lines, width, self.font(size, base), k
        p.n = len(lines) * k + ((1 if g.kind == "ms" else 2) if no else 0)


class PageOf:
    """One page: put: [(piece, from, to, lines above)], notes: [(piece, from, to)]"""
    def __init__(self):
        self.put, self.notes, self.title, self.plate, self.blank, self.forced = [], [], None, None, False, False
        self.no, self.right, self.folio, self.head, self.sec = 0, True, "", "", ""

    def copy(self):
        p = PageOf()
        p.put, p.notes, p.title, p.plate = self.put, self.notes, self.title, self.plate
        return p


def share(ps, g, head=0.0, notes=()):
    """The pieces shared out between the pages; head: lines kept above the first one (the title)"""
    pages, left, N = [], [], {n.no: n for n in notes}
    cur, used, gap, foot = None, 0.0, 0.0, 0.0

    def room():
        return g.lines - used - foot

    def turn():
        nonlocal cur, used, gap, foot, left
        cur = PageOf()
        used = gap = foot = 0.0
        pages.append(cur)
        l, left = left, []
        for n, at in l:
            put_note(n, at)

    def put_note(n, at):
        """The note in the foot of this page, as much of it as there is place for; the rest opens the next page"""
        nonlocal foot
        free = g.lines - used - foot - (0 if cur.notes else .6)
        fit = min(n.n - at, math.floor(free / .8 + .001))
        if fit < min(2, n.n - at):
            left.append((n, at))
            return
        if not cur.notes:
            foot += .6
        foot += fit * .8
        cur.notes.append((n, at, at + fit))
        if at + fit < n.n:
            left.append((n, at + fit))

    def cost(called):
        return sum(min(N[k].n, 6) * .8 for k in called if k in N)
    turn()
    used = head
    for i, p in enumerate(ps):
        above, empty, nx = max(p.before, gap), not cur.put, ps[i + 1] if i + 1 < len(ps) else None
        if empty:
            above = 0
        if p.sep:
            want = above + 1 + p.after + (min(2, nx.n) if nx and nx.text else 1)
            if empty:
                p = p.shown()
            if want > room() and not empty:
                turn()
                above, p = 0, p.shown()
            cur.put.append((p, 0, 0, above))
            used += above + 1
            gap = p.after
            continue
        if not p.text:
            need = above + p.n + (min(2, nx.n) if p.keep and nx else 0)
            if need > room() and not empty:
                turn()
                above = 0
            cur.put.append((p, 0, 0, above))
            used += above + p.n
            gap = p.after
            continue
        at = 0
        if p.keep and not empty and above + p.n + 2 > room():
            turn()
            above = 0
        while at < p.n:
            fit, h, f, rest, least = 0, 0, 0.0, p.n - at, 3 if p.cap and not at else 2
            while fit < rest:
                c = cost(p.notes[at + fit])
                first = .6 if c and not cur.notes and not f else 0
                if above + h + 1 + f + c + first > room() + .001:
                    break
                h += 1
                f += c + first
                fit += 1
            if fit < rest:
                if rest - fit < 2:
                    fit = rest - 2
                if fit < least:
                    fit = 0
            if not fit:
                if cur.put or cur.notes and len(pages) > 1 and not cur.forced:
                    turn()
                    above = 0
                    if cur.notes:
                        cur.forced = True
                    continue
                fit = max(1, min(rest, math.floor(room())))
            cur.put.append((p, at, at + fit, above))
            used += above + fit
            for k in range(at, at + fit):
                for no in p.notes[k]:
                    if no in N:
                        put_note(N[no], 0)
            at += fit
            above = 0
            if at < p.n:
                turn()
        gap = p.after
    while left:
        turn()
        if not cur.notes:
            break
    return pages


# ---- the whole book ------------------------------------------------------------------------------------------------------------------------------------------------------------------
class Stopped(Exception):
    pass


class Section:
    def __init__(self, side, pages=None, part=None, chapter=None, around="", toc=False):
        self.side, self.pages, self.part, self.chapter, self.around, self.toc, self.start, self.at = side, pages or [], part, chapter, around, toc, False, 0


class Laid:
    """pages, g, first: {key of a chapter: its folio}"""
    def __init__(self, X, pages, g, setter, first):
        self.X, self.pages, self.g, self.setter, self.first = X, pages, g, setter, first


_kept, KEEP = OrderedDict(), 600


def _plate(*lines, kind=""):
    p = PageOf()
    p.plate = (kind, [x for x in lines if x[1]])
    return p


def lay(X, pics, kind="book", contact="", count="", moved=lambda done, of: None, stopped=lambda: False):
    """Every page of X (book_press.book); pics: {key: QImage}"""
    g, single, chapters = Shape(X.o, kind), kind == "ms", X.chapters
    s = Setter(X, g, pics)
    same = (kind, X.lang, tuple(sorted((k, str(v)) for k, v in X.o.items() if k not in ("start", "head", "folio", "toc", "half", "num"))), s.name)

    def section(ps, notes, title):
        sig = (same, _sign(ps), repr([(n, _said(x)) for n, x in notes]), title and title.data)
        hit = _kept.pop(sig, None)
        if hit is None:
            foot = [Piece([(str(n), ("sup",), 0), ("\u2002", (), 0), *_runs(x, None)], "n", text=True, no=n) for n, x in notes]
            for p in [*ps, *foot]:
                if stopped():
                    raise Stopped
                s.measure(p)
            top = 0.0
            if title is not None:
                s.measure(title)
                top = min(g.lines - 6, math.ceil(P_round((.22 if single else .15) * g.lines) + title.n + 2))
            hit = share(ps, g, top, foot)
            if title is not None:
                hit[0].title = (title, max(0, math.floor(top - title.n - 2)))
        _kept[sig] = hit
        if len(_kept) > KEEP:
            _kept.popitem(last=False)
        return [p.copy() for p in hit]

    def heading(c):
        no, title = P.heading(X, c)
        if single:
            no = X.w["chapter"] + P.NB + no if no and X.o["num"] == "number" else no
            title = X.w["chapter"] + P.NB + title if not c.title and X.o["num"] != "word" else title
        return Piece([], "hd", data=(no, title, False))
    secs = []
    if single:
        secs.append(Section("any", [_plate(("up", contact or X.author, count), ("t2", X.title), ("t3", X.subtitle), ("t4", X.author), kind="ms")]))
    else:
        if P.num(X.o["half"]):
            secs.append(Section("right", [_plate(("t1", X.title))]))
        secs.append(Section("right", [_plate(("t0", X.author), ("t2", X.title), ("t3", X.subtitle))]))
        for k, side, how in (("rights", "left", "end"), ("dedication", "right", "ded"), ("epigraph", "right", "epi")):
            if k in X.pages:
                secs.append(Section(side, [_plate((how, X.pages[k]), kind=how)]))
    toc = Section("right", toc=True) if not single and X.o["toc"] != "none" and len(chapters) > 1 else None
    if toc and X.o["toc"] == "front":
        secs.append(toc)
    body, tail = [], []
    for p in X.parts:
        if p.title:
            body.append(Section("any" if single else "right", part=p))
        body += [Section("any" if single or X.o["start"] != "right" else "right", chapter=c) for c in p.chapters]
    if body:
        body[0].start = True
    if not single:
        tail = [Section("any", around=k) for k in ("thanks", "bio") if k in X.pages]
        if toc and X.o["toc"] == "end":
            toc.side = "any"
            tail.append(toc)
    todo = body + [x for x in tail if x.around]

    class Around:
        note = None
        notes = {}

        def __init__(self, nodes):
            self.nodes = nodes
    for i, x in enumerate(todo):
        if stopped():
            raise Stopped
        if x.part:
            x.pages = section([], [], Piece([], "hd", data=("", x.part.title, True)))
            x.pages[0].title = (x.pages[0].title[0], math.floor(g.lines * .3))
        else:
            notes = []
            ps = pieces(X, g, x.chapter.scenes if x.chapter else [Around(X.pages[x.around])], notes, x.chapter.no if x.chapter else 0)
            x.pages = section(ps, notes, heading(x.chapter) if x.chapter else Piece([], "hd", data=("", X.w[x.around], False)))
        moved(i + 1, len(todo))
    secs = secs + body + tail
    if toc:
        # the table has as many pages whatever its numbers: set once to know it, then with the right ones
        rows = [(bool(x.part), x.part.title if x.part else P.entry(X, x.chapter), x) for x in body] + [(False, X.w[x.around], x) for x in tail if x.around]

        def table():
            ps = []
            for i, (part, title, x) in enumerate(rows):
                p = Piece([(title, (), 0)], "tr", before=.5 if part and i else 0, keep=part, data=(part, "" if part else str(x.at or "000")))
                w = 0 if part else max(1.6 * g.em, QFontMetricsF(s.font(g.em)).horizontalAdvance(p.data[1]) / FINE)
                p.layout, p.at = s.layout(p.runs, g.em, g.col - w - (0 if part else 2.2 * g.em), base=("d",) if part else ())
                p.n, p.width, p.font, p.lh = max(1, len(p.at)), w, s.font(g.em, ("d",) if part else ()), g.lh
                ps.append(p)
            title = s.measure(Piece([], "hd", data=("", X.w["toc"], False)))
            top = min(g.lines - 6, math.ceil(P_round(.15 * g.lines) + title.n + 2))
            out = share(ps, g, top)
            out[0].title = (title, max(0, math.floor(top - title.n - 2)))
            return out
        toc.pages = table()
        _number(X, secs, single)
        for x in body + tail:
            if x is not toc:
                x.at = x.pages[0].no
        toc.pages = table()
    pages = _number(X, secs, single)
    return Laid(X, pages, g, s, {x.chapter.key: x.pages[0].no for x in body if x.chapter})


def _said(nodes):
    return [n if isinstance(n, str) else (n.t, n.a.get("id") or n.a.get("src") or n.a.get("href") or n.a.get("done") or "", _said(n.k)) for n in nodes]


def _sign(ps):
    return tuple((tuple(p.runs), p.cls, p.before, p.after, p.keep, p.sep, p.hidden, p.mark, p.v, p.first, p.cap, repr(p.data)) for p in ps)


def _number(X, secs, single):
    """The blank pages that put a chapter on the right, the folios, the running heads"""
    out, shown, o = [], False, X.o
    last = (trim(X.author).split() or [""])[-1]
    for s in secs:
        if not single and (s.side == "right" and len(out) % 2 or s.side == "left" and not len(out) % 2):
            p = PageOf()
            p.blank, p.no, p.right = True, len(out) + 1, not len(out) % 2
            out.append(p)
        shown = shown or s.start
        for i, p in enumerate(s.pages):
            p.no = len(out) + 1
            p.right, p.folio, p.head = single or bool(p.no % 2), "", ""
            if single:
                if p.no > 1:
                    p.head = " / ".join(str(x) for x in (last, X.title, p.no) if x)
            elif shown and not p.plate:
                p.folio = "" if o["folio"] == "none" or s.part else str(p.no)
                if i or not p.title:
                    named = o["head"] == "chapter"
                    p.head = "" if o["head"] == "none" else ((s.chapter.title or P.entry(X, s.chapter)) if named and s.chapter else X.title) if p.right else X.title if named else X.author or X.title
            p.sec = s.chapter.key if s.chapter else ""
            out.append(p)
    if not single and len(out) % 2:
        p = PageOf()
        p.blank, p.no, p.right = True, len(out) + 1, False
        out.append(p)
    return out


# ---- drawn --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
INK = QColor(0, 0, 0)


class Pen:
    """Draws a page in CSS px on a painter already scaled for them"""

    def __init__(self, laid, painter):
        self.R, self.g, self.s, self.p = laid, laid.g, laid.setter, painter
        painter.scale(1 / FINE, 1 / FINE)
        painter.setPen(INK)

    def base(self, font, lh):
        """Where the letters stand in a line of this height (as a browser centres them)"""
        m = QFontMetricsF(font)
        return (lh * FINE - m.ascent() - m.descent()) / 2

    def line(self, layout, i, x, y, font, lh):
        z = layout.lineAt(i)
        z.draw(self.p, QPointF(x * FINE, y * FINE + self.base(font, lh) + QFontMetricsF(font).ascent() - z.ascent()))

    def text(self, s, x, y, w, size, lh, align=Qt.AlignmentFlag.AlignHCenter, marks=(), spacing=0.0):
        """Some words on lines of their own → the height taken"""
        layout, lines = self.s.layout([(s, (), 0)], size, w, align, base=marks, spacing=spacing)
        f = self.s.font(size, marks, spacing)
        for i in range(len(lines)):
            self.line(layout, i, x, y + i * lh, f, lh)
        return len(lines) * lh

    def rule(self, x, y, w, thick=.5):
        self.p.fillRect(QRectF(x * FINE, y * FINE, w * FINE, thick * FINE), INK)

    def page(self, page):
        g = self.g
        x, top = (g.inner * MM if page.right else g.w - g.inner * MM - g.col), g.top * MM
        if page.blank:
            return
        if page.head:
            size, ms = (.92 if g.kind == "ms" else .8) * g.em, g.kind == "ms"
            f = self.s.font(size, () if ms else ("i",))
            s = QFontMetricsF(f).elidedText(page.head, Qt.TextElideMode.ElideRight, g.col * FINE)
            self.text(s, x, (12 if ms else g.top * .5) * MM, g.col, size, g.lh, Qt.AlignmentFlag.AlignRight if ms else Qt.AlignmentFlag.AlignHCenter, () if ms else ("i",))
        if page.folio:
            outer = self.R.X.o["folio"] == "outer"
            self.text(page.folio, x, top + g.box + min(g.lh, (g.h - top - g.box) * .3), g.col, .86 * g.em, g.lh, (Qt.AlignmentFlag.AlignRight if page.right else Qt.AlignmentFlag.AlignLeft) if outer else Qt.AlignmentFlag.AlignHCenter)
        if page.plate:
            self.plate(page.plate, x, top)
            return
        y = top
        if page.title:
            y += self.title(*page.title, x, top)
        for p, a, b, above in page.put:
            y += above * g.lh
            y += self.piece(p, a, b, x, y)
        if page.notes:
            height = .6 * g.lh + sum((b - a) * g.lh * .8 for _p, a, b in page.notes)
            y = top + g.box - height + .25 * g.lh
            self.rule(x, y, 4 * g.em, .6)
            y += .35 * g.lh
            for p, a, b in page.notes:
                y += self.piece(p, a, b, x, y)

    def title(self, p, above, x, y):
        """→ the height kept for it above the first line"""
        g, (no, _title, part) = self.g, p.data
        at = y + above * g.lh
        if no:
            ms = g.kind == "ms"
            self.text(no, x, at, g.col, g.em * (1 if ms else 1.05), g.lh, spacing=0 if ms else .06 * g.em)
            at += g.lh * (1 if ms else 2)
        lh = p.x * g.lh
        for i in range(len(p.at)):
            self.line(p.layout, i, x + (g.col - p.width) / 2, at + i * lh, p.font, lh)
        top = min(g.lines - 6, math.ceil(P_round((.22 if g.kind == "ms" else .15) * g.lines) + p.n + 2))
        return (above + p.n + 2 if part else top) * g.lh

    def piece(self, p, a, b, x, y):
        g = self.g
        if p.text:
            if p.mark and not a:
                f = self.s.font(g.em)
                self.p.setFont(f)
                self.p.drawText(QPointF((x + 1.6 * g.em * (p.v - 1) + .35 * g.em) * FINE, y * FINE + self.base(f, g.lh) + QFontMetricsF(f).ascent()), p.mark)
            if p.cap and not a:
                f = self.s.font(2.13 * g.lh)
                m, one = QFontMetricsF(f), self.s.font(g.em)
                # it stands on the second line
                self.p.setFont(f)
                self.p.drawText(QPointF(x * FINE, (y + g.lh) * FINE + self.base(one, g.lh) + QFontMetricsF(one).ascent()), p.cap)
                del m
            for i in range(a, b):
                self.line(p.layout, i, x + p.x, y + (i - a) * p.lh, p.font, p.lh)
            return (b - a) * p.lh
        if p.sep:
            if not p.hidden:
                if p.sep == "ornament":
                    self.ornament(x + g.col / 2, y + g.lh / 2)
                else:
                    self.text(p.sep, x, y, g.col, g.em, g.lh)
            return g.lh
        if p.cls == "fig":
            image = self.s.pics.get(p.data[0])
            if image is not None and p.width:
                self.p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                self.p.drawImage(QRectF((x + (g.col - p.width) / 2) * FINE, y * FINE, p.width * FINE, p.x * FINE), image)
            elif p.data[1]:
                self.text(f"[{p.data[1]}]", x, y, g.col, .84 * g.em, g.lh, marks=("i",))
            for i in range(len(p.at)):
                self.line(p.layout, i, x, y + p.x + i * g.lh, p.font, g.lh)
        elif p.cls == "tab":
            self.rule(x, y, g.col)
            at = x
            for layout, lines, w in p.layout:
                for i in range(len(lines)):
                    self.line(layout, i, at + .44 * g.em, y + i * g.lh, p.font, g.lh)
                at += w
        elif p.cls == "tr":
            part, no = p.data
            for i in range(len(p.at)):
                self.line(p.layout, i, x, y + i * g.lh, p.font, g.lh)
            if not part:
                low, f = y + (len(p.at) - 1) * g.lh, p.font
                m = QFontMetricsF(f)
                self.text(no, x + g.col - p.width, low, p.width, g.em, g.lh, Qt.AlignmentFlag.AlignRight)
                a_, z = x + p.layout.lineAt(len(p.at) - 1).naturalTextWidth() / FINE + .5 * g.em, x + g.col - m.horizontalAdvance(no) / FINE - .5 * g.em
                step, dot = .5 * g.em, z
                self.p.setFont(f)
                while dot - step > a_:
                    dot -= step
                    self.p.drawText(QPointF(dot * FINE, low * FINE + self.base(f, g.lh) + m.ascent()), ".")
        return p.n * g.lh

    def ornament(self, x, y):
        path, k = QPainterPath(), 3.2 * self.g.em / 64 * FINE
        for a, b in (((-30, 0), (-10, 0)), ((10, 0), (30, 0))):
            path.moveTo(*[v * k for v in a])
            path.lineTo(*[v * k for v in b])
        path.moveTo(0, -4.4 * k)
        for a in ((4.4, 0), (0, 4.4), (-4.4, 0), (0, -4.4)):
            path.lineTo(a[0] * k, a[1] * k)
        self.p.save()
        self.p.translate(x * FINE, y * FINE)
        self.p.strokePath(path, QPen(QBrush(INK), k))
        self.p.restore()

    def plate(self, plate, x, top):
        """What a page of its own holds: the title, the rights…"""
        g, (kind, lines) = self.g, plate
        if kind in ("end", "ded", "epi"):
            self.words(kind, lines[0][1], x, top)
            return
        y = top
        if kind == "ms":
            up = next((z for z in lines if z[0] == "up"), None)
            lh = 1.35 * g.em
            if up:
                for s, side in ((up[1], Qt.AlignmentFlag.AlignLeft), (up[2], Qt.AlignmentFlag.AlignRight)):
                    for i, one in enumerate(str(s or "").split("\n")):
                        self.text(one, x, top + i * lh, g.col, g.em, lh, side)
            y = top + max(1, len(str(up[1] if up else "").split("\n"))) * lh + .3 * g.box
        for name, s, *_ in lines:
            if name == "up":
                continue
            size, lh, above, marks = {"t0": (1.2, 1.3, g.box * .08, ()), "t1": (1.25, 1.3, g.box * .26, ()), "t2": (2.35, 1.16, g.box * .24, ("d",)), "t3": (1.2, 1.35, .96 * g.em, ("i",)), "t4": (1.15, 1.3, g.box * .06, ())}[name] if kind != "ms" else {
                "t2": (1.4, g.lh / g.em / 1.4, 0, ()), "t3": (1, g.lh / g.em, 1.2 * g.em, ()), "t4": (1, g.lh / g.em, 1.2 * g.em, ())}[name]
            y += above
            y += self.text(s, x, y, g.col, size * g.em, size * lh * g.em, marks=marks)

    def words(self, kind, nodes, x, top):
        """The rights at the foot of their page; the dedication and the epigraph on the right of theirs"""
        g = self.g
        size, lh, left, align, base, gap = {"end": (.82, 1.45, 0, Qt.AlignmentFlag.AlignLeft, (), .7), "ded": (1, g.lh / g.em, .3, Qt.AlignmentFlag.AlignRight, ("i",), 0), "epi": (.95, g.lh / g.em / .95, .32, Qt.AlignmentFlag.AlignLeft, (), .5)}[kind]
        size, set_ = size * g.em, []
        lh *= size
        paras = [n for n in nodes if not isinstance(n, str)] or [P.Node("p", {}, nodes)]
        for n in paras:
            runs = _runs([n] if n.t not in ("p", "blockquote") else n.k, None)
            if kind == "ded":
                runs = [(s, tuple(m for m in marks if m != "i"), no) if "i" in marks else (s, (*marks, "i"), no) for s, marks, no in runs]
            if trim("".join(r[0] for r in runs)):
                set_.append(self.s.layout(runs, size, g.col * (1 - left), align))
        height = sum(len(z[1]) * lh for z in set_) + max(0, len(set_) - 1) * gap * size
        y, f = top + (g.box - height if kind == "end" else g.box * .24), self.s.font(size, base)
        for layout, lines in set_:
            for i in range(len(lines)):
                self.line(layout, i, x + g.col * left, y + i * lh, f, lh)
            y += len(lines) * lh + gap * size


def image(laid, at, height):
    """A page as a picture this high"""
    g = laid.g
    k = height / g.h
    out = QImage(max(1, round(g.w * k)), max(1, round(height)), QImage.Format.Format_RGB32)
    out.fill(QColor(255, 255, 255))
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.scale(k, k)
    Pen(laid, p).page(laid.pages[at])
    p.end()
    return out


def pdf(laid, target, title):
    """target: a path or an open QIODevice"""
    g, w = laid.g, QPdfWriter(target)
    w.setResolution(1200)
    w.setPageSize(QPageSize(QSizeF(*g.size), QPageSize.Unit.Millimeter, "", QPageSize.SizeMatchPolicy.ExactMatch))
    w.setPageMargins(QMarginsF(0, 0, 0, 0))
    w.setTitle(title)
    w.setCreator("Orneos")
    if hasattr(w, "setAuthor"):
        w.setAuthor(laid.X.author)
    p = QPainter(w)
    for i, page in enumerate(laid.pages):
        if i:
            w.newPage()
        p.save()
        p.scale(1200 / 96, 1200 / 96)
        Pen(laid, p).page(page)
        p.restore()
    p.end()


__all__ = ["FONTS", "Laid", "NAMES", "Shape", "Stopped", "fonts", "image", "lay", "pdf", "syllables"]
