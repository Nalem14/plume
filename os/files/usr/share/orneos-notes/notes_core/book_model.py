"""What a book is, in files: js/livre-model.js in Python, function for function (change both together; os/tests/notes/booktwin.py gives the
same books, the same scenes and the same meetings of two versions to both, and compares every answer).

A book is a folder of notes: its index note keeps the parts, the chapters and the order of the scenes; every scene and every card
(character, place, thread…) is a Markdown note of its own, with what the plan says of it in the metadata of the file (--- … ---).
Here: reading and writing those files, moving things in the book, and joining two versions of the same file without ever losing a
word. No window, no network.
"""
import re
import secrets
from functools import lru_cache

from notes_core import book_md as md
from notes_core.book_js import SPACE_SET, ltrim, number, order, quoted, rtrim, rx, show, size, squash, trim

FRONT = rx(r"^---[ \t]*\r?\n([\s\S]*?\r?\n)?---[ \t]*(?:\r?\n|$)")
KEY = re.compile(r"k[0-9a-f]{10}\Z")
KINDS = ("book", "scene", "person", "place", "thread", "secret", "research", "cut", "draft", "review", "page")
_NUMBER = rx(r"^-?\d+(\.\d+)?$")
_ZERO = rx(r"^-?0\d")


# ---- the metadata of a file: « key: value », the lines we do not know left as they are ------------------------------
def scalar(s):
    s = trim(s)
    if s.startswith('"'):
        try:
            import json
            return json.loads(s)
        except ValueError:
            return re.sub(r'^"|"\Z', "", s)
    if re.match(r"^'[^\n\r\u2028\u2029]*'\Z", s) and len(s) > 1:
        return s[1:-1].replace("''", "'")
    if _NUMBER.search(s) and not _ZERO.search(s):
        return number(s)
    return True if s == "true" else False if s == "false" else s


def _list(s):
    """« [a, "b, c", d] »"""
    out, cur, q, i = [], "", "", 0
    s = trim(s)[1:-1]
    while i < len(s):
        c = s[i]
        if q:
            cur += c
            if c == "\\" and q == '"':
                i += 1
                cur += s[i:i + 1]
            elif c == q:
                q = ""
        elif c in "\"'" and not trim(cur):
            q = c
            cur += c
        elif c == ",":
            out.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    out.append(cur)
    return [scalar(x) for x in out if trim(x)]


_RISK = rx(r"[\n\r\t]|: |:$| #|^[-?:,[\]{}#&*!|>'\"%@`]")


def _written(v, in_list=False):
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_written(x, True) for x in v) + "]"
    if isinstance(v, (int, float)):
        return show(v)
    v = str(v)
    bare = v and v == trim(v) and not _RISK.search(v) and not (in_list and re.search(r"[,\[\]\"']", v)) and scalar(v) == v \
        and isinstance(scalar(v), str)
    return v if bare else quoted(v)


_ENTRY = rx(r"^([A-Za-z_][\w-]*):(?:\s|$)")
_MORE = rx(r"^(\s+\S|- )")


def _entries(front):
    """The lines of the metadata, one entry per key with what follows it: [(key, lines)]"""
    out = []
    if front:
        front = front.replace("\r", "")
        for line in (front[:-1] if front.endswith("\n") else front).split("\n"):
            m = _ENTRY.match(line)
            if m:
                out.append((m[1], [line]))
            elif out and _MORE.search(line):
                out[-1][1].append(line)
            else:
                out.append((None, [line]))
    return out


def _value(entry):
    key, ls = entry
    s = trim(ls[0][len(key) + 1:])
    if rx(r"^\[.*\]$").search(s):
        return _list(s)
    if len(ls) > 1:
        rest = ls[1:]
        if not s and all(rx(r"^\s*- ").search(x) for x in rest):
            return [scalar(rx(r"^\s*- ").sub("", x, count=1)) for x in rest]
        return trim(("\n" if s.startswith("|") else " ").join(([] if s[:1] in ("|", ">") else [s]) + [trim(x) for x in rest]))
    return scalar(s)


def read(content):
    """(data, body): what the metadata say, and the text after them"""
    content = str(content or "")
    m = FRONT.match(content)
    if not m:
        return {}, content
    data = {}
    for e in _entries(m[1]):
        if e[0] and e[0] not in data:
            data[e[0]] = _value(e)
    body = content[m.end():]
    return data, body[2:] if body.startswith("\r\n") else body[1:] if body.startswith("\n") else body


def _empty(v):
    return v is None or (isinstance(v, str) and v == "") or (isinstance(v, (list, tuple)) and not v)


def _same(a, b):
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return type(a) in (int, float) and type(b) in (int, float) and a == b or type(a) is type(b) and a == b


def write(content, patch, body=None):
    """The same file with some keys changed (None, "" or [] take one off) and, when given, another text"""
    content = str(content or "")
    m = FRONT.match(content)
    left, es = dict(patch or {}), []
    for e in _entries(m[1]) if m else []:
        if not e[0] or e[0] not in left:
            es.append(e)
            continue
        v = left.pop(e[0])
        if _empty(v):
            continue
        es.append(e if _same(_value(e), v) else (e[0], [e[0] + ": " + _written(v)]))
    for k, v in left.items():
        if not _empty(v):
            es.append((k, [k + ": " + _written(v)]))
    text = read(content)[1] if body is None else str(body)
    return ("---\n" + "\n".join("\n".join(ls) for _k, ls in es) + "\n---\n\n" if es else "") + rx(r"^(\r?\n)+").sub("", text, count=1)


# ---- keys: a scene is known by its own key, whatever its file is called or numbered -----------------------------------
def new_key():
    return "k" + secrets.token_hex(5)


def ref(key, name=""):
    """A card named in another file: its key, then its name for who reads the file elsewhere (« k3f… Odile »); the key alone counts"""
    return key + (" " + name if name else "")


def ref_key(s):
    return show(s if s is not None and s is not False else "").split(" ")[0]


def as_list(v):
    """[].concat(v || [])"""
    return list(v) if isinstance(v, (list, tuple)) else [v] if v or (v == 0 and v is not False and v != "") and v is not None else []


@lru_cache(maxsize=4000)
def _data(content):
    return read(content)[0]


def data(content):
    """The metadata of a file of a book (read once per text; not to be changed), {} for another note"""
    d = _data(content) if content and content.startswith("---") else {}
    return d if d.get("book") in KINDS else {}


def kind(content):
    """What this note is in a book: 'book' (its index), 'scene', 'person', 'place', 'thread', 'secret', 'research', 'cut', 'draft', 'review' (what Ornis found), or ''"""
    return data(content).get("book", "")


# ---- a scene: its title on the first line, its text after ---------------------------------------------------------------
_TITLE = rx(r"^#[ \t]+(.*?)[ \t]*#*[ \t]*(?:\r?\n|$)")
_NEWLINES = rx(r"^(\r?\n)+")


@lru_cache(maxsize=4000)
def scene(content):
    """(title, text): the text alone, as the writer sees it"""
    b = read(content)[1]
    m = _TITLE.match(b)
    return (_plain_title(m[1]), _NEWLINES.sub("", b[m.end():], count=1)) if m else ("", b)


def _plain_title(s):
    kept = []

    def keep(m):
        kept.append(m[1])
        return f"\u0001{len(kept) - 1}\u0002"
    return re.sub("\u0001([0-9]+)\u0002", lambda m: kept[int(m[1])], md.plain("# " + rx(r"\\([\\`*_{}[\]()#+\-.!|~=<>])").sub(keep, s)))


def _safe_title(s):
    return re.sub(r"([\\*_`\[\]~])", r"\\\1", squash(str(s or "")))


def with_scene(content, title=None, text=None):
    was = scene(content)
    return write(content, {}, "# " + _safe_title(was[0] if title is None else title) + "\n\n"
                 + str(was[1] if text is None else text).lstrip("\n"))


def new_scene(title="", text="", data=None, key=""):
    return write("", {"book": "scene", "key": key or new_key(), **(data or {})}, "# " + _safe_title(title) + "\n\n" + (text or ""))


# ---- counted as a word processor does (« l’eau » is one word), a dash alone being none -------------------------------------
_SAID = rx(r"[\p{L}\p{N}]")
_GAP = rx(r"[\s\u00a0\u202f]+")


@lru_cache(maxsize=4000)
def count(text):
    """(words, signs): the signs with their spaces, as publishers ask for them"""
    words = signs = 0
    for _i, line, _c in md.lines(text):
        said = md.plain(line)
        if said:
            signs += size(said)
            words += sum(1 for w in _GAP.split(said) if w and _SAID.search(w))
    return words, signs


# ---- the index: # the book, ## a part, ### a chapter, « - [scene](address "key") » ---------------------------------------
class Scene:
    __slots__ = ("key", "id", "title", "note")

    def __init__(self, key="", id=0, title="", note=None):
        self.key, self.id, self.title, self.note = key, id, title, note


class Chapter:
    __slots__ = ("title", "extra", "scenes", "no")

    def __init__(self, title="", extra="", scenes=None):
        self.title, self.extra, self.scenes, self.no = title, extra, scenes if scenes is not None else [], None


class Part:
    __slots__ = ("title", "extra", "chapters")

    def __init__(self, title="", extra="", chapters=None):
        self.title, self.extra, self.chapters = title, extra, chapters if chapters is not None else []


class Book:
    __slots__ = ("data", "title", "intro", "parts", "loose")

    def __init__(self, data=None, title="", intro="", parts=None):
        self.data, self.title, self.intro, self.parts, self.loose = data or {}, title, intro, parts if parts is not None else [], []


class Found:
    __slots__ = ("scene", "chapter", "part", "at", "number")

    def __init__(self, scene, chapter, part, at, number):
        self.scene, self.chapter, self.part, self.at, self.number = scene, chapter, part, at, number


_LINE = rx(r'^\s{0,3}[-*+]\s+\[((?:\\.|[^\]\\])*)\]\(\s*<?([^)\s>]*)>?(?:\s+"([^"]*)")?\s*\)\s*$')
_HEAD = rx(r"^(#{1,3})(?:\s+(.*?))?\s*$")
_NUMBERED = rx(r"(?:\/note\/|\/n\/)(\d+)(?!\d)")


def parse(content):
    data_, body = read(content)
    ls = body.split("\n")
    B, part, chap, intro, seen, titled = Book(dict(data_)), None, None, [], set(), False
    deep = any(rx(r"^###\s").search(x) for x in ls)
    extras = {}

    def to_part(title):
        p = Part(title)
        extras[id(p)] = []
        B.parts.append(p)
        return p

    def to_chap(p, title):
        c = Chapter(title)
        extras[id(c)] = []
        p.chapters.append(c)
        return c
    for line in ls:
        m = _HEAD.search(line) if line.startswith("#") else None
        if m and len(m[1]) == 1 and not titled:
            B.title, titled = _plain_title(m[2] or ""), True
            continue
        if m and len(m[1]) == 2 and deep:
            part, chap = to_part(_plain_title(m[2] or "")), None
            continue
        if m and len(m[1]) >= 2:
            part = part or to_part("")
            chap = to_chap(part, _plain_title(m[2] or ""))
            continue
        m = _LINE.search(line)
        if m:
            url = _NUMBERED.search(m[2])
            key = m[3] if KEY.match(m[3] or "") else m[2][1:] if KEY.match(m[2][1:]) else ""
            s = Scene(key, int(url[1]) if url else 0, "" if m[1] == "…" else rx(r"\\(.)").sub(lambda x: x[1], m[1]))
            if s.key or s.id:
                k = s.key or "#" + str(s.id)
                if k in seen:
                    continue
                seen.add(k)
                if chap is None:
                    part = part or to_part("")
                    chap = to_chap(part, "")
                chap.scenes.append(s)
                continue
        (extras[id(chap)] if chap is not None else extras[id(part)] if part is not None else intro).append(line)
    B.intro = trim("\n".join(intro))
    for p in B.parts:
        p.extra = trim("\n".join(extras[id(p)]))
        for c in p.chapters:
            c.extra = trim("\n".join(extras[id(c)]))
    return B


def serialize(B, content, url):
    """The index as a file; content: the one it replaces (its other metadata stay). url(id): the address of a note"""
    out = ["# " + _safe_title(B.title)]
    if B.intro:
        out.append(B.intro)
    for p in B.parts:
        if p.title or len(B.parts) > 1:
            out.append("## " + _safe_title(p.title))
        if p.extra:
            out.append(p.extra)
        for c in p.chapters:
            out.append("### " + _safe_title(c.title))
            if c.extra:
                out.append(c.extra)
            if c.scenes:
                out.append("\n".join("- [" + (re.sub(r"([\\\[\]])", r"\\\1", squash(str(s.title or ""))) or "…") + "]("
                                     + (url(s.id) if s.id else "#" + s.key) + (' "' + s.key + '"' if s.key else "") + ")" for s in c.scenes))
    return write(content or "", B.data, "\n\n".join(out) + "\n")


class Note:
    """What the model asks of a note: its id (a number once the cloud has it, else its key here), its text, its dates"""
    __slots__ = ("id", "key", "content", "category", "modified", "created", "readonly", "shared")

    def __init__(self, id, content, modified=0, created=0, category="", key="", readonly=False, shared=False):
        self.id, self.content, self.modified, self.created = id, content, modified, created
        self.category, self.key, self.readonly, self.shared = category, key, readonly, shared

    @property
    def data(self):
        return data(self.content)

    @property
    def kind(self):
        return kind(self.content)

    @property
    def title(self):
        return scene(self.content)[0]

    @property
    def text(self):
        return scene(self.content)[1]

    @property
    def count(self):
        return count(scene(self.content)[1])


def resolve(B, notes):
    """The scenes of the index joined to the notes of the folder. A scene of the index without its note stays in it (not here yet, or in the
    bin); a scene that no chapter holds is given apart (loose): it is shown, never forgotten."""
    by_key, by_id, used, loose = {}, {}, set(), []
    index = {s.id for s in scenes(B)}
    mine = [n for n in notes if n.kind == "scene"]
    for n in mine:
        k = n.data.get("key")
        by_id[n.id] = n
        if k and (k not in by_key or n.modified > by_key[k].modified and by_key[k].id != n.id and by_key[k].id not in index):
            by_key[k] = n
    for s in scenes(B):
        n = by_id.get(s.id) if s.id else None
        if not (n is not None and (not s.key or n.data.get("key") == s.key or s.key not in by_key)):
            n = by_key.get(s.key)
        s.note = n if n is not None and n.id not in used else None
        if s.note is not None:
            used.add(n.id)
            if isinstance(n.id, int):
                s.id = n.id
            s.key = n.data.get("key") or s.key
            s.title = n.title
    for n in mine:
        if n.id not in used:
            loose.append(n)
    B.loose = sorted(loose, key=lambda n: n.created or n.modified or 0)
    return B


# ---- in the book -------------------------------------------------------------------------------------------------------
def each(B):
    """(scene, chapter, part, number of the chapter from 1) in the order of reading"""
    k = 0
    for p in list(B.parts):
        for c in list(p.chapters):
            k += 1
            for s in list(c.scenes):
                yield s, c, p, k


def scenes(B):
    return [s for p in B.parts for c in p.chapters for s in c.scenes]


def chapters(B):
    return [c for p in B.parts for c in p.chapters]


def find(B, key):
    for s, c, p, k in each(B):
        if s.key == key:
            return Found(s, c, p, c.scenes.index(s), k)
    return None


def move_scene(B, key, chapter, at=None):
    f = find(B, key)
    if f is None or chapter is None:
        return False
    to = len(chapter.scenes) if at is None else at
    if f.chapter is chapter and f.at < to:
        to -= 1
    if f.chapter is chapter and f.at == to:
        return False
    f.chapter.scenes.pop(f.at)
    chapter.scenes.insert(to, f.scene)
    return True


def _part_of(B, chapter):
    return next((p for p in B.parts if any(c is chapter for c in p.chapters)), None)


def _index(ls, x):
    return next((i for i, y in enumerate(ls) if y is x), -1)


def move_chapter(B, chapter, part, at=None):
    from_ = _part_of(B, chapter)
    if from_ is None or part is None:
        return False
    i, to = _index(from_.chapters, chapter), len(part.chapters) if at is None else at
    if from_ is part and i < to:
        to -= 1
    if from_ is part and i == to:
        return False
    from_.chapters.pop(i)
    part.chapters.insert(to, chapter)
    return True


def add_chapter(B, title="", after=None):
    c, p = Chapter(title or ""), (_part_of(B, after) if after is not None else None) or (B.parts[-1] if B.parts else None)
    if p is None:
        p = Part()
        B.parts.append(p)
    i = _index(p.chapters, after) if after is not None else -1
    p.chapters.insert(i + 1 if i >= 0 else len(p.chapters), c)
    return c


def add_part(B, title="", chapter=None):
    """A part begins at this chapter: it takes the ones that follow it in the same part"""
    from_, p = _part_of(B, chapter) if chapter is not None else None, Part(title or "")
    if from_ is None:
        B.parts.append(p)
        return p
    i = _index(from_.chapters, chapter)
    p.chapters, from_.chapters = from_.chapters[i:], from_.chapters[:i]
    B.parts.insert(_index(B.parts, from_) + 1, p)
    if not from_.chapters and not from_.title and not from_.extra:
        B.parts.pop(_index(B.parts, from_))
    return p


def drop_part(B, part):
    """The part goes, its chapters join the one before (or the one after, for the first)"""
    i = _index(B.parts, part)
    if i < 0:
        return False
    if len(B.parts) == 1:
        part.title = ""
        return True
    to = B.parts[i - 1 if i else 1]
    to.chapters = to.chapters + part.chapters if i else part.chapters + to.chapters
    if part.extra:
        to.extra = "\n\n".join(x for x in (to.extra, part.extra) if x)
    B.parts.pop(i)
    return True


def add_scene(B, scene_, chapter=None, at=None):
    if chapter is None:
        every = chapters(B)
        chapter = every[-1] if every else add_chapter(B, "")
    chapter.scenes.insert(len(chapter.scenes) if at is None else at, scene_)
    return scene_


def drop_scene(B, key):
    f = find(B, key)
    if f is None:
        return False
    f.chapter.scenes.pop(f.at)
    return True


# ---- two versions of the same text joined -------------------------------------------------------------------------------
class _Hunk:
    __slots__ = ("a", "b", "v", "mine")

    def __init__(self, a, b, v):
        self.a, self.b, self.v, self.mine = a, b, v, False


def _hunks(base, other):
    out, at, h = [], 0, None
    for op, v in md.diff(base, other):
        if op == "=":
            h = None
            at += len(v)
            continue
        if h is None:
            h = _Hunk(at, at, [])
            out.append(h)
        if op == "-":
            at += len(v)
            h.b = at
        else:
            h.v = h.v + v
    return out


def _meet(x, y):
    """They speak of the same place: a line in common, or two additions at the same point. An addition just before or just after what the
    other changed is beside it"""
    return x.a == y.a if x.a == x.b and y.a == y.b else x.a < y.b and y.a < x.b


def _side(base, hs, lo, hi):
    out, at = [], lo
    for h in hs:
        out += base[at:h.a] + h.v
        at = h.b
    return out + base[at:hi]


def _join3(base, ours, theirs):
    """The pieces of the joined text: a list of tokens, or (base, ours, theirs) where both changed the same place"""
    mine = _hunks(base, ours)
    for h in mine:
        h.mine = True
    every = sorted(mine + _hunks(base, theirs), key=lambda h: (h.a, h.b))
    out, at, i = [], 0, 0
    while i < len(every):
        g, lo, hi, more = [every[i]], every[i].a, every[i].b, True
        i += 1
        while more and i < len(every):
            more = any(x.mine != every[i].mine and _meet(x, every[i]) for x in g) or every[i].a < hi
            if more:
                hi = max(hi, every[i].b)
                g.append(every[i])
                i += 1
        out.append(base[at:lo])
        at = hi
        a, b = [x for x in g if x.mine], [x for x in g if not x.mine]
        if not b:
            out.append(_side(base, a, lo, hi))
        elif not a:
            out.append(_side(base, b, lo, hi))
        else:
            a, b = _side(base, a, lo, hi), _side(base, b, lo, hi)
            out.append(a if "\n".join(a) == "\n".join(b) else (base[lo:hi], a, b))
    out.append(base[at:])
    return out


def _join_words(base, ours, theirs):
    """The same paragraph changed in two different places by each: both changes; None when they touch the same words"""
    p = _join3(md.words(base), md.words(ours), md.words(theirs))
    if any(isinstance(x, tuple) and _said(x[0]) for x in p):
        return None
    return "".join("".join(x) if isinstance(x, list) else "".join(_weave(x[1], x[2], " ")) for x in p)


def _said(tokens):
    return [w for w in tokens if trim(w)]


def _within(a, b):
    """Every word of a is in b, in the same order: a is an earlier state of b"""
    i, a = 0, _said(a)
    for w in _said(b):
        if i < len(a) and w == a[i]:
            i += 1
    return i == len(a)


_LETTER = rx(r"^[\p{L}\p{N}]")


def _weave(a, b, gap):
    """What both added at the same point. The two devices do this each on their side, then meet again: the answer does not depend on who asks,
    and what one already had from the other is not written twice."""
    if _within(a, b):
        return b
    if _within(b, a):
        return a
    common = sum(len(v) for op, v in md.diff(_said(a), _said(b)) if op == "=")
    if common >= .6 * min(len(_said(a)), len(_said(b))):
        out, every = [], md.diff(a, b)
        for i, (op, v) in enumerate(every):
            if gap == " " and out and op != "=" and out[-1] and out[-1][-1] not in SPACE_SET and _LETTER.match(v[0]) and i and every[i - 1][0] != "=":
                out.append(" ")
            out = out + v
        return out
    if order("".join(a)) > order("".join(b)):
        a, b = b, a
    free = a[-1][-1:] and a[-1][-1] in SPACE_SET or not trim("".join(a)) or b[0][:1] and b[0][0] in SPACE_SET and gap == " "
    return a + ([] if free else [gap]) + b


def join(base, ours, theirs):
    """(text, both): every change of the two sides. The same words changed twice: the two paragraphs are kept, ours then theirs, and said in both
    ([(ours, theirs)]), for the writer to choose. Never a question before the text can go to the cloud."""
    if ours == theirs or theirs == base:
        return ours, []
    if ours == base:
        return theirs, []
    both, out = [], []
    for x in _join3(_blocks(base), _blocks(ours), _blocks(theirs)):
        out = out + (x if isinstance(x, list) else _settle(*x, both))
    return (_unblock(out) + ("\n" if ours.endswith("\n") or theirs.endswith("\n") else ""), [(_unblock(a), _unblock(b)) for a, b in both])


def _blocks(s):
    """The lines that say something, each with the empty lines before it when there is not just one (a list, a poem, code): an empty line more
    or less, somewhere, is not a line that moved"""
    out, empty = [], -1
    for line in str(s).split("\n"):
        if not trim(line):
            empty = 1 if empty < 0 else empty + 1
            continue
        out.append(("" if empty == 1 and out or empty < 0 and not out else f"\u0003{max(0, empty)}\u0004") + line)
        empty = 0
    return out


_COUNTED = re.compile("^\u0003([0-9]+)\u0004")


def _unblock(ls):
    out = []
    for i, line in enumerate(ls):
        m = _COUNTED.match(line)
        k = int(m[1]) if m else 1
        out.append("\n" * (k + 1 if i else k if m else 0) + (line[m.end():] if m else line))
    return "".join(out)


def union(a, b):
    """All that is in either, when nothing says what they were before: what one no longer has comes back rather than be lost"""
    if FRONT.match(a) or FRONT.match(b):
        (da, ba), (db, bb) = read(a), read(b)
        return write(a, {k: v for k, v in db.items() if k not in da}, union(ba, bb))
    if _within(md.words(b), md.words(a)):
        return a
    if _within(md.words(a), md.words(b)):
        return b
    x, y = _blocks(a), _blocks(b)
    p, base = _pairs(x, y), []
    for i, line in enumerate(x):
        if i in p:
            base.append("".join(w for op, v in md.diff(md.words(line), md.words(y[p[i]])) if op == "=" for w in v))
    return join(_unblock(base), a, b)[0]


def has(every, part):
    return _within(md.words(part), md.words(every))


def _alike(a, b):
    """How much two lines are the same one, retouched: 0 to 1 (their words, already apart)"""
    if not a or not b:
        return 0
    left, k = {}, 0
    for w in a:
        left[w] = left.get(w, 0) + 1
    for w in b:
        if left.get(w, 0) > 0:
            left[w] -= 1
            k += 1
    return 2 * k / (len(a) + len(b))


def _pairs(base, other):
    """For each line of base, the line of other that is the same one retouched (its place), in order: the best pairing of all"""
    n, m, out = len(base), len(other), {}
    if n * m > 4000:
        return out
    bw, ow = [_said(md.words(x)) if trim(x) else [] for x in base], [_said(md.words(x)) if trim(x) else [] for x in other]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    sim = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            v = _alike(bw[i], ow[j])
            sim[i][j] = v if v >= .45 else 0
            best[i][j] = max(best[i + 1][j], best[i][j + 1], sim[i][j] + best[i + 1][j + 1] if sim[i][j] else 0)
    i = j = 0
    while i < n and j < m:
        if sim[i][j] and best[i][j] == sim[i][j] + best[i + 1][j + 1]:
            out[i] = j
            i += 1
            j += 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    return out


def _settle(base, ours, theirs, both):
    """Both changed these paragraphs of the base: each with its own other states, what is between them apart"""
    po, pt, out, b0, o0, t0 = _pairs(base, ours), _pairs(base, theirs), [], 0, 0, 0
    for i, line in enumerate(base):
        if i not in po or i not in pt:
            continue
        out = out + _between(base[b0:i], ours[o0:po[i]], theirs[t0:pt[i]], both)
        b0, o0, t0 = i + 1, po[i] + 1, pt[i] + 1
        o, t = ours[po[i]], theirs[pt[i]]
        w = t if o == line or o == t else o if t == line else _join_line(line, o, t)
        out = out + (_between([line], [o], [t], both) if w is None else [w])
    return out + _between(base[b0:], ours[o0:], theirs[t0:], both)


_MARK = re.compile("^(?:\u0003[0-9]+\u0004)?")


def _join_line(line, o, t):
    """The mark of the empty lines before a line is not one of its words: the one that changed (the most lines, if both did)"""
    a, b, c = (_MARK.match(x)[0] for x in (line, o, t))
    w = _join_words(line[len(a):], o[len(b):], t[len(c):])
    return None if w is None else (c if b == a else b if c == a else max(b, c)) + w


def _between(base, ours, theirs, both):
    j = "\n".join
    if j(ours) == j(theirs) or j(theirs) == j(base):
        return ours
    if j(ours) == j(base):
        return theirs
    # two additions at the same place: both, and nothing to choose
    if not base:
        return _paragraphs(ours, theirs)
    # one side only took the passage off, or has an earlier state of it: what was written stays
    wa, wb = md.words(j(ours)), md.words(j(theirs))
    if _within(wb, wa):
        return ours
    if _within(wa, wb):
        return theirs
    a, b = _without(ours, theirs), _without(theirs, ours)
    if not a:
        return theirs
    if not b:
        return ours
    both.append((ours, theirs))
    return b + a if order(j(a)) > order(j(b)) else a + b


def _without(a, b):
    """The paragraphs of a that b does not already have, as they are or further on"""
    bw = [md.words(x) for x in b]
    return [x for x in a if not any(_within(md.words(x), w) for w in bw)]


def _paragraphs(a, b):
    """The paragraphs added by each at the same point, those already shared once"""
    if not a or not b:
        return a or b
    kept = [x for x in a if not any(m != x and _within(md.words(x), md.words(m)) for m in b)]
    more = _without(b, kept)
    if kept and more and order("\n".join(kept)) > order("\n".join(more)) and not any(x in b for x in kept):
        return more + kept
    return kept + more


_NONE = object()


def _join_data(base, ours, theirs):
    """Two versions of the metadata, key by key; the same key changed twice: ours, the last one written"""
    a, b, c = read(base)[0], read(ours)[0], read(theirs)[0]
    patch = {}
    for k in {**a, **c}:
        x, y, z = a.get(k, _NONE), b.get(k, _NONE), c.get(k, _NONE)
        if not _same(x, z) and _same(x, y):
            patch[k] = None if z is _NONE else z
    return patch


def join_note(base, ours, theirs):
    """Two versions of a scene or of a card: (text, both)"""
    if ours == theirs or theirs == base:
        return ours, []
    if ours == base:
        return theirs, []
    text, both = join(read(base)[1], read(ours)[1], read(theirs)[1])
    return write(ours, _join_data(base, ours, theirs), text), both


def join_index(base, ours, theirs, url):
    """Two versions of the index: our order, with what they added, moved, renamed or took off that we did not touch"""
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    A, B, T = parse(base), parse(ours), parse(theirs)

    def at(X):
        return {s.key: (s, c, c.scenes[c.scenes.index(s) - 1].key if c.scenes.index(s) else "") for s, c, _p, _k in each(X)}
    if B.title == A.title:
        B.title = T.title
    if B.intro == A.intro:
        B.intro = T.intro

    def twin(x, xs, ys, keys):
        """The chapter (or the part) of Y that is this one of X: same scenes, else same name"""
        best, top, mine = None, 0, keys(x)
        for i, y in enumerate(ys):
            k = sum(1 for z in keys(y) if z in mine) * 2 + (1 if y.title == x.title else 0) + (2 if y.title == x.title and x.title else 0) \
                + (.5 if i == _index(xs, x) else 0)
            if k > top:
                top, best = k, y
        return best if top >= 1 else None

    def of_chap(c):
        return [s.key for s in c.scenes]

    def of_part(p):
        return [k for c in p.chapters for k in of_chap(c)]
    ca, cb, ct, last, map_ = chapters(A), chapters(B), chapters(T), None, {}
    for p in T.parts:
        here, old = twin(p, T.parts, B.parts, of_part), twin(p, T.parts, A.parts, of_part)
        if here and old and here.title == old.title:
            here.title = p.title
        if here and old and here.extra == old.extra:
            here.extra = p.extra
        if not here and not old and not any(twin(c, ct, ca, of_chap) for c in p.chapters):
            here = Part(p.title, p.extra)
            B.parts.append(here)
            last = None
        for c in p.chapters:
            b, a = twin(c, ct, cb, of_chap), twin(c, ct, ca, of_chap)
            if b and any(x is b for x in map_.values()):
                b = None
            if b and a:
                if b.title == a.title:
                    b.title = c.title
                if b.extra == a.extra:
                    b.extra = c.extra
            if not b and not a:
                b = Chapter(c.title, c.extra)
                into = (_part_of(B, last) if last is not None else None) or here or (B.parts[0] if B.parts else None)
                if into is None:
                    into = Part()
                    B.parts.append(into)
                i = _index(into.chapters, last) if last is not None else -1
                into.chapters.insert(i + 1 if last is not None else len(into.chapters), b)
            if b:
                map_[id(c)] = b
                last = b

    def moves(X, xs):
        """The scenes that X has elsewhere than A had them: another chapter, or another order among those still there"""
        was, is_, still = at(A), at(X), set()
        for c in ca:
            x = twin(c, ca, xs, of_chap)
            if x:
                for op, v in md.diff([k for k in of_chap(c) if k in is_], [k for k in of_chap(x) if k in was]):
                    if op == "=":
                        still.update(v)
        return {k for k in was if k in is_ and k not in still}
    pa, pt, ours3, theirs3 = at(A), at(T), moves(B, cb), moves(T, ct)
    for s, c, _p, _k in list(each(T)):
        was, f = pa.get(s.key), find(B, s.key)
        mine, to, before = f.scene if f else None, map_.get(id(c)), pt[s.key][2]
        if mine and was and mine.title == was[0].title:
            mine.title = s.title
        if mine and not mine.id:
            mine.id = s.id
        moved = bool(mine and was and s.key in theirs3 and s.key not in ours3)
        if (mine or was) and not moved:
            continue
        # its chapter is no longer in ours: back, for what they put in it
        if to is None:
            to = add_chapter(B, c.title, last)
            to.extra = c.extra
            map_[id(c)] = to
        if moved:
            drop_scene(B, s.key)
        i = of_chap(to).index(before) if before and before in of_chap(to) else -1
        to.scenes.insert(len(to.scenes) if before and i < 0 else i + 1, mine or s)
    # taken off by them, and not moved by us meanwhile
    for k in pa:
        if k not in pt and k not in ours3:
            drop_scene(B, k)
    # a chapter they took off, that holds nothing of ours
    for c in ca:
        b = twin(c, ca, chapters(B), of_chap)
        if not twin(c, ca, ct, of_chap) and b and not b.scenes and not b.extra and b.title == c.title:
            for p in B.parts:
                p.chapters = [x for x in p.chapters if x is not b]
    B.data = {}
    return serialize(B, write(ours, _join_data(base, ours, theirs)), url)


# ---- a scene cut in two, two scenes made one --------------------------------------------------------------------------------
def split(content, paragraph, title=""):
    """The place is a paragraph of the text (the first of the second scene) → (first, second): the two files"""
    ps, d = re.split(r"\n{2,}", scene(content)[1]), dict(read(content)[0])
    a = rtrim("\n\n".join(ps[:paragraph]))
    b = rx(r"^\s*(\*\s*\*\s*\*|\*{3,}|-{3,}|_{3,})\s*(\n+|$)").sub("", "\n\n".join(ps[paragraph:]), count=1)
    for k in ("key", "summary", "goal", "obstacle", "outcome"):
        d.pop(k, None)
    return with_scene(content, text=a + "\n" if a else ""), new_scene(title=title, text=b, data=d)


def unite(a, b):
    """The text of b after a's; a keeps its card, filled with what only b's says"""
    da, db, patch = read(a)[0], read(b)[0], {}
    for k, v in db.items():
        if k in ("key", "book"):
            continue
        if isinstance(da.get(k), list) and isinstance(v, list):
            had = [ref_key(x) for x in da[k]]
            patch[k] = da[k] + [x for x in v if ref_key(x) not in had]
        elif _empty(da.get(k)):
            patch[k] = v
    if type(da.get("status")) in (int, float) and type(db.get("status")) in (int, float):
        patch["status"] = min(da["status"], db["status"])
    return write(with_scene(a, text="\n\n".join(x for x in (rtrim(scene(a)[1]), ltrim(scene(b)[1])) if x)), patch)


def join_file(base, ours, theirs, url):
    """Two versions of a file of a book: (text, the passages kept twice). None when it is not one (carnet-store.js, S.joiner)"""
    k = kind(ours) or kind(theirs)
    if not k:
        return None
    return (join_index(base, ours, theirs, url), []) if k == "book" else join_note(base, ours, theirs)
