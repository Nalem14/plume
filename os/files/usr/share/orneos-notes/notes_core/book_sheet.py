"""What the sheet of a book needs of Qt: the look of a scene while one writes (editor.py, set in as in a book, without a title nor blocks a book does
not have), the typography of the keys, and lists whose rows stay in place when one of them changes."""
import difflib

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Property, Qt, Signal, Slot
from PySide6.QtGui import QTextBlockFormat, QTextCursor

from notes_core import book_text as T, comments
from notes_core.editor import BULLET, CHECK, FENCE, HEADING, NUMBER, QUOTE, RULE, SEEN, EditorHelper, Highlighter
from qmlvalue import JsCache
from qtext import units

HEIGHT = 114                      # of a line, in % of the height of its letters (1.68 of their size, as on the web)


class Rows(QAbstractListModel):
    """Rows of plain values, each known by its « key »: what did not change keeps its line on screen (and the keyboard in it)"""
    ROLE = Qt.ItemDataRole.UserRole + 1
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows, self._js = [], JsCache()

    def roleNames(self):
        return {self.ROLE: QByteArray(b"row")}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        return self._js.get(self._rows[index.row()]) if role == self.ROLE and 0 <= index.row() < len(self._rows) else None

    @Property(int, notify=countChanged)
    def count(self):
        return len(self._rows)

    @Slot(int, result="QVariant")
    def at(self, i):
        return self._js.get(self._rows[i]) if 0 <= i < len(self._rows) else None

    @Slot(str, result=int)
    def find(self, key):
        return next((i for i, r in enumerate(self._rows) if r["key"] == key), -1)

    def set(self, rows):
        before = len(self._rows)
        old, new = [r["key"] for r in self._rows], [r["key"] for r in rows]
        if old != new:
            for tag, a, b, c, d in reversed(difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()):
                if tag in ("delete", "replace"):
                    self.beginRemoveRows(QModelIndex(), a, b - 1)
                    del self._rows[a:b]
                    self.endRemoveRows()
                if tag in ("insert", "replace"):
                    self.beginInsertRows(QModelIndex(), a, a + d - c - 1)
                    self._rows[a:a] = rows[c:d]
                    self.endInsertRows()
        self._js.keep_only(self._rows)
        for i, r in enumerate(rows):
            if self._rows[i] != r:
                self._rows[i] = r
                self.dataChanged.emit(self.index(i), self.index(i), [self.ROLE])
        if len(rows) != before:
            self.countChanged.emit()


class PageLight(Highlighter):
    """A scene has no title of its own on the sheet, and its #words are words"""
    def previousBlockState(self):
        state = super().previousBlockState()
        return SEEN if state < 0 else state


class PageHelper(EditorHelper):
    """One per scene on the sheet: attach() it to its TextArea. air: paragraphs apart rather than set in; fresh: seen with other eyes"""
    def __init__(self, theme, parent=None):
        super().__init__(theme, parent)
        self._air = False

    @Slot("QVariant", int)
    def attach(self, text_document, size):
        doc = text_document.textDocument() if hasattr(text_document, "textDocument") else None
        if doc is None:
            return
        self._size = size
        self._quick_doc = text_document
        self._doc = doc
        self._highlighter = PageLight(doc, self._colors(), size)
        doc.contentsChanged.connect(self._scan)
        self._scan()
        self.settle()

    @Slot(result=str)
    def raw(self):
        """The text to the sign: Qt's plain text turns a no-break space into a space, and a line break inside a paragraph into another paragraph"""
        return self._doc.toRawText().replace("\u2029", "\n") if self._doc is not None else ""

    @Slot(bool)
    def setAir(self, on):
        if on != self._air:
            self._air = on
            self._look()

    @Slot(int)
    def setSize(self, size):
        super().setSize(size)
        self._look()

    def _indent(self, lines, under):
        """Set in as in a book: the first line of a paragraph, but after a title, a rule, a list or at the beginning of the scene"""
        block, todo, inside, text_before = self._doc.begin(), [], False, False
        for n, line in enumerate(lines):
            margin, turn, is_text = 0.0, 0.0, False
            fence = FENCE.match(line)
            if fence:
                inside = not inside
            elif not inside:
                m = CHECK.match(line) or BULLET.match(line) or NUMBER.match(line) or QUOTE.match(line)
                if m and not RULE.match(line):
                    margin = self._before(block, line[:m.end()])
                    turn = -margin
                elif not HEADING.match(line) and not RULE.match(line) and line.strip():
                    is_text = True
                    turn = self._size * 1.6 if text_before and not self._air else 0.0
            bottom = self._size * .85 if self._air and is_text else 0.0
            centre = bool(RULE.match(line)) and not inside
            now = block.blockFormat()
            if abs(now.leftMargin() - margin) > .6 or abs(now.textIndent() - turn) > .6 or abs(now.bottomMargin() - bottom) > .6 or int(now.lineHeight()) != HEIGHT \
                    or centre != bool(now.alignment() & Qt.AlignmentFlag.AlignHCenter):
                todo.append((block.position(), margin, turn, bottom, centre))
            text_before = is_text or not line.strip() and text_before and not self._air
            block = block.next()
        if not todo:
            return
        cursor = QTextCursor(self._doc)
        cursor.joinPreviousEditBlock()
        for position, margin, turn, bottom, centre in todo:
            cursor.setPosition(position)
            f = cursor.blockFormat()
            f.setLeftMargin(margin)
            f.setTextIndent(turn)
            f.setBottomMargin(bottom)
            f.setAlignment(Qt.AlignmentFlag.AlignHCenter if centre else Qt.AlignmentFlag.AlignLeft)
            f.setLineHeight(HEIGHT, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            cursor.setBlockFormat(f)
        cursor.endEditBlock()

    # ---- the typography of the keys: a key is changed before it is written ------------------------------------------------------------
    @Slot(int, str, str, str, result="QVariant")
    def typed(self, position, key, lang, style):
        """What this key becomes at this place: {back, text}, or null to write it as it is"""
        if self._doc is None or not key:
            return None
        block = self._doc.findBlock(position)
        line = units(block.text())[:position - block.position()]
        for m in reversed(list(comments.REF.finditer(line))):
            line = line[:m.start()] + line[m.end():]
        pre = "".join(c for c in line if c not in "*_~")
        r = T.typed(pre, key, lang, style)
        return {"back": r[0], "text": r[1]} if r else None


__all__ = ["PageHelper", "Rows"]
