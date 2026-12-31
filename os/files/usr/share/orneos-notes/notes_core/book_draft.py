"""A draft: the whole book as it was one day, in one Markdown file of its folder that any app can read (js/livre-draft.js; lib/Service/Readers.php reads the same file).
« # » a part, « ## » a chapter, then each scene after a line that says which one it is and what its card said: <!-- k0123456789 {"title": "…", "pov": "…"} -->. Read back,
compared scene by scene with another state, put back in the book. Compared with the web by os/tests/notes/booktwin.py."""
import json
import re
from bisect import bisect_left
from functools import lru_cache

from notes_core import book_md as md, book_model as M
from notes_core.book_js import rx, show, squash, trim
from notes_core.book_time import t

MARK, HEAD, FENCE = re.compile(r"<!-- (k[0-9a-f]{10}) (\{.*\}) -->\Z"), rx(r"^#{1,2}(?:\s|$)"), rx(r"^\s*(```|~~~)")
_COMMENT, _MARKED, _DOUBLED = re.compile(r"<!-- +[k=]"), re.compile(r" <!-- = -->\Z"), re.compile(r"<!--  +[k=]")
PIC = rx(r"(!?\[[^\]\n]*\]\()(<?)(?!(?:[a-z][a-z0-9+.-]*:|\/|#|\.\.\/))([^)\s>][^)>]*)", "i")
_OWN = rx(r"^\.attachments|^[^:#]*\.(png|jpe?g|gif|webp|svg|pdf|mp3|m4a|ogg|wav)\b", "i")
_ENDS = re.compile(r"[ \t]+$", re.M)


class Scene:
    __slots__ = ("key", "title", "text", "data", "dir", "to")

    def __init__(self, key, title="", text="", data=None, dir_=None, to=""):
        self.key, self.title, self.text, self.data, self.dir, self.to = key, title, text, data or {}, dir_, to


class Chapter:
    def __init__(self, title):
        self.title, self.scenes = title, []


class Part:
    def __init__(self, title):
        self.title, self.chapters = title, []


class Draft:
    """name, at, words, key, parts; now: the book as it is"""
    def __init__(self, parts=None, name="", at=0, words=0, key="", now=False):
        self.parts, self.name, self.at, self.words, self.key, self.now = parts if parts is not None else [], name, at, words, key, now


class Place:
    """A scene in a draft: its chapter, its part, the number of the chapter, its place there"""
    def __init__(self, scene, chapter, part, number, at):
        self.scene, self.chapter, self.part, self.number, self.at = scene, chapter, part, number, at


def _json(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("--", "-\\u002d").replace(">", "\\u003e")


def _guard(text):
    """A line of the text that would be read as the structure is marked, and unmarked when read"""
    out, code = [], False
    for x in text.split("\n"):
        if FENCE.search(x):
            code = not code
        out.append(x + " <!-- = -->" if not code and HEAD.search(x) else x.replace("<!-- ", "<!--  ", 1) if _COMMENT.match(x) else x)
    return "\n".join(out)


def _open(text):
    return "\n".join(_MARKED.sub("", x) if HEAD.search(x) else x.replace("<!--  ", "<!-- ", 1) if _DOUBLED.match(x) else x for x in text.split("\n"))


def title_line(s):
    """Only what would be read as Markdown is escaped, as in the other files of a book"""
    return re.sub(r"([\\*_`\[\]~<])", r"\\\1", squash(show(s or "")))


def _plain(s):
    return re.sub(r"\\([\\*_`\[\]~<])", r"\1", s)


def _away(text, to):
    """The pictures of a scene are beside its own file: their address from the folder of the drafts, and back"""
    return PIC.sub(lambda m: m[1] + m[2] + to + m[3] if _OWN.search(m[3]) else m[0], text) if to else text


def _home(text, to):
    return text.replace("](" + to, "](").replace("](<" + to, "](<") if to else text


def path(from_, to):
    """« ../Scènes/ »: from one folder to another"""
    a, b, i = [x for x in str(from_ or "").split("/") if x], [x for x in str(to or "").split("/") if x], 0
    while i < len(a) and i < len(b) and a[i] == b[i]:
        i += 1
    return "../" * (len(a) - i) + "".join(x + "/" for x in b[i:])


def now(K):
    """The book as it is now, in the shape of a draft"""
    parts, words = [], 0
    for p in K.read().parts:
        part = Part(p.title)
        parts.append(part)
        for c in p.chapters:
            chapter = Chapter(c.title)
            part.chapters.append(chapter)
            for s in c.scenes:
                if s.note is None:
                    continue
                words += s.note.count[0]
                chapter.scenes.append(Scene(s.key, s.note.title, trim(s.note.text), {k: v for k, v in s.note.data.items() if k not in ("book", "key")}, s.note.category or ""))
    return Draft(parts, words=words, now=True)


def write(S, name, at, dir_=None, key=""):
    """Its file; dir_: the folder it goes in"""
    out, n, words = [], 0, 0
    for p in S.parts:
        if p.title or len(S.parts) > 1:
            out.append(trim("# " + title_line(p.title)))
        for c in p.chapters:
            out.append(trim("## " + title_line(c.title)))
            for x in c.scenes:
                to = path(dir_, x.dir) if x.dir is not None and dir_ is not None else ""
                about = {**({"title": x.title} if x.title else {}), **x.data, **({"_at": to} if to else {})}
                n += 1
                words += M.count(x.text)[0]
                out.append(f"<!-- {x.key} {_json(about)} -->")
                if trim(x.text):
                    out.append(_guard(_away(trim(x.text), to)))
    return M.write("", {"book": "draft", "key": key or M.new_key(), "made": at, "words": words, "scenes": n}, "# " + title_line(name) + "\n\n" + "\n\n".join(out) + "\n")


@lru_cache(maxsize=24)
def read(content):
    data, body = M.read(content)
    lines, i = body.replace("\r", "").split("\n"), 0
    S = Draft(at=_whole(data.get("made")), words=_whole(data.get("words")), key=data.get("key") or "")
    part = chapter = scene = None
    code, text = False, []

    def end():
        nonlocal scene, text, code
        if scene is not None:
            scene.text = _home(trim(_open("\n".join(text))), scene.to)
        scene, text, code = None, [], False

    def to_part(title):
        nonlocal part, chapter
        part, chapter = Part(title), None
        S.parts.append(part)

    def to_chapter(title):
        nonlocal chapter
        if part is None:
            to_part("")
        chapter = Chapter(title)
        part.chapters.append(chapter)
    while i < len(lines) and not trim(lines[i]):
        i += 1
    if i < len(lines) and rx(r"^#\s").search(lines[i]):
        S.name = _plain(squash(lines[i][1:]))
        i += 1
    for x in lines[i:]:
        m = MARK.match(x)
        if m:
            try:
                d = json.loads(m[2])
            except ValueError:                       # a line someone changed: text
                d = None
            if d:
                end()
                if chapter is None:
                    to_chapter("")
                scene = Scene(m[1], show(d.pop("title", "") or ""), "", None, None, d.pop("_at", "") or "")
                scene.data = d
                chapter.scenes.append(scene)
                continue
        if scene is not None and FENCE.search(x):
            code = not code
        if not code and HEAD.search(x) and not _MARKED.search(x):
            end()
            title = _plain(squash(x.lstrip("#")))
            if x.startswith("##"):
                to_chapter(title)
            else:
                to_part(title)
            continue
        if scene is not None:
            text.append(x)
    end()
    return S


def _whole(v):
    try:
        return int(float(show(v))) if v else 0
    except ValueError:
        return 0


def scenes(S):
    out, k = [], 0
    for p in S.parts:
        for c in p.chapters:
            k += 1
            out += [Place(x, c, p, k, i) for i, x in enumerate(c.scenes)]
    return out


def chapters(S):
    """[(chapter, title of the part it begins, number)]"""
    out = []
    for p in S.parts:
        for i, c in enumerate(p.chapters):
            out.append((c, p.title if not i else "", len(out) + 1))
    return out


def find(S, key):
    return next((x for x in scenes(S) if x.scene.key == key), None)


def bare(s):
    """What a reader sees of a text: neither the comments of the margin nor the spaces at the end of a line"""
    return trim(_ENDS.sub("", md.bare(str(s or ""))))


def _steady(a):
    """The places of the longest run of growing numbers: the scenes that have not moved"""
    tails, ends, prev, keep = [], [], [], set()
    for i, v in enumerate(a):
        lo = bisect_left(ends, v)
        prev.append(tails[lo - 1] if lo else -1)
        if lo == len(tails):
            tails.append(i)
            ends.append(v)
        else:
            tails[lo], ends[lo] = i, v
    k = tails[-1] if tails else -1
    while k >= 0:
        keep.add(k)
        k = prev[k]
    return keep


class Row:
    """state: same | changed | new | gone; a, b: its places before and after"""
    __slots__ = ("key", "state", "moved", "a", "b", "words")

    def __init__(self, key, state, moved, a, b, words):
        self.key, self.state, self.moved, self.a, self.b, self.words = key, state, moved, a, b, words


def compare(A, B):
    """From one state to another, in the order of the second one, what is gone at the place it had"""
    a, b = scenes(A), scenes(B)
    in_a, in_b, rows = {x.scene.key: i for i, x in enumerate(a)}, {x.scene.key for x in b}, []
    common = [x.scene.key for x in b if x.scene.key in in_a]
    keep = _steady([in_a[k] for k in common])
    still = {k for i, k in enumerate(common) if i in keep}

    def count(x):
        return M.count(x.scene.text)[0] if x else 0
    for x in b:
        k = x.scene.key
        y = a[in_a[k]] if k in in_a else None
        rows.append(Row(k, "new" if y is None else "same" if bare(y.scene.text) == bare(x.scene.text) else "changed", y is not None and k not in still, y, x, count(x) - count(y)))
    for i, y in enumerate(a):
        if y.scene.key in in_b:
            continue
        at = 0
        for j in range(i - 1, -1, -1):
            at = next((n for n, r in enumerate(rows) if r.a is a[j]), -1) + 1
            if at:
                break
        rows.insert(at, Row(y.scene.key, "gone", False, y, None, -count(y)))
    return rows


def total(rows):
    out = {"same": 0, "changed": 0, "new": 0, "gone": 0, "moved": 0, "words": 0}
    for r in rows:
        out[r.state] += 1
        out["moved"] += r.moved
        out["words"] += r.words
    return out


_APART, _INK = re.compile(r"\n{2,}"), rx(r"\S")


def _near(a, b):
    from notes_core.book_js import size  # noqa: PLC0415
    if size(a) + size(b) > 24000:
        return True
    x, y, o, k = [w for w in md.words(a) if _INK.search(w)], [w for w in md.words(b) if _INK.search(w)], {}, 0
    for w in x:
        o[w] = o.get(w, 0) + 1
    for w in y:
        if o.get(w, 0) > 0:
            o[w] -= 1
            k += 1
    return 2 * k >= .4 * (len(x) + len(y))


def changes(a, b):
    """The changes of one scene, paragraph by paragraph: [("=", [lines])], ("~", before, after), ("-" or "+", [lines])"""
    ds, out = [(op, list(v)) for op, v in md.diff(_APART.split(bare(a)), _APART.split(bare(b)))], []
    for i, (op, v) in enumerate(ds):
        if op == "=":
            out.append(("=", v))
            continue
        if op == "+" and i and ds[i - 1][0] == "-":
            continue
        n = ds[i + 1][1] if op == "-" and i + 1 < len(ds) and ds[i + 1][0] == "+" else None
        if not n:
            out.append((op, v))
            continue
        # paragraphs that say most of the same words are the same one, retouched
        x, y = list(v), list(n)
        while x or y:
            j = next((j for j, q in enumerate(y) if _near(x[0], q)), -1) if x else -1
            if j < 0 and x:
                out.append(("-", [x.pop(0)]))
            elif j < 0:
                out.append(("+", [y.pop(0)]))
            else:
                for _ in range(j):
                    out.append(("+", [y.pop(0)]))
                out.append(("~", x.pop(0), y.pop(0)))
    return out


# ---- back in the book ----------------------------------------------------------------------------------------------------------------------------------------
def place(S, key, B):
    """Where a scene that is no longer in the book goes: after the one it followed in the draft, else at the head of its chapter's scenes → (chapter, at) of B, or
    (None, the chapter it comes after or None, title)"""
    from notes_core.book_ai import fold  # noqa: PLC0415
    every = scenes(S)
    i = next((i for i, x in enumerate(every) if x.scene.key == key), -1)
    if i < 0:
        return None
    me = every[i]
    for x in reversed(every[:i]):
        if x.number != me.number:
            break
        f = M.find(B, x.scene.key)
        if f:
            return f.chapter, f.at + 1
    for x in every[i + 1:]:
        if x.number != me.number:
            break
        f = M.find(B, x.scene.key)
        if f:
            return f.chapter, f.at
    named = next((c for c in M.chapters(B) if fold(c.title) == fold(me.chapter.title)), None) if me.chapter.title else None
    if named is not None:
        return named, len(named.scenes)
    for x in reversed(every[:i]):
        f = M.find(B, x.scene.key)
        if f:
            return None, f.chapter, me.chapter.title
    return None, None, me.chapter.title


def _put(K, key, was, new):
    K.files.write(key, new)

    def back():
        n = K.files.get(key)
        if n is not None:
            K.files.write(key, was if n.content == new else M.join_note(new, was, n.content)[0])
            K.read()
    return back


def put_scene(K, S, key):
    """One scene as it was: its text and its title; the card keeps what was decided since → what undoes it"""
    x, f = find(S, key), M.find(K.read(), key)
    n = f.scene.note if f else None
    if x is None:
        return None
    if n is not None:
        return _put(K, n.key, n.content, M.with_scene(n.content, title=x.scene.title, text=x.scene.text + "\n"))
    p, first = place(S, key, K.B), None
    if p[0] is None:
        _none, after, title = p

        def add(B):
            c = M.add_chapter(B, title, K.same(B, after) if after is not None else None)
            if after is None:
                part = next(q for q in B.parts if any(y is c for y in q.chapters))
                part.chapters = [y for y in part.chapters if y is not c]
                part.chapters.insert(0, c)
        first = K.change(add)
        cs = M.chapters(K.read())
        if after is not None:
            same = K.same(K.B, after)
            chapter = cs[next(i for i, c in enumerate(cs) if c is same) + 1]
        else:
            chapter = cs[0]
        at = 0
    else:
        chapter, at = p
    _note, undo = K.add_scene(chapter, at, x.scene.title, x.scene.text + "\n", {**x.scene.data, "key": key})

    def back():
        undo()
        if first:
            first()
    return back


def put_all(K, S):
    """The whole book as it was. The scenes written since go in the cuttings, never in the bin → (what undoes it, how many cuttings)"""
    was, backs, gone, made, cut = K.n.content, [], [], [], 0
    have = {s.key: s.note for s in M.scenes(K.read()) if s.note is not None}
    wanted = {x.scene.key for x in scenes(S)}
    for x in scenes(S):
        s, n = x.scene, have.get(x.scene.key)
        if n is not None:
            patch = {k: None for k in n.data if k not in ("book", "key") and k not in s.data}
            new = M.write(M.with_scene(n.content, title=s.title, text=s.text + "\n"), {**patch, **s.data})
            if new != n.content:
                backs.append(_put(K, n.key, n.content, new))
        else:
            made.append(K.make("scene", M.new_scene(s.title, s.text + "\n" if s.text else "", s.data, s.key)).key)
    for k, n in have.items():
        if k in wanted:
            continue
        gone.append(n.key)
        if trim(n.text):
            cut += 1
            made.append(K.make("cut", M.write("", {"book": "cut", "key": M.new_key(), "from": M.ref(k, n.title)}, "# " + title_line(n.title or t("scene")) + "\n\n" + n.text)).key)
    if gone:
        K.files.remove(gone)
    ids = {x.data.get("key"): x.id if isinstance(x.id, int) else 0 for x in K.notes("scene")}

    def put(B):
        B.parts = [M.Part(p.title, chapters=[M.Chapter(c.title, scenes=[M.Scene(x.key, ids.get(x.key, 0), x.title) for x in c.scenes]) for c in p.chapters]) for p in S.parts]
    K.change(put)

    def back():
        if gone:
            K.files.restore(gone)
        for b in backs:
            b()
        old = M.parse(was)
        K.change(lambda B: setattr(B, "parts", old.parts))
        if made:
            K.files.remove(made)
        K.read()
    return back, cut, gone


__all__ = ["bare", "changes", "chapters", "compare", "find", "now", "place", "put_all", "put_scene", "read", "scenes", "total", "write"]
