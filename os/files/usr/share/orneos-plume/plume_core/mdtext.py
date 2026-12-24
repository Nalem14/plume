"""The text of the composer as light Markdown (what Ornis reads and writes), and back: as inbox-review.js › X.text does
in the browser. A line is a paragraph of the editor (an empty one, the space between two), « - » and « 1. » its lists,
** its bold. A link keeps its words, followed by a mark ⟦1⟧; a picture, a table or a quoted passage is a mark alone.

Writing touches only the lines that changed: the others keep everything the Markdown does not say (italics, colours,
pictures, the empty lines one likes). The marks give back their links and pictures, and the italics and colours of a
changed line come back on the same words when they are still there. One step of « Annuler » undoes it all.
"""
import difflib
import re
from copy import copy

from PySide6.QtGui import QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat, QTextListFormat

FROM, TO = "\ue000", "\ue001"           # the edges of a selection, while it is read
NUMBERS = (QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha, QTextListFormat.Style.ListUpperAlpha,
           QTextListFormat.Style.ListLowerRoman, QTextListFormat.Style.ListUpperRoman)
ITEM = re.compile(r"^\s*(?:[-*•]|(\d{1,2})[.)])\s+(.*)$", re.S)
MARK = re.compile("\u2060?⟦(\\d+)⟧")


class Unit:
    """A paragraph, or a table or a quote taken whole: its Markdown, and its first and last blocks"""

    def __init__(self, md, first, last):
        self.md, self.first, self.last = md, first, last


class Reading:
    def __init__(self):
        self.units, self.keep, self.styles = [], [], {}         # styles: {block number: [(words, format)]}

    def mark(self, **what):
        self.keep.append(what)
        return f"⟦{len(self.keep)}⟧"


def _bold(fmt):
    return fmt.fontWeight() >= QFont.Weight.DemiBold


def _runs(parts):
    """[(text, bold)] → its words, the marks of bold against them"""
    joined = []
    for text, bold in parts:
        if joined and joined[-1][1] == bold:
            joined[-1][0] += text
        else:
            joined.append([text, bold])
    out = ""
    for text, bold in joined:
        m = re.match(f"([\\s{FROM}{TO}]*)(.*?)(\\s*)$", text, re.S)
        out += m[1] + "**" + m[2].replace("\n", "**\n**") + "**" + m[3] if bold and m[2] else text
    # an unbreakable space counts between two words (« 10 h », « Photos : »), not one of those which only make a gap
    out = re.sub("(?<=\\S)\xa0(?=\\S)", "\x00", out.replace("****", "")).replace("\xa0", " ").replace("\x00", "\xa0")
    out = re.sub(r" *\n *", "\n", out)
    return re.sub(r" {2,}", " ", out).strip(" ")


def _block_text(reading, block, edges):
    parts, link = [], None

    def close():
        nonlocal link
        if link is not None:
            href, words, fmt = link
            if re.sub(r"^mailto:|/$", "", href) != re.sub(r"/$", "", words.strip()):
                parts.append(("\u2060" + reading.mark(link=fmt, text=words.strip()), False))
            link = None
    styles = []
    pieces = block.begin()
    while not pieces.atEnd():
        f = pieces.fragment()
        pieces += 1
        fmt, text, at = f.charFormat(), f.text(), f.position()
        for edge, sign in edges:                # the last one first: the first keeps its place
            if at < edge < at + len(text) or edge == at and sign == FROM or edge == at + len(text) and sign == TO:
                text = text[:edge - at] + sign + text[edge - at:]
        if fmt.isImageFormat():
            close()
            for ch in text:
                parts.append((reading.mark(image=fmt.toImageFormat()) if ch == "\ufffc" else ch, False))
            continue
        text = text.replace("\u2028", "\n")
        href = fmt.anchorHref()
        if link is not None and href != link[0]:
            close()
        if href:
            link = [href, (link[1] if link else "") + text.replace(FROM, "").replace(TO, ""), QTextCharFormat(fmt)]
        elif text.strip() and (fmt.fontItalic() or fmt.fontUnderline() or fmt.fontStrikeOut()
                               or fmt.hasProperty(QTextFormat.Property.ForegroundBrush) or fmt.hasProperty(QTextFormat.Property.BackgroundBrush)):
            styles.append((text.strip(), QTextCharFormat(fmt)))
        parts.append((text, _bold(fmt)))
    close()
    if styles:
        reading.styles[block.blockNumber()] = styles
    return _runs(parts)


def _whole(block):
    """What is taken as one thing: its table, « quote », or None"""
    table = QTextCursor(block).currentTable()
    if table is not None:
        return ("table", table.objectIndex())
    return ("quote", 0) if block.blockFormat().intProperty(QTextFormat.Property.BlockQuoteLevel) > 0 else None


def read(doc, edges=()):
    """edges: [(position, FROM or TO)], a selection to find in the Markdown"""
    out = Reading()
    edges = sorted(edges, reverse=True)
    block = doc.begin()
    while block.isValid():
        what = _whole(block)
        if what is not None:
            first = block
            while block.next().isValid() and _whole(block.next()) == what:
                block = block.next()
            cursor = QTextCursor(first)
            cursor.setPosition(block.position() + block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            out.units.append(Unit(out.mark(whole=cursor.selection()), first.blockNumber(), block.blockNumber()))
        else:
            text, listed = _block_text(out, block, edges), block.textList()
            if listed is not None:
                text = re.sub(r"\n+", " ", text).strip()
                number = listed.format().style() in NUMBERS
                text = (f"{listed.itemNumber(block) + 1}. " if number else "- ") + text if text else ""
            out.units.append(Unit(text, block.blockNumber(), block.blockNumber()))
        block = block.next()
    return out


def _item(line):
    m = ITEM.match(line)
    return ((m[1] + ". " if m[1] else "- ") + m[2], True) if m else (line, False)


def _lines(units):
    """The lines of OrneosMailCore.canon, each with the units it comes from: [[text, first unit, last unit]] (an empty
    line that no paragraph makes has none: -1). A list follows its line, one empty line after it and between paragraphs."""
    out, empty, item = [], [], False
    for n, unit in enumerate(units):
        for raw in unit.md.replace("\r\n", "\n").split("\n"):
            line = raw.rstrip(" \t")
            if not line.strip():
                empty.append(n)
                continue
            line, listed = _item(line)
            if out and not listed and (empty or item):
                out.append(["", empty[0] if empty else -1, empty[-1] if empty else -1])
            out.append([line, n, n])
            empty, item = [], listed
    return out


def canon(md):
    return "\n".join(x[0] for x in _lines([Unit(md, 0, 0)]))


def markdown(doc):
    return "\n".join(x[0] for x in _lines(read(doc).units))


def selection(doc, start, end):
    """{md, before, passage, after} for what is selected, or {} when there is nothing to change in it"""
    raw = read(doc, [(start, FROM), (end, TO)])
    md = "\n".join(x[0] for x in _lines(raw.units))
    i, j = md.find(FROM), md.find(TO)
    if i < 0 or j < 0:                          # it starts or ends inside a table or a quote: from the nearest words
        return {}
    before, passage, after = md[:i], md[i + 1:j], md[j + 1:]
    # a selection that starts or ends inside bold: the marks stay in pairs on each side
    if before.count("**") % 2:
        before, passage = before + "**", "**" + passage
        if passage.count("**") % 2:
            passage, after = passage + "**", "**" + after
    elif passage.count("**") % 2:
        passage, after = passage + "**", "**" + after
    before, passage, after = (x.replace("****", "") for x in (before, passage, after))
    # the spaces and lines at its edges are not Ornis's to change
    m = re.match(r"(\s*)(.*?)(\s*)$", passage, re.S)
    if not m[2]:
        return {}
    return {"md": markdown(doc), "before": before + m[1], "passage": m[2], "after": m[3] + after}


# ---- writing ----------------------------------------------------------------------------------------------------
def _changes(old, new):
    """[(i1, i2, j1, j2)]: the lines of `old` to replace by those of `new`, never a part of a paragraph"""
    out, steps = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x[0] for x in old], new, autojunk=False).get_opcodes():
        if tag != "equal":
            steps.append((i1, i2, j1, j2))
            continue
        # the space after a list is the list's own: once it is a sentence, that empty line has to be a real one
        steps += [(i1 + k, i1 + k + 1, j1 + k, j1 + k + 1) for k in range(i2 - i1)
                  if old[i1 + k][1] < 0 and j1 + k > 0 and not ITEM.match(new[j1 + k - 1])]
    for i1, i2, j1, j2 in steps:
        while i1 > 0 and i1 < len(old) and old[i1][1] >= 0 and old[i1 - 1][2] == old[i1][1] and j1 > 0:
            i1, j1 = i1 - 1, j1 - 1
        while 0 < i2 < len(old) and old[i2][1] >= 0 and old[i2 - 1][2] == old[i2][1] and j2 < len(new):
            i2, j2 = i2 + 1, j2 + 1
        if out and i1 <= out[-1][1] and j1 <= out[-1][3]:
            out[-1] = (min(out[-1][0], i1), max(out[-1][1], i2), min(out[-1][2], j1), max(out[-1][3], j2))
        else:
            out.append((i1, i2, j1, j2))
    return out


def _put(cursor, text, bold, plain):
    if text:
        fmt = QTextCharFormat(plain)
        if bold:
            fmt.setFontWeight(QFont.Weight.Bold)
        cursor.insertText(text, fmt)


def _fill(cursor, line, reading, plain):
    """One line in the empty paragraph where the cursor is (its list is set by the caller)"""
    whole = re.fullmatch("⟦(\\d+)⟧", line.strip())
    if whole and int(whole[1]) <= len(reading.keep) and "whole" in reading.keep[int(whole[1]) - 1]:
        cursor.insertFragment(reading.keep[int(whole[1]) - 1]["whole"])
        return
    bold = False
    for n, part in enumerate(line.split("**")):
        bold = bold != (n > 0)
        at = 0
        for m in MARK.finditer(part):
            _put(cursor, part[at:m.start()], bold, plain)
            at, k = m.end(), int(m[1]) - 1
            kept = reading.keep[k] if k < len(reading.keep) else {}
            if "image" in kept:
                cursor.insertImage(kept["image"])
            elif "link" in kept:
                # the link goes back on its words, or on the last one when they changed
                here, start = cursor.position(), cursor.block().position()
                said = cursor.block().text()[:here - start]
                words = kept["text"] if kept["text"] and said.endswith(kept["text"]) else (re.search(r"\S+$", said) or [""])[0]
                if words:
                    span = QTextCursor(cursor)
                    span.setPosition(here - len(words))
                    span.setPosition(here, QTextCursor.MoveMode.KeepAnchor)
                    span.mergeCharFormat(kept["link"])
        _put(cursor, part[at:], bold, plain)


def _restyle(doc, first, last, styles, plain):
    """The italics, underlines and colours of what was there, on the same words"""
    for words, fmt in styles:
        block = doc.findBlockByNumber(first)
        while block.isValid() and block.blockNumber() <= last:
            at = block.text().find(words)
            if at >= 0:
                cursor = QTextCursor(block)
                cursor.setPosition(block.position() + at)
                cursor.setPosition(block.position() + at + len(words), QTextCursor.MoveMode.KeepAnchor)
                add = QTextCharFormat()
                for prop, value in fmt.properties().items():
                    if prop not in plain.properties() and prop != QTextFormat.Property.FontWeight:
                        add.setProperty(prop, value)
                cursor.mergeCharFormat(add)
                break
            block = block.next()


def write(doc, md):
    """The text becomes `md`. → (start, end) of what is new, or None"""
    reading = read(doc)
    old, new = _lines(reading.units), [x[0] for x in _lines([Unit(md, 0, 0)])]
    changes = _changes(old, new)
    if not changes:
        return None
    plain = QTextCharFormat()
    cursor = QTextCursor(doc)
    cursor.beginEditBlock()
    spans = []
    try:
        for i1, i2, j1, j2 in reversed(changes):
            taken = [u for x in old[i1:i2] if x[1] >= 0 for u in (x[1], x[2])]
            after = next((x[1] for x in old[i2:] if x[1] >= 0), None)
            lines = new[j1:j2]
            styles = []
            if taken:
                first, last = reading.units[min(taken)].first, reading.units[max(taken)].last
                for number in range(first, last + 1):
                    styles += reading.styles.get(number, [])
            if taken and not lines:
                _drop(doc, cursor, first, last)
                continue
            if not lines:
                continue
            if taken:
                cursor.setPosition(doc.findBlockByNumber(first).position())
                end = doc.findBlockByNumber(last)
                cursor.setPosition(end.position() + end.length() - 1, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            elif after is not None:
                first = reading.units[after].first
                cursor.setPosition(doc.findBlockByNumber(first).position())
                cursor.insertBlock()                    # what follows goes one paragraph down, as it is
                cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock)
            else:
                cursor.movePosition(QTextCursor.MoveOperation.End)
                if doc.characterCount() > 1:
                    cursor.insertBlock()
                first = cursor.blockNumber()
            _fill_lines(cursor, lines, reading, plain)
            _restyle(doc, first, cursor.blockNumber(), styles, plain)
            spans.append((doc.findBlockByNumber(first).position(), cursor.position()))
    finally:
        cursor.endEditBlock()
    return (min(s[0] for s in spans), max(s[1] for s in spans)) if spans else None


def _drop(doc, cursor, first, last):
    """These paragraphs go, and their line with them; the next one keeps its own look and its list"""
    start, end, after = doc.findBlockByNumber(first), doc.findBlockByNumber(last), doc.findBlockByNumber(last + 1)
    if after.isValid():
        look, listed = after.blockFormat(), after.textList()
        cursor.setPosition(start.position())
        cursor.setPosition(after.position(), QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        block = cursor.block()
        if block.textList() is not listed and block.textList() is not None and (listed is None or block.textList() != listed):
            block.textList().remove(block)
        if listed is not None and block.textList() is None:
            listed.add(block)
        cursor.setBlockFormat(look if listed is None else block.blockFormat())
        return
    cursor.setPosition(max(0, start.position() - 1))
    cursor.setPosition(end.position() + end.length() - 1, QTextCursor.MoveMode.KeepAnchor)
    cursor.removeSelectedText()


def _fill_lines(cursor, lines, reading, plain):
    listed, kind = None, ""
    before = cursor.block().previous()
    if before.isValid() and before.textList() is not None and _whole(before) is None:
        listed = before.textList()
        kind = "1" if listed.format().style() in NUMBERS else "-"
    for n, line in enumerate(lines):
        if n:
            cursor.insertBlock(QTextBlockFormat(), plain)
        block = cursor.block()
        if block.textList() is not None:
            block.textList().remove(block)
        cursor.setBlockFormat(QTextBlockFormat())
        cursor.setBlockCharFormat(plain)
        cursor.setCharFormat(plain)
        m = ITEM.match(line) if _item(line)[1] else None
        if m:
            this = "1" if m[1] else "-"
            if listed is not None and kind == this:
                listed.add(cursor.block())
            else:
                fmt = QTextListFormat()
                fmt.setStyle(NUMBERS[0] if m[1] else QTextListFormat.Style.ListDisc)
                fmt.setIndent(1)
                listed, kind = cursor.createList(fmt), this
            line = m[2]
        else:
            listed, kind = None, ""
        _fill(cursor, line, reading, plain)


# ---- where one goes on -------------------------------------------------------------------------------------------
def spot(doc):
    """The end of the text, above the closing (« Bises, Camille ») when there is one"""
    units = [u for u in read(doc).units]
    lines = _lines(units)
    if not lines:
        return 0
    at = len(lines) - 1
    for closing in (at, at - 1):
        if closing > 1 and re.fullmatch(r"[^\n.!?:]{1,40},", lines[closing][0]) and lines[closing - 1][0] == "" \
                and (closing == at or len(lines[at][0]) <= 40):
            at = closing - 2
            break
    block = doc.findBlockByNumber(units[lines[at][2]].last)
    return block.position() + block.length() - 1


def say(doc, position, text):
    """Dictated words at this place, as one would type them: a space where it needs one, a capital where a sentence
    begins. → (the words written, where the caret goes)"""
    cursor = QTextCursor(doc)
    cursor.setPosition(max(0, min(position, doc.characterCount() - 1)))
    block = cursor.block()
    at = cursor.position() - block.position()
    before, after = block.text()[:at], block.text()[at:]
    if not before.strip() or re.search(r"[.!?…]\s*$", before):
        text = text[:1].upper() + text[1:]
    lead = " " if before and not re.search(r"[\s\u2028\xa0]$", before) else ""
    tail = " " if re.match(r"\w", after) else ""
    fmt = copy(cursor.charFormat()) if before and not cursor.charFormat().isAnchor() and not cursor.charFormat().isImageFormat() else QTextCharFormat()
    cursor.beginEditBlock()
    cursor.insertText(lead + text + tail, fmt)
    cursor.endEditBlock()
    return text, cursor.position() - len(tail)
