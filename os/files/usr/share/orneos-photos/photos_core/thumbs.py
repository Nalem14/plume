"""The pictures of the window: thumbnails, large previews and the covers of albums and people, kept on disk.

QML asks with an address (Thumb.qml) and shows the file of the cache as soon as it is there: at once when it
is on disk, else when the cloud gave it (ready), the thumbnails of a whole screen in one request (Memories'
multipreview), the last ones asked first: after a long scroll, what is on screen comes before what went by. Qt loads the files itself: no Python image provider, whose answers delivered from another
thread could lock against Qt's own image loader. A picture is
named after its photo's ETag, so an edited photo gets new ones. The cache is trimmed to a size, the least
recently seen first. Offline, what was seen before still shows; the rest stays a tinted tile.

Addresses: t/<size>/<fileid>/<etag> (grid), p/<size>/<fileid>/<etag> (viewer, editor),
c/<backend>/<cover>/<cover_etag>/<name> (cover of an album, person, place or tag).
"""
import hashlib
import os
import re
import shutil
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage

import system
from photos_core.api import Api, ApiError

ROOT = system.CACHE / "photos"
LIMIT = 1536 * 1024 * 1024        # bytes on disk, trimmed at start and every few hundred pictures
WORKERS = 3
FAILED_FOR = 30                   # seconds before a picture the cloud did not give is asked again
SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def _file(address):
    parts = address.split("/")
    kind = parts[0]
    if kind in ("t", "p") and len(parts) >= 4:
        return ROOT / f"{kind}{parts[1]}" / f"{parts[2]}-{SAFE.sub('_', parts[3])[:40]}.jpg"
    if kind == "c" and len(parts) >= 5:
        name = hashlib.sha1("/".join(parts[4:]).encode()).hexdigest()[:16]
        return ROOT / "covers" / f"{parts[1]}-{name}-{parts[2]}-{SAFE.sub('_', parts[3])[:40]}.jpg"
    return None


def trim(limit=LIMIT):
    """The least recently seen pictures go until the cache fits."""
    files = []
    for path in ROOT.rglob("*.jpg"):
        try:
            st = path.stat()
        except OSError:
            continue
        files.append((st.st_atime, st.st_size, path))
    total = sum(f[1] for f in files)
    for _, size, path in sorted(files):
        if total <= limit:
            break
        try:
            path.unlink()
            total -= size
        except OSError:
            pass
    return total


class Thumbs(QObject):
    """Fetches the pictures (a dispatcher gathers the thumbnails asked together into one request)."""
    ready = Signal(str, str)          # address, file URL ("" when the cloud did not give it)
    retry = Signal()                  # the cloud answers again: the tiles still empty ask once more

    def __init__(self, account_fn):
        super().__init__()
        self._account = account_fn
        self._stack = []                   # the addresses asked, the last one first to go
        self._asked = threading.Condition()
        self._slots = threading.Semaphore(WORKERS)      # nothing leaves the stack before a worker is free
        self._pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="photos-thumbs")
        self._age = 0                      # one more at each forget: what was on its way then is not kept
        self._local = threading.local()
        self._failed = {}
        self._waiting = {}                 # address → [callbacks] (one request for the same picture)
        self._lock = threading.Lock()
        self._fetched = 0
        ROOT.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=self._dispatch, daemon=True, name="photos-dispatch").start()
        threading.Thread(target=trim, daemon=True).start()

    def forget(self):
        """Another account: none of the previous pictures stay."""
        with self._lock:
            self._age += 1
            shutil.rmtree(ROOT, ignore_errors=True)
            ROOT.mkdir(parents=True, exist_ok=True)
        self._failed.clear()

    def again(self):
        """A sync went well: the pictures the cloud did not give are asked again (offline a moment ago, or a new
        photo whose preview was not made yet)."""
        if self._failed:
            self._failed.clear()
            self.retry.emit()

    def path(self, address):
        path = _file(address)
        return path if path is not None and path.exists() else None

    @Slot(str, result=str)
    def url(self, address):
        """The cached file of that picture, or "" (then want() it)."""
        path = self.path(address)
        return QUrl.fromLocalFile(str(path)).toString() if path else ""

    @Slot(str)
    def want(self, address):
        self.request(address, lambda image, a=address: self.ready.emit(a, self.url(a) if image is not None else ""),
                     read=False)

    def request(self, address, callback, read=True):
        """callback(QImage or None) once the picture is there (read=False: only on disk, not decoded)."""
        path = _file(address)
        if path is None:
            callback(None)
            return
        if path.exists():
            if read:
                self._pool.submit(self._read, path, callback)
            else:
                callback(True)
            return
        if time.monotonic() - self._failed.get(address, -FAILED_FOR) < FAILED_FOR:
            callback(None)
            return
        with self._lock:
            if address in self._waiting:
                self._waiting[address].append(callback)
                return
            self._waiting[address] = [callback]
        with self._asked:
            self._stack.append(address)
            self._asked.notify()

    @staticmethod
    def _read(path, callback):
        image = QImage(str(path))
        try:
            os.utime(path)
        except OSError:
            pass
        callback(image if not image.isNull() else None)

    def _api(self):
        account = self._account()
        if account is None:
            return None
        api = getattr(self._local, "api", None)
        if api is None or (api.server, api.user, api.password) != account:
            api = Api(account, timeout=30)
            self._local.api = api
        return api

    def _done(self, address, data, age):
        with self._lock:
            callbacks = self._waiting.pop(address, [])
        image = None
        if data:
            image = QImage.fromData(data)
            if image.isNull():
                image = None
        if image is not None:
            path = _file(address)
            with self._lock:
                try:
                    if age == self._age:           # else of an account no longer there: nothing of it on the disk
                        path.parent.mkdir(parents=True, exist_ok=True)
                        tmp = path.with_suffix(".part")
                        tmp.write_bytes(data)
                        tmp.replace(path)
                except OSError:
                    pass
        if image is None:
            self._failed[address] = time.monotonic()
        for cb in callbacks:
            cb(image)
        self._fetched += 1
        if self._fetched % 400 == 0:
            threading.Thread(target=trim, daemon=True).start()

    def _dispatch(self):
        while True:
            self._slots.acquire()
            with self._asked:
                while not self._stack:
                    self._asked.wait()
                grid = self._stack[-1].startswith("t/")
            if grid:
                time.sleep(0.03)                   # the rest of the screen, asked at the same moment
            with self._asked:
                grid = self._stack[-1].startswith("t/")
                batch = [self._stack.pop()]
                if grid:
                    at = len(self._stack) - 1
                    while at >= 0 and len(batch) < 24:
                        if self._stack[at].startswith("t/"):
                            batch.append(self._stack.pop(at))
                        at -= 1
            self._pool.submit(self._work, batch)

    def _work(self, batch):
        try:
            if batch[0].startswith("t/"):
                self._many(batch)
            else:
                self._one(batch[0])
        finally:
            self._slots.release()

    def _many(self, addresses):
        """A batch in one answer. Memories leaves out the photos it has no preview of yet (a new one): those
        are asked one by one, which makes the server write their preview for the next time."""
        api, age = self._api(), self._age
        got, answered = {}, False
        if api is not None:
            wanted = []
            for n, address in enumerate(addresses):
                _, size, fileid, _ = address.split("/", 3)
                wanted.append((n, int(fileid), int(size)))
            try:
                got = api.multipreview(wanted)
                answered = True
            except Exception:
                got = {}
        for n, address in enumerate(addresses):
            if str(n) in got or not answered:
                self._done(address, got.get(str(n)), age)
            else:
                self._pool.submit(self._one, address)

    def _one(self, address):
        api, age = self._api(), self._age
        data = None
        if api is not None:
            parts = address.split("/")
            try:
                if parts[0] in ("p", "t"):
                    data = api.preview(int(parts[2]), int(parts[1]))
                elif parts[0] == "c":
                    name = urllib.parse.unquote("/".join(parts[4:]))
                    data = api.cluster_preview(parts[1], name, int(parts[2] or 0))
            except ApiError:
                data = None
            except Exception:
                data = None
        self._done(address, data, age)
