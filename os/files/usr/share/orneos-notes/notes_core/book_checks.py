"""Reading a text without any AI: js/livre-checks.js in Python (os/tests/notes/booktwin.py compares them, names of the findings included: what one
says to be as wanted on the web is known here). Finding again in a file a passage quoted by someone (Ornis, a reader, a corrected Word
file), whatever happened to its quotes, dashes and spaces; correcting it there, and only there; and what can be counted here: words that
come back, rhythm, typography, the order of the book.

Places in a text are Qt's (qtext.py: an emoji is two), as in the editor."""
import math
import re

from notes_core import book_md as md, book_model as M, book_text as T, book_time as Z
from notes_core.book_js import SPACE_SET, rounded, rx, size, trim
from notes_core.book_strings import STOP
from notes_core.book_time import cap, nb, t, tn
from qtext import units, whole

# ---- a passage, found again ------------------------------------------------------------------------------------------------
SAME = {"’": "'", "‘": "'", "‚": "'", "‹": "'", "›": "'", "«": '"', "»": '"', "“": '"', "”": '"', "„": '"', "—": "-", "–": "-", "‑": "-", "−": "-",
        "œ": "oe", "Œ": "OE", "ﬁ": "fi", "ﬂ": "fl", "…": "..."}
_ESCAPED = frozenset("\\`*_{}[]()#+-.!|~=<>")
_REF = rx(r"\[\^[^\]\n]{1,80}\](?!:)")
_LINK = rx(r"\[[^\]\n]*\]\(")
_TARGET = rx(r"\]\([^)\n]*\)")
_TAG = rx(r"(?:<!--[\s\S]*?-->|<\/?[a-zA-Z][^>\n]{0,300}>)")
_LETTER = rx(r"[\p{L}\p{N}]")


def _seen(raw):
    """(letters, places): the letters of a file as they are read, without its spaces nor its marks, each with its place in the file"""
    s, at, i, n = [], [], 0, len(raw)
    while i < n:
        c = raw[i]
        if c in SPACE_SET or c == "\u00ad" or c == "\u200b":
            i += 1
            continue
        if c == "\\" and raw[i + 1:i + 2] in _ESCAPED and i + 1 < n:
            x = SAME.get(raw[i + 1], raw[i + 1])
            s.append(x)
            at += [i + 1] * len(x)
            i += 2
            continue
        if c == "[":
            m = _REF.match(raw, i, i + 90)
            if m:
                i = m.end()
                continue
            if _LINK.match(raw, i, i + 600):
                i += 1
                continue
        elif c == "]":
            m = _TARGET.match(raw, i, i + 900)
            if m:
                i = m.end()
                continue
        elif c == "<":
            m = _TAG.match(raw, i, i + 2000)
            if m:
                i = m.end()
                continue
        elif c == "*" or c == "`" or c == "~" and raw[i + 1:i + 2] == "~" or c == "_" and not (
                i and _LETTER.match(raw[i - 1]) and _LETTER.match(raw[i + 1:i + 2])):
            i += 1
            continue
        x = SAME.get(c, c)
        s.append(x)
        at += [i] * len(x)
        i += 1
    return "".join(s), at


def flat(s):
    return _seen(units(str(s or "")))[0]


class Place:
    __slots__ = ("from_", "to", "i", "n", "near", "cut")

    def __init__(self, from_, to, i, n, near=False):
        self.from_, self.to, self.i, self.n, self.near, self.cut = from_, to, i, n, near, False


_CUT = rx(r"^\s*(?:…|\.\.\.|\[…\])|(?:…|\.\.\.|\[…\])\s*$")
_last = ["", ("", [])]


def _uncut(s):
    return _CUT.sub("", _CUT.sub("", s, count=1), count=1)


def _find(letters, at, q, start):
    if len(q) < 2:
        return None
    i = letters.find(q, start)
    if i < 0:
        low = letters.lower()
        i = low.find(q.lower(), start) if len(low) == len(letters) else -1
    if i >= 0:
        return Place(at[i], at[i + len(q) - 1] + 1, i, len(q))
    # a word or two changed since, or by who quotes it: its beginning and its end, not far from each other
    if len(q) < 40:
        return None
    k = min(22, len(q) // 3)
    i = letters.find(q[:k], start)
    if i < 0:
        return None
    j = letters.find(q[-k:], i + k)
    return Place(at[i], at[j + k - 1] + 1, i, j + k - i, True) if j >= 0 and abs(j + k - i - len(q)) < max(12, len(q) * .25) else None


def locate(raw, quote, from_=0):
    """Where a quote is in a Markdown text, or None. The text as it is, then whatever its capitals, then by its two ends"""
    raw, quote, start = units(str(raw or "")), units(str(quote or "")), 0
    if raw != _last[0]:
        _last[0], _last[1] = raw, _seen(raw)
    letters, at = _last[1]
    while from_ and start < len(at) and at[start] < from_:
        start += 1
    f = _find(letters, at, _seen(quote)[0], start)
    if f is None and _CUT.search(quote):
        f = _find(letters, at, _seen(_uncut(quote))[0], start)
        if f:
            f.cut = True
    return f


def _tokens(s):
    """[(letters, from, to)] of the words, their letters as they are read in the whole text (« ~~ » or a link are nothing there)"""
    out, i, k, (letters, at) = [], 0, 0, _seen(s)
    for w in md.words(whole(s)):
        w = size(w)
        i += w
        a = k
        while k < len(at) and at[k] < i:
            k += 1
        if k > a:
            out.append((letters[a:k], i - w, i))
    return out


def _spaced(gap, want, was):
    """The gap of the file, with a space or without when that is what changes (« and » have theirs, whatever the quote says)"""
    ask = any(c in SPACE_SET for c in want)
    if ask == any(c in SPACE_SET for c in was) or ask == any(c in SPACE_SET for c in gap):
        return gap
    return gap + want if ask else _bare(gap)


def _bare(s):
    return "".join(c for c in s if c not in SPACE_SET)


def _blank(s):
    return any(c in SPACE_SET for c in s)


_GAP = rx(r"^(\S*)(\s*)([\s\S]*)$")


def swap(raw, quote, fix, near=False, from_=0):
    """The text with this passage corrected: only the words that differ are touched, italics and comments stay. None when it is not there any more"""
    f = locate(raw, quote, from_)
    if f is None or f.near and not near:
        return None
    raw, quote, fix = units(raw), units(str(quote)), units(str(fix or ""))
    if not fix:
        a, b = f.from_, f.to
        after = raw[b:b + 1]
        if raw[a - 1:a] in (" ", "\u00a0") and a and (not after or after in SPACE_SET or after in ".,;:!?…"):
            a -= 1
        elif after == " ":
            b += 1
        return whole(raw[:a] + raw[b:])
    if f.cut:
        quote, fix = _uncut(quote), _uncut(fix)
    fix = trim(fix)
    if f.near:
        return whole(raw[:f.from_] + fix + raw[f.to:])
    # the words alone are compared; between them, the spaces asked for, and the marks of the file
    map_, x, y, i, j, place, hs, h = _seen(raw)[1], _tokens(quote), _tokens(fix), 0, 0, f.i, [], None
    spans = []
    for sign, _a, _b in x:
        spans.append((place, place + len(sign)))
        place += len(sign)
    for op, v in md.diff([w[0] for w in x], [w[0] for w in y]):
        k = len(v)
        if op == "=":
            i, j, h = i + k, j + k, None
            continue
        if h is None:
            h = [i, i, j, j]
            hs.append(h)
        if op == "-":
            i += k
            h[1] = i
        else:
            j += k
            h[3] = j
    for i, i2, j, j2 in reversed(hs):
        A = map_[spans[i - 1][1] - 1] + 1 if i else f.from_
        B = map_[spans[i2][0]] if i2 < len(x) else f.to
        text = fix[y[j][1]:y[j2 - 1][2]] if j < j2 else ""
        before = fix[y[j - 1][2]:y[j][1] if j < len(y) else len(fix)] if j else ""
        after = fix[y[j2 - 1][2] if j2 else 0:y[j2][1]] if j2 < len(y) else ""
        if i < i2:
            left, right = raw[A:map_[spans[i][0]]], raw[map_[spans[i2 - 1][1] - 1] + 1:B]
            if text:
                text = (_spaced(left, before, quote[x[i - 1][2]:x[i][1]]) if i and j else left) + text \
                    + (_spaced(right, after, quote[x[i2 - 1][2]:x[i2][1]]) if i2 < len(x) and j2 < len(y) else right)
            elif not i or not j or i2 >= len(x) or not _blank(before):
                text = _bare(left + right)
            else:
                text = _bare(left) + right if "\n" in right or not _blank(left) else left + _bare(right)
        else:
            m = _GAP.match(raw[A:B])
            text = m[1] + ((m[2] or before) if _blank(before) else "") + text + ((m[2] or after) if _blank(after) else "") + m[3]
        raw = raw[:A] + text + raw[B:]
    return whole(raw)


def name_of(*parts):
    """A short name for a finding: the same one gives the same"""
    a = 5381
    for c in reversed("|".join(flat(x) for x in parts)):
        a = ((a * 33) & 0xFFFFFFFF) ^ ord(c)
    out = ""
    while True:
        a, r = divmod(a, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
        if not a:
            return "c" + out


# ---- a scene, read once per state of its text --------------------------------------------------------------------------------
class Word:
    __slots__ = ("w", "i", "n", "cap")

    def __init__(self, w, i, n, cap_):
        self.w, self.i, self.n, self.cap = w, i, n, cap_


class Line:
    __slots__ = ("t", "ws", "n", "said")


_WORDS = rx(r"[\p{L}\p{N}]+(?:-[\p{L}\p{N}]+)*")
_UPPER = rx(r"\p{Lu}")
_BEFORE = SPACE_SET + "«“„\"—–-"


def _starts(s, i):
    """Is this the beginning of a sentence"""
    i -= 1
    while i >= 0 and s[i] in _BEFORE:
        i -= 1
    return i < 0 or s[i] in ".!?…»”:"


def _words(s):
    return [Word(m[0].lower(), m.start(), len(m[0]), bool(_UPPER.match(m[0])) and not _starts(s, m.start())) for m in _WORDS.finditer(s)]


_SPOKEN = rx(r"""^\s*[—–-]\s|^\s*[«“„"‘»]""")
_SENTENCE = rx(r"""(?:(?<=[.!?…])|(?<=[.!?…]["»”’]))\s+(?=["«“„—–‘]?\s*[\p{Lu}\d])""")
_REST = rx(r"^\s*([-*_])(\s*\1){2,}\s*$")
_SAY = rx(r"^\s*-\s")


def spoken(p):
    """A dash, or a quote that opens the line: someone speaks"""
    return bool(_SPOKEN.search(p))


def sentences(p):
    return [x for x in _SENTENCE.split(p) if trim(x)]


class Read:
    __slots__ = ("ps", "words", "said", "sents")


_read = {}


def read(content):
    """The lines of a scene that say something, their words, their sentences [(text, words, line, said)]"""
    kept = _read.get(content)
    if kept:
        return kept
    o = Read()
    o.ps, o.words, o.said, o.sents = [], 0, 0, []
    for _i, line, code in md.lines(M.scene(content or "")[1]):
        if code or _REST.search(line):
            continue
        p = units(md.plain(line))
        if not p:
            continue
        x = Line()
        x.t = "— " + p if _SAY.search(line) else p
        x.ws = _words(x.t)
        x.n, x.said = len(x.ws), spoken(x.t)
        o.words += x.n
        o.said += x.n if x.said else 0
        for s in sentences(p):
            o.sents.append((s, len(_WORDS.findall(s)), len(o.ps), x.said))
        o.ps.append(x)
    if len(_read) > 1500:
        _read.clear()
    _read[content] = o
    return o


def _scenes(K):
    return [s for s in M.scenes(K.read()) if s.note is not None and s.note.content and s.note.count[0]]


_NOT_LETTERS = rx(r"[^\p{L}]+")


class Tally:
    __slots__ = ("words", "one", "more", "names")


def tally(K):
    """How often each word is said in the book: {w: [times, times with a capital]}, and the expressions of two or three words"""
    ss, o = _scenes(K), Tally()
    sig = tuple(s.note.content for s in ss)
    kept = getattr(K, "tally_", None)
    names = {w for kind in ("person", "place") for x in K.cards(kind) for w in _NOT_LETTERS.split((x.title + " " + str(x.data.get("aliases") or "")).lower()) if w}
    if kept and kept[0] == sig:
        kept[1].names = names
        return kept[1]
    o.words, o.one, o.more, o.names = 0, {}, {}, names
    for s in ss:
        for p in read(s.note.content).ps:
            ws = p.ws
            o.words += len(ws)
            for i, x in enumerate(ws):
                e = o.one.setdefault(x.w, [0, 0])
                e[0] += 1
                e[1] += x.cap
                y, b = x.w, x
                for z in ws[i + 1:i + 3]:
                    if z.i - b.i - b.n > 1:
                        break
                    y += " " + z.w
                    o.more[y] = o.more.get(y, 0) + 1
                    b = z
    K.tally_ = (sig, o)
    return o


def _name(o, w):
    e = o.one.get(w)
    return w in o.names or bool(e and e[1] > 1 and e[1] > e[0] * .35)


_SETS = re.compile(r"(un peu|comme si|tout à|en fait|a bit|as if|kind of|ein wenig|als ob)")
_SETS2 = re.compile(r"(un peu|comme si|a bit|as if|ein wenig|als ob)\Z")


def habits(K, most=14):
    """The words the writer comes back to: [(word, times, once every so many words)], the ones that mean something, not the ones any text is made of"""
    o = tally(K)
    if o.words < 1500:
        return []
    out, floor = [], max(3, o.words / 6000)
    for w, (n, _c) in o.one.items():
        if n >= floor and len(w) > 3 and w not in STOP and not re.search("[0-9]", w) and not _name(o, w):
            out.append((w, n, n * (1.25 if len(w) > 5 else 1)))
    for w, n in o.more.items():
        if n < floor * 1.3:
            continue
        ws = w.split(" ")
        full = sum(x not in STOP for x in ws)
        if any(_name(o, x) for x in ws) or ws[-1] in STOP and not _SETS.match(w) or ws[0] in STOP and len(ws) == 2 and full < 2 and not _SETS2.match(w) \
                or len(ws) == 3 and full < 2:
            continue
        out.append((w, n, n * 1.9))
    out.sort(key=lambda x: -x[2])
    kept = []
    for i, x in enumerate(out):
        if len(kept) >= most:
            break
        if not any(f" {x[0]} " in f" {y[0]} " and x[1] < y[1] * 1.6 or f" {y[0]} " in f" {x[0]} " for y in out[:i]):
            kept.append(x)
    return [(w, n, rounded(o.words / n)) for w, n, _s in sorted(kept, key=lambda x: -x[1])]


# ---- what each reading finds ------------------------------------------------------------------------------------------------------
class Finding:
    """pass_: str coh voi ryt sty typ; key: its scene; quote: where; fix: the same words corrected; all: the whole scene is; sample: (before, after)"""
    __slots__ = ("id", "pass_", "key", "title", "say", "quote", "fix", "all", "sample", "near", "find")

    def __init__(self, id, pass_, key, title, say="", quote="", fix="", all=False, sample=None, near=0, find=None):
        self.id, self.pass_, self.key, self.title, self.say = id, pass_, key, title, say
        self.quote, self.fix, self.all, self.sample, self.near, self.find = whole(quote), whole(fix), all, sample, near, find


def _around(p, a, b):
    from_ = p.rfind(" ", 0, max(0, a - 26) + 1) + 1
    to = p.find(" ", b + 24)
    to = len(p) if to < 0 or len(p) - to < 12 else to
    return p[0 if from_ < 27 else from_:to]


_SPLIT = rx(r"\s+")


def _first(s, n):
    return " ".join(_SPLIT.split(s)[:n])


def style(K):
    o, out = tally(K), []
    for s in _scenes(K):
        at, near = 0, {}
        for p in read(s.note.content).ps:
            for i, x in enumerate(p.ws):
                k, was = at + i, near.get(x.w)
                near[x.w] = (k, p, x)
                if not was or len(x.w) < 5 or x.w in STOP or _name(o, x.w) or "0" <= x.w[0] <= "9":
                    continue
                d = k - was[0]
                if was[1] is not p or d > 28 or o.words / o.one[x.w][0] < 700 or p.said and d < 5:
                    continue
                q = _around(p.t, was[2].i, x.i + x.n)
                if len(q) > 260:
                    continue
                out.append(Finding(name_of("rep", x.w, q), "sty", s.key, t("ckTwice", w=whole(p.t[was[2].i:was[2].i + was[2].n])), "" if d < 2 else tn("ckApart", d), q, near=d))
            at += len(p.ws)
    return sorted(out, key=lambda x: x.near)[:60]


def rhythm(K):
    out, ss = [], _scenes(K)
    ws = [s.note.count[0] for s in ss]
    mid = sorted(ws)[len(ws) // 2] if ws else 0
    for i, s in enumerate(ss):
        r, run = read(s.note.content), []

        def end():
            if len(run) >= 4:
                out.append(Finding(name_of("long", s.key, run[0].t[:40]), "ryt", s.key, t("ckLongRun", n=len(run)), t("ckLongRun_s"), _first(run[0].t, 14)))
            run.clear()
        for p in r.ps:
            if p.n > 100:
                run.append(p)
            else:
                end()
        end()
        if len(ss) > 5 and ws[i] > 1200 and ws[i] > mid * 2.6:
            out.append(Finding(name_of("scene", s.key), "ryt", s.key, t("ckBigScene"), t("ckBigScene_s", n=nb(ws[i]), m=nb(mid))))

        def first(y):
            m = None if y[3] else _WORDS.search(y[0])
            return m[0].lower() if m else ""
        j = 0
        while j < len(r.sents):
            x = r.sents[j]
            if x[1] > 75 and not x[3]:
                out.append(Finding(name_of("sent", x[0][:60]), "ryt", s.key, t("ckBigSentence", n=x[1]), "", _first(x[0], 18)))
            w, k = first(x), j + 1
            if w:
                while k < len(r.sents) and first(r.sents[k]) == w:
                    k += 1
                if k - j >= 5:
                    out.append(Finding(name_of("start", x[0][:60]), "ryt", s.key, t("ckSameStart", w=cap(w), n=k - j), "",
                                       " ".join(y[0] for y in r.sents[j:j + 2] if y[2] == x[2])[:240]))
            j = k
    return out


# doubled on purpose, or by the language
_TWICE = re.compile(r"(nous|vous|si|non|oui|très|bien|tout|ha|ah|oh|hé|ho|chut|toc|tic|la|pas|loin|jamais|toujours|encore|petit|vite|doucement|that|had|no|yes|very|so|bye|knock"
                    r"|die|das|der|sie|ja|nein|sehr|immer|ganz|nach|[0-9]+)\Z")
_typo = {}


_BLANKS = rx(r"[\s\u00a0\u202f]", "g")


def typo(K):
    every, o = [], {"dialogue": True, **K.data()}
    way, french = T.lang(o) + T.quotes(o), T.quotes(K.data()) == "fr"
    for s in _scenes(K):
        kept = _typo.get((s.key, way, s.note.content, Z.LANG))
        if kept is not None:
            every += kept
            continue
        out, bare = [], md.bare(s.note.text)
        n = T.faults(bare, o)
        if n:
            shown = next(((md.plain(a), md.plain(b)) for a, b in zip(bare.split("\n"), T.clean(bare, o).split("\n")) if _BLANKS.sub("", a) != _BLANKS.sub("", b)), None)
            out.append(Finding(name_of("typo", s.key), "typ", s.key, tn("ckTypo", n), t("ckTypo_s" if shown else "ckSpaces"), all=True, sample=shown))

        def bad(p):
            out.append(Finding(name_of("quo", p.t[:60]), "typ", s.key, t("ckQuotes"), "", _first(p.t, 16)))
        open_ = None
        for p in read(s.note.content).ps:
            for x, y in zip(p.ws, p.ws[1:]):
                between = p.t[x.i + x.n:y.i]
                if y.w == x.w and not _TWICE.match(x.w) and between and not between.strip(" \u00a0"):
                    q = _around(p.t, x.i, y.i + y.n)
                    at = q.find(p.t[x.i:y.i + y.n])
                    out.append(Finding(name_of("dbl", q), "typ", s.key, t("ckDouble", w=x.w), "", q,
                                       "" if at < 0 else q[:at] + p.t[x.i:x.i + x.n] + q[at + y.i + y.n - x.i:]))
            # a speech may go on over several paragraphs, or a whole dialogue: what opens again without having been closed is the mistake
            if not french:
                continue
            for i, q in enumerate(c for c in p.t if c in "«»"):
                if q == "»":
                    if open_ is None and not i:
                        bad(p)
                    open_ = None
                else:
                    if open_ is not None and not (i == 0 and p.t.lstrip(SPACE_SET).startswith("«") and open_ is not p):
                        bad(open_)
                    open_ = p
        if open_ is not None:
            bad(open_)
        if len(_typo) > 1500:
            _typo.clear()
        _typo[(s.key, way, s.note.content, Z.LANG)] = out
        every += out
    return every


def _close(a, b):
    """One letter added, missing, changed or swapped"""
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i]:
        i += 1
    if a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]:
        return True
    return len(a) == len(b) and a[i] == b[i + 1:i + 2] and a[i + 1:i + 2] == b[i] and a[i + 2:] == b[i + 2:]


def facts(K):
    o = tally(K)
    every = [units(w) for kind in ("person", "place") for x in K.cards(kind) for w in _NOT_LETTERS.split(x.title) if len(w) > 3 and _UPPER.match(w)]
    out = [Finding(c.id, "coh", c.scene.key, c.text, find=c.find) for c in Z.checks(K)]
    for s in _scenes(K):
        done = set()
        for p in read(s.note.content).ps:
            for x in p.ws:
                if not x.cap or x.n < 4 or x.w in done or x.w in o.names or o.one.get(x.w, (0,))[0] > 2:
                    continue
                is_ = p.t[x.i:x.i + x.n]
                like = next((w for w in every if _close(w, is_)), None)
                if not like:
                    continue
                done.add(x.w)
                q = _around(p.t, x.i, x.i + x.n)
                at = q.find(is_)
                out.append(Finding(name_of("name", q), "coh", s.key, t("ckName", a=whole(is_), b=whole(like)), "", q, q[:at] + like + q[at + len(is_):]))
    return out


def order_(K):
    out, cs = [], M.chapters(K.read())
    ss, many, of = [s for c in cs for s in c.scenes if s.note is not None], len(cs), {s.key: i for i, c in enumerate(cs) for s in c.scenes}
    ws = [sum(s.note.count[0] for s in c.scenes if s.note is not None) for c in cs]
    full = sorted(w for w in ws if w)
    mid = full[len(full) // 2] if full else 0

    def among(k):
        return [s for s in ss if is_in(s.note, k)]
    for x in K.cards("person"):
        k = x.data.get("key")
        mine = among(k)
        at = [of[s.key] for s in mine]
        if len(at) < 3:
            continue
        hole = (0, 0)
        for a, b in zip(at, at[1:]):
            if b - a > hole[0]:
                hole = (b - a, a)
        if hole[0] - 1 >= max(3, math.ceil(many * .16)):
            s = [y for y in mine if of[y.key] == hole[1]][-1]
            out.append(Finding(name_of("gone", k, str(hole[0])), "str", s.key, t("ckGone", n=x.title, k=hole[0] - 1), t("ckGone_s", a=hole[1] + 1, b=hole[1] + hole[0] + 1)))
    for x in K.cards("thread"):
        k = x.data.get("key")
        mine = among(k)
        if not mine or many < 5:
            continue
        last = of[mine[-1].key]
        if last < many * .7 and not x.data.get("end") and any(ws[last + 1:]):
            out.append(Finding(name_of("open", k), "str", mine[-1].key, t("ckOpen", n=x.title), t("ckOpen_s", a=last + 1)))
    if len(full) > 5:
        for i, c in enumerate(cs):
            if ws[i] > mid * 2.3 and ws[i] > 2500 and c.scenes:
                out.append(Finding(name_of("chap", c.scenes[0].key), "str", c.scenes[0].key, t("ckBigChapter", n=i + 1), t("ckBigChapter_s", n=nb(ws[i]), m=nb(mid))))
    run = []

    def flat_():
        if len(run) >= 5:
            out.append(Finding(name_of("flat", run[0].key), "str", run[0].key, t("ckFlat", n=len(run)), t("ckFlat_s", v=run[0].note.data["tension"])))
        run.clear()
    for s in ss:
        v = s.note.data.get("tension")
        if v is None or run and run[0].note.data["tension"] != v:
            flat_()
        if v is not None:
            run.append(s)
    flat_()
    if len(ss) > 6 and sum(bool(s.note.data.get("obstacle")) for s in ss) > len(ss) * .6:
        for s in ss:
            if not s.note.data.get("obstacle") and s.note.data.get("goal"):
                out.append(Finding(name_of("smooth", s.key), "str", s.key, t("ckSmooth"), t("ckSmooth_s")))
    return out


def is_in(n, key):
    """Is this card in the scene: its point of view, someone there, a thread, its place (L.isIn)"""
    d = n.data
    return M.ref_key(d.get("pov")) == key or any(M.ref_key(r) == key for k in ("who", "threads", "place") for r in M.as_list(d.get(k)))


def every(K):
    """All of them, without the ones the writer said to be as wanted (« fine », on the card of the scene)"""
    fine = {(s.key, str(f)) for s in M.scenes(K.read()) if s.note is not None for f in M.as_list(s.note.data.get("fine"))}
    return [x for x in order_(K) + facts(K) + rhythm(K) + style(K) + typo(K) if (x.key, x.id) not in fine]


__all__ = ["Finding", "every", "habits", "is_in", "locate", "name_of", "swap", "tally"]
