"""The mentions of the message being written, as Slack shows them: « @Johnny Bucaille » in a chip of the accent's
tint (Composer.qml). A QSyntaxHighlighter only changes how the characters look, never the text: the names are
turned into Talk's « @id » at sending (Composer.encode).

In a group (markdown=True), the Markdown written shows as it will read, as in Slack: **gras** in bold, _italique_
in italics, ~~barré~~ struck, `code` in monospace, the marks themselves faint. The text stays the Markdown sent."""
import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtQuick import QQuickTextDocument

from qtext import units


INLINE_CODE = re.compile(r"`[^`\n]+`")
INLINE = [   # (pattern, width of its mark, style)
    (re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*"), 2, "b"),
    (re.compile(r"(?<![\w_])__(?=\S)(.+?)(?<=\S)__(?![\w_])"), 2, "b"),
    (re.compile(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])"), 1, "i"),
    (re.compile(r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])"), 1, "i"),
    (re.compile(r"~~(?=\S)(.+?)(?<=\S)~~"), 2, "s"),
]
LINE_MARK = re.compile(r"^(?:\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?|>\s?|#{1,6}\s+)")


class MentionMarks(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self._pattern = None
        self._fields = None
        self._format = QTextCharFormat()
        self._markdown = False
        self._faint = QColor("#7A8699")

    def configure(self, labels, fg, bg, markdown=False, faint=""):
        self._markdown = bool(markdown)
        if faint:
            self._faint = QColor(faint)
        fields = (tuple(labels), str(fg), str(bg), bool(markdown), str(faint))
        if fields == self._fields:
            return                       # the same names and colours: nothing to draw again
        self._fields = fields
        labels = sorted({str(x) for x in labels if str(x).strip("@ ")}, key=len, reverse=True)
        self._pattern = re.compile("(?:" + "|".join(re.escape(units(x)) for x in labels) + r")(?![\w-])") if labels else None
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(fg))
        fmt.setBackground(QColor(bg))
        fmt.setFontWeight(QFont.DemiBold)
        self._format = fmt
        self.rehighlight()

    def _add(self, start, length, fmt):
        """`fmt` over what is already there (bold and italic together, a mention in bold)."""
        for i in range(start, start + length):
            merged = QTextCharFormat(self.format(i))
            merged.merge(fmt)
            self.setFormat(i, 1, merged)

    def _marks(self, text):
        faint = QTextCharFormat()
        faint.setForeground(self._faint)
        code_spans = []
        for m in INLINE_CODE.finditer(text):
            code = QTextCharFormat()
            code.setFontFamilies(["JetBrains Mono", "monospace"])
            self._add(m.start(), m.end() - m.start(), code)
            self._add(m.start(), 1, faint)
            self._add(m.end() - 1, 1, faint)
            code_spans.append((m.start(), m.end()))

        def outside(m):
            return not any(a <= m.start() < b for a, b in code_spans)
        for pattern, size, style in INLINE:
            for m in pattern.finditer(text):
                if not outside(m):
                    continue
                fmt = QTextCharFormat()
                if style == "b":
                    fmt.setFontWeight(QFont.Bold)
                elif style == "i":
                    fmt.setFontItalic(True)
                else:
                    fmt.setFontStrikeOut(True)
                self._add(m.start() + size, m.end() - m.start() - 2 * size, fmt)
                self._add(m.start(), size, faint)
                self._add(m.end() - size, size, faint)
        line = LINE_MARK.match(text)
        if line:
            self._add(0, line.end(), faint)
            if line.group(0).lstrip().startswith("#"):
                head = QTextCharFormat()
                head.setFontWeight(QFont.Bold)
                self._add(line.end(), len(text) - line.end(), head)

    def highlightBlock(self, text):  # noqa: N802 - Qt's name
        text = units(text)               # Qt's positions: an emoji is two (everything after it was off by one)
        if self._markdown:
            self._marks(text)
        if not self._pattern:
            return
        for m in self._pattern.finditer(text):
            if m.start() == 0 or not (text[m.start() - 1].isalnum() or text[m.start() - 1] in "_-@"):
                self._add(m.start(), m.end() - m.start(), self._format)


_marks = {}


def mark(text_document, labels, fg, bg, markdown=False, faint=""):
    """One highlighter per field (its QQuickTextDocument), told the names to show and the theme's colours."""
    doc = text_document.textDocument() if isinstance(text_document, QQuickTextDocument) else None
    if doc is None:
        return
    marks = _marks.get(id(doc))
    if marks is None or marks.document() is not doc:
        marks = _marks[id(doc)] = MentionMarks(doc)
        doc.destroyed.connect(lambda *_a, key=id(doc): _marks.pop(key, None))
    marks.configure(labels or [], fg, bg, markdown, faint)
