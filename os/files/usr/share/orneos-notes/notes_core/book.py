"""A book on this computer: its index, its scenes and its cards, taken from the notes of the account and written through them (nothing waits for
the network). js/livre-book.js, livre-moves.js, livre-days.js and livre-edge.js without their pages: what the window changes goes through
`change`, which gives back what undoes it. No window here: books.py shows it."""
import math
import re
import time
from datetime import date, timedelta

from notes_core import book_checks as Q, book_import as I, book_md as md, book_model as M, book_text as T, book_time as Z
from notes_core.book_js import squash, trim
from notes_core.book_time import fold, nb, t, tn

# where each kind of note goes in the folder of the book
DIRS = {"scene": "bookScenes", "person": "bookPeople", "place": "bookPlaces", "thread": "bookThreads", "secret": "bookSecrets", "research": "bookResearch",
        "cut": "bookCuts", "draft": "bookDrafts"}
COLORS = ("klein", "vdg", "safran", "prune", "teal")
STATUS = ("stIdea", "stWriting", "stDraft", "stDone")
DRAWN = ("water", "rings", "trains", "hills", "grid")
TINTS = ("klein", "safran", "prusse", "vdg", "prune", "paper")
KINDS = ("novel", "stories", "essay", "memoir", "guide", "thesis", "script", "other")


def safe(s):
    return squash(re.sub(r"^[. ]+|[. ]+$", "", re.sub(r'[*|/\\:"<>?]', " ", str(s or ""))))[:80].strip()


def in_folder(note, folder):
    return note.category == folder or note.category.startswith(folder + "/")


def order(notes):
    """By name, « 2 » before « 10 »"""
    return sorted(notes, key=lambda n: (I.natural(n.title), n.key))


class Files:
    """The notes of the account as the model wants them. store: notes_core/store.py"""

    def __init__(self, store, url):
        self.store, self.url, self._kept, self._list = store, url, {}, None
        self.seen = {}                          # what was worked out since the last change

    def forget(self):
        """Something changed in the store: read again at the next question"""
        self._list = None
        self.seen = {}

    def once(self, key, make):
        """The same answer until something changes in the store: a page asks the same thing for each of its lines"""
        self.all()
        if key not in self.seen:
            self.seen[key] = make()
        return self.seen[key]

    def all(self):
        if self._list is None:
            out, kept = [], {}
            for r in self.store.notes():
                sig = (r["rid"], r["content"], r["category"], r["modified"], r["readonly"], r["shared"])
                had = self._kept.get(r["key"])
                n = had[1] if had and had[0] == sig else M.Note(r["rid"] or r["key"], r["content"], r["modified"], r["created"], r["category"], r["key"], bool(r["readonly"]),
                                                               bool(r["shared"]))
                kept[r["key"]] = (sig, n)
                out.append(n)
            self._kept, self._list = kept, out
        return self._list

    def get(self, key):
        return self.once("by key", lambda: {n.key: n for n in self.all()}).get(key)

    def write(self, key, content):
        if self.store.edit(key, content=content):
            self.forget()

    def create(self, content, category):
        key = self.store.create(content, category)
        self.forget()
        return self.get(key)

    def move(self, key, category):
        self.store.edit(key, category=category)
        self.forget()

    def remove(self, keys):
        self.store.delete(*keys)
        self.forget()

    def restore(self, keys):
        self.store.undelete(*keys)
        self.forget()

    # ---- the books --------------------------------------------------------------------------------------------------------
    def books(self):
        """The index of every book, the last one written first"""
        return sorted((n for n in self.all() if n.kind == "book"), key=lambda n: -max([n.modified, *(x.modified for x in self.within(n))]))

    def within(self, n):
        """The notes in the folder of this index, without those of a book put inside it"""
        return self.once(("within", n.key), lambda: self._within(n))

    def _within(self, n):
        if not n.category:
            return []
        inner = [x.category for x in self.all() if x.key != n.key and x.category != n.category and in_folder(x, n.category) and x.kind == "book"]
        return [x for x in self.all() if x.key != n.key and in_folder(x, n.category) and not any(in_folder(x, c) for c in inner)]

    def book_of(self, n):
        """The book of a scene or of a card: the index of the nearest folder above it"""
        above = [b for b in self.all() if b.kind == "book" and b.category and in_folder(n, b.category)]
        return max(above, key=lambda b: len(b.category), default=None)

    def new_book(self, title="", data=None, folder=None, empty=False, lang="fr"):
        """A new book, with a first chapter and its first scene, ready to be written in: (index, scene)"""
        base = t("books") if folder is None else folder
        name = safe(title) or t("book")
        root = (base + "/" if base else "") + name
        taken, dir_, k = {fold("/".join(n.category.split("/")[:i])) for n in self.all() for i in range(1, n.category.count("/") + 2)}, root, 2
        while fold(dir_) in taken:
            dir_, k = f"{root} {k}", k + 1
        B, scene = M.Book({"book": "book", "key": M.new_key(), "language": lang, **{a: b for a, b in (data or {}).items() if b not in (None, "")}}, title), None
        if not empty:
            scene = self.create(M.new_scene(), dir_ + "/" + t(DIRS["scene"]))
            M.add_scene(B, M.Scene(scene.data["key"]), M.add_chapter(B, ""))
        return self.create(M.serialize(B, "", self.url), dir_), scene


class Open:
    """A book being read or written"""

    def __init__(self, files, key):
        self.files, self.key, self._sig, self.B = files, key, None, None
        self.read()

    @property
    def n(self):
        return self.files.get(self.key)

    @property
    def dir(self):
        n = self.n
        return n.category if n else ""

    def data(self):
        n = self.n
        return n.data if n else {}

    def notes(self, kind=""):
        n = self.n
        return self.files.once(("notes", self.key, kind), lambda: [x for x in self.files.within(n) if (x.kind == kind if kind else x.kind)]) if n else []

    def cards(self, kind):
        """Every card of a kind, by name"""
        return self.files.once(("cards", self.key, kind), lambda: order(self.notes(kind)))

    def card(self, ref):
        k = M.ref_key(ref)
        return self.files.once(("by ref", self.key), lambda: {x.data.get("key"): x for x in reversed(self.notes())}).get(k) if k else None

    def read(self):
        """The structure as it is now, joined to the notes; read again only when something changed"""
        self.B = self.files.once(("read", self.key), self._read)
        return self.B

    def _read(self):
        n = self.n
        if n is None:
            return self.B or M.Book()
        within = self.files.within(n)
        sig = (n.content, tuple((x.id, x.content) for x in within if x.kind == "scene"))
        if sig != self._sig:
            self._sig, self.B = sig, M.resolve(M.parse(n.content), within)
            for i, c in enumerate(M.chapters(self.B)):
                c.no = i
        return self.B

    def change(self, fn):
        """fn(B) changes the structure; False from it: nothing to do. → a function that puts it back as it was, or None"""
        n = self.n
        before = n.content
        B = M.resolve(M.parse(before), self.files.within(n))
        if fn(B) is False:
            return None
        after = M.serialize(B, before, self.files.url)
        if after == before:
            return None
        self.files.write(n.key, after)
        self.read()

        def undo():
            # put back over what may have come from elsewhere meanwhile
            now = self.n.content
            self.files.write(self.key, before if now == after else M.join_index(after, before, now, self.files.url))
            self.read()
        return undo

    def same(self, B, c):
        """The same chapter in the structure being changed: known by one of its scenes, else by its place"""
        if c is None:
            return None
        f = M.find(B, c.scenes[0].key) if c.scenes else None
        if f:
            return f.chapter
        every = M.chapters(B)
        return every[c.no] if c.no is not None and c.no < len(every) else None

    def tidy(self):
        """A scene has its number, or another title: the index says it too"""
        n = self.n
        if n is None or n.readonly:
            return False
        old = {s.key or f"#{s.id}": s for s in M.scenes(M.parse(n.content))}

        def differs(B):
            for s in M.scenes(B):
                o = old.get(s.key) or old.get(f"#{s.id}")
                if o is None or (o.id, o.title, o.key) != (s.id, s.title, s.key):
                    return True
            return False
        return self.change(differs) is not None

    def folder_of(self, kind):
        return self.dir + "/" + t(DIRS[kind]) if kind in DIRS else self.dir

    # ---- scenes ---------------------------------------------------------------------------------------------------------------
    def make(self, kind, content):
        return self.files.create(content, self.folder_of(kind))

    @staticmethod
    def _line(x):
        return M.Scene(x.data.get("key", ""), x.id if isinstance(x.id, int) else 0, x.title)

    def add_scene(self, chapter=None, at=None, title="", text="", data=None):
        """(note, undo)"""
        x = self.make("scene", M.new_scene(title, text, data))
        undo = self.change(lambda B: M.add_scene(B, self._line(x), self.same(B, chapter), at))

        def back():
            undo()
            self.files.remove([x.key])
            self.read()
        return x, back

    def new_scene(self, chapter=None, after="", cur=""):
        """A scene after another, or at the end of a chapter: the same point of view, place and day as the one before"""
        f = M.find(self.read(), after) if after else None
        here = M.find(self.B, cur) if cur else None
        every = M.chapters(self.B)
        chapter = chapter or (f.chapter if f else here.chapter if here else every[-1] if every else None)
        last = f.scene if f else chapter.scenes[-1] if chapter and chapter.scenes else None
        was = last.note.data if last and last.note else {}
        d = {k: was[k] for k in ("pov", "place", "date") if was.get(k)}
        if was.get("pov"):
            d["who"] = [was["pov"]]
        return self.add_scene(chapter, f.at + 1 if f else None, data=d)

    def new_chapter(self, after=None):
        x = self.make("scene", M.new_scene())
        undo = self.change(lambda B: M.add_scene(B, M.Scene(x.data["key"]), M.add_chapter(B, "", self.same(B, after))))

        def back():
            undo()
            self.files.remove([x.key])
            self.read()
        return x, back

    def remove_scene(self, key):
        """Off the book and in the trash; the last one leaves an empty one in its place → undo"""
        f = M.find(self.read(), key)
        if f is None:
            return None
        if len(M.scenes(self.B)) == 1:
            self.add_scene(f.chapter)
        x = f.scene.note
        if x:
            self.files.remove([x.key])
        undo = self.change(lambda B: M.drop_scene(B, key))

        def back():
            if x:
                self.files.restore([x.key])
            if undo:
                undo()
            self.read()
        return back

    def split(self, key, paragraph, title=""):
        """The scene cut before this paragraph; what follows becomes the scene after it → (note, undo)"""
        f = M.find(self.read(), key)
        x = f.scene.note if f else None
        if x is None:
            return None
        before = x.content
        first, second = M.split(before, paragraph, title)
        y = self.make("scene", second)
        self.files.write(x.key, first)

        def put(B):
            g = M.find(B, key)
            M.add_scene(B, self._line(y), g.chapter, g.at + 1)
        undo = self.change(put)

        def back():
            undo()
            self.files.write(x.key, M.join_note(first, before, self.files.get(x.key).content)[0])
            self.files.remove([y.key])
            self.read()
        return y, back

    def unite(self, key):
        """The scene joined to the one before it in the book → (note, undo)"""
        every = M.scenes(self.read())
        i = next((i for i, s in enumerate(every) if s.key == key), 0)
        a, b = (every[i - 1].note, every[i].note) if i > 0 else (None, None)
        if a is None or b is None:
            return None
        was, now = a.content, M.unite(a.content, b.content)
        self.files.write(a.key, now)
        self.files.remove([b.key])
        undo = self.change(lambda B: M.drop_scene(B, key))

        def back():
            self.files.restore([b.key])
            if undo:
                undo()
            self.files.write(a.key, M.join_note(now, was, self.files.get(a.key).content)[0])
            self.read()
        return a, back

    def set(self, x, patch):
        """Some fields of a scene's card, of a character's…; None takes one off → undo"""
        x = self.files.get(x.key)
        if x is None:
            return None
        was = {k: x.data.get(k) for k in patch}
        self.files.write(x.key, M.write(x.content, patch))
        self.read()
        return lambda: self.set(x, was)

    def rename(self, x, title):
        x = self.files.get(x.key)
        if x is not None:
            self.files.write(x.key, M.with_scene(x.content, title=title))
            self.read()

    def total(self, scenes=None):
        """(words, signs) of some scenes, all of them without it"""
        if scenes is None:
            return self.files.once(("total", self.key), lambda: self.total(M.scenes(self.read())))
        w = s = 0
        for x in scenes:
            if x.note is not None:
                a, b = x.note.count
                w += a
                s += b
        return w, s

    # ---- moved --------------------------------------------------------------------------------------------------------------------
    def move_scene(self, key, chapter, at=None):
        return self.change(lambda B: M.move_scene(B, key, self.same(B, chapter), at))

    def move_chapter(self, c, to, below):
        def go(B):
            x, y = self.same(B, c), self.same(B, to)
            p = next((q for q in B.parts if any(z is y for z in q.chapters)), None)
            return M.move_chapter(B, x, p, next(i for i, z in enumerate(p.chapters) if z is y) + (1 if below else 0)) if x and p else False
        return self.change(go)

    def rename_chapter(self, c, title):
        def go(B):
            x = self.same(B, c)
            if x is None or x.title == title:
                return False
            x.title = title
            return True
        return self.change(go)

    @staticmethod
    def _drop(B, x):
        for p in B.parts:
            p.chapters = [y for y in p.chapters if y is not x]
        B.parts = [p for p in B.parts if p.chapters or p.title]

    def drop_chapter(self, c):
        """The chapter and its scenes, to the trash → undo"""
        keys = [s.note.key for s in c.scenes if s.note is not None]
        self.files.remove(keys)
        undo = self.change(lambda B: self._drop(B, self.same(B, c)))

        def back():
            self.files.restore(keys)
            if undo:
                undo()
            self.read()
        return back

    def unite_chapter(self, c):
        def go(B):
            x = self.same(B, c)
            y = M.chapters(B)[c.no - 1]
            y.scenes = y.scenes + x.scenes
            y.extra = "\n\n".join(e for e in (y.extra, x.extra) if e)
            x.scenes = []
            self._drop(B, x)
        return self.change(go) if c.no else None

    # ---- what is shown of it ---------------------------------------------------------------------------------------------------------
    @property
    def title(self):
        return self.read().title or t("bookUntitled")

    def color(self, ref):
        """The colour of a card: chosen, else by its order among the ones of its kind (two that follow each other never share it)"""
        x = self.card(ref)
        if x is None:
            return ""
        if x.data.get("color") in COLORS:
            return x.data["color"]
        every = sorted(self.notes(x.kind), key=lambda y: (y.created or y.modified or 0, str(y.data.get("key"))))
        return COLORS[next((i for i, y in enumerate(every) if y.key == x.key), 0) % len(COLORS)]

    def name_of(self, ref):
        x = self.card(ref)
        return x.title if x else " ".join(str(ref or "").split(" ")[1:])

    def layers(self):
        """[(key, name)] of what the edge can show in this book: only what its cards say"""
        ds = [s.note.data for s in M.scenes(self.read()) if s.note is not None]
        out = [("state", t("layState"))]
        for k, name in (("pov", "layPov"), ("tension", "layTension")):
            if any(d.get(k) not in (None, "", []) for d in ds):
                out.append((k, t(name)))
        out.append(("length", t("layLength")))
        return out + [("who:" + str(x.data.get("key")), t("layWho", n=x.title)) for x in self.cards("person")] \
            + [("th:" + str(x.data.get("key")), x.title) for x in self.cards("thread")]

    def where(self, key):
        """The scenes where a card is, in the order of the book"""
        return [s for s in M.scenes(self.read()) if s.note is not None and Q.is_in(s.note, key)]

    # ---- the cards ------------------------------------------------------------------------------------------------------------------------
    def new_card(self, kind, name, data=None):
        """Its colour is written with it, the least used among its kind: it never changes by itself"""
        used = [self.color(x.data.get("key")) for x in self.cards(kind)]
        color = min(COLORS, key=lambda c: (used.count(c), COLORS.index(c))) if kind in ("person", "place", "thread") else None
        x = self.make(kind, M.write("", {"book": kind, "key": M.new_key(), "color": color, **(data or {})}, "# " + re.sub(r"([\\*_`\[\]~])", r"\\\1", str(name)) + "\n"))
        self.read()
        return x

    _TITLES = re.compile(r"(M|Mme|Mlle|Mr|Mrs|Ms|Dr|Le|La|Les|L’.*|The|Der|Die|Das|Herr|Frau|Saint|Sainte|Oncle|Tante|Père|Mère|Docteur|Monsieur|Madame)\.?\Z", re.I)

    def names(self, x):
        """What it is called: its whole name, its first word when no other card has it, its other names"""
        n = x.title
        first, out = re.split(r"\s+", n)[0], [n]
        others = any(y.key != x.key and fold(re.split(r"\s+", y.title)[0]) == fold(first) for y in self.cards(x.kind))
        if x.kind == "person" and first != n and len(first) > 2 and first[0].isupper() and not others and not self._TITLES.match(first):
            out.append(first)
        return [s for s in out + [trim(s) for s in str(x.data.get("aliases") or "").split(",")] if s]

    @staticmethod
    def _named(names):
        body = "|".join(re.sub("['’]", "['’]", re.escape(s)) for s in names)
        return re.compile(r"(?<![^\W_])(?:" + body + r")(?![^\W_])") if names else None

    def unnoted(self, x):
        """The scenes that name it without its being noted there: [(scene, quote)]"""
        names = self.names(x)
        if not names:
            return []
        r, k, off, out = self._named(names), x.data.get("key"), [str(y) for y in M.as_list(x.data.get("notin"))], []
        for s in M.scenes(self.read()):
            if s.note is None or s.key in off or Q.is_in(s.note, k):
                continue
            p = plain_text(s.note.content)
            m = r.search(p)
            if m:
                a = max(0, m.start() - 50)
                out.append((s, ("…" if a else "") + re.sub(r"\s+", " ", p[a:m.end() + 60]) + "…"))
        return out

    def note_there(self, s, x):
        """The card is said to be in the scene"""
        ref = M.ref(x.data["key"], x.title)
        f = {"person": "who", "thread": "threads"}.get(x.kind)
        n = self.files.get(s.note.key)
        return self.set(n, {f: M.as_list(n.data.get(f)) + [ref]} if f else {"place": ref})

    def flip(self, s, x):
        """In the scene, or not any more"""
        k, f, n = x.data["key"], "threads" if x.kind == "thread" else "who", self.files.get(s.note.key)
        on = Q.is_in(n, k)
        rest = [r for r in M.as_list(n.data.get(f)) if M.ref_key(r) != k]
        p = {f: rest if on else rest + [M.ref(k, x.title)]}
        if on and f == "who" and M.ref_key(n.data.get("pov")) == k:
            p["pov"] = None
        return self.set(n, p)

    def links(self, key=""):
        """The ties between people: [(a, b, words, as written on a's card)]; kept on the card of one of the two, seen from both"""
        out = []
        for x in self.cards("person"):
            a = x.data.get("key")
            for raw in M.as_list(x.data.get("links")):
                m = re.match(r"(k[0-9a-f]{10})\s*([\s\S]*)\Z", str(raw))
                if m and self.card(m[1]) and (not key or key in (a, m[1])):
                    out.append((a, m[1], m[2], str(raw)))
        return out


@M.lru_cache(maxsize=2000)
def plain_text(content):
    """A scene as one reads it, line by line"""
    return "\n".join(md.plain(x) for x in md.bare(M.scene(content)[1]).split("\n"))


def facts(x):
    """What the text says of a card: [(scene or "", words, as written)]"""
    out = []
    for s in M.as_list(x.data.get("facts")):
        s = str(s)
        m = re.match(r"(k[0-9a-f]{10})\s+([\s\S]*)\Z", s)
        out.append((m[1], m[2], s) if m else ("", s, s))
    return out


def status(n):
    """0 an idea, 1 being written, 2 first draft, 3 done. Without it: what the text says"""
    if n is None:
        return 0
    s = n.data.get("status")
    return s if type(s) is int and 0 <= s <= 3 else 1 if n.count[0] else 0


def short(name):
    return (re.split(r"\s+", str(name or "")) or [""])[0]


def title_of(s):
    """What a scene is called when it has no title: its first words"""
    n = s.note if isinstance(s, M.Scene) else s
    if n is None:
        return s.title or t("sceneNew")
    if n.title:
        return n.title
    text = n.text
    first = next((x for x in text.split("\n") if trim(x)), "")
    w = " ".join(re.split(r"\s+", md.plain(re.sub(r"^—\s*", "", first)))[:7])
    return w + ("…" if len(text) > len(w) + 2 else "") if w else t("sceneNew")


def cover_of(n):
    """« water klein », or the address of a picture beside the index"""
    d = n.data
    if d.get("cover"):
        return str(d["cover"])
    k = 0
    for c in str(d.get("key") or n.id):
        k = (k * 31 + ord(c)) % 9973
    return DRAWN[k % len(DRAWN)] + " " + TINTS[(k >> 3) % (len(TINTS) - 1)]


def edge(K, layer="state", hits=None):
    """The whole book on one band: [{title (of the part), first (a part begins), weight, scenes: [{key, weight, status, idea, color, high, dim}]}], a line per scene,
    as thick as it is long. color: a colour of the cards, or « state0 » to « state3 »; high: 0 (the usual height) or in pixels"""
    B = K.read()
    every = M.scenes(B)
    words = [s.note.count[0] if s.note is not None else 0 for s in every]
    mean = max(120, sum(words) / max(1, len(every)))
    floor, i, out = mean * .35, 0, []
    layer = "hits" if hits is not None else layer
    who = layer.split(":", 1)[1] if ":" in layer else ""
    own = K.color(who) or "klein" if who else ""
    for pi, p in enumerate(B.parts):
        for ci, c in enumerate(p.chapters):
            if not c.scenes:
                continue
            box, total = [], 0
            for s in c.scenes:
                n, w = s.note, max(floor, words[i])
                d, st, color, high, dim = n.data if n is not None else {}, status(n), "klein", 0, False
                total += w
                if layer == "state":
                    color = f"state{st}"
                elif layer == "pov":
                    color = K.color(d.get("pov")) if d.get("pov") else ""
                    dim = not color
                elif layer == "tension":
                    v = d.get("tension")
                    color, dim = "prune", v is None
                    high = 4 + min(10, max(0, v if isinstance(v, (int, float)) else 0)) * 2.7
                elif layer == "length":
                    high = 5 + min(1, w / (mean * 2.2)) * 27
                elif layer == "hits":
                    color, dim = "prune", s.key not in hits
                    high = 0 if dim else 31
                elif who:
                    color, dim = own, n is None or not Q.is_in(n, who)
                box.append({"key": s.key, "weight": w, "status": st, "idea": not (st or words[i]), "color": color, "high": high, "dim": dim})
                i += 1
            out.append({"title": p.title if not ci else "", "first": not ci and pi > 0, "weight": total, "scenes": box})
    return out


# ---- the words of each day (js/livre-days.js): mine is what the account keeps about the book ---------------------------------------------------
def goal(mine):
    return mine.get("goal", 500)


def last_days(mine, k):
    """The last k days, the oldest first: [(date, words)]"""
    days, today = mine.get("days") or {}, date.today()
    return [(d, days.get(d.isoformat(), 0)) for d in (today - timedelta(days=i) for i in range(k - 1, -1, -1))]


def pace(mine):
    """Words a day over the last thirty days, the days without writing included, from the first one on; 0 when it is too soon to say"""
    ls = [w for _d, w in last_days(mine, 30)]
    i = next((i for i, w in enumerate(ls) if w > 0), -1)
    return 0 if i < 0 or len(ls) - i < 4 else sum(ls[i:]) / (len(ls) - i)


def end_day(mine, words, target):
    """The day the length aimed at is reached at that pace, or None"""
    p = pace(mine)
    if not p or not target or words >= target:
        return None
    left = math.ceil((target - words) / p)
    return None if left > 3650 else date.today() + timedelta(days=left)


# ---- a manuscript becomes a book (js/livre-import.js, run) ----------------------------------------------------------------------------------------
def bring(files, D, cut, title="", author="", K=None, lang="fr"):
    """What was read and cut (book_import.py) as a new book, or at the end of K → (index note, first scene, undo)"""
    told = I.language(D)
    parts, made = [], []
    made_at = K
    book = None
    if K is None:
        book, _none = files.new_book(squash(title), {"author": trim(author), "kind": "novel" if D.scriv else None}, empty=True, lang=told if told in ("fr", "en", "de", "es", "it", "pt", "nl") else lang)
        made_at = Open(files, book.key)
    for p in cut.parts:
        part = M.Part(p.title)
        parts.append(part)
        for c in p.chapters:
            chapter = M.Chapter(c.title)
            part.chapters.append(chapter)
            for s in c.scenes:
                x = made_at.make("scene", M.new_scene(s.title, s.text, {"status": 1 if s.text else 0, "summary": squash(s.summary)[:2000]}))
                made.append(x)
                chapter.scenes.append(M.Scene(x.data["key"], 0, s.title))
    first = made[0] if made else None
    for c in D.cards:
        made.append(made_at.make(c["kind"], M.write("", {"book": c["kind"], "key": M.new_key(), "summary": squash(c["summary"])[:2000]},
                                                    "# " + re.sub(r"([\\*_`\[\]~])", r"\\\1", c["title"] or t("untitled")) + "\n\n" + c["text"] + "\n")))

    def put(B):
        if K is None:
            B.parts = parts
            return
        for p in parts:
            if not p.title and B.parts:
                B.parts[-1].chapters += p.chapters
            else:
                B.parts.append(p)
    undo = made_at.change(put)

    def back():
        files.remove([x.key for x in made] + ([book.key] if book else []))
        if undo and book is None:
            undo()
    return made_at.n, first, back


__all__ = ["Files", "Open", "T", "Z", "bring", "cover_of", "edge", "end_day", "facts", "goal", "last_days", "nb", "pace", "short", "status", "time", "title_of", "tn"]
