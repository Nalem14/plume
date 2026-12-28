"""Meet's conversations and chat (QML: `meet`), offline first.

The list and the last messages come from the copy on this computer (store.py) at once; the cloud fills in.
The open conversation listens for new messages with Talk's long poll (one request that waits up to 30 s);
the list is read again every 15 s while the window is in front, every 20 s behind it (incoming calls), and at
once when the signaling server says something changed. Opening a conversation shows the copy here, then asks
only what came since it (the catch-up, one quick request on the poll's own thread, never behind other work);
a conversation not open that gets messages is read ahead into the copy, so its notification opens on them.

Everything the user does shows at once (« UI sans attente »): a message appears as soon as it is typed and
is sent behind (offline: it waits in the outbox), a reaction, an edit or a deletion change the bubble at
once; only a refusal of the cloud comes back, the change undone. Blocking calls run on a worker pool; their
results come back on the UI thread through a queued signal.
"""
import datetime
import json
import mimetypes
import re
import shutil
import sqlite3
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QByteArray, QModelIndex, QObject, Property, Qt, QTimer, QUrl,
                            Signal, Slot)
from PySide6.QtGui import QCursor, QGuiApplication, QWindow

import cloud
import freezetrail
import links
import system
from qmlvalue import JsCache, js_property
from meet_core import api, richtext
from meet_core.together import Together
from meet_core.pool import Pool
from meet_core.presence import Presence
from meet_core.store import Store

GROUP_SECONDS = 300           # a message within 5 min of the one before, same author: no name, no avatar
# Talk's messages that only change another one (its `parent` is the new version): not shown themselves
UPDATES = {"message_deleted", "message_edited", "reaction", "reaction_deleted", "reaction_revoked", "poll_voted",
           "history_cleared", "thread_created", "thread_renamed"}
# system messages that make noise in a list: shown, but folded together in a row
QUIET = {"call_joined", "call_left", "user_added", "user_removed", "moderator_promoted", "moderator_demoted"}
REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🙏", "👏", "🎉"]


def in_thread(m):
    """An answer inside a thread (Talk 25): shown in the thread, not in the chat (its first message is)."""
    return bool(m.get("isThread")) and int(m.get("threadId") or 0) not in (0, int(m.get("id") or 0))


def giphy_id(url):
    """The id of a Giphy GIF from its page (giphy.com/gifs/<slug>-<id>, what Talk web sends) or its media link."""
    m = re.match(r"^https?://(?:www\.)?giphy\.com/gifs/(?:[^/?#]*-)?([A-Za-z0-9]+)/?$", url.strip())
    m = m or re.match(r"^https?://media\d*\.giphy\.com/media/([A-Za-z0-9]+)/[^/?#]+\.gif", url.strip())
    return m.group(1) if m else ""


def first_link(text, server=""):
    """The first web address of a message (its preview under the bubble), "" for none, a GIF or a conversation
    of our cloud (a link to a message: its quote says it already)."""
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))   # a quote: not ours
    url = richtext.first_url(text)
    return "" if giphy_id(url) or (server and url.startswith(server + "/call/")) else url


# what a conversation's details change at each reading without anything to show (its last ping, its session…)
VOLATILE = {"lastPing", "sessionId", "lastActivity", "lastMessage", "lastReadMessage", "lastCommonReadMessage",
            "unreadMessages", "unreadMention", "unreadMentionDirect", "participantFlags"}


def _steady(room):
    return {k: v for k, v in (room or {}).items() if k not in VOLATILE}


class KeyedModel(QAbstractListModel):
    """A list QML shows as a ListView (role modelData), changed row by row: a list of dicts given again whole moves,
    inserts, removes and updates only what differs (by key). A JS array as a model is drawn again whole at each change:
    every row of the conversations' list was made again each time one was read, and the list jumped to the top."""
    ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.rows = []
        self.keys = []
        self._key = key
        self._js = JsCache()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def roleNames(self):
        return {self.ROLE: b"modelData"}

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == self.ROLE and 0 <= index.row() < len(self.rows):
            return self._js.get(self.rows[index.row()])
        return None

    def set_rows(self, rows):
        self._js.keep_only(list(self.rows) + list(rows))
        new_keys = [self._key(r) for r in rows]
        if len(set(new_keys)) != len(new_keys):              # never twice the same key: the whole list again
            self.beginResetModel()
            self.rows, self.keys = list(rows), new_keys
            self.endResetModel()
            return
        wanted = set(new_keys)
        for i in range(len(self.keys) - 1, -1, -1):
            if self.keys[i] not in wanted:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self.rows[i], self.keys[i]
                self.endRemoveRows()
        for target, (key, row) in enumerate(zip(new_keys, rows)):
            if target < len(self.keys) and self.keys[target] == key:
                if self.rows[target] != row:
                    self.rows[target] = row
                    at = self.index(target)
                    self.dataChanged.emit(at, at, [self.ROLE])
                continue
            if key in self.keys:
                j = self.keys.index(key, target)
                self.beginMoveRows(QModelIndex(), j, j, QModelIndex(), target)
                self.keys.insert(target, self.keys.pop(j))
                self.rows.insert(target, self.rows.pop(j))
                self.endMoveRows()
                if self.rows[target] != row:
                    self.rows[target] = row
                    at = self.index(target)
                    self.dataChanged.emit(at, at, [self.ROLE])
            else:
                self.beginInsertRows(QModelIndex(), target, target)
                self.keys.insert(target, key)
                self.rows.insert(target, row)
                self.endInsertRows()


class MessageModel(QAbstractListModel):
    """The messages of the open conversation, oldest first. Rows are dicts (see Library._row)."""
    KEYS = ["key", "id", "actorType", "actorId", "name", "self", "time", "html", "plain", "system", "deleted",
            "edited", "reactions", "parent", "files", "poll", "location", "grouped", "day", "pending", "failed",
            "read", "mentioned", "emojiOnly", "voice", "gif", "link", "replyable", "ref", "avatar", "silent", "kind",
            "thread", "threadTitle", "threadReplies", "pinned", "album", "inAlbum"]
    ROLES = {Qt.ItemDataRole.UserRole + i: k.encode() for i, k in enumerate(KEYS)}
    ROW = Qt.ItemDataRole.UserRole + 500      # the whole row as one JS object (MessageRow's m), made once per row
    ALBUM_SECONDS = 120           # pictures sent one after the other (a selection, a paste of several)

    lastMineChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self._js = JsCache()
        # our last message (« Lu » under it): one index here rather than each row looking at all those after it
        self._last_mine = -1
        for signal in (self.modelReset, self.rowsInserted, self.rowsRemoved, self.rowsMoved, self.dataChanged):
            signal.connect(self._recount)

    def _recount(self, *_):
        i = len(self.rows) - 1
        while i >= 0 and not self.rows[i].get("self"):
            i -= 1
        if i != self._last_mine:
            self._last_mine = i
            self.lastMineChanged.emit()

    @Property(int, notify=lastMineChanged)
    def lastMine(self):
        return self._last_mine

    @staticmethod
    def _picture(row):
        """A message that is one picture and nothing else (no caption, answer, reaction or thread): it can join an
        album."""
        files = row.get("files") or []
        if len(files) != 1 or row.get("system") or row.get("deleted") or row.get("parent") or row.get("poll") \
                or row.get("reactions") or row.get("thread") or row.get("voice"):
            return False
        f = files[0]
        if not (f.get("preview") or f.get("local")) or not str(f.get("mime") or "").startswith("image/"):
            return False
        text = (row.get("plain") or "").strip()
        return text in ("", str(f.get("name") or "")) or text.strip("{} ") == "file"

    def _regroup(self):
        """Pictures in a row from the same person, a moment apart, shown together like an album (WhatsApp): the first
        message carries them all (album), the others are folded under it (inAlbum). Returns the rows that changed."""
        changed, i, n = [], 0, len(self.rows)
        while i < n:
            j = i + 1
            if self._picture(self.rows[i]):
                while j < n and self._picture(self.rows[j]) and not self.rows[j].get("day") \
                        and self.rows[j].get("actorId") == self.rows[i].get("actorId") \
                        and self.rows[j].get("actorType") == self.rows[i].get("actorType") \
                        and int(self.rows[j].get("time") or 0) - int(self.rows[j - 1].get("time") or 0) <= self.ALBUM_SECONDS:
                    j += 1
            run = self.rows[i:j]
            for k, row in enumerate(run):
                album = [dict(r["files"][0], message=r["id"], key=r["key"]) for r in run] if k == 0 and len(run) > 1 else []
                folded = k > 0
                if "album" not in row or row["album"] != album or row.get("inAlbum") != folded:
                    row["album"], row["inAlbum"] = album, folded
                    changed.append(i + k)
            i = j
        return changed

    def _changed(self, indices):
        for i in indices:
            if 0 <= i < len(self.rows):
                self._js.forget(self.rows[i])       # changed in place (an album, reactions…): its JS object again
            idx = self.index(i, 0)
            self.dataChanged.emit(idx, idx)

    def roleNames(self):
        names = {k: QByteArray(v) for k, v in self.ROLES.items()}
        names[self.ROW] = QByteArray(b"row")
        return names

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self.rows)):
            return None
        if role == self.ROW:
            return self._js.get(self.rows[index.row()])
        key = self.ROLES.get(role)
        return self.rows[index.row()].get(key.decode()) if key else None

    def reset(self, rows):
        freezetrail.note("meet.model reset", f"{len(self.rows)} → {len(rows)} rows")
        self.beginResetModel()
        self.rows = list(rows)
        self._regroup()
        self._js.keep_only(self.rows)
        self.endResetModel()

    def append(self, rows):
        if not rows:
            return
        start = len(self.rows)
        freezetrail.note("meet.model append", f"{len(rows)} at {start}")
        self.beginInsertRows(QModelIndex(), start, start + len(rows) - 1)
        self.rows.extend(rows)
        changed = self._regroup()
        self.endInsertRows()
        self._changed([i for i in changed if i < start])

    def prepend(self, rows):
        if not rows:
            return
        freezetrail.note("meet.model prepend", f"{len(rows)} before {len(self.rows)}")
        self.beginInsertRows(QModelIndex(), 0, len(rows) - 1)
        self.rows[0:0] = rows
        changed = self._regroup()
        self.endInsertRows()
        self._changed([i for i in changed if i >= len(rows)])

    def insert(self, i, row):
        if i >= len(self.rows):
            self.append([row])
            return
        self.beginInsertRows(QModelIndex(), i, i)
        self.rows.insert(i, row)
        changed = self._regroup()
        self.endInsertRows()
        self._changed([k for k in changed if k != i])

    def find(self, key):
        for i, row in enumerate(self.rows):
            if row["key"] == key:
                return i
        return -1

    def replace(self, i, row):
        self.rows[i] = row
        self._changed(sorted(set(self._regroup()) | {i}))

    def remove(self, i):
        freezetrail.note("meet.model remove", f"{i} of {len(self.rows)}")
        self.beginRemoveRows(QModelIndex(), i, i)
        del self.rows[i]
        changed = self._regroup()
        self.endRemoveRows()
        self._changed(changed)

    @Slot(int, result="QVariantMap")
    def get(self, i):
        return self.rows[i] if 0 <= i < len(self.rows) else {}

    @Slot(str, result=int)
    def indexOf(self, key):
        return self.find(key)

    @Slot(int, result=int)
    def idAt(self, i):
        """The message id of a row (0 for a message still being sent): where the view stood, kept per conversation."""
        return int(self.rows[i].get("id") or 0) if 0 <= i < len(self.rows) else 0


IDLE = 120                    # no key, click or mouse move on this computer for that long: away from it

class Library(QObject):
    changed = Signal()                # rooms, counts
    roomChanged = Signal()            # the open conversation (details, participants)
    stateChanged = Signal()
    peopleChanged = Signal()          # the search for people
    done = Signal(str, bool, str)     # what, ok, message
    addingChanged = Signal()          # people being added to the open conversation (AddPeople)
    myStatusChanged = Signal()        # our own status (what the others see)
    badge = Signal(int)               # conversations waiting for the user: the dock's count
    arrived = Signal("QVariantMap")   # a new message elsewhere than in the open conversation (notifications)
    ringing = Signal("QVariantMap")   # a call starts somewhere we are not: {token, name, video, avatar}
    ringStopped = Signal(str)         # that call ended (or was answered elsewhere)
    missedCall = Signal("QVariantMap")  # a call to us (one-to-one) that nobody answered: {token, name, avatar}
    olderLoaded = Signal(int)         # rows added at the top (the view keeps its place)
    jumped = Signal(int)              # a message to show (search, link): the view scrolls to it
    unreadAt = Signal(int)            # the conversation just opened: its first unread message (the view starts there)
    firstUnreadChanged = Signal()     # the line « Nouveaux messages » moved (also while away: no scroll)
    latestShown = Signal()            # back from a message far up: the newest messages are in the list again
    arrivedHere = Signal(int)         # messages of others in the open conversation (the view counts them when up)
    detachedChanged = Signal()
    openingChanged = Signal()         # a conversation with nothing here yet waits for its messages (its loading shape)
    reactorsRead = Signal(int, "QVariantMap")   # message id, {emoji: [names]} (who reacted, for the tooltip)
    pollChanged = Signal(str)
    searchDone = Signal("QVariantList", str, bool)   # what was found, for which words, and whether the cloud answered
    typingChanged = Signal()
    extrasChanged = Signal()          # pinned message, scheduled, bans, breakout rooms, threads of the open one
    autoshareChanged = Signal()       # « Partager mes enregistrements dans la conversation » (Meet web's preference)
    homeChanged = Signal()            # upcoming meetings, reminders, calendars (the home of Meet)
    meetingReady = Signal(str)        # « Nouvelle réunion »: its conversation, to call at once
    privateReplyReady = Signal("QVariantMap")   # « Répondre en privé »: the message to quote in the one-to-one now open
    settingsChanged = Signal()        # the bots of the open conversation (its settings window)
    hooksChanged = Signal()           # the webhooks of the open conversation (names and pictures of their messages)
    sharedChanged = Signal()          # what was shared in the open conversation (the details' tab)
    filesChanged = Signal()           # everything shared, for the tab « Fichiers » of a group
    tagsChanged = Signal()            # the account's tags of conversations
    emailsImported = Signal("QVariantMap")   # a CSV of addresses: counted (testRun) or invited
    _ran = Signal(object)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._t = app.t
        self.model = MessageModel(self)
        # the conversations' list, changed row by row (KeyedModel), once per turn of the event loop however many
        # changes came together
        self._rooms_model = KeyedModel(lambda r: ("h:" + str(r.get("header")) + ":" + str(r.get("sectionId") or "")) if r.get("header") else r.get("token"), self)
        self._rooms_timer = QTimer(self)
        self._rooms_timer.setSingleShot(True)
        self._rooms_timer.setInterval(0)
        self._rooms_timer.timeout.connect(lambda: self._rooms_model.set_rows(self.rooms))
        self.changed.connect(self._rooms_timer.start)
        self._pool = Pool(3, "meet")
        self._changes = Pool(1, "meet-changes")       # what the person changes, in the order they did it
        self._transfers = Pool(2, "meet-files")       # files up and down: a big one never holds the chat back
        self._held = []               # changes made here the cloud may not know yet (_hold): kept over what it answers
        self._base, self._ops = None, []              # the list's sections as the cloud has them, the changes on their way
        self._emptied = False
        self._reads = {}              # conversations read offline → (last message, hold): told once back
        self._reading_lock = threading.Lock()
        self._reading = {}            # conversations whose reading is about to be told → (last message, their holds)
        self._fetching = {}           # a file being fetched → those who wait for it
        self._refused = {}            # a message of the outbox → how many times the cloud was too busy for it
        self._uploaded = {}           # a file of ours sent → its name in the cloud (its message takes the row's place)
        self._ran.connect(lambda job: job(), Qt.ConnectionType.QueuedConnection)
        self._talk = None
        self._store = None
        self._state = "loading"       # loading | ready | offline | signed_out
        self._rooms = []              # as Talk gives them
        # the list in sections (Meet web's: GET /apps/meet/api/sidebar), the last one read kept for the next start
        self._sidebar = {"sections": [], "rooms": {}, "bots": [], "prefs": {}}
        self._sidebar_ok = False      # the account has Meet web (its own sections, kept on the server)
        self._last_sidebar = 0.0
        self._filter = app.pref("filter")
        self._query = ""
        self._current = ""
        self._room = {}
        self._participants = []
        self._bots = []                   # the Ornis bots of the open conversation (BotGateway)
        self._hooks = {"canManage": False, "items": []}   # its webhooks (MeetWebhooks)
        self._adding = False
        self._people = []
        self._people_query = self._people_for = ""
        self._gen = 0                 # the long poll of the open conversation (a new one stops the old)
        self._older_done = set()
        self._loading_older = False
        self._active = True
        self._last_refresh = 0
        self._notified = {}           # token -> last message id told in a notification
        self._polls = {}
        self._missed = {"from": 0, "count": 0}   # what was not read when the conversation opened (Ornis sums it up)
        self._first_unread = 0        # the first of them, for the line « Nouveaux messages » (0 = none)
        self._unread_pending = False  # still to find (the cached messages may not have them yet)
        self._away_line = False       # the window went behind: the first message of the others then gets the line
        self._caught = 0              # the generation whose catch-up is in (its room read may not undo the read)
        self._prefetching = set()     # conversations read ahead (not open)
        self._detached = False        # the list shows messages far up (a jump): the newest are only in the store
        self._opening = False         # opened with nothing here: its messages are on their way
        self._missed_told = {}        # token -> id of the last « call_missed » told
        self._reactors = {}           # (token, message id) -> {emoji: [names]}
        self._jump_after = 0          # a link to a message: shown once the conversation is open
        self._typing = {}
        self._extras = {"pinned": {}, "scheduled": [], "bans": [], "breakout": [], "threads": [], "recordings": []}
        self._followed = []
        self._settings = {"bots": [], "loaded": False}
        self._shared = {"loaded": False, "kinds": []}
        self._shared_loading = ""
        self._files = {"token": "", "loaded": False, "items": [], "more": {}}
        self._tags = []
        self._home = {"events": [], "reminders": [], "calendars": []}
        self._last_home = 0
        self._last_tags = 0
        self.thread_model = MessageModel(self)
        self._counted = set()             # thread answers already counted on their first message
        # the newest id seen per conversation, updates included (a reaction is unread in a one-to-one
        # conversation for Talk but never a row here: read up to it, or the badge comes back for ever)
        self._seen = {}
        self._after_create = None         # what to do once a conversation asked for exists (call it)
        self._thread = {}
        self.in_call = ""             # the conversation of our call (Calls sets it): it does not ring
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._previews = {}           # link → its preview (None while asked)
        self._cards = {}              # message id → its webhook cards ({} none, None while asked)
        self._card_wait = {}          # message id → conversation, asked together a moment later
        self._card_timer = QTimer(self)
        self._card_timer.setSingleShot(True)
        self._card_timer.setInterval(60)
        self._card_timer.timeout.connect(self._ask_cards)
        self._gifs_loading = set()
        # our presence for the others (the cloud's user status): online while a window is in front, else away
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(5 * 60 * 1000)
        self._heartbeat.timeout.connect(self._beat)
        self._last_front = time.time()
        self._beaten = ""
        self._my_status = {"status": "", "icon": "", "message": "", "clearAt": 0}
        self._outbox_timer = QTimer(self)
        self._outbox_timer.setInterval(20000)
        self._outbox_timer.timeout.connect(self._flush_outbox)
        self._open_thread = ""            # the message of the outbox whose thread opens beside once it is there
        self._sending = set()             # conversations with a message on its way (one at a time: in order, never twice)
        # private replies (Talk's `private-reply`): message id → {token, name, raw} of the conversation it comes from;
        # _private_wait: the one-to-one being opened for one, {user, quote}
        self._private_parents = {}
        self._private_wait = None
        # the signaling server: rings at once, who is writing (presence.py)
        self.presence = Presence(self)
        # Like Slack: the phone is notified only once this computer is left. Talk notifies no one who is in the
        # conversation; we are in the one open while someone is at the computer (a key, a click or a move in
        # any app within IDLE, the screen not locked: system.idle_seconds) and Meet is shown in a window that is
        # not minimised, even behind another app (a second screen). Where the system does not tell, the old
        # rule with our own windows: in front, and the pointer moved (or the window came to the front) within IDLE.
        # Never an event filter on the whole application: PySide wraps every object an event goes to, Chromium's
        # own included, and that crashed Plume on Linux and macOS (CI of 1.16.1).
        self.module_shown = lambda: True   # Plume: Meet is the module shown (suite.py)
        self._input = time.monotonic()
        self._here = False                 # in the open conversation for Talk
        self._at_computer = True           # someone at this computer (our status: online / away)
        self._cursor = None
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(5000)
        self._idle_timer.timeout.connect(self._update_presence)
        self._idle_timer.start()
        self.presence.roomsChanged.connect(self._pushed)
        self.presence.typingChanged.connect(self.typingChanged)
        self._together = Together(self)
        app.accountChanged.connect(self._account_changed)
        self._account_changed()

    @Property(QObject, constant=True)
    def together(self):
        """Documents, dates, absences, position, the settings of the account (together.py)."""
        return self._together

    # ---- plumbing ----------------------------------------------------------------------------------------
    def _bg(self, work, then=None, pool=None):
        """work() behind, then(its result) here; an answer for an account signed out meanwhile is dropped."""
        talk = self._talk

        def back(result):
            if talk is self._talk:
                then(result)

        def run():
            try:
                result = work()
            except Exception as error:  # noqa: BLE001 (a failure of the network or the cloud)
                result = error
            if then is not None and where.open:          # closed: the app quits, nobody to tell any more
                try:
                    self._ran.emit(lambda: back(result))
                except RuntimeError:
                    pass
        where = pool or self._pool
        where.submit(run)

    # ---- changes shown before the cloud has them -----------------------------------------------------------
    def _hold(self, token, apply):
        """A change of a conversation (apply(room); None: it is gone) made here at once: a list asked before the cloud had
        it does not undo it. Returns the hold, for _held_done."""
        hold = {"token": token, "apply": apply, "done": None, "changed": {}}
        for r in self._copies(token):
            if apply is None:
                break
            before = dict(r)
            apply(r)
            for k in set(before) | set(r):
                if before.get(k) != r.get(k):
                    hold["changed"].setdefault(k, (before.get(k), r.get(k)))
        self._held.append(hold)
        return hold

    def _copies(self, token):
        out = [r for r in self._rooms if r["token"] == token]
        if self._room and self._room.get("token") == token and not any(r is self._room for r in out):
            out.append(self._room)
        return out

    def _held_done(self, hold, ok):
        """The cloud answered: the change stays (over the lists asked before now), or only it is undone."""
        if ok:
            hold["done"] = time.monotonic()
            return
        if hold in self._held:
            self._held.remove(hold)
        for r in self._copies(hold["token"]):
            for k, (old, new) in hold["changed"].items():
                if r.get(k) == new:
                    r[k] = old

    def _overlay(self, rooms, asked):
        """The conversations the cloud gave (asked at that moment), with the changes it did not have yet."""
        self._held = [h for h in self._held if h["done"] is None or h["done"] >= asked]
        gone = {h["token"] for h in self._held if h["apply"] is None}
        for h in self._held:
            for r in rooms:
                if h["apply"] is not None and r.get("token") == h["token"]:
                    h["apply"](r)
        return [r for r in rooms if r.get("token") not in gone]

    def talk(self):
        return self._talk

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            self.stateChanged.emit()

    def _account_changed(self):
        account = self.app.account()
        if self._talk is not None and account and account == (self._talk.server, self._talk.user, self._talk.password):
            return                       # the same account (its profile came): nothing to start again
        if self._current:                # another account: nothing of the previous one stays open
            self._close_room()
        self._gen += 1
        first = self._talk is None and self._store is None
        old_store = self._store
        self._talk, self._store = None, None          # what still comes for the account before finds nobody
        if old_store is not None:
            old_store.close()
        self._forget_account(first)
        if not account:
            self.presence.stop()
            self._rooms, self._current, self._room = [], "", {}
            self.model.reset([])
            self._set_state("signed_out")
            self.changed.emit()
            self.roomChanged.emit()
            return
        server, user, password = account
        self._talk = api.Talk(server, user, password)
        try:
            self._store = Store(user)
        except sqlite3.Error:
            self._store = Store(user, path=system.DATA / f"meet-{uuid.uuid4().hex[:6]}.db")
        store = self._store
        try:
            self._talk.know(json.loads(store.meta("features") or "null"))
        except ValueError:
            pass
        self._talk.on_features = lambda known: self._features_read(store, known)
        self._rooms = self._store.rooms()
        try:                                          # the last list in sections read, until the server answers
            cached = json.loads(self.app.pref("sidebar") or "null")
        except ValueError:
            cached = None
        if isinstance(cached, dict) and isinstance(cached.get("rooms"), dict) and cached.get("of", user) == user:
            self._sidebar, self._sidebar_ok = cached, True
        else:
            self._sidebar = {"sections": [], "rooms": {}, "bots": [],
                             "prefs": {"sort": self.app.pref("sort") or "activity", "list-sections": self.app.pref("list_sections") or "yes"}}
        self._base = json.loads(json.dumps(self._sidebar))
        self._set_state("ready" if self._rooms else "loading")
        self.changed.emit()
        self._publish_badge()
        self.refresh()
        def profile(info):
            if isinstance(info, dict) and info:
                self.app.set_profile({"name": str(info.get("displayname") or user), "email": str(info.get("email") or "")})
        self._bg(lambda: cloud.userinfo(server, user, password), profile)
        self._outbox_timer.start()
        self._heartbeat.start()
        self._beaten = ""
        self._beat()
        self.presence.start(account)

    def _forget_account(self, first):
        """Nothing of the account before stays: neither its lists, nor who it follows, nor its status."""
        self._sending, self._notified, self._counted, self._seen = set(), {}, set(), {}
        self._reads, self._reading = {}, {}
        self._held, self._ops, self._base, self._fetching, self._refused, self._uploaded = [], [], None, {}, {}, {}
        self._rooms, self._people = [], []
        self._people_query = self._people_for = ""
        self._missed_told, self._prefetching, self._older_done = {}, set(), set()
        self._reactors, self._polls, self._cards, self._card_wait, self._previews = {}, {}, {}, {}, {}
        self._private_parents, self._private_wait, self._after_create = {}, None, None
        self._thread, self._followed, self._tags = {}, [], []
        self._shared_loading = ""
        self._home = {"events": [], "reminders": [], "calendars": []}
        self._last_home = self._last_tags = self._last_sidebar = self._last_refresh = 0
        self._my_status = {"status": "", "icon": "", "message": "", "clearAt": 0}
        self._adding = self._loading_older = False
        self._query = ""
        if first:
            return
        if self._filter.startswith("tag:"):
            self._filter = "all"
        self.app.setPref("sidebar", "")
        self.thread_model.reset([])
        for signal in (self.addingChanged, self.homeChanged, self.tagsChanged, self.threadsChanged, self.extrasChanged,
                       self.myStatusChanged, self.peopleChanged, self.typingChanged):
            signal.emit()

    def _features_read(self, store, known):
        """(on a worker) What the cloud can do, just read: kept for the next start (never waited for by the window),
        and the open conversation shows what it now can."""
        try:
            text = json.dumps(known)
            changed = text != store.meta("features")
            if changed:
                store.set_meta("features", text)
        except sqlite3.Error:
            return
        if changed:
            self._ran.emit(self.roomChanged.emit)

    def set_active(self, active):
        """The window is in front (15 s between two reads of the list) or not (20 s: a call must ring soon)."""
        was = self._active
        self._active = active
        if was and not active:
            self._away_line = True        # what comes now is « Nouveaux messages » when back (as in Slack)
        if active:
            self._input = time.monotonic()
        if active or was:
            self._last_front = time.time()
        self._timer.start(15000 if active else 20000)
        if active and self._beaten != "online":
            self._beat()
        self._update_presence()
        if active:
            if time.time() - self._last_refresh > 10:
                self.refresh()
            if self._current:
                self._mark_read(self._current)

    def _window_shown(self):
        hidden = (QWindow.Visibility.Hidden, QWindow.Visibility.Minimized)
        return any(w.isVisible() and w.visibility() not in hidden and w.flags() & Qt.WindowType.Popup != Qt.WindowType.Popup
                   for w in QGuiApplication.topLevelWindows())

    def _update_presence(self):
        idle = system.idle_seconds()
        known = idle is not None
        if not known:                      # not told: our own windows, in front
            cursor = QCursor.pos()
            if cursor != self._cursor:
                self._cursor = cursor
                self._input = time.monotonic()
            idle = time.monotonic() - self._input if self._active else IDLE
            at_computer = self._active and idle < IDLE
            shown = self._active
        else:
            at_computer = idle < IDLE
            shown = self._window_shown()
        here = at_computer and shown and bool(self.module_shown())
        if here != self._here:
            self._here = here
            self.presence.follow(self._current if here else "")
        if at_computer != self._at_computer:
            self._at_computer = at_computer
            if at_computer:
                self._last_front = time.time()
            elif known or self._active:
                self._last_front = time.time() - 300   # idle: « away » at once, not 5 minutes later
            self._beat()

    def _beat(self):
        """Our heartbeat: « online » if a window was in front in the last 5 minutes, else « away ». The cloud
        answers with our status (a status chosen by hand stays as it is)."""
        talk = self._talk
        if talk is None:
            return
        status = "online" if self._at_computer or time.time() - self._last_front < 300 else "away"
        self._beaten = status
        self._bg(lambda: (talk.heartbeat(status), talk.my_status())[1], self._read_my_status)

    def _read_my_status(self, result):
        status, data = result if isinstance(result, tuple) else (0, None)
        if status == 200 and isinstance(data, dict):
            self._my_status = {"status": data.get("status") or "", "icon": data.get("icon") or "",
                               "message": data.get("message") or "", "clearAt": int(data.get("clearAt") or 0)}
            self.myStatusChanged.emit()

    @js_property(notify=myStatusChanged)
    def myStatus(self):
        return self._my_status

    @Slot(str)
    def setMyStatus(self, status):
        """Online, away, do not disturb, busy, invisible: shown at once, the cloud follows."""
        talk = self._talk
        if talk is None or status == self._my_status.get("status"):
            return
        before = dict(self._my_status)
        self._my_status = dict(self._my_status, status=status)
        self.myStatusChanged.emit()

        def then(result):
            if not (isinstance(result, tuple) and result[0] == 200):
                self._my_status = before
                self.myStatusChanged.emit()
                self.done.emit("status", False, self._t["status_failed"])
            else:
                self._read_my_status(result)
        self._bg(lambda: talk.set_status(status), then)

    @Slot(str, str, int)
    def setMyStatusMessage(self, icon, message, clear_after):
        """The message the others read under our name (clear_after: seconds, 0 = never; -1 = end of today)."""
        talk = self._talk
        if talk is None:
            return
        icon, message = icon.strip(), message.strip()[:80]
        if clear_after == -1:
            end = datetime.datetime.now().replace(hour=23, minute=59, second=59)
            clear_at = int(end.timestamp())
        else:
            clear_at = int(time.time()) + clear_after if clear_after > 0 else None
        before = dict(self._my_status)
        self._my_status = dict(self._my_status, icon=icon, message=message, clearAt=clear_at or 0)
        self.myStatusChanged.emit()

        def then(result):
            if not (isinstance(result, tuple) and result[0] == 200):
                self._my_status = before
                self.myStatusChanged.emit()
                self.done.emit("status", False, self._t["status_failed"])
        self._bg(lambda: talk.set_status_message(icon, message, clear_at), then)

    def _pushed(self):
        """The signaling server says a conversation changed: the list now (at most once a second)."""
        if time.time() - self._last_refresh > 1:
            self.refresh()
        else:
            QTimer.singleShot(1200, self.refresh)

    @js_property(notify=typingChanged)
    def typing(self):
        """Who writes in the open conversation (names, each once). A session without a name is never dropped:
        its participant's name, else the conversation's (one-to-one), else « Invité »."""
        me = self._talk.user if self._talk else ""
        known = {p.get("actorId"): p.get("displayName") or "" for p in self._participants if p.get("actorType") == "users"}
        names = []
        for name, user in self.presence.typers():
            if user and user == me:           # our other computer or phone
                continue
            name = name or known.get(user, "") or \
                (self._room.get("displayName", "") if self._room.get("type") == api.ONE_TO_ONE else "") or self._t["guest"]
            if name not in names:
                names.append(name)
        return names

    @Slot(bool)
    def setTyping(self, on):
        # « Ne pas montrer quand j'écris » of Talk (typing privacy 1): as Talk web, nothing is sent
        talk = self._talk
        if on and talk is not None and int(talk.config("chat", "typing-privacy", 0) or 0) == 1:
            return
        self.presence.typing(on)

    quitting = Signal()               # what is being typed goes to its draft now

    def shutdown(self):
        self.quitting.emit()
        self._gen += 1
        self.presence.stop()
        self._timer.stop()
        for pool in (self._pool, self._changes, self._transfers):
            pool.shutdown()

    # ---- state for the QML -------------------------------------------------------------------------------
    @Property(str, notify=stateChanged)
    def state(self):
        return self._state

    @Property(QObject, constant=True)
    def messages(self):
        return self.model

    @js_property(constant=True)
    def quickReactions(self):
        return REACTIONS

    @Property(str, notify=changed)
    def filter(self):
        return self._filter

    @Slot(str)
    def setFilter(self, value):
        self._filter = value
        self.app.setPref("filter", value)
        self.changed.emit()

    @Slot(str)
    def setQuery(self, text):
        self._query = links.fold(text.strip())
        self.changed.emit()

    @js_property(notify=changed)
    def rooms(self):
        rows = []
        for r in self._rooms:
            if r.get("type") == api.CHANGELOG and not r.get("unreadMessages"):
                continue
            archived = bool(r.get("isArchived"))
            f = self._filter
            if f == "archived" and not archived:
                continue
            if f != "archived" and archived and not self._query:
                continue
            if f == "unread" and not r.get("unreadMessages"):
                continue
            if f == "mentions" and not (r.get("unreadMention") or r.get("unreadMentionDirect")):
                continue
            if f == "favorites" and not r.get("isFavorite"):
                continue
            if f.startswith("tag:") and f[4:] not in [str(t) for t in r.get("tagIds") or []]:
                continue
            if self._query and self._query not in links.fold(r.get("displayName")):
                continue
            rows.append(self._room_row(r))
        # favourites first, then by activity (Talk's order) or by name (« Par nom », the same choice as the web)
        if (self._sidebar.get("prefs") or {}).get("sort") == "alphabetical":
            rows.sort(key=lambda row: (not row["favorite"], links.fold(row["name"])))
        else:
            rows.sort(key=lambda row: (not row["favorite"], -row["activity"]))
        if self._filter == "all" and not self._query and self.sectioned:
            return self._in_sections(rows)
        return rows

    @Property(QObject, constant=True)
    def roomsModel(self):
        """The conversations' list as the sidebar shows it (rooms, row by row)."""
        return self._rooms_model

    # ---- the list in sections, as Meet web: Groupes (and the person's own sections), Conversations, Bots ----------
    @Property(bool, notify=changed)
    def sectioned(self):
        return (self._sidebar.get("prefs") or {}).get("list-sections", "yes") != "no"

    @Property(bool, notify=changed)
    def ownSections(self):
        """The person may make their own sections (their account has Meet web, which keeps them)."""
        return self._sidebar_ok

    @Property(str, notify=changed)
    def listSort(self):
        return (self._sidebar.get("prefs") or {}).get("sort") or "activity"

    @js_property(notify=changed)
    def sections(self):
        return [dict(x) for x in self._sidebar.get("sections") or []]

    def _kind(self, row):
        if row["token"] in (self._sidebar.get("bots") or []):
            return "bots"
        return "groups" if row["type"] in (api.GROUP, api.PUBLIC) else "direct"

    def _folded(self, key):
        prefs = self._sidebar.get("prefs") or {}
        if self._sidebar_ok:
            return prefs.get("fold-" + key) == "yes"
        return self.app.pref("fold_" + key) == "yes"          # without Meet web: kept on this computer

    def _in_sections(self, rows):
        """Rows and titles in one list (a title: {"header": …}); a folded section keeps its unread conversations and
        the open one in sight."""
        def asks(r):
            return r["token"] == self._current or (r["unread"] and not r["muted"]) or r["mention"]

        def head(key, label, inside, folded, sub=False, section_id=0, first=False):
            unread = sum(r["unread"] for r in inside if not r["muted"])
            return {"header": key, "token": "", "label": label, "folded": folded, "sub": sub, "sectionId": section_id,
                    "unread": unread, "at": any(r["mention"] for r in inside), "empty": not inside, "first": first,
                    # what a conversation's row reads (the delegate holds both, the row hidden): no undefined
                    "name": label, "favorite": False, "muted": False, "hasCall": False, "preview": "", "mention": False}

        by = {"groups": [], "direct": [], "bots": []}
        for r in rows:
            r["kind"] = self._kind(r)
            by[r["kind"]].append(r)
        own = self._sidebar.get("sections") or []
        placed = self._sidebar.get("rooms") or {}
        ids = [int(x["id"]) for x in own]
        out, first = [], True
        if by["groups"] or own:
            folded = self._folded("groups")
            out.append(head("groups", self._t["sec_groups"], by["groups"], folded, first=True))
            first = False
            loose = [r for r in by["groups"] if int(placed.get(r["token"]) or 0) not in ids]
            for sec in own:
                sid = int(sec["id"])
                order = self._sidebar.get("order") or {}
                inside = sorted([r for r in by["groups"] if int(placed.get(r["token"]) or 0) == sid],
                                key=lambda r: int(order.get(r["token"]) or 0))     # the person's own order (dragged)
                if folded:
                    out += [dict(r, sectionId=sid) for r in inside if asks(r)]
                    continue
                out.append(head("section", sec["name"], inside, bool(sec.get("collapsed")), True, sid))
                out += [dict(r, sectionId=sid) for r in inside if not sec.get("collapsed") or asks(r)]
            if own and loose and not folded:
                out.append(head("other", self._t["sec_other"], loose, False, True))
            out += [r for r in loose if not folded or asks(r)]
        for key in ("direct", "bots"):
            if by[key]:
                folded = self._folded(key)
                out.append(head(key, self._t["sec_" + key], by[key], folded, first=first))
                first = False
                out += [r for r in by[key] if not folded or asks(r)]
        return out

    @Slot()
    def loadSidebar(self):
        talk = self._talk
        if talk is None:
            return
        self._last_sidebar = time.time()

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if talk is not self._talk or status == 0:
                return                 # offline: the last one read stays
            if status == 200 and isinstance(data, dict):
                rooms = data.get("rooms")
                order = data.get("order")
                self._base = {"of": talk.user, "sections": list(data.get("sections") or []), "rooms": rooms if isinstance(rooms, dict) else {},
                              "order": order if isinstance(order, dict) else {},
                              "bots": list(data.get("bots") or []), "prefs": dict(data.get("prefs") or {})}
                self._sidebar_ok = True
            elif status in (403, 404):  # no Meet web for this account: groups and conversations apart, no own sections
                self._base = {"sections": [], "rooms": {}, "bots": [],
                              "prefs": {"sort": self.app.pref("sort") or "activity", "list-sections": self.app.pref("list_sections") or "yes"}}
                self._sidebar_ok = False
            else:
                return                 # the cloud is busy: the last one read stays
            self._replay_sidebar()
        # in the order of the changes: a list asked before one of them never comes back over it
        self._bg(lambda: talk.sidebar(), then, self._changes)

    def _replay_sidebar(self):
        """What the cloud has, with the changes still on their way."""
        self._sidebar = json.loads(json.dumps(self._base))
        for op in self._ops:
            op(self._sidebar)
        self.app.setPref("sidebar", json.dumps(self._base) if self._sidebar_ok else "")
        self.changed.emit()

    def _sidebar_change(self, apply, call, revert=None):
        """Changed here at once, then on the server; only this change is undone if it refuses."""
        talk = self._talk
        if talk is None:
            return
        if self._base is None:
            self._base = json.loads(json.dumps(self._sidebar))

        def op(sidebar):
            apply(sidebar)
        self._ops.append(op)
        apply(self._sidebar)
        self.changed.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if op in self._ops:
                self._ops.remove(op)
            if status in (200, 201):
                op(self._base)
            self._replay_sidebar()
            if status not in (200, 201):
                self.done.emit("sections", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: call(talk), then, self._changes)

    @Slot(str, int)
    def foldSection(self, key, section_id):
        """A title of the list clicked: folded or unfolded (kept on the server, the same on the web)."""
        if key in ("section",):
            def apply(sb):
                for x in sb["sections"]:
                    if int(x["id"]) == section_id:
                        x["collapsed"] = not x.get("collapsed")
            now = not next((x.get("collapsed") for x in self._sidebar["sections"] if int(x["id"]) == section_id), False)
            self._sidebar_change(apply, lambda t: t.update_section(section_id, collapsed=now))
            return
        if key not in ("groups", "direct", "bots"):
            return
        value = "no" if self._folded(key) else "yes"
        if not self._sidebar_ok:
            self.app.setPref("fold_" + key, value)
            self.changed.emit()
            return
        self._sidebar_change(lambda sb: sb["prefs"].__setitem__("fold-" + key, value),
                             lambda t: t.set_meet_pref("fold-" + key, value))

    @Slot(str)
    @Slot(str, str)
    def newSection(self, name, token=""):
        talk, name = self._talk, " ".join(name.split())[:40]
        if talk is None or not name or not self._sidebar_ok:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status in (200, 201) and isinstance(data, dict) and data.get("id"):
                self._base["sections"].append({"id": int(data["id"]), "name": data.get("name") or name, "collapsed": False})
                if self._folded("groups"):
                    self._base["prefs"]["fold-groups"] = "no"
                    self._bg(lambda: talk.set_meet_pref("fold-groups", "no"), pool=self._changes)
                self._replay_sidebar()
                if token:
                    self.placeRoom(token, int(data["id"]))
                return
            self.done.emit("sections", False, self._t["offline_action"] if status == 0 else self._t["section_limit"])
        self._bg(lambda: talk.create_section(name), then, self._changes)

    @Slot(int, str)
    def renameSection(self, section_id, name):
        name = " ".join(name.split())[:40]
        if not name:
            return

        def apply(sb):
            for x in sb["sections"]:
                if int(x["id"]) == section_id:
                    x["name"] = name
        self._sidebar_change(apply, lambda t: t.update_section(section_id, name=name))

    @Slot(int, int)
    def moveSection(self, section_id, delta):
        ids = [int(x["id"]) for x in self._sidebar["sections"]]
        if section_id not in ids:
            return
        i = ids.index(section_id)
        j = max(0, min(len(ids) - 1, i + delta))
        if i == j:
            return

        ids.insert(j, ids.pop(i))

        def apply(sb):
            sb["sections"].sort(key=lambda x: ids.index(int(x["id"])) if int(x["id"]) in ids else len(ids))
        self._sidebar_change(apply, lambda t: t.order_sections(ids))

    @Slot(int)
    def deleteSection(self, section_id):
        def apply(sb):
            sb["sections"] = [x for x in sb["sections"] if int(x["id"]) != section_id]
            sb["rooms"] = {k: v for k, v in sb["rooms"].items() if int(v or 0) != section_id}
        self._sidebar_change(apply, lambda t: t.delete_section(section_id))

    @Slot(str, int)
    def placeRoom(self, token, section_id):
        """« Ranger dans… »: a group into one of the person's sections (0: none)."""
        if not token or int(self._sidebar["rooms"].get(token) or 0) == section_id:
            return

        def apply(sb):
            if section_id:
                sb["rooms"][token] = section_id
            else:
                sb["rooms"].pop(token, None)
        self._sidebar_change(apply, lambda t: t.place_room(token, section_id))

    @Slot(str, int, str, bool)
    def putRoomAt(self, token, section_id, near, before):
        """A group dragged next to another one of a section: into it, at that place (the same as the web)."""
        placed = self._sidebar["rooms"]
        order = self._sidebar.setdefault("order", {})
        tokens = [r["token"] for r in sorted((r for r in self._rooms if int(placed.get(r["token"]) or 0) == section_id
                                              and r["token"] != token), key=lambda r: int(order.get(r["token"]) or 0))]
        i = tokens.index(near) if near in tokens else len(tokens)
        tokens.insert(i if before else i + 1, token)

        def apply(sb):
            sb["rooms"][token] = section_id
            sb.setdefault("order", {}).update({tk: k + 1 for k, tk in enumerate(tokens)})
        self._sidebar_change(apply, lambda t: t.order_rooms(section_id, tokens))

    @Slot(str, result=str)
    def roomKind(self, token):
        row = next((r for r in self._rooms if r["token"] == token), None)
        return self._kind(self._room_row(row)) if row else ""

    @Slot(str, result=int)
    def roomSection(self, token):
        return int(self._sidebar["rooms"].get(token) or 0)

    @Slot(str)
    def setSort(self, value):
        """« Par activité » or « Par nom », the same as the web when the account has it."""
        if value not in ("activity", "alphabetical"):
            return
        if not self._sidebar_ok:
            self._sidebar["prefs"]["sort"] = value
            self.app.setPref("sort", value)
            self.changed.emit()
            return
        self._sidebar_change(lambda sb: sb["prefs"].__setitem__("sort", value), lambda t: t.set_meet_pref("sort", value))

    @Slot(bool)
    def setSectioned(self, on):
        value = "yes" if on else "no"
        if not self._sidebar_ok:
            self._sidebar["prefs"]["list-sections"] = value
            self.app.setPref("list_sections", value)
            self.changed.emit()
            return
        self._sidebar_change(lambda sb: sb["prefs"].__setitem__("list-sections", value), lambda t: t.set_meet_pref("list-sections", value))

    @js_property(notify=changed)
    def allRooms(self):
        """Every conversation one can write in, the latest first, whatever the filter (« Transférer »)."""
        rows = [self._room_row(r) for r in self._rooms if r.get("type") != api.CHANGELOG and not r.get("isArchived")
                and not r.get("readOnly")]
        rows.sort(key=lambda row: -row["activity"])
        return rows

    @Slot(int, str)
    def forward(self, message_id, token):
        """A message to another conversation: its text as the others read it, its files shared there again."""
        row = self._find_row(message_id)
        talk = self._talk
        if row is None or talk is None or not token or not self._store:
            return
        files = [f for f in row["files"] if f.get("path")]
        names = {f["name"] for f in files}
        text = "" if files and row["plain"].strip() in names else row["plain"].strip()
        if text:
            self._store.queue(token, text)
            self._send_next(token)
        for f in files:
            self._bg(lambda f=f: talk.share_file(token, f["path"], meta={"referenceId": uuid.uuid4().hex}),
                     lambda result: None if isinstance(result, tuple) and result[0] in (200, 201)
                     else self.done.emit("forward", False, self._t["share_failed"]))
        name = next((r.get("displayName") for r in self._rooms if r.get("token") == token), "")
        self.done.emit("forward", True, self._t["forwarded"].replace("%1", name or ""))

    @js_property(notify=changed)
    def counts(self):
        unread = sum(1 for r in self._rooms if r.get("unreadMessages") and not r.get("isArchived"))
        mentions = sum(1 for r in self._rooms if (r.get("unreadMention") or r.get("unreadMentionDirect"))
                       and not r.get("isArchived"))
        archived = sum(1 for r in self._rooms if r.get("isArchived"))
        favorites = sum(1 for r in self._rooms if r.get("isFavorite") and not r.get("isArchived"))
        return {"unread": unread, "mentions": mentions, "archived": archived, "favorites": favorites,
                "all": len(self._rooms)}

    def _room_row(self, r):
        last = r.get("lastMessage") or {}
        preview = ""
        if isinstance(last, dict) and last:
            parts = richtext.render(last, self._talk.user if self._talk else "")
            # one line without its marks, as Meet web's list (M.preview): « **maquette** » reads « maquette »
            text = re.sub(r"```[\s\S]*?```", "…", parts["plain"])
            text = re.sub(r"[*_~`>#]+", "", text) if not parts["files"] else text
            text = re.sub(r"\s+", " ", text).strip()
            if parts["files"] and not text.strip("{} "):
                text = "📎 " + parts["files"][0]["name"]
            if last.get("systemMessage"):
                preview = text
            else:
                who = "" if r.get("type") == api.ONE_TO_ONE else (last.get("actorDisplayName") or "")
                if last.get("actorId") == (self._talk.user if self._talk else "") and last.get("actorType") == "users":
                    who = self._t["you"]
                preview = (who + " : " if who and self.app.lang == "fr" else (who + ": " if who else "")) + text
        status = r.get("status") or ""
        return {
            "token": r["token"], "name": r.get("displayName") or r.get("name") or "",
            "type": int(r.get("type") or 0), "unread": int(r.get("unreadMessages") or 0),
            "mention": bool(r.get("unreadMention") or r.get("unreadMentionDirect")),
            "favorite": bool(r.get("isFavorite")), "archived": bool(r.get("isArchived")),
            "activity": int(r.get("lastActivity") or 0), "preview": preview.replace("\n", " ")[:160],
            "hasCall": bool(r.get("hasCall")), "status": status if r.get("type") == api.ONE_TO_ONE else "",
            "statusMessage": r.get("statusMessage") or "", "statusIcon": r.get("statusIcon") or "",
            "avatar": f"image://meet/room/{r['token']}/{r.get('avatarVersion', '')}",
            "readOnly": bool(r.get("readOnly")), "notify": int(r.get("notificationLevel") or 0),
            "description": r.get("description") or "", "lobby": int(r.get("lobbyState") or 0),
            "public": int(r.get("type") or 0) == api.PUBLIC, "event": r.get("objectType") == "event",
            "muted": int(r.get("notificationLevel") or 0) == api.NOTIFY_NEVER,
            "breakout": r.get("objectType") == "room",
            # what the menu of the list offers, without opening the conversation
            "canCall": (bool(r.get("canStartCall", True)) or bool(r.get("hasCall"))) and r.get("type") not in (api.NOTE_TO_SELF, api.CHANGELOG),
            "canLeave": bool(r.get("canLeaveConversation", True)),
            "canDelete": bool(r.get("canDeleteConversation")),
            "link": f"{self._talk.server}/call/{r['token']}" if self._talk else "",
        }

    @Property(str, notify=roomChanged)
    def current(self):
        return self._current

    @js_property(notify=roomChanged)
    def room(self):
        r = self._room
        if not r:
            return {}
        row = self._room_row(r)
        ptype = int(r.get("participantType") or 0)
        perms = int(r.get("permissions") or 0)
        row.update({
            "moderator": ptype in (api.OWNER, api.MODERATOR, api.GUEST_MODERATOR),
            "owner": ptype == api.OWNER,
            "canPost": not r.get("readOnly") and bool(perms & 128 or perms == 0),
            "hasPassword": bool(r.get("hasPassword")),
            "participants": len(self._participants),
            "callStart": int(r.get("callStartTime") or 0),
            "partner": r.get("name") if int(r.get("type") or 0) == api.ONE_TO_ONE else "",
            "expiration": int(r.get("messageExpiration") or 0),
            "draft": self._store.draft(r["token"])[0] if self._store else "",
            "draftReply": self._store.draft(r["token"])[1] if self._store else 0,
            "pinnedId": int(r.get("lastPinnedId") or 0) if int(r.get("lastPinnedId") or 0) != int(r.get("hiddenPinnedId") or 0) else 0,
            "hasScheduled": bool(r.get("hasScheduledMessages")),
            "lobbyTimer": int(r.get("lobbyTimer") or 0),
            "breakoutMode": int(r.get("breakoutRoomMode") or 0),
            "breakoutStatus": int(r.get("breakoutRoomStatus") or 0),
            "parentToken": str(r.get("objectId") or "") if r.get("objectType") == "room" else "",
            "threads": bool(self._talk and self._talk.has("threads")),
            # « Répondre en privé » (as Talk's MessageButtonsBar: a group or public one, not classified)
            "privateReply": bool(self._talk and self._talk.has("private-reply")) and int(r.get("type") or 0) in (api.GROUP, api.PUBLIC)
                            and not r.get("isClassified"),
            "canBan": bool(self._talk and self._talk.has("ban-v1")),
            # the recording of the call (Talk: 0 none, 1 video, 2 audio, 3/4 starting, 5 failed) and the consent it asks
            "callRecording": int(r.get("callRecording") or 0),
            "recordingConsent": int(r.get("recordingConsent") or 0),
            "canRecord": bool(self._talk and self._talk.has("recording-v1") and self._talk.config("call", "recording", False)
                              and ptype in (api.OWNER, api.MODERATOR) and int(r.get("type") or 0) not in (api.CHANGELOG, api.NOTE_TO_SELF)),
            # consent asked before joining: always (cloud at 1), or when the conversation asks it (cloud at 2)
            "needsConsent": bool(self._talk and self._talk.has("recording-consent")
                                 and (int(self._talk.config("call", "recording-consent", 0) or 0) == 1
                                      or (int(self._talk.config("call", "recording-consent", 0) or 0) == 2
                                          and int(r.get("recordingConsent") or 0) > 0))),
            # the settings of Talk web (ConversationSettings.qml), each one only when the cloud has it
            "notifyCalls": int(r.get("notificationCalls") or 0) == 1,
            "important": bool(r.get("isImportant")), "sensitive": bool(r.get("isSensitive")),
            "listable": int(r.get("listable") or 0),
            "mentionModerators": int(r.get("mentionPermissions") or 0) == 1,
            "defaultPermissions": int(r.get("defaultPermissions") or 0),
            "preserved": bool(int(r.get("attributes") or 0) & 2),
            "objectType": r.get("objectType") or "",
            "customAvatar": bool(r.get("isCustomAvatar")),
            "tagIds": [str(t) for t in r.get("tagIds") or []],
            "emailGuests": sum(1 for p in self._participants if p.get("actorType") == "emails"),
            "can": {k: bool(self._talk and self._talk.has(f)) for k, f in (
                ("important", "important-conversations"), ("sensitive", "sensitive-conversations"),
                ("tags", "conversation-tags"), ("listable", "listable-rooms"), ("mentions", "mention-permissions"),
                ("bots", "bots-v1"), ("preserve", "preserve-conversation"), ("owner", "promote-demote-owner"),
                ("csv", "email-csv-import"), ("clear", "clear-history"), ("permissions", "conversation-permissions"),
                ("avatar", "avatar"), ("calls", "notification-calls"))},
        })
        return row

    @js_property(notify=roomChanged)
    def participants(self):
        out = []
        for p in self._participants:
            in_call = int(p.get("inCall") or 0)
            ptype = int(p.get("participantType") or 0)
            actor_type = p.get("actorType") or ""
            out.append({
                "attendee": int(p.get("attendeeId") or 0), "actorType": actor_type, "actorId": p.get("actorId") or "",
                "name": p.get("displayName") or p.get("actorId") or "", "inCall": in_call,
                "moderator": ptype in (api.OWNER, api.MODERATOR, api.GUEST_MODERATOR), "owner": ptype == api.OWNER,
                "guest": ptype in (api.GUEST, api.GUEST_MODERATOR), "status": p.get("status") or "",
                "statusMessage": p.get("statusMessage") or "", "timezone": p.get("timezone") or "",
                "self": actor_type == "users" and self._talk is not None and p.get("actorId") == self._talk.user,
                "avatar": f"image://meet/user/{urllib.parse.quote(p.get('actorId') or '')}" if actor_type == "users" else "",
                "group": actor_type in ("groups", "circles"),
                "email": actor_type == "emails", "address": p.get("invitedActorId") or "",
                # what this person may do here: their own (custom, bit 1) or the conversation's
                "permissions": int(p.get("permissions") or 0),
                "custom": bool(int(p.get("attendeePermissions") or 0) & 1),
            })
        out.sort(key=lambda p: (not p["self"], not p["inCall"], not p["moderator"], p["name"].lower()))
        # the Ornis bots of the conversation, after the people (Talk lists them nowhere)
        for b in self._bots:
            out.append({
                "attendee": 0, "actorType": "bots", "actorId": b["actorId"], "name": b["name"], "inCall": 0,
                "moderator": False, "owner": False, "guest": False, "status": "online" if b["online"] else "offline",
                "statusMessage": "", "timezone": "", "self": False, "avatar": "", "group": False, "email": False, "address": "",
                "permissions": 0, "custom": False,
                "bot": True, "face": b["face"], "mayWake": b["mayWake"],
            })
        return out

    @Slot(str, result="QVariant")
    def botFace(self, actor_id):
        """The face of one of the conversation's bots (its messages: « bots » / « bot-… »), or null."""
        return next((b["face"] for b in self._bots if b["actorId"] and b["actorId"] == actor_id), None)

    # ---- webhooks (MeetWebhooks): a secret address that writes here under its name ---------------------------------
    def _set_hooks(self, hooks):
        if hooks is not None:
            self._hooks = hooks
            self.hooksChanged.emit()

    @js_property(notify=hooksChanged)
    def webhooks(self):
        """{canManage, items}: the moderators of a group see the addresses; everyone sees names and pictures."""
        return self._hooks

    @Slot(str, result="QVariant")
    def webhookOf(self, actor_id):
        """The webhook that wrote a message (« bots » / « bot-… »): {name, avatar}, or null."""
        return next(({"name": h["name"], "avatar": h["avatar"]} for h in self._hooks["items"]
                     if h["actorId"] and h["actorId"] == actor_id), None)

    def _hook_edit(self, hook_id, change):
        self._hooks = dict(self._hooks, items=[change(dict(h)) if h["id"] == hook_id else h for h in self._hooks["items"]])
        self.hooksChanged.emit()

    def _hook_call(self, call, before, then_ok=None, failed="hook_failed"):
        """A change of a webhook: shown at once, put back with a word if the cloud says no."""
        token, talk = self._current, self._talk
        if not token or talk is None:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if token != self._current:
                return
            if status in (200, 201):
                if then_ok and isinstance(data, dict):
                    then_ok(data)
                return
            self._hooks = before if before is not None else self._hooks
            self.hooksChanged.emit()
            error = data.get("error") if isinstance(data, dict) else ""
            self.done.emit("hook", False, self._t["offline_action"] if status == 0 else
                           self._t["hook_limit"] if error == "limit" else self._t["hook_image"] if error == "image" else
                           self._t[failed])
        self._bg(lambda: call(talk, token), then)

    def _hook_saved(self, data, temp_id=None):
        row = _hook_row(data)
        if row is None:
            return
        key = temp_id if temp_id is not None else row["id"]
        items = [row if h["id"] == key else h for h in self._hooks["items"]]
        if not any(h["id"] == row["id"] for h in items):
            items.append(row)
        self._hooks = dict(self._hooks, items=items)
        self.hooksChanged.emit()

    @Slot(str)
    def createWebhook(self, name):
        name = " ".join(name.split())[:60]
        if not name:
            return
        before = self._hooks
        temp = -int(time.time() * 1000) % 1000000000 - 1
        self._hooks = dict(self._hooks, items=self._hooks["items"] + [
            {"id": temp, "name": name, "actorId": "", "avatar": "", "url": "", "createdByName": self.app.profile.get("name", ""),
             "createdAt": int(time.time()), "usedAt": 0, "uses": 0, "pending": True}])
        self.hooksChanged.emit()
        self._hook_call(lambda t, k: t.create_webhook(k, name), before, lambda d: self._hook_saved(d, temp))

    @Slot(int, str)
    def renameWebhook(self, hook_id, name):
        name = " ".join(name.split())[:60]
        if not name or hook_id <= 0:
            return
        before = self._hooks
        self._hook_edit(hook_id, lambda h: dict(h, name=name))
        self._hook_call(lambda t, k: t.rename_webhook(k, hook_id, name), before, self._hook_saved)

    @Slot(int)
    def regenerateWebhook(self, hook_id):
        if hook_id <= 0:
            return
        before = self._hooks
        self._hook_edit(hook_id, lambda h: dict(h, url=""))
        self._hook_call(lambda t, k: t.regenerate_webhook(k, hook_id), before,
                        lambda d: (self._hook_saved(d), self.done.emit("hook", True, self._t["hook_regenerated"])))

    @Slot(int)
    def deleteWebhook(self, hook_id):
        if hook_id <= 0:
            return
        before = self._hooks
        self._hooks = dict(self._hooks, items=[h for h in self._hooks["items"] if h["id"] != hook_id])
        self.hooksChanged.emit()
        self._hook_call(lambda t, k: t.delete_webhook(k, hook_id), before)

    @Slot(int, str)
    def setWebhookAvatar(self, hook_id, url):
        """Any picture Qt reads: its centre in a square of 256 px, in PNG (the cloud takes 1 MB at most)."""
        local = QUrl(url).toLocalFile() if url.startswith("file:") else url
        talk, token = self._talk, self._current
        if not local or talk is None or not token or hook_id <= 0:
            return
        before = self._hooks

        def call(t, k):
            from PySide6.QtGui import QImage  # noqa: PLC0415
            image = QImage(local)
            if image.isNull():
                return (400, {"error": "image"})
            side = min(image.width(), image.height())
            image = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
            if side > 256:
                image = image.scaled(256, 256, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            out = system.DATA / f"meet-hook-{uuid.uuid4().hex[:8]}.png"
            image.save(str(out), "PNG")
            try:
                return t.set_webhook_avatar(k, hook_id, str(out))
            finally:
                out.unlink(missing_ok=True)
        self._hook_call(call, before, self._hook_saved)

    @Slot(int)
    def removeWebhookAvatar(self, hook_id):
        if hook_id <= 0:
            return
        before = self._hooks
        self._hook_edit(hook_id, lambda h: dict(h, avatar=""))
        self._hook_call(lambda t, k: t.remove_webhook_avatar(k, hook_id), before, self._hook_saved)

    @Property(str, notify=peopleChanged)
    def peopleFor(self):
        """The words the people shown were searched with (Enter waits for those of what is typed)."""
        return self._people_for

    @js_property(notify=peopleChanged)
    def people(self):
        return self._people

    @Property(int, notify=roomChanged)
    def missed(self):
        """Messages that were not read when the conversation opened."""
        return self._missed["count"]

    @Slot(result="QVariantList")
    def summaryLines(self):
        """The messages to sum up: those not read when it opened, else the last 60. « Name (HH:MM): text »."""
        rows = [r for r in self.model.rows if r["id"] and not r["system"] and not r["deleted"]]
        if self._missed["count"] and self._missed["from"]:
            unread = [r for r in rows if r["id"] > self._missed["from"]]
            rows = unread or rows[-60:]
        else:
            rows = rows[-60:]
        return [f'{r["name"] or self._t["guest"]} ({self.app.clock(r["time"])}): '
                + (r["plain"] or ", ".join(f["name"] for f in r["files"])) for r in rows]

    @Slot(int, result="QVariantList")
    def recentLines(self, count):
        """The last messages for Ornis (minutes, tasks, replies, a question): « Name (HH:MM): text »."""
        rows = [r for r in self.model.rows if r["id"] and not r["system"] and not r["deleted"]][-count:]
        return [f'{r["name"] or self._t["guest"]} ({self.app.day(r["time"])} {self.app.clock(r["time"])}): '
                + (r["plain"] or ", ".join(f["name"] for f in r["files"])) for r in rows]

    # ---- the list of conversations -----------------------------------------------------------------------
    @Slot()
    def refresh(self):
        talk = self._talk
        if talk is None:
            return
        self._last_refresh = time.time()

        def work():
            talk.features()
            asked = time.monotonic()
            return talk.rooms(), asked

        def then(result):
            if isinstance(result, Exception):
                return
            (status, rooms), asked = result
            if status == 200 and isinstance(rooms, list):
                rooms = [r for r in rooms if isinstance(r, dict) and r.get("token")]
                if not rooms and self._rooms and not self._emptied:
                    self._emptied = True         # every conversation gone at once (their messages, what waits to be
                    return                       # sent): believed the second time only
                self._emptied = False
                back = self._state != "ready"
                self._got_rooms(rooms, asked)
                self._set_state("ready")
                if back:
                    self._flush_outbox()         # online again: what waited leaves now
                if time.time() - self._last_home > 300:
                    self.loadHome()
                if time.time() - self._last_tags > 300 and talk.has("conversation-tags"):
                    self.loadTags()
            elif status == 0:
                self._set_state("offline")
            elif status == 401:
                self._set_state("signed_out")
        self._bg(work, then)

    def _got_rooms(self, rooms, asked=None):
        before = {r["token"]: r for r in self._rooms}
        rooms.sort(key=lambda r: -int(r.get("lastActivity") or 0))
        given = rooms
        # one being left stays in the copy until the cloud says so (its messages would be lost if it refuses)
        rooms = self._overlay(rooms, time.monotonic() if asked is None else asked)
        if rooms == self._rooms:
            return                      # the read every 15 s, most often: nothing changed, nothing to redraw
        self._rooms = rooms
        if self._store:
            self._store.put_rooms(given)
        for r in rooms:
            old = before.get(r["token"])
            if old is None and before and int(r.get("type") or 0) not in (api.CHANGELOG, api.NOTE_TO_SELF):
                old = {}                # someone writes or calls for the first time: told as the others are
            self._ring_check(r, old)
            last = r.get("lastMessage") or {}
            # something new elsewhere: told to the agent (notifications), once per message
            if old is not None and isinstance(last, dict) and last.get("id") and r.get("unreadMessages") and \
                    (r["token"] != self._current or not self._active) and \
                    int(last.get("id")) > int(self._notified.get(r["token"], (old.get("lastMessage") or {}).get("id") or 0)):
                self._notified[r["token"]] = int(last["id"])
                if last.get("actorId") != self._talk.user and not last.get("systemMessage"):
                    self._tell(r, last)
            self._missed_check(r, old)
        # a conversation new to the list (a bot set up, a group joined): is it a bot's? asked again
        if (before and any(r["token"] not in before for r in rooms)) or time.time() - self._last_sidebar > 300:
            self.loadSidebar()
        self._prefetch(rooms)
        if self._current:
            room = next((r for r in rooms if r["token"] == self._current), None)
            if room is None:
                self._close_room()
            else:
                self._room = room
                self._update_read()
                self.roomChanged.emit()
                if self._active and (room.get("unreadMessages") or room.get("unreadMention")):
                    self._mark_read(self._current)        # looked at: read here and on every device
        self.changed.emit()
        self._publish_badge()

    def _fetch_new(self, talk, token, mark=True):
        """(on a worker) What came since the copy here: (messages, reset), None if the cloud did not answer.
        Talk gives at most 200 after an id: more than that, the copy is too old, the newest 100 replace it
        (reset), never a hole in the middle."""
        last = self._store.last_id(token) if self._store else 0
        if last:
            status, messages = talk.messages(token, last, future=True, timeout=0, limit=200, mark_notifications=mark)
            if status == 304:
                return [], False
            if status != 200:
                return None
            if len(messages) < 200:
                self._fetch_cards(talk, token, messages)
                return messages, False
        status, messages = talk.messages(token, 0, future=False, limit=100)
        if status != 200:
            return None
        self._fetch_cards(talk, token, messages)
        return messages, bool(last)

    def _fetch_cards(self, talk, token, messages):
        try:
            self._fetch_extras(talk, token, messages)
        except Exception:  # noqa: BLE001 (never in the way of the messages, nor of the long poll: the rows ask again)
            pass

    def _fetch_extras(self, talk, token, messages):
        """(on a worker) The cards of the webhooks' messages among these, asked of the cloud with the messages and
        kept here beside them: a row is made with its card, at its height. Asked after (meet.card), a card came once
        the row was there and made it hundreds of pixels taller: the list jumped, and rows that change height
        after they are made are how Meet's list froze Plume (19/12)."""
        if not self._store or talk is None or talk is not self._talk:
            return
        self._fetch_previews(talk, messages)
        ids = [int(m["id"]) for m in messages if isinstance(m, dict) and m.get("actorType") == "bots" and int(m.get("id") or 0) > 0]
        if not ids:
            return
        have = self._store.cards(token, ids)
        ids = [i for i in ids if i not in have and not self._cards.get(i)]
        for start in range(0, len(ids), 200):
            chunk = ids[start:start + 200]
            try:
                status, data = talk.message_cards(token, chunk)
            except Exception:  # noqa: BLE001 (the network: meet.card asks again)
                return
            if status != 200 or not isinstance(data, dict):
                return                                  # offline, or an older cloud (404): meet.card says
            found = data.get("cards") if isinstance(data.get("cards"), dict) else {}
            self._store.put_cards(token, {i: found.get(str(i)) if isinstance(found.get(str(i)), dict) else {} for i in chunk})

    def _fetch_previews(self, talk, messages):
        """(on a worker, with _fetch_cards) The previews of these messages' links, asked of the cloud twenty at a time
        and kept here: the row is made with its preview, at its height (it came after, the list jumped). The cloud
        reads the pages: 1.2 s at most, the messages never wait longer; the rest is finished behind."""
        urls = []
        for m in messages:
            if not isinstance(m, dict) or m.get("systemMessage"):
                continue
            parts = richtext.render(m, talk.user)
            url = "" if parts["files"] else first_link(parts["plain"], talk.server)
            if url.startswith(("http://", "https://")) and url not in urls and url not in self._previews:
                urls.append(url)
        urls = [u for u in urls if self._store.preview(u) is None]
        if not urls:
            return

        def resolve(chunk, timeout):
            began = time.monotonic()
            status, data = talk._req("POST", "/ocs/v2.php/references/resolve",
                                     body={"references": chunk, "limit": len(chunk)}, timeout=timeout)
            freezetrail.note("meet.previews", f"{len(chunk)} links, {status} in {time.monotonic() - began:.1f} s (at most {timeout:.1f} s)")
            if status != 200 or not isinstance(data, dict):
                return status, {}
            refs = data.get("references") if isinstance(data.get("references"), dict) else {}
            found = {u: _preview_view(u, refs.get(u), talk.server) for u in chunk}
            self._store.put_previews(found)
            return status, found

        # by 20, the newest first (the end of the list is what is seen), 1.2 s in all: a conversation never opened here
        # shows its loading shape meanwhile, it must not wait longer (openprobe)
        chunks = [urls[max(0, end - 20):end] for end in range(len(urls), 0, -20)]
        deadline = time.monotonic() + 1.2
        rest = []
        for n, chunk in enumerate(chunks):
            left = deadline - time.monotonic()
            status = 0
            if left > 0.3:
                try:
                    status, _found = resolve(chunk, left)
                except Exception:  # noqa: BLE001 (never in the way of the messages: the row asks again)
                    return
            if status == 0:                 # the cloud still reading the pages, or offline
                rest = chunks[n:]
                break
        if not rest:
            return

        # finished behind, kept here, and drawn by the rows already there (a row not made yet is made with it)
        def behind():
            found = {}
            for chunk in rest:
                status, got = resolve(chunk, 20)
                if status == 0:
                    break
                found.update(got)
            return found

        def then(found):
            for u, view in found.items() if isinstance(found, dict) else ():
                if view and not self._previews.get(u):
                    self._previews[u] = view
                    self.previewReady.emit(u)
        self._bg(behind, then)

    def _take_cards(self, token, messages):
        """The cards kept here for these messages, ready before their rows are made (_fetch_cards)."""
        if not self._store or self._talk is None:
            return
        ids = [int(m["id"]) for m in messages if isinstance(m, dict) and m.get("actorType") == "bots"
               and int(m.get("id") or 0) > 0 and self._cards.get(int(m["id"])) is None]
        if not ids:
            return
        me = self._talk.user
        for mid, raw in self._store.cards(token, ids).items():
            self._cards[mid] = _card_view(raw, mid, me) if raw else {}

    def _prefetch(self, rooms):
        """New messages of conversations not open, read ahead into the copy here (a few at a time, the newest
        first): opened from its notification or the list, a conversation shows them at once."""
        talk = self._talk
        if not self._store or talk is None:
            return
        asked = 0
        for r in rooms:
            token = r["token"]
            last = r.get("lastMessage")
            if token == self._current or token in self._prefetching or not isinstance(last, dict):
                continue
            newest = int(last.get("id") or 0)
            have = max(self._store.last_id(token), self._seen.get(token, 0))
            if not newest or newest <= have or not (have or r.get("unreadMessages")):
                continue
            if r.get("isArchived") or asked >= 6:
                continue
            asked += 1
            self._prefetching.add(token)

            def then(result, token=token):
                self._prefetching.discard(token)
                if isinstance(result, Exception) or result is None or talk is not self._talk or token == self._current:
                    return                  # opened meanwhile: its own catch-up has them
                messages, reset = result
                if reset:
                    self._store.replace_messages(token, [])
                self._counted.update(int(m["id"]) for m in messages if in_thread(m))
                self._merge(token, messages)
            self._bg(lambda token=token: self._fetch_new(talk, token, mark=False), then)

    def _update_read(self):
        """Our messages the others have read since they were shown: « Lu » on them now."""
        last_common = int(self._room.get("lastCommonReadMessage") or 0) if self._room else 0
        for i, row in enumerate(self.model.rows):
            if row["self"] and row["id"] and not row["read"] and row["id"] <= last_common:
                row = dict(row)
                row["read"] = True
                self.model.replace(i, row)

    def _dnd(self):
        """« Ne pas déranger »: only the important conversations ring and notify (as in Talk)."""
        return self._my_status.get("status") == "dnd"

    @Property(bool, notify=myStatusChanged)
    def dnd(self):
        return self._dnd()

    def _missed_check(self, r, old):
        """Talk writes « call_missed » in a one-to-one conversation when a call to us ended unanswered."""
        token = r["token"]
        last = r.get("lastMessage") or {}
        if not isinstance(last, dict) or last.get("systemMessage") != "call_missed":
            return
        mid = int(last.get("id") or 0)
        if old is None:                   # the first read: what was before is history
            self._missed_told[token] = mid
            return
        if mid <= self._missed_told.get(token, 0):
            return
        self._missed_told[token] = mid
        if self._talk is None or (last.get("actorType") == "users" and last.get("actorId") == self._talk.user):
            return                        # our own call that the other missed
        if int(r.get("notificationLevel") or 0) == api.NOTIFY_NEVER or (self._dnd() and not r.get("isImportant")):
            return
        self.missedCall.emit({"token": token, "name": r.get("displayName") or "",
                              "avatar": f"image://meet/room/{token}/{r.get('avatarVersion', '')}",
                              "open": token == self._current and self._active})

    @Slot(str)
    def declineRing(self, token):
        """« Refuser »: the card, the notification and the ring go (the call goes on for the others)."""
        self.ringStopped.emit(token)

    def _ring_check(self, r, old):
        """A call that starts in a conversation that rings (one-to-one, or calls notified), not ours, recent."""
        token = r["token"]
        was = bool(old and old.get("hasCall"))
        now = bool(r.get("hasCall"))
        if was and not now:
            self.ringStopped.emit(token)
            return
        if not now or was or old is None or self.in_call == token:
            return
        if int(r.get("notificationLevel") or 0) == api.NOTIFY_NEVER or r.get("isArchived"):
            return
        if self._dnd() and not r.get("isImportant"):
            return
        if r.get("type") != api.ONE_TO_ONE and not int(r.get("notificationCalls", 1) or 0):
            return
        if int(r.get("participantFlags") or 0) & api.IN_CALL:     # already in it (another device: no ring here)
            return
        start = int(r.get("callStartTime") or 0)
        if start and (self._talk.now() if self._talk else time.time()) - start > 90:
            return
        last = r.get("lastMessage") or {}
        if isinstance(last, dict) and last.get("systemMessage") == "call_started" and \
                last.get("actorId") == (self._talk.user if self._talk else "") and last.get("actorType") == "users":
            return
        self.ringing.emit({"token": token, "name": r.get("displayName") or "",
                           "video": bool(int(r.get("callFlag") or 0) & api.WITH_VIDEO),
                           "avatar": f"image://meet/room/{token}/{r.get('avatarVersion', '')}",
                           "oneToOne": r.get("type") == api.ONE_TO_ONE, "elsewhere": bool(self.in_call)})

    def _publish_badge(self):
        count = 0
        for r in self._rooms:
            if r.get("isArchived") or int(r.get("notificationLevel") or 0) == api.NOTIFY_NEVER:
                continue
            if r.get("type") == api.ONE_TO_ONE and r.get("unreadMessages"):
                count += 1
            elif r.get("unreadMention") or r.get("unreadMentionDirect"):
                count += 1
        self.badge.emit(count)

    # ---- one conversation --------------------------------------------------------------------------------
    @Slot(str, int)
    def openAt(self, token, message_id):
        """A link to one message: the conversation opens on it (not on the newest, nor on the unread)."""
        if token == self._current:
            if message_id:
                self.jumpTo(message_id)
            return
        self._jump_after = int(message_id or 0)
        self.open(token)

    @Slot(str)
    def open(self, token):
        if not token or self._talk is None:
            return
        if token == self._current:
            self.roomChanged.emit()
            return
        self._gen += 1
        gen = self._gen
        self._current = token
        if self._here:
            self.presence.follow(token)
        self._room = next((r for r in self._rooms if r["token"] == token), None) or (self._store.room(token) or {"token": token})
        self._missed = {"from": int(self._room.get("lastReadMessage") or 0), "count": int(self._room.get("unreadMessages") or 0)}
        self._first_unread = 0
        self._unread_pending = self._missed["count"] > 0 and self._missed["from"] > 0 and not self._jump_after
        self._set_detached(False)
        self._participants = []
        self._bots = []
        self._hooks = {"canManage": False, "items": []}
        self.hooksChanged.emit()
        self._settings = {"bots": [], "loaded": False}
        self._shared = {"loaded": False, "kinds": []}
        self._files = {"token": "", "loaded": False, "items": [], "more": {}}
        self.filesChanged.emit()
        self.settingsChanged.emit()
        self.sharedChanged.emit()
        self._loading_older = False
        self._older_done.discard(token)               # the list starts again from the copy here: older ones to ask again
        self._shared_loading = ""
        self._extras = {"pinned": {}, "scheduled": [], "bans": [], "breakout": [], "threads": [], "recordings": []}
        self.extrasChanged.emit()
        self._away_line = False
        cached = self._store.messages(token) if self._store else []
        self._take_cards(token, cached)
        self.model.reset(self._rows(cached, pending=self._waiting(token)))
        self._set_opening(not self.model.rows)
        self.firstUnreadChanged.emit()
        self.roomChanged.emit()
        self._private_ready()
        self._find_first_unread(False)
        talk = self._talk
        # the messages first, on the poll's own thread (never behind the pool): what came since the copy, then
        # the long poll; the conversation's details beside them, they never hold the messages back
        self._poll(token, gen, catch_up=True)

        def work():
            asked = time.monotonic()
            status, room = talk.room(token)
            status_p, participants = talk.participants(token)
            return status, room, status_p, participants, _bots_of(talk, token), _hooks_of(talk, token), asked

        def then(result):
            if isinstance(result, Exception) or gen != self._gen:
                return
            status, room, status_p, participants, bots, hooks, asked = result
            if bots is not None:
                self._bots = bots
            self._set_hooks(hooks)
            if status == 404:
                self.done.emit("open", False, self._t["room_gone"])
                self._close_room()
                return
            before = (_steady(self._room), self._participants)
            if status == 200 and isinstance(room, dict):
                if self._caught == gen and self._active:     # already read here: the badge does not come back
                    room.update({"unreadMessages": 0, "unreadMention": False, "unreadMentionDirect": False})
                self._overlay([room], asked)
                self._room = room
                if self._store:
                    self._store.put_room(room)
            if status_p == 200 and isinstance(participants, list):
                self._participants = participants
            # every binding of the conversation is read again on roomChanged: only when something differs (the list's
            # copy is mostly the same, its counts aside)
            if (_steady(self._room), self._participants) != before:
                self.roomChanged.emit()
            self._load_extras(token)
        self._bg(work, then)

    def _caught_up(self, token, gen, result):
        """The catch-up of the conversation just opened is in (result None: the cloud did not answer)."""
        if gen != self._gen or token != self._current:
            return
        self._caught = gen
        self._set_opening(False)
        if result is not None:
            messages, reset = result
            # answers that came with their thread's first message: already in its count
            self._counted.update(int(m["id"]) for m in messages if in_thread(m))
            if reset and self._store:
                self._store.replace_messages(token, [])
                self._merge(token, messages)
                self.model.reset(self._rows(self._store.messages(token), pending=self._waiting(token)))
                self._set_detached(False)
            else:
                self._merge(token, messages)
        if self._jump_after:
            jump, self._jump_after = self._jump_after, 0
            self._unread_pending = False
            self.jumpTo(jump)
        else:
            self._find_first_unread(result is not None)
        if self._active:              # opened behind (a link, the agent): not read until seen
            self._mark_read(token)

    @Slot()
    def close(self):
        self._close_room()

    def _find_first_unread(self, final):
        """The first message of the others after the last one read when the conversation opened: the line
        « Nouveaux messages » goes above it and the view starts there. The cache may not have it yet (final:
        the cloud's messages are in)."""
        if not self._unread_pending:
            return
        last_read = self._missed["from"]
        for row in self.model.rows:
            if row["id"] and row["id"] > last_read and not row["self"] and not row["system"]:
                self._first_unread = row["id"]
                self._unread_pending = False
                self.firstUnreadChanged.emit()
                self.unreadAt.emit(row["id"])
                return
        if final:
            self._unread_pending = False

    @Property(int, notify=firstUnreadChanged)
    def firstUnread(self):
        return self._first_unread

    @Property(bool, notify=detachedChanged)
    def detached(self):
        """The list shows messages far up (a search, a quote): « Aller aux derniers messages » loads them."""
        return self._detached

    @Property(bool, notify=openingChanged)
    def opening(self):
        """The open conversation has nothing here yet and its messages are on their way: its loading shape, never
        « Pas encore de message » (which says there are none)."""
        return self._opening

    def _set_opening(self, on):
        if on != self._opening:
            self._opening = on
            self.openingChanged.emit()

    def _set_detached(self, on):
        if on != self._detached:
            self._detached = on
            self.detachedChanged.emit()

    @Slot()
    def toLatest(self):
        """Back to the newest messages after a jump far up: the list from the store (the newest are there)."""
        if not self._detached or not self._current:
            self.latestShown.emit()
            return
        token = self._current
        self._set_detached(False)
        cached = self._store.messages(token) if self._store else []
        self._take_cards(token, cached)
        self.model.reset(self._rows(cached, pending=self._waiting(token)))
        self._older_done.discard(token)
        self.latestShown.emit()

    @Slot(int)
    def loadReactors(self, message_id):
        """Who reacted to a message (the tooltip of its reactions): asked once, then kept until it changes."""
        token, talk = self._current, self._talk
        if talk is None or not token or not message_id:
            return
        key = (token, int(message_id))
        if key in self._reactors:
            self.reactorsRead.emit(int(message_id), self._reactors[key])
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status != 200 or not isinstance(data, dict):
                return
            me = talk.user
            names = {}
            for emoji, actors in data.items():
                if isinstance(actors, list):
                    names[emoji] = [self._t["you"] if a.get("actorType") == "users" and a.get("actorId") == me
                                    else (a.get("actorDisplayName") or self._t["guest"]) for a in actors if isinstance(a, dict)]
            self._reactors[key] = names
            if token == self._current:
                self.reactorsRead.emit(int(message_id), names)
        self._bg(lambda: talk.reactions(token, message_id), then)

    def _close_room(self):
        self._gen += 1
        self._set_opening(False)
        self._jump_after = 0
        self.presence.follow("")
        self._extras = {"pinned": {}, "scheduled": [], "bans": [], "breakout": [], "threads": [], "recordings": []}
        self.extrasChanged.emit()
        self._current = ""
        self._room = {}
        self._participants = []
        self._bots = []
        self._hooks = {"canManage": False, "items": []}
        self.hooksChanged.emit()
        self.model.reset([])
        self.roomChanged.emit()

    def _poll(self, token, gen, catch_up=False):
        """The long poll of the open conversation, on its own thread (it waits up to 30 s). catch_up: first what
        came since the copy here (just opened), at once."""
        talk, store = self._talk, self._store

        def here():
            return gen == self._gen and talk is self._talk

        def nap(seconds):
            until = time.monotonic() + seconds
            while here() and time.monotonic() < until:
                time.sleep(0.25)

        def newest_known():
            try:
                return max(store.last_id(token) if store else 0, self._seen.get(token, 0))
            except sqlite3.Error:
                return self._seen.get(token, 0)

        def loop():
            last = newest_known()
            if catch_up:
                try:
                    result = self._fetch_new(talk, token)
                except Exception:  # noqa: BLE001 (the network)
                    result = None
                if not here():
                    return
                self._ran.emit(lambda: self._caught_up(token, gen, result))
                if result is not None and result[0]:
                    newest = max(int(m.get("id") or 0) for m in result[0])
                    last = newest if result[1] else max(last, newest)
            told = False
            while here():
                began = time.monotonic()
                try:
                    status, messages = talk.messages(token, last, future=True, timeout=30)
                    messages = [m for m in messages if isinstance(m, dict) and int(m.get("id") or 0) > 0]
                except Exception:  # noqa: BLE001 (whatever comes, the open conversation goes on listening)
                    status, messages = 0, []
                if not here():
                    return
                if status == 200 and messages:
                    last = max([last] + [int(m["id"]) for m in messages])
                    self._fetch_cards(talk, token, messages)
                    self._ran.emit(lambda m=messages: self._arrived(token, gen, m))
                elif status in (304, 200):
                    if time.monotonic() - began < 1:       # answered without waiting: never in a tight loop
                        nap(2)
                elif status in (403, 404, 412):
                    # gone (the list closes it), or its lobby closed: it goes on once the lobby opens
                    if not told:
                        told = True
                        self._ran.emit(self.refresh)
                    nap(10)
                    continue
                else:                               # offline, or the cloud is busy: again in a while
                    nap(5)
                    continue
                told = False

        def run():
            try:
                loop()
            except RuntimeError:                    # the app quits: its objects are gone
                pass
        threading.Thread(target=run, daemon=True, name="meet-poll").start()

    def _tell(self, r, last, mention=None):
        """arrived(): a message of conversation r to notify (bundle.py decides, with Plume's Notifications)."""
        level = int(r.get("notificationLevel") or 0)
        self.arrived.emit({"token": r["token"], "room": r.get("displayName") or "",
                           "name": last.get("actorDisplayName") or "",
                           # a sensitive conversation: never its text outside of it
                           "text": "" if r.get("isSensitive") else richtext.render(last, self._talk.user)["plain"][:200],
                           "oneToOne": r.get("type") == api.ONE_TO_ONE,
                           "mention": bool(r.get("unreadMention") or r.get("unreadMentionDirect")) if mention is None else mention,
                           # the conversation's own level: « Tous les messages » tells every one
                           "always": level == api.NOTIFY_ALWAYS,
                           "mentionsOnly": level == api.NOTIFY_MENTION,
                           "important": bool(r.get("isImportant")),
                           "muted": level == api.NOTIFY_NEVER})

    def _arrived(self, token, gen, messages):
        if gen != self._gen or token != self._current:
            return
        # the conversation open while the window is behind: its new messages come here first (the list, read
        # after, already has them as its last message), so they are told from here, once each
        if not self._active and self._talk is not None:
            me = self._talk.user
            fresh = [m for m in messages if not m.get("systemMessage") and m.get("actorId") != me
                     and int(m.get("id") or 0) > int(self._notified.get(token, 0))]
            room = next((r for r in self._rooms if r["token"] == token), None)
            if fresh and room is not None:
                newest = max(fresh, key=lambda m: int(m.get("id") or 0))
                self._notified[token] = int(newest["id"])
                mentioned = any(isinstance(m.get("messageParameters"), dict) and any(
                    isinstance(p, dict) and p.get("type") == "user" and p.get("id") == me
                    for p in m["messageParameters"].values()) for m in fresh)
                self._tell(room, newest, mention=mentioned)
        # back at the window: « Nouveaux messages » above the first one that came while it was behind
        if self._away_line and not self._active and self._talk is not None:
            me = self._talk.user
            first = min((int(m.get("id") or 0) for m in messages if not m.get("systemMessage") and not in_thread(m)
                         and not (m.get("actorType") == "users" and m.get("actorId") == me)), default=0)
            if first:
                self._away_line = False
                self._first_unread = first
                self.firstUnreadChanged.emit()
        cleared = [int(m.get("id") or 0) for m in messages if m.get("systemMessage") == "history_cleared"]
        if cleared:
            self._history_cleared(token, max(cleared))
        self._merge(token, messages)
        # something shared while the tab « Fichiers » was read: read again
        if self._files.get("loaded") and self._files.get("token") == token and \
                any(isinstance(m.get("messageParameters"), dict) and ("file" in m["messageParameters"] or
                    "object" in m["messageParameters"]) for m in messages):
            self._files = dict(self._files, loading=False)
            self.loadFiles()
        if self._active:
            me = self._talk.user if self._talk else ""
            # a reaction of the other counts as unread in a one-to-one conversation (Talk): read too
            self._mark_read(token, force=any(not (m.get("actorType") == "users" and m.get("actorId") == me)
                                             and (m.get("systemMessage") not in UPDATES
                                                  or (m.get("systemMessage") == "reaction"
                                                      and self._room.get("type") == api.ONE_TO_ONE))
                                             for m in messages))
        # the list shows the last message at once (the next read of the list confirms)
        shown = [m for m in messages if m.get("systemMessage") not in UPDATES]
        if shown:
            for r in self._rooms:
                if r["token"] == token:
                    r["lastMessage"] = shown[-1]
                    r["lastActivity"] = int(shown[-1].get("timestamp") or time.time())
            self._rooms.sort(key=lambda r: -int(r.get("lastActivity") or 0))
            self.changed.emit()
        if any(m.get("systemMessage") in ("call_started", "call_ended", "call_ended_everyone", "user_added",
                                         "user_removed", "moderator_promoted", "moderator_demoted",
                                         "conversation_renamed", "description_set", "lobby_timer_reached",
                                         "message_pinned", "message_unpinned", "breakout_rooms_started",
                                         "breakout_rooms_stopped", "thread_created", "scheduled_message_sent",
                                         "owner_promoted", "owner_demoted", "avatar_set", "avatar_removed",
                                         "listable_none", "listable_users", "listable_all", "guests_allowed",
                                         "guests_disallowed", "password_set", "password_removed", "read_only",
                                         "read_only_off", "lobby_none", "lobby_non_moderators", "message_expiration_enabled",
                                         "message_expiration_disabled", "mention_permissions_moderators",
                                         "mention_permissions_everyone")
               for m in messages):
            self._reload_room(token)

    def _reload_room(self, token):
        talk = self._talk

        def then(result):
            if isinstance(result, Exception) or token != self._current:
                return
            (status, room), (status_p, participants), bots, hooks, asked = result
            if bots is not None:
                self._bots = bots
            self._set_hooks(hooks)
            if status == 200 and isinstance(room, dict):
                self._overlay([room], asked)
                self._room = room
            if status_p == 200 and isinstance(participants, list):
                self._participants = participants
            self.roomChanged.emit()
            self._load_extras(token)
        asked = time.monotonic()
        self._bg(lambda: (talk.room(token), talk.participants(token), _bots_of(talk, token), _hooks_of(talk, token), asked), then)

    def _merge(self, token, messages, keep=True):
        """New messages and updates of older ones, into the store and the model. keep=False: a message of ours the
        cloud just took: shown, not in the copy yet. What the others wrote just before it may not be here: the next
        read, which starts from the copy, brings both (the copy jumped over theirs, never seen on this computer)."""
        if not messages:
            return
        self._take_cards(token, messages)
        if keep:
            self._seen[token] = max([self._seen.get(token, 0)] + [int(m.get("id") or 0) for m in messages])
        updates = []
        new = []
        for m in messages:
            if m.get("systemMessage") in UPDATES:
                parent = m.get("parent")
                if isinstance(parent, dict) and parent.get("id"):
                    updates.append(parent)
            else:
                new.append(m)
        for p in updates:                 # an update does not say what its message answered: known here
            if not isinstance(p.get("parent"), dict):
                i = self.model.find(str(p["id"])) if token == self._current else -1
                old = self.model.rows[i]["_raw"] if i >= 0 else self._store.message(token, p["id"]) if self._store else None
                if old and isinstance(old.get("parent"), dict):
                    p["parent"] = old["parent"]
        if self._store and keep:
            self._store.put_messages(token, new, updates)
        if token != self._current:
            return
        for p in updates:
            self._reactors.pop((token, int(p["id"])), None)
            for model in (self.model, self.thread_model):
                i = model.find(str(p["id"]))
                if i >= 0:
                    model.replace(i, self._row(p, model.rows[i - 1] if i > 0 else None))
        known = {row["id"] for row in self.model.rows if row["id"]}
        for m in new:
            if in_thread(m) and int(m["id"]) not in self._counted:
                self._counted.add(int(m["id"]))
                i = self.model.find(str(int(m["threadId"])))
                if i >= 0:
                    row = dict(self.model.rows[i])
                    # in its copy here too: the cloud does not send the first message again for a new answer
                    raw = dict(row["_raw"], threadReplies=int(row["threadReplies"] or 0) + 1)
                    row.update(threadReplies=raw["threadReplies"], _raw=raw)
                    self.model.replace(i, row)
                    if self._store:
                        self._store.put_messages(token, [], [raw])
            # an answer in the thread open beside the chat: there at once (ours is there already)
            if in_thread(m) and self._thread.get("token") == token and int(m["threadId"]) == self._thread.get("id") \
                    and self.thread_model.find(str(m["id"])) < 0:
                i = self.thread_model.find("ref:" + m["referenceId"]) if m.get("referenceId") else -1
                if i >= 0:                  # ours, shown on its way: the cloud's copy takes its place
                    self.thread_model.remove(i)
                self._upload_arrived(self.thread_model, m)
                rows = self.thread_model.rows
                at = next((n for n, r in enumerate(rows) if r["id"] > int(m["id"]) or not r["id"]), len(rows))
                self.thread_model.insert(at, self._row(m, rows[at - 1] if at else None))
        new = [m for m in new if not in_thread(m)]
        fresh = [m for m in sorted(new, key=lambda m: int(m["id"])) if int(m["id"]) not in known]
        if not fresh:
            return
        me_ = self._talk.user if self._talk else ""
        others = sum(1 for m in fresh if not m.get("systemMessage") and not (m.get("actorType") == "users" and m.get("actorId") == me_))
        if self._detached:                # far up in the past: the newest wait in the store (toLatest)
            if others:
                self.arrivedHere.emit(others)
            return
        if others:
            self.arrivedHere.emit(others)
        # a pending message the cloud now has: the cloud's copy takes its place
        for m in fresh:
            ref = m.get("referenceId")
            if ref:
                i = self.model.find("ref:" + ref)
                if i >= 0:
                    self.model.remove(i)
            self._upload_arrived(self.model, m)
        # older than what is shown (the first load): the whole list again
        first_shown = next((row["id"] for row in self.model.rows if row["id"]), 0)
        if first_shown and int(fresh[0]["id"]) < first_shown:
            cached = self._store.messages(token) if self._store else fresh
            self.model.reset(self._rows(cached, pending=self._waiting(token)))
            self._set_detached(False)
            return
        # one that came after a newer one is shown already (ours, answered first): at its place, never under it
        late = [m for m in fresh if any(row["id"] > int(m["id"]) for row in self.model.rows)]
        for m in late:
            at = next(n for n, row in enumerate(self.model.rows) if row["id"] > int(m["id"]) or not row["id"])
            self.model.insert(at, self._row(m, self.model.rows[at - 1] if at else None))
            after = self.model.rows[at + 1]
            if after.get("_raw", {}).get("id"):
                self.model.replace(at + 1, self._row(after["_raw"], self.model.rows[at]))
        fresh = [m for m in fresh if m not in late]
        if not fresh:
            return
        pending = [row for row in self.model.rows if row["pending"] or row["failed"]]
        for row in pending:
            self.model.remove(self.model.find(row["key"]))
        previous = self.model.rows[-1] if self.model.rows else None
        rows = []
        for m in fresh:
            row = self._row(m, previous)
            rows.append(row)
            previous = row
        self.model.append(rows)
        self.model.append(pending)

    def _upload_arrived(self, model, m):
        """One of our files came back from the cloud: the one shown on its way leaves its place, found by its name (Talk
        keeps no referenceId on a share), else the oldest already sent."""
        params = m.get("messageParameters")
        if m.get("actorId") != (self._talk.user if self._talk else "") or not isinstance(params, dict):
            return
        sent = {p.get("name") for p in params.values() if isinstance(p, dict) and p.get("type") == "file"}
        ups = [n for n, row in enumerate(model.rows) if row.get("upload") and not row["failed"]] if sent else []
        i = next((n for n in ups if (self._uploaded.get(model.rows[n]["ref"]) or model.rows[n]["files"][0]["name"]) in sent),
                 next((n for n in ups if model.rows[n]["ref"] in self._uploaded), -1))
        if i >= 0:
            self._uploaded.pop(model.rows[i]["ref"], None)
            model.remove(i)

    # ---- the trail of a freeze (freezetrail.py): the list's steps, noted by ChatPane ----------------------------
    @Slot(str, str)
    def trace(self, tag, detail):
        freezetrail.note("meet." + tag, detail)

    @Slot(str)
    def tally(self, tag):
        freezetrail.tally("meet." + tag)

    @Slot()
    def loadOlder(self):
        token = self._current
        if not token or self._loading_older or token in self._older_done or self._talk is None:
            return
        first = next((row["id"] for row in self.model.rows if row["id"]), 0)
        if not first:
            return
        self._loading_older = True
        gen = self._gen
        talk = self._talk

        def then(result):
            if gen != self._gen:
                return                    # another conversation since: its own reading goes on
            self._loading_older = False
            if isinstance(result, Exception):
                return
            shown, over = result
            if over:
                self._older_done.add(token)
            if not shown:
                return
            shown.sort(key=lambda m: int(m["id"]))
            self._take_cards(token, shown)
            rows, previous = [], None
            for m in shown:
                row = self._row(m, previous)
                rows.append(row)
                previous = row
            # the first row shown before may lose its name / day now that one comes before it
            if self.model.rows:
                self.model.replace(0, self._row(self._raw(self.model.rows[0]), previous))
            self.model.prepend(rows)
            self.olderLoaded.emit(len(rows))
        def work():
            # a page may hold nothing to show (a hundred reactions, the answers of a thread): the one before it then
            before = first
            for _ in range(20):
                status, messages = talk.messages(token, before, future=False, limit=100)
                if status not in (200, 304):
                    return [], False
                ids = [int(m["id"]) for m in messages if int(m["id"]) < before]
                if not ids:
                    return [], True
                shown = [m for m in messages if m.get("systemMessage") not in UPDATES and not in_thread(m) and int(m["id"]) < before]
                if shown:
                    self._fetch_cards(talk, token, shown)
                    return shown, False
                before = min(ids)
            return [], False
        self._bg(work, then)

    def _raw(self, row):
        return row.get("_raw") or {}

    def _rows(self, messages, pending=()):
        rows, previous = [], None
        for m in messages:
            if m.get("systemMessage") in UPDATES or in_thread(m):
                continue
            row = self._row(m, previous)
            rows.append(row)
            previous = row
        for p in pending:
            row = self._pending_row(p, previous)
            rows.append(row)
            previous = row
        return rows

    def _row(self, m, previous):
        me = self._talk.user if self._talk else ""
        own = m.get("actorType") == "users" and m.get("actorId") == me
        system_message = bool(m.get("systemMessage"))
        # the colours come from the view (MessageRow.paint): our bubble is Klein one to one, a plain row in a group
        parts = richtext.render(m, me, themed=True)
        link = first_link(parts["plain"], self._talk.server if self._talk else "") if not parts["files"] and not system_message else ""
        if link and link not in self._previews and self._store:
            kept = self._store.preview(link)        # asked with its message (_fetch_cards): the row is made with it
            if kept is not None:
                self._previews[link] = kept
        ts = int(m.get("timestamp") or 0)
        day = ""
        if previous is None or time.localtime(previous.get("time") or 0)[:3] != time.localtime(ts)[:3]:
            day = self.app.day(ts) if ts else ""
        grouped = bool(previous) and not day and not system_message and not previous.get("system") and \
            previous.get("actorId") == m.get("actorId") and previous.get("actorType") == m.get("actorType") and \
            ts - int(previous.get("time") or 0) < GROUP_SECONDS
        reactions = []
        mine = set(m.get("reactionsSelf") or [])
        for emoji, count in (m.get("reactions") or {}).items() if isinstance(m.get("reactions"), dict) else []:
            reactions.append({"emoji": emoji, "count": int(count), "self": emoji in mine})
        parent = m.get("parent") if isinstance(m.get("parent"), dict) else None
        parent_row = None
        if parent and parent.get("id"):
            pp = richtext.render(parent, me)
            parent_row = {"id": int(parent["id"]), "name": parent.get("actorDisplayName") or "",
                          "text": (pp["plain"] or (pp["files"][0]["name"] if pp["files"] else ""))[:240],
                          "deleted": parent.get("messageType") == "comment_deleted", "fromToken": "", "fromName": ""}
            pmeta = parent.get("metaData") if isinstance(parent.get("metaData"), dict) else {}
            from_token = str(pmeta.get("replyToConversationToken") or "")
            if from_token and from_token != str(m.get("token") or self._current):
                # a private reply: the quote opens the message in the conversation it comes from
                parent_row.update({"fromToken": from_token, "id": int(pmeta.get("replyToMessageId") or parent["id"]),
                                   "fromName": str(pmeta.get("replyToConversationName") or "")
                                   or next((r.get("displayName") or "" for r in self._rooms if r["token"] == from_token), "")})
        last_common = int(self._room.get("lastCommonReadMessage") or 0) if self._room else 0
        actor_type = m.get("actorType") or ""
        row = {
            "key": str(m["id"]), "id": int(m["id"]), "actorType": actor_type, "actorId": m.get("actorId") or "",
            "name": m.get("actorDisplayName") or (self._t["guest"] if actor_type == "guests" else ""),
            "self": own, "time": ts, "html": parts["html"], "plain": parts["plain"], "system": system_message,
            "kind": m.get("systemMessage") or m.get("messageType") or "comment",
            "deleted": m.get("messageType") == "comment_deleted",
            "edited": bool(m.get("lastEditTimestamp")), "reactions": reactions, "parent": parent_row,
            "files": parts["files"], "poll": parts["poll"], "location": parts["location"], "grouped": grouped,
            "day": day, "pending": False, "failed": False, "read": own and int(m["id"]) <= last_common,
            "mentioned": parts["mentioned"] and not own, "emojiOnly": parts["emojiOnly"],
            # Talk takes a voice message in MP3 or WAV only: any other sound (ours of before, in .m4a) plays here too
            "voice": m.get("messageType") == "voice-message" or (len(parts["files"]) == 1 and parts["plain"].strip() ==
                     parts["files"][0]["name"] and str(parts["files"][0]["mime"]).startswith("audio/")),
            "gif": giphy_id(parts["plain"]) if not parts["files"] else "",
            "link": link,
            "replyable": bool(m.get("isReplyable")),
            "ref": m.get("referenceId") or "", "silent": bool(m.get("silent")),
            "avatar": f"image://meet/user/{urllib.parse.quote(m.get('actorId') or '')}" if actor_type == "users" else "",
            "thread": int(m.get("threadId") or 0) if m.get("isThread") else 0,
            "threadTitle": m.get("threadTitle") or "", "threadReplies": int(m.get("threadReplies") or 0),
            "pinned": bool(self._room) and int(m["id"] or 0) == int(self._room.get("lastPinnedId") or -1),
            "_raw": m,
        }
        return row

    def _waiting(self, token, thread=0):
        """What waits to be sent in this conversation (or in one of its threads), for the rows."""
        return [p for p in self._store.outbox(token) if int(p.get("thread") or 0) == thread] if self._store else []

    def _pending_row(self, p, previous):
        me = self._talk.user if self._talk else ""
        fake = {"id": 0, "actorType": "users", "actorId": me, "actorDisplayName": self.app.profile.get("name", me),
                "timestamp": p.get("at") or int(time.time()), "message": p.get("message", ""), "messageParameters": {},
                "messageType": "comment", "isReplyable": False, "referenceId": p["ref"], "markdown": True}
        if p.get("replyTo"):
            parent = (self._find_row(p["replyTo"]) or {}).get("_raw")
            if parent is None and p["replyTo"] in self._private_parents:
                parent = self._private_parents[p["replyTo"]]["raw"]
            if parent is None and self._store and not p.get("replyToToken"):
                parent = self._store.message(self._current, p["replyTo"])
            if parent:
                fake["parent"] = parent
        row = self._row(fake, previous)
        row.update({"key": "ref:" + p["ref"], "id": 0, "pending": not p.get("failed"), "failed": bool(p.get("failed"))})
        if p.get("file"):
            path = Path(p["file"])
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            kind = p.get("mime") or "application/octet-stream"
            row["files"] = [{"id": "", "name": p.get("name") or path.name, "size": size, "mime": kind,
                             "local": QUrl.fromLocalFile(str(path)).toString(), "preview": kind.startswith("image/"), "path": ""}]
            row["voice"], row["upload"] = bool(p.get("voice")), True   # Talk gives no referenceId back on a share (_merge)
            row["link"], row["gif"] = "", ""
        return row

    def _mark_read(self, token, force=False):
        """force: messages just came while the conversation is looked at (the room's counts do not know them)."""
        r = self._room if self._room.get("token") == token else None
        if not r or not (force or r.get("unreadMessages") or r.get("unreadMention")):
            return
        # thread answers are not in the chat but count as unread: the last one known, wherever it is shown
        last = max([row["id"] for row in self.model.rows if row["id"]]
                   + [self._store.last_id(token) if self._store else 0, self._seen.get(token, 0),
                      int((r.get("lastMessage") or {}).get("id") or 0) if isinstance(r.get("lastMessage"), dict) else 0])
        self._read_until(token, last)

    def _read_until(self, token, last):
        def read(room):
            newest = room.get("lastMessage")
            if not isinstance(newest, dict) or int(newest.get("id") or 0) <= last:
                room.update({"unreadMessages": 0, "unreadMention": False, "unreadMentionDirect": False})
            room["lastReadMessage"] = max(int(room.get("lastReadMessage") or 0), last)
        hold = self._hold(token, read)
        self.changed.emit()
        self._publish_badge()
        talk = self._talk
        if token in self._reads:
            self._held_done(self._reads.pop(token)[1], True)
        # one call for what comes in a burst: one each, the last ones were told long after the conversation was left, and
        # it opened again far above what had been read
        with self._reading_lock:
            waiting = self._reading.get(token)
            if waiting:
                waiting["last"] = max(waiting["last"], last)
                waiting["holds"].append(hold)
                return
            told = self._reading[token] = {"last": last, "holds": [hold]}

        def work():
            with self._reading_lock:            # what is read from here on is told by the next call
                self._reading.pop(token, None)
            return talk.mark_read(token, told["last"] or None)

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            for h in told["holds"][:-1]:
                self._held_done(h, True)
            if status == 0:                   # offline: read all the same, told to the cloud once it is back
                self._reads[token] = (told["last"], told["holds"][-1])
            else:
                self._held_done(told["holds"][-1], status == 200)
        self._bg(work, then, self._changes)

    @Slot(str)
    def markRead(self, token):
        """« Marquer comme lu » on a conversation of the list, without opening it."""
        r = next((r for r in self._rooms if r["token"] == token), None)
        if r is None or self._talk is None:
            return
        last = r.get("lastMessage") if isinstance(r.get("lastMessage"), dict) else {}
        self._notified[token] = max(int(self._notified.get(token, 0)), int(last.get("id") or 0))
        self._read_until(token, max(int(last.get("id") or 0), self._store.last_id(token) if self._store else 0))

    # ---- writing -----------------------------------------------------------------------------------------
    @Slot(str, int, bool)
    def send(self, text, reply_to=0, silent=False):
        text = text.strip()
        token = self._current
        if not text or not token or not self._store:
            return
        if self._detached:
            self.toLatest()
        reply_token = self._private_token(reply_to, token)
        ref = self._store.queue(token, text, reply_to, silent, reply_token)
        self._store.set_draft(token, "", 0)
        p = {"ref": ref, "message": text, "replyTo": reply_to, "replyToToken": reply_token, "silent": silent, "at": int(time.time())}
        self.model.append([self._pending_row(p, self.model.rows[-1] if self.model.rows else None)])
        self._send_next(token)

    # the cloud is busy, or the account's session is being made again: not a refusal, sent again later
    LATER = (0, 401, 408, 423, 425, 429, 500, 502, 503, 504)

    def _send_next(self, token):
        """The oldest message of the outbox of this conversation, unless one is already on its way: the next
        one leaves once it is through. A slow answer is never sent again by the outbox timer meanwhile. The files
        have their own turn: a big one does not hold back what is written after it."""
        self._send_one(token, False)
        self._send_one(token, True)

    def _send_one(self, token, files):
        talk, store = self._talk, self._store
        if talk is None or not store or (token, files) in self._sending:
            return
        p = next((p for p in store.outbox(token) if not p["failed"] and bool(p.get("file")) == files), None)
        if p is None:
            return
        self._sending.add((token, files))
        ref, thread = p["ref"], int(p.get("thread") or 0)

        def then(result):
            self._sending.discard((token, files))
            status, data = result if isinstance(result, tuple) else (0, None)
            if status in (200, 201):
                self._refused.pop(ref, None)
                store.sent(ref)
                if files:
                    self._uploaded[ref] = data
                elif isinstance(data, dict) and data.get("id"):
                    self._sent(token, thread, ref, data)
                    if p.get("title"):
                        self._load_extras(token)
                        if ref == self._open_thread and token == self._current:
                            self.openThread(int(data.get("threadId") or data["id"]), p["title"])
                self._send_one(token, files)
                return
            if status in self.LATER:
                store.tried(ref)                    # offline: the outbox sends it later
                if status:
                    self._refused[ref] = self._refused.get(ref, 0) + 1
                if self._refused.get(ref, 0) < 12:
                    return
            # refused (read-only, removed from the conversation, too long…): the message stays, marked
            self._refused.pop(ref, None)
            store.tried(ref, failed=True)
            self._mark("ref:" + ref, False)
            said = data if isinstance(data, str) and files else ""
            self.done.emit("share" if files else "send", False, said or self._t["share_failed" if files else "send_failed"])
            self._send_one(token, files)
        if files:
            self._bg(lambda: self._share(talk, store, token, p), then, self._transfers)
        else:
            self._bg(lambda: self._post(talk, store, token, p), then)

    def _sent(self, token, thread, ref, data):
        """The cloud's copy of a message of ours takes the place of the one shown on its way."""
        if thread and self._thread.get("token") == token and self._thread.get("id") == thread:
            i = self.thread_model.find("ref:" + ref)
            if i >= 0:
                if self.thread_model.find(str(data["id"])) >= 0:
                    self.thread_model.remove(i)
                else:
                    self.thread_model.replace(i, self._row(data, self.thread_model.rows[i - 1] if i > 0 else None))
        self._merge(token, [data], keep=False)
        i = self.model.find("ref:" + ref) if token == self._current else -1
        if i >= 0:
            self.model.remove(i)

    def _mark(self, key, pending):
        for model in (self.model, self.thread_model):
            i = model.find(key)
            if i >= 0:
                model.replace(i, dict(model.rows[i], pending=pending, failed=not pending))

    @staticmethod
    def _post(talk, store, token, p):
        """(on a worker) One message sent. Tried before with no answer, it may have arrived all the same: looked for in
        the conversation by its reference first, never sent twice."""
        if p["tries"]:
            last = store.last_id(token)
            status, messages = talk.messages(token, last, future=True, timeout=0, limit=200, mark_notifications=False) if last \
                else talk.messages(token, 0, future=False, limit=50)
            if status not in (200, 304):
                return (status if status in Library.LATER else 0), None
            for m in messages:
                if isinstance(m, dict) and m.get("referenceId") == p["ref"] and not m.get("systemMessage"):
                    return 200, m
        return talk.send(token, p["message"], p.get("replyTo") or 0, p.get("silent", False), p["ref"], p.get("title") or "",
                         int(p.get("thread") or 0), reply_token=p.get("replyToToken") or "")

    def _share(self, talk, store, token, p):
        """(on a worker) One file: into the Talk folder of the cloud under a free name, then shared in the conversation.
        Where it is in the cloud is kept: cut in between, only the share is asked again. (status, its name there; or what
        to say)."""
        user = urllib.parse.quote(talk.user)
        path = p.get("path") or ""
        if not path:
            local = Path(p["file"])
            if not local.is_file():
                return 410, self._t["share_gone"].replace("%1", p.get("name") or local.name)
            folder = str(talk.config("attachments", "folder", "/Talk") or "/Talk").rstrip("/")
            cloud.dav(talk.server, talk.user, talk.password, f"/remote.php/dav/files/{user}{urllib.parse.quote(folder)}", "MKCOL")
            status, name = self._put_file(talk, f"{talk.server}/remote.php/dav/files/{user}{urllib.parse.quote(folder)}/", local,
                                          p.get("name") or local.name, p.get("mime") or "application/octet-stream")
            if status not in (200, 201, 204):
                return status, self._t["share_full"] if status == 507 else None
            path = f"{folder}/{name}"
            store.note(p["ref"], path=path)
        meta = {"referenceId": p["ref"]}
        if p.get("voice"):
            meta["messageType"] = "voice-message"
        if p.get("message"):
            meta["caption"] = p["message"]
        if p.get("thread"):
            meta["threadId"] = int(p["thread"])
        if p.get("silent"):
            meta["silent"] = True
        if p.get("replyTo"):
            meta["replyTo"] = p["replyTo"]
            if p.get("replyToToken"):
                meta["replyToToken"] = p["replyToToken"]
        status, data = talk.share_file(token, path, meta=meta)
        if status == 403 and p.get("path") and p["tries"]:
            return 200, path.rsplit("/", 1)[-1]       # shared already: only the answer was lost
        if status == 404:
            store.note(p["ref"], path="")             # no longer where it was put: « Réessayer » sends it again whole
        return status, path.rsplit("/", 1)[-1] if status in (200, 201) else None

    @staticmethod
    def _put_file(talk, folder, local, name, kind):
        """A file sent under its name, or « name (2) »…: never over another one, even when two arrive together."""
        stem, dot, ext = name.rpartition(".")
        if not dot or not stem:
            stem, ext = name, ""
        candidate = name
        for n in range(2, 500):
            status, _ = cloud._call(folder + urllib.parse.quote(candidate), talk.user, talk.password, "HEAD")
            if status == 404:
                with open(local, "rb") as data:          # by pieces: a big video is never whole in memory
                    status, _ = cloud._call(folder + urllib.parse.quote(candidate), talk.user, talk.password, "PUT", data,
                                            {"Content-Type": kind, "Content-Length": str(local.stat().st_size), "If-None-Match": "*"},
                                            timeout=300)
                if status != 412:
                    return status, candidate
            elif status != 200:
                return (status if status in Library.LATER else 503), ""     # the cloud did not say: nothing is overwritten
            candidate = f"{stem} ({n}).{ext}" if ext else f"{stem} ({n})"
        return 409, ""

    def _private_token(self, reply_to, token):
        """The conversation a reply's message comes from when it is a private reply ('' otherwise)."""
        if not reply_to or any(r["id"] == reply_to for r in self.model.rows):
            return ""
        origin = self._private_parents.get(reply_to)
        return origin["token"] if origin and origin["token"] != token else ""

    @Slot(int)
    def replyPrivately(self, message_id):
        """« Répondre en privé » (Talk's `private-reply`): the one-to-one with the author opens, the message quoted
        there, linked to this conversation (replyToToken; a file too since Talk 25.0.10)."""
        row = self._find_row(message_id)
        raw = row["_raw"] if row else None
        if not raw or raw.get("actorType") != "users" or not self._current:
            return
        token = self._current
        name = self._room.get("displayName") or ""
        raw = dict(raw, token=token, metaData=dict(raw.get("metaData") or {}, replyToConversationToken=token,
                                                    replyToConversationName=name))
        self._private_parents[message_id] = {"token": token, "name": name, "raw": raw}
        quote = {"id": message_id, "name": row.get("name") or "", "plain": row.get("plain") or
                 (row["files"][0].get("name", "") if row.get("files") else ""), "fromToken": token, "fromName": name}
        user = raw.get("actorId") or ""
        self._private_wait = {"user": user, "quote": quote}
        self.openWith(user)
        self._private_ready()

    def _private_ready(self):
        """The one-to-one of a private reply is open: its composer gets the quote."""
        w = self._private_wait
        if not w:
            return
        if self._room.get("type") == api.ONE_TO_ONE and self._room.get("name") == w["user"]:
            self._private_wait = None
            self.privateReplyReady.emit(w["quote"])

    def files_waiting(self):
        """The files of this computer still to be sent (a voice message lives in the cache until then)."""
        return [p["file"] for p in self._store.outbox() if p.get("file")] if self._store else []

    def _flush_outbox(self):
        if not self._store or self._talk is None:
            return
        talk = self._talk
        for token in dict.fromkeys(p["token"] for p in self._store.outbox() if not p["failed"]):
            self._send_next(token)
        if self._reads and self._state == "ready":           # what was read offline
            reads, self._reads = self._reads, {}
            for token, (last, hold) in reads.items():
                def then(result, token=token, last=last, hold=hold):
                    if isinstance(result, tuple) and result[0] == 0 and token not in self._reads:
                        self._reads[token] = (last, hold)
                    else:
                        self._held_done(hold, isinstance(result, tuple) and result[0] == 200)
                self._bg(lambda token=token, last=last: talk.mark_read(token, last or None), then, self._changes)

    @Slot(str)
    def retry(self, key):
        if not key.startswith("ref:") or not self._store:
            return
        ref = key[4:]
        p = next((p for p in self._store.outbox(self._current) if p["ref"] == ref), None)
        if p is None:
            return
        self._store.retry(ref)
        self._mark(key, True)
        self._send_next(self._current)

    @Slot(str)
    def discard(self, key):
        if key.startswith("ref:") and self._store:
            self._store.sent(key[4:])
            for model in (self.model, self.thread_model):
                i = model.find(key)
                if i >= 0:
                    model.remove(i)

    @Slot(QObject, "QVariantList", str, str)
    @Slot(QObject, "QVariantList", str, str, bool, str)
    def markMentions(self, text_document, labels, fg, bg, markdown=False, faint=""):
        """The names mentioned in the message being written, shown as chips, and in a group its Markdown as it
        will read (meet_core.mentions)."""
        from meet_core import mentions  # noqa: PLC0415
        mentions.mark(text_document, labels, fg, bg, markdown, faint)

    @Slot(str, int)
    @Slot(str, int, str)
    def saveDraft(self, text, reply_to=0, token=""):
        """The draft of the open conversation (or of `token`: the one just left, written to the last key)."""
        token = token or self._current
        if self._store and token:
            self._store.set_draft(token, text, reply_to)

    givenBack = Signal(str, str, "QVariantMap")    # what, conversation, what was typed: refused, never lost

    def _find_row(self, message_id):
        """A message shown: in the list, or only in the thread open beside."""
        for model in (self.model, self.thread_model):
            i = model.find(str(message_id))
            if i >= 0:
                return model.rows[i]
        return None

    def _change(self, message_id, apply, call, what, undo=None, lost=None):
        """An optimistic change of one message: shown at once, undone if the cloud refuses (undo(raw): only this
        change, what came meanwhile stays; none: the message as it was). lost: what was typed, given back then."""
        row = self._find_row(message_id)
        if row is None or self._talk is None:
            return
        before = row["_raw"]
        token = self._current

        def put(raw):
            for model in (self.model, self.thread_model):
                j = model.find(str(message_id))
                if j >= 0:
                    model.replace(j, self._row(raw, model.rows[j - 1] if j > 0 else None))
        raw = json.loads(json.dumps(before))
        apply(raw)
        put(raw)

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            here = self._find_row(message_id) if token == self._current else None
            now = here["_raw"] if here else None
            if status in (200, 201, 202):
                new = None
                if isinstance(data, dict) and isinstance(data.get("parent"), dict):
                    new = data["parent"]
                elif isinstance(data, dict) and data.get("id") == message_id:
                    new = data
                if new is not None:
                    if not isinstance(new.get("parent"), dict) and isinstance(before.get("parent"), dict):
                        new["parent"] = before["parent"]
                    if here:
                        put(new)
                if self._store and (new or now or raw):
                    self._store.put_messages(token, [], [new or now or raw])
                return
            if here:
                if undo is not None:
                    old = json.loads(json.dumps(now))
                    undo(old)
                    put(old)
                else:
                    put(before)
            if lost:
                self.givenBack.emit(what, token, dict(lost, id=message_id))
            self.done.emit(what, False, self._t["offline_action"] if status == 0 else self._t[what + "_failed"])
        self._bg(call, then, self._changes)

    @Slot(int, str)
    def react(self, message_id, emoji):
        self._reactors.pop((self._current, int(message_id or 0)), None)
        row = self._find_row(message_id)
        if row is None:
            return
        on = emoji not in (row["_raw"].get("reactionsSelf") or [])

        def put(raw, on):
            reactions = dict(raw.get("reactions") or {}) if isinstance(raw.get("reactions"), dict) else {}
            mine = [e for e in raw.get("reactionsSelf") or [] if e != emoji]
            if on == (len(mine) < len(raw.get("reactionsSelf") or [])):
                return                          # as it is already
            reactions[emoji] = int(reactions.get(emoji, 0 if on else 1)) + (1 if on else -1)
            if reactions[emoji] <= 0:
                reactions.pop(emoji)
            raw["reactions"], raw["reactionsSelf"] = reactions, mine + ([emoji] if on else [])
        talk, token = self._talk, self._current
        self._change(message_id, lambda raw: put(raw, on), lambda: talk.react(token, message_id, emoji, on), "react",
                     undo=lambda raw: put(raw, not on))

    @Slot(int, str)
    def edit(self, message_id, text):
        text = text.strip()
        if not text:
            return

        def apply(raw):
            raw["message"], raw["messageParameters"] = text, {}
            raw["lastEditTimestamp"] = int(time.time())
        talk, token = self._talk, self._current
        self._change(message_id, apply, lambda: talk.edit(token, message_id, text), "edit", lost={"text": text})

    @Slot(int)
    def remove(self, message_id):
        def apply(raw):
            raw["messageType"] = "comment_deleted"
            raw["message"], raw["messageParameters"], raw["reactions"] = self._t["deleted_message"], {}, {}
        talk, token = self._talk, self._current
        self._change(message_id, apply, lambda: talk.delete_message(token, message_id), "delete")

    @Slot(int, int)
    def remind(self, message_id, seconds):
        talk, token = self._talk, self._current
        if talk is None or not token:
            return
        at = int(time.time()) + int(seconds)

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            self.done.emit("remind", status in (200, 201), self._t["reminder_set"] if status in (200, 201)
                           else self._t["remind_failed"])
        self._bg(lambda: talk.remind(token, message_id, at), then)

    # ---- files -------------------------------------------------------------------------------------------
    @Slot("QVariantList")
    def shareFiles(self, paths):
        self._upload(paths)

    @Slot("QVariantList", str, int)
    @Slot("QVariantList", str, int, bool)
    def sendFiles(self, paths, caption, reply_to, silent=False):
        """Files with a message (Talk's caption, on the last one) and the message answered, like Talk web."""
        self._upload(paths, caption.strip(), reply_to, silent=silent)

    @Slot("QVariantList", str, int)
    def sendFilesInThread(self, paths, caption, reply_to):
        if self._thread.get("id") and self._thread.get("token") == self._current:
            self._upload(paths, caption.strip(), reply_to, thread=int(self._thread["id"]))

    def _upload(self, paths, caption="", reply_to=0, voice=False, token="", thread=0, silent=False):
        """Local files into the conversation: uploaded to the Talk folder of the cloud, then shared there. Each
        shows at once as our message on its way (its referenceId: the cloud's copy takes its place) and waits in the
        outbox like a written one: sent once online, even after a restart; refused, it stays, to try again or remove."""
        token, talk = token or self._current, self._talk
        # file:// links (a drop, the file dialog): decoded (%20, C:/ on Windows); plain paths as they are
        files = [Path(QUrl(str(p)).toLocalFile() if str(p).startswith("file:") else str(p)) for p in paths]
        files = [f for f in files if f.is_file()]
        if not files or not token or talk is None or not self._store:
            return
        model = self.thread_model if thread else self.model
        if self._detached and token == self._current and not thread:
            self.toLatest()
        reply_token = self._private_token(reply_to, token)
        rows = []
        previous = model.rows[-1] if model.rows else None
        for i, f in enumerate(files):
            last = i == len(files) - 1
            body = {"thread": thread, "file": str(f), "name": f.name, "mime": mimetypes.guess_type(f.name)[0] or "application/octet-stream", "voice": voice}
            text, answered = (caption, reply_to) if last else ("", 0)
            ref = self._store.queue(token, text, answered, silent, reply_token if last else "", **body)
            row = self._pending_row({"ref": ref, "message": text, "replyTo": answered, "replyToToken": reply_token,
                                     "at": int(time.time()), **body}, previous)
            rows.append(row)
            previous = row
        if token == self._current:
            model.append(rows)
        self._send_next(token)

    @Slot(result=str)
    def clipboardImage(self):
        """A picture copied (a screenshot, from a page): a PNG in the cache to send, "" when there is none."""
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
        mime = QGuiApplication.clipboard().mimeData()
        if mime is None or not mime.hasImage() or mime.hasUrls():
            return ""
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            return ""
        folder = system.CACHE / "meet-paste"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):          # those of other days: already sent
            if time.time() - old.stat().st_mtime > 86400:
                old.unlink(missing_ok=True)
        path = folder / f"{self._t['pasted_image']} {time.strftime('%Y-%m-%d %H-%M-%S')}.png"
        return QUrl.fromLocalFile(str(path)).toString() if image.save(str(path), "PNG") else ""

    @Slot(result="QVariantList")
    def clipboardFiles(self):
        """Files copied in the file manager (their links), to attach."""
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
        mime = QGuiApplication.clipboard().mimeData()
        if mime is None or not mime.hasUrls():
            return []
        return [u.toString() for u in mime.urls() if u.isLocalFile() and Path(u.toLocalFile()).is_file()]

    @Slot(str, result="QVariantMap")
    def fileInfo(self, link):
        """A local file to attach: its name, size, type, and whether it is a picture (shown as one)."""
        path = Path(QUrl(link).toLocalFile() if link.startswith("file:") else link)
        try:
            size = path.stat().st_size
        except OSError:
            return {}
        kind = mimetypes.guess_type(path.name)[0] or ""
        return {"url": QUrl.fromLocalFile(str(path)).toString(), "name": path.name, "size": size, "mime": kind,
                "image": kind.startswith("image/")}

    # ---- files kept here: opened with this computer's app, a picture in the viewer, a GIF -----------------
    @Slot("QVariantMap")
    def openFile(self, file):
        """A shared file: fetched once into the cache, opened with this computer's app for it (the cloud's page
        when it cannot be fetched: a folder, offline). A whiteboard, and a document everyone may write in, open in the
        cloud: a copy here would keep what one writes to oneself."""
        file = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(file).items()}
        ext = str(file.get("name") or "").rpartition(".")[2].lower()
        if file.get("id") and (ext == "whiteboard" or file.get("writable") and ext in ("docx", "xlsx", "pptx", "md")):
            cloud.open_url(cloud.cloud_link(f"/f/{file['id']}"))
            return
        self.fetchFile(file, lambda path: system.open_url(QUrl.fromLocalFile(path).toString()) if path
                       else cloud.open_url(cloud.cloud_link(f"/f/{file.get('id')}")))

    @Slot("QVariantMap", str)
    def saveFile(self, file, target):
        """« Enregistrer sous… »: the file fetched, copied where asked."""
        file = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(file).items()}
        dest = Path(QUrl(target).toLocalFile() if target.startswith("file:") else target)

        def copy(path):
            def work():
                if not path:
                    return False
                part = dest.with_name(f"{dest.name}.{uuid.uuid4().hex[:6]}.part")
                try:
                    shutil.copyfile(path, part)          # behind: a video of 1 GB froze the window
                    part.replace(dest)
                    return True
                except OSError:
                    part.unlink(missing_ok=True)
                    return False
            self._bg(work, lambda ok: self.done.emit("save", ok is True, self._t["file_saved" if ok is True else "file_unavailable"]),
                     self._transfers)
        self.fetchFile(file, copy)

    @Slot("QVariantMap")
    def copyImage(self, file):
        """« Copier l'image »: the original fetched, put on the clipboard as a picture (and as its file, for
        Dolphin)."""
        from PySide6.QtCore import QMimeData  # noqa: PLC0415
        from PySide6.QtGui import QGuiApplication, QImage  # noqa: PLC0415
        file = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(file).items()}

        def put(path):
            image = QImage(path) if path else QImage()
            if image.isNull():
                self.done.emit("copy", False, self._t["file_unavailable"])
                return
            mime = QMimeData()
            mime.setImageData(image)
            mime.setUrls([QUrl.fromLocalFile(path)])
            QGuiApplication.clipboard().setMimeData(mime)
            self.done.emit("copy", True, self._t["image_copied"])
        self.fetchFile(file, put)

    fileReady = Signal(str, str)      # a file of the chat now on this computer: its id, its local address

    @Slot("QVariantMap")
    def fetchForView(self, file):
        """The original of a picture, for the viewer (fileReady)."""
        file = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(file).items()}
        self.fetchFile(file, lambda path: self.fileReady.emit(str(file.get("id")), QUrl.fromLocalFile(path).toString()) if path else None)

    def fetchFile(self, file, then):
        local = file.get("local") or ""
        if local:
            then(QUrl(local).toLocalFile())
            return
        talk = self._talk
        guest = str(file.get("id") or "").startswith("gf:")
        if talk is None or not file.get("id") or not (file.get("path") or guest):
            then("")
            return
        folder = system.CACHE / "meet-files" / re.sub(r"[^A-Za-z0-9._-]", "_", str(file["id"]))
        target = folder / Path(str(file.get("name") or "file")).name
        if target.exists() and target.stat().st_size == int(file.get("size") or target.stat().st_size):
            then(str(target))
            return

        waiting = self._fetching.setdefault(str(target), [])
        waiting.append(then)
        if len(waiting) > 1:                         # on its way already (a second click): both get it
            return

        def work():
            if guest:                                # a guest's file: from Meet's app (GuestFileController)
                url = richtext.guest_file_url(talk.server, str(file["id"]))
            else:
                url = f"{talk.server}/remote.php/dav/files/{urllib.parse.quote(talk.user)}/{urllib.parse.quote(str(file['path']).lstrip('/'))}"
            return str(target) if talk.download(url, target) == 200 else ""

        def got(path):
            for call in self._fetching.pop(str(target), []):
                call(path if isinstance(path, str) else "")
        self._bg(work, got, self._transfers)

    gifReady = Signal(str)            # a GIF of Giphy now in the cache (its id)
    gifsFound = Signal(str, "QVariantList")   # term, [{id, title, url}]
    previewReady = Signal(str)        # a link's preview now known (its address)
    cardReady = Signal(int)           # the cards of a webhook's message now known (its id)
    sendToWanted = Signal("QVariantMap", str)    # « Envoyer vers… » on a message: {id, plain, name}, the place
    sendToLoaded = Signal(str, "QVariantList")   # what a place offers: lists, calendars, folders, boards, columns
    sentTo = Signal(bool, str, str)              # created?, the message (or why not), the link to open it

    @Slot(str, bool, result=str)
    def gif(self, gif_id, small):
        """A Giphy GIF (through the cloud's integration_giphy: Giphy never sees this computer) as a local file
        to animate, "" while it comes (gifReady): small for the picker, else the one of the chat."""
        gif_id = "".join(ch for ch in gif_id if ch.isalnum())
        if not gif_id:
            return ""
        version = "fixed_width_small" if small else "downsized"
        path = system.CACHE / "meet-gifs" / f"{gif_id}-{version}.gif"
        if path.exists():
            return QUrl.fromLocalFile(str(path)).toString()
        talk = self._talk
        if talk is None or path.name in self._gifs_loading:
            return ""
        self._gifs_loading.add(path.name)

        def work():
            status, data = talk._call(f"{talk.server}/index.php/apps/integration_giphy/gif/{gif_id}?preferredVersion={version}",
                                      headers={"Accept": "image/*"}, timeout=30)
            if status != 200 or not data:
                return False
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return True

        def then(ok):
            self._gifs_loading.discard(path.name)
            if ok is True:
                self.gifReady.emit(gif_id)
        self._bg(work, then)
        return ""

    @Slot(str)
    def searchGifs(self, term):
        """GIFs for `term` (the trending ones when empty), through the cloud: gifsFound(term, entries)."""
        talk = self._talk
        if talk is None:
            return
        term = term.strip()

        def work():
            if term:
                return talk._req("GET", "/ocs/v2.php/apps/integration_giphy/api/v1/gifs/search", query={"term": term, "limit": 24})
            return talk._req("GET", "/ocs/v2.php/apps/integration_giphy/api/v1/gifs/trending", query={"limit": 24})

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            entries = data.get("entries") if status == 200 and isinstance(data, dict) else None
            if entries is None:
                self.gifsFound.emit(term, [])
                if status not in (200, 0):
                    self.done.emit("gif", False, self._t["gifs_unavailable"])
                return
            found = []
            for e in entries:
                url = str(e.get("resourceUrl") or "")
                gid = giphy_id(url)
                if gid:
                    found.append({"id": gid, "title": str(e.get("title") or ""), "url": url})
            self.gifsFound.emit(term, found)
        self._bg(work, then)

    @Slot(int, result="QVariantMap")
    def card(self, message_id):
        """The cards (Discord embeds) a webhook posted with this message, ready to draw: {html: its own text,
        embeds: [{color, author, authorIcon, title, url, html, fields: [{name, html, inline}], thumbnail, image,
        footer, footerIcon, time}]}; {} while they come (cardReady) or when there are none. Asked by many at once."""
        if message_id <= 0:
            return {}
        if message_id in self._cards:
            return self._cards[message_id] or {}
        if self._room and self._talk:
            self._cards[message_id] = None
            self._card_wait[message_id] = self._room.get("token") or ""
            self._card_timer.start()
        return {}

    def _ask_cards(self):
        talk, waiting, self._card_wait = self._talk, self._card_wait, {}
        if talk is None:
            return
        by_room = {}
        for mid, token in waiting.items():
            by_room.setdefault(token, []).append(mid)
        me = talk.user
        for token, ids in by_room.items():
            for start in range(0, len(ids), 200):
                chunk = ids[start:start + 200]

                def work(chunk=chunk, token=token):
                    return talk.message_cards(token, chunk)

                def then(result, chunk=chunk, token=token):
                    status, data = result if isinstance(result, tuple) else (0, None)
                    found = data.get("cards") if status == 200 and isinstance(data, dict) and isinstance(data.get("cards"), dict) else {}
                    if status == 200 and self._store:
                        self._store.put_cards(token, {mid: found.get(str(mid)) if isinstance(found.get(str(mid)), dict) else {} for mid in chunk})
                    for mid in chunk:
                        raw = found.get(str(mid))
                        if status == 0:
                            self._cards.pop(mid, None)       # offline: asked again later
                            continue
                        self._cards[mid] = _card_view(raw, mid, me) if isinstance(raw, dict) else {}
                        if self._cards[mid]:
                            self.cardReady.emit(mid)
                self._bg(work, then)

    @Slot(str, result="QVariantMap")
    def preview(self, url):
        """The preview of a link (the cloud's references: its title, text and picture; a page of our cloud as
        the cloud names it), {} while it comes (previewReady) or when there is none."""
        if not url.startswith(("http://", "https://")):
            return {}
        if url in self._previews:
            return self._previews[url] or {}
        kept = self._store.preview(url) if self._store else None
        if kept is not None:
            self._previews[url] = kept
            return kept
        talk = self._talk
        if talk is None:
            return {}
        self._previews[url] = None

        def work():
            return talk._req("GET", "/ocs/v2.php/references/resolve", query={"reference": url})

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 0:
                self._previews.pop(url, None)            # offline: asked again later
                return
            ref = (data.get("references") or {}).get(url) if status == 200 and isinstance(data, dict) else None
            view = _preview_view(url, ref, talk.server)
            if status == 200 and self._store:
                self._store.put_previews({url: view})
            if view:
                self._previews[url] = view
                self.previewReady.emit(url)
        self._bg(work, then)
        return {}

    @Slot(str)
    def openInCloud(self, file_id):
        if file_id:
            cloud.open_url(cloud.cloud_link(f"/f/{file_id}"))

    # ---- the conversation itself -------------------------------------------------------------------------
    def _room_action(self, call, what, apply=None, reload=True, token="", undo=None):
        """A change of a conversation (the open one, or `token`): shown at once, only it undone if the cloud refuses."""
        token, talk = token or self._current, self._talk
        if not token or talk is None:
            return
        hold = None
        if apply:
            hold = self._hold(token, apply)
            self.changed.emit()
            self.roomChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if hold:
                self._held_done(hold, status in (200, 201, 202))
            if status in (200, 201, 202):
                if reload:
                    self._reload_room(token)
                    self.refresh()
                return
            if hold:
                self.changed.emit()
            if undo and token == self._current:
                undo()
            if hold or undo:
                self.roomChanged.emit()
            # the cloud's own words when it gives some (a password too weak for its policy)
            data = result[1] if isinstance(result, tuple) and len(result) > 1 else None
            said = data.get("message") if isinstance(data, dict) and isinstance(data.get("message"), str) else ""
            self.done.emit(what, False, self._t["offline_action"] if status == 0 else said or self._t["room_action_failed"])
        self._bg(lambda: call(talk, token), then, self._changes)

    @Slot(bool)
    @Slot(bool, str)
    def setFavorite(self, on, token=""):
        self._room_action(lambda t, k: t.favorite(k, on), "favorite", lambda r: r.update({"isFavorite": on}), False, token)

    @Slot(bool)
    @Slot(bool, str)
    def setArchived(self, on, token=""):
        self._room_action(lambda t, k: t.archive(k, on), "archive", lambda r: r.update({"isArchived": on}), False, token)

    @Slot(int)
    @Slot(int, str)
    def setNotify(self, level, token=""):
        self._room_action(lambda t, k: t.notify_level(k, level), "notify",
                          lambda r: r.update({"notificationLevel": level}), False, token)

    @Slot(str)
    def rename(self, name):
        if name.strip():
            self._room_action(lambda t, k: t.rename(k, name.strip()), "rename",
                              lambda r: r.update({"displayName": name.strip(), "name": name.strip()}))

    @Slot(str)
    def setDescription(self, text):
        self._room_action(lambda t, k: t.set_description(k, text), "description", lambda r: r.update({"description": text}))

    @Slot(bool)
    def setPublic(self, on):
        self._room_action(lambda t, k: t.make_public(k, on), "public",
                          lambda r: r.update({"type": api.PUBLIC if on else api.GROUP}))

    @Slot(bool)
    def setLobby(self, on):
        self._room_action(lambda t, k: t.set_lobby(k, on), "lobby", lambda r: r.update({"lobbyState": 1 if on else 0}))

    @Slot(bool)
    def setReadOnly(self, on):
        self._room_action(lambda t, k: t.set_read_only(k, on), "readonly", lambda r: r.update({"readOnly": 1 if on else 0}))

    @Slot(str)
    def setPassword(self, password):
        self._room_action(lambda t, k: t.set_password(k, password), "password",
                          lambda r: r.update({"hasPassword": bool(password)}))

    @Slot(int)
    def setExpiration(self, seconds):
        self._room_action(lambda t, k: t.set_message_expiration(k, seconds), "expiration",
                          lambda r: r.update({"messageExpiration": seconds}))

    @Slot(int, bool)
    def setModerator(self, attendee, on):
        self._room_action(lambda t, k: t.set_moderator(k, attendee, on), "moderator")

    @Slot(int)
    def removeParticipant(self, attendee):
        back = self._without(attendee)
        self._room_action(lambda t, k: t.remove_participant(k, attendee), "remove_participant", undo=back)

    def _without(self, attendee):
        """Someone out of the list at once; what puts them back if the cloud refuses."""
        gone = [p for p in self._participants if int(p.get("attendeeId") or 0) == attendee]
        self._participants = [p for p in self._participants if int(p.get("attendeeId") or 0) != attendee]
        self.roomChanged.emit()

        def back():
            here = {int(p.get("attendeeId") or 0) for p in self._participants}
            self._participants = self._participants + [p for p in gone if int(p.get("attendeeId") or 0) not in here]
            self.roomChanged.emit()
        return back

    @Slot(str, str)
    def addParticipant(self, new, source):
        self._room_action(lambda t, k: t.add_participant(k, new, source), "add_participant")

    @Property(bool, notify=addingChanged)
    def adding(self):
        return self._adding

    @Slot("QVariantList")
    def addParticipants(self, people):
        """The people chosen in AddPeople, once confirmed: added one after the other, the dialog waits (adding),
        then a toast names them; those the cloud refused are named in the problem."""
        token, talk = self._current, self._talk
        people = [p for p in (people or []) if isinstance(p, dict) and p.get("id")]
        if not token or talk is None or not people or self._adding:
            return
        self._adding = True
        self.addingChanged.emit()

        def work():
            ok, failed = [], []
            for p in people:
                status, _data = talk.add_participant(token, p["id"], p.get("source") or "users")
                (ok if status in (200, 201) else failed).append(p.get("name") or p["id"])
            return ok, failed

        def then(result):
            self._adding = False
            self.addingChanged.emit()
            ok, failed = result if isinstance(result, tuple) else ([], [p.get("name") or p["id"] for p in people])
            if ok and token == self._current:
                self._reload_room(token)
                self.refresh()
            if failed:
                self.done.emit("add_participant", False, self._t["add_failed"].replace("%1", ", ".join(failed)))
            if ok:
                self.done.emit("add_participant", True, self._t["added"].replace("%1", ", ".join(ok)))
        self._bg(work, then)

    # ---- the settings of the open conversation (ConversationSettings.qml) -----------------------------------
    @Slot(bool)
    def setNotifyCalls(self, on):
        self._room_action(lambda t, k: t.notify_calls(k, on), "notify",
                          lambda r: r.update({"notificationCalls": 1 if on else 0}), False)

    @Slot(bool)
    def setImportant(self, on):
        self._room_action(lambda t, k: t.set_important(k, on), "important", lambda r: r.update({"isImportant": on}), False)

    @Slot(bool)
    def setSensitive(self, on):
        self._room_action(lambda t, k: t.set_sensitive(k, on), "sensitive", lambda r: r.update({"isSensitive": on}), False)

    @Slot(int)
    def setListable(self, scope):
        self._room_action(lambda t, k: t.set_listable(k, scope), "listable", lambda r: r.update({"listable": scope}))

    @Slot(bool)
    def setMentionModerators(self, on):
        self._room_action(lambda t, k: t.set_mention_permissions(k, on), "mentions",
                          lambda r: r.update({"mentionPermissions": 1 if on else 0}))

    @Slot(int)
    def setDefaultPermissions(self, permissions):
        """What everyone may do (0: Talk's own default, everything). Custom permissions of a person are reset."""
        self._room_action(lambda t, k: t.set_permissions(k, "default", permissions), "permissions",
                          lambda r: r.update({"defaultPermissions": permissions}))

    @Slot(int, str, int)
    def setAttendeePermissions(self, attendee, method, permissions):
        """One person: set (their own permissions), add or remove some (a call: the Custom bit is set by Talk)."""
        p = next((p for p in self._participants if int(p.get("attendeeId") or 0) == attendee), None)
        if p is None:
            return
        before = {k: p.get(k) for k in ("permissions", "attendeePermissions")}
        if method == "set":
            p["permissions"] = p["attendeePermissions"] = permissions | 1
        self.roomChanged.emit()
        self._room_action(lambda t, k: t.set_attendee_permissions(k, attendee, method, permissions), "permissions",
                          undo=lambda: p.update(before))

    @Slot(int)
    def makeOwner(self, attendee):
        self._room_action(lambda t, k: t.set_moderator(k, attendee, True, owner=True), "moderator")

    @Slot(bool)
    def setPreserved(self, on):
        def flag(r):
            r["attributes"] = (int(r.get("attributes") or 0) | 2) if on else (int(r.get("attributes") or 0) & ~2)
        self._room_action(lambda t, k: t.preserve(k, on), "preserve", flag)

    @Slot()
    def clearHistory(self):
        token = self._current

        def call(t, k):
            result = t.clear_history(k)
            if result[0] in (200, 202):
                self._ran.emit(lambda: self._history_cleared(token, 0))
            return result
        self._room_action(call, "clear_history")

    def _history_cleared(self, token, until):
        """Every message before `until` (0: all) gone, here and in the store; what waits to be sent stays."""
        if self._store:
            with self._store.lock:
                if until:
                    self._store.db.execute("DELETE FROM messages WHERE token = ? AND id < ?", (token, until))
                else:
                    self._store.db.execute("DELETE FROM messages WHERE token = ?", (token,))
        if token == self._current:
            keep = [r["_raw"] for r in self.model.rows if r["id"] and r.get("_raw") and until and int(r["id"]) >= until]
            self.model.reset(self._rows(keep, pending=self._waiting(token)))
            self._older_done.add(token)
            self._shared = {"loaded": False, "kinds": []}
            self.sharedChanged.emit()
            self._files = {"token": "", "loaded": False, "items": [], "more": {}}
            self.filesChanged.emit()

    # the picture of the conversation: an emoji on a colour, a picture of this computer, or none
    @Slot(str, str)
    def setAvatarEmoji(self, emoji, color):
        self._room_action(lambda t, k: t.avatar_emoji(k, emoji, color.lstrip("#") or None), "avatar")

    @Slot(str)
    def setAvatarFile(self, url):
        """Any picture Qt reads (Talk only takes PNG and JPEG): its centre in a square of 512 px, in PNG."""
        local = QUrl(url).toLocalFile() if url.startswith("file:") else url
        talk, token = self._talk, self._current
        if not local or talk is None or not token:
            return

        def work():
            from PySide6.QtGui import QImage  # noqa: PLC0415
            image = QImage(local)
            if image.isNull():
                return (415, None)
            side = min(image.width(), image.height())
            image = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
            if side > 512:
                image = image.scaled(512, 512, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            out = system.DATA / f"meet-avatar-{uuid.uuid4().hex[:8]}.png"
            image.save(str(out), "PNG")
            try:
                return talk.upload_avatar(token, str(out))
            finally:
                out.unlink(missing_ok=True)

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201):
                self._reload_room(token)
                self.refresh()
            else:
                self.done.emit("avatar", False, self._t["avatar_unreadable"] if status == 415
                               else self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(work, then)

    @Slot()
    def removeAvatar(self):
        self._room_action(lambda t, k: t.delete_avatar(k), "avatar")

    # e-mail guests: their invitation again, a CSV of addresses
    @Slot(int)
    def resendInvitations(self, attendee):
        self._act(lambda t, k: t.resend_invitations(k, attendee or None), "resend", reload_extras=False,
                  ok_message=self._t["invitations_sent"])

    @Slot(str, bool)
    def importEmails(self, url, test_run):
        local = QUrl(url).toLocalFile() if url.startswith("file:") else url
        talk, token = self._talk, self._current
        if not local or talk is None or not token:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            data = data if isinstance(data, dict) else {}
            out = {"ok": status == 200, "testRun": test_run, "file": url, "invites": int(data.get("invites") or 0),
                   "duplicates": int(data.get("duplicates") or 0), "invalid": int(data.get("invalid") or 0),
                   "message": data.get("message") or (self._t["offline_action"] if status == 0 else
                                                      self._t["csv_failed"] if status != 200 else "")}
            self.emailsImported.emit(out)
            if status == 200 and not test_run:
                self._reload_room(token)
        self._bg(lambda: talk.import_emails(token, local, test_run), then)

    # bots
    @js_property(notify=settingsChanged)
    def roomSettings(self):
        return self._settings

    @Slot()
    def loadRoomSettings(self):
        talk, token = self._talk, self._current
        moderator = int(self._room.get("participantType") or 0) in (api.OWNER, api.MODERATOR)
        if talk is None or not token or not moderator or not talk.has("bots-v1"):
            return

        def then(result):
            if isinstance(result, Exception) or token != self._current:
                return
            status, bots = result
            lang = self.app.lang
            rows = [{"id": int(b.get("id") or 0), "name": b.get("name") or "", "description": b.get("description") or "",
                     "state": int(b.get("state") or 0)} for b in bots] if status == 200 else []
            # the call summary comes in many languages: the user's first (its description names it)
            names = {"fr": "Français", "en": "English", "de": "Deutsch"}
            mine = names.get(lang, "")
            for b in rows:
                b["mine"] = bool(mine) and f"({mine}" in b["description"]
            rows.sort(key=lambda b: (not b["mine"], b["state"] == 0, b["name"].lower()))
            self._settings = {"bots": rows, "loaded": True}
            self.settingsChanged.emit()
        self._bg(lambda: talk.bots(token), then)

    @Slot(int, bool)
    def setBot(self, bot_id, on):
        def put(state):
            self._settings = dict(self._settings, bots=[dict(b, state=state) if b["id"] == bot_id else b
                                                        for b in self._settings["bots"]])
            self.settingsChanged.emit()
        before = next((b["state"] for b in self._settings["bots"] if b["id"] == bot_id), 0)
        put(1 if on else 0)
        self._act(lambda t, k: t.set_bot(k, bot_id, on), "bot", reload_extras=False, undo=lambda: put(before))

    # ---- « Envoyer vers… » (as Meet web's meet-sendto.js): a task, a note, a Kanban card, an event ---------------
    @js_property(notify=roomChanged)
    def sendTargets(self):
        """The places the account has: task and event always (the calendar of the cloud), note with Notes, card with
        Deck (the Kanban)."""
        talk = self._talk
        if talk is None:
            return []
        out = ["task"]
        if talk.has_app("notes"):
            out.append("note")
        if talk.has_app("deck"):
            out.append("card")
        return out + ["event"]

    @Slot("QVariantMap", str)
    def askSendTo(self, message, target):
        self.sendToWanted.emit(message, target)

    @Slot(result="QVariantMap")
    def sendToMemory(self):
        try:
            data = json.loads(self.app.pref("sendto") or "{}")
        except (TypeError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def _send_remember(self, **patch):
        data = self.sendToMemory()
        data.update(patch)
        self.app.setPref("sendto", json.dumps(data))

    @Slot(str)
    def sendToLoad(self, what):
        """What a place offers, then sendToLoaded(what, [{value, text}]): task (lists), event (calendars), note
        (folders in use), card (boards). A list of tasks or a calendar the account lacks is offered as « new »."""
        talk = self._talk
        if talk is None:
            return

        def work():
            if what in ("task", "event"):
                cals = talk.calendars()
                if cals is None:
                    return None
                mine = [{"value": c["href"], "text": c["name"]} for c in cals if c["tasks" if what == "task" else "events"]]
                return mine or [{"value": "new", "text": self._t["st_new_list" if what == "task" else "st_new_cal"]}]
            if what == "note":
                cats = talk.notes_categories()
                return None if cats is None else [{"value": c, "text": c} for c in cats]
            if what == "card":
                boards = talk.deck_boards()
                return None if boards is None else [{"value": str(b["id"]), "text": b["title"]} for b in boards]
            return []

        def then(result):
            if isinstance(result, Exception) or result is None:
                self.sendToLoaded.emit(what + ":failed", [])
            else:
                self.sendToLoaded.emit(what, result)
        self._bg(work, then)

    @Slot(str)
    def sendToStacks(self, board):
        talk = self._talk
        if talk is None or not board:
            return

        def then(result):
            ok = not isinstance(result, Exception) and result is not None
            self.sendToLoaded.emit("stacks:" + board if ok else "stacks:failed",
                                   [{"value": str(x["id"]), "text": x["title"]} for x in result] if ok else [])
        self._bg(lambda: talk.deck_stacks(board), then)

    @staticmethod
    def _ics(text):
        return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")

    @staticmethod
    def _fold(line):
        """An iCalendar line folded at 75 octets (RFC 5545)."""
        out, cur, size = [], "", 0
        for ch in line:
            n = len(ch.encode("utf-8"))
            if size + n > (74 if out else 75):
                out.append(cur)
                cur, size = "", 0
            cur += ch
            size += n
        out.append(cur)
        return "\r\n ".join(out)

    @staticmethod
    def _utc(date, clock):
        """A local day and time (YYYY-MM-DD, HH:MM) as an iCalendar UTC time."""
        local = datetime.datetime.strptime(f"{date} {clock}", "%Y-%m-%d %H:%M").astimezone()
        return local.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    @Slot("QVariantMap")
    def sendTo(self, form):
        """Create what the dialog holds: {target, title, text, withLink, messageId, author, list, due, dueTime,
        folder, board, stack, cardDue, calendar, date, start, end, allDay}. Then sentTo(ok, message, url)."""
        form = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(form).items()}
        talk, token = self._talk, self._current
        if talk is None or not token:
            return
        target = form.get("target") or "task"
        title = str(form.get("title") or "").strip()[:255]
        body = str(form.get("text") or "").strip()
        room = (self._room or {}).get("name") or "Meet"
        if (self._room or {}).get("type") == api.NOTE_TO_SELF:
            room = self._t["note_to_self"] if "note_to_self" in self._t else room
        link = f"{talk.server}/call/{token}#message_{int(form.get('messageId') or 0)}"
        source = self._t["st_from"].replace("%1", str(form.get("author") or "")).replace("%2", room)
        details = ((body + "\n\n") if body else "") + source + "\n" + link if form.get("withLink") else body
        t = self._t
        tz = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        def calendar(kind, href):
            if href != "new":
                return href
            return talk.make_calendar(kind, t["st_list_name" if kind == "task" else "st_cal_name"])

        def work():
            if target in ("task", "event"):
                href = calendar(target, str(form.get("list" if target == "task" else "calendar") or ""))
                if not href:
                    return False, t["st_failed"].replace("%1", t["offline_action"]), ""
                uid = uuid.uuid4().hex + "-meet"
                lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Orneos//Meet//FR",
                         "BEGIN:VTODO" if target == "task" else "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{tz}", f"CREATED:{tz}",
                         "SUMMARY:" + self._ics(title)]
                if target == "task":
                    lines.append("STATUS:NEEDS-ACTION")
                    due = str(form.get("due") or "")
                    if re.match(r"^\d{4}-\d{2}-\d{2}$", due):
                        clock = str(form.get("dueTime") or "")
                        lines.append("DUE:" + self._utc(due, clock) if re.match(r"^\d{2}:\d{2}$", clock) else "DUE;VALUE=DATE:" + due.replace("-", ""))
                else:
                    day = str(form.get("date") or "")
                    if form.get("allDay"):
                        nxt = (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat()
                        lines += ["DTSTART;VALUE=DATE:" + day.replace("-", ""), "DTEND;VALUE=DATE:" + nxt.replace("-", "")]
                    else:
                        begin, finish = str(form.get("start") or "09:00"), str(form.get("end") or "10:00")
                        # 23:00 → 00:30: it ends the next day
                        last = (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat() if finish < begin else day
                        lines += ["DTSTART:" + self._utc(day, begin), "DTEND:" + self._utc(last, finish)]
                if details:
                    lines.append("DESCRIPTION:" + self._ics(details))
                if form.get("withLink"):
                    lines.append("URL:" + link)
                lines += ["END:VTODO" if target == "task" else "END:VEVENT", "END:VCALENDAR"]
                status = talk.put_ics(href, uid, "\r\n".join(self._fold(x) for x in lines) + "\r\n")
                if status not in (200, 201, 204):
                    return False, t["st_failed"].replace("%1", t["offline_action"] if status == 0 else str(status)), ""
                uri = href.rstrip("/").rsplit("/", 1)[-1]
                if target == "task":
                    return True, href, f"{talk.server}/index.php/apps/tasks/#/calendars/{urllib.parse.quote(uri)}/tasks/{uid}.ics"
                return True, href, f"{talk.server}/index.php/apps/calendar/timeGridDay/{form.get('date')}"
            if target == "note":
                folder = str(form.get("folder") or "").strip().strip("/")
                content = f"# {title}\n\n" + (f"{body}\n\n" if body else "") + (f"[{source}]({link})\n" if form.get("withLink") else "")
                status, note = talk.create_note(re.sub(r"[\\/]", "-", title)[:100], content, folder)
                if status == 404:
                    return False, t["st_none_note"], ""
                if status != 200 or not isinstance(note, dict):
                    return False, t["st_failed"].replace("%1", t["offline_action"] if status == 0 else str(status)), ""
                return True, folder, f"{talk.server}/index.php/apps/notes/note/{note.get('id')}"
            board, stack = str(form.get("board") or ""), str(form.get("stack") or "")
            due = str(form.get("cardDue") or "")
            duedate = ""
            if re.match(r"^\d{4}-\d{2}-\d{2}$", due):
                duedate = datetime.datetime.strptime(due + " 18:00", "%Y-%m-%d %H:%M").astimezone().isoformat()
            status, card = talk.deck_card(board, stack, title, details, duedate)
            if status != 200 or not isinstance(card, dict):
                return False, t["st_failed"].replace("%1", t["offline_action"] if status == 0 else str(status)), ""
            return True, board + ":" + stack, f"{talk.server}/index.php/apps/kanban/board/{board}/card/{card.get('id')}"

        def then(result):
            if isinstance(result, Exception):
                self.sentTo.emit(False, t["st_failed"].replace("%1", t["offline_action"]), "")
                return
            ok, where, url = result
            if not ok:
                self.sentTo.emit(False, where, "")
                return
            if target == "task":
                self._send_remember(target=target, task=where)
            elif target == "event":
                self._send_remember(target=target, event=where)
            elif target == "note":
                self._send_remember(target=target, folder=where)
            else:
                b, _, st = where.partition(":")
                self._send_remember(target=target, board=b, stack=st)
            label = str(form.get("whereLabel") or "")
            self.sentTo.emit(True, t["st_done_" + target].replace("%1", label), url)
        self._bg(work, then)

    @Property(bool, notify=changed)
    def canTag(self):
        return bool(self._talk and self._talk.has("conversation-tags"))

    # tags: the account's, to sort its conversations (the list filters by one)
    @js_property(notify=tagsChanged)
    def tags(self):
        counts = {}
        for r in self._rooms:
            if not r.get("isArchived"):
                for t in r.get("tagIds") or []:
                    counts[str(t)] = counts.get(str(t), 0) + 1
        return [dict(t, count=counts.get(t["id"], 0)) for t in self._tags]

    @Slot()
    def loadTags(self):
        talk = self._talk
        if talk is None:
            return
        self._last_tags = time.time()

        def then(result):
            if isinstance(result, Exception) or talk is not self._talk:
                return
            status, tags = result
            if status == 200:
                self._tags = [{"id": str(t.get("id")), "name": t.get("name") or ""} for t in tags
                              if t.get("type", "custom") == "custom"]
                self.tagsChanged.emit()
        self._bg(talk.tags, then)

    def _put_tags(self, token, ids):
        hold = self._hold(token, lambda r: r.update({"tagIds": list(ids)}))
        self.changed.emit()
        self.roomChanged.emit()
        self.tagsChanged.emit()
        talk = self._talk

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            self._held_done(hold, status in (200, 201))
            if status not in (200, 201):
                self.changed.emit()
                self.roomChanged.emit()
                self.tagsChanged.emit()
                self.done.emit("tags", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.set_room_tags(token, ids), then, self._changes)

    @Slot(str, bool)
    def setTag(self, tag_id, on):
        """The open conversation gets the tag, or loses it."""
        token = self._current
        ids = [str(t) for t in self._room.get("tagIds") or [] if str(t) != tag_id] + ([tag_id] if on else [])
        if token and self._talk:
            self._put_tags(token, ids)

    @Slot(str)
    def createTag(self, name):
        """A new tag, given to the open conversation at once."""
        name, talk, token = name.strip(), self._talk, self._current
        if not name or talk is None:
            return

        def then(result):
            status, tag = result if isinstance(result, tuple) else (0, None)
            if status in (200, 201) and isinstance(tag, dict) and tag.get("id"):
                self._tags.append({"id": str(tag["id"]), "name": tag.get("name") or name})
                self.tagsChanged.emit()
                if token:
                    self._put_tags(token, [str(t) for t in next((r.get("tagIds") or [] for r in self._rooms
                                                                 if r["token"] == token), [])] + [str(tag["id"])])
            else:
                self.done.emit("tags", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.create_tag(name), then)

    @Slot(str, str)
    def renameTag(self, tag_id, name):
        talk = self._talk
        if not name.strip() or talk is None:
            return
        before = next((t["name"] for t in self._tags if t["id"] == tag_id), "")
        self._tags = [dict(t, name=name.strip()) if t["id"] == tag_id else t for t in self._tags]
        self.tagsChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status not in (200, 201):
                self._tags = [dict(t, name=before) if t["id"] == tag_id else t for t in self._tags]
                self.tagsChanged.emit()
                self.done.emit("tags", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.rename_tag(tag_id, name.strip()), then, self._changes)

    @Slot(str)
    def deleteTag(self, tag_id):
        talk = self._talk
        if talk is None:
            return
        tags = self._tags
        self._tags = [t for t in self._tags if t["id"] != tag_id]
        holds = [self._hold(r["token"], lambda r: r.update({"tagIds": [t for t in r.get("tagIds") or [] if str(t) != tag_id]}))
                 for r in list(self._rooms) if tag_id in [str(t) for t in r.get("tagIds") or []]]
        if self._filter == "tag:" + tag_id:
            self.setFilter("all")

        def shown():
            self.tagsChanged.emit()
            self.changed.emit()
            self.roomChanged.emit()
        shown()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            ok = status in (200, 201, 204, 404)
            for hold in holds:
                self._held_done(hold, ok)
            if not ok:
                self._tags = tags
                shown()
                self.done.emit("tags", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.delete_tag(tag_id), then, self._changes)

    # what was shared: pictures and videos, files, voice messages, polls, places, the rest
    SHARED = ("media", "file", "voice", "audio", "poll", "location", "deckcard", "recording", "other")

    @js_property(notify=sharedChanged)
    def shared(self):
        return self._shared

    @Slot()
    @Slot(str)
    def loadShared(self, kind=""):
        """The last 20 of each kind (kind empty), or up to 200 of one."""
        talk, token = self._talk, self._current
        if talk is None or not token or (not kind and self._shared_loading == token):
            return
        if not kind:
            self._shared_loading = token
        me = talk.user

        def item(m):
            parts = richtext.render(m, me)
            return {"id": int(m.get("id") or 0), "name": m.get("actorDisplayName") or "", "time": int(m.get("timestamp") or 0),
                    "files": parts["files"], "poll": parts["poll"], "location": parts["location"],
                    "plain": parts["plain"][:200]}

        def work():
            if kind:
                status, data = talk.shared_items(token, kind, 200)
                items = list(data.values()) if isinstance(data, dict) else data if isinstance(data, list) else []
                return status, {kind: items}
            return talk.shared_items(token, "", 20)

        def then(result):
            if not kind and self._shared_loading == token:
                self._shared_loading = ""
            if isinstance(result, Exception) or token != self._current:
                return
            status, data = result
            if status != 200 or not isinstance(data, dict):
                self._shared = dict(self._shared, loaded=True, failed=True)
                self.sharedChanged.emit()
                return
            out = dict(self._shared) if kind else {}
            for name, items in data.items():
                items = list(items.values()) if isinstance(items, dict) else items or []
                rows = sorted((item(m) for m in items if isinstance(m, dict)), key=lambda r: -r["id"])
                out[name] = rows
                out[name + "_all"] = bool(kind) or len(rows) < 20
            out["kinds"] = [k for k in self.SHARED if out.get(k)]
            out["loaded"], out["failed"] = True, False
            self._shared = out
            self.sharedChanged.emit()
        self._bg(work, then)

    # ---- the tab « Fichiers »: everything shared, every kind, older ones on demand ----------------------
    SHARED_PAGE = 200

    @js_property(notify=filesChanged)
    def files(self):
        """{loaded, failed, items: [{id, kind, name, actorId, time, files, poll, location, plain}], more: {kind: bool}}"""
        return self._files

    def _shared_item(self, m, kind, me):
        parts = richtext.render(m, me)
        return {"id": int(m.get("id") or 0), "kind": kind, "name": m.get("actorDisplayName") or "",
                "actorId": m.get("actorId") or "", "time": int(m.get("timestamp") or 0),
                "files": parts["files"], "poll": parts["poll"], "location": parts["location"],
                "plain": parts["plain"][:300]}

    @Slot()
    def loadFiles(self):
        """Every kind the overview names, a page of each (Talk: 200 at most per call)."""
        talk, token = self._talk, self._current
        if talk is None or not token or (self._files.get("token") == token and self._files.get("loading")):
            return
        self._files = dict(self._files, token=token, loading=True)
        self.filesChanged.emit()                  # the bar runs (FilesPane), also over files already shown
        me, page = talk.user, self.SHARED_PAGE

        def work():
            status, overview = talk.shared_items(token, "", 20)
            if status != 200 or not isinstance(overview, dict):
                return status, None
            out = {}
            for kind, items in overview.items():
                if kind not in self.SHARED or not items:
                    continue
                st, data = talk.shared_items(token, kind, page)
                if st == 200:
                    out[kind] = list(data.values()) if isinstance(data, dict) else data if isinstance(data, list) else []
            return 200, out

        def then(result):
            if isinstance(result, Exception) or token != self._current:
                if self._files.get("token") == token:
                    self._files = dict(self._files, loading=False)
                    self.filesChanged.emit()
                return
            status, data = result
            if status != 200 or data is None:
                self._files = {"token": token, "loaded": True, "failed": True, "items": [], "more": {}}
                self.filesChanged.emit()
                return
            items, more = [], {}
            for kind, rows in data.items():
                items += [self._shared_item(m, kind, me) for m in rows if isinstance(m, dict)]
                more[kind] = len(rows) >= page
            items.sort(key=lambda r: -r["id"])
            self._files = {"token": token, "loaded": True, "failed": False, "items": items, "more": more}
            self.filesChanged.emit()
        self._bg(work, then)

    @Slot(str)
    def loadMoreFiles(self, kind):
        """The next page of one kind, older than the oldest shown (kind empty: every kind that has more)."""
        talk, token = self._talk, self._current
        if talk is None or not token or self._files.get("token") != token:
            return
        kinds = [kind] if kind else [k for k, v in self._files.get("more", {}).items() if v]
        oldest = {k: min([r["id"] for r in self._files["items"] if r["kind"] == k] or [0]) for k in kinds}
        me, page = talk.user, self.SHARED_PAGE
        self._files = dict(self._files, loadingMore=True)
        self.filesChanged.emit()

        def work():
            out = {}
            for k in kinds:
                st, data = talk.shared_items(token, k, page, before=oldest[k])
                if st == 200:
                    out[k] = list(data.values()) if isinstance(data, dict) else data if isinstance(data, list) else []
            return out

        def then(data):
            if self._files.get("token") == token:
                self._files = dict(self._files, loadingMore=False)
                self.filesChanged.emit()
            if isinstance(data, Exception) or token != self._current or self._files.get("token") != token:
                return
            known = {r["id"] for r in self._files["items"]}
            items, more = list(self._files["items"]), dict(self._files.get("more", {}))
            for k, rows in data.items():
                items += [self._shared_item(m, k, me) for m in rows if isinstance(m, dict) and int(m.get("id") or 0) not in known]
                more[k] = len(rows) >= page
            items.sort(key=lambda r: -r["id"])
            self._files = dict(self._files, items=items, more=more)
            self.filesChanged.emit()
        self._bg(work, then)

    @Slot()
    @Slot(str)
    def leaveRoom(self, token=""):
        self._quit_room(token or self._current, lambda talk, token: talk.leave_room(token), "leave", "leave_failed")

    @Slot()
    @Slot(str)
    def deleteRoom(self, token=""):
        self._quit_room(token or self._current, lambda talk, token: talk.delete_room(token), "delete_room", "room_action_failed")

    def _quit_room(self, token, call, what, failed):
        """Left or deleted: out of the list at once; its messages and its draft stay here until the cloud agrees."""
        talk = self._talk
        if not token or talk is None:
            return
        gone = [r for r in self._rooms if r["token"] == token]
        hold = self._hold(token, None)
        self._rooms = [r for r in self._rooms if r["token"] != token]
        if token == self._current:
            self._close_room()
        self.changed.emit()
        self._publish_badge()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            ok = status in (200, 201, 202, 404)
            self._held_done(hold, ok)
            if ok:
                if self._store:
                    self._store.forget_room(token)
                return
            if not any(r["token"] == token for r in self._rooms):
                self._rooms = sorted(self._rooms + gone, key=lambda r: -int(r.get("lastActivity") or 0))
            self.changed.emit()
            self._publish_badge()
            self.done.emit(what, False, self._t["offline_action"] if status == 0 else self._t[failed])
        self._bg(lambda: call(talk, token), then, self._changes)

    # ---- new conversations, people -----------------------------------------------------------------------
    @Slot(str)
    def searchPeople(self, text):
        """People to write to or invite: accounts of the cloud (groups, teams) and Plume's contacts (email)."""
        self._people_query = text
        talk = self._talk
        if talk is None:
            return
        query = text.strip()
        token = self._current or "new"

        def work():
            out, seen = [], set()
            status, found = talk.autocomplete(query, "call", token) if query else (200, [])
            for p in found if isinstance(found, list) else []:
                source = p.get("source") or "users"
                key = (source, p.get("id"))
                if key in seen or (source == "users" and p.get("id") == talk.user):
                    continue
                seen.add(key)
                out.append({"id": p.get("id") or "", "source": source, "name": p.get("label") or p.get("id") or "",
                            "sub": p.get("subline") or p.get("shareWithDisplayNameUnique") or "",
                            "avatar": f"image://meet/user/{urllib.parse.quote(p.get('id') or '')}" if source == "users" else "",
                            "status": (p.get("status") or {}).get("status", "") if isinstance(p.get("status"), dict) else ""})
            for c in self._contacts(query):
                key = ("emails", c["email"])
                if key not in seen and not any(o["sub"] == c["email"] for o in out):
                    seen.add(key)
                    out.append({"id": c["email"], "source": "emails", "name": c["name"] or c["email"],
                                "sub": c["email"], "avatar": "", "status": ""})
            return out[:20]

        def then(result):
            if isinstance(result, Exception) or text != self._people_query:
                return
            self._people, self._people_for = result, query
            self.peopleChanged.emit()
        self._bg(work, then)

    @staticmethod
    def _contacts(query):
        """Plume's contacts (read-only copy of the address book), by name or email."""
        if len(query) < 2:
            return []
        db = system.CACHE / "plume.db"
        if not db.exists():
            return []
        try:
            con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
            con.create_function("has", 2, lambda text, word: word in links.fold(text))
            try:
                rows = con.execute("SELECT name, emails FROM contacts WHERE has(name, ?) OR has(emails, ?) LIMIT 12",
                                   (links.fold(query), links.fold(query))).fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            return []
        out = []
        for name, emails in rows:
            try:
                addresses = json.loads(emails or "[]")
            except json.JSONDecodeError:
                addresses = []
            for e in addresses[:2]:
                email = e.get("email") if isinstance(e, dict) else str(e)
                if email:
                    out.append({"name": name or "", "email": email})
        return out

    @Slot(str, str, "QVariantList", bool)
    def create(self, kind, name, invites, public=False):
        """kind: "one" (invites[0] is a user id) | "group" (name, the people to add) | "note" (note to self)."""
        talk = self._talk
        if talk is None:
            return

        def work():
            if kind == "one":
                return talk.create_room(api.ONE_TO_ONE, invite=invites[0]["id"]), []
            if kind == "note":
                return talk.create_room(api.NOTE_TO_SELF, name=name), []
            status, room = talk.create_room(api.PUBLIC if public else api.GROUP, name=name)
            failed = []
            if status in (200, 201) and isinstance(room, dict):
                for p in invites:
                    st, _ = talk.add_participant(room["token"], p["id"], p.get("source") or "users")
                    if st not in (200, 201):
                        failed.append(p.get("name") or p["id"])
            return (status, room), failed

        def then(result):
            if isinstance(result, Exception):
                result = ((0, None), [])
            (status, room), failed = result
            hook, self._after_create = self._after_create, None
            if status not in (200, 201) or not isinstance(room, dict):
                self._private_wait = None
                self.done.emit("create", False, self._t["offline_action"] if status == 0 else self._t["create_failed"])
                return
            if not any(r["token"] == room["token"] for r in self._rooms):
                self._rooms.insert(0, room)
            self.changed.emit()
            self.open(room["token"])
            if hook:
                hook(room["token"])
            self.done.emit("created", True, self._t["some_not_added"].replace("%1", ", ".join(failed)) if failed else "")
            self.refresh()
        self._bg(work, then)

    @Slot(str)
    def openWith(self, user_id):
        """The one-to-one with someone (--to=USER, « Discuter » from a contact): opened, made if needed."""
        for r in self._rooms:
            if r.get("type") == api.ONE_TO_ONE and r.get("name") == user_id:
                self.open(r["token"])
                return
        self.create("one", "", [{"id": user_id, "source": "users"}], False)

    @Slot(str, str, bool)
    def openWithAddress(self, address, name, video):
        """« Discuter » / « Visio » from Contacts or Courrier: the account of the cloud that has this address (its
        one-to-one), else a conversation open by link that invites the address (Talk mails the link)."""
        talk = self._talk
        address = address.strip().lower()
        if talk is None or "@" not in address:
            return
        # the conversation already made for this address (not one more at each click), while it exists
        known_room = self._store.meta("invite:" + address) if self._store else ""
        if known_room and any(r["token"] == known_room for r in self._rooms):
            self.open(known_room)
            if video:
                self.meetingReady.emit(known_room)
            return

        def work():
            status, found = talk.autocomplete(address, "call", "new")
            if status != 200:                 # not known whether they have an account: no conversation by link instead
                return "failed", status
            for p in found if isinstance(found, list) else []:
                if (p.get("source") or "users") != "users":
                    continue
                known = {str(p.get(k) or "").lower() for k in ("id", "label", "subline", "shareWithDisplayNameUnique")}
                if address in known or (address.endswith("@orneos.eu") and address.split("@")[0] == str(p.get("id")).lower()):
                    return "user", p.get("id")
            status, room = talk.create_room(api.PUBLIC, name=(name or address)[:250])
            if status not in (200, 201) or not isinstance(room, dict):
                return "failed", status
            st, _ = talk.add_participant(room["token"], address, "emails")
            return "room", (room, st in (200, 201))

        def then(result):
            kind, value = result if isinstance(result, tuple) else ("failed", 0)
            if kind == "user":
                for r in self._rooms:
                    if r.get("type") == api.ONE_TO_ONE and r.get("name") == value:
                        self.open(r["token"])
                        if video:
                            self.meetingReady.emit(r["token"])
                        return
                self._after_create = (lambda token: self.meetingReady.emit(token)) if video else None
                self.create("one", "", [{"id": value, "source": "users"}], False)
                return
            if kind == "room":
                room, invited = value
                if self._store:
                    self._store.set_meta("invite:" + address, room["token"])
                self._rooms.insert(0, room)
                self.changed.emit()
                self.open(room["token"])
                self.done.emit("invite", True, self._t["invited_by_mail"].replace("%1", address) if invited
                               else self._t["some_not_added"].replace("%1", address))
                if video:
                    self.meetingReady.emit(room["token"])
                self.refresh()
                return
            self.done.emit("create", False, self._t["offline_action"] if value == 0 else self._t["create_failed"])
        self._bg(work, then)

    # ---- polls -------------------------------------------------------------------------------------------
    @Slot(str, "QVariantList", bool, bool)
    def createPoll(self, question, options, multiple, anonymous):
        talk, token = self._talk, self._current
        options = [str(o).strip() for o in options if str(o).strip()]
        if talk is None or not token or not question.strip() or len(options) < 2:
            return

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status not in (200, 201):
                self.givenBack.emit("poll", token, {"question": question.strip(), "options": options, "multiple": multiple,
                                                    "anonymous": anonymous})
                self.done.emit("poll", False, self._t["offline_action"] if status == 0 else self._t["poll_failed"])
        self._bg(lambda: talk.create_poll(token, question.strip(), options, multiple, anonymous), then)

    @Slot(str, result="QVariantMap")
    def poll(self, poll_id):
        return self._polls.get(poll_id, {})

    @Slot(str)
    def loadPoll(self, poll_id):
        talk, token = self._talk, self._current
        if talk is None or not token:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200 and isinstance(data, dict):
                self._got_poll(poll_id, data)
        self._bg(lambda: talk.poll(token, poll_id), then)

    def _got_poll(self, poll_id, data):
        if data != self._polls.get(poll_id):
            self._polls[poll_id] = data
            self.pollChanged.emit(poll_id)

    @Slot(str, "QVariantList")
    def vote(self, poll_id, option_ids):
        """Our vote (or another one instead of it, none: taken back): ticked at once, the counts follow."""
        talk, token = self._talk, self._current
        if talk is None or not token:
            return
        chosen = [int(o) for o in option_ids]
        before = self._polls.get(poll_id)
        if before:
            self._got_poll(poll_id, dict(before, votedSelf=chosen, voting=True))

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200 and isinstance(data, dict):
                self._got_poll(poll_id, data)
                return
            if before:
                self._got_poll(poll_id, before)
            self.done.emit("vote", False, self._t["offline_action"] if status == 0 else self._t["vote_failed"])
        self._bg(lambda: talk.vote(token, poll_id, chosen), then, self._changes)

    @Slot(str)
    def closePoll(self, poll_id):
        talk, token = self._talk, self._current
        if talk is None or not token:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200 and isinstance(data, dict):
                self._got_poll(poll_id, data)
            else:
                self.done.emit("poll", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.close_poll(token, poll_id), then, self._changes)

    # ---- search ------------------------------------------------------------------------------------------
    @Slot(str)
    def searchMessages(self, term):
        talk, token = self._talk, self._current
        if not term.strip() or not token:
            self.searchDone.emit([], term, True)
            return

        def then(result):
            status, entries = result if isinstance(result, tuple) else (0, [])
            out = []
            for e in entries if isinstance(entries, list) else []:
                attrs = e.get("attributes") or {}
                out.append({"title": e.get("title") or "", "text": e.get("subline") or "",
                            "id": int(attrs.get("messageId") or 0), "time": 0})
            if token == self._current:
                self.searchDone.emit(out, term, status == 200)
        self._bg(lambda: talk.search(token, term.strip()), then)

    @Slot(int)
    def jumpTo(self, message_id):
        """A message far up (a search result, a link): the messages around it replace the list."""
        talk, token, gen = self._talk, self._current, self._gen
        if self.model.find(str(message_id)) >= 0:
            self.jumped.emit(message_id)
            return

        def then(result):
            status, messages = result if isinstance(result, tuple) else (0, None)
            if gen != self._gen or status != 200 or not isinstance(messages, list):
                return
            messages.sort(key=lambda m: int(m["id"]))
            newest = self._store.last_id(token) if self._store else 0
            shown = max([int(m["id"]) for m in messages] or [0])
            self._take_cards(token, messages)
            self.model.reset(self._rows(messages))
            self._older_done.discard(token)
            self._set_detached(bool(newest) and shown < newest)
            self.jumped.emit(message_id)
        def work():
            result = talk.context(token, message_id)
            if isinstance(result, tuple) and result[0] == 200 and isinstance(result[1], list):
                self._fetch_cards(talk, token, result[1])
            return result
        self._bg(work, then)

    # ---- recording of a call (Talk's recording server films it, the file goes to the Drive of who started it) ----
    def patch_room(self, token, fields):
        """Fields of a conversation changed by the signaling (the state of the recording): here at once."""
        if self._room and self._room.get("token") == token:
            self._room.update(fields)
            self.roomChanged.emit()
        for r in self._rooms:
            if r["token"] == token:
                r.update(fields)

    def _recording(self, token, call, state, ok_text=""):
        talk = self._talk
        if talk is None or not token:
            return
        before = next((int(r.get("callRecording") or 0) for r in self._rooms if r["token"] == token),
                      int(self._room.get("callRecording") or 0) if self._room.get("token") == token else 0)
        self.patch_room(token, {"callRecording": state})

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201):
                if ok_text:
                    self.done.emit("recording", True, ok_text)
                if state == 0:
                    self.watchRecordings(token)
                return
            self.patch_room(token, {"callRecording": before})
            self.done.emit("recording", False, self._t["offline_action"] if status == 0 else self._t["recording_failed"])
        self._bg(lambda: call(talk, token), then)

    @Slot(str, int)
    def startRecording(self, token, status):
        """status 1: video, 2: audio only. « Starting » (3/4) until the recorder films (the signaling says so)."""
        self._recording(token, lambda t, k: t.start_recording(k, status), 3 if status == 1 else 4)

    @Slot(str)
    def stopRecording(self, token):
        state = next((int(r.get("callRecording") or 0) for r in self._rooms if r["token"] == token),
                     int(self._room.get("callRecording") or 0) if self._room.get("token") == token else 0)
        # stopped before the recorder filmed: nothing is kept; otherwise the file comes (shared by itself, or a card)
        said = self._t["recording_cancelled"] if state in (3, 4) else \
            self._t["recording_stopped_auto"] if self.recordingAutoshare == 1 else self._t["recording_stopped"]
        self._recording(token, lambda t, k: t.stop_recording(k), 0, said)

    @Slot(str)
    def watchRecordings(self, token):
        """The file of a recording comes a little after « Stop » (the recorder uploads it): its card looked for again
        meanwhile, as the web does (20 s to ~7 min)."""
        for delay in (20, 45, 90, 150, 240, 400):
            QTimer.singleShot(delay * 1000, lambda token=token: token == self._current and self._load_extras(token))

    # « Partager mes enregistrements dans la conversation »: the preference of Meet web (the cloud shares the file
    # itself, for every app); -1 while unknown, or when the account has no Meet web (the switch is not shown)
    @Property(int, notify=autoshareChanged)
    def recordingAutoshare(self):
        return getattr(self, "_autoshare", -1)

    @Slot()
    def loadAutoshare(self):
        talk = self._talk
        if talk is None or not talk.has("recording-v1") or not talk.config("call", "recording", False):
            return

        def then(result):
            status, value = result if isinstance(result, tuple) else (0, None)
            self._autoshare = (1 if value == "yes" else 0) if status == 200 else -1
            self.autoshareChanged.emit()
        self._bg(lambda: talk.meet_pref("recording-autoshare"), then)

    @Slot(bool)
    def setAutoshare(self, on):
        talk, before = self._talk, self.recordingAutoshare
        if talk is None or before < 0:
            return
        self._autoshare = 1 if on else 0
        self.autoshareChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status != 200:
                self._autoshare = before
                self.autoshareChanged.emit()
                self.done.emit("autoshare", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.set_meet_pref("recording-autoshare", "yes" if on else "no"), then)

    @Slot(int, int)
    def recordingAction(self, notice_id, index):
        """« Partager dans la conversation » or « Ignorer » of a recording ready: the cloud's own action."""
        talk, token = self._talk, self._current
        notice = next((n for n in self._extras.get("recordings") or [] if n.get("id") == notice_id), None)
        if talk is None or notice is None or not (0 <= index < len(notice.get("actions") or [])):
            return
        action = notice["actions"][index]
        self._extras = dict(self._extras, recordings=[n for n in self._extras["recordings"] if n.get("id") != notice_id])
        self.extrasChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201):
                if action.get("primary"):
                    self.done.emit("recording", True, self._t["recording_shared"])
                return
            if token == self._current:
                self._extras = dict(self._extras, recordings=[notice] + list(self._extras.get("recordings") or []))
                self.extrasChanged.emit()
            self.done.emit("recording", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.notification_action(action["link"], action["type"]), then)

    # ---- around the open conversation: pinned message, scheduled ones, bans, breakout rooms, threads ------
    @js_property(notify=extrasChanged)
    def extras(self):
        return self._extras

    def _load_extras(self, token):
        talk, room = self._talk, dict(self._room)
        if talk is None or not token:
            return
        moderator = int(room.get("participantType") or 0) in (api.OWNER, api.MODERATOR, api.GUEST_MODERATOR)
        pinned = int(room.get("lastPinnedId") or 0)
        if pinned and pinned == int(room.get("hiddenPinnedId") or 0):
            pinned = 0

        i = self.model.find(str(pinned)) if pinned else -1
        shown = self.model.rows[i]["_raw"] if i >= 0 else None      # read here: the model is the UI thread's

        def listed(result):
            status, items = result
            return items if status == 200 and isinstance(items, list) else []

        def work():
            out = {"pinned": {}, "scheduled": [], "bans": [], "breakout": [], "threads": [], "recordings": []}
            if pinned:
                raw = shown
                if raw is None:
                    status, around = talk.context(token, pinned, limit=1)
                    raw = next((m for m in around or [] if int(m.get("id") or 0) == pinned), None) \
                        if status == 200 and isinstance(around, list) else None
                if raw:
                    parts = richtext.render(raw, talk.user)
                    out["pinned"] = {"id": pinned, "name": raw.get("actorDisplayName") or "",
                                     "text": (parts["plain"] or (parts["files"][0]["name"] if parts["files"] else ""))[:300]}
            if room.get("hasScheduledMessages") and talk.has("scheduled-messages"):
                items = listed(talk.scheduled(token))
                out["scheduled"] = [{"id": str(m.get("id")), "text": m.get("message") or "", "at": int(m.get("sendAt") or 0),
                                     "silent": bool(m.get("silent"))} for m in items]
                out["scheduled"].sort(key=lambda m: m["at"])
            if moderator and talk.has("ban-v1"):
                items = listed(talk.bans(token))
                out["bans"] = [{"id": int(b.get("id") or 0), "name": b.get("bannedDisplayName") or b.get("bannedActorId") or "",
                                "note": b.get("internalNote") or "", "time": int(b.get("bannedTime") or 0)} for b in items]
            if int(room.get("breakoutRoomMode") or 0) and room.get("objectType") != "room":
                items = listed(talk.breakout_rooms(token))
                out["breakout"] = [{"token": b.get("token"), "name": b.get("displayName") or "",
                                    "hasCall": bool(b.get("hasCall")),
                                    "assistance": int(b.get("breakoutRoomStatus") or 0) == 2} for b in items]
            # a recording of this conversation ready (Talk tells its organiser only): share it here, or let it be
            if talk.has("recording-v1"):
                try:
                    out["recordings"] = talk.recording_notices(token)[1]
                except Exception:  # noqa: BLE001 (the bell's app missing: nothing to show)
                    out["recordings"] = []
            if talk.has("threads"):
                items = listed(talk.threads(token, 50))       # Talk refuses more (400)
                me = talk.user
                for t in items:
                    thread = t.get("thread") if isinstance(t.get("thread"), dict) else t
                    first = t.get("first") if isinstance(t.get("first"), dict) else {}
                    last = t.get("last") if isinstance(t.get("last"), dict) else {}
                    out["threads"].append({"id": int(thread.get("id") or 0), "title": thread.get("title") or "",
                                           "replies": int(thread.get("numReplies") or 0),
                                           "activity": int(thread.get("lastActivity") or 0),
                                           # for the threads' panel: who started it, the last word, ours or not
                                           "author": first.get("actorDisplayName") or "",
                                           "mine": first.get("actorType") == "users" and first.get("actorId") == me,
                                           "lastAuthor": last.get("actorDisplayName") or "" if last else "",
                                           "lastText": _thread_line(last, me) if last else "",
                                           "followed": isinstance(t.get("attendee"), dict)
                                           and int(t["attendee"].get("notificationLevel") or 0) != api.NOTIFY_NEVER})
            return out

        def then(result):
            if isinstance(result, Exception) or token != self._current:
                return
            self._extras = result
            self.extrasChanged.emit()
        self._bg(work, then)

    def _act(self, call, what, reload_extras=True, ok_message="", undo=None):
        """A change around the open conversation; undo: what puts back what was shown at once, if the cloud refuses."""
        token, talk = self._current, self._talk
        if not token or talk is None:
            return

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201, 202):
                if ok_message:
                    self.done.emit(what, True, ok_message)
                if reload_extras and token == self._current:
                    self._reload_room(token)
                return
            if undo and token == self._current:
                undo()
            self.done.emit(what, False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: call(talk, token), then, self._changes)

    def _extra(self, name, value):
        """One of the lists around the conversation changed at once; what puts it back as it was."""
        before = self._extras[name]

        def put(v):
            self._extras = dict(self._extras, **{name: v})
            self.extrasChanged.emit()
        put(value)
        return lambda: put(before)

    # pinned
    @Slot(int, bool)
    def pin(self, message_id, on):
        undo = None
        if on:
            row = self._find_row(message_id)
            if row:
                text = row["plain"] or (row["files"][0]["name"] if row["files"] else "")
                undo = self._extra("pinned", {"id": message_id, "name": row["name"], "text": text[:300]})
        elif self._extras["pinned"].get("id") == message_id:
            undo = self._extra("pinned", {})
        self._act(lambda t, k: t.pin(k, message_id, on), "pin", undo=undo)

    @Slot(int)
    def hidePin(self, message_id):
        self._act(lambda t, k: t.hide_pin(k, message_id), "pin", reload_extras=False, undo=self._extra("pinned", {}))

    @Slot()
    @Slot(str)
    def markUnread(self, token=""):
        token = token or self._current
        if not token or self._talk is None:
            return
        self._room_action(lambda t, k: t.mark_unread(k), "unread",
                          lambda r: r.update({"unreadMessages": max(1, int(r.get("unreadMessages") or 0))}), False, token)
        self._publish_badge()
        if token == self._current:
            self._close_room()

    @Slot(int)
    def setLobbyTimer(self, timestamp):
        """The lobby closes the conversation until then (0: until a moderator opens it)."""
        self._room_action(lambda t, k: t.set_lobby(k, True, timestamp), "lobby",
                          lambda r: r.update({"lobbyState": 1, "lobbyTimer": timestamp}))

    # bans
    @Slot(int, str)
    def ban(self, attendee, note):
        p = next((p for p in self._participants if int(p.get("attendeeId") or 0) == attendee), None)
        if p is None:
            return
        back = self._without(attendee)
        self._act(lambda t, k: t.ban(k, p.get("actorType") or "users", p.get("actorId") or "", note), "ban", undo=back,
                  ok_message=self._t["banned"].replace("%1", p.get("displayName") or ""))

    @Slot(int)
    def unban(self, ban_id):
        undo = self._extra("bans", [b for b in self._extras["bans"] if b["id"] != ban_id])
        self._act(lambda t, k: t.unban(k, ban_id), "unban", undo=undo)

    # scheduled messages
    @Slot(str, int, bool)
    def scheduleMessage(self, text, at, silent=False):
        talk, token = self._talk, self._current
        text = text.strip()
        if not text or talk is None or not token:
            return
        if not talk.has("scheduled-messages"):
            self.done.emit("schedule", False, self._t["schedule_unavailable"])
            return
        tmp = {"id": "tmp:" + uuid.uuid4().hex[:8], "text": text, "at": int(at), "silent": silent}
        self._extras = dict(self._extras, scheduled=sorted(self._extras["scheduled"] + [tmp], key=lambda m: m["at"]))
        self.extrasChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status not in (200, 201):
                if token == self._current:
                    self._extra("scheduled", [m for m in self._extras["scheduled"] if m["id"] != tmp["id"]])
                self.givenBack.emit("schedule", token, {"text": text})
                self.done.emit("schedule", False, self._t["offline_action"] if status == 0 else self._t["schedule_failed"])
                return
            self.done.emit("schedule", True, self._t["scheduled"].replace("%1", self.app.when(int(at))))
            if token == self._current:
                self._reload_room(token)
        self._bg(lambda: talk.schedule(token, text, at, 0, silent), then)

    @Slot(str, str, int)
    def editScheduled(self, message_id, text, at):
        m = next((m for m in self._extras["scheduled"] if m["id"] == message_id), {})
        items = [dict(m, text=text, at=at) if m["id"] == message_id else m for m in self._extras["scheduled"]]
        undo = self._extra("scheduled", sorted(items, key=lambda m: m["at"]))
        token = self._current

        def back():
            undo()
            self.givenBack.emit("scheduled", token, {"id": message_id, "text": text, "at": at})
        self._act(lambda t, k: t.edit_scheduled(k, message_id, text, at, bool(m.get("silent"))), "schedule", undo=back)

    @Slot(str)
    def deleteScheduled(self, message_id):
        undo = self._extra("scheduled", [m for m in self._extras["scheduled"] if m["id"] != message_id])
        self._act(lambda t, k: t.delete_scheduled(k, message_id), "schedule", undo=undo)

    @Slot(str)
    def sendScheduledNow(self, message_id):
        m = next((m for m in self._extras["scheduled"] if m["id"] == message_id), None)
        talk, token = self._talk, self._current
        if not m or talk is None or not token:
            return
        self._extras = dict(self._extras, scheduled=[x for x in self._extras["scheduled"] if x["id"] != message_id])
        self.extrasChanged.emit()

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201, 202, 204):           # sent now only once the cloud will not send it
                if token == self._current:
                    self.send(m["text"], 0, m.get("silent", False))
                elif self._store:
                    self._store.queue(token, m["text"], 0, m.get("silent", False))
                    self._send_next(token)
                return
            if token == self._current:
                self._reload_room(token)
            self.done.emit("schedule", False, self._t["offline_action"] if status == 0 else self._t["room_action_failed"])
        self._bg(lambda: talk.delete_scheduled(token, message_id), then)

    # breakout rooms (moderators set them up; everyone moves between them)
    @Slot(int, int)
    def configureBreakout(self, mode, amount):
        self._act(lambda t, k: t.configure_breakout(k, mode, amount), "breakout",
                  ok_message=self._t["breakout_ready"])

    @Slot(bool)
    def startBreakout(self, on):
        self._act(lambda t, k: t.start_breakout(k, on), "breakout")

    @Slot()
    def removeBreakout(self):
        self._act(lambda t, k: t.remove_breakout(k), "breakout")

    @Slot(str)
    def broadcast(self, text):
        if text.strip():
            self._act(lambda t, k: t.broadcast(k, text.strip()), "broadcast", reload_extras=False,
                      ok_message=self._t["broadcast_sent"])

    @Slot(bool)
    def askAssistance(self, on):
        self._act(lambda t, k: t.ask_assistance(k, on), "assistance",
                  ok_message=self._t["assistance_asked"] if on else "")

    @Slot(str, result=str)
    def switchBreakout(self, target):
        """Free mode: go to another breakout room (the call follows, Calls.switch)."""
        parent = self._room.get("objectId") if self._room.get("objectType") == "room" else self._current
        talk = self._talk
        if talk is None or not parent:
            return ""

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200:
                self.open(target)
            else:
                self.done.emit("breakout", False, self._t["room_action_failed"])
        self._bg(lambda: talk.switch_breakout(parent, target), then)
        return target

    # threads (Talk 25: `threads`)
    @Property(QObject, constant=True)
    def threadMessages(self):
        return self.thread_model

    @js_property(notify=extrasChanged)
    def thread(self):
        return self._thread

    threadsChanged = Signal()

    @js_property(notify=threadsChanged)
    def followedThreads(self):
        """The threads followed in every conversation, the most recent first: {token, room, id, title, who, text,
        replies, activity}."""
        return self._followed

    @Slot()
    def loadThreads(self):
        talk = self._talk
        if talk is None or not talk.has("threads"):
            return

        def then(result):
            status, items = result if isinstance(result, tuple) else (0, [])
            if status != 200:
                return
            names = {r["token"]: r.get("displayName") or r.get("name") or "" for r in self._rooms}
            out = []
            for t in items:
                thread = t.get("thread") if isinstance(t.get("thread"), dict) else {}
                last = t.get("last") if isinstance(t.get("last"), dict) else (t.get("first") or {})
                token, tid = thread.get("roomToken") or "", int(thread.get("id") or 0)
                if not token or not tid:
                    continue
                text, who = "", ""
                if last:
                    text = richtext.render(last, talk.user)["plain"].replace("\n", " ")[:160]
                    who = self._t["you"] if last.get("actorId") == talk.user and last.get("actorType") == "users" \
                        else (last.get("actorDisplayName") or "")
                out.append({"token": token, "room": names.get(token, ""), "id": tid,
                            "title": thread.get("title") or text[:60], "who": who, "text": text,
                            "replies": int(thread.get("numReplies") or 0),
                            "activity": int(thread.get("lastActivity") or 0)})
            out.sort(key=lambda x: -x["activity"])
            self._followed = out
            self.threadsChanged.emit()
        self._bg(lambda: talk.subscribed_threads(100), then)

    @Slot(int, str)
    def openThread(self, thread_id, title):
        talk, token = self._talk, self._current
        self._thread = {"id": thread_id, "title": title, "token": token, "loading": bool(talk and thread_id), "failed": False,
                        "older": False}
        self.thread_model.reset([])
        self.extrasChanged.emit()
        if talk is not None and thread_id:
            self._read_thread()

    def _read_thread(self):
        """The last answers of the open thread (« Réessayer » when they did not come)."""
        talk, thread = self._talk, self._thread
        token, thread_id = thread.get("token"), thread.get("id")
        if talk is None or not thread_id:
            return
        thread.update({"loading": True, "failed": False})
        self.extrasChanged.emit()

        def then(result):
            if self._thread is not thread:
                return
            status, messages = result if isinstance(result, tuple) else (0, [])
            thread.update({"loading": False, "failed": status not in (200, 304), "older": len(messages) >= 100})
            self.extrasChanged.emit()
            if thread["failed"]:
                return
            messages = sorted([m for m in messages if m.get("systemMessage") not in UPDATES], key=lambda m: int(m["id"]))
            self._show_thread(token, thread_id, messages)
        self._bg(lambda: talk.messages(token, 0, future=False, limit=100, thread=thread_id), then)

    def _show_thread(self, token, thread_id, messages):
        # the thread's first message may be older than the 100 last of the thread: it is in the list anyway
        first = next((r["_raw"] for r in self.model.rows if r["id"] == thread_id), None)
        if first and not any(int(m["id"]) == thread_id for m in messages):
            messages.insert(0, first)
        rows, previous = [], None
        for m in messages:
            row = self._row(m, previous)
            rows.append(row)
            previous = row
        for p in self._waiting(token, thread_id):          # ours, still to be sent
            row = self._pending_row(p, previous)
            rows.append(row)
            previous = row
        self.thread_model.reset(rows)

    @Slot()
    def retryThread(self):
        self._read_thread()

    @Slot()
    def loadOlderThread(self):
        """The answers before those shown."""
        talk, thread = self._talk, self._thread
        token, thread_id = thread.get("token"), thread.get("id")
        before = min((r["id"] for r in self.thread_model.rows if r["id"] and r["id"] != thread_id), default=0)
        if talk is None or not before or not thread.get("older") or thread.get("loading"):
            return
        thread["loading"] = True
        self.extrasChanged.emit()

        def then(result):
            if self._thread is not thread:
                return
            status, messages = result if isinstance(result, tuple) else (0, [])
            thread["loading"] = False
            if status in (200, 304):
                thread["older"] = len(messages) >= 100
                raws = {int(r["_raw"]["id"]): r["_raw"] for r in self.thread_model.rows if r["id"]}
                raws.update({int(m["id"]): m for m in messages if m.get("systemMessage") not in UPDATES})
                self._show_thread(token, thread_id, [raws[k] for k in sorted(raws)])
            self.extrasChanged.emit()
        self._bg(lambda: talk.messages(token, before, future=False, limit=100, thread=thread_id), then)

    @Slot()
    def closeThread(self):
        self._thread = {}
        self.thread_model.reset([])
        self.extrasChanged.emit()

    @Slot(str)
    @Slot(str, int)
    def sendInThread(self, text, reply_to=0):
        """An answer in the open thread: shown at once, sent through the outbox like any other message."""
        thread, text = self._thread, text.strip()
        token = thread.get("token")
        if not text or not thread.get("id") or not self._store:
            return
        ref = self._store.queue(token, text, reply_to, thread=thread["id"])
        rows = self.thread_model.rows
        self.thread_model.append([self._pending_row({"ref": ref, "message": text, "replyTo": reply_to, "at": int(time.time())}, rows[-1] if rows else None)])
        self._send_next(token)

    @Slot(str, str)
    @Slot(str, str, bool)
    def startThread(self, title, text, open_it=False):
        """A new thread: its first message, with its title (Talk's threadTitle), shown at once in the chat and sent
        through the outbox; open_it: the thread opens beside once it is there."""
        token, text = self._current, text.strip()
        if not token or not text or not self._store:
            return
        if self._detached:
            self.toLatest()
        ref = self._store.queue(token, text, title=title.strip() or text[:60])
        self._open_thread = ref if open_it else ""
        self.model.append([self._pending_row({"ref": ref, "message": text, "at": int(time.time())},
                                             self.model.rows[-1] if self.model.rows else None)])
        self._send_next(token)

    @Slot(int, str)
    def threadFrom(self, message_id, title):
        """A thread about a message already sent: Talk only makes a thread with a new message (no thread can
        start from an old one), so its first message quotes that one and links to it; it opens beside."""
        row = next((r for r in self.model.rows if r["id"] == message_id), None)
        if row is None:
            return
        quote = "\n".join("> " + line for line in (row["plain"] or "").strip().splitlines()[:12])
        link = f"{self._talk.server}/call/{self._current}#message_{message_id}" if self._talk else ""
        text = f"{quote}\n\n[{row['name'] or self._t['app_name']}]({link})" if quote else f"[{self._t['app_name']}]({link})"
        self.startThread(title, text, True)

    # ---- the home of Meet: meetings to come, reminders, « Nouvelle réunion » ----------------------------
    @js_property(notify=homeChanged)
    def home(self):
        return self._home

    @js_property(notify=changed)
    def waiting(self):
        """What waits for the person, as the web's home: a mention, or an unread conversation of two (not archived, not
        the notes or Talk's news), mentions first, then the latest."""
        rows = [self._room_row(r) for r in self._rooms if not r.get("isArchived")
                and int(r.get("type") or 0) not in (api.CHANGELOG, api.NOTE_TO_SELF)
                and (r.get("unreadMention") or r.get("unreadMentionDirect")
                     or (int(r.get("type") or 0) == api.ONE_TO_ONE and int(r.get("unreadMessages") or 0) > 0))]
        rows.sort(key=lambda x: (not x["mention"], -x["activity"]))
        return rows

    @Slot(int, bool)
    def answerInvitation(self, invitation, accept):
        """An invitation from another cloud: accepted (its conversation comes in the list) or declined."""
        talk = self._talk
        if talk is None:
            return
        path = f"{api.BASE}/v1/federation/invitation/{int(invitation)}"

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status == 200:
                self.loadHome()
                self.refresh()
            else:
                self.done.emit("invitation", False, self._t["offline_action"])
        self._bg(lambda: talk._req("POST" if accept else "DELETE", path), then)

    @Slot()
    def loadHome(self):
        talk = self._talk
        if talk is None:
            return
        self._last_home = time.time()
        self.together.readMine()

        def work():
            out = {"events": [], "reminders": [], "calendars": self._home.get("calendars") or []}
            status, events = talk.upcoming_events()
            for e in events:
                out["events"].append({
                    "title": e.get("eventName") or e.get("roomDisplayName") or "", "start": int(e.get("start") or 0),
                    "end": int(e.get("end") or 0), "token": e.get("roomToken") or "", "room": e.get("roomDisplayName") or "",
                    "avatar": f"image://meet/room/{e.get('roomToken')}/{e.get('roomAvatarVersion', '')}" if e.get("roomToken") else "",
                    "active": int(e.get("roomActiveSince") or 0) > 0, "accepted": int(e.get("accepted") or 0),
                    "invited": int(e.get("invited") or 0), "description": (e.get("eventDescription") or "")[:200]})
            out["events"].sort(key=lambda e: e["start"])
            status, reminders = talk.upcoming_reminders()
            for r in reminders:
                parts = richtext.render(r, talk.user)
                out["reminders"].append({"token": r.get("roomToken") or "", "id": int(r.get("messageId") or 0),
                                         "name": r.get("actorDisplayName") or "", "text": parts["plain"][:160],
                                         "at": int(r.get("reminderTimestamp") or 0)})
            if not out["calendars"]:
                out["calendars"] = self._calendars(talk)
            # « Vos bots » (the gateways of Ornis's bots in Meet, as the web's home) and the invitations from other clouds
            status, gateways = talk._req("GET", "/ocs/v2.php/apps/orneos/api/v1/ornis/gateways")
            items = (gateways or {}).get("gateways") if isinstance(gateways, dict) else gateways
            out["bots"] = [{"name": g.get("botName") or "", "room": g.get("roomName") or "", "token": g.get("room") or "",
                            "face": g.get("face") or {}, "online": bool(g.get("online")), "busy": bool(g.get("busy")),
                            "waiting": bool(g.get("waiting")), "alive": bool(g.get("alive", True))}
                           for g in (items if isinstance(items, list) else []) if isinstance(g, dict)][:6]
            out["invitations"] = []
            if talk.has("federation-v1") and talk.config("federation", "enabled", False):
                status, invites = talk._req("GET", f"{api.BASE}/v1/federation/invitation")
                out["invitations"] = [{"id": int(i.get("id") or 0), "room": i.get("roomName") or "",
                                       "from": i.get("inviterDisplayName") or i.get("inviterCloudId") or "",
                                       "server": i.get("remoteServerUrl") or ""}
                                      for i in (invites if isinstance(invites, list) else []) if isinstance(i, dict) and int(i.get("state") or 0) == 0]
            return out

        def then(result):
            if isinstance(result, Exception) or talk is not self._talk:
                return
            self._home = result
            self.homeChanged.emit()
        self._bg(work, then)

    @staticmethod
    def _calendars(talk):
        """The calendars where a meeting can go: those of the account that take events and can be written."""
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" '
                'xmlns:cs="http://calendarserver.org/ns/" xmlns:oc="http://owncloud.org/ns"><d:prop><d:displayname/>'
                '<d:resourcetype/><c:supported-calendar-component-set/><oc:owner-principal/><d:current-user-privilege-set/>'
                '</d:prop></d:propfind>')
        status, raw = cloud.dav(talk.server, talk.user, talk.password,
                                f"/remote.php/dav/calendars/{urllib.parse.quote(talk.user)}/", "PROPFIND", body, "1")
        if status != 207 or not raw:
            return []
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            return []
        ns = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}
        out = []
        for resp in root.findall("d:response", ns):
            href = (resp.findtext("d:href", "", ns) or "").rstrip("/")
            prop = resp.find("d:propstat/d:prop", ns)
            if prop is None or prop.find("d:resourcetype/c:calendar", ns) is None:
                continue
            comps = [c.get("name") for c in prop.findall("c:supported-calendar-component-set/c:comp", ns)]
            if comps and "VEVENT" not in comps:
                continue
            privileges = ET.tostring(prop.find("d:current-user-privilege-set", ns) or ET.Element("x")).decode()
            if "write" not in privileges and "all" not in privileges:
                continue
            uri = href.rsplit("/", 1)[-1]
            out.append({"uri": uri, "name": prop.findtext("d:displayname", "", ns) or uri})
        out.sort(key=lambda c: (c["uri"] != "personal", c["name"].lower()))
        return out

    @Slot(str, int, int, str, str)
    def scheduleMeeting(self, calendar, start, end, title, description):
        """« Programmer une réunion »: an event in the calendar for the open conversation, everyone invited."""
        talk, token = self._talk, self._current
        if talk is None or not token:
            return
        calendar = calendar or ((self._home.get("calendars") or [{}])[0].get("uri") or "personal")

        def then(result):
            status = result[0] if isinstance(result, tuple) else 0
            if status in (200, 201):
                self.done.emit("meeting", True, self._t["meeting_scheduled"])
                self.loadHome()
            else:
                error = (result[1] or {}).get("error", "") if isinstance(result, tuple) and isinstance(result[1], dict) else ""
                self.done.emit("meeting", False, self._t["offline_action"] if status == 0
                               else self._t["meeting_no_email" if error == "email" else "meeting_failed"])
        self._bg(lambda: talk.schedule_meeting(token, calendar, start, end, title, description), then)

    @Slot(str, int, int, str, "QVariantList")
    def planMeeting(self, title, start, end, calendar, invites):
        """« Programmer une réunion » from the home: its conversation (open by link), the people, then the event
        in the calendar with everyone invited (Talk writes the link of the conversation in it)."""
        talk = self._talk
        if talk is None:
            return
        calendar = calendar or ((self._home.get("calendars") or [{}])[0].get("uri") or "personal")
        people = [{k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(p).items()} for p in invites]

        def work():
            status, room = talk.create_room(api.PUBLIC, name=title.strip() or self._t["meeting_default"])
            if status not in (200, 201) or not isinstance(room, dict):
                return status, None, ""
            for person in people:
                talk.add_participant(room["token"], person["id"], person.get("source") or "users")
            status, data = talk.schedule_meeting(room["token"], calendar, start, end, title.strip())
            return status, room, (data or {}).get("error", "") if isinstance(data, dict) else ""

        def then(result):
            status, room, error = result if isinstance(result, tuple) and len(result) == 3 else (0, None, "")
            if room is None:
                self.done.emit("meeting", False, self._t["offline_action"] if status == 0 else self._t["meeting_failed"])
                return
            if not any(r["token"] == room["token"] for r in self._rooms):
                self._rooms.insert(0, room)
            self.changed.emit()
            self.done.emit("meeting", status in (200, 201), self._t["meeting_scheduled"] if status in (200, 201)
                           else self._t["meeting_no_email" if error == "email" else "meeting_failed"])
            self.loadHome()
            self.refresh()
        self._bg(work, then)

    @Slot(str)
    def meetNow(self, name):
        """« Nouvelle réunion »: a conversation open by link, its call at once (the link to share is in it)."""
        talk = self._talk
        if talk is None:
            return

        def then(result):
            status, room = result if isinstance(result, tuple) else (0, None)
            if status not in (200, 201) or not isinstance(room, dict):
                self.done.emit("create", False, self._t["offline_action"] if status == 0 else self._t["create_failed"])
                return
            if not any(r["token"] == room["token"] for r in self._rooms):
                self._rooms.insert(0, room)
            self.changed.emit()
            self.open(room["token"])
            self.meetingReady.emit(room["token"])
            self.refresh()
        self._bg(lambda: talk.create_room(api.PUBLIC, name=name.strip() or self._t["meeting_default"]), then)

    # ---- voice messages ----------------------------------------------------------------------------------
    @Slot(str)
    @Slot(str, str)
    def sendVoice(self, path, token=""):
        """token: the conversation it was recorded in (another one may be open since)."""
        self._upload([path], voice=True, token=token)


def _bots_of(talk, token):
    """The conversation's Ornis bots as Meet shows them, or None when the cloud could not say (kept as they were)."""
    status, data = talk.room_bots(token)
    if status == 404:
        return []
    if status != 200 or not isinstance(data, dict):
        return None
    out = []
    for b in data.get("bots") or []:
        if not isinstance(b, dict) or not str(b.get("name") or "").strip():
            continue
        face = b.get("face") if isinstance(b.get("face"), dict) else None
        out.append({"name": str(b["name"]).strip(), "actorId": str(b.get("actorId") or ""), "face": face,
                    "online": bool(b.get("online")), "mayWake": bool(b.get("mayWake"))})
    return out


def _hook_row(h):
    """One webhook as Meet shows it; its picture through image://meet/hook/<id>/<version> (fetched with the account)."""
    if not isinstance(h, dict) or not str(h.get("name") or "").strip():
        return None
    hook_id = int(h.get("id") or 0)
    version = re.search(r"[?&]v=(\d+)", str(h.get("avatar") or ""))
    return {"id": hook_id, "name": str(h["name"]).strip(), "actorId": str(h.get("actorId") or ""),
            "avatar": f"image://meet/hook/{hook_id}/{version.group(1)}" if version else "",
            "url": str(h.get("url") or ""), "createdByName": str(h.get("createdByName") or h.get("createdBy") or ""),
            "createdAt": int(h.get("createdAt") or 0), "usedAt": int(h.get("usedAt") or 0), "uses": int(h.get("uses") or 0),
            "pending": False}


def _md(text, me):
    """Markdown of a card as the HTML of a message (links, bold, lists, code), with the colours of the view."""
    return richtext.render({"message": text or "", "messageParameters": {}, "markdown": True}, me, themed=True)["html"] if text else ""


def _preview_view(url, ref, server):
    """The preview of a link from the cloud's reference: {title, text, image, site}, {} when it has none."""
    og = ref.get("openGraphObject") if isinstance(ref, dict) else None
    if not isinstance(og, dict) or not (og.get("name") or og.get("description")):
        return {}
    thumb = str(og.get("thumb") or "")
    return {"title": str(og.get("name") or ""), "text": str(og.get("description") or "")[:240],
            "image": "image://meet/ref/" + urllib.parse.quote(thumb, safe="") if server and thumb.startswith(server) else "",
            "site": urllib.parse.urlsplit(url).hostname or ""}


def _card_view(raw, mid, me):
    embeds = []
    for n, e in enumerate((raw.get("embeds") or [])[:10]):
        if not isinstance(e, dict):
            continue
        pics = set(e.get("pictures") or [])
        pic = lambda slot, n=n: f"image://meet/card/{mid}/{n}-{slot}" if slot in pics else ""  # noqa: E731
        color = str(e.get("color") or "")
        embeds.append({
            "color": color if re.fullmatch(r"#[0-9A-Fa-f]{6}", color) else "",
            "author": str(e.get("author") or ""), "authorUrl": str(e.get("authorUrl") or ""), "authorIcon": pic("author"),
            "title": str(e.get("title") or ""), "url": str(e.get("url") or ""),
            "html": _md(str(e.get("description") or ""), me),
            "fields": [{"name": str(f.get("name") or ""), "html": _md(str(f.get("value") or ""), me), "inline": bool(f.get("inline"))}
                       for f in (e.get("fields") or [])[:25] if isinstance(f, dict)],
            "thumbnail": pic("thumbnail"), "image": pic("image"),
            "footer": str(e.get("footer") or ""), "footerIcon": pic("footer"), "time": int(e.get("timestamp") or 0),
        })
    if not embeds:
        return {}
    return {"html": _md(str(raw.get("content") or ""), me), "embeds": embeds}


def _hooks_of(talk, token):
    """The conversation's webhooks, or None when the cloud could not say (kept as they were). An older cloud: none."""
    status, data = talk.room_webhooks(token)
    if status != 200 or not isinstance(data, dict):
        return {"canManage": False, "items": []} if status in (403, 404) else None
    return {"canManage": bool(data.get("canManage")),
            "items": [r for r in (_hook_row(h) for h in data.get("webhooks") or []) if r is not None]}


def _thread_line(message, me):
    """The last message of a thread in one line (the panel of threads)."""
    try:
        parts = richtext.render(message, me)
    except Exception:  # noqa: BLE001 - a message the renderer does not know: no preview
        return ""
    text = " ".join(str(parts.get("plain") or "").split())
    if parts.get("files") and not text.strip("{} "):
        text = "📎 " + parts["files"][0]["name"]
    return text[:200]
