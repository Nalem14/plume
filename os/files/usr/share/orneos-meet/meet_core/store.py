"""Meet's copy on this computer (SQLite, DATA/meet.db): the conversations, their last messages, the drafts and
what was written offline. The window opens on it at once; the cloud fills in what changed.

Messages are kept as Talk gives them (JSON), the last KEEP of each conversation. A message written offline
goes to the outbox with a reference id (Talk's `referenceId`), shown at once as « pending », sent when the
network comes back, and matched with the cloud's copy by that id (no double). Pure Python, one lock: the
window and its worker thread both use it.
"""
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import system

DB = system.DATA / "meet.db"
KEEP = 400
SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (token TEXT PRIMARY KEY, data TEXT NOT NULL, activity INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS messages (token TEXT NOT NULL, id INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY (token, id));
CREATE TABLE IF NOT EXISTS outbox (ref TEXT PRIMARY KEY, token TEXT NOT NULL, body TEXT NOT NULL, at INTEGER NOT NULL,
    tries INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS drafts (token TEXT PRIMARY KEY, text TEXT NOT NULL, reply INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards (token TEXT NOT NULL, id INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY (token, id));
CREATE TABLE IF NOT EXISTS previews (url TEXT PRIMARY KEY, data TEXT NOT NULL, at INTEGER NOT NULL);
"""
PREVIEWS = 3000          # the previews of links kept here, the newest
NO_PREVIEW_DAYS = 1      # a link without one is asked again after that


class Store:
    def __init__(self, user, path=None):
        self.user = user
        self.path = Path(path or DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)
            owner = self.meta("user")
            if owner and owner != user:            # another account on this computer: start clean
                for table in ("rooms", "messages", "outbox", "drafts", "meta", "cards", "previews"):
                    self.db.execute(f"DELETE FROM {table}")
            self.set_meta("user", user)
            # before the catch-up (Plume 1.30.3), opening a conversation put its last 100 messages after an older
            # copy: a hole could stay in the middle. Once: the copies go, each conversation reads again its newest
            if self.meta("gapless") != "1":
                self.db.execute("DELETE FROM messages")
                self.set_meta("gapless", "1")

    def close(self):
        with self.lock:
            self.db.close()

    # ---- meta --------------------------------------------------------------------------------------------
    def meta(self, key, default=""):
        with self.lock:
            row = self.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, str(value)))

    # ---- conversations -----------------------------------------------------------------------------------
    def rooms(self):
        with self.lock:
            rows = self.db.execute("SELECT data FROM rooms ORDER BY activity DESC").fetchall()
        return [json.loads(r[0]) for r in rows]

    def room(self, token):
        with self.lock:
            row = self.db.execute("SELECT data FROM rooms WHERE token = ?", (token,)).fetchone()
        return json.loads(row[0]) if row else None

    def put_rooms(self, rooms, complete=True):
        """The conversations from the cloud; complete=True: the ones missing are gone (left, deleted)."""
        with self.lock:
            self.db.execute("BEGIN")
            try:
                if complete:
                    keep = {r["token"] for r in rooms}
                    for (token,) in self.db.execute("SELECT token FROM rooms").fetchall():
                        if token not in keep:
                            self._forget(token)
                for r in rooms:
                    self.db.execute("INSERT OR REPLACE INTO rooms (token, data, activity) VALUES (?, ?, ?)",
                                    (r["token"], json.dumps(r), int(r.get("lastActivity") or 0)))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def put_room(self, room):
        self.put_rooms([room], complete=False)

    def forget_room(self, token):
        with self.lock:
            self._forget(token)

    def _forget(self, token):
        for table in ("rooms", "messages", "outbox", "drafts", "cards"):
            self.db.execute(f"DELETE FROM {table} WHERE token = ?", (token,))

    # ---- messages ----------------------------------------------------------------------------------------
    def messages(self, token, limit=KEEP):
        with self.lock:
            rows = self.db.execute("SELECT data FROM messages WHERE token = ? ORDER BY id DESC LIMIT ?",
                                   (token, limit)).fetchall()
        return [json.loads(r[0]) for r in reversed(rows)]

    def put_messages(self, token, messages, updates=()):
        """updates: messages changed (a reaction, an edit), written over the copy kept here only. One older than this
        copy never enters it: it would stand alone at its start, and what is between was never asked again."""
        if not messages and not updates:
            return
        with self.lock:
            self.db.execute("BEGIN")
            try:
                for m in messages:
                    if not isinstance(m, dict) or "id" not in m:
                        continue
                    self.db.execute("INSERT OR REPLACE INTO messages (token, id, data) VALUES (?, ?, ?)",
                                    (token, int(m["id"]), json.dumps(m)))
                    ref = m.get("referenceId")
                    if ref:
                        self.db.execute("DELETE FROM outbox WHERE ref = ?", (ref,))
                for m in updates:
                    self.db.execute("UPDATE messages SET data = ? WHERE token = ? AND id = ?", (json.dumps(m), token, int(m["id"])))
                # only the last KEEP stay on this computer
                self.db.execute("DELETE FROM messages WHERE token = ? AND id NOT IN "
                                "(SELECT id FROM messages WHERE token = ? ORDER BY id DESC LIMIT ?)",
                                (token, token, KEEP))
                self.db.execute("DELETE FROM cards WHERE token = ? AND id NOT IN (SELECT id FROM messages WHERE token = ?)",
                                (token, token))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    # ---- the cards webhooks posted with their messages (Discord embeds), kept beside them ------------------------
    def cards(self, token, ids):
        """The cards kept here for these messages: {id: the cloud's card, {} for none}; one never asked is missing."""
        ids = [int(i) for i in ids]
        out = {}
        with self.lock:
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                rows = self.db.execute(f"SELECT id, data FROM cards WHERE token = ? AND id IN ({','.join('?' * len(chunk))})",
                                       (token, *chunk)).fetchall()
                out.update((int(r[0]), json.loads(r[1])) for r in rows)
        return out

    def put_cards(self, token, cards):
        """{id: the cloud's card, {} for none}; they go with their message (put_messages, forget_room)."""
        if not cards:
            return
        with self.lock:
            self.db.execute("BEGIN")
            try:
                for mid, raw in cards.items():
                    self.db.execute("INSERT OR REPLACE INTO cards (token, id, data) VALUES (?, ?, ?)",
                                    (token, int(mid), json.dumps(raw if isinstance(raw, dict) else {})))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    # ---- the previews of links (the cloud's references), whatever the conversation ------------------------------
    def preview(self, url):
        """The preview kept here for this link ({} it has none), None when not asked yet (or « none » too old)."""
        with self.lock:
            row = self.db.execute("SELECT data, at FROM previews WHERE url = ?", (url,)).fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        if not data and time.time() - int(row[1]) > NO_PREVIEW_DAYS * 86400:
            return None
        return data

    def put_previews(self, previews):
        """{url: its preview, {} for none}."""
        if not previews:
            return
        now = int(time.time())
        with self.lock:
            self.db.execute("BEGIN")
            try:
                for url, data in previews.items():
                    self.db.execute("INSERT OR REPLACE INTO previews (url, data, at) VALUES (?, ?, ?)",
                                    (url, json.dumps(data if isinstance(data, dict) else {}), now))
                self.db.execute("DELETE FROM previews WHERE url NOT IN (SELECT url FROM previews ORDER BY at DESC LIMIT ?)",
                                (PREVIEWS,))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def replace_messages(self, token, messages):
        """The copy is too far behind to be caught up (a hole would stay): the newest instead of it."""
        with self.lock:
            self.db.execute("DELETE FROM messages WHERE token = ?", (token,))
        self.put_messages(token, messages)

    def message(self, token, message_id):
        with self.lock:
            row = self.db.execute("SELECT data FROM messages WHERE token = ? AND id = ?", (token, int(message_id))).fetchone()
        return json.loads(row[0]) if row else None

    def last_id(self, token):
        with self.lock:
            row = self.db.execute("SELECT MAX(id) FROM messages WHERE token = ?", (token,)).fetchone()
        return int(row[0] or 0)

    # ---- outbox ------------------------------------------------------------------------------------------
    def queue(self, token, text, reply_to=0, silent=False, reply_token="", **more):
        """reply_token: a private reply's conversation of origin (kept with the message: sent after a restart too).
        more: thread (an answer in a thread), title (the first message of one), file (a file of this computer to share,
        `message` its caption) with name, mime, voice, and path once it is in the cloud."""
        ref = uuid.uuid4().hex
        body = {"message": text, "replyTo": reply_to, "silent": silent, **{k: v for k, v in more.items() if v}}
        if reply_token:
            body["replyToToken"] = reply_token
        with self.lock:
            self.db.execute("INSERT INTO outbox (ref, token, body, at) VALUES (?, ?, ?, ?)",
                            (ref, token, json.dumps(body), int(time.time())))
        return ref

    def outbox(self, token=None):
        with self.lock:
            if token:
                rows = self.db.execute("SELECT * FROM outbox WHERE token = ? ORDER BY at, rowid", (token,)).fetchall()
            else:
                rows = self.db.execute("SELECT * FROM outbox ORDER BY at, rowid").fetchall()
        return [{"ref": r["ref"], "token": r["token"], "at": r["at"], "tries": r["tries"], "failed": bool(r["failed"]),
                 **json.loads(r["body"])} for r in rows]

    def note(self, ref, **more):
        """Something to remember about a message on its way (the cloud's path of a file sent, not shared yet)."""
        with self.lock:
            row = self.db.execute("SELECT body FROM outbox WHERE ref = ?", (ref,)).fetchone()
            if row:
                self.db.execute("UPDATE outbox SET body = ? WHERE ref = ?", (json.dumps({**json.loads(row[0]), **more}), ref))

    def sent(self, ref):
        with self.lock:
            self.db.execute("DELETE FROM outbox WHERE ref = ?", (ref,))

    def tried(self, ref, failed=False):
        with self.lock:
            self.db.execute("UPDATE outbox SET tries = tries + 1, failed = ? WHERE ref = ?", (int(failed), ref))

    def retry(self, ref):
        with self.lock:
            self.db.execute("UPDATE outbox SET failed = 0 WHERE ref = ?", (ref,))

    # ---- drafts ------------------------------------------------------------------------------------------
    def draft(self, token):
        with self.lock:
            row = self.db.execute("SELECT text, reply FROM drafts WHERE token = ?", (token,)).fetchone()
        return (row[0], row[1]) if row else ("", 0)

    def set_draft(self, token, text, reply=0):
        with self.lock:
            if text.strip() or reply:
                self.db.execute("INSERT OR REPLACE INTO drafts (token, text, reply) VALUES (?, ?, ?)",
                                (token, text, int(reply)))
            else:
                self.db.execute("DELETE FROM drafts WHERE token = ?", (token,))
