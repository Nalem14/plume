"""Meet gateways of the bots, in the Ornis window (Plume / Orneos OS): the loop that takes what was written in Meet,
the answers and questions posted back. The cloud side and the formats are in ornis_gateway.

- A thread asks the cloud every few seconds (only while this computer has a gateway), copies the shared files for
  the bot (a voice message is also transcribed), and hands the rows to the window's thread.
- There, each message goes into its bot's inbox (ornis_bots.queue_meet: messages that come quickly make one turn)
  and Bots._drain_inbounds runs the turn as for a group or another bot. Its answer is posted in Meet as the bot.
- A turn that needs an approval asks it in Meet (CodeChat.gatewayAsk): 👍 / 👎 or « oui » / « non » answers it, as
  the card in Plume does; nothing answered in ASK_TIMEOUT is refused.
"""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

import ornis_bots
import ornis_gateway

POLL = 4                 # seconds between two asks while a gateway exists (the cloud answers from its cache)
POLL_IDLE = 300          # without a gateway on this computer: the list is checked now and then
LIST_EVERY = 600


class MeetGateways(QObject):
    changed = Signal()
    toast = Signal(str)
    roomsListed = Signal("QVariantList", str)     # rooms, problem
    peopleListed = Signal(str, "QVariantList", str)   # conversation, its accounts (not the person), problem
    _rows = Signal(list)                           # from the poll thread
    _done = Signal(str, str)                       # (what, error) of an action run off the window's thread

    def __init__(self, bots):
        super().__init__()
        self._bots = bots
        self._app = bots._app
        self._asks: dict[str, dict] = {}           # talk message id of the question -> {gateway, request, task, chat, at}
        self._by_request: dict[str, str] = {}      # request id -> talk message id
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._listed = 0.0
        self._busy = ""
        self._rows.connect(self._take)
        self._done.connect(self._on_done)
        self._asked.connect(self._remember_ask)
        self._unasked.connect(self._refuse_unasked)
        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self._expire)
        self._timer.start()
        threading.Thread(target=self._loop, daemon=True, name="ornis-meet-gateways").start()

    def shutdown(self):
        self._stop.set()
        self._wake.set()

    def _t(self, key, fallback=""):
        return self._bots._t(key, fallback)

    def _lang(self) -> str:
        return self._bots._lang()

    def client(self):
        account = self._app.account() if hasattr(self._app, "account") else None
        return ornis_gateway.Client(*account) if account else None

    def _run(self, what: str, fn):
        """Off the window's thread: the network never freezes it."""
        def run():
            try:
                fn()
                self._done.emit(what, "")
            except ornis_gateway.Error as err:
                self._done.emit(what, err.error or ("offline" if err.code == 0 else str(err.code)))
            except Exception as err:  # noqa: BLE001
                self._done.emit(what, str(err) or "failed")
        threading.Thread(target=run, daemon=True, name=f"ornis-meet-{what}").start()

    def _post(self, client, gateway: int, text: str, reply_to: int = 0, silent: bool = False) -> list:
        """Posted, tried again when the network or the cloud blinks (an answer must not be lost for a second offline)."""
        for wait in (3, 15, 60, 0):
            try:
                return client.post(gateway, text, reply_to, silent)
            except ornis_gateway.Error as err:
                if not wait or err.code not in (0, 429, 502, 503, 504) or self._stop.wait(wait):
                    raise
        return []

    def _send(self, gateway: int, text: str, reply_to: int = 0, silent: bool = False, then=None, lost=None):
        client = self.client()
        if not client or not text.strip():
            if lost:
                lost()
            return

        def run():
            try:
                ids = self._post(client, gateway, text, reply_to, silent)
                if then:
                    then(ids)
            except Exception:  # noqa: BLE001 - offline: the answer stays in the bot's thread in Plume
                if lost:
                    lost()
        threading.Thread(target=run, daemon=True, name="ornis-meet-post").start()

    def post_all(self, items: list[tuple[int, str]]):
        """Several messages, in their order, in one thread (« Tout renvoyer ici »: a routine's post, then an answer)."""
        client = self.client()
        if not client or not items:
            return

        def run():
            for gateway, text in items:
                try:
                    self._post(client, gateway, text)
                except Exception:  # noqa: BLE001 - offline: it stays in the bot's thread in Plume
                    pass
        threading.Thread(target=run, daemon=True, name="ornis-meet-mirror").start()

    def _react(self, gateway: int, message: int, emoji: str, remove: bool = False):
        client = self.client()
        if not client or not message:
            return
        threading.Thread(target=lambda: _quiet(client.react, gateway, message, emoji, remove), daemon=True,
                         name="ornis-meet-react").start()

    # ---- the loop ------------------------------------------------------------------------------------------------
    def _loop(self):
        backoff = 0
        while not self._stop.is_set():
            if not ornis_gateway.listen_lock():
                self._wake.wait(30)          # another window of this account listens (Plume and Ornis together)
                self._wake.clear()
                continue
            client = self.client()
            wait = POLL_IDLE
            try:
                since = time.time() - self._listed
                if client and (since > LIST_EVERY or (not ornis_gateway.local() and since > POLL_IDLE)):
                    self._listed = time.time()
                    client.list()
                    self._sync_faces(client)
                    self.changed.emit()
                if client and ornis_gateway.local():
                    wait = POLL
                    rows = client.poll()
                    if rows:
                        self._rows.emit([self._prepare(client, r) for r in rows])
                backoff = 0
            except ornis_gateway.Error as err:
                # offline, signed out, an older cloud (404): asked again later, a little later each time
                backoff = min(backoff + 1, 6)
                wait = 30 * backoff if err.code in (0, 404, 503) else 60
            except Exception:  # noqa: BLE001
                backoff = min(backoff + 1, 6)
                wait = 30 * backoff
            self._wake.wait(wait)
            self._wake.clear()

    def poke(self):
        """List again now (a gateway was just added or removed)."""
        self._listed = 0.0
        self._wake.set()

    def _prepare(self, client, row: dict) -> dict:
        """The shared files copied for the bot (in the poll thread: the window never waits for a download)."""
        body = row.get("body") or {}
        if row.get("kind") != "message" or not body.get("files") or ornis_gateway.seen(row["id"]):
            return row
        bid = str(row.get("bot") or "")
        if not ornis_bots.get(bid):
            return row
        copied, failed = [], []
        folder = ornis_gateway.files_dir(bid)
        for f in body["files"][:10]:
            name = ornis_gateway.safe_name(f.get("name"))
            try:
                if int(f.get("size") or 0) > ornis_gateway.FILES_MAX:
                    raise ornis_gateway.Error(413)
                data = client.get_file(f["path"])
                dest = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}"
                dest.write_bytes(data)
                item = {"path": str(dest), "name": name}
                mime = str(f.get("mimetype") or "")
                if mime.startswith("audio/") and len(data) < 20 * 1024 * 1024:
                    try:
                        from ornis_chat import Chat  # noqa: PLC0415
                        item["transcript"] = Chat(client.server, client.user, client.password).transcribe(data, mime)
                    except Exception:  # noqa: BLE001 - the bot still has the recording
                        pass
                copied.append(item)
            except Exception:  # noqa: BLE001
                failed.append(name)
        return dict(row, body=dict(body, files=copied, files_failed=failed))

    # ---- what came from Meet, on the window's thread -------------------------------------------------------------
    def _take(self, rows: list):
        done, missing = [], set()
        for row in rows:
            rid = int(row.get("id") or 0)
            if ornis_gateway.seen(rid):
                done.append(rid)
                continue
            try:
                self._take_one(row, missing)
            except Exception:  # noqa: BLE001 - not written down: the cloud gives it again
                continue
            done.append(rid)
        if done:
            ornis_gateway.mark_seen(done)
            client = self.client()
            if client:
                threading.Thread(target=lambda: _quiet(client.ack, done), daemon=True, name="ornis-meet-ack").start()
        self._bots._drain_inbounds()

    def _take_one(self, row: dict, missing: set):
        gid = int(row.get("gateway") or 0)
        bid = str(row.get("bot") or "")
        body = row.get("body") or {}
        gw = ornis_gateway.find(gid) or {}
        if not ornis_bots.get(bid):
            if gid not in missing:
                missing.add(gid)
                lang = self._lang()
                client = self.client()
                if client:
                    def gone():
                        _quiet(client.post, gid, ornis_gateway.text_for("missing", lang))
                        _quiet(client.delete, gid)
                    threading.Thread(target=gone, daemon=True, name="ornis-meet-gone").start()
            return
        if row.get("kind") == "reaction":
            target = str(row.get("message") or "")
            answer = ornis_gateway.reaction_answer(body.get("emoji"))
            if target in self._asks and answer is not None and self._owner_answer(gw, body):
                self._resolve(target, answer)
            return
        if row.get("kind") != "message":
            return
        # « oui » / « non » alone while this conversation has a question waiting: its answer, not a new message
        word = ornis_gateway.answer_word(body.get("text"))
        if word is not None and not body.get("files") and self._owner_answer(gw, body):
            waiting = [m for m, a in self._asks.items() if a["gateway"] == gid]
            if waiting:
                self._resolve(waiting[-1], word)
                return
        if body.get("addressed") is False:
            return                  # « only when named »: a « oui » let through for a question that is no longer there
        owner = str(body.get("author") or "") == str(self._app.account()[1] if self._app.account() else "")
        part = {"message": int(row.get("message") or 0), "text": str(body.get("text") or ""),
                "author": str(body.get("author") or ""), "author_name": str(body.get("authorName") or ""),
                "owner": owner, "files": body.get("files") or [], "files_failed": body.get("files_failed") or [],
                "reply_to": body.get("replyTo") or {},
                "people": [{"id": str(x.get("id") or ""), "name": str(x.get("name") or "")[:64]}
                           for x in (body.get("people") or [])[:30] if isinstance(x, dict) and x.get("id")]}
        item = {"id": f"meet-{row['id']}", "from": "meet", "gateway": gid, "room_name": gw.get("roomName") or "",
                "thread": int(body.get("thread") or 0), "thread_title": str(body.get("threadTitle") or ""),
                "message": part["message"], "parts": [part], "at": time.time()}
        merged = ornis_bots.queue_meet(bid, item)
        profile = ornis_bots.get(bid) or {}
        if profile.get("paused") and not merged:          # said once, not at each message that waits
            self._send(gid, ornis_gateway.text_for("paused", self._lang()), part["message"])
        if not self._bots._watching(bid):
            ornis_bots.bump_unread(bid)

    def _owner_answer(self, gw: dict, body: dict) -> bool:
        """Only the person who set the gateway up answers a question of their bot (never a member of the room)."""
        account = self._app.account() if hasattr(self._app, "account") else None
        return bool(account) and str(body.get("author") or "") == str(account[1])

    # ---- turns ---------------------------------------------------------------------------------------------------
    def started(self, gateway: int, message: int):
        """A turn took the message: 👀 in Meet (« I am on it »)."""
        self._react(gateway, message, "👀")

    def replied(self, gateway: int, message: int, text: str):
        if text.strip():
            self._send(gateway, text, message)
        else:
            # the bot only worked (or said [SILENT]): its 👀 becomes ✅, so the phone knows it is done
            self._react(gateway, message, "👀", remove=True)
            self._react(gateway, message, "✅")

    def failed(self, gateway: int, message: int, why: str, quota: bool = False):
        lang = self._lang()
        text = ornis_gateway.text_for("quota", lang) if quota else ornis_gateway.text_for("failed", lang, why=why)
        self._send(gateway, text, message)

    def ended(self, task: str):
        """The turn is over: its questions still open in Meet are closed."""
        for msg, ask in list(self._asks.items()):
            if ask["task"] == task:
                self._asks.pop(msg, None)
                self._by_request.pop(ask["request"], None)

    def notice(self, bot_id: str, title: str, text: str):
        """notify_user of a bot with a gateway: also written in its Meet conversation (away from the computer); with
        « Tout renvoyer ici » it goes there, always (Bots._drain_inbounds)."""
        for gw in ornis_gateway.of_bot(bot_id)[:1]:
            body = f"🔔 **{title}**\n\n{text}" if title and title != (ornis_bots.get(bot_id) or {}).get("title") else f"🔔 {text}"
            self._send(int(gw["id"]), body)

    # ---- approvals -----------------------------------------------------------------------------------------------
    def connect_chat(self, chat):
        chat.gatewayAsk.connect(lambda task, request, info, c=chat: self._ask(c, task, request, info))
        chat.gatewayAnswered.connect(self._answered_in_plume)

    def _ask(self, chat, task: str, request: str, info: dict):
        pending = self._bots._pending.get(task)
        meet = pending[4] if pending and len(pending) > 4 else None
        if not meet:
            chat.answer_request(request, False)
            return
        gid = int(meet["gateway"])
        text = ornis_gateway.describe_permission(dict(info or {}), self._lang())

        def posted(ids):
            if ids:
                self._asked.emit(str(ids[0]), gid, request, task)
            else:
                self._unasked.emit(task, request)
        # nobody can answer a question that never reached Meet: refused, the turn goes on
        self._send(gid, text, 0, False, posted, lambda: self._unasked.emit(task, request))

    _asked = Signal(str, int, str, str)
    _unasked = Signal(str, str)

    def _refuse_unasked(self, task: str, request: str):
        holder = self._bots._holder(task)
        if holder is not None:
            holder.answer_request(request, False)

    def _remember_ask(self, msg: str, gid: int, request: str, task: str):
        holder = self._bots._holder(task)
        if holder is None:
            return
        self._asks[msg] = {"gateway": gid, "request": request, "task": task, "chat": holder, "at": time.time()}
        self._by_request[request] = msg
        self._react(gid, int(msg), "🔐")

    def _resolve(self, msg: str, allow):
        """allow: True, False, or "always" (« toujours »: yes for good when the card offers it)."""
        ask = self._asks.pop(msg, None)
        if not ask:
            return
        self._by_request.pop(ask["request"], None)
        chat = self._bots._holder(ask["task"]) or ask["chat"]
        ok = chat.answer_request(ask["request"], bool(allow), always=allow == "always")
        if ok:
            self._send(ask["gateway"], ornis_gateway.text_for("allowed" if allow else "refused", self._lang()), int(msg), True)

    def _answered_in_plume(self, request: str, allowed: bool):
        msg = self._by_request.pop(request, None)
        ask = self._asks.pop(msg, None) if msg else None
        if ask:
            self._send(ask["gateway"], ornis_gateway.text_for("allowed" if allowed else "refused", self._lang()), int(msg), True)

    def _expire(self):
        now = time.time()
        for msg, ask in list(self._asks.items()):
            if now - ask["at"] > ornis_gateway.ASK_TIMEOUT:
                self._asks.pop(msg, None)
                self._by_request.pop(ask["request"], None)
                chat = self._bots._holder(ask["task"]) or ask["chat"]
                if chat.answer_request(ask["request"], False):
                    self._send(ask["gateway"], ornis_gateway.text_for("timeout", self._lang()), int(msg), True)

    # ---- the settings of a bot (BotGateways.qml) ------------------------------------------------------------------
    @Slot(str, result="QVariantList")
    def ofBot(self, bot_id):
        return [dict(g) for g in ornis_gateway.of_bot(bot_id)]

    @Property(str, notify=changed)
    def busy(self):
        return self._busy

    @Slot()
    def refresh(self):
        client = self.client()
        if not client:
            return
        self._busy = "list"
        self.changed.emit()
        self._run("list", client.list)

    @Slot()
    def listRooms(self):
        client = self.client()
        if not client:
            self.roomsListed.emit([], "offline")
            return

        def run():
            try:
                self.roomsListed.emit(client.rooms(), "")
            except ornis_gateway.Error as err:
                self.roomsListed.emit([], "offline" if err.code == 0 else "failed")
        threading.Thread(target=run, daemon=True, name="ornis-meet-rooms").start()

    @Slot(str)
    def listPeople(self, token):
        client = self.client()
        if not client or not token:
            self.peopleListed.emit(token, [], "offline")
            return

        def run():
            try:
                self.peopleListed.emit(token, client.participants(token), "")
            except ornis_gateway.Error as err:
                self.peopleListed.emit(token, [], "offline" if err.code == 0 else "failed")
        threading.Thread(target=run, daemon=True, name="ornis-meet-people").start()

    @Slot(str, str, str, str, "QVariantList")
    @Slot(str, str, str, str, "QVariantList", str)
    def add(self, bot_id, room, allow, wake="all", people=None, reply="inline"):
        """room: a conversation's token, or "" for a new conversation of the bot's own."""
        client = self.client()
        profile = ornis_bots.get(bot_id)
        if not client or not profile:
            self.toast.emit(self._t("failed_offline", "Hors ligne"))
            return
        title = profile.get("title") or bot_id
        color = str((profile.get("face") or {}).get("color") or "")
        description = self._t("bots_meet_room_about", "Conversation avec le bot Ornis %1 (sur %2)") \
            .replace("%1", title).replace("%2", ornis_gateway.device()["name"] or "?")

        def run():
            token = room or client.new_room(title, color, description)
            client.create(bot_id, title, token, allow or "owner", wake or "all", list(people or []), profile.get("face"),
                          reply or "inline")
        self._busy = "add"
        self.changed.emit()
        self._run("add", run)

    @Slot(int, str)
    def setAllow(self, gateway_id, allow):
        client = self.client()
        if client:
            self._busy = "update"
            self.changed.emit()
            self._run("update", lambda: client.update(gateway_id, allow=allow))

    @Slot(int, str)
    def setWake(self, gateway_id, wake):
        client = self.client()
        if client:
            self._busy = "update"
            self.changed.emit()
            self._run("update", lambda: client.update(gateway_id, wake=wake))

    @Slot(int, str)
    def setReply(self, gateway_id, reply):
        client = self.client()
        if client:
            self._busy = "update"
            self.changed.emit()
            self._run("update", lambda: client.update(gateway_id, reply=reply))

    @Slot(int, "QVariantList")
    def setPeople(self, gateway_id, people):
        client = self.client()
        if client:
            chosen = [str(p) for p in (people or [])]
            self._busy = "update"
            self.changed.emit()
            self._run("update", lambda: client.update(gateway_id, people=chosen))

    @Slot(str, result="QVariantMap")
    def mirrorOf(self, bot_id):
        """« Tout renvoyer ici » of a bot: {gateway, kinds} ({} when off)."""
        return ornis_bots.mirror_of(str(bot_id or ""))

    @Slot(str, int, "QVariantList")
    def setMirror(self, bot_id, gateway_id, kinds):
        """gateway_id 0 (or no kind): off. One conversation per bot takes everything."""
        gw = ornis_gateway.find(int(gateway_id or 0)) if gateway_id else None
        try:
            ornis_bots.update(str(bot_id), {"meet_mirror": {"gateway": int(gw["id"]), "kinds": [str(k) for k in kinds or []]}
                                            if gw else {}})
        except ValueError:
            return
        if gw and kinds:
            self.toast.emit(self._t("bots_meet_mirror_on", "").replace("%1", str(gw.get("roomName") or "Meet")))
        else:
            self.toast.emit(self._t("bots_meet_mirror_off", ""))
        self.changed.emit()

    @Slot(int)
    def remove(self, gateway_id):
        client = self.client()
        if not client:
            self.toast.emit(self._t("failed_offline", "Hors ligne"))
            return

        def run():
            client.delete(gateway_id)
            ornis_bots.drop_meet_inbox(int(gateway_id))
        self._busy = "remove"
        self.changed.emit()
        self._run("remove", run)

    @Slot(str)
    def openRoom(self, token):
        """The conversation in Meet (the native app when there is one, else the cloud)."""
        account = self._app.account() if hasattr(self._app, "account") else None
        if not account:
            return
        from PySide6.QtCore import QUrl  # noqa: PLC0415
        from PySide6.QtGui import QDesktopServices  # noqa: PLC0415
        QDesktopServices.openUrl(QUrl(f"{account[0].rstrip('/')}/call/{token}"))

    def removed_bot(self, bot_id: str, rows: list[dict]):
        """The bot was deleted: its gateways go (in the cloud too)."""
        client = self.client()
        if not client or not rows:
            return
        threading.Thread(target=lambda: [_quiet(client.delete, int(g["id"])) for g in rows], daemon=True,
                         name="ornis-meet-drop").start()

    def _sync_faces(self, client):
        """The bots' faces in the cloud (Meet draws them): set for gateways made before, changed with the bot's."""
        for gw in ornis_gateway.local():
            profile = ornis_bots.get(str(gw.get("bot") or ""))
            face = ornis_gateway.face_of((profile or {}).get("face"))
            if face and face != (gw.get("face") or {}):
                _quiet(client.update, int(gw["id"]), face=face)

    def renamed_bot(self, bot_id: str, title: str):
        client = self.client()
        rows = ornis_gateway.of_bot(bot_id)
        if client and rows and title:
            threading.Thread(target=lambda: [_quiet(client.update, int(g["id"]), botName=title) for g in rows],
                             daemon=True, name="ornis-meet-rename").start()

    def _on_done(self, what: str, error: str):
        self._busy = ""
        if error:
            key = {"moderator": "bots_meet_err_moderator", "taken": "bots_meet_err_taken", "room": "bots_meet_err_room",
                   "limit": "bots_meet_err_limit", "unavailable": "bots_meet_err_unavailable",
                   "offline": "failed_offline"}.get(error, "bots_meet_err")
            self.toast.emit(self._t(key, "Meet : action impossible"))
        elif what == "add":
            self.toast.emit(self._t("bots_meet_added", "Passerelle Meet prête"))
        elif what == "remove":
            self.toast.emit(self._t("bots_meet_removed", "Passerelle Meet retirée"))
        if what in ("add", "remove", "update"):
            self.poke()
        self.changed.emit()


def _quiet(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception:  # noqa: BLE001
        return None
