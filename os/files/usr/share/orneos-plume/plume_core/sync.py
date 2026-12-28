"""Calendar and contact sync: one worker thread, so network calls never block the window and writes
keep their order.

Reading: every 30 seconds while the Agenda or Contacts is in front (each round is one PROPFIND per home when
nothing changed: the collections' sync tokens), every 2 minutes while Plume shows another module, every 5
minutes behind; and at once when the Agenda comes to the front after 15 seconds without news. Each
collection asks the server only what changed since its token (RFC 6578), then fetches those objects.
Writing is optimistic: the cache changes at once (the window redraws), and the write waits on disk
(davqueue.py) until the server has answered: offline, during a maintenance or after a crash, it leaves later, before
anything is read. When the server refuses (rights) or the object changed there meanwhile, both changes are kept
when they can be, else the server's version comes back and the window is told.
"""
import json
import os
import threading
import time
import traceback
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from plume_core import ical, vcard
from plume_core.dav import Client, DavError
from plume_core.davqueue import DavQueue, owner_key
from plume_core.store import fold

EVERY_MS = 5 * 60 * 1000
PACE_MS = {"front": 30 * 1000, "open": 2 * 60 * 1000, "behind": EVERY_MS}
RETRY_MS = 30 * 1000            # writes wait: the cloud is asked again this often, whatever is in front
AWAY = (0, 401, 408, 423, 425, 429, 502, 503, 504)      # no answer, or "later": the write is kept
TRIES = 6                       # a server error on one write (500): that many times, then its version comes back
ADDRESSES_EVERY = 3600          # seconds: who "me" is in invitations hardly ever changes


def sort_key(name):
    """Accents aside (« Élodie » among the E); a name in another alphabet after them, in its own order."""
    return fold(name).strip() or "~"


class Sync(QObject):
    calendarsChanged = Signal()
    contactsChanged = Signal()
    busyChanged = Signal()
    failed = Signal(str)
    reached = Signal(str, bool)                # the cloud answered (or not): Plume.reached
    _later = Signal()                          # writes still wait: try again in RETRY_MS (from the worker)

    def __init__(self, plume, store):
        super().__init__()
        self._plume, self._store = plume, store
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="plume-sync")
        self._client = None
        self._busy = False
        self._addresses = set(store.get("my_addresses", []))
        self.extra_addresses = lambda: set()   # the external mailboxes of Plume (set by plume.py)
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self._read_at = 0.0              # monotonic: the end of the last full read
        self._addresses_at = 0.0
        self._queued = False             # a read waits in the worker: another one is not added
        self._queue = DavQueue()
        # names in another alphabet all sorted as "~" before (22/12)
        for row in store.query("SELECT id, name FROM contacts WHERE sort_key = '~' AND name <> ''"):
            store.execute("UPDATE contacts SET sort_key = ? WHERE id = ?", (sort_key(row["name"]), row["id"]))
        self._told = ""                  # what the window was told about the cloud (once, not at every round)
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(RETRY_MS)
        self._again.timeout.connect(self.refresh)
        # a slot of this object, queued: the signal comes from the worker, a timer only starts in its own thread
        self._later.connect(self._try_later, Qt.ConnectionType.QueuedConnection)
        self._lock = threading.Lock()
        self._written = {}               # the etag each write got back (a deletion right after one needs it)
        self._replaced = {}              # etags our own writes replaced: a write still based on one takes the new
        plume.accountChanged.connect(self._account_changed)
        self._account = plume.account()

    def _account_changed(self):
        if plume_account_key(self._plume.account()) == plume_account_key(self._account):
            return
        previous = self._account
        self._account = self._plume.account()
        self._client = None
        self._addresses_at = 0.0
        if previous is not None:
            # Another account: nothing of the previous one stays on screen
            self._submit(self._forget)
        self.refresh()

    def _forget(self):
        self._store.execute("DELETE FROM collections")
        self._store.set("homes", None)
        self.calendarsChanged.emit()
        self.contactsChanged.emit()

    @property
    def addresses(self):
        """Who "me" is in invitations: the cloud's addresses for this account, then Plume's other mailboxes."""
        return self._addresses | self.extra_addresses()

    def addresses_of(self, behalf):
        """Who « me » is in a calendar: its owner when I look after it for them"""
        if not behalf:
            return self.addresses
        return {o["email"].lower() for o in self._store.get("behalf", None) or [] if o["id"] == behalf and o.get("email")}

    def server_addresses(self):
        """The addresses the cloud answers invitations for by itself (its scheduling)."""
        return set(self._addresses)

    def client(self):
        account = self._account
        if account is None:
            return None
        if self._client is None:
            server, user, password = account
            root = os.environ.get("PLUME_DAV_ROOT") or server + "/remote.php/dav/"
            self._client = Client(root, user, password)
        return self._client

    def busy(self):
        return self._busy

    @Slot()
    def refresh(self):
        if self._account is not None and not self._queued:
            self._queued = True
            self._submit(self._sync_all)

    def pace(self, where):
        """How often to read: "front" (Agenda or Contacts in front), "open" (another module), "behind"."""
        interval = PACE_MS.get(where, EVERY_MS)
        if self._timer.interval() != interval:
            self._timer.setInterval(interval)
            self._timer.start()

    def refresh_if_stale(self, seconds):
        if time.monotonic() - self._read_at >= seconds:
            self.refresh()

    def _owner(self):
        return owner_key(self._account)

    def waiting(self):
        """How many changes the cloud has not heard of yet."""
        return self._queue.waiting(self._owner())

    @Slot()
    def _try_later(self):
        if not self._again.isActive():
            self._again.start()

    def _tell(self, kind):
        """Said once: a cloud out of reach is not announced again at every round (the header shows it)."""
        if self._told != kind:
            self._told = kind
            self.failed.emit(kind)

    def _submit(self, fn, *args):
        def run():
            try:
                fn(*args)
                self._told = ""
                self.reached.emit("dav", True)
            except DavError as error:
                if error.status in (401, 403) and fn in (self._sync_all, self._flush):
                    self._tell("auth")
                elif error.status == 0:
                    self.reached.emit("dav", False)
                    if self.waiting():
                        self._tell("offline")       # a change waits: it will leave with the network
                elif fn in (self._sync_all, self._flush):
                    self._tell("server")
                else:
                    self.failed.emit("server")
            except Exception:
                traceback.print_exc()
                self.failed.emit("server")
            if self.waiting():
                self._later.emit()
        try:
            return self._pool.submit(run)
        except RuntimeError:
            return None                              # quitting: what is written waits on disk for the next start

    # ---- reading ------------------------------------------------------------------------------------
    def _sync_all(self):
        self._queued = False
        client = self.client()
        if client is None:
            return
        self._flush()                               # what was changed here first: the reading then agrees with it
        self._busy = True
        self.busyChanged.emit()
        try:
            homes = self._store.get("homes")
            if not homes or homes.get("user") != client.user:
                calendars, books = client.homes()
                homes = {"user": client.user, "calendars": calendars, "books": books, "principal": client.principal}
                self._store.set("homes", homes)
            if time.monotonic() - self._addresses_at >= ADDRESSES_EVERY:
                self._load_addresses(client, homes)
                self._addresses_at = time.monotonic()
            changed_cal = self._sync_kind(client, homes["calendars"], "calendar")
            changed_card = self._sync_kind(client, homes["books"], "addressbook") if homes.get("books") else False
        finally:
            self._busy = False
            self._read_at = time.monotonic()
            self.busyChanged.emit()
        if changed_cal:
            self.calendarsChanged.emit()
        if changed_card:
            self.contactsChanged.emit()

    def _load_addresses(self, client, homes):
        """The user's own addresses (calendar-user-address-set): who "me" is in invitations."""
        found = set()
        try:
            status, doc = client._xml(
                "PROPFIND", homes["principal"],
                '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
                '<c:calendar-user-address-set/></d:prop></d:propfind>', "0")
            if doc is not None:
                for node in doc.iter("{DAV:}href"):
                    value = (node.text or "").strip()
                    if value.lower().startswith("mailto:"):
                        found.add(value[7:].lower())
        except DavError:
            pass
        profile = self._plume.profile
        for value in (profile.get("email"), f"{client.user}@orneos.eu"):
            if value:
                found.add(value.lower())
        if found != self._addresses:
            self._addresses = found
            self._store.set("my_addresses", sorted(found))

    def _on_behalf(self, client, home):
        """The calendars of those who let me look after their agenda (store « behalf »: [{id, name, email}])"""
        found = []
        for owner in self._store.get("behalf", None) or []:
            theirs = home.rstrip("/").rsplit("/", 1)[0] + "/" + urllib.parse.quote(owner["id"], safe="@") + "/"
            try:
                cols = client.collections(theirs, "calendar")
            except DavError as error:
                if error.status in (0, 401):
                    raise
                continue                             # no longer mine to look after
            found += [{**c, "behalf": owner["id"], "shared": True, "owner_name": owner.get("name") or owner["id"]} for c in cols if not c["subscribed"]]
        return found

    def _sync_kind(self, client, home, kind):
        remote = client.collections(home, kind)
        if kind == "calendar":
            mine = {c["href"] for c in remote}
            remote += [c for c in self._on_behalf(client, home) if c["href"] not in mine]
        shown = set(((self._store.get("cal_web", None) or {}).get("prefs") or {}).get("asOn") or [])
        rows = {r["href"]: r for r in self._store.query("SELECT * FROM collections WHERE kind = ?", (kind,))}
        changed = False
        touched = {client.key(h) for h in self._queue.touched(self._owner())}
        for gone in set(rows) - {c["href"] for c in remote}:
            if client.key(gone) in touched:
                continue                             # just made here
            self._store.execute("DELETE FROM collections WHERE href = ?", (gone,))
            changed = True
        for col in remote:
            if client.key(col["href"]) in touched:
                continue                             # renamed or deleted here since: the cloud has yet to hear of it
            row = rows.get(col["href"])
            values = (col["name"], col["color"], col["order"], int(col["readonly"]), int(col["shared"]), col["owner_name"], col.get("behalf", ""))
            if row is None:
                self._store.execute(
                    "INSERT INTO collections (kind, href, name, color, sort, readonly, shared, owner_name, behalf, enabled) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (kind, col["href"]) + values + (int(not col.get("behalf") or col["href"] in shown),))
                row = self._store.query("SELECT * FROM collections WHERE href = ?", (col["href"],))[0]
                changed = True
            elif (row["name"], row["color"], row["sort"], row["readonly"], row["shared"], row["owner_name"], row["behalf"]) != values:
                self._store.execute(
                    "UPDATE collections SET name = ?, color = ?, sort = ?, readonly = ?, shared = ?, owner_name = ?, behalf = ? "
                    "WHERE id = ?", values + (row["id"],))
                changed = True
            if col["sync_token"] and col["sync_token"] == row["sync_token"] or col.get("behalf") and not row["enabled"]:
                continue                             # nothing new, or somebody else's calendar left unticked
            changed |= self._sync_collection(client, row["id"], col["href"], row["sync_token"], kind)
        return changed

    def _sync_collection(self, client, collection_id, href, token, kind):
        table = "events" if kind == "calendar" else "contacts"
        local = {r["href"]: r["etag"] for r in self._store.query(f"SELECT href, etag FROM {table} WHERE collection_id = ?", (collection_id,))}
        local_paths, twice = {}, []
        for h in local:
            if local_paths.setdefault(client.key(h), h) != h:
                twice.append(h)                      # kept twice by an earlier Plume, under two spellings
        if twice:
            token = ""                               # all of it is compared again: the one kept is the cloud's
        try:
            try:
                new_token, changed, deleted = client.sync(href, token)
            except DavError as error:
                if not token or error.status not in (403, 409, 400):
                    raise
                new_token, changed, deleted = client.sync(href, "")
                token = ""
            if not token:
                # Full listing: whatever the cache has and the server did not list is gone
                listed = {client.key(h) for h in changed}
                deleted = [h for p, h in local_paths.items() if p not in listed]
        except DavError as error:
            if error.status in (0, 401):
                raise
            # No sync-collection on this server: compare every etag
            new_token = ""
            remote = client.etags(href)
            changed = {h: e for h, e in remote.items() if local.get(local_paths.get(client.key(h), h)) != e}
            listed = {client.key(h) for h in remote}
            deleted = [h for p, h in local_paths.items() if p not in listed]
        stale = {h: e for h, e in changed.items() if local.get(local_paths.get(client.key(h), h)) != e}
        fetched = client.multiget(href, stale.keys(), kind) if stale else {}
        rows = []
        # changed here while this was read: mine stays, its own write brings both together
        touched = {client.key(h) for h in self._queue.touched(self._owner())}
        for ref, (etag, data) in fetched.items():
            if client.key(ref) in touched:
                continue
            ref = local_paths.get(client.key(ref), ref)
            if kind == "calendar":
                info = ical.index(data, self.addresses)
                if info is None:
                    continue
                rows.append((collection_id, ref, etag or stale.get(ref, ""), info["uid"], info["title"], info["start_ts"],
                             info["end_ts"], int(info["recurring"]), int(info["pending"]), data))
            else:
                card = vcard.parse(data)
                rows.append((collection_id, ref, etag or stale.get(ref, ""), card["uid"], card["fn"], sort_key(card["fn"]),
                             card["org"], json.dumps([e["value"] for e in card["emails"]]),
                             json.dumps([p["value"] for p in card["phones"]]), json.dumps(card["categories"]), data))
        if kind == "calendar":
            self._store.many(
                "INSERT INTO events (collection_id, href, etag, uid, title, start_ts, end_ts, recurring, pending, ics) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET etag = excluded.etag, "
                "uid = excluded.uid, title = excluded.title, start_ts = excluded.start_ts, end_ts = excluded.end_ts, "
                "recurring = excluded.recurring, pending = excluded.pending, ics = excluded.ics", rows)
        else:
            self._store.many(
                "INSERT INTO contacts (collection_id, href, etag, uid, name, sort_key, org, emails, phones, categories, vcard) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET etag = excluded.etag, "
                "uid = excluded.uid, name = excluded.name, sort_key = excluded.sort_key, org = excluded.org, "
                "emails = excluded.emails, phones = excluded.phones, categories = excluded.categories, vcard = excluded.vcard", rows)
        gone = [(collection_id, local_paths.get(client.key(h), h)) for h in deleted if client.key(h) not in touched]
        gone += [(collection_id, h) for h in twice]
        if gone:
            self._store.many(f"DELETE FROM {table} WHERE collection_id = ? AND href = ?", gone)
        self._store.execute("UPDATE collections SET sync_token = ? WHERE id = ?", (new_token or "", collection_id))
        return bool(rows or gone)

    def resync(self, collection_id):
        def run():
            client = self.client()
            row = self._store.query("SELECT * FROM collections WHERE id = ?", (collection_id,))
            if client is None or not row:
                return
            kind = row[0]["kind"]
            self._sync_collection(client, collection_id, row[0]["href"], row[0]["sync_token"], kind)
            (self.calendarsChanged if kind == "calendar" else self.contactsChanged).emit()
        self._submit(run)

    # ---- calendars: made, renamed, recoloured, deleted (the list shows it at once, the cloud follows) -----
    def _calendar_home(self):
        homes = self._store.get("homes") or {}
        return homes.get("calendars")

    def create_calendar(self, name, color, url="", tasks=False):
        """A new calendar, or one followed from a link (url): in the list at once, the cloud makes it next. → its id"""
        home = self._calendar_home()
        if not home:
            return 0
        href = home.rstrip("/") + "/" + uuid.uuid4().hex[:12] + "/"
        self._store.execute("INSERT INTO collections (kind, href, name, color, sort, readonly, shared, owner_name) VALUES ('calendar', ?, ?, ?, 0, ?, 0, '')",
                            (href, name, color, int(bool(url))))
        self._write("calmake", "", href, href, json.dumps({"name": name, "color": color, "url": url, "tasks": tasks}))
        self.calendarsChanged.emit()
        self.refresh()
        return self._id_of(href)

    def order_calendars(self, ids):
        """The calendars in this order, here and in the browser"""
        for place, collection_id in enumerate(ids):
            row = self._store.query("SELECT href, sort FROM collections WHERE id = ?", (collection_id,))
            if row and row[0]["sort"] != place:
                self._store.execute("UPDATE collections SET sort = ? WHERE id = ?", (place, collection_id))
                self._write("calprops", "", row[0]["href"], row[0]["href"], json.dumps({"order": place}))
        self.calendarsChanged.emit()

    def update_calendar(self, collection_id, name=None, color=None):
        row = self._store.query("SELECT * FROM collections WHERE id = ?", (collection_id,))
        if not row:
            return
        if name is not None:
            self._store.execute("UPDATE collections SET name = ? WHERE id = ?", (name, collection_id))
        if color is not None:
            self._store.execute("UPDATE collections SET color = ? WHERE id = ?", (color, collection_id))
        self.calendarsChanged.emit()
        href = row[0]["href"]
        self._write("calprops", "", href, href, json.dumps({"name": name, "color": color}))
        self.refresh()                      # refused: the cloud's name and colour come back

    def delete_calendar(self, collection_id):
        """Gone from the list now; the cloud keeps it in its trash bin (30 days)."""
        row = self._store.query("SELECT * FROM collections WHERE id = ?", (collection_id,))
        if not row:
            return
        href = row[0]["href"]
        self._store.execute("DELETE FROM events WHERE collection_id = ?", (collection_id,))
        self._store.execute("DELETE FROM collections WHERE id = ?", (collection_id,))
        self.calendarsChanged.emit()
        self._write("caldelete", "", href, href)
        self.refresh()

    # ---- writing ------------------------------------------------------------------------------------
    def save_event(self, collection_id, href, ics, etag, quiet=False, tell=True):
        """Write an event: in the cache now (the window redraws), on the server next. quiet: no word to its guests"""
        info = ical.index(ics, self.addresses)
        if info is None:
            return False
        before = self._store.query("SELECT ics FROM events WHERE collection_id = ? AND href = ?", (collection_id, href))
        base = before[0]["ics"] if before else ""
        self._store.execute(
            "INSERT INTO events (collection_id, href, etag, uid, title, start_ts, end_ts, recurring, pending, ics) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET uid = excluded.uid, "
            "title = excluded.title, start_ts = excluded.start_ts, end_ts = excluded.end_ts, "
            "recurring = excluded.recurring, pending = excluded.pending, ics = excluded.ics",
            (collection_id, href, etag or "", info["uid"], info["title"], info["start_ts"], info["end_ts"],
             int(info["recurring"]), int(info["pending"]), ics))
        if tell:                                     # many at once (an import) say it themselves, once
            self.calendarsChanged.emit()
        self.push(collection_id, href, ics, etag, "events", base, quiet)
        return True

    def save_contact(self, collection_id, href, card_text, etag, base=""):
        card = vcard.parse(card_text)
        before = self._store.query("SELECT vcard FROM contacts WHERE collection_id = ? AND href = ?", (collection_id, href))
        base = base or (before[0]["vcard"] if before else "")
        self._store.execute(
            "INSERT INTO contacts (collection_id, href, etag, uid, name, sort_key, org, emails, phones, categories, vcard) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET uid = excluded.uid, "
            "name = excluded.name, sort_key = excluded.sort_key, org = excluded.org, emails = excluded.emails, "
            "phones = excluded.phones, categories = excluded.categories, vcard = excluded.vcard",
            (collection_id, href, etag or "", card["uid"], card["fn"], sort_key(card["fn"]), card["org"],
             json.dumps([e["value"] for e in card["emails"]]), json.dumps([p["value"] for p in card["phones"]]),
             json.dumps(card["categories"]), card_text))
        self.contactsChanged.emit()
        self.push(collection_id, href, card_text, etag, "contacts", base)

    def delete(self, table, collection_id, href, etag, quiet=False):
        self._store.execute(f"DELETE FROM {table} WHERE collection_id = ? AND href = ?", (collection_id, href))
        (self.calendarsChanged if table == "events" else self.contactsChanged).emit()
        self.remove(collection_id, href, etag, table, quiet)

    def move_event(self, collection_id, href, target_id, target_href):
        """An event into another calendar: in the cache now, on the server next (MOVE)."""
        self._store.execute("UPDATE events SET collection_id = ?, href = ?, etag = '' WHERE collection_id = ? AND href = ?",
                            (target_id, target_href, collection_id, href))
        self.calendarsChanged.emit()
        self._write("move", "events", self._href_of(collection_id), href, dest=target_href, base=self._href_of(target_id))

    def _write(self, kind, table, home, href, data="", etag=None, dest="", base="", quiet=False):
        """On disk first, then to the cloud as soon as the worker is free."""
        if self._account is None:
            return
        self._queue.add(self._owner(), kind, table, home, href, data, etag, dest, base, quiet)
        self._submit(self._flush)

    def _outdated(self, href, etag):
        with self._lock:
            return etag in self._replaced.get(href, ())

    def _etag_now(self, table, collection_id, href):
        """The etag of this object as known now: the cache's, else the one the last write got back."""
        rows = self._store.query(f"SELECT etag FROM {table} WHERE collection_id = ? AND href = ?", (collection_id, href))
        if rows and rows[0]["etag"]:
            return rows[0]["etag"]
        with self._lock:
            return self._written.get(href, "")

    def _wrote(self, href, old, new):
        with self._lock:
            self._written.pop(href, None)
            self._written[href] = new
            if old:
                past = self._replaced.setdefault(href, set())
                past.add(old)
                if len(past) > 50:
                    past.pop()
            if len(self._written) > 500:
                self._written.pop(next(iter(self._written)))

    def push(self, collection_id, href, data, etag, table, base="", quiet=False):
        """PUT data (create when etag is ""), then keep the server's new etag. etag None: the one known when the
        write leaves; so it is too when an earlier write of the same object is still on its way."""
        if etag and self._outdated(href, etag):
            etag = None                  # read just before our last write of it came back: its etag is the new one
        self._write("put", table, self._href_of(collection_id), href, data, etag, base=base, quiet=quiet)

    def remove(self, collection_id, href, etag, table, quiet=False):
        self._write("delete", table, self._href_of(collection_id), href,
                    etag=None if not etag or self._outdated(href, etag) else etag, quiet=quiet)

    # ---- sending what waits -----------------------------------------------------------------------------
    def _flush(self):
        """Every write that waits, in order. Raises DavError when the cloud is out of reach: they all stay."""
        client, owner = self.client(), self._owner()
        if client is None:
            return
        while owner == self._owner() and (op := self._queue.claim(owner)) is not None:
            try:
                self._send(client, op)
            except DavError as error:
                self._queue.release(op["id"])
                if error.status in AWAY:
                    raise
                if op["tries"] + 1 < TRIES:
                    raise                            # the server failed on it: again in a while
                self._refused(client, op, error)
            except BaseException:
                # a bug on this one write must neither block the others for good nor lose it at once
                self._queue.release(op["id"])
                if op["tries"] + 1 < TRIES:
                    raise
                traceback.print_exc()
                self._refused(client, op, DavError(500))

    def _send(self, client, op):
        """One write. Returns once it is settled (done, merged or refused); raises when it has to wait."""
        kind, href = op["kind"], op["href"]
        try:
            if kind == "put":
                self._send_put(client, op)
            elif kind == "delete":
                etag = op["etag"] or self._etag_now(op["tbl"], self._id_of(op["home"]), href)
                client.delete(href, etag or None, bool(op["quiet"]))
                self._queue.done(op)
            elif kind == "move":
                self._send_move(client, op)
            else:
                values = json.loads(op["data"] or "{}")
                if kind == "caldelete":
                    client.delete(href)
                elif kind == "calprops":
                    client.update_calendar(href, values.get("name"), values.get("color"), values.get("order"))
                elif values.get("url"):
                    client.subscribe(href, values["url"], values["name"], values["color"])
                else:
                    client.make_calendar(href, values["name"], values["color"], bool(values.get("tasks")))
                self._queue.done(op)
        except DavError as error:
            if error.status in AWAY or error.status >= 500 and error.status not in (501, 507):
                raise
            if kind == "calmake" and error.status == 405 and op["tries"]:
                self._queue.done(op)                 # made the first time, its answer lost
                return
            self._refused(client, op, error)

    def _send_put(self, client, op):
        href, table, data, quiet = op["href"], op["tbl"], op["data"], bool(op["quiet"])
        collection_id = self._id_of(op["home"])
        etag = op["etag"] if op["etag"] is not None else self._etag_now(table, collection_id, href)
        content = "text/calendar; charset=utf-8" if table == "events" else "text/vcard; charset=utf-8"
        try:
            new = client.put(href, data, content, etag or None, quiet)
        except DavError as error:
            if error.status not in (404, 412):
                raise
            found = client.multiget(op["home"], [href], "calendar" if table == "events" else "addressbook")
            if not found:
                # deleted elsewhere since, changed here: what I wrote is kept, unless it is all gone (a calendar)
                if error.status == 404:
                    raise
                new = client.put(href, data, content, None, quiet)
            else:
                theirs_etag, theirs = next(iter(found.values()))
                if _same(theirs, data):              # it had arrived: only the answer was lost
                    new = theirs_etag
                else:
                    ours = op["own"] or op["tries"] and not etag or op["sent"] and _same(theirs, op["sent"])
                    merged = data if ours else (self._merge(table, op["base"], data, theirs)
                                                or self._merge(table, op["sent"], data, theirs))
                    if not merged:
                        raise
                    new = client.put(href, merged, content, theirs_etag or None, quiet)
                    if merged != data and not self._queue.pending(op["owner"], href, op["id"]):
                        self._keep(table, collection_id, href, new, merged)
        self._wrote(href, etag, new)
        self._store.execute(f"UPDATE {table} SET etag = ? WHERE collection_id = ? AND href = ?", (new, collection_id, href))
        self._queue.done(op, new)

    def _merge(self, table, base, mine, theirs):
        """Changed here and in the cloud: both changes in one, "" when they are about the same thing."""
        if not base:
            return ""
        try:
            return ical.merge(base, mine, theirs) if table == "events" else vcard.merge(base, mine, theirs)
        except Exception:
            traceback.print_exc()
            return ""

    def _send_move(self, client, op):
        source, target = op["href"], op["dest"]
        try:
            etag = client.move(source, target)
        except DavError as error:
            if error.status not in (404, 412) or not op["tries"]:
                raise
            found = client.multiget(op["base"], [target], "calendar")
            if not found:
                raise
            etag = next(iter(found.values()))[0]     # moved the first time, its answer lost
        self._wrote(target, "", etag)
        self._store.execute("UPDATE events SET etag = ? WHERE collection_id = ? AND href = ?", (etag, self._id_of(op["base"]), target))
        self._queue.done(op, etag)

    def _refused(self, client, op, error):
        """The cloud said no for good: its version comes back here, and the window is told."""
        self._queue.done(op)
        self.failed.emit("conflict" if error.status == 412 else "save")
        if op["kind"] == "move":
            source, target = self._id_of(op["home"]), self._id_of(op["base"])
            self._store.execute("UPDATE OR REPLACE events SET collection_id = ?, href = ? WHERE collection_id = ? AND href = ?",
                                (source, op["href"], target, op["dest"]))
            self._restore(client, source, op["href"], "events")
        elif op["kind"] in ("put", "delete"):
            self._restore(client, self._id_of(op["home"]), op["href"], op["tbl"])
        elif op["kind"] != "calmake":
            # a calendar: read again whole, as the cloud has it
            self._store.execute("UPDATE collections SET sync_token = '' WHERE href = ?", (op["href"],))
            self._later.emit()

    def _keep(self, table, collection_id, href, etag, data):
        """This version of an object in the cache (a calendar the cache does not hold yet is read whole later)."""
        if not collection_id:
            return
        if table == "events":
            info = ical.index(data, self.addresses)
            if info:
                self._store.execute(
                    "INSERT INTO events (collection_id, href, etag, uid, title, start_ts, end_ts, recurring, pending, ics) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET etag = excluded.etag, "
                    "uid = excluded.uid, title = excluded.title, start_ts = excluded.start_ts, end_ts = excluded.end_ts, "
                    "recurring = excluded.recurring, pending = excluded.pending, ics = excluded.ics",
                    (collection_id, href, etag, info["uid"], info["title"], info["start_ts"], info["end_ts"],
                     int(info["recurring"]), int(info["pending"]), data))
        else:
            card = vcard.parse(data)
            self._store.execute(
                "INSERT INTO contacts (collection_id, href, etag, uid, name, sort_key, org, emails, phones, categories, vcard) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(collection_id, href) DO UPDATE SET etag = excluded.etag, "
                "uid = excluded.uid, name = excluded.name, sort_key = excluded.sort_key, org = excluded.org, "
                "emails = excluded.emails, phones = excluded.phones, categories = excluded.categories, vcard = excluded.vcard",
                (collection_id, href, etag, card["uid"], card["fn"], sort_key(card["fn"]), card["org"],
                 json.dumps([e["value"] for e in card["emails"]]), json.dumps([p["value"] for p in card["phones"]]),
                 json.dumps(card["categories"]), data))
        (self.calendarsChanged if table == "events" else self.contactsChanged).emit()

    def _restore(self, client, collection_id, href, table):
        """After a refused write: the server's version of this object again, or nothing if it has none."""
        kind = "calendar" if table == "events" else "addressbook"
        if not collection_id or self._queue.pending(self._owner(), href):
            return                       # its calendar is gone, or a later change of it is still to be sent
        try:
            found = client.multiget(self._href_of(collection_id), [href], kind)
        except DavError as error:
            if error.status in AWAY:
                # out of reach right now: read again whole at the next round
                self._store.execute(f"UPDATE {table} SET etag = '' WHERE collection_id = ? AND href = ?", (collection_id, href))
                self._store.execute("UPDATE collections SET sync_token = '' WHERE id = ?", (collection_id,))
                return
            found = {}
        if found:
            self._keep(table, collection_id, href, *next(iter(found.values())))
            return
        self._store.execute(f"DELETE FROM {table} WHERE collection_id = ? AND href = ?", (collection_id, href))
        (self.calendarsChanged if table == "events" else self.contactsChanged).emit()

    def _id_of(self, href):
        rows = self._store.query("SELECT id FROM collections WHERE href = ?", (href,))
        return rows[0]["id"] if rows else 0

    def _href_of(self, collection_id):
        rows = self._store.query("SELECT href FROM collections WHERE id = ?", (collection_id,))
        return rows[0]["href"] if rows else ""

    def shutdown(self):
        """Quitting: what waits is on disk; the next start sends it."""
        self._pool.shutdown(wait=False, cancel_futures=True)


def _same(a, b):
    """The same object, line ends and final blank aside."""
    return a.replace("\r\n", "\n").strip() == b.replace("\r\n", "\n").strip()


def plume_account_key(account):
    return (account[0], account[1]) if account else None
