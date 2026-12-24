"""« Fichier du Drive » (QML: `drive`): the files of the account, browsed or searched as in Meet (orneos/drive.py), several at once.
Those chosen are attached to the note, as the web does: a copy beside it, that goes with it; or linked, and stay where they are.
"""
import os
import posixpath
import shutil
import tempfile

import drive as files
from PySide6.QtCore import Property, QObject, Signal, Slot

from notes_core.library import MAX_FILE


class Drive(QObject):
    changed = Signal()
    taken = Signal(str, str)               # a note, the Markdown of the files attached to it: the dialog closes
    _ran = Signal(object)

    def __init__(self, app, library):
        super().__init__()
        self._app, self._library, self._turn = app, library, 0
        self._reset()
        self._ran.connect(lambda fn: fn())
        app.accountChanged.connect(self._account_changed)

    def _reset(self):
        self._ids = {}                     # path -> the number of the file, for its link
        self._turn += 1                    # an answer asked for before is not shown
        self._path, self._words, self._list, self._loading, self._problem, self._busy = "/", "", [], False, False, False

    def _account_changed(self):
        self._reset()
        self.changed.emit()

    @Property("QVariantMap", notify=changed)
    def at(self):
        """{path, words, list: [{path, name, dir, icon, about, big}], loading, problem, busy}"""
        return {"path": self._path, "words": self._words, "list": self._list, "loading": self._loading, "problem": self._problem, "busy": self._busy}

    @Slot(str)
    def browse(self, path):
        self._path, self._words = "/" + path.strip("/"), ""
        here = self._path
        self._read(lambda account: files.folder(account, here), gone=here != "/")

    @Slot(str)
    def search(self, words):
        """Files and folders of the whole Drive whose name holds the words, the latest first; "" goes back to the folder."""
        words = " ".join(words.split())
        if words == self._words:
            return
        if not words:
            self.browse(self._path)
            return
        self._words = words
        self._read(lambda account: files.search(account, words), where=True)

    def _read(self, ask, gone=False, where=False):
        account = self._app.account()
        self._turn += 1
        turn, self._list, self._loading, self._problem = self._turn, [], account is not None, account is None
        self.changed.emit()
        if account is None:
            return

        def then(status, found):
            if turn != self._turn:
                return
            if status == 404 and gone:     # the folder of the last time is no longer there
                self.browse("/")
                return
            self._ids.update({r["path"]: r["id"] for r in found if r["id"]})
            self._list = [{"path": r["path"], "name": r["name"], "dir": r["dir"], "icon": files.icon(r), "size": r["size"],
                           "big": r["size"] > MAX_FILE, "about": self._about(r, where)} for r in found]
            self._loading, self._problem = False, status != 207
            self.changed.emit()

        def work():
            try:
                status, found = ask(account)
            except Exception:              # an answer that is not the cloud's
                status, found = 0, []
            self._ran.emit(lambda: then(status, found))
        self._library._fetch.submit(work)

    def _about(self, r, where):
        """« Projets · 2,4 Mo · 12 décembre »"""
        parts = [posixpath.dirname(r["path"]).strip("/").replace("/", " › ") if where else "", "" if r["dir"] else self._size(r["size"]), self._app.short(r["at"]) if r["at"] else ""]
        return " · ".join(p for p in parts if p)

    def _size(self, n):
        units = self._app.t["size_units"].split(",")
        i, value = 0, float(n)
        while value >= 1000 and i < len(units) - 1:
            value, i = value / 1000, i + 1
        text = f"{value:.0f}" if i == 0 or value >= 10 else f"{value:.1f}"
        return (text if self._app.lang == "en" else text.replace(".", ",")) + " " + units[i]

    @Slot(str, "QVariantList")
    def link(self, key, paths):
        """A link to each file chosen, as the web's « Lien vers un fichier »: the file stays where it is."""
        account = self._app.account()
        found = [(posixpath.basename(str(p)), self._ids[str(p)]) for p in paths if self._ids.get(str(p))]
        if account is None or not found:
            return
        rows = [(name.replace("[", "(").replace("]", ")"), file_id) for name, file_id in found]
        self.taken.emit(key, "\n".join(f"[{name}]({account[0].rstrip('/')}/f/{file_id})" for name, file_id in rows))

    @Slot(str, "QVariantList")
    def take(self, key, paths):
        """The files chosen, attached to the note (taken)."""
        account, paths = self._app.account(), [str(p) for p in paths]
        if account is None or self._busy or not paths:
            return
        turn, self._busy = self._turn, True
        self.changed.emit()
        folder = tempfile.mkdtemp(prefix="orneos-notes-")

        def then(found):
            links = [self._library._attach(key, path) for path in found] if turn == self._turn else []
            shutil.rmtree(folder, ignore_errors=True)
            if turn != self._turn:
                return
            self._busy = False
            self.changed.emit()
            if any(links):
                self._library.stateChanged.emit()
                self._library._soon.start()
                self.taken.emit(key, "\n".join(x for x in links if x))
            if len(found) < len(paths):
                self._library.done.emit("drive", False, self._app.t["drive_failed"])

        def work():
            found = []
            for i, path in enumerate(paths):
                target = os.path.join(folder, str(i), posixpath.basename(path))
                os.makedirs(os.path.dirname(target))
                status, raw = files.content(account, path)
                if status == 200:
                    with open(target, "wb") as f:
                        f.write(raw)
                    found.append(target)
            self._ran.emit(lambda: then(found))

        def run():
            try:
                work()
            except Exception:
                self._ran.emit(lambda: then([]))
        self._library._fetch.submit(run)

    @Slot()
    def cancel(self):
        """The dialog closed while its files were on their way: they are not attached."""
        if self._busy:
            self._turn += 1
            self._busy = False
            self.changed.emit()
