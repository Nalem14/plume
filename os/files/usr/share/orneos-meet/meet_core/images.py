"""Pictures of Meet for QML, fetched with the account and kept on disk. QML names them by an address:

  image://meet/user/<user id>             a person's photo (the cloud's avatar, 1 day)
  image://meet/room/<token>/<version>     a conversation's picture (kept until its version changes)
  image://meet/preview/<file id>          a shared file's preview (kept)
  image://meet/ref/<address, quoted>      the picture of a link's preview (the cloud's references, kept)
  image://meet/hook/<id>/<version>        a webhook's picture (app orneos, kept until its version changes)
  image://meet/card/<message>/<n>-<slot>  a picture of a webhook's card (author, thumbnail, image, footer; through the cloud)
  …/dark                                  a picture for a dark background (the cloud draws both)

and shows it through pictures.url(address, side, pictures.rev): the picture made ready on disk (a file:// address,
cut round and at the size asked), or "" while it is fetched on a small pool of threads; pictures.rev moves when one is
ready. No image provider: a provider written in Python is called by Qt's own thread that reads pictures, which then
needs Python's lock; the window's thread, holding it while it makes a view or fills a list, waited for that thread,
and Plume froze for good at launch (15/12, macOS hang report: CrBrowserMain in QQuickPixmap::load, the reader in
take_gil). Files are read by Qt alone.

The cache is CACHE/meet (trimmed past 150 MB, oldest first). Photos and pictures come round, drawn here (no shader
effect in the view); an SVG is drawn at the size asked.
"""
import hashlib
import os
import html
import re
import time
import urllib.parse

from meet_core import richtext
from meet_core.pool import Pool

from PySide6.QtCore import Property, QBuffer, QByteArray, QIODevice, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QImageReader, QPainter, QPainterPath

import system

CACHE = system.CACHE / "meet"
LIMIT = 150 * 1024 * 1024
AVATAR_TTL = 24 * 3600


def trim(limit=LIMIT):
    try:
        files = sorted((p for p in CACHE.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        for p in files:
            if total <= limit:
                break
            total -= p.stat().st_size
            p.unlink(missing_ok=True)
    except OSError:
        pass


FILES_LIMIT = 1024 * 1024 * 1024


def trim_files(keep=(), limit=FILES_LIMIT):
    """The files of the conversations opened, heard or watched here (originals, voice messages, videos, GIFs): the oldest
    go past the limit, they come back from the cloud. keep: those still to be sent, never touched."""
    keep = {str(k) for k in keep}
    try:
        files = []
        for name in ("meet-files", "meet-voice", "meet-gifs"):
            for p in (system.CACHE / name).rglob("*"):
                if p.is_file():
                    st = p.stat()
                    if p.name.endswith(".part") and time.time() - st.st_mtime > 86400:      # a download cut by a crash
                        p.unlink(missing_ok=True)
                    elif str(p) not in keep:
                        files.append((max(st.st_mtime, st.st_atime), st.st_size, p))
        total = sum(size for _, size, _ in files)
        for _, size, p in sorted(files, key=lambda f: f[0]):
            if total <= limit:
                break
            total -= size
            p.unlink(missing_ok=True)
    except OSError:
        pass


def emoji_avatar(data, side):
    """Talk's picture of a conversation named by an emoji (the note to self: 📝) is an SVG with a <text>
    centred by text-anchor, which Qt's SVG ignores (the emoji lands on the left, cut): drawn here instead."""
    if b"<text" not in data[:2000]:
        return None
    text = data.decode("utf-8", "ignore")
    letter = re.search(r"<text[^>]*>([^<]+)</text>", text)
    fill = re.search(r'<rect[^>]*fill="(#[0-9a-fA-F]{3,8})"', text)
    if not letter:
        return None
    side = side or 256
    out = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QColor(fill.group(1)) if fill else Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont()
    font.setPixelSize(int(side * 0.5))
    painter.setFont(font)
    painter.drawText(out.rect(), Qt.AlignmentFlag.AlignCenter, html.unescape(letter.group(1).strip()))
    painter.end()
    return out


def decode(data, size, round_=False):
    """Bytes to a QImage at about `size` (SVG drawn at that size), cut in a circle for a photo."""
    side = max(size.width(), size.height()) if size.isValid() and size.width() > 0 else 0
    drawn = emoji_avatar(data, side) if data[:200].lstrip().startswith((b"<?xml", b"<svg")) else None
    if drawn is not None:
        data = None
    buffer = QBuffer()
    if drawn is not None:
        image = drawn
    else:
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(buffer)
        if reader.format() == b"svg" or not side:
            side = side or 256
            reader.setScaledSize(QSize(side, side))
        image = reader.read()
    if image.isNull() or not round_:
        return image
    side = min(image.width(), image.height())
    if size.isValid() and size.width() > 0:
        side = min(side, max(size.width(), size.height()))
    square = image.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation)
    out = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, side, side)
    painter.setClipPath(path)
    painter.drawImage((side - square.width()) // 2, (side - square.height()) // 2, square)
    painter.end()
    return out


PREFIX = "image://meet/"
RETRY = 60


class Pictures(QObject):
    """pictures.url(address, side, rev) for QML (see above)."""
    revChanged = Signal()
    _made = Signal(str, str)            # key, file:// address ("" when it could not be fetched)

    def __init__(self, talk_fn):
        super().__init__()
        self._talk = talk_fn               # () -> api.Talk or None (the account can change)
        self._pool = Pool(4, "meet-images")
        self._ready = {}                   # key -> (file:// address, written at)
        self._pending = set()
        self._failed = {}                  # key -> when (tried again a minute later)
        self._rev = 0
        self._bump = QTimer(self)          # many pictures ready together: one change
        self._bump.setSingleShot(True)
        self._bump.setInterval(40)
        self._bump.timeout.connect(self._moved)
        self._made.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        CACHE.mkdir(parents=True, exist_ok=True)

    @Property(int, notify=revChanged)
    def rev(self):
        return self._rev

    def _moved(self):
        self._rev += 1
        self.revChanged.emit()

    @staticmethod
    def _path(key):
        return CACHE / ("d-" + hashlib.sha1(key.encode()).hexdigest() + ".png")

    @Slot(str, int, int, result=str)
    def url(self, address, side=0, _rev=0):
        """The picture ready on disk, or "" (fetched now). Any other address (a file, data:, http) comes back as it is.
        _rev: pictures.rev, for the binding to be read again when a picture is ready."""
        if not address or not address.startswith(PREFIX):
            return address or ""
        address = address[len(PREFIX):]
        side = max(0, int(side or 0))
        key = f"{address}|{side}"
        ready = self._ready.get(key)
        if ready is None:
            path = self._path(key)
            try:
                at = path.stat().st_mtime
                ready = self._ready[key] = (QUrl.fromLocalFile(str(path)).toString() + f"?v={int(at)}", at)
            except OSError:
                ready = None
        stale = ready is not None and address.startswith("user/") and time.time() - ready[1] > AVATAR_TTL
        if (ready is None or stale) and key not in self._pending and time.time() - self._failed.get(key, 0) > RETRY:
            self._pending.add(key)
            self._pool.submit(lambda: self._make(address, side, key))
        return ready[0] if ready else ""

    def _finished(self, key, url):
        self._pending.discard(key)
        if url:
            self._ready[key] = (url, time.time())
            self._failed.pop(key, None)
            self._bump.start()
        else:
            self._failed[key] = time.time()

    def _make(self, address, side, key):
        try:
            url = self._draw(address, side, key)
        except Exception:  # noqa: BLE001 — a picture that fails is not shown; the pool goes on
            url = ""
        self._made.emit(key, url)

    def _draw(self, address, side, key):
        data = self._raw(address)
        if not data:
            return ""
        size = QSize(side, side) if side else QSize()
        image = decode(data, size, round_=not address.startswith(("preview/", "ref/", "card/")) or address.endswith(("-author", "-footer")))
        if image.isNull():
            return ""
        if side and (image.width() > side * 1.5 or image.height() > side * 1.5):
            image = image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        path = self._path(key)
        temp = path.with_name(path.stem + ".part.png")
        if not image.save(str(temp), "PNG"):
            return ""
        os.replace(temp, path)
        return QUrl.fromLocalFile(str(path)).toString() + f"?v={int(path.stat().st_mtime)}"

    def _raw(self, address):
        """The bytes of the picture: kept on disk (a photo for a day), else fetched; offline, the old copy."""
        path = CACHE / hashlib.sha1(address.encode()).hexdigest()
        fresh = path.exists() and (not address.startswith("user/") or time.time() - path.stat().st_mtime < AVATAR_TTL)
        if fresh:
            try:
                return path.read_bytes()
            except OSError:
                pass
        data = self._fetch(address)
        if data:
            try:
                path.write_bytes(data)
            except OSError:
                pass
            return data
        try:
            return path.read_bytes() if path.exists() else None
        except OSError:
            return None

    def _fetch(self, address):
        talk = self._talk()
        if talk is None:
            return None
        parts = address.split("/")
        kind = parts[0]
        dark = parts[-1] == "dark"
        if kind == "user" and len(parts) >= 2:
            status, raw = talk.user_avatar(urllib.parse.unquote(parts[1]), 256, dark)
        elif kind == "room" and len(parts) >= 2:
            status, raw = talk.avatar(parts[1], dark)
        elif kind == "hook" and len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
            status, raw = talk.webhook_avatar(int(parts[1]), int(parts[2]))
        elif kind == "card" and len(parts) >= 3 and parts[1].isdigit() and re.fullmatch(r"\d-(author|thumbnail|image|footer)", parts[2]):
            status, raw = talk.card_picture(int(parts[1]), parts[2])
        elif kind == "ref" and len(parts) >= 2:
            url = urllib.parse.unquote(parts[1])
            if not url.startswith(talk.server + "/"):       # the account's password goes to our cloud only
                return None
            status, raw = talk._call(url, headers={"Accept": "image/*"})
        elif kind == "preview" and len(parts) >= 2 and parts[1].startswith("gf:"):     # a guest's file (Meet's app)
            status, raw = talk._call(richtext.guest_file_url(talk.server, urllib.parse.unquote(parts[1]), 1024), headers={"Accept": "image/*"})
        elif kind == "preview" and len(parts) >= 2:
            query = urllib.parse.urlencode({"fileId": parts[1], "x": 1024, "y": 1024, "a": 1, "forceIcon": 0})
            status, raw = talk._call(f"{talk.server}/index.php/core/preview?{query}", headers={"Accept": "image/*"})
        else:
            return None
        return raw if status == 200 and raw else None
