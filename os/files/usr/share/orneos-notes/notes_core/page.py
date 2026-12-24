"""A note taken elsewhere: a web page (.html, its pictures inside) and a Word document (.docx), as Notes on the web makes
them (js/carnet-md.js for the text, js/carnet-share.js for the two files). Everything written by hand is escaped; the Word
document is made from the page.

pictures: {address in the note: (bytes, type, width, height)}, those that could be read; the others leave their description.
Pure Python: the pictures are read by the caller (library.py).
"""
import base64
import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser

from notes_core import markdown, tables

FENCE = re.compile(r"^\s{0,3}(```|~~~)")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*$")
RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
BOX = re.compile(r"^\[([ xX])\]\s+(.*)$")
STARTS = re.compile(r"^\s{0,3}(#{1,6}\s|>|:::|<details>|```|~~~|([-*+]|\d+[.)])\s+)")
LINK = re.compile(r"(!?)\[([^\]]*)\]\((<[^>]+>|[^)\s]+)(?:\s+\"([^\"]*)\")?\)")
BARE = re.compile(r"<(https?://[^>\s]+)>|(https?://[^\s<>()]+[^\s<>().,;:!?'\"»])")
SAFE = re.compile(r"^(https?:|mailto:|tel:|orneos:|/(?!/)|#)", re.I)
UNREADABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")          # what XML does not take
STYLES = [(re.compile(p), r) for p, r in (
    (r"\*\*(?=\S)(.*?\S)\*\*", r"<strong>\1</strong>"), (r"(?<!\w)__(?=\S)(.*?\S)__(?!\w)", r"<u>\1</u>"),
    (r"~~(?=\S)(.*?\S)~~", r"<s>\1</s>"), (r"==(?=\S)(.*?\S)==", r"<mark>\1</mark>"),
    (r"(?<![\w*])\*(?!\s)([^*]*?[^\s*])\*(?![\w*])", r"<em>\1</em>"), (r"(?<![\w_])_(?!\s)([^_]*?[^\s_])_(?![\w_])", r"<em>\1</em>"))]
CSS = ("body{font:17px/28px Georgia,serif;max-width:680px;margin:48px auto;padding:0 20px;color:#0F2440}"
       "h1,h2,h3{font-family:system-ui,sans-serif;line-height:1.25}img{max-width:100%}table{border-collapse:collapse}"
       "td,th{border:1px solid #D3D9E3;padding:8px 10px;text-align:left}.callout{background:#FDF1D6;padding:1px 16px;border-radius:8px}"
       "li.todo{list-style:\"☐ \"}li.done{list-style:\"☑ \"}pre{background:#EDF0F5;padding:14px;overflow:auto}"
       "blockquote{margin:0;padding-left:16px;border-left:3px solid #D3D9E3}@media print{body{margin:0 auto}}")


def _esc(text):
    return html.escape(str(text), quote=True)


class _Page:
    def __init__(self, picture):
        self.picture = picture            # address, description -> what shows it (<img …/> or its description)

    def inline(self, text):
        kept = []

        def hold(piece):
            kept.append(piece)
            return f"\x01{len(kept) - 1}\x02"

        def link(m):
            address = m.group(3).strip("<>")
            if m.group(1):
                return hold(self.picture(address, m.group(2)))
            if address.startswith("mention:"):
                return hold("@" + _esc(m.group(2).lstrip("@")))
            label = self.inline(m.group(2))
            return hold(f'<a href="{_esc(address)}">{label}</a>' if SAFE.match(address) else label)

        def bare(m):
            address = m.group(1) or m.group(2)
            return hold(f'<a href="{_esc(address)}">{_esc(re.sub(r"^https?://(www[.])?", "", address))}</a>')

        text = re.sub(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", lambda m: hold(f"<code>{_esc(m.group(2).strip())}</code>"), text)
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|~=<>])", lambda m: hold(_esc(m.group(1))), text)
        text = re.sub(r"<br\s*/?>", lambda m: hold("<br/>"), text, flags=re.I)
        text = re.sub(r"@(?=\[[^\]]*\]\(mention:)", "", text)
        text = LINK.sub(link, text)
        text = re.sub(r"\[\^([^\]\s]+)\]", lambda m: hold(f"<sup>{_esc(m.group(1))}</sup>"), text)
        text = _esc(BARE.sub(bare, text))
        for pattern, to in STYLES:
            text = pattern.sub(to, text)
        while "\x01" in text:
            text = re.sub(r"\x01(\d+)\x02", lambda m: kept[int(m.group(1))], text)
        return text.replace("\n", "<br/>")

    def items(self, lines, i):
        first = ITEM.match(lines[i])
        base, ordered = len(first.group(1)), first.group(2)[0].isdigit()
        start, out = int(first.group(2)[:-1]) if ordered else 1, []
        while i < len(lines):
            m = ITEM.match(lines[i])
            if not m or len(m.group(1)) < base:
                break
            if len(m.group(1)) > base + 1 and out:
                inner, i = self.items(lines, i)
                out[-1] = out[-1][:-5] + inner + "</li>"
                continue
            if m.group(2)[0].isdigit() != ordered:
                break
            box = BOX.match(m.group(3))
            words = [box.group(2) if box else m.group(3)]
            i += 1
            while i < len(lines) and lines[i].strip() and lines[i][0] in " \t" and not ITEM.match(lines[i]):
                words.append(lines[i].strip())
                i += 1
            kind = ' class="todo"' if box and box.group(1) == " " else ' class="todo done"' if box else ""
            out.append(f"<li{kind}>{self.inline(chr(10).join(words))}</li>")
            if i + 1 < len(lines) and not lines[i].strip() and ITEM.match(lines[i + 1]):
                i += 1
        tag = "ol" if ordered else "ul"
        return f"<{tag}" + (f' start="{start}"' if start > 1 else "") + ">" + "".join(out) + f"</{tag}>", i

    def table(self, lines, i):
        align = ["center" if c.startswith(":") and c.endswith(":") and len(c) > 1 else "right" if c.endswith(":") else ""
                 for c in (lines[i + 1][a:b] for a, b in tables.cells(lines[i + 1]))]

        def row(line, tag):
            found = [self.inline(line[a:b].replace("\\|", "|")) for a, b in tables.cells(line)][:len(align)]
            found += [""] * (len(align) - len(found))
            return "<tr>" + "".join(f"<{tag}" + (f' style="text-align:{to}"' if to else "") + f">{c}</{tag}>" for c, to in zip(found, align)) + "</tr>"
        out = "<table><thead>" + row(lines[i], "th") + "</thead><tbody>"
        i += 2
        while i < len(lines) and tables.LINE.match(lines[i]):
            out += row(lines[i], "td")
            i += 1
        return out + "</tbody></table>", i

    def blocks(self, lines):
        out, i = [], 0
        while i < len(lines):
            line = lines[i]
            if FENCE.match(line):
                mark, code = FENCE.match(line).group(1), []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith(mark):
                    code.append(lines[i])
                    i += 1
                i += 1
                out.append(f"<pre><code>{_esc(chr(10).join(code))}</code></pre>")
                continue
            if not line.strip():
                i += 1
                continue
            m = HEADING.match(line)
            if m:
                out.append(f"<h{len(m.group(1))}>{self.inline(m.group(2))}</h{len(m.group(1))}>")
                i += 1
                continue
            if RULE.match(line):
                out.append("<hr/>")
                i += 1
                continue
            m = re.match(r"^\s*:::\s*(\w+)", line)
            if m:
                i, inside = self.until(lines, i + 1, re.compile(r"^\s*:::\s*$"))
                out.append(f'<div class="callout">{self.blocks(inside)}</div>')
                continue
            if re.match(r"^\s*<details>", line, re.I):
                i, inside = self.until(lines, i + 1, re.compile(r"</details>", re.I))
                title = next((s for s in inside if "<summary>" in s.lower()), "")
                rest = [s for s in inside if s is not title and not re.match(r"^\s*</summary>\s*$", s, re.I)]
                said = re.sub(r"</?summary>", "", title, flags=re.I).strip()
                out.append(f"<details><summary>{self.inline(said)}</summary>{self.blocks(rest)}</details>")
                continue
            if re.match(r"^\s{0,3}>", line):
                quoted = []
                while i < len(lines) and re.match(r"^\s{0,3}>", lines[i]):
                    quoted.append(re.sub(r"^\s{0,3}>\s?", "", lines[i]))
                    i += 1
                out.append(f"<blockquote>{self.blocks(quoted)}</blockquote>")
                continue
            if tables.LINE.match(line) and i + 1 < len(lines) and tables.is_rule(lines[i + 1]):
                found, i = self.table(lines, i)
                out.append(found)
                continue
            if ITEM.match(line):
                found, i = self.items(lines, i)
                out.append(found)
                continue
            words = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not STARTS.match(lines[i]):
                words.append(lines[i].strip().rstrip("\\"))
                i += 1
            out.append(f"<p>{self.inline(chr(10).join(words))}</p>")
        return "\n".join(out)

    @staticmethod
    def until(lines, i, end):
        inside = []
        while i < len(lines) and not end.search(lines[i]):
            inside.append(lines[i])
            i += 1
        return i + 1, inside


def _text(content):
    """The lines under the title: without the comments of the margin nor the front matter."""
    text = UNREADABLE.sub("", markdown.read(content))
    lines = text.split("\n")
    first = next((i for i, line in enumerate(lines) if markdown.plain(line)), len(lines))
    return lines[first + 1:]


def body(content, picture):
    return _Page(picture).blocks(_text(content))


def page(content, title, lang, pictures):
    """The note as one file a browser opens, its pictures inside."""
    def picture(address, about):
        found = pictures.get(address)
        if found is None and address.startswith(("https://", "http://")):
            return f'<img alt="{_esc(about)}" src="{_esc(address)}"/>'
        if found is None:
            return f"[{_esc(about or 'image')}]"
        return f'<img alt="{_esc(about)}" src="data:{found[1]};base64,{base64.b64encode(found[0]).decode()}"/>'
    name = _esc(UNREADABLE.sub("", title))
    return (f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{name}</title>\n<style>{CSS}</style></head><body>\n<h1>{name}</h1>\n{body(content, picture)}\n</body></html>\n")


# ---- Word -------------------------------------------------------------------------------------------------------
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "div", "table", "hr", "details", "summary"}
RUNS = {"strong": "<w:b/>", "em": "<w:i/>", "s": "<w:strike/>", "u": '<w:u w:val="single"/>', "mark": '<w:highlight w:val="yellow"/>',
        "code": '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>', "sup": '<w:vertAlign w:val="superscript"/>'}
# what Word takes in the order its format asks for
ORDER = ("<w:rFonts", "<w:b/", "<w:i/", "<w:strike", "<w:color", "<w:sz", "<w:highlight", "<w:u ", "<w:vertAlign")
WIDE = 600                                # a picture is never wider than the page (pixels)


class _Tree(HTMLParser):
    """The page as a tree, marks that cross (« **a *b** c* ») closed where their outer one ends."""
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = ET.Element("div")
        self.open = [self.root]
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        el = ET.SubElement(self.open[-1], tag, {k: v or "" for k, v in attrs})
        if tag not in ("br", "img", "hr"):
            self.open.append(el)

    def handle_endtag(self, tag):
        at = next((i for i in range(len(self.open) - 1, 0, -1) if self.open[i].tag == tag), 0)
        if at:
            del self.open[at:]

    def handle_data(self, data):
        here = self.open[-1]
        if len(here):
            here[-1].tail = (here[-1].tail or "") + data
        else:
            here.text = (here.text or "") + data


class _Word:
    def __init__(self, pictures):
        self.pictures, self.rels, self.media, self.lists, self.out = pictures, [], [], 0, []

    def rel(self, kind, target, outside=False):
        self.rels.append(f'<Relationship Id="r{len(self.rels) + 10}" Type="{R}/{kind}" Target="{_esc(target)}"'
                         + (' TargetMode="External"' if outside else "") + "/>")
        return f"r{len(self.rels) + 9}"

    @staticmethod
    def run(text, style=()):
        if not text:
            return ""
        found = "".join(sorted(set(style), key=lambda s: next((i for i, o in enumerate(ORDER) if s.startswith(o)), 99)))
        lines = "<w:br/>".join(f'<w:t xml:space="preserve">{_esc(part)}</w:t>' for part in text.split("\n"))
        return "<w:r>" + (f"<w:rPr>{found}</w:rPr>" if found else "") + lines + "</w:r>"

    def image(self, el):
        found, about = self.pictures.get(el.get("src")), el.get("alt") or "image"
        if found is None or not found[2]:
            return self.run(f"[{about}]")
        data, kind, width, height = found
        name = f"media/i{len(self.media) + 1}." + ("png" if kind == "image/png" else "jpeg")
        self.media.append(("word/" + name, data))
        shown = min(width, WIDE)
        cx, cy, n = round(shown * 9525), round(height * shown / width * 9525), len(self.media)
        return (f'<w:r><w:drawing><wp:inline><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="{_esc(about)}"/>'
                f'<a:graphic xmlns:a="{DRAWING}/main"><a:graphicData uri="{DRAWING}/picture"><pic:pic xmlns:pic="{DRAWING}/picture">'
                f'<pic:nvPicPr><pic:cNvPr id="{n}" name="image"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{self.rel("image", name)}"/>'
                f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def words(self, el, style=()):
        """The runs of a paragraph: its own words, not those of the blocks inside it."""
        out = [self.run(el.text, style)]
        for c in el:
            if c.tag == "img":
                out.append(self.image(c))
            elif c.tag == "br":
                out.append("<w:r><w:br/></w:r>")
            elif c.tag == "a":
                inside = self.words(c, (*style, '<w:color w:val="002FA7"/>', RUNS["u"]))
                out.append(f'<w:hyperlink r:id="{self.rel("hyperlink", c.get("href"), True)}">{inside}</w:hyperlink>')
            elif c.tag not in BLOCKS:
                out.append(self.words(c, (*style, RUNS[c.tag]) if c.tag in RUNS else style))
            out.append(self.run((c.tail or "") if c.tag not in BLOCKS else (c.tail or "").strip("\n"), style))
        return "".join(out)

    def para(self, words, style=""):
        self.out.append("<w:p>" + (f"<w:pPr>{style}</w:pPr>" if style else "") + words + "</w:p>")

    def walk(self, el, about="", level=-1):
        """about: the look of the paragraphs here (a quote, a callout); level: how deep in a list."""
        for c in el:
            if re.fullmatch(r"h[1-6]", c.tag):
                self.para(self.words(c), f'<w:pStyle w:val="Heading{min(3, int(c.tag[1]))}"/>')
            elif c.tag in ("p", "summary"):
                self.para(self.words(c, (RUNS["strong"],) if c.tag == "summary" else ()), about)
            elif c.tag in ("ul", "ol"):
                num = 1
                if c.tag == "ol":
                    self.lists += 1
                    num = self.lists + 1
                for li in c:
                    todo = "todo" in (li.get("class") or "")
                    depth = min(level + 1, 5)
                    style = (f'<w:ind w:left="{360 * (depth + 1)}" w:hanging="360"/>' if todo
                             else f'<w:numPr><w:ilvl w:val="{depth}"/><w:numId w:val="{num}"/></w:numPr>')
                    self.para((self.run("☑ " if "done" in li.get("class") else "☐ ") if todo else "") + self.words(li), style)
                    self.walk(li, about, depth)
            elif c.tag == "blockquote":
                self.walk(c, '<w:ind w:left="500"/>', level)
            elif c.tag == "pre":
                self.para(self.run("".join(c.itertext()), (RUNS["code"], '<w:sz w:val="20"/>')), '<w:shd w:val="clear" w:color="auto" w:fill="EDF0F5"/>')
            elif c.tag == "hr":
                self.para("", '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="D3D9E3"/></w:pBdr>')
            elif c.tag == "table":
                self.table(c)
            elif c.tag == "div":
                self.walk(c, '<w:shd w:val="clear" w:color="auto" w:fill="FDF1D6"/>', level)
            elif c.tag == "details":
                self.walk(c, about, level)

    def table(self, el):
        rows = list(el.iter("tr"))
        wide = len(rows[0]) if rows else 0
        borders = "".join(f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="D3D9E3"/>' for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
        self.out.append(f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{borders}</w:tblBorders></w:tblPr><w:tblGrid>'
                        + f'<w:gridCol w:w="{9300 // max(1, wide)}"/>' * wide + "</w:tblGrid>")
        for tr in rows:
            self.out.append("<w:tr>")
            for cell in tr:
                to = re.search(r"text-align:(\w+)", cell.get("style") or "")
                look = f'<w:pPr><w:jc w:val="{to.group(1)}"/></w:pPr>' if to else ""
                self.out.append(f'<w:tc><w:p>{look}{self.words(cell, (RUNS["strong"],) if cell.tag == "th" else ())}</w:p></w:tc>')
            self.out.append("</w:tr>")
        self.out.append("</w:tbl>")
        self.para("")


def _numbering(lists):
    def look(number, kind):
        levels = "".join(f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="{kind}"/><w:lvlText w:val="{"•" if kind == "bullet" else f"%{n + 1}."}"/>'
                         f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{420 * (n + 1)}" w:hanging="360"/></w:pPr></w:lvl>' for n in range(6))
        return f'<w:abstractNum w:abstractNumId="{number}"><w:multiLevelType w:val="hybridMultilevel"/>{levels}</w:abstractNum>'
    used = "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="{0 if n == 1 else 1}"/>'
                   + ('<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>' if n > 1 else "") + "</w:num>" for n in range(1, lists + 2))
    return f'{XML}<w:numbering xmlns:w="{W}">{look(0, "bullet")}{look(1, "decimal")}{used}</w:numbering>'


def _styles():
    def style(name, called, size):
        return (f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{called}"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/></w:pPr>'
                f'<w:rPr><w:b/><w:color w:val="0F2440"/><w:sz w:val="{size}"/></w:rPr></w:style>')
    return (f'{XML}<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="23"/></w:rPr>'
            '</w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
            + style("Title", "Title", 46) + style("Heading1", "heading 1", 38) + style("Heading2", "heading 2", 30) + style("Heading3", "heading 3", 25) + "</w:styles>")


def word(content, title, pictures):
    """The note as a Word document (its bytes). pictures: in PNG or JPEG, the only ones every Word reads."""
    made = _Word(pictures)
    tree = _Tree(body(content, lambda address, about: f'<img src="{_esc(address)}" alt="{_esc(about)}"/>')).root
    made.para(made.run(UNREADABLE.sub("", title)), '<w:pStyle w:val="Title"/>')
    made.walk(tree)
    document = (f'{XML}<w:document xmlns:w="{W}" xmlns:r="{R}" xmlns:wp="{DRAWING}/wordprocessingDrawing"><w:body>{"".join(made.out)}'
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/>'
                "</w:sectPr></w:body></w:document>")
    main = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    parts = [("[Content_Types].xml", f'{XML}<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
              + "".join(f'<Override PartName="/word/{n}.xml" ContentType="{main}.{k}+xml"/>' for n, k in (("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"))) + "</Types>"),
             ("_rels/.rels", f'{XML}<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="r1" Type="{R}/officeDocument" Target="word/document.xml"/></Relationships>'),
             ("word/document.xml", document), ("word/styles.xml", _styles()), ("word/numbering.xml", _numbering(made.lists)),
             ("word/_rels/document.xml.rels", f'{XML}<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="r1" Type="{R}/styles" Target="styles.xml"/>'
              f'<Relationship Id="r2" Type="{R}/numbering" Target="numbering.xml"/>{"".join(made.rels)}</Relationships>')]
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts + made.media:
            z.writestr(name, data)
    return packed.getvalue()
