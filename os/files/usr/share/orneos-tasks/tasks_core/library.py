"""What the QML sees of the tasks: the page shown (day, week, a list as rows, board or timeline, the views across the lists),
its rows, the left column, the task open, the ones picked, and everything one does to them, written to the local copy at once
and sent to the cloud behind. The same app as Tâches on the web (nextcloud/apps/orneos_tasks): what a thing means is in
book.py, what a page shows in pages.py, what one does in the mixins (acts, plans, lists, capture, cards, port).

The QML calls three things: `act(name, args)` does something (a method do_<name>), `menu(name, args)` gives the lines of a menu
(menu_<name>), `opened(name, data)` asks for a window. Every change of tasks goes through _does, which keeps the way back: the
message `said` offers « Annuler » (undo:<n>), Ctrl+Z takes back the last one.

Network calls run on one worker thread (writes keep their order). Sync: at start, every 5 minutes (10 with no window), a moment
after each change, when the window comes back and as soon as the network returns. Each sync also asks the cloud to bring the
mails tagged « À faire » into the tasks (the orneos app does it, for every device), so they show here at once.
"""
import sqlite3
import threading
import time
import traceback
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot
from PySide6.QtNetwork import QNetworkInformation

import cloud
from dragguard import DragGuard
from qmlvalue import js_property
from tasks_core import todo
from tasks_core.acts import Acts
from tasks_core.book import Book, board_of, fold, monday, plus, uri_of
from tasks_core.capture import Capture
from tasks_core.cards import Cards
from tasks_core.dav import Client, DavError
from tasks_core.lists import COLORS, Lists
from tasks_core.pages import Pages, Ui
from tasks_core.plans import Plans
from tasks_core.port import Port
from tasks_core.rowsmodel import RowsModel
from tasks_core.store import Store
from tasks_core.wishes import OLD, Wishes

EVERY_MS = 5 * 60 * 1000
UNDO_MS = 7000               # the cloud is told of a deletion only then: « Annuler » costs nothing
EVENTS_S = 300               # the agenda of a week is read again after that
MISSED_S = 36 * 3600         # a reminder missed while the computer was off still shows (marked missed) within this
KEPT = 20                    # changes that can still be taken back
FLAT = ("all", "important", "now", "done", "mail", "review", "trash", "settings")


def plain(value):
    """What QML passes, as Python values all the way down."""
    value = value.toVariant() if hasattr(value, "toVariant") else value
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


class Library(Acts, Plans, Lists, Capture, Cards, Port, QObject):
    changed = Signal()               # the lists, the people, the settings of the account
    pageChanged = Signal()
    sideChanged = Signal()
    barChanged = Signal()
    cardChanged = Signal()
    selChanged = Signal()
    pickedChanged = Signal()
    binChanged = Signal()
    focusChanged = Signal()
    stateChanged = Signal()
    moved = Signal()                 # another page: back to its top
    said = Signal(str, str, str)     # a message, what its button says, what the button does (« undo:3 », « open:<key> », …)
    opened = Signal(str, "QVariant")  # a window to open, with what it needs
    chime = Signal(bool)             # the small sound of a task done (True: the longer one)
    created = Signal(str)            # a task to open (from Notes, KRunner)
    done = Signal(str, bool, str)    # what, ok, message
    badge = Signal(int)              # late + today: the dock's count
    _sync_finished = Signal(str)
    _ran = Signal(object)
    answered = Signal(str, "QVariant")         # an answer a window waits for (a public link, cards of the Kanban, an import)

    def __init__(self, app):
        super().__init__()
        self._app = app
        self.w = app.w
        self.ui = Ui()
        self._drag = DragGuard(self, ["act"])
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tasks-sync")
        self._store = self.wishes = None
        self.book = Book()
        self.pages = Pages(self.book, self.w, self.ui, lambda _v: 1)
        self._state = "signed_out"
        self._online = True
        self._syncing = False
        self._queued = False
        self._tasks, self._lists, self._events, self._stacks = [], [], {}, {}
        self._page, self._side, self._bar, self._card = {}, {}, None, {}
        self._rows = RowsModel(self)
        self._sel, self._picked, self._last_pick = "", [], ""
        self._been = []                  # the pages before this one
        self._agenda_marks = {}                  # what the Agenda placed, by its mark: how to take it back
        self._undos, self._undo_id, self._last_undo, self._inside = OrderedDict(), 0, 0, False
        self._held = {}                  # deleted a moment ago → until when the cloud is not told
        self._ticks = {}                 # ticked a moment ago → its timer
        self._asked_events, self._asked_stacks = {}, {}
        self._last_sync = 0.0
        self._told_error = ""            # the trouble last said: once, not at every sync while it lasts
        self._told_refused = set()
        self._version = None
        self._resumed = False
        self.ornis = None                # given by the bundle (use_ornis)
        self._start_plans()
        self._start_lists()
        self._start_cards()
        self._start_port()
        self._sync_finished.connect(self._after_sync)
        self._ran.connect(lambda fn: fn())

        def timer(ms, fn, once=True, start=False):
            t = QTimer(self)
            t.setInterval(ms)
            t.setSingleShot(once)
            t.timeout.connect(fn)
            if start:
                t.start()
            return t
        self._timer = timer(EVERY_MS, self.refresh, once=False, start=True)
        self._soon = timer(1200, self.refresh)
        self._release = timer(UNDO_MS, self._release_held)
        # tasks written by another process (Notes, KRunner, a widget of the desktop): reloaded, then sent
        self._watch = timer(2000, self._check_outside, once=False, start=True)
        # the « now » of the day's rule moves by itself; at midnight « Aujourd'hui » becomes another day
        self._day = self.w.today
        self._minute = timer(30000, self._beat, once=False, start=True)

        if QNetworkInformation.loadDefaultBackend() and QNetworkInformation.instance():
            QNetworkInformation.instance().reachabilityChanged.connect(self._reachability)
        app.accountChanged.connect(self._account_changed)
        self._first_page()
        self._account_changed()

    # ---- what the QML calls ---------------------------------------------------------------------------------------------
    @Slot(str, "QVariant")
    def act(self, name, args):
        getattr(self, "do_" + str(name))(*(plain(args) or []))

    @Slot(str, "QVariant", result="QVariant")
    def menu(self, name, args):
        """[{head} | {sep} | {label, sub, icon, dot, who, key, checked, danger, menu: [name, args], do: [name, args]}]"""
        return [x for x in getattr(self, "menu_" + str(name))(*(plain(args) or [])) if x]

    @Slot(str, "QVariant", result="QVariant")
    def read(self, name, args):
        """Something worked out for a window, nothing changed."""
        return getattr(self, "read_" + str(name))(*(plain(args) or []))

    @Slot(str)
    def pressed(self, action):
        """The button of a message."""
        name, _, rest = action.partition(":")
        if name == "undo":
            self.undo(int(rest))
        elif name:
            getattr(self, "do_" + name)(*([rest] if rest else []))

    # ---- drops of a drag started here (dragguard.py: the model changes once the drag is over, never inside it) ----
    @Slot()
    def dragStarted(self):
        self._drag.started()

    @Slot()
    def dragEnded(self):
        self._drag.ended()

    @Slot(str, "QVariant")
    def afterDrag(self, name, args):
        self._drag.call("act", [name, plain(args)])

    # ---- account and state -------------------------------------------------------------------------------------------------
    def store(self):
        return self._store

    @property
    def me(self):
        account = self._app.account()
        return account[1] if account else ""

    @property
    def prefs(self):
        return self.book.prefs

    def _account_changed(self):
        account = self._app.account()
        user = account[1] if account else None
        if self._store is not None and self._store.user == user:
            self.changed.emit()                      # its name was read
            return
        if self._store is not None:
            self._store.forget()
            self._store = self.wishes = None
            self._held.clear()
            self._release.stop()
            for t in self._ticks.values():
                t.stop()
            self._ticks.clear()
            self._undos.clear()
            self._resumed = False
            self._told_error, self._told_refused = "", set()
            self._forget_cards()
            self.ui = self.pages.ui = Ui()
            self._sel, self._picked = "", []
            self._first_page()
        self._tasks, self._lists, self._events, self._stacks = [], [], {}, {}
        if account is None:
            self._set_state("signed_out")
            self._rebuild()
            return
        self._store = Store(user, default_name=self.w.say("listTasks"))
        self.wishes = Wishes(self._store)
        self._set_state("ready" if self._store.loaded else "loading")
        self._reload()
        self._open_on()
        threading.Thread(target=self._load_profile, args=(account,), daemon=True).start()
        self.refresh()

    def _load_profile(self, account):
        info = cloud.userinfo(*account)
        if info:
            profile = {"name": str(info.get("displayname") or account[1]), "email": str(info.get("email") or "")}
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
        return self._store.pending_count() if self._store else 0

    @Property(int, notify=stateChanged)
    def syncedAt(self):
        return self._store.synced_at if self._store else 0

    def _reachability(self, reachability):
        if reachability == QNetworkInformation.Reachability.Online:
            self.refresh()

    def set_interval(self, minutes):
        self._timer.setInterval(int(minutes) * 60 * 1000)

    # ---- sync -----------------------------------------------------------------------------------------------------------------
    def client(self):
        account = self._app.account()
        return Client(account[0] + "/remote.php/dav/", account[1], account[2]) if account else None

    def call(self, method, path, body=None):
        """An address of the cloud, on a worker thread: (status, body), status 0 without network."""
        account = self._app.account()
        return cloud.rest(*account, path, method=method, body=body) if account else (401, None)

    def later(self, job, then=None, failed=None, pool=False):
        """job(client) on a thread, then then(what it gave) in the window; failed(error) when the cloud refuses or is not there.
        pool: after the changes already on their way."""
        client = self.client()
        if client is None:
            return

        def run():
            try:
                found = job(client)
                if then:
                    self._ran.emit(lambda: then(found))
            except DavError as error:
                if failed:
                    self._ran.emit(lambda e=error: failed(e))
            except Exception:                        # noqa: BLE001 - an answer that is not what it should be
                traceback.print_exc()
                if failed:
                    self._ran.emit(lambda: failed(DavError(500, "")))
            finally:
                client.close()
        if pool:
            self._pool.submit(run)
        else:
            threading.Thread(target=run, daemon=True).start()

    def why(self, error):
        """What a refusal means, in words."""
        return self.w.say("errMaxLists" if error.full else {0: "errOffline", 401: "signedOut", 403: "errForbidden", 404: "errGone", 429: "errTooMany", 507: "errFull"}.get(error.status, "errFailed"))

    @Slot()
    def refresh(self):
        if self._store is None:
            return
        if self._syncing or self._drag.running():
            self._queued = True
            if not self._syncing:
                self._soon.start()
            return
        self._syncing, self._queued = True, False
        self._last_sync = time.monotonic()
        self.stateChanged.emit()
        store, wishes, client, account = self._store, self.wishes, self.client(), self._app.account()
        store.hold = tuple(self._held)

        def run():
            error = ""
            try:
                refused = wishes.sync(self.call)
                self._mail_bridge(account)
                store.sync(client, report=self._refused)
                if refused:
                    self._ran.emit(lambda: self.said.emit(self.w.say("errFailed"), "", ""))
            except DavError as e:
                error = "offline" if e.status == 0 else "auth" if e.status == 401 else self.why(e) if e.full or e.status in (429, 507) else "server"
            except sqlite3.ProgrammingError:
                error = "gone"             # signed out meanwhile: this copy was closed
            except Exception:
                traceback.print_exc()
                error = "server"
            finally:
                client.close()
            if client.keep_days:
                self._keep_days = client.keep_days
            self._sync_finished.emit(error)
        self._pool.submit(run)

    def _mail_bridge(self, account):
        """The mails tagged « À faire » become tasks (and the other way round), in the cloud: the orneos app does it for every
        device, unless the person turned it off; asking here makes it immediate. Without the app (older cloud): nothing."""
        if not account:
            return
        if self.call("POST", "/index.php/apps/orneos/api/mail-todos/sync", {})[0] == 0:
            raise DavError(0, "offline")

    def stale(self, seconds):
        return time.monotonic() - self._last_sync > seconds

    def _refused(self, title, error):
        if title not in self._told_refused:
            self._told_refused.add(title)
            self._ran.emit(lambda: self.said.emit(self.w.say("notSaved", t=title), "", ""))

    def _after_sync(self, error):
        self._syncing = False
        if error == "gone":                # the copy of the account before: this one has its own sync to do
            self._queued = False
            self.stateChanged.emit()
            self.refresh()
            return
        was_online, self._online = self._online, error != "offline"
        if self._store is None:
            return
        self._set_state(("offline_first" if error == "offline" else "error_first") if error and not self._store.loaded else "ready")
        if error and error != "offline":       # a known reason is already a sentence (why)
            if error != self._told_error and self._store.loaded:
                self.done.emit("sync", False, self._app.t["error_" + error] if error in ("auth", "server") else error)
            self._told_error = error
        elif not error:
            self._told_error = ""
            folded = self.wishes.bring(self._app.old_prefs())
            if folded:                     # the subtasks folded on this computer by an older Tâches
                self._store.change(lambda: [self._store.edit(k, {"hide_subtasks": True}) for k in folded])
        if error == "offline" and was_online and self._store.pending_count():
            self._app.toast.emit(self._app.t["offline_saved"])
        self.stateChanged.emit()
        self._clashes()
        self._reload()
        if not error and not self._resumed:    # its task may have come with this sync
            self._resumed = True
            if not self._focus:
                self._resume_focus()
        if self._queued:
            self.refresh()

    def _clashes(self):
        """Changed here and elsewhere at once: said once, with the way to the task."""
        known = {t["key"] for t in self._tasks if t.get("clash")}
        for t in self._store.tasks():
            if t.get("clash") and t["key"] not in known and t["key"] != self._sel:
                self.said.emit(self.w.say("clashed", t=t.get("title") or ""), self.w.say("see"), "open:" + t["key"])
                return

    def _check_outside(self):
        if self._store is None or self._drag.running():
            return
        version = self._store.version()
        if self._version is not None and version != self._version and not self._syncing:
            self._reload()
            if self._store.pending_count():
                self._soon.start()
        self._version = version

    def _beat(self):
        today = self.w.today
        if today != self._day:
            if self.ui.view in ("day", "week") and self.ui.day == self._day:
                self.ui.day = today
            self._day = today
            self._rebuild()
        elif self.ui.view == "day" and not self._drag.running():
            self._draw()

    def shutdown(self):
        for key in list(self._ticks):              # ticked just before closing: done all the same
            self._ticks.pop(key).stop()
            self.ui.leaving.pop(key, None)
            self._complete([key], quiet=True)
        self._stop_plans()
        store = self._store
        if store is not None and self._online and store.pending_count():
            # what was changed just before closing goes up when it can, briefly; else it goes next time
            client = self.client()
            store.hold = ()

            def last():
                try:
                    store.sync(client)
                finally:
                    client.close()
            try:
                self._pool.submit(last).result(timeout=4)
            except Exception:  # noqa: BLE001 - offline, slow: it is kept here
                pass
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- reading the copy -------------------------------------------------------------------------------------------------------
    def _reload(self):
        self._follow_lists()
        if self._store is None:
            self._tasks, self._lists = [], []
        else:
            self._tasks, self._lists = self._store.tasks(), self._store.lists()
            self._version = self._store.version()
        self._rebuild()

    def _follow_lists(self):
        """A list made here gets its address in the cloud on the next sync: the page shown and the settings that name it go on
        with it."""
        if self._store is None:
            return
        for old, new in list(self._store.moved.items()):
            if self.ui.list == old:
                self.ui.list = new
            self._follow_prefs(uri_of(old), uri_of(new))

    def _rebuild(self):
        """Something changed: all is worked out again from the copy."""
        prefs = self.wishes.prefs if self.wishes else None
        profile = self._app.profile or {}
        self.book = Book(self._tasks, self._lists, prefs, self.wishes.settings if self.wishes else None, self.me, profile.get("name") or self.me,
                         self._store.agendas() if self._store else (), self._events, self._stacks)
        self._book_made()
        if self._sel and self._sel not in self.book.by_key and self._state == "ready":
            self._sel = ""
            self.selChanged.emit()
        gone = [k for k in self._picked if k not in self.book.by_key]
        if gone:
            self._picked = [k for k in self._picked if k not in gone]
            self.pickedChanged.emit()
        self._draw()
        self.changed.emit()
        self.badge.emit(self.pages.counts()["day"])

    def _draw(self, whole=False):
        """What is shown, from the book as it is."""
        failed = {k: self.why(DavError(status)) for k, status in self._store.refused.items()} if self._store else {}
        trashed = int(self._store.meta("trashed", "0") or 0) if self._store else 0
        self.pages = Pages(self.book, self.w, self.ui, self.wishes.mode if self.wishes else (lambda _v: 1), trashed, failed)
        self._need_events()
        page, rows = self.pages.page(self._state == "ready")
        self._rows.set(rows, whole)
        for name, value, signal in (("_page", self._dress(page), self.pageChanged), ("_side", self.pages.side(), self.sideChanged),
                                    ("_bar", self._bar_now(), self.barChanged), ("_card", self._card_now(), self.cardChanged)):
            if getattr(self, name) != value:
                setattr(self, name, value)
                signal.emit()
        self._focus_check()

    def _changed_here(self, soon=1200):
        self._reload()
        self.stateChanged.emit()
        self._soon.start(soon)

    def _need_events(self):
        """The agenda of the days shown, read by weeks and kept a few minutes."""
        if self._store is None or not self.book.agendas:
            return
        shown = [self.ui.day or self.w.today]
        if self.ui.view == "week":
            shown = [self.ui.day, plus(self.ui.day, 6)]
        elif self.ui.view not in ("day", "review"):
            shown = []
        for week in {monday(d) for d in shown}:
            self.need_week(week)

    def need_week(self, week, then=None):
        now = time.time()
        if now - self._asked_events.get(week, 0) < (60 if self._online else 15) or now - self._store.events_read(week) < EVENTS_S and week in self._events:
            return
        if week not in self._events:
            kept = self._store.events()
            if week in kept:                         # what was read last time, until the cloud answers
                self._events[week] = kept[week]
                self.book = Book(self._tasks, self._lists, self.book.prefs, self.book.settings, self.book.me, self.book.my_name, self.book.agendas,
                                 self._events, self._stacks)
                self._book_made()
                self.pages.b = self.book
        if now - self._store.events_read(week) < EVENTS_S:
            return
        self._asked_events[week] = now
        store = self._store

        def got(_):
            if store is self._store:
                self._events = store.events()
                self._rebuild()
                if then:
                    then()
        self.later(lambda c: store.pull_events(c, week, plus(week, 7)), got)

    def _ask_stacks(self, href):
        """The order of the columns of a board, for the list that shows it."""
        board = board_of(href)
        if not board or time.time() - self._asked_stacks.get(board, 0) < 300:
            return
        self._asked_stacks[board] = time.time()

        def got(answer):
            status, body = answer
            if status == 200 and isinstance(body, list):
                self._stacks[str(board)] = {str(s.get("id")): s.get("order") or 0 for s in body if isinstance(s, dict)}
                self._rebuild()
        self.later(lambda _c: self.call("GET", f"/index.php/apps/deck/stacks/{board}"), got)

    # ---- what is shown -------------------------------------------------------------------------------------------------------------
    @js_property(notify=pageChanged)
    def page(self):
        return self._page

    @Property(QObject, constant=True)
    def rows(self):
        return self._rows

    @js_property(notify=sideChanged)
    def side(self):
        return self._side

    @js_property(notify=barChanged)
    def bar(self):
        return self._bar or {}

    @js_property(notify=cardChanged)
    def card(self):
        return self._card

    @Property(str, notify=selChanged)
    def sel(self):
        return self._sel

    @js_property(notify=pickedChanged)
    def picked(self):
        return list(self._picked)

    @js_property(notify=changed)
    def account(self):
        """The settings of the account, as the settings page and the windows read them."""
        return {**self.prefs, "defaultList": self.default_list(), "me": self.me, "loaded": bool(self.wishes and self.wishes.read)}

    @js_property(notify=changed)
    def writable(self):
        """Where a task can go."""
        return [{"href": l["href"], "uri": uri_of(l["href"]), "name": l["name"], "color": l["color"] or "#4F72E8"} for l in self.writables()]

    @js_property(notify=binChanged)
    def bin(self):
        """The trash, as the cloud gave it."""
        return {**self._bin, "lead": self._bin_lead()}

    @js_property(notify=focusChanged)
    def focus(self):
        return self._focus_shown

    @js_property(constant=True)
    def colors(self):
        return list(COLORS)

    @js_property(notify=changed)
    def tags(self):
        return [g["tag"] for g in self.book.tags()]

    def _dress(self, page):
        """What a page needs beyond its tasks: the state of the network, of Ornis."""
        page = {**page, "view": self.ui.view, "ready": self._state == "ready", "manual": self.book.sort_of(self.sort_key())[0] == "manual"}
        return {**page, **self._review_page()} if self.ui.view == "review" else page

    # ---- the pages ------------------------------------------------------------------------------------------------------------------
    def _first_page(self):
        """Before the settings are read: the one asked, else the day."""
        self.ui.view, self.ui.day = "day", self.w.today

    def _open_on(self):
        start = self.prefs["start"]
        last = self._app.pref("last") or {}
        if start == "last" and last.get("v"):
            self._show(last)
        elif start not in ("day", "last"):
            self._show({"v": start})
        self._draw(True)
        if self._state == "ready":
            self._resume_focus()

    def here(self):
        ui = self.ui
        return {"v": ui.view, "day": ui.day, "list": ui.list, "smart": ui.smart, "tag": ui.tag, "who": ui.who}

    def _show(self, r):
        ui, v, today = self.ui, r.get("v") or "day", self.w.today
        href = r.get("list") or ""
        if href and "/" not in href and not href.startswith("local:"):
            href = (self.book.list_of(href) or {}).get("href", href)
        if v != ui.view or href != ui.list:
            self._unpick()
            ui.tags, ui.mine, ui.even, ui.timeline = [], False, None, ""
            if ui.plan and v != "day":
                ui.plan = None
        if ui.view == "review" and v != "review":
            self._review_close()
        first = ui.view != v
        ui.view = v
        ui.day = r.get("day") or today if v in ("day", "week") else ui.day or today
        ui.list, ui.smart, ui.tag, ui.who = href if v == "list" else "", r.get("smart") or "", r.get("tag") or "", r.get("who") or ""
        if v == "list":
            self._ask_stacks(href)
            if r.get("mode"):
                self._set_mode(uri_of(href), r["mode"])
        if v == "review" and first:
            self._review_open()
        if v == "trash":
            self.do_readBin()
        if v not in ("review", "trash", "settings"):
            self._app.setPref("last", self.here())

    def do_go(self, r):
        """Another page. {v: day | week | list | all | …, day, list, smart, tag, who, mode, keep: the task open stays}"""
        was = self.here()
        if not r.get("keep"):
            self.close()
        self._show(r)
        if self.here() != was:
            self._been = (self._been + [was])[-30:]
            self.moved.emit()
        self._draw(self.here() != was)

    def do_back(self):
        if self._been:
            r = self._been.pop()
            self.close()
            self._show(r)
            self.moved.emit()
            self._draw(True)

    @Slot(str)
    def setView(self, view):
        """The names of the views given from outside (--view=today, list:<href>, a widget)."""
        kind, _, rest = str(view).partition(":")
        if kind in ("list", "tag", "smart", "who") and rest:
            self.do_go({"v": kind, kind: rest})
        else:
            v = OLD.get(kind, kind)
            self.do_go({"v": v if v in ("day", "week") + FLAT else "day"})

    # ---- the task open, the ones picked ------------------------------------------------------------------------------------------------
    def do_open(self, key):
        key = self.resolve(key)
        if key not in self.book.by_key:
            self.said.emit(self.w.say("taskGone"), "", "")
            return
        self._unpick()
        if self._sel != key:
            self._leave_card()
            self._sel = key
            self.selChanged.emit()
        self._draw()

    def do_toggle(self, key):
        """A click on a task: open, or closed again."""
        if self._sel == key:
            self.close()
            self._draw()
        else:
            self.do_open(key)

    def close(self):
        if self._sel:
            self._leave_card()
            self._sel = ""
            self.selChanged.emit()

    def do_close(self):
        self.close()
        self._draw()

    @Slot(str, result=str)
    def resolve(self, ref):
        """A task from its key, its uid (notifications, KRunner) or its file."""
        if ref in self.book.by_key:
            return ref
        return self._store.by_uid(ref) if self._store else ""

    def _shown_keys(self):
        """The tasks of the page from top to bottom."""
        if self._rows.rows:
            return [r["key"] for r in self._rows.rows if r["k"] in ("task", "sub")]
        out = []
        for part in ("days", "columns"):
            for col in self._page.get(part) or []:
                out += [t["key"] for t in col.get("tasks") or []]
        return out + [t["key"] for part in ("bars", "undated") for t in self._page.get(part) or []]

    def do_pick(self, key, whole=False):
        """Ctrl or Shift and a click: one more, or all up to there."""
        keys = self._shown_keys()
        if whole and self._last_pick in keys and key in keys:
            a, b = sorted((keys.index(self._last_pick), keys.index(key)))
            self._picked += [k for k in keys[a:b + 1] if k not in self._picked]
        elif key in self._picked:
            self._picked.remove(key)
        else:
            if not self._picked and self._sel and self._sel != key:
                self._picked.append(self._sel)
            self._picked.append(key)
        self._last_pick = key
        self.close()
        self.pickedChanged.emit()
        self._draw()

    def do_pickAll(self):
        self._picked = list(dict.fromkeys(self._shown_keys()))
        self.close()
        self.pickedChanged.emit()
        self._draw()

    def _unpick(self):
        if self._picked:
            self._picked = []
            self.pickedChanged.emit()

    def do_unpick(self):
        self._unpick()

    # ---- changes, and the way back ----------------------------------------------------------------------------------------------------------
    def _does(self, fn, said="", soon=1200):
        """fn() changes tasks: all of it can be taken back at once. said: the message, or what makes it once done. → the number
        of the change, 0 when nothing changed."""
        if self._store is None:
            return 0
        if self._inside:                            # part of a wider one
            fn()
            return 0
        self._inside = True
        try:
            before = self._store.change(fn)
        finally:
            self._inside = False
        if not before:
            return 0
        self._undo_id += 1
        self._undos[self._undo_id] = (before, None)
        while len(self._undos) > KEPT:
            self._undos.popitem(last=False)
        self._last_undo = self._undo_id
        self._changed_here(soon)
        text = said() if callable(said) else said
        if text:
            self.said.emit(text, self.w.say("undo"), f"undo:{self._undo_id}")
        return self._undo_id

    def _with_undo(self, number, more):
        """more(): what else to put back with a change (the order of the sections)."""
        if number in self._undos:
            self._undos[number] = (self._undos[number][0], more)

    def undo(self, number):
        found = self._undos.pop(number, None)
        if found is None or self._store is None:
            return
        before, more = found
        for key in before:
            self._held.pop(key, None)
        self._store.hold = tuple(self._held)
        self._store.back(before)
        if more:
            more()
        if self._last_undo == number:
            self._last_undo = 0
        self._changed_here()

    def do_undo(self):
        """Ctrl+Z."""
        if self._last_undo in self._undos:
            self.undo(self._last_undo)
            self.said.emit(self.w.say("undone"), "", "")

    def _hold(self, keys):
        """Deleted here: the cloud is told a little later."""
        for k in keys:
            self._held[k] = time.monotonic() + UNDO_MS / 1000
        self._store.hold = tuple(self._held)         # first: a sync already running leaves them too
        self._release.start()

    def _release_held(self):
        now = time.monotonic()
        self._held = {k: at for k, at in self._held.items() if at > now + 0.05}
        if self._store is not None:
            self._store.hold = tuple(self._held)
        if self._held:
            self._release.start()
        self.refresh()

    # ---- the lists, as the rest of the app needs them ------------------------------------------------------------------------------------------
    def writables(self):
        return [l for l in self.book.lists.values() if not l["readonly"] and not board_of(l["href"])]

    def default_list(self):
        """Where a task goes when nothing says: the account's choice, the first list that holds only tasks, any writable one."""
        lists = self.writables()
        chosen = self.book.settings.get("defaultCalendarId") or ""
        return next((l["href"] for l in lists if chosen and uri_of(l["href"]) == chosen), "") or next((l["href"] for l in lists if not l["events"]), "") \
            or (lists[0]["href"] if lists else "")

    def _list_for_new(self, hint=""):
        """Its href; a first « Tâches » made when the account has none."""
        l = self.book.lists.get(hint) or self.book.list_of(hint) if hint else None
        if l and not l["readonly"] and not board_of(l["href"]):
            return l["href"]
        return self.default_list() or self._store.default_list()

    # ---- the rest of the desktop -----------------------------------------------------------------------------------------------------------------
    def tasks_now(self):
        return {t["key"]: t for t in self._tasks}

    @Slot(str)
    def toggleDone(self, key):
        """« Terminé » on a notification, a widget."""
        t = self.book.by_key.get(key) or self.tasks_now().get(key)
        if t:
            self.do_tick(key, True)

    def alarms_due(self, now):
        """[(task, at)] of the reminders that are due and not shown yet (and the snoozed ones whose time came)."""
        if self._store is None:
            return []
        out, snoozed = [], self._store.snoozed()
        for t in self._tasks:
            if t.get("closed") or not self._for_me(t):
                continue
            uid = t.get("uid", "")
            if uid in snoozed:
                if snoozed[uid] <= now:
                    out.append((t, snoozed[uid]))
                continue
            for alarm in t.get("alarms") or []:
                if now - MISSED_S < alarm["at"] <= now and not self._store.fired(uid, alarm["at"]):
                    out.append((t, alarm["at"]))
        return out

    def _for_me(self, t):
        """Given to another member of its list: it rings there, not here."""
        l = next((x for x in self._lists if x["href"] == t["list"]), None)
        return not t.get("who") or t["who"] == self.me or not any(m["id"] == t["who"] for m in self.book.members(l))

    def since(self, ts):
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%dT%H:%M")

    @staticmethod
    def near(items, word):
        """The person or the list named by a word typed: its whole name, its first word, else its beginning."""
        f = fold(word).replace("-", " ").replace("_", " ")
        return next((x for x in items if fold(x["name"]) == f), None) or next((x for x in items if fold(x["name"]).replace("-", " ").split(" ")[0] == f), None) \
            or (next((x for x in items if fold(x["name"]).startswith(f)), None) if len(f) > 2 else None)

    def now(self):
        return todo.clock()
