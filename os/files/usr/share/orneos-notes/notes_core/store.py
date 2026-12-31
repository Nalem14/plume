"""The notes of the account, offline first: a copy of the cloud's notes in SQLite, what changed here since,
and how the two meet again.

Each note keeps the version the cloud had when the two were last in step (its base). A change made here is
written at once and shows at once; it goes to the cloud on the next sync (right away when online, else when
the network comes back):

- the cloud did not move: the note is sent with If-Match on its ETag;
- the cloud changed it meanwhile (412): the three versions are merged line by line (notes_core.merge). When both
  sides changed the same lines, the text from here is kept and the cloud's goes to a copy of the note,
  "Titre (autre version)", in the same folder: nothing anyone typed is lost;
- the cloud no longer has it: it is created again rather than losing what was typed;
- the cloud could not read its own file (api.failed): that answer is never the text of the note, which waits;
- deleted here, changed elsewhere: the change wins, the note comes back.

Folders are the notes' categories ("Travail/Projets"): renaming one is a change of each of its notes, so it
works offline too. Images pasted into a note wait here until the note exists in the cloud, then go up as its
attachments. Pure Python (no Qt): the window runs it on a worker thread; every method takes the lock.
"""
import json
import re
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import system
from notes_core import book_model, markdown
from notes_core.api import ApiError, failed, without_text
from notes_core.merge import merge

DATA = system.DATA
DB = DATA / "notes.db"
FILES = DATA / "notes-files"
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    key TEXT PRIMARY KEY, rid INTEGER UNIQUE, etag TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '', favorite INTEGER NOT NULL DEFAULT 0,
    modified INTEGER NOT NULL DEFAULT 0, content TEXT NOT NULL DEFAULT '',
    b_category TEXT, b_favorite INTEGER, b_content TEXT,
    deleted INTEGER NOT NULL DEFAULT 0, readonly INTEGER NOT NULL DEFAULT 0, shared INTEGER NOT NULL DEFAULT 0,
    path TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS uploads (
    id INTEGER PRIMARY KEY, note_key TEXT NOT NULL, ref TEXT NOT NULL, name TEXT NOT NULL, file TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'application/octet-stream');
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS looks (key TEXT PRIMARY KEY, data TEXT NOT NULL DEFAULT '{}', sent TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS made (rid INTEGER PRIMARY KEY, at INTEGER NOT NULL);
"""
DIRTY = ("(deleted = 1 OR rid IS NULL OR b_content IS NULL OR content <> b_content OR category <> b_category "
         "OR favorite <> b_favorite)")
# the name of an error of the cloud, kept as the text of a note by the versions before 30/12/2026 ("Erreur : OCP\Files\GenericFileException")
DAMAGED = re.compile(r"[^\n:]{2,12}\s?: OC[A-Z]*(\\\w+)+")


def damaged(text):
    return bool(text) and DAMAGED.fullmatch(text) is not None


class Store:
    def __init__(self, user, path=None, untitled="Nouvelle note", conflict="%1 (autre version)"):
        self.user = user
        self.path = Path(path or DB)
        self.untitled = untitled
        self.conflict = conflict
        self._skip = set()               # notes the cloud would not take in this sync: the next one tries again
        self._refused_files = set()      # files the cloud refused, said once
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)
            owner = self.meta("user")
            if owner and owner != user:
                self._wipe()
            self.set_meta("user", user)
            self._forget_damaged()

    def _forget_damaged(self):
        """The notes whose text here is an error of the cloud, not changed since: without their ETag, the next sync reads them again."""
        for row in self.db.execute(f"SELECT key, content FROM notes WHERE rid IS NOT NULL AND etag <> '' AND length(content) < 400 AND NOT {DIRTY}").fetchall():
            if damaged(row["content"]):
                self.db.execute("UPDATE notes SET etag = '' WHERE key = ?", (row["key"],))

    # ---- small helpers ---------------------------------------------------------------------------------------
    def meta(self, key, default=""):
        with self.lock:
            row = self.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
            return row["v"] if row else default

    def set_meta(self, key, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, str(value)))

    def _wipe(self):
        self.db.executescript("DELETE FROM notes; DELETE FROM uploads; DELETE FROM meta; "
                              "DELETE FROM looks; DELETE FROM made;")
        shutil.rmtree(FILES, ignore_errors=True)

    def forget(self):
        """Signed out, or another account: the copy goes, its files too (the cloud keeps everything). Closed: a sync
        still running cannot write the notes of this account among those of the next one."""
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

    # ---- what the window shows -------------------------------------------------------------------------------
    def notes(self):
        """Every note not deleted here, as dicts (with "pending" for those the cloud has not seen yet)."""
        with self.lock:
            rows = self.db.execute(f"SELECT *, {DIRTY} AS pending FROM notes WHERE deleted = 0").fetchall()
            return [dict(r) for r in rows]

    def note(self, key):
        with self.lock:
            row = self.db.execute(f"SELECT *, {DIRTY} AS pending FROM notes WHERE key = ?", (key,)).fetchone()
            return dict(row) if row else None

    def by_rid(self, rid):
        with self.lock:
            row = self.db.execute("SELECT key FROM notes WHERE rid = ?", (int(rid),)).fetchone()
            return row["key"] if row else ""

    def deleted_here(self):
        """Notes deleted here and not yet in the cloud's trash (shown first in « Récemment supprimées »)."""
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM notes WHERE deleted = 1 AND (rid IS NOT NULL OR "
                                                     "trim(content, char(9, 10, 13, 32)) <> '') ORDER BY modified DESC")]

    def pending_count(self):
        with self.lock:
            notes = self.db.execute(f"SELECT COUNT(*) FROM notes WHERE {DIRTY}").fetchone()[0]
            return notes + self.db.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]

    # ---- the look of a note and the links of its margin (kept by our app of the cloud, shared with Notes on the web) ---
    def looks(self):
        """{note key: {color, paper, font, size, links, hidden}}, only the notes that have one."""
        with self.lock:
            return {r["key"]: json.loads(r["data"]) for r in self.db.execute("SELECT key, data FROM looks WHERE data <> '{}'")}

    def look(self, key):
        with self.lock:
            row = self.db.execute("SELECT data FROM looks WHERE key = ?", (key,)).fetchone()
            return json.loads(row["data"]) if row else {}

    def set_look(self, key, patch):
        """Some keys of a note's look; None (or nothing in it) takes one off. Goes to the cloud on the next sync."""
        with self.lock:
            data = {**self.look(key), **patch}
            data = {k: v for k, v in data.items() if v not in (None, "", [], {})}
            self.db.execute("INSERT INTO looks (key, data) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET data = excluded.data",
                            (key, json.dumps(data, sort_keys=True, ensure_ascii=False)))
        return data

    def shared_prefs(self):
        return json.loads(self.meta("prefs", "{}") or "{}")

    def set_shared_pref(self, name, value):
        with self.lock:
            self.set_meta("prefs", json.dumps({**self.shared_prefs(), name: value}, sort_keys=True))
            waiting = set(json.loads(self.meta("prefs_wait", "[]") or "[]")) | {name}
            self.set_meta("prefs_wait", json.dumps(sorted(waiting)))

    def sync_extras(self, api):
        """Looks and preferences, both ways: what changed here goes up, then what the cloud says is read. An account whose
        cloud does not have our app keeps them on this computer; they go up the day it has it."""
        try:
            wait = json.loads(self.meta("prefs_wait", "[]") or "[]")
            if wait:
                mine = self.shared_prefs()
                api.set_prefs({k: mine[k] for k in wait if k in mine})
                with self.lock:
                    now = self.shared_prefs()
                    left = [k for k in json.loads(self.meta("prefs_wait", "[]")) if k not in wait or now.get(k) != mine.get(k)]
                    self.set_meta("prefs_wait", json.dumps(left))
            with self.lock:
                rows = [dict(r) for r in self.db.execute("SELECT l.key, l.data, l.sent, n.rid FROM looks l JOIN notes n ON n.key = l.key "
                                                         "WHERE l.data <> l.sent AND n.rid IS NOT NULL AND n.deleted = 0")]
            for row in rows:
                data, sent = json.loads(row["data"]), json.loads(row["sent"])
                patch = {k: data.get(k) for k in set(data) | set(sent) if data.get(k) != sent.get(k) and k != "book"}
                try:
                    if patch:
                        api.set_look(row["rid"], patch)
                except ApiError as error:
                    if error.status != 404 or api.own is not True:
                        raise
                with self.lock:
                    self.db.execute("UPDATE looks SET sent = ? WHERE key = ?", (row["data"], row["key"]))
            self._send_books(api)
            state = api.state()
        except ApiError as error:
            if error.status in (0, 401, 429) or error.status >= 500:
                raise
            self.set_meta("own", 0)
            return
        self.set_meta("own", 1)
        self.set_meta("books", int(bool(state.get("books"))))
        remote = state.get("notes") if isinstance(state.get("notes"), dict) else {}
        with self.lock:
            left = set(json.loads(self.meta("prefs_wait", "[]") or "[]"))
            mine, theirs = self.shared_prefs(), state.get("prefs") if isinstance(state.get("prefs"), dict) else {}
            self.set_meta("prefs", json.dumps({**theirs, **{k: mine[k] for k in left if k in mine}}, sort_keys=True))
            kept, wait = {r["key"]: dict(r) for r in self.db.execute("SELECT * FROM looks")}, self._book_wait()
            for row in self.db.execute("SELECT key, rid FROM notes WHERE rid IS NOT NULL").fetchall():
                look = remote.get(str(row["rid"]))
                look = look if isinstance(look, dict) else {}
                was = kept.pop(row["key"], None)
                if was is None and not look:
                    continue
                sent = json.dumps(look, sort_keys=True, ensure_ascii=False)
                data = sent
                if was and was["data"] != was["sent"]:          # changed here since: those keys stay ours
                    a, b = json.loads(was["data"]), json.loads(was["sent"])
                    ours = {k for k in set(a) | set(b) if a.get(k) != b.get(k) and k != "book"}
                    merged = {**{k: v for k, v in look.items() if k not in ours}, **{k: a[k] for k in ours if k in a}}
                    data = json.dumps(merged, sort_keys=True, ensure_ascii=False)
                if row["key"] in wait:                          # words written since: on top of what the cloud says
                    merged = json.loads(data)
                    data = json.dumps({**merged, "book": self._overlay(merged.get("book") or {}, wait[row["key"]])}, sort_keys=True, ensure_ascii=False)
                if not was or (was["data"], was["sent"]) != (data, sent):
                    self.db.execute("INSERT OR REPLACE INTO looks (key, data, sent) VALUES (?, ?, ?)", (row["key"], data, sent))
            for key in kept:                                    # the note is gone
                if self.note(key) is None:
                    self.db.execute("DELETE FROM looks WHERE key = ?", (key,))
            ask = [r["rid"] for r in self.db.execute("SELECT rid FROM notes WHERE rid IS NOT NULL AND rid NOT IN (SELECT rid FROM made) LIMIT 2000")]
        if ask:
            made = api.created(ask)
            with self.lock:
                for rid, at in made.items():
                    self.db.execute("INSERT OR REPLACE INTO made (rid, at) VALUES (?, ?)", (rid, at))
                    self.db.execute("UPDATE notes SET created = ? WHERE rid = ? AND ? > 0", (at, rid, at))

    # ---- the Book mode: what the account keeps about a book (on its index note), and whether it is open to it ------------------
    @property
    def books_open(self):
        return self.meta("books") == "1"

    def book(self, key):
        """goal, rest, word, last, ideas, view, days (the words written each day): js/livre-days.js"""
        found = self.look(key).get("book")
        return found if isinstance(found, dict) else {}

    def _book_wait(self):
        return json.loads(self.meta("book_wait", "{}") or "{}")

    def set_book(self, key, patch=None, wrote=None):
        """Some of it changed (None takes one off); wrote: {day: words}, added to the day. Two devices the same day add up, so the days are never
        sent as they are, only what was written here."""
        with self.lock:
            wait, book = self._book_wait(), self._overlay(self.book(key), {"book": patch or {}, "wrote": wrote or {}})
            data = {**self.look(key), "book": book}
            if not book:
                data.pop("book")
            self.db.execute("INSERT INTO looks (key, data) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET data = excluded.data",
                            (key, json.dumps(data, sort_keys=True, ensure_ascii=False)))
            wait[key] = self._owed(wait.get(key), {"book": patch or {}, "wrote": wrote or {}})
            self.set_meta("book_wait", json.dumps(wait, ensure_ascii=False))
        return book

    @staticmethod
    def _owed(a, b):
        """What waits for the cloud, then what came after"""
        a = a or {}
        wrote = dict(a.get("wrote") or {})
        for day, words in (b.get("wrote") or {}).items():
            wrote[day] = wrote.get(day, 0) + words
        return {"book": {**(a.get("book") or {}), **(b.get("book") or {})}, "wrote": wrote}

    @staticmethod
    def _overlay(book, owed):
        """What the cloud has, with what still waits here on top of it"""
        book = {k: v for k, v in {**book, **(owed.get("book") or {})}.items() if v is not None}
        days = dict(book.get("days") or {})
        for day, words in (owed.get("wrote") or {}).items():
            days[day] = max(0, days.get(day, 0) + words)
        days = {k: v for k, v in days.items() if v}
        book.pop("days", None)
        return {**book, "days": days} if days else book

    def _send_books(self, api):
        """One send per book: what is written while the cloud answers goes with the next one, and a send that failed goes again"""
        for key in list(self._book_wait()):
            with self.lock:
                wait, row = self._book_wait(), self.note(key)
                if row is None:
                    wait.pop(key, None)
                    self.set_meta("book_wait", json.dumps(wait, ensure_ascii=False))
                    continue
                if row["rid"] is None:
                    continue
                owed = wait.pop(key)
                self.set_meta("book_wait", json.dumps(wait, ensure_ascii=False))
            body = {k: v for k, v in owed.items() if v}
            if not body:
                continue
            try:
                api.set_look(row["rid"], body)
            except ApiError as error:
                if error.status == 404 and api.own is True:
                    continue
                with self.lock:
                    wait = self._book_wait()
                    wait[key] = self._owed(owed, wait.get(key) or {})
                    self.set_meta("book_wait", json.dumps(wait, ensure_ascii=False))
                raise

    # ---- changes made here -----------------------------------------------------------------------------------
    def create(self, content="", category="", favorite=False):
        key = "local-" + uuid.uuid4().hex
        now = int(time.time())
        with self.lock:
            self.db.execute("INSERT INTO notes (key, content, category, favorite, modified, created, rev) "
                            "VALUES (?, ?, ?, ?, ?, ?, 1)", (key, content, category, int(bool(favorite)), now, now))
        return key

    def edit(self, key, **fields):
        """content, category, favorite: the note changes here (and later in the cloud)."""
        allowed = {k: v for k, v in fields.items() if k in ("content", "category", "favorite")}
        if not allowed:
            return False
        with self.lock:
            row = self.note(key)
            if row is None or row["readonly"]:
                return False
            if "favorite" in allowed:
                allowed["favorite"] = int(bool(allowed["favorite"]))
            if all(row[k] == v for k, v in allowed.items()):
                return False
            sets = ", ".join(f"{k} = ?" for k in allowed)
            # changing only the pin does not make the note « modified » (it would jump to the top of the list)
            stamp = ", modified = ?" if set(allowed) - {"favorite"} else ""
            values = list(allowed.values()) + ([int(time.time())] if stamp else []) + [key]
            self.db.execute(f"UPDATE notes SET {sets}{stamp}, rev = rev + 1 WHERE key = ?", values)
            return True

    def delete(self, *keys):
        """To the cloud's trash on the next sync. A note never sent goes then too: until there it can come back with
        its pictures, and if it was just being sent, the cloud's copy goes as well."""
        with self.lock:
            for key in keys:
                self.db.execute("UPDATE notes SET deleted = 1, rev = rev + 1 WHERE key = ?", (key,))

    def undelete(self, *keys):
        with self.lock:
            for key in keys:
                self.db.execute("UPDATE notes SET deleted = 0, rev = rev + 1 WHERE key = ?", (key,))

    def rename_folder(self, old, new):
        """Every note of old (and of its subfolders) moves to new."""
        old, new = old.strip("/"), new.strip("/")
        with self.lock:
            for row in self.notes():
                cat = row["category"]
                if cat == old or cat.startswith(old + "/"):
                    self.edit(row["key"], category=new + cat[len(old):])

    def add_upload(self, key, name, data, content_type):
        """An image (or a file) for a note: kept here, linked from the note at once, sent once the note exists
        in the cloud. Returns the link to put in the note."""
        row = self.note(key)
        if row is None:
            return ""
        safe = re.sub(r'[\\/:*?"<>|\n\r]+', "-", name).strip() or "image.png"
        folder = FILES / key
        folder.mkdir(parents=True, exist_ok=True)
        target, n = folder / safe, 1
        while target.exists():
            n += 1
            stem, dot, ext = safe.rpartition(".")
            target = folder / (f"{stem} ({n}).{ext}" if dot else f"{safe} ({n})")
        target.write_bytes(data)
        ref = f".attachments.{row['rid'] or key}/{target.name}"
        with self.lock:
            self.db.execute("INSERT INTO uploads (note_key, ref, name, file, type) VALUES (?, ?, ?, ?, ?)",
                            (key, ref, target.name, str(target), content_type))
        return ref

    def local_file(self, key, ref):
        """The file of an image added here (before or after it went up), else None."""
        name = ref.rsplit("/", 1)[-1]
        path = FILES / key / name
        return path if path.is_file() else None

    # ---- conflict copies: which note each « (autre version) » comes from ---------------------------------------
    def conflicts(self):
        """{copy key: original key} of the copies made by a conflict that are still here."""
        try:
            found = json.loads(self.meta("conflicts", "{}") or "{}")
        except json.JSONDecodeError:
            found = {}
        return found if isinstance(found, dict) else {}

    def _record_conflict(self, copy, original):
        with self.lock:
            found = self.conflicts()
            found[copy] = original
            self.set_meta("conflicts", json.dumps(found))

    def forget_conflict(self, copy):
        with self.lock:
            found = self.conflicts()
            if found.pop(copy, None) is not None:
                self.set_meta("conflicts", json.dumps(found))

    # ---- sync ------------------------------------------------------------------------------------------------
    def _title(self, content):
        return markdown.title_of(content) or self.untitled

    def _store_remote(self, key, remote):
        """The cloud's note becomes both this note and its base."""
        content = remote.get("content") or ""
        self.db.execute(
            "UPDATE notes SET rid = ?, etag = ?, title = ?, category = ?, favorite = ?, modified = ?, content = ?, "
            "b_category = ?, b_favorite = ?, b_content = ?, deleted = 0, readonly = ?, shared = ?, path = ? WHERE key = ?",
            (int(remote["id"]), remote.get("etag") or "", remote.get("title") or "", remote.get("category") or "",
             int(bool(remote.get("favorite"))), int(remote.get("modified") or 0), content,
             remote.get("category") or "", int(bool(remote.get("favorite"))), content,
             int(bool(remote.get("readonly"))), int(bool(remote.get("isShared"))), remote.get("internalPath") or "", key))

    def _insert_remote(self, remote):
        key = "n" + str(int(remote["id"]))
        with self.lock:
            if self.note(key) is not None:         # that key is a note which has another id now (deleted there, sent again)
                key += "-" + uuid.uuid4().hex[:8]
            self.db.execute("INSERT OR IGNORE INTO notes (key, created) VALUES (?, ?)",
                            (key, int(remote.get("modified") or time.time())))
            self._store_remote(key, remote)
        return key

    def _conflict_copy(self, text):
        """The cloud's version of a note whose same lines changed here too: its title says so."""
        lines = text.split("\n")
        for i, line in enumerate(lines):
            title = markdown.plain(line)
            if title:
                renamed = self.conflict.replace("%1", title)
                lines[i] = line.replace(title, renamed, 1) if title in line else renamed
                break
        return "\n".join(lines)

    def _merge_into(self, row, remote):
        """The cloud changed a note that also changed here: one version of both (or the cloud's in a copy).
        Returns True when the merged note still has to go up."""
        theirs = remote.get("content") or ""
        with self.lock:
            row = self.note(row["key"]) or row     # what was typed since the row was read counts too
            return self._merge_row(row, remote, theirs)

    def _merge_row(self, row, remote, theirs):
        base = row["b_content"] if row["b_content"] is not None else ""
        if damaged(base) and theirs != base:
            # typed over an error of the cloud taken for the text: the real text comes back, what was typed goes after it
            typed = row["content"].replace(base, "", 1).strip()
            row, base = {**row, "content": theirs.rstrip("\n") + "\n\n" + typed if typed else theirs}, theirs
        # the files of a book are joined here, and never leave a copy to compare (book_model.py)
        mine = book_model.join_file(base, row["content"], theirs, self.note_url) if self.books_open else None
        text, clean = (mine[0], True) if mine else merge(base, row["content"], theirs)
        if mine and mine[1]:
            self.both.append((row["key"], len(mine[1])))
        category = row["category"] if row["b_category"] is None or row["category"] != row["b_category"] else (remote.get("category") or "")
        favorite = row["favorite"] if row["b_favorite"] is None or row["favorite"] != row["b_favorite"] else int(bool(remote.get("favorite")))
        with self.lock:
            self.db.execute(
                "UPDATE notes SET rid = ?, etag = ?, title = ?, b_category = ?, b_favorite = ?, b_content = ?, "
                "content = ?, category = ?, favorite = ?, deleted = 0, readonly = ?, shared = ?, path = ?, rev = rev + 1 "
                "WHERE key = ?",
                (int(remote["id"]), remote.get("etag") or "", remote.get("title") or "", remote.get("category") or "",
                 int(bool(remote.get("favorite"))), theirs, text, category, favorite, int(bool(remote.get("readonly"))),
                 int(bool(remote.get("isShared"))), remote.get("internalPath") or "", row["key"]))
            if not clean and theirs.strip():
                copy = self.create(self._conflict_copy(theirs), remote.get("category") or "")
                self._record_conflict(copy, row["key"])
        return text != theirs or category != (remote.get("category") or "") or favorite != int(bool(remote.get("favorite")))

    def push(self, api, report=None, locked=None):
        """Send what changed here. Stops (ApiError 0) when the network goes; a note the cloud refuses (rights)
        is told through report(title, error) and taken back as the cloud has it on the next read. A note
        locked in the cloud (423: open in the cloud's editor) keeps its change for a later sync, told through
        locked(key, title), and the other notes go on."""
        self._push_scenes(api)
        while True:
            with self.lock:
                out = [*self.hold, *self._skip]
                row = self.db.execute(f"SELECT * FROM notes WHERE {DIRTY} AND key NOT IN ({','.join('?' * len(out))}) "
                                      "ORDER BY modified LIMIT 1", out).fetchone()
                row = dict(row) if row else None
            if row is None:
                break
            try:
                self._send(api, row)
            except ApiError as error:
                if error.unread:                       # the cloud cannot read it just now: its change waits
                    self._skip.add(row["key"])
                    continue
                if error.status == 423:
                    self._skip.add(row["key"])
                    if locked:
                        locked(row["key"], self._title(row["content"]))
                    continue
                if error.status in (0, 401, 429) or error.status >= 500 and error.status not in (500, 507):
                    raise
                if error.status in (500, 507):
                    # this one only (storage full, a name the cloud cannot take): it waits, the others and what is
                    # new in the cloud go on, and it is said at the end
                    self._skip.add(row["key"])
                    self._late = error
                    continue
                with self.lock:
                    row = self.note(row["key"]) or row
                    if row["rid"] is not None and row["b_content"] is not None:
                        # back to the cloud's version, so a refused change is not sent again and again; what
                        # was typed here stays, in a new note
                        if row["content"] != row["b_content"] and not row["deleted"]:
                            copy = self.create(self._conflict_copy(row["content"]), "")
                            self._record_conflict(copy, row["key"])
                        self.db.execute("UPDATE notes SET content = b_content, category = b_category, "
                                        "favorite = b_favorite, deleted = 0 WHERE key = ?", (row["key"],))
                    else:
                        self._skip.add(row["key"])
                if report:
                    report(self._title(row["content"]), error)
        self._send_uploads(api, report)

    @staticmethod
    def note_url(rid):
        """The address of a note in the index of a book (library.py knows the cloud's)"""
        return f"/index.php/apps/notes/note/{int(rid)}"

    both = ()           # [(note, how many)] passages of a book changed on both sides, both kept: said once
    _late = None        # a refusal that did not stop the sync, said once it is over
    hold = ()           # notes deleted a moment ago: not sent while « Annuler » is still on screen

    def _push_scenes(self, api):
        """The scenes of a manuscript just imported: twelve at a time (each one alone costs a whole request). What does not go through here is sent
        one by one after, with the same key: none is made twice."""
        if not self.books_open or api.own is False:
            return
        while True:
            with self.lock:
                out = [*self.hold, *self._skip]
                rows = [dict(r) for r in self.db.execute(f"SELECT * FROM notes WHERE rid IS NULL AND deleted = 0 AND content LIKE '---%' AND key NOT IN ({','.join('?' * len(out))}) "
                                                         "ORDER BY modified, rowid LIMIT 40", out)]
            rows = [r for r in rows if book_model.kind(r["content"]) not in ("", "book")][:12]
            if len(rows) < 3:
                return
            made = api.create_all([{"key": r["key"], "title": self._title(r["content"]), "category": r["category"], "content": r["content"]} for r in rows])
            if made is None:
                return
            done = 0
            for row, remote in zip(rows, made):
                if isinstance(remote, dict) and remote.get("id") is not None:
                    self._sent(row["key"], row, remote)
                    done += 1
            if not done:
                return

    def _send(self, api, row):
        key = row["key"]
        if row["deleted"]:
            if row["rid"] is not None:
                # changed elsewhere since: that change wins over the delete, the note comes back
                try:
                    fresh = api.note(row["rid"])
                except ApiError as error:
                    if error.status != 404:
                        raise
                    fresh = None
                if fresh and fresh.get("etag") and fresh.get("etag") != row["etag"]:
                    with self.lock:
                        self._store_remote(key, fresh)
                    return
                if fresh:
                    api.delete(row["rid"])
            with self.lock:
                current = self.note(key)
                if current is not None and current["deleted"] and current["rev"] == row["rev"]:
                    self.db.execute("DELETE FROM notes WHERE key = ?", (key,))
                    self.db.execute("DELETE FROM uploads WHERE note_key = ?", (key,))
                    shutil.rmtree(FILES / key, ignore_errors=True)
            return
        note = {"title": self._title(row["content"]), "content": row["content"], "category": row["category"],
                "favorite": row["favorite"], "modified": row["modified"]}
        if row["rid"] is None:
            remote = api.create(note, key)
            self._sent(key, row, remote)
            return
        try:
            if damaged(row["b_content"]):              # what the cloud really has first: never sent over it
                real = api.note(row["rid"])
                if (real.get("content") or "") != row["b_content"]:
                    raise ApiError(412, "", real)
            remote = api.update(row["rid"], note, row["etag"])
        except ApiError as error:
            if error.status == 412:
                fresh = error.body if isinstance(error.body, dict) and error.body.get("id") and not failed(error.body) else api.note(row["rid"])
                if self._merge_into(row, fresh):
                    merged = self.note(key)
                    note.update(content=merged["content"], category=merged["category"], favorite=merged["favorite"],
                                title=self._title(merged["content"]))
                    remote = api.update(row["rid"], note, fresh.get("etag") or "")
                    row = merged
                else:
                    return                         # the same text on both sides: in step already
            elif error.status == 404:
                remote = api.create(note)
            else:
                raise
        self._sent(key, row, remote)

    def _sent(self, key, row, remote):
        """The cloud has the note as it was sent: its base moves on; a change typed meanwhile stays to send."""
        if not isinstance(remote, dict) or remote.get("id") is None:
            raise ApiError(500, "bad answer")
        remote = without_text(remote)
        with self.lock:
            current = self.note(key)
            if current is None:
                return
            remote.setdefault("readonly", current["readonly"])
            content = remote.get("content") if remote.get("content") is not None else row["content"]
            if current["rev"] == row["rev"]:
                self._store_remote(key, {**remote, "content": content})
            else:
                self.db.execute("UPDATE notes SET rid = ?, etag = ?, title = ?, b_content = ?, b_category = ?, "
                                "b_favorite = ?, path = ? WHERE key = ?",
                                (int(remote["id"]), remote.get("etag") or "", remote.get("title") or "", content,
                                 remote.get("category") or "", int(bool(remote.get("favorite"))),
                                 remote.get("internalPath") or "", key))
            old_ref = f".attachments.{key}/"
            new_ref = f".attachments.{int(remote['id'])}/"
            self.db.execute("UPDATE uploads SET ref = replace(ref, ?, ?) WHERE note_key = ?", (old_ref, new_ref, key))

    def _send_uploads(self, api, report=None):
        """Images added here, for notes the cloud has: up, and the note's link follows the cloud's file name."""
        with self.lock:
            rows = [dict(r) for r in self.db.execute(
                "SELECT u.*, n.rid, n.content FROM uploads u JOIN notes n ON n.key = u.note_key "
                "WHERE n.rid IS NOT NULL AND n.deleted = 0")]
        for up in rows:
            try:
                data = Path(up["file"]).read_bytes()
            except OSError:
                with self.lock:
                    self.db.execute("DELETE FROM uploads WHERE id = ?", (up["id"],))
                continue
            try:
                ref = api.upload(up["rid"], up["name"], data, up["type"])
            except ApiError as error:
                if error.status in (0, 401, 429) or error.status >= 500 and error.status not in (500, 507):
                    raise
                # refused (too large, storage full, read-only): it stays here and is tried again, the rest goes on
                if up["id"] not in self._refused_files:
                    self._refused_files.add(up["id"])
                    error.file = up["name"]
                    if report:
                        report(up["name"], error)
                continue
            with self.lock:
                self.db.execute("DELETE FROM uploads WHERE id = ?", (up["id"],))
                note = self.note(up["note_key"])
                if not ref or note is None:
                    continue
                for before in {f".attachments.{up['note_key']}/{up['name']}", up["ref"]}:
                    if before != ref and before in note["content"]:
                        self.edit(up["note_key"], content=note["content"].replace(before, ref))
                        note = self.note(up["note_key"])
                name = ref.rsplit("/", 1)[-1]
                if name != up["name"]:
                    try:
                        Path(up["file"]).rename(Path(up["file"]).with_name(name))
                    except OSError:
                        pass

    def pull(self, api):
        """Read the cloud: the list without contents (ids and ETags), then the notes that changed."""
        listed = api.notes_meta()
        changed = []
        with self.lock:
            local = {r["rid"]: dict(r) for r in self.db.execute(f"SELECT *, {DIRTY} AS dirty FROM notes WHERE rid IS NOT NULL")}
        seen = set()
        for meta in listed:
            rid = int(meta["id"])
            seen.add(rid)
            row = local.get(rid)
            if row is None or row["etag"] != meta.get("etag"):
                changed.append(rid)
            elif row and (row["readonly"] != int(bool(meta.get("readonly"))) or row["path"] != (meta.get("internalPath") or "")
                          or row["shared"] != int(bool(meta.get("isShared")))):
                with self.lock:
                    self.db.execute("UPDATE notes SET readonly = ?, shared = ?, path = ? WHERE key = ?",
                                    (int(bool(meta.get("readonly"))), int(bool(meta.get("isShared"))),
                                     meta.get("internalPath") or "", row["key"]))
        fresh = api.notes_full() if len(changed) > 12 else [self._read(api, rid) for rid in changed]
        for remote in fresh:
            if not isinstance(remote, dict) or remote.get("id") is None or int(remote["id"]) not in changed:
                continue
            row = local.get(int(remote["id"]))
            with self.lock:
                # as it is now: something may have been typed while the cloud was answering
                row = self._now(row)
                if row is None:
                    if not self.by_rid(remote["id"]):
                        self._insert_remote(remote)
                elif not row["pending"] or row["deleted"] and row["key"] not in self.hold:
                    self._store_remote(row["key"], remote)        # an edit elsewhere wins over a delete here
                elif not row["deleted"]:
                    self._merge_into(row, remote)
        for rid, row in local.items():
            if rid in seen:
                continue
            with self.lock:
                row = self._now(row)
                if row is None or row["key"] in self.hold:         # « Annuler » still shows: it may come back
                    continue
                if row["deleted"] or not row["pending"]:
                    self.db.execute("DELETE FROM notes WHERE key = ?", (row["key"],))
                else:
                    # deleted in the cloud while it changed here: it goes up again as a new note
                    self.db.execute("UPDATE notes SET rid = NULL, etag = '', b_content = NULL, b_category = NULL, "
                                    "b_favorite = NULL WHERE key = ?", (row["key"],))
        self.set_meta("synced_at", int(time.time()))

    @staticmethod
    def _read(api, rid):
        try:
            return api.note(rid)
        except ApiError as error:
            # deleted (or no longer shared) since the list was read: the next sync says so. Its text cannot be read just now
            # (503): its ETag here has not moved, the next sync reads it again
            if error.status in (403, 404, 503):
                return None
            raise

    def _now(self, row):
        """A note read before the cloud was asked, as it is now (None: gone meanwhile, or never here)."""
        return self.note(row["key"]) if row is not None else None

    def sync(self, api, report=None, locked=None):
        self._skip = set()
        self._late = None
        self.both = []
        if self.meta("own") == "0":
            api.own = False                  # asked again once per sync, by sync_extras: not at each new note
        if not self.meta("settings_at") or time.time() - int(self.meta("settings_at") or 0) > 6 * 3600:
            try:
                settings = api.settings()
                self.set_meta("notes_path", settings.get("notesPath") or "Notes")
                self.set_meta("file_suffix", settings.get("fileSuffix") or ".md")
                self.set_meta("settings_at", int(time.time()))
            except ApiError as error:
                if error.status == 0:
                    raise
        self.push(api, report, locked)
        self.pull(api)
        self.push(api, report, locked)        # what changed here while reading, and the merges
        try:
            self.sync_extras(api)
        except ApiError as error:             # the notes are in step: their colours wait for the next sync
            if error.status in (0, 401):
                raise
        if self._late is not None:
            raise self._late
