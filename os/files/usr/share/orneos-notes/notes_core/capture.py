"""What comes into a note otherwise than by typing: a dictation (its words, and its sound when one keeps it), a photo read as
text, a drawing. Same files, same names and same words in the note as Notes on the web (js/carnet-capture.js): what is made on
one side is played, read and drawn again on the other.
"""
import json
import shutil
import struct
import time
import zlib
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QPointF, QRectF, Qt, QUrl, Signal, Slot, Property
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen

import system
from ornis_voice import Dictation

DIR = system.CACHE / "notes-capture"
# the inks on paper, whatever the theme (the screen draws them with its own colours)
INKS = {"ink": "#0F2440", "l-klein": "#002FA7", "l-vdg": "#2A7262", "danger": "#B8331B", "safran": "#F0A202"}
CHUNK = b"orNk"          # the strokes, inside the PNG: a private chunk every reader skips


def stamp():
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


def clock(seconds):
    seconds = max(0, round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def with_strokes(png, drawing):
    body = CHUNK + json.dumps(drawing, separators=(",", ":")).encode()
    return png[:33] + struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body)) + png[33:]


def strokes_of(png):
    at = 8
    while at < len(png) - 8:
        size, kind = struct.unpack(">I", png[at:at + 4])[0], png[at + 4:at + 8]
        if kind == CHUNK:
            try:
                return json.loads(png[at + 8:at + 8 + size])
            except ValueError:
                return None
        at += size + 12
    return None


def _curve(painter, stroke, ink):
    """A line as the hand made it, thicker where the pen pressed: the same curve as the web's."""
    points = stroke["p"]
    if len(points) < 2:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        painter.drawEllipse(QPointF(points[0][0], points[0][1]), stroke["w"] * 0.7, stroke["w"] * 0.7)
        return
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(1, len(points)):
        a, b, before = points[i - 1], points[i], points[max(0, i - 2)]
        pressed = b[2] if len(b) > 2 and b[2] else 0.5
        painter.setPen(QPen(ink, stroke["w"] * (0.45 + 1.1 * pressed), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath(QPointF((before[0] + a[0]) / 2, (before[1] + a[1]) / 2))
        path.quadTo(QPointF(a[0], a[1]), QPointF((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        painter.drawPath(path)


def drawn(strokes):
    """The PNG of a drawing: only what is drawn, on white paper, twice as fine as the screen, with its strokes inside."""
    xs = [p[0] for s in strokes for p in s["p"]]
    ys = [p[1] for s in strokes for p in s["p"]]
    x0, y0 = min(xs) - 16, min(ys) - 16
    width, height = max(120, max(xs) - x0 + 16), max(60, max(ys) - y0 + 16)
    image = QImage(round(width * 2), round(height * 2), QImage.Format.Format_RGB32)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    painter.translate(-x0, -y0)
    for stroke in strokes:
        _curve(painter, stroke, QColor(INKS.get(stroke["c"], INKS["ink"])))
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    kept = [{"c": s["c"], "w": s["w"], "p": [[round(p[0] - x0, 1), round(p[1] - y0, 1), p[2] if len(p) > 2 else 0.5] for p in s["p"]]} for s in strokes]
    return with_strokes(bytes(buffer.data().data()), {"w": round(width), "h": round(height), "s": kept})


class Voice(Dictation):
    """The dictation of the other apps, which also leaves its sound here until the note takes it."""
    soundChanged = Signal()

    def __init__(self, transcribe, strings, lang="fr", parent=None):
        super().__init__(transcribe, strings, lang, parent)
        self._sound, self._length = "", 0.0
        shutil.rmtree(DIR, ignore_errors=True)               # left by a crash: never kept

    def _send(self, path, mime):
        self._length = time.time() - self._started
        self.forget()
        try:
            DIR.mkdir(parents=True, exist_ok=True)
            target = DIR / f"dictee-{stamp()}{path.suffix}"
            shutil.copyfile(path, target)
            self._sound = str(target)
        except OSError:
            self._sound = ""
        self.soundChanged.emit()
        super()._send(path, mime)

    @Property(str, notify=soundChanged)
    def sound(self):
        return self._sound

    @Property(str, notify=soundChanged)
    def length(self):
        return clock(self._length)

    @Slot()
    def forget(self):
        if self._sound:
            Path(self._sound).unlink(missing_ok=True)
            self._sound = ""
            self.soundChanged.emit()


class Capture(QObject):
    """For the screens (« capture »): puts what was dictated, photographed or drawn in the open note, or in a new one."""

    def __init__(self, app, library, ornis):
        super().__init__()
        self._app, self._library, self._ornis = app, library, ornis

    def _today(self):
        return self._app._day(datetime.now()).rsplit(" ", 1)[0].rstrip(",")

    def _new(self, text):
        folder = self._library.folder
        key = self._library._store.create(text, folder[7:] if folder.startswith("folder:") else "")
        return key

    @Slot(str, str, bool, result="QVariantMap")
    def voice(self, key, text, keep):
        """What was dictated: {key, insert}. key "": a new note; else the text to insert at the cursor of the open one."""
        line = ""
        sound = self._ornis.voice.sound
        if not key and not text.lstrip().startswith("#"):
            text = f"# {self._app.t['dictation_of'].replace('%1', self._today())}\n\n{text}"
        made = key or self._new(text.rstrip() + "\n")
        if keep and sound:
            ref = self._file(made, sound, "audio/mpeg" if sound.endswith(".mp3") else "audio/wav")
            line = f"[🎙 {self._app.t['dictation']} {self._ornis.voice.length}]({ref})" if ref else ""
        self._ornis.voice.forget()
        return self._placed(key, made, text, line)

    def _file(self, key, path, kind):
        return self._library._store.add_upload(key, Path(path).name, Path(path).read_bytes(), kind)

    def _placed(self, key, made, text, line):
        whole = "\n\n".join(x for x in (text.rstrip(), line) if x)
        if not key:
            self._library._store.edit(made, content=whole + "\n")
        self._library._changed_here()
        return {"key": made, "insert": whole if key else ""}

    @Slot(str, result=str)
    def small(self, url):
        """A picture of this computer as a JPEG Ornis can read (2000 px at most, upright); its path, "" when it is not one."""
        path = QUrl(url).toLocalFile() if url.startswith("file:") else url
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            return ""
        if max(image.width(), image.height()) > 2000:
            image = image.scaled(2000, 2000, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        DIR.mkdir(parents=True, exist_ok=True)
        target = DIR / f"photo-{stamp()}.jpg"
        return str(target) if image.convertToFormat(QImage.Format.Format_RGB32).save(str(target), "JPG", 86) else ""

    @Slot(str, str, str, result="QVariantMap")
    def photo(self, key, text, path):
        """What Ornis read (as corrected here) and the photo: {key, insert}, as voice()."""
        text = text.strip()
        if not key:
            if not text:
                text = f"# {self._app.t['photo_of'].replace('%1', self._today())}"
            elif not text.startswith("#"):
                first, _, rest = text.partition("\n")
                text = "# " + first.lstrip("-* ").removeprefix("[ ] ").removeprefix("[x] ") + ("\n" + rest if rest else "")
        made = key or self._new(text + "\n")
        ref = self._file(made, path, "image/jpeg")
        return self._placed(key, made, text, f"![{self._app.t['photo']}]({ref})" if ref else "")

    # ---- drawings ----------------------------------------------------------------------------------------------------
    @Slot(str, "QVariantList", str, result="QVariantMap")
    def drawing(self, key, strokes, old):
        """A drawing in the open note or in a new one ({key, insert}); old: the reference of the one it replaces."""
        strokes = strokes.toVariant() if hasattr(strokes, "toVariant") else strokes
        strokes = [s for s in strokes if s.get("p")]
        if not strokes:
            return {}
        name = f"dessin-{stamp()}.png"
        text = "" if key else f"# {self._app.t['drawing_of'].replace('%1', self._today())}"
        made = key or self._new(text + "\n")
        ref = self._library._store.add_upload(made, name, drawn(strokes), "image/png")
        if not ref:
            return {}
        if old:
            n = self._library._notes.get(key)
            self._library.setContent(key, n["content"].replace(f"]({old})", f"]({ref})"))
            self._library.noteUpdated.emit(key)
            self._library._changed_here()
            return {"key": key, "insert": ""}
        return self._placed(key, made, text, f"![{self._app.t['drawing']}]({ref})")

    @Slot(str, result=bool)
    def isDrawing(self, ref):
        name = ref.rsplit("/", 1)[-1].lower()
        return name.startswith(("dessin-", "drawing-", "zeichnung-")) and name.endswith(".png")

    drawingReady = Signal(str, "QVariantMap")       # its reference, {w, h, s}: {} when its strokes are gone

    @Slot(str, str)
    def openDrawing(self, key, ref):
        def read(path):
            self.drawingReady.emit(ref, strokes_of(Path(path).read_bytes()) or {})
        self._library._with_attachment(key, ref, read)
