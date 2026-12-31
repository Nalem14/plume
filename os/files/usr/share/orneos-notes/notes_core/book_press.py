"""The book put together for every format: each scene read into a small tree (its paragraphs, italics, notes, pictures), the chapters in order, the pages around the text
(dedication, rights…) and how the book is to be made. The paper, the e-book and Word all draw from book(K): what one shows, the others have (js/livre-publish-book.js, the
drawing of js/carnet-md.js). Compared with the web by os/tests/notes/booktwin.py."""
import re
from functools import lru_cache

from notes_core import book_md as md, book_model as M, book_text as T
from notes_core.book_js import head, num, rx, show, trim
from notes_core.book_time import t
from notes_core.book_words import WORDS

NB = "\u00a0"

# ---- Markdown → HTML, as the web draws it ------------------------------------------------------------------------------------------------------------------
_LINK = rx(r'(!?)\[([^\]]*)\]\((<[^>]+>|[^)\s]+)(?:\s+"[^"]*")?\)')
_CODE, _ESCAPED, _BR = rx(r"`([^`]+)`"), rx(r"\\([\\`*_{}[\]()#+\-.!|~=<>])"), rx(r"<br\s*\/?>", "i")
_CALL, _AT = rx(r"\[\^[^\]\s]+\]"), rx(r"@(?=\[[^\]]*\]\(<?mention:)")
_BARE = rx(r"""<(https?:\/\/[^>\s]+)>|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"»])""")
_HELD = re.compile("\u0001([0-9]+)\u0002")
_MARKS = [(rx(r"\*\*(?=\S)([\s\S]*?\S)\*\*"), r"<strong>\1</strong>"), (rx(r"(^|[^\w])__(?=\S)([\s\S]*?\S)__(?!\w)"), r"\1<u>\2</u>"), (rx(r"~~(?=\S)([\s\S]*?\S)~~"), r"<s>\1</s>"),
          (rx(r"==(?=\S)([\s\S]*?\S)=="), r"<mark>\1</mark>"), (rx(r"\+\+(?=\S)([\s\S]*?\S)\+\+"), r"<u>\1</u>"), (rx(r"(^|[^\w*])\*(?!\s)([^*]*?[^\s*])\*(?![\w*])"), r"\1<em>\2</em>"),
          (rx(r"(^|[^\w_])_(?!\s)([^_]*?[^\s_])_(?![\w_])"), r"\1<em>\2</em>")]
_SAFE, _UNSAFE = rx(r"^(https?:|mailto:|tel:|\/(?!\/)|#|\.attachments|[^:]*$)", "i"), rx(r"^\s*(javascript|data|vbscript):", "i")
_AUDIO = rx(r"\.(ogg|oga|opus|webm|m4a|mp3|wav|flac|aac)(?:$|[?#])", "i")
_NOTE_URL = re.compile(r"^https?://[^/]+(?:/index\.php)?/apps/(?:notes/note|orneos_notes/n)/[0-9]+")
_ITEM, _ITEM_TEXT, _BOX = rx(r"^(\s*)([-*+]|\d+[.)])\s+"), rx(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$"), rx(r"^\[([ xX])\]\s+(.*)$")
_FENCE, _HEADING, _RULE, _CALLOUT, _QUOTE = md.FENCE, rx(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*$"), rx(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$"), rx(r"^\s*:::\s*(\w+)?"), rx(r"^\s{0,3}>")
_PICTURE = rx(r'^\s*!\[([^\]]*)\]\((<[^>]+>|[^)\s]+)(?:\s+"([^"]*)")?\)\s*$')
_STOPS = rx(r"^\s{0,3}(#{1,6}\s|>|:::|<details>|([-*+]|\d+[.)])\s+)")
_IS_ITEM = rx(r"^\s*([-*+]|\d+[.)])\s+")


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _safe_url(u):
    u = re.sub(r"^<|>\Z", "", u)
    return u if _SAFE.search(u) and not _UNSAFE.search(u) else "#"


def _own_link(url, label, picture):
    """A sound, a note linked: their name alone in a book"""
    return "<span>" + esc(re.sub(r"^📎\s*", "", label)) + "</span>" if not picture and (_AUDIO.search(url) or _NOTE_URL.search(url)) else ""


def _inline(s):
    keep = []

    def hold(html):
        keep.append(html)
        return f"\u0001{len(keep) - 1}\u0002"
    s = _CODE.sub(lambda m: hold("<code>" + esc(m[1]) + "</code>"), s)
    s = _ESCAPED.sub(lambda m: hold(esc(m[1])), s)
    s = _BR.sub(lambda m: hold("<br>"), s)
    s = _AT.sub("", _CALL.sub("", s))

    def link(m):
        url, label = _safe_url(m[3]), m[2]
        own = _own_link(url, label, bool(m[1]))
        if own:
            return hold(own)
        if m[1]:
            return hold(f'<img loading="lazy" alt="{esc(label)}" src="{esc(url)}">')
        if m[0][m[0].index("](") + 2:].startswith("mention:"):
            return hold('<span class="who-at">@' + esc(re.sub("^@", "", label)) + "</span>")
        return hold(f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{_inline(label)}</a>')
    s = _LINK.sub(link, s)

    def bare(m):
        u = m[1] or m[2]
        return hold(f'<a href="{esc(u)}" target="_blank" rel="noopener noreferrer">' + esc(re.sub(r"^https?://(www\.)?", "", u)) + "</a>")
    s = esc(_BARE.sub(bare, s))
    for mark, to in _MARKS:
        s = mark.sub(to, s)
    for _ in range(4):
        if "\u0001" not in s:
            break
        s = _HELD.sub(lambda m: keep[int(m[1])], s)
    return s


def _list(ls, i):
    m = _ITEM.search(ls[i][1])
    base, ordered, out = len(m[1]), bool(re.search("[0-9]", m[2])), []
    start = int(re.match("[0-9]+", m[2])[0]) if ordered else 1
    while i < len(ls):
        m = _ITEM_TEXT.search(ls[i][1])
        if not m or len(m[1]) < base:
            break
        if len(m[1]) > base + 1:
            i, sub = _list(ls, i)
            if out and out[-1].endswith("</li>"):
                out[-1] = out[-1][:-5] + sub + "</li>"
            continue
        if bool(re.search("[0-9]", m[2])) != ordered:
            break
        c = _BOX.search(m[3])
        at, text = ls[i][0], c[2] if c else m[3]
        i += 1
        while i < len(ls) and trim(ls[i][1]) and rx(r"^\s+\S").search(ls[i][1]) and not _IS_ITEM.search(ls[i][1]):
            text += "\n" + trim(ls[i][1])
            i += 1
        out.append("<li" + (f' class="todo{" done" if c[1] != " " else ""}" data-line="{at}"' if c else "") + ">" + _inline(text).replace("\n", "<br>") + "</li>")
        while i + 1 < len(ls) and not trim(ls[i][1]) and _IS_ITEM.search(ls[i + 1][1]):
            i += 1
    return i, ("<ol" + (f' start="{start}"' if start > 1 else "") + ">" if ordered else "<ul>") + "".join(out) + ("</ol>" if ordered else "</ul>")


def _blocks(ls):
    out, i = [], 0
    while i < len(ls):
        at, x, code = ls[i]
        if code and _FENCE.search(x):
            lang, buf = trim(rx(r"^\s*(```|~~~)").sub("", x)), []
            i += 1
            while i < len(ls) and not _FENCE.search(ls[i][1]):
                buf.append(ls[i][1])
                i += 1
            i += 1
            out.append("<pre" + (f' data-lang="{esc(lang)}"' if lang else "") + "><code>" + esc("\n".join(buf)) + "</code></pre>")
            continue
        if not trim(x):
            i += 1
            continue
        m = _HEADING.search(x)
        if m:
            n = len(m[1])
            out.append(f"<h{n}>{_inline(m[2])}</h{n}>")
            i += 1
            continue
        if _RULE.search(x):
            out.append("<hr>")
            i += 1
            continue
        m = _CALLOUT.search(x)
        if m:
            inside = []
            i += 1
            while i < len(ls) and not rx(r"^\s*:::\s*$").search(ls[i][1]):
                inside.append(ls[i])
                i += 1
            i += 1
            out.append(f'<div class="callout" data-callout="{esc((m[1] or "info").lower())}"><div>{_blocks(inside)}</div></div>')
            continue
        if rx(r"^\s*<details>", "i").search(x):
            summary, inside = "", []
            i += 1
            while i < len(ls) and not re.search("</details>", ls[i][1], re.I):
                m = re.search(r"<summary>(.*?)(</summary>|\Z)", ls[i][1], re.I)
                if m:
                    summary = m[1]
                elif not rx(r"^\s*<\/summary>\s*$", "i").search(ls[i][1]):
                    inside.append(ls[i])
                i += 1
            i += 1
            out.append(f"<details><summary>{_inline(summary)}</summary>{_blocks(inside)}</details>")
            continue
        if _QUOTE.search(x):
            inside = []
            while i < len(ls) and _QUOTE.search(ls[i][1]):
                inside.append((ls[i][0], rx(r"^\s{0,3}>\s?").sub("", ls[i][1]), False))
                i += 1
            out.append(f"<blockquote>{_blocks(inside)}</blockquote>")
            continue
        if "|" in x and i + 1 < len(ls) and md.rule(ls[i + 1][1]):
            sides = [("center" if c.startswith(":") else "right") if c.endswith("-:") else "" for c in md.cells(ls[i + 1][1])]

            def row(line, tag, sides=sides):
                return "<tr>" + "".join(f"<{tag}" + (f' style="text-align:{sides[k]}"' if k < len(sides) and sides[k] else "") + f">{_inline(c)}</{tag}>" for k, c in enumerate(md.cells(line))) + "</tr>"
            html = '<div class="tw"><table><thead>' + row(x, "th") + "</thead><tbody>"
            i += 2
            while i < len(ls) and "|" in ls[i][1] and trim(ls[i][1]):
                html += row(ls[i][1], "td")
                i += 1
            out.append(html + "</tbody></table></div>")
            continue
        if _IS_ITEM.search(x):
            j, html = _list(ls, i)
            i = i + 1 if j == i else j
            out.append(html)
            continue
        m = _PICTURE.search(x)
        if m and not _own_link(_safe_url(m[2]), m[1], True):
            out.append(f'<figure class="fig"><img loading="lazy" alt="{esc(m[1])}" src="{esc(_safe_url(m[2]))}">' + (f"<figcaption>{esc(m[3])}</figcaption>" if m[3] and m[3] not in ("card", "preview") else "") + "</figure>")
            i += 1
            continue
        p = []
        while i < len(ls) and trim(ls[i][1]) and not ls[i][2] and (not p or not _STOPS.search(ls[i][1])):
            p.append(re.sub(r"\\\Z", "", trim(ls[i][1])))
            i += 1
        if not p:                                    # a fence that nothing opens
            i += 1
            continue
        out.append("<p>" + _inline("\n".join(p)).replace("\n", "<br>") + "</p>")
    return "".join(out)


def html(content):
    return _blocks([(x[0], x[1], bool(x[2])) for x in md.lines(content)])


# ---- a tree out of it: 'text', or a Node ---------------------------------------------------------------------------------------------------------------------------
class Node:
    __slots__ = ("t", "a", "k")

    def __init__(self, t_, a=None, k=None):
        self.t, self.a, self.k = t_, a if a is not None else {}, k if k is not None else []


VOID = ("br", "hr", "img")
_TAG = rx(r"""<(\/?)([a-z][a-z0-9]*)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)|<""")
_ATTRIBUTE = rx(r'([\w-]+)(?:="([^"]*)")?')


def _plainly(s):
    return re.sub("&(amp|lt|gt|quot);", lambda m: {"amp": "&", "lt": "<", "gt": ">", "quot": '"'}[m[1]], s)


def tree(source):
    root = Node("")
    stack = [root]
    for m in _TAG.finditer(source):
        top = stack[-1]
        if m[4] is not None or not m[2]:
            top.k.append(_plainly(m[4] or "<"))
            continue
        if m[1]:
            for i in range(len(stack) - 1, 0, -1):
                if stack[i].t == m[2]:
                    del stack[i:]
                    break
            continue
        el = Node(m[2], {k: _plainly(v or "") for k, v in _ATTRIBUTE.findall(m[3])})
        top.k.append(el)
        if m[2] not in VOID:
            stack.append(el)
    return root.k


def each(nodes, fn):
    for n in nodes:
        if not isinstance(n, str):
            fn(n)
            each(n.k, fn)


def text(nodes):
    if not isinstance(nodes, list):
        nodes = [nodes]
    return "".join(n if isinstance(n, str) else "\n" if n.t == "br" else "" if n.t == "fn" else text(n.k) for n in nodes)


# ---- a scene: its blocks, and the notes at the foot of its pages ---------------------------------------------------------------------------------------------------
_NOTE, _DEEPER, _CALLED = rx(r"^\s{0,3}\[\^([^\]\s]+)\]:[ \t]?(.*)$"), rx(r"^(\s{2,}|\t)\S"), rx(r"\[\^([^\]\s]+)\](?!:)")


def notes(source):
    """(text, {id: Markdown}): the footnotes taken out of the text, the comments of the margin dropped"""
    out, found, cur, code = [], {}, None, False
    for x in md.bare(source).split("\n"):
        if _FENCE.search(x):
            code = not code
        m = None if code else _NOTE.search(x)
        if m:
            cur = m[1]
            found[cur] = m[2]
            continue
        if cur is not None:
            if _DEEPER.search(x):
                found[cur] += "\n" + trim(x)
                continue
            if not trim(x):
                continue
            cur = None
            if out and trim(out[-1]):
                out.append("")
        out.append(x)
    return "\n".join(out), found


_MARKED = re.compile("\ue000([0-9]+)\ue001")


def parse(source, found=None):
    """Markdown → a tree, with a Node 'fn' {id} where a note is called"""
    ids = []

    def call(m):
        if found is None or m[1] not in found:
            return ""
        ids.append(m[1])
        return f"\ue000{len(ids) - 1}\ue001"
    out = tree(html(_CALLED.sub(call, source)))

    def walk(nodes):
        i = 0
        while i < len(nodes):
            n = nodes[i]
            if not isinstance(n, str):
                _tidy(n)
                walk(n.k)
            elif "\ue000" in n:
                bits = [Node("fn", {"id": ids[int(s)]}) if j % 2 else s for j, s in enumerate(_MARKED.split(n)) if j % 2 or s]
                nodes[i:i + 1] = bits
                i += len(bits) - 1
            i += 1
    walk(out)
    return out


def _tidy(n):
    """What belongs to a screen is not in a book: targets, lazy pictures, boxes to tick, people named with « @ »"""
    for k in ("target", "rel", "loading", "data-line"):
        n.a.pop(k, None)
    kind = n.a.get("class")
    if kind == "who-at":
        del n.a["class"]
        n.k = [re.sub("^@", "", text(n.k))]
    elif kind in ("todo", "todo done"):
        n.a["done"] = "1" if kind.endswith(" done") else ""
        del n.a["class"]


_BLOCK, _FLAT = re.compile(r"(p|h[0-9]|blockquote|div|pre)\Z"), re.compile(r"(p|h[0-9]|blockquote|div|pre|code)\Z")


def _inline_only(nodes):
    out = []
    for i, b in enumerate(nodes):
        if isinstance(b, str):
            out.append(b)
            continue
        if _BLOCK.match(b.t) and i and out:
            out.append(" ")
        out += _inline_only(b.k) if _FLAT.match(b.t) else [b]
    return out


@lru_cache(maxsize=1500)
def scene(content):
    """(nodes, {id: nodes}) read once per text"""
    source, found = notes(M.scene(content)[1])
    return parse(source, found), {k: _inline_only(parse(v)) for k, v in found.items()}


# ---- the pages around the text: notes of the book, of the kind « page » ----------------------------------------------------------------------------------------------
AROUND, FILE = ("rights", "dedication", "epigraph", "thanks", "bio"), ("synopsis", "back", "letter")


def page_note(K, which):
    return next((x for x in K.notes("page") if x.data.get("page") == which), None)


def page_text(K, which):
    x = page_note(K, which)
    return trim(x.text) if x is not None else ""


def set_page(K, which, source, data=None):
    """Written, made when it is not there yet; an empty one stays: it is the writer's note"""
    x, body = page_note(K, which), rx(r"\s+$").sub("", str(source)) + "\n"
    if x is not None:
        K.files.write(x.key, M.write(M.with_scene(x.content, text=body), data or {}))
    else:
        K.files.create(M.write("", {"book": "page", "key": M.new_key(), "page": which, **(data or {})}, "# " + t("pg_" + which) + "\n\n" + body), K.dir + "/" + t("bookAround"))


# ---- how the book is made: « layout: [size pocket, font literata, …] » in its index ----------------------------------------------------------------------------------
SIZES = {"pocket": (108, 178), "b13": (130, 200), "b14": (140, 210), "a5": (148, 210), "b15": (150, 230), "us5": (139.7, 215.9), "us6": (152.4, 228.6), "a4": (210, 297)}
BODY = {"pocket": 9.5, "b13": 10.5, "b14": 11, "a5": 11, "b15": 11.5, "us5": 11, "us6": 11.5, "a4": 12}
_OPTION = re.compile(r"([A-Za-z0-9_]+) (.*)\Z")


def defaults(d):
    latin = T.lang(d) in ("fr", "es", "it", "pt")
    return {"size": "b13", "font": "literata", "body": "", "lead": "1.42", "margin": "normal", "start": "right", "head": "book", "folio": "outer", "sep": "blank", "drop": "", "num": "number",
            "toc": "end" if latin else "front", "half": "1", "hyph": "1", "ms": "full", "msl": "1.5", "msp": ""}


def options(K):
    d = K.data()
    o = defaults(d)
    for s in M.as_list(d.get("layout")):
        m = _OPTION.match(show(s))
        if m and m[1] in o:
            o[m[1]] = "" if m[2] == "-" else m[2]
    if o["size"] not in SIZES:
        o["size"] = "b13"
    o["pt"], o["lang"] = num(o["body"]) or BODY[o["size"]], T.lang(d)
    return o


def set_option(K, name, value):
    """→ what undoes it"""
    d, now = defaults(K.data()), options(K)
    now[name] = show(value)
    if name == "size":
        now["body"] = ""
    out = [f"{x} {now[x] or '-'}" for x in d if now[x] != d[x]]

    def put(B):
        if out:
            B.data["layout"] = out
        else:
            B.data.pop("layout", None)
    return K.change(put)


# ---- the whole book -------------------------------------------------------------------------------------------------------------------------------------------------
class Scene:
    __slots__ = ("key", "note", "nodes", "notes")

    def __init__(self, key, note, nodes, notes_):
        self.key, self.note, self.nodes, self.notes = key, note, nodes, notes_


class Chapter:
    def __init__(self, no, title, scenes, key):
        self.no, self.title, self.scenes, self.key = no, title, scenes, key


class Part:
    def __init__(self, title, chapters):
        self.title, self.chapters = title, chapters


class Book:
    """title, subtitle, author, lang, w: its words, o: how it is made, parts, pages: {dedication: nodes…}, words, signs"""
    def __init__(self, **o):
        self.__dict__.update(o)

    @property
    def chapters(self):
        return [c for p in self.parts for c in p.chapters]


def book(K, every=False):
    """Empty scenes are left out, and the chapters that hold nothing (every keeps them)"""
    B, d, no, words, signs = K.read(), K.data(), 0, 0, 0
    lang, parts, pages = T.lang(d), [], {}
    for p in B.parts:
        cs = []
        for c in p.chapters:
            no += 1
            ss = []
            for s in c.scenes:
                if s.note is None:
                    continue
                nodes, found = scene(s.note.content)
                words += s.note.count[0]
                signs += s.note.count[1]
                if nodes or every:
                    ss.append(Scene(s.key, s.note, nodes, found))
            if ss or every and c.scenes:
                cs.append(Chapter(no, c.title or "", ss, c.scenes[0].key if c.scenes else ""))
        if cs:
            parts.append(Part(p.title or "", cs))
    for k in AROUND:
        s = page_text(K, k)
        if s:
            pages[k] = parse(notes(s)[0])
    return Book(title=B.title or "", subtitle=show(d.get("subtitle") or ""), author=show(d.get("author") or ""), lang=lang, w=WORDS.get(lang, WORDS["en"]), o=options(K), parts=parts, pages=pages, words=words, signs=signs,
                data=dict(d))


def roman(n):
    out = ""
    for v, s in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out += s
            n -= v
    return out


def heading(X, c):
    """(the line above the title, the title): « 17 » and « La cave du café », or « Chapitre 17 » alone"""
    n = X.o["num"]
    s = "" if n == "none" else X.w["chapter"] + NB + str(c.no) if n == "word" else roman(c.no) if n == "roman" else str(c.no)
    return (s, c.title) if c.title else ("", s or str(c.no))


def entry(X, c):
    """One line of the table: « 17. La cave du café », « Chapitre 17 »"""
    s, title = heading(X, c)
    word = X.o["num"] == "word"
    if c.title:
        return (s + ((NB + ": " if X.lang == "fr" else ": ") if word else ". ") if s else "") + c.title
    return title if word else X.w["chapter"] + NB + title


def file_name(X, more, ext):
    """A name of file without what a system refuses"""
    return head(trim(rx(r"\s+").sub(" ", re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", (X.title or t("book")) + (" - " + more if more else "")))), 120) + "." + ext


# ---- as plain text, as Markdown ---------------------------------------------------------------------------------------------------------------------------------------
def _blocks_text(nodes, out):
    for n in nodes:
        if isinstance(n, str):
            if trim(n):
                out.append(trim(n))
        elif n.t == "hr":
            out.append("* * *")
        elif re.match(r"(p|h[0-9]|pre|summary|figcaption)\Z", n.t):
            out.append(text(n.k))
        elif n.t in ("ul", "ol"):
            start = int(n.a.get("start") or 1)
            out.append("\n".join((f"{start + i}. " if n.t == "ol" else "– ") + trim(text(x if isinstance(x, str) else x.k)) for i, x in enumerate(n.k)))
        elif n.t == "table":
            each([n], lambda r: out.append("\t".join(text(c.k) for c in r.k)) if r.t == "tr" else None)
        elif n.t == "img":
            if n.a.get("alt"):
                out.append(f"[{n.a['alt']}]")
        else:
            _blocks_text(n.k, out)


def as_text(X):
    out = [x for x in (X.title, X.subtitle, X.author) if x]
    for p in X.parts:
        if p.title:
            out.append("\n\n" + p.title.upper())
        for c in p.chapters:
            out.append("\n\n" + "\n".join(x for x in heading(X, c) if x))
            for i, s in enumerate(c.scenes):
                if i:
                    out.append("* * *")
                _blocks_text(s.nodes, out)
    return re.sub(r"\n{4,}", "\n\n\n", "\n\n".join(out)) + "\n"


def as_files(X):
    """The files of the book, one per chapter, in order: they open anywhere → [(name, text)]"""
    def safe(s):
        return head(trim(rx(r"\s+").sub(" ", re.sub(r'[\\/:*?"<>|]', " ", str(s)))), 80)
    out = []
    for i, p in enumerate(X.parts):
        dir_ = f"{i + 1:02d} {safe(p.title)}/" if p.title else ""
        for c in p.chapters:
            name = c.title or f"{X.w['chapter']} {c.no}"
            out.append((f"{dir_}{('00' + str(c.no))[-3:]} {safe(name)}.md", f"# {name}\n\n" + "\n\n* * *\n\n".join(trim(md.bare(s.note.text)) for s in c.scenes) + "\n"))
    return out


# ---- XML and XHTML out of the tree --------------------------------------------------------------------------------------------------------------------------------------
_REFUSED = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_OUTSIDE = rx(r"^(https?|mailto|tel):", "i")


def xml(s):
    return esc(_REFUSED.sub("", str(s)))


def markup(nodes, fn=None, img=None, link=True):
    """fn(id) → a call to a note, img(node) → a picture; link: False for their text alone"""
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append(xml(n))
        elif n.t == "fn":
            out.append(fn(n.a["id"]) if fn else "")
        elif n.t == "img":
            out.append(img(n) if img else "")
        elif n.t == "a" and (not link or not _OUTSIDE.search(n.a.get("href") or "")):
            out.append(markup(n.k, fn, img, link))
        elif n.t in VOID:
            out.append(f"<{n.t}/>")
        else:
            a = "".join(f' {k}="{xml(n.a[k])}"' for k in ("href", "start", "class", "style", "colspan") if n.a.get(k))
            box = ("☑ " if n.a["done"] else "☐ ") if "done" in n.a else ""
            out.append(f"<{n.t}{a}>{box}{markup(n.k, fn, img, link)}</{n.t}>")
    return "".join(out)


# ---- before it goes out ----------------------------------------------------------------------------------------------------------------------------------------------------
_REMARK = re.compile(r"\[\^comment-[\w-]+\](?!:)")


def checks(K):
    from notes_core.book import status  # noqa: PLC0415
    B, r = K.read(), {"empty": [], "undone": [], "typo": 0, "first": "", "comments": 0, "remarked": "", "untitled": [], "titled": 0}
    o = {"dialogue": True, **K.data()}
    for s in M.scenes(B):
        n = s.note
        if n is None or not n.count[0]:
            r["empty"].append(s.key)
        elif status(n) < 2:
            r["undone"].append(s.key)
        c = len(_REMARK.findall(n.content)) if n is not None else 0
        if c:
            r["comments"] += c
            r["remarked"] = r["remarked"] or s.key
        if n is not None:
            k = _faults(n.text, repr((T.lang(o), T.quotes(o))), T.lang(o), show(o.get("quotes") or ""))
            if k:
                r["typo"] += k
                r["first"] = r["first"] or s.key
    for c in M.chapters(B):
        if c.title:
            r["titled"] += 1
        elif c.scenes:
            r["untitled"].append(c.scenes[0].key)
    r.update(title=bool(B.title), author=bool(K.data().get("author")), loose=len(B.loose))
    return r


@lru_cache(maxsize=4000)
def _faults(text_, _way, lang, quotes):
    return T.faults(text_, {"dialogue": True, "language": lang, "quotes": quotes})


def fix_typo(K):
    """The typography of the language, on every scene → (scenes, what undoes it)"""
    from notes_core.book_draft import _put  # noqa: PLC0415
    o, backs = {"dialogue": True, **K.data()}, []
    for s in M.scenes(K.read()):
        n = s.note
        if n is None or n.readonly:
            continue
        y = T.clean(n.text, o)
        if y != n.text:
            backs.append(_put(K, n.key, n.content, M.with_scene(n.content, text=y)))
    K.read()
    return len(backs), lambda: [b() for b in backs]


# ---- where it was sent: a table, one line each -------------------------------------------------------------------------------------------------------------------------
STATES = ("todo", "sent", "again", "no", "yes")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _cells(line):
    s, out, c, i = re.sub(r"\|\Z", "", re.sub(r"^\|", "", trim(line))), [], "", 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 2] in ("|", "\\"):
            i += 1
            c += s[i]
        elif s[i] == "|":
            out.append(trim(c))
            c = ""
        else:
            c += s[i]
        i += 1
    return out + [trim(c)]


def sendings(K):
    """[{who, when, state, mail, note, back}]"""
    from notes_core.book_strings import STRINGS  # noqa: PLC0415
    x, out = page_note(K, "sending"), []
    for line in [y for y in (x.text if x is not None else "").split("\n") if rx(r"^\s*\|").search(y)][2:]:
        c = _cells(line) + [""] * 6
        state = next((k for i in range(3) for k in STATES if STRINGS["sd_" + k][i] == c[2]), "sent")
        out.append({"who": c[0], "when": c[1] if _DAY.match(c[1]) else "", "state": state, "mail": c[3], "back": c[4] if _DAY.match(c[4]) else "", "note": c[5].replace("<br>", "\n")})
    return out


def set_sendings(K, rows):
    def e(s):
        return rx(r"\s*\n\s*").sub("<br>", str(s or "").replace("\\", "\\\\").replace("|", "\\|"))
    out = ["| " + " | ".join(t(k) for k in ("sdWho", "sdWhen", "sdState", "sdMail", "sdRemind", "sdNote")) + " |", "| ---|---|---|---|---|--- |"]
    set_page(K, "sending", "\n".join(out + ["| " + " | ".join([e(x["who"]), x["when"], t("sd_" + x["state"]), e(x["mail"]), x["back"], e(x["note"])]) + " |" for x in rows]))
