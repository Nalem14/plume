"""Formatted writing for the composer and the signature editor.

The QML TextArea (RichText) holds a QTextDocument; bold, italic and underline go through its
cursorSelection. What needs the document itself is here: lists, links, clearing the formatting, and
the HTML and plain text that leave with the message.
"""
import base64
import html as htmllib
import re
from html.parser import HTMLParser
import time
import uuid

from PySide6.QtCore import QBuffer, QIODevice, QObject, QUrl, Slot
from PySide6.QtGui import (QColor, QTextBlockFormat, QGuiApplication, QImage, QTextCharFormat, QTextCursor,
                           QTextDocument, QTextFormat, QTextImageFormat, QTextListFormat)
from PySide6.QtQuick import QQuickTextDocument

import system
from plume_core import mdtext, mime

# Pictures pasted in the composer (and those of a reopened draft) wait here as files: the editor shows them,
# and mime.build reads them from here only, as parts of the message. A week is kept, for drafts left open.
PASTED = system.CACHE / "plume-pasted"
SHOWN_WIDTH = 560          # a big screenshot is shown (and sent) at most this wide; the file keeps its pixels
DATA_IMG = re.compile(r"""(?is)(<img\b[^>]*?\bsrc\s*=\s*["'])(data:image/([a-z0-9.+-]+);base64,([^"']+))""")


def _document(handle):
    """The QTextDocument behind a TextArea's textDocument (QQuickTextDocument)."""
    return handle.textDocument()


def _cursor(doc, start, end):
    cursor = QTextCursor(doc)
    cursor.setPosition(max(0, min(start, end)))
    cursor.setPosition(max(start, end), QTextCursor.MoveMode.KeepAnchor)
    return cursor


QUOTE_MARK = 7_340_001     # userState of a quoted paragraph while the HTML is written (Qt writes no <blockquote>)
QUOTE_STYLE = "margin:0 0 0 0;padding:0 0 0 12px;border-left:3px solid #C9D2E3;color:#4A5568"
QUOTE_INDENT = 16          # how far a quoted paragraph stands in the editor


def _quoted(block):
    return block.blockFormat().intProperty(QTextFormat.Property.BlockQuoteLevel) > 0


def html_of(doc):
    """The body of the document as compact mail HTML (Qt's page, head and editor-only styles removed); quoted
    paragraphs come out in a <blockquote> with a bar, as every mail app shows them."""
    marked = []
    block = doc.begin()
    while block.isValid():
        if _quoted(block):
            marked.append((block, block.userState()))
            block.setUserState(QUOTE_MARK)
        block = block.next()
    page = doc.toHtml()
    for block, state in marked:
        block.setUserState(state)
    if not doc.toPlainText().strip() and "<img" not in page:
        return ""
    match = re.search(r"(?is)<body[^>]*>(.*)</body>", page)
    body = match.group(1) if match else page
    if marked:
        mark = f"-qt-user-state:{QUOTE_MARK};"
        para = re.compile(r'(?is)<p\b[^>]*' + re.escape(mark) + r'[^>]*>.*?</p>')

        def group(found):
            items = [re.sub(r"\s*margin-left:\s*\d+px;", "", x) for x in para.findall(found.group(0))]
            return f'<blockquote style="{QUOTE_STYLE}">' + "".join(items) + "</blockquote>"
        body = re.sub(r'(?is)(?:<p\b[^>]*' + re.escape(mark) + r'[^>]*>.*?</p>\s*)+', group, body)
    body = re.sub(r"\s*-qt-[a-z-]+:[^;\"]*;?", "", body)
    body = re.sub(r"\s*(margin-(top|bottom|left|right)|text-indent):\s*0px;", "", body)
    body = re.sub(r'\s*style="\s*"', "", body)
    return body.strip()


def text_of(doc):
    """Plain text twin: list items keep a bullet or their number, quotes their "> ", links their address."""
    lines = []
    block = doc.begin()
    while block.isValid():
        parts = []
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                text = fragment.text()
                href = fragment.charFormat().anchorHref()
                parts.append(f"{text} <{href}>" if href and href not in text and not href.startswith("mailto:") else text)
            iterator += 1
        line = "".join(parts).replace(" ", "\n").replace("￼", "")
        listed = block.textList()
        if listed is not None:
            numbered = listed.format().style() in (QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha)
            line = (f"{listed.itemNumber(block) + 1}. " if numbered else "• ") + line
        level = block.blockFormat().intProperty(QTextFormat.Property.BlockQuoteLevel)
        if level:
            line = "\n".join("> " * level + x for x in line.split("\n"))
        lines.append(line)
        block = block.next()
    return "\n".join(lines).strip("\n")


# ---- pasting ----------------------------------------------------------------------------------------------
KEEP_TAGS = {"b", "strong", "i", "em", "u", "s", "strike", "del", "a", "ul", "ol", "li", "p", "br", "div",
             "blockquote", "table", "thead", "tbody", "tr", "td", "th", "img", "sub", "sup", "pre", "code"}
DROP_WITH_CONTENT = {"script", "style", "head", "title", "meta", "template", "noscript", "svg", "object", "iframe"}
BLOCK_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header", "footer", "main", "aside",
              "figure", "figcaption", "dl", "dt", "dd", "address", "center"}


class _Cleaner(HTMLParser):
    """HTML from a web page, a document or another mail app, kept to what a message needs: bold, italic,
    underline, strikethrough, links, lists, paragraphs, quotes, tables and pasted pictures, without fonts,
    sizes, colours or backgrounds (bold written as a style, the way Google Docs does, stays bold)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip = [], [], 0

    @staticmethod
    def _styled(style):
        style = (style or "").lower().replace(" ", "")
        wrap = []
        if re.search(r"font-weight:(bold|bolder|[6-9]00)", style):
            wrap.append("b")
        if "font-style:italic" in style:
            wrap.append("i")
        if re.search(r"text-decoration[a-z-]*:[^;]*underline", style):
            wrap.append("u")
        if re.search(r"text-decoration[a-z-]*:[^;]*line-through", style):
            wrap.append("s")
        return wrap

    def handle_starttag(self, tag, attrs):
        if self.skip or tag in DROP_WITH_CONTENT:
            if tag not in ("meta", "br", "img"):
                self.skip += 1
            return
        attrs = dict(attrs)
        if tag in ("br",):
            self.out.append("<br>")
            return
        if tag == "img":
            src = (attrs.get("src") or "").strip()
            if src.startswith("data:image/") or src.startswith("file:"):
                self.out.append(f'<img src="{htmllib.escape(src, quote=True)}">')
            return
        styled = self._styled(attrs.get("style"))
        if tag in ("b", "strong") and re.search(r"font-weight:\s*(normal|[1-4]00)", (attrs.get("style") or "").lower()):
            tag = "span"       # Google Docs wraps a whole copy in <b style="font-weight:normal">
        if tag in BLOCK_TAGS:
            opened = ["p"] + (["b"] if tag in ("h1", "h2", "h3", "h4", "h5", "h6") else [])
        elif tag in KEEP_TAGS:
            opened = [tag]
        else:
            opened = []
        opened += [w for w in styled if w not in opened]
        for name in opened:
            if name == "a":
                href = (attrs.get("href") or "").strip()
                if re.match(r"(?i)^(https?|mailto):", href):
                    self.out.append(f'<a href="{htmllib.escape(href, quote=True)}">')
                else:
                    self.out.append("<a>")
            elif name in ("td", "th") and attrs.get("colspan", "").isdigit():
                self.out.append(f'<{name} colspan="{attrs["colspan"]}">')
            else:
                self.out.append(f"<{name}>")
        self.stack.append((tag, opened))

    def handle_startendtag(self, tag, attrs):
        if tag in ("br", "img", "meta"):
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in DROP_WITH_CONTENT and tag not in ("meta",):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag or (tag in ("b", "strong") and self.stack[i][0] == "span" and not self.stack[i][1]):
                for _, opened in reversed(self.stack[i:]):
                    self.out.extend(f"</{name}>" for name in reversed(opened))
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.skip:
            self.out.append(htmllib.escape(data, quote=False))

    def result(self):
        for _, opened in reversed(self.stack):
            self.out.extend(f"</{name}>" for name in reversed(opened))
        return "".join(self.out)


def clean_paste(page):
    """HTML of the clipboard kept to what a message needs (see _Cleaner); only the copied fragment."""
    found = re.search(r"(?s)<!--StartFragment-->(.*)<!--EndFragment-->", page or "")
    cleaner = _Cleaner()
    cleaner.feed(found.group(1) if found else (page or ""))
    cleaner.close()
    return cleaner.result().strip()


class RichText(QObject):
    @Slot(QQuickTextDocument, int, int, str)
    def toggleList(self, handle, start, end, style):
        """Bullets ("bullet") or numbers ("number") on the paragraphs of the selection; again to remove."""
        doc = _document(handle)
        cursor = _cursor(doc, start, end)
        wanted = QTextListFormat.Style.ListDecimal if style == "number" else QTextListFormat.Style.ListDisc
        current = cursor.currentList()
        cursor.beginEditBlock()
        if current is not None and current.format().style() == wanted:
            block = doc.findBlock(min(start, end))
            last = doc.findBlock(max(start, end))
            while block.isValid():
                if block.textList() is not None:
                    block.textList().remove(block)
                    fmt = block.blockFormat()
                    fmt.setIndent(0)
                    QTextCursor(block).setBlockFormat(fmt)
                if block == last:
                    break
                block = block.next()
        elif current is not None:
            fmt = current.format()
            fmt.setStyle(wanted)
            current.setFormat(fmt)
        else:
            fmt = QTextListFormat()
            fmt.setStyle(wanted)
            cursor.createList(fmt)
        cursor.endEditBlock()

    @Slot(QQuickTextDocument, int, int, result=int)
    def pasteClean(self, handle, start, end):
        """The clipboard's HTML (a web page, a document) pasted without its fonts, sizes and colours, in place
        of the selection: the cursor position after it, or -1 when the clipboard holds no HTML (the editor
        then pastes as usual)."""
        data = QGuiApplication.clipboard().mimeData()
        if data is None or not data.hasHtml():
            return -1
        page = clean_paste(data.html())
        if not page:
            return -1
        cursor = _cursor(_document(handle), start, end)
        cursor.beginEditBlock()
        cursor.insertHtml(page)
        cursor.endEditBlock()
        return cursor.position()

    @Slot(QQuickTextDocument, int, int, result=int)
    def pastePlain(self, handle, start, end):
        """« Coller sans mise en forme » (Ctrl+Shift+V, ⌘⇧V): the text alone, in the format where it lands.
        The cursor position after it."""
        text = QGuiApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n")
        cursor = _cursor(_document(handle), start, end)
        fmt = cursor.charFormat()
        fmt.setAnchor(False)
        fmt.setAnchorHref("")
        cursor.beginEditBlock()
        cursor.insertText(text, fmt)
        cursor.endEditBlock()
        return cursor.position()

    @Slot(QQuickTextDocument, str)
    def replaceAll(self, handle, page):
        """The whole text replaced (what Ornis rewrote), as one step: Ctrl+Z brings the text back, pictures and all."""
        cursor = QTextCursor(_document(handle))
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.removeSelectedText()
        if cursor.currentList() is not None:            # what comes in does not land in the list it replaces
            cursor.currentList().remove(cursor.block())
        cursor.setBlockFormat(QTextBlockFormat())
        cursor.setBlockCharFormat(QTextCharFormat())
        cursor.setCharFormat(QTextCharFormat())
        cursor.insertHtml(page)
        cursor.endEditBlock()

    @Slot(QQuickTextDocument)
    def resetFormat(self, handle):
        """An empty editor starts plain: the bold or strikethrough of the last word of the message before does not
        carry over to the next one."""
        doc = _document(handle)
        if doc.characterCount() <= 2:
            # the editor keeps the format of what it held when emptied (QTextControl): it was given one plain
            # character, taken away here without an undo step
            undo = doc.isUndoRedoEnabled()
            doc.setUndoRedoEnabled(False)
            cursor = QTextCursor(doc)
            cursor.select(QTextCursor.SelectionType.Document)
            cursor.removeSelectedText()
            cursor.setBlockCharFormat(QTextCharFormat())
            doc.setUndoRedoEnabled(undo)

    @Slot(QQuickTextDocument, int, int, "QVariantMap")
    def mergeFormat(self, handle, start, end, formats):
        """Bold, italic, underline or strikethrough chosen with nothing selected, put on what was typed next
        (the characters typed after it keep it, as in every editor)."""
        fmt = QTextCharFormat()
        for what, on in dict(formats).items():
            if what == "bold":
                fmt.setFontWeight(700 if on else 400)
            elif what == "italic":
                fmt.setFontItalic(bool(on))
            elif what == "underline":
                fmt.setFontUnderline(bool(on))
            elif what == "strike":
                fmt.setFontStrikeOut(bool(on))
        cursor = _cursor(_document(handle), start, end)
        cursor.mergeCharFormat(fmt)

    @Slot(QQuickTextDocument, int, int, str)
    def replaceRange(self, handle, start, end, text):
        """A word replaced by another (a spelling suggestion), keeping its format."""
        cursor = _cursor(_document(handle), start, end)
        fmt = cursor.charFormat()
        cursor.beginEditBlock()
        cursor.insertText(text, fmt)
        cursor.endEditBlock()

    @Slot(QQuickTextDocument, int, int)
    def toggleQuote(self, handle, start, end):
        """The paragraphs of the selection as a quote (a bar on the left in the message sent); again to remove."""
        doc = _document(handle)
        cursor = _cursor(doc, start, end)
        on = not _quoted(doc.findBlock(min(start, end)))
        cursor.beginEditBlock()
        block, last = doc.findBlock(min(start, end)), doc.findBlock(max(start, end))
        while block.isValid():
            fmt = block.blockFormat()
            fmt.setProperty(QTextFormat.Property.BlockQuoteLevel, 1 if on else 0)
            fmt.setLeftMargin(QUOTE_INDENT if on else 0)
            QTextCursor(block).setBlockFormat(fmt)
            if block == last:
                break
            block = block.next()
        cursor.endEditBlock()

    @Slot(QQuickTextDocument, int, result=bool)
    def quoteAt(self, handle, position):
        return _quoted(_document(handle).findBlock(position))

    @Slot(QQuickTextDocument, int, int, int, result=bool)
    def indent(self, handle, start, end, step):
        """Indent (step 1) or outdent (-1) the paragraphs of the selection; in a list, one level deeper or up.
        False when nothing could move (outdenting what stands at the margin)."""
        doc = _document(handle)
        cursor = _cursor(doc, start, end)
        block, last = doc.findBlock(min(start, end)), doc.findBlock(max(start, end))
        moved = False
        cursor.beginEditBlock()
        while block.isValid():
            listed = block.textList()
            if listed is not None:
                level = listed.format().indent()
                if level + step >= 1:
                    fmt = QTextListFormat(listed.format())
                    fmt.setIndent(level + step)
                    fmt.setStyle(QTextListFormat.Style.ListDecimal if listed.format().style() == QTextListFormat.Style.ListDecimal
                                 else (QTextListFormat.Style.ListCircle if (level + step) % 2 == 0 else QTextListFormat.Style.ListDisc))
                    listed.remove(block)
                    # the paragraph above at that level already has its list: join it (numbering goes on)
                    above = block.previous()
                    while above.isValid() and above.textList() is not None and above.textList().format().indent() > level + step:
                        above = above.previous()
                    near = above.textList() if above.isValid() else None
                    if near is not None and near.format().indent() == level + step:
                        near.add(block)
                    else:
                        QTextCursor(block).createList(fmt)
                    moved = True
            else:
                fmt = block.blockFormat()
                if fmt.indent() + step >= 0:
                    fmt.setIndent(fmt.indent() + step)
                    QTextCursor(block).setBlockFormat(fmt)
                    moved = True
            if block == last:
                break
            block = block.next()
        cursor.endEditBlock()
        return moved

    @Slot(QQuickTextDocument, int, result=str)
    def listAt(self, handle, position):
        """"bullet", "number" or "" for the paragraph at this position (toolbar state)."""
        doc = _document(handle)
        listed = doc.findBlock(position).textList()
        if listed is None:
            return ""
        return "number" if listed.format().style() == QTextListFormat.Style.ListDecimal else "bullet"

    @Slot(QQuickTextDocument, int, result=str)
    def linkAt(self, handle, position):
        doc = _document(handle)
        cursor = QTextCursor(doc)
        cursor.setPosition(position)
        return cursor.charFormat().anchorHref()

    @Slot(QQuickTextDocument, int, int, str, str)
    def setLink(self, handle, start, end, url, label):
        """Turn the selection into a link (or insert label as one); an empty url removes the link."""
        doc = _document(handle)
        url = url.strip()
        if url and not re.match(r"(?i)^(https?|mailto):", url):
            url = ("mailto:" if "@" in url and "/" not in url else "https://") + url
        cursor = _cursor(doc, start, end)
        fmt = QTextCharFormat()
        fmt.setAnchor(bool(url))
        fmt.setAnchorHref(url)
        if url:
            fmt.setForeground(QColor("#002FA7"))
            fmt.setFontUnderline(True)
        else:
            fmt.clearForeground()
            fmt.setFontUnderline(False)
        cursor.beginEditBlock()
        if start == end and url:
            cursor.insertText(label.strip() or url.removeprefix("mailto:"), fmt)
            cursor.setCharFormat(QTextCharFormat())
        else:
            cursor.mergeCharFormat(fmt)
        cursor.endEditBlock()

    @Slot(QQuickTextDocument, int, int)
    def clearFormat(self, handle, start, end):
        doc = _document(handle)
        cursor = _cursor(doc, start, end)
        cursor.setCharFormat(QTextCharFormat())

    @Slot(str, result=str)
    def markdownHtml(self, text):
        """What Ornis wrote (light Markdown: bold, lists, links) as HTML for the editor."""
        doc = QTextDocument()
        doc.setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownDialectGitHub)
        return html_of(doc)

    @staticmethod
    def _keep(data, ext):
        """A picture's bytes as a file of PASTED (older ones cleared): its file:// URL."""
        PASTED.mkdir(parents=True, exist_ok=True)
        try:
            PASTED.chmod(0o700)
        except OSError:
            pass
        limit = time.time() - 7 * 86400
        for old in PASTED.iterdir():
            try:
                if old.stat().st_mtime < limit:
                    old.unlink()
            except OSError:
                pass
        path = PASTED / f"{uuid.uuid4().hex}.{ext}"
        path.write_bytes(data)
        return QUrl.fromLocalFile(str(path)).toString()

    @Slot(str, result=str)
    def prepare(self, page):
        """HTML for the editor: its data: pictures (a reopened draft, Ornis) as files, which it can show."""
        def swap(match):
            ext = {"jpeg": "jpg", "svg+xml": "svg"}.get(match.group(3).lower(), match.group(3).lower())
            try:
                data = base64.b64decode(match.group(4) + "=" * (-len(match.group(4)) % 4))
                return match.group(1) + self._keep(data, ext)
            except (ValueError, OSError):
                return match.group(0)
        return DATA_IMG.sub(swap, page or "") if "data:image/" in (page or "") else (page or "")

    @Slot(QQuickTextDocument, int, int, result=bool)
    def pasteImage(self, handle, start, end):
        """A picture of the clipboard (a screenshot, « Copier l'image » of a browser) into the text, in place
        of the selection. False when the clipboard holds no picture (the editor then pastes as usual)."""
        data = QGuiApplication.clipboard().mimeData()
        if data is None or not data.hasImage():
            return False
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            return False
        raw, ext = None, "png"
        for kind, name in (("image/jpeg", "jpg"), ("image/png", "png"), ("image/gif", "gif"), ("image/webp", "webp")):
            if data.hasFormat(kind) and data.data(kind).size() > 0:
                raw, ext = bytes(data.data(kind).data()), name
                break
        if raw is None:
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            image.save(buffer, "PNG")
            raw = bytes(buffer.data().data())
            if len(raw) > 1_500_000 and not image.hasAlphaChannel():   # a photo: JPEG, ten times lighter
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                image.save(buffer, "JPEG", 88)
                raw, ext = bytes(buffer.data().data()), "jpg"
        try:
            url = self._keep(raw, ext)
        except OSError:
            return False
        doc = _document(handle)
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url), image)
        picture = QTextImageFormat()
        picture.setName(url)
        width = image.width() / max(1.0, image.devicePixelRatio())
        if width > SHOWN_WIDTH:
            picture.setWidth(SHOWN_WIDTH)
            picture.setHeight(round(image.height() * SHOWN_WIDTH / image.width()))
        cursor = _cursor(doc, start, end)
        cursor.insertImage(picture)
        return True

    @Slot(result=str)
    def designedClipboard(self):
        """A signature with a layout in the clipboard (the signature editor keeps it as it is), or ""."""
        data = QGuiApplication.clipboard().mimeData()
        if data is None or not data.hasHtml():
            return ""
        return mime.designed_signature(data.html())

    @Slot(result="QStringList")
    def clipboardFiles(self):
        """Files copied in the file manager (or anywhere): their file:// URLs, to attach them."""
        data = QGuiApplication.clipboard().mimeData()
        if data is None or not data.hasUrls():
            return []
        return [u.toString() for u in data.urls() if u.isLocalFile()]

    @Slot(QQuickTextDocument, result="QVariantMap")
    def export(self, handle):
        doc = _document(handle)
        return {"html": html_of(doc), "text": text_of(doc)}

    # ---- Ornis reads and writes it (mdtext.py) ----------------------------------------------------------------
    @Slot(QQuickTextDocument, result=str)
    def markdown(self, handle):
        return mdtext.markdown(_document(handle))

    @Slot(QQuickTextDocument, int, int, result="QVariantMap")
    def selected(self, handle, start, end):
        """{md, before, passage, after} of a selection, or {}"""
        return mdtext.selection(_document(handle), min(start, end), max(start, end))

    @Slot(QQuickTextDocument, str, result="QVariantList")
    def writeMarkdown(self, handle, text):
        """Only the lines that changed are written, one step of « Annuler »; [start, end] of what is new, or []"""
        return list(mdtext.write(_document(handle), text) or [])

    @Slot(QQuickTextDocument, result=int)
    def spot(self, handle):
        return mdtext.spot(_document(handle))

    @Slot(QQuickTextDocument, int, str, result="QVariantMap")
    def say(self, handle, position, text):
        words, at = mdtext.say(_document(handle), position, text)
        return {"words": words, "at": at}
