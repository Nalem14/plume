"""The projects of the Work mode, as Claude and ChatGPT have them: a name, instructions that apply to each of its
conversations, a folder for its files (in the Drive, seen from everywhere, or on this computer) and its conversations
grouped under it. Kept by the cloud (orneos app, OrnisProjects: the same in every Plume, Orneos OS and the cloud), with
a copy here for offline use. A question asked in a project ends with « (Projet: <id>) »: the agent reads the project
at each question (its instructions, its folder, what its other conversations were about). Nothing waits for the cloud:
a change shows at once, a refusal comes back as a toast.

With them, the sections of the Chat list: a name and nothing more (never read by the agent), to sort conversations
into groups that fold (sections, placed: {session id: section id}). A conversation lives in one place: a project,
a section or the days. Folded or not is this computer's choice (pref sections_folded).
"""
import json
import platform
import shutil
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, Property, QSysInfo, QTimer, QUrl, Signal, Slot

import system
from ornis_chat import Chat as Client, Error
from ornis_core.chat import _when

CACHE = system.DATA / "ornis-projects.json"
MAX_FILES = 200
RETRY = 60_000                 # a change made offline is sent again this often (and at the next start)


def _host() -> str:
    """This computer, so that a project's folder on it is not looked for on another one."""
    raw = bytes(QSysInfo.machineUniqueId()).decode(errors="ignore").strip()
    return (raw or platform.node() or "here")[:64]


def _local(raw: str) -> str:
    raw = str(raw or "").strip()
    return QUrl(raw).toLocalFile() if raw.startswith("file://") else raw


def _free(folder: Path, name: str) -> Path:
    """name in folder, or « name (2) »: a file added never replaces another one of the same name."""
    path, n = folder / name, 2
    while path.exists():
        path = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return path


class Projects(QObject):
    changed = Signal()
    filesChanged = Signal()
    toast = Signal(str)
    _loaded = Signal(object, str)         # data from the cloud (or None), the account it belongs to
    _pushed = Signal(object, int, str, int)   # what the cloud saved (or None), its code, the account, the change sent
    _listed = Signal(str, object, str)    # project id, files, problem
    _refresh = Signal()

    def __init__(self, app, chat):
        super().__init__()
        self._app = app
        self._chat = chat
        self._t = app.t
        self._host = _host()
        self._data = {"projects": [], "sessions": {}, "sections": [], "placed": {}}
        self._account = ""
        self._base = None                       # the cloud's list when last read: sent with a change, so it can merge
        self._dirty = False                     # something to send, kept in the copy too
        self._sending, self._rev = False, 0
        self._opened = ""
        self._files, self._files_state = [], ""
        self._save = QTimer(self, singleShot=True, interval=400, timeout=self._push)
        self._loaded.connect(self._on_loaded)
        self._pushed.connect(self._on_pushed)
        self._listed.connect(self._on_listed)
        self._refresh.connect(self.refreshFiles)
        app.accountChanged.connect(self.reload)
        chat.changed.connect(self.changed)      # counts and last activity follow the conversations
        self.reload()

    # ---- the cloud, and the copy here ------------------------------------------------------------------------
    def _client(self):
        account = self._app.account()
        return Client(*account) if account else None

    def _key(self):
        account = self._app.account()
        return f"{account[1]}@{account[0]}" if account else ""

    @Slot()
    def reload(self):
        key = self._key()
        if key != self._account:                # another account: its own projects, never the previous one's
            self._account, self._opened = key, ""
            self._data, self._base, self._dirty = self._read_cache(key)
            self._rev += 1
            self.changed.emit()
        client = self._client()
        if not client:
            return
        if self._dirty:                         # changed offline: sent first (the cloud merges), never overwritten
            self._push()
            return

        def work():
            try:
                self._loaded.emit(client.projects(), key)
            except Error:
                self._loaded.emit(None, key)
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _tidy(data) -> dict:
        data = data if isinstance(data, dict) else {}
        return {"projects": [p for p in data.get("projects") or [] if isinstance(p, dict)],
                "sessions": {str(k): str(v) for k, v in (data.get("sessions") or {}).items()},
                "sections": [s for s in data.get("sections") or [] if isinstance(s, dict) and s.get("id")],
                "placed": {str(k): str(v) for k, v in (data.get("placed") or {}).items()}}

    def _read_cache(self, key):
        """(the list, the cloud's when last read, something of it still to send)"""
        try:
            data = json.loads(CACHE.read_text(encoding="utf-8")).get(key) or {}
            mine = self._tidy(data)
        except (OSError, ValueError, AttributeError):
            return self._tidy({}), None, False
        dirty = bool(data.get("dirty"))
        base = self._tidy(data["base"]) if isinstance(data.get("base"), dict) else None if dirty else json.loads(json.dumps(mine))
        return mine, base, dirty

    def _write_cache(self, key="", data=None):
        try:
            all_ = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
        except (OSError, ValueError):
            all_ = {}
        if not isinstance(all_, dict):
            all_ = {}
        if key:
            all_[key] = data
        else:
            all_[self._account] = dict(self._data, dirty=True, base=self._base) if self._dirty else self._data
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE.with_suffix(".tmp")
            tmp.write_text(json.dumps(all_, ensure_ascii=False), encoding="utf-8")
            tmp.replace(CACHE)
        except OSError:
            pass

    def _on_loaded(self, data, key):
        if key != self._account:
            return
        if data is not None and not self._dirty:
            self._take(data)
        self._migrate()
        self.changed.emit()

    def _take(self, data):
        """What the cloud has now: the list here, and what the next change is compared with."""
        self._data, self._base, self._dirty = data, json.loads(json.dumps(data)), False
        self._write_cache()

    def _migrate(self):
        """Once: the folders the conversations of this computer were tied to (before projects) become projects."""
        if self._app.pref("projects_migrated"):
            return
        self._app.setPref("projects_migrated", True)
        mapping = dict(self._app.pref("session_workspaces") or {})
        by_folder = {}
        for sid, path in mapping.items():
            if path and sid not in self._data["sessions"]:
                by_folder.setdefault(str(path), []).append(str(sid))
        known = {p["folder"].get("path") for p in self._data["projects"] if p.get("folder", {}).get("kind") == "local"}
        for path, sids in by_folder.items():
            if path in known:
                continue
            pid = self._new(Path(path).name or path, "local", path, "")
            for sid in sids:
                self._data["sessions"][sid] = pid
        if by_folder:
            self._changed_here()

    def _changed_here(self):
        self._dirty = True
        self._rev += 1
        self._write_cache()
        self.changed.emit()
        self._save.start(400)

    def _push(self):
        client = self._client()
        if not client or not self._dirty or self._sending:
            return
        self._sending = True
        data, base, key, rev = json.loads(json.dumps(self._data)), self._base, self._account, self._rev

        def work():
            try:
                self._pushed.emit(client.set_projects(data["projects"], data["sessions"], data["sections"], data["placed"], base),
                                  200, key, rev)
            except Error as error:
                self._pushed.emit(None, int(error.code or 0), key, rev)
            except Exception:  # noqa: BLE001 - always an answer: else nothing would be sent any more
                self._pushed.emit(None, 0, key, rev)
        threading.Thread(target=work, daemon=True).start()

    def _on_pushed(self, saved, code, key, rev):
        self._sending = False
        if key != self._account:                 # another account since: what was sent is safe, its copy says so
            if saved is not None:
                self._write_cache(key, saved)
            self._save.start(400)
            return
        if saved is not None:
            if rev == self._rev:
                self._take(saved)                # with what another device changed meanwhile
                self.changed.emit()
                self._chat.changed.emit()
            else:
                self._save.start(400)            # changed again while it was sent: compared with the same base
        elif 400 <= code < 500 and code not in (401, 408, 423, 429):
            self.toast.emit(self._t["project_save_failed"])
            self._dirty = False                  # refused: what the cloud has comes back
            self._write_cache()
            self.reload()
        else:
            self._save.start(RETRY)              # offline, or the cloud is busy: kept here, sent again

    # ---- the list --------------------------------------------------------------------------------------------
    def _find(self, pid):
        return next((p for p in self._data["projects"] if p.get("id") == pid), None)

    def _row(self, p, rows):
        folder = p.get("folder") or {}
        kind, path = folder.get("kind") or "", folder.get("path") or ""
        here = kind == "local" and folder.get("host") == self._host and Path(path).is_dir()
        mine = [s for s in rows if s.get("project") == p["id"]]
        last = max([int(s.get("timestamp") or 0) for s in mine] + [int(p.get("created") or 0)])
        if kind == "drive":
            sub = self._t["project_in_drive"].replace("%1", path)
        elif kind == "local":
            try:
                shown = "~/" + str(Path(path).relative_to(Path.home()))
            except ValueError:
                shown = path
            sub = shown if folder.get("host") == self._host else self._t["project_other_computer"].replace("%1", folder.get("hostName") or "?")
        else:
            sub = ""
        return dict(p, initial=(p["name"][:1] or "?").upper(), count=len(mine), last=last,
                    when=_when(last, self._app.lang) if last else "", folderSub=sub, folderHere=here,
                    folderName=Path(path).name if path else "", folderMissing=kind == "local" and folder.get("host") == self._host and not here)

    @Property("QVariantList", notify=changed)
    def items(self):
        rows = self._chat.allSessions
        out = [self._row(p, rows) for p in self._data["projects"]]
        out.sort(key=lambda r: -r["last"])
        return out

    @Property("QVariantMap", notify=changed)
    def current(self):
        """The open project's page (empty when none is open)."""
        p = self._find(self._opened)
        return self._row(p, self._chat.allSessions) if p else {}

    @Property(str, notify=changed)
    def opened(self):
        return self._opened

    def projectOf(self, session_id) -> str:
        return self._data["sessions"].get(str(session_id or ""), "")

    def name(self, pid) -> str:
        p = self._find(pid)
        return p["name"] if p else ""

    def local_folder(self, session_id="", pid="") -> str:
        """The folder of the project on this computer (the workspace of its conversations), else ""."""
        p = self._find(pid or self.projectOf(session_id))
        folder = (p or {}).get("folder") or {}
        if folder.get("kind") == "local" and folder.get("host") == self._host and Path(folder.get("path") or "").is_dir():
            return folder["path"]
        return ""

    # ---- making and changing them ----------------------------------------------------------------------------
    def _new(self, name, kind, path, instructions):
        pid = uuid.uuid4().hex[:12]
        folder = {"kind": kind if kind in ("drive", "local") and path else "", "path": path if kind in ("drive", "local") else "",
                  "host": self._host if kind == "local" else "", "hostName": platform.node()[:80] if kind == "local" else ""}
        self._data["projects"].insert(0, {"id": pid, "name": str(name).strip()[:60], "tone": sum(map(ord, pid)) % 6,
                                          "instructions": str(instructions or "").strip()[:4000], "folder": folder,
                                          "memory": True, "created": int(time.time())})
        return pid

    @Slot(str, str, str, str, result=str)
    def create(self, name, kind, path, instructions):
        """A new project: in the Drive, its folder is made if it does not exist (/Projets/<name> by default)."""
        name = str(name or "").strip() or self._t["project_untitled"]
        path = _local(path) if kind == "local" else str(path or "").strip()
        if kind == "drive" and not path:
            path = "/" + self._t["project_drive_root"] + "/" + name.replace("/", "-")
        pid = self._new(name, kind, path, instructions)
        self._changed_here()
        if kind == "drive":
            self._make_drive_folder(path)
        self.open(pid)
        return pid

    def _make_drive_folder(self, path):
        client = self._client()
        if not client:
            return

        def work():
            try:
                client.make_folder(path)
            except Error as error:
                if error.code:
                    self.toast.emit(self._t["project_folder_failed"])
        threading.Thread(target=work, daemon=True).start()

    @Slot(str, str, "QVariant")
    def update(self, pid, key, value):
        """name, instructions, memory or tone."""
        p = self._find(pid)
        if not p or key not in ("name", "instructions", "memory", "tone"):
            return
        value = value.toVariant() if hasattr(value, "toVariant") else value
        if key == "name":
            value = str(value or "").strip()[:60] or p["name"]
        elif key == "instructions":
            value = str(value or "").strip()[:4000]
        elif key == "memory":
            value = bool(value)
        else:
            value = max(0, min(5, int(value or 0)))
        if p.get(key) != value:
            p[key] = value
            self._changed_here()

    @Slot(str, str, str)
    def setFolder(self, pid, kind, path):
        """Where its files are: a Drive folder, a folder of this computer, or none."""
        p = self._find(pid)
        if not p:
            return
        path = _local(path) if kind == "local" else str(path or "").strip()
        p["folder"] = {"kind": kind if kind in ("drive", "local") and path else "", "path": path,
                       "host": self._host if kind == "local" else "", "hostName": platform.node()[:80] if kind == "local" else ""}
        self._changed_here()
        if kind == "drive" and path:
            self._make_drive_folder(path)
        if self._chat.project == pid:
            self._chat.projectFolderChanged()
        if pid == self._opened:
            self.refreshFiles()

    @Slot(str)
    def remove(self, pid):
        """The project goes; its conversations stay, out of any project (as in the other assistants)."""
        if not self._find(pid):
            return
        self._data["projects"] = [p for p in self._data["projects"] if p.get("id") != pid]
        self._data["sessions"] = {s: v for s, v in self._data["sessions"].items() if v != pid}
        if self._opened == pid:
            self._opened = ""
        self._changed_here()
        self._chat.changed.emit()

    @Slot(str, str)
    def assign(self, session_id, pid):
        """A conversation into a project ("" : out of any)."""
        sid = str(session_id or "")
        if not sid:
            return
        if pid and self._find(pid):
            if self._data["sessions"].get(sid) == pid:
                return
            self._data["sessions"][sid] = pid
            self._data["placed"].pop(sid, None)          # one place: a project or a section
        elif sid in self._data["sessions"]:
            del self._data["sessions"][sid]
        else:
            return
        self._changed_here()
        self._chat.changed.emit()
        if sid == self._chat.current:
            self._chat.projectFolderChanged()

    # ---- the sections of the Chat list -------------------------------------------------------------------------
    def _section(self, sec_id):
        return next((s for s in self._data["sections"] if s.get("id") == sec_id), None)

    def sectionOf(self, session_id) -> str:
        sid = str(session_id)
        sec = self._data["placed"].get(sid, "")
        return sec if sec and self._section(sec) and not self._find(self._data["sessions"].get(sid, "")) else ""

    @Property("QVariantList", notify=changed)
    def sections(self):
        """In the user's order: {id, name, folded, count, unread, sessions: the list's rows placed there}."""
        folded = set(self._app.pref("sections_folded") or [])
        rows = self._chat.placedRows
        out = []
        for sec in self._data["sections"]:
            mine = [r for r in rows if r.get("section") == sec["id"]]
            out.append({"id": sec["id"], "name": sec.get("name") or "", "folded": sec["id"] in folded,
                        "count": len(mine), "unread": sum(1 for r in mine if r.get("unread")), "sessions": mine})
        return out

    @Slot(str, str, result=str)
    def createSection(self, name, session_id=""):
        """A new section, last in the list; the conversation the menu was opened on goes into it."""
        name = " ".join(str(name or "").split())[:60] or self._t["section_untitled"]
        sec_id = uuid.uuid4().hex[:12]
        self._data["sections"].append({"id": sec_id, "name": name})
        if session_id:
            self._place(str(session_id), sec_id)
        self._changed_here()
        self._chat.changed.emit()
        return sec_id

    @Slot(str, str)
    def renameSection(self, sec_id, name):
        sec, name = self._section(sec_id), " ".join(str(name or "").split())[:60]
        if not sec or not name or sec.get("name") == name:
            return
        sec["name"] = name
        self._changed_here()

    @Slot(str)
    def removeSection(self, sec_id):
        """The section goes; its conversations go back to the days (none is deleted)."""
        if not self._section(sec_id):
            return
        self._data["sections"] = [s for s in self._data["sections"] if s.get("id") != sec_id]
        self._data["placed"] = {k: v for k, v in self._data["placed"].items() if v != sec_id}
        self._changed_here()
        self._chat.changed.emit()

    @Slot(str, int)
    def moveSection(self, sec_id, delta):
        """Up (-1) or down (+1) among the sections."""
        secs = self._data["sections"]
        i = next((n for n, s in enumerate(secs) if s.get("id") == sec_id), -1)
        j = i + int(delta)
        if i < 0 or not 0 <= j < len(secs):
            return
        secs[i], secs[j] = secs[j], secs[i]
        self._changed_here()

    @Slot(str)
    def toggleSection(self, sec_id):
        folded = [f for f in (self._app.pref("sections_folded") or []) if self._section(f)]
        folded = [f for f in folded if f != sec_id] if sec_id in folded else folded + [sec_id]
        self._app.setPref("sections_folded", folded)
        self.changed.emit()

    def _place(self, sid, sec_id):
        if sec_id and self._section(sec_id):
            self._data["placed"][sid] = sec_id
            self._data["sessions"].pop(sid, None)        # one place: out of its project
        else:
            self._data["placed"].pop(sid, None)

    @Slot(str, str)
    def place(self, session_id, sec_id):
        """A conversation into a section ("": back to the days)."""
        sid = str(session_id or "")
        if not sid or self._data["placed"].get(sid, "") == (sec_id if self._section(sec_id) else ""):
            return
        was_project = sid in self._data["sessions"]
        self._place(sid, sec_id)
        self._changed_here()
        self._chat.changed.emit()
        if was_project and sid == self._chat.current:
            self._chat.projectFolderChanged()

    # ---- the project's page ----------------------------------------------------------------------------------
    @Slot(str)
    def open(self, pid):
        self._opened = pid if self._find(pid) else ""
        self._files, self._files_state = [], ""
        self.changed.emit()
        self.filesChanged.emit()
        if self._opened:
            self.refreshFiles()

    @Slot()
    def close(self):
        self.open("")

    @Slot(str)
    def newChat(self, pid):
        """A new conversation in the project: its instructions and folder go with each question."""
        self._chat.newChatInProject(pid if self._find(pid) else "")

    @Property("QVariantList", notify=filesChanged)
    def files(self):
        return self._files

    @Property(str, notify=filesChanged)
    def filesState(self):
        return self._files_state

    @Slot()
    def refreshFiles(self):
        p = self._find(self._opened)
        folder = (p or {}).get("folder") or {}
        kind, path, pid = folder.get("kind"), folder.get("path") or "", self._opened
        if not p or not kind:
            self._files, self._files_state = [], ""
            self.filesChanged.emit()
            return
        self._files_state = "loading"
        self.filesChanged.emit()
        if kind == "local":
            if folder.get("host") != self._host:
                self._listed.emit(pid, [], "elsewhere")
                return
            try:
                rows = [{"name": e.name, "path": str(e), "folder": e.is_dir(), "size": e.stat().st_size if e.is_file() else 0}
                        for e in Path(path).iterdir() if not e.name.startswith(".")]
            except OSError:
                self._listed.emit(pid, [], "missing")
                return
            rows.sort(key=lambda r: (not r["folder"], r["name"].lower()))
            self._listed.emit(pid, rows[:MAX_FILES], "")
            return
        client = self._client()
        if not client:
            self._listed.emit(pid, [], "offline")
            return

        def work():
            try:
                rows = client.folder(path)
                self._listed.emit(pid, [{"name": r["name"], "path": r["path"], "folder": r["folder"], "size": r["size"],
                                         "file_id": r["file_id"]} for r in rows][:MAX_FILES], "")
            except Error as error:
                if error.code == 404:              # the folder went away: made again, empty
                    self._make_drive_folder(path)
                    self._listed.emit(pid, [], "")
                else:
                    self._listed.emit(pid, [], "offline" if error.code == 0 else "failed")
        threading.Thread(target=work, daemon=True).start()

    def _on_listed(self, pid, rows, problem):
        if pid != self._opened:
            return
        self._files, self._files_state = list(rows), problem
        self.filesChanged.emit()

    @Slot("QVariantList")
    def addFiles(self, urls):
        """Files dropped on the project's page (or chosen): copied into its folder, in the Drive or here."""
        p = self._find(self._opened)
        folder = (p or {}).get("folder") or {}
        paths = [Path(_local(u.toString() if hasattr(u, "toString") else u)) for u in urls]
        paths = [x for x in paths if x.is_file()]
        if not p or not paths:
            return
        if not folder.get("kind"):
            self.toast.emit(self._t["project_no_folder"])
            return
        if folder["kind"] == "local":
            if folder.get("host") != self._host:
                self.toast.emit(self._t["project_other_computer"].replace("%1", folder.get("hostName") or "?"))
                return
            for src in paths:
                if src.parent.resolve() == Path(folder["path"]).resolve():
                    continue                        # dropped from the project's own folder: it is there
                try:
                    shutil.copy2(src, _free(Path(folder["path"]), src.name))
                except OSError:
                    self.toast.emit(self._t["project_add_failed"].replace("%1", src.name))
            self.refreshFiles()
            return
        client, base = self._client(), folder["path"].rstrip("/")
        if not client:
            self.toast.emit(self._t["failed_offline"])
            return
        # shown at once; the Drive follows
        self._files = self._files + [{"name": x.name, "path": base + "/" + x.name, "folder": False, "size": x.stat().st_size,
                                      "file_id": ""} for x in paths if not any(f["name"] == x.name for f in self._files)]
        self.filesChanged.emit()

        def work():
            for src in paths:
                try:
                    client.put_file(base + "/" + src.name, src.read_bytes())
                except (Error, OSError):
                    self.toast.emit(self._t["project_add_failed"].replace("%1", src.name))
            self._refresh.emit()
        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def openFolder(self, pid):
        """The folder in the Files app of the cloud (Drive) or of the computer."""
        p = self._find(pid or self._opened)
        folder = (p or {}).get("folder") or {}
        if folder.get("kind") == "drive":
            self._app.openCloud("/apps/files/?dir=" + QUrl.toPercentEncoding(folder["path"], b"/").data().decode())
        elif folder.get("kind") == "local" and folder.get("host") == self._host:
            self._app.openFolder(folder["path"])

    @Slot("QVariantMap")
    def openFile(self, row):
        p = self._find(self._opened)
        folder = (p or {}).get("folder") or {}
        if folder.get("kind") == "local":
            system.open_url(QUrl.fromLocalFile(row.get("path") or "").toString())
        elif row.get("file_id"):
            self._app.openCloud(f"/f/{row['file_id']}")
