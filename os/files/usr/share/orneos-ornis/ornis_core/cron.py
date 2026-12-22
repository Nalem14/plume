"""Code-mode local cron: sticky list, schedule timer, background chat/script runs.

Separate from chat.scheduled (cloud). Needs Plume or Ornis running. One chat agent at a time;
scripts may run two in parallel. See ornis_cron for storage and crontab math.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

import ornis_code
import ornis_cron
import ornis_shell
import system
from ornis_core.chat import _when
from ornis_core.words import said

CRON_NOTE = (
    "[Scheduled Code task: nobody is watching. Do not ask questions (decline any ask_user_question). "
    "Pick the reasonable option yourself and say so briefly. Write results into the project folder. "
    "End with two short lines: what you did, and where the files are.]\n\n"
)
# a bot's routine runs in its chat thread: its answer is a chat message there, not a report (the thread shows the
# routine as one line, « Routine « name » », from the name given here: ornis_core/code.py _clean_row_text)
BOT_CRON_NOTE = (
    "[Scheduled Code task: routine « {name} » of this bot; nobody is watching. Do not ask questions (decline any "
    "ask_user_question): pick the reasonable option yourself. Your final answer appears in your chat thread as one "
    "message: a few short lines (what is new, the full path of a file you wrote), no headings, no recap of a recap, "
    "unless your SOUL.md, the person or this routine's prompt asks for another form (then follow it). "
    "Write nothing between tool calls. If nothing is new or worth telling, reply exactly [SILENT].]\n\n"
)
SCRIPT_TIMEOUT = 600
PRECHECK_TIMEOUT = 60
BG_SILENT = 15 * 60       # a routine in the background with no sign of life this long is stuck: stopped
BG_MAX = 60 * 60          # and none runs longer: it holds its conversation (and its bot) meanwhile
BG_PARALLEL = 3           # conversation routines on their own agent at once (each bot's routines still one by one)
ISO_PARALLEL = 3          # bots' routines in a session of their own at once (one per bot: its browser and files)
ISO_KEEP = 30 * 86400     # their sessions are deleted after this (the runs list keeps its line)
ISO_PRUNE_EVERY = 6 * 3600
MAX_SCRIPT_OUT = 12000


class Cron(QObject):
    changed = Signal()
    openSession = Signal(str, str)          # folder, session_id — open a run in Code
    showCode = Signal()                     # switch to Code view without reopening (live cron)
    manageRequested = Signal(str)           # task id ("" = new)
    consentChanged = Signal()
    toast = Signal(str)                     # undoable toast text
    finished = Signal(str, str, str)        # task_id, status, summary — for notifications
    _done = Signal(str, str, str, str, str)  # task_id, status, summary, folder, session
    _register = Signal(str, str, str, str)  # folder, session, title, task_id — from a worker, applied on the GUI thread
    _checked = Signal(str, bool, str, bool)  # task_id, passed, output, manual — a routine's guard (precheck) done

    def __init__(self, app, code):
        super().__init__()
        self._app = app
        self._code = code
        code._bot_cron = self
        self._tasks: list[dict] = []
        self._mtime = 0.0
        self._scripts: set[str] = set()               # the scripts running now (their run ids)
        self._consent = None                # {id, action, task, previous?}
        self._undo = None                   # {task snapshot or id, kind: create|update|delete}
        self._expanded: set[str] = set()
        self._follow: tuple[str, str] | None = None   # (folder, session) open when a background run ends
        # Routines run side by side (09/11: « une autre tâche cron tourne déjà » at the lightning while another
        # bot's routine ran): one in the window, a bot's ones in its background worker (openable live), the others
        # on their own agent. Only a bot's own routines wait for each other: they share its thread.
        self._bg_runs: dict[str, dict] = {}           # run id -> live chat on its own agent: {task, run, session, agent, ctl}
        self._ui_run: dict | None = None              # cron running inside the window's CodeChat
        self._worker_runs: dict[str, dict] = {}       # task id -> a bot's routine in a worker: {run, folder, title, started, bot, ctl}
        # a bot's routine in a session of its own (context « isolated »): never waits for the bot's thread, but one at a
        # time per bot (they share its browser profile and its files). Not in running_bots: the thread stays free.
        self._iso_runs: dict[str, dict] = {}          # run id -> {task, run, session, agent, bot, ctl}
        self._pruned_at = 0.0
        self._prechecking: set[str] = set()           # task ids whose guard command runs now
        self._dirty = False                           # cron.json written by the tick's bookkeeping
        self._done.connect(self._on_done)
        self._register.connect(self._register_session)
        self._checked.connect(self._on_checked)
        self._code.cronDone.connect(self._on_code_cron_done)
        self._code.cronSession.connect(self._on_code_cron_session)
        QTimer.singleShot(0, self._hook_workers)
        self._tick = QTimer(self)
        self._tick.setInterval(20_000)
        self._tick.timeout.connect(self._on_tick)
        self._tick.start()
        self._watch = QTimer(self)
        self._watch.setInterval(1500)
        self._watch.timeout.connect(self._reload_if_changed)
        self._watch.start()
        self._reload()
        QTimer.singleShot(600, lambda: self._notice_ai_changes(None))  # pending from a previous session
        QTimer.singleShot(2500, self._catch_up)

    # ---- QML ------------------------------------------------------------------------------------------------------

    @Property("QVariantList", notify=changed)
    def tasks(self):
        """Project Code cron tasks for the Sessions column (bot routines stay under Bots › Routines)."""
        return [self._view(t) for t in self._tasks if not t.get("bot")]

    @Slot(str, result="QVariantList")
    def botRoutines(self, bot_id):
        bot_id = str(bot_id or "").strip()
        return [self._view(t) for t in self._tasks if t.get("bot") == bot_id]

    @staticmethod
    def _week_day(schedule: str):
        """Where a routine sits on the Atelier's week: (day, time). day: -1 every day, -2 Monday to Friday, 0…6
        Monday…Sunday, -3 another rhythm (hourly, every N minutes, a date…: shown, never moved)."""
        f = str(schedule or "").split()
        if len(f) != 5 or f[2] != "*" or f[3] != "*" or not f[0].isdigit() \
                or not all(h.isdigit() for h in f[1].split(",")):
            return -3, ""
        hm = ", ".join(f"{int(h)}:{int(f[0]):02d}" for h in f[1].split(","))
        if f[4] == "*":
            return -1, hm
        if f[4] == "1-5":
            return -2, hm
        if f[4].isdigit():
            return (int(f[4]) % 7 + 6) % 7, hm
        return -3, hm

    @Property("QVariantList", notify=changed)
    def botWeek(self):
        """Every bot's routines for the Atelier's week (its post-its): the view of each, plus `day` and `time`."""
        out = []
        for t in self._tasks:
            if t.get("bot"):
                day, hm = self._week_day(t.get("schedule") or "")
                out.append({**self._view(t), "day": day, "time": hm})
        return out

    @Slot(str, int, result=str)
    def moveDay(self, task_id, day):
        """A post-it moved on the week: the same hour, another day (0…6 Monday…Sunday) or every day (-1). Saved as
        the Manage sheet does (the cron mode's consent, its undo). Returns "" or an error."""
        t = ornis_cron.get(str(task_id or ""))
        if not t or not t.get("bot"):
            return ""
        was, _hm = self._week_day(t.get("schedule") or "")
        day = int(day)
        if was == -3 or day < -1 or day > 6 or day == was:
            return ""
        f = str(t["schedule"]).split()
        f[4] = "*" if day == -1 else str((day + 1) % 7)
        fields = {k: v for k, v in t.items() if k not in ("next_run", "force_run")}
        return self.save({**fields, "schedule": " ".join(f)})

    @Property("QVariantMap", notify=consentChanged)
    def consent(self):
        return dict(self._consent) if self._consent else {}

    @Property(bool, notify=consentChanged)
    def waiting(self):
        return self._consent is not None

    @Slot(str)
    def _hook_workers(self):
        """The bots' background workers run bot routines too (Bots made them): their ends come here."""
        for w in getattr(self._code, "_bot_peer_workers", None) or []:
            if not getattr(w, "_cron_hooked", False):
                w._cron_hooked = True
                w.cronDone.connect(self._on_code_cron_done)
                w.cronSession.connect(self._on_code_cron_session)

    @property
    def _chat_busy(self) -> bool:
        """Every slot for a conversation routine is taken (the window's, and BG_PARALLEL own agents)."""
        return len(self._bg_runs) >= BG_PARALLEL and self._ui_run is not None

    def running_bots(self) -> set:
        """The bots a conversation routine runs for now (their thread is in use)."""
        bots = {str(r.get("bot") or "") for r in [*self._bg_runs.values(), *self._worker_runs.values()]}
        if self._ui_run:
            bots.add(str(self._ui_run.get("bot") or ""))
        bots.discard("")
        return bots

    def bg_bot(self, bot: str) -> bool:
        """A routine of this bot runs on its own agent (its thread opens once it is done)."""
        return bool(bot) and any(r.get("bot") == bot for r in list(self._bg_runs.values()))

    def _bg_of_session(self, session: str):
        return next((r for r in [*self._bg_runs.values(), *self._iso_runs.values()]
                     if session and r.get("session") == session), None)

    def _iso_busy(self, bot: str) -> bool:
        """A routine of this bot runs in a session of its own now."""
        return bool(bot) and any(r.get("bot") == bot for r in list(self._iso_runs.values()))

    @Slot(str)
    def toggleExpand(self, task_id):
        tid = str(task_id or "")
        if tid in self._expanded:
            self._expanded.discard(tid)
        else:
            self._expanded.add(tid)
        self.changed.emit()

    @Slot(str)
    def manage(self, task_id=""):
        self.manageRequested.emit(str(task_id or ""))

    @Slot(str, str)
    def openRun(self, folder, session_id):
        folder, session_id = str(folder or ""), str(session_id or "")
        if session_id:
            # where it was registered (a bot's routine runs in the bot's working folder, not the task's)
            index = system.read_json(ornis_code.ROOT / "sessions.json", {})
            folder = next((f for f, rows in index.items() if isinstance(rows, list)
                           and any(isinstance(r, dict) and r.get("id") == session_id for r in rows)), folder)
        if not folder or not session_id:
            return
        # Already the live Code conversation (cron running in the UI): just show it
        if (self._code.session == session_id and self._code.folder == folder
                and self._code._agent is not None and self._code._agent.alive()):
            self.openSession.emit(folder, session_id)
            return
        # Background agent still owns the session: a second load would fail with « n'a pas pu être ouverte »
        bg = self._bg_of_session(session_id) or {}
        if bg.get("agent") is not None:
            self._follow = (folder, session_id)
            self.toast.emit(self._t("cron_watch_wait",
                                    "Toujours en cours — la conversation s'ouvrira dès qu'elle est terminée"))
            return
        self.openSession.emit(folder, session_id)

    @Slot(str)
    def pause(self, task_id):
        try:
            ornis_cron.set_paused(task_id, True, self._lang())
            self._reload()
            self.toast.emit(self._t("cron_paused", "Tâche en pause"))
        except ValueError as err:
            self.toast.emit(said(err, self._t))

    @Slot(str)
    def resume(self, task_id):
        try:
            ornis_cron.set_paused(task_id, False, self._lang())
            ornis_cron.bump_next(task_id)
            self._reload()
            self.toast.emit(self._t("cron_resumed", "Tâche reprise"))
        except ValueError as err:
            self.toast.emit(said(err, self._t))

    @Slot(str)
    def runNow(self, task_id):
        task = ornis_cron.get(task_id)
        if not task:
            self.toast.emit(self._t("cron_unknown", "Tâche introuvable"))
            return
        if any(r.get("status") == "running" for r in task.get("runs") or []):
            self.toast.emit(self._t("cron_already", "Cette tâche tourne déjà"))
            return
        started = self._start(task, manual=True)
        if not started:
            # not refused: it goes as soon as its bot (or a slot) is free, the lightning keeps it waiting
            try:
                ornis_cron.patch(task_id, {"force_run": True}, self._lang())
            except ValueError:
                pass
            bot = str(task.get("bot") or "")
            if ornis_cron.context_of(task) == "isolated" and self._iso_busy(bot):
                import ornis_bots  # noqa: PLC0415
                name = (ornis_bots.get(bot) or {}).get("title") or bot
                self.toast.emit(self._t("cron_after_routine", "Une autre routine de %1 tourne : celle-ci part juste après")
                                .replace("%1", name))
            elif bot and bot in self._bot_busy_now():
                import ornis_bots  # noqa: PLC0415
                name = (ornis_bots.get(bot) or {}).get("title") or bot
                self.toast.emit(self._t("cron_after_bot", "%1 finit ce qu’il fait : la routine part juste après")
                                .replace("%1", name))
            else:
                self.toast.emit(self._t("cron_queued", "La routine part dès qu’une autre a fini"))

    @Slot(str)
    def remove(self, task_id):
        task = ornis_cron.get(task_id)
        if not task:
            return
        mode = self._mode()
        if mode == "ask":
            if self._consent:
                self.toast.emit(self._t("cron_busy", "Une autre tâche cron tourne déjà"))
                return
            self._consent = {"id": str(uuid.uuid4()), "action": "delete", "task": task,
                             "title": self._t("cron_confirm_delete", "Supprimer cette tâche cron ?"),
                             "detail": task.get("title") or task.get("id")}
            self.consentChanged.emit()
            return
        self._do_delete(task, undo=mode == "auto")

    @Slot("QVariantMap", result=str)
    def save(self, fields):
        """Create or update from the Manage sheet. Returns \"\" or an error string."""
        try:
            data = dict(fields or {})
            tid = str(data.get("id") or "").strip().lower()
            existing = ornis_cron.get(tid) if tid else None
            if not tid:
                # derive from title
                base = re_slug(str(data.get("title") or "tache"))
                tid = base
                n = 2
                while ornis_cron.get(tid):
                    tid = f"{base}-{n}"
                    n += 1
                data["id"] = tid
            data["folder"] = str(
                data.get("folder") or (existing or {}).get("folder") or self._code.folder or ""
            ).strip()
            if not data["folder"]:
                return self._t("cron_need_folder", "Ouvrez d'abord un dossier Code")
            data["lang"] = self._lang()
            data["schedule"] = ornis_cron.validate_schedule(str(data.get("schedule") or ""))
            mode = self._mode()
            if mode == "ask":
                if self._consent:
                    return self._t("cron_busy", "Une autre tâche cron tourne déjà")
                self._consent = {"id": str(uuid.uuid4()),
                                 "action": "update" if existing else "create",
                                 "task": data, "previous": existing,
                                 "title": self._t("cron_confirm_save", "Enregistrer cette tâche cron ?"),
                                 "detail": data.get("title") or tid}
                self.consentChanged.emit()
                return ""
            row = ornis_cron.upsert(data, create=not existing)
            self._reload()
            if mode in ("edits", "auto"):
                self._undo = {"kind": "update" if existing else "create", "previous": existing, "id": row["id"]}
                self._undo_soon_over()
                self.toast.emit(self._t("cron_saved_undo", "Tâche enregistrée — Annuler"))
            else:
                self.toast.emit(self._t("cron_saved", "Tâche enregistrée"))
            return ""
        except ValueError as err:
            return said(err, self._t)

    @Slot()
    def undoLast(self):
        u = self._undo
        self._undo = None
        if not u:
            return
        try:
            if u["kind"] == "create":
                ornis_cron.remove(u["id"])
            elif u["kind"] == "delete" and u.get("previous"):
                ornis_cron.upsert(u["previous"], create=True)
            elif u["kind"] == "update" and u.get("previous"):
                ornis_cron.upsert(u["previous"], create=False)
            self._reload()
            self.toast.emit(self._t("cron_undone", "Modification annulée"))
        except ValueError as err:
            self.toast.emit(said(err, self._t))

    @Slot(str)
    def answerConsent(self, option):
        c = self._consent
        self._consent = None
        self.consentChanged.emit()
        if not c:
            return
        action, task = c.get("action"), c.get("task") or {}
        if option != "allow":
            try:
                if action == "ai" and (task.get("pending") == "create" or not c.get("previous")):
                    ornis_cron.remove(task.get("id"))
                elif action == "ai" and c.get("previous"):
                    prev = dict(c["previous"])
                    prev.pop("pending", None)
                    prev.pop("pending_previous", None)
                    prev["clear_pending"] = True
                    prev["lang"] = self._lang()
                    ornis_cron.upsert(prev, create=False)
                elif action == "ai":
                    ornis_cron.clear_flag(task.get("id"), "pending")
            except ValueError:
                pass
            self._reload()
            self.toast.emit(self._t("cron_cancelled", "Annulé"))
            QTimer.singleShot(120, lambda: self._notice_ai_changes(None))
            return
        try:
            if action == "delete":
                self._do_delete(task, undo=True)
            elif action in ("create", "update"):
                existing = c.get("previous")
                ornis_cron.upsert(task, create=action == "create" and not existing)
                self._reload()
                self.toast.emit(self._t("cron_saved", "Tâche enregistrée"))
            elif action == "ai":
                self._clear_pending(ornis_cron.get(task["id"]) or dict(task))
                self._reload()
                self.toast.emit(self._t("cron_saved", "Tâche enregistrée"))
        except ValueError as err:
            self.toast.emit(said(err, self._t))
        QTimer.singleShot(120, lambda: self._notice_ai_changes(None))

    @Slot(str, result="QVariantMap")
    def get(self, task_id):
        t = ornis_cron.get(task_id)
        return self._view(t) if t else {}

    @Slot(str, str, int, int, int, result=str)
    def plainSchedule(self, kind, hour="8", minute=0, weekday=1, every=15):
        try:
            return ornis_cron.validate_schedule(ornis_cron.plain_to_cron(kind, hour, minute, weekday, every))
        except ValueError as err:
            return ""

    @Slot(str, result=str)
    def labelOf(self, schedule):
        try:
            return ornis_cron.schedule_label(ornis_cron.validate_schedule(schedule), self._lang())
        except ValueError:
            return str(schedule or "")

    @Slot(str, result="QVariantList")
    def nextTimes(self, schedule):
        try:
            expr = ornis_cron.validate_schedule(schedule)
            return [_when(t, self._lang()) for t in ornis_cron.next_times(expr, 2)]
        except ValueError:
            return []

    @Slot(str, result=str)
    def validateSchedule(self, schedule):
        try:
            return ornis_cron.validate_schedule(schedule)
        except ValueError as err:
            return "!" + said(err, self._t)

    def shutdown(self):
        self._tick.stop()
        self._watch.stop()

    # ---- internals ------------------------------------------------------------------------------------------------

    def _lang(self):
        return getattr(self._app, "lang", None) or getattr(self._app, "_lang", "fr") or "fr"

    def _t(self, key, fallback=""):
        return (getattr(self._app, "_t", None) or {}).get(key, fallback) or fallback

    def _mode(self):
        return str(self._app.pref("code_mode") or "ask")

    def _undo_soon_over(self):
        """« Annuler » lasts as long as its toast: the end of an older one does not take the one shown now."""
        mine = self._undo

        def over():
            if self._undo is mine:
                self._undo = None
        QTimer.singleShot(8000, over)

    @staticmethod
    def _unwatched() -> bool:
        """No Ornis/Plume window has the focus: a scheduled run may bring Code to the front for when the user is back.
        With a window in use, the run never yanks the user out of what they are doing (the list opens it)."""
        return QGuiApplication.focusWindow() is None

    def _do_delete(self, task, undo=False):
        if undo:
            self._undo = {"kind": "delete", "previous": task, "id": task.get("id")}
            self._undo_soon_over()
        ornis_cron.remove(task.get("id"))
        self._reload()
        self.toast.emit(self._t("cron_deleted_undo", "Tâche supprimée — Annuler") if undo
                        else self._t("cron_deleted", "Tâche supprimée"))

    def _reload_if_changed(self):
        mt = ornis_cron.mtime()
        if mt != self._mtime:
            prev = {t["id"]: t for t in self._tasks}
            self._reload()
            self._notice_ai_changes(prev)
            # Deleted outside the app (Ornis via MCP/CLI): no consent card for a delete, but always « Annuler »
            gone = [prev[tid] for tid in prev if not any(t.get("id") == tid for t in self._tasks)]
            if len(gone) == 1:
                self._undo = {"kind": "delete", "previous": gone[0], "id": gone[0].get("id")}
                self._undo_soon_over()
                self.toast.emit(self._t("cron_ai_deleted", "Tâche cron supprimée — Annuler"))

    def _reload(self):
        self._mtime = ornis_cron.mtime()
        self._tasks = ornis_cron.tasks()
        self.changed.emit()

    def _clear_pending(self, task: dict) -> None:
        row = dict(task)
        row.pop("pending", None)
        row.pop("pending_previous", None)
        row["clear_pending"] = True
        row["lang"] = self._lang()
        ornis_cron.upsert(row, create=False)

    def _notice_ai_changes(self, prev: dict | None):
        """MCP wrote cron.json (or app restarted with pending): ask mode may need a card; else clear pending.

        prev=None on startup (every pending create/update needs a look). Otherwise prev is the
        task map from before the reload.
        """
        mode = self._mode()
        startup = prev is None
        prev = prev or {}
        for t in self._tasks:
            tid = t.get("id")
            pending = t.get("pending")
            if pending and t.get("bot"):
                try:
                    self._clear_pending(t)
                    self._reload()
                except ValueError:
                    pass
                continue
            if pending == "create":
                if mode == "ask":
                    if self._consent:
                        return
                    self._consent = {"id": str(uuid.uuid4()), "action": "ai", "task": t,
                                     "title": self._t("cron_confirm_ai", "Ornis a créé une tâche cron"),
                                     "detail": f"{t.get('title') or tid} — {t.get('scheduleLabel') or t.get('schedule')}"}
                    self.consentChanged.emit()
                    return  # one consent card at a time
                try:
                    self._clear_pending(t)
                    self._reload()
                    self.toast.emit(self._t("cron_ai_created", "Tâche cron créée — Annuler"))
                    self._undo = {"kind": "create", "id": tid, "previous": None}
                    self._undo_soon_over()
                except ValueError:
                    pass
            elif pending == "update" and (startup or tid in prev):
                stored = t.get("pending_previous")
                if isinstance(stored, dict) and stored:
                    old = {**t, **stored, "runs": t.get("runs") or []}
                else:
                    old = prev.get(tid) if tid in prev else None
                new = t
                if mode == "ask":
                    if self._consent:
                        return
                    self._consent = {"id": str(uuid.uuid4()), "action": "ai", "task": new, "previous": old,
                                     "title": self._t("cron_confirm_ai_update", "Ornis a modifié une tâche cron"),
                                     "detail": new.get("title") or tid}
                    self.consentChanged.emit()
                    return
                try:
                    self._clear_pending(new)
                    self._reload()
                    self.toast.emit(self._t("cron_saved_undo", "Tâche enregistrée — Annuler"))
                    self._undo = {"kind": "update", "id": tid, "previous": old}
                    self._undo_soon_over()
                except ValueError:
                    pass
            elif pending and not startup and tid in prev and mode != "ask":
                # stale pending from an older build: unblock
                try:
                    self._clear_pending(t)
                    self._reload()
                except ValueError:
                    pass

    def _view(self, t: dict) -> dict:
        if not t:
            return {}
        runs = list(t.get("runs") or [])
        sessions = []
        for r in runs:
            # Show deferred/missed/error even without a session id (otherwise auto skips look like « never ran »)
            if not r.get("session") and r.get("status") not in ("deferred", "missed", "error", "running"):
                continue
            sessions.append({
                "id": r.get("session") or "", "runId": r.get("id"), "status": r.get("status"),
                "summary": r.get("summary") or "",
                "when": _when(float(r.get("started") or 0), self._lang()),
                "folder": t.get("folder"),
            })
        running = any(r.get("status") == "running" for r in runs)
        return {
            "id": t.get("id"), "title": t.get("title") or t.get("id"),
            "description": t.get("description") or "",
            "folder": t.get("folder"), "kind": t.get("kind") or "chat",
            "prompt": t.get("prompt") or "", "command": t.get("command") or "",
            "schedule": t.get("schedule") or "",
            "scheduleLabel": ornis_cron.schedule_label(t.get("schedule") or "", self._lang()),
            "paused": bool(t.get("paused")),
            "bot": t.get("bot") or "",
            "nextRun": _when(float(t["next_run"]), self._lang()) if t.get("next_run") else "",
            "nextRunAt": float(t.get("next_run") or 0),
            "running": running,
            "expanded": t.get("id") in self._expanded,
            "sessions": sessions[:40],
            "shownSessions": sessions[:3],
            "moreSessions": max(0, len(sessions) - 3),
            "runs": [{**r, "when": _when(float(r.get("started") or 0), self._lang())} for r in runs[:20]],
            "pending": t.get("pending") or "",
        }

    def _code_busy(self) -> bool:
        """True when Code is mid-turn (not merely sitting on an idle agent in the folder)."""
        code = self._code
        return bool(getattr(code, "_busy", False) or getattr(code, "_cron_job", None)
                    or getattr(code, "_host", None) or getattr(code, "_queued", None))

    def _stop_stuck(self, now: float) -> None:
        """A background routine that hangs (a call that never returns, a tool waiting forever) would hold its
        conversation and its bot until Plume restarts (« Toujours en cours », 09/11): stopped, its run marked."""
        for tid, wr in list(self._worker_runs.items()):      # a bot's routine in a worker (or taken to the window)
            ctl, runner = wr["ctl"], self._runner_of_job(tid)
            if runner is None or ctl.get("stopped"):
                continue
            beat = max(float(ctl["started"]), runner.task_activity(tid))
            if now - beat >= BG_SILENT or now - ctl["started"] >= BG_MAX:
                ctl["stopped"] = True
                runner.stop_task(tid)        # in front or set aside, also one whose agent never came
        for bg in [*self._bg_runs.values(), *self._iso_runs.values()]:
            self._stop_one(bg, now)

    def _runner_of_job(self, task_id: str):
        """The CodeChat running this routine now: its worker, or the window that took it (adopt), in front or set
        aside when another conversation opened (then it was taken for lost after 30 s, its bot « free » while it ran)."""
        for c in [self._code, *(getattr(self._code, "_bot_peer_workers", None) or [])]:
            if c.holds_task(task_id):
                return c
        return None

    def _stop_one(self, bg: dict, now: float) -> None:
        ctl, agent = bg.get("ctl"), bg.get("agent")
        if not ctl or agent is None or ctl.get("stopped"):
            return
        if now - ctl["beat"] < BG_SILENT and now - ctl["started"] < BG_MAX:
            return
        ctl["stopped"] = True
        session = bg.get("session") or ""

        def stop():
            try:
                if session:
                    agent.cancel(session)
                time.sleep(5)
                agent.close()              # the prompt it waits on fails: the run ends, its conversation is free
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=stop, daemon=True, name="ornis-cron-stop").start()

    def _reap_stale(self, startup: bool = False) -> None:
        """Unblock the scheduler if a run stayed « running » after a lost UI/background handle."""
        now = time.time()
        self._stop_stuck(now)
        # a routine whose worker lost it (cronDone never came, nobody runs it any more): its bot is free again
        for tid, wr in list(self._worker_runs.items()):
            if self._runner_of_job(tid) is None and now - float(wr.get("started") or now) > 30:
                self._worker_runs.pop(tid, None)
        changed = False
        for t in list(ornis_cron.tasks()):
            for r in list(t.get("runs") or []):
                if r.get("status") != "running":
                    continue
                rid = r.get("id")
                if self._ui_run and self._ui_run.get("run") == rid:
                    continue
                if (rid in self._bg_runs or rid in self._iso_runs
                        or any(w.get("run") == rid for w in self._worker_runs.values())):
                    continue
                age = now - float(r.get("started") or 0)
                # chat turns can be long; scripts use SCRIPT_TIMEOUT. Still unblock after 15 min orphan.
                limit = 0 if startup else (SCRIPT_TIMEOUT + 60 if t.get("kind") == "script" else 15 * 60)
                if age <= limit:
                    continue
                try:
                    ornis_cron.update_run(t["id"], rid, {
                        "status": "error", "ended": now,
                        "summary": (self._t("cron_lost", "Interrompue") if startup
                                    else self._t("cron_timeout", "Délai dépassé (10 min)")),
                    })
                    changed = True
                except ValueError:
                    pass
        if changed:
            self._reload()

    def _on_tick(self):
        self._reap_stale()
        now = time.time()
        if now - self._pruned_at > ISO_PRUNE_EVERY:
            self._pruned_at = now
            threading.Thread(target=prune_isolated, daemon=True, name="ornis-cron-prune").start()
        for t in list(self._tasks):
            if t.get("paused") or t.get("pending"):
                continue
            if any(r.get("status") == "running" for r in t.get("runs") or []):
                continue
            force = bool(t.get("force_run"))
            nxt = float(t.get("next_run") or 0)
            if force or (nxt and nxt <= now + 1):
                # Long overdue without a force (the computer slept): the same rule as at startup — the last slot
                # runs if it is recent enough, else it is marked missed
                if not force and now - nxt > 120 and not self._owed(t, now):
                    continue
                # keep force_run until _start begins; never mark MCP/timer as manual
                # (manual bypasses same-folder defer — only the lightning button does that)
                self._start(t, manual=False)
        if self._dirty:
            self._dirty = False
            self._reload()

    def _owed(self, t: dict, now: float) -> bool:
        """An overdue task (app closed or computer asleep): True when its last slot should still run now.

        Otherwise records « missed » (once per slot) and moves next_run on."""
        try:
            prev = ornis_cron.previous_run(t["schedule"], now)
        except ValueError:
            return False
        if not prev:
            return False
        age = now - prev
        period = ornis_cron.period_seconds(t["schedule"])
        last = next((r for r in (t.get("runs") or [])
                     if r.get("status") in ("ok", "error", "deferred", "missed", "skipped")), None)
        try:
            if float((last or {}).get("started") or 0) >= prev - 30:
                ornis_cron.bump_next(t["id"], now)        # that slot already ran (or was marked missed)
                self._dirty = True
                return False
            if age <= ornis_cron.CATCH_UP and age <= period:
                return True                               # one late run for the last slot
            ornis_cron.add_run(t["id"], {
                "id": str(uuid.uuid4()), "started": prev, "ended": now,
                "status": "missed",
                "summary": self._t("cron_missed", "Manquée : l'application était fermée"),
            })
            ornis_cron.bump_next(t["id"], now)
            self._dirty = True
        except ValueError:
            pass
        return False

    def _catch_up(self):
        now = time.time()
        self._reap_stale(startup=True)
        for t in list(ornis_cron.tasks()):
            if t.get("paused") or t.get("pending"):
                continue
            if any(r.get("status") == "running" for r in t.get("runs") or []):
                continue
            # next_run moves forward at every start, defer, creation and edit: only a past one was owed while closed
            # (a task created at 8:05 for « every day at 8:00 » does not owe today's 8:00)
            nxt = float(t.get("next_run") or 0)
            if not nxt or nxt > now:
                continue
            if self._owed(t, now):
                QTimer.singleShot(5000, lambda tid=t["id"]: self._start(ornis_cron.get(tid) or {}, manual=False))
        self._dirty = False
        self._reload()

    def _start(self, task: dict, manual: bool = False, checked: str | None = None) -> bool:
        """Begin a run. Returns True once work has started (or a defer was recorded). `checked`: what the routine's
        guard printed (it passed), joined to its prompt."""
        if not task:
            return False
        tid = task["id"]
        if tid in self._prechecking:
            return False
        task = ornis_cron.get(tid) or task
        if any(r.get("status") == "running" for r in task.get("runs") or []):
            return False
        bot = str(task.get("bot") or "")
        if bot:
            import ornis_bots
            if not ornis_bots.get(bot):
                return False
            if (ornis_bots.get(bot) or {}).get("paused") and not manual:
                try:
                    ornis_cron.add_run(tid, {"id": str(uuid.uuid4()), "started": time.time(), "ended": time.time(),
                                             "status": "deferred", "summary": self._t("bots_paused_skip", "Bot en pause")})
                    ornis_cron.bump_next(tid, time.time())
                    ornis_cron.clear_flag(tid, "force_run")
                except ValueError:
                    pass
                self._reload()
                return True
            task = dict(task, folder=ornis_bots.working_folder(bot))
            # a conversation routine runs in the bot's own thread: it waits for the bot's turn to end. A script does
            # not use the thread: it never waits (09/11: a bot's test script « queued » while the bot was talking)
            # a routine in a session of its own (isolated) does not wait for the thread: only for its bot's other
            # isolated run (they share its browser and files)
            isolated = ornis_cron.context_of(task) == "isolated"
            if task.get("kind") == "chat" and (self._iso_busy(bot) if isolated else bot in self._bot_busy_now()):
                if manual:
                    ornis_cron.patch(tid, {"force_run": True}, self._lang())
                return False
        folder = str(task.get("folder") or "")
        # Only defer when Code is mid-turn on that folder. An idle agent left open used to
        # block every auto tick (manual lightning still worked) — seen 08/11 on Mac.
        if not bot and ornis_cron.defer_for_open_code(
                kind=str(task.get("kind") or ""), folder=folder,
                code_folder=str(self._code.folder or ""),
                agent_alive=bool(self._code._agent is not None and self._code._agent.alive()),
                code_busy=self._code_busy(), manual=manual):
            note = {"started": time.time(), "ended": time.time(), "status": "deferred",
                    "summary": self._t("cron_deferred", "Reportée : vous travaillez déjà dans ce dossier")}
            last = (task.get("runs") or [{}])[0]
            try:
                if last.get("status") == "deferred" and last.get("id"):
                    ornis_cron.update_run(tid, last["id"], note)   # one line per streak, not one every 15 min
                else:
                    ornis_cron.add_run(tid, {"id": str(uuid.uuid4()), **note})
            except ValueError:
                return False
            try:
                ornis_cron.set_next_run(tid, time.time() + ornis_cron.DEFER)
            except ValueError:
                pass
            try:
                ornis_cron.clear_flag(tid, "force_run")
            except ValueError:
                pass
            self._reload()
            return True
        if task.get("kind") == "chat" and checked is None and str(task.get("precheck") or "").strip():
            self._begin_run(tid, manual)
            self._precheck(task, manual)
            return True
        if task.get("kind") == "chat" and ornis_cron.context_of(task) == "isolated":
            if len(self._iso_runs) >= ISO_PARALLEL:
                return False  # keep force_run / due next_run for the next tick
            self._begin_run(tid, manual)
            self._run_isolated(task, precheck=checked or "")
            return True
        if task.get("kind") == "chat":
            if not self._chat_room(bot):
                return False  # keep force_run / due next_run for the next tick
            self._begin_run(tid, manual)
            if checked:
                task = dict(task, prompt=str(task.get("prompt") or "")
                            + f"\n\n[What this routine's check found just now:\n{checked[:8000]}\n]")
            self._run_chat(task)
            return True
        if len(self._scripts) >= 2:
            return False
        self._begin_run(tid, manual)
        self._run_script(task)
        return True

    def _bot_busy_now(self) -> set:
        """The bots whose thread is in use: a turn in the window, in the background, in a worker, or a routine."""
        code = self._code
        busy = set(self.running_bots()) | set(getattr(code, "_bg_bots", {}) or {})
        if code.bot and (code.busy or code._queued or code._cron_job):
            busy.add(code.bot)
        for w in getattr(code, "_bot_peer_workers", None) or []:
            if w.bot and (w.busy or w._cron_job):
                busy.add(w.bot)
        return busy

    def _free_worker(self, bot: str):
        pick = getattr(self._code, "_bot_pick_worker", None)
        return pick(bot) if (bot and pick) else None

    def _chat_room(self, bot: str) -> bool:
        """Somewhere for a conversation routine to run now: the window, a bot's worker, or an own agent."""
        return self._ui_run is None or len(self._bg_runs) < BG_PARALLEL or self._free_worker(bot) is not None

    def _begin_run(self, tid: str, manual: bool) -> None:
        """Clear force_run and advance next_run once we are committed to starting."""
        try:
            ornis_cron.clear_flag(tid, "force_run")
        except ValueError:
            pass
        try:
            ornis_cron.bump_next(tid, time.time())
        except ValueError:
            pass
        self._reload()

    def _run_chat(self, task: dict):
        run_id = str(uuid.uuid4())
        started = time.time()
        ornis_cron.add_run(task["id"], {
            "id": run_id, "started": started, "status": "running",
            "summary": self._t("cron_starting", "Démarrage…"),
        })
        self._reload()
        bot = str(task.get("bot") or "").strip()
        folder = Path(task["folder"])
        session_id = ""
        if bot:
            try:
                import ornis_bots  # noqa: PLC0415
                profile = ornis_bots.get(bot) or {}
                folder = Path(ornis_bots.working_folder(bot))
                session_id = str(profile.get("session") or "")
                # a routine starts a new chain, as a message from the person does: the hops of the last exchange
                # between bots stayed counted, and its bot_message was refused (« limite d'échanges automatiques »)
                ornis_bots.update(bot, {"peer_depth": 0, "group_depth": 0})
            except Exception:  # noqa: BLE001
                pass
        day = datetime.now().strftime("%d %b").lstrip("0")
        title = f"{task.get('title') or task['id']} · {day}"
        name = re.sub(r"[«»\]\[]", "", str(task.get("title") or task["id"]))[:80]
        prompt = (BOT_CRON_NOTE.replace("{name}", name) if bot else CRON_NOTE) + str(task.get("prompt") or "")
        info = {"task": task["id"], "run": run_id, "folder": str(folder), "title": title,
                "started": started, "bot": bot, "ctl": {"started": started, "stopped": False}}

        def in_worker() -> bool:
            # a bot's routine: in its background worker, a real conversation the person can open live (adopt)
            worker = self._free_worker(bot)
            if worker is None:
                return False
            self._worker_runs[task["id"]] = info
            if worker.runScheduled(str(folder), title, prompt, task["id"], bot=bot, session_id=session_id):
                return True
            self._worker_runs.pop(task["id"], None)
            return False

        if self._ui_run is not None:                 # the window runs another routine: never wait for it
            if not in_worker():
                self._run_chat_background(task, run_id, title, prompt, started)
            return
        # Prefer the Code view: the user sees the turn live and can open it from the list
        self._ui_run = info

        def start_ui():
            if self._ui_run is not info:
                return
            if self._code.runScheduled(str(folder), title, prompt, task["id"], bot=bot, session_id=session_id):
                if self._unwatched():
                    self.showCode.emit()
                return
            if bot and self._code.bot == bot and self._code.busy:
                QTimer.singleShot(400, start_ui)
                return
            self._ui_run = None
            if not in_worker():
                self._run_chat_background(task, run_id, title, prompt, started)

        QTimer.singleShot(0, start_ui)

    def _on_code_cron_session(self, task_id, folder, session):
        ui = self._ui_run if (self._ui_run or {}).get("task") == task_id else self._worker_runs.get(task_id)
        if not ui:
            return
        try:
            ornis_cron.update_run(task_id, ui["run"], {
                "session": session,
                "summary": self._t("cron_working", "En cours…"),
            })
        except ValueError:
            pass
        self._register_session(folder, session, ui.get("title") or task_id, task_id)
        self._reload()
        if self._unwatched() and not ui.get("bot") and ui is self._ui_run:
            self.openSession.emit(str(folder), str(session))

    def _on_code_cron_done(self, task_id, status, summary, session):
        if (self._ui_run or {}).get("task") == task_id:
            ui, self._ui_run = self._ui_run, None
        else:
            ui = self._worker_runs.pop(task_id, None)
        if not ui:
            return
        if (ui.get("ctl") or {}).get("stopped") and status != "ok":
            summary = self._t("cron_stuck", "Arrêtée : plus de nouvelles depuis 15 min")
        started = float(ui.get("started") or time.time())
        try:
            ornis_cron.update_run(task_id, ui["run"], {
                "status": status, "summary": (summary or "")[:300], "ended": time.time(),
                "session": session, "duration": round(time.time() - started, 1),
            })
        except ValueError:
            pass
        self._done.emit(task_id, status, summary, str(ui.get("folder") or ""), session or "")

    def _run_chat_background(self, task, run_id, title, prompt, started):
        """When neither the window nor a bot's worker can take it: its own agent (openable once done)."""
        bot = str(task.get("bot") or "").strip()
        for worker in getattr(self._code, "_bot_peer_workers", None) or []:
            if bot and worker.bot == bot and not worker.busy and not worker._cron_job:
                worker.clearBot()        # its idle agent holds the conversation: never two agents on it
        folder = Path(task["folder"])
        resume = ""
        if bot:
            try:
                import ornis_bots  # noqa: PLC0415
                profile = ornis_bots.get(bot) or {}
                folder = Path(ornis_bots.working_folder(bot))
                resume = str(profile.get("session") or "")
            except Exception:  # noqa: BLE001
                pass
        try:
            ornis_cron.update_run(task["id"], run_id, {
                "summary": self._t("cron_background", "En cours en arrière-plan…"),
            })
        except ValueError:
            pass
        self._reload()
        # Held from now (its bot is busy, a slot is taken): the agent takes seconds to start
        ctl = {"started": time.time(), "beat": time.time(), "stopped": False}     # the watchdog's (_reap_stale)
        bg_run = {"task": task["id"], "run": run_id, "session": "", "agent": None, "bot": bot, "ctl": ctl}
        self._bg_runs[run_id] = bg_run

        def work():
            session = ""
            status, summary = "error", self._t("cron_failed", "Échec")
            agent = None
            try:
                account = self._app.account()
                if not account:
                    raise RuntimeError("offline")
                exe = ornis_code.install(lambda *_: None)
                creds = ornis_code.credentials(*account)
                ornis_code.prepare_project(str(folder), self._lang())
                ornis_code.write_home(creds["url"], self._lang(), str(folder),
                                      "high", bot=bot)   # never a setting: DeepSeek reasons « high » (11/11)

                def on_permission(rid, sid, tool, opts):
                    kind = str((tool or {}).get("kind") or "")
                    raw = (tool or {}).get("rawInput") if isinstance((tool or {}).get("rawInput"), dict) else {}
                    verdict = ornis_code.decide("auto", {"kind": kind, "rawInput": raw or {},
                                                         "locations": (tool or {}).get("locations") or [],
                                                         "content": (tool or {}).get("content") or []},
                                                sandboxed=bool(ornis_code.sandbox_kind()), folder=str(folder), bot=bot)
                    if verdict == "ask":
                        verdict = "reject"
                    want = "allow_once" if verdict == "allow" else "reject_once"
                    pick = next((o for o in (opts or []) if isinstance(o, dict) and o.get("kind") == want), None)
                    if agent:
                        outcome = {"outcome": "selected", "optionId": pick.get("optionId")} if pick else {"outcome": "cancelled"}
                        agent.answer(rid, {"outcome": outcome})

                def on_question(rid, sid, qs):
                    if agent:
                        agent.answer(rid, {"action": "decline"})

                last_beat = [0.0]
                said = []                        # the routine's answer, for the bot's searchable history

                def on_update(sid, update):
                    if not isinstance(update, dict):
                        return
                    ctl["beat"] = time.time()
                    kind_ = str(update.get("sessionUpdate") or "")
                    if bot and kind_ == "agent_message_chunk":
                        content = update.get("content")
                        said.append(str(content.get("text") or "") if isinstance(content, dict) else "")
                    elif bot and kind_ == "usage_update":
                        try:
                            import ornis_bots  # noqa: PLC0415
                            ornis_bots.note_usage(bot, int(update.get("used") or 0))
                        except Exception:  # noqa: BLE001
                            pass
                    now = time.time()
                    if now - last_beat[0] < 2.0:
                        return
                    kind = str(update.get("sessionUpdate") or "")
                    label = ""
                    if kind in ("tool_call", "tool_call_update"):
                        label = str(update.get("title") or update.get("kind") or "")[:120]
                    elif kind in ("agent_message_chunk", "agent_thought_chunk"):
                        label = self._t("cron_working", "En cours…")
                    if not label:
                        return
                    last_beat[0] = now
                    try:
                        ornis_cron.update_run(task["id"], run_id, {"summary": label})
                        self._done.emit("", "progress", label, str(folder), session)
                    except ValueError:
                        pass

                agent = ornis_code.Agent(exe, folder, creds["token"],
                                         on_permission=on_permission, on_question=on_question,
                                         on_update=on_update, sandbox=True,
                                         gateway_url=str(creds.get("url") or ""), bot=bot)
                agent.start()
                if resume:
                    agent.load_session(resume)
                    session = resume
                else:
                    created = agent.new_session()
                    session = created.get("sessionId") or ""
                bg_run.update(session=session, agent=agent)
                agent.set_mode(session, "auto")
                self._register.emit(str(folder), session, title, task["id"])
                if bot and session:
                    try:
                        import ornis_bots  # noqa: PLC0415
                        ornis_bots.update(bot, {"session": session})
                    except Exception:  # noqa: BLE001
                        pass
                ornis_cron.update_run(task["id"], run_id, {
                    "session": session, "summary": self._t("cron_working", "En cours…"),
                })
                body = prompt
                if bot:
                    try:
                        import ornis_bots  # noqa: PLC0415
                        bots_cli = str((ornis_code.ROOT / "bin" / "ornis-bots").resolve())
                        body = (ornis_bots.identity_block(bot, bots_cli=bots_cli)
                                + ornis_bots.turn_note(bot, ornis_code.compact_at(bot))
                                + ornis_bots.take_posts_block(bot) + prompt)
                    except Exception:  # noqa: BLE001
                        pass
                said.clear()                     # a resumed thread replays its past: only this turn's answer
                result = agent.prompt(session, [{"type": "text", "text": body}])
                stop = str((result or {}).get("stopReason") or "")
                status = "ok" if stop in ("end_turn", "max_tokens", "") else "error"
                if bot and status == "ok":
                    try:
                        import ornis_bots  # noqa: PLC0415
                        ornis_bots.record_turn(bot, f"[Scheduled Code task: {title}] " + str(task.get("prompt") or ""),
                                               "".join(said), started=started)
                    except Exception:  # noqa: BLE001
                        pass
                summary = self._t("cron_done", "Terminé") if status == "ok" else (stop or summary)
            except ornis_code.Unavailable as err:
                code = err.args[0] if err.args else "failed"
                status, summary = "error", self._t(f"code_{code}", str(code))
            except Exception as err:  # noqa: BLE001
                print("Ornis cron chat:", type(err).__name__, err, flush=True)
                detail = str(err).strip()
                base = self._t("cron_failed", "Échec")
                status, summary = "error", (f"{base} — {detail}" if detail else base)[:300]
            finally:
                if ctl["stopped"]:
                    status, summary = "error", self._t("cron_stuck", "Arrêtée : plus de nouvelles depuis 15 min")
                self._bg_runs.pop(run_id, None)
                try:
                    if agent:
                        agent.close()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    ornis_cron.update_run(task["id"], run_id, {
                        "status": status, "summary": summary[:300], "ended": time.time(),
                        "session": session, "duration": round(time.time() - started, 1),
                    })
                except ValueError:
                    pass                        # task deleted meanwhile: still free the gate below
                self._done.emit(task["id"], status, summary, str(folder), session)

        threading.Thread(target=work, daemon=True, name=f"ornis-cron-{task['id']}").start()

    def _precheck(self, task: dict, manual: bool) -> None:
        """A routine's guard (Hermes' monitor_script): its command runs first, off the window's thread; the routine
        goes on (_on_checked) only when it exits 0 with some output. No model call otherwise."""
        tid = task["id"]
        command = str(task.get("precheck") or "").strip()
        folder = str(task.get("folder") or "")
        if task.get("bot"):
            try:
                import ornis_bots  # noqa: PLC0415
                folder = ornis_bots.working_folder(str(task["bot"]))
            except Exception:  # noqa: BLE001
                pass
        info = ornis_shell.classify(command)
        if info.get("blocked") or ornis_code._against_itself(command, {}) or info.get("sensitive") \
                or info.get("level") == "admin":
            self._skip(tid, self._t("cron_blocked", "Commande refusée"), "error")
            return
        self._prechecking.add(tid)

        def work():
            passed, out = False, ""
            try:
                code, out, _err = run_shell(command, folder or None, PRECHECK_TIMEOUT)
                out = out.strip()[-MAX_SCRIPT_OUT:]
                passed = code == 0 and bool(out)
            except (subprocess.TimeoutExpired, OSError, ValueError) as err:
                out = str(err)[:200]
            self._checked.emit(tid, passed, out, manual)

        threading.Thread(target=work, daemon=True, name=f"ornis-cron-check-{tid}").start()

    def _skip(self, tid: str, summary: str, status: str = "skipped") -> None:
        now = time.time()
        try:
            ornis_cron.add_run(tid, {"id": str(uuid.uuid4()), "started": now, "ended": now, "status": status,
                                     "summary": summary[:300]})
        except ValueError:
            pass
        self._reload()

    def _on_checked(self, tid, passed, out, manual):
        self._prechecking.discard(tid)
        if not passed:
            self._skip(tid, self._t("cron_skipped", "Rien à faire"))
            return
        task = ornis_cron.get(tid)
        if not task or not self._start(task, manual=manual, checked=out):
            try:
                ornis_cron.patch(tid, {"force_run": True}, self._lang())   # its bot is busy: checked again soon
            except ValueError:
                pass

    def _run_isolated(self, task: dict, precheck: str = ""):
        """A bot's routine in a session of its own (Hermes' « cron sessions are fresh per fire »): its first call
        weighs the bot's identity, its last report and the routine, not the whole thread. Its final answer is posted
        to the thread without a model turn (ornis_bots.post_routine); [SILENT] posts nothing. The bot's thread
        (profile « session ») is never touched."""
        import ornis_bots  # noqa: PLC0415
        tid = task["id"]
        bot = str(task.get("bot") or "").strip()
        run_id = str(uuid.uuid4())
        started = time.time()
        ornis_cron.add_run(tid, {"id": run_id, "started": started, "status": "running", "context": "isolated",
                                 "summary": self._t("cron_starting", "Démarrage…")})
        folder = Path(ornis_bots.working_folder(bot))
        name = re.sub(r"[«»\]\[]", "", str(task.get("title") or tid))[:80]
        day = datetime.now().strftime("%d %b").lstrip("0")
        title = f"{task.get('title') or tid} · {day}"
        if bot not in self._bot_busy_now():
            try:
                # a routine starts a new chain, as a message from the person does (not while the thread is in one)
                ornis_bots.update(bot, {"peer_depth": 0, "group_depth": 0})
            except (ValueError, OSError):
                pass
        ctl = {"started": time.time(), "beat": time.time(), "stopped": False}     # the watchdog's (_reap_stale)
        iso = {"task": tid, "run": run_id, "session": "", "agent": None, "bot": bot, "ctl": ctl}
        self._iso_runs[run_id] = iso
        self._reload()

        def work():
            session = ""
            status, summary = "error", self._t("cron_failed", "Échec")
            agent = None
            silent = False
            usage = {"first": 0, "last": 0}
            answer = [""]                       # the text after the last tool call: the routine's final answer
            try:
                account = self._app.account()
                if not account:
                    raise RuntimeError("offline")
                exe = ornis_code.install(lambda *_: None)
                creds = ornis_code.credentials(*account)
                ornis_code.prepare_project(str(folder), self._lang())
                # its own home (routine=True): lighter instructions and tools than the thread's, whose cache stays
                ornis_code.write_home(creds["url"], self._lang(), str(folder), "high", bot=bot, routine=True)

                def on_permission(rid, sid, tool, opts):
                    kind = str((tool or {}).get("kind") or "")
                    raw = (tool or {}).get("rawInput") if isinstance((tool or {}).get("rawInput"), dict) else {}
                    verdict = ornis_code.decide("auto", {"kind": kind, "rawInput": raw or {},
                                                         "locations": (tool or {}).get("locations") or [],
                                                         "content": (tool or {}).get("content") or []},
                                                sandboxed=bool(ornis_code.sandbox_kind()), folder=str(folder), bot=bot)
                    if verdict == "ask":
                        verdict = "reject"
                    want = "allow_once" if verdict == "allow" else "reject_once"
                    pick = next((o for o in (opts or []) if isinstance(o, dict) and o.get("kind") == want), None)
                    if agent:
                        outcome = {"outcome": "selected", "optionId": pick.get("optionId")} if pick else {"outcome": "cancelled"}
                        agent.answer(rid, {"outcome": outcome})

                def on_question(rid, sid, qs):
                    if agent:
                        agent.answer(rid, {"action": "decline"})

                last_beat = [0.0]

                def on_update(sid, update):
                    if not isinstance(update, dict):
                        return
                    ctl["beat"] = time.time()
                    kind = str(update.get("sessionUpdate") or "")
                    if kind == "agent_message_chunk":
                        content = update.get("content")
                        answer[0] += str(content.get("text") or "") if isinstance(content, dict) else ""
                    elif kind == "tool_call":
                        answer[0] = ""          # what it wrote before a tool call is not its answer
                    elif kind == "usage_update":
                        # never ornis_bots.note_usage: that count is the thread's (its summary note)
                        used = int(update.get("used") or 0)
                        usage["first"] = usage["first"] or used
                        usage["last"] = used
                    now = time.time()
                    if now - last_beat[0] < 2.0:
                        return
                    label = ""
                    if kind in ("tool_call", "tool_call_update"):
                        label = str(update.get("title") or update.get("kind") or "")[:120]
                    elif kind in ("agent_message_chunk", "agent_thought_chunk"):
                        label = self._t("cron_working", "En cours…")
                    if not label:
                        return
                    last_beat[0] = now
                    try:
                        ornis_cron.update_run(tid, run_id, {"summary": label})
                        self._done.emit("", "progress", label, str(folder), session)
                    except ValueError:
                        pass

                agent = ornis_code.Agent(exe, folder, creds["token"],
                                         on_permission=on_permission, on_question=on_question,
                                         on_update=on_update, sandbox=True,
                                         gateway_url=str(creds.get("url") or ""), bot=bot, routine=True)
                agent.start()
                session = str(agent.new_session().get("sessionId") or "")
                if not session:
                    raise RuntimeError("no session")
                iso.update(session=session, agent=agent)
                agent.set_mode(session, "auto")
                self._register.emit(str(folder), session, title, tid)
                ornis_cron.update_run(tid, run_id, {"session": session,
                                                    "summary": self._t("cron_working", "En cours…")})
                bots_cli = str((ornis_code.ROOT / "bin" / "ornis-bots").resolve())
                body = ornis_bots.isolated_prompt(bot, ornis_cron.get(tid) or task, bots_cli=bots_cli,
                                                  precheck=precheck,
                                                  project=ornis_code.project_context(str(folder)))
                result = agent.prompt(session, [ornis_code.text_block(body)])
                stop = str((result or {}).get("stopReason") or "")
                status = "ok" if stop in ("end_turn", "max_tokens", "") else "error"
                if status == "ok":
                    text = ornis_bots.strip_silent(answer[0])
                    if text:
                        ornis_bots.post_routine(bot, tid, name, text, run_id=run_id, session=session)
                        ornis_bots.record_turn(bot, f"[Scheduled routine « {name} »] " + str(task.get("prompt") or ""),
                                               text, started=started, source="post", task=tid)
                        try:
                            ornis_cron.set_fields(tid, {"last_output": {"at": time.time(), "run": run_id,
                                                                        "text": text[:ornis_bots.LAST_OUTPUT_MAX]}})
                        except ValueError:
                            pass
                        summary = " ".join(text.split())[:200]
                    else:
                        silent = True
                        summary = self._t("cron_silent", "Rien de neuf")
                else:
                    summary = stop or summary
            except ornis_code.Unavailable as err:
                code = err.args[0] if err.args else "failed"
                status, summary = "error", self._t(f"code_{code}", str(code))
            except Exception as err:  # noqa: BLE001
                print("Ornis cron isolated:", type(err).__name__, err, flush=True)
                detail = str(err).strip()
                base = self._t("cron_failed", "Échec")
                status, summary = "error", (f"{base} — {detail}" if detail else base)[:300]
            finally:
                if ctl["stopped"]:
                    status, summary = "error", self._t("cron_stuck", "Arrêtée : plus de nouvelles depuis 15 min")
                self._iso_runs.pop(run_id, None)
                try:
                    if agent:
                        agent.close()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    ornis_cron.update_run(tid, run_id, {
                        "status": status, "summary": summary[:300], "ended": time.time(), "session": session,
                        "duration": round(time.time() - started, 1), "silent": silent,
                        "context_first": usage["first"], "context_last": usage["last"],
                    })
                except ValueError:
                    pass                        # task deleted meanwhile: still free the bot below
                self._done.emit(tid, status, summary, str(folder), session)

        threading.Thread(target=work, daemon=True, name=f"ornis-cron-iso-{tid}").start()

    def _on_done(self, task_id, status, summary, folder, session):
        if status == "progress":
            self._reload()
            return
        self._reload()
        self.finished.emit(task_id, status, summary)
        task = ornis_cron.get(task_id) or {}
        title = task.get("title") or task_id
        run = (task.get("runs") or [{}])[0]
        opens = session if status == "ok" else ""
        if run.get("context") == "isolated" and status == "ok":
            opens = _bot_session(str(task.get("bot") or ""))      # its post is in the bot's thread: open that
        if hasattr(self._app, "notify") and not run.get("silent"):  # [SILENT]: nothing posted, nothing to tell
            try:
                self._app.notify(title, summary, opens)
            except Exception:  # noqa: BLE001
                pass
        if session and folder:
            self._register_session(folder, session, title, task_id)
        follow, self._follow = self._follow, None
        if follow and follow[1] == session:
            self.openSession.emit(follow[0], follow[1])

    def _register_session(self, folder, session, title, cron_id):
        try:
            idx = ornis_code.ROOT / "sessions.json"
            data = system.read_json(idx, {})
            rows = data.setdefault(folder, [])
            found = next((s for s in rows if s.get("id") == session), None)
            if found is None:
                found = {"id": session, "created": time.time()}
                rows.append(found)
            found["title"] = title
            found["renamed"] = True
            found["cron"] = cron_id
            found["updated"] = time.time()
            task = ornis_cron.get(cron_id) or {}
            bot = str(task.get("bot") or "")
            if bot and (found.get("isolated") or (ornis_cron.context_of(task) == "isolated"
                                                  and session != str(_bot_session(bot)))):
                found["isolated"] = bot     # a run of its own: openable from the routine, never the bot's thread
            elif bot:
                found["bot"] = bot
            system.private_write(idx, json.dumps(data, ensure_ascii=False))
            # refresh CodeChat index if it has one
            if hasattr(self._code, "reloadIndex"):
                self._code.reloadIndex()
            elif hasattr(self._code, "_index"):
                self._code._index = data
                self._code.changed.emit()
        except OSError as err:
            print("Ornis cron index:", err, flush=True)

    def _run_script(self, task: dict):
        command = str(task.get("command") or "").strip()
        info = ornis_shell.classify(command)
        if info.get("blocked") or ornis_code._against_itself(command, {}):
            ornis_cron.add_run(task["id"], {
                "id": str(uuid.uuid4()), "started": time.time(), "ended": time.time(),
                "status": "error",
                "summary": self._t("cron_blocked", "Commande refusée"),
            })
            self._reload()
            self.finished.emit(task["id"], "error", self._t("cron_blocked", "Commande refusée"))
            return
        if info.get("sensitive") or info.get("level") == "admin":
            ornis_cron.add_run(task["id"], {
                "id": str(uuid.uuid4()), "started": time.time(), "ended": time.time(),
                "status": "error",
                "summary": self._t("cron_needs_you", "Cette commande demande un accord : lancez-la à la main"),
            })
            self._reload()
            self.finished.emit(task["id"], "error", self._t("cron_needs_you", "Cette commande demande un accord"))
            return
        run_id = str(uuid.uuid4())
        self._scripts.add(run_id)
        started = time.time()
        ornis_cron.add_run(task["id"], {"id": run_id, "started": started, "status": "running", "summary": ""})
        self._reload()
        folder = Path(task["folder"])

        def work():
            status, summary = "error", ""
            try:
                code, out, err = run_shell(command, str(folder), SCRIPT_TIMEOUT)
                out = (out + err)[-MAX_SCRIPT_OUT:]
                tmp = folder / ".ornis" / "tmp"
                try:
                    tmp.mkdir(parents=True, exist_ok=True)
                    (tmp / f"cron-{task['id']}-{int(started)}.log").write_text(out, encoding="utf-8")
                except OSError:
                    pass
                status = "ok" if code == 0 else "error"
                summary = (out.strip().splitlines() or [f"exit {code}"])[-1][:200]
            except subprocess.TimeoutExpired:
                status, summary = "error", self._t("cron_timeout", "Délai dépassé (10 min)")
            except Exception as err:  # noqa: BLE001
                status, summary = "error", str(err)[:200]
            try:
                ornis_cron.update_run(task["id"], run_id, {
                    "status": status, "summary": summary, "ended": time.time(),
                    "duration": round(time.time() - started, 1),
                })
            except ValueError:
                pass                            # task deleted meanwhile: the slot is still given back
            self._scripts.discard(run_id)
            self._done.emit(task["id"], status, summary, str(folder), "")

        threading.Thread(target=work, daemon=True, name=f"ornis-cron-sh-{task['id']}").start()


def run_shell(command: str, folder: str | None, timeout: float) -> tuple[int, str, str]:
    """A command of a task, all it started stopped at the time limit: only its shell was, and what it had left running
    (`sleep 9999 &`, a server) held its output open, so the task never ended and kept its place (22/12). Its output is
    read as UTF-8, whatever is not is replaced: one accent in another encoding made a good run a failure."""
    how = ({"creationflags": subprocess.CREATE_NO_WINDOW} if system.WINDOWS else {"start_new_session": True})
    proc = subprocess.Popen(command, shell=True, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, encoding="utf-8", errors="replace", **how)

    def stop():
        if system.WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        proc.kill()
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop()
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass                                 # something left on its own holds the pipe: not waited for
        raise
    return proc.returncode, out or "", err or ""


def _bot_session(bot: str) -> str:
    try:
        import ornis_bots  # noqa: PLC0415
        return str((ornis_bots.get(bot) or {}).get("session") or "")
    except Exception:  # noqa: BLE001
        return ""


def prune_isolated(now: float | None = None, keep: float = ISO_KEEP) -> int:
    """Deletes the sessions of bots' isolated routine runs older than `keep` (their folder in the bot's agent home,
    their row in sessions.json). Never a bot's thread. Returns how many went."""
    now = time.time() if now is None else now
    idx = ornis_code.ROOT / "sessions.json"
    gone = 0
    try:
        data = system.read_json(idx, {})
    except OSError:
        return 0
    changed = False
    for folder, rows in list(data.items()):
        if not isinstance(rows, list):
            continue
        kept = []
        for row in rows:
            bot = str((row or {}).get("isolated") or "") if isinstance(row, dict) else ""
            sid = str(row.get("id") or "") if bot else ""
            old = bot and now - float(row.get("updated") or row.get("created") or now) > keep
            if not old or not sid or sid == _bot_session(bot) or not re.fullmatch(r"[A-Za-z0-9-]{8,80}", sid):
                kept.append(row)
                continue
            try:
                # Vibe keeps every session's store under the Code home (config.toml [session_logging] save_dir), a
                # bot's too; its own home is looked at as well
                bases = {ornis_code.home() / "logs" / "session", ornis_code.home(bot) / "logs" / "session"}
            except ValueError:
                kept.append(row)
                continue
            import shutil  # noqa: PLC0415
            for base in bases:
                for path in (base / "unified" / sid, base / "plugins" / "data" / sid):
                    if path.is_dir():
                        shutil.rmtree(path, ignore_errors=True)
            gone += 1
            changed = True
        data[folder] = kept
    if changed:
        try:
            system.private_write(idx, json.dumps(data, ensure_ascii=False))
        except OSError:
            pass
    return gone


def re_slug(text: str) -> str:
    import re as _re
    s = _re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    s = (s[:38] or "tache").strip("-")
    if len(s) < 3:
        s = (s + "-job")[:40]
    if not ornis_cron.ID_RE.match(s):
        s = "tache-" + s[:32]
    return s[:40]
