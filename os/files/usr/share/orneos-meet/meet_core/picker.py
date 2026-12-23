"""What is already in the cloud, shared in the conversation (QML: `meet.together.picker`), the same as Meet web's « + »: files
of the Drive (browsed or searched, several at once) and a note. Nothing is copied: the conversation gets a share of the file,
as Talk does. The dialogs are in qml/PickerDialogs.qml, opened by together.want("drive" | "note", {thread, reply, silent}).
"""
import datetime
import email.utils
import posixpath
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from PySide6.QtCore import Property, QObject, Signal, Slot

import cloud

PROPS = "<d:resourcetype/><d:getcontentlength/><d:getlastmodified/><oc:permissions/>"
SPACES = 'xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"'
FOUND = 60                       # a search shows this many
# the icon of a file by its ending
ICONS = {"document": "doc docx odt rtf pdf", "sheet": "xls xlsx ods csv", "slides": "ppt pptx odp", "whiteboard": "whiteboard",
         "image": "png jpg jpeg gif webp heic heif svg bmp tiff avif", "note": "md txt"}
ICON_OF = {ext: icon for icon, exts in ICONS.items() for ext in exts.split()}


def rows(raw, user):
    """The answer of a PROPFIND or a SEARCH: [{path, name, dir, size, at, shareable}], hidden ones left out."""
    out = []
    for r in ET.fromstring(raw).findall("{DAV:}response"):
        href = urllib.parse.unquote(urllib.parse.urlsplit(r.findtext("{DAV:}href") or "").path)
        path = "/" + href.split(f"/files/{user}", 1)[-1].strip("/")
        if any(part.startswith(".") for part in path.split("/")):
            continue
        try:
            at = int(email.utils.parsedate_to_datetime(r.findtext(".//{DAV:}getlastmodified") or "").timestamp())
        except (TypeError, ValueError):
            at = 0
        rights = r.findtext(".//{http://owncloud.org/ns}permissions")
        size = r.findtext(".//{DAV:}getcontentlength") or ""
        out.append({"path": path, "name": posixpath.basename(path), "dir": r.find(".//{DAV:}collection") is not None,
                    "size": int(size) if size.isdigit() else 0, "at": at, "shareable": rights is None or "R" in rights})
    return out


class Picker(QObject):
    changed = Signal()
    notesChanged = Signal()
    shared = Signal(str, int)              # in the conversation (its token, the thread): the dialog closes

    def __init__(self, together):
        super().__init__(together)
        self.together, self.library, self.app = together, together.library, together.app
        self._reset()
        self.app.accountChanged.connect(self._account_changed)

    def _reset(self):
        self._path, self._words, self._list, self._loading, self._problem = "/", "", [], False, False
        self._busy, self._turn = False, 0
        self._notes, self._notes_state = [], ""

    def _account_changed(self):
        turn = self._turn
        self._reset()
        self._turn = turn + 1              # an answer of the account before is not shown
        self.changed.emit()
        self.notesChanged.emit()

    # ---- the Drive -----------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=changed)
    def drive(self):
        """{path, words, list: [{path, name, dir, icon, about, shareable}], loading, problem}"""
        return {"path": self._path, "words": self._words, "list": self._list, "loading": self._loading, "problem": self._problem}

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Slot(str)
    def browse(self, path):
        """The content of a folder: folders first, then files, by name."""
        path = "/" + path.strip("/")
        self._path, self._words = path, ""

        def ask(talk):
            return cloud.dav(talk.server, talk.user, talk.password,
                             f"/remote.php/dav/files/{urllib.parse.quote(talk.user)}{urllib.parse.quote(path)}", "PROPFIND",
                             f'<?xml version="1.0"?><d:propfind {SPACES}><d:prop>{PROPS}</d:prop></d:propfind>', depth="1")
        self._read(ask, lambda r: r["path"] != path, lambda r: (not r["dir"], r["name"].lower()), gone=path != "/")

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
        like = escape("%" + words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")

        def ask(talk):
            return cloud.dav(talk.server, talk.user, talk.password, "/remote.php/dav/", "SEARCH",
                             f'<?xml version="1.0"?><d:searchrequest {SPACES}><d:basicsearch><d:select><d:prop>{PROPS}</d:prop></d:select>'
                             f'<d:from><d:scope><d:href>/files/{escape(urllib.parse.quote(talk.user))}</d:href><d:depth>infinity</d:depth></d:scope></d:from>'
                             f'<d:where><d:like><d:prop><d:displayname/></d:prop><d:literal>{like}</d:literal></d:like></d:where>'
                             '<d:orderby><d:order><d:prop><d:getlastmodified/></d:prop><d:descending/></d:order></d:orderby>'
                             f'<d:limit><d:nresults>{FOUND}</d:nresults></d:limit></d:basicsearch></d:searchrequest>', content_type="text/xml; charset=utf-8")
        self._read(ask, lambda r: r["path"] != "/", lambda r: -r["at"], where=True)

    def _read(self, ask, keep, order, gone=False, where=False):
        talk = self.library.talk()
        self._turn += 1
        turn, self._list, self._loading, self._problem = self._turn, [], talk is not None, talk is None
        self.changed.emit()
        if talk is None:
            return

        def work():
            status, raw = ask(talk)
            return status, sorted(filter(keep, rows(raw, talk.user)), key=order) if status == 207 else []

        def then(result):
            if turn != self._turn:         # another folder or other words since
                return
            status, found = result if isinstance(result, tuple) else (0, [])
            if status == 404 and gone:     # the folder of the last time is no longer there
                self.browse("/")
                return
            self._list = [dict(r, icon="folder" if r["dir"] else ICON_OF.get(r["name"].rpartition(".")[2].lower(), "document"),
                               about=self._about(r, where)) for r in found]
            self._loading, self._problem = False, status != 207
            self.changed.emit()
        self.library._bg(work, then)

    def _about(self, r, where):
        """« Projets · 2,4 Mo · 12 décembre »"""
        parts = [posixpath.dirname(r["path"]).strip("/") if where else "", "" if r["dir"] else self._size(r["size"]), self._day(r["at"])]
        return " · ".join(p for p in parts if p)

    def _size(self, n):
        units = self.app.t["pk_units"].split(",")
        i, value = 0, float(n)
        while value >= 1000 and i < len(units) - 1:
            value, i = value / 1000, i + 1
        text = f"{value:.0f}" if i == 0 or value >= 10 else f"{value:.1f}"
        return (text if self.app.t["pk_units"].startswith("B,") else text.replace(".", ",")) + " " + units[i]

    def _day(self, at):
        if not at:
            return ""
        d, months = datetime.datetime.fromtimestamp(at), self.app.t["tg_months"].split(",")
        return self.app.t["pk_day"].replace("%1", str(d.day)).replace("%2", months[d.month - 1]) + ("" if d.year == datetime.date.today().year else f" {d.year}")

    # ---- the notes -----------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=notesChanged)
    def notes(self):
        """{list: [{id, title, path, about, words}], state: loading, ready, none (no Notes in this cloud), problem}"""
        return {"list": self._notes, "state": self._notes_state}

    @Slot()
    def loadNotes(self):
        talk = self.library.talk()
        self._notes_state = "loading" if talk is not None else "problem"
        self.notesChanged.emit()
        if talk is None:
            return

        def then(result):
            if talk is not self.library.talk():
                return
            status, data = result if isinstance(result, tuple) else (0, None)
            if status != 200 or not isinstance(data, list):
                self._notes_state = "none" if status == 404 else "problem"
            else:
                found = [n for n in data if isinstance(n, dict) and n.get("internalPath")]
                found.sort(key=lambda n: -int(n.get("modified") or 0))
                self._notes = [{"id": int(n.get("id") or 0), "title": n.get("title") or posixpath.basename(n["internalPath"]), "path": n["internalPath"],
                                "about": " · ".join(p for p in (n.get("category") or "", self._day(int(n.get("modified") or 0))) if p),
                                "words": f"{n.get('title') or ''} {n.get('category') or ''}".lower()} for n in found]
                self._notes_state = "ready"
            self.notesChanged.emit()
        self.library._bg(talk.notes_list, then)

    # ---- into the conversation -----------------------------------------------------------------------------
    @Slot("QVariantList", int, "QVariantMap")
    def share(self, paths, rights, data):
        """rights: 0 as the cloud gives, 1 to read, 3 to write. data: {thread, reply, silent}; the message answered goes with
        the first. One by one, in the order chosen; what could not be shared is said by its name."""
        talk, token = self.library.talk(), self.library.current
        paths = [str(p) for p in paths]
        if talk is None or not token or self._busy or not paths:
            return
        thread, reply = int(data.get("thread") or 0), int(data.get("reply") or 0)
        reply_token = self.library._private_token(reply, token)
        meta = {"threadId": thread} if thread else {}
        if data.get("silent"):
            meta["silent"] = True
        self._busy = True
        self.changed.emit()

        def work():
            refused = []
            for i, path in enumerate(paths):
                status, _ = talk.share_file(token, path, reply if i == 0 else 0, meta=meta, reply_token=reply_token if i == 0 else "",
                                            permissions=rights | 16 if rights else 0)
                if status not in (200, 201):
                    refused.append((status, posixpath.basename(path)))
                    if status == 0:        # no network: the others would fail too
                        break
            return refused, i + 1 - len(refused)

        def then(result):
            self._busy = False
            self.changed.emit()
            refused, done = result if isinstance(result, tuple) else ([(0, "")], 0)
            if done and token == self.library.current and self.library._detached and not thread:
                self.library.toLatest()
            if not refused:
                self.shared.emit(token, thread)
            elif any(s == 0 for s, _ in refused):
                self.together._trouble((0, None), "pk_failed")
            else:
                names = ", ".join(f"« {n} »" if self.app.t["pk_units"].startswith("o,") else n for _, n in refused)
                self.together.failed.emit(self.app.t["pk_shared_already" if all(s == 403 for s, _ in refused) else "pk_failed"].replace("%1", names))
                if done:
                    self.shared.emit(token, thread)
        self.library._bg(work, then)
