"""The note's text as one reads it, while it stays plain Markdown underneath (what the cloud and every other
Notes app keep): the first line as a title, headings in size, bold, italics, struck and code in their style,
the marks themselves faded, links and #tags in Klein. Checklist and bullet marks are hidden: the window
draws a round box or a dot over them (marks), like macOS. A link to a mail, a note or a task (links.py) is a
chip: its title on a tint, the window's icon of the thing in the room its « [ » keeps. A table is drawn by the window
(NoteTable.qml) over its lines, whose text is hidden and which take the height of its rows (tables, fitTable). Bold or
code that goes on over several lines, and the text of a list item under itself, are read from the whole note (_scan).

A QSyntaxHighlighter on the TextArea's document: it only changes how characters look, never the text, so
undo, copy and what is saved are exactly what was typed.
"""
import re
import unicodedata

import links
from notes_core import follow, tables as md_tables
from notes_core.comments import front
from qtext import units, whole
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtQuick import QQuickTextDocument

HEADING = re.compile(r"^(\s{0,3})(#{1,6})(\s+)(.*)$")
CHECK = re.compile(r"^(\s*)([-*+]\s+\[([ xX])\]\s)")
BULLET = re.compile(r"^(\s*)([-*+]\s)(?!\[[ xX]\])")
NUMBER = re.compile(r"^(\s*)(\d+[.)]\s)")
QUOTE = re.compile(r"^(\s{0,3}>\s?)")
RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
FENCE = re.compile(r"^\s{0,3}(```|~~~)")
TABLE = re.compile(r"^\s*\|")
INLINE = [
    ("code", re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")),
    ("bold", re.compile(r"(\*\*)(?=\S)(.+?)(?<=\S)\1")),
    ("under", re.compile(r"(?<!\w)(__)(?=\S)(.+?)(?<=\S)__(?!\w)")),      # what the cloud's editor writes for underlined
    ("mark", re.compile(r"(==)(?=[^\s=])(.+?)(?<=[^\s=])==")),
    ("italic", re.compile(r"(?<![\w*])(\*)(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])|(?<![\w_])(_)(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])")),
    ("strike", re.compile(r"(~~)(?=\S)(.+?)(?<=\S)~~")),
]
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]*)(?:\s+\"[^\"]*\")?\)")
URL = re.compile(r"(?<![(\[])\bhttps?://[^\s<>()]+[^\s<>().,;:!?'\"]")
COMMENT = re.compile(r"\[\^comment-[\w-]+\]")      # where a comment of the margin holds on: never shown
TAG = re.compile(r"(?:(?<=\s)|^)#[^\W\d_][\w\-/]{0,40}", re.UNICODE)
MATH = re.compile(r"(?<![\\$\w])(\$\$?)(?=[^\s$])([^$]+?)(?<=[^\s$])\1(?![\w$])")
FOOT = re.compile(r"\[\^(?!comment-)[^\]\s]+\]:?")
# the blocks of the cloud's editor: « ::: warn » … « ::: », « <details> » with its <summary>
CALLOUT = re.compile(r"^\s{0,3}:::\s*(\w*)\s*$")
FOLD = re.compile(r"^\s*</?(?:details|summary)>|</summary>\s*$", re.I)
BOXES = {"warn": "saffronTint", "warning": "saffronTint", "error": "dangerTint", "success": "okTint", "question": "prune"}
IN_CODE, SEEN, IN_BOX = 1, 2, 4


def front_lines(text):
    return text[:front(text)].rstrip("\n").count("\n") + 1 if front(text) else 0


def fold_chars(text):
    """Lower case and without accents, one character for one (positions stay those of the text)."""
    return "".join((unicodedata.normalize("NFD", ch)[:1].lower() or ch)[:1] for ch in text)


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document, colors, size):
        super().__init__(document)
        self.colors = colors
        self.size = size
        self.active = -1          # the block with the cursor: its marks show, faded
        self.find = ""            # what « Rechercher dans la note » looks for (folded): every match in saffron
        self.current = -1         # the match the cursor is on (its position in the document)
        # what a line cannot tell alone, by line number (EditorHelper._look): ("row", height) of a table drawn by the
        # window, or ("text", marks open over several lines, spaces to hide in front of a list item's next lines)
        self.known = {}
        self.front = 0            # how many lines the metadata of the file take, before the title

    def hide(self, start, length, base=None):
        """Marks out of the way (« # », « ** », a link's address): on the cursor's line they show, faded;
        elsewhere they take almost no room and no colour. The text stays exactly what was typed."""
        if length <= 0:
            return
        if self.currentBlock().blockNumber() == self.active:
            f = QTextCharFormat(base) if base is not None else QTextCharFormat()
            f.setForeground(QColor(self.colors["faint"]))
            self.setFormat(start, length, f)
            return
        f = QTextCharFormat()
        f.setForeground(QColor(0, 0, 0, 0))
        f.setProperty(QTextFormat.Property.FontPixelSize, 1)
        f.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        f.setFontLetterSpacing(1)              # 1 % of a 1 px glyph: a long address takes no visible room
        self.setFormat(start, length, f)

    def fmt(self, color=None, weight=None, italic=None, size=None, family=None, strike=False, background=None,
            transparent=False, underline=False):
        f = QTextCharFormat()
        if transparent:
            f.setForeground(QColor(0, 0, 0, 0))
        elif color:
            f.setForeground(QColor(self.colors[color]))
        if weight:
            f.setFontWeight(weight)
        if italic:
            f.setFontItalic(True)
        if size:
            f.setProperty(QTextFormat.Property.FontPixelSize, int(size))
        if family:
            f.setFontFamilies([family])
        if strike:
            f.setFontStrikeOut(True)
        if underline:
            f.setFontUnderline(True)
        if background:
            f.setBackground(QColor(self.colors[background]))
        return f

    def highlightBlock(self, text):
        text = units(text)                    # setFormat counts as Qt does
        self._highlight(text)
        if self.find:
            hay, at, start = fold_chars(text), 0, self.currentBlock().position()
            while True:
                at = hay.find(self.find, at)
                if at < 0:
                    break
                current = start + at == self.current
                for i in range(at, at + len(self.find)):
                    f = QTextCharFormat(self.format(i))
                    f.setBackground(QColor(self.colors["saffron" if current else "saffronTint"]))
                    if current:
                        f.setForeground(QColor(self.colors.get("saffronText", "#1C1400")))
                    self.setFormat(i, 1, f)
                at += len(self.find)

    def _highlight(self, text):
        # block state: IN_CODE inside a ``` block, SEEN once a line with words came (the next ones are not the title)
        previous = max(0, self.previousBlockState())
        inside = bool(previous & IN_CODE)
        box = previous & IN_BOX
        seen = bool(previous & SEEN)
        first = not seen and bool(text.strip()) and not RULE.match(text)
        mono = "JetBrains Mono"
        if self.currentBlock().blockNumber() < self.front:
            self.setFormat(0, len(text), self.fmt("faint", family=mono, size=self.size - 3))
            self.setCurrentBlockState(0)      # the title is still to come
            return
        if FENCE.match(text):
            self.setFormat(0, len(text), self.fmt("faint", family=mono, size=self.size - 2))
            self.setCurrentBlockState((0 if inside else IN_CODE) | SEEN | box)
            return
        if inside:
            self.setFormat(0, len(text), self.fmt("body", family=mono, size=self.size - 1, background="codeBg"))
            self.setCurrentBlockState(IN_CODE | SEEN | box)
            return
        m = CALLOUT.match(text)
        if m and (m.group(1) or box):
            self.setFormat(0, len(text), self.fmt("faint", family=mono, size=self.size - 4))
            self.setCurrentBlockState(SEEN | (IN_BOX if m.group(1) else 0))
            return
        self.setCurrentBlockState((SEEN if seen or first else 0) | box)
        folds = list(FOLD.finditer(text))
        if folds:
            self.setFormat(0, len(text), self.fmt("text", weight=QFont.Weight.Bold))
            for m in folds:
                self.hide(m.start(), len(m.group()))
            return
        kind, *about = self.known.get(self.currentBlock().blockNumber(), ("text", (), 0))
        if kind == "row" and TABLE.match(text):
            # hidden, as high as its row: the first character alone gives the height
            self.setFormat(0, len(text), self._nothing())
            if about[0] > 1:
                f = self.fmt(transparent=True)
                f.setProperty(QTextFormat.Property.FontPixelSize, about[0])
                f.setFontFamilies(["Schibsted Grotesk"])
                f.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
                f.setFontLetterSpacing(1)
                self.setFormat(0, 1, f)
            return
        self._cross = about[0] if kind == "text" else ()
        lead = about[1] if kind == "text" else 0
        start = 0
        m = HEADING.match(text)
        if m:
            level = len(m.group(2))
            size = {1: self.size + 10, 2: self.size + 5, 3: self.size + 2}.get(level, self.size)
            if first:
                size = max(size, self.size + 12)
            self.setFormat(0, len(text), self.fmt("text", weight=QFont.Weight.Bold, size=size))
            self.hide(0, m.end(3), self.fmt("faint", weight=QFont.Weight.Normal, size=size))
            start = m.end(3)
        elif first and text.strip():
            self.setFormat(0, len(text), self.fmt("text", weight=QFont.Weight.Bold, size=self.size + 12))
        elif RULE.match(text):
            self.setFormat(0, len(text), self.fmt("faint"))
            return
        elif TABLE.match(text):
            self.setFormat(0, len(text), self.fmt("body", family=mono, size=self.size - 2))
            for i, ch in enumerate(text):
                if ch in "|-:" and (ch == "|" or set(text.strip()) <= set("|-: ")):
                    self.setFormat(i, 1, self.fmt("faint", family=mono, size=self.size - 2))
            return
        else:
            m = CHECK.match(text)
            if m:
                self.setFormat(0, m.end(2), self.fmt(transparent=True))
                start = m.end(2)
                if m.group(3) in "xX":
                    self.setFormat(start, len(text) - start, self.fmt("muted", strike=True))
            else:
                m = BULLET.match(text) or NUMBER.match(text) or QUOTE.match(text)
                if m and BULLET.match(text):
                    # room for the dot the window draws: the mark itself is invisible and a little wider
                    f = self.fmt(transparent=True)
                    f.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
                    f.setFontLetterSpacing(max(4, self.size // 3))
                    self.setFormat(m.end(1), m.end(2) - m.end(1), f)
                    start = m.end(2)
                elif m and NUMBER.match(text):
                    self.setFormat(0, m.end(2), self.fmt("muted"))
                    start = m.end(2)
                elif m:
                    self.setFormat(0, m.end(1), self.fmt("accentLine"))
                    self.setFormat(m.end(1), len(text) - m.end(1), self.fmt("muted", italic=True))
                    start = m.end(1)
                elif lead:
                    self.setFormat(0, lead, self._nothing())
                    start = lead
        self._inline(text, start)

    def _nothing(self):
        f = QTextCharFormat()
        f.setForeground(QColor(0, 0, 0, 0))
        f.setProperty(QTextFormat.Property.FontPixelSize, 1)
        f.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        f.setFontLetterSpacing(1)
        return f

    def _inline(self, text, start):
        taken = [False] * len(text)
        for kind, a, b, opens, closes in self._cross:
            a = max(a, start)
            if b > len(text) or a >= b:
                continue
            base = self.format(a)
            for i in range(a, b):
                f = QTextCharFormat(self.format(i))
                if kind == "bold":
                    f.setFontWeight(QFont.Weight.Bold)
                elif kind == "italic":
                    f.setFontItalic(True)
                elif kind == "strike":
                    f.setFontStrikeOut(True)
                elif kind == "under":
                    f.setFontUnderline(True)
                elif kind == "mark":
                    f.setBackground(QColor(self.colors["saffronTint"]))
                else:
                    f = self.fmt("body", family="JetBrains Mono", background="codeBg")
                    f.setProperty(QTextFormat.Property.FontPixelSize, max(10, self.size - 1))
                self.setFormat(i, 1, f)
            for at, mark in ((a, opens), (b - closes, closes)):
                self.hide(at, mark, base)
                taken[at:at + mark] = [True] * mark
            if kind == "code":
                taken[a:b] = [True] * (b - a)
        for m in COMMENT.finditer(text, start):
            self.setFormat(m.start(), len(m.group()), self._nothing())
            taken[m.start():m.end()] = [True] * len(m.group())
            # the words it is about, underlined in the colour of the margin
            words = re.search(r"(?:\S+\s+){0,2}\S+\s*$", text[start:m.start()])
            for i in range(start + words.start() if words else m.start(), m.start()):
                f = QTextCharFormat(self.format(i))
                f.setFontUnderline(True)
                f.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SingleUnderline)
                f.setUnderlineColor(QColor(self.colors["saffron"]))
                self.setFormat(i, 1, f)
        for m in MATH.finditer(text, start):
            if any(taken[m.start():m.end()]):
                continue
            f = self.fmt("accent", family="JetBrains Mono")
            f.setProperty(QTextFormat.Property.FontPixelSize, max(10, self.size - 1))
            self.setFormat(m.start(), len(m.group()), f)
            taken[m.start():m.end()] = [True] * len(m.group())
        for m in FOOT.finditer(text, start):
            if not any(taken[m.start():m.end()]):
                f = self.fmt("accent", weight=QFont.Weight.DemiBold)
                f.setProperty(QTextFormat.Property.FontPixelSize, max(10, self.size - 4))
                self.setFormat(m.start(), len(m.group()), f)
                taken[m.start():m.end()] = [True] * len(m.group())
        for kind, pattern in INLINE:
            for m in pattern.finditer(text, start):
                if any(taken[m.start():m.end()]):
                    continue
                mark = len(m.group(1) or m.group(3) or "") if kind == "italic" else len(m.group(1))
                inner_start, inner_end = m.start() + mark, m.end() - mark
                current = self.format(inner_start)
                if kind == "code":
                    f = self.fmt("body", family="JetBrains Mono", background="codeBg")
                    f.setProperty(QTextFormat.Property.FontPixelSize, max(10, self.size - 1))
                    self.setFormat(inner_start, inner_end - inner_start, f)
                else:
                    f = QTextCharFormat(current)
                    if kind == "bold":
                        f.setFontWeight(QFont.Weight.Bold)
                    elif kind == "italic":
                        f.setFontItalic(True)
                    elif kind == "under":
                        f.setFontUnderline(True)
                    elif kind == "mark":
                        f.setBackground(QColor(self.colors["saffronTint"]))
                    else:
                        f.setFontStrikeOut(True)
                    self.setFormat(inner_start, inner_end - inner_start, f)
                self.hide(m.start(), mark, current)
                self.hide(inner_end, mark, current)
                for i in range(m.start(), m.end()):
                    taken[i] = True
        for m in LINK.finditer(text, start):
            image, label = m.group(1), m.group(2)
            if image:
                # an image is a chip where it sits (its picture shows under the note): « ! » keeps room for the
                # icon the window draws, the alt text on a tint, the address hidden
                base = self.format(m.start())
                room = QTextCharFormat(base)
                room.setForeground(QColor(0, 0, 0, 0))
                room.setBackground(QColor(self.colors["tint"]))
                room.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
                room.setFontLetterSpacing(round(self.size * 0.95))
                self.setFormat(m.start(), 1, room)
                self.hide(m.start() + 1, 1, base)
                if label:
                    f = QTextCharFormat(base)
                    f.setForeground(QColor(self.colors["tintText"]))
                    f.setBackground(QColor(self.colors["tint"]))
                    self.setFormat(m.start(2), len(label), f)
                self.hide(m.end(2), m.end() - m.end(2), base)
                for i in range(m.start(), m.end()):
                    taken[i] = True
                continue
            if not label:
                continue
            base = self.format(m.start(2))
            if links.is_link(m.group(3)):
                # a chip: « [ » keeps room for the icon (drawn by the window), the title on a tint
                room = QTextCharFormat(base)
                room.setForeground(QColor(0, 0, 0, 0))
                room.setBackground(QColor(self.colors["tint"]))
                room.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
                room.setFontLetterSpacing(round(self.size * 0.95))
                self.setFormat(m.start(), 1, room)
                f = QTextCharFormat(base)
                f.setForeground(QColor(self.colors["tintText"]))
                f.setBackground(QColor(self.colors["tint"]))
                self.setFormat(m.start(2), len(label), f)
                self.hide(m.end(2), m.end() - m.end(2), base)
                for i in range(m.start(), m.end()):
                    taken[i] = True
                continue
            self.hide(m.start(), 1, base)                           # [
            self.hide(m.end(2), m.end() - m.end(2), base)           # ](address)
            f = QTextCharFormat(base)
            f.setForeground(QColor(self.colors["accent"]))
            f.setFontUnderline(True)
            self.setFormat(m.start(2), len(label), f)
            for i in range(m.start(), m.end()):
                taken[i] = True
        for m in URL.finditer(text, start):
            if any(taken[m.start():m.end()]):
                continue
            f = QTextCharFormat(self.format(m.start()))
            f.setForeground(QColor(self.colors["accent"]))
            f.setFontUnderline(True)
            self.setFormat(m.start(), m.end() - m.start(), f)
        for m in TAG.finditer(text, start):
            if any(taken[m.start():m.end()]):
                continue
            f = QTextCharFormat(self.format(m.start()))
            f.setForeground(QColor(self.colors["accent"]))
            f.setFontWeight(QFont.Weight.DemiBold)
            self.setFormat(m.start(), m.end() - m.start(), f)


class EditorHelper(QObject):
    """One per editor: attach() it to the TextArea's textDocument. marks: where the window draws the boxes
    and dots ({pos, kind: "check" | "done" | "bullet", indent})."""
    marksChanged = Signal()
    framesChanged = Signal()
    codesChanged = Signal()
    tablesChanged = Signal()

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self._tables = []
        self._heights = []        # of the rows of each table, as the window drew them
        self._margins = {}        # what is before the text of a list item: how wide it is
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self._look)
        self._theme = theme
        self._highlighter = None
        self._doc = None
        self._marks = []
        self._frames = []
        self._codes = []
        self._size = 16
        self._held = None         # what Ornis was asked about, as two cursors: it stays the same words while one writes elsewhere
        self._gap = 0             # the room under them, where its proposal stands
        self._rule = 0            # a ruled paper: the height of its lines (0: plain), so that the words sit on them
        theme.changed.connect(self._restyle)

    def _colors(self):
        c = dict(self._theme.c)
        c.setdefault("codeBg", c.get("hover", "#E4E8F0"))
        c["codeBg"] = c.get("hover")
        return c

    @Slot(QObject, int)
    def attach(self, text_document, size):
        doc = text_document.textDocument() if isinstance(text_document, QQuickTextDocument) else None
        if doc is None:
            return
        self._size = size
        self._quick_doc = text_document         # kept: the document's wrapper lives as long as this one
        self._doc = doc
        self._highlighter = Highlighter(doc, self._colors(), size)
        doc.contentsChanged.connect(self._scan)
        self._scan()
        self.settle()

    @Slot(int)
    def setCursor(self, position):
        """The cursor moved: the marks of its line show, those of the line it left hide again."""
        if self._highlighter is None or self._doc is None:
            return
        block = self._doc.findBlock(position) if position >= 0 else None
        number = block.blockNumber() if block is not None and block.isValid() else -1
        old = self._highlighter.active
        if number == old:
            return
        self._highlighter.active = number
        for n in (old, number):
            b = self._doc.findBlockByNumber(n)
            if b.isValid():
                self._highlighter.rehighlightBlock(b)

    @Slot(str, int)
    def setFind(self, text, current):
        """Every match of text in saffron, the one at current (a position, or -1) deeper; "" takes them off."""
        if self._highlighter is None:
            return
        text = fold_chars(units(text))
        if text == self._highlighter.find and current == self._highlighter.current:
            return
        self._highlighter.find = text
        self._highlighter.current = current
        self._highlighter.rehighlight()

    @Slot(str, result="QVariantList")
    def matches(self, text):
        """Where text is in the note (accents and case aside): the positions of its matches."""
        if self._doc is None or not text:
            return []
        needle, hay = fold_chars(units(text)), fold_chars(units(self._doc.toPlainText()))
        out, at = [], hay.find(needle)
        while at >= 0 and len(out) < 2000:
            out.append(at)
            at = hay.find(needle, at + len(needle))
        return out

    @Slot(int, int, str)
    def replace(self, start, end, text):
        """text in place of [start, end), as one step: one Ctrl+Z brings the text back, not half of it."""
        self.replaceMany([[start, end]], text)

    @Slot("QVariantList", str)
    def replaceMany(self, ranges, text):
        if self._doc is None:
            return
        ranges = ranges.toVariant() if hasattr(ranges, "toVariant") else ranges
        last = max(0, self._doc.characterCount() - 1)
        cursor = QTextCursor(self._doc)
        cursor.beginEditBlock()
        for start, end in sorted(([int(a), int(b)] for a, b in ranges), reverse=True):
            cursor.setPosition(max(0, min(start, last)))
            cursor.setPosition(max(0, min(end, last)), QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(text)
        cursor.endEditBlock()

    @Slot(result=str)
    def written(self):
        """The text as the file has it: Qt's plain text turns every no-break space (« Vraiment ? ») into a space"""
        return re.sub("[\u2028\u2029\ufdd0\ufdd1]", "\n", self._doc.toRawText()) if self._doc is not None else ""

    # ---- a text that comes from elsewhere while one writes ------------------------------------------------------------
    @Slot(str, "QVariantList", result="QVariantList")
    def take(self, text, places):
        """The document brought to this text by touching only what differs. places (the cursor, the other end of the selection…) → where they are now:
        at the same letter of the same word."""
        places = [int(x) for x in (places.toVariant() if hasattr(places, "toVariant") else places)]
        if self._doc is None:
            return places
        had, now = units(self._doc.toRawText()).replace("\u2029", "\n"), units((text or "").replace("\r\n", "\n").replace("\r", "\n"))
        changes = follow.edits(had, now)
        if changes:
            cursor = QTextCursor(self._doc)
            cursor.beginEditBlock()
            for start, end, new in reversed(changes):
                cursor.setPosition(start)
                cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText(whole(new))
            cursor.endEditBlock()
        return [follow.moved(had, changes, x) for x in places]

    # ---- the words Ornis works on, and the room for what it proposes under them (Proposal.qml) ----------------------------
    @Slot(int, int, int)
    def hold(self, start, end, under):
        """start, end: the words; under: the place its proposal stands under (the end of their table, of their callout…)"""
        self._held = []
        for at, stays in ((start, False), (end, True), (under, True)):
            cursor = QTextCursor(self._doc)
            cursor.setPosition(max(0, min(at, self._doc.characterCount() - 1)))
            cursor.setKeepPositionOnInsert(stays)
            self._held.append(cursor)

    @Slot(result="QVariantList")
    def held(self):
        """[start, end, under] now"""
        return [c.position() for c in self._held] if self._held and self._doc is not None else []

    @Slot(int)
    def setGap(self, height):
        """The room kept under them; 0: put back as it was"""
        if height == self._gap or self._doc is None:
            return
        self._gap = height
        if self._highlighter is not None:
            lines = units(self._doc.toPlainText()).split("\n")
            self._indent(lines, md_tables.follows(lines))
        if not height:
            self._held = None

    @Slot(str, str, int, result=int)
    def moved(self, before, after, at):
        """The same for a field of the page (a cell of a table): where its cursor stands in the new text"""
        before = units(before)
        return follow.moved(before, follow.edits(before, units(after)), at)

    @Slot(int)
    def setSize(self, size):
        if self._highlighter and size != self._size:
            self._size = size
            self._highlighter.size = size
            self._margins = {}
            self._highlighter.rehighlight()
            self._scan()

    @Slot(str)
    def setFamily(self, _family):
        """Other letters: the room before the text of a list item is measured again."""
        self._margins = {}
        self._later.start()

    @Slot(int)
    def setRule(self, rule):
        if rule != self._rule:
            self._rule = rule
            if self._doc is not None:
                self._look()

    def _restyle(self):
        if self._highlighter:
            self._highlighter.colors = self._colors()
            self._highlighter.rehighlight()
            self._scan()

    # ---- what takes the whole note: tables, marks over several lines, the text of a list item under itself ----------
    @Slot()
    def settle(self):
        """A note just opened: drawn right at once, and nothing of it to undo."""
        if self._doc is None:
            return
        self._later.stop()
        self._look()
        self._doc.clearUndoRedoStacks()

    @Slot(int, "QVariantList")
    def fitTable(self, index, heights):
        """The rows of a table as high as the window needs them (its header first, without the rule)."""
        heights = heights.toVariant() if hasattr(heights, "toVariant") else heights
        heights = [int(-(-float(h) // 1)) for h in heights]
        while len(self._heights) <= index:
            self._heights.append([])
        if self._heights[index] != heights:
            self._heights[index] = heights
            self._look()

    def _line_size(self, height):
        """The size of the character that makes a line this high."""
        font = QFont("Schibsted Grotesk")
        font.setPixelSize(200)
        return max(1, int(-(-height * 200 // QFontMetricsF(font).height())))

    def _read_tables(self, lines):
        c = self._colors()
        font, bold = QFont("Schibsted Grotesk"), QFont("Schibsted Grotesk")
        for f in (font, bold):
            f.setPixelSize(max(11, self._size - 1))
        bold.setWeight(QFont.Weight.Bold)
        plain_width, bold_width = QFontMetricsF(font), QFontMetricsF(bold)
        starts, at = [], 0
        for line in lines:
            starts.append(at)
            at += len(line) + 1
        out = []
        for table in md_tables.find(lines):
            rows, cols = [], len(table["align"])
            for n in range(table["first"], table["last"] + 1):
                if n == table["rule"]:
                    continue
                line, row = lines[n], []
                for a, b in md_tables.cells(line):
                    raw = whole(line[a:b])
                    row.append({"from": a, "to": b, "text": md_tables.words(raw), "rich": md_tables.rich(raw, c)})
                cols = max(cols, len(row))
                rows.append({"pos": starts[n], "end": starts[n] + len(line), "cells": row})
            natural, longest = [0.0] * cols, [0.0] * cols
            for i, row in enumerate(rows):
                for k, cell in enumerate(row["cells"]):
                    metrics = bold_width if i == 0 or "<b>" in cell["rich"] else plain_width
                    for part in md_tables.bare(cell["text"]).split("\n"):
                        natural[k] = max(natural[k], metrics.horizontalAdvance(part))
                        for word in part.split():
                            longest[k] = max(longest[k], metrics.horizontalAdvance(word))
            out.append({"pos": starts[table["first"]], "end": starts[table["last"]] + len(lines[table["last"]]), "cols": cols, "rows": rows,
                        "align": table["align"] + ["left"] * (cols - len(table["align"])), "natural": natural, "longest": longest,
                        "first": table["first"], "rule": table["rule"]})
        return out

    def _look(self):
        """Tells the highlighter what it could not see from a line alone, and redraws the lines concerned."""
        if self._doc is None or self._highlighter is None:
            return
        lines = units(self._doc.toPlainText()).split("\n")
        known, under = {}, md_tables.follows(lines)
        for n, marks in md_tables.crossing(lines).items():
            known[n] = ("text", tuple(marks), 0)
        for n in under:
            known[n] = ("text", known.get(n, ("", ()))[1], len(lines[n]) - len(lines[n].lstrip()))
        for i, table in enumerate(self._tables):
            heights = self._heights[i] if i < len(self._heights) else []
            for k in range(len(table["rows"])):
                height = heights[k] if k < len(heights) else self._size * 1.4 + 16
                known[table["first"] + k + (1 if k else 0)] = ("row", self._line_size(height))
            known[table["rule"]] = ("row", 1)
        front, self._highlighter.front = self._highlighter.front, front_lines(self._doc.toPlainText())
        if front != self._highlighter.front:
            for n in range(max(front, self._highlighter.front) + 1):
                if self._doc.findBlockByNumber(n).isValid():
                    self._highlighter.rehighlightBlock(self._doc.findBlockByNumber(n))
        old, self._highlighter.known = self._highlighter.known, known
        if known != old:
            # a line added or removed above moved the numbers: old and new places alike
            moved = len(lines) - getattr(self, "_count", len(lines))
            places = {n for n in set(known) | set(old) if known.get(n) != old.get(n)}
            if moved:
                places |= {n + moved for n in old} | set(known)
            for n in sorted(places):
                block = self._doc.findBlockByNumber(n)
                if block.isValid():
                    self._highlighter.rehighlightBlock(block)
        self._count = len(lines)
        self._indent(lines, under)

    def _indent(self, lines, under):
        """The next lines of a list item start under its text, not under its mark. Kept out of what Ctrl+Z undoes."""
        inside, block, todo = False, self._doc.begin(), []
        margins, under_ = {}, self._held[2].blockNumber() if self._gap and self._held else -1
        for n, line in enumerate(lines):
            margin = 0.0
            if FENCE.match(line):
                inside = not inside
            elif not inside and not (n in self._highlighter.known and self._highlighter.known[n][0] == "row"):
                m = CHECK.match(line) or BULLET.match(line) or NUMBER.match(line) or QUOTE.match(line)
                if m and not RULE.match(line):
                    margin = self._before(block, line[:m.end()])
                elif n in under:
                    margin = margins.get(under[n], 0.0)
            margins[n] = margin
            now = block.blockFormat()
            turn = 0.0 if n in under else -margin
            row = n in self._highlighter.known and self._highlighter.known[n][0] == "row"
            rule = 0 if row or n == 0 else self._rule                # a table has its own heights, the title its room
            gap = self._gap if n == under_ else 0
            if abs(now.leftMargin() - margin) > 0.6 or abs(now.textIndent() - turn) > 0.6 or int(now.lineHeight()) != rule or int(now.bottomMargin()) != gap:
                todo.append((block.position(), margin, turn, rule, gap))
            block = block.next()
        if not todo:
            return
        cursor = QTextCursor(self._doc)
        cursor.joinPreviousEditBlock()
        for position, margin, turn, rule, gap in todo:
            cursor.setPosition(position)
            f = cursor.blockFormat()
            f.setLeftMargin(margin)
            f.setTextIndent(turn)
            f.setBottomMargin(gap)
            f.setLineHeight(rule, (QTextBlockFormat.LineHeightTypes.FixedHeight if rule else QTextBlockFormat.LineHeightTypes.SingleHeight).value)
            cursor.setBlockFormat(f)
        cursor.endEditBlock()

    def _before(self, block, mark):
        """How wide the mark of a list item is, as drawn (« - », its box, « 12. », the spaces before)."""
        if mark not in self._margins:
            self._doc.documentLayout().blockBoundingRect(block)        # laid out
            line = block.layout().lineForTextPosition(0)
            if not line.isValid():
                return 0.0
            at = line.cursorToX(len(mark))
            start = line.cursorToX(0)
            self._margins[mark] = float((at[0] if isinstance(at, tuple) else at) - (start[0] if isinstance(start, tuple) else start))
        return self._margins[mark]

    def _scan(self):
        if self._doc is None:
            return
        try:
            self._doc = self._quick_doc.textDocument()
        except RuntimeError:
            return
        marks, pos, inside, frames, frame, codes = [], 0, False, [], None, []
        lines = units(self._doc.toPlainText()).split("\n")
        tables = self._read_tables(lines)
        drawn = {n for t in tables for n in range(t["first"], t["first"] + len(t["rows"]) + 1)}
        head = front_lines(self._doc.toPlainText())
        for n, line in enumerate(lines):
            if n < head:
                pass                           # the metadata of the file: no boxes there
            elif FENCE.match(line):
                inside = not inside
                if inside:
                    codes.append({"pos": pos, "from": pos + len(line) + 1, "to": -1, "lang": line.strip().lstrip("`~").strip()})
                else:
                    codes[-1]["to"] = max(codes[-1]["from"], pos - 1)
            elif not inside and n not in drawn:
                for link in LINK.finditer(line):
                    if link.group(1) and not re.match(r"^[a-z][a-z0-9+.-]*:", link.group(3), re.I):
                        marks.append({"pos": pos + link.start(), "kind": "image", "indent": 0, "icon": "image",
                                      "url": whole(link.group(3)), "label": whole(link.group(2))})
                    elif not link.group(1) and link.group(2) and links.is_link(link.group(3)):
                        marks.append({"pos": pos + link.start(), "kind": "link", "indent": 0,
                                      "icon": links.ICONS[links.parse(link.group(3))[0]], "url": whole(link.group(3))})
                m = CALLOUT.match(line)
                if m and m.group(1):
                    frame = {"pos": pos, "end": pos + len(line), "tint": BOXES.get(m.group(1), "tint")}
                    frames.append(frame)
                elif frame:
                    frame["end"] = pos + len(line)
                    frame = None if m else frame
                m = CHECK.match(line)
                if m:
                    marks.append({"pos": pos + len(m.group(1)), "kind": "done" if m.group(3) in "xX" else "check",
                                  "indent": len(m.group(1))})
                else:
                    m = BULLET.match(line)
                    if m:
                        marks.append({"pos": pos + len(m.group(1)), "kind": "bullet", "indent": len(m.group(1))})
            pos += len(line) + 1
        codes = [c for c in codes if c["to"] >= 0]
        if codes != self._codes:
            self._codes = codes
            self.codesChanged.emit()
        if frames != self._frames:
            self._frames = frames
            self.framesChanged.emit()
        if marks != self._marks:
            self._marks = marks
            self.marksChanged.emit()
        if tables != self._tables:
            self._tables = tables
            self.tablesChanged.emit()
        self._later.start()

    @Property("QVariantList", notify=marksChanged)
    def marks(self):
        return self._marks

    @Property("QVariantList", notify=framesChanged)
    def frames(self):
        """The callouts (::: info … :::): [{pos, end, tint}], drawn behind the text by the window."""
        return self._frames

    @Property("QVariantList", notify=codesChanged)
    def codes(self):
        """The closed blocks of code: [{pos (of ```), from, to (their text), lang}]."""
        return self._codes

    @Property("QVariantList", notify=tablesChanged)
    def tables(self):
        """[{pos, end, cols, align, natural, longest (widths), rows: [{pos, end, cells: [{from, to (in the line), text, rich}]}]}]"""
        return self._tables

    @Slot(int, result=bool)
    def boldAt(self, position):
        """Is this character drawn in bold (the tests)."""
        block = self._doc.findBlock(position)
        at = position - block.position()
        return any(r.start <= at < r.start + r.length and r.format.fontWeight() >= QFont.Weight.Bold for r in block.layout().formats())
