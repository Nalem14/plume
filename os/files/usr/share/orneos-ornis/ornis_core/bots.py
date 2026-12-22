"""Code-mode bots roster for the Ornis window (Plume / Orneos OS).

A bot is a durable profile (ornis_bots) with one canonical conversation run through CodeChat.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QStandardPaths, Qt, QTimer, QUrl, Signal, Slot

import ornis_bots
import ornis_cron
from ornis_core.rows import Rows
from ornis_core.words import said
import ornis_gateway

# Automatic peer replies without a human message in between (stops burning quota).
PEER_CHAIN_MAX = 3
PAGE = 60          # a group's messages loaded at once (older ones as you scroll up)



WORKERS = 3              # bots answering at once in the background (groups, messages between bots)
SILENT_TURN = 15 * 60     # a group or bot-to-bot turn with no news this long is stuck (see Bots._stop_silent)
NEVER_STARTED = 5 * 60    # and one whose prompt never went out (its agent never came) after this
LONG_TURN = 60 * 60       # and none goes on longer
MEET_WORKING = 3 * 60     # a turn for a Meet message this long: the phone is told it goes on (once)

def _one_line(text: str) -> str:
    """A preview on one line: a message that starts with « Loïs,⏎⏎ » made rows overlap in the list (09/11)."""
    return " ".join(str(text or "").split())[:200]

# the tool families the Atelier tells apart (a gesture, a screen, a label: a tool never moves a bot)
TOOL_FAMILY = {"read": "read", "search": "read", "edit": "write", "delete": "write", "move": "write",
               "execute": "run", "fetch": "web", "think": "think"}
FILE_TOOLS = ("read", "search", "edit", "delete", "move")


def kit_family(row: dict) -> str:
    """What a tool call says of a bot's work, for the objects of its desk in the Atelier (ornis_bots.KIT): files,
    code (a command), web, mail, agenda; "" otherwise. A connector's call is read from its name (mail, calendar…);
    nothing of it is kept but this word."""
    tool = str(row.get("tool") or "other")
    if tool in FILE_TOOLS:
        return "files"
    if tool == "execute":
        return "code"
    if tool == "fetch":
        return "web"
    text = (str(row.get("title") or "") + " " + tool).lower()
    if any(w in text for w in ("mail", "courriel", "imap", "smtp")):
        return "mail"
    if any(w in text for w in ("calendar", "agenda", "caldav", "kalender")):
        return "agenda"
    if any(w in text for w in ("browser", "ornis-search", "web_search", "search_web", "navigat")):
        return "web"
    return ""


class Bots(QObject):
    changed = Signal()
    toast = Signal(str)
    badgeHint = Signal()          # the bots' and groups' unread total changed (bundle.py: into Ornis's one badge)
    _cloud_ask = Signal(object, object, str)   # a bot's removal in the cloud to allow (box, request, bot), from the bridge
    _cloud_drop = Signal(object)               # …its time is over: the card leaves the thread
    _exported = Signal(str, str)      # export/import run off the window's thread: (path, error)
    _imported = Signal(object, str)   # (profile, error)

    def __init__(self, app, code):
        super().__init__()
        self._app = app
        self._code = code
        from ornis_core.code import CodeChat
        # Several bots answer at once (a group, messages between bots): one background worker each, up to WORKERS.
        # With a single one, a bot stuck for an hour kept all the others waiting (09/11: « j'ai toujours rien »).
        self._workers = []
        for _ in range(WORKERS):
            w = CodeChat(app)
            w._background = True
            w.cronDone.connect(self._peer_done)
            w.cronReply.connect(self._on_reply)
            w.changed.connect(self._on_code)
            self._workers.append(w)
        self._worker = self._workers[0]
        code._bot_peer_workers = self._workers
        code._bot_peer_worker = self._worker
        code._bot_pick_worker = self._free_worker      # a bot's routine runs in a worker too (cron.Cron._run_chat)
        self._pending = {}
        self._open_requested = ""
        code.cronDone.connect(self._peer_done)
        code.cronReply.connect(self._on_reply)
        self._query = ""
        self._delivering = False
        self._exported.connect(self._on_exported)
        self._imported.connect(self._on_imported)
        self._group = ""                 # the group open in the Group view
        self._group_rows: list[dict] = []
        self._group_limit = PAGE          # how many of the room's last messages are loaded (more as you scroll up)
        self._group_read_at = 0.0         # the person's previous visit: the « Non lu » bar
        self._group_anchor = ""           # where they were when they left (scrolled up), kept across restarts
        self._typing: dict[str, str] = {}   # bot id -> group id it is answering in
        self._stopping: set[str] = set()     # deliveries stopped by the person (no « could not answer » line)
        self._was_busy: dict[str, bool] = {}  # bot id -> busy when last read (the Atelier: when it finished)
        self._done_at: dict[str, float] = {}  # bot id -> when its last turn ended
        self._kit: dict[str, set] = {}         # bot id -> the kinds of tools it has used (its profile's « kit »)
        self._git: dict[str, bool] = {}        # a folder -> it is a Git repository (a second screen on the desk)
        # CodeChat changes at each streamed word: the roster (which reads every profile on disk) is told at most
        # every 300 ms, not at each word
        self._relay = QTimer(self)
        self._relay.setSingleShot(True)
        self._relay.setInterval(300)
        self._relay.timeout.connect(self.changed)
        # the open bot's row, made once per change: every message of its thread asks for its face and name, and a
        # row reads its profile and looks through its whole thread (1 500 calls, 1.4 s to open a bot, 18/12)
        self._current_memo: tuple[str, dict] | None = None
        self.changed.connect(self._forget_current)
        # the room's list (GroupView.qml): its messages, the last first, changed only where they differ. A JS array
        # made the whole list again at each new message, and sent the one reading higher up to the top (18/12)
        self._room_rows = Rows(self, reverse=True)
        self.changed.connect(lambda: self._room_rows.set(self._group_rows if self._group else []))
        try:
            code.changed.connect(self._on_code)
            code.finished.connect(self._on_finished)
        except Exception:  # noqa: BLE001
            pass
        QTimer.singleShot(0, self._hook_cron)
        self._badge = 0
        self.changed.connect(self._check_badge)
        # a group turn cut by a crash or a quit left its mark: no turn runs at start, its hop count is stale
        for b in ornis_bots.list_bots():
            if b.get("group_turn"):
                try:
                    ornis_bots.update(b["id"], {"group_turn": "", "group_depth": 0})
                except ValueError:
                    pass
        # Meet gateways: the person talks to a bot from a Meet conversation (ornis_core/gateways.py)
        from ornis_core.gateways import MeetGateways  # noqa: PLC0415
        self._meet = MeetGateways(self)
        self._meet.toast.connect(self.toast)
        for chat in (code, *self._workers):
            self._meet.connect_chat(chat)
        self._tick = QTimer(self)
        self._tick.setInterval(12_000)
        self._tick.timeout.connect(self._drain_inbounds)
        self._tick.timeout.connect(self._idle_compact)
        self._tick.start()
        self._idle_done: dict[str, float] = {}    # bot -> the turn its thread was last summed up for (or tried)
        self._idle_flush: dict[str, tuple] = {}   # memory flush task -> (bot, started), then its summary
        self._meet_steers: dict[str, tuple] = {}  # key -> (bot, inbox row, gateway, [messages]) read during a turn
        self._rosters: dict[tuple, tuple] = {}     # (bot, gateway) -> (session, people) its conversation was told
        self._meet_working: set[str] = set()      # Meet turns whose phone was told « j'y travaille »
        QTimer.singleShot(2500, self._drain_inbounds)
        # a yes asked by a bot's tool (a removal in the cloud): in its thread, and in Meet when the turn came from
        # there, not in a window of its own nobody sees from a phone (12/12)
        self._cloud_ask.connect(self._on_cloud_ask, Qt.ConnectionType.QueuedConnection)
        self._cloud_drop.connect(self._on_cloud_drop, Qt.ConnectionType.QueuedConnection)
        try:
            import ornis_cloud  # noqa: PLC0415
            ornis_cloud.BOT_ASKER = self._ask_cloud
        except ImportError:
            pass

    def _ask_cloud(self, request: dict, bot: str):
        """ornis_consent's asker for a bot (from the bridge's thread): its answer, or None for Ornis's window."""
        box = {"done": threading.Event(), "answer": None, "deadline": time.time() + 15, "handled": False}
        self._cloud_ask.emit(box, dict(request or {}), str(bot or ""))
        while not box["done"].wait(0.5):
            if time.time() > box["deadline"]:
                if not box["handled"]:
                    return None                  # the window never took it: Ornis's window asks
                self._cloud_drop.emit(box)
                return {"answer": "deny", "timeout": True}
        return box["answer"]

    def _on_cloud_ask(self, box, request, bot):
        chats = [self._code, *self._workers]
        holder = (next((c for c in chats if c.bot == bot and (c.busy or c._cron_job)), None)
                  or next((c for c in chats if c.bot == bot), None)
                  or (self._code if bot in (getattr(self._code, "_bg_bots", {}) or {}) else None))
        if not bot or holder is None or not holder.ask_external(request, box, bot):
            box["done"].set()                        # answer None: Ornis's window asks, as before
            return
        box["handled"] = True
        job = holder._cron_job if holder.bot == bot else (holder._bg_bots.get(bot) or {}).get("cron_job")
        box["deadline"] = time.time() + (ornis_gateway.ASK_TIMEOUT if job and job.get("gateway") else 600)
        self.changed.emit()

    def _on_cloud_drop(self, box):
        from ornis_core.code import EXTERNAL_ASKS  # noqa: PLC0415
        rid = str(box.get("request_id") or "")
        EXTERNAL_ASKS.pop(rid, None)
        for chat in (self._code, *self._workers):
            chat.drop_external(rid)

    @Property(QObject, constant=True)
    def meet(self):
        return self._meet

    def _on_code(self):
        if not self._relay.isActive():
            self._relay.start()

    def _on_finished(self, *_):
        self.changed.emit()
        QTimer.singleShot(400, self._drain_inbounds)
        QTimer.singleShot(600, self._flush_mirror)

    def unreadTotal(self) -> int:
        """Bots and groups that spoke while you were elsewhere (what is open in front is not counted)."""
        total = sum(int(b.get("unread") or 0) for b in ornis_bots.list_bots()
                    if not (b["id"] == getattr(self._code, "bot", "") and not self._group))
        total += sum(int(g.get("unread") or 0) for g in ornis_bots.list_groups() if g["id"] != self._group)
        return total

    def _check_badge(self):
        total = self.unreadTotal()
        if total != self._badge:
            self._badge = total
            self.badgeHint.emit()

    def _hook_cron(self):
        cron = getattr(self._code, "_bot_cron", None)
        if cron is not None:
            cron.finished.connect(self._routine_done)

    def _routine_done(self, task_id, status, _summary):
        """A bot's routine ended on its own agent: a badge on the bot, unless its conversation is in front."""
        QTimer.singleShot(300, self._flush_mirror)
        task = ornis_cron.get(task_id) or {}
        bid = str(task.get("bot") or "")
        last = (task.get("runs") or [{}])[0]
        if bid and status == "ok" and not last.get("silent") and not self._watching(bid):
            ornis_bots.bump_unread(bid)          # [SILENT] in a session of its own: nothing was posted
        if bid and ornis_cron.context_of(task) == "isolated" and self._code.bot == bid:
            self._code.syncBotExchanges()        # its post, in the thread open in front
        self.changed.emit()

    def _watching(self, bid: str) -> bool:
        """The person sees this bot's conversation right now (window in front, the bot open)."""
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
        return bool(self._code.bot == bid and QGuiApplication.focusWindow() is not None)

    def _notify(self, title: str, text: str):
        if hasattr(self._app, "notify"):
            try:
                self._app.notify(title, text, "")
            except Exception:  # noqa: BLE001
                pass

    def _t(self, key, fallback=""):
        return self._app._t.get(key, fallback)

    def _lang(self) -> str:
        return getattr(self._app, "_lang", "fr")[:2]

    @Property(str, notify=changed)
    def query(self):
        return self._query

    @Slot(str)
    def setQuery(self, text):
        self._query = str(text or "")
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def list(self):
        q = self._query.lower().strip()
        rows = []
        for b in ornis_bots.list_bots(include_hidden=True):
            if b.get("hidden"):
                continue
            hay = f"{b.get('title', '')} {b.get('description', '')} {b.get('id', '')} {b.get('preview', '')}".lower()
            if q and q not in hay:
                continue
            rows.append(self._row(b))
        return rows

    @Property(int, notify=changed)
    def roomCount(self):
        """How many bots the room would show, without building their rows (the Atelier's entry, whether to show it)."""
        return sum(1 for b in ornis_bots.list_bots(include_hidden=True) if not b.get("hidden"))

    @Property("QVariantList", notify=changed)
    def room(self):
        """Every bot shown in the list, whatever is typed in the search (the Atelier's room)."""
        return [self._row(b) for b in ornis_bots.list_bots(include_hidden=True) if not b.get("hidden")]

    @Property("QVariantList", notify=changed)
    def hidden(self):
        q = self._query.lower().strip()
        rows = []
        for b in ornis_bots.list_bots(include_hidden=True):
            if not b.get("hidden"):
                continue
            hay = f"{b.get('title', '')} {b.get('id', '')}".lower()
            if q and q not in hay:
                continue
            rows.append(self._row(b))
        return rows

    def _row(self, b: dict) -> dict:
        current = getattr(self._code, "bot", None) or ""
        bg_bots = getattr(self._code, "_bg_bots", {}) or {}
        bg = bg_bots.get(b["id"])
        bg_busy = bool(bg and (bg.get("busy") or bg.get("queued") or bg.get("later")))
        busy = bool((getattr(self._code, "busy", False) and current == b["id"]) or bg_busy or self._occupied(b["id"]))
        return {
            "id": b["id"],
            "title": b.get("title") or b["id"],
            "badge": b.get("badge") or "",
            "description": b.get("description") or "",
            "preview": _one_line(ornis_bots.strip_silent(b.get("preview") or "") if "SILENT" in str(b.get("preview") or "")
                                 else b.get("preview") or ""),
            "folder": b.get("folder") or "",
            "session": b.get("session") or "",
            "hidden": bool(b.get("hidden")),
            "face": b.get("face") or {},
            "when": _when(float(b.get("updated") or 0), self._lang()),
            "updated": float(b.get("updated") or 0),
            "current": current == b["id"] and not self._group,
            "busy": busy,
            "unread": 0 if current == b["id"] else int(b.get("unread") or 0),
            "groups": [g["id"] for g in ornis_bots.groups_of(b["id"])],
            "paused": bool(b.get("paused")),
            "accessory": str(b.get("accessory") or ""),
            "born": time.strftime("%Y-%m-%d", time.localtime(float(b["created"]))) if b.get("created") else "",
            "kit": self._kit_of(b),
            **self._activity(b["id"], busy, bg),
        }

    def _activity(self, bid: str, busy: bool, bg) -> dict:
        """What the Atelier shows of a bot, read from what is already in memory (no model call): `asking` (a
        permission or a question waits for the person), `tool` (the family of the tool running: read, write, run,
        web, think, tool; "" between tools), `source` (what its turn is for: person, routine, meet, group, bot),
        `doneAt` (when its last turn ended, epoch seconds; 0 before any)."""
        rows, asking, source = [], False, ""
        code = self._code
        if getattr(code, "bot", "") == bid:
            rows = code._items.rows
            asking = bool(getattr(code, "_asked", None))
            if getattr(code, "_cron_job", None):
                source = "routine"
        if bg:
            rows = bg.get("rows") or rows
            asking = asking or bool(bg.get("asked"))     # its question waits in the background too
        for w in self._workers:
            if w.bot == bid and (w.busy or w._cron_job):
                rows = w._items.rows
                if w._cron_job:
                    source = "routine"
        asking = asking or any(r.get("permission") for r in rows)
        ask_text = ""                                    # what it asks, for the Atelier's Demandes (shown, never kept)
        if asking:
            held = next((r for r in reversed(rows) if r.get("permission")), None)
            if held:
                ask_text = str(held["permission"].get("title") or held.get("title") or held.get("command") or "")
            else:
                asked = (getattr(code, "_asked", None) if getattr(code, "bot", "") == bid else (bg or {}).get("asked")) or {}
                q = (asked.get("questions") or [{}])[0]
                ask_text = str(q.get("question") or q.get("header") or "") if isinstance(q, dict) else ""
        if rows:
            self._note_kit(bid, rows[-12:])
        tool = ""
        for r in reversed(rows[-12:]):
            if r.get("kind") == "tool" and str(r.get("status") or "pending") in ("pending", "in_progress"):
                tool = TOOL_FAMILY.get(str(r.get("tool") or "other"), "tool")
                break
        cron = getattr(code, "_bot_cron", None)
        if not source and cron and (cron.bg_bot(bid) or cron._iso_busy(bid)):
            source = "routine"
        p = next((p for p in self._pending.values() if p[0] == bid), None)      # a message it is answering
        if not source and p:
            source = "meet" if len(p) > 4 and p[4] else "group" if p[2] else "bot"
        busy = busy or p is not None
        if not source and busy:
            source = "person"
        busy = busy or asking
        if self._was_busy.get(bid) and not busy:
            self._done_at[bid] = time.time()
        self._was_busy[bid] = busy
        return {"busy": busy, "asking": asking, "askText": ask_text[:160], "tool": tool if busy else "", "source": source if busy else "",
                "doneAt": self._done_at.get(bid, 0.0)}

    def _kit_of(self, b: dict) -> list:
        """The objects of its desk: the kinds of tools it has used, and code when its folder is a Git repository."""
        kit = set(self._kit.setdefault(b["id"], set(b.get("kit") or [])))
        folder = str(b.get("folder") or "")
        if folder:
            if folder not in self._git:
                self._git[folder] = (Path(folder).expanduser() / ".git").exists()
            if self._git[folder]:
                kit.add("code")
        return [k for k in ornis_bots.KIT if k in kit]

    def _note_kit(self, bid: str, rows) -> None:
        """A kind of tool seen for the first time: kept in the bot's profile (a word, never the call)."""
        seen = self._kit.get(bid)
        if seen is None:
            b = ornis_bots.get(bid) or {}
            seen = self._kit.setdefault(bid, set(b.get("kit") or []))
        new = {f for f in (kit_family(r) for r in rows if r.get("kind") == "tool") if f} - seen
        if not new:
            return
        seen |= new
        try:
            ornis_bots.update(bid, {"kit": sorted(seen)})
        except Exception:  # noqa: BLE001
            pass

    @Slot(str, str)
    def setAccessory(self, bot_id, accessory):
        """What the bot wears in the Atelier (its quick card, its sheet)."""
        try:
            ornis_bots.update(bot_id, {"accessory": accessory})
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return
        self.changed.emit()

    @Slot(result="QVariantList")
    def accessories(self):
        return list(ornis_bots.ACCESSORIES)

    def _forget_current(self):
        self._current_memo = None

    @Property("QVariantMap", notify=changed)
    def current(self):
        bid = getattr(self._code, "bot", None) or ""
        if not bid:
            return {}
        memo = self._current_memo
        if memo is not None and memo[0] == bid:
            return memo[1]
        b = ornis_bots.get(bid)
        row = self._row(b) if b else {}
        self._current_memo = (bid, row)
        return row

    @Slot(str)
    def open(self, bot_id):
        self._open_requested = bot_id
        profile = ornis_bots.get(bot_id)
        if not profile:
            self.toast.emit(self._t("bots_missing", "Ce bot n'existe plus"))
            return
        if self._occupied(bot_id) and not self._adoptable(bot_id):
            gid = self._typing.get(bot_id) or ""
            room = (ornis_bots.get_group(gid) or {}).get("title") if gid else ""
            if room:                                 # not an error: it answers in a room, its thread opens after
                self.toast.emit(self._t("bots_open_after_group", "%1 répond dans « %2 » : son fil s’ouvre dès qu’il a fini")
                                .replace("%1", self._title(bot_id)).replace("%2", room))
            else:
                self.toast.emit(self._t("bots_open_after_work", "%1 termine un travail : son fil s’ouvre dès qu’il a fini")
                                .replace("%1", self._title(bot_id)))
            opening = self._code._opening
            QTimer.singleShot(500, lambda: self._open_when_idle(bot_id, opening))
            return
        folder = ornis_bots.working_folder(bot_id)
        session = str(profile.get("session") or "")
        self.release_worker(bot_id)                  # never two agents on one bot's conversation
        if self._group:
            self._leave_group()
        self._group, self._group_rows = "", []   # never a room's messages under an empty header
        unread = int(profile.get("unread") or 0)
        ornis_bots.clear_unread(bot_id)
        self._code.openBot(bot_id, folder, session)
        if unread and self._code.bot == bot_id:
            self._code.markUnread(unread)            # placed once its thread is replayed
        self.changed.emit()

    def _open_when_idle(self, bot_id, opening):
        if self._open_requested != bot_id or self._code._opening != opening:
            return
        if self._occupied(bot_id) and not self._adoptable(bot_id):
            QTimer.singleShot(500, lambda: self._open_when_idle(bot_id, opening))
        else:
            self.open(bot_id)

    @Slot(str, str, str, str, result="QVariantMap")
    def create(self, bot_id, title, description, folder):
        try:
            created = ornis_bots.create({
                "id": bot_id, "title": title, "description": description,
                "folder": folder or "",
            }, lang=self._lang())
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return {}
        self.changed.emit()
        self.open(created["id"])
        return self._row(created)

    @Slot(str, "QVariantMap", result="QVariantMap")
    def update(self, bot_id, fields):
        try:
            data = dict(fields or {})
            if "enabled_skills" in data:
                ornis_bots.set_enabled_skills(bot_id, list(data.pop("enabled_skills") or []))
            if any(k in data for k in ("shape", "color", "lock_face", "locked")):
                face = {}
                if data.get("shape"):
                    face["shape"] = data.pop("shape")
                if data.get("color"):
                    face["color"] = data.pop("color")
                if "lock_face" in data or "locked" in data:
                    face["locked"] = bool(data.pop("lock_face", data.pop("locked", False)))
                data["face"] = face
            updated = ornis_bots.update(bot_id, data)
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return {}
        if data.get("title"):
            self._meet.renamed_bot(bot_id, str(data["title"]))
        if self._code.bot == bot_id:
            self._code._bot_brief = True
            if "folder" in data and not self._code.busy:
                self.open(bot_id)
        self.changed.emit()
        return self._row(updated) if updated else {}

    @Slot(str, str)
    def setSoul(self, bot_id, text):
        try:
            ornis_bots.set_soul(bot_id, text)
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return
        self.changed.emit()

    @Slot(str, result=str)
    def soul(self, bot_id):
        return ornis_bots.read_soul(bot_id)

    @Slot(result="QVariantList")
    def templates(self):
        """Starting points of « Nouveau bot » (ornis_bots.TEMPLATES)."""
        return list(ornis_bots.TEMPLATES.get(self._lang(), ornis_bots.TEMPLATES["en"]))

    @Slot(str, result="QVariantList")
    def skills(self, bot_id):
        profile = ornis_bots.get(bot_id) or {} if bot_id else {}
        owned = ornis_bots.list_skills(bot_id) if profile else []
        enabled = set(profile.get("enabled_skills") or [])
        try:
            import ornis_extensions  # noqa: PLC0415
            global_skills = ornis_extensions.list_skills()
        except Exception:  # noqa: BLE001
            global_skills = []
        rows = [{"name": s["name"], "description": s.get("description") or "", "owned": True, "on": True}
                for s in owned]
        for s in global_skills:
            rows.append({
                "name": s["name"], "description": s.get("description") or "",
                "owned": False, "on": s["name"] in enabled,
            })
        return rows

    @Slot(str, bool)
    def setPaused(self, bot_id, paused):
        """On pause: no routine, no message nor group turn handled (they wait); the person can still write to it."""
        try:
            ornis_bots.update(bot_id, {"paused": bool(paused)})
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return
        self.toast.emit(self._t("bots_paused_on" if paused else "bots_paused_off", ""))
        self.changed.emit()
        if not paused:
            QTimer.singleShot(200, self._drain_inbounds)

    @Slot(str, bool)
    def setHidden(self, bot_id, hidden):
        try:
            ornis_bots.update(bot_id, {"hidden": bool(hidden)})
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return
        self.changed.emit()

    @Slot(str)
    def remove(self, bot_id):
        if self._occupied(bot_id):
            self.toast.emit(self._t("cron_already", "Ce bot travaille encore"))
            return
        if self._code.bot == bot_id:
            self._code.clearBot()
        self._code._close_bg_bot(bot_id)         # at work while another conversation is shown: it would write itself back
        self.release_worker(bot_id)
        gateways = [dict(g) for g in ornis_gateway.of_bot(bot_id)]
        try:
            ornis_bots.remove(bot_id, confirm=True)
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return
        if gateways:
            self._meet.removed_bot(bot_id, gateways)
        if getattr(self._code, "bot", "") == bot_id:
            self._code.clearBot()
        self.changed.emit()

    @Slot(str, result="QVariantList")
    def routines(self, bot_id):
        """Cron tasks attached to this bot (shown as Routines)."""
        out = []
        for t in ornis_cron.tasks():
            if t.get("bot") != bot_id:
                continue
            out.append({
                "id": t.get("id"), "title": t.get("title") or t.get("id"),
                "description": t.get("description") or "",
                "schedule": t.get("schedule"), "scheduleLabel": t.get("scheduleLabel"),
                "prompt": t.get("prompt") or "", "paused": bool(t.get("paused")),
                "next_run": t.get("next_run"), "kind": t.get("kind") or "chat",
            })
        return out

    @Slot(str, "QVariantMap", result="QVariantMap")
    def patchRoutine(self, task_id, fields):
        try:
            updated = ornis_cron.patch(task_id, dict(fields or {}), self._lang())
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return {}
        self.changed.emit()
        return {
            "id": updated.get("id"), "title": updated.get("title"),
            "prompt": updated.get("prompt"), "schedule": updated.get("schedule"),
            "scheduleLabel": updated.get("scheduleLabel"), "paused": updated.get("paused"),
        }

    @Slot(str, str, result="QVariantList")
    def exchange(self, a, b):
        return ornis_bots.read_exchange(a, b, limit=200)

    @Slot(str, "QVariantList", float, float, result="QVariantList")
    def exchangeSpan(self, bot_id, peers, first, last):
        """The messages of one line of exchanges in a bot's thread (its bots, from its first to its last message), in
        order, each with its sender's name and face and its day and hour."""
        import time as _t  # noqa: PLC0415
        from ornis_core.chat import _when  # noqa: PLC0415
        lang = getattr(self._app, "lang", "fr")
        names = {b["id"]: b for b in ornis_bots.list_bots(include_hidden=True)}
        rows = []
        for peer in [str(p) for p in peers or []]:
            rows += [r for r in ornis_bots.read_exchange(bot_id, peer, limit=500)
                     if float(first) - 1 <= float(r.get("at") or 0) <= float(last) + 1]
        rows.sort(key=lambda r: float(r.get("at") or 0))
        out = []
        for r in rows:
            sender = str(r.get("from") or "")
            profile = names.get(sender) or {}
            out.append({"id": str(r.get("id") or ""), "from": sender, "mine": sender == bot_id,
                        "name": profile.get("title") or sender, "face": profile.get("face") or {},
                        "text": str(r.get("text") or ""), "when": _when(float(r.get("at") or 0) or _t.time(), lang)})
        return out

    @Slot(str, str)
    def markSeen(self, bot_id, peer):
        ornis_bots.mark_exchange_seen(bot_id, peer)
        if self._code.bot == bot_id:
            for i, row in enumerate(self._code._items.rows):
                if row.get("kind") == "peer" and (row.get("peer") == peer
                                                  or any(p.get("peer") == peer for p in row.get("peers") or [])):
                    row["unread"] = False
                    self._code._items.touch(i)
        self.changed.emit()

    @Slot(result="QVariantList")
    def shapes(self):
        return list(ornis_bots.SHAPES)

    @Slot(result="QVariantList")
    def colors(self):
        return list(ornis_bots.COLORS)

    @Slot(str, result="QVariantMap")
    def faceFor(self, title):
        return ornis_bots.face_from_name(title)

    @Slot(result="QVariantMap")
    def randomFace(self):
        import random  # noqa: PLC0415
        return {
            "shape": random.choice(list(ornis_bots.SHAPES)),
            "color": random.choice(list(ornis_bots.COLORS)),
            "locked": False,
        }

    @Slot(str, result=str)
    def profilePath(self, bot_id):
        try:
            return str(ornis_bots.bot_dir(bot_id))
        except ValueError:
            return ""

    @Slot(str, result=str)
    def memoryPath(self, bot_id):
        try:
            path = ornis_bots.bot_dir(bot_id) / "memory"
            path.mkdir(parents=True, exist_ok=True)
            return str(path)
        except ValueError:
            return ""

    # ---- export / import (.ornisbot) ---------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def exportInfo(self, bot_id):
        try:
            return ornis_bots.export_info(bot_id)
        except ValueError:
            return {}

    @Slot(str, result=QUrl)
    def exportUrl(self, title):
        """Where « Exporter » proposes to save: Documents, named after the bot."""
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home())
        name = "".join(ch for ch in str(title or "") if ch not in '/\\:*?"<>|').strip()[:80] or "bot"
        return QUrl.fromLocalFile(str(Path(folder) / f"{name}{ornis_bots.EXPORT_SUFFIX}"))

    @Slot(str, str, str, bool, bool)
    def exportTo(self, bot_id, path, kind, history, workspace):
        """Zipped off the window's thread (a workspace can be large); a toast says when it is there."""

        def run():
            try:
                done = ornis_bots.export_bot(bot_id, path, kind=kind, history=history, workspace=workspace)
                self._exported.emit(done["path"], "")
            except (ValueError, OSError) as err:
                self._exported.emit("", said(err, self._t))
        threading.Thread(target=run, daemon=True, name="ornis-bot-export").start()

    def _on_exported(self, path, error):
        if error:
            self.toast.emit(self._t("bots_export_failed", "Export impossible : %1").replace("%1", error))
        else:
            shown = Path(path).name if Path(path).is_absolute() else path     # « Ornis/Bots/Orla.ornisbot »
            self.toast.emit(self._t("bots_exported", "Bot exporté : %1").replace("%1", shown))

    @Slot(str, result="QVariantMap")
    def inspectBot(self, path):
        """What a .ornisbot holds, for the « Nouveau bot » window to fill itself and show before anything is written."""
        try:
            return ornis_bots.inspect_archive(path)
        except (ValueError, OSError):
            self.toast.emit(self._t("bots_import_bad", "Ce fichier n’est pas un bot Ornis"))
            return {}

    @Slot(str, "QVariantMap")
    def importBot(self, path, fields):
        fields = dict(fields or {})
        if fields.get("shape") or fields.get("color"):
            fields["face"] = {"shape": fields.pop("shape", ""), "color": fields.pop("color", "")}

        def run():
            try:
                self._imported.emit(ornis_bots.import_bot(path, fields, lang=self._lang()), "")
            except (ValueError, OSError) as err:
                self._imported.emit(None, said(err, self._t))
            finally:
                spooled = Path(path)
                if spooled.parent == ornis_bots.ROOT / ".spool":     # a copy fetched from the cloud
                    try:
                        spooled.unlink()
                    except OSError:
                        pass
        threading.Thread(target=run, daemon=True, name="ornis-bot-import").start()

    # In the cloud: one folder, Ornis/Bots, where « Exporter › Dans le cloud » writes and « Importer › Depuis le
    # cloud » lists. The file goes through a copy on this computer (the store only reads local archives).
    CLOUD_DIR = "/Ornis/Bots"

    def _cloud(self):
        account = self._app.account() if hasattr(self._app, "account") else None
        if not account:
            return None
        from ornis_chat import Chat as Client  # noqa: PLC0415
        return Client(*account)

    @staticmethod
    def _spool() -> Path:
        path = ornis_bots.ROOT / ".spool"
        path.mkdir(parents=True, exist_ok=True)
        for old in path.glob("*"):              # yesterday's copies: nothing of a bot lingers outside its profile
            try:
                if old.stat().st_mtime < time.time() - 86400:
                    old.unlink()
            except OSError:
                pass
        return path

    @Slot(str, str, bool, bool)
    def exportToCloud(self, bot_id, kind, history, workspace):
        client = self._cloud()
        if not client:
            self.toast.emit(self._t("failed_offline", "Hors ligne"))
            return
        profile = ornis_bots.get(bot_id) or {}
        title = "".join(ch for ch in str(profile.get("title") or bot_id) if ch not in '/\\:*?"<>|').strip()[:80] or "bot"
        if kind == "backup":
            title += " (" + self._t("bots_export_backup", "Sauvegarde") + ")"
        name = title + ornis_bots.EXPORT_SUFFIX

        def run():
            local = self._spool() / f"{bot_id}-{int(time.time() * 1000)}{ornis_bots.EXPORT_SUFFIX}"
            try:
                ornis_bots.export_bot(bot_id, local, kind=kind, history=history, workspace=workspace)
                client.make_folder(self.CLOUD_DIR)
                client.put_file(f"{self.CLOUD_DIR}/{name}", local.read_bytes())
                self._exported.emit(f"{self.CLOUD_DIR.strip('/')}/{name}", "")
            except ValueError as err:
                self._exported.emit("", said(err, self._t))
            except Exception as err:  # noqa: BLE001 - ornis_chat.Error, network
                code = getattr(err, "code", None)
                self._exported.emit("", self._t("failed_offline", "Hors ligne") if code == 0 else said(err, self._t) or "cloud")
            finally:
                try:
                    local.unlink()
                except OSError:
                    pass
        threading.Thread(target=run, daemon=True, name="ornis-bot-export-cloud").start()

    cloudBotsListed = Signal("QVariantList", str)    # rows, problem ("", "offline", "failed")
    cloudBotReady = Signal(str)                      # a local copy, ready for « Importer »

    @Slot()
    def listCloudBots(self):
        client = self._cloud()
        if not client:
            self.cloudBotsListed.emit([], "offline")
            return

        def run():
            try:
                rows = [{"name": r["name"][:-len(ornis_bots.EXPORT_SUFFIX)], "path": r["path"], "size": r["size"]}
                        for r in client.folder(self.CLOUD_DIR)
                        if not r["folder"] and r["name"].endswith(ornis_bots.EXPORT_SUFFIX)]
                self.cloudBotsListed.emit(rows, "")
            except Exception as err:  # noqa: BLE001
                code = getattr(err, "code", None)
                # no Ornis/Bots yet: nothing exported, not a failure
                self.cloudBotsListed.emit([], "" if code == 404 else "offline" if code == 0 else "failed")
        threading.Thread(target=run, daemon=True, name="ornis-bot-cloud-list").start()

    @Slot(str)
    def fetchCloudBot(self, path):
        client = self._cloud()
        if not client:
            self.toast.emit(self._t("failed_offline", "Hors ligne"))
            return

        def run():
            try:
                data = client.get_file(path, limit=ornis_bots.EXPORT_MAX)
                local = self._spool() / f"{int(time.time() * 1000)}{ornis_bots.EXPORT_SUFFIX}"
                local.write_bytes(data)
                self.cloudBotReady.emit(str(local))
            except Exception as err:  # noqa: BLE001
                code = getattr(err, "code", None)
                self._imported.emit(None, self._t("failed_offline", "Hors ligne") if code == 0
                                    else self._t("bots_import_bad", "Ce fichier n’est pas un bot Ornis"))
        threading.Thread(target=run, daemon=True, name="ornis-bot-cloud-get").start()

    def _on_imported(self, profile, error):
        if error or not profile:
            self.toast.emit(self._t("bots_import_failed", "Import impossible : %1").replace("%1", error))
            return
        self.changed.emit()
        self.open(profile["id"])
        info = profile.get("imported") or {}
        text = self._t("bots_imported", "%1 est prêt").replace("%1", profile.get("title") or profile["id"])
        if info.get("routines"):
            text += " · " + self._t("bots_imported_routines", "routines en pause")
        if info.get("missing_skills"):
            text += " · " + self._t("bots_imported_missing", "skills absentes : %1").replace(
                "%1", ", ".join(info["missing_skills"][:4]))
        self.toast.emit(text)

    def _idle_compact(self):
        """Just before the provider's cache forgets a bot's thread (Hermes' cache-edge compaction), and only when a
        real turn came since its last summary: the bot saves its memory (OpenClaw's flush), then the thread is summed
        up. The next message, maybe hours later, then pays a small thread instead of the whole one at full price.
        One bot at a time, never one that is working or has a message waiting (that message goes first)."""
        now = time.time()
        for task, (_bid, began) in list(self._idle_flush.items()):
            if now - began > NEVER_STARTED:          # its end never came (the watchdog's own delay): forgotten
                self._idle_flush.pop(task, None)
        if self._app.pref("code_idle_compact") is False or self._idle_flush:
            return
        import ornis_code  # noqa: PLC0415
        ttl, code = ornis_code.cache_ttl(), self._code
        bg_bots = getattr(code, "_bg_bots", {}) or {}
        for profile in ornis_bots.list_bots(include_hidden=True):
            bid = profile["id"]
            at = ornis_bots.idle_due(bid, ttl, ornis_code.IDLE_LEAD)
            if not at or self._idle_done.get(bid, 0) >= at or profile.get("paused"):
                continue
            if (self._occupied(bid) or bid in bg_bots or ornis_bots.peek_inbound(bid)
                    or (code.bot == bid and (code.busy or code._queued or code._cron_job))):
                continue
            runner = code if code.bot == bid else self._free_worker(bid)
            if runner is None:
                continue
            self._idle_done[bid] = at                # tried once for this turn, whatever happens
            if runner is not code:
                for other in self._workers:          # its conversation was idle in another worker: let it go
                    if other is not runner and other.bot == bid and not other.busy and not other._cron_job:
                        other.clearBot()
            task = f"idle-{bid}-{int(time.time())}"
            if runner.runScheduled(ornis_bots.working_folder(bid), profile.get("title") or bid, ornis_bots.MEMORY_FLUSH,
                                   task, bot=bid, session_id=str(profile.get("session") or "")):
                self._idle_flush[task] = (bid, now)
            return

    def _idle_summarise(self, bid: str):
        """The memory is saved: the thread is summed up now, in the agent that holds it, unless a message came."""
        if ornis_bots.peek_inbound(bid):
            return                                    # someone wrote meanwhile: their message first
        runner = next((c for c in (self._code, *self._workers) if c.bot == bid and not c.busy and not c._cron_job), None)
        if runner is not None:
            runner.idle_summarise()

    def _peer_done(self, task_id, status, summary="", *_):
        self._settle_meet_steers()
        QTimer.singleShot(300, self._flush_mirror)
        self._meet_working.discard(task_id)
        flushed = (self._idle_flush.pop(task_id, None) or ("",))[0]
        if flushed and status == "ok":
            QTimer.singleShot(0, lambda: self._idle_summarise(flushed))
        pending = self._pending.pop(task_id, None)
        stopped = task_id in self._stopping
        self._stopping.discard(task_id)
        # stopped (by the person, from the bot's thread or the group, or by the watchdog): not delivered again. It
        # was tried again 5 s later, three times: « si je les stop ils reprennent automatiquement » (11/11)
        by_hand = False
        for chat in (self._code, *self._workers):
            if task_id in getattr(chat, "stopped_tasks", ()):
                chat.stopped_tasks.discard(task_id)
                by_hand = True
        low = str(summary or "").lower()
        quota = status != "ok" and ("402" in low or "quota" in low or "plan_required" in low)
        dropped = held_first = False
        if pending and (status == "ok" or stopped or by_hand):
            ornis_bots.ack_inbound(pending[0], pending[1])
        elif pending and quota:
            # Ornis's limit: the message waits for its return (tried again every 5 minutes, refused at no cost until
            # then), never dropped, never sent twice
            held_first = ornis_bots.hold_inbound(pending[0], pending[1], time.time() + 300)
        elif pending:
            dropped = ornis_bots.fail_inbound(pending[0], pending[1])     # kept for a retry, dropped after 3 failures
        meet = pending[4] if pending and len(pending) > 4 else None
        if meet:
            self._meet.ended(task_id)
            if dropped and not stopped:
                self._meet.failed(meet["gateway"], meet["message"], str(summary or "")[:120] or self._t("cron_failed", "Échec"))
            elif quota and held_first:
                self._meet.failed(meet["gateway"], meet["message"], "", quota=True)
            elif (stopped or by_hand) and status != "ok":
                self._meet._send(meet["gateway"], ornis_gateway.text_for("stopped", self._lang()), meet["message"])
        if pending and len(pending) > 2 and pending[2]:
            bid, gid = pending[0], pending[2]
            self._typing.pop(bid, None)
            try:
                ornis_bots.update(bid, {"group_turn": ""})       # out of the group turn: its hand-overs stop counting
            except ValueError:
                pass
            if (dropped or (quota and held_first)) and not stopped and ornis_bots.get_group(gid):
                # the room says it, once, in words (a bot that silently stopped « typing » looks broken)
                why = self._t("code_quota") if quota else self._t("cron_failed", "Échec")
                ornis_bots.group_notice(gid, self._t("groups_failed", "%1 n’a pas pu répondre : %2")
                                        .replace("%1", self._title(bid)).replace("%2", why))
            self._reload_group()
        self._code.reloadIndex()
        self.changed.emit()
        if status == "ok":
            QTimer.singleShot(400, self._drain_inbounds)
        else:
            QTimer.singleShot(5000, self._drain_inbounds)      # an error: try again later, not in a tight loop

    def _on_reply(self, task_id, text):
        """A delivered turn ended: a group answer goes to the room; a bot that spoke away from the person gets a
        badge (and a notification for a message that came from another bot)."""
        pending = self._pending.get(task_id)
        if not pending:
            return
        bid, _row_id, gid = pending[0], pending[1], (pending[2] if len(pending) > 2 else "")
        text = str(text or "").strip()
        meet = pending[4] if len(pending) > 4 else None
        if meet:
            self._meet.replied(meet["gateway"], meet["message"], text)
        if gid:
            self._typing.pop(bid, None)
            # already posted by the bot itself (group_post) during this very turn: not twice. Only since the turn
            # began: an answer the same as an earlier one (« OK », « Fait. ») is still posted
            started = float(pending[3]) if len(pending) > 3 else time.time()
            mine = [r for r in ornis_bots.read_group(gid, limit=20)
                    if r.get("from") == bid and float(r.get("at") or 0) >= started]
            if text and any(r.get("text", "").strip() == text for r in mine):
                text = ""
            if text:
                try:
                    ornis_bots.post_group(gid, bid, text, depth=ornis_bots.turn_depth(bid, gid))
                except ValueError:
                    pass
                if gid == self._group and self._front():
                    ornis_bots.update_group(gid, {"read_at": time.time()})
                if gid != self._group or not self._front():
                    try:
                        g = ornis_bots.get_group(gid) or {}
                        ornis_bots.update_group(gid, {"unread": int(g.get("unread") or 0) + 1})
                    except ValueError:
                        pass
                    if not self._front():
                        self._notify(f"{self._title(bid)} · {(ornis_bots.get_group(gid) or {}).get('title') or gid}", text)
            self._reload_group()
        elif text and not self._watching(bid):
            ornis_bots.bump_unread(bid)
        self.changed.emit()

    @staticmethod
    def _front() -> bool:
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
        return QGuiApplication.focusWindow() is not None

    @staticmethod
    def _title(bid: str) -> str:
        return (ornis_bots.get(bid) or {}).get("title") or bid

    def release_worker(self, bot_id: str) -> None:
        """The background worker idle on this bot lets it go (its agent keeps the conversation in memory: another
        agent taking it — the window, a routine's own agent — would have its turns overwritten by a stale copy)."""
        for w in self._workers:
            if w.bot == bot_id and not w.busy and not w._cron_job:
                w.clearBot()

    def _free_worker(self, bid: str):
        """A worker for a new turn of this bot: the one that holds its conversation if idle, else an idle one."""
        if any(w.bot == bid and (w.busy or w._cron_job) for w in self._workers):
            return None
        idle = [w for w in self._workers if not w.busy and not w._cron_job]
        return next((w for w in idle if w.bot == bid), None) or next((w for w in idle if not w.bot), None) \
            or (idle[0] if idle else None)

    def _adoptable(self, bid) -> bool:
        """Its turn runs in a worker the window can take live (CodeChat.adopt): its thread opens now."""
        runner = next((w for w in self._workers if w.bot == bid and (w.busy or w._cron_job)), None)
        return runner is not None and self._code.can_adopt(runner)

    def _occupied(self, bid):
        cron = getattr(self._code, "_bot_cron", None)
        return bool((cron and cron.bg_bot(bid))
                    or any(w.bot == bid and (w.busy or w._cron_job) for w in self._workers))

    def _stop_silent(self):
        """A bot answering a group or another bot whose agent stopped giving news (a stalled model call, a tool
        waiting forever) kept « écrit… » in the room for hours (09/11, Cloé): stopped after 15 min without news, or
        an hour in all, and the room says it."""
        now = time.time()
        for task, p in list(self._pending.items()):
            if task in self._stopping:
                continue
            bid, gid, began = p[0], (p[2] if len(p) > 2 else ""), (float(p[3]) if len(p) > 3 else now)
            holder = self._holder(task)
            meet = p[4] if len(p) > 4 else None
            if (meet and holder is not None and task not in self._meet_working and now - began > MEET_WORKING
                    and holder.task_running(task)):
                self._meet_working.add(task)         # the phone sees no answer for minutes: told once it goes on
                self._meet._send(meet["gateway"], ornis_gateway.text_for("working", self._lang()), meet["message"])
            if holder is None:
                # nobody holds it any more and its end never came: the bot and the room are free again (it kept
                # « écrit… » and its orange dot for ever), the message is tried again
                if now - began > 60:
                    self._pending.pop(task, None)
                    if self._typing.get(bid) == gid:
                        self._typing.pop(bid, None)
                    ornis_bots.fail_inbound(bid, p[1])
                    self.changed.emit()
                continue
            # set aside when another conversation opened, or still waiting for an agent that never came: the
            # watchdog looked only at a busy turn in front or in a worker, so these stayed stuck until Plume restarted
            if holder.task_running(task):
                quiet = now - max(began, holder.task_activity(task))
                if quiet < SILENT_TURN and now - began < LONG_TURN:
                    continue
            elif now - max(began, holder.task_activity(task)) < NEVER_STARTED:
                continue
            self._stopping.add(task)
            holder.stop_task(task)
            if gid and ornis_bots.get_group(gid):
                ornis_bots.group_notice(gid, self._t("groups_stuck", "%1 ne donnait plus de nouvelles : tour arrêté. "
                                                     "Relancez-le en le mentionnant.").replace("%1", self._title(bid)))
                self._reload_group()

    def _meet_people(self, bid: str, row: dict) -> tuple:
        """The people of a Meet conversation, and whether the bot's conversation must be told them: its first Meet
        turn there (since Plume started, or in a new session of the bot), or someone came or left. Sent each time,
        they would cost tokens at every message for nothing."""
        session = str((ornis_bots.get(bid) or {}).get("session") or "")
        people = (session, tuple(sorted(ornis_gateway.people_of(row).items())))
        return people, bool(people[1]) and self._rosters.get((bid, int(row.get("gateway") or 0))) != people

    def _steer_meet(self, bid: str):
        """A message from Meet while this bot works, as in a messaging app: read by the turn under way when that turn
        answers the same Meet conversation (its answer goes there), else acknowledged once (« je lis juste après »)."""
        if ornis_gateway._held is None:
            return                                   # the process that listens to Meet does it
        row = ornis_bots.waiting_meet(bid)
        if not row:
            return
        gid, thread = int(row.get("gateway") or 0), int(row.get("thread") or 0)
        task = next((t for t, p in self._pending.items() if p[0] == bid and len(p) > 4 and p[4]
                     and p[4]["gateway"] == gid and int(p[4].get("thread") or 0) == thread), None)
        holder = self._holder(task) if task else None
        # an image waits for a turn of its own: read mid-turn, the bot would only get its path
        if holder is not None and holder.task_running(task) and not ornis_gateway.has_images(row):
            ornis_bots.mark_inbound(bid, row["id"])  # taken: what comes next waits apart
            key = f"{bid}|{row['id']}"
            people, fresh = self._meet_people(bid, row)
            if holder.steer_external(bid, ornis_gateway.prompt(row, fresh), key):
                self._rosters[(bid, gid)] = people
                messages = [int(p.get("message") or 0) for p in row.get("parts") or [] if p.get("message")]
                self._meet_steers[key] = (bid, row["id"], gid, messages)
                for msg in messages:
                    self._meet.started(gid, msg)
                return
            ornis_bots.unmark_inbound(bid, row["id"])
        if ornis_bots.flag_inbound(bid, row["id"], "busy_said"):
            self._meet._send(gid, ornis_gateway.text_for("busy", self._lang()), int(row.get("message") or 0))

    def _settle_meet_steers(self):
        """A turn ended: the Meet messages it read are done (its answer covered them), the others wait as usual."""
        chats = (self._code, *self._workers)
        for key, (bid, row_id, gid, messages) in list(self._meet_steers.items()):
            read = any(key in c.steered_external for c in chats)
            unread = any(key in c.unsteered_external for c in chats)
            if not (read or unread):
                continue
            for c in chats:
                c.steered_external.discard(key)
                c.unsteered_external.discard(key)
            self._meet_steers.pop(key, None)
            if read:
                ornis_bots.ack_inbound(bid, row_id)
                for msg in messages:
                    self._meet._react(gid, msg, "👀", remove=True)
                    self._meet._react(gid, msg, "✅")
            else:
                ornis_bots.unmark_inbound(bid, row_id)

    def _holder(self, task: str):
        """The chat (window or worker) holding this delivered turn, in front or set aside."""
        return next((c for c in (self._code, *self._workers) if c.holds_task(task)), None)

    def _flush_mirror(self):
        """« Tout renvoyer ici »: what the bots said outside of Meet, posted in their conversation, in order (only the
        process that listens to Meet posts: the others leave it in the outbox, ornis_bots.mirror_put)."""
        if ornis_gateway._held is None:
            return
        lang, out = self._lang(), []
        for profile in ornis_bots.list_bots(include_hidden=True):
            if not (ornis_bots.bot_dir(profile["id"]) / "meet-out.jsonl").is_file():
                continue
            for row in ornis_bots.mirror_take(profile["id"]):
                gw = ornis_gateway.find(int(row.get("gateway") or 0))
                if gw:                                   # its conversation was removed meanwhile: dropped
                    out.append((int(gw["id"]), ornis_gateway.mirror_text(row, lang)))
        self._meet.post_all(out)

    def _drain_inbounds(self):
        """One delivery at a time, never take over a foreground conversation. Also shows the bots' notifications."""
        self._stop_silent()
        self._flush_mirror()
        self._settle_meet_steers()
        for row in ornis_bots.take_notices():
            bid = str(row.get("bot") or "")
            self._notify(row.get("title") or self._title(bid), row.get("text") or "")
            title = str(row.get("title") or "")
            if bid and ornis_bots.mirror_put(bid, "notice", str(row.get("text") or ""),
                                             title=title if title != self._title(bid) else ""):
                pass                                 # « Tout renvoyer ici »: in its Meet conversation, always
            elif bid and not self._front():
                self._meet.notice(bid, title, str(row.get("text") or ""))
            if bid and not self._watching(bid):
                ornis_bots.bump_unread(bid)
        self._code.syncBotExchanges()
        self.changed.emit()
        # every worker busy is no reason to stop here: the bot open in front answers in the window (09-11/11: three
        # bots stuck in the workers, the new bot open in front never answered « Bonjour »)
        if self._delivering:
            return
        self._delivering = True
        try:
            for profile in ornis_bots.list_bots(include_hidden=True):
                bid = profile["id"]
                code = self._code
                same = code.bot == bid
                bg_bots = getattr(code, "_bg_bots", {}) or {}
                if self._occupied(bid) or bid in bg_bots or (same and (code.busy or code._queued or code._cron_job)):
                    self._steer_meet(bid)                # a Meet message: read in the turn under way, or acknowledged
                    continue
                if profile.get("paused"):
                    continue                          # on pause: what waits for it stays in its inbox
                row = ornis_bots.peek_inbound(bid)
                if not row:
                    continue
                gid = str(row.get("group") or "")
                meet = None
                if row.get("from") == "meet":
                    if ornis_gateway._held is None:
                        continue                       # the process that listens to Meet answers it (and its 👍)
                    gw = ornis_gateway.find(int(row.get("gateway") or 0))
                    if not gw:                         # the gateway was removed meanwhile
                        ornis_bots.ack_inbound(bid, row["id"])
                        continue
                    meet = {"gateway": int(gw["id"]), "message": int(row.get("message") or 0),
                            "thread": int(row.get("thread") or 0)}
                depth = int(row.get("depth") or (0 if gid or meet else 1))
                sender_ok = (gid and row.get("from") == "user") or bool(meet) or bool(ornis_bots.get(row.get("from") or ""))
                if (not gid and depth > PEER_CHAIN_MAX) or not sender_ok or (gid and not ornis_bots.get_group(gid)):
                    ornis_bots.ack_inbound(bid, row["id"])
                    continue
                runner = code if same else self._free_worker(bid)
                if runner is None:
                    continue                          # every worker busy: it waits for the next pass
                if meet:
                    ornis_bots.mark_inbound(bid, row["id"])    # taken: a later message from Meet waits apart
                    row = ornis_bots.peek_inbound(bid) or row   # as merged until now
                    meet["message"] = int(row.get("message") or meet["message"])
                    ornis_bots.update(bid, {"peer_depth": 0})  # a person spoke: the chains between bots start again
                    people, fresh = self._meet_people(bid, row)
                    prompt = ornis_gateway.prompt(row, fresh)
                elif gid:
                    ornis_bots.mark_inbound(bid, row["id"])    # taken: a later message of the room waits apart
                    row = ornis_bots.peek_inbound(bid) or row   # as merged until now
                    depth = int(row.get("depth") or 0)
                    ornis_bots.update(bid, {"group_depth": depth, "group_turn": gid})
                    prompt = ornis_bots.group_prompt(bid, row)
                else:
                    ornis_bots.update(bid, {"peer_depth": depth})
                    prompt = (
                        f"[Bot message from {row.get('from')}]\n\n"
                        f"{row.get('text') or ''}\n\n"
                        "Reply to the sender using bot_message if useful. "
                        "If nothing needs a reply, end with [SILENT]. Do not continue a finished exchange."
                    )
                if runner is not code:
                    for other in self._workers:          # its conversation was idle in another worker: let it go
                        if other is not runner and other.bot == bid and not other.busy and not other._cron_job:
                            other.clearBot()
                task = f"{'group' if gid else 'meet' if meet else 'peer'}-{row['id']}"
                started = runner.runScheduled(ornis_bots.working_folder(bid), profile.get("title") or bid,
                                              prompt, task, bot=bid,
                                              session_id=str(profile.get("session") or ""), gateway=meet)
                if not started:
                    if meet:
                        ornis_bots.unmark_inbound(bid, row["id"])   # merged messages may join it again
                    continue
                self._pending[task] = (bid, row["id"], gid, time.time(), meet)
                if meet:
                    self._rosters[(bid, meet["gateway"])] = people
                if meet:
                    self._meet.started(meet["gateway"], meet["message"])
                if gid:
                    self._typing[bid] = gid
                self.changed.emit()
        finally:
            self._delivering = False

    # ---- groups ------------------------------------------------------------------------------------------------
    def _group_row(self, g: dict) -> dict:
        faces = []
        for mid in g["members"][:4]:
            p = ornis_bots.get(mid) or {}
            faces.append(p.get("face") or {})
        return {
            "id": g["id"], "title": g["title"], "description": g.get("description") or "",
            "members": g["members"], "lead": g["lead"], "reply": g["reply"], "faces": faces,
            "preview": _one_line(ornis_bots.strip_silent(g.get("preview") or "") if "SILENT" in str(g.get("preview") or "")
                                 else g.get("preview") or ""), "when": _when(float(g.get("updated") or 0), self._lang()),
            "unread": 0 if g["id"] == self._group else int(g.get("unread") or 0),
            "current": g["id"] == self._group,
            "busy": any(v == g["id"] for v in self._typing.values()),
        }

    @Property("QVariantList", notify=changed)
    def groups(self):
        q = self._query.lower().strip()
        return [self._group_row(g) for g in ornis_bots.list_groups()
                if not q or q in f"{g['title']} {g.get('description', '')} {' '.join(g['members'])}".lower()]

    @Property(str, notify=changed)
    def groupId(self):
        return self._group

    @Property("QVariantMap", notify=changed)
    def group(self):
        g = ornis_bots.get_group(self._group) if self._group else None
        if not g:
            return {}
        row = self._group_row(g)
        row["folder"] = ornis_bots.group_folder(g["id"])
        row["folderChosen"] = str(g.get("folder") or "")
        row["people"] = [{"id": m, "title": self._title(m), "face": (ornis_bots.get(m) or {}).get("face") or {},
                          "description": (ornis_bots.get(m) or {}).get("description") or "",
                          "lead": m == g["lead"], "typing": self._typing.get(m) == g["id"]} for m in g["members"]]
        return row

    @Property("QVariantList", notify=changed)
    def groupMessages(self):
        return self._group_rows

    @Property(QObject, constant=True)
    def groupRows(self):
        """The open room's messages for its list, the last one first (rows.Rows): each as `modelData`."""
        return self._room_rows

    @Property("QVariantList", notify=changed)
    def typing(self):
        """Who is answering in the open group right now (« Orla écrit… »)."""
        return [{"id": b, "title": self._title(b), "face": (ornis_bots.get(b) or {}).get("face") or {}}
                for b, gid in self._typing.items() if gid == self._group and self._group]

    @Property(bool, notify=changed)
    def groupHasMore(self):
        return bool(self._group) and ornis_bots.group_size(self._group) > len(self._group_rows)

    @Property(int, notify=changed)
    def groupFirstUnread(self):
        """Index of the « Non lu » bar in groupMessages (-1: nothing new since the last visit)."""
        return next((i for i, r in enumerate(self._group_rows) if r.get("unreadStart")), -1)

    @Property(int, notify=changed)
    def groupAnchor(self):
        """Index of the message the person had at the top when they left, scrolled up (-1: the end)."""
        if not self._group_anchor:
            return -1
        return next((i for i, r in enumerate(self._group_rows) if r.get("id") == self._group_anchor), -1)

    @Slot(result=int)
    def loadOlderGroup(self):
        """Scrolled to the top: the page before. Returns how many rows came in (the view keeps its place)."""
        if not self.groupHasMore:
            return 0
        before = len(self._group_rows)
        self._group_limit += PAGE
        self._reload_group()
        self.changed.emit()
        return len(self._group_rows) - before

    @Slot(str)
    def setGroupAnchor(self, message_id):
        """Where the person is in the room (the top message, "" at the end): saved, to come back there."""
        message_id = str(message_id or "")
        if not self._group or message_id == self._group_anchor:
            return
        self._group_anchor = message_id
        try:
            ornis_bots.update_group(self._group, {"anchor": message_id})
        except ValueError:
            pass

    def _reload_group(self):
        if not self._group:
            self._group_rows = []
            return
        rows = []
        prev = None
        lang = self._lang()
        everything = ornis_bots.read_group(self._group, limit=100000)
        # the window holds at least the first unread and the saved place, whatever the page
        need = self._group_limit
        for i, r in enumerate(everything):
            if (r.get("id") == self._group_anchor
                    or (self._group_read_at and float(r.get("at") or 0) > self._group_read_at and r.get("from") != "user")):
                need = max(need, len(everything) - i + 5)
                break
        self._group_limit = need
        marked = False
        for r in everything[-need:]:
            sender = str(r.get("from") or "")
            if sender == "system":
                rows.append({"id": r.get("id"), "from": "system", "system": True, "mine": False, "text": r.get("text") or "",
                             "title": "", "face": {}, "time": "", "day": "", "first": True, "last": True,
                             "_day": prev["_day"] if prev else "", "_at": float(r.get("at") or 0)})
                prev = rows[-1]
                continue
            mine = sender == "user"
            p = {} if mine else (ornis_bots.get(sender) or {})
            at = float(r.get("at") or 0)
            day = time.strftime("%Y-%m-%d", time.localtime(at))
            rows.append({
                "id": r.get("id"), "from": sender, "mine": mine, "text": r.get("text") or "",
                "title": "" if mine else (p.get("title") or sender), "face": p.get("face") or {},
                "badge": str(p.get("badge") or ""),
                "time": time.strftime("%H:%M", time.localtime(at)),
                "day": _day(at, lang) if not prev or prev["_day"] != day else "",
                # one name and one face per run of messages from the same sender (as a chat app)
                "first": not prev or prev["from"] != sender or at - prev["_at"] > 600 or (prev["_day"] != day),
                "_day": day, "_at": at,
            })
            if (not marked and self._group_read_at and at > self._group_read_at and not mine):
                rows[-1]["unreadStart"] = True
                marked = True
            prev = rows[-1]
        for i, r in enumerate(rows):
            nxt = rows[i + 1] if i + 1 < len(rows) else None
            r["last"] = not nxt or nxt["first"]
        self._group_rows = rows

    @Slot(str)
    def openGroup(self, group_id):
        g = ornis_bots.get_group(group_id)
        if not g:
            self.toast.emit(self._t("groups_missing", "Ce groupe n’existe plus"))
            return
        if self._group and self._group != g["id"]:
            self._leave_group()
        self._group = g["id"]
        self._group_limit = PAGE
        self._group_read_at = float(g.get("read_at") or 0)
        self._group_anchor = str(g.get("anchor") or "")
        ornis_bots.update_group(g["id"], {"unread": 0, "read_at": time.time()})
        self._reload_group()
        self.changed.emit()

    def _leave_group(self):
        """Leaving a room: what is there now counts as read."""
        try:
            ornis_bots.update_group(self._group, {"read_at": time.time(), "unread": 0})
        except ValueError:
            pass

    @Slot()
    def closeGroup(self):
        if self._group:
            self._leave_group()
        self._group, self._group_rows = "", []
        self.changed.emit()

    @Slot(str, result=bool)
    def postGroup(self, text):
        text = str(text or "").strip()
        if not self._group or not text:
            return False
        try:
            row = ornis_bots.post_group(self._group, "user", text)
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return False
        for mid in ornis_bots.get_group(self._group)["members"]:
            ornis_bots.update(mid, {"group_depth": 0, "peer_depth": 0})     # a human spoke: the hops start again
        self._group_read_at, self._group_anchor = 0.0, ""                   # you answered: no « Non lu » bar any more
        ornis_bots.update_group(self._group, {"read_at": time.time(), "anchor": ""})
        if not row.get("targets"):
            self.toast.emit(self._t("groups_nobody", "Personne n’est concerné : mentionnez un bot avec @"))
        self._reload_group()
        self.changed.emit()
        QTimer.singleShot(100, self._drain_inbounds)
        return True

    @Slot(str, str, "QVariantList", str, str, str, result=str)
    def createGroup(self, title, description, members, lead, reply, folder=""):
        try:
            g = ornis_bots.create_group({"title": title, "description": description, "members": list(members or []),
                                         "lead": lead, "reply": reply, "folder": folder})
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return ""
        self._resandbox(g["members"])
        self.openGroup(g["id"])
        return g["id"]

    def _resandbox(self, members):
        """A shared folder is writable from an agent's next start: the idle agents of these bots start again."""
        for runner in (self._code, *self._workers):
            agent = getattr(runner, "_agent", None)
            if runner.bot in members and agent is not None and not runner.busy and not runner._cron_job:
                runner._agent = None
                runner._state = "idle"
                threading.Thread(target=agent.close, daemon=True).start()

    @Slot(str, result=str)
    def groupFolder(self, group_id):
        try:
            return ornis_bots.group_folder(group_id)
        except (ValueError, OSError):
            return ""

    @Slot(str, "QVariantMap", result=bool)
    def updateGroup(self, group_id, fields):
        try:
            g = ornis_bots.update_group(group_id, dict(fields or {}))
            if "folder" in (fields or {}) or "members" in (fields or {}):
                self._resandbox(g["members"])
        except ValueError as err:
            self.toast.emit(said(err, self._t))
            return False
        self._reload_group()
        self.changed.emit()
        return True

    @Slot(str)
    def removeGroup(self, group_id):
        ornis_bots.remove_group(group_id)
        if self._group == group_id:
            self._group, self._group_rows = "", []
        self.changed.emit()

    @Slot(str, result="QVariantMap")
    def groupInfo(self, group_id):
        g = ornis_bots.get_group(group_id)
        return dict(g) if g else {}

    @Slot()
    def stopGroup(self):
        """Stop the bots answering in the open group, and what still waits for them there."""
        gid = self._group
        if not gid:
            return
        for task, p in list(self._pending.items()):
            if len(p) > 2 and p[2] == gid:
                self._stopping.add(task)
                holder = self._holder(task)
                if holder is not None:
                    holder.stop_task(task)
        ornis_bots.drop_group_inbox(gid)
        self.changed.emit()


def _day(ts: float, lang: str) -> str:
    local = time.localtime(ts)
    today = time.localtime()
    if local[:3] == today[:3]:
        return {"fr": "Aujourd’hui", "en": "Today", "de": "Heute"}.get(lang, "Today")
    if time.strftime("%Y-%m-%d", local) == time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400)):
        return {"fr": "Hier", "en": "Yesterday", "de": "Gestern"}.get(lang, "Yesterday")
    return time.strftime("%d/%m/%Y", local)


def _when(ts: float, lang: str) -> str:
    if not ts:
        return ""
    age = time.time() - ts
    if age < 60:
        return {"fr": "à l'instant", "en": "now", "de": "gerade"}.get(lang, "now")
    if age < 3600:
        n = int(age // 60)
        return f"{n} min"
    if age < 86400:
        n = int(age // 3600)
        return f"{n} h"
    if age < 86400 * 14:
        n = int(age // 86400)
        return f"{n} j" if lang == "fr" else f"{n}d"
    return time.strftime("%d/%m", time.localtime(ts))
