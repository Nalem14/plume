"""The « Code » mode of the Ornis window (and of its module in Plume): Ornis works in a folder of the computer.
The engine is ornis_code (Mistral Vibe over ACP, through the cloud's gateway, in the sandbox); here, what the view
shows: the conversations of each project (kept on this computer only), the items of the open one (messages, tool
cards with their diffs and output, the plan, the permissions to give), the mode and what the context weighs.
"""
import difflib
import hashlib
import itertools
import json
import os
import re
import subprocess
import threading
import time
import uuid
from datetime import date, datetime
from pathlib import Path

from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtCore import QAbstractListModel, QByteArray, QDate, QLocale, QModelIndex, QObject, Property, Qt, QTimer, QUrl, Signal, Slot

import ornis_code

import system
from ornis_core import feedback
from ornis_core.chat import _when

# Vibe's warning about an MCP server it could not reach, sent as the answer's text (removed from it, said apart)
MCP_DOWN = re.compile(r"\s*MCP server '([^'\n]+)' failed to connect:[^\n]*")

INDEX = ornis_code.ROOT / "sessions.json"
HISTORY = ornis_code.ROOT / "history.json"     # the messages sent, per folder (↑ in the box brings them back)
DRAFTS = ornis_code.ROOT / "drafts.json"       # what is typed and not sent, per conversation
PASTED = ornis_code.ROOT / "pasted"            # images pasted in the box, until they are sent
# put before the message that replaces one taken back to be edited (hidden when replayed)
RETRACT_NOTE = ("[The user took back their previous message (its file changes, if any, were undone) and replaces it with this one: "
                "follow this one instead.]\n\n")
# put before the next message after « Annuler ces modifications »: the agent's idea of the files is old (hidden when replayed)
# Vibe's own commands that make no sense in Ornis (they need a Mistral account, show Mistral's policy, change the
# engine's setup or install unrelated agents): hidden from « / » and refused when typed. Skills stay (unknown names).
HIDDEN_COMMANDS = {"teleport", "data-retention", "leanstall", "unleanstall", "proxy-setup", "reload", "log", "mcp", "help",
                   "model", "config", "status", "clear", "exit", "quit", "login", "logout", "theme", "terminal-setup", "usage",
                   "feedback", "bug", "upgrade", "update", "vim", "init-config", "setup"}
# put before each message in Plan mode (hidden when replayed): Ornis looks, then proposes; decide("plan") refuses the rest
PLAN_NOTE = ("[Plan mode: read only. Explore the project (read, search, read-only commands), change nothing, then answer with "
             "a numbered plan: the changes you would make, file by file, and how you would check them; write it also to "
             ".ornis/plans/ (allowed in Plan mode). The user runs it afterwards.]\n\n")
# Ask mode (as the « Ask » of IDE assistants): Ornis answers about the project, reads what it needs, changes nothing and
# writes no plan; decide("plan") refuses every write
ASK_NOTE = ("[Ask mode: read only. Answer the question about the project: read, search and run read-only commands as "
            "needed, explain with file paths and short excerpts. Change nothing, write no plan file, do not offer to "
            "apply changes yourself.]\n\n")
UNDONE_NOTE = "[The user undid your last changes: the files are back as they were before that turn. Read them again before editing.]\n\n"
# The model stops half way (Codestral, 02/11: after each file, or with a tool call written as text): the turn goes
# on by itself, a few times per message, with a line that says so. The agent reads why, the user only the line.
CONTINUE_NOTE = "[Ornis: continue] "
CONTINUE_TEXT = {
    "plan": "Continue now with the next items of your plan, in this turn, until everything is done and verified. "
            "Stop only to ask a real question.",
    "tool": "You wrote a tool call as text instead of calling the tool: nothing was run. Call the tool now, then go on "
            "with your plan.",
    # lot 1 of docs/plans/2026-11-10-harness-hermes.md (as the editor extension)
    # lot 4: after a long turn, once an hour per conversation, silent: an offer appears only if something is worth keeping
    "learn": "Your work is done. Look back at this turn: if it worked out a procedure that will come back (several steps, "
             "exact commands, pitfalls met) or taught a lasting fact or preference that is not in the code, offer it to the "
             "user in ONE short sentence (a skill in .ornis/skills, or a memory in .ornis/memory) and write nothing until "
             "they agree. Not the limits of your own tools nor how you got round them: those are ours to fix. If nothing "
             "is worth keeping, reply with an empty message.",
    "empty": "Your last answer was empty. Go on with the task: call a tool, or give your answer.",
    # a bot that answered the person with [SILENT] only (04/12, Hermes replaces it): as in a messaging app, a message
    # written to someone always gets an answer
    "silent": "The person wrote to you directly and your answer was only [SILENT]: they are waiting for a reply. "
              "Answer them now, even in one short sentence. [SILENT] is only for messages from other bots, groups "
              "and routines.",
    "verify": "You changed code ({files}) and ran nothing since. Before you finish, run what proves it works (the tests, "
              "the build, a linter, the script itself), read the result and fix what fails. If it cannot be checked "
              "here, say so plainly and why.",
}
# what « verify » leaves alone: prose and data have nothing to run
PROSE = re.compile(r"\.(md|markdown|mdx|rst|txt|text|adoc|org|log|csv|tsv)$|(^|/)(license|licence|notice|authors|"
                   r"contributors|changelog|codeowners)$", re.I)


def is_code(path: str) -> bool:
    p = str(path or "").replace("\\", "/")
    return bool(p) and not PROSE.search(p) and ".ornis" not in p.split("/")


# near the summary of a Code conversation, save what must last first (the bots have theirs: ornis_bots.turn_note)
FLUSH_AT = 0.75
MEMORY_NOTE = ("[Project memory note: this conversation will be summarised soon and its details lost. Before you go on, "
               "write to .ornis/memory what must outlast it and is not in the code (decisions and why, preferences "
               "learnt, what waits for the user, pitfalls of the project), one fact per file, indexed in "
               ".ornis/memory/MEMORY.md, updating a memory that already covers it; name code by file and function, not "
               "line numbers; never the limits of your own tools or how you worked around them (those are ours to fix, not the project's). Then carry on with the request.\n]\n\n")
MAX_CONTINUE = 3
LEARN_TOOLS = 15                   # a turn this long may teach something to keep (lot 4)
LEARN_EVERY = 3600                 # seconds between two « anything to keep? » in one conversation
TOOL_KEYS = {"command", "path", "file_path", "content", "old_string", "new_string", "todos", "pattern", "query", "url"}
MAX_DIFF = 400                     # lines of a diff shown on a card
MAX_DIFF_INPUT = 4000              # lines of a file past which the card shows counts only (difflib would block the window)
MAX_OUTPUT = 12000                 # characters of a command's output kept on its card
SKIP_DIRS = ornis_code.HEAVY_DIRS | {".vscode", "coverage"}     # generated folders (also Unity's Library, Temp…)
MAX_FILES = 20000                  # files listed for @ in a folder
MAX_ATTACH = 10
KINDS = {"read": "eye", "edit": "edit", "delete": "trash", "move": "move", "search": "search", "execute": "terminal",
         "think": "ornis", "fetch": "globe", "switch_mode": "list", "other": "sparkle"}



MENTION = re.compile(r'(?:^|\s)@(?:"([^"\n]+)"|([^\s@"]+))')


def mentioned(text: str) -> list[str]:
    """The paths named with @ in a message: @src/app.py, or @"A LIRE.txt" when the name has a space (as Claude Code)."""
    return [quoted or bare.rstrip(",;:!?)") for quoted, bare in MENTION.findall(text or "")]

class Items(QAbstractListModel):
    """The items of the open conversation, changed one row at a time (a whole new list would rebuild every card)."""
    KIND, ITEM = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[dict] = []
        # while a conversation is replayed (thousands of pieces): rows change silently, the view is told once at the end
        self.quiet = False
        # what the view shows while `rows` is rebuilt behind it (freeze → settle): the copy of a bot's thread kept on
        # this computer, shown at once, then brought to the replay by a minimal change, never a reset (12/12: the
        # thread opened empty, then at the top, then went down and jumped again)
        self.shown: list[dict] | None = None

    def roleNames(self):
        return {self.KIND: QByteArray(b"kind"), self.ITEM: QByteArray(b"item")}

    def _view(self) -> list[dict]:
        return self.shown if self.shown is not None else self.rows

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._view())

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        view = self._view()
        if not index.isValid() or not 0 <= index.row() < len(view):
            return None
        row = view[index.row()]
        return row.get("kind") if role == self.KIND else dict(row) if role == self.ITEM else None

    def reset(self, rows=()):
        self.beginResetModel()
        self.rows = list(rows)
        self.shown = None
        self.endResetModel()

    @property
    def frozen(self) -> bool:
        return self.shown is not None

    def freeze(self):
        """The view keeps what it shows; `rows` starts empty, to be rebuilt quietly (a replay)."""
        if self.shown is None:
            self.shown = list(self.rows)
        self.rows = []
        self.quiet = True

    def show_extra(self, at: int, row: dict) -> int:
        """A row in what the view shows while frozen (my message written during the replay, the « Non lu » bar)."""
        view = self._view()
        at = max(0, min(at, len(view)))
        self.beginInsertRows(QModelIndex(), at, at)
        view.insert(at, row)
        self.endInsertRows()
        return at

    def view_remove(self, at: int) -> None:
        view = self._view()
        if 0 <= at < len(view):
            self.beginRemoveRows(QModelIndex(), at, at)
            del view[at]
            self.endRemoveRows()

    def thaw(self):
        """A replay given up: the view keeps what it showed, as the rows."""
        if self.shown is not None:
            self.rows, self.shown = self.shown, None
        self.quiet = False

    @staticmethod
    def sig(row: dict) -> tuple:
        """What a row looks like (two rows the same here draw the same): ids and hidden fields left out."""
        return (row.get("kind"), row.get("key"), str(row.get("content") or ""), row.get("when"), row.get("count"),
                row.get("peer"), row.get("title") if row.get("kind") != "tool" else row.get("id"),
                row.get("answer"), bool(row.get("permission")), row.get("unread"))

    def settle(self):
        """The view goes from what it showed to `rows` by removals and insertions only where they differ: what stays
        the same keeps its place on screen (a reset sent the list to its top, then the view had to find its end)."""
        self.quiet = False
        old = self.shown
        if old is None:
            return
        new = self.rows
        a, b = [self.sig(r) for r in old], [self.sig(r) for r in new]
        if a == b:                                   # the usual case: nothing moves, the rows take the new data
            self.shown = None
            if new:
                self.dataChanged.emit(self.index(0), self.index(len(new) - 1), [self.ITEM])
            return
        if len(old) > 4000 or len(new) > 4000:       # too long to compare: once, as before
            self.beginResetModel()
            self.shown = None
            self.endResetModel()
            return
        ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
        cur = old                                    # the view reads it as it changes
        for tag, i1, i2, j1, j2 in reversed(ops):    # from the end: the indices before stay valid
            if tag in ("delete", "replace") and i2 > i1:
                self.beginRemoveRows(QModelIndex(), i1, i2 - 1)
                del cur[i1:i2]
                self.endRemoveRows()
            if tag in ("insert", "replace") and j2 > j1:
                self.beginInsertRows(QModelIndex(), i1, i1 + (j2 - j1) - 1)
                cur[i1:i1] = new[j1:j2]
                self.endInsertRows()
        self.shown = None
        if new:
            self.dataChanged.emit(self.index(0), self.index(len(new) - 1), [self.ITEM])

    def remove(self, at: int) -> None:
        if not 0 <= at < len(self.rows):
            return
        if self.quiet or self.shown is not None:
            del self.rows[at]
            return
        self.beginRemoveRows(QModelIndex(), at, at)
        del self.rows[at]
        self.endRemoveRows()

    def append(self, row: dict) -> int:
        if self.quiet or self.shown is not None:
            self.rows.append(row)
            return len(self.rows) - 1
        self.beginInsertRows(QModelIndex(), len(self.rows), len(self.rows))
        self.rows.append(row)
        self.endInsertRows()
        return len(self.rows) - 1

    def insert(self, at: int, row: dict) -> int:
        at = max(0, min(at, len(self.rows)))
        if self.quiet or self.shown is not None:
            self.rows.insert(at, row)
            return at
        self.beginInsertRows(QModelIndex(), at, at)
        self.rows.insert(at, row)
        self.endInsertRows()
        return at

    def touch(self, at: int) -> None:
        if not self.quiet and self.shown is None and 0 <= at < len(self.rows):
            index = self.index(at)
            self.dataChanged.emit(index, index, [self.ITEM])

    def find(self, key: str, value) -> int:
        for at in range(len(self.rows) - 1, -1, -1):
            if self.rows[at].get(key) == value:
                return at
        return -1


def _text(content) -> str:
    """The text of an ACP content block (or a list of them)."""
    if isinstance(content, list):
        return "".join(_text(c) for c in content)
    if isinstance(content, dict):
        if content.get("type") == "text":
            return str(content.get("text") or "")
        if "content" in content:
            return _text(content["content"])
    return ""


def tool_as_text(text: str) -> bool:
    """True when a reply is only a tool call written out ({"command": "…"}, maybe in a ```json block)."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0].strip()
    if not t.startswith("{") or len(t) > 8000:
        return False
    try:
        data = json.loads(t)
    except ValueError:
        return False
    return isinstance(data, dict) and bool(TOOL_KEYS & set(data))


def repeating(text: str) -> bool:
    """True when the end of a reply is the same passage again and again (a model stuck in a loop: seen 02/11, a
    plugin.json written thousands of times). Looked at once per 2 000 characters, past 8 000: the last 200 characters
    found 8 times or more in the last 12 000. Real code repeats lines, rarely 200 characters in a row so often."""
    n = len(text)
    if n < 8000:
        return False
    tail = text[-200:]
    return len(tail.strip()) >= 40 and text.count(tail, max(0, n - 12000)) >= 8


def diff_lines(path: str, old: str | None, new: str) -> list[dict]:
    """A unified diff as lines for the card: {t: '+'|'-'|' '|'@', s: text}."""
    old_lines = (old or "").splitlines()
    new_lines = (new or "").splitlines()
    if len(old_lines) + len(new_lines) > MAX_DIFF_INPUT:        # a whole big file: its first lines, never a slow diff
        if not old_lines:
            return [{"t": "+", "s": s} for s in new_lines[:MAX_DIFF]] + [{"t": "@", "s": "…"}]
        return [{"t": "@", "s": f"{len(old_lines)} → {len(new_lines)}"}]
    out = []
    for line in difflib.unified_diff(old_lines, new_lines, lineterm="", n=2):
        if line.startswith(("---", "+++")):
            continue
        out.append({"t": "@" if line.startswith("@@") else line[:1] or " ", "s": line[1:] if not line.startswith("@@") else line})
        if len(out) >= MAX_DIFF:
            out.append({"t": "@", "s": "…"})
            break
    return out


_CONV = itertools.count(1)        # an opened conversation's own number: it has one before the agent gives its id


class _NoAgent:
    """An agent start that failed: whose it was (the conversation may be in the background by then)."""
    def __init__(self, conv: str, bot: str = ""):
        self.conv, self.bot = conv, bot


def _emit_safe(signal, *args):
    """From the agent's reader thread: the window may be gone (closing, a test's end) — nothing to tell then."""
    try:
        signal.emit(*args)
    except RuntimeError:
        pass


# A yes asked by a bot's tool through Plume, not by the agent (ornis_cloud.BOT_ASKER: a removal in the cloud): request
# id → {"done": Event, "answer": …}. Module-wide: the card can move from a worker to the window (adopt) and be answered
# from Meet or from either.
EXTERNAL_ASKS: dict[str, dict] = {}


def resolve_external(request: str, kind: str) -> bool:
    """The person answered a card of EXTERNAL_ASKS: allow_once, allow_always or a refusal."""
    box = EXTERNAL_ASKS.pop(str(request), None)
    if box is None:
        return False
    box["answer"] = {"answer": "always" if kind == "allow_always" else "allow" if kind.startswith("allow") else "deny"}
    box["done"].set()
    return True


VIEW_DROP = ("permission", "_step", "_counted", "_repeat", "raw", "retryOutside")


def _view_file(bot: str) -> Path | None:
    try:
        import ornis_bots  # noqa: PLC0415
        return ornis_bots.bot_dir(bot) / "view.json"
    except (ImportError, ValueError):
        return None


def save_view(bot: str, session: str, rows: list[dict]) -> None:
    """The thread as shown, kept beside the bot (12/12/2026): it opens at once from it, before the agent has read
    the conversation again. Tool steps keep only what the bot's thread draws (nothing: they are hidden there). Off
    the window's thread; deleted with the bot, never exported (ornis_bots._EXPORT_FILES)."""
    path = _view_file(bot)
    if path is None or not session or not path.parent.is_dir():
        return
    out = []
    for row in rows:
        kind = row.get("kind")
        if kind in ("unreadmark", "planready", "changes"):
            continue
        if kind == "tool":
            out.append({k: row.get(k) for k in ("kind", "id", "tool", "status", "title")})
            continue
        out.append({k: v for k, v in row.items() if k not in VIEW_DROP})
    data = {"session": session, "at": time.time(), "rows": out}

    def work():
        try:
            system.private_write(path, json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str))
        except (OSError, TypeError, ValueError):
            pass
    threading.Thread(target=work, daemon=True, name="ornis-bot-view").start()


class Reversed(QAbstractListModel):
    """The same rows, the last one first, for a list laid out from its bottom (ListView.BottomToTop) as a messaging
    app: the newest message is its first row, so the list opens on it (only the last messages are made) and stays
    on it while rows arrive or grow, with no jump. Laid out from the top, each new row changed the list's estimate of
    its height and it showed one or two frames up to two screens above its end before coming back (18/12). Every
    change of `source` is told here, mirrored; nothing is kept."""

    def __init__(self, source: QAbstractListModel, parent=None):
        super().__init__(parent)
        self.src = source
        self._n = source.rowCount()         # the rows before the change being told (its « about to » signal)
        source.rowsAboutToBeInserted.connect(self._before_insert)
        source.rowsInserted.connect(self._inserted)
        source.rowsAboutToBeRemoved.connect(self._before_remove)
        source.rowsRemoved.connect(self._removed)
        source.dataChanged.connect(self._changed)
        source.modelAboutToBeReset.connect(self.beginResetModel)
        source.modelReset.connect(self._reset)

    def roleNames(self):
        return self.src.roleNames()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.src.rowCount()

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        n = self.src.rowCount()
        if not index.isValid() or not 0 <= index.row() < n:
            return None
        return self.src.data(self.src.index(n - 1 - index.row()), role)

    def _before_insert(self, parent, first, last):
        n = self.src.rowCount()             # still the count before the insertion
        self.beginInsertRows(QModelIndex(), n - first, n - first + (last - first))

    def _inserted(self, *_):
        self.endInsertRows()

    def _before_remove(self, parent, first, last):
        n = self.src.rowCount()
        self.beginRemoveRows(QModelIndex(), n - 1 - last, n - 1 - first)

    def _removed(self, *_):
        self.endRemoveRows()

    def _changed(self, top, bottom, roles=()):
        n = self.src.rowCount()
        a, b = n - 1 - bottom.row(), n - 1 - top.row()
        if 0 <= a <= b < n:
            self.dataChanged.emit(self.index(a), self.index(b), list(roles or []))

    def _reset(self):
        self.endResetModel()


def load_view(bot: str, session: str) -> list[dict]:
    """The copy of the bot's thread, when it is the one of this very conversation ([] otherwise)."""
    path = _view_file(bot)
    if path is None or not session:
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("session") != session or not isinstance(data.get("rows"), list):
        return []
    return [r for r in data["rows"] if isinstance(r, dict) and r.get("kind")]


def _meet_bubble(row: dict) -> None:
    """A Meet turn in the bot's thread: what was written there, as the person's message, with the conversation's name
    (Message.qml: « via Meet · room »), the files shared with it, never the notes for the model."""
    try:
        import ornis_gateway  # noqa: PLC0415
        seen = ornis_gateway.shown(str(row.get("content") or ""))
    except Exception:  # noqa: BLE001 - the gateway module missing (an old install): the text as it is
        seen = None
    if not seen:
        return
    row.update(content=seen["text"], via="meet", room=seen["room"] + (f" · {seen['thread']}" if seen["thread"] else ""))
    if seen["files"]:
        row["files"] = seen["files"]


def _fresh_bot_thread(bot: str) -> bool:
    """A bot whose conversation cannot be read again (the agent's runtime refuses it: « effect_recovery_failed »
    after Plume quit during a pending approval, then « Session not found ») starts a new one: its SOUL, memory and
    history stay, its next turn is briefed again. It was stuck for good, retried on the dead thread (11/11)."""
    try:
        import ornis_bots  # noqa: PLC0415
        ornis_bots.update(bot, {"session": ""})
        return True
    except (ValueError, OSError, ImportError):
        return False


def _bot_turn_note(bot: str) -> str:
    """The hidden memory line of a bot's turn (ornis_bots.turn_note); never a reason for a turn to fail."""
    try:
        import ornis_bots  # noqa: PLC0415
        return ornis_bots.turn_note(bot, ornis_code.compact_at(bot))
    except Exception:  # noqa: BLE001
        return ""


def _bot_posts(bot: str) -> str:
    """What the bot's routines posted in its thread since its last turn (ornis_bots.take_posts_block), joined once to
    the next message its thread's agent receives; never a reason for a turn to fail."""
    try:
        import ornis_bots  # noqa: PLC0415
        return ornis_bots.take_posts_block(bot)
    except Exception:  # noqa: BLE001
        return ""


def _forget_reads(bot: str, session: str):
    """After a summary, the hook must not point to reads that left the context (ornis_code_hook.forget_reads)."""
    try:
        import ornis_code_hook  # noqa: PLC0415
        ornis_code_hook.forget_reads(str(ornis_code.home(bot)), session or "")
    except Exception:  # noqa: BLE001
        pass


def _k(n: int) -> str:
    """48 213 → « 48 k »."""
    return f"{round(n / 1000)} k" if n >= 1000 else str(n)


def _said(bot: str, session: str):
    """The user just read a sentence of the agent, or sent a message: the hook's silent stretch starts again
    (ornis_code_hook.progress). Never for a bot, which has its own way of talking."""
    if bot or not session:
        return
    try:
        import ornis_code_hook  # noqa: PLC0415
        ornis_code_hook.said(str(ornis_code.home(bot)), session)
    except Exception:  # noqa: BLE001
        pass


def _bot_usage(bot: str, used: int):
    try:
        import ornis_bots  # noqa: PLC0415
        ornis_bots.note_usage(bot, used)
    except Exception:  # noqa: BLE001
        pass


def _bot_cache(bot: str, compacted: bool, flush: bool):
    """A turn of a bot's thread ended: its cache's clock starts again, or the thread was just summed up."""
    try:
        import ornis_bots  # noqa: PLC0415
        if compacted:
            ornis_bots.note_compacted(bot)
        elif not flush:
            ornis_bots.note_turn(bot)
    except Exception:  # noqa: BLE001
        pass


def _bot_record(bot: str, asked: str, answer: str, started: float = 0):
    """A finished turn into the bot's searchable history (off the window's thread: a file append)."""
    if not bot:
        return

    def work():
        try:
            import ornis_bots  # noqa: PLC0415
            ornis_bots.record_turn(bot, asked, answer, started=started)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=work, daemon=True, name="ornis-bot-history").start()


def _from_person(asked: str) -> bool:
    """A bot's turn begun by the person themselves (in Plume, or alone in Meet): a [SILENT] there is no answer."""
    asked = str(asked or "")
    if asked.startswith("[Meet"):
        return "\n**" not in asked                # others wrote in that conversation: silence may be right
    if asked.startswith("/"):
        return False
    try:
        import ornis_bots  # noqa: PLC0415
        return ornis_bots.turn_source(asked) == "person"
    except ImportError:
        return not asked.startswith("[")


def _routine_title(text: str) -> str:
    """« [Scheduled Code task: routine « Name » of this bot; …] » → Name (the line in the bot's own thread)."""
    m = re.match(r"\[Scheduled Code task: routine « (.*?) »", str(text or ""))
    return m.group(1) if m else ""


def _clock(ts) -> str:
    return datetime.fromtimestamp(float(ts)).strftime("%H:%M") if ts else ""


def _day_label(ts: float, lang: str, t: dict) -> str:
    """Aujourd'hui, Hier, else « mardi 2 décembre » (the year when it is not this one): the day bars of a bot's chat."""
    day = datetime.fromtimestamp(float(ts)).date()
    today = date.today()
    if day == today:
        return str(t.get("today", "Aujourd'hui"))
    if (today - day).days == 1:
        return str(t.get("yesterday", "Hier"))
    fmt = "dddd d MMMM" + (" yyyy" if day.year != today.year else "")
    text = QLocale(lang or "fr").toString(QDate(day.year, day.month, day.day), fmt)
    return text[:1].upper() + text[1:]


_TURN_SOURCE = {"bots_silent": "bot", "bots_group_turn": "group", "bots_routine_turn": "routine",
                "bots_routine_any": "routine"}


def _turn_source(row: dict) -> str:
    """Who began this turn of a bot's thread (as ornis_bots.turn_source), or "" for a row that begins none."""
    if not row.get("ask") or row.get("post"):
        return ""                                  # a routine's post (posts.jsonl) is not a turn of the thread
    if row.get("kind") == "user":
        return "" if str(row.get("content") or "").startswith("/") else "person"
    return _TURN_SOURCE.get(str(row.get("key") or ""), "")


def _group_title(text: str) -> str:
    """« [Group message in « Title » (group id …)] » → Title (the pill in the bot's own thread)."""
    m = re.match(r"\[Group message in « (.*?) »", str(text or ""))
    return m.group(1) if m else ""


class CodeChat(QObject):
    changed = Signal()             # folder, conversation, state, mode, sessions
    statusChanged = Signal()       # bot: its live status (« Orla écrit un fichier… »)
    usageChanged = Signal()
    planChanged = Signal()
    problem = Signal(str)          # a message for the toast
    laterChanged = Signal()        # the messages written while Ornis works (waiting above the box)
    laterReturned = Signal(str)    # « Modifier », or a stopped turn: back into the box
    finished = Signal(str)         # an answer is complete (title): the window may notify
    cronDone = Signal(str, str, str, str)  # task_id, status, summary, session — local Code cron finished here
    cronSession = Signal(str, str, str)    # task_id, folder, session — session id known (sidebar can open it live)
    cronReply = Signal(str, str)           # task_id, the turn's last answer (a bot's reply posted in its group)
    # a Meet turn (Bots, ornis_gateway) needs the person's approval: (task id, request id, the card's row as a dict)
    gatewayAsk = Signal(str, str, "QVariantMap")
    gatewayAnswered = Signal(str, bool)      # the card was answered in Plume (request id, allowed): Meet is told
    unreadMarkAt = Signal(int)             # a bot's « Non lu » bar was placed at this row: the view goes there
    spoke = Signal(str, str)               # the person wrote to a bot (id, text): the Atelier's bubble, never kept
    _update = Signal(object, str, object)   # the agent that sent it, session, update
    _permission = Signal(object, str, object, object)
    _question = Signal(object, str, object)   # request id, session, questions (Vibe's ask_user_question)
    _exited = Signal(int, str)
    _ready = Signal(object, str)   # agent or None, problem
    _progress = Signal(int)
    _done = Signal(str, object)    # session, result or error text
    _checked = Signal(str, str)    # session, the checkpoint taken before the turn
    _changes = Signal(int, str, object)  # opening, checkpoint, what the turn changed in the folder
    _restored = Signal(str, int, str)    # checkpoint, files moved back, problem
    _git_seen = Signal(str, object)      # folder, {branch, dirty}
    _file_restored = Signal(str, str, bool)   # checkpoint, file, whether it moved
    _committed = Signal(str)             # "" or git's problem
    _host_done = Signal(object, object)
    _measured = Signal(str, object)      # session, the parts of its last request as the gateway measured them
    forgotten = Signal(str)        # a conversation or a folder left the list (its name): « Annuler »
    draftsChanged = Signal()       # what is kept for the box changed from here (given back, or moved): read it again
    attachmentsChanged = Signal()  # the files joined to the message being written

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._items = Items(self)
        self._items_up = Reversed(self._items, self)
        self._agent: ornis_code.Agent | None = None
        self._folder = ""
        self._session = ""
        self._bot = ""             # durable Code bot id (ornis_bots); empty for ordinary project sessions
        self._bot_brief = False    # next user message should carry the bot identity block
        self._title = ""
        self._said_at = 0.0                  # when the hook was last told the user read a sentence (_said)
        # the provider's cache (18/11/2026, Claude Code's clock and idle compaction): when the last turn ended, and a big
        # conversation summed up just before the cache forgets it, if the user is away (preference code_idle_compact)
        self._cache_at = 0.0
        self._cache_session = ""             # the conversation that _cache_at is about (another one: unknown)
        self._idle_compacting = False
        self._idle_before = 0
        self._compact_wait = None               # a summary's line waiting for the thread's new size (row id, before)
        self._mcp_told = set()                  # MCP servers whose failure was already said (a toast, once)
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._idle_compact)
        self._state = "idle"       # idle | installing | starting | ready | error
        self._error = ""
        self._progress_pc = -1
        self._busy = False
        self._usage = {}
        self._parts_epoch = 0
        self._parts_hold = False
        self._compacting = False
        self._flushed = False                    # the memory note was given since the last summary
        self._learning = False                   # the silent « anything to keep? » note was just sent
        self._learned_at = {}                    # session -> when it was last sent
        self._dismissed_tips = set()
        self._parts = {}           # what the last request carried, part by part (the gateway's measure)
        self._host = None
        self._retry_ids = set()
        self._gateway = None       # {token, url} of the gateway, once the agent started
        self._plan = []
        self._mode = app.pref("code_mode") if app.pref("code_mode") in ornis_code.MODES else "ask"
        self._replaying = False
        self._queued = ""          # a message written while the agent was starting
        self._tools: dict[str, int] = {}
        self._failures: dict = {}
        self._commands: list[dict] = []          # the agent's own « / » commands (available_commands_update)
        self._looped = False
        self._repeats: dict = {}                 # the same call that succeeded, again and again (a loop too)
        self._asked = None                       # Vibe's questions waiting for the user: {id, questions}
        self._attachments: list[dict] = []
        self._file_list: list[str] = []
        self._file_list_for = ""
        self._pending_text: dict[int, list[str]] = {}   # pieces not yet on their card, joined once (not text + piece)
        self._turn_rev = ""                      # the checkpoint taken before the turn running (ornis_code.Checkpoints)
        self._tell_undone = False                # changes undone: the agent hears it with the next message
        self._plan_mode = self._ask_mode = False  # Plan: read only, then « Exécuter le plan » (as in Claude Code)
        self._conv = ""                          # this opened conversation's number (_CONV), "" when none is open
        self._after_read = None                  # (conversation, what to do once it is read again)
        self._removed: dict = {}                 # the last removal of the list, {folder: rows}: « Annuler »
        self._held: dict[str, list] = {}         # a message that waits -> the files joined to it
        self._sending_files = None               # the files of the waiting message being sent (_send_waiting)
        self._drafts = {str(k): str(v) for k, v in system.read_json(DRAFTS, {}).items() if v}
        self._drafts_due = QTimer(self)
        self._drafts_due.setSingleShot(True)
        self._drafts_due.setInterval(800)
        self._drafts_due.timeout.connect(self._write_drafts)
        self._opening = 0                        # +1 at each opening: late work of a previous one is dropped
        self._continued = 0                      # turns gone on by themselves since my last message
        self._turn_start = 0                     # the row where the turn running began
        self._turn_asked = ""
        self._later: list[str] = []              # messages written while Ornis works: sent one by one after the turn
        # a bot (04/12, as in a messaging app): what the person writes while it works shows in the thread at once and
        # is read by the bot at its next action (ornis_code_hook.steer); what the turn did not read goes as the next
        # message. id -> (text, written at). External ones (a Meet message, Bots) report back by id.
        self._steers: dict[str, tuple] = {}
        self._external_steers: dict[str, str] = {}
        self.steered_external: set = set()
        self.unsteered_external: set = set()
        self._anchor_next = False                # the next turn's message is already in the thread (its bubbles)
        self._forced = None                      # « Envoyer maintenant »: sent once the stopped turn is over
        self._retract = False                    # the last message was taken back to be edited: the agent hears it
        self._git = {}
        self._cron_job = None            # {task_id, title, prev_mode} while a scheduled Code task runs here
        self._last_status = None         # bot: what its status bubble shows (_status_tick)
        self._bg_bots: dict[str, dict] = {}  # bot_id -> stashed live state while another conversation is viewed
        self._home_bot = ""                  # the bot whose agent home holds the open conversation (an isolated routine run)
        self._bot_starts: dict[str, int] = {}  # bot_id -> its latest agent start (see _start)
        self._handed: dict[str, "CodeChat"] = {}   # session -> the window its live turn was handed to (adopt)
        # scheduled turns (a group or bot message) that ended because they were stopped (by the person, or by the
        # watchdog), not because they failed: Bots acknowledges them instead of delivering them again (11/11: a bot
        # stopped in a group started again 5 s later, three times)
        self.stopped_tasks: set[str] = set()
        self._scheduling = False               # runScheduled opening its bot: never takes a worker's turn (adopt)
        self._unread_mark = 0                  # a bot opened with N answers not read: the bar goes before them
        self._unread_keep = 0                  # …and again on its replay, which rebuilds the rows
        self._mark_emit = False                # the bar placed during the replay: the view goes there once settled
        self.changed.connect(self.statusChanged)   # busy, bot or name changed: the bubble is read again
        self._history = system.read_json(HISTORY, {}, repair=True)
        self._index = system.read_json(INDEX, {}, repair=True)
        self._flush = QTimer(self)       # streamed text is written to its card ~20 times a second, not per piece
        self._flush.setInterval(50)
        self._flush.setSingleShot(True)
        self._flush.timeout.connect(self._write_text)
        self._measure = QTimer(self)     # the parts are asked once a step is over, not at each usage update
        self._measure.setInterval(1000)
        self._measure.setSingleShot(True)
        self._measure.timeout.connect(self._fetch_parts)
        for signal, slot in ((self._update, self._on_update), (self._permission, self._on_permission), (self._question, self._on_question), (self._exited, self._on_exit),
                             (self._ready, self._on_ready), (self._progress, self._on_progress), (self._done, self._on_done),
                             (self._checked, self._on_checked), (self._changes, self._on_changes), (self._restored, self._on_restored),
                             (self._host_done, self._on_host_done), (self._git_seen, self._on_git), (self._measured, self._on_measured),
                             (self._file_restored, self._on_file_restored), (self._committed, self._on_committed)):
            signal.connect(slot, Qt.ConnectionType.QueuedConnection)
        self._account_key = tuple((app.account() or ())[:2])
        app.accountChanged.connect(self._account_changed)
        # the panel on the right of a session: files, changes, plan, terminals (bench.py, terminal.py)
        from ornis_core.bench import Bench  # noqa: PLC0415
        from ornis_core.terminal import Terminals  # noqa: PLC0415
        self._bench = Bench(self)
        self._terminals = Terminals(self)
        self.finished.connect(lambda *_: self._bench.refresh())

    # ---- what the view reads ---------------------------------------------------------------------------------------
    @Property(QObject, constant=True)
    def items(self):
        return self._items

    @Property(QObject, constant=True)
    def itemsUp(self):
        """The rows, the last one first: the conversation's list, laid out from its bottom (Reversed)."""
        return self._items_up

    @Property(bool, constant=True)
    def supported(self):
        return ornis_code.supported()

    @Property(QObject, constant=True)
    def bench(self):
        return self._bench

    @Property(QObject, constant=True)
    def terminals(self):
        return self._terminals

    @Property(str, constant=True)
    def homeFolder(self):
        """A session without a chosen folder works in the personal folder (as Claude Code's « Cet ordinateur »)."""
        return str(Path.home())

    @Property(bool, notify=changed)
    def planReady(self):
        """A plan proposed in Plan mode and not run yet: « Exécuter le plan » (the card, the panel's Plan tab)."""
        return any(r.get("kind") == "planready" and not r.get("done") for r in self._items.rows)

    @Property(str, notify=changed)
    def folder(self):
        return self._folder

    @Property(str, notify=changed)
    def bot(self):
        """Durable bot id when this conversation is a Bot Chat; empty otherwise."""
        return self._bot

    @Property(str, notify=changed)
    def folderName(self):
        if self._bot:
            try:
                import ornis_bots  # noqa: PLC0415
                profile = ornis_bots.get(self._bot)
                if profile:
                    return profile.get("title") or self._bot
            except Exception:  # noqa: BLE001
                return self._bot
        return self._display_name(self._folder) if self._folder else ""

    def _display_name(self, folder: str) -> str:
        """The folder's name; the personal folder is « Dossier personnel »."""
        try:
            if Path(folder).resolve() == Path.home().resolve():
                return self._app._t.get("code_home", "Home")
        except OSError:
            pass
        return Path(folder).name or folder

    @Property(str, notify=changed)
    def session(self):
        return self._session

    @Property(str, notify=changed)
    def title(self):
        return self._title

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def error(self):
        return self._error

    @Property(int, notify=changed)
    def progress(self):
        return self._progress_pc

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def mode(self):
        # Bots always run Autonome (no rights picker in the UI).
        return "auto" if self._bot else self._mode

    @Property(bool, notify=changed)
    def chatTyping(self):
        """Bot chat: the live status bubble above the box (never written into the history)."""
        return bool(self._bot and self._busy and not self._replaying)   # reading the thread again is no work

    @Property(str, notify=statusChanged)
    def botStatus(self):
        """What the open bot is doing right now: « Orla réfléchit… », « Orla écrit un fichier… », …"""
        if not self._bot or not self._busy:
            return ""
        name = self.folderName or self._bot
        key, detail = self._bot_activity()
        tip = self._app._t.get(f"bots_status_{key}", "")
        if not tip:
            tip = self._app._t.get("bots_status_working", "%1 travaille…")
        text = tip.replace("%1", name)
        if detail and "%2" in text:
            text = text.replace("%2", detail)
        elif "%2" in text:
            text = text.replace(" %2", "").replace("%2", "")
        return text

    def _status_tick(self):
        """Refresh the bot's status bubble only when what it does changes (not at each streamed word: `changed`
        re-reads every binding of the view). Not while the thread is read again: that is no work of the bot."""
        if not self._bot or self._replaying:
            return
        now = self._bot_activity() if self._busy else None
        if now != self._last_status:
            self._last_status = now
            self.statusChanged.emit()

    def _bot_activity(self) -> tuple[str, str]:
        """(status_key, optional short detail) from the latest thing the bot did in this turn."""
        for at in sorted(self._pending_text, reverse=True):     # words not flushed yet: the newest first
            if self._pending_text[at] and 0 <= at < len(self._items.rows):
                kind = self._items.rows[at].get("kind")
                if kind == "agent":
                    return "writing", ""
                if kind == "thought":
                    return "thinking", ""
        for row in reversed(self._items.rows):
            kind = row.get("kind")
            if kind in ("agent", "thought"):
                if not str(row.get("content") or "").strip():
                    continue
                return ("writing" if kind == "agent" else "thinking"), ""
            if kind == "tool":
                if str(row.get("status") or "pending") in ("completed", "failed", "cancelled"):
                    return "working", ""                 # between two steps: the next one is not known yet
                tool = str(row.get("tool") or "other")
                short = Path(str(row.get("short") or row.get("path") or "")).name.strip()
                if tool in ("edit", "delete", "move"):
                    return ("write_file_named", short) if short else ("write_file", "")
                if tool == "read":
                    return ("read_named", short) if short else ("read", "")
                if tool == "search":
                    return "search", ""
                if tool == "execute":
                    return "command", ""
                if tool == "fetch":
                    return "fetch", ""
                if tool == "think":
                    return "thinking", ""
                return "tool", ""
            if kind in ("user", "peer"):
                break
        return "working", ""

    @Property(str, constant=True)
    def sandbox(self):
        return ornis_code.sandbox_kind()

    @Property("QVariantMap", notify=usageChanged)
    def usage(self):
        return self._usage

    @Property("QVariantMap", notify=usageChanged)
    def context(self):
        """The same shape as chat.context, for the shared gauge (ContextGauge.qml): measured against the size past which
        the agent summarises its start by itself."""
        used = int(self._parts.get("tokens") or self._usage.get("used") or 0)
        limit = ornis_code.compact_at(self._bot)
        measured = {k: int(v or 0) for k, v in (self._parts.get("parts") or {}).items()}
        total = sum(measured.values())
        if not total:                                 # not measured yet (or an older cloud): one part
            measured, total = {"conversation": used}, used
        rows = []
        for key in ("conversation", "tool_results", "tools", "instructions"):
            tokens = round(measured.get(key, 0) * used / total) if total else 0
            if tokens > 0:
                rows.append({"key": key, "label": self._app._t.get("context_" + key, key), "tokens": tokens,
                             "percent": 100.0 * tokens / max(limit, used)})
        import ornis_context
        files = ornis_context.inventory(self._folder) if self._folder else []
        tips = ornis_context.tips(files, measured, getattr(self._app, "_lang", "fr"), self._dismissed_tips)
        return {"files": files, "tips": tips, "tokens": used, "limit": limit, "percent": min(100, round(used * 100 / limit)) if limit else 0,
                "parts": rows if used else [],
                "cache": {} if self._bot else {"at": self._cache_at if self._cache_session == self._session else 0, "ttl": ornis_code.cache_ttl(), "input": used,
                                               "cached": int(self._parts.get("cached") or 0),
                                               "idle": self.idleCompact, "idleMin": ornis_code.IDLE_MIN}}

    def _fetch_parts(self):
        """The gateway measured the last request of this computer (system, tools, results, conversation: numbers only);
        Vibe itself only gives a total."""
        gateway, session = self._gateway, self._session
        epoch = self._parts_epoch
        if not gateway or not session or self._parts_hold:
            return

        def work():
            import urllib.request
            try:
                request = urllib.request.Request(gateway["url"].rstrip("/") + "/context",
                                                 headers={"Authorization": "Bearer " + gateway["token"]})
                with urllib.request.urlopen(request, timeout=10) as response:
                    data = json.loads(response.read().decode() or "{}")
                if isinstance(data, dict) and isinstance(data.get("parts"), dict):
                    data["epoch"] = epoch
                    self._measured.emit(session, data)
            except Exception:  # noqa: BLE001 -- the gauge keeps its single part
                pass
        threading.Thread(target=work, daemon=True, name="ornis-code-context").start()

    def _on_measured(self, session, data):
        target = self._passed_on(session)
        if target is not None:
            target._on_measured(session, data)
            return
        if session == self._session and not self._parts_hold and data.get("epoch") == self._parts_epoch:
            self._parts = data
            self.usageChanged.emit()

    @Slot(str)
    def dismissTip(self, key):
        self._dismissed_tips.add(key)
        self.usageChanged.emit()

    def _invalidate_parts(self):
        self._parts_epoch += 1
        self._parts_hold = True
        self._measure.stop()
        old = self._parts.get("parts") or {}
        used = int(self._usage.get("used") or 0)
        fixed = {k: min(used, int(old.get(k) or 0)) for k in ("tools", "instructions")}
        scale = min(1, used / max(1, sum(fixed.values())))
        fixed = {k: round(v * scale) for k, v in fixed.items()}
        self._parts = {"parts": dict(fixed, tool_results=0, conversation=max(0, used - sum(fixed.values())))}
        self.usageChanged.emit()

    @Slot()
    def compact(self):
        """« /compact »: the agent summarises the start of the conversation now (Vibe's own command)."""
        if self._session and not self._busy:
            self.send("/compact")

    @Property(bool, notify=usageChanged)
    def idleCompact(self):
        return self._app.pref("code_idle_compact") is not False

    @Slot(bool)
    def setIdleCompact(self, on):
        self._app.setPref("code_idle_compact", bool(on))
        if not on:
            self._idle_timer.stop()
        else:
            self._arm_idle()
        self.usageChanged.emit()

    def _arm_idle(self):
        """The cache forgets the conversation's start ttl after the last step: a little before, it is summed up."""
        self._idle_timer.stop()
        if self._bot or not self._cache_at or not self.idleCompact:
            return
        wait = max(30, ornis_code.cache_ttl() - ornis_code.IDLE_LEAD) - (time.time() - self._cache_at)
        self._idle_timer.start(int(max(1, wait) * 1000))

    def _idle_compact(self):
        tokens = int(self._parts.get("tokens") or self._usage.get("used") or 0)
        if (self._bot or self._busy or not self._session or self._session != self._cache_session
                or not self.idleCompact or self._host is not None
                or tokens < ornis_code.IDLE_MIN or self._asked is not None):
            return
        self._idle_compacting, self._idle_before = True, tokens
        self.compact()

    def _steer(self, text: str, external: str = "") -> bool:
        """A message for the bot's turn under way: shown in the thread now (the person's), read at its next action."""
        sid = uuid.uuid4().hex[:16]
        try:
            import ornis_code_hook  # noqa: PLC0415
            if not ornis_code_hook.steer_put(str(ornis_code.home(self._bot)), self._session, sid, text):
                raise OSError("steer")
        except Exception:  # noqa: BLE001
            if external:
                return False
            self._wait_turn(text)                # as before: sent after the turn
            return True
        if external:
            self._external_steers[sid] = external
            return True
        now = time.time()
        self._steers[sid] = (text, now)
        at = self._items.append({"kind": "user", "role": "human", "content": text, "id": "post-" + sid, "ask": True,
                                 "steer": True})
        self._stamp_live(at, now)
        self.changed.emit()
        return True

    def steer_external(self, bot: str, text: str, key: str) -> bool:
        """Bots: a message from elsewhere (Meet) for this bot's turn under way. Its fate comes back by key, at the
        turn's end: steered_external (read) or unsteered_external (not read: delivered as usual)."""
        if not (bot and self._bot == bot and self._busy and self._session and not self._replaying
                and self._host is None and not self._compacting):
            return False
        return self._steer(text, external=str(key))

    def _take_steers(self):
        """The turn is over: what it read stays in the thread (posts.jsonl), the rest goes as the next message."""
        if not self._bot or not self._session or not (self._steers or self._external_steers):
            return
        state = {"steers": self._steers, "external_steers": self._external_steers}
        read = self._settle_steers(self._bot, self._session, state, keep=True)
        if read:
            self._turn_asked = (self._turn_asked + "\n\n" + read).strip()

    def _settle_steers(self, bot: str, session: str, state: dict, keep: bool = False) -> str:
        """What a bot's turn read of the messages given during it (state: « steers », « external_steers », emptied
        of what is settled). keep: the unread person's messages stay in state (sent as the next message) and the read
        ones come back as text; else the unread ones come back, as one text."""
        steers, external = state.get("steers") or {}, state.get("external_steers") or {}
        if not bot or not session or not (steers or external):
            return ""
        try:
            import ornis_code_hook  # noqa: PLC0415
            got = ornis_code_hook.steer_take(str(ornis_code.home(bot)), session)
        except Exception:  # noqa: BLE001
            got = set()
        for sid, key in list(external.items()):
            (self.steered_external if sid in got else self.unsteered_external).add(key)
        external.clear()
        read, unread = [], []
        for sid in list(steers):
            text, at = steers[sid]
            if sid in got:
                steers.pop(sid)
                read.append(text)
                try:
                    import ornis_bots  # noqa: PLC0415
                    ornis_bots.post_person(bot, sid, text, at)
                except Exception:  # noqa: BLE001
                    pass
            elif not keep:
                steers.pop(sid)
                unread.append(text)
        return "\n\n".join(read if keep else unread)

    def _thaw(self):
        """A replay that will not end (stopped, its agent gone): what is shown stays, as the rows."""
        self._items.thaw()

    def _drop_steer_rows(self):
        ids = {"post-" + sid for sid in self._steers}
        for at in range(len(self._items.rows) - 1, -1, -1):
            if self._items.rows[at].get("id") in ids:
                self._items.remove(at)

    def idle_summarise(self) -> bool:
        """A bot's thread summed up just before the provider's cache forgets it, once its memory is saved
        (Bots._idle_compact): « /compact », and its notice with the tokens before and after."""
        if (not self._bot or self._busy or self._cron_job or not self._session or self._state != "ready"
                or self._agent is None or self._host is not None or self._asked is not None or self._replaying):
            return False
        self._idle_compacting, self._idle_before = True, int(self._usage.get("used") or 0)
        self.send("/compact")
        return True

    @Property("QVariantList", notify=planChanged)
    def plan(self):
        return self._plan

    @Property(bool, notify=changed)
    def waiting(self):
        """A permission waits for the user (the composer says so)."""
        return any(r.get("permission") for r in self._items.rows)

    @Property("QVariantMap", notify=changed)
    def asking(self):
        """The permission waiting for the user, shown above the message box as in the Discussion mode ({} when none):
        {row, tool, icon, title, command, path, diff, options: [{id, kind, label}]}."""
        at = next((i for i, r in enumerate(self._items.rows) if r.get("permission")), -1)
        if at < 0:
            return {}
        r = self._items.rows[at]
        return {"row": at, "tool": r.get("tool") or "", "icon": r.get("icon") or "sparkle", "title": r.get("title") or "",
                "command": r.get("shown") or r.get("command") or "", "note": r.get("note") or "",
                "path": r.get("path") or "", "diff": (r.get("diff") or [])[:400],
                "options": r["permission"].get("options") or [], "approvalTitle": r["permission"].get("title", "")}

    @Property("QVariantList", notify=changed)
    def questions(self):
        """Ornis's questions waiting above the message box (QuestionsDock, as in the Discussion mode), [] when none."""
        return list(self._asked["questions"]) if self._asked else []

    def _on_question(self, request_id, sid, questions):
        if sid != self._session or self._agent is None:
            bg = next((b for b in self._bg_bots.values() if b.get("session") == sid and b.get("agent") is not None), None)
            if bg and bg.get("cron_job"):
                bg["agent"].answer(request_id, {"action": "decline"})
            elif bg:                             # it waits for the person there, as an approval does
                if bg.get("asked"):
                    bg["agent"].answer(bg["asked"]["id"], {"action": "decline"})
                bg["asked"] = {"id": request_id, "questions": questions}
                self._bg_wants(bg)
            return
        if self._cron_job:                       # scheduled task: nobody is watching — decide alone
            self._agent.answer(request_id, {"action": "decline"})
            return
        if self._asked:                          # an older form left open: Vibe gets « decline » for it
            self._agent.answer(self._asked["id"], {"action": "decline"})
        self._write_text()
        self._asked = {"id": request_id, "questions": questions}
        self.changed.emit()
        if hasattr(self._app, "notify") and QGuiApplication.focusWindow() is None:
            try:
                self._app.notify(self._title or self.folderName, questions[0]["question"] if questions else "", "")
            except Exception:  # noqa: BLE001
                pass

    @Slot("QVariantList")
    def answerQuestions(self, answers):
        asked, self._asked = self._asked, None
        if asked and self._agent:
            self._agent.answer(asked["id"], ornis_code.elicitation_content(
                asked["questions"], list(answers or []), "No preference: decide yourself, and say what you chose."))
        self.changed.emit()

    @Slot()
    def skipQuestions(self):
        asked, self._asked = self._asked, None
        if asked and self._agent:
            self._agent.answer(asked["id"], {"action": "decline"})
        self.changed.emit()

    @Slot(str, result="QVariantList")
    def sessionsOf(self, folder):
        """The conversations of a project, most recent first: {id, title, when, updated}."""
        rows = sorted(self._index.get(str(folder), []), key=lambda s: (not s.get("pinned"), -float(s.get("updated") or 0)))
        return [dict(s, when=_when(float(s.get("updated") or 0), self._app.lang)) for s in rows if not (s.get("bot") or s.get("isolated"))]

    @Property("QVariantList", notify=changed)
    def recent(self):
        """Every Code conversation, most recent first (the sidebar's lists).
        Cron-linked runs stay under the Cron section unless the user is searching.
        Bot chats stay in the Bots tab only."""
        out = []
        for folder, rows in self._index.items():
            for s in rows:
                if s.get("bot") or s.get("isolated"):     # a bot's isolated routine run: under its routine
                    continue
                out.append(dict(s, folder=folder, folderName=self._display_name(folder),
                                when=_when(float(s.get("updated") or 0), self._app.lang),
                                cron=str(s.get("cron") or "")))
        return sorted(out, key=lambda s: (not s.get("pinned"), -float(s.get("updated") or 0)))

    @Slot()
    def reloadIndex(self):
        """Re-read sessions.json (a cron run just wrote one)."""
        self._index = system.read_json(INDEX, {})
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def folders(self):
        """The Code tab's folders: where Ornis has worked (and the one open), most recent first."""
        last = {}
        for folder, rows in self._index.items():
            rows = [r for r in rows if not (r.get("bot") or r.get("isolated"))]
            if not rows:
                continue
            last[folder] = max([float(r.get("updated") or 0) for r in rows] + [0])
        if self._folder and not self._bot and self._folder not in last:
            last[self._folder] = time.time()
        folded = self._app.pref("projects_folded") or []
        out = []
        for folder in sorted(last, key=lambda f: -last[f]):
            try:
                sub = "~/" + str(Path(folder).relative_to(Path.home()))
            except ValueError:
                sub = folder
            name = self._display_name(folder)
            out.append({"path": folder, "name": name, "sub": sub, "active": folder == self._folder, "initial": name[:1].upper() or "?",
                        "tone": sum(ord(ch) for ch in folder) % 6, "folded": folder in folded, "missing": not Path(folder).is_dir()})
        return out

    @Slot(result=str)
    def markdown(self):
        """The open conversation as Markdown (« Copier la conversation », « Exporter en Markdown »)."""
        t = self._app._t
        out = [f"# {self._title or self.folderName}", "", f"_{self._folder}_", ""]
        for r in self._items.rows:
            kind = r.get("kind")
            if kind == "user":
                out += [f"**{t.get('you', 'Vous')}**", "", r.get("content", ""), ""]
            elif kind == "agent" and r.get("content"):
                out += ["**Ornis**", "", r["content"], ""]
            elif kind == "tool":
                out.append(f"- `{r.get('command') or r.get('short') or r.get('title') or r.get('tool')}`")
            elif kind == "changes":
                out += ["", f"_{t.get('code_files_changed', '%1').split('|')[-1].replace('%1', str(r.get('count', 0)))}_", ""]
        return "\n".join(out).strip() + "\n"

    def _when_read(self, what) -> bool:
        """« Copier », « Exporter » from the list open the conversation first: done once it is read (it copied an
        empty page, or the conversation shown before, 22/12). True when it waits."""
        if self._session and (self._replaying or self._state in ("starting", "installing")):
            self._after_read = (self._conv, what)
            return True
        return False

    @Slot()
    def copyConversation(self):
        if self._when_read(self.copyConversation):
            return
        self._app.copy(self.markdown())
        self.problem.emit(self._app._t.get("copied", ""))

    @Slot(str)
    def exportTo(self, path):
        if self._when_read(lambda: self.exportTo(path)):
            return
        try:
            Path(path).write_text(self.markdown(), encoding="utf-8")
            self.problem.emit(self._app._t.get("code_exported", "").replace("%1", Path(path).name))
        except OSError:
            self.problem.emit(self._app._t.get("code_export_failed", ""))

    @Slot(str)
    def forgetFolder(self, folder):
        """« Retirer de la liste »: the folder and its conversations leave the list (nothing is deleted in the folder)."""
        self.reloadIndex()
        for key in [k for k, b in self._bg_bots.items() if b.get("folder") == folder and not b.get("bot")]:
            self._close_bg_bot(key)              # at work there: it would come back in the list at its end
        if folder == self._folder and not self._bot:
            self.close()
        for row in self._index.get(folder) or []:
            self._drafts.pop("s:" + str(row.get("id")), None)
        self._drafts.pop("n:" + folder, None)
        self._drafts_due.start()
        rows = self._index.pop(folder, None)
        if rows is not None:
            self._removed = {folder: rows}
            self._save()
            self.forgotten.emit(self._display_name(folder))
        self.changed.emit()

    # ---- files: @ in the message, files dropped or chosen, a terminal --------------------------------------------
    @Property("QVariantList", notify=attachmentsChanged)
    def attachments(self):
        return self._attachments

    @Slot("QVariantList")
    def addFiles(self, urls):
        """Files dropped on the view or chosen: joined to the next message (the agent reads them itself)."""
        known = {a["path"] for a in self._attachments}
        for url in urls or []:
            text = str(url.toString() if hasattr(url, "toString") else url)
            path = Path(text[7:] if text.startswith("file://") else text)
            try:
                path = path.resolve()
            except OSError:
                continue
            if path.exists() and str(path) not in known and len(self._attachments) < MAX_ATTACH:
                known.add(str(path))
                self._attachments.append({"path": str(path), "name": path.name, "dir": path.is_dir(),
                                          "short": self._short(path)})
        self.attachmentsChanged.emit()

    @Slot(int)
    def removeAttachment(self, index):
        if 0 <= index < len(self._attachments):
            del self._attachments[index]
            self.attachmentsChanged.emit()

    def _short(self, path: Path) -> str:
        try:
            return str(path.relative_to(self._folder)) if self._folder else str(path)
        except ValueError:
            return str(path)

    def _warm_files(self):
        """The folder's list, made in the background (a big project takes seconds: never on the window's thread)."""
        folder = self._folder
        if not folder or self._file_list_for == folder or getattr(self, "_warming", "") == folder:
            return
        self._warming = folder
        threading.Thread(target=lambda: self._list_files(folder), daemon=True, name="ornis-code-files").start()

    def _list_files(self, folder: str = "") -> list[str]:
        """The project's files, relative (git's list when it is a repository: what .gitignore leaves out stays out)."""
        folder = folder or self._folder
        if self._file_list_for == folder and self._file_list:
            return self._file_list
        files: list[str] = []
        root = Path(folder)
        try:
            if (root / ".git").exists() and ornis_code.git_usable():
                out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=root, capture_output=True, text=True,
                                     timeout=10, creationflags=subprocess.CREATE_NO_WINDOW if system.WINDOWS else 0)
                if out.returncode == 0:
                    files = [f for f in out.stdout.splitlines() if f and not set(Path(f).parts) & SKIP_DIRS][:MAX_FILES]
        except (OSError, subprocess.SubprocessError):
            files = []
        if not files:
            for base, dirs, names in os.walk(root):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
                rel = Path(base).relative_to(root)
                files += [str(rel / n) if str(rel) != "." else n for n in sorted(names)]
                if len(files) >= MAX_FILES:
                    break
        if folder == self._folder:
            self._file_list, self._file_list_for = files[:MAX_FILES], folder
            self._warming = ""
        return files[:MAX_FILES]

    @Slot()
    def refreshFiles(self):
        self._file_list_for = ""
        self._warm_files()

    @Slot(str, result="QVariantList")
    def files(self, query):
        """@-suggestions: the project's files whose path matches what follows the @ (the name first, then the path)."""
        if not self._folder:
            return []
        q = str(query or "").lower().strip()
        if self._file_list_for != self._folder:            # still being listed: the suggestions come at the next key
            self._warm_files()
            return []
        rows = self._file_list
        if not q:
            return [{"path": f, "name": Path(f).name} for f in rows[:12]]
        named = [f for f in rows if q in Path(f).name.lower()]
        pathed = [f for f in rows if q in f.lower() and f not in named]
        named.sort(key=lambda f: (not Path(f).name.lower().startswith(q), len(f)))
        return [{"path": f, "name": Path(f).name} for f in (named + pathed)[:12]]

    def _tree(self, folder: str = "") -> str:
        """The first message of a conversation starts with the folder's files: the model looks there instead of guessing
        paths (seen 02/11: twelve reads of files that do not exist)."""
        folder = folder or self._folder
        rows = [r for r in self._list_files(folder) if not r.replace("\\", "/").startswith(ornis_code.ORNIS_DIR + "/")]
        if not rows:
            return "[The working folder is empty.]\n\n"
        shown = rows[:300]
        more = f"\n… and {len(rows) - len(shown)} more files" if len(rows) > len(shown) else ""
        return (f"[Files of the working folder {folder} (relative paths; read them from here, never guess a path):\n"
                + "\n".join(shown) + more + "]\n\n")

    @Slot(str, result="QVariantList")
    def commands(self, query):
        """« / »: what can be done at once (ours first, then the agent's own commands), filtered by what follows the /."""
        t = self._app._t
        q = str(query or "").lower().lstrip("/")
        ours = [("new", "/" + t.get("slash_new_cmd", "new"), t.get("slash_compact_sub" if self._bot else "slash_new_code_sub", ""), "compose"),
                ("compact", "/compact", t.get("slash_compact_sub", ""), "collapse"),
                ("terminal", "/terminal", t.get("slash_terminal_sub", ""), "terminal"),
                ("undo", "/" + t.get("code_undo_cmd", "undo"), t.get("code_undo_sub", ""), "restore")]
        ours += [("init", "/init", t.get("code_init_sub", ""), "note"),
                 ("remember", "/" + t.get("code_remember_cmd", "remember"), t.get("code_remember_sub", ""), "book"),
                 ("notebook", "/ornis", t.get("code_notebook_sub", ""), "folder")]
        ours += [("plan", "/plan", t.get("code_plan_sub", ""), "checklist"), ("ask", "/ask", t.get("code_ask_sub", ""), "chat"),
                 ("code", "/code", t.get("code_code_sub", ""), "code"),
                 ("goal", "/goal", t.get("code_goal_sub", ""), "target"),
                 ("research", "/" + t.get("slash_research_cmd", "research"), t.get("code_research_sub", ""), "globe")]
        if any(c["name"] == "retry" for c in self._commands):     # Vibe's, under our name
            ours.append(("retry", "/" + t.get("slash_retry_cmd", "retry"), t.get("slash_retry_sub", ""), "refresh"))
        if self._bot:                             # a bot stays Agent + Autonome: these would do nothing there
            ours = [o for o in ours if o[0] not in ("plan", "ask", "code", "goal", "research", "init")]
        items = [{"kind": k, "label": cmd, "sub": sub, "icon": ic, "value": cmd + " " if k == "remember" else ""}
                 for k, cmd, sub, ic in ours if not q or q in cmd[1:].lower() or q in sub.lower()]
        if self._folder:                          # the project's own commands (.ornis/commands/<name>.md), after ours
            for c in ornis_code.project_commands(self._folder):
                if not q or q in c["name"] or q in c["description"].lower():
                    items.append({"kind": "project", "label": "/" + c["name"], "icon": "list", "value": "/" + c["name"] + " ",
                                     "sub": c["description"] or t.get("code_project_cmd_sub", "")})
        taken = {i["label"][1:] for i in items} | {"compact", "new", "clear", "retry"}
        for c in self._commands:
            if c["name"] not in taken and (not q or q in c["name"].lower() or q in c["description"].lower()):
                items.append({"kind": "agent", "label": "/" + c["name"], "sub": c["description"][:90] or t.get("slash_agent_cmd_sub", ""),
                              "icon": "sparkle", "value": "/" + c["name"] + " "})
        return items[:16]

    @Slot()
    def openNotebook(self):
        """/ornis: the project's .ornis folder in the file manager (made first if this folder never had a conversation).
        QDesktopServices passes the activation token: a window already open comes to the front (links._qt_open)."""
        if not self._folder:
            return
        ornis_code.prepare_project(self._folder, getattr(self._app, "_lang", "fr"))
        if self._bot:
            import ornis_bots
            root = ornis_bots.bot_dir(self._bot)
        else:
            root = ornis_code.ornis_dir(self._folder)
        if root.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))

    @Slot()
    def openTerminal(self):
        """A terminal of the computer in the project's folder (Konsole, Terminal, Windows Terminal…)."""
        if not self._folder:
            return
        folder = self._folder

        def work():
            try:
                import ornis_shell
                ornis_shell.in_terminal("", folder)
            except Exception as error:  # noqa: BLE001
                print("Ornis Code: terminal", error)
        threading.Thread(target=work, daemon=True).start()

    def _note(self, text: str) -> str:
        """What goes before the text for the agent (hidden in the bubbles): taken back, undone, Plan."""
        state = {"retract": self._retract, "tell_undone": self._tell_undone, "plan_mode": self._plan_mode, "ask_mode": self._ask_mode}
        note = self._turn_note(text, state)
        self._retract, self._tell_undone = state["retract"], state["tell_undone"]
        return note

    @staticmethod
    def _turn_note(text: str, state: dict) -> str:
        """`state`: this conversation's, or one in the background (_bg_bots); « taken back » and « undone » go once."""
        if text.startswith("/"):
            return ""
        note = ""
        if state.get("retract"):
            state["retract"] = False
            note += RETRACT_NOTE
        if state.get("tell_undone"):
            state["tell_undone"] = False
            note += UNDONE_NOTE
        if state.get("plan_mode"):
            note += PLAN_NOTE
        elif state.get("ask_mode"):
            note += ASK_NOTE
        return note

    @staticmethod
    def _file_blocks(text: str, attachments: list, folder: str, bot: str = "") -> list[dict]:
        """The files joined and, for a bot, the images sent in Meet (an image as an image: the model sees it, not only
        its path), then those named with @ in the message."""
        blocks, seen, images = [], set(), 0

        def picture(path):
            nonlocal images
            block = ornis_code.image_block(Path(path)) if images < ornis_code.MAX_IMAGES else None
            images += block is not None
            return block
        for a in attachments:
            seen.add(a["path"])
            blocks.append((None if a.get("dir") else picture(a["path"])) or ornis_code.file_block(Path(a["path"])))
        if bot and text.startswith("[Meet ·"):
            try:
                import ornis_gateway  # noqa: PLC0415
                for path in ornis_gateway.images_in(text, bot):
                    block = picture(path) if str(path) not in seen else None
                    if block:
                        seen.add(str(path))
                        blocks.append(block)
            except Exception:  # noqa: BLE001 - the turn still goes, with the paths
                pass
        for name in mentioned(text):
            try:
                path = (Path(folder) / name).resolve()
                inside = path.exists() and path.is_relative_to(Path(folder).resolve())
            except (OSError, ValueError):
                continue
            if inside and str(path) not in seen:
                seen.add(str(path))
                blocks.append((picture(path) if path.is_file() else None) or ornis_code.file_block(path))
        return blocks

    def _blocks(self, text: str, note: str, attachments: list, first: bool, folder: str) -> list[dict]:
        """The message for the agent: the text, then each file joined or named with @ (it reads them; an image is
        given as an image). Made off the window's thread: the folder's list and the images take time."""
        head = ""
        if first or self._bot_brief:
            if first:
                head += ornis_code.project_context(folder) + self._tree(folder)
            if self._bot:
                try:
                    import ornis_bots  # noqa: PLC0415
                    bots_cli = str((ornis_code.ROOT / "bin" / "ornis-bots").resolve())
                    head += ornis_bots.identity_block(self._bot, bots_cli=bots_cli)
                except Exception:  # noqa: BLE001
                    pass
            self._bot_brief = False
        if self._bot and not text.startswith("/"):
            head += _bot_turn_note(self._bot)    # keep memory as it goes; save it before a summary
            head += _bot_posts(self._bot)        # its routines' posts since its last turn (shown, not yet seen by it)
        elif (not text.startswith("/") and not self._flushed and folder and ornis_code.ornis_dir(folder).is_dir()
              and int(self._usage.get("used") or 0) >= ornis_code.compact_at(self._bot) * FLUSH_AT):
            self._flushed = True                 # once until the next summary (lot 2 of the harness plan)
            head += MEMORY_NOTE
        return [ornis_code.text_block(note + head + text)] + self._file_blocks(text, attachments, folder, self._bot)

    # ---- conversations ---------------------------------------------------------------------------------------------
    def _stash_bot(self, next_bot: str = ""):
        """Keep a busy or queued conversation running in the background when the user switches to another one: a
        bot (key: its id) or an ordinary Code session (key: « s:<session> ») — opening another session used to stop
        the one working (09/11). `next_bot`: the key of what opens next."""
        key = self._bot or (f"s:{self._session}" if self._session else self._conv)
        if not key or key == next_bot:
            return
        if not (self._busy or self._queued or self._later):
            return
        if self._host is not None or self._compacting:
            return                      # a delegated or compacting turn stays in front (it is stopped as before)
        self._write_text()
        self._bg_bots[key] = {
            "key": key, "conv": self._conv, "held": dict(self._held),
            "retract": self._retract, "tell_undone": self._tell_undone, "home_bot": self._home_bot,
            "mode": self._mode, "plan_mode": self._plan_mode, "ask_mode": self._ask_mode,
            "bot": self._bot,
            "folder": self._folder,
            "session": self._session,
            "title": self._title,
            "agent": self._agent,
            "state": self._state,
            "busy": self._busy,
            "replaying": self._replaying,
            "queued": self._queued,
            "later": list(self._later),
            "steers": dict(self._steers), "external_steers": dict(self._external_steers),
            "anchor_next": self._anchor_next,
            "rows": list(self._items.rows),
            "tools": dict(self._tools),
            "plan": list(self._plan),
            "usage": dict(self._usage),
            "parts": dict(self._parts),
            "asked": self._asked,
            "cron_job": self._cron_job,
            "bot_brief": self._bot_brief,
            "start": getattr(self, "_starts", 0),
            "turn_start": self._turn_start, "turn_asked": self._turn_asked,
            "turn_rev": self._turn_rev, "continued": getattr(self, "_continued", 0),
            "activity": float(getattr(self, "_activity_at", 0) or 0) or time.time(),
        }
        self._conv = ""
        self._agent = None
        self._busy = False
        self._replaying = False
        self._queued = ""
        self._later, self._held = [], {}
        self._steers, self._external_steers, self._anchor_next = {}, {}, False
        self._asked = None
        self._cron_job = None

    def markUnread(self, count: int):
        """Called as a bot opens: its last `count` answers came while you were away (bots.Bots.open). The bar goes on
        what is shown now (the thread's copy on this computer, at once) and again on the replay when it ends."""
        n = max(0, int(count or 0))
        self._unread_keep = n
        if not n or not self._bot:
            return
        if self._items._view():
            self._place_unread_mark(n)
        else:
            self._unread_mark = n                    # nothing shown yet: placed once the thread is read again

    @staticmethod
    def _unread_at(rows: list[dict], n: int) -> int:
        """Where the « Non lu » bar goes among rows (without a bar): before the last n answers, -1 for none."""
        answers = [i for i, r in enumerate(rows) if r.get("kind") == "agent" and str(r.get("content") or "").strip()]
        if not n or not answers:
            return -1
        at = answers[-min(n, len(answers))]
        # the bar goes above the turn that produced it (its notice or the message that started it)
        while at > 0 and rows[at - 1].get("kind") in ("tool", "thought", "notice", "peer", "day"):
            at -= 1
        return at

    def _place_unread_mark(self, n: int = 0, emit: bool = True):
        """The « Non lu » bar before the bot's answers you have not seen (as Slack), and the view goes there. Never a
        reset of the list (it went to its top, then jumped)."""
        n = n or self._unread_mark
        self._unread_mark = 0
        if not n or not self._bot:
            return
        items = self._items
        on_view = self._replaying and items.frozen     # the replay rebuilds the rows: the bar goes on what is shown
        rows = items._view() if on_view else items.rows
        old = next((i for i, r in enumerate(rows) if r.get("kind") == "unreadmark"), -1)
        if old >= 0:
            if on_view:
                items.view_remove(old)
            else:
                items.remove(old)
        at = self._unread_at(rows, n)
        if at < 0:
            return
        mark = {"kind": "unreadmark", "id": "unread"}
        if on_view:
            items.show_extra(at, mark)
        else:
            items.insert(at, mark)
        if emit and (on_view or not items.frozen):
            self.unreadMarkAt.emit(at)
        elif emit:
            self._mark_emit = True                   # told once the view has the rows (settle)

    def _restore_bot(self, bot_id: str) -> bool:
        bg = self._bg_bots.pop(bot_id, None)
        if bg is None:
            return False
        self._cancel_host()
        if self._agent is not None and self._agent is not bg.get("agent"):
            old_agent, self._agent = self._agent, None
            threading.Thread(target=old_agent.close, daemon=True).start()
        self._opening += 1
        self._conv = str(bg.get("conv") or "") or f"n:{next(_CONV)}"
        self._held = dict(bg.get("held") or {})
        self._retract, self._tell_undone = bool(bg.get("retract")), bool(bg.get("tell_undone"))
        self._home_bot = str(bg.get("home_bot") or "")
        self._forced = None
        self._bot = bg["bot"]
        self._bot_brief = bool(bg.get("bot_brief"))
        self._folder = bg["folder"]
        self._session = bg["session"]
        self._title = bg["title"]
        self._agent = bg["agent"]
        self._state = bg["state"]
        self._busy = bool(bg["busy"])
        self._replaying = bool(bg["replaying"])
        self._queued = str(bg.get("queued") or "")
        self._later = list(bg.get("later") or [])
        self._steers = dict(bg.get("steers") or {})
        self._external_steers = dict(bg.get("external_steers") or {})
        self._anchor_next = bool(bg.get("anchor_next"))
        self._tools = dict(bg.get("tools") or {})
        self._plan = list(bg.get("plan") or [])
        self._usage = dict(bg.get("usage") or {})
        self._parts = dict(bg.get("parts") or {})
        self._asked = bg.get("asked")
        self._cron_job = bg.get("cron_job")
        self._turn_start = int(bg.get("turn_start") or 0)
        self._turn_asked = str(bg.get("turn_asked") or "")
        self._turn_rev = str(bg.get("turn_rev") or "")
        self._continued = int(bg.get("continued") or 0)
        self._mode = "auto" if self._bot else (bg.get("mode") or "auto")     # bots are always Autonome
        self._plan_mode = bool(bg.get("plan_mode")) and not self._bot
        self._ask_mode = bool(bg.get("ask_mode")) and not self._bot
        self._pending_text.clear()
        self._failures, self._looped, self._repeats = {}, False, {}
        rows = list(bg.get("rows") or [])
        if self._replaying and self._bot:
            # still reading the conversation again: its copy is shown, the replay goes on behind it (settle)
            self._items.reset(load_view(self._bot, self._session) or rows)
            self._items.shown, self._items.rows, self._items.quiet = self._items.rows, rows, True
        else:
            self._items.quiet = bool(self._replaying)
            self._items.reset(rows)
        if self._agent is None and self._state not in ("starting", "installing"):
            # no agent and none coming (it failed or was closed while away): open it again, what waited is kept
            wait = ([self._queued] if self._queued else []) + self._later
            queued, later, held = (wait or [""])[0], wait[1:], self._held
            self._busy = self._replaying = False
            self._queued, self._later, self._held = "", [], {}
            self._open(self._folder, self._session)
            self._queued, self._later, self._held = queued, later, held
            self.laterChanged.emit()
            self.changed.emit()
            return True
        self.syncBotExchanges()
        self._refresh_git()
        self._warm_files()
        self._app.useWorkspace(self._folder) if hasattr(self._app, "useWorkspace") else None
        self.planChanged.emit()
        self.usageChanged.emit()
        self.laterChanged.emit()
        self.changed.emit()
        self._status_tick()
        return True

    def _bind(self, agent):
        """An agent's news now come to this CodeChat (a turn handed over by a background worker: adopt)."""
        agent.on_update = lambda sid, u: _emit_safe(self._update, agent, sid, u)
        agent.on_permission = lambda rid, sid, tool, opts: self._permission.emit(rid, sid, tool, opts)
        agent.on_exit = lambda code, err: self._exited.emit(code, err)
        agent.on_question = lambda rid, sid, qs: self._question.emit(rid, sid, qs)

    def can_adopt(self, worker) -> bool:
        return bool(worker is not self and getattr(worker, "_bot", "") and worker._agent is not None
                    and worker._agent.alive() and worker._state == "ready" and not worker._replaying
                    and worker._host is None and not worker._compacting and worker._session
                    and (worker._busy or worker._queued or worker._later))

    def adopt(self, worker) -> bool:
        """A bot working in a background worker (a message from a bot, a group turn, a routine) comes to the front,
        live, with its agent and its turn: its thread used to open only once the turn was over (09/11: « pourquoi
        quand une IA travaille je peux pas ouvrir sa conv ? »). False when it cannot be taken now (agent starting,
        thread being read again): the caller waits as before."""
        if not self.can_adopt(worker):
            return False
        bid = worker._bot
        activity = float(getattr(worker, "_activity_at", 0) or 0)
        worker._stash_bot("")
        bg = worker._bg_bots.pop(bid, None)
        if bg is None or bg.get("agent") is None:
            return False
        self._bind(bg["agent"])
        worker._handed[bg["session"]] = worker._handed[bg.get("conv") or ""] = self          # its prompt thread still reports there: passed on (_on_done)
        worker._bot, worker._bot_brief, worker._session, worker._title = "", False, "", ""
        worker._state = "idle"
        worker._items.reset()
        worker.changed.emit()
        self._stash_bot(bid)
        bg["key"] = bid
        self._bg_bots[bid] = bg
        self._restore_bot(bid)
        self._activity_at = max(float(getattr(self, "_activity_at", 0) or 0), activity)
        return True

    # ---- a scheduled turn wherever it is (in front, or set aside in _bg_bots): Bots' and Cron's watchdogs -------------
    def _task_bg(self, task_id: str):
        return next(((k, b) for k, b in self._bg_bots.items()
                     if task_id and (b.get("cron_job") or {}).get("task_id") == task_id), (None, None))

    def holds_task(self, task_id: str) -> bool:
        """This chat runs (or still waits to run) this scheduled turn: in front, or set aside when another conversation
        opened. The watchdogs only looked in front, so a turn set aside that hung kept its bot « au travail » until
        Plume restarted (11/11)."""
        if task_id and (self._cron_job or {}).get("task_id") == task_id:
            return True
        return self._task_bg(task_id)[1] is not None

    def task_running(self, task_id: str) -> bool:
        """Its prompt is really out (else it waits for an agent that may never come)."""
        if task_id and (self._cron_job or {}).get("task_id") == task_id:
            return bool(self._busy and self._agent is not None and self._session and not self._replaying)
        bg = self._task_bg(task_id)[1]
        return bool(bg and bg.get("busy") and bg.get("agent") is not None and bg.get("session") and not bg.get("replaying"))

    def task_activity(self, task_id: str) -> float:
        """When this turn's agent last gave news."""
        if task_id and (self._cron_job or {}).get("task_id") == task_id:
            return float(getattr(self, "_activity_at", 0) or 0)
        bg = self._task_bg(task_id)[1]
        return float((bg or {}).get("activity") or 0)

    def stop_task(self, task_id: str) -> None:
        """Stop this scheduled turn: its prompt is cancelled (its end comes as usual, « stopped »); one that never got
        going (an agent that never started, a thread being read again for ever) ends here, its agent closed."""
        stopped = self._app._t.get("code_stopped", "Arrêté")
        if task_id and (self._cron_job or {}).get("task_id") == task_id:
            if self.task_running(task_id):
                self.stop()
                return
            agent, self._agent = self._agent, None
            self._queued, self._busy, self._replaying, self._state = "", False, False, "idle"
            self._thaw()
            if agent is not None:
                threading.Thread(target=agent.close, daemon=True).start()
            self._finish_cron("error", stopped, self._session, cancelled=True)
            self.changed.emit()
            return
        key, bg = self._task_bg(task_id)
        if bg is None:
            return
        if self.task_running(task_id):
            agent, sid = bg["agent"], bg["session"]
            threading.Thread(target=lambda: agent.cancel(sid), daemon=True).start()
            return
        self._bg_finish_cron(bg, "error", stopped, bg.get("session") or "", cancelled=True)
        self._close_bg_bot(key)
        self.changed.emit()

    def _passed_on(self, session: str):
        """The window a handed-over turn of this session went to (adopt), or None."""
        target = self._handed.get(session) if session else None
        return target if target is not None and session != self._session else None

    def _bg_finish_cron(self, bg: dict, status: str, summary: str, session: str = "", answer: str = "",
                        cancelled: bool = False):
        job, bg["cron_job"] = bg.get("cron_job"), None
        if not job:
            return
        tid = str(job.get("task_id") or "")
        if cancelled and status != "ok":
            self.stopped_tasks.add(tid)
        if status == "ok":
            try:
                import ornis_bots  # noqa: PLC0415
                answer = ornis_bots.strip_silent(answer)
            except ImportError:
                pass
            self.cronReply.emit(tid, answer)
        self.cronDone.emit(tid, status, summary[:300], session or bg.get("session") or "")

    def _close_bg_bot(self, bot_id: str):
        bg = self._bg_bots.pop(bot_id, None)
        if bg and bg.get("cron_job"):
            self._bg_finish_cron(bg, "error", self._app._t.get("code_stopped", "Arrêté"))
        if bg and bg.get("agent") is not None:
            agent = bg["agent"]
            threading.Thread(target=agent.close, daemon=True).start()

    def _folder_ok(self, folder) -> bool:
        """Said, and nothing touched, when the folder is gone (deleted, a disk unplugged): the conversation shown was
        set aside or renamed after the one asked before the folder was looked at (22/12)."""
        try:
            if str(folder or "") and Path(str(folder)).expanduser().is_dir():
                return True
        except (OSError, RuntimeError):
            pass
        self.problem.emit(self._app._t.get("code_folder_missing", ""))
        return False

    @Slot(str)
    def newIn(self, folder):
        """A new conversation in a folder (the agent starts if it is not running there)."""
        if not self._folder_ok(folder):
            return
        self._stash_bot("")
        self._bot, self._bot_brief = "", False
        self._open(str(folder), "")

    @Slot(str, str)
    def open(self, folder, session_id):
        import ornis_bots
        # a new conversation ("" session) must never land in a bot that has not spoken yet
        profile = next((b for b in ornis_bots.list_bots() if session_id and b.get("session") == session_id), None)
        if profile:
            self.openBot(profile["id"], ornis_bots.working_folder(profile["id"]), session_id)
            return
        key = f"s:{session_id}" if session_id else ""
        if key not in self._bg_bots and not self._folder_ok(folder):
            return
        self._stash_bot(key)
        if key and key in self._bg_bots:              # it went on working in the background: back to it, live
            self._restore_bot(key)
            return
        self._bot, self._bot_brief = "", False
        self._open(str(folder), str(session_id))

    @Slot(str, str, str)
    def openBot(self, bot_id, folder, session_id):
        """Open a bot's durable chat (one conversation forever; /new becomes /compact)."""
        import ornis_bots  # noqa: PLC0415
        bot_id = str(bot_id or "").strip()
        cron = getattr(self, "_bot_cron", None)
        workers = getattr(self, "_bot_peer_workers", None) or [w for w in [getattr(self, "_bot_peer_worker", None)] if w]
        runner = next((w for w in workers if w.bot == bot_id and (w.busy or w._cron_job)), None)
        if runner is not None and not self._scheduling and self.adopt(runner):
            return                                   # its turn goes on here, live
        if ((cron and cron.bg_bot(bot_id))
                or any(w.bot == bot_id and (w.busy or w._cron_job) for w in workers)):
            opening = self._opening
            QTimer.singleShot(500, lambda: self.openBot(bot_id, folder, session_id)
                              if self._opening == opening else None)
            return
        folder = str(folder or "").strip()
        session_id = str(session_id or "").strip()
        if bot_id not in self._bg_bots:
            if bot_id and not folder:
                try:
                    folder = str(ornis_bots.working_folder(bot_id) or "")
                except Exception:  # noqa: BLE001
                    pass
            if not self._folder_ok(folder):
                return
        self._stash_bot(bot_id)
        if bot_id and bot_id in self._bg_bots:
            self._restore_bot(bot_id)
            return
        self._bot = bot_id
        self._bot_brief = True
        self._mode = "auto"                        # bots: Autonome, Agent classique (no Plan)
        self._plan_mode = self._ask_mode = False
        if bot_id:
            try:
                import ornis_bots  # noqa: PLC0415
                if not folder:
                    folder = ornis_bots.working_folder(bot_id)
                if not session_id:
                    session_id = str((ornis_bots.get(bot_id) or {}).get("session") or "")
            except Exception:  # noqa: BLE001
                pass
        self._open(folder, session_id, load_view(bot_id, session_id) if bot_id else None)
        if bot_id:
            try:
                import ornis_bots  # noqa: PLC0415
                profile = ornis_bots.get(bot_id) or {}
                if profile.get("title"):
                    self._title = profile["title"]
                    self.changed.emit()
            except Exception:  # noqa: BLE001
                pass
            if self._agent and self._session and hasattr(self._agent, "set_mode"):
                agent, sid = self._agent, self._session
                threading.Thread(target=lambda: agent.set_mode(sid, "auto"), daemon=True).start()

    @Slot()
    def clearBot(self):
        """The bot shown is gone (removed, or its thread moves): its agent stops. The conversations at work in the
        background go on: they used to be stopped with it (22/12)."""
        self._cancel_host()
        if self._cron_job:
            self._finish_cron("error", self._app._t.get("code_stopped", "Arrêté"), self._session)
        if self._agent is not None:
            agent, self._agent = self._agent, None
            threading.Thread(target=agent.close, daemon=True).start()
        self._starts = getattr(self, "_starts", 0) + 1
        self._opening += 1
        self._items.thaw()
        self._reset_turn()
        self._state = "idle"
        self._bot, self._bot_brief = "", False
        self._session, self._title, self._folder = "", "", ""
        pref = self._app.pref("code_mode")
        self._mode = pref if pref in ornis_code.MODES else "ask"
        self._plan_mode = self._ask_mode = False
        self._items.reset()
        self.changed.emit()

    def runScheduled(self, folder: str, title: str, prompt: str, task_id: str,
                     bot: str = "", session_id: str = "", gateway: dict | None = None) -> bool:
        """Run a local Code cron task in this view so the user can watch it live. False if Code is busy.
        With `bot`, resumes that bot's durable session instead of opening a fresh conversation."""
        folder = str(Path(folder).expanduser().resolve()) if folder else ""
        if not folder or not Path(folder).is_dir() or not str(prompt or "").strip():
            return False
        if self._busy or self._cron_job or self._host is not None:
            return False
        self._activity_at = time.time()
        # The user has a window in front with a conversation open: never swap it under them (the cron then runs
        # on its own agent, and opens from the list once done) — unless it is already that bot's chat idle.
        same_bot = bool(bot and self._bot == bot and self._session and (not session_id or self._session == session_id))
        if self._session and QGuiApplication.focusWindow() is not None and not same_bot and not getattr(self, "_background", False):
            return False
        # this bot's conversation already loaded in this agent: the turn goes straight to it. A reload replayed the
        # whole thread before every group or bot message (slower with each turn; a long thread outlasted the room)
        loaded = bool(same_bot and self._agent is not None and self._agent.alive() and self._state == "ready"
                      and not self._replaying)
        self._cron_job = {
            "task_id": str(task_id or ""),
            "title": str(title or "").strip() or str(task_id or "cron"),
            "prev_mode": self._mode,
            "bot": str(bot or ""),
            # a message from Meet (ornis_gateway): what needs an approval is asked there, not refused
            "gateway": dict(gateway) if gateway else None,
        }
        self._mode = "auto"
        self._plan_mode = self._ask_mode = False
        if bot:
            self._scheduling = True
            try:
                self.openBot(bot, folder, session_id or "")
            finally:
                self._scheduling = False
        else:
            self._bot, self._bot_brief = "", False
            self._open(folder, "")
        if self._cron_job is None:  # synchronous start failure (offline or unsupported)
            return False
        self._title = self._cron_job["title"]
        self._queued = str(prompt)
        if loaded and self._session and not self._busy:
            QTimer.singleShot(0, self._send_queued)
        elif self._state == "ready" and not self._busy:
            QTimer.singleShot(0, self._attach)
        if bot:
            self._bot_brief = True
        self.changed.emit()
        return True

    def _send_queued(self):
        """What runScheduled left waiting, sent on the conversation the agent already has (no replay)."""
        if self._queued and not self._busy and self._agent is not None:
            text, self._queued = self._queued, ""
            self._send_waiting(text)
        elif self._queued and not self._busy:
            self._attach()

    def _last_answer(self) -> str:
        """The text of this turn's last answer (empty when the bot only worked, or said [SILENT])."""
        rows = self._items.rows[max(0, self._turn_start):]
        last = next((r for r in reversed(rows) if r.get("kind") == "agent" and str(r.get("content") or "").strip()), None)
        text = str((last or {}).get("content") or "").strip()
        # « [SILENT] » alone: nothing to post; at the end of a real answer: the answer without the marker
        try:
            import ornis_bots  # noqa: PLC0415
            return ornis_bots.strip_silent(text)
        except ImportError:
            return text.replace("[SILENT]", "").strip()

    def _bot_preview(self):
        """The bots list shows what the bot said last (one line), as a messaging app."""
        text = " ".join(self._last_answer().split())
        if text:
            try:
                import ornis_bots  # noqa: PLC0415
                ornis_bots.update(self._bot, {"preview": text[:120]})
            except (ValueError, OSError):
                pass

    def _finish_cron(self, status: str, summary: str, session: str = "", cancelled: bool = False):
        job, self._cron_job = self._cron_job, None
        if not job:
            return
        if cancelled and status != "ok":
            self.stopped_tasks.add(str(job.get("task_id") or ""))
        if status == "ok":
            self.cronReply.emit(str(job.get("task_id") or ""), self._last_answer())
        if job.get("prev_mode") in ornis_code.MODES:
            self._mode = job["prev_mode"]
        self.cronDone.emit(str(job.get("task_id") or ""), status, summary[:300], session or self._session or "")
        self.changed.emit()

    def _open(self, folder: str, session_id: str, shown: list | None = None):
        """`shown`: the thread as it was last shown (a bot's copy, load_view), on screen at once while the agent reads
        the conversation again."""
        folder = str(Path(folder).expanduser().resolve()) if folder else ""
        if (session_id and session_id == self._session and folder == self._folder and self._agent is not None
                and self._agent.alive()):
            # already the one shown (sidebar, Activité, the Code tab): nothing to cancel nor to replay; a replay
            # under a turn still streaming wrote its text twice
            self.changed.emit()
            return
        # A second agent cannot load a session still held by a background cron agent
        if session_id and self._busy and session_id == self._session:
            self.changed.emit()
            return
        if not self._folder_ok(folder):
            return
        self._cancel_host()
        self._handed.pop(session_id, None)           # its own again (a turn handed to the window has ended)
        self._opening += 1
        self._items.thaw()
        self._put_back()                             # what waited in the conversation left goes back to its box
        if self._busy and self._agent and self._session:
            # Interrupting a live cron run (user opened something else): close the task as stopped
            if self._cron_job and self._session and session_id != self._session:
                self._finish_cron("error", self._app._t.get("code_stopped", "Arrêté"), self._session)
            self._agent.cancel(self._session)
        self._conv = f"n:{next(_CONV)}"
        self._items.reset(shown or ())
        self._unread_mark, self._unread_keep, self._mark_emit = 0, 0, False
        self._parts_epoch += 1
        self._parts_hold = False
        self._compacting = False
        self._dismissed_tips.clear()
        self._tools.clear()
        self._retry_ids.clear()
        self._pending_text.clear()
        self._plan, self._usage, self._parts = [], {}, {}
        self.planChanged.emit()
        self.usageChanged.emit()
        # « reading again » belongs to the conversation left: its end is ignored (another session), and kept True here
        # every message to the new one waited for ever, nothing was sent (09/11, a bot opened during a replay)
        self._session, self._title, self._busy, self._queued = session_id, "", False, ""
        self._replaying = False
        if folder != self._folder:
            self._attachments, self._file_list_for = [], ""
            self.attachmentsChanged.emit()
        if session_id:
            self._title = next((s.get("title", "") for s in self._index.get(folder, []) if s.get("id") == session_id), "")
        # a bot's routine run in a session of its own (cron « isolated »): it lives in that bot's agent home, opened
        # as a plain conversation (not the bot's thread)
        self._home_bot = "" if self._bot or not session_id else str(next(
            (s.get("isolated") or "" for s in self._index.get(folder, []) if s.get("id") == session_id), "") or "")
        same = (self._agent is not None and self._agent.alive() and self._folder == folder
                and getattr(self._agent, "bot", "") == (self._bot or self._home_bot))
        self._folder = folder
        self._reset_turn(keep=True)
        self._git = {}
        self._refresh_git()
        self._warm_files()
        self._app.useWorkspace(folder) if hasattr(self._app, "useWorkspace") else None
        if same and self._state == "ready":
            self._attach()
        else:
            self._start()
        self.changed.emit()

    @Slot()
    def close(self):
        """Back to no conversation (the agent stays, for the next one of this folder). A turn under way stops."""
        self._cancel_host()
        self._put_back()
        if self._cron_job:
            self._finish_cron("error", self._app._t.get("code_stopped", "Arrêté"), self._session)
        if self._busy and self._agent and self._session:
            self._agent.cancel(self._session)
        self._opening += 1
        self._items.thaw()
        self._reset_turn()
        self._conv = f"n:{next(_CONV)}" if self._folder else ""     # the box writes a new one in this folder
        if self._agent is None and self._state in ("starting", "installing"):
            self._state = "idle"
        self._session, self._title = "", ""
        self._items.reset()
        self.planChanged.emit()
        self.usageChanged.emit()
        self.changed.emit()

    def _reset_turn(self, keep: bool = False):
        """Nothing under way nor waiting any more. `keep`: _open set the turn itself (busy, queued…)."""
        self._later, self._held, self._retract, self._forced, self._asked = [], {}, False, None, None
        self._steers, self._external_steers, self._anchor_next = {}, {}, False
        self._tell_undone, self._turn_rev, self._looped = False, "", False
        self._sending_files = None
        if not keep:
            self._busy = self._replaying = self._compacting = False
            self._queued = ""
            self._pending_text.clear()
            self._tools.clear()
            self._plan, self._usage, self._parts = [], {}, {}
        self.laterChanged.emit()

    # ---- what is typed, per conversation (as in the Discussion mode) -----------------------------------------------
    def _draft_key(self) -> str:
        return ("b:" + self._bot if self._bot else "s:" + self._session if self._session
                else "n:" + self._folder if self._folder else "")

    @Property(str, notify=changed)
    def draftKey(self):
        """Whose box is shown: a bot, a conversation, or a new one in this folder."""
        return self._draft_key()

    @Slot(str, result=str)
    def draft(self, key):
        return self._drafts.get(str(key or ""), "")

    @Slot(str, str)
    def keepDraft(self, key, text):
        key, text = str(key or ""), str(text or "")
        if not key or self._drafts.get(key, "") == text:
            return
        self._drafts.pop(key, None)
        if text.strip():
            self._drafts[key] = text
            while len(self._drafts) > 100:
                self._drafts.pop(next(iter(self._drafts)))
        self._drafts_due.start()

    def _write_drafts(self):
        self._drafts_due.stop()
        if getattr(self, "_background", False):      # a worker (Bots, Cron): the window keeps them
            return
        try:
            DRAFTS.parent.mkdir(parents=True, exist_ok=True)
            system.private_write(DRAFTS, json.dumps(self._drafts, ensure_ascii=False))
        except OSError:
            pass

    def _give_back(self, key: str, texts: list, front: bool = True):
        """Messages that will not go: back in the box of their conversation, before what is typed there."""
        text = "\n\n".join(t for t in texts if t and not str(t).startswith("["))     # never a routine's or a bot's
        if not text or not key:
            return
        if front and key == self._draft_key():
            self.laterReturned.emit(text)
            return
        now = self._drafts.get(key, "")
        self.keepDraft(key, text + ("\n\n" + now if now.strip() else ""))
        self.draftsChanged.emit()

    def _put_back(self):
        """What waited in the conversation shown, when it is left without going on in the background."""
        texts = ([] if self._cron_job else [self._queued]) + [t for t, _at in self._steers.values()] + self._later
        self._queued, self._later = "", []
        self._steers.clear()
        self._give_back(self._draft_key(), texts, front=False)
        self.laterChanged.emit()

    def _wait_turn(self, text: str, first: bool = False):
        """A message that goes after the turn, with the files joined to it."""
        self._hold(text)
        self._later.insert(0, text) if first else self._later.append(text)
        self.laterChanged.emit()

    def _hold(self, text: str):
        files = self._sending_files if self._sending_files is not None else self._attachments
        if files:
            self._held[text] = list(files)
        if self._sending_files is None and self._attachments:
            self._attachments = []
            self.attachmentsChanged.emit()

    def _unhold(self, text: str):
        """A waiting message goes back to the box: so do its files."""
        files = self._held.pop(text, [])
        if files:
            known = {a["path"] for a in self._attachments}
            self._attachments = [f for f in files if f["path"] not in known] + self._attachments
            self.attachmentsChanged.emit()

    def _send_waiting(self, text: str):
        """A message that waited, sent with its own files (never those joined since to the one being written)."""
        self._sending_files = self._held.pop(text, [])
        try:
            self.send(text)
        finally:
            self._sending_files = None

    def _send_soon(self, text: str):
        """…once this event is over, if its conversation is still the one shown (else it goes on in its own)."""
        conv = self._conv

        def go():
            if conv == self._conv:
                self._send_waiting(text)
                return
            bg = self._bg_of(conv)
            if bg is not None and bg.get("agent") is not None and not bg.get("busy"):
                self._bg_send(bg, text)
        QTimer.singleShot(0, go)

    def _bg_of(self, conv: str):
        return next((b for b in self._bg_bots.values() if conv and b.get("conv") == conv), None)

    def _bg_wants(self, bg: dict):
        """A conversation in the background waits for the person: said, wherever they are."""
        name = str(bg.get("title") or Path(bg.get("folder") or "").name)
        if bg.get("bot"):
            self.changed.emit()                      # its dot in the list (Bots)
            return
        self.problem.emit(name + " : " + self._app._t.get("code_permission_wanted", "") if self._app.lang == "fr"
                          else name + ": " + self._app._t.get("code_permission_wanted", ""))
        if hasattr(self._app, "notify") and QGuiApplication.focusWindow() is None:
            try:
                self._app.notify(name, self._app._t.get("code_permission_wanted", ""), "")
            except Exception:  # noqa: BLE001
                pass
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def working(self):
        """The Code conversations at work, shown or not (« Activité »): {session, folder, title, folderName, asks}."""
        rows = [{"session": b["session"], "folder": b["folder"], "title": str(b.get("title") or "")}
                for b in self._bg_bots.values() if b.get("session") and not b.get("bot")]
        if self._session and not self._bot and self._busy:
            rows.insert(0, {"session": self._session, "folder": self._folder, "title": self._title})
        doing = self._doing()
        return [dict(r, folderName=self._display_name(r["folder"]), asks=doing.get(r["session"]) == "asks") for r in rows]

    @Property("QVariantMap", notify=changed)
    def activity(self):
        return self._doing()

    def _doing(self) -> dict:
        """The conversations at work or waiting for the person, shown or not: {session: "busy" | "asks"}."""
        out = {}
        for bg in self._bg_bots.values():
            if bg.get("session") and not bg.get("bot"):
                asks = bg.get("asked") or any(r.get("permission") for r in bg.get("rows") or [])
                out[bg["session"]] = "asks" if asks else "busy"
        if self._session and not self._bot and self._busy and not self._replaying:
            out[self._session] = "asks" if self.waiting else "busy"
        return out

    @Slot(str, str)
    def forget(self, folder, session_id):
        """Removes a conversation from the list (its history stays in the agent's home until it is cleaned)."""
        self.reloadIndex()
        self._close_bg_bot(f"s:{session_id}")        # at work: it would come back in the list at its end
        gone = [s for s in self._index.get(folder, []) if s.get("id") == session_id]
        rows = [s for s in self._index.get(folder, []) if s.get("id") != session_id]
        if gone:
            self._removed = {folder: gone}
            self.forgotten.emit(str(gone[0].get("title") or ""))
        if rows:
            self._index[folder] = rows
        else:
            self._index.pop(folder, None)
        self._save()
        if session_id and session_id == self._session:
            self.close()
        self._drafts.pop("s:" + session_id, None)
        self._drafts_due.start()
        self.changed.emit()

    @Slot()
    def undoForget(self):
        """« Annuler » after a removal: back in the list, as it was."""
        removed, self._removed = self._removed, {}
        if not removed:
            return
        self.reloadIndex()
        for folder, rows in removed.items():
            have = {s.get("id") for s in self._index.get(folder, [])}
            self._index.setdefault(folder, []).extend(s for s in rows if s.get("id") not in have)
        self._save()
        self.changed.emit()

    @Slot(str, str, str)
    def rename(self, folder, session_id, title):
        self.reloadIndex()
        for s in self._index.get(folder, []):
            if s.get("id") == session_id:
                s["title"], s["renamed"] = title.strip() or s.get("title", ""), True
        if session_id == self._session:
            self._title = title.strip() or self._title
        bg = self._bg_bots.get(f"s:{session_id}")
        if bg is not None and title.strip():
            bg["title"] = title.strip()
        self._save()
        self.changed.emit()

    # ---- the agent -------------------------------------------------------------------------------------------------
    def _start(self):
        if self._agent is not None:
            agent, self._agent = self._agent, None
            threading.Thread(target=agent.close, daemon=True).start()
        account = self._app.account()
        if not account:
            self._fail("code_offline")
            return
        if not ornis_code.supported():
            self._fail("code_unsupported")
            return
        self._state = "installing" if ornis_code.binary() is None else "starting"
        self._error, self._progress_pc = "", -1
        self.changed.emit()
        folder, bot, conv = self._folder, self._bot, self._conv
        home_bot = bot or getattr(self, "_home_bot", "")
        # one agent at a time: a start overtaken by another (two conversations opened quickly) is closed when ready;
        # two agents on the same conversation each wrote the answer, mixed in one bubble (« Je reprends… » twice, 05/11)
        self._starts = getattr(self, "_starts", 0) + 1
        start = self._starts
        key = bot or conv
        if key:
            self._bot_starts[key] = start         # its latest start, wherever it is shown when ready
        holder = []

        def work():
            try:
                exe = ornis_code.install(lambda done, total: self._progress.emit(int(done * 100 / total) if total else -1))
                creds = ornis_code.credentials(*account)
                self._gateway = {"token": creds["token"], "url": creds["url"]}
                ornis_code.prepare_project(folder, getattr(self._app, "_lang", "fr"))   # its skills/ for skill_paths
                ornis_code.fetch_context(creds["url"], creds["token"])   # the offer's context (64K, 128K, 256K)
                ornis_code.write_home(creds["url"], getattr(self._app, "_lang", "fr"), folder,
                                      "high", bot=home_bot)   # never a setting: DeepSeek reasons « high » (11/11)
                agent = ornis_code.Agent(exe, Path(folder), creds["token"],
                                         on_update=lambda sid, u: _emit_safe(self._update, holder[0] if holder else None, sid, u),
                                         on_permission=lambda rid, sid, tool, opts: self._permission.emit(rid, sid, tool, opts),
                                         on_exit=lambda code, err: self._exited.emit(code, err),
                                         on_question=lambda rid, sid, qs: self._question.emit(rid, sid, qs),
                                         gateway_url=str(creds.get("url") or ""), bot=home_bot)
                holder.append(agent)
                agent.conv = conv
                agent.start()
                # Overtaken by another start: closed — unless it is still the latest start of its bot. That bot may
                # have been put in the background and brought back meanwhile (09/11: the agent was closed, the bot
                # stayed « travaille… » for ever with its message waiting); _on_ready places it or closes it.
                if not self._start_current(start, key):
                    agent.close()
                    return
                self._ready.emit(agent, "")
            except ornis_code.Unavailable as error:
                self._ready.emit(_NoAgent(conv, bot), f"code_{error.args[0] if error.args else 'failed'}")
            except Exception as error:  # noqa: BLE001
                print("Ornis Code:", type(error).__name__, error)
                if holder:                            # it started but never answered: not left running
                    threading.Thread(target=holder[0].close, daemon=True).start()
                self._ready.emit(_NoAgent(conv, bot), "code_failed")
        threading.Thread(target=work, daemon=True, name="ornis-code-start").start()

    def _on_progress(self, pc):
        self._progress_pc = pc
        if self._state == "installing":
            self.changed.emit()

    def _start_current(self, start: int, bot: str = "") -> bool:
        """Whether an agent start is still wanted: the latest one, or the latest one of its bot or conversation."""
        return start == self._starts or bool(bot and self._bot_starts.get(bot) == start)

    def _on_ready(self, agent, problem):
        if agent is None or isinstance(agent, _NoAgent):
            bg = self._bg_of(agent.conv) if agent is not None else None
            if bg is not None:                   # its conversation is in the background: what waits there stays
                bg["state"] = "error"
                self._bg_finish_cron(bg, "error", self._app._t.get(problem) or self._app._t.get("cron_failed", "Échec"))
                self.changed.emit()
            elif agent is None or agent.conv == self._conv:
                self._fail(problem)
            return
        bot = getattr(agent, "bot", "") or ""
        waiting = None if bot and bot == self._bot else self._bg_of(getattr(agent, "conv", ""))
        if waiting is not None and not waiting.get("bot"):   # a Code conversation left while its agent started
            if waiting.get("agent") is not None:
                threading.Thread(target=agent.close, daemon=True).start()
                return
            waiting["agent"], waiting["state"] = agent, "ready"
            self._bg_attach(waiting)
            self.changed.emit()
            return
        if bot and bot in self._bg_bots and self._bot != bot and bot != self._home_bot:
            bg = self._bg_bots[bot]
            if bg.get("agent") is not None and bg["agent"] is not agent:    # it has one already: never two
                threading.Thread(target=agent.close, daemon=True).start()
                return
            bg["agent"] = agent
            bg["state"] = "ready"
            self._bg_attach(bg)
            self.changed.emit()
            return
        if (self._folder != str(agent.folder) or bot != (self._bot or self._home_bot)
                or getattr(agent, "conv", self._conv) != self._conv and not bot
                or self._agent is not None):   # another folder, or another agent, meanwhile
            if agent is not self._agent:
                threading.Thread(target=agent.close, daemon=True).start()
            return
        self._agent, self._state = agent, "ready"
        self._attach()
        self.changed.emit()

    def _bg_attach(self, bg: dict):
        agent, sid, bot, conv = bg.get("agent"), bg.get("session") or "", bg.get("bot") or "", bg.get("conv") or ""
        mode = "auto" if bot else bg.get("mode") or "ask"
        if not agent:
            return
        if not sid:
            if bg.get("queued") or bg.get("later"):
                text = bg["queued"] if bg.get("queued") else bg["later"].pop(0)
                bg["queued"] = ""
                self._bg_send(bg, text)
            else:
                self._close_bg_bot(bg.get("key") or bot)
            return
        bg["busy"] = True
        bg["replaying"] = True

        def work():
            try:
                agent.load_session(sid)
                agent.set_mode(sid, mode)
                self._done.emit(sid, {"loaded": True, "_bot": bot, "_conv": conv})
            except Exception as error:  # noqa: BLE001
                self._done.emit(sid, {"error": str(error), "loaded": True, "_bot": bot, "_conv": conv})
        threading.Thread(target=work, daemon=True).start()

    def _bg_send(self, bg: dict, shown: str):
        agent = bg.get("agent")
        bot = str(bg.get("bot") or "")
        folder = str(bg.get("folder") or "")
        sid = str(bg.get("session") or "")
        if not agent or not shown:
            return
        text = self._expand(shown, bot, folder)
        conv = str(bg.get("conv") or "")
        mode = "auto" if bot else bg.get("mode") or "ask"
        note = "" if bot else self._turn_note(text, bg)      # Plan and Ask hold in the background too
        files = (bg.get("held") or {}).pop(shown, [])
        rows = bg.setdefault("rows", [])
        if not (rows and rows[-1].get("kind") == "user" and rows[-1].get("content") == shown):
            row = {"kind": "user", "role": "human", "content": shown, "id": f"local-{time.time()}"}
            if bot:
                self._clean_row_text(row, True)     # a Meet turn, a routine, a group: as in front, never its notes
            rows.append(row)
        if files:
            rows[-1]["files"] = [{"name": a["name"], "path": a["path"], "kind": "file"} for a in files]
        rows[-1]["ask"] = True
        bg["busy"] = True
        bg["turn_rev"] = ""
        bg["asked_raw"] = shown
        first = not sid and not text.startswith("/")
        brief = bool(bg.get("bot_brief"))
        bg["bot_brief"] = False

        def work():
            session = sid
            if first:
                ornis_code.prepare_project(folder, getattr(self._app, "_lang", "fr"))
            try:                              # « Annuler » brings the folder back after this turn too
                self._checked.emit(conv or sid, ornis_code.Checkpoints(folder).snapshot(text[:120]))
            except Exception:  # noqa: BLE001
                pass
            try:
                head = ""
                if first:
                    head += ornis_code.project_context(folder) + self._tree(folder)
                if bot and (first or brief):
                    try:
                        import ornis_bots  # noqa: PLC0415
                        bots_cli = str((ornis_code.ROOT / "bin" / "ornis-bots").resolve())
                        head += ornis_bots.identity_block(bot, bots_cli=bots_cli)
                    except Exception:  # noqa: BLE001
                        pass
                if bot and not text.startswith("/"):
                    head += _bot_turn_note(bot) + _bot_posts(bot)
                blocks = [ornis_code.text_block(note + head + text)] + self._file_blocks(text, files, folder, bot)
                if not session:
                    created = agent.new_session()
                    session = created.get("sessionId", "")
                    self._done.emit(session, {"created": True, "_bot": bot, "_conv": conv})
                    agent.set_mode(session, mode)
                result = agent.prompt(session, blocks)
                self._done.emit(session, dict(result or {}, _bot=bot, _conv=conv))
            except Exception as error:  # noqa: BLE001
                self._done.emit(session, {"error": str(error), "_bot": bot, "_conv": conv})
        threading.Thread(target=work, daemon=True, name="ornis-code-bg-prompt").start()

    def _attach(self):
        """Opens the conversation on the agent: an existing one (replayed) or a new one when the first message goes."""
        agent, sid, bot, conv = self._agent, self._session, self._bot, self._conv
        if not sid:
            if self._queued:
                text, self._queued = self._queued, ""
                self._send_waiting(text)
            elif self._later:
                text = self._later.pop(0)
                self.laterChanged.emit()
                self._send_waiting(text)
            return
        self._busy = True
        self._replaying = True
        # drawn once, at the end (a long conversation froze the window); what is shown (a bot's copy) stays meanwhile
        self._items.freeze()
        self.changed.emit()

        def work():
            try:
                agent.load_session(sid)
                agent.set_mode(sid, "auto" if bot else self._mode)
                self._done.emit(sid, {"loaded": True, "_bot": bot, "_conv": conv})
            except Exception as error:  # noqa: BLE001
                self._done.emit(sid, {"error": str(error), "loaded": True, "_bot": bot, "_conv": conv})
        threading.Thread(target=work, daemon=True).start()

    def _fail(self, problem):
        self._state, self._error, self._busy = "error", problem, False
        if self._cron_job:                       # the agent never came: the scheduled run ends here, not never
            self._queued = ""
            self._finish_cron("error", self._app._t.get(problem) or self._app._t.get("cron_failed", "Échec"),
                              self._session)
        self.changed.emit()

    def _on_exit(self, code, stderr):
        if self._agent is not None and not self._agent.alive():
            self._cancel_host()
            self._agent = None
            self._state = "idle"
            if self._busy and not self._replaying:   # (read again: its own end says it, _on_done « loaded »)
                self._crashed()
            self._busy = False
            if self._cron_job:
                self._queued = ""
                self._finish_cron("error", self._app._t.get("code_crashed") or self._app._t.get("cron_failed", "Échec"),
                                  self._session)
            self.changed.emit()

    def _crashed(self):
        """The agent died under a turn: said once, and what waited after it goes back to the box."""
        self._write_text()
        self._add_error("code_crashed")
        self._busy, self._compacting, self._asked = False, False, None
        for row in self._items.rows:                 # nobody to answer any more
            if not (row.get("permission") or {}).get("external"):
                row.pop("permission", None)
        texts = ([] if self._cron_job else [self._queued]) + ([self._forced] if self._forced else [])
        texts += [t for t, _at in self._steers.values()] + self._later
        self._drop_steer_rows()
        self._queued, self._forced, self._later = "", None, []
        self._steers.clear()
        for text in texts:
            self._unhold(text)
        self.laterChanged.emit()
        self._give_back(self._draft_key(), texts)

    @Slot()
    def retry(self):
        if self._folder:
            if self._error == "code_token" and self._app.account():
                ornis_code.forget(*self._app.account()[:2])
            self._start()

    def _account_changed(self):
        key = tuple((self._app.account() or ())[:2])
        if key == self._account_key:             # the same account (its name or picture arrived)
            return
        self._cancel_host()
        self._account_key = key
        if self._cron_job:
            self._queued = ""
            self._finish_cron("error", self._app._t.get("code_stopped", "Arrêté"), self._session)
        if self._agent is not None:
            agent, self._agent = self._agent, None
            threading.Thread(target=agent.close, daemon=True).start()
        for bid in list(self._bg_bots):
            self._close_bg_bot(bid)
        self._starts = getattr(self, "_starts", 0) + 1      # an agent starting for the last account: not taken
        self._opening += 1
        self._bot_starts.clear()
        self._items.thaw()
        self._reset_turn()
        self._bot, self._bot_brief, self._home_bot, self._conv, self._title = "", False, "", "", ""
        self._git, self._error, self._gateway = {}, "", None
        if self._attachments:
            self._attachments = []
            self.attachmentsChanged.emit()
        self._state, self._session, self._folder = "idle", "", ""
        self._items.reset()
        self.planChanged.emit()
        self.usageChanged.emit()
        self.changed.emit()

    # ---- sending -------------------------------------------------------------------------------------------------------
    def _expand(self, text: str, bot: str | None = None, folder: str | None = None) -> str:
        """/retenir … and the project's commands (.ornis/commands): the text the agent receives instead."""
        bot = self._bot if bot is None else bot
        folder = self._folder if folder is None else folder
        if not text.startswith("/") or len(text) < 2:
            return text
        word, _, args = text[1:].partition(" ")
        word = word.lower()
        t = self._app._t
        if word in ("remember", str(t.get("code_remember_cmd", "remember")).lower()):
            what = args.strip()
            if bot:
                import ornis_bots
                return (f"Update your own memory under {ornis_bots.bot_dir(bot) / 'memory'}: "
                        + (what or "save the useful lessons of this conversation, never secrets."))
            if not what:                          # alone: what this conversation taught, as Claude Code's memory
                return str(t.get("code_remember_all_text", "Save in the project's memory (.ornis/memory) what matters from this conversation."))
            return str(t.get("code_remember_text", "Remember this in the project's memory (.ornis/memory): %1")).replace("%1", what)
        if folder:                          # the project's own command wins over the agent's of that name
            return ornis_code.expand_command(folder, word, args) or text
        return text

    @Slot(str)
    def send(self, text):
        text = str(text or "").strip()
        if not text and self._attachments:       # an image alone: it says enough
            text = str(self._app._t.get("code_attached_only") or "")
        if not text:
            return
        if self._bot and not text.startswith(("[Bot message from", "[Scheduled Code task:", "[Group message in",
                                              "[Bot memory flush")):
            import ornis_bots
            ornis_bots.update(self._bot, {"peer_depth": 0, "group_depth": 0, "human_turn": time.time()})
            if not text.startswith("/"):
                self.spoke.emit(self._bot, text)
        shown, text = text, self._expand(text)    # the bubble keeps what the user wrote
        # A bot's durable chat: /new and /reset compact instead of forking
        if self._bot:
            word0 = shown[1:].split(None, 1)[0].lower() if shown.startswith("/") and len(shown) > 1 else ""
            if word0 in ("new", "reset", "nouveau", "neu"):
                shown, text = "/compact", "/compact"
        # a bot, in its own turn for the person: in the thread now, read at its next action. Never into a turn for a
        # group, a bot or a routine: its answer goes elsewhere (the room), the private message waits for its end
        if (self._busy and not self._replaying and self._bot and self._session and not shown.startswith("/")
                and self._host is None and not self._compacting and not self._cron_job
                and not self._attachments and not self._sending_files):     # (its files go with it, after the turn)
            self._steer(shown)
            self._remember_prompt(shown)
            return
        if (self._busy and not self._replaying) and (not shown.startswith("/") or text != shown):
            self._wait_turn(shown)                   # sent after this turn, as in Claude Code (shown above the box)
            self._remember_prompt(shown)
            return
        if text.lower() in ("/undo", "/" + str(self._app._t.get("code_undo_cmd", "undo")).lower()):
            self.undoLast()                      # ours, not the agent's
            return
        word = text[1:].split(None, 1)[0].lower() if text.startswith("/") and len(text) > 1 else ""
        if word in HIDDEN_COMMANDS:
            self.problem.emit(self._app._t.get("code_command_unknown", "").replace("%1", "/" + word))
            return
        retry = "/" + str(self._app._t.get("slash_retry_cmd", "retry")).lower()
        if text.lower() == retry or text.lower().startswith(retry + " "):
            text = "/retry" + text[len(retry):]  # Vibe's command, under our name
        if self._state != "ready" or self._agent is None or self._replaying:
            if self._queued:                         # a second one before the agent is there took the first one's place
                self._wait_turn(shown)
            else:
                self._hold(shown)
                self._queued = shown                 # sent as soon as the agent is there (after a replay, if any)
            if not text.startswith("/") or text != shown:
                self._remember_prompt(shown)
            if not self._session and self._queued == shown:
                self._items.append({"kind": "user", "role": "human", "content": shown, "id": f"local-{time.time()}"})
            elif self._bot and self._queued == shown and not shown.startswith("/"):
                # a bot's thread still being read again: my message shows at once (it goes once the agent has it)
                bubble = {"kind": "user", "role": "human", "content": shown, "id": f"local-{time.time()}", "ask": True,
                          "at": time.time(), "when": _clock(time.time())}
                if self._items.frozen:
                    self._items.show_extra(len(self._items._view()), bubble)
                else:
                    self._items.append(bubble)
            if self._state in ("idle", "error") and self._folder:
                self._start()
            return
        if self._busy:
            return
        if not text.startswith("/") or text != shown:
            self._remember_prompt(shown)
        agent = self._agent
        if self._anchor_next:                    # its bubbles are already in the thread: the turn starts here, unseen
            self._anchor_next = False
            self._items.append({"kind": "notice", "key": "turn_anchor", "content": "", "id": f"anchor-{time.time()}"})
        elif not (self._items.rows and self._items.rows[-1].get("kind") == "user" and self._items.rows[-1].get("content") in (text, shown)):
            self._items.append({"kind": "user", "role": "human", "content": shown, "id": f"local-{time.time()}"})
        if (self._plan_mode or self._ask_mode) and not self._bot and not text.startswith("/"):
            self._items.rows[-1]["plan" if self._plan_mode else "askMode"] = True
            self._items.touch(len(self._items.rows) - 1)
        self._compacting = text == "/compact"
        if self._compacting:
            self._compact_before = int(self._usage.get("used") or 0)
            self._invalidate_parts()
        else:
            self._parts_hold = False
        if self._bot and shown.startswith("[Meet ·"):
            _meet_bubble(self._items.rows[-1])       # the words written in Meet, never the notes for the model
            self._items.touch(len(self._items.rows) - 1)
        elif shown == "/compact":
            # a summary of the thread (asked, or by itself before the cache forgets it): a line, not my message
            self._items.rows[-1].update(kind="notice", key="code_compacting", content="", compact=True)
            self._items.touch(len(self._items.rows) - 1)
        elif self._bot and shown.startswith(("[Bot message from", "[Bot memory flush")):
            self._items.rows[-1].update(kind="notice", key="bots_silent", content="")
            self._items.touch(len(self._items.rows) - 1)
        elif self._bot and shown.startswith("[Group message in"):
            self._items.rows[-1].update(kind="notice", key="bots_group_turn", content=_group_title(shown))
            self._items.touch(len(self._items.rows) - 1)
        elif self._bot and shown.startswith("[Scheduled Code task:"):
            name = _routine_title(shown)
            self._items.rows[-1].update(kind="notice", key="bots_routine_turn" if name else "bots_routine_any", content=name)
            self._items.touch(len(self._items.rows) - 1)
        elif shown.startswith("[Scheduled Code task:") and "]\n\n" in shown:   # Code: the routine's prompt, not its note
            self._items.rows[-1]["content"] = shown[shown.find("]\n\n") + 3:]
            self._items.touch(len(self._items.rows) - 1)
        self._items.rows[-1]["ask"] = True
        if self._bot:                            # its hour (and the day's bar), kept with the row when a worker hands it over
            self._stamp_live(len(self._items.rows) - 1, time.time())
        self._busy = True
        self._failures, self._looped, self._repeats = {}, False, {}
        self._continued, self._turn_start, self._learning = 0, len(self._items.rows) - 1, False
        self._turn_asked = shown                 # the bot's history keeps what was asked (a routine, a group…)
        if self._plan and all(p.get("status") == "completed" for p in self._plan):
            self._plan = []                      # a finished to-do list is the last turn's, not this one's
            self.planChanged.emit()
        self.changed.emit()
        sid, conv = self._session, self._conv
        mode = "auto" if self._bot else self._mode
        note = self._note(text)
        own = self._sending_files is not None     # it waited: its own files, not those of the message being written
        attachments = list(self._sending_files if own else self._attachments)
        first = not self._session and not text.startswith("/")
        files = [{"name": a["name"], "path": a["path"], "kind": "file"} for a in attachments]
        for name in mentioned(text):          # the files named with @ show on the message too
            try:
                path = (Path(self._folder) / name).resolve()
            except OSError:
                continue
            if path.exists() and path.is_relative_to(Path(self._folder).resolve()) and str(path) not in [f["path"] for f in files]:
                files.append({"name": name, "path": str(path), "kind": "file"})
        if files:                             # a click opens it in the panel on the right (CodeView.openInBench)
            self._items.rows[-1]["files"] = files
            self._items.touch(len(self._items.rows) - 1)
        if not own:
            self._attachments = []
            self.attachmentsChanged.emit()

        folder = self._folder
        bot = self._bot
        self._turn_rev = ""
        if text != "/compact":
            self._idle_timer.stop()
            self._idle_compacting = False

        def work():
            session = sid
            if first:                         # the project's .ornis folder, made once (Ornis's memory, plans, tmp…),
                ornis_code.prepare_project(folder, getattr(self._app, "_lang", "fr"))   # before the checkpoint
            try:                              # the folder as it is now: « Annuler » brings it back after the turn
                rev = ornis_code.Checkpoints(folder).snapshot(text[:120])
                self._checked.emit(conv or sid, rev)
            except Exception:  # noqa: BLE001 - a turn without checkpoint is still a turn
                pass
            try:
                blocks = self._blocks(text, note, attachments, first, folder)
                if not session:
                    created = agent.new_session()
                    session = created.get("sessionId", "")
                    self._done.emit(session, {"created": True, "_bot": bot, "_conv": conv})
                    agent.set_mode(session, mode)
                _said(bot, session)
                result = agent.prompt(session, blocks)
                self._done.emit(session, dict(result or {}, _bot=bot, _conv=conv))
            except Exception as error:  # noqa: BLE001
                self._done.emit(session, {"error": str(error), "_bot": bot, "_conv": conv})
        threading.Thread(target=work, daemon=True, name="ornis-code-prompt").start()

    def _on_done(self, session, result):
        result = result if isinstance(result, dict) else {}
        conv = str(result.get("_conv") or "")
        target = self._passed_on(session) or (self._handed.get(conv) if conv and conv != self._conv else None)
        if target is not None:                       # a turn handed to the window (adopt): its end goes there
            if not result.get("created") and not result.get("loaded"):
                self._handed.pop(session, None)
            target._on_done(session, result)
            return
        bot_id = str(result.get("_bot") or "")
        bg = self._bg_of(conv)
        if bg is None and conv and conv != self._conv:
            return                                   # its conversation was closed, or opened anew since: not this one's
        if bg is None and not conv:
            bg = self._bg_bots.get(bot_id) if (bot_id and bot_id != self._bot) else None
        if bg is None and not conv and session != self._session:
            bg = next((b for b in self._bg_bots.values() if b.get("session") == session), None)
        if bg is not None:
            if result.get("created"):
                bg["session"] = session
                old = str(bg.get("key") or "")
                if not bg["bot"] and self._bg_bots.get(old) is bg:      # it has its id: found by it in the list
                    bg["key"] = f"s:{session}"
                    self._bg_bots[bg["key"]] = self._bg_bots.pop(old)
                self._remember_for(bg["folder"], session, bg.get("title") or "", bg["bot"], touch=True)
                self.changed.emit()
                return
            if result.get("loaded"):
                bg["replaying"] = False
                bg["busy"] = False
                if (result.get("error") and result["error"] != "exited" and bg.get("bot") and _fresh_bot_thread(bg["bot"])):
                    bg["session"], bg["bot_brief"] = "", True        # its turn goes on, on a new thread
                    result = dict(result, error="")
                if not result.get("error") and (bg.get("queued") or bg.get("later")):
                    text = bg["queued"] if bg.get("queued") else bg["later"].pop(0)
                    bg["queued"] = ""
                    self._bg_send(bg, text)
                else:
                    self._bg_finish_cron(bg, "error", self._app._t.get("code_lost", "") or "error", session)
                    self._bg_give_back(bg, result.get("error"))
                    self._close_bg_bot(bg.get("key") or bg["bot"])
                self.changed.emit()
                return
            bg["busy"] = False
            answer = ""
            stopped = result.get("stopReason") == "cancelled" or "cancel" in str(result.get("error") or "").lower()
            if not result.get("error") and not stopped:       # a stopped turn is not an answer (« "answer": "" »)
                rows = bg.get("rows") or []
                ask_at = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].get("kind") == "user"), -1)
                answer = next((str(r.get("content") or "") for r in reversed(rows[ask_at + 1:])
                               if r.get("kind") == "agent" and str(r.get("content") or "").strip()), "")
                # what was really asked (a Meet turn, a routine…): its row shows it cleaned for the thread
                asked = str(bg.pop("asked_raw", "") or (rows[ask_at].get("content") if ask_at >= 0 else "") or "")
                _bot_record(bg["bot"], asked, answer, float(rows[ask_at].get("at") or 0) if ask_at >= 0 else 0)
            left = self._settle_steers(bg["bot"], bg.get("session") or session, bg)
            if left:
                bg.setdefault("later", []).insert(0, left)      # not read in that turn: its next message
            elif not bg["bot"] and not result.get("error") and not stopped:
                rows = bg.get("rows") or []
                asked = str(bg.pop("asked_raw", "") or bg.get("turn_asked") or "")
                answer = next((str(r.get("content") or "") for r in reversed(rows)
                               if r.get("kind") == "agent" and str(r.get("content") or "").strip()), "")
                if asked:                            # as in front (ornis_code.record_history)
                    threading.Thread(target=ornis_code.record_history, args=(
                        bg["folder"], bg.get("session") or session, str(bg.get("title") or ""), asked, answer),
                        daemon=True, name="ornis-code-history").start()
            self._keep_rev(bg["folder"], bg.get("session") or session, str(bg.get("turn_rev") or ""))
            # a scheduled turn (a bot's message, a group turn, a routine) that went on in the background ends here:
            # its group answer is posted and its routine marked, as in front (else it stayed « écrit… » for ever)
            if bg.get("cron_job"):
                error = str(result.get("error") or "")
                failed = bool(error) or result.get("stopReason") == "cancelled"
                base = self._app._t.get("cron_failed", "Échec")
                self._bg_finish_cron(bg, "error" if failed else "ok",
                                     (f"{base} — {error}"[:300] if error else base) if failed
                                     else self._app._t.get("cron_done", "Terminé"), session, answer, cancelled=stopped)
            self._remember_for(bg["folder"], bg.get("session") or session, bg.get("title") or "", bg["bot"], touch=True)
            if bg.get("bot") and (bg.get("session") or session):
                save_view(bg["bot"], bg.get("session") or session, list(bg.get("rows") or []))
            if bg.get("later") and not result.get("error"):
                text = bg["later"].pop(0)
                self._bg_send(bg, text)
            else:
                self._bg_give_back(bg, result.get("error"))
                self._close_bg_bot(bg.get("key") or bg["bot"])
                if not bg["bot"] and not result.get("error"):     # a session that finished while you were elsewhere
                    self.problem.emit(self._app._t.get("code_bg_done", "« %1 » a fini").replace(
                        "%1", bg.get("title") or Path(bg["folder"]).name))
            self.changed.emit()
            return
        if result.get("created"):
            before = self._draft_key()
            self._session = session
            typed = self._drafts.pop(before, "") if not self._bot else ""
            if typed:                                # what is typed since follows it
                self.keepDraft(self._draft_key(), typed)
            title = self._title or ""
            self._remember(session, title)
            if self._cron_job:
                self.cronSession.emit(str(self._cron_job.get("task_id") or ""), self._folder, session)
            self.changed.emit()
            return
        if session != self._session:
            return
        exited = result.get("error") == "exited"     # the agent died: said by whichever comes first (_on_exit)
        if exited and not result.get("loaded"):
            if self._busy:
                self._crashed()
                self.changed.emit()
            return
        if result.get("loaded"):
            self._replaying = False
            self._busy = False                   # before the routine posts: they wait for a turn to end
            self._write_text()
            if self._bot:
                self._stamp_from_history()
            # still quiet: the bots' exchanges, the routines' posts and the « Non lu » bar join the replayed rows
            # first, then the view goes from what it showed to them in one minimal change (settle). Each used to
            # come after a reset of the list: the thread opened at its top, went down, then jumped (12/12)
            self.syncBotExchanges()
            keep = 0 if result.get("error") else (self._unread_mark or self._unread_keep)
            if keep:
                # told again once the replay is shown: the rows it changed moved the bar placed on the copy (the view
                # leaves it alone if one scrolled meanwhile, 18/12)
                self._place_unread_mark(keep, emit=True)
            self._items.settle()
            if self._mark_emit:
                self._mark_emit = False
                at = self._items.find("kind", "unreadmark")
                if at >= 0:
                    self.unreadMarkAt.emit(at)
            if self._bot and not result.get("error"):
                save_view(self._bot, self._session, self._items.rows)
            if result.get("error") and not exited and self._bot and _fresh_bot_thread(self._bot):
                self._add_error("bots_session_lost")             # a new thread: what waited goes on there
                self._session, self._bot_brief = "", True
                result = dict(result, error="")
            if result.get("error"):
                if exited:                           # nothing wrong with the conversation: the next message opens it
                    self._crashed()
                else:
                    self._add_error("code_lost")
                    texts = ([] if self._cron_job else [self._queued]) + self._later
                    for text in texts:
                        self._unhold(text)
                    self._later = []
                    self.laterChanged.emit()
                    self._give_back(self._draft_key(), texts)
                self._queued = ""
                if self._cron_job:
                    self._finish_cron("error", self._app._t.get("code_lost", ""), self._session)
            after, self._after_read = self._after_read, None
            if after and after[0] == self._conv and not result.get("error"):
                after[1]()
            if self._cron_job and not result.get("error"):
                self.cronSession.emit(str(self._cron_job.get("task_id") or ""), self._folder, session)
            self.changed.emit()
            if self._queued:
                text, self._queued = self._queued, ""
                self._send_waiting(text)
            elif self._later:
                text = self._later.pop(0)
                self.laterChanged.emit()
                self._send_waiting(text)
            return
        if self._host is not None:
            self._host["drained"] = True
            if self._host["cancel"].is_set():
                self._host = None
            else:
                self._launch_host()
                return
        was_compacting = self._compacting
        if self._compacting:
            self._invalidate_parts()
            self._compacting = False
            if self._bot:
                self._bot_brief = True           # next turn re-reads SOUL / memory after a compact
            # its line in the thread (« Résumé du fil… », never my message): what it weighed before and after
            before = int(self._idle_before if self._idle_compacting else getattr(self, "_compact_before", 0) or 0)
            after = int(self._usage.get("used") or 0)
            # Vibe tells the thread's new size only at the next model call: read now, « after » was still the size
            # before (« 40 k → 40 k », 18/12). Until a real smaller size comes, the line gives the size summed up,
            # and the next usage_update completes it (_compact_wait)
            known = bool(before and after and after < before * .8)
            gain = f"{_k(before)} → {_k(after)}" if known else _k(before) if before else ""
            at = next((i for i in range(len(self._items.rows) - 1, -1, -1) if self._items.rows[i].get("compact")), -1)
            if result.get("error"):
                if at >= 0:
                    self._items.remove(at)
                at = -1
            elif at >= 0:
                self._items.rows[at].update(key=("code_idle_compacted" if self._idle_compacting else "code_compacted")
                                            if gain else "code_compacted_here", content=gain)
                self._items.touch(at)
            elif self._idle_compacting:
                at = self._items.append({"kind": "notice", "key": "code_idle_compacted", "id": f"notice-{time.time()}",
                                         "content": gain})
            self._compact_wait = (str(self._items.rows[at].get("id") or ""), before) if at >= 0 and before and not known else None
            self._idle_compacting = False
            self._cache_at = 0.0                 # a new start: the provider has not seen it yet
        self._write_text()
        self._busy = False
        for row in self._items.rows:         # what was still asked for is moot now (not a yes Plume asks itself)
            if not (row.get("permission") or {}).get("external"):
                row.pop("permission", None)
        self._asked = None
        error = str(result.get("error") or "")
        stopped = "cancel" in error.lower() or result.get("stopReason") == "cancelled"
        if self._forced is not None and stopped:
            error, result = "", dict(result, stopReason="end_turn")      # stopped for the next message: no « Arrêté »
        if error:
            low = error.lower()
            self._add_error("code_plus_text" if "plan_required" in low else
                            "code_quota" if "402" in low or "quota" in low else
                            "code_busy" if "rate limit" in low or "503" in low or "429" in low or "408" in low or "timeout" in low else
                            "code_stopped" if "cancel" in low else "code_error", error)
        elif result.get("stopReason") == "cancelled":
            repeat_key = "bots_looped_repeat" if self._bot else "code_looped_repeat"
            self._add_error({"text": "code_looped_text", "repeat": repeat_key}.get(self._looped) or
                            ("code_looped" if self._looped else "code_stopped"))
        self._take_steers()
        why = self._why_continue(error, result)
        if why:
            self._remember(self._session, self._title)
            self._continue(why)                  # the same turn for « Annuler »: its checkpoint stays
            return
        self._remember(self._session, self._title)
        if not self._bot and not was_compacting and not result.get("loaded"):
            self._cache_at, self._cache_session = time.time(), self._session   # the last step: the cache has it
            self._arm_idle()
            self.usageChanged.emit()
        flush = self._turn_asked.startswith("[Bot memory flush")
        if self._bot and not error and result.get("stopReason") != "cancelled" and not result.get("loaded"):
            _bot_cache(self._bot, compacted=was_compacting, flush=flush)   # the summary before the cache's end (bots.py)
        if self._bot and not error and result.get("stopReason") != "cancelled":   # stopped: no empty answer kept
            if not (was_compacting or flush):    # a summary, a memory flush: nothing for the list nor the history
                self._bot_preview()
                began = self._items.rows[self._turn_start].get("at") if 0 <= self._turn_start < len(self._items.rows) else 0
                _bot_record(self._bot, self._turn_asked, self._last_answer(), float(began or 0))
            self._stamp_answer()
        if self._bot and self._session and not self._items.frozen:
            save_view(self._bot, self._session, self._items.rows)   # the next opening shows it at once
        elif not error and result.get("stopReason") != "cancelled" and self._turn_asked:
            folder, sid, title, asked, answer = self._folder, self._session, self._title, self._turn_asked, self._last_answer()
            threading.Thread(target=ornis_code.record_history, args=(folder, sid, title, asked, answer), daemon=True,
                             name="ornis-code-history").start()
        if not error and result.get("stopReason") != "cancelled":
            self._offer_vote()
        if self._plan_mode and not error and result.get("stopReason") != "cancelled":
            self._items.append({"kind": "planready", "done": False})
        self.changed.emit()
        self._turn_changes()
        self._refresh_git()
        # « Arrêter »: what waited comes back to the box, it was still sent (22/12). Not a scheduled turn's stop: what
        # the person wrote meanwhile is not about it, it goes
        halted = bool(error) or (stopped and self._forced is None and not self._cron_job and not self._looped)
        # a scheduled turn (routine, a message from a bot, a group turn) ends here, BEFORE what the person wrote
        # meanwhile goes: otherwise its job stayed open and the answer to that private message was taken as the
        # group's answer (09/11)
        if self._cron_job:
            status = "error" if error or result.get("stopReason") == "cancelled" else "ok"
            if status == "error":
                base_err = self._app._t.get("cron_failed", "Échec")
                summary = f"{base_err} — {error}"[:300] if error else base_err
            else:
                summary = self._app._t.get("cron_done", "Terminé")
            self._finish_cron(status, summary, session, cancelled=stopped and self._forced is None)
            if self._forced is None and not self._later and not self._steers:
                return                           # else: what waits goes now, or back into the box on an error
        if self._forced is not None:             # « Envoyer maintenant »: the turn was stopped for it
            text, self._forced = self._forced, None
            self._send_soon(text)
            return
        if self._steers and not halted:           # a bot: what it did not read goes now, as one message
            text = "\n\n".join(t for t, _at in self._steers.values())
            self._steers.clear()
            self._anchor_next = True
            self._send_soon(text)
            return
        if self._steers:                         # stopped: its bubbles leave the thread, the text goes back to the box
            self._drop_steer_rows()
            self._later = [t for t, _at in self._steers.values()] + self._later
            self._steers.clear()
        if self._later and not halted:           # what was written meanwhile goes now
            text = self._later.pop(0)
            self.laterChanged.emit()
            self._send_soon(text)
            return
        if halted and self._later:               # stopped or refused: what waited goes back into the box, not sent
            texts, self._later = self._later, []
            for text in texts:
                self._unhold(text)
            self.laterChanged.emit()
            self.laterReturned.emit("\n\n".join(texts))
        if not error:
            self.finished.emit(self._title or self.folderName)

    def _bg_give_back(self, bg: dict, error):
        """A conversation of the background that ends on an error: said, and what waited there kept for its box."""
        if not error:
            return
        texts = ([] if bg.get("cron_job") else [str(bg.get("queued") or "")]) + list(bg.get("later") or [])
        bg["queued"], bg["later"] = "", []
        self._give_back("b:" + bg["bot"] if bg.get("bot") else "s:" + str(bg.get("session") or ""), texts, front=False)
        if not bg.get("bot"):
            self.problem.emit(self._app._t.get("code_bg_failed", "« %1 » s’est arrêté").replace(
                "%1", str(bg.get("title") or Path(bg["folder"]).name)))

    def _keep_rev(self, folder: str, session: str, rev: str):
        """The turn's checkpoint with its conversation (« /annuler » after it is opened again)."""
        if not rev:
            return
        self.reloadIndex()                           # (another worker, a routine may have written it since)
        found = next((s for s in self._index.get(folder, []) if s.get("id") == session), None)
        if found is not None:
            found["checkpoints"] = (found.get("checkpoints") or [])[-49:] + [rev]
            self._save()

    def _why_continue(self, error, result) -> str:
        """Why the turn should go on by itself ('' when it is really over)."""
        if self._learning:                       # the answer to « anything to keep? », offer or nothing: the end
            self._learning = False
            return ""
        if (error or self._forced is not None or result.get("stopReason") not in (None, "end_turn") or self._plan_mode or self._ask_mode or self._later or self._steers
                or self._continued >= MAX_CONTINUE or not self._agent or not self._session):
            return ""
        rows = self._items.rows[max(0, self._turn_start):]
        last = next((r for r in reversed(rows) if r.get("kind") == "agent"), None)
        text = str((last or {}).get("content") or "").strip()
        if text and tool_as_text(text):
            return "tool"
        tools = [r for r in rows if r.get("kind") == "tool"]
        if any(r.get("status") == "failed" or r.get("answer") for r in tools):
            return ""                            # a step refused or failed: Ornis says so, the user decides
        if not text and not any(r.get("kind") == "notice" and r.get("key") == "bots_silent" for r in rows):
            return "empty"
        if self._bot and not text and not any(r.get("nudged") for r in rows) and _from_person(self._turn_asked):
            return "silent"                       # the turn ended with nothing to read (DeepSeek: reasoning only)
        pending = any(p.get("status") in ("pending", "in_progress") for p in self._plan)
        if pending and tools and not text.endswith("?"):
            return "plan"
        # code changed and nothing run since: sent on once to check it
        if any(r.get("kind") == "notice" and r.get("key") == "code_continued_verify" for r in rows):
            return ""
        changed, last_edit = [], -1
        for at, r in enumerate(tools):
            if r.get("status") == "completed" and r.get("tool") in ("edit", "delete", "move") and is_code(r.get("short") or r.get("path")):
                changed.append(str(r.get("short") or r.get("path")))
                last_edit = at
        if last_edit >= 0 and not any(r.get("tool") == "execute" and r.get("status") == "completed" for r in tools[last_edit + 1:]):
            self._verify_files = ", ".join(dict.fromkeys(changed[-8:]))
            return "verify"
        if (not self._bot and len(tools) >= LEARN_TOOLS and self._folder and ornis_code.ornis_dir(self._folder).is_dir()
                and time.time() - self._learned_at.get(self._session, 0) > LEARN_EVERY):
            return "learn"
        return ""

    def _continue(self, why: str):
        self._continued += 1
        if why == "learn":                       # silent: nothing shown unless Ornis offers something
            self._learning = True
            self._learned_at[self._session] = time.time()
        elif why == "silent":                    # nothing shown: its answer comes
            self._items.append({"kind": "notice", "key": "bots_silent", "content": "", "nudged": True,
                                "id": f"notice-{time.time()}"})
        else:
            self._items.append({"kind": "notice", "key": "code_continued_" + why, "id": f"notice-{time.time()}"})
        self._busy = True
        self.changed.emit()
        agent, sid, bot, conv = self._agent, self._session, self._bot, self._conv

        def work():
            try:
                note = CONTINUE_TEXT[why].format(files=getattr(self, "_verify_files", "")) if why == "verify" else CONTINUE_TEXT[why]
                res = agent.prompt(sid, [{"type": "text", "text": CONTINUE_NOTE + note}])
                self._done.emit(sid, dict(res or {}, _bot=bot, _conv=conv))
            except Exception as error:  # noqa: BLE001
                self._done.emit(sid, {"error": str(error), "_bot": bot, "_conv": conv})
        threading.Thread(target=work, daemon=True, name="ornis-code-continue").start()

    @Slot()
    def stop(self):
        host = self._host
        self._cancel_host()
        if host and not host["drained"]:
            self._host = host
            self._busy = True  # wait for ACP cancellation before accepting another prompt
            self.changed.emit()
        if self._agent and self._session and self._busy:
            self._agent.cancel(self._session)

    # ---- written while Ornis works: waiting above the box (QueueDock), as in the Chat mode ----------------------
    @Property("QVariantList", notify=laterChanged)
    def later(self):
        return list(self._later)

    @Slot(int)
    def dropLater(self, index):
        if 0 <= index < len(self._later):
            self._held.pop(self._later.pop(index), None)
            self.laterChanged.emit()

    @Slot(int)
    def editLater(self, index):
        """« Modifier »: out of the queue, back into the box."""
        if 0 <= index < len(self._later):
            text = self._later.pop(index)
            self._unhold(text)
            self.laterChanged.emit()
            self.laterReturned.emit(text)

    @Slot(int)
    def sendLaterNow(self, index):
        """« Envoyer maintenant »: the turn stops (its changes stay, « Annuler » still undoes them), this one goes next."""
        if not 0 <= index < len(self._later):
            return
        text = self._later.pop(index)
        self.laterChanged.emit()
        if self._busy and self._agent and self._session:
            self._forced = text
            self.stop()
        else:
            self._send_waiting(text)

    @Slot(str)
    def setMode(self, mode):
        if self._bot:
            return                                 # bots stay Autonome; do not rewrite the session prefs
        if self._busy or mode not in ornis_code.MODES or mode == self._mode:
            return
        self._mode = mode
        self._app.setPref("code_mode", mode)
        if self._agent and self._session:
            agent, sid = self._agent, self._session
            threading.Thread(target=lambda: agent.set_mode(sid, mode), daemon=True).start()
        self.changed.emit()

    @Property(bool, notify=changed)
    def planMode(self):
        return False if self._bot else self._plan_mode

    @Property(bool, notify=changed)
    def replaying(self):
        """A conversation being read again (its rows come at the end): « Chargement… », never an empty welcome."""
        return bool(self._replaying)

    @Property(str, notify=changed)
    def agentMode(self):
        """The mode chip: « agent » (edits and runs), « plan » (read only, then a plan) or « ask » (read only, answers)."""
        if self._bot:
            return "agent"
        return "plan" if self._plan_mode else "ask" if self._ask_mode else "agent"

    @Slot(str)
    def setAgentMode(self, mode):
        if self._bot or self._busy or mode not in ("agent", "plan", "ask") or mode == self.agentMode:
            return
        if mode == "plan":
            self._ask_mode = False
            self.setPlanMode(True)
            return
        if self._plan_mode:
            self.setPlanMode(False)
        self._ask_mode = mode == "ask"
        if self._agent and self._session:          # read only: Vibe asks for each edit, decide("plan") refuses it
            agent, sid, m = self._agent, self._session, "ask" if self._ask_mode else self._mode
            threading.Thread(target=lambda: agent.set_mode(sid, m), daemon=True).start()
        self.changed.emit()

    @Slot(bool)
    def setPlanMode(self, on):
        """Plan: Ornis explores and proposes, nothing is changed (every edit and command that writes is refused)."""
        if self._bot:
            return                                 # bots stay in classic Agent + Autonome
        on = bool(on)
        if self._busy or on == self._plan_mode:
            return
        self._plan_mode = on
        if on:
            self._ask_mode = False
        if self._agent and self._session:          # Vibe asks for each edit then: decide("plan") refuses it
            agent, sid, mode = self._agent, self._session, "ask" if on else self._mode
            threading.Thread(target=lambda: agent.set_mode(sid, mode), daemon=True).start()
        self.changed.emit()

    @Slot()
    def runPlan(self):
        """« Exécuter le plan »: back to the chosen autonomy, and Ornis does what it proposed."""
        if self._busy:
            return
        self.setPlanMode(False)
        for i, row in enumerate(self._items.rows):
            if row.get("kind") == "planready" and not row.get("done"):
                row["done"] = True
                self._items.touch(i)
        self.send(self._app._t.get("code_run_plan_text", "Execute the plan above."))

    @Slot(int, str)
    def answer(self, row, option_id):
        """The user's choice on a card asking for a permission (an option id of the agent)."""
        if not 0 <= row < len(self._items.rows):
            return
        item = self._items.rows[row]
        asked = item.get("permission")
        if not asked or option_id not in {o["id"] for o in asked.get("options", [])}:
            return
        if self._agent is None and not asked.get("external"):
            return
        choice = next(o for o in asked["options"] if o["id"] == option_id)
        item.pop("permission", None)
        approved = str(choice.get("kind") or "").startswith("allow")
        if asked.get("external"):              # asked by Plume for a tool of the bot (a removal in the cloud)
            resolve_external(str(asked.get("request")), str(choice.get("kind") or ""))
            item["answer"] = "allowed" if approved else "rejected"
            self._items.touch(row)
            self.changed.emit()
            if asked.get("meet") and not getattr(self, "_answering_meet", False):
                self.gatewayAnswered.emit(str(asked.get("request")), approved)
            return
        if approved and self._bot and asked.get("key"):
            try:
                import ornis_bots  # noqa: PLC0415
                # the key of the very call decide() saw (same locations): the next one is allowed alone
                ornis_bots.remember_approval(self._bot, asked["key"])
            except Exception:  # noqa: BLE001
                pass
        if asked.get("host") and approved:
            self._begin_host(row, asked)
        elif asked.get("request") is not None:
            self._agent.answer(asked["request"], {"outcome": {"outcome": "selected", "optionId": option_id}})
        item["answer"] = "allowed" if approved else "rejected"
        self._items.touch(row)
        self.changed.emit()
        if asked.get("meet") and not getattr(self, "_answering_meet", False):
            self.gatewayAnswered.emit(str(asked.get("request")), approved)

    def answer_request(self, request_id: str, allow: bool, always: bool = False) -> bool:
        """The answer given in Meet (👍 / 👎, « oui » / « non ») to the card of this request. False when it is gone
        (answered in Plume, the turn ended)."""
        for at, item in enumerate(self._items.rows):
            asked = item.get("permission") or {}
            if str(asked.get("request")) != str(request_id) or asked.get("request") is None:
                continue
            want = "allow_once" if allow else "reject_once"
            options = asked.get("options") or []
            if allow and always and asked.get("external"):
                want = "allow_always" if any(o.get("kind") == "allow_always" for o in options) else want
            pick = next((o for o in options if o.get("kind") == want), None) or (
                None if allow else next((o for o in options if str(o.get("kind", "")).startswith("reject")), None))
            if pick is None:
                return False
            self._answering_meet = True
            try:
                self.answer(at, pick["id"])
            finally:
                self._answering_meet = False
            return True
        if resolve_external(str(request_id), "reject_once" if not allow else "allow_always" if always else "allow_once"):
            self.drop_external(str(request_id), "allowed" if allow else "rejected")   # its card was set aside
            return True
        return False

    # ---- a yes Plume asks itself for a tool of the bot (ornis_cloud.BOT_ASKER) ------------------------------------
    def ask_external(self, request: dict, box: dict, bot: str = "") -> bool:
        """The card of a removal in the cloud (or any yes of ornis_consent) in this bot's thread, above its box as
        the agent's own; asked in Meet too when the turn came from there. False when this chat does not hold the bot
        (Ornis's window asks instead)."""
        bot = bot or self._bot
        rid = "plume-" + uuid.uuid4().hex[:12]
        options = [{"id": "allow_once", "kind": "allow_once", "label": ""}]
        if request.get("can_always"):
            options.append({"id": "allow_always", "kind": "allow_always", "label": str(request.get("rule_label") or ""),
                            "text": self._app._t.get("code_allow_always_rule", "%1").replace(
                                "%1", str(request.get("rule_label") or ""))})
        options.append({"id": "reject_once", "kind": "reject_once", "label": ""})
        row = {"kind": "tool", "id": rid, "tool": "delete", "icon": KINDS.get("delete", KINDS["other"]),
               "status": "pending", "title": str(request.get("summary") or "").split("\n")[0][:300], "diff": [],
               "output": "", "path": "", "command": "",
               "permission": {"request": rid, "options": options, "external": True, "reject": "reject_once",
                              "title": self._app._t.get("code_cloud_ask", "") if request.get("action") == "cloud" else ""}}
        if self._bot == bot and bot:
            rows, job, front = self._items.rows, self._cron_job, True
        else:
            bg = self._bg_bots.get(bot)
            if not bg:
                return False
            rows, job, front = bg.setdefault("rows", []), bg.get("cron_job"), False
        EXTERNAL_ASKS[rid] = box
        box["request_id"] = rid
        via_meet = bool(job and job.get("gateway"))
        if via_meet:
            row["permission"]["meet"] = True
        if front:
            self._items.append(row)
        else:
            rows.append(row)
        if via_meet:
            self.gatewayAsk.emit(str(job.get("task_id") or ""), rid, {
                "title": row["title"], "tool": "delete", "always": bool(request.get("can_always")),
                "rule": str(request.get("rule_label") or "")})
        self.changed.emit()
        if front and hasattr(self._app, "notify") and QGuiApplication.focusWindow() is None:
            try:
                self._app.notify(self._title or self.folderName, self._app._t.get("code_permission_wanted", ""), "")
            except Exception:  # noqa: BLE001
                pass
        return True

    def drop_external(self, request: str, answer: str = "rejected") -> None:
        """A card of EXTERNAL_ASKS answered elsewhere or gone (time out): off the thread, wherever it is."""
        for rows, front in [(self._items.rows, True)] + [(b.get("rows") or [], False) for b in self._bg_bots.values()]:
            for at, row in enumerate(rows):
                if str((row.get("permission") or {}).get("request")) == str(request):
                    row.pop("permission", None)
                    row["answer"] = answer
                    if front:
                        self._items.touch(at)
        self.changed.emit()

    @Slot(int)
    def copyCommand(self, at):
        if 0 <= at < len(self._items.rows):
            QGuiApplication.clipboard().setText(self._items.rows[at].get("command", ""))

    @Slot(int)
    def retryOutside(self, at):
        if self._busy or self._host or self.waiting or not 0 <= at < len(self._items.rows):
            return
        row = self._items.rows[at]
        if not row.get("retryOutside") or row.get("id") in self._retry_ids:
            return
        if not ornis_code.retry_outside(row.get("command", ""), row.get("output", ""), self._folder, self.sandbox):
            return
        row["permission"] = {"request": None, "host": True, "title": self._app._t.get("code_retry_outside", "Retry outside sandbox"), "options": [
            {"id": "host-once", "kind": "allow_once", "label": self._app._t.get("code_retry_outside", "Retry outside sandbox")},
            {"id": "host-no", "kind": "reject_once", "label": ""}]}
        self._items.touch(at)
        self.changed.emit()

    def _cancel_host(self):
        host, self._host = self._host, None
        if host:
            host["cancel"].set()
            if not host["drained"]:
                host["agent"].cancel(host["session"])
            if host["opening"] == self._opening and 0 <= host["row"] < len(self._items.rows):
                row = self._items.rows[host["row"]]
                row.update(status="failed", output=self._app._t.get("code_stopped", "Stopped"))
                self._items.touch(host["row"])
            self._busy = False
            self.changed.emit()
            self._turn_changes()

    def _begin_host(self, at, asked):
        row = self._items.rows[at]
        self._retry_ids.add(row["id"])
        host = {"agent": self._agent, "session": self._session, "opening": self._opening,
                "row": at, "command": row["command"], "folder": self._folder,
                "cancel": threading.Event(), "drained": not self._busy, "started": False}
        self._host = host
        row.update(hostOwned=True, retryOutside=False, status="in_progress", output="")
        self._busy = True
        if asked.get("request") is not None:
            outcome = {"outcome": "selected", "optionId": asked["reject"]} if asked.get("reject") else {"outcome": "cancelled"}
            self._agent.answer(asked["request"], {"outcome": outcome})
        if not host["drained"]:
            self._agent.cancel(self._session)
        else:
            self._launch_host()

    def _launch_host(self):
        host = self._host
        if not host or host["started"] or not host["drained"]:
            return
        host["started"] = True
        def work():
            import ornis_process
            import ornis_code_hook
            try:
                if host["cancel"].is_set():
                    return
                result = ornis_process.start(host["command"], cwd=host["folder"], wait=0, sandbox=False)
                while not result.get("done"):
                    if host["cancel"].is_set():
                        ornis_process.stop(result["job"])
                        return
                    result = ornis_process.status(result["job"], wait=.3)
                output = result.get("output", "")
                if result.get("job"):
                    try:
                        output = (ornis_process.JOBS / result["job"] / "output").read_text(errors="replace")
                    except OSError:
                        pass
                if len(output) > ornis_code_hook.KEEP:
                    output = ornis_code_hook.shorten(output, ornis_code_hook.save(host["folder"], "tool", str(host["row"]), output))
                result["output"] = output + "\n[exit " + str(result.get("exit_code")) + "]"
            except Exception as error:
                result = {"output": str(error), "exit_code": -1}
            self._host_done.emit(host, result)
        threading.Thread(target=work, daemon=True, name="ornis-host-command").start()

    def _on_host_done(self, host, result):
        if self._host is not host or host["cancel"].is_set() or host["opening"] != self._opening or host["agent"] is not self._agent:
            return
        self._host = None
        row = self._items.rows[host["row"]]
        row.update(output=result["output"], manual=bool(row.get("admin") and result.get("exit_code") != 0), status="completed" if result.get("exit_code") == 0 else "failed")
        self._items.touch(host["row"])
        note = "[Ornis: host result]\nCommand: " + host["command"] + "\n[Executed outside sandbox]\n" + result["output"] + "\nContinue using this result; do not repeat this command."
        def work():
            try:
                answer = host["agent"].prompt(host["session"], [{"type": "text", "text": note}])
            except Exception as error:
                answer = {"error": str(error)}
            self._done.emit(host["session"], answer)
        threading.Thread(target=work, daemon=True, name="ornis-host-continue").start()
        self.changed.emit()

    # ---- what the agent sends ------------------------------------------------------------------------------------------
    def _bg_update(self, bg: dict, update: dict):
        kind = update.get("sessionUpdate")
        rows = bg.setdefault("rows", [])
        if kind in ("agent_message_chunk", "agent_thought_chunk", "user_message_chunk"):
            text = _text(update.get("content"))
            role = {"agent_message_chunk": "agent", "agent_thought_chunk": "thought", "user_message_chunk": "user"}[kind]
            last = rows[-1] if rows else None
            if last is None or last.get("kind") != role or (role == "user" and not bg.get("replaying")):
                if role == "user" and not bg.get("replaying"):
                    return
                row = {"kind": role, "role": "human" if role == "user" else "assistant", "content": "",
                       "id": f"{role}-{len(rows)}"}
                rows.append(row)
            else:
                row = last
            row["content"] = row.get("content", "") + text
            self._clean_row_text(row, True)
        elif kind in ("tool_call", "tool_call_update"):
            tid = str(update.get("toolCallId") or "")
            tools = bg.setdefault("tools", {})
            at = tools.get(tid, -1)
            if at < 0 or at >= len(rows):
                row = {"kind": "tool", "id": tid, "title": "", "tool": "other", "status": "pending",
                       "icon": KINDS["other"], "diff": [], "output": "", "path": "", "command": ""}
                rows.append(row)
                tools[tid] = len(rows) - 1
            else:
                row = rows[at]
            raw = update.get("rawInput") if isinstance(update.get("rawInput"), dict) else None
            if raw is not None:
                row["raw"] = raw
                row["command"] = str(raw.get("command") or row.get("command") or "")
                row["path"] = str(raw.get("path") or raw.get("file_path") or row.get("path") or "")
            if update.get("title"):
                row["title"] = str(update["title"])
            if update.get("kind"):
                row["tool"] = str(update["kind"])
                row["icon"] = KINDS.get(row["tool"], KINDS["other"])
            if update.get("status"):
                row["status"] = str(update["status"])
        elif kind == "usage_update":
            _bot_usage(str(bg.get("bot") or ""), int(update.get("used") or 0))
        elif kind == "session_info_update":
            title = str(update.get("title") or "")
            if title:
                bg["title"] = title
                self._remember_for(bg["folder"], bg["session"], title, bg["bot"], touch=not bg.get("replaying"))

    def _on_update(self, agent, sid, update):
        self._activity_at = time.time()          # Bots' watchdog: a delivered turn with no news for long is stuck
        if sid != self._session or agent is not self._agent:   # only the agent in use writes
            bg = next((b for b in self._bg_bots.values() if b.get("agent") is agent), None)
            if bg is not None:
                bg["activity"] = time.time()
                self._bg_update(bg, update)
            return
        kind = update.get("sessionUpdate")
        if kind in ("agent_message_chunk", "agent_thought_chunk", "user_message_chunk"):
            text = _text(update.get("content"))
            role = {"agent_message_chunk": "agent", "agent_thought_chunk": "thought", "user_message_chunk": "user"}[kind]
            last = self._items.rows[-1] if self._items.rows else None
            if last is None or last.get("kind") != role or (role == "user" and not self._replaying):
                if role == "user" and not self._replaying:
                    return                            # our own bubble is already there
                self._write_text()
                at = self._items.append({"kind": role, "role": "human" if role == "user" else "assistant", "content": "",
                                         "id": f"{role}-{len(self._items.rows)}"})
            else:
                at = len(self._items.rows) - 1
            self._pending_text.setdefault(at, []).append(text)
            if self._bot and role in ("agent", "thought") and not self._replaying:
                self._status_tick()                   # « écrit… » / « réfléchit… » without waiting for the flush
            if role == "agent" and not self._bot and not self._replaying and text.strip() and time.time() - self._said_at > 5:
                self._said_at = time.time()           # the user reads something: the silent stretch starts again
                _said(self._bot, self._session)
            if self._replaying:
                pass                                  # written when the row changes, and at the end of the replay
            elif not self._flush.isActive():
                self._flush.start()
        elif kind in ("tool_call", "tool_call_update"):
            self._write_text()
            self._tool(update)
        elif kind == "plan":
            self._repeats.clear()                     # advancing the plan starts a new step
            self._plan = [{"text": str(e.get("content") or ""), "status": str(e.get("status") or "pending")}
                          for e in update.get("entries") or []]
            self.planChanged.emit()
        elif kind == "usage_update":
            previous = int(self._usage.get("used") or 0)
            self._usage = {"used": int(update.get("used") or 0), "size": int(update.get("size") or 0)}
            if self._bot:
                _bot_usage(self._bot, self._usage["used"])
            wait = getattr(self, "_compact_wait", None)
            if wait and not self._compacting and not self._replaying:
                self._compact_wait = None           # the first size after a summary: the line gets its « → »
                used = int(self._usage["used"])
                at = self._items.find("id", wait[0]) if wait[0] else -1
                if 0 < used < wait[1] * .8 and at >= 0:
                    self._items.rows[at]["content"] = f"{_k(wait[1])} → {_k(used)}"
                    self._items.touch(at)
            if self._compacting or int(self._usage["used"]) < previous * .7:
                self._invalidate_parts()
                self._flushed = False                # summarised: the reads and the memory note start again
                _forget_reads(self._bot, self._session)
                if self._bot:
                    self._bot_brief = True
            self.usageChanged.emit()
            if not self._replaying:                   # a replayed conversation: the gateway measured another request
                self._measure.start()
        elif kind == "session_info_update":
            title = str(update.get("title") or "")
            renamed = any(s.get("renamed") for s in self._index.get(self._folder, []) if s.get("id") == self._session)
            if title and not renamed:
                self._title = title
                self._remember(self._session, title, touch=not self._replaying)
                self.changed.emit()
        elif kind == "available_commands_update":
            self._commands = [{"name": str(c.get("name") or ""), "description": str(c.get("description") or "")}
                              for c in update.get("availableCommands") or []
                              if isinstance(c, dict) and c.get("name") and str(c["name"]).lower() not in HIDDEN_COMMANDS]
        elif kind == "current_mode_update":
            pass                                      # our mode decides (decide()), whatever the agent shows

    # ---- a bot's chat: the hour of each message, a bar for each day (as a messaging app) --------------------------
    def _row_time(self, row: dict) -> float:
        return float(row.get("at") or 0) if (row.get("ask") or row.get("kind") in ("peer", "day") or row.get("when")) else 0

    def _day_row(self, ts: float) -> dict:
        return {"kind": "day", "id": f"day-{datetime.fromtimestamp(ts).date().isoformat()}", "at": ts,
                "content": _day_label(ts, getattr(self._app, "lang", "fr"), self._app._t)}

    def _needs_day(self, before: int, ts: float) -> bool:
        """No row of that day comes before this place: a day bar goes there."""
        day = datetime.fromtimestamp(ts).date()
        for row in reversed(self._items.rows[:before]):
            when = self._row_time(row)
            if when:
                return datetime.fromtimestamp(when).date() != day
        return True

    def _stamp_live(self, at: int, ts: float):
        row = self._items.rows[at]
        row.update(at=ts, when=_clock(ts))
        self._items.touch(at)
        if self._needs_day(at, ts):
            for k, other in enumerate(self._items.rows):   # past midnight: yesterday's « Aujourd'hui » becomes « Hier »
                if other.get("kind") == "day":
                    other["content"] = self._day_row(float(other.get("at") or ts))["content"]
                    self._items.touch(k)
            self._items.insert(at, self._day_row(ts))

    def _stamp_answer(self, ts: float = 0):
        """The hour on the turn's last bubble of the bot (as the hour of a message received)."""
        ts = ts or time.time()
        for at in range(len(self._items.rows) - 1, -1, -1):
            row = self._items.rows[at]
            if row.get("ask"):
                return
            if row.get("kind") == "agent" and str(row.get("content") or "").strip():
                row.update(at=ts, when=_clock(ts))
                self._items.touch(at)
                return

    def _stamp_from_history(self):
        """After a replay (it has no hours): each turn takes its hours from the bot's history (ornis_bots.record_turn),
        matched from the end, then a bar is put before the first message of each day."""
        try:
            import ornis_bots  # noqa: PLC0415
            history = ornis_bots.read_history(self._bot)
        except Exception:  # noqa: BLE001
            return
        history = [h for h in history if h.get("source") != "post"]    # a routine's own session: not this thread
        rows = [r for r in self._items.rows if r.get("kind") != "day"]
        turns = [i for i, r in enumerate(rows) if _turn_source(r)]
        j = len(history) - 1
        for n in range(len(turns) - 1, -1, -1):
            row = rows[turns[n]]
            source = _turn_source(row)
            text = " ".join(str(row.get("content") or "").split())[:60]

            def same(h: dict) -> bool:
                if str(h.get("source") or "person") != source:
                    return False
                if source != "person":
                    return True
                asked = " ".join(str(h.get("asked") or "").split())
                return not text or text[:40] in asked or asked[:40] in text

            hit = next((k for k in range(j, max(-1, j - 4), -1) if same(history[k])), -1)
            if hit < 0:
                continue
            h, j = history[hit], hit - 1
            done = float(h.get("at") or 0)
            began = float(h.get("started") or 0) or done
            row.update(at=began, when=_clock(began))
            end = turns[n + 1] if n + 1 < len(turns) else len(rows)
            for k in range(end - 1, turns[n], -1):
                if rows[k].get("kind") == "agent" and str(rows[k].get("content") or "").strip():
                    rows[k].update(at=done, when=_clock(done))
                    break
            if j < 0:
                break
        out, last = [], None
        for row in rows:
            ts = float(row.get("at") or 0) if row.get("ask") else 0
            if ts and datetime.fromtimestamp(ts).date() != last:
                out.append(self._day_row(ts))
                last = datetime.fromtimestamp(ts).date()
            out.append(row)
        self._items.rows = out

    def _place_dated(self, row: dict):
        """A row with a time (a bot exchange) before the first message that came after it; at the end without one."""
        ts = float(row.get("at") or 0)
        rows = self._items.rows
        at = next((i for i, r in enumerate(rows) if self._row_time(r) > ts), len(rows))
        if not ts:
            pass
        elif (at < len(rows) and rows[at].get("kind") == "day"
              and datetime.fromtimestamp(float(rows[at].get("at") or 0)).date() == datetime.fromtimestamp(ts).date()):
            at += 1                                # that day's bar is already there: under it
        elif self._needs_day(at, ts):
            self._items.insert(at, self._day_row(ts))
            at += 1
        self._items.insert(at, row)

    def syncBotExchanges(self):
        if not self._bot or self._replaying:
            return
        self._sync_routine_posts()
        import ornis_bots
        profile = ornis_bots.get(self._bot) or {}
        seen = profile.get("exchange_seen") or {}
        messages = []
        for path in ornis_bots.EXCHANGES.glob("*.jsonl"):
            ids = path.stem.split("__")
            if len(ids) == 2 and self._bot in ids:
                messages += ornis_bots.read_exchange(*ids, limit=500)
        messages.sort(key=lambda row: float(row.get("at") or 0))
        # One line per moment of exchanges: every message between bots that follows another with nothing of the
        # thread between them, the same day, whatever the bot, is one row (its faces, how many, when). It was one
        # pill per bot and per burst, which piled up and lengthened the thread (18/12)
        timed = [t for t in (self._row_time(r) for r in self._items.rows if r.get("kind") not in ("peer", "day")) if t]
        lang = getattr(self._app, "lang", "fr")
        groups = []
        for row in messages:
            ts = float(row.get("at") or 0)
            peer = row["to"] if row["from"] == self._bot else row["from"]
            slot = next((i for i, t in enumerate(timed) if t > ts), len(timed))
            day = datetime.fromtimestamp(ts).date() if ts else None
            unread = ts > float(seen.get(peer) or 0)
            last = groups[-1] if groups else None
            if last is not None and last["_slot"] == slot and last["_day"] == day:
                last["count"] += 1
                last["at"] = ts
                last["unread"] = last["unread"] or unread
                hit = next((p for p in last["peers"] if p["peer"] == peer), None)
                if hit is None:
                    last["peers"].append({"peer": peer, "count": 1})
                else:
                    hit["count"] += 1
            else:
                groups.append({"kind": "peer", "id": "exchange-" + str(row["id"]), "peer": peer,
                               "peers": [{"peer": peer, "count": 1}], "count": 1, "first": ts, "at": ts,
                               "unread": unread, "content": "", "_slot": slot, "_day": day})
        keep = set()
        for group in groups:
            group.pop("_slot"), group.pop("_day")
            group["when"] = _when(group["at"], lang)
            keep.add(group["id"])
            at = next((i for i, r in enumerate(self._items.rows) if r.get("id") == group["id"]), -1)
            if at < 0:                             # in its place among the messages (by time), not all at the end
                self._place_dated(group)
            elif any(self._items.rows[at].get(k) != v for k, v in group.items()):
                self._items.rows[at].update(group)
                self._items.touch(at)
        for at in range(len(self._items.rows) - 1, -1, -1):   # a line taken into a longer one: gone
            row = self._items.rows[at]
            if row.get("kind") == "peer" and row.get("id") not in keep:
                self._items.remove(at)

    def _sync_routine_posts(self):
        """The answers of the bot's routines that ran in sessions of their own (posts.jsonl): in the thread at their
        hour, each as « Routine « name » » then the bot's message, as a routine of the thread shows."""
        if self._busy:
            return                                 # after the turn: rows inserted mid-turn shift the streamed ones
        try:
            import ornis_bots  # noqa: PLC0415
            posts = ornis_bots.read_posts(self._bot)
        except Exception:  # noqa: BLE001
            return
        have = {r.get("id") for r in self._items.rows}
        for post in posts:
            pid = "post-" + str(post["id"])
            if pid in have:
                continue
            ts = float(post.get("at") or 0) or time.time()
            if post.get("kind") == "person":       # written while the bot worked, read in that turn
                self._place_dated({"kind": "user", "role": "human", "id": pid, "content": str(post.get("text") or ""),
                                   "post": True, "at": ts, "when": _clock(ts)})
                continue
            name = str(post.get("name") or "")
            self._place_dated({"kind": "notice", "id": pid + "-head", "key": "bots_routine_turn" if name else "bots_routine_any",
                               "content": name, "ask": True, "post": True, "at": ts, "when": _clock(ts)})
            self._place_dated({"kind": "agent", "id": pid, "content": str(post.get("text") or ""), "post": True,
                               "at": ts, "when": _clock(ts)})

    @staticmethod
    def _clean_row_text(row: dict, is_bot: bool = False):
        if row.get("kind") == "user":
            row["ask"] = True                      # a turn begins here (its hour, in a bot's chat)
        if row.get("kind") == "user" and row["content"].startswith(CONTINUE_NOTE):
            rest = row["content"][len(CONTINUE_NOTE):]
            row.update(kind="notice", key="bots_silent", content="") if rest.startswith("The person wrote to you directly") \
                else row.update(kind="notice", key="code_continued_" + ("tool" if rest.startswith("You wrote") else "plan"))
        if row.get("kind") == "user" and row["content"].strip() == "/compact":
            # a summary asked (or made while you were away), read again: its line, as when it was made (18/12: shown
            # as my message on reopening)
            row.update(kind="notice", key="code_compacted_here", content="", compact=True)
        if row.get("kind") == "user" and row["content"].startswith("[Ornis: host result]"):
            row.update(kind="notice", key="code_host_done", content="")
        for hidden in (RETRACT_NOTE, UNDONE_NOTE, PLAN_NOTE, ASK_NOTE):
            if row.get("kind") == "user" and row["content"].startswith(hidden):
                row["content"] = row["content"][len(hidden):]
        if row.get("kind") == "user":
            for _ in range(6):
                body = row["content"]
                if body.startswith(("[Project notebook", "[Bot identity for", "[Bot memory note", "[Project memory note",
                                    "[Routine posts", "[Your last report", "[Your thread's last",
                                    "[What this routine's check")):
                    cut = body.find("\n]\n\n")
                    if cut < 0:
                        break
                    row["content"] = body[cut + 4:]
                elif body.startswith(("[Files of the working folder", "[The working folder is empty.]",
                                      "[Scheduled routine")):
                    cut = body.find("]\n\n")
                    if cut < 0:
                        break
                    row["content"] = body[cut + 3:]
                else:
                    break
            if row["content"].startswith("[Meet ·"):
                _meet_bubble(row)
            elif row["content"].startswith(("[Bot message from", "[Bot memory flush")):
                row.update(kind="notice", key="bots_silent", content="")
            elif row["content"].startswith("[Group message in"):
                row.update(kind="notice", key="bots_group_turn", content=_group_title(row["content"]))
            elif row["content"].startswith("[Scheduled Code task:"):
                if is_bot:                         # a routine: one line, never its instructions as my message
                    name = _routine_title(row["content"])
                    row.update(kind="notice", key="bots_routine_turn" if name else "bots_routine_any", content=name)
                else:                              # a Code routine: its prompt, without the note for the agent
                    cut = row["content"].find("]\n\n")
                    if cut >= 0:
                        row["content"] = row["content"][cut + 3:]
        if row.get("kind") == "agent" and "MCP server '" in row.get("content", ""):
            # Vibe's own warning (« MCP server 'x' failed to connect: … ») came in the answer's text, glued after it
            # (« …Rien à ajouter. [SILENT]MCP server 'scott-e-admin' failed… », 18/12): out of the bubble, said once
            # as a toast (_write_text), never posted to Meet or a group
            names = MCP_DOWN.findall(row["content"])
            if names:
                row["content"] = MCP_DOWN.sub("", row["content"]).rstrip()
                row["mcp_down"] = sorted(set(row.get("mcp_down") or []) | set(names))
        if is_bot and row.get("kind") == "agent" and "SILENT" in row.get("content", ""):
            import ornis_bots  # noqa: PLC0415
            kept = ornis_bots.strip_silent(row["content"])
            if not kept and not row["content"].rstrip().endswith(("[SILENT", "[SIL", "[")):
                # nothing for the person (« [SILENT] », however written): hide the bubble
                row.update(kind="notice", key="bots_silent", content="")
            elif kept and (row["content"].rstrip().endswith("]") or "[SILENT]" in row["content"]):
                row["content"] = kept                  # the answer, without the marker (at its end, or before a warning)
        if row.get("kind") == "user" and row["content"].startswith("[Project command /"):
            name = row["content"][len("[Project command "):].split(" ", 1)[0]
            if "]\n\n" in row["content"]:
                row["content"] = name             # the bubble shows the command, as when it was sent
        if row.get("kind") == "user" and row["content"].startswith("[Files of the working folder"):
            cut = row["content"].find("]\n\n")      # the folder's files we joined to the first message: not shown
            if cut >= 0:
                row["content"] = row["content"][cut + 3:]

    def _write_text(self):
        for at, pieces in self._pending_text.items():
            text = "".join(pieces)
            if 0 <= at < len(self._items.rows):
                row = self._items.rows[at]
                row["content"] = row.get("content", "") + text
                self._clean_row_text(row, bool(self._bot))
                for name in row.get("mcp_down") or []:
                    if name not in self._mcp_told and not self._replaying:
                        self._mcp_told.add(name)        # once per server and window, not at every turn
                        self.problem.emit(self._app.t["code_mcp_down"].replace("%1", name))
                step = len(row["content"]) // 2000
                if (not self._replaying and row.get("kind") in ("agent", "thought") and step > row.get("_step", 0)
                        and not row.update(_step=step) and repeating(row["content"])):
                    if self._agent and self._session and self._busy and not self._looped:
                        self._looped = "text"        # the model repeats itself: stopped before it eats the day's limit
                        self._agent.cancel(self._session)
                self._items.touch(at)
        self._pending_text.clear()
        self._status_tick()

    def _tool(self, update):
        tid = str(update.get("toolCallId") or "")
        at = self._tools.get(tid, -1)
        if at < 0 and tid.startswith("checkpoint:compaction"):
            # Vibe's summary of the conversation, read again: the same line as when it was made, not a step
            if self._items.find("id", tid) < 0 and not any(r.get("cp") == tid for r in self._items.rows[-8:]):
                last = self._items.rows[-1] if self._items.rows else None
                if last is not None and last.get("compact") and last.get("key") == "code_compacted_here" and not last.get("cp"):
                    last["cp"] = tid                   # the « /compact » just read again: already its line
                    self._items.touch(len(self._items.rows) - 1)
                else:
                    self._items.append({"kind": "notice", "key": "code_compacted_here", "id": tid, "content": "",
                                        "compact": True})
            return
        if at < 0:
            at = self._items.append({"kind": "tool", "id": tid, "title": "", "tool": "other", "status": "pending",
                                     "icon": KINDS["other"], "diff": [], "output": "", "path": "", "command": ""})
            self._tools[tid] = at
        row = self._items.rows[at]
        if row.get("hostOwned"):
            return
        raw = update.get("rawInput") if isinstance(update.get("rawInput"), dict) else None
        if raw is not None:
            row["raw"] = raw
            row["command"] = str(raw.get("command") or row.get("command") or "")
            row["path"] = str(raw.get("path") or raw.get("file_path") or row.get("path") or "")
        if update.get("title"):
            row["title"] = str(update["title"])
        if update.get("kind"):
            row["tool"] = str(update["kind"])
            row["icon"] = KINDS.get(row["tool"], KINDS["other"])
        if update.get("status"):
            row["status"] = str(update["status"])
        for loc in update.get("locations") or []:
            if isinstance(loc, dict) and loc.get("path") and not row.get("path"):
                row["path"] = str(loc["path"])
        for content in update.get("content") or []:
            if not isinstance(content, dict):
                continue
            if content.get("type") == "diff":
                row["path"] = str(content.get("path") or row.get("path") or "")
                if self._bot and self._replaying:
                    continue                      # a bot's thread hides its steps: no diff to work out on replay
                row["diff"] = diff_lines(row["path"], content.get("oldText"), str(content.get("newText") or ""))
                row["added"] = sum(1 for d in row["diff"] if d["t"] == "+")
                row["removed"] = sum(1 for d in row["diff"] if d["t"] == "-")
            else:
                text = _text(content)
                if text:
                    row["output"] = (row.get("output", "") + text)[-MAX_OUTPUT:] if row["tool"] == "execute" else text[-MAX_OUTPUT:]
        if row.get("tool") == "execute" and row.get("command"):
            # what it does as the card's title (the model's `# …` line, else the shared table), the command under it
            import ornis_describe  # noqa: PLC0415
            note, body = ornis_describe.split_note(row["command"])
            row["shown"] = body or row["command"]
            row["note"] = note or ornis_describe.describe(body, getattr(self._app, "_lang", "fr"))
        if row.get("tool") == "execute":
            row["retryOutside"] = (row.get("status") == "failed" and tid not in self._retry_ids
                                    and ornis_code.retry_outside(row.get("command", ""), row.get("output", ""), self._folder, self.sandbox))
        if row.get("status") == "failed" and row.get("tool") in ("read", "search", "edit") and not row.get("_counted"):
            row["_counted"] = True               # the same failing call again and again: it goes round in circles
            key = (row.get("tool"), row.get("path") or row.get("title"))
            self._failures[key] = self._failures.get(key, 0) + 1
            if sum(self._failures.values()) >= 6 or self._failures[key] >= 3:
                if self._agent and self._session and self._busy and not self._looped:
                    self._looped = True
                    self._agent.cancel(self._session)
        if row.get("status") == "completed" and not row.get("_repeat"):
            # the same command or search, done again and again although it answered (04/11: one grep 40 times)
            row["_repeat"] = True
            tool_kind = row.get("tool")
            if tool_kind in ("edit", "delete", "move"):
                self._repeats.clear()             # an edit starts a new round of checks
            elif tool_kind not in ("other", "think"):
                raw = row.get("raw") or {"command": row.get("command"), "path": row.get("path"), "title": row.get("title")}
                if row.get("shown") and isinstance(raw.get("command"), str):
                    raw = dict(raw, command=row["shown"])          # the `# what it does` line is not the call
                what = json.dumps(raw, sort_keys=True)
                if what:
                    key = (tool_kind, what)
                    fingerprint = hashlib.sha256(str(row.get("output") or "").encode("utf-8", "replace")).hexdigest()
                    previous, count = self._repeats.get(key, (None, 0))
                    if self._bot and self._repeats.get("_last") != key:
                        count = 0
                    self._repeats["_last"] = key
                    self._repeats[key] = (fingerprint, count + 1 if previous == fingerprint else 1)
                    # the hook warned the model at the third (ornis_code_hook.loop_note); stopped at the fifth, as in the
                    # editor extension
                    limit = 10 if self._bot else 5
                    if self._repeats[key][1] >= limit and self._agent and self._session and self._busy and not self._looped:
                        self._looped = "repeat"
                        self._agent.cancel(self._session)
        if row.get("path") and self._folder:
            try:
                row["short"] = str(Path(row["path"]).resolve().relative_to(self._folder))
            except ValueError:
                row["short"] = row["path"]
        self._items.touch(at)
        self._status_tick()                          # bot: refresh its live status bubble

    def _on_permission(self, request_id, sid, tool, options):
        tid = str((tool or {}).get("toolCallId") or "")
        if sid != self._session:
            bg = next((b for b in self._bg_bots.values() if b.get("session") == sid and b.get("agent") is not None), None)
            if bg is not None:
                if tid:
                    self._bg_update(bg, dict(tool, toolCallId=tid, sessionUpdate="tool_call"))
                at = (bg.get("tools") or {}).get(tid, -1)
                rows = bg.get("rows") or []
                row = rows[at] if 0 <= at < len(rows) else {}
                call = {"kind": row.get("tool") or (tool or {}).get("kind"),
                        "rawInput": row.get("raw") or (tool or {}).get("rawInput") or {},
                        "title": row.get("title") or (tool or {}).get("title"),
                        "locations": [*((tool or {}).get("locations") or []), *([{"path": row["path"]}] if row.get("path") else [])],
                        "content": (tool or {}).get("content") or []}
                # Plan and Ask hold there too: a conversation in Plan sent to the background ran its commands and
                # wrote its files on a yes nobody gave (22/12)
                aside = "plan" if (bg.get("plan_mode") or bg.get("ask_mode")) and not bg.get("bot") else bg.get("mode") or "auto"
                verdict = ornis_code.decide(aside, call, sandboxed=bool(ornis_code.sandbox_kind()),
                                            folder=bg["folder"], bot=bg["bot"])
                if bg.get("cron_job") and verdict == "ask":
                    verdict = "reject"
                opts = [o for o in options or [] if isinstance(o, dict)]
                if verdict in ("allow", "reject") or at < 0:
                    want = "allow_once" if verdict == "allow" else "reject_once"
                    pick = next((o for o in opts if o.get("kind") == want), None) or next(
                        (o for o in opts if str(o.get("kind", "")).startswith("reject")), None)
                    outcome = {"outcome": "selected", "optionId": pick.get("optionId")} if pick else {"outcome": "cancelled"}
                    bg["agent"].answer(request_id, {"outcome": outcome})
                else:
                    choices = [{"id": o.get("optionId"), "kind": str(o.get("kind") or ""), "label": ""}
                               for o in opts if o.get("optionId") != "allow_always_permanent"]
                    reject = next((o.get("optionId") for o in opts if o.get("kind") == "reject_once"), None)
                    row["permission"] = {"request": request_id, "options": choices, "host": False, "reject": reject,
                                         "title": "", "key": ornis_code.approval_key(call, bg["folder"])}
                    self._bg_wants(bg)
                return
        if tid and sid == self._session:
            self._tool(dict(tool, toolCallId=tid))
        at = self._tools.get(tid, -1)
        row = self._items.rows[at] if at >= 0 else {}
        call = {"kind": row.get("tool"), "rawInput": row.get("raw") or {}, "title": row.get("title"),
                "locations": [*((tool or {}).get("locations") or []), *([{"path": row["path"]}] if row.get("path") else [])],
                "content": (tool or {}).get("content") or []}
        # Bots always decide as Autonome (even if a leftover prefs mode remains on _mode).
        mode = "plan" if ((self._plan_mode or self._ask_mode) and not self._bot) else ("auto" if self._bot else self._mode)
        verdict = ornis_code.decide(mode, call, sandboxed=bool(ornis_code.sandbox_kind()),
                                    folder=self._folder, bot=self._bot)
        if at < 0 or sid != self._session or self._host is not None:
            verdict = "reject"
        via_meet = bool(self._cron_job and self._cron_job.get("gateway"))
        if self._cron_job and verdict == "ask" and not via_meet:   # unattended: refuse what still needs a human
            verdict = "reject"
        opts = [o for o in options or [] if isinstance(o, dict)]
        if verdict in ("allow", "reject") or at < 0 or sid != self._session:
            want = "allow_once" if verdict == "allow" else "reject_once"
            pick = next((o for o in opts if o.get("kind") == want), None) or next(
                (o for o in opts if str(o.get("kind", "")).startswith("reject")), None)
            if self._agent:
                outcome = {"outcome": "selected", "optionId": pick.get("optionId")} if pick else {"outcome": "cancelled"}
                self._agent.answer(request_id, {"outcome": outcome})
            if at >= 0 and sid == self._session and verdict == "reject":
                row["answer"] = "plan" if (self._plan_mode or self._ask_mode) else "blocked"
                self._items.touch(at)
            return
        choices = []
        for o in opts:
            k = str(o.get("kind") or "")
            if o.get("optionId") == "allow_always_permanent" or (k == "allow_always" and (ornis_code.always_ask(call, self._folder) or row.get("tool") in ("read", "search", "edit", "delete", "move"))):
                continue                              # a lasting rule would skip our checks: only for this conversation
            label = ""
            meta = (o.get("_meta") or {}).get("required_permissions") or []
            if k == "allow_always" and meta:
                label = str(meta[0].get("label") or "")
            choices.append({"id": o.get("optionId"), "kind": k, "label": label})
        import ornis_shell
        admin = row.get("tool") == "execute" and ornis_shell.classify(row.get("command", "")).get("level") == "admin"
        reject = next((o.get("optionId") for o in opts if o.get("kind") == "reject_once"), None)
        if via_meet and admin and re.search(r"(^|[\s;&|(])(sudo|pkexec|su|doas|run0)(\s|$)", row.get("command", "")):
            # it asks for the computer's password in a window there: nobody is in front of it to type it
            if self._agent and reject:
                self._agent.answer(request_id, {"outcome": {"outcome": "selected", "optionId": reject}})
            row["answer"] = "blocked"
            self._items.touch(at)
            return
        row["permission"] = {"request": request_id, "options": choices, "host": admin, "reject": reject, "title": self._app._t.get("code_admin", "Administration") if admin else ""}
        if self._bot:
            row["permission"]["key"] = ornis_code.approval_key(call, self._folder)   # remembered on « Autoriser »
        row["admin"] = admin
        if admin:
            row["title"] = self._app._t.get("code_admin", "Administration")
        if via_meet:
            row["permission"]["meet"] = True
            self.gatewayAsk.emit(str(self._cron_job.get("task_id") or ""), str(request_id),
                                 {"title": row.get("title") or "", "tool": row.get("tool") or "",
                                  "command": row.get("command") or "", "path": row.get("path") or ""})
        self._items.touch(at)
        self.changed.emit()
        if hasattr(self._app, "notify") and QGuiApplication.focusWindow() is None:
            try:
                self._app.notify(self._title or self.folderName, self._app._t.get("code_permission_wanted", ""), "")
            except Exception:  # noqa: BLE001
                pass

    # ---- checkpoints: what a turn changed, and « Annuler ces modifications » (as /rewind in Claude Code) ---------------
    def _on_checked(self, session, rev):
        target = self._passed_on(session) if session != self._conv else None
        if target is not None:
            target._on_checked(session, rev)
            return
        bg = self._bg_of(session)
        if bg is not None:
            bg["turn_rev"] = rev
        elif session in (self._session, self._conv) or not session:
            self._turn_rev = rev

    def _turn_changes(self):
        rev, folder, session, opening = self._turn_rev, self._folder, self._session, self._opening
        self._turn_rev = ""
        if not rev or not folder:
            return
        self._keep_rev(folder, session, rev)

        def work():
            try:
                self._changes.emit(opening, rev, ornis_code.Checkpoints(folder).changes(rev))
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=work, daemon=True, name="ornis-code-changes").start()

    def _on_changes(self, opening, rev, files):
        if opening != self._opening or not files:
            return
        self._bench.refresh()
        self._items.append({"kind": "changes", "rev": rev, "files": files[:200], "count": len(files),
                            "added": sum(f["added"] for f in files), "removed": sum(f["removed"] for f in files), "undone": False})

    @Slot(str)
    def rewind(self, rev):
        """The folder back as it was before that turn (the turns after it are undone too)."""
        folder = self._folder
        if not rev or not folder or self._busy:
            return

        def work():
            try:
                self._restored.emit(rev, ornis_code.Checkpoints(folder).restore(rev), "")
            except Exception as error:  # noqa: BLE001
                self._restored.emit(rev, 0, str(error))
        threading.Thread(target=work, daemon=True, name="ornis-code-rewind").start()

    @Slot(str, str)
    def rewindFile(self, rev, path):
        """One file of a turn back as it was before it (the others stay as Ornis left them)."""
        folder = self._folder
        if not rev or not path or not folder or self._busy:
            return

        def work():
            try:
                ok = ornis_code.Checkpoints(folder).restore_file(rev, path)
            except Exception:  # noqa: BLE001
                ok = False
            self._file_restored.emit(rev, path, ok)
        threading.Thread(target=work, daemon=True, name="ornis-code-rewind-file").start()

    def _on_file_restored(self, rev, path, ok):
        t = self._app._t
        if not ok:
            self.problem.emit(t.get("code_undo_failed", ""))
            return
        for i, row in enumerate(self._items.rows):
            if row.get("kind") == "changes" and row.get("rev") == rev:
                row["reverted"] = list(row.get("reverted") or []) + [path]
                self._items.touch(i)
        if self._agent and self._session:
            self._tell_undone = True              # its view of that file is old: told with the next message
        self.refreshFiles()
        self._refresh_git()
        self._bench.refresh()

    @Slot(str, str)
    def commit(self, message, branch):
        """Git: everything changed in the folder committed, on a new branch first when one is named."""
        folder, message, branch = self._folder, (message or "").strip(), (branch or "").strip()
        if not folder or not message or self._busy:
            return

        def work():
            self._committed.emit(ornis_code.git_commit(folder, message, branch))
        threading.Thread(target=work, daemon=True, name="ornis-code-commit").start()

    def _on_committed(self, problem):
        t = self._app._t
        if problem:
            self.problem.emit(t.get("code_commit_failed", "").replace("%1", problem))
        else:
            self._app.toast.emit(t.get("code_committed", ""))
        self._refresh_git()
        self._bench.refresh()

    @Slot()
    def undoLast(self):
        """« /annuler »: the changes of the last turn that made some, even after the conversation was reopened."""
        for row in reversed(self._items.rows):
            if row.get("kind") == "changes" and not row.get("undone"):
                self.rewind(row["rev"])
                return
        found = next((s for s in self._index.get(self._folder, []) if s.get("id") == self._session), None)
        revs = (found or {}).get("checkpoints") or []
        if revs:
            self.rewind(revs[-1])
        else:
            self.problem.emit(self._app._t.get("code_nothing_to_undo", ""))

    def _on_restored(self, rev, count, problem):
        t = self._app._t
        if problem:
            self.problem.emit(t.get("code_undo_failed", ""))
            return
        # this turn and every later one are undone
        later = False
        for i, row in enumerate(self._items.rows):
            if row.get("kind") == "changes" and (row.get("rev") == rev or later):
                later = True
                if not row.get("undone"):
                    row["undone"] = True
                    self._items.touch(i)
        self.problem.emit(t.get("code_undone", "").replace("%1", str(count)) if count else t.get("code_nothing_to_undo", ""))
        if count and self._agent and self._session:
            self._tell_undone = True              # the agent hears it with the next message: its view of the files is old
        self.refreshFiles()
        self._bench.refresh()

    # ---- the box: the messages sent before (↑), taking the last one back, pasting an image ---------------------------
    def _remember_prompt(self, text):
        rows = [t for t in self._history.get(self._folder, []) if t != text][-99:] + [text]
        self._history[self._folder] = rows
        try:
            HISTORY.parent.mkdir(parents=True, exist_ok=True)
            system.private_write(HISTORY, json.dumps(self._history, ensure_ascii=False))
        except OSError:
            pass

    @Slot(int, result=str)
    def historyAt(self, back):
        """The message sent `back` times ago in this folder (1 = the last one), "" past the oldest."""
        rows = self._history.get(self._folder, [])
        return rows[-back] if 0 < back <= len(rows) else ""

    # ---- 👍 / 👎 (ornis_core/feedback.py): under the turn's last answer, and now and then the « Was it useful? » card --
    def _offer_vote(self):
        """The turn ended well: its last answer can be judged; the card after a real task (3 tools or more), not for a
        scheduled run nobody watches."""
        rows = self._items.rows
        start = max(0, self._turn_start)
        at = next((i for i in range(len(rows) - 1, start - 1, -1)
                   if rows[i].get("kind") == "agent" and str(rows[i].get("content") or "").strip()), None)
        if at is None:
            return
        tools = [r for r in rows[start:] if r.get("kind") == "tool"]
        product = "bot" if self._bot else "code"
        ref = f"{self._session or 'local'}:{rows[at].get('id')}:{int(time.time())}"
        asked = next((str(r.get("content") or "") for r in rows[start:] if r.get("kind") == "user"), self._turn_asked or "")
        rows[at].update(votable=True, ref=ref, vote=0, ask=not self._cron_job and feedback.should_ask(self._app, product, len(tools) >= 3),
                        fb={"product": product, "asked": str(asked)[:1200], "answer": str(rows[at].get("content") or "")[:1500],
                            "used": [str(r.get("title") or r.get("tool") or "") + ("!" if r.get("status") == "failed" else "") for r in tools][:60],
                            "meta": {"version": feedback.version(), "mode": "plan" if self._plan_mode else "agent", "tools": len(tools),
                                     "failed": sum(1 for r in tools if r.get("status") == "failed"), "notes": self._continued}})
        self._items.touch(at)

    def _voted_row(self, row_id):
        at = next((i for i, r in enumerate(self._items.rows) if str(r.get("id")) == str(row_id) and r.get("votable")), None)
        return (at, self._items.rows[at]) if at is not None else (None, None)

    def _send_vote(self, row, vote, asked=False, reason="", comment="", excerpt=""):
        fb = row.get("fb") or {}
        feedback.send(self._app, product=fb.get("product", "code"), ref=row["ref"], vote=vote, asked=asked, reason=reason,
                      comment=comment, excerpt=excerpt, meta=fb.get("meta") or {})

    @Slot(str, int)
    def vote(self, row_id, value):
        """👍 (1) or 👎 (-1) on the turn's answer, the same again to take it back."""
        at, row = self._voted_row(row_id)
        if row is None:
            return
        value = 0 if int(row.get("vote") or 0) == value else value
        row.update(vote=value, ask=False)
        self._items.touch(at)
        if value == 1:
            self._app.toast.emit(self._app._t.get("vote_thanks", ""))
        self._send_vote(row, value)

    @Slot(str, int)
    def answerCard(self, row_id, value):
        """The « Was it useful? » card: 👍, 👎 (its « why ? » opens) or ✕ (0: no opinion, none for a week)."""
        at, row = self._voted_row(row_id)
        if row is None:
            return
        value = max(-1, min(1, int(value)))
        row.update(vote=value, ask=False)
        self._items.touch(at)
        if value == 0:
            feedback.calm(self._app, (row.get("fb") or {}).get("product", "code"))
        elif value == 1:
            self._app.toast.emit(self._app._t.get("vote_thanks", ""))
        self._send_vote(row, value, asked=True)

    @Slot(str, str, str, bool)
    def voteDetail(self, row_id, reason, comment, share):
        """Why a 👎: a reason, the user's words, and the request, the tools used and the answer only if `share`."""
        at, row = self._voted_row(row_id)
        if row is None:
            return
        fb = row.get("fb") or {}
        excerpt = ""
        if share:
            excerpt = "\n\n".join(x for x in ["> " + fb.get("asked", ""), ("Outils : " + ", ".join(fb.get("used") or [])) if fb.get("used") else "",
                                                fb.get("answer", "")] if x)[:3000]
        self._app.toast.emit(self._app._t.get("vote_sent", ""))
        self._send_vote(row, -1, reason=reason if reason in feedback.AGENT_REASONS else "", comment=comment.strip()[:500], excerpt=excerpt)

    @Slot(result=str)
    def editLast(self):
        """« Modifier » my last message (as Échap Échap in Claude Code): it comes back in the box, it and what followed
        leave the conversation, its file changes are undone; the agent hears that the next message replaces it."""
        if self._busy:
            return ""
        at = max((i for i, r in enumerate(self._items.rows) if r.get("kind") == "user" and not r.get("queued")), default=-1)
        if at < 0:
            return ""
        text = self._items.rows[at].get("content", "")
        undo = next((r for r in self._items.rows[at:] if r.get("kind") == "changes" and not r.get("undone")), None)
        if undo:
            self.rewind(undo["rev"])
        self._items.reset(self._items.rows[:at])
        self._retract = bool(self._session)
        self.changed.emit()
        return text

    @Slot(result=bool)
    def paste(self):
        """Ctrl+V: an image (a screenshot) or files of the clipboard joined to the message; text is left to the box."""
        mime = QGuiApplication.clipboard().mimeData()
        if mime is None:
            return False
        if mime.hasUrls() and any(u.isLocalFile() for u in mime.urls()):
            self.addFiles([u.toLocalFile() for u in mime.urls() if u.isLocalFile()])
            return True
        if mime.hasImage():
            image = QGuiApplication.clipboard().image()
            if image.isNull():
                return False
            PASTED.mkdir(parents=True, exist_ok=True)
            path = PASTED / time.strftime("Capture %Y-%m-%d %H.%M.%S.png")
            image.save(str(path), "PNG")
            self.addFiles([str(path)])
            return True
        return False

    @Slot(str)
    def openPath(self, path):
        """A file of a card (read, changed) in the app of the computer that opens it (the editor)."""
        target = Path(path) if Path(path).is_absolute() else Path(self._folder) / path
        if target.exists():
            system.open_url(target.as_uri())

    @Slot(str, str, bool)
    def pin(self, folder, session, on):
        self.reloadIndex()
        found = next((s for s in self._index.get(folder, []) if s.get("id") == session), None)
        if found is not None:
            found["pinned"] = bool(on)
            self._save()
            self.changed.emit()

    @Property(int, notify=changed)
    def lastUser(self):
        """The row of my last message sent (its « Modifier »), -1 when none."""
        return max((i for i, r in enumerate(self._items.rows) if r.get("kind") == "user" and not r.get("queued")), default=-1)

    @Property("QVariantMap", notify=changed)
    def git(self):
        return self._git

    def _refresh_git(self):
        folder = self._folder

        def work():
            info = ornis_code.git_info(folder) if folder else {}
            self._git_seen.emit(folder, info)
        threading.Thread(target=work, daemon=True, name="ornis-code-git").start()

    def _on_git(self, folder, info):
        if folder == self._folder and info != self._git:
            self._git = info
            self.changed.emit()

    def _add_error(self, key, detail=""):
        self._items.append({"kind": "error", "key": key, "detail": detail[:300]})

    # ---- the list of conversations ---------------------------------------------------------------------------------------
    def _remember(self, session, title, touch: bool = True):
        self._remember_for(self._folder, session, title, self._bot, touch=touch)

    def _remember_for(self, folder: str, session: str, title: str, bot: str = "", touch: bool = True):
        if not session or not folder:
            return
        self.reloadIndex()
        rows = self._index.setdefault(folder, [])
        found = next((s for s in rows if s.get("id") == session), None)
        now = time.time()
        if found is None:
            found = {"id": session, "title": title or "", "created": now, "updated": now}
            rows.append(found)
        if title and not found.get("renamed"):
            found["title"] = title
        if touch or "updated" not in found:
            found["updated"] = now
        if bot:
            found["bot"] = bot
            try:
                import ornis_bots  # noqa: PLC0415
                fields = {"session": session}          # its preview is its last answer (_bot_preview), not a title
                if touch:
                    fields["updated"] = now
                ornis_bots.update(bot, fields)
            except Exception:  # noqa: BLE001
                pass
        self._save()

    def _save(self):
        try:
            INDEX.parent.mkdir(parents=True, exist_ok=True)
            system.private_write(INDEX, json.dumps(self._index, ensure_ascii=False))
        except OSError:
            pass

    def shutdown(self):
        self._put_back()
        self._write_drafts()
        self._cancel_host()
        if self._cron_job:
            self._finish_cron("error", self._app._t.get("code_stopped", "Arrêté"), self._session)
        if self._agent is not None:
            self._agent.close()
            self._agent = None
        for bid in list(self._bg_bots):
            self._close_bg_bot(bid)
