"""What the cloud still has to hear from the Agenda and Contacts: every write (an event, a card, a move, a calendar
made, renamed or deleted), kept on disk until the cloud has answered.

Outside the cache on purpose: a cleaned cache, a crash or quitting offline loses nothing. One SQLite file, shared by
Courrier, Agenda and Contacts of Orneos OS as the cache is: an operation is claimed by the one sending it.
Operations leave in their order. Two changes of one object waiting together become one, still based on the version
of the cloud the first one was made from.
"""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

import system

PATH = system.DATA / "plume-dav-queue.db"
CLAIM_FOR = 180          # seconds: past that, whoever claimed an operation is gone (a crash)
FIELDS = ("id", "owner", "kind", "tbl", "home", "href", "dest", "data", "etag", "base", "tries", "own", "sent", "quiet")


class DavQueue:
    def __init__(self, path: Path | None = None):
        path = Path(path or PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not system.WINDOWS:
            os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))       # events and cards: only this user's
            path.chmod(0o600)
        self._lock = threading.RLock()
        self._me = f"{os.getpid()}-{time.time_ns()}"
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=30)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        # kind: put, delete, move, calmake, calprops, caldelete. tbl: events or contacts. home: the collection's
        # address (its id in the cache may change). etag: the version this change is based on, "" for a new object,
        # NULL for "whatever the previous operation leaves". own: the object there is ours, whatever its version. sent: what the last
        # attempt carried (its answer may have been lost, and the change have arrived).
        self._db.execute("CREATE TABLE IF NOT EXISTS ops (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, "
                         "kind TEXT NOT NULL, tbl TEXT NOT NULL DEFAULT '', home TEXT NOT NULL DEFAULT '', "
                         "href TEXT NOT NULL, dest TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '', etag TEXT, "
                         "base TEXT NOT NULL DEFAULT '', tries INTEGER NOT NULL DEFAULT 0, own INTEGER NOT NULL DEFAULT 0, "
                         "sent TEXT NOT NULL DEFAULT '', "
                         "claimed_by TEXT NOT NULL DEFAULT '', claimed_at REAL NOT NULL DEFAULT 0, quiet INTEGER NOT NULL DEFAULT 0)")
        # quiet: brought in from a file, the cloud must not write to the guests
        if "quiet" not in {r["name"] for r in self._db.execute("PRAGMA table_info(ops)")}:
            try:
                self._db.execute("ALTER TABLE ops ADD COLUMN quiet INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass                                 # another window of Plume did it at the same moment

    def _last(self, owner, href):
        rows = self._db.execute("SELECT * FROM ops WHERE owner = ? AND (href = ? OR dest = ?) ORDER BY id DESC LIMIT 1",
                                (owner, href, href)).fetchall()
        return rows[0] if rows else None

    def _free(self, row):
        return not row["claimed_by"] or time.time() - row["claimed_at"] > CLAIM_FOR

    def add(self, owner, kind, tbl, home, href, data="", etag=None, dest="", base="", quiet=False):
        """One more operation, or the one waiting for the same object changed into both."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                last = self._last(owner, href)
                if last is not None and kind in ("put", "delete") and last["kind"] in ("put", "delete") and self._free(last):
                    self._merge(last, kind, data, base)
                    if not quiet and last["quiet"]:
                        self._db.execute("UPDATE ops SET quiet = 0 WHERE id = ?", (last["id"],))
                else:
                    if last is not None and kind in ("put", "delete"):
                        etag = None              # the operation before it (being sent, or a move) leaves the version
                    self._db.execute("INSERT INTO ops (owner, kind, tbl, home, href, dest, data, etag, base, quiet) "
                                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                     (owner, kind, tbl, home, href, dest, data, etag, base, int(quiet)))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def _merge(self, last, kind, data, base):
        if kind == "put":
            # deleted, then put back before the cloud heard of it: the object is still there, and is ours
            own = 1 if last["kind"] == "delete" else last["own"]
            self._db.execute("UPDATE ops SET kind = 'put', data = ?, own = ?, base = CASE WHEN base = '' AND kind = 'delete' "
                             "THEN ? ELSE base END WHERE id = ?", (data, own, base, last["id"]))
        elif last["kind"] == "put" and last["etag"] == "" and not last["tries"] and not last["own"]:
            self._db.execute("DELETE FROM ops WHERE id = ?", (last["id"],))       # made and deleted here: nothing to say
        else:
            # a creation tried once may have reached the cloud (its answer lost): deleted whatever its version
            self._db.execute("UPDATE ops SET kind = 'delete', data = '', etag = CASE WHEN etag = '' THEN NULL ELSE etag END "
                             "WHERE id = ?", (last["id"],))

    def claim(self, owner):
        """The next operation to send, marked as mine; None when there is none (or another app sends it now)."""
        with self._lock:
            row = self._db.execute("SELECT * FROM ops WHERE owner = ? ORDER BY id LIMIT 1", (owner,)).fetchone()
            if row is None or not (self._free(row) or row["claimed_by"] == self._me):
                return None
            now = time.time()
            done = self._db.execute("UPDATE ops SET claimed_by = ?, claimed_at = ? WHERE id = ? AND claimed_by = ? AND claimed_at = ?",
                                    (self._me, now, row["id"], row["claimed_by"], row["claimed_at"]))
            if done.rowcount != 1:
                return None
            row = self._db.execute("SELECT * FROM ops WHERE id = ?", (row["id"],)).fetchone()
            return {k: row[k] for k in FIELDS} if row is not None else None

    def release(self, op_id):
        """Not sent: it stays, first in line, and may have reached the cloud all the same."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute("UPDATE ops SET claimed_by = '', claimed_at = 0, tries = tries + 1, sent = data WHERE id = ?", (op_id,))
                # changed again while it was being sent: one operation from now on
                op = self._db.execute("SELECT * FROM ops WHERE id = ?", (op_id,)).fetchone()
                after = op and self._db.execute("SELECT * FROM ops WHERE owner = ? AND id > ? AND (href = ? OR dest = ?) ORDER BY id LIMIT 1",
                                                (op["owner"], op_id, op["href"], op["href"])).fetchone()
                if after and op["kind"] in ("put", "delete") and after["kind"] in ("put", "delete"):
                    self._merge(op, after["kind"], after["data"], after["base"])
                    self._db.execute("DELETE FROM ops WHERE id = ?", (after["id"],))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def done(self, op, etag=""):
        """Answered. What waits for the same object starts from the version it left."""
        where = op["dest"] or op["href"]
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute("DELETE FROM ops WHERE id = ?", (op["id"],))
                if etag:
                    self._db.execute("UPDATE ops SET etag = ? WHERE id = (SELECT MIN(id) FROM ops WHERE owner = ? AND href = ?) "
                                     "AND etag IS NULL", (etag, op["owner"], where))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def waiting(self, owner):
        """How many operations wait."""
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM ops WHERE owner = ?", (owner,)).fetchone()[0]

    def touched(self, owner):
        """The addresses the cloud has not caught up with: a reading leaves them as they are here."""
        with self._lock:
            rows = self._db.execute("SELECT href, dest FROM ops WHERE owner = ?", (owner,)).fetchall()
        return {h for r in rows for h in (r["href"], r["dest"]) if h}

    def pending(self, owner, href, after=0):
        with self._lock:
            return self._db.execute("SELECT 1 FROM ops WHERE owner = ? AND id > ? AND (href = ? OR dest = ?) LIMIT 1",
                                    (owner, after, href, href)).fetchone() is not None


def owner_key(account):
    return json.dumps([account[0].rstrip("/"), account[1]]) if account else ""
