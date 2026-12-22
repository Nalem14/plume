"""What the QML sees of the passwords: the list of the selected category, the details of one entry, the
security review, and every change, written to the vault at once and sent to the cloud behind.

Network calls run on one worker thread (the order of writes is kept); site icons on a small pool of their
own, so a slow site never holds a sync. Sync: at start, every 30 seconds while the window is looked at (a
light read: only what moved), every 5 minutes otherwise, right after each change, when the window comes back
to the front and as soon as the network returns.

What QML reads often (counts, rows, folders) is computed once per change (_rebuild) and handed over by
js_property; a sync that brings nothing new emits nothing.
"""
import csv
import hashlib
import json
import os
import threading
import time
import traceback
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkInformation

import cloud
import system
from dragguard import DragGuard
from qmlvalue import js_property
from passwords_core import generator, importer, qr, secure, sites, strength, totp
from passwords_core.api import Api, ApiError, ROOT_FOLDER
from passwords_core.vault import Vault, normalize

EVERY_MS = 5 * 60 * 1000          # in the background
WATCH_MS = 30 * 1000              # while someone looks at the window
FULL_S = 5 * 60                   # everything is read again at least this often (leaks found meanwhile…)
SOON_MS = 150                     # after a change: long enough to send a burst of them together
ICONS = system.CACHE / "passwords-icons"
ICON_RETRY = 7 * 86400
# Tiles of the entries without an icon: the rail families (Klein, vert-de-gris, teal, Prusse, safran ink)
TILES = ("#002FA7", "#2F7D6D", "#1A5F7A", "#0F2440", "#7A5200", "#3D5AA8", "#5B6B82")


def fold(text):
    """Lower case, without accents, « œ » and « ß » as two letters; every other alphabet stays (dropped, two folders in
    Greek were the same one, and a search in Cyrillic found everything)."""
    text = str(text or "")
    if text.isascii():
        return text.lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).casefold().replace("œ", "oe").replace("æ", "ae")


def title_of(entry):
    return entry.get("label") or sites.host(entry.get("url")) or entry.get("username") or "—"


def shown(stores):
    """The same without the revisions: the cloud gives new ones without anything to see."""
    return [{i: {k: v for k, v in e.items() if k != "revision"} for i, e in store.items()} for store in stores]


class Keeper(QObject):
    changed = Signal()               # the list, the counts, an entry
    groupsChanged = Signal()         # the folders, the tags (not at each letter typed in the search)
    categoryChanged = Signal()
    stateChanged = Signal()
    iconsChanged = Signal()
    historyReady = Signal(str, "QVariantList")
    recipientsReady = Signal(str, "QVariantList")     # the search they answer
    importReady = Signal("QVariantMap")
    done = Signal(str, bool, str)    # what, ok, message (share, history…)
    acted = Signal(str, bool)        # what was just done, in words; True when undo() can take it back
    renamed = Signal(str, str)       # an id made here → the cloud's
    cloudSettingsChanged = Signal()
    _sync_finished = Signal(str)     # "" or an error kind
    _icon_ready = Signal(str)
    _moved = Signal()                # a change reached the cloud (the sync goes on)
    _ran = Signal(object)

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="passwords-sync")
        self._icons = ThreadPoolExecutor(max_workers=3, thread_name_prefix="passwords-icons")
        self._vault = None
        self._state = "signed_out"
        self._online = True
        self._syncing = False
        self._closing = False
        self._queued = False
        self._category = app.pref("category") or "all"
        self._query = ""
        self._entries = {}
        self._issues = {}
        self._items = []
        self._icon_files = {}
        self._icon_asked = set()
        self._import = None
        self._last_sync = 0.0
        self._folders, self._tags = {}, {}      # as shown (Vault.live)
        self._paths = {}                        # folder → the folders from the top down to it
        self._rows, self._hay = {}, {}          # id → row of the list, text searched
        self._weak = {}                         # entry → what was judged, and whether it is easy to guess
        self._counts, self._security, self._tree, self._tag_rows = {}, {}, [], []
        self._shown_groups = ([], [])
        self._announced = {}                    # ids already told to QML (renamed)
        self._undo = None
        self._manual = False                    # a refresh asked by hand: the only one that shows
        self._watching = False
        self._last_error = ""
        self._took = 0.0                        # how long the last sync lasted
        self._revisions = {}                    # entry → its versions, as the history shows them
        self._cloud_settings = {}
        # Shares need the cloud and show at once; until a sync has read them back they live here. Refused, they
        # go back as they were and the window says why. (Everything else waits in the vault, offline too.)
        self._local_shares = []         # shares made here, not confirmed yet
        self._share_edits = {}          # share id → what changes, not confirmed yet
        self._hidden_shares = set()     # being stopped
        self._settling = []             # put away once a sync that starts from now on is over…
        self._settling_now = []         # …and those of the sync that runs
        self._late = False              # something to show waits for the end of a drag
        self._guard = DragGuard(self, ("dropOnFolder", "dropOnTag", "dropOnTile", "moveFolder"))
        self._sync_finished.connect(self._after_sync)
        self._icon_ready.connect(self._icon_arrived)
        self._ran.connect(lambda fn: fn())
        ICONS.mkdir(parents=True, exist_ok=True)
        for f in ICONS.glob("*.png"):
            self._icon_files[f.stem] = QUrl.fromLocalFile(str(f)).toString()

        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.poll)
        self._timer.start()
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(SOON_MS)
        self._soon.timeout.connect(self.poll)
        self._icons_soon = QTimer(self)         # icons come by dozens on a first run: shown together
        self._icons_soon.setSingleShot(True)
        self._icons_soon.setInterval(250)
        self._icons_soon.timeout.connect(self._rebuild)
        self._moved_soon = QTimer(self)
        self._moved_soon.setSingleShot(True)
        self._moved_soon.setInterval(120)
        self._moved_soon.timeout.connect(self._on_moved)
        self._moved.connect(lambda: self._moved_soon.isActive() or self._moved_soon.start())

        if QNetworkInformation.loadDefaultBackend() and QNetworkInformation.instance():
            QNetworkInformation.instance().reachabilityChanged.connect(self._reachability)
        app.accountChanged.connect(self._account_changed)
        app.prefsChanged.connect(self._rebuild)
        self._account_changed()

    # ---- account and state -------------------------------------------------------------------------------
    def _account_changed(self):
        account = self._app.account()
        user = account[1] if account else None
        if self._vault is not None and self._vault.user == user:
            if self._last_error == "auth":         # connected again: what waited leaves now
                self._last_error = ""
                self.poll()
            return
        if self._vault is not None:
            self._vault.close()                # a sync still running must not write the file again
            secure.forget()                    # another account (or signed out): nothing of the previous stays
            self._forget_icons()               # …nor the list of its sites, which the names of the icons are
        self._vault = None
        self._import, self._last_error = None, ""
        self._entries, self._issues, self._folders, self._tags, self._rows, self._hay = {}, {}, {}, {}, {}, {}
        self._announced, self._undo, self._revisions, self._cloud_settings, self._weak = {}, None, {}, {}, {}
        self._local_shares, self._share_edits, self._hidden_shares = [], {}, set()
        self._settling, self._settling_now = [], []
        if account is None:
            self._set_state("signed_out")
            self._rebuild()
            return
        self._vault = Vault(user)
        self._set_state("ready" if self._vault.load() else "loading")
        if self._vault.cse:
            self._set_state("cse")
        self._reload()
        threading.Thread(target=self._load_profile, args=(account,), daemon=True).start()
        self._start(True)                            # everything, without a word: nobody asked

    def _forget_icons(self):
        self._icon_files, self._icon_asked = {}, set()
        for f in ICONS.glob("*"):
            try:
                f.unlink()
            except OSError:
                pass

    def _load_profile(self, account):
        info = cloud.userinfo(*account)
        if info and account == self._app.account():
            profile = {"name": str(info.get("displayname") or info.get("display-name") or account[1]),
                       "email": str(info.get("email") or "")}
            self._ran.emit(lambda: self._app.set_profile(profile))

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            self.stateChanged.emit()

    @Property(str, notify=stateChanged)
    def state(self):
        return self._state

    @Property(bool, notify=stateChanged)
    def online(self):
        return self._online

    @Property(bool, notify=stateChanged)
    def syncing(self):
        return self._syncing

    @Property(int, notify=stateChanged)
    def pending(self):
        return self._vault.pending_count() if self._vault else 0

    @Property(int, notify=stateChanged)
    def syncedAt(self):
        return self._vault.synced_at if self._vault else 0

    @Property(int, notify=stateChanged)
    def unreadable(self):
        return self._vault.unreadable if self._vault else 0

    @Property(bool, notify=stateChanged)
    def refreshing(self):
        """A refresh asked by hand is running (the others stay out of sight)."""
        return self._manual and self._syncing

    def _reachability(self, reachability):
        if reachability == QNetworkInformation.Reachability.Online:
            self.poll()

    @Slot(bool)
    def setWatching(self, on):
        """The window (or Plume's module) is in front and unlocked: changes made elsewhere show within seconds."""
        if on == self._watching:
            return
        self._watching = on
        self._pace()
        if on and self.stale(5):
            self.poll()

    def _pace(self):
        # a large vault on a slow line is asked less often
        # …nor is a password the cloud refused: it blocks an address that insists
        often = self._watching and self._last_error != "auth"
        self._timer.setInterval(max(WATCH_MS, int(self._took * 20000)) if often else EVERY_MS)

    # ---- sync --------------------------------------------------------------------------------------------
    def api(self):
        account = self._app.account()
        return Api(account) if account else None

    @Slot()
    def refresh(self):
        """Everything, now (F5, the button, « Réessayer »)."""
        self._manual = True
        self._start(True)

    @Slot()
    def poll(self):
        self._start(False)

    def _start(self, full):
        if self._vault is None:
            self._manual = False
            return
        if self._syncing:
            self._queued = True
            self.stateChanged.emit()
            return
        self._syncing = True
        self._last_sync = time.monotonic()
        self._settling_now, self._settling = self._settling, []
        self.stateChanged.emit()
        vault, api = self._vault, self.api()
        self._synced = vault
        full = full or vault.full_due(FULL_S)

        def run():
            error = ""
            try:
                vault.sync(api, report=self._refused, full=full, progress=self._moved.emit)
            except ApiError as e:
                error = "offline" if e.status == 0 else "auth" if e.status == 401 else "server"
            except Exception:
                if self._closing:
                    return
                traceback.print_exc()
                error = "server"
            self._sync_finished.emit(error)
        self._pool.submit(run)

    def stale(self, seconds):
        if self._last_error == "auth":
            seconds = max(seconds, 300)
        return time.monotonic() - self._last_sync > seconds

    def _refused(self, kind, entry, error):
        name = title_of(entry) if entry else ""
        kept = kind == "save" and str(entry.get("id") or "").startswith("local-") and "password" in entry
        self._ran.emit(lambda: self.done.emit("sync", False, self._app.t["refused_kept" if kept else "sync_refused"].replace("%1", name)))

    def _on_moved(self):
        start = time.monotonic()
        self._reload()
        self.stateChanged.emit()
        # an import of thousands: the list is made again less often, the window stays free
        self._moved_soon.setInterval(max(120, int((time.monotonic() - start) * 8000)))

    def _after_sync(self, error):
        self._syncing = False
        if self._synced is not self._vault:          # another account meanwhile: this answer is not about it
            self._settling_now = []
            self._queued = False
            if self._vault is not None:
                self._start(True)
            return
        self._took = time.monotonic() - self._last_sync
        manual, self._manual = self._manual and not self._queued, self._manual and self._queued
        was_online = self._online
        self._online = error != "offline"
        if self._vault is None:
            return
        if error:
            self._settling = self._settling_now + self._settling
        else:
            for put_away in self._settling_now:
                put_away()
        self._settling_now = []
        if self._vault.cse:
            self._set_state("cse")
        elif error and not self._vault.loaded and not self._vault.synced_at:
            self._set_state("offline_first" if error == "offline" else "error_first")
        else:
            self._vault.loaded = self._vault.loaded or not error
            self._set_state("ready" if self._vault.loaded else self._state)
        # said once, not at every try
        if error in ("auth", "server") and (manual or error != self._last_error):
            self._app.toast.emit(self._app.t["error_auth" if error == "auth" else "error_server"])
        elif error == "offline" and was_online and self._vault.pending_count():
            self._app.toast.emit(self._app.t["offline_saved"])
        elif manual and not error:
            self._app.toast.emit(self._app.t["refreshed"])
        self._last_error = error
        self._pace()
        self._reload()
        self.stateChanged.emit()
        if self._queued:
            self._queued = False
            self._start(self._manual)

    def shutdown(self):
        self._closing = True
        vault, api = self._vault, self.api()
        if vault is not None and api is not None and self._online and vault.pending_count():
            # what was changed just before closing goes up when it can, briefly; else it goes next time
            try:
                self._pool.submit(vault.push, api).result(timeout=4)
            except Exception:  # noqa: BLE001 - offline, slow, refused: it is kept here
                pass
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._icons.shutdown(wait=False, cancel_futures=True)

    # ---- the list ------------------------------------------------------------------------------------------
    def _reload(self, force=False):
        """Take what the vault shows now. Nothing different: nothing is made again, nothing is emitted."""
        if self._vault and self._guard.running():    # the rows would be made again under the one being dragged
            self._late = True
            return
        before = (self._entries, self._folders, self._tags)
        now = self._vault.live() if self._vault else ({}, {}, {})
        self._announce()
        if not force and shown(now) == shown(before) and self._state == getattr(self, "_shown_state", None):
            self._entries, self._folders, self._tags = now       # at most new revisions, which nothing shows
            self.changed.emit() if self._shares_moved() else None
            return
        self._shown_state = self._state
        self._shares_moved()
        self._entries, self._folders, self._tags = now
        self._issues = self._review(self._entries)
        self._paths = {i: self._path(i) for i in self._folders}
        self._rows = {i: self._row(e) for i, e in self._entries.items()}
        self._hay = {i: self._searched(e) for i, e in self._entries.items()}
        self._count()
        self._rebuild()

    def _shares_moved(self):
        shares = list(self._vault.shares) if self._vault else []
        moved = shares != getattr(self, "_shown_shares", None)
        self._shown_shares = shares
        return moved

    def _announce(self):
        """Objects made here that got the cloud's id: what is open (a folder, an entry) follows them."""
        fresh = {k: v for k, v in (self._vault.aliases if self._vault else {}).items() if self._announced.get(k) != v}
        self._announced.update(fresh)
        for pref in ("ignored", "closed_folders"):          # what was set for them follows too
            kept = self._app.pref(pref) or []
            moved = [self._follow(i, fresh) for i in kept]
            if moved != kept:
                self._app.setPref(pref, moved)
        for old, new in fresh.items():
            kind, _, object_id = self._category.partition(":")
            if object_id == old:
                self._category = f"{kind}:{new}"
                self.categoryChanged.emit()
            self.renamed.emit(old, new)

    @staticmethod
    def _follow(name, fresh):
        object_id, bar, rest = str(name).partition("|")
        return fresh.get(object_id, object_id) + bar + rest

    @Slot(str, result=str)
    def real(self, name):
        """The present id of an object, or the present name of a category ("folder:…")."""
        if not self._vault:
            return name
        kind, colon, object_id = name.partition(":")
        return kind + colon + self._vault.real(object_id) if colon else self._vault.real(name)

    def _path(self, folder_id):
        """Folders from the top down to this one: [{id, label}]."""
        out, seen = [], set()
        while folder_id in self._folders and folder_id not in seen:
            seen.add(folder_id)
            folder = self._folders[folder_id]
            out.insert(0, {"id": folder_id, "label": folder["label"]})
            folder_id = folder.get("parent")
        return out

    def _path_text(self, folder_id):
        return " › ".join(f["label"] for f in self._paths.get(folder_id, []))

    def _live_folders(self):
        return [f for f in self._folders.values() if not f.get("trashed")]

    def _review(self, entries):
        """id → issues: breached, reused, weak, old, twofa (a site that takes a code, and none here)."""
        ignored = self._ignored()
        whole = not self.unreadable              # some entries cannot be read here: only the cloud can compare those
        live = [e for e in entries.values() if not e.get("trashed")]
        by_password = {}
        for e in live:
            if e.get("password"):
                by_password.setdefault(e["password"], []).append(e["id"])
        out = {}
        for e in live:
            found = []
            if e.get("statusCode") == "BREACHED" or e.get("status") == 2:
                found.append("breached")
            if len(by_password.get(e.get("password"), [])) > 1 or (e.get("statusCode") == "DUPLICATE" and not whole):
                found.append("reused")
            context = (e.get("label"), e.get("username"), sites.site_of(e.get("url")).split(".")[0])
            key = (e.get("password"), context)       # slow to work out: done again only for what changed
            if self._weak.get(e["id"], (None,))[0] != key:
                self._weak[e["id"]] = (key, strength.weak(*key))
            if self._weak[e["id"]][1]:
                found.append("weak")
            if e.get("statusCode") == "OUTDATED":
                found.append("old")
            if sites.two_factor(e.get("url")) and totp.find(e.get("customFields")) < 0:
                found.append("twofa")
            hidden = ignored.get(e["id"], ())
            found = [] if hidden is None else [i for i in found if i not in hidden]
            if found:
                out[e["id"]] = found
        return out

    def _ignored(self):
        """entry → the warnings put aside (None: all of them, as written before they had a kind). A new kind shows:
        a weak password one lives with must still be told when it leaks."""
        out = {}
        for item in self._app.pref("ignored") or []:
            entry_id, bar, kinds = str(item).partition("|")
            out[entry_id] = set(kinds.split(",")) if bar else None
        return out

    def _row(self, e):
        host = sites.host(e.get("url"))
        site = sites.site(host)
        name = title_of(e)
        issues = [i for i in self._issues.get(e["id"], []) if i != "twofa"]
        key = site or fold(name)
        if site and site not in self._icon_files and self._state in ("ready",):
            self._fetch_icon(site)
        folder = self._folders.get(e.get("folder")) or {}
        return {
            "id": e["id"], "kind": "entry", "label": name, "username": e.get("username") or "", "host": host, "site": site,
            "letter": (fold(name)[:1] or "#").upper() if fold(name)[:1].isalpha() else "#",
            "initial": (name[:1] or "?").upper(), "tile": TILES[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(TILES)],
            "icon": self._icon_files.get(site, ""), "favorite": bool(e.get("favorite")),
            "code": totp.find(e.get("customFields")) >= 0, "issue": issues[0] if issues else "",
            "shared": bool(e.get("shared") or e.get("share")), "sharedIn": bool(e.get("share")),
            "pending": bool(e.get("pending")), "refused": bool(e.get("refused")),
            "trashed": bool(e.get("trashed")), "updated": int(e.get("updated") or 0),
            "folder": folder.get("id", ""), "folderName": folder.get("label", ""),
            "folderPath": self._path_text(folder.get("id")) if folder else "",
            "tags": [{"id": t, "label": self._tags[t]["label"], "color": self._tags[t].get("color") or TILES[0]}
                     for t in e.get("tags") or [] if t in self._tags and not self._tags[t].get("trashed")],
            "editable": e.get("editable", True) is not False,
        }

    def _group_row(self, kind, g):
        """A folder or a tag as a line of the list (in its parent folder, the favourites, a search, the trash)."""
        path = self._paths.get(g["id"], [])[:-1] if kind == "folder" else []
        return {
            "id": g["id"], "kind": kind, "label": g["label"] or "—", "username": "", "host": "", "site": "", "letter": "", "initial": "",
            "tile": TILES[3] if kind == "folder" else (g.get("color") or TILES[0]), "icon": "", "favorite": bool(g.get("favorite")),
            "code": False, "issue": "", "shared": False, "sharedIn": False, "pending": bool(g.get("pending")),
            "trashed": bool(g.get("trashed")), "updated": int(g.get("updated") or 0), "folder": g.get("parent") or "",
            "folderName": path[-1]["label"] if path else "", "folderPath": " › ".join(p["label"] for p in path), "tags": [],
            "count": self._counts.get(f"{kind}:{g['id']}", 0), "color": g.get("color") or "", "editable": True,
        }

    def _searched(self, e):
        tags = " ".join(self._tags[t]["label"] for t in e.get("tags") or [] if t in self._tags)
        fields = " ".join(f"{f.get('label')} {f.get('value')}" for f in e.get("customFields") or [] if f.get("type") not in ("secret", "data"))
        return fold(" ".join([e.get("label") or "", e.get("username") or "", e.get("url") or "", e.get("notes") or "",
                              self._path_text(e.get("folder")), tags, fields]))

    def _in(self, e, category):
        if category == "trash":
            return bool(e.get("trashed"))
        if category == "wifi":
            return False
        if e.get("trashed"):
            return False
        if category == "favorites":
            return bool(e.get("favorite"))
        if category == "codes":
            return totp.find(e.get("customFields")) >= 0
        if category == "shared":
            return bool(e.get("shared") or e.get("share"))
        if category == "security":
            return any(i in ("breached", "reused", "weak") for i in self._issues.get(e["id"], []))
        if category.startswith("folder:"):
            return e.get("folder") == category[7:]
        if category.startswith("tag:"):
            return category[4:] in (e.get("tags") or [])
        return True

    def _groups_in(self, category, words):
        """The folders, then the tags, that show above the entries of this list."""
        out = []
        for kind, groups in (("folder", self._folders), ("tag", self._tags)):
            for g in groups.values():
                trashed = bool(g.get("trashed"))
                if category == "trash":
                    ok = trashed
                elif words:
                    ok = not trashed and all(w in fold(g["label"]) for w in words)
                elif category == "favorites":
                    ok = not trashed and g.get("favorite")
                else:
                    ok = not trashed and kind == "folder" and category == f"folder:{g.get('parent')}"
                if ok and (category != "trash" or all(w in fold(g["label"]) for w in words)):
                    out.append((kind, g))
        return [self._group_row(kind, g) for kind, g in sorted(out, key=lambda x: (x[0] != "folder", fold(x[1]["label"])))]

    def _count(self):
        live = [e for e in self._entries.values() if not e.get("trashed")]
        issues = {e["id"]: self._issues.get(e["id"], []) for e in live}
        serious = sum(1 for found in issues.values() if any(i in ("breached", "reused", "weak") for i in found))
        counts = {
            "all": len(live),
            "favorites": sum(1 for x in [*live, *self._live_folders(), *self._tags.values()] if x.get("favorite") and not x.get("trashed")),
            "codes": sum(1 for e in live if self._rows[e["id"]]["code"]),
            "shared": sum(1 for e in live if e.get("shared") or e.get("share")),
            "security": serious,
            "breached": sum(1 for found in issues.values() if "breached" in found),
            "trash": sum(1 for x in [*self._entries.values(), *self._folders.values(), *self._tags.values()] if x.get("trashed")),
        }
        for e in live:
            # a folder counts what its subfolders hold too: one that only has subfolders would look empty
            for step in self._paths.get(e.get("folder"), []):
                counts["folder:" + step["id"]] = counts.get("folder:" + step["id"], 0) + 1
            for tag in e.get("tags") or []:
                counts["tag:" + tag] = counts.get("tag:" + tag, 0) + 1
        self._counts = counts

        # the review, by kind: rows of the entries concerned (the most serious first)
        groups = {k: [] for k in ("breached", "reused", "weak", "old", "twofa")}
        ignored = self._ignored()
        for entry_id, found in self._issues.items():
            for issue in found:
                groups[issue].append(self._rows[entry_id])
        for rows in groups.values():
            rows.sort(key=lambda r: fold(r["label"]))
        self._security = {**groups, "total": len(live), "serious": serious, "ignored": sum(1 for e in live if e["id"] in ignored)}
        self._tag_rows = [dict(t, color=t.get("color") or TILES[0], count=counts.get("tag:" + t["id"], 0), pending=bool(t.get("pending")))
                          for t in sorted(self._tags.values(), key=lambda t: fold(t["label"])) if not t.get("trashed")]

    def _build_tree(self):
        """The live folders, each under its parent: depth, path, and whether a closed one hides it."""
        closed = set(self._app.pref("closed_folders") or [])
        live = {f["id"]: f for f in self._live_folders()}
        children = {}
        for f in live.values():
            parent = f.get("parent") if f.get("parent") in live and f.get("parent") != f["id"] else ROOT_FOLDER
            children.setdefault(parent, []).append(f)
        out, seen = [], set()

        def walk(parent, depth, shown):
            for f in sorted(children.get(parent, []), key=lambda f: fold(f["label"])):
                if f["id"] in seen:
                    continue
                seen.add(f["id"])
                is_open = f["id"] not in closed
                out.append({"id": f["id"], "label": f["label"], "parent": f.get("parent") or ROOT_FOLDER, "depth": depth, "children": f["id"] in children,
                            "open": is_open, "shown": shown, "path": self._path_text(f["id"]), "pending": bool(f.get("pending")),
                            "favorite": bool(f.get("favorite")), "count": self._counts.get("folder:" + f["id"], 0)})
                walk(f["id"], depth + 1, shown and is_open)
        walk(ROOT_FOLDER, 0, True)
        # two folders moved into each other from two devices: still shown, at the top
        for f in live.values():
            if f["id"] not in seen:
                children.setdefault("", []).append(f)
        walk("", 0, True)
        self._tree = out

    def _rebuild(self):
        if self._vault and self._guard.running():
            self._late = True
            return
        words = fold(self._query).split()
        kind, _, object_id = self._category.partition(":")
        gone = kind in ("folder", "tag") and object_id and (
            (self._folders if kind == "folder" else self._tags).get(object_id) or {"trashed": True}).get("trashed")
        if gone and self._state == "ready":          # deleted here or elsewhere: not an empty page
            self._category = "all"
            self._rebuild()
            self.categoryChanged.emit()
            return
        category = "all" if words and self._category not in ("trash",) else self._category
        chosen = [e for e in self._entries.values()
                  if self._in(e, category) and (not words or all(w in self._hay[e["id"]] for w in words))]
        if self._app.pref("sort") == "recent" or category == "trash":
            chosen.sort(key=lambda e: -int(e.get("updated") or 0))
        else:
            chosen.sort(key=lambda e: (fold(title_of(e)), fold(e.get("username"))))
        if category == "shared":                     # received first, then the ones shared from here
            chosen.sort(key=lambda e: not e.get("share"))
        self._items = self._groups_in(category, words) + [self._rows[e["id"]] for e in chosen]
        self._build_tree()
        if (self._tree, self._tag_rows) != self._shown_groups:
            self._shown_groups = (self._tree, self._tag_rows)
            self.groupsChanged.emit()
        self.changed.emit()

    @Property(str, notify=categoryChanged)
    def category(self):
        return self._category

    @Slot(str)
    def setCategory(self, category):
        category = self.real(category)
        if category != self._category:
            self._category = category
            if category.startswith("folder:"):       # its line shows in the side column, its parents open
                self._open([p["id"] for p in self._paths.get(category[7:], [])[:-1]])
            self._app.setPref("category", category if ":" not in category else "all")
            self._rebuild()
            self.categoryChanged.emit()

    @Property(str, notify=changed)
    def query(self):
        return self._query

    @Slot(str)
    def setQuery(self, query):
        if query != self._query:
            self._query = query
            self._rebuild()

    @js_property(notify=changed)
    def items(self):
        return self._items

    @js_property(notify=changed)
    def counts(self):
        return self._counts

    @js_property(notify=groupsChanged)
    def folders(self):
        """Every folder in the order of the tree (the side column hides those in a closed one: shown)."""
        return self._tree

    @js_property(notify=groupsChanged)
    def tags(self):
        return self._tag_rows

    @js_property(notify=changed)
    def crumbs(self):
        """From the top to the open folder."""
        return self._paths.get(self._category[7:], []) if self._category.startswith("folder:") else []

    @js_property(notify=changed)
    def security(self):
        return self._security

    def _open(self, ids):
        closed = self._app.pref("closed_folders") or []
        left = [i for i in closed if i not in ids]
        if left != closed:
            self._app.setPref("closed_folders", left)

    @Slot(str)
    def toggleFolder(self, folder_id):
        closed = [i for i in (self._app.pref("closed_folders") or []) if i in self._folders]
        self._app.setPref("closed_folders", [i for i in closed if i != folder_id] if folder_id in closed else closed + [folder_id])

    # ---- one entry ---------------------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def detail(self, entry_id):
        entry_id = self.real(entry_id)
        e = self._entries.get(entry_id)
        if not e:
            for kind, groups in (("folder", self._folders), ("tag", self._tags)):      # one of the trash
                if entry_id in groups:
                    return self._group_row(kind, groups[entry_id])
            return {}
        fields = list(e.get("customFields") or [])
        otp_index = totp.find(fields)
        otp = totp.parse(fields[otp_index]["value"]) if otp_index >= 0 else None
        shown = [dict(f, index=i) for i, f in enumerate(fields) if i != otp_index and f.get("type") != "data"]
        all_shares = [{**x, **self._share_edits.get(x.get("id"), {})}
                      for x in (self._vault.shares if self._vault else []) if x.get("id") not in self._hidden_shares] + self._local_shares
        received = next((s for s in all_shares if e.get("share") and s.get("id") == e.get("share")), None)
        sent = [s for s in all_shares if self.real(s.get("password") or "") == entry_id and s.get("id") != e.get("share")]
        issues = self._issues.get(entry_id, [])
        others = []
        if "reused" in issues:
            others = sorted(title_of(x) for x in self._entries.values()
                            if x["id"] != entry_id and not x.get("trashed") and x.get("password") == e.get("password"))
        context = (e.get("label"), e.get("username"), sites.site_of(e.get("url")).split(".")[0])
        return {
            **self._rows[entry_id], "password": e.get("password") or "", "url": e.get("url") or "", "link": sites.link(e.get("url")),
            "notes": e.get("notes") or "", "fields": shown, "otp": totp.uri(otp, e.get("username"), e.get("label")) if otp else "",
            "otpIssuer": (otp or {}).get("issuer", ""),
            "issues": issues, "reusedWith": others[:6], "strength": strength.score(e.get("password"), context),
            "ignored": entry_id in self._ignored() and not issues,
            "editable": e.get("editable", True) is not False and not e.get("trashed"),
            "sharedBy": ((received or {}).get("owner") or {}).get("name", "") if e.get("share") else "",
            # one's own, or one received with the right to pass it on
            "canShare": not e.get("trashed") and (not e.get("share") or bool((received or {}).get("shareable"))),
            "shares": [{"id": s["id"], "user": (s.get("receiver") or {}).get("id", ""), "name": (s.get("receiver") or {}).get("name") or (s.get("receiver") or {}).get("id", ""),
                        "editable": bool(s.get("editable")), "shareable": bool(s.get("shareable")), "expires": int(s.get("expires") or 0),
                        "until": self._app.day(s.get("expires")), "pending": bool(s.get("pending")) or s["id"] in self._share_edits} for s in sent],
            "created": int(e.get("created") or 0), "edited": int(e.get("edited") or 0),
            "twofaSite": sites.two_factor(e.get("url")),
        }

    @Slot(str, result="QVariantMap")
    def code(self, entry_id):
        """The current verification code: {code, remaining, period}, or {} for an entry without one."""
        e = self._entries.get(self.real(entry_id))
        if not e:
            return {}
        fields = e.get("customFields") or []
        index = totp.find(fields)
        config = totp.parse(fields[index]["value"]) if index >= 0 else None
        if not config:
            return {}
        value, remaining = totp.code(config)
        return {"code": value, "remaining": remaining, "period": config["period"]}

    @Slot(str, result="QVariantList")
    def qr(self, entry_id):
        """The password as the modules of a QR code ([] when it does not fit in one)."""
        password = (self._entries.get(self.real(entry_id)) or {}).get("password") or ""
        try:
            return qr.matrix(password) if password else []
        except Exception:                    # longer than a QR code holds
            return []

    @Slot(str, result="QVariantMap")
    def codeFor(self, uri):
        """The code of a setup key not saved yet (the editor shows it, to check it matches the site)."""
        config = totp.parse(uri)
        if not config:
            return {}
        value, remaining = totp.code(config)
        return {"code": value, "remaining": remaining, "period": config["period"], "uri": totp.uri(config),
                "issuer": config.get("issuer", ""), "account": config.get("account", "")}

    # ---- changes -----------------------------------------------------------------------------------------
    @Slot("QVariantMap", result=str)
    def save(self, data):
        """From the editor: {id?, label, username, password, url, notes, fields, folder, tags, otp}. What it does not
        name stays as it is. changed: what the person touched; the rest stays as it is now (it may have changed
        elsewhere while the editor was open)."""
        if self._vault is None:
            return ""
        data = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(data).items()}
        data["id"] = self.real(data.get("id") or "")
        current = self._entries.get(data["id"]) or {}
        if current and "changed" in data:
            mine = set(data["changed"])
            if mine & {"fields", "otp"}:              # one list in the entry: both, or neither
                mine |= {"fields", "otp"}
            data = {k: v for k, v in data.items() if k in mine or k == "id"}
        index = totp.find(current.get("customFields"))
        fields = [{"label": str(f.get("label") or "").strip(), "type": f.get("type") or "text", "value": str(f.get("value") or "")}
                  for f in (data.get("fields") or []) if str(f.get("value") or "").strip() or str(f.get("label") or "").strip()]
        otp = totp.parse(data.get("otp") or "")
        if otp:
            before = current["customFields"][index] if index >= 0 else None
            if before and totp.same(totp.parse(before["value"]), otp):
                fields.insert(min(index, len(fields)), before)           # untouched: as it was written, where it was
            else:
                fields.append({"label": totp.FIELD_LABEL, "type": "secret",
                               "value": totp.uri(otp, data.get("username") or "", data.get("label") or "")})
        # what other apps keep in an entry: never shown, never lost
        kept = [f for f in (current.get("customFields") or []) if f.get("type") == "data"]

        def text(name):
            return (data[name] if name in data else current.get(name)) or ""
        entry = {
            **current, "id": data.get("id") or "", "label": str(text("label")).strip(),
            "username": str(text("username")).strip(), "password": str(text("password")),
            "url": str(text("url")).strip(), "notes": str(text("notes")),
            "customFields": fields + kept if not current or "fields" in data or "otp" in data else current.get("customFields") or [],
            "folder": (self.real(data["folder"] or "") if "folder" in data else current.get("folder")) or ROOT_FOLDER,
            "favorite": bool(data.get("favorite", current.get("favorite", False))),
            "tags": [self.real(t) for t in (data["tags"] if "tags" in data else current.get("tags")) or []],
        }
        if not entry["label"]:
            entry["label"] = sites.site_of(entry["url"]) or entry["username"] or self._app.t["untitled"]
        changed = [f for f in ("label", "username", "password", "url", "notes", "customFields", "folder", "favorite", "tags")
                   if not current or current.get(f) != entry.get(f)]
        if current and not changed:
            return current["id"]
        entry_id = self._vault.save_entry(entry, changed or None)
        self._changed_here()
        self._said("saved" if current else "added")
        return entry_id

    def _changed_here(self):
        self._reload()
        self.stateChanged.emit()
        self._soon.start()

    def _said(self, key, undo=None, count=None, name=""):
        """Every action says it was done (it already shows), and how to take it back when it can be."""
        self._undo = undo
        text = self._app.plural(key, count) if count is not None else self._app.t[key]
        self.acted.emit(text.replace("%2", name), undo is not None)

    @Slot()
    def undo(self):
        fn, self._undo = self._undo, None
        if fn and self._vault:
            fn()
            self._changed_here()

    def _known(self, ids):
        """The ids that still exist, by kind: {"entry": […], "folder": […], "tag": […]}."""
        out = {"entry": [], "folder": [], "tag": []}
        for object_id in dict.fromkeys(self.real(str(i)) for i in ids):
            for kind, store in (("entry", self._entries), ("folder", self._folders), ("tag", self._tags)):
                if object_id in store:
                    out[kind].append(object_id)
        return out

    def _set(self, ids, field, value_of):
        """One field of several entries. Returns what it was, for undo."""
        before = {}
        for entry_id in self._known(ids)["entry"]:
            e = self._entries[entry_id]
            e = {**e, "folder": self.real(e.get("folder") or ""), "tags": [self.real(t) for t in e.get("tags") or []]}
            value = value_of(e)
            if value != e.get(field):
                before[entry_id] = e.get(field)
                self._vault.save_entry({**e, field: value}, [field], write=False)
        if before:
            self._vault.save()
            self._changed_here()
        return before

    def _put_back(self, field, before):
        def undo():
            for entry_id, value in before.items():
                e = self._entries.get(self.real(entry_id))
                if e:
                    self._vault.save_entry({**e, field: value}, [field], write=False)
            self._vault.save()
        return undo

    @Slot(str)
    def toggleFavorite(self, entry_id):
        e = self._entries.get(self.real(entry_id))
        if e and self._vault:
            self._set([entry_id], "favorite", lambda x: not x.get("favorite"))

    @Slot("QVariantList", bool)
    def favoriteMany(self, ids, on):
        self._set(ids, "favorite", lambda e: bool(on))

    @Slot(str, str)
    def moveTo(self, entry_id, folder):
        self.moveMany([entry_id], folder)

    @Slot("QVariantList", str)
    def moveMany(self, ids, folder):
        folder = self.real(folder or "") or ROOT_FOLDER
        before = self._set(ids, "folder", lambda e: folder)
        if before:
            name = (self._folders.get(folder) or {}).get("label") or self._app.t["folder_none"]
            self._said("moved_many", self._put_back("folder", before), len(before), name)

    @Slot("QVariantList", str, bool)
    def tagMany(self, ids, tag, on):
        tag = self.real(tag)
        before = self._set(ids, "tags", lambda e: [t for t in e.get("tags") or [] if t != tag] + ([tag] if on else []))
        if before:
            self._said("tagged_many" if on else "untagged_many", self._put_back("tags", before), len(before),
                       (self._tags.get(tag) or {}).get("label", ""))

    def _each(self, kind, ids):
        """trash, restore or purge objects of any kind (the entries first: a folder takes what it holds along)."""
        known = self._known(ids)
        if not self._vault:
            return 0
        for what in ("entry", "tag", "folder"):
            if known[what]:
                getattr(self._vault, kind)(*known[what], what=what)
        self._changed_here()
        return sum(len(v) for v in known.values())

    @Slot(str)
    def trash(self, entry_id):
        self.trashMany([entry_id])

    @Slot("QVariantList")
    def trashMany(self, ids):
        known = self._known(ids)
        ids = [i for i in known["entry"] if not self._entries[i].get("trashed")]
        if ids:
            count = self._each("trash", ids)
            self._said("trashed_many", lambda: self._vault.restore(*ids), count)

    @Slot(str)
    def restore(self, entry_id):
        self.restoreMany([entry_id])

    @Slot("QVariantList")
    def restoreMany(self, ids):
        if not self._vault:
            return
        known = self._known(ids)
        back = set(known["folder"])
        for kind, key in (("entry", "folder"), ("folder", "parent")):
            for object_id in known[kind]:          # its folder is in the trash and stays there: back at the top
                item = (self._entries if kind == "entry" else self._folders)[object_id]
                holder = item.get(key)
                if self._vault.gone(holder, {k: ({**f, "trashed": False} if k in back else f) for k, f in self._folders.items()}):
                    self._vault._save(kind, {**item, key: ROOT_FOLDER}, [key], False)
        count = self._each("restore", ids)
        if count:
            self._said("restored_many", None, count)

    @Slot(str)
    def purge(self, entry_id):
        self.purgeMany([entry_id])

    @Slot("QVariantList")
    def purgeMany(self, ids):
        count = self._each("purge", ids)
        if count:
            self._said("purged_many", None, count)

    @Slot()
    def emptyTrash(self):
        self.purgeMany([x["id"] for store in (self._entries, self._tags, self._folders) for x in store.values() if x.get("trashed")])

    # ---- drags (dragguard.py: what a drop does waits for the end of the drag) ------------------------------
    @Slot()
    def dragStarted(self):
        self._guard.started()

    @Slot()
    def dragEnded(self):
        self._guard.ended()
        if self._late:
            self._late = False
            QTimer.singleShot(0, lambda: self._reload(force=True))

    @Slot(str, "QVariantList")
    def afterDrag(self, method, args):
        self._guard.call(method, args)

    def dropOnFolder(self, ids, folder_id):
        self.moveMany(ids, folder_id)

    def dropOnTag(self, ids, tag):
        self.tagMany(ids, tag, True)

    def dropOnTile(self, ids, category):
        if category == "favorites":
            before = self._set(ids, "favorite", lambda e: True)
            if before:
                self._said("favorite_many", self._put_back("favorite", before), len(before))
        elif category == "trash":
            self.trashMany(ids)

    @Slot(str, bool)
    def ignore(self, entry_id, on):
        entry_id = self.real(entry_id)
        ignored = [i for i in (self._app.pref("ignored") or []) if str(i).partition("|")[0] != entry_id]
        if on:
            before = self._ignored().get(entry_id) or set()
            ignored.append(entry_id + "|" + ",".join(sorted(before | set(self._issues.get(entry_id, [])))))
        self._app.setPref("ignored", ignored)
        self._reload(force=True)

    # ---- helpers for the editor --------------------------------------------------------------------------
    @Slot(str, int, bool, result=str)
    def generate(self, style, length, symbols):
        return generator.make(style, length, symbols, count=length)

    @Slot(str, str, str, str, result=int)
    def strength(self, password, label, username, url):
        """The same measure as the review's: with the site's name."""
        return strength.score(password, (label, username, sites.site_of(url).split(".")[0]))

    @Slot(str, result=str)
    def iconOf(self, url):
        return self._icon_files.get(sites.site_of(url), "")

    @Slot(str, str, result="QVariantList")
    def reusedBy(self, password, entry_id):
        """Other entries with this password (the editor warns before saving it again)."""
        if not password:
            return []
        return sorted(title_of(e) for e in self._entries.values()
                      if e["id"] != self.real(entry_id) and not e.get("trashed") and e.get("password") == password)[:4]

    @Slot(str, str, result="QVariantList")
    def forOtp(self, uri, query):
        """Entries a scanned code may belong to: the same site or issuer first (otpauth:// links, QR codes), or the
        ones a search finds."""
        config = totp.parse(uri) or {}
        issuer, account = fold(config.get("issuer")), fold(config.get("account"))
        words = fold(query).split()
        scored = []
        for e in self._entries.values():
            if e.get("trashed") or e.get("editable", True) is False:      # shared to be read only: the code would not stay
                continue
            hay = fold(" ".join([e.get("label") or "", e.get("url") or ""]))
            if words:
                if all(w in self._hay.get(e["id"], "") for w in words):
                    scored.append((0, fold(title_of(e)), self._row(e)))
                continue
            score = (2 if issuer and issuer in hay else 0) + (1 if account and account == fold(e.get("username")) else 0)
            if score:
                scored.append((-score, fold(title_of(e)), self._row(e)))
        return [r for _, _, r in sorted(scored, key=lambda x: x[:2])][:8]

    @Slot(str, str)
    def addCode(self, entry_id, uri):
        e = self._entries.get(self.real(entry_id))
        config = totp.parse(uri)
        if not e or not config or not self._vault:
            return
        before = list(e.get("customFields") or [])
        fields = [f for i, f in enumerate(before) if i != totp.find(before)]
        fields.append({"label": totp.FIELD_LABEL, "type": "secret", "value": totp.uri(config, e.get("username"), e.get("label"))})
        self._vault.save_entry({**e, "customFields": fields}, ["customFields"])
        self._changed_here()
        # the code it replaces may be the only way into the account: it can come back
        self._said("code_added", self._put_back("customFields", {e["id"]: before}))

    # ---- folders and tags: kept in the vault like the entries, so they show at once and work offline ---------
    @Slot(str, str, result=str)
    def createFolder(self, label, parent=""):
        label = label.strip()
        if not label or not self._vault:
            return ""
        parent = self.real(parent or "") or ROOT_FOLDER
        folder_id = self._vault.save_group("folder", {"label": label, "parent": parent, "favorite": False})
        self._open([p["id"] for p in self._paths.get(parent, [])])
        self._changed_here()
        self._said("folder_created", None, None, label)
        return folder_id

    def _change_group(self, what, group_id, **fields):
        group = (self._folders if what == "folder" else self._tags).get(self.real(group_id))
        fields = {k: v for k, v in fields.items() if group and group.get(k) != v}
        if not group or not fields or not self._vault:
            return None
        before = {k: group.get(k) for k in fields}
        self._vault.save_group(what, {**group, **fields}, list(fields))
        self._changed_here()
        return lambda: self._vault.save_group(what, {**(self._folders if what == "folder" else self._tags).get(self.real(group_id), group), **before},
                                              list(before))

    @Slot(str, str)
    def renameFolder(self, folder_id, label):
        if label.strip():
            self._change_group("folder", folder_id, label=label.strip())

    @Slot(str, bool)
    def favoriteFolder(self, folder_id, on):
        self._change_group("folder", folder_id, favorite=bool(on))

    @Slot(str, str, result=bool)
    def canMoveFolder(self, folder_id, parent):
        """Not into itself, nor into one it holds, nor where it already is."""
        folder_id, parent = self.real(folder_id), self.real(parent or "") or ROOT_FOLDER
        folder = self._folders.get(folder_id)
        if not folder or folder.get("parent") == parent or parent == folder_id:
            return False
        return all(p["id"] != folder_id for p in self._paths.get(parent, []))

    @Slot(str, str)
    def moveFolder(self, folder_id, parent):
        if not self.canMoveFolder(folder_id, parent):
            return
        parent = self.real(parent or "") or ROOT_FOLDER
        undo = self._change_group("folder", folder_id, parent=parent)
        self._open([p["id"] for p in self._paths.get(parent, [])])
        if undo:
            self._said("folder_moved", undo, None, (self._folders.get(parent) or {}).get("label") or self._app.t["folder_top"])

    @Slot(str, bool)
    def deleteFolder(self, folder_id, with_content):
        """To the trash, with what it holds (restoring it brings everything back), or after what it holds moved up."""
        folder_id = self.real(folder_id)
        folder = self._folders.get(folder_id)
        if not folder or not self._vault:
            return
        up = folder.get("parent") or ROOT_FOLDER
        moved, lifted = {}, []
        if not with_content:
            for e in self._entries.values():
                if e.get("folder") == folder_id and not e.get("trashed"):
                    moved[e["id"]] = folder_id
                    self._vault.save_entry({**e, "folder": up}, ["folder"], write=False)
            for f in self._live_folders():
                if f.get("parent") == folder_id:
                    lifted.append(f["id"])
                    self._vault.save_group("folder", {**f, "parent": up}, ["parent"], write=False)
        if self._category == "folder:" + folder_id:
            self.setCategory("folder:" + up if up in self._folders else "all")
        self._vault.trash(folder_id, what="folder")
        self._changed_here()

        def undo():
            self._vault.restore(folder_id, what="folder")
            self._put_back("folder", moved)()
            for child in lifted:
                if self.real(child) in self._folders:
                    self._vault.save_group("folder", {**self._folders[self.real(child)], "parent": folder_id}, ["parent"])
        self._said("folder_deleted", undo, None, folder["label"])

    @Slot(str, str, result=str)
    def createTag(self, label, color):
        label = label.strip()
        if not label or not self._vault:
            return ""
        same = next((t["id"] for t in self._tag_rows if fold(t["label"]) == fold(label)), "")
        if same:
            return same
        tag_id = self._vault.save_group("tag", {"label": label, "color": color or TILES[0], "favorite": False})
        self._changed_here()
        self._said("tag_created", None, None, label)
        return tag_id

    @Slot(str, str, str)
    def changeTag(self, tag_id, label, color):
        if label.strip():
            self._change_group("tag", tag_id, label=label.strip(), color=color or TILES[0])

    @Slot(str, bool)
    def favoriteTag(self, tag_id, on):
        self._change_group("tag", tag_id, favorite=bool(on))

    @Slot(str)
    def deleteTag(self, tag_id):
        tag = self._tags.get(self.real(tag_id))
        if tag and self._vault:
            self._vault.trash(tag["id"], what="tag")
            self._changed_here()
            self._said("tag_deleted", lambda: self._vault.restore(tag["id"], what="tag"), None, tag["label"])

    # ---- what needs the cloud now (sharing, history, the account's alerts, the site's change page) ------------
    def _online_job(self, what, fn, then=None, undo=None):
        """A change only the cloud can make. The window shows it done already; refused, undo() puts things
        back and done(what, False, why) brings the reason up in a dialog."""
        api, vault = self.api(), self._vault
        if api is None or vault is None:
            return

        def back(fn):
            if vault is self._vault:                   # else another account: none of its business
                fn()

        def failed(message):
            if undo:
                self._ran.emit(lambda: back(undo))
            self._ran.emit(lambda: back(lambda: self.done.emit(what, False, message)))

        def run():
            try:
                result = fn(api)
            except ApiError as error:
                failed(self._app.t["error_offline_action"] if error.status == 0 else self._app.t["error_server"])
                return
            except Exception:
                traceback.print_exc()
                failed(self._app.t["error_server"])
                return
            if then:
                self._ran.emit(lambda: back(lambda: then(result)))
            self._ran.emit(lambda: back(lambda: self.done.emit(what, True, "")))
        self._pool.submit(run)

    def _settle(self, put_away):
        """The cloud said yes: the change made here is put away once a sync has read it back, never before (it would
        vanish, then come back)."""
        self._settling.append(put_away)
        self.poll()

    @Slot(str)
    def loadHistory(self, entry_id):
        entry_id = self.real(entry_id)
        if entry_id.startswith("local-"):
            self.historyReady.emit(entry_id, [])
            return
        watched = ("password", "username", "label", "url", "notes", "customFields")

        def then(revisions):
            versions = [v for v in (normalize({**r, "id": r.get("id")}) for r in revisions or []) if v]
            versions.sort(key=lambda v: (v["created"], v["edited"]))
            rows, kept, last = [], {}, None
            for v in versions:                       # what each version changed from the one before it
                what = [f for f in watched if last is None or last.get(f) != v.get(f)]
                if what:
                    kept[v["id"]] = v
                    rows.append({"revision": v["id"], "password": v["password"], "username": v["username"], "edited": v["created"] or v["edited"],
                                 "what": ", ".join(self._app.t["history_" + f] for f in what) if last else self._app.t["history_created"]})
                last = v
            self._revisions = {entry_id: kept}
            self.historyReady.emit(entry_id, rows[::-1])
        self._online_job("history", lambda api: api.history(entry_id), then)

    @Slot(str, str)
    def useRevision(self, entry_id, revision):
        """Back to an earlier version (as a new one: the present one stays in the history). Its folder, its tags
        and the star are of today."""
        entry_id = self.real(entry_id)
        old = self._revisions.get(entry_id, {}).get(revision)
        e = self._entries.get(entry_id)
        if not e or not old or not self._vault:
            return
        fields = [f for f in ("password", "username", "label", "url", "notes", "customFields") if old.get(f) != e.get(f)]
        if not fields:
            return
        before = {f: e.get(f) for f in fields}
        self._vault.save_entry({**e, **{f: old[f] for f in fields}}, fields)
        self._changed_here()
        self._said("history_used", lambda: self._vault.save_entry({**self._entries.get(entry_id, e), **before}, fields))

    @Slot(str)
    def findRecipients(self, search):
        if len(search.strip()) < 2:
            self.recipientsReady.emit(search, [])
            return
        me = self._app.account()[1] if self._app.account() else ""

        def then(rows):
            self.recipientsReady.emit(search, [{"id": r.get("id"), "name": r.get("name") or r.get("id")}
                                       for r in rows if r.get("id") and r.get("id") != me])
        self._online_job("recipients", lambda api: api.recipients(search.strip()), then)

    @Slot("QVariantList", str, str, bool, bool, int)
    def share(self, ids, user_id, name, editable, shareable, days):
        """Share one entry or several with someone. days: how long (0: until it is stopped)."""
        expires = int(time.time()) + days * 86400 if days else 0
        ids = [i for i in self._known(ids)["entry"] if not self._entries[i].get("trashed")]
        made = []
        for entry_id in ids:
            local_id = "pending-" + uuid.uuid4().hex
            made.append(local_id)
            self._local_shares.append({"id": local_id, "password": entry_id, "owner": {}, "receiver": {"id": user_id, "name": name or user_id},
                                       "editable": bool(editable), "shareable": bool(shareable), "expires": expires, "pending": True})
        if not made:
            return
        self.changed.emit()
        vault = self._vault

        def forget():
            self._local_shares = [x for x in self._local_shares if x["id"] not in made]

        def job(api):
            trouble = vault.push(api, self._refused, self._moved.emit)     # one just added has to be in the cloud first
            for entry_id in ids:
                if vault.real(entry_id).startswith("local-"):
                    raise trouble or ApiError(400)
                api.share(vault.real(entry_id), user_id, editable, shareable, expires)
                vault.touch(entry_id)

        def undo():
            forget()
            self.changed.emit()
            self.poll()                              # of several, some may have gone through
        self._online_job("share", job, lambda _r: self._settle(forget), undo=undo)
        self._said("shared_many", None, len(ids), name or user_id)

    @Slot(str, bool, bool, int)
    def changeShare(self, share_id, editable, shareable, expires):
        if share_id.startswith("pending-"):
            return
        edit = {"editable": bool(editable), "shareable": bool(shareable), "expires": int(expires or 0)}
        self._share_edits[share_id] = edit
        self.changed.emit()

        def forget(*_):
            if self._share_edits.get(share_id) is edit:
                self._share_edits.pop(share_id, None)
        self._online_job("share", lambda api: api.update_share(share_id, **edit), lambda _r: self._settle(forget),
                         undo=lambda: (forget(), self.changed.emit()))

    @Slot(int, result=int)
    def inDays(self, days):
        """The moment a share of that many days ends (0: none)."""
        return int(time.time()) + days * 86400 if days else 0

    @Slot(str)
    def unshare(self, share_id):
        if share_id.startswith("pending-"):
            return
        self._hidden_shares.add(share_id)
        self.changed.emit()
        vault = self._vault
        entry_id = next((s.get("password") for s in vault.shares if s.get("id") == share_id), "")

        def job(api):
            api.unshare(share_id)
            vault.touch(entry_id)
        self._online_job("share", job, lambda _r: self._settle(lambda: self._hidden_shares.discard(share_id)),
                         undo=lambda: (self._hidden_shares.discard(share_id), self.changed.emit()))
        self._said("share_stopped")

    # the account's alerts, kept by the cloud (the same as in the web app)
    CLOUD_SETTINGS = ("user.mail.security", "user.mail.shares", "user.notification.security", "user.notification.shares",
                      "user.password.security.duplicates", "user.password.security.age")

    @js_property(notify=cloudSettingsChanged)
    def cloudSettings(self):
        return self._cloud_settings

    @Slot()
    def loadCloudSettings(self):
        def then(values):
            self._cloud_settings = {k.split(".", 1)[1].replace(".", "_"): v for k, v in values.items()}
            self.cloudSettingsChanged.emit()
        self._online_job("settings", lambda api: api.settings(self.CLOUD_SETTINGS), then)

    @Slot(str, "QVariant")
    def setCloudSetting(self, key, value):
        full = next((k for k in self.CLOUD_SETTINGS if k.split(".", 1)[1].replace(".", "_") == key), "")
        if not full:
            return
        before = self._cloud_settings
        self._cloud_settings = {**before, key: value}
        self.cloudSettingsChanged.emit()

        def undo():
            self._cloud_settings = before
            self.cloudSettingsChanged.emit()
        self._online_job("settings_save", lambda api: api.set_settings({full: value}), undo=undo)

    @Slot(str)
    def changePassword(self, entry_id):
        """The site's own page for a new password (/.well-known/change-password), else the site itself."""
        e = self._entries.get(self.real(entry_id))
        if not e:
            return
        link = sites.link(e.get("url"))
        host = sites.host(e.get("url"))
        if not host:
            return

        # at once: the window says the page is coming; without an answer from the cloud, the site itself opens
        self._app.toast.emit(self._app.t["change_opening"])
        api = self.api()

        def run():
            try:
                url = api.change_url(host) if api else ""
            except Exception:
                url = ""
            self._ran.emit(lambda: self._app.openUrl(url if url.startswith("https://") else link))
        threading.Thread(target=run, daemon=True).start()

    # ---- site icons ----------------------------------------------------------------------------------------
    def _fetch_icon(self, site):
        if not site or site in self._icon_asked:
            return
        self._icon_asked.add(site)
        miss = ICONS / f"{site}.none"
        try:
            if time.time() - miss.stat().st_mtime < ICON_RETRY:
                return
        except OSError:
            pass
        api, account = self.api(), self._app.account()
        if api is None:
            return

        def run():
            try:
                raw = api.favicon(site, 64)
            except ApiError:
                self._icon_asked.discard(site)      # offline: asked again later
                return
            if account != self._app.account():
                return
            if not raw:
                miss.touch()
                return
            path = ICONS / f"{site}.png"
            try:
                from PySide6.QtGui import QImage
                image = QImage.fromData(raw)
                if image.isNull() or image.width() < 16:
                    miss.touch()
                    return
                if account != self._app.account() or not image.save(str(path), "PNG"):
                    return                          # signed out meanwhile: no trace of its sites
            except Exception:
                return
            self._icon_ready.emit(site)
        self._icons.submit(run)

    def _icon_arrived(self, site):
        path = ICONS / f"{site}.png"
        self._icon_files[site] = QUrl.fromLocalFile(str(path)).toString() + f"?{int(time.time())}"
        for row in self._rows.values():
            if row["site"] == site:
                row["icon"] = self._icon_files[site]
        self.iconsChanged.emit()
        self._icons_soon.start()

    @Slot(str, result=str)
    def iconFor(self, site):
        return self._icon_files.get(site, "")

    # ---- import and export ---------------------------------------------------------------------------------
    @Slot(str)
    def readImport(self, path):
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path

        entries = self._entries

        def key(e):
            site = sites.site_of(e.get("url"))         # without a site, only its name tells two entries apart
            return site or "name:" + fold(e.get("label")), fold(e.get("username")), e.get("password")

        def run():
            try:
                result = importer.read(path)
            except Exception:  # noqa: BLE001 - the window waits for an answer, whatever the file holds
                traceback.print_exc()
                result = {"error": "unreadable"}
            if result.get("rows") is not None:
                known = {key(e) for e in entries.values() if not e.get("trashed")}
                fresh = []
                for r in result["rows"]:
                    if key(r) not in known:
                        known.add(key(r))              # twice in the file: once here
                        fresh.append(r)
                result["duplicates"] = len(result["rows"]) - len(fresh)
                result["rows"] = fresh
            self._import = result
            preview = {k: v for k, v in result.items() if k != "rows"}
            preview["count"] = len(result.get("rows") or [])
            preview["codes"] = sum(1 for r in result.get("rows") or [] if r.get("otp"))
            self.importReady.emit(preview)
        threading.Thread(target=run, daemon=True).start()

    @Slot()
    def dropImport(self):
        """The dialog is closed: the passwords read from the file do not stay in memory."""
        self._import = None

    @Slot(result=int)
    def confirmImport(self):
        rows = (self._import or {}).get("rows") or []
        if not self._vault:
            return 0
        places = {(f["parent"], fold(f["label"])): f["id"] for f in self._live_folders()}
        tags = {fold(t["label"]): t["id"] for t in self._tag_rows}
        for r in rows:
            fields = list(r.get("fields") or [])
            config = totp.parse(r.get("otp") or "")
            if config:
                fields.append({"label": totp.FIELD_LABEL, "type": "secret", "value": totp.uri(config, r["username"], r["label"])})
            elif r.get("otp"):                               # a kind of code this app does not make: kept as it is
                fields.append({"label": totp.FIELD_LABEL, "type": "secret", "value": r["otp"]})
            folder = ROOT_FOLDER
            for label in r.get("folder") or []:              # « Travail/Clients »: each step, made when it is missing
                key = (folder, fold(label))
                if key not in places:
                    places[key] = self._vault.save_group("folder", {"label": label, "parent": folder, "favorite": False}, write=False)
                folder = places[key]
            mine = []
            for label in r.get("tags") or []:
                if fold(label) not in tags:
                    color = TILES[len(tags) % len(TILES)]
                    tags[fold(label)] = self._vault.save_group("tag", {"label": label, "color": color, "favorite": False}, write=False)
                mine.append(tags[fold(label)])
            self._vault.save_entry({"label": r["label"] or sites.site_of(r["url"]) or r["username"], "username": r["username"],
                                    "password": r["password"], "url": r["url"], "notes": r.get("notes") or "",
                                    "customFields": fields, "folder": folder, "favorite": bool(r.get("favorite")),
                                    "tags": mine}, write=False)
        self._vault.save()
        self._import = None
        self._changed_here()
        return len(rows)

    @Slot(str, result=bool)
    def exportCsv(self, path):
        """Every entry, readable by Chrome, Firefox, Bitwarden, Apple Passwords; with its folder, its tags and its
        own fields, which this app's import puts back."""
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)                         # a file already there keeps its rights otherwise
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
                out = csv.writer(handle)
                out.writerow(["name", "url", "username", "password", "note", "totp", "folder", "tags", "favorite", "fields"])
                for e in sorted(self._entries.values(), key=lambda e: fold(title_of(e))):
                    if e.get("trashed"):
                        continue
                    fields = e.get("customFields") or []
                    index = totp.find(fields)
                    otp = totp.parse(fields[index]["value"]) if index >= 0 else None
                    others = [f for i, f in enumerate(fields) if i != index and f.get("type") != "data"]
                    out.writerow([e.get("label") or "", e.get("url") or "", e.get("username") or "", e.get("password") or "",
                                  e.get("notes") or "", totp.uri(otp, e.get("username"), e.get("label")) if otp else "",
                                  "/".join(p["label"].replace("/", "∕") for p in self._paths.get(e.get("folder"), [])),
                                  ",".join(t["label"].replace(",", " ") for t in self._rows[e["id"]]["tags"]),
                                  "1" if e.get("favorite") else "", json.dumps(others, ensure_ascii=False) if others else ""])
            return True
        except OSError:
            return False

    @Slot(result=str)
    def exportName(self):
        return str(Path.home() / f"{self._app.t['export_file']}-{time.strftime('%Y-%m-%d')}.csv")
