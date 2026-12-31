"""The e-book: an EPUB 3 any reader opens (with the older table some still want), made here and sent nowhere. One file per chapter, notes that open in place, the pictures of the
scenes, the cover, what the law asks for accessibility. The reader keeps his own letters, size and colours (js/livre-epub.js); and the whole book in one web page."""
import hashlib
import io
import re
import zipfile
from base64 import b64encode
from datetime import datetime, timezone

from notes_core import book_press as P
from notes_core.book_js import head, rx, trim
from notes_core.book_words import CSS

XML = '<?xml version="1.0" encoding="UTF-8"?>\n'
esc = P.xml


class Picture:
    """name in the archive, type, its bytes, its size, what is said of it"""
    def __init__(self, name, kind, data, w=0, h=0, alt=""):
        self.name, self.type, self.data, self.w, self.h, self.alt = name, kind, data, w, h, alt

    def __repr__(self):
        return self.name


def picture_key(note, src):
    """One picture shown twice is one file"""
    return src if re.match(r"[a-z]+:|/", src or "", re.I) else (note.key, src)


def zipped(files):
    """[(name, text or bytes)] → an archive; nothing is compressed, the first file first (it is how a reader knows what it opens)"""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in files:
            info = zipfile.ZipInfo(name, datetime.now().timetuple()[:6])
            info.external_attr = 0o644 << 16
            z.writestr(info, data if isinstance(data, bytes) else data.encode("utf-8", "replace"))
    return out.getvalue()


def page(X, title, body, kind="", cls=""):
    return (XML + f'<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{esc(X.lang)}" xml:lang="{esc(X.lang)}">\n<head>\n<meta charset="UTF-8"/>\n<title>'
            + esc(title or X.title) + '</title>\n<link rel="stylesheet" type="text/css" href="style.css"/>\n</head>\n<body' + (f' epub:type="{kind}"' if kind else "") + (f' class="{cls}"' if cls else "") + f">\n{body}\n</body>\n</html>\n")


_TITLE = re.compile(r"h([0-9])\Z")


def chapter(X, c, pics, src=lambda p: p.name):
    """A chapter; pics: {key: Picture or None}"""
    found, call, first, (no, title) = [], None, True, P.heading(X, c)

    def fn(id_):
        n = len(found) + 1
        found.append(call.notes.get(id_, []))
        return f'<a epub:type="noteref" role="doc-noteref" href="#n{n}" id="r{n}"><sup>{n}</sup></a>'

    def img(n):
        alt = n.a.get("alt") or ""
        p = (pics or {}).get(picture_key(call.note, n.a.get("src") or ""))
        return f'<img src="{esc(src(p))}" alt="{esc(alt)}"/>' if p else f"<span>[{esc(alt)}]</span>" if alt else ""

    def sep():
        return '<p class="sep" role="separator">\u00a0</p>' if X.o["sep"] == "blank" else '<p class="sep">' + ("* * *" if X.o["sep"] == "stars" else "\u2014\u2002\u25c7\u2002\u2014") + "</p>"

    def blocks(nodes, gap):
        nonlocal first
        out = []
        for n in nodes:
            if isinstance(n, str):
                if trim(n):
                    out.append(f"<p>{esc(n)}</p>")
                continue
            if n.t == "hr":
                first = True
                out.append(sep())
                continue
            m = _TITLE.match(n.t)
            if m:
                first = True
                tag = f"h{max(2, min(6, int(m[1])))}"
                out.append(f"<{tag}>{P.markup(n.k, fn, img)}</{tag}>")
            elif n.t == "p":
                cls = "gap" if gap and first else "f" if first else ""
                first = gap = False
                out.append("<p" + (f' class="{cls}"' if cls else "") + f">{P.markup(n.k, fn, img)}</p>")
            else:
                first = True
                s = P.markup([n], fn, img)
                out.append(f'<div class="fig">{s}</div>' if n.t == "img" else s)
        return "\n".join(x for x in out if x)
    body = []
    for i, s in enumerate(c.scenes):
        call, first = s, True
        gap = bool(i) and X.o["sep"] == "blank"
        body.append((sep() + "\n" if i and not gap else "") + blocks(s.nodes, gap))
    out = '<section epub:type="chapter" role="doc-chapter" aria-labelledby="t">\n<h1 id="t">' + (f'<span class="no">{esc(no)}</span> ' if no else "") + esc(title) + "</h1>\n" + "\n".join(body)
    if found:
        out += '\n<div class="notes">\n' + "\n".join(f'<aside epub:type="footnote" role="doc-footnote" id="n{i + 1}"><p><a href="#r{i + 1}" role="doc-backlink">{i + 1}</a>. {P.markup(n)}</p></aside>' for i, n in enumerate(found)) + "\n</div>"
    return out + "\n</section>"


def isbn(s):
    """978-2-07-036822-8 → its thirteen digits when they are right, else « »"""
    s = re.sub("[^0-9Xx]", "", str(s or ""))
    if not re.match(r"[0-9]{13}\Z", s):
        return ""
    return "" if sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(s)) % 10 else s


def _uuid(s):
    h = hashlib.sha256(("orneos-livre-" + s).encode()).hexdigest()
    return f"{h[:8]}-{h[8:12]}-5{h[13:16]}-a{h[17:20]}-{h[20:32]}"


def files(X, pics, cover=None, about="", now=None):
    """The files of the archive: [(name, text or bytes)]; cover: (extension, type, bytes)"""
    d, w, out, man, spine, toc = X.data, X.w, [], [], [], []
    now = now or datetime.now(timezone.utc)

    def add(id_, name, kind, data, props="", spined=False, linear=True):
        out.append(["OEBPS/" + name, data])
        man.append(f'<item id="{id_}" href="{name}" media-type="{kind}"' + (f' properties="{props}"' if props else "") + "/>")
        if spined:
            spine.append(f'<itemref idref="{id_}"' + ("" if linear else ' linear="no"') + "/>")
    X1, right = "application/xhtml+xml", isbn(d.get("isbn"))
    uid = "urn:isbn:" + right if right else "urn:uuid:" + _uuid(str(d.get("key") or X.title))

    def para(k):
        return P.markup(X.pages[k])
    if cover:
        add("cover-image", "images/cover." + cover[0], cover[1], cover[2], "cover-image")
        add("cover", "cover.xhtml", X1, page(X, w["cover"], f'<div class="cov"><img src="images/cover.{cover[0]}" alt="{esc(", ".join(x for x in (X.title, X.author) if x))}"/></div>', "cover"), spined=True, linear=False)
    add("title", "title.xhtml", X1, page(X, X.title, '<section class="tp" epub:type="titlepage">\n' + (f'<p class="au">{esc(X.author)}</p>\n' if X.author else "") + f"<h1>{esc(X.title)}</h1>"
                                         + (f'\n<p class="su">{esc(X.subtitle)}</p>' if X.subtitle else "") + "\n</section>", "frontmatter"), spined=True)
    for k, kind, cls in (("rights", "copyright-page", "rights"), ("dedication", "dedication", "ded"), ("epigraph", "epigraph", "epi")):
        if k in X.pages:
            add(k, k + ".xhtml", X1, page(X, w[k], f'<section class="{cls}" epub:type="{kind}">\n{para(k)}\n</section>', "frontmatter"), spined=True)
    add("nav", "nav.xhtml", X1, None, "nav", spined=True)
    nav = out[-1]
    for i, p in enumerate(X.parts):
        into = toc
        if p.title:
            pn = f"part{i + 1}"
            add(pn, pn + ".xhtml", X1, page(X, p.title, f'<section class="part" epub:type="part" role="doc-part" aria-label="{esc(p.title)}">\n<h1>{esc(p.title)}</h1>\n</section>', "bodymatter"), spined=True)
            into = []
            toc.append((p.title, pn + ".xhtml", into, False))
        for c in p.chapters:
            cn = "ch" + ("00" + str(c.no))[-3:]
            add(cn, cn + ".xhtml", X1, page(X, P.entry(X, c), chapter(X, c, pics), "bodymatter"), spined=True)
            into.append((P.entry(X, c), cn + ".xhtml", [], True))
    for k, kind, role in (("thanks", "acknowledgments", "doc-acknowledgments"), ("bio", "appendix", "")):
        if k in X.pages:
            add(k, k + ".xhtml", X1, page(X, w[k], "<section" + ("" if kind == "appendix" else f' epub:type="{kind}" role="{role}"') + f' aria-labelledby="t">\n<h1 id="t">{esc(w[k])}</h1>\n{para(k)}\n</section>', "backmatter"), spined=True)
            toc.append((w[k], k + ".xhtml", [], False))
    used, alts = [], True
    for p in pics.values():
        if p and p.name not in used:
            used.append(p.name)
            alts = alts and bool(p.alt)
            add("i" + re.sub("[^0-9]", "", p.name), p.name, p.type, p.data)

    def ol(l):
        return "<ol>" + "".join(f'<li><a href="{h}">{esc(s)}</a>{ol(k) if k else ""}</li>' for s, h, k, _c in l) + "</ol>"

    def begins(l):
        return next((x for x in (h if c else begins(k) for _s, h, k, c in l) if x), "")
    begin = begins(toc)
    nav[1] = page(X, w["toc"], f'<nav epub:type="toc" role="doc-toc" id="toc" aria-labelledby="t">\n<h1 id="t">{esc(w["toc"])}</h1>\n{ol(toc)}\n</nav>\n<nav epub:type="landmarks" hidden="hidden" aria-label="{esc(w["toc"])} 2">\n<ol>'
                  + (f'<li><a epub:type="cover" href="cover.xhtml">{esc(w["cover"])}</a></li>' if cover else "") + f'<li><a epub:type="titlepage" href="title.xhtml">{esc(w["title"])}</a></li><li><a epub:type="toc" href="nav.xhtml#toc">{esc(w["toc"])}</a></li>'
                  + (f'<li><a epub:type="bodymatter" href="{begin}">{esc(w["start"])}</a></li>' if begin else "") + "</ol>\n</nav>", "frontmatter")
    count = 0

    def points(l):
        nonlocal count
        s = ""
        for name, h, k, _c in l:
            count += 1
            s += f'<navPoint id="p{count}" playOrder="{count}"><navLabel><text>{esc(name)}</text></navLabel><content src="{h}"/>{points(k)}</navPoint>'
        return s
    deep, all_points = 2 if any(k for _s, _h, k, _c in toc) else 1, points(toc)
    add("ncx", "toc.ncx", "application/x-dtbncx+xml", XML + f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="{esc(X.lang)}"><head><meta name="dtb:uid" content="{esc(uid)}"/><meta name="dtb:depth" content="{deep}"/>'
        f'<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head><docTitle><text>{esc(X.title or w["title"])}</text></docTitle><navMap>{all_points}</navMap></ncx>')
    add("css", "style.css", "text/css", CSS)
    rights = head(trim(rx(r"\s+").sub(" ", P.text(X.pages["rights"]))), 400) if "rights" in X.pages else ""
    meta = (f'<dc:identifier id="uid">{esc(uid)}</dc:identifier><dc:title id="t">{esc(X.title or w["title"])}</dc:title><meta refines="#t" property="title-type">main</meta>'
            + (f'<dc:title id="st">{esc(X.subtitle)}</dc:title><meta refines="#st" property="title-type">subtitle</meta>' if X.subtitle else "") + f"<dc:language>{esc(X.lang)}</dc:language>"
            + (f'<dc:creator id="au">{esc(X.author)}</dc:creator><meta refines="#au" property="role" scheme="marc:relators">aut</meta>' if X.author else "") + (f"<dc:description>{esc(about)}</dc:description>" if about else "")
            + (f"<dc:rights>{esc(rights)}</dc:rights>" if "rights" in X.pages else "") + f"<dc:date>{now.date().isoformat()}</dc:date><meta property=\"dcterms:modified\">{now.strftime('%Y-%m-%dT%H:%M:%SZ')}</meta>"
            + ('<meta name="cover" content="cover-image"/>' if cover else "") + '<meta property="schema:accessMode">textual</meta>' + ('<meta property="schema:accessMode">visual</meta>' if used else "")
            + ('<meta property="schema:accessModeSufficient">textual</meta><meta property="schema:accessibilityFeature">alternativeText</meta>' if alts else "")
            + "".join(f'<meta property="schema:accessibilityFeature">{f}</meta>' for f in ("tableOfContents", "readingOrder", "structuralNavigation", "displayTransformability")) + '<meta property="schema:accessibilityHazard">none</meta>')
    opf = (XML + f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{esc(X.lang)}" prefix="schema: http://schema.org/"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">{meta}</metadata>'
           f'<manifest>{"".join(man)}</manifest><spine toc="ncx">{"".join(spine)}</spine></package>')
    return [("mimetype", "application/epub+zip"), ("META-INF/container.xml", XML + '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" '
                                                    'media-type="application/oebps-package+xml"/></rootfiles></container>'), ("OEBPS/content.opf", opf), *map(tuple, out)]


def web(X, pics):
    """The whole book in one page, its pictures inside"""
    def inside(p):
        return f"data:{p.type};base64," + b64encode(p.data).decode()

    def one(c):
        s = re.sub(r' epub:type="[^"]*"', "", chapter(X, c, pics, inside))
        return re.sub(r'(id|href|aria-labelledby)="(#?)(t|[nr][0-9]+)"', lambda m: f'{m[1]}="{m[2]}c{c.no}{m[3]}"', s)
    return ('<!DOCTYPE html>\n<html lang="' + esc(X.lang) + '">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>' + esc(X.title) + "</title>\n<style>:root{color-scheme:light dark}" + CSS
            + "body{max-width:34em;margin:0 auto;padding:4em 1.4em 8em;font-family:Literata,Georgia,serif;font-size:1.15em}h1{margin:3em 0 1.6em}</style>\n</head>\n<body>\n<header class=\"tp\"><p class=\"au\">" + esc(X.author)
            + f"</p><h1>{esc(X.title)}</h1>" + (f'<p class="su">{esc(X.subtitle)}</p>' if X.subtitle else "") + "</header>\n"
            + "\n".join((f'<section class="part"><h1>{esc(p.title)}</h1></section>\n' if p.title else "") + "\n".join(one(c) for c in p.chapters) for p in X.parts) + "\n</body>\n</html>\n")


__all__ = ["Picture", "chapter", "files", "isbn", "picture_key", "web", "zipped"]
