"""Word, there: the typescript a publisher asks for, or the text for a proofreader, with a mark (a bookmark) around each scene and the text as it went, kept inside the file
(js/livre-docx.js). The way back, with its corrections: book_back.py."""
import json
import re
from datetime import datetime, timezone

from notes_core import book_press as P
from notes_core.book_epub import picture_key
from notes_core.book_js import size, trim

XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
NB, esc = "\u00a0", P.xml
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
REL, OWN = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/", "urn:orneos:livre"
COURIER = '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/>'
PROP = {"strong": "<w:b/>", "em": "<w:i/>", "i": "<w:i/>", "s": "<w:strike/>", "u": '<w:u w:val="single"/>', "code": COURIER}
ORDER = [COURIER, "<w:b/>", "<w:i/>", "<w:strike/>", '<w:u w:val="single"/>']         # as the format wants them
LANGS = {"fr": "fr-FR", "en": "en-GB", "de": "de-DE", "es": "es-ES", "it": "it-IT", "pt": "pt-PT", "nl": "nl-NL"}


class Para:
    """cls: p | q | sub | li | cell | pre | sep | pic"""
    __slots__ = ("t", "k", "cls", "first", "ol", "lv", "start", "row", "col", "cols", "last", "th")

    def __init__(self, k, cls, first=False, **o):
        self.k, self.cls, self.first, self.t = k, cls, first, P.text(k)
        self.ol = self.start = self.last = self.th = False
        self.lv = self.row = self.col = self.cols = 0
        for a, b in o.items():
            setattr(self, a, b)


def _has_picture(k):
    found = []
    P.each(k, lambda n: found.append(1) if n.t == "img" else None)
    return bool(found)


def paragraphs(nodes):
    """The paragraphs of a scene, as the file has them: what goes out and what is compared at the return are the same"""
    out, first = [], True

    def put(k, cls, **o):
        nonlocal first
        if trim(P.text(k)) or _has_picture(k):
            out.append(Para(k, cls, first, **o))
            first = False

    def walk(l, q, lv):
        nonlocal first
        for n in l:
            if isinstance(n, str):
                if trim(n):
                    put([n], q or "p")
            elif n.t == "hr":
                out.append(Para([], "sep", t="* * *"))
                first = True
            elif n.t == "p":
                put(n.k, q or "p")
            elif re.match(r"h[0-9]\Z|summary\Z", n.t):
                put(n.k, "sub")
                first = True
            elif n.t == "pre":
                for s in P.text(n.k).split("\n"):
                    put([s], "pre")
                first = True
            elif n.t in ("ul", "ol"):
                for i, li in enumerate(n.k):
                    lists = [x for x in li.k if not isinstance(x, str) and x.t in ("ul", "ol")]
                    own = [x for x in li.k if isinstance(x, str) or x not in lists]
                    if "done" in li.a:
                        own = ["☑ " if li.a["done"] else "☐ "] + own
                    put(own, "li", ol=n.t == "ol", lv=lv, start=not i)
                    for x in lists:
                        walk([x], "", lv + 1)
                first = True
            elif n.t == "table":
                rows = []
                P.each([n], lambda r: rows.append(r) if r.t == "tr" else None)
                for i, r in enumerate(rows):
                    for j, c in enumerate(r.k):
                        out.append(Para(c.k, "cell", row=i, col=j, cols=len(r.k), last=i == len(rows) - 1 and j == len(r.k) - 1, th=c.t == "th"))
                first = True
            elif n.t == "img":
                put([n], "pic")
            elif n.t == "figure":
                walk(n.k, "pic", lv)
            elif n.t == "blockquote":
                walk(n.k, "q", lv)
                first = True
            else:
                walk(n.k, q, lv)
    walk(nodes, "", 0)
    return out


def calls(nodes):
    out = []
    P.each(nodes, lambda n: out.append(n.a["id"]) if n.t == "fn" else None)
    return out


def slant(k):
    """Where the italics are: [[from, to]…] in the text of the paragraph (as JavaScript counts: an emoji is two)"""
    out, at = [], 0

    def walk(l, on):
        nonlocal at
        for n in l:
            if isinstance(n, str):
                z = size(n)
                if on and n:
                    if out and out[-1][1] == at:
                        out[-1][1] = at + z
                    else:
                        out.append([at, at + z])
                at += z
            elif n.t == "br":
                at += 1
            elif n.t != "fn":
                walk(n.k, on != (n.t in ("em", "i")))
    walk(k, False)
    return out


def base(X):
    """What is compared at the return: {v, scenes: [{key, paras: [{t, i}], notes: [text]}], chapters: [{key, title}]}"""
    return {"v": 1, "scenes": [{"key": s.key, "paras": [{"t": p.t, "i": slant(p.k)} for p in paragraphs(s.nodes) if p.cls != "sep" and trim(p.t)], "notes": [trim(P.text(s.notes.get(i, []))) for i in calls(s.nodes)]}
                               for c in X.chapters for s in c.scenes], "chapters": [{"key": c.key, "title": c.title} for c in X.chapters]}


def _run(s, p=""):
    return "".join(("<w:r><w:br/></w:r>" if i else "") + (f'<w:r>{f"<w:rPr>{p}</w:rPr>" if p else ""}<w:t xml:space="preserve">{esc(x)}</w:t></w:r>' if x else "") for i, x in enumerate(s.split("\n")))


def _para(style, s, more=""):
    return "<w:p>" + ("<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + more + "</w:pPr>" if style or more else "") + s + "</w:p>"


def _strip(nodes):
    return [x if isinstance(x, str) else P.Node("span", {}, _strip(x.k)) if x.t == "a" else P.Node(x.t, x.a, _strip(x.k)) for x in nodes]


def files(X, pics, kind="ms", contact="", count="", id_="", kept=None, plain=False, now=None):
    """kind: ms (a publisher) or word (a proofreader); id_ and kept: in the file, for the return → [(name, text or bytes)]"""
    ms, deep, body, foot, rels, media = kind != "word", any(p.title for p in X.parts), [], [], [], []
    marks, nums = 0, 1

    def inl(k, p, s):
        out = []
        for n in k:
            if isinstance(n, str):
                out.append(_run(n, "".join(x for x in ORDER if x in p)))
            elif n.t == "br":
                out.append("<w:r><w:br/></w:r>")
            elif n.t == "fn":
                foot.append(s.notes.get(n.a["id"], []) if s else [])
                out.append(f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteReference w:id="{len(foot)}"/></w:r>')
            elif n.t == "img":
                out.append(picture(n, s))
            elif n.t == "a" and re.match("(https?|mailto):", n.a.get("href") or "", re.I):
                at = len(rels)
                rels.append(f'<Relationship Id="h{at}" Type="{REL}hyperlink" Target="{esc(n.a["href"])}" TargetMode="External"/>')
                out.append(f'<w:hyperlink r:id="h{at}">{inl(n.k, p, s)}</w:hyperlink>')
            else:
                out.append(inl(n.k, [*p, PROP[n.t]] if n.t in PROP else p, s))
        return "".join(out)

    def picture(n, s):
        nonlocal marks
        i = pics.get(picture_key(s.note, n.a.get("src") or "")) if s else None
        if not i:
            return ""
        k = min(1, 560 / i.w, 700 / i.h)
        cx, cy = int(i.w * k * 9525 + .5), int(i.h * k * 9525 + .5)
        if i not in media:
            media.append(i)
        marks += 1
        no = marks + 9000
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{no}" name="image{no}" descr="{esc(n.a.get("alt") or "")}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{no}" name="image{no}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="m{media.index(i)}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def mark(name, s):
        nonlocal marks
        marks += 1
        return f'<w:bookmarkStart w:id="{marks}" w:name="{name}"/>{s}<w:bookmarkEnd w:id="{marks}"/>'

    def scene(s):
        nonlocal marks, nums
        ps = paragraphs(s.nodes)
        marks += 1
        id__, live, out = marks, [i for i, p in enumerate(ps) if p.cls != "sep"], []
        for i, p in enumerate(ps):
            x = ((f'<w:bookmarkStart w:id="{id__}" w:name="scene_{s.key}"/>' if live and i == live[0] else "") + inl([P.Node("em", {}, p.k)] if p.cls == "pic" and not _has_picture(p.k) else p.k, [PROP["strong"]] if p.th else [], s)
                 + (f'<w:bookmarkEnd w:id="{id__}"/>' if live and i == live[-1] else ""))
            if p.cls == "sep":
                out.append(_para("SceneBreak", _run("* * *")))
            elif p.cls == "cell":
                if not p.row and not p.col:
                    out.append('<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>' + "".join(f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="auto"/>' for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
                               + "</w:tblBorders></w:tblPr><w:tblGrid>" + f'<w:gridCol w:w="{9000 // p.cols}"/>' * p.cols + "</w:tblGrid>")
                if not p.col:
                    out.append("<w:tr>")
                out.append(f'<w:tc><w:tcPr><w:tcW w:w="{5000 // p.cols}" w:type="pct"/></w:tcPr>{_para("Cell", x)}</w:tc>')
                if p.col == p.cols - 1:
                    out.append("</w:tr>")
                if p.last:
                    out.append("</w:tbl>" + ("" if i + 1 < len(ps) else _para("Cell", "")))
            elif p.cls == "li":
                if p.ol and p.start and not p.lv:
                    nums += 1
                out.append(_para("List", x, f'<w:numPr><w:ilvl w:val="{min(2, p.lv)}"/><w:numId w:val="{nums if p.ol else 1}"/></w:numPr>'))
            else:
                out.append(_para({"p": "First" if p.first else "", "q": "Quote", "sub": "Subhead", "pre": "Code", "pic": "Picture"}[p.cls], x))
        return "".join(out) if live else ""
    if ms:
        body.append(_para("Contact", _run(contact or X.author)) + (_para("Count", _run(count)) if count else ""))
    body.append(_para("Title", _run(X.title)))
    if X.subtitle:
        body.append(_para("Subtitle", _run(X.subtitle)))
    if X.author:
        body.append(_para("Author", _run(X.author)))
    for p in X.parts:
        if p.title:
            body.append(_para("Heading1", _run(p.title)))
        for c in p.chapters:
            x = P.heading(X, c)
            no = X.w["chapter"] + NB + x[0] if x[0] and X.o["num"] in ("number", "roman") and ms else x[0]
            body.append(_para("Heading2" if deep else "Heading1", (_run(no) + "<w:r><w:br/></w:r>" if no else "")
                              + (mark("chapter_" + c.key, _run(c.title)) if c.title else _run(X.w["chapter"] + NB + x[1] if re.match(r"[0-9]+\Z|[IVXLCDM]+\Z", x[1]) else x[1]))))
            for i, s in enumerate(c.scenes):
                if i:
                    body.append(_para("SceneBreak", _run("#" if ms else "* * *")))
                body.append(scene(s))
    wide = ms and X.o["ms"] == "sheet"
    lead, side = 480 if wide else int(240 * ((P.num(X.o["msl"]) or 1.5) if ms else 1.5) + .5), 2665 if wide else 1417
    last, lang = (trim(X.author).split() or [""])[-1], LANGS.get(X.lang, X.lang)

    def style(id__, name, p="", r="", next_="Normal"):
        return (f'<w:style w:type="paragraph" w:styleId="{id__}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/><w:next w:val="{next_}"/><w:qFormat/>' + (f"<w:pPr>{p}</w:pPr>" if p else "") + (f"<w:rPr>{r}</w:rPr>" if r else "") + "</w:style>")
    flat_, centre, tight = '<w:ind w:firstLine="0"/>', '<w:jc w:val="center"/>', '<w:spacing w:line="276" w:lineRule="auto"/>'
    one, breaks = '<w:spacing w:line="240" w:lineRule="auto"/>', "<w:keepNext/><w:pageBreakBefore/>"
    styles = (f'<w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="{lang}"/></w:rPr></w:rPrDefault>'
              f'<w:pPrDefault/></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:line="{lead}" w:lineRule="auto"/><w:ind w:firstLine="709"/></w:pPr></w:style>'
              + style("First", "First paragraph", flat_) + style("Heading1", "heading 1", f'{breaks}<w:spacing w:before="{3600 if deep else 1800}" w:after="900"/>{flat_}{centre}<w:outlineLvl w:val="0"/>', "<w:b/>", "First")
              + style("Heading2", "heading 2", f'{breaks}<w:spacing w:before="1800" w:after="900"/>{flat_}{centre}<w:outlineLvl w:val="1"/>', "<w:b/>", "First")
              + style("Subhead", "heading 3", f'<w:keepNext/><w:spacing w:before="240" w:after="120"/>{flat_}<w:outlineLvl w:val="2"/>', "<w:b/>", "First")
              + style("SceneBreak", "Scene break", f'<w:keepNext/><w:spacing w:before="240" w:after="240"/>{flat_}{centre}', "", "First")
              + style("Title", "Title", f'<w:spacing w:before="4200" w:after="240"/>{flat_}{centre}', '<w:b/><w:sz w:val="36"/>') + style("Subtitle", "Subtitle", f'<w:spacing w:after="240"/>{flat_}{centre}', "<w:i/>")
              + style("Author", "Author", flat_ + centre) + style("Contact", "Contact", tight + flat_) + style("Count", "Count", tight + flat_ + '<w:jc w:val="right"/>') + style("Quote", "Quote", '<w:ind w:left="709" w:right="709" w:firstLine="0"/>')
              + style("List", "List Paragraph", '<w:ind w:left="709" w:hanging="354"/>') + style("Cell", "Cell", tight + flat_) + style("Code", "Code", flat_, COURIER + '<w:sz w:val="20"/>') + style("Picture", "Picture", flat_ + centre)
              + style("Header", "header", one + flat_ + '<w:jc w:val="right"/>', '<w:sz w:val="22"/>') + style("FootnoteText", "footnote text", one + flat_, '<w:sz w:val="20"/>')
              + '<w:style w:type="character" w:styleId="FootnoteReference"><w:name w:val="footnote reference"/><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style></w:styles>')

    def levels(f):
        return "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{f}"/><w:lvlText w:val="{"•" if f == "bullet" else f"%{i + 1}."}"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{709 + i * 425}" w:hanging="354"/></w:pPr></w:lvl>' for i in range(3))
    numbering = (f'<w:numbering {NS}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{levels("bullet")}</w:abstractNum><w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>{levels("decimal")}</w:abstractNum>'
                 '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(f'<w:num w:numId="{i}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>' for i in range(2, nums + 1)))
    many = len(rels)
    notes = (f'<w:footnotes {NS}><w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote><w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
             + "".join(f'<w:footnote w:id="{i + 1}">' + _para("FootnoteText", '<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>' + _run(" ") + inl(_strip(n), [], None)) + "</w:footnote>" for i, n in enumerate(list(foot))))
    del rels[many:]
    header = _para("Header", _run(" / ".join(x for x in (last, X.title) if x) + " / ") + '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>2</w:t></w:r>'
                   '<w:r><w:fldChar w:fldCharType="end"/></w:r>')
    sect = (f'<w:sectPr><w:headerReference w:type="default" r:id="rh"/><w:headerReference w:type="first" r:id="rf"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1531" w:right="{side}" w:bottom="1247" w:left="{side}" w:header="680" w:footer="680" w:gutter="0"/><w:titlePg/></w:sectPr>')
    T1, now = "application/vnd.openxmlformats-officedocument.wordprocessingml.", now or datetime.now(timezone.utc)
    keep = json.dumps({"id": id_, **kept}, ensure_ascii=False, separators=(",", ":")) if kept else ""
    parts = (("styles", "styles"), ("numbering", "numbering"), ("footnotes", "footnotes"), ("settings", "settings"), ("header1", "header"), ("header2", "header"))
    package = "http://schemas.openxmlformats.org/package/2006/"
    out = [("[Content_Types].xml", XML + f'<Types xmlns="{package}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
            f'<Default Extension="jpg" ContentType="image/jpeg"/><Default Extension="gif" ContentType="image/gif"/><Override PartName="/word/document.xml" ContentType="{T1}document.main+xml"/>' + "".join(f'<Override PartName="/word/{a}.xml" ContentType="{T1}{b}+xml"/>' for a, b in parts)
            + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
            + ('<Override PartName="/customXml/itemProps1.xml" ContentType="application/vnd.openxmlformats-officedocument.customXmlProperties+xml"/>' if keep else "") + "</Types>"),
           ("_rels/.rels", XML + f'<Relationships xmlns="{package}relationships"><Relationship Id="r1" Type="{REL}officeDocument" Target="word/document.xml"/><Relationship Id="r2" Type="{package}relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            f'<Relationship Id="r3" Type="{REL}custom-properties" Target="docProps/custom.xml"/></Relationships>'),
           ("word/document.xml", XML + f"<w:document {NS}><w:body>{''.join(body)}{sect}</w:body></w:document>"), ("word/styles.xml", XML + styles), ("word/numbering.xml", XML + numbering + "</w:numbering>"), ("word/footnotes.xml", XML + notes + "</w:footnotes>"),
           ("word/settings.xml", XML + f"<w:settings {NS}>" + ("" if ms or plain else "<w:trackRevisions/>") + '<w:defaultTabStop w:val="709"/><w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr><w:compat><w:compatSetting w:name="compatibilityMode" '
            'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>'), ("word/header1.xml", XML + f"<w:hdr {NS}>{header}</w:hdr>"), ("word/header2.xml", XML + f"<w:hdr {NS}>{_para('Header', '')}</w:hdr>"),
           ("word/_rels/document.xml.rels", XML + f'<Relationships xmlns="{package}relationships">' + "".join(f'<Relationship Id="{a}" Type="{REL}{b}" Target="{c}"/>' for a, b, c in (
               ("rs", "styles", "styles.xml"), ("rn", "numbering", "numbering.xml"), ("ro", "footnotes", "footnotes.xml"), ("rt", "settings", "settings.xml"), ("rh", "header", "header1.xml"), ("rf", "header", "header2.xml")))
            + (f'<Relationship Id="rc" Type="{REL}customXml" Target="../customXml/item1.xml"/>' if keep else "") + "".join(f'<Relationship Id="m{i}" Type="{REL}image" Target="{m.name}"/>' for i, m in enumerate(media)) + "".join(rels) + "</Relationships>"),
           ("docProps/core.xml", XML + f'<cp:coreProperties xmlns:cp="{package}metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{esc(X.title)}</dc:title>'
            f'<dc:creator>{esc(X.author)}</dc:creator><dc:language>{lang}</dc:language><dcterms:created xsi:type="dcterms:W3CDTF">{now.strftime("%Y-%m-%dT%H:%M:%SZ")}</dcterms:created></cp:coreProperties>'),
           ("docProps/custom.xml", XML + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            + (f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="2" name="OrneosLivre"><vt:lpwstr>{esc(id_)}</vt:lpwstr></property>' if id_ else "") + "</Properties>")]
    if keep:
        out += [("customXml/item1.xml", XML + f'<livre xmlns="{OWN}">{esc(keep)}</livre>'), ("customXml/itemProps1.xml", XML + '<ds:datastoreItem ds:itemID="{7B1D2C5E-0E0A-4C53-9D0F-1A6E30C0B00C}" xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml"><ds:schemaRefs>'
                f'<ds:schemaRef ds:uri="{OWN}"/></ds:schemaRefs></ds:datastoreItem>'), ("customXml/_rels/item1.xml.rels", XML + f'<Relationships xmlns="{package}relationships"><Relationship Id="r1" Type="{REL}customXmlProps" Target="itemProps1.xml"/></Relationships>')]
    return out + [("word/" + m.name, m.data) for m in media]


def alone(X, title, nodes):
    """One text alone (a synopsis, a letter)"""
    class Note:
        key = ""
    Y = P.Book(**{**X.__dict__, "subtitle": "", "o": {**X.o, "num": "none"}, "parts": [P.Part("", [P.Chapter(1, title, [P.Scene("", Note, nodes, {})], "")])]})
    return files(Y, {}, "word", plain=True)


__all__ = ["alone", "base", "files", "paragraphs"]
