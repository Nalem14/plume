"""The mentions of the message being written, as Slack shows them: « @Johnny Bucaille » in a chip of the accent's
tint (Composer.qml). A QSyntaxHighlighter only changes how the characters look, never the text: the names are
turned into Talk's « @id » at sending (Composer.encode)."""
import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtQuick import QQuickTextDocument


class MentionMarks(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self._pattern = None
        self._format = QTextCharFormat()

    def configure(self, labels, fg, bg):
        labels = sorted({str(x) for x in labels if str(x).strip("@ ")}, key=len, reverse=True)
        self._pattern = re.compile("(?:" + "|".join(re.escape(x) for x in labels) + r")(?![\w-])") if labels else None
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(fg))
        fmt.setBackground(QColor(bg))
        fmt.setFontWeight(QFont.DemiBold)
        self._format = fmt
        self.rehighlight()

    def highlightBlock(self, text):  # noqa: N802 - Qt's name
        if not self._pattern:
            return
        for m in self._pattern.finditer(text):
            if m.start() == 0 or not (text[m.start() - 1].isalnum() or text[m.start() - 1] in "_-@"):
                self.setFormat(m.start(), m.end() - m.start(), self._format)


_marks = {}


def mark(text_document, labels, fg, bg):
    """One highlighter per field (its QQuickTextDocument), told the names to show and the theme's colours."""
    doc = text_document.textDocument() if isinstance(text_document, QQuickTextDocument) else None
    if doc is None:
        return
    marks = _marks.get(id(doc))
    if marks is None or marks.document() is not doc:
        marks = _marks[id(doc)] = MentionMarks(doc)
        doc.destroyed.connect(lambda *_a, key=id(doc): _marks.pop(key, None))
    marks.configure(labels or [], fg, bg)
