"""The tasks of the account, offline first: a copy of the lists and tasks of the cloud in SQLite, what changed
here since, and how the two meet again.

Each task keeps the version the cloud had when the two were last in step (its base). A change made here is
written at once and shows at once; it goes to the cloud on the next sync:

- the cloud did not move: the task is sent with If-Match on its ETag;
- the cloud changed it meanwhile (412): the two are merged property by property (todo.merge), the change
  made here winning on a property changed on both sides;
- the cloud no longer has it: it is created again rather than losing what was typed;
- deleted here, changed elsewhere: the change wins, the task comes back.

Lists too are made, renamed, recoloured and deleted here first, then in the cloud; a task moved to another
list is created there, then removed from the first. A sync reads only what changed in each list since the
last one (RFC 6578). Pure Python (no Qt): the window and the reminders run it on a worker thread; every
method takes the lock. Notes, KRunner and « Ajouter à Tâches » write here too (SQLite takes care of two
processes writing): the running instance sends their tasks.
"""
import hashlib
import json
import re
import sqlite3
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

import system
from tasks_core import todo
from tasks_core.dav import DavError

DATA = system.DATA
DB = DATA / "tasks.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS lists (
    href TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '', ord INTEGER NOT NULL DEFAULT 0,
    token TEXT NOT NULL DEFAULT '', readonly INTEGER NOT NULL DEFAULT 0, shared INTEGER NOT NULL DEFAULT 0,
    owner TEXT NOT NULL DEFAULT '', events INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT '',
    b_name TEXT, b_color TEXT);
CREATE TABLE IF NOT EXISTS tasks (
    key TEXT PRIMARY KEY, href TEXT UNIQUE, list TEXT NOT NULL, uid TEXT NOT NULL DEFAULT '', etag TEXT NOT NULL DEFAULT '',
    ics TEXT NOT NULL, base TEXT, deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 0,
    old_href TEXT, old_etag TEXT, data TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS tasks_list ON tasks (list);
CREATE INDEX IF NOT EXISTS tasks_uid ON tasks (uid);
CREATE TABLE IF NOT EXISTS events (week TEXT PRIMARY KEY, at INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fired (uid TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (uid, at));
CREATE TABLE IF NOT EXISTS snoozed (uid TEXT PRIMARY KEY, until INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""
# what came later, added to a copy made before
MORE = (("lists", "owner_uid", "TEXT NOT NULL DEFAULT ''"), ("lists", "shares", "TEXT NOT NULL DEFAULT '[]'"),
        ("lists", "public", "TEXT NOT NULL DEFAULT ''"), ("tasks", "clash", "TEXT NOT NULL DEFAULT ''"))
BOARD_EVERY = 300                # a board of the Kanban says nothing of what changed in it: read whole, at most this often
DIRTY = "(deleted = 1 OR href IS NULL OR base IS NULL OR ics <> base)"
# a task never sent and deleted here: nothing to tell the cloud
GONE = "(deleted = 1 AND href IS NULL AND old_href IS NULL)"
COLORS = ("#002FA7", "#F0A202", "#2F7D6D", "#C8381E", "#1A5F7A", "#7A4FBF", "#0F2440")


def transient(error):
    """The network, the account, or the whole cloud (maintenance): everything waits. Anything else concerns the one
    thing asked, and the rest of the sync goes on."""
    return error.status in (0, 401, 429) or error.status >= 500 and error.status not in (500, 507)


def slug(name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "liste"
    return f"{base}-{uuid.uuid4().hex[:6]}"


class Store:
    def __init__(self, user, path=None, default_name="Tâches", existing_only=False):
        self.user = user
        self.path = Path(path or DB)
        self.default_name = default_name
        self.lock = threading.RLock()
        if not existing_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        target = self.path.resolve().as_uri() + "?mode=rw" if existing_only else str(self.path)
        self.db = sqlite3.connect(target, uri=existing_only, check_same_thread=False, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.hold = ()
        self.moved = {}                 # lists made here: their address before → the cloud's
        self._late, self._ctags = None, {}
        self._before = None             # what the change under way found: {key: its row, or None when it made it}
        self.refused = {}               # task made here that the cloud refuses → the status it answered; it stays here
        self._read_at = {}              # board → when it was last read whole
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            if not existing_only:
                self.db.executescript(SCHEMA)
                for table, column, kind in MORE:
                    if all(c["name"] != column for c in self.db.execute(f"PRAGMA table_info({table})")):
                        self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            owner = self.meta("user")
            # Desktop widgets may write an existing task, but never initialize or reset an account.
            if existing_only and owner != user:
                self.db.close()
                raise ValueError("task account changed")
            if owner and owner != user:
                self._wipe()
            if not existing_only:
                self.set_meta("user", user)
                if self.meta("index") != str(todo.VERSION):          # read again from the texts: an older Tâches kept less
                    for row in self.db.execute("SELECT key, ics FROM tasks").fetchall():
                        self.db.execute("UPDATE tasks SET data = ? WHERE key = ?", (json.dumps(todo.index(row["ics"]) or {}), row["key"]))
                    self.set_meta("index", todo.VERSION)

    # ---- small helpers ---------------------------------------------------------------------------------------
    def meta(self, key, default=""):
        with self.lock:
            row = self.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
            return row["v"] if row else default

    def set_meta(self, key, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, str(value)))

    def _wipe(self):
        self.db.executescript("DELETE FROM tasks; DELETE FROM lists; DELETE FROM events; DELETE FROM fired; DELETE FROM snoozed; DELETE FROM meta;")

    def forget(self):
        """Signed out, or another account. Closed too: a sync still running cannot write the tasks of this account among
        those of the next one."""
        with self.lock:
            self._wipe()
            self.db.close()

    def close(self):
        with self.lock:
            self.db.close()

    @property
    def synced_at(self):
        return int(self.meta("synced_at", "0") or 0)

    @property
    def loaded(self):
        return self.synced_at > 0

    def version(self):
        """Changes when anything was written (here or by another process): the window reloads then."""
        with self.lock:
            return self.db.execute("PRAGMA data_version").fetchone()[0], \
                self.db.execute("SELECT COALESCE(SUM(rev), 0) + COUNT(*) FROM tasks").fetchone()[0]

    # ---- what the window shows -------------------------------------------------------------------------------
    def lists(self):
        with self.lock:
            rows = self.db.execute("SELECT * FROM lists WHERE state <> 'deleted' ORDER BY ord, name").fetchall()
        return [dict(r, shares=json.loads(r["shares"] or "[]")) if "shares" in r.keys() else dict(r) for r in rows]

    def list(self, href):
        with self.lock:
            row = self.db.execute("SELECT * FROM lists WHERE href = ?", (href,)).fetchone()
            return dict(row) if row else None

    def tasks(self):
        """Every task not deleted here: its index (todo.index) with key, list and pending."""
        with self.lock:
            rows = self.db.execute(f"SELECT key, list, href, data, clash, {DIRTY} AS pending FROM tasks WHERE deleted = 0").fetchall()
        out = []
        for r in rows:
            data = json.loads(r["data"] or "{}")
            data.update(key=r["key"], list=r["list"], pending=bool(r["pending"]), href=r["href"] or "",
                        clash=json.loads(r["clash"]) if r["clash"] else [])
            out.append(data)
        return out

    def task(self, key):
        with self.lock:
            row = self.db.execute(f"SELECT *, {DIRTY} AS pending FROM tasks WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        data = json.loads(row["data"] or "{}")
        data.update(key=row["key"], list=row["list"], pending=bool(row["pending"]), ics=row["ics"], href=row["href"] or "",
                    deleted=bool(row["deleted"]))
        return data

    def by_uid(self, uid):
        with self.lock:
            row = self.db.execute("SELECT key FROM tasks WHERE (uid = ? OR href LIKE ?) AND deleted = 0",
                                  (uid, "%/" + uid if uid.endswith(".ics") else uid)).fetchone()
            return row["key"] if row else ""

    def pending_count(self):
        with self.lock:
            tasks = self.db.execute(f"SELECT COUNT(*) FROM tasks WHERE {DIRTY} AND NOT {GONE}").fetchone()[0]
            return tasks + self.db.execute("SELECT COUNT(*) FROM lists WHERE state <> ''").fetchone()[0]

    # ---- lists, changed here -------------------------------------------------------------------------------
    def create_list(self, name, color=None):
        href = "local:" + uuid.uuid4().hex
        with self.lock:
            used = {r["color"] for r in self.lists()}
            color = color or next((c for c in COLORS if c not in used), COLORS[0])
            order = (self.db.execute("SELECT COALESCE(MAX(ord), 0) FROM lists").fetchone()[0] or 0) + 1
            self.db.execute("INSERT INTO lists (href, name, color, ord, state) VALUES (?, ?, ?, ?, 'new')",
                            (href, name.strip() or self.default_name, color, order))
        return href

    def default_list(self, preferred=""):
        """Where a task goes when nothing says: the chosen one, the first list that holds only tasks, any
        writable one, else a new « Tâches » (made in the cloud on the next sync)."""
        lists = [l for l in self.lists() if not l["readonly"]]
        for l in lists:
            if l["href"] == preferred:
                return l["href"]
        for l in lists:
            if not l["events"]:
                return l["href"]
        if lists:
            return lists[0]["href"]
        return self.create_list(self.default_name)

    def edit_list(self, href, name=None, color=None):
        with self.lock:
            row = self.list(href)
            if row is None or row["readonly"]:
                return
            if row["state"] == "" :
                self.db.execute("UPDATE lists SET b_name = name, b_color = color WHERE href = ?", (href,))
            self.db.execute("UPDATE lists SET name = COALESCE(?, name), color = COALESCE(?, color), "
                            "state = CASE WHEN state = 'new' THEN 'new' ELSE 'changed' END WHERE href = ?",
                            (name.strip() if name else None, color, href))

    def reorder_lists(self, hrefs):
        """The order of the side column (dragged there): here at once, in the cloud next (calendar-order)."""
        with self.lock:
            dirty = set(json.loads(self.meta("order_dirty", "[]") or "[]"))
            for i, href in enumerate(hrefs, start=1):
                row = self.list(href)
                if row is None or row["ord"] == i:
                    continue
                self.db.execute("UPDATE lists SET ord = ? WHERE href = ?", (i, href))
                dirty.add(href)
            self.set_meta("order_dirty", json.dumps(sorted(dirty)))

    def delete_list(self, href):
        """The list and its tasks: here at once, in the cloud next."""
        with self.lock:
            row = self.list(href)
            if row is None:
                return
            if row["state"] == "new":
                self.db.execute("DELETE FROM lists WHERE href = ?", (href,))
                self.db.execute("DELETE FROM tasks WHERE list = ?", (href,))
                return
            self.db.execute("UPDATE lists SET state = 'deleted' WHERE href = ?", (href,))
            self.db.execute("DELETE FROM tasks WHERE list = ?", (href,))

    def keep_list(self, href):
        """« Annuler » before the cloud was told: the list stays, its tasks are read again. → False when it is too late"""
        with self.lock:
            n = self.db.execute("UPDATE lists SET state = '', token = '' WHERE href = ? AND state = 'deleted'", (href,)).rowcount
        if n:
            self.look_again(href)
        return bool(n)

    # ---- tasks, changed here ---------------------------------------------------------------------------------
    def change(self, do):
        """do() changes tasks. → what it takes to put them back (back)"""
        with self.lock:
            self._before = {}
            try:
                do()
                return self._before
            finally:
                self._before = None

    def _noted(self, key):
        if self._before is not None and key not in self._before:
            row = self.db.execute("SELECT * FROM tasks WHERE key = ?", (key,)).fetchone()
            self._before[key] = dict(row) if row else None

    def back(self, before):
        """« Annuler »: each task as it was, whatever the cloud was told meanwhile; the ones made go."""
        with self.lock:
            for key, was in before.items():
                row = self.db.execute("SELECT * FROM tasks WHERE key = ?", (key,)).fetchone()
                if was is None:
                    if row is not None:
                        self.db.execute("UPDATE tasks SET deleted = 1, rev = rev + 1 WHERE key = ?", (key,))
                elif row is None:                # gone from the cloud meanwhile: made again
                    self.db.execute("INSERT INTO tasks (key, list, uid, ics, data, rev) VALUES (?, ?, ?, ?, ?, 1)",
                                    (key, self.moved.get(was["list"], was["list"]), was["uid"], was["ics"], was["data"]))
                else:
                    home = self.moved.get(was["list"], was["list"])
                    if row["list"] != home:
                        if row["old_href"] and row["old_href"] == was["href"]:       # the cloud was not told: it never left
                            self.db.execute("UPDATE tasks SET list = ?, href = old_href, etag = old_etag, old_href = NULL, old_etag = NULL WHERE key = ?", (home, key))
                        else:
                            self.move(key, home)
                    self.db.execute("UPDATE tasks SET deleted = ? WHERE key = ?", (was["deleted"], key))
                    self._write(key, was["ics"])

    def _write(self, key, ics, bump=True):
        if bump:
            self._noted(key)
        data = todo.index(ics) or {}
        self.db.execute("UPDATE tasks SET ics = ?, data = ?, rev = rev + ? WHERE key = ?",
                        (ics, json.dumps(data), 1 if bump else 0, key))

    def add(self, list_href, fields, uid=None, ics=None):
        """ics: a task to copy (a duplicate, one brought in from a file), the fields put on top of it."""
        uid, ics = todo.copy(ics, fields, uid) if ics else todo.new(fields, uid)
        key = "t-" + uid
        list_href = self.moved.get(list_href, list_href)
        with self.lock:
            self._noted(key)
            self.db.execute("INSERT INTO tasks (key, list, uid, ics, data, rev) VALUES (?, ?, ?, ?, ?, 1)",
                            (key, list_href, uid, ics, json.dumps(todo.index(ics) or {})))
        return key

    def edit(self, key, fields):
        with self.lock:
            row = self.db.execute("SELECT ics FROM tasks WHERE key = ? AND deleted = 0", (key,)).fetchone()
            if row is None or self._readonly(key):
                return False
            ics = todo.update(row["ics"], fields)
            if ics == row["ics"]:
                return False
            self._write(key, ics)
            if {"due", "start", "alarm", "alarms"} & set(fields):
                self._unsnooze_key(key)              # « Dans 1 h » was said of the date before
            return True

    def forgive(self, key):
        """What both sides changed was seen (and settled): nothing to say about it any more."""
        with self.lock:
            self.db.execute("UPDATE tasks SET clash = '' WHERE key = ?", (key,))

    def settle(self, key, rest):
        """One of the questions was answered: the others stay."""
        with self.lock:
            self.db.execute("UPDATE tasks SET clash = ? WHERE key = ?", (json.dumps(rest) if rest else "", key))

    def discard(self, key):
        """What was changed here goes: the task as the cloud has it, or nothing when it never had it."""
        with self.lock:
            self.refused.pop(key, None)
            row = self.db.execute("SELECT base, href FROM tasks WHERE key = ?", (key,)).fetchone()
            if row is None:
                return
            if row["base"] is None or row["href"] is None:
                self.db.execute("DELETE FROM tasks WHERE key = ?", (key,))
            else:
                self.db.execute("UPDATE tasks SET deleted = 0 WHERE key = ?", (key,))
                self._write(key, row["base"])

    def _clashed(self, key, clash):
        if clash:
            self.db.execute("UPDATE tasks SET clash = ? WHERE key = ?", (json.dumps(clash), key))

    def _unsnooze_key(self, key):
        self.db.execute("DELETE FROM snoozed WHERE uid = (SELECT uid FROM tasks WHERE key = ?)", (key,))

    def _readonly(self, key):
        row = self.db.execute("SELECT l.readonly FROM tasks t JOIN lists l ON l.href = t.list WHERE t.key = ?", (key,)).fetchone()
        return bool(row and row["readonly"])

    def complete(self, key, done=True, real=False):
        """Done (or open again). A repeating task moves on to its next date; its done occurrence is kept as a
        new task. Returns the key of that copy, or "". real: the timer's dates replace the planned ones."""
        with self.lock:
            row = self.db.execute("SELECT ics, list FROM tasks WHERE key = ? AND deleted = 0", (key,)).fetchone()
            if row is None or self._readonly(key):
                return ""
            ics, copy = todo.complete(row["ics"], done, real)
            self._write(key, ics)
            self._unsnooze_key(key)
            if copy:
                index = todo.index(copy) or {}
                copy_key = "t-" + index.get("uid", uuid.uuid4().hex)
                self._noted(copy_key)
                self.db.execute("INSERT INTO tasks (key, list, uid, ics, data, rev) VALUES (?, ?, ?, ?, ?, 1)",
                                (copy_key, row["list"], index.get("uid", ""), copy, json.dumps(index)))
                return copy_key
            return ""

    def set_local(self, key, done):
        """A task of a read-only list changed through the cloud's own API (a card of Deck ticked through the Kanban):
        shown at once here, never sent back (rev unchanged); the next sync brings the cloud's copy."""
        with self.lock:
            row = self.db.execute("SELECT ics FROM tasks WHERE key = ? AND deleted = 0", (key,)).fetchone()
            if row is None:
                return
            ics, _ = todo.complete(row["ics"], done)
            self._write(key, ics, bump=False)

    def move(self, key, list_href):
        """To another list: created there on the next sync, then removed from the first (base stays the version the first
        list had: what changed there meanwhile is merged in)."""
        list_href = self.moved.get(list_href, list_href)
        with self.lock:
            row = self.db.execute("SELECT * FROM tasks WHERE key = ? AND deleted = 0", (key,)).fetchone()
            if row is None or row["list"] == list_href or self._readonly(key):
                return
            self._noted(key)
            if row["href"] and not row["old_href"]:
                self.db.execute("UPDATE tasks SET old_href = href, old_etag = etag WHERE key = ?", (key,))
            self.db.execute("UPDATE tasks SET list = ?, href = NULL, etag = '', rev = rev + 1 WHERE key = ?",
                            (list_href, key))

    def delete(self, *keys):
        """Deleted here at once, in the cloud next. Never sent: marked all the same, it may be on its way right now (it
        would come back from the cloud)."""
        with self.lock:
            for key in keys:
                self._noted(key)
                self.db.execute("UPDATE tasks SET deleted = 1, rev = rev + 1 WHERE key = ?", (key,))

    def restore(self, key, ics):
        """A task as it was (« Annuler » after a tick): written again, sent on the next sync."""
        with self.lock:
            if self.db.execute("SELECT 1 FROM tasks WHERE key = ?", (key,)).fetchone():
                self._write(key, ics)

    def undelete(self, *keys):
        with self.lock:
            for key in keys:
                self.db.execute("UPDATE tasks SET deleted = 0, rev = rev + 1 WHERE key = ?", (key,))

    # ---- reminders -----------------------------------------------------------------------------------------
    def fired(self, uid, at):
        with self.lock:
            return self.db.execute("SELECT 1 FROM fired WHERE uid = ? AND at = ?", (uid, at)).fetchone() is not None

    def mark_fired(self, uid, at):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO fired (uid, at) VALUES (?, ?)", (uid, at))
            self.db.execute("DELETE FROM fired WHERE at < ?", (int(time.time()) - 60 * 86400,))

    def snooze(self, uid, until):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO snoozed (uid, until) VALUES (?, ?)", (uid, int(until)))

    def snoozed(self):
        with self.lock:
            return {r["uid"]: r["until"] for r in self.db.execute("SELECT * FROM snoozed")}

    def unsnooze(self, uid):
        with self.lock:
            self.db.execute("DELETE FROM snoozed WHERE uid = ?", (uid,))

    # ---- the agenda, for the day and the week ------------------------------------------------------------------
    def agendas(self):
        return json.loads(self.meta("agendas", "[]") or "[]")

    def events(self):
        """{monday: [event]} of the weeks read so far."""
        with self.lock:
            return {r["week"]: json.loads(r["data"]) for r in self.db.execute("SELECT week, data FROM events")}

    def events_read(self, week):
        with self.lock:
            row = self.db.execute("SELECT at FROM events WHERE week = ?", (week,)).fetchone()
            return row["at"] if row else 0

    def pull_events(self, client, week, end):
        """week: its monday; end: the monday after."""
        found = client.events([a for a in self.agendas() if a.get("enabled", True)], todo.epoch(week), todo.epoch(end))
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO events (week, at, data) VALUES (?, ?, ?)", (week, int(time.time()), json.dumps(found)))
            self.db.execute("DELETE FROM events WHERE week NOT IN (SELECT week FROM events ORDER BY at DESC LIMIT 60)")

    # ---- sync ------------------------------------------------------------------------------------------------
    def sync(self, client, report=None):
        self._late = None
        home = self.meta("home")
        if not home:
            home, _books = client.homes()
            self.set_meta("home", home)
        self._push_lists(client, home, report)
        self._read_lists(client, home)
        self._push_tasks(client, report)
        for row in self.lists():
            if row["state"] in ("", "changed"):
                try:
                    self._pull_list(client, row)
                except DavError as error:
                    if transient(error):
                        raise
                    if error.status != 404:        # 404: deleted since the lists were read, the next sync says so
                        self._late = error
        self._push_tasks(client, report)
        self.set_meta("synced_at", int(time.time()))
        if self._late is not None:
            raise self._late                       # one list or task could not: said once everything else is done

    def _push_lists(self, client, home, report=None):
        with self.lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM lists WHERE state <> ''")]
        for row in rows:
            if row["state"] == "new":
                try:
                    href = client.make_list(home, slug(row["name"]), row["name"], row["color"])
                except DavError as error:
                    if transient(error):
                        raise
                    self._late = error             # it waits here with its tasks, the others go on
                    continue
                with self.lock:
                    # renamed while the cloud was making it: the new name goes next
                    made = self.db.execute("UPDATE lists SET href = ?, b_name = ?, b_color = ?, state = CASE WHEN name = ? "
                                           "AND color = ? THEN '' ELSE 'changed' END WHERE href = ?",
                                           (href, row["name"], row["color"], row["name"], row["color"], row["href"])).rowcount
                    if made:
                        self.db.execute("UPDATE tasks SET list = ? WHERE list = ?", (href, row["href"]))
                        self.moved[row["href"]] = href
                        # its place in the side column goes with it (the cloud would put it first)
                        dirty = set(json.loads(self.meta("order_dirty", "[]") or "[]")) - {row["href"]}
                        self.set_meta("order_dirty", json.dumps(sorted(dirty | {href})))
                if not made:                       # deleted here while the cloud was making it
                    client.delete(href)
            elif row["state"] == "changed":
                try:
                    client.set_list(row["href"], name=row["name"] if row["name"] != row["b_name"] else None,
                                    color=row["color"] if row["color"] != row["b_color"] else None)
                except DavError as error:
                    if transient(error):
                        raise
                    if report and error.status != 404:
                        report(row["name"], error)
                with self.lock:
                    self.db.execute("UPDATE lists SET b_name = ?, b_color = ?, state = CASE WHEN name = ? AND color = ? "
                                    "THEN '' ELSE 'changed' END WHERE href = ? AND state = 'changed'",
                                    (row["name"], row["color"], row["name"], row["color"], row["href"]))
            elif row["state"] == "deleted":
                try:
                    client.delete(row["href"])
                except DavError as error:
                    if transient(error):
                        raise
                    if report:
                        report(row["name"], error)
                with self.lock:
                    self.db.execute("DELETE FROM lists WHERE href = ?", (row["href"],))
        # the order changed here (lists dragged in the side column)
        sent = {}
        for href in json.loads(self.meta("order_dirty", "[]") or "[]"):
            row = self.list(href)
            sent[href] = row["ord"] if row is not None else None
            if row is not None and row["state"] == "" and not href.startswith("local:"):
                try:
                    client.set_list(href, order=row["ord"])
                except DavError as error:
                    if transient(error):
                        raise
        with self.lock:                 # dragged again meanwhile: that one is still to send
            left = []
            for href in json.loads(self.meta("order_dirty", "[]") or "[]"):
                row = self.list(href)
                if row is not None and (href not in sent or row["ord"] != sent[href]):
                    left.append(href)
            self.set_meta("order_dirty", json.dumps(left))

    def _read_lists(self, client, home):
        found = {c["href"]: c for c in client.collections(home)}
        self.set_meta("agendas", json.dumps(client.agendas))
        self.set_meta("trashed", len(client.trashed))
        with self.lock:
            local = {r["href"]: dict(r) for r in self.db.execute("SELECT * FROM lists")}
            moved = set(json.loads(self.meta("order_dirty", "[]") or "[]"))       # dragged here since: its place stays
            for href, c in found.items():
                row = local.get(href)
                if row is None:
                    self.db.execute("INSERT INTO lists (href, name, color, ord, readonly, shared, owner, events) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                    (href, c["name"], c["color"] or COLORS[0], c["order"], int(c["readonly"]),
                                     int(c["shared"]), c["owner_name"], int(c.get("events", False))))
                elif row["state"] == "":
                    self.db.execute("UPDATE lists SET name = ?, color = ?, ord = ?, readonly = ?, shared = ?, owner = ?, "
                                    "events = ? WHERE href = ?",
                                    (c["name"], c["color"] or row["color"], row["ord"] if href in moved else c["order"], int(c["readonly"]), int(c["shared"]),
                                     c["owner_name"], int(c.get("events", False)), href))
            for href, c in found.items():
                self.db.execute("UPDATE lists SET owner_uid = ?, shares = ?, public = ? WHERE href = ?",
                                (c["owner_uid"], json.dumps(c["shares"]), c["public"], href))
            self._ctags = {href: c["ctag"] for href, c in found.items()}
            for href, row in local.items():
                if href in found or row["state"] in ("new", "deleted") or href.startswith("local:"):
                    continue
                # gone from the cloud: its tasks changed here go to the default list, the others go
                self.db.execute("DELETE FROM lists WHERE href = ?", (href,))
                kept = [r["key"] for r in self.db.execute(f"SELECT key FROM tasks WHERE list = ? AND {DIRTY}", (href,))]
                self.db.execute(f"DELETE FROM tasks WHERE list = ? AND NOT {DIRTY}", (href,))
                if kept:
                    target = self.default_list()
                    self.db.execute(f"UPDATE tasks SET list = ?, href = NULL, base = NULL, etag = '', old_href = NULL "
                                    f"WHERE key IN ({','.join('?' * len(kept))})", (target, *kept))

    def _apply_remote(self, list_href, href, etag, ics):
        index = todo.index(ics)
        if index is None:
            return
        with self.lock:
            row = self.db.execute(f"SELECT *, {DIRTY} AS dirty FROM tasks WHERE href = ?", (href,)).fetchone()
            if row is None:
                # a task this computer created and sent, whose answer was lost: found by its uid
                row = self.db.execute(f"SELECT *, {DIRTY} AS dirty FROM tasks WHERE uid = ? AND list = ? AND href IS NULL",
                                      (index["uid"], list_href)).fetchone()
                if row is None:
                    key = "t-" + index["uid"] if index["uid"] else "h-" + hashlib.md5(href.encode()).hexdigest()
                    if self.db.execute("SELECT 1 FROM tasks WHERE key = ?", (key,)).fetchone():
                        key = "h-" + hashlib.md5(href.encode()).hexdigest()
                    self.db.execute("INSERT OR REPLACE INTO tasks (key, href, list, uid, etag, ics, base, data) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                    (key, href, list_href, index["uid"], etag, ics, ics, json.dumps(index)))
                    return
                self.db.execute("UPDATE tasks SET href = ? WHERE key = ?", (href, row["key"]))
            if row["etag"] == etag and row["base"] is not None:
                return
            if not row["dirty"] or row["deleted"]:
                self.db.execute("UPDATE tasks SET etag = ?, ics = ?, base = ?, data = ?, deleted = 0 WHERE key = ?",
                                (etag, ics, ics, json.dumps(index), row["key"]))
            else:
                merged, clash = todo.merge_both(row["base"], row["ics"], ics)
                self._clashed(row["key"], clash)
                self.db.execute("UPDATE tasks SET etag = ?, base = ?, ics = ?, data = ?, rev = rev + 1 WHERE key = ?",
                                (etag, ics, merged, json.dumps(todo.index(merged) or index), row["key"]))

    def _pull_list(self, client, row):
        href = row["href"]
        board = bool(re.search(r"(?:^|--)board-\d+$", href.rstrip("/").rsplit("/", 1)[-1]))
        if board:
            ctag = self._ctags.get(href) or ""
            if self._read_at.get(href) and (row["token"] == ctag if ctag else time.monotonic() - self._read_at[href] < BOARD_EVERY):
                return
            self._read_at[href] = time.monotonic()
        try:
            if board:                          # no use asking what changed: the cloud refuses, and logs an error each time
                raise DavError(501, "board")
            token, changed, deleted = client.sync(href, row["token"])
        except DavError as error:
            if error.status in (403, 409, 412) and row["token"]:
                token, changed, deleted = client.sync(href, "")
                deleted += self._unseen(href, set(changed))
            elif transient(error) and not board:
                raise
            else:
                changed = client.etags(href)
                token, deleted = ctag if board else "", self._unseen(href, set(changed))
        with self.lock:
            known = {r["href"]: r["etag"] for r in self.db.execute("SELECT href, etag FROM tasks WHERE list = ? AND href IS NOT NULL", (href,))}
        wanted = [h for h, etag in changed.items() if known.get(h) != etag]
        if wanted:
            for obj_href, (etag, data) in client.multiget(href, wanted).items():
                self._apply_remote(href, client.path(obj_href), etag, data)
        for gone in deleted:
            self._gone(client.path(gone))
        with self.lock:
            self.db.execute("UPDATE lists SET token = ? WHERE href = ?", (token, href))

    def look_again(self, href):
        """A board changed through the Kanban: read at the next sync."""
        self._read_at.pop(href, None)

    def _unseen(self, list_href, present):
        with self.lock:
            return [r["href"] for r in self.db.execute("SELECT href FROM tasks WHERE list = ? AND href IS NOT NULL", (list_href,))
                    if r["href"] not in present]

    def _gone(self, href):
        with self.lock:
            row = self.db.execute(f"SELECT key, deleted, {DIRTY} AS dirty FROM tasks WHERE href = ?", (href,)).fetchone()
            if row is None:
                return
            if row["deleted"] or not row["dirty"]:
                self.db.execute("DELETE FROM tasks WHERE key = ?", (row["key"],))
            else:
                # deleted elsewhere while it changed here: it goes up again
                self.db.execute("UPDATE tasks SET href = NULL, etag = '', base = NULL WHERE key = ?", (row["key"],))

    def _push_tasks(self, client, report):
        skip = set()
        while True:
            with self.lock:
                held = tuple(self.hold) + tuple(skip)
                where = f"{DIRTY} AND key NOT IN ({','.join('?' * len(held))})" if held else DIRTY
                row = self.db.execute(f"SELECT * FROM (SELECT t.*, l.state AS list_state FROM tasks t LEFT JOIN lists l "
                                      f"ON l.href = t.list) WHERE {where} LIMIT 1", held).fetchone()
                row = dict(row) if row else None
            if row is None:
                return
            if row["list_state"] == "new" or row["list"].startswith("local:"):
                skip.add(row["key"])        # its list is not in the cloud yet
                continue
            try:
                self._send(client, row)
            except DavError as error:
                if transient(error):
                    raise
                skip.add(row["key"])
                if error.status in (423, 500, 507):
                    self._late = error             # locked, storage full, the cloud stumbled on it: it waits, the others go
                    continue
                if error.status == 404 and row["href"] is None:
                    continue                       # its list has just gone: the next sync finds it another one
                with self.lock:
                    if row["href"] is None and row["old_href"]:
                        self._move_back(row)       # refused in the other list: where it was
                    elif row["base"] is None:
                        self.refused[row["key"]] = error.status
                    else:
                        self.db.execute("UPDATE tasks SET ics = base, data = ?, deleted = 0 WHERE key = ?",
                                        (json.dumps(todo.index(row["base"]) or {}), row["key"]))
                if report:
                    report((json.loads(row["data"] or "{}")).get("title", ""), error)

    def _move_back(self, row):
        home = row["old_href"].rsplit("/", 1)[0] + "/"
        found = next((l["href"] for l in self.lists() if urllib.parse.urlsplit(l["href"]).path == home), None)
        if found:
            self.db.execute("UPDATE tasks SET list = ?, href = old_href, etag = COALESCE(old_etag, ''), old_href = NULL, "
                            "old_etag = NULL WHERE key = ?", (found, row["key"]))

    def _send(self, client, row):
        key = row["key"]
        if row["deleted"]:
            target = row["href"] or row["old_href"]
            if target:
                try:
                    client.delete(target, row["etag"] if row["href"] else row["old_etag"])
                except DavError as error:
                    if error.status != 412:
                        raise
                    fresh = client.get(target)
                    if fresh is not None:
                        with self.lock:
                            if row["href"] is None:
                                self._move_back(row)       # moved, then deleted here: it comes back where it was
                            self.db.execute("UPDATE tasks SET href = ?, deleted = 0 WHERE key = ?", (target, key))
                        self._apply_remote(row["list"], target, fresh[0], fresh[1])
                        return
            with self.lock:
                current = self.db.execute("SELECT rev, deleted FROM tasks WHERE key = ?", (key,)).fetchone()
                if current and current["deleted"] and current["rev"] == row["rev"]:
                    self.db.execute("DELETE FROM tasks WHERE key = ?", (key,))
                elif current and not current["deleted"]:      # « Annuler » while the cloud was deleting it: sent again
                    self.db.execute("UPDATE tasks SET href = NULL, etag = '', base = NULL, old_href = NULL WHERE key = ?", (key,))
            return
        ics = row["ics"]
        if row["href"] is None:
            name = row["uid"] if re.fullmatch(r"[\w.@-]{1,200}", row["uid"] or "") else uuid.uuid4().hex
            # written as the server writes it back (« @ » is %40 there): else it would be taken for another task
            href = client.path(row["list"]).rstrip("/") + "/" + urllib.parse.quote(name, safe="-_.~()") + ".ics"
            if row["old_href"]:
                target = client.path(row["list"]).rstrip("/") + "/" + row["old_href"].rsplit("/", 1)[-1]
                try:
                    client.move(row["old_href"], target)
                    fresh = client.get(target)
                except DavError as error:
                    if transient(error):
                        raise
                    # moved already and the answer lost; else not moved (a cloud that cannot): made there, then removed
                    fresh = client.get(target) if error.status == 404 else None
                if fresh is not None:
                    if fresh[1] != row["base"]:      # it changed there meanwhile: that change comes along
                        ics, clash = todo.merge_both(row["base"] or fresh[1], ics, fresh[1])
                        with self.lock:
                            self._clashed(key, clash)
                    etag = client.put(target, ics, "text/calendar; charset=utf-8", fresh[0]) if ics != fresh[1] else fresh[0]
                    self._sent(key, row, target, etag, ics, client)
                    return
            try:
                etag = client.put(href, ics, "text/calendar; charset=utf-8")
            except DavError as error:
                if error.status != 412:
                    raise
                fresh = client.get(href)           # sent before, the answer was lost: now an update
                etag = fresh[0] if fresh else ""
                ics = todo.merge(fresh[1], ics, fresh[1]) if fresh else ics
                etag = client.put(href, ics, "text/calendar; charset=utf-8", etag or None)
            if row["old_href"]:
                try:
                    client.delete(row["old_href"], row["old_etag"] or None)
                except DavError as error:
                    if error.status == 412:                # changed there meanwhile: that change comes along
                        fresh = client.get(row["old_href"])
                        if fresh is not None:
                            ics = todo.merge(row["base"] or fresh[1], ics, fresh[1])
                            etag = client.put(href, ics, "text/calendar; charset=utf-8", etag or client.get(href)[0])
                            client.delete(row["old_href"])
                    elif error.status != 404:
                        raise
            self._sent(key, row, href, etag, ics, client)
            return
        try:
            etag = client.put(row["href"], ics, "text/calendar; charset=utf-8", row["etag"] or None)
        except DavError as error:
            if error.status == 412:
                fresh = client.get(row["href"])
                if fresh is None:
                    with self.lock:
                        self.db.execute("UPDATE tasks SET href = NULL, etag = '', base = NULL WHERE key = ?", (key,))
                    return
                ics, clash = todo.merge_both(row["base"], ics, fresh[1])
                with self.lock:
                    self._clashed(key, clash)
                etag = client.put(row["href"], ics, "text/calendar; charset=utf-8", fresh[0])
            elif error.status == 404:
                with self.lock:
                    self.db.execute("UPDATE tasks SET href = NULL, etag = '', base = NULL WHERE key = ?", (key,))
                return
            else:
                raise
        self._sent(key, row, row["href"], etag, ics, client)

    def _sent(self, key, row, href, etag, ics, client):
        if not etag:
            fresh = client.get(href)
            etag = fresh[0] if fresh else ""
        with self.lock:
            self.refused.pop(key, None)
            current = self.db.execute("SELECT rev FROM tasks WHERE key = ?", (key,)).fetchone()
            if current is None:
                return
            if current["rev"] == row["rev"]:
                self.db.execute("UPDATE tasks SET href = ?, etag = ?, base = ?, ics = ?, data = ?, old_href = NULL, "
                                "old_etag = NULL WHERE key = ?",
                                (href, etag, ics, ics, json.dumps(todo.index(ics) or {}), key))
            else:
                self.db.execute("UPDATE tasks SET href = ?, etag = ?, base = ?, old_href = NULL, old_etag = NULL WHERE key = ?",
                                (href, etag, ics, key))
