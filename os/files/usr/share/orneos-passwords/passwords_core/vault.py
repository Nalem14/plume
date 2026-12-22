"""The passwords of the account, offline first: the cloud's copy, the changes not sent yet, and their merge.

Everything is kept in one encrypted file (core.secure). A change is written there at once and shows at once;
it goes to the cloud on the next sync (right away when online, else when the network comes back). Entries,
folders and tags go through the same queue, in the order they were made (a folder before what is put in it).
Pending changes are kept per object, with the fields that changed and the revision they started from:

- the cloud has not moved: the object is sent as is;
- the cloud changed it meanwhile (409 "outdated revision"): the cloud's version is taken, with the fields
  changed here on top. A field changed on both sides keeps the value from here; the cloud's goes into the
  entry's history (the Passwords app keeps every revision), so nothing is lost;
- the cloud no longer has it: an entry is created again, rather than losing what was typed (a star or a move
  alone does not bring it back); a folder or a tag deleted elsewhere stays deleted;
- the cloud stumbles on one object (500, 507, locked): that one waits, the others go on and the reading too;
- the cloud refuses a new entry: it stays here, marked as waiting, and is tried again when changed or next time.

A creation whose answer never came may have reached the cloud: before it is sent again, the cloud's entries are
looked at, and the one just like it is taken.

A folder in the trash takes what it holds along: the cloud then stops listing its entries and subfolders
("suspended") until it is restored; live() gives the same view here at once.

Pure Python (no Qt): the window runs it on a worker thread; every method holding state takes the lock.
"""
import copy
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from passwords_core import secure
from passwords_core.api import ApiError, LIGHT, ROOT_FOLDER

FIELDS = ("label", "username", "password", "url", "notes", "customFields", "folder", "tags", "favorite")
GROUP_FIELDS = {"folder": ("label", "parent", "favorite"), "tag": ("label", "color", "favorite")}
VERSION = 1
TYPED = {"label", "username", "password", "url", "notes", "customFields"}     # what a person wrote
MANY = 40               # more changes than this to send (an import): the file is not written after each one
FEW = 12                # entries changed elsewhere, up to this many: read one by one rather than everything again


def normalize(raw):
    """An entry as kept here, from an API object. None for one this app cannot read (client-side encrypted)."""
    if not isinstance(raw, dict) or not raw.get("id"):
        return None
    if (raw.get("cseType") or "none") != "none":
        return None
    fields = raw.get("customFields")
    if isinstance(fields, str):
        try:
            fields = json.loads(fields or "[]")
        except json.JSONDecodeError:
            fields = []
    # the "data" fields (kept by other apps) are not shown, but they stay: a save sends every field back
    fields = [{"label": str(f.get("label") or ""), "type": str(f.get("type") or "text"), "value": str(f.get("value") or "")}
              for f in (fields or []) if isinstance(f, dict)]
    tags = [t if isinstance(t, str) else t.get("id") for t in (raw.get("tags") or []) if t]
    return {
        "id": raw["id"], "revision": raw.get("revision") or "", "label": raw.get("label") or "",
        "username": raw.get("username") or "", "password": raw.get("password") or "", "url": raw.get("url") or "",
        "notes": raw.get("notes") or "", "customFields": fields, "folder": raw.get("folder") or "",
        "tags": [t for t in tags if t], "favorite": bool(raw.get("favorite")), "trashed": bool(raw.get("trashed")),
        "created": int(raw.get("created") or 0), "updated": int(raw.get("updated") or 0),
        "edited": int(raw.get("edited") or 0), "status": int(raw.get("status") or 0),
        "statusCode": raw.get("statusCode") or "", "share": raw.get("share") or "", "shared": bool(raw.get("shared")),
        "editable": raw.get("editable", True) is not False, "hidden": bool(raw.get("hidden")),
    }


def normalize_group(what, raw):
    """A folder or a tag as kept here. None for one hidden or not readable."""
    if not isinstance(raw, dict) or not raw.get("id") or raw.get("hidden") or (raw.get("cseType") or "none") != "none":
        return None
    parent = raw.get("parent")
    group = {"id": raw["id"], "label": raw.get("label") or "", "trashed": bool(raw.get("trashed")), "revision": raw.get("revision") or "",
             "favorite": bool(raw.get("favorite")), "updated": int(raw.get("updated") or 0)}
    if what == "folder":
        group["parent"] = (parent.get("id") if isinstance(parent, dict) else parent) or ROOT_FOLDER
    else:
        group["color"] = raw.get("color") or ""
    return group


def normalize_share(raw):
    password = raw.get("password")
    return {"id": raw["id"], "password": password if isinstance(password, str) else (password or {}).get("id"),
            "owner": (raw.get("owner") or {}), "receiver": (raw.get("receiver") or {}), "editable": bool(raw.get("editable")),
            "shareable": bool(raw.get("shareable")), "expires": int(raw.get("expires") or 0)}


def transient(error):
    """The cloud's trouble with one object, not a refusal: it will pass, or not, but nothing else has to wait."""
    return error.status in (423, 500, 507)


def what_of(op):
    return op.get("what") or "entry"


class Vault:
    def __init__(self, user, path=None):
        self.user = user
        self.path = path
        self.lock = threading.RLock()
        self.server = {}           # id → entry, as the cloud has it
        self.folders = {}          # id → folder, as the cloud has it (the trash included)
        self.tags = {}
        self.shares = []
        self.pending = []          # [{seq, what, kind, id, base, fields, entry}]
        self.aliases = {}          # an id given here → the cloud's, once it has one (this run only)
        self.synced_at = 0
        self.unreadable = 0        # entries protected by a master password (client-side encryption)
        self.cse = False
        self._seq = 0
        self._flying = 0           # the change on its way right now (its seq): undone, it needs its opposite sent
        self._flying_id = ("", "")  # …and the object it is about
        self._hidden = {}          # entries another app hides: id → revision, not to read them again each time
        self._reread = False       # a tag came back or went for good: the entries' revisions do not say so
        self._touched = set()      # sent by us: the cloud's own facts (leaked, shared) still to read
        self._full_at = 0.0        # when everything was last read (monotonic)
        self.loaded = False
        self.closed = False        # signed out: a sync still running must not write the file again
        self._waiting = False      # the file is there but its key could not be read (wallet closed)
        self._saved_at = 0.0
        self._cloud = None         # the cloud's entries, read once per push to find what already got there

    def close(self):
        with self.lock:
            self.closed = True

    # ---- disk ------------------------------------------------------------------------------------------------
    def load(self):
        try:
            data = secure.load(self.user, self.path)
        except secure.Locked:
            self._waiting, data = True, None
        with self.lock:
            if data and data.get("version") == VERSION and data.get("user") == self.user:
                self.server = data.get("server") or {}
                self.folders = {k: {"id": k, "label": "", **v} for k, v in (data.get("folders") or {}).items() if isinstance(v, dict)}
                self.tags = {k: {"id": k, "label": "", **v} for k, v in (data.get("tags") or {}).items() if isinstance(v, dict)}
                self.shares = data.get("shares") or []
                self.pending = data.get("pending") or []
                self.synced_at = int(data.get("synced_at") or 0)
                self.unreadable = int(data.get("unreadable") or 0)
                self.cse = bool(data.get("cse"))
                self._seq = max([op["seq"] for op in self.pending] + [0])
                for op in self.pending:
                    self._again(op)
                self.loaded = True
            return self.loaded

    @staticmethod
    def _again(op):
        """A change found in the file: a refused one gets another chance; a creation may have left just before the end."""
        op.pop("refused", None)
        if op["kind"] == "save" and op["id"].startswith("local-"):
            op["sent"] = True

    def _recover(self):
        """The wallet was closed at start and opens now: what waited in the file goes first, or writing would lose it."""
        try:
            data = secure.load(self.user, self.path)
        except secure.Locked:
            return False
        self._waiting = False
        if data and data.get("version") == VERSION and data.get("user") == self.user:
            old = data.get("pending") or []
            for op in old:
                self._again(op)
            top = max([op["seq"] for op in old] + [0])
            for op in old:                         # before the ones made since, one of which may be on its way
                op["seq"] -= top + 1
            self.pending = old + self.pending
        return True

    def save(self):
        with self.lock:
            if self.closed or (self._waiting and not self._recover()):
                return False
            self._saved_at = time.monotonic()
            payload = {"version": VERSION, "user": self.user, "server": self.server, "folders": self.folders,
                       "tags": self.tags, "shares": self.shares, "pending": self.pending,
                       "synced_at": self.synced_at, "unreadable": self.unreadable, "cse": self.cse}
            return secure.save(self.user, payload, self.path)

    def _store(self, what):
        return {"entry": self.server, "folder": self.folders, "tag": self.tags}[what]

    def real(self, object_id):
        """The id an object has now: one made here gets another once it is in the cloud."""
        return self.aliases.get(object_id, object_id)

    # ---- what the window shows -----------------------------------------------------------------------------
    def view(self, what="entry"):
        """id → object: the cloud's copy with the pending changes applied ("pending": True on those)."""
        with self.lock:
            out = {k: dict(v) for k, v in self._store(what).items()}
            for op in self.pending:
                if what_of(op) != what:
                    continue
                object_id = op["id"]
                if op["kind"] == "save":
                    base = out.get(object_id)
                    changed = {f: copy.deepcopy(op["entry"].get(f)) for f in op["fields"]}
                    merged = {**base, **changed} if base else copy.deepcopy(op["entry"])
                    merged["pending"] = True
                    if base and op["entry"].get("updated"):
                        merged["updated"] = op["entry"]["updated"]
                    if op.get("refused"):
                        merged["refused"] = True
                    if base and what == "entry" and "password" in op["fields"]:
                        merged["edited"] = op["entry"].get("edited") or merged.get("edited")
                        merged["status"], merged["statusCode"] = 0, ""     # what was said is about the old one
                    out[object_id] = merged
                elif object_id in out and op["kind"] in ("trash", "restore"):
                    out[object_id]["trashed"] = op["kind"] == "trash"
                    out[object_id]["pending"] = True
                elif op["kind"] == "purge":
                    out.pop(object_id, None)
            return out

    def entries(self):
        return self.view("entry")

    def entry(self, entry_id):
        return self.entries().get(self.real(entry_id))

    @staticmethod
    def gone(folder_id, folders):
        """True when this folder, or one it is in, is in the trash (what it holds is then out of sight)."""
        seen = set()
        while folder_id and folder_id != ROOT_FOLDER and folder_id not in seen:
            seen.add(folder_id)
            folder = folders.get(folder_id)
            if folder is None:
                return False
            if folder.get("trashed"):
                return True
            folder_id = folder.get("parent")
        return False

    def live(self):
        """(entries, folders, tags) as shown: without what lies in a folder of the trash (it comes back with it).
        What was itself put in the trash stays listed there."""
        with self.lock:
            entries, folders, tags = self.view("entry"), self.view("folder"), self.view("tag")
        folders.pop(ROOT_FOLDER, None)
        entries = {k: e for k, e in entries.items() if e.get("trashed") or not self.gone(e.get("folder"), folders)}
        folders = {k: f for k, f in folders.items() if f.get("trashed") or not self.gone(f.get("parent"), folders)}
        return entries, folders, tags

    def pending_count(self):
        with self.lock:
            return sum(1 for op in self.pending if not op.get("refused"))

    # ---- changes made here ---------------------------------------------------------------------------------
    def _next(self):
        self._seq += 1
        return self._seq

    def save_entry(self, entry, fields=None, write=True):
        """Create (no id) or change an entry. fields: the ones that changed (all of them by default).
        Returns the entry's id (a local one until the cloud gives its own)."""
        return self._save("entry", entry, fields, write)

    def save_group(self, what, group, fields=None, write=True):
        """Create (no id) or change a folder or a tag (what: "folder" | "tag")."""
        return self._save(what, group, fields, write)

    def _save(self, what, entry, fields, write):
        allowed = FIELDS if what == "entry" else GROUP_FIELDS[what]
        with self.lock:
            entry = copy.deepcopy(dict(entry))
            entry.pop("pending", None)
            entry.pop("refused", None)
            entry_id = self.real(entry.get("id") or "")
            new = not entry_id
            if new:
                entry_id = "local-" + uuid.uuid4().hex
                entry.update({"created": int(time.time()), "trashed": False, "editable": True})
            entry["id"] = entry_id
            for key in ("folder", "parent"):             # named by an id the cloud has replaced since
                if entry.get(key):
                    entry[key] = self.real(entry[key])
            if entry.get("tags"):
                entry["tags"] = [self.real(t) for t in entry["tags"]]
            entry["updated"] = int(time.time())
            fields = [f for f in (fields or allowed) if f in allowed]
            store = self._store(what)
            mine = [] if new else [op for op in self.pending if op["kind"] == "save" and op["id"] == entry_id and what_of(op) == what]
            if what == "entry":
                waiting = mine[0]["entry"] if mine else None
                if (waiting or store.get(entry_id) or {}).get("password") != entry.get("password"):
                    entry["edited"] = int(time.time())
            if mine:
                op = mine[0]
                op["fields"] = sorted(set(op["fields"]) | set(fields))
                op["entry"] = {**op["entry"], **{f: entry.get(f) for f in fields},
                               "updated": entry["updated"], "edited": entry.get("edited", op["entry"].get("edited", 0))}
                op["seq"] = self._next()
                op.pop("refused", None)
                self._order(op)
            else:
                base = store.get(entry_id)
                # only what changed: the window may not have seen the cloud's last version of the rest
                full = {**base, **{k: entry[k] for k in (*fields, "updated", "edited") if k in entry}} if base else entry
                self.pending.append({"seq": self._next(), "what": what, "kind": "save", "id": entry_id,
                                     "base": base.get("revision") if base else None, "fields": fields, "entry": full})
            if write:
                self.save()
            return entry_id

    def _order(self, op):
        """A change merged into an older one may now name a folder or a tag made since: what is named goes first.
        Everything keeps its place but for that, and the changes of one object stay in their order."""
        left, out = list(self.pending), []
        while left:
            made = {(p["id"], i) for i, p in enumerate(left) if p["kind"] == "save" and p["id"].startswith("local-")}
            for at, p in enumerate(left):
                needs = {p["entry"].get("folder"), p["entry"].get("parent"), *(p["entry"].get("tags") or [])}
                if not any(i in needs for i, where in made if where != at) and not any(q["id"] == p["id"] for q in left[:at]):
                    break
            else:
                at = 0                         # named in a circle: as they came
            out.append(left.pop(at))
        self.pending = out

    def _queue(self, kind, ids, what="entry"):
        """One change for one object or several (a selection): the vault is written once."""
        with self.lock:
            for object_id in ids:
                self._queue_one(kind, self.real(object_id), what)
            self.save()

    def _queue_one(self, kind, object_id, what):
        mine = [op for op in self.pending if op["id"] == object_id and what_of(op) == what]
        flying = bool(self._flying) and self._flying_id == (what, object_id)
        if kind == "purge":
            never = object_id not in self._store(what) and not flying        # it never reached the cloud
            if what == "folder" and never:         # what was put in it here goes with it, as the cloud would do
                for k in [k for k, e in self.view("entry").items() if e.get("folder") == object_id]:
                    self._queue_one("purge", k, "entry")
                for k in [k for k, f in self.view("folder").items() if f.get("parent") == object_id and k != object_id]:
                    self._queue_one("purge", k, "folder")
            # its other changes have no use any more (one on its way right now keeps its place)
            self.pending = [op for op in self.pending if op not in mine or op["seq"] == self._flying]
            if never:
                return                             # nothing to send
            if any(op["kind"] == "purge" for op in mine):
                return
        if kind in ("trash", "restore"):
            opposite = "restore" if kind == "trash" else "trash"
            last = next((op for op in reversed(mine) if op["kind"] in ("trash", "restore")), None)
            if last and last["kind"] == opposite and last["seq"] != self._flying:
                self.pending.remove(last)      # trashed then restored before any sync: nothing to send
                return
            if last and last["kind"] == kind:
                return
        self.pending.append({"seq": self._next(), "what": what, "kind": kind, "id": object_id, "base": None, "fields": [], "entry": {}})

    def trash(self, *ids, what="entry"):
        self._queue("trash", ids, what)

    def restore(self, *ids, what="entry"):
        self._queue("restore", ids, what)

    def purge(self, *ids, what="entry"):
        self._queue("purge", ids, what)

    # ---- sync --------------------------------------------------------------------------------------------
    def _replace_id(self, old, new):
        """The cloud gave its id to an object made here: everything that names it follows."""
        if old == new:
            return
        self.aliases = {k: (new if v == old else v) for k, v in self.aliases.items()}
        self.aliases[old] = new
        for op in self.pending:
            if op["id"] == old:
                op["id"] = new
            self._rename_in(op["entry"], old, new)
        for entry in self.server.values():
            self._rename_in(entry, old, new)
        for folder in self.folders.values():
            self._rename_in(folder, old, new)

    @staticmethod
    def _rename_in(obj, old, new):
        for key in ("id", "folder", "parent"):
            if obj.get(key) == old:
                obj[key] = new
        if old in (obj.get("tags") or []):
            obj["tags"] = [new if t == old else t for t in obj["tags"]]

    def _done(self, op, revision=None):
        """An operation reached the cloud. If the object changed again here meanwhile (another seq), the
        operation stays, now based on the new revision."""
        with self.lock:
            for current in self.pending:
                if current["kind"] == op["kind"] and current["id"] == op["id"] and what_of(current) == what_of(op):
                    if current["seq"] == op["seq"]:
                        self.pending.remove(current)
                    elif revision:
                        current["base"] = revision
                        current.pop("sent", None)
                    break
            # an import: written every two seconds, not after each of its entries (cut short, those already sent are
            # recognised: _already)
            if len(self.pending) < MANY or time.monotonic() - self._saved_at > 2:
                self.save()

    def touch(self, entry_id):
        """What the cloud alone knows of an entry changed (shared, leaked): read it again on the next pull."""
        with self.lock:
            self._touched.add(self.real(entry_id))

    def push(self, api, report=None, progress=None):
        """Send the pending changes in order (progress() after each). Stops (ApiError 0) when the network goes. An object
        the cloud stumbles on waits, with what depends on it, and the others go; the first such error is returned.
        Refused changes are dropped (the next pull shows the cloud's version), but for a new entry, which stays here;
        both are told through report(kind, entry, error)."""
        waits, first, row = set(), None, 0
        self._cloud = None
        try:
            while True:
                with self.lock:
                    op = next((p for p in self.pending if not p.get("refused") and not self._held(p, waits)), None)
                    if op is None:
                        return first
                    op = copy.deepcopy(op)
                    self._flying, self._flying_id = op["seq"], (what_of(op), op["id"])
                    named = op.get("entry") or self._store(what_of(op)).get(op["id"]) or {}
                try:
                    if what_of(op) == "entry":
                        self._send(api, op)
                    else:
                        self._send_group(api, op)
                    row = 0
                except ApiError as error:
                    if transient(error):
                        first, row = first or error, row + 1
                        if row > 3:                       # not one object: the cloud itself is unwell
                            return first
                        waits.add(op["id"])
                        continue
                    if error.status in (0, 401, 429) or error.status > 500:
                        raise
                    self._refuse(op)
                    if report:
                        report(op["kind"], named, error)
                finally:
                    self._flying, self._flying_id = 0, ("", "")
                if progress:
                    progress()
        finally:
            self._cloud = None

    @staticmethod
    def _held(op, waits):
        """True when this change is about an object that waits, or names one the cloud does not have yet."""
        if op["id"] in waits:
            return True
        entry = op.get("entry") or {}
        named = {entry.get("folder"), entry.get("parent"), *(entry.get("tags") or [])}
        return any(i in waits and i.startswith("local-") for i in named if i)

    def _refuse(self, op):
        with self.lock:
            made = op["kind"] == "save" and op["id"].startswith("local-")
            if made and what_of(op) == "entry":          # someone typed it, maybe on a site already: never thrown away
                for p in self.pending:
                    if p["seq"] == op["seq"]:
                        p["refused"] = True
            else:
                self.pending = [p for p in self.pending if p["seq"] != op["seq"]]
                if made:
                    self.pending = [p for p in self.pending if p["id"] != op["id"]]
                    self._forget(op["id"])
            self.save()

    def _forget(self, local_id):
        """A folder or a tag the cloud refused to make: what was put in it stays, outside of it."""
        for op in self.pending:
            entry = op["entry"]
            if entry.get("folder") == local_id:
                entry["folder"] = ROOT_FOLDER
            if entry.get("parent") == local_id:
                entry["parent"] = ROOT_FOLDER
            if local_id in (entry.get("tags") or []):
                entry["tags"] = [t for t in entry["tags"] if t != local_id]

    def _send(self, api, op):
        kind, entry_id = op["kind"], op["id"]
        if kind == "save":
            entry = op["entry"]
            with self.lock:                        # a tag gone for good meanwhile: the cloud would refuse the whole change
                entry["tags"] = [t for t in entry.get("tags") or [] if t in self.tags]
            if op["base"] is None or entry_id.startswith("local-"):
                self._create(api, op, entry)
                return
            try:
                result, entry = self._update(api, op, entry)
            except ApiError as error:
                if error.status == 404 and not TYPED & set(op["fields"]):
                    with self.lock:                # deleted elsewhere: a star or a move is no reason to bring it back
                        self.server.pop(entry_id, None)
                    self._done(op)
                    return
                if error.status == 404:
                    with self.lock:                # gone from the cloud (deleted elsewhere): kept, as a new entry
                        self.server.pop(entry_id, None)
                    self._create(api, op, entry)
                    return
                else:
                    raise
            with self.lock:
                stored = {**self.server.get(entry_id, {}), **{f: entry.get(f) for f in FIELDS}}
                stored["revision"] = (result or {}).get("revision") or stored.get("revision", "")
                stored["updated"] = entry.get("updated") or stored.get("updated", 0)
                if "password" in op["fields"]:
                    stored["edited"] = entry.get("edited") or stored.get("edited", 0)
                    stored["status"], stored["statusCode"] = 0, ""
                stored.pop("pending", None)
                stored.setdefault("id", entry_id)
                self.server[entry_id] = stored
                self._touched.add(entry_id)
            self._done(op, stored["revision"])
            return
        if kind == "trash":
            current = self.server.get(entry_id)
            if current is not None and not current.get("trashed"):
                self._unless_gone(api.delete, entry_id)
                self._mark(self.server, entry_id, True)
        elif kind == "restore":
            self._unless_gone(api.restore, entry_id)
            self._mark(self.server, entry_id, False)
        elif kind == "purge":
            current = self.server.get(entry_id)
            if current is not None and not current.get("trashed"):
                self._unless_gone(api.delete, entry_id)              # first to the trash: a purge is a second delete
            self._unless_gone(api.delete, entry_id)
            with self.lock:
                self.server.pop(entry_id, None)
        self._done(op)

    @staticmethod
    def _update(api, op, entry):
        """(answer, the entry as sent). Changed in the cloud meanwhile: its version, with what changed here on top."""
        base = op["base"]
        for attempt in range(4):
            try:
                return api.update(entry, base), entry
            except ApiError as error:
                if error.status != 409 or attempt == 3:
                    raise
            fresh = normalize(api.show(op["id"]))
            if fresh is None:
                raise ApiError(409)
            entry, base = {**fresh, **{f: entry.get(f) for f in op["fields"]}}, fresh["revision"]

    @staticmethod
    def _unless_gone(call, *args):
        try:
            return call(*args)
        except ApiError as error:
            if error.status != 404:
                raise
            return None

    def _mark(self, store, object_id, trashed):
        with self.lock:
            if object_id in store:
                store[object_id]["trashed"] = trashed
                if store is self.server:
                    self._touched.add(object_id)        # its revision moved too

    def _create(self, api, op, entry):
        old = op["id"]
        made = self._already(api, entry) if op.get("sent") else None
        if made is None:
            try:
                made = api.create(entry)
            except ApiError as error:
                if error.status == 0 or error.status >= 500:      # it may have got there all the same
                    with self.lock:
                        for current in self.pending:
                            if current["kind"] == "save" and current["id"] == old and what_of(current) == what_of(op):
                                current["sent"] = True
                raise
        new, revision = made["id"], made.get("revision") or ""
        with self.lock:
            self._replace_id(old, new)
            op["id"] = new
            stored = {**entry, "id": new, "revision": revision}
            stored.pop("pending", None)
            self.server[new] = stored
            self._touched.add(new)
        self._done(op, revision)

    def _already(self, api, entry):
        """The cloud's entry just like this one, that nothing here knows: a creation whose answer was lost."""
        if self._cloud is None:
            self._cloud = [e for e in map(normalize, api.passwords()) if e]
        with self.lock:
            known = set(self.server)
        for found in self._cloud:
            if found["id"] not in known and not found["hidden"] and all(
                    (found.get(f) or "") == (entry.get(f) or "") for f in ("label", "username", "password", "url", "notes")):
                return found
        return None

    def _send_group(self, api, op):
        what, kind, group_id = what_of(op), op["kind"], op["id"]
        store = self._store(what)
        if kind == "save":
            group = op["entry"]
            if op["base"] is None or group_id.startswith("local-"):
                made = api.create_group(what, group)
                new, revision = made["id"], made.get("revision") or ""
                with self.lock:
                    self._replace_id(group_id, new)
                    op["id"] = new
                    stored = {**group, "id": new, "revision": revision}
                    stored.pop("pending", None)
                    store[new] = stored
                self._done(op, revision)
                return
            try:
                result = api.update_group(what, group, op["base"])
            except ApiError as error:
                if error.status == 409:
                    fresh = normalize_group(what, api.show_group(what, group_id))
                    if fresh is None:
                        raise
                    group = {**fresh, **{f: group.get(f) for f in op["fields"]}}
                    result = api.update_group(what, group, fresh["revision"])
                elif error.status == 404:              # deleted elsewhere: it stays so
                    with self.lock:
                        store.pop(group_id, None)
                    self._done(op)
                    return
                else:
                    raise
            revision = (result or {}).get("revision") or ""
            with self.lock:
                store[group_id] = {**store.get(group_id, {"id": group_id, "trashed": False}),
                                   **{f: group.get(f) for f in GROUP_FIELDS[what]}, "revision": revision}
            self._done(op, revision)
            return
        if kind == "trash":
            if group_id in store and not store[group_id].get("trashed"):
                self._unless_gone(api.delete_group, what, group_id)
                self._mark(store, group_id, True)
        elif kind == "restore":
            self._unless_gone(api.restore_group, what, group_id)
            self._mark(store, group_id, False)
            self._reread = self._reread or what == "tag"
        elif kind == "purge":
            if group_id in store and not store[group_id].get("trashed"):
                self._unless_gone(api.delete_group, what, group_id)
            self._unless_gone(api.delete_group, what, group_id)
            with self.lock:
                if what == "folder":                   # the cloud deletes what it holds too
                    inside = {k for k in self.folders if self._within(k, group_id)}
                    for k in [k for k, e in self.server.items() if e.get("folder") in inside]:
                        self.server.pop(k)
                    for k in inside:
                        self.folders.pop(k, None)
                store.pop(group_id, None)
                self._reread = self._reread or what == "tag"
        self._done(op)

    def _within(self, folder_id, top):
        seen = set()
        while folder_id and folder_id not in seen:
            if folder_id == top:
                return True
            seen.add(folder_id)
            folder_id = (self.folders.get(folder_id) or {}).get("parent")
        return False

    def pull(self, api, full=True):
        """Read the cloud. full: everything. Otherwise the folders, the tags, the shares, and only the revisions
        of the entries (a light answer: nothing to decrypt); the entries that moved are then read, one by one when
        they are few. Returns True when something is different."""
        # alone and first: a password the cloud no longer takes is tried once, not eight times (it slows down then
        # blocks an address that keeps failing)
        if api.locked():
            with self.lock:
                changed = not self.cse
                self.cse = True
                self.save()
            return changed
        full = full or not self.synced_at or self.unreadable > 0 or self._reread
        jobs = {
            "live": (lambda: api.passwords()) if full else (lambda: api.passwords(LIGHT)),
            "trash": (lambda: api.trashed()) if full else (lambda: api.trashed(LIGHT)),
            "folders": api.folders, "tags": api.tags,
            "folders_trash": lambda: api.trashed_groups("folder"), "tags_trash": lambda: api.trashed_groups("tag"),
            "shares": api.shares,
        }
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="passwords-read") as pool:
            running = {name: pool.submit(job) for name, job in jobs.items()}
            got, failure = {}, None
            for name, future in running.items():
                try:
                    got[name] = future.result()
                except ApiError as error:
                    if name == "shares" and error.status != 0:
                        got[name] = None                # sharing turned off: the rest still reads
                    elif failure is None or error.status == 0:
                        failure = error
        if failure is not None:
            raise failure

        def groups(what, *lists):
            found = [normalize_group(what, g) for rows in lists for g in rows or []]
            return {g["id"]: g for g in found if g}
        folders = groups("folder", got["folders"], got["folders_trash"])
        tags = groups("tag", got["tags"], got["tags_trash"])
        if not full and {k: t["trashed"] for k, t in tags.items() if k in self.tags} != {k: t.get("trashed", False) for k, t in self.tags.items()}:
            return self.pull(api, True)          # a tag left or came back elsewhere: the entries' revisions do not say so

        raw = list(got["live"]) + list(got["trash"])
        unreadable, hidden = self.unreadable, dict(self._hidden)
        if full:
            server, unreadable, hidden = self._read_all(raw)
        else:
            known = {item["id"]: item.get("revision") for item in raw if isinstance(item, dict) and item.get("id")}
            moved = [i for i, revision in known.items()
                     if i in self._touched or ((self.server.get(i) or {}).get("revision") or hidden.get(i)) != revision]
            if len(moved) > FEW:
                return self.pull(api, True)
            server = {i: self.server[i] for i in known if i in self.server}
            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="passwords-read") as pool:
                for entry_id, item in zip(moved, pool.map(lambda i: self._read(api, i), moved)):
                    if item is False:                   # the cloud stumbles on this one: asked again next time
                        continue
                    entry = normalize(item)
                    if entry is None and item:
                        return self.pull(api, True)     # encrypted elsewhere meanwhile: counted by the full read
                    if entry is None or entry["hidden"]:
                        server.pop(entry_id, None)
                        if entry:
                            hidden[entry_id] = entry["revision"]
                    else:
                        server[entry_id] = entry

        shares = [normalize_share(s) for s in got["shares"] or [] if isinstance(s, dict) and s.get("id")]
        with self.lock:
            changed = (server != self.server or folders != self.folders or tags != self.tags or shares != self.shares
                       or unreadable != self.unreadable or self.cse or not self.synced_at)
            self.server, self.folders, self.tags, self.shares = server, folders, tags, shares
            self.unreadable, self._hidden = unreadable, hidden
            self.cse = False
            self._reread = self._reread and not full
            self._touched.clear()
            late = int(time.time()) - self.synced_at > 300
            self.synced_at = int(time.time())
            if full:
                self._full_at = time.monotonic()
            if changed or late:                      # nothing moved: the file is not written again every time
                self.save()
        return changed

    def _read(self, api, entry_id):
        try:
            return self._unless_gone(api.show, entry_id)
        except ApiError as error:
            if transient(error) and entry_id in self.server:
                return False
            raise

    @staticmethod
    def _read_all(raw):
        server, unreadable, hidden = {}, 0, {}
        for item in raw:
            entry = normalize(item)
            if entry is None:
                unreadable += 1
            elif entry["hidden"]:
                hidden[entry["id"]] = entry["revision"]
            else:
                server[entry["id"]] = entry
        return server, unreadable, hidden

    def full_due(self, seconds):
        return not self._full_at or time.monotonic() - self._full_at > seconds

    def sync(self, api, report=None, full=True, progress=None):
        first = self.push(api, report, progress)
        self.pull(api, full)
        first = self.push(api, report, progress) or first       # what changed here while reading
        if len(self.pending) >= MANY:
            self.save()
        if first is not None:
            raise first
