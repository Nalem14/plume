"""A note as a PDF, as it looks on screen: its letters, their size, and its ruled paper (lines, squares, Séyès) with the words
sitting on the lines, page after page, as Notes on the web prints it (js/carnet-note.js, css/carnet.css).

Everything is laid out in pixels of 1/96 inch, a page being a whole number of lines; the writer only scales it.
"""
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextFrameFormat, QTextLength, QTextTable)

FAMILIES = {"sans": "Schibsted Grotesk", "serif": "Literata", "mono": "JetBrains Mono"}
A4 = (210 / 25.4 * 96, 297 / 25.4 * 96)
WIDE = 640                                              # the text, as on the web
INK, LINE, HEAD, CODE = "#0F2440", "#D3D9E3", "#EDF0F5", "#EDF0F5"
RULE, RULE_2 = QColor(0, 47, 167, 33), QColor(0, 47, 167, 15)          # rule and rule2 of palette.js, on white
TITLES = {1: 1.94, 2: 1.32, 3: 1.08}


def _blocks(doc):
    b = doc.begin()
    while b.isValid():
        yield b
        b = b.next()


def _table(block):
    return QTextCursor(block).currentTable()


def _code(block):
    f = block.blockFormat()
    return block.isValid() and (f.hasProperty(QTextFormat.Property.BlockCodeFence) or f.hasProperty(QTextFormat.Property.BlockCodeLanguage))


def _own_size(doc, block):
    """Markdown gives a heading a size of its own (« +3 »), which wins over any other: taken off."""
    pieces, it = [], block.begin()
    while not it.atEnd():
        pieces.append((it.fragment().position(), it.fragment().length(), it.fragment().charFormat()))
        it += 1
    for at, length, f in pieces:
        f.clearProperty(QTextFormat.Property.FontSizeAdjustment)
        c = QTextCursor(doc)
        c.setPosition(at)
        c.setPosition(at + length, QTextCursor.MoveMode.KeepAnchor)
        c.setCharFormat(f)


def _dress(doc, step, size, ruled):
    """The letters and the heights: every line of text is `step` high, the title takes whole lines."""
    first = True
    for b in _blocks(doc):
        cursor = QTextCursor(b)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        level, table = b.blockFormat().headingLevel(), _table(b)
        code = _code(b)
        look = QTextCharFormat()
        px = size
        if level:
            px = size * TITLES.get(level, 1)
            look.setFontWeight(QFont.Weight.Bold)
        elif table is not None:
            px = size * .86
        elif code:
            px = size * .82
        look.setProperty(QTextFormat.Property.FontPixelSize, round(px))
        if level:
            _own_size(doc, b)
        cursor.mergeCharFormat(look)
        cursor.mergeBlockCharFormat(look)
        f = QTextBlockFormat()
        title = first and level == 1
        picture = "\ufffc" in b.text()
        if picture:
            f.setLineHeight(0, QTextBlockFormat.LineHeightTypes.SingleHeight.value)
        else:
            high = 2 * step if title else round(step * .75) if table is not None else step
            f.setLineHeight(high, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        listed = b.textList() is not None and b.next().isValid() and b.next().textList() is not None
        f.setTopMargin(0)
        f.setBottomMargin(0 if table is not None or listed or code and _code(b.next())
                          else step if title or not level and ruled else 0 if level and ruled else step / 2)
        if level and not ruled and not first:
            f.setTopMargin(step / 2)
        cursor.mergeBlockFormat(f)
        first = False


def _pictures(doc, high):
    """A picture larger than the text is brought to its width, and never taller than a page."""
    for b in _blocks(doc):
        it = b.begin()
        found = []
        while not it.atEnd():
            piece = it.fragment()
            if piece.charFormat().isImageFormat():
                found.append((piece.position(), piece.length(), piece.charFormat().toImageFormat()))
            it += 1
        for at, length, f in found:
            address = QUrl(f.name())
            image = QImage(address.toLocalFile() if address.isLocalFile() else f.name())
            if image.isNull():
                continue
            ratio = min(1, WIDE / image.width(), high / image.height())
            f.setWidth(image.width() * ratio)
            f.setHeight(image.height() * ratio)
            c = QTextCursor(doc)
            c.setPosition(at)
            c.setPosition(at + length, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(f)


def _tables(doc, above):
    out = []
    for frame in doc.rootFrame().childFrames():
        if isinstance(frame, QTextTable):
            f = frame.format()
            f.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
            f.setBorder(1)
            f.setBorderCollapse(True)
            f.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
            f.setBorderBrush(QColor(LINE))
            f.setCellPadding(7)
            f.setCellSpacing(0)
            f.setTopMargin(above)
            f.setBottomMargin(0)
            f.setHeaderRowCount(1)
            frame.setFormat(f)
            for column in range(frame.columns()):
                cell = frame.cellAt(0, column)
                c = cell.format()
                c.setBackground(QColor(HEAD))
                cell.setFormat(c)
            out.append(frame)
    return out


def _settle(doc, step, page):
    """What is not text (a table, a picture) may end between two lines: the text after it goes down to the next one."""
    def off(block):
        doc.documentLayout().blockBoundingRect(block)               # laid out before it is read
        return (block.layout().position().y() % page) % step

    def lower(block, margin):
        f = block.blockFormat()
        f.setTopMargin(margin)
        QTextCursor(block).setBlockFormat(f)
        doc.setPageSize(QSizeF(WIDE, page + step))                  # laid out again whole: Qt leaves out blocks otherwise
        doc.setPageSize(QSizeF(WIDE, page))

    before = False
    for b in _blocks(doc):
        if _table(b) is not None or "\ufffc" in b.text():
            before = True
            continue
        if before and not b.text():                                 # the empty line Qt leaves around a table
            continue
        if before and .5 < off(b) < step - .5:
            lower(b, step)                                          # Qt keeps the larger of two margins that meet: from a whole line up
            if .5 < off(b) < step - .5:
                lower(b, 2 * step - off(b))
        before = False


def _start(doc, step):
    """Where the paper begins: under the title, on a whole line, else at the top."""
    b = doc.begin()
    if b.blockFormat().headingLevel() != 1:
        return 0
    return round((doc.documentLayout().blockBoundingRect(b).bottom() + b.blockFormat().bottomMargin()) / step) * step


def _rule(painter, kind, step, top, bottom):
    fine = {"seyes": 4, "grid": 2}.get(kind, 1)
    gap, left, wide = step / fine, -6, WIDE + 12
    drop = -5 * step / 28                               # the line passes just under the letters
    n = 1
    while top + n * gap + drop <= bottom:
        y = top + n * gap + drop
        painter.fillRect(QRectF(left, y - 1, wide, 1), RULE if kind != "seyes" or n % fine == 0 else RULE_2)
        n += 1
    if kind != "lines":
        gap = step if kind == "seyes" else gap
        x = gap
        while x < wide:
            painter.fillRect(QRectF(left + x - 1, top, 1, bottom - top), RULE)
            x += gap


def document(content, look):
    """(the document laid out, the height of a line, the height of a page, the paper, its tables)"""
    size, kind = int(look.get("size") or 17), look.get("paper") or "plain"
    step = round(size * 28 / 17)
    page = int((A4[1] - 2 * 50) // step) * step
    font = QFont(FAMILIES.get(look.get("font"), FAMILIES["sans"]))
    font.setPixelSize(size)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    doc = QTextDocument()
    doc.setUseDesignMetrics(True)
    doc.setDocumentMargin(0)
    doc.setDefaultFont(font)
    doc.setIndentWidth(24)
    doc.setMarkdown(content)
    tables = _tables(doc, step if kind != "plain" else step / 2)
    _dress(doc, step, size, kind != "plain")
    _pictures(doc, page - step)
    doc.setPageSize(QSizeF(WIDE, page))
    if kind != "plain":
        _settle(doc, step, page)
    return doc, step, page, kind, tables


def write(path, content, title, look):
    """The PDF at path. content: Markdown whose pictures are files of this computer; look: {paper, font, size} (Desk.look)."""
    doc, step, page, kind, tables = document(content, look)
    writer = QPdfWriter(path)
    writer.setResolution(1200)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
    writer.setTitle(title)
    writer.setCreator("Orneos Notes")
    layout, painter = doc.documentLayout(), QPainter()
    if not painter.begin(writer):
        raise OSError(f"cannot write {path}")
    try:
        painter.scale(1200 / 96, 1200 / 96)
        painter.translate((A4[0] - WIDE) / 2, (A4[1] - page) / 2)
        start = _start(doc, step)
        for n in range(doc.pageCount()):
            if n:
                writer.newPage()
            painter.save()
            if kind != "plain":
                _rule(painter, kind, step, start if n == 0 else 0, page)
            painter.translate(0, -n * page)
            shown = QRectF(-6, n * page, WIDE + 12, page)
            painter.setClipRect(shown)
            for t in tables:                            # a table is on white, not on the lines
                at = layout.frameBoundingRect(t)
                painter.fillRect(QRectF(-6, at.y(), WIDE + 12, at.height() - t.format().topMargin()).intersected(shown), Qt.GlobalColor.white)
            for b in _blocks(doc):
                if _code(b):
                    painter.fillRect(QRectF(0, b.layout().position().y(), WIDE, step * b.layout().lineCount()).intersected(shown), QColor(CODE))
            context = QAbstractTextDocumentLayout.PaintContext()
            context.clip = shown
            context.palette.setColor(QPalette.ColorRole.Text, QColor(INK))
            layout.draw(painter, context)
            painter.restore()
    finally:
        painter.end()
