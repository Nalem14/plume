"""Built-in MCP server `ornis-cloud` and the `plume` command: the cloud of the Orneos account signed in Plume (or
Orneos Connect) — Files, Notes, Tasks (Tâches) and the Kanban (Deck's boards, with our links) — for Ornis Code, its
bots and routines, and for a person in a terminal (ornis_cloud_cli.py).

Same tools both ways (TOOLS, call_tool). The app password stays in this computer's keychain (cloud.account()): Code
reaches the tools through the local MCP bridge of Plume (ornis_mcp_http, /mcp/cloud/<key>), and its `plume` command
through that bridge too (ORNIS_CLOUD_URL / ORNIS_CLOUD_TOKEN in its launcher, ornis_code.ensure_cron_bins).

What removes something or shows it to others (cloud_delete, files_share) is asked first: the window of Ornis on this
computer (ornis_desktop.run, action « cloud »: its mode and journal), « o/N » in a terminal, `--yes` in a script.
Ornis's command without the bridge never does it.

Deck: the same routes as the Kanban (nextcloud/apps/kanban/js/kanban.js › api, checked by tools/kanban-deck-check.php
at each Deck update): internal /apps/deck/… and its OCS; the card links are ours (/apps/kanban/api/…, kanban_links).
`OCS-APIRequest: true` lets an app password through their CSRF check.
Nothing is logged: no query, no title, no content.
"""
from __future__ import annotations

import email.utils
import http.client
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
TASKS_TREE = str(Path(HERE).parent / "orneos-tasks")         # tasks_core (CalDAV + VTODO), Qt-free
if TASKS_TREE not in sys.path:
    sys.path.append(TASKS_TREE)

D, C, OC, NC = "DAV:", "urn:ietf:params:xml:ns:caldav", "http://owncloud.org/ns", "http://nextcloud.com/ns"
READ_PART = 20000                    # characters of a file or note per answer (the model reads the next part)
MAX_READ = 8 * 1024 * 1024           # files_read: bigger files go through files_transfer
LIST_MAX = 1000
ASK_WAIT = 45                        # seconds a tool call waits for the person's answer (the agent's call would time out)
LABEL_COLORS = ["31CC7C", "317CCC", "FF7A66", "F1DB50", "7C31CC", "CC317C", "3A3B3D", "2F7D6D"]
TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ".css", ".js", ".ts", ".py",
            ".php", ".sh", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".log", ".sql", ".ics", ".vcf", ".tex",
            ".rst", ".java", ".c", ".h", ".cpp", ".go", ".rs", ".rb", ".kt", ".swift", ".qml", ".svg", ".env.example"}
PRIORITY = {"high": 1, "haute": 1, "medium": 5, "moyenne": 5, "low": 9, "basse": 9, "none": 0, "": 0}
PRIORITY_NAME = {1: "high", 2: "high", 3: "high", 4: "high", 5: "medium", 6: "low", 7: "low", 8: "low", 9: "low"}


class CloudError(Exception):
    """A refusal or a failure, said in words the agent (or the person) can act on."""


# ---- the tools -----------------------------------------------------------------------------------------------------
def _obj(props: dict, required: list | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


_S, _I, _B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
_SL = {"type": "array", "items": {"type": "string"}}
_ANY_ID = {"type": ["integer", "string"]}
_CARD_SPEC = {
    "type": "object",
    "description": "A card: title, and optionally column (title), description, due, start, labels, assign, checklist",
    "properties": {"title": _S, "column": _S, "description": _S, "due": _S, "start": _S, "labels": _SL,
                   "assign": _SL, "checklist": _SL, "done": _B},
    "required": ["title"],
}

TOOLS = [
    # Files
    {"name": "files_list", "description": "List a folder of the user's cloud Files (path from the root, « / » by default). "
     "depth 2 or 3 also lists subfolders.",
     "inputSchema": _obj({"path": _S, "depth": {"type": "integer", "minimum": 1, "maximum": 3}})},
    {"name": "files_read", "description": "Read a text file of the cloud (txt, md, csv, json, code…) in parts of 20000 "
     "characters. Binary files (images, PDF, office): use files_transfer to download them into the project folder.",
     "inputSchema": _obj({"path": _S, "part": {"type": "integer", "minimum": 1}}, ["path"])},
    {"name": "files_write", "description": "Write a text file in the cloud. mode: create (default, refuses an existing "
     "file), replace, append. Missing folders are created.",
     "inputSchema": _obj({"path": _S, "content": _S, "mode": {"type": "string", "enum": ["create", "replace", "append"]}},
                         ["path", "content"])},
    {"name": "files_transfer", "description": "Copy a file between the cloud and this computer: download (cloud → local "
     "path, relative to the project folder) or upload (local → cloud). overwrite: replace an existing file.",
     "inputSchema": _obj({"direction": {"type": "string", "enum": ["download", "upload"]}, "cloud_path": _S,
                          "local_path": _S, "overwrite": _B}, ["direction", "cloud_path", "local_path"])},
    {"name": "files_mkdir", "description": "Create a folder in the cloud (and its missing parents).",
     "inputSchema": _obj({"path": _S}, ["path"])},
    {"name": "files_move", "description": "Move or rename a file or folder in the cloud (copy: true to copy instead).",
     "inputSchema": _obj({"source": _S, "destination": _S, "copy": _B, "overwrite": _B}, ["source", "destination"])},
    {"name": "files_search", "description": "Find files and folders of the cloud by name.",
     "inputSchema": _obj({"query": _S, "limit": _I}, ["query"])},
    {"name": "files_share", "description": "Share a file or folder: with an account (with: its username) or by a public "
     "link (link: true). permission read (default) or edit. The user is asked to confirm in a window.",
     "inputSchema": _obj({"path": _S, "with": _S, "link": _B, "permission": {"type": "string", "enum": ["read", "edit"]},
                          "password": _S, "expire": {"type": "string", "description": "YYYY-MM-DD"}, "note": _S}, ["path"])},
    # Notes
    {"name": "notes_list", "description": "List the user's notes (newest first): id, title, category. query also "
     "searches their text; category keeps one category.",
     "inputSchema": _obj({"query": _S, "category": _S, "limit": _I})},
    {"name": "notes_get", "description": "Read a note (Markdown) and the Kanban cards linked to it.",
     "inputSchema": _obj({"id": _I, "part": {"type": "integer", "minimum": 1}}, ["id"])},
    {"name": "notes_save", "description": "Create a note (no id) or change one (id): title, content (Markdown, replaces "
     "it), append (added at the end), category, favorite.",
     "inputSchema": _obj({"id": _I, "title": _S, "content": _S, "append": _S, "category": _S, "favorite": _B})},
    # Tasks
    {"name": "tasks_lists", "description": "The user's task lists (Tâches): id, name, read-only or shared.",
     "inputSchema": _obj({})},
    {"name": "tasks_list", "description": "Tasks of one list (id or name) or all: status open (default), done or all; "
     "query filters on title, notes and tags. Subtasks have a parent (the uid of their task).",
     "inputSchema": _obj({"list": _S, "status": {"type": "string", "enum": ["open", "done", "all"]}, "query": _S,
                          "limit": _I})},
    {"name": "tasks_save", "description": "Create a task (no uid; list = id or name, a new list if none has that name, "
     "else the first list) or change one "
     "(uid). due: YYYY-MM-DD or YYYY-MM-DDTHH:MM (local), \"\" removes it. priority: high, medium, low, none. parent: "
     "uid of the task it is a subtask of. repeat: DAILY, WEEKDAYS, WEEKLY, BIWEEKLY, MONTHLY, YEARLY, an RRULE, or \"\". "
     "add_links: [{url, title}] (a note, a file, a card of the Kanban…). done: true completes it.",
     "inputSchema": _obj({"uid": _S, "list": _S, "title": _S, "notes": _S, "due": _S, "priority": _S, "tags": _SL,
                          "parent": _S, "flagged": _B, "repeat": _S, "done": _B,
                          "add_links": {"type": "array", "items": {"type": "object", "properties": {"url": _S, "title": _S},
                                                                   "required": ["url"]}}})},
    # Calendar
    {"name": "calendar_list", "description": "The user's calendars: id, name, read-only or shared (the Kanban's boards "
     "appear as read-only calendars).",
     "inputSchema": _obj({})},
    {"name": "calendar_events", "description": "Events between start and end (YYYY-MM-DD or YYYY-MM-DDTHH:MM, local; by "
     "default the next 14 days), repeated ones expanded; calendar (id or name) keeps one, query filters on title, "
     "place and description. With uid: that event in full (description, people, reminders, repetition).",
     "inputSchema": _obj({"start": _S, "end": _S, "calendar": _S, "query": _S, "uid": _S, "limit": _I})},
    {"name": "calendar_save", "description": "Create an event (no uid; calendar = id or name, else the first one) or "
     "change one (uid; a repeated event changes for all its dates). start / end: YYYY-MM-DDTHH:MM (local), or "
     "YYYY-MM-DD with all_day. alarms: minutes before (e.g. [10, 1440]). repeat: DAILY, WEEKLY, MONTHLY, YEARLY, \"\" "
     "to stop, or {freq, interval, byday: [MO…], count, until}. attendees: e-mail addresses invited (the cloud mails "
     "them the invitation: the user confirms in a window first).",
     "inputSchema": _obj({"uid": _S, "calendar": _S, "title": _S, "start": _S, "end": _S, "all_day": _B, "location": _S,
                          "description": _S, "alarms": {"type": "array", "items": {"type": "integer"}},
                          "repeat": {"type": ["string", "object"]}, "attendees": _SL})},
    # Contacts
    {"name": "contacts_search", "description": "Find the user's contacts by name, e-mail, phone, company or nickname "
     "(empty query: the first ones): uid, name, e-mails, phones, company, address, birthday, note.",
     "inputSchema": _obj({"query": _S, "limit": _I})},
    {"name": "contacts_save", "description": "Create a contact (no uid; book = id or name of an address book, else the "
     "first one) or change one (uid): name, given, family, emails, phones, org, title, birthday (YYYY-MM-DD), "
     "addresses ([{street, city, code, country, type}] or one line each), url, note, categories. A list given replaces "
     "the contact's list.",
     "inputSchema": _obj({"uid": _S, "book": _S, "name": _S, "given": _S, "family": _S, "emails": _SL, "phones": _SL,
                          "org": _S, "title": _S, "birthday": _S,
                          "addresses": {"type": "array", "items": {"type": ["string", "object"]}}, "url": _S,
                          "note": _S, "categories": _SL})},
    # Tables
    {"name": "tables_list", "description": "The user's tables (Tables app): id, title, emoji, owner.",
     "inputSchema": _obj({})},
    {"name": "tables_rows", "description": "A table's columns (id, title, type, choices) and rows (id, values by column "
     "title); query keeps the rows where a value contains it.",
     "inputSchema": _obj({"table_id": _I, "query": _S, "limit": _I, "offset": _I}, ["table_id"])},
    {"name": "tables_save", "description": "Create a table (no table_id: title, emoji, columns) or add columns to one. "
     "A column: {title, type: text, long_text, link, number, stars, progress, date, datetime, select, multi_select, "
     "check; options: [labels] for select}.",
     "inputSchema": _obj({"table_id": _I, "title": _S, "emoji": _S,
                          "columns": {"type": "array", "items": {"type": "object", "properties": {
                              "title": _S, "type": _S, "options": _SL}, "required": ["title"]}}})},
    {"name": "tables_row_save", "description": "Add a row to a table (no row_id) or change one: values by column title "
     "(or id). select: the choice's label (multi_select: a list); check: true / false; date: YYYY-MM-DD.",
     "inputSchema": _obj({"table_id": _I, "row_id": _I, "values": {"type": "object"}}, ["table_id", "values"])},
    # Kanban (Deck)
    {"name": "deck_boards", "description": "The user's Kanban boards (own and shared): id, title, rights.",
     "inputSchema": _obj({"archived": _B})},
    {"name": "deck_board", "description": "A board in full: labels, members, columns in order (the « done » column is "
     "marked) and their cards (labels, people, dates, done, checklist n/m, depends_on, linked kinds, comment count). "
     "Archived cards with archived: true.",
     "inputSchema": _obj({"board_id": _I, "archived": _B}, ["board_id"])},
    {"name": "deck_card", "description": "One card in full: description (Markdown), checklist items, labels, people, "
     "dates, done, the cards it depends on, its links (notes, tasks, files, events, contacts, mails, Meet, cards), "
     "attachments and the last comments.",
     "inputSchema": _obj({"card_id": _I}, ["card_id"])},
    {"name": "deck_board_save", "description": "Create a board (no board_id) or change one. To build a complete board in "
     "one call: title, color (hex), columns (titles, in order), labels ([{title, color}] or titles; on a new board "
     "they replace Deck's default ones), done_column (title of the column where done cards go), cards (each with "
     "its column). On an existing board, columns, labels and cards are added.",
     "inputSchema": _obj({"board_id": _I, "title": _S, "color": _S, "archived": _B, "columns": _SL,
                          "labels": {"type": "array", "items": {"type": ["string", "object"]}}, "done_column": _S,
                          "cards": {"type": "array", "items": _CARD_SPEC}})},
    {"name": "deck_column_save", "description": "Add a column to a board (no column_id) or change one: title, order "
     "(0 = first), done_column (true: done cards go there; one per board).",
     "inputSchema": _obj({"board_id": _I, "column_id": _I, "title": _S, "order": _I, "done_column": _B}, ["board_id"])},
    {"name": "deck_label_save", "description": "Add a label to a board (no label_id) or rename / recolor one.",
     "inputSchema": _obj({"board_id": _I, "label_id": _I, "title": _S, "color": _S}, ["board_id"])},
    {"name": "deck_card_save", "description": "Create a card (no card_id: board_id + column (id or title) + title) or "
     "change one. Moving: column (id or title of the same board) or column_id of another board, position top / bottom / "
     "number; copy: true copies instead. due / start: YYYY-MM-DD or YYYY-MM-DDTHH:MM (local), \"\" removes. labels "
     "replaces the card's labels (titles; missing ones are created), add_labels / remove_labels change some. assign / "
     "unassign: usernames (« me » for the user). Checklist = « - [ ] » lines of the description: checklist_add (texts), "
     "checklist_check / checklist_uncheck (item numbers from 1, or texts). depends_on: card ids this one waits for. "
     "done: true marks it done (it goes to the done column if the board has one).",
     "inputSchema": _obj({"card_id": _I, "board_id": _I, "column": _ANY_ID, "column_id": _I, "title": _S,
                          "description": _S, "append_description": _S, "due": _S, "start": _S, "done": _B,
                          "archived": _B, "labels": _SL, "add_labels": _SL, "remove_labels": _SL, "assign": _SL,
                          "unassign": _SL, "position": {"type": ["string", "integer"]}, "checklist_add": _SL,
                          "checklist_check": {"type": "array", "items": {"type": ["integer", "string"]}},
                          "checklist_uncheck": {"type": "array", "items": {"type": ["integer", "string"]}},
                          "depends_on": {"type": "array", "items": {"type": "integer"}}, "copy": _B})},
    {"name": "deck_dependency", "description": "« Dépend de »: card_id waits for depends_on (card ids of the same "
     "board). remove: true removes the dependency.",
     "inputSchema": _obj({"card_id": _I, "depends_on": {"type": "array", "items": {"type": "integer"}}, "remove": _B},
                         ["card_id", "depends_on"])},
    {"name": "deck_link", "description": "« Lié à »: links between a card and the other things of the account. action: "
     "list (a card's links), add (to a note_id, task_uid, file_path, other_card_id or any Orneos url), new_note / "
     "new_task (created and linked; title, content), remove (link_id), done (link_id + done: ticks a linked task or "
     "card), linked (the cards that link a note_id, task_uid, file_path, other_card_id or url).",
     "inputSchema": _obj({"action": {"type": "string", "enum": ["list", "add", "new_note", "new_task", "remove", "done",
                                                                "linked"]},
                          "card_id": _I, "note_id": _I, "task_uid": _S, "file_path": _S, "other_card_id": _I, "url": _S,
                          "title": _S, "content": _S, "link_id": _I, "done": _B}, ["action"])},
    {"name": "deck_comment", "description": "A card's comments: without message, the last ones; with message, adds one "
     "(@username mentions someone; reply_to: id of the comment answered).",
     "inputSchema": _obj({"card_id": _I, "message": _S, "reply_to": _I, "limit": _I}, ["card_id"])},
    {"name": "deck_search", "description": "Find cards on all boards. query accepts Deck's filters: tag:Label, "
     "list:Column, date:overdue|today|week|month|none, assigned:username. scope: upcoming = the user's cards by due date.",
     "inputSchema": _obj({"query": _S, "scope": {"type": "string", "enum": ["search", "upcoming"]}})},
    # Connectors (the orneos app's Connectors: Gmail, Outlook, Notion, GitHub, Slack…; the tokens stay in the cloud)
    {"name": "connectors_list", "description": "The user's connected outside services (Gmail, Google Calendar, Outlook, "
     "Notion, GitHub, Slack, Trello…, in the cloud's Connectors): each account's handle, the actions it allows with their "
     "risk (read, write, send, delete), what the user did not allow, and what could be connected. Call it first when "
     "the user speaks of an outside service or of doing something there.",
     "inputSchema": _obj({})},
    {"name": "connectors_describe", "description": "An action of a connected account: what it does, its inputs (JSON "
     "schema), its risk and whether it is allowed. Call it before the first connectors_call of an action.",
     "inputSchema": _obj({"account": _S, "action": _S}, ["account", "action"])},
    {"name": "connectors_options", "description": "The choices of a field that depend on the account (its calendars, "
     "folders, boards, channels…): use the value of the chosen option in connectors_call, never its label. input: the "
     "inputs already chosen (some lists depend on them).",
     "inputSchema": _obj({"account": _S, "action": _S, "field": _S, "input": {"type": "object"}, "search": _S},
                         ["account", "action", "field"])},
    {"name": "connectors_call", "description": "Run an action of a connected account with the inputs of its "
     "input_schema. Only what the user allowed runs; what sends or deletes opens a window where the user confirms "
     "(say so in one sentence; if they refuse, do not try another way). A file input is a path of the user's cloud; "
     "files an action returns are saved in the cloud (Ornis/Connecteurs/<service>/). Each call is written in the "
     "user's Connectors journal.",
     "inputSchema": _obj({"account": _S, "action": _S, "input": {"type": "object"}}, ["account", "action"])},
    # Removing
    {"name": "cloud_delete", "description": "Remove something from the cloud, after the user confirms in a window: "
     "file (path, to the trash), note (id), task (uid), event (uid, the whole series), contact (uid), card / column / "
     "board (id, to Deck's trash), label (id), comment (id + card_id), share (id), table / row (id of the Tables app). "
     "Say in one sentence that a window asks them.",
     "inputSchema": _obj({"kind": {"type": "string", "enum": ["file", "note", "task", "event", "contact", "card", "column",
                                                              "board", "label", "comment", "share", "table", "row"]},
                          "id": _ANY_ID, "path": _S, "uid": _S, "card_id": _I}, ["kind"])},
]
TOOL_NAMES = {tool["name"] for tool in TOOLS}
CONFIRMED = {"cloud_delete", "files_share"}
# What may be « Toujours autorisé » (12/12/2026, « il demande toujours une confirmation pour supprimer ») : a removal
# that goes to a trash (Kanban, Files, Notes, the calendar's), one rule per kind, kept in Ornis's rules (Réglages ›
# Ordinateur, removable). Never: a whole board, a contact, a table, a share or an invitation (no way back, or others).
ALWAYS_KINDS = ("card", "column", "label", "comment", "task", "event", "note", "file")
# Who asks the person when a bot's tool call needs a yes (Plume's Bots: in the bot's thread, and in Meet when the
# turn came from there), set by the app that runs the bridge; None: Ornis's window, as before.
BOT_ASKER = None


# ---- transport -----------------------------------------------------------------------------------------------------
def _parse(raw: bytes):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _q(path: str) -> str:
    return urllib.parse.quote(path, safe="/")


def _cpath(path) -> str:
    """A path of Files: from the root, « / » separated, no « .. »."""
    parts = [p for p in str(path or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise CloudError("A cloud path cannot contain « .. ».")
    return "/" + "/".join(parts)


class Cloud:
    def __init__(self, server: str, user: str, password: str):
        self.server, self.user, self.password = server.rstrip("/"), user, password
        from base64 import b64encode
        self._auth = "Basic " + b64encode(f"{user}:{password}".encode()).decode()
        self._boards = None
        self._tasks = None

    @classmethod
    def signed_in(cls) -> "Cloud":
        import cloud
        account = cloud.account()
        if not account:
            raise CloudError("No Orneos account on this computer: open Plume and sign in (or Orneos Connect).")
        return cls(*account)

    # ---- HTTP
    def request(self, method, path, body=None, headers=None, timeout=30, stream_to=None):
        url = path if path.startswith("http") else self.server + path
        head = {"Authorization": self._auth, "OCS-APIRequest": "true", "Accept": "application/json",
                "User-Agent": "Plume (ornis-cloud)"}
        if headers:
            head.update(headers)
        data = body
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            head.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            data = body.encode()
        req = urllib.request.Request(url, data=data, headers=head, method=method)
        try:
            res = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as err:
            return err.code, err.read(), {k.lower(): v for k, v in err.headers.items()}
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            raise CloudError(f"The cloud cannot be reached ({type(err).__name__}).") from err
        with res:
            headers_out = {k.lower(): v for k, v in res.getheaders()}
            try:
                if stream_to is not None:
                    got = 0
                    while True:
                        chunk = res.read(1 << 16)
                        if not chunk:
                            break
                        stream_to.write(chunk)
                        got += len(chunk)
                    size = headers_out.get("content-length", "")
                    if size.isdigit() and got < int(size):          # read piece by piece, a cut answer ends quietly
                        raise CloudError("The cloud's answer was cut short: nothing was changed. Try again.")
                    return res.status, b"", headers_out
                return res.status, res.read(), headers_out
            except (http.client.HTTPException, OSError) as err:
                raise CloudError(f"The cloud's answer was cut short ({type(err).__name__}): try again.") from err

    def call(self, method, path, body=None, what="", timeout=30):
        status, raw, _ = self.request(method, path, body, timeout=timeout)
        data = _parse(raw)
        if not 200 <= status < 300:
            raise CloudError(_refusal(status, data, what))
        if isinstance(data, dict) and isinstance(data.get("ocs"), dict):
            data = data["ocs"].get("data")
        return data

    def deck(self, method, path, body=None, what=""):
        return self.call(method, "/index.php/apps/deck" + path, body, what)

    def deck_ocs(self, method, path, body=None, what=""):
        sep = "&" if "?" in path else "?"
        return self.call(method, "/ocs/v2.php/apps/deck/api/v1.0/" + path.lstrip("/") + sep + "format=json", body, what)

    def kanban(self, method, path, body=None, what=""):
        return self.call(method, "/index.php/apps/kanban" + path, body, what)

    def notes(self, method, path, body=None, what=""):
        return self.call(method, "/index.php/apps/notes/api/v1" + path, body, what)

    def ocs(self, method, path, body=None, what=""):
        sep = "&" if "?" in path else "?"
        return self.call(method, "/ocs/v2.php/" + path.lstrip("/") + sep + "format=json", body, what)

    def dav_url(self, path: str) -> str:
        return f"/remote.php/dav/files/{_q(self.user)}" + _q(_cpath(path))


def _refusal(status: int, data, what: str) -> str:
    message = ""
    if isinstance(data, dict):
        meta = (data.get("ocs") or {}).get("meta") if isinstance(data.get("ocs"), dict) else None
        message = str((meta or {}).get("message") or data.get("message") or data.get("error") or "")[:200]
    thing = f" ({what})" if what else ""
    if status == 401:
        return "The cloud refused the account's app password: sign in again in Plume."
    if status == 403:
        return f"Not allowed{thing}: the account cannot change this." + (f" {message}" if message else "")
    if status == 404:
        return f"Not found{thing}."
    if status == 423:
        return f"Locked{thing}: someone has it open; try again in a few minutes."
    if status == 507:
        return "The cloud is full (no space left in the account's storage)."
    return f"The cloud answered {status}{thing}." + (f" {message}" if message else "")


# ---- Files ---------------------------------------------------------------------------------------------------------
PROPFIND = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop>'
            '<d:resourcetype/><d:getcontentlength/><d:getlastmodified/><d:getcontenttype/><oc:fileid/><oc:size/>'
            '<oc:share-types/></d:prop></d:propfind>')


def _when(value: str) -> str:
    try:
        return email.utils.parsedate_to_datetime(value).astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""


def _propfind(cl: Cloud, path: str, depth: str = "1") -> list[dict]:
    path = _cpath(path)
    status, raw, _ = cl.request("PROPFIND", cl.dav_url(path), PROPFIND,
                                {"Depth": depth, "Content-Type": "application/xml; charset=utf-8"}, timeout=60)
    if status == 404:
        raise CloudError(f"Not found in Files: {path}")
    if status != 207:
        raise CloudError(_refusal(status, None, path))
    try:
        doc = ET.fromstring(raw)
    except ET.ParseError as err:
        raise CloudError("The cloud sent an unreadable answer.") from err
    prefix = f"/remote.php/dav/files/{cl.user}"
    out = []
    for resp in doc.findall(f"{{{D}}}response"):
        href = urllib.parse.unquote(resp.findtext(f"{{{D}}}href") or "")
        rel = href.split(prefix, 1)[1] if prefix in href else href
        props = {}
        for stat in resp.findall(f"{{{D}}}propstat"):
            if "200" in (stat.findtext(f"{{{D}}}status") or ""):
                for prop in stat.find(f"{{{D}}}prop") or []:
                    props[prop.tag] = prop
        rtype = props.get(f"{{{D}}}resourcetype")
        folder = rtype is not None and rtype.find(f"{{{D}}}collection") is not None
        size = (props.get(f"{{{OC}}}size") if folder else props.get(f"{{{D}}}getcontentlength"))
        shares = props.get(f"{{{OC}}}share-types")
        item = {"path": "/" + rel.strip("/") if rel.strip("/") else "/", "name": rel.rstrip("/").rsplit("/", 1)[-1] or "/",
                "type": "folder" if folder else "file",
                "size": int(size.text) if size is not None and (size.text or "").isdigit() else 0,
                "modified": _when((props.get(f"{{{D}}}getlastmodified").text or "") if props.get(f"{{{D}}}getlastmodified") is not None else ""),
                "id": int(props[f"{{{OC}}}fileid"].text) if props.get(f"{{{OC}}}fileid") is not None and (props[f"{{{OC}}}fileid"].text or "").isdigit() else None}
        if not folder and props.get(f"{{{D}}}getcontenttype") is not None:
            item["mime"] = props[f"{{{D}}}getcontenttype"].text or ""
        if shares is not None and len(shares):
            item["shared"] = True
        out.append(item)
    return out


def files_list(cl, a, ctx):
    path, depth = _cpath(a.get("path") or "/"), max(1, min(3, int(a.get("depth") or 1)))
    entries, queue, seen = [], [(path, 1)], 0
    while queue and len(entries) < LIST_MAX:
        folder, level = queue.pop(0)
        found = _propfind(cl, folder, "1")
        if level == 1 and found and found[0]["type"] == "file":
            return {"path": path, "file": found[0]}
        for item in found[1:]:
            entries.append(item)
            if item["type"] == "folder" and level < depth:
                queue.append((item["path"], level + 1))
        seen += 1
    entries.sort(key=lambda e: (e["path"].rsplit("/", 1)[0], e["type"] != "folder", e["name"].casefold()))
    out = {"path": path, "entries": entries[:LIST_MAX]}
    if len(entries) >= LIST_MAX:
        out["truncated"] = True
    return out


def _is_text(name: str, mime: str, raw: bytes) -> bool:
    if mime.startswith("text/") or mime in ("application/json", "application/xml", "application/javascript",
                                            "application/x-yaml", "image/svg+xml"):
        return True
    if Path(name.lower()).suffix in TEXT_EXT:
        return True
    if b"\0" in raw[:4096]:
        return False
    try:
        raw[:65536].decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _parts(text: str, part: int) -> dict:
    count = max(1, -(-len(text) // READ_PART))
    part = max(1, min(part, count))
    out = {"part": part, "parts": count, "text": text[(part - 1) * READ_PART: part * READ_PART]}
    if part < count:
        out["next"] = f"part {part + 1} of {count}"
    return out


def files_read(cl, a, ctx):
    path = _cpath(a.get("path"))
    info = _propfind(cl, path, "0")[0]
    if info["type"] == "folder":
        raise CloudError(f"{path} is a folder: use files_list.")
    if info["size"] > MAX_READ:
        raise CloudError(f"{path} is too big to read here ({info['size']} bytes): use files_transfer to download it.")
    status, raw, _ = cl.request("GET", cl.dav_url(path), timeout=120)
    if status != 200:
        raise CloudError(_refusal(status, None, path))
    if not _is_text(path, info.get("mime") or "", raw):
        return {"path": path, "binary": True, "mime": info.get("mime"), "size": info["size"],
                "note": "Not a text file: download it with files_transfer to work on it in the project folder."}
    return dict({"path": path, "modified": info["modified"]}, **_parts(raw.decode("utf-8", "replace"), int(a.get("part") or 1)))


def _mkdirs(cl: Cloud, path: str) -> None:
    parts = [p for p in _cpath(path).split("/") if p]
    current = ""
    for part in parts:
        current += "/" + part
        status, raw, _ = cl.request("MKCOL", cl.dav_url(current))
        if status not in (201, 405):           # 405: it exists
            raise CloudError(_refusal(status, None, current))


def _parent(path: str) -> str:
    return _cpath(path).rsplit("/", 1)[0] or "/"


def files_write(cl, a, ctx):
    path, mode, content = _cpath(a.get("path")), a.get("mode") or "create", str(a.get("content") or "")
    if path == "/":
        raise CloudError("Give a file path.")
    _mkdirs(cl, _parent(path))
    headers = {"Content-Type": "text/plain; charset=utf-8"}
    data = content.encode("utf-8")
    if mode == "append":
        status, raw, got = cl.request("GET", cl.dav_url(path), timeout=120)
        if status == 200:
            data = raw + data                      # its bytes as they are: another encoding is not spoilt
            if got.get("etag"):
                headers["If-Match"] = got["etag"].removeprefix("W/")  # changed meanwhile: not written over
        elif status == 404:
            headers["If-None-Match"] = "*"
        else:
            raise CloudError(_refusal(status, None, path))
    elif mode == "create":
        headers["If-None-Match"] = "*"
    status, _, _ = cl.request("PUT", cl.dav_url(path), data, headers, timeout=120)
    if status == 412:
        raise CloudError(f"{path} was changed meanwhile: nothing was written, try again." if mode == "append" else
                         f"{path} already exists: use mode replace or append.")
    if status not in (200, 201, 204):
        raise CloudError(_refusal(status, None, path))
    info = _propfind(cl, path, "0")[0]
    return {"written": path, "size": info["size"], "id": info["id"]}


def _local(ctx, raw_path: str, writing: bool) -> Path:
    """A path of this computer for files_transfer. For the agent (ctx): inside its project folder (or the home folder
    when it has none), never a secret or what starts by itself (ornis_consent.sensitive)."""
    base = Path((ctx or {}).get("folder") or (ctx or {}).get("cwd") or os.getcwd())
    path = Path(str(raw_path or "")).expanduser()
    path = (path if path.is_absolute() else base / path).resolve()
    if ctx is not None and ctx.get("agent"):
        root = Path(ctx.get("folder") or Path.home()).resolve()
        if path != root and root not in path.parents:
            raise CloudError(f"Ornis transfers files only inside {root}.")
        try:
            from ornis_consent import sensitive
            if sensitive(str(path)):
                raise CloudError("This local path is protected (secrets, startup files): not allowed.")
        except ImportError:
            pass
    return path


def files_transfer(cl, a, ctx):
    cloud_path = _cpath(a.get("cloud_path"))
    overwrite = bool(a.get("overwrite"))
    if a.get("direction") == "download":
        local = _local(ctx, a.get("local_path"), True)
        if local.is_dir():
            local = local / cloud_path.rsplit("/", 1)[-1]
        if local.exists() and not overwrite:
            raise CloudError(f"{local} exists: overwrite: true to replace it.")
        local.parent.mkdir(parents=True, exist_ok=True)
        tmp = local.with_name("." + local.name + ".part")
        try:
            with open(tmp, "wb") as out:
                status, _, _ = cl.request("GET", cl.dav_url(cloud_path), timeout=600, stream_to=out)
            if status != 200:
                raise CloudError(_refusal(status, None, cloud_path))
            os.replace(tmp, local)
        finally:
            if tmp.exists():
                tmp.unlink()
        return {"downloaded": cloud_path, "to": str(local), "size": local.stat().st_size}
    if a.get("direction") != "upload":
        raise CloudError("direction: download or upload.")
    local = _local(ctx, a.get("local_path"), False)
    if not local.is_file():
        raise CloudError(f"No file at {local}.")
    into = cloud_path == "/" or str(a.get("cloud_path") or "").rstrip().endswith("/")
    if not into:                                   # an existing folder: the file goes inside, under its own name
        status, _, _ = cl.request("PROPFIND", cl.dav_url(cloud_path), PROPFIND, {"Depth": "0"})
        into = status == 207 and _propfind(cl, cloud_path, "0")[0]["type"] == "folder"
    if into:
        cloud_path = _cpath(cloud_path + "/" + local.name)
    _mkdirs(cl, _parent(cloud_path))
    headers = {"Content-Length": str(local.stat().st_size), "Content-Type": "application/octet-stream"}
    if not overwrite:
        headers["If-None-Match"] = "*"
    with open(local, "rb") as src:
        status, _, _ = cl.request("PUT", cl.dav_url(cloud_path), src, headers, timeout=600)
    if status == 412:
        raise CloudError(f"{cloud_path} exists in the cloud: overwrite: true to replace it.")
    if status not in (200, 201, 204):
        raise CloudError(_refusal(status, None, cloud_path))
    return {"uploaded": str(local), "to": cloud_path, "size": local.stat().st_size}


def files_mkdir(cl, a, ctx):
    path = _cpath(a.get("path"))
    _mkdirs(cl, path)
    return {"folder": path}


def files_move(cl, a, ctx):
    source, dest = _cpath(a.get("source")), _cpath(a.get("destination"))
    if source == "/" or dest == "/":
        raise CloudError("Give the paths of a file or folder.")
    _mkdirs(cl, _parent(dest))
    status, _, _ = cl.request("COPY" if a.get("copy") else "MOVE", cl.dav_url(source), None,
                              {"Destination": cl.server + cl.dav_url(dest), "Overwrite": "T" if a.get("overwrite") else "F"},
                              timeout=300)
    if status == 412:
        raise CloudError(f"{dest} exists: overwrite: true to replace it.")
    if status not in (201, 204):
        raise CloudError(_refusal(status, None, source))
    return {"copied" if a.get("copy") else "moved": source, "to": dest}


def files_search(cl, a, ctx):
    query = str(a.get("query") or "").strip()
    if not query:
        raise CloudError("query is empty.")
    limit = max(1, min(50, int(a.get("limit") or 20)))
    data = cl.ocs("GET", f"search/providers/files/search?term={urllib.parse.quote(query)}&limit={limit}") or {}
    out = []
    for entry in (data.get("entries") or [])[:limit]:
        attrs = entry.get("attributes") or {}
        path = str(attrs.get("path") or "")
        out.append({"name": entry.get("title"), "path": path or entry.get("subline"),
                    "id": int(attrs["fileId"]) if str(attrs.get("fileId") or "").isdigit() else None,
                    "type": "folder" if attrs.get("type") == "folder" or entry.get("icon", "").endswith("folder") else "file"})
    return {"query": query, "results": out}


def files_share(cl, a, ctx):
    path = _cpath(a.get("path"))
    info = _propfind(cl, path, "0")[0]
    edit = a.get("permission") == "edit"
    body = {"path": path, "permissions": (15 if info["type"] == "folder" else 3) if edit else 1}
    if a.get("link"):
        body["shareType"] = 3
        if a.get("password"):
            body["password"] = str(a["password"])
    elif a.get("with"):
        body["shareType"], body["shareWith"] = 0, str(a["with"]).strip()
    else:
        raise CloudError("Say with whom (with: username) or link: true.")
    if a.get("expire"):
        body["expireDate"] = str(a["expire"])[:10]
    if a.get("note"):
        body["note"] = str(a["note"])[:1000]
    share = cl.ocs("POST", "apps/files_sharing/api/v1/shares", body, path) or {}
    out = {"shared": path, "id": share.get("id"), "permission": "edit" if edit else "read"}
    if share.get("url"):
        out["link"] = share["url"]
    if share.get("share_with"):
        out["with"] = share.get("share_with_displayname") or share["share_with"]
    return out


# ---- Notes ---------------------------------------------------------------------------------------------------------
def _note_url(cl, note_id) -> str:
    return f"{cl.server}/apps/notes/note/{int(note_id)}"


FAILED = re.compile(r"\s*(?:erreur|error|fehler)\s*:\s*\(?\\?(?:OCP?|OCA|Sabre|Doctrine|Icewind|Aws|GuzzleHttp)\\", re.I)


def _unread(note) -> bool:
    """The storage failed while the cloud read this note: the Notes app still answers 200, with the name of its error as the
    text ("Erreur : OCP\\Files\\GenericFileException", "error": true). That is never the text of the note."""
    return bool(note.get("error")) or bool(FAILED.match(str(note.get("content") or "")))


def _note(cl, note_id) -> dict:
    """One note with its text, or CloudError: a text that could not be read is never shown, nor written again."""
    note = cl.notes("GET", f"/notes/{int(note_id)}", what=f"note {note_id}")
    if not isinstance(note, dict) or not isinstance(note.get("content"), str) or _unread(note):
        raise CloudError(f"The cloud could not read the text of note {note_id} just now (its storage failed): nothing was "
                         "changed, and the note itself is safe. Do not write this note from memory; try again in a few minutes.")
    return note


def _stamp(value) -> str:
    try:
        return datetime.fromtimestamp(int(value)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


def notes_list(cl, a, ctx):
    query = str(a.get("query") or "").strip().casefold()
    category = str(a.get("category") or "").strip().casefold()
    limit = max(1, min(500, int(a.get("limit") or 100)))
    rows = cl.notes("GET", "/notes" if query else "/notes?exclude=content", what="notes") or []
    out = []
    for note in sorted(rows, key=lambda n: -int(n.get("modified") or 0)):
        if category and str(note.get("category") or "").casefold() != category:
            continue
        item = {"id": note.get("id"), "title": note.get("title"), "category": note.get("category") or "",
                "modified": _stamp(note.get("modified"))}
        if note.get("favorite"):
            item["favorite"] = True
        if query:
            text = "" if _unread(note) else str(note.get("content") or "")
            hay = f"{note.get('title')}\n{note.get('category')}\n{text}".casefold()
            if query not in hay:
                continue
            at = text.casefold().find(query)
            if at >= 0:
                item["excerpt"] = text[max(0, at - 80): at + 120].replace("\n", " ")
        out.append(item)
        if len(out) >= limit:
            break
    return {"notes": out}


def _linked_cards(cl, url) -> list:
    try:
        rows = cl.kanban("GET", "/api/linked?url=" + urllib.parse.quote(url, safe="")) or []
    except CloudError:
        return []
    return rows if isinstance(rows, list) else []


def notes_get(cl, a, ctx):
    note = _note(cl, a.get("id"))
    out = {"id": note.get("id"), "title": note.get("title"), "category": note.get("category") or "",
           "modified": _stamp(note.get("modified")), "url": _note_url(cl, note.get("id"))}
    out.update(_parts(str(note.get("content") or ""), int(a.get("part") or 1)))
    cards = _linked_cards(cl, out["url"])
    if cards:
        out["linked_cards"] = cards
    return out


def notes_save(cl, a, ctx):
    body = {k: a[k] for k in ("title", "content", "category", "favorite") if a.get(k) is not None}
    if a.get("id"):
        if a.get("append") is not None:
            base = str(body["content"]) if "content" in body else _note(cl, a["id"])["content"]
            body["content"] = base.rstrip("\n") + ("\n\n" if base.strip() else "") + str(a["append"])
        note = cl.notes("PUT", f"/notes/{int(a['id'])}", body, f"note {a['id']}") or {}
    else:
        if a.get("append") is not None:
            body["content"] = (body.get("content") or "") + str(a["append"])
        if not body.get("title") and not body.get("content"):
            raise CloudError("A new note needs a title or a content.")
        note = cl.notes("POST", "/notes", body, "notes") or {}
    return {"id": note.get("id"), "title": note.get("title"), "category": note.get("category") or "",
            "url": _note_url(cl, note.get("id")) if note.get("id") else ""}


# ---- Tasks (CalDAV, tasks_core) ------------------------------------------------------------------------------------
REPORT = ('<?xml version="1.0"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
          '<d:getetag/><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VTODO">'
          '{uid}</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')


def _tasks(cl: Cloud):
    """(dav client, lists) once per call; the lists of the Kanban (Deck in the calendar) are marked."""
    if cl._tasks is None:
        from tasks_core import dav
        client = dav.Client(cl.server + "/remote.php/dav/", cl.user, cl.password)
        try:
            home, _ = client.homes()
            lists = client.collections(home)
        except dav.DavError as err:
            raise CloudError(f"Tasks cannot be read ({err}).") from err
        for item in lists:
            item["id"] = item["href"].rstrip("/").rsplit("/", 1)[-1]
            item["kanban"] = "deck" in item["id"].lower()
        lists.sort(key=lambda x: (x["kanban"], x["readonly"], x["order"], x["name"].casefold()))
        cl._tasks = (client, lists)
        cl._tasks_home = home
    return cl._tasks


def _new_list(cl, name):
    """A new task list (a calendar for tasks only, as Tâches makes them)."""
    import unicodedata
    client, lists = _tasks(cl)
    slug = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("-")
    href = client.make_list(cl._tasks_home, slug or "taches", name, "#8A5A00")
    item = {"href": href if href.endswith("/") else href + "/", "name": name, "color": "#8A5A00", "order": 0,
            "readonly": False, "shared": False, "kanban": False}
    item["id"] = item["href"].rstrip("/").rsplit("/", 1)[-1]
    lists.append(item)
    return item


def tasks_lists(cl, a, ctx):
    _, lists = _tasks(cl)
    out = []
    for item in lists:
        row = {"id": item["id"], "name": item["name"]}
        if item["readonly"]:
            row["readonly"] = True
        if item["shared"]:
            row["shared_by"] = item.get("owner_name") or True
        if item["kanban"]:
            row["kanban_board"] = True
        out.append(row)
    return {"lists": out}


def _find_list(lists, key):
    key = str(key or "").strip()
    for item in lists:
        if key and (item["id"] == key or item["name"].casefold() == key.casefold()):
            return item
    raise CloudError(f"No task list « {key} »: tasks_lists gives them.")


def _report(client, href, uid=""):
    from xml.sax.saxutils import escape
    flt = (f'<c:prop-filter name="UID"><c:text-match collation="i;octet">{escape(uid)}</c:text-match></c:prop-filter>'
           if uid else "")
    status, doc = client._xml("REPORT", href, REPORT.format(uid=flt), "1")
    if doc is None:
        raise CloudError(f"Tasks cannot be read ({status}).")
    out = []
    for resp in doc.findall(f"{{{D}}}response"):
        data = resp.find(f".//{{{C}}}calendar-data")
        if data is not None and data.text:
            out.append((resp.findtext(f"{{{D}}}href") or "", (resp.findtext(f".//{{{D}}}getetag") or ""), data.text))
    return out


def _task_row(cl, item, href, row) -> dict:
    import links
    out = {"uid": row["uid"], "list": item["name"], "title": row["title"]}
    for key in ("due", "parent", "repeat"):
        if row.get(key):
            out[key] = row[key]
    if row.get("done"):
        out["done"] = True
    if row.get("priority"):
        out["priority"] = PRIORITY_NAME.get(int(row["priority"]), "medium")
    if row.get("tags"):
        out["tags"] = row["tags"]
    if row.get("flagged"):
        out["flagged"] = True
    if row.get("notes"):
        out["notes"] = row["notes"] if len(row["notes"]) <= 400 else row["notes"][:400] + "…"
    if row.get("links"):
        out["links"] = row["links"]
    out["url"] = links.task_url(cl.server, href, row["uid"])
    return out


def tasks_list(cl, a, ctx):
    from tasks_core import todo
    client, lists = _tasks(cl)
    chosen = [_find_list(lists, a["list"])] if a.get("list") else [x for x in lists if not x["kanban"]]
    status, query = a.get("status") or "open", str(a.get("query") or "").strip().casefold()
    limit = max(1, min(1000, int(a.get("limit") or 200)))
    rows = []
    for item in chosen:
        for href, _, ics in _report(client, item["href"]):
            try:
                row = todo.index(ics)
            except Exception:  # noqa: BLE001 - one unreadable object never hides the others
                continue
            if not row or row.get("cancelled"):
                continue
            if (status == "open" and row["done"]) or (status == "done" and not row["done"]):
                continue
            if query and query not in f"{row['title']}\n{row['notes']}\n{' '.join(row['tags'])}".casefold():
                continue
            rows.append((item, href, row))
    rows.sort(key=lambda r: (r[2]["done"], not r[2]["due_ts"], r[2]["due_ts"] or 0, r[2]["priority"] or 10,
                             r[2]["title"].casefold()))
    out = {"tasks": [_task_row(cl, item, href, row) for item, href, row in rows[:limit]]}
    if len(rows) > limit:
        out["more"] = len(rows) - limit
    return out


def _find_task(cl, uid):
    client, lists = _tasks(cl)
    for item in lists:
        if item["readonly"]:
            continue
        for href, etag, ics in _report(client, item["href"], uid):
            return item, href, etag, ics
    raise CloudError(f"No task with uid {uid} in a list the account can change.")


def tasks_save(cl, a, ctx):
    from tasks_core import todo
    client, lists = _tasks(cl)
    fields = {}
    for key, target in (("title", "title"), ("notes", "notes"), ("due", "due"), ("tags", "tags"), ("parent", "parent"),
                        ("flagged", "flagged"), ("repeat", "repeat")):
        if a.get(key) is not None:
            fields[target] = a[key]
    if a.get("due") == "":
        fields["start"] = ""                                  # no date any more
    if a.get("priority") is not None:
        raw = str(a["priority"]).strip().lower()
        fields["priority"] = int(raw) if raw.isdigit() else PRIORITY.get(raw, 0)
    if a.get("due"):
        fields["due"] = todo.clean(a["due"])
        if not fields["due"]:
            raise CloudError("due: YYYY-MM-DD or YYYY-MM-DDTHH:MM.")
    from tasks_core.dav import DavError
    try:
        if not a.get("uid"):
            if not str(a.get("title") or "").strip():
                raise CloudError("A new task needs a title.")
            if a.get("list"):
                try:
                    item = _find_list(lists, a["list"])
                except CloudError:
                    item = _new_list(cl, str(a["list"]).strip())       # a list named that does not exist yet
            else:
                item = next((x for x in lists if not x["readonly"] and not x["kanban"]), None)
                if item is None:                                   # a new account: the first list, as Tâches makes it
                    item = _new_list(cl, {"fr": "Tâches", "de": "Aufgaben"}.get(_lang(), "Tasks"))
            if item["readonly"]:
                raise CloudError(f"The list « {item['name']} » is read-only.")
            if a.get("add_links"):
                fields["links"] = [{"url": str(x.get("url")), "title": str(x.get("title") or "")} for x in a["add_links"]]
            if a.get("done"):
                fields["done"] = True
            uid, ics = todo.new(fields)
            href = item["href"] + uid + ".ics"
            client.put(href, ics, "text/calendar; charset=utf-8")
        else:
            item, href, etag, ics = _find_task(cl, a["uid"])
            if a.get("add_links"):
                current = todo.index(ics).get("links") or []
                known = {x["url"] for x in current}
                fields["links"] = current + [{"url": str(x.get("url")), "title": str(x.get("title") or "")}
                                             for x in a["add_links"] if str(x.get("url")) not in known]
            ics = todo.update(ics, fields) if fields else ics
            copy = None
            if a.get("done") is not None:
                ics, copy = todo.complete(ics, bool(a["done"]))
            client.put(href, ics, "text/calendar; charset=utf-8", etag or None)
            if copy:
                from tasks_core.todo import index as _index
                cuid = _index(copy)["uid"]
                client.put(item["href"] + cuid + ".ics", copy, "text/calendar; charset=utf-8")
    except DavError as err:
        raise CloudError(f"The task was not saved ({err}).") from err
    return {"saved": _task_row(cl, item, href, todo.index(ics))}


# ---- Calendar (CalDAV, plume_core.ical) ----------------------------------------------------------------------------
CAL_PROPS = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" '
             'xmlns:cs="http://calendarserver.org/ns/" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.com/ns">'
             '<d:prop><d:resourcetype/><d:displayname/><c:supported-calendar-component-set/><d:current-user-privilege-set/>'
             '<oc:owner-principal/><nc:owner-displayname/></d:prop></d:propfind>')
EVENT_QUERY = ('<?xml version="1.0"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
               '<d:getetag/><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter '
               'name="VEVENT">{inner}</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')


def _dav(cl: Cloud):
    """(dav client, calendar home, address book home), once per call."""
    if getattr(cl, "_dav", None) is None:
        from tasks_core import dav
        client = dav.Client(cl.server + "/remote.php/dav/", cl.user, cl.password)
        try:
            cal_home, book_home = client.homes()
        except dav.DavError as err:
            raise CloudError(f"The calendars cannot be read ({err}).") from err
        cl._dav = (client, cal_home, book_home)
    return cl._dav


def _collections(cl, home, kind):
    """Calendars holding events (kind « event ») or address books (« book ») under home, with their rights."""
    client = _dav(cl)[0]
    body = CAL_PROPS if kind == "event" else CAL_PROPS.replace("<c:supported-calendar-component-set/>", "")
    status, doc = client._xml("PROPFIND", home, body, "1")
    if doc is None:
        raise CloudError(f"The {'calendars' if kind == 'event' else 'address books'} cannot be read ({status}).")
    out = []
    for resp in doc.findall(f"{{{D}}}response"):
        href = (resp.findtext(f"{{{D}}}href") or "").strip()
        props = {}
        for stat in resp.findall(f"{{{D}}}propstat"):
            if "200" in (stat.findtext(f"{{{D}}}status") or ""):
                for prop in stat.find(f"{{{D}}}prop") or []:
                    props[prop.tag] = prop
        rtype = props.get(f"{{{D}}}resourcetype")
        types = {child.tag for child in rtype} if rtype is not None else set()
        slug = href.rstrip("/").rsplit("/", 1)[-1]
        if kind == "event":
            if f"{{{C}}}calendar" not in types:
                continue
            comps = props.get(f"{{{C}}}supported-calendar-component-set")
            if comps is not None and "VEVENT" not in {comp.get("name") for comp in comps}:
                continue
        else:
            if "{urn:ietf:params:xml:ns:carddav}addressbook" not in types or slug.startswith(("z-server-generated", "z-app-generated")):
                continue        # the instance's directory and the « recently contacted » book are not the user's contacts
        privileges = props.get(f"{{{D}}}current-user-privilege-set")
        granted = {p.tag for p in privileges.iter()} if privileges is not None else {f"{{{D}}}write"}
        owner = props.get(f"{{{OC}}}owner-principal")
        owner_text = (owner.text or "").strip() if owner is not None else ""
        name = props.get(f"{{{D}}}displayname")
        out.append({"href": href if href.endswith("/") else href + "/", "id": slug,
                    "name": (name.text or "").strip() if name is not None and name.text else slug,
                    "readonly": not granted & {f"{{{D}}}write", f"{{{D}}}all", f"{{{D}}}write-content"},
                    "shared_by": (props[f"{{{NC}}}owner-displayname"].text or "") if owner_text and
                    owner_text.rstrip("/").rsplit("/", 1)[-1] != cl.user and props.get(f"{{{NC}}}owner-displayname") is not None else "",
                    "kanban": "deck" in slug.lower()})
    out.sort(key=lambda x: (x["kanban"], x["readonly"], x["name"].casefold()))
    return out


def _calendars(cl):
    if getattr(cl, "_cals", None) is None:
        cl._cals = _collections(cl, _dav(cl)[1], "event")
    return cl._cals


def _new_calendar(cl):
    """The « personal » calendar, as the cloud makes it at the first sign-in (an account never opened in a browser
    has none)."""
    from tasks_core.dav import DavError, XMLNS
    from xml.sax.saxutils import escape
    client, home, _ = _dav(cl)
    name = {"fr": "Personnel", "de": "Persönlich"}.get(_lang(), "Personal")
    href = client.path(home).rstrip("/") + "/personal/"
    body = (f'<c:mkcalendar {XMLNS}><d:set><d:prop><d:displayname>{escape(name)}</d:displayname>'
            '<a:calendar-color>#002FA7</a:calendar-color><c:supported-calendar-component-set><c:comp name="VEVENT"/>'
            '<c:comp name="VTODO"/></c:supported-calendar-component-set></d:prop></d:set></c:mkcalendar>')
    status, _, _ = client.request("MKCALENDAR", href, body, {"Content-Type": "application/xml; charset=utf-8"})
    if status not in (201, 405):
        raise CloudError(f"The account has no calendar it can write to, and none could be made ({DavError(status, 'MKCALENDAR')}).")
    cl._cals = None
    return next(c for c in _calendars(cl) if c["href"].rstrip("/").endswith("/personal"))


def calendar_list(cl, a, ctx):
    out = []
    for item in _calendars(cl):
        row = {"id": item["id"], "name": item["name"]}
        for key in ("readonly", "kanban"):
            if item[key]:
                row[key] = True
        if item["shared_by"]:
            row["shared_by"] = item["shared_by"]
        out.append(row)
    return {"calendars": out}


def _ical():
    for tree in (HERE, str(Path(HERE).parent / "orneos-plume")):    # ical imports meeting, beside this file
        if tree not in sys.path:
            sys.path.append(tree)
    from plume_core import ical
    return ical


def _local_moment(value, default=None, end_of_day=False):
    value = str(value or "").strip()
    if not value:
        return default
    try:
        moment = datetime.fromisoformat(value if ("T" in value or " " in value) else value[:10] + ("T23:59:59" if end_of_day else "T00:00"))
    except ValueError as err:
        raise CloudError("Dates: YYYY-MM-DD or YYYY-MM-DDTHH:MM.") from err
    return moment if moment.tzinfo else moment.replace(tzinfo=_ical().local_zone())


def _cal_query(cl, href, inner):
    client = _dav(cl)[0]
    status, doc = client._xml("REPORT", href, EVENT_QUERY.format(inner=inner), "1")
    if doc is None:
        raise CloudError(f"Events cannot be read ({status}).")
    out = []
    for resp in doc.findall(f"{{{D}}}response"):
        data = resp.find(f".//{{{C}}}calendar-data")
        if data is not None and data.text:
            out.append((resp.findtext(f"{{{D}}}href") or "", resp.findtext(f".//{{{D}}}getetag") or "", data.text))
    return out


def _uid_filter(uid):
    from xml.sax.saxutils import escape
    return f'<c:prop-filter name="UID"><c:text-match collation="i;octet">{escape(uid)}</c:text-match></c:prop-filter>'


def _find_event(cl, uid, writable=True):
    for item in _calendars(cl):
        if writable and item["readonly"]:
            continue
        for href, etag, ics in _cal_query(cl, item["href"], _uid_filter(uid)):
            return item, href, etag, ics
    raise CloudError(f"No event with uid {uid}" + (" in a calendar the account can change." if writable else "."))


def _short_time(value, all_day=False):
    if all_day:
        return str(value or "")[:10]
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return moment.strftime("%Y-%m-%d") if len(str(value)) == 10 else moment.strftime("%Y-%m-%d %H:%M")


def calendar_events(cl, a, ctx):
    ical = _ical()
    if a.get("uid"):
        item, href, _, ics = _find_event(cl, str(a["uid"]), writable=False)
        info = ical.details(ics)
        out = {"uid": info.get("uid"), "calendar": item["name"], "title": info.get("title"),
               "start": _short_time(info.get("start"), info.get("allDay")), "end": _short_time(info.get("end"), info.get("allDay")),
               "all_day": info.get("allDay")}
        for key in ("location", "description", "organizer", "meet"):
            if info.get(key):
                out[key] = info[key]
        if info.get("attendees"):
            out["attendees"] = [{"email": p["email"], "name": p["name"], "status": p["status"].lower()} for p in info["attendees"]]
        if info.get("alarms"):
            out["alarms"] = [int(m) for m in info["alarms"]]
        if info.get("recurring"):
            out["repeat"] = info.get("freq")
        return out
    start = _local_moment(a.get("start"), datetime.now(ical.local_zone()).replace(hour=0, minute=0, second=0, microsecond=0))
    end = _local_moment(a.get("end"), None, end_of_day=True) or start + timedelta(days=14)
    if end <= start:
        raise CloudError("end must come after start.")
    if (end - start).days > 400:
        raise CloudError("At most about a year at a time.")
    rng = (f'<c:time-range start="{start.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}" '
           f'end="{end.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"/>')
    chosen = [_find_named(_calendars(cl), a["calendar"], "calendar")] if a.get("calendar") else \
        [c for c in _calendars(cl) if not c["kanban"]]
    query = str(a.get("query") or "").strip().casefold()
    limit = max(1, min(500, int(a.get("limit") or 200)))
    rows = []
    for item in chosen:
        for href, _, ics in _cal_query(cl, item["href"], rng):
            try:
                found = ical.occurrences(ics, start, end)
            except Exception:  # noqa: BLE001 - one unreadable event never hides the others
                continue
            desc = ""
            if query:
                try:
                    desc = str(ical.details(ics).get("description") or "")
                except Exception:  # noqa: BLE001
                    desc = ""
            uid = (ical.details(ics) or {}).get("uid") if found else ""
            for occ in found:
                if query and query not in f"{occ['title']}\n{occ['location']}\n{desc}".casefold():
                    continue
                row = {"uid": uid, "calendar": item["name"], "title": occ["title"],
                       "start": occ["start"][:10] if occ["allDay"] else datetime.fromisoformat(occ["start"]).strftime("%Y-%m-%d %H:%M"),
                       "end": occ["end"][:10] if occ["allDay"] else datetime.fromisoformat(occ["end"]).strftime("%Y-%m-%d %H:%M"),
                       "_ts": occ["startTs"]}
                if occ["allDay"]:
                    row["all_day"] = True
                if occ["location"]:
                    row["location"] = occ["location"]
                if occ["recurring"]:
                    row["recurring"] = True
                if occ["meet"]:
                    row["meet"] = occ["meet"]
                rows.append(row)
    rows.sort(key=lambda r: r["_ts"])
    for row in rows:
        row.pop("_ts")
    out = {"from": start.strftime("%Y-%m-%d %H:%M"), "to": end.strftime("%Y-%m-%d %H:%M"), "events": rows[:limit]}
    if len(rows) > limit:
        out["more"] = len(rows) - limit
    return out


def _find_named(items, key, what):
    key = str(key or "").strip()
    for item in items:
        if item["id"] == key or item["name"].casefold() == key.casefold():
            return item
    raise CloudError(f"No {what} « {key} ».")


def _me_info(cl):
    try:
        data = cl.ocs("GET", "cloud/user") or {}
    except CloudError:
        data = {}
    return {"email": data.get("email") or "", "name": data.get("displayname") or data.get("display-name") or ""}


def _event_fields(a, ical, current=None):
    fields = {}
    for key in ("title", "location", "description"):
        if a.get(key) is not None:
            fields[key] = str(a[key])
    if a.get("start") is not None or a.get("end") is not None or a.get("all_day") is not None:
        all_day = bool(a.get("all_day")) if a.get("all_day") is not None else bool((current or {}).get("allDay"))
        start = str(a.get("start") or (current or {}).get("start") or "")
        if not start:
            raise CloudError("An event needs a start.")
        end = str(a.get("end") or "")
        if not end and current and a.get("start") is None:
            end = current.get("end") or ""
        if not end and not all_day:
            moment = _local_moment(start)
            end = (moment + timedelta(hours=1)).isoformat()
        fields.update(allDay=all_day, start=start[:10] if all_day else start, end=(end[:10] if all_day else end) or "")
        try:
            ical._parse_local(fields["start"], all_day)
            if fields["end"]:
                ical._parse_local(fields["end"], all_day)
        except ValueError as err:
            raise CloudError("start / end: YYYY-MM-DDTHH:MM, or YYYY-MM-DD with all_day.") from err
        if not fields["end"]:
            fields.pop("end")
    if a.get("alarms") is not None:
        fields["alarms"] = [int(m) for m in a["alarms"]]
    if a.get("repeat") is not None:
        rep = a["repeat"]
        if isinstance(rep, str):
            rep = {"freq": rep.upper()} if rep.strip() else {"freq": ""}
        fields["repeat"] = rep
    if a.get("attendees") is not None:
        fields["attendees"] = [str(x).strip() for x in a["attendees"] if "@" in str(x)]
    return fields


def calendar_save(cl, a, ctx):
    ical = _ical()
    client = _dav(cl)[0]
    from tasks_core.dav import DavError
    me = _me_info(cl) if a.get("attendees") else {}
    try:
        if a.get("uid"):
            item, href, etag, ics = _find_event(cl, str(a["uid"]))
            current = ical.details(ics)
            fields = _event_fields(a, ical, current)
            ics = ical.update_event(ics, fields, me=me)
            client.put(href, ics, "text/calendar; charset=utf-8", etag or None)
        else:
            if not str(a.get("title") or "").strip() or not a.get("start"):
                raise CloudError("A new event needs a title and a start.")
            if a.get("calendar"):
                item = _find_named(_calendars(cl), a["calendar"], "calendar")
            else:
                item = next((c for c in _calendars(cl) if not c["readonly"] and not c["kanban"]), None) or _new_calendar(cl)
            if item["readonly"]:
                raise CloudError(f"The calendar « {item['name']} » is read-only.")
            fields = _event_fields(a, ical)
            uid, ics = ical.new_event(fields, me)
            href = item["href"] + uid + ".ics"
            client.put(href, ics, "text/calendar; charset=utf-8")
    except DavError as err:
        raise CloudError(f"The event was not saved ({err}).") from err
    except (KeyError, ValueError) as err:
        raise CloudError(f"The event was not saved ({err}).") from err
    info = ical.details(ics)
    out = {"uid": info.get("uid"), "calendar": item["name"], "title": info.get("title"),
           "start": _short_time(info.get("start"), info.get("allDay")), "end": _short_time(info.get("end"), info.get("allDay"))}
    if info.get("allDay"):
        out["all_day"] = True
    if info.get("recurring"):
        out["repeat"] = info.get("freq")
    if info.get("attendees"):
        out["invited"] = [p["email"] for p in info["attendees"]]
    return {"saved": out}


# ---- Contacts (CardDAV, plume_core.vcard) --------------------------------------------------------------------------
BOOK_QUERY = ('<?xml version="1.0"?><card:addressbook-query xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav">'
              '<d:prop><d:getetag/><card:address-data/></d:prop>{filter}</card:addressbook-query>')


def _vcard():
    tree = str(Path(HERE).parent / "orneos-plume")
    if tree not in sys.path:
        sys.path.append(tree)
    from plume_core import vcard
    return vcard


def _books(cl):
    if getattr(cl, "_books", None) is None:
        home = _dav(cl)[2]
        if not home:
            raise CloudError("The account has no address book.")
        cl._books = _collections(cl, home, "book")
    return cl._books


def _new_book(cl):
    """The « contacts » address book, as the cloud makes it at the first sign-in."""
    client, _, home = _dav(cl)
    name = {"fr": "Contacts", "de": "Kontakte"}.get(_lang(), "Contacts")
    href = client.path(home).rstrip("/") + "/contacts/"
    body = ('<?xml version="1.0"?><d:mkcol xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav"><d:set><d:prop>'
            f'<d:resourcetype><d:collection/><card:addressbook/></d:resourcetype><d:displayname>{name}</d:displayname>'
            '</d:prop></d:set></d:mkcol>')
    status, _, _ = client.request("MKCOL", href, body, {"Content-Type": "application/xml; charset=utf-8"})
    if status not in (201, 405):
        raise CloudError(f"The account has no address book it can write to, and none could be made ({status}).")
    cl._books = None
    return next(b for b in _books(cl) if b["href"].rstrip("/").endswith("/contacts"))


def _book_query(cl, href, flt):
    client = _dav(cl)[0]
    status, doc = client._xml("REPORT", href, BOOK_QUERY.format(filter=flt), "1")
    if doc is None:
        raise CloudError(f"Contacts cannot be read ({status}).")
    out = []
    for resp in doc.findall(f"{{{D}}}response"):
        data = resp.find(".//{urn:ietf:params:xml:ns:carddav}address-data")
        if data is not None and data.text:
            out.append((resp.findtext(f"{{{D}}}href") or "", resp.findtext(f".//{{{D}}}getetag") or "", data.text))
    return out


def _contact_row(card, book):
    out = {"uid": card["uid"], "name": card["fn"], "book": book["name"]}
    if card["emails"]:
        out["emails"] = [e["value"] for e in card["emails"]]
    if card["phones"]:
        out["phones"] = [p["value"] for p in card["phones"]]
    if card["org"]:
        out["org"] = card["org"]
    if card["title"]:
        out["title"] = card["title"]
    if card["addresses"]:
        out["addresses"] = [", ".join(x for x in (ad.get("street"), " ".join(y for y in (ad.get("code"), ad.get("city")) if y),
                                                  ad.get("country")) if x) for ad in card["addresses"]]
    if card["bday"]:
        out["birthday"] = card["bday"]
    if card["note"]:
        out["note"] = card["note"] if len(card["note"]) <= 300 else card["note"][:300] + "…"
    if card["categories"]:
        out["categories"] = card["categories"]
    if card["url"]:
        out["url"] = card["url"]
    return out


def contacts_search(cl, a, ctx):
    from xml.sax.saxutils import escape
    vcard = _vcard()
    query = str(a.get("query") or "").strip()
    limit = max(1, min(200, int(a.get("limit") or 20)))
    flt = ""
    if query:
        props = "".join(f'<card:prop-filter name="{p}"><card:text-match collation="i;unicode-casemap" '
                        f'match-type="contains">{escape(query)}</card:text-match></card:prop-filter>'
                        for p in ("FN", "EMAIL", "TEL", "ORG", "NICKNAME", "N"))
        flt = f'<card:filter test="anyof">{props}</card:filter>'
    rows = []
    for book in _books(cl):
        for _, _, text in _book_query(cl, book["href"], flt):
            try:
                card = vcard.parse(text)
            except Exception:  # noqa: BLE001
                continue
            rows.append(_contact_row(card, book))
    rows.sort(key=lambda r: str(r.get("name") or "").casefold())
    out = {"contacts": rows[:limit]}
    if len(rows) > limit:
        out["more"] = len(rows) - limit
    return out


def _find_contact(cl, uid):
    from xml.sax.saxutils import escape
    flt = (f'<card:filter><card:prop-filter name="UID"><card:text-match collation="i;octet" match-type="equals">'
           f'{escape(uid)}</card:text-match></card:prop-filter></card:filter>')
    for book in _books(cl):
        if book["readonly"]:
            continue
        for href, etag, text in _book_query(cl, book["href"], flt):
            return book, href, etag, text
    raise CloudError(f"No contact with uid {uid} in an address book the account can change.")


def contacts_save(cl, a, ctx):
    vcard = _vcard()
    client = _dav(cl)[0]
    fields = {}
    if a.get("name") is not None:
        fields["fn"] = str(a["name"]).strip()
    for key in ("given", "family", "org", "title", "note", "url"):
        if a.get(key) is not None:
            fields[key] = str(a[key]).strip()
    if a.get("birthday") is not None:
        fields["bday"] = str(a["birthday"]).strip()[:10]
    if a.get("categories") is not None:
        fields["categories"] = [str(c).strip() for c in a["categories"] if str(c).strip()]
    if a.get("emails") is not None:
        fields["emails"] = [{"value": str(e).strip(), "type": "work" if i == 0 else "home", "label": "", "pref": i == 0}
                            for i, e in enumerate(a["emails"]) if "@" in str(e)]
    if a.get("phones") is not None:
        fields["phones"] = [{"value": str(p).strip(), "type": "cell", "label": "", "pref": i == 0}
                            for i, p in enumerate(a["phones"]) if str(p).strip()]
    if a.get("addresses") is not None:
        fields["addresses"] = []
        for ad in a["addresses"]:
            if isinstance(ad, dict):
                fields["addresses"].append({"street": str(ad.get("street") or ""), "city": str(ad.get("city") or ""),
                                            "code": str(ad.get("code") or ""), "country": str(ad.get("country") or ""),
                                            "region": str(ad.get("region") or ""), "type": str(ad.get("type") or "home"),
                                            "label": "", "pref": False})
            elif str(ad).strip():
                fields["addresses"].append({"street": str(ad).strip(), "city": "", "code": "", "country": "", "region": "",
                                            "type": "home", "label": "", "pref": False})
    from tasks_core.dav import DavError
    try:
        if a.get("uid"):
            book, href, etag, original = _find_contact(cl, str(a["uid"]))
            fields["uid"] = str(a["uid"])
            text = vcard.build(fields, original)[1]
            client.put(href, text, "text/vcard; charset=utf-8", etag or None)
        else:
            if not (fields.get("fn") or fields.get("given") or fields.get("family") or fields.get("org") or fields.get("emails")):
                raise CloudError("A new contact needs a name, a company or an e-mail.")
            if not fields.get("fn"):
                fields["fn"] = " ".join(x for x in (fields.get("given"), fields.get("family")) if x) or fields.get("org") or \
                    (fields.get("emails") or [{}])[0].get("value", "")
            if a.get("book"):
                book = _find_named(_books(cl), a["book"], "address book")
            else:
                book = next((b for b in _books(cl) if not b["readonly"]), None) or _new_book(cl)
            import uuid as _uuid
            fields["uid"] = str(_uuid.uuid4())
            text = vcard.build(fields)[1]
            href = book["href"] + fields["uid"] + ".vcf"
            client.put(href, text, "text/vcard; charset=utf-8")
    except DavError as err:
        raise CloudError(f"The contact was not saved ({err}).") from err
    return {"saved": _contact_row(vcard.parse(text), book)}


# ---- Tables (the Tables app) ---------------------------------------------------------------------------------------
COLUMN_TYPES = {"text": ("text", "line"), "long_text": ("text", "rich"), "link": ("text", "link"),
                "number": ("number", ""), "stars": ("number", "stars"), "progress": ("number", "progress"),
                "date": ("datetime", "date"), "datetime": ("datetime", ""), "time": ("datetime", "time"),
                "select": ("selection", ""), "multi_select": ("selection", "multi"), "check": ("selection", "check")}


def _tables_api(cl, method, path, body=None, what="table"):
    return cl.call(method, "/index.php/apps/tables/api/1" + path, body, what)


def tables_list(cl, a, ctx):
    rows = cl.ocs("GET", "apps/tables/api/2/tables", what="tables") or []
    out = []
    for t in rows:
        row = {"id": t.get("id"), "title": t.get("title"), "emoji": t.get("emoji") or ""}
        if t.get("ownership") and t["ownership"] != cl.user:
            row["owner"] = t.get("ownerDisplayName") or t["ownership"]
        if t.get("archived"):
            row["archived"] = True
        out.append(row)
    return {"tables": out}


def _columns(cl, table_id):
    cols = _tables_api(cl, "GET", f"/tables/{int(table_id)}/columns", what=f"table {table_id}") or []
    return sorted(cols, key=lambda c: (c.get("orderWeight") or 0, c.get("id") or 0))


def _col_kind(col):
    sub = col.get("subtype") or ""
    for name, (typ, st) in COLUMN_TYPES.items():
        if typ == col.get("type") and st == sub:
            return name
    return f"{col.get('type')}{'/' + sub if sub else ''}"


def _options(col):
    raw = col.get("selectionOptions")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    return {int(o["id"]): str(o.get("label") or "") for o in raw or [] if isinstance(o, dict) and "id" in o}


def _show_value(col, value):
    kind = _col_kind(col)
    if kind == "select":
        return _options(col).get(int(value), value) if str(value).lstrip("-").isdigit() else value
    if kind == "multi_select":
        values = value if isinstance(value, list) else json.loads(value) if isinstance(value, str) and value.startswith("[") else []
        return [_options(col).get(int(v), v) for v in values]
    if kind == "check":
        return str(value).lower() == "true"
    return value


def tables_rows(cl, a, ctx):
    table_id = int(a["table_id"])
    cols = _columns(cl, table_id)
    limit = max(1, min(500, int(a.get("limit") or 100)))
    offset = max(0, int(a.get("offset") or 0))
    query = str(a.get("query") or "").strip().casefold()
    by_id = {c["id"]: c for c in cols}
    rows = _tables_api(cl, "GET", f"/tables/{table_id}/rows" + ("" if query else f"?limit={limit}&offset={offset}"),
                       what=f"table {table_id}") or []
    out_rows = []
    for row in rows:
        values = {}
        for cell in row.get("data") or []:
            col = by_id.get(cell.get("columnId"))
            if col is not None:
                values[col.get("title")] = _show_value(col, cell.get("value"))
        if query and query not in json.dumps(values, ensure_ascii=False).casefold():
            continue
        out_rows.append({"id": row.get("id"), "values": values})
    if query:
        out_rows = out_rows[offset:offset + limit]
    return {"table_id": table_id,
            "columns": [dict({"id": c["id"], "title": c.get("title"), "type": _col_kind(c)},
                             **({"options": list(_options(c).values())} if c.get("type") == "selection" and _col_kind(c) != "check" else {}))
                        for c in cols],
            "rows": out_rows}


def _add_column(cl, table_id, spec):
    kind = str(spec.get("type") or "text").lower()
    if kind not in COLUMN_TYPES:
        raise CloudError(f"Column type « {kind} »: one of {', '.join(COLUMN_TYPES)}.")
    typ, sub = COLUMN_TYPES[kind]
    body = {"title": str(spec.get("title") or "").strip(), "type": typ, "subtype": sub, "mandatory": False}
    if not body["title"]:
        raise CloudError("A column needs a title.")
    if typ == "selection" and kind != "check":
        body["selectionOptions"] = json.dumps([{"id": i + 1, "label": str(o)} for i, o in enumerate(spec.get("options") or [])])
    if kind == "check":
        body["selectionDefault"] = "false"
    if kind == "stars":
        body["numberMin"], body["numberMax"] = 0, 5
    if kind == "progress":
        body["numberMin"], body["numberMax"] = 0, 100
    return _tables_api(cl, "POST", f"/tables/{int(table_id)}/columns", body, "column") or {}


def tables_save(cl, a, ctx):
    if a.get("table_id"):
        table_id = int(a["table_id"])
        if a.get("title") or a.get("emoji"):
            current = cl.ocs("GET", f"apps/tables/api/2/tables/{table_id}", what=f"table {table_id}")
            if not isinstance(current, dict) or not current.get("title"):
                raise CloudError(f"The cloud could not read table {table_id} just now: nothing was changed. Try again.")
            cl.ocs("PUT", f"apps/tables/api/2/tables/{table_id}", {"title": a.get("title") or current.get("title"),
                                                                    "emoji": a.get("emoji") or current.get("emoji") or ""}, "table")
    else:
        if not str(a.get("title") or "").strip():
            raise CloudError("A new table needs a title.")
        table = cl.ocs("POST", "apps/tables/api/2/tables", {"title": str(a["title"]).strip(), "emoji": a.get("emoji") or "📋",
                                                             "template": "custom"}, "table") or {}
        table_id = table["id"]
    have = {str(c.get("title") or "").casefold() for c in _columns(cl, table_id)}
    for spec in a.get("columns") or []:
        if str(spec.get("title") or "").strip().casefold() not in have:
            _add_column(cl, table_id, spec)
    out = tables_rows(cl, {"table_id": table_id, "limit": 1}, ctx)
    return {"saved": {"table_id": table_id, "columns": out["columns"]}}


def _cell(col, value):
    kind = _col_kind(col)
    if kind in ("select", "multi_select"):
        labels = {v.casefold(): k for k, v in _options(col).items()}

        def one(v):
            if str(v).lstrip("-").isdigit() and int(v) in _options(col):
                return int(v)
            if str(v).casefold() in labels:
                return labels[str(v).casefold()]
            raise CloudError(f"« {v} » is not a choice of « {col.get('title')} » ({', '.join(_options(col).values())}).")
        return [one(v) for v in (value if isinstance(value, list) else [value])] if kind == "multi_select" else one(value)
    if kind == "check":
        return "true" if value in (True, "true", "1", 1, "yes", "oui") else "false"
    if col.get("type") == "number":
        try:
            return float(value) if "." in str(value) else int(value)
        except (TypeError, ValueError) as err:
            raise CloudError(f"« {col.get('title')} » takes a number.") from err
    return "" if value is None else str(value)


def tables_row_save(cl, a, ctx):
    table_id = int(a["table_id"])
    cols = _columns(cl, table_id)
    values = a.get("values") if isinstance(a.get("values"), dict) else {}
    data = {}
    for key, value in values.items():
        col = next((c for c in cols if str(c["id"]) == str(key) or str(c.get("title") or "").casefold() == str(key).casefold()), None)
        if col is None:
            raise CloudError(f"No column « {key} » in table {table_id}: {', '.join(c.get('title') for c in cols)}.")
        data[str(col["id"])] = _cell(col, value)
    if not data:
        raise CloudError("values is empty.")
    if a.get("row_id"):
        row = _tables_api(cl, "PUT", f"/rows/{int(a['row_id'])}", {"data": data}, f"row {a['row_id']}") or {}
    else:
        row = _tables_api(cl, "POST", f"/tables/{table_id}/rows", {"data": data}, "row") or {}
    by_id = {c["id"]: c for c in cols}
    return {"saved": {"id": row.get("id"), "values": {by_id[c["columnId"]].get("title"): _show_value(by_id[c["columnId"]], c.get("value"))
                                                      for c in row.get("data") or [] if c.get("columnId") in by_id}}}


# ---- Kanban (Deck) -------------------------------------------------------------------------------------------------
def _deck_date(value) -> str | None:
    """« YYYY-MM-DD » (18:00 that day) or « YYYY-MM-DDTHH:MM » (local) → Deck's ISO date in UTC; « » → None."""
    value = str(value or "").strip()
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value if "T" in value or " " in value else value[:10] + "T18:00")
    except ValueError as err:
        raise CloudError("Dates: YYYY-MM-DD or YYYY-MM-DDTHH:MM.") from err
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _show_date(value) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(value)


CHECK = re.compile(r"^(\s*[-*+]\s\[)( |x|X)(\]\s?)(.*)$")


def _checklist(description: str) -> list[dict]:
    items = []
    for line in str(description or "").split("\n"):
        m = CHECK.match(line)
        if m:
            items.append({"n": len(items) + 1, "text": m.group(4).strip(), "done": m.group(2) != " "})
    return items


def _set_checks(description: str, which: list, done: bool) -> str:
    lines, n = str(description or "").split("\n"), 0
    wanted = {str(w).strip().casefold() for w in which}
    for i, line in enumerate(lines):
        m = CHECK.match(line)
        if not m:
            continue
        n += 1
        if str(n) in wanted or m.group(4).strip().casefold() in wanted:
            lines[i] = m.group(1) + ("x" if done else " ") + m.group(3) + m.group(4)
    return "\n".join(lines)


def _people(card) -> list[str]:
    out = []
    for item in card.get("assignedUsers") or []:
        part = item.get("participant") if isinstance(item, dict) else None
        uid = (part or {}).get("uid") or (part or {}).get("primaryKey")
        if uid:
            out.append(str(uid))
    return out


def _deps(card) -> list[int]:
    out = []
    for item in card.get("dependentCards") or []:
        value = item.get("id") if isinstance(item, dict) else item
        try:
            out.append(int(value))
        except (TypeError, ValueError):
            pass
    return out


def _card_short(card, kinds=None) -> dict:
    out = {"id": card.get("id"), "title": card.get("title")}
    if card.get("labels"):
        out["labels"] = [lab.get("title") for lab in card["labels"]]
    people = _people(card)
    if people:
        out["assigned"] = people
    if card.get("startdate"):
        out["start"] = _show_date(card["startdate"])
    if card.get("duedate"):
        out["due"] = _show_date(card["duedate"])
    if card.get("done"):
        out["done"] = True
    if card.get("archived"):
        out["archived"] = True
    checks = _checklist(card.get("description"))
    if checks:
        out["checklist"] = f"{sum(1 for c in checks if c['done'])}/{len(checks)}"
    deps = _deps(card)
    if deps:
        out["depends_on"] = deps
    if kinds:
        out["linked"] = kinds
    if card.get("commentsCount"):
        out["comments"] = card["commentsCount"]
    if card.get("attachmentCount"):
        out["attachments"] = card["attachmentCount"]
    desc = re.sub(r"\s+", " ", CHECK.sub("", str(card.get("description") or ""))).strip()
    if desc:
        out["description"] = desc if len(desc) <= 140 else desc[:140] + "…"
    return out


def _all_boards(cl):
    if cl._boards is None:
        cl._boards = [b for b in (cl.deck("GET", "/boards", what="boards") or []) if not b.get("deletedAt")]
    return cl._boards


def _perm(board, key):
    return bool((board.get("permissions") or {}).get(key))


def deck_boards(cl, a, ctx):
    archived = bool(a.get("archived"))
    out = []
    for board in _all_boards(cl):
        if bool(board.get("archived")) != archived:
            continue
        row = {"id": board["id"], "title": board.get("title"), "color": board.get("color")}
        owner = (board.get("owner") or {}).get("uid")
        if owner and owner != cl.user:
            row["owner"] = owner
        if board.get("acl"):
            row["shared"] = True
        row["can_edit"] = _perm(board, "PERMISSION_EDIT")
        if _perm(board, "PERMISSION_MANAGE"):
            row["can_manage"] = True
        out.append(row)
    return {"boards": out}


def _stacks(cl, board_id, archived=False):
    stacks = cl.deck("GET", f"/stacks/{int(board_id)}", what=f"board {board_id}") or []
    stacks = [s for s in stacks if not s.get("deletedAt")]
    stacks.sort(key=lambda s: (s.get("order") or 0, s.get("id") or 0))
    if archived:
        try:
            for extra in cl.deck("GET", f"/stacks/{int(board_id)}/archived") or []:
                for stack in stacks:
                    if stack["id"] == extra.get("id"):
                        stack["cards"] = (stack.get("cards") or []) + (extra.get("cards") or [])
        except CloudError:
            pass
    for stack in stacks:
        stack["cards"] = sorted([c for c in (stack.get("cards") or []) if not c.get("deletedAt")
                                 and (archived or not c.get("archived"))],
                                key=lambda c: (c.get("order") or 0, c.get("id") or 0))
    return stacks


def _board_url(cl, board_id, card_id=None):
    return f"{cl.server}/apps/kanban/board/{int(board_id)}" + (f"/card/{int(card_id)}" if card_id else "")


def deck_board(cl, a, ctx):
    board_id = int(a.get("board_id"))
    board = cl.deck("GET", f"/boards/{board_id}", what=f"board {board_id}") or {}
    stacks = _stacks(cl, board_id, bool(a.get("archived")))
    try:
        kinds = cl.kanban("GET", f"/api/boards/{board_id}/links") or {}
    except CloudError:
        kinds = {}
    members = {}
    owner = board.get("owner") or {}
    if owner.get("uid"):
        members[owner["uid"]] = owner.get("displayname") or owner["uid"]
    for acl in board.get("acl") or []:
        part = acl.get("participant") or {}
        key = part.get("uid") or part.get("primaryKey")
        if key:
            members[key] = (part.get("displayname") or key) + (" (group)" if acl.get("type") == 1 else
                                                              " (team)" if acl.get("type") == 7 else "")
    out = {"id": board_id, "title": board.get("title"), "color": board.get("color"), "url": _board_url(cl, board_id),
           "labels": [{"id": lab["id"], "title": lab.get("title"), "color": lab.get("color")} for lab in board.get("labels") or []],
           "members": [{"username": k, "name": v} for k, v in members.items()],
           "can_edit": _perm(board, "PERMISSION_EDIT"), "can_manage": _perm(board, "PERMISSION_MANAGE"),
           "columns": []}
    if board.get("archived"):
        out["archived"] = True
    for stack in stacks:
        col = {"id": stack["id"], "title": stack.get("title")}
        if stack.get("isDoneColumn"):
            col["done_column"] = True
        col["cards"] = [_card_short(c, kinds.get(str(c["id"])) if isinstance(kinds, dict) else None) for c in stack["cards"]]
        out["columns"].append(col)
    return out


def _card(cl, card_id):
    card = cl.deck("GET", f"/cards/{int(card_id)}", what=f"card {card_id}")
    if not isinstance(card, dict) or not card.get("id") or "description" not in card:      # its fields are all written again on a change
        raise CloudError(f"The cloud could not read card {card_id} just now: nothing was changed. Try again.")
    return card


def _board_of_stack(cl, stack_id):
    """(board id, stacks) of a column: the card has no board id, its column says where it is."""
    for board in _all_boards(cl):
        stacks = _stacks(cl, board["id"])
        if any(s["id"] == stack_id for s in stacks):
            return board["id"], stacks
    raise CloudError(f"Column {stack_id} is on no board of the account.")


def _card_where(cl, card):
    board_id = card.get("boardId") or (card.get("relatedBoard") or {}).get("id")
    if board_id:
        return int(board_id), _stacks(cl, board_id)
    return _board_of_stack(cl, card.get("stackId"))


def deck_card(cl, a, ctx):
    card = _card(cl, a.get("card_id"))
    board_id, stacks = _card_where(cl, card)
    column = next((s for s in stacks if s["id"] == card.get("stackId")), {})
    out = _card_short(card)
    out.pop("description", None)
    out.update({"board_id": board_id, "column": column.get("title"), "column_id": card.get("stackId"),
                "url": _board_url(cl, board_id, card["id"]), "description": card.get("description") or ""})
    checks = _checklist(card.get("description"))
    if checks:
        out["checklist_items"] = checks
    deps = []
    titles = {c["id"]: c for s in stacks for c in s["cards"]}
    for dep in _deps(card):
        other = titles.get(dep) or {}
        deps.append({"id": dep, "title": other.get("title"), "done": bool(other.get("done"))} if other else {"id": dep})
    if deps:
        out["depends_on"] = deps
    try:
        out["links"] = [{k: v for k, v in link.items() if k in ("id", "kind", "title", "sub", "url", "done", "locked")}
                        for link in cl.kanban("GET", f"/api/cards/{card['id']}/links") or []]
    except CloudError:
        pass
    try:
        out["attachments"] = [{"id": att.get("id"), "name": (att.get("extendedData") or {}).get("info", {}).get("basename")
                               or att.get("data"), "path": (att.get("extendedData") or {}).get("path")}
                              for att in cl.deck("GET", f"/cards/{card['id']}/attachments") or []]
    except CloudError:
        pass
    if card.get("commentsCount"):
        out["comments"] = _comments(cl, card["id"], 10)
    return out


def _comments(cl, card_id, limit):
    rows = cl.deck_ocs("GET", f"cards/{int(card_id)}/comments?limit={int(limit)}&offset=0", what="comments") or []
    out = []
    for row in rows:
        item = {"id": row.get("id"), "by": row.get("actorId"), "when": _show_date(row.get("creationDateTime")),
                "message": row.get("message")}
        if row.get("replyTo"):
            item["reply_to"] = (row["replyTo"] or {}).get("id")
        out.append(item)
    return out


def _labels(cl, board_id, names, create=True):
    """Ids of the labels named (case does not matter); missing ones are created on the board."""
    board = cl.deck("GET", f"/boards/{int(board_id)}", what=f"board {board_id}") or {}
    known = {str(lab.get("title") or "").casefold(): lab["id"] for lab in board.get("labels") or []}
    ids = []
    for i, name in enumerate(names or []):
        key = str(name).strip()
        if not key:
            continue
        if key.casefold() not in known:
            if not create:
                raise CloudError(f"No label « {key} » on this board.")
            lab = cl.deck("POST", "/labels", {"title": key, "color": LABEL_COLORS[(len(known) + i) % len(LABEL_COLORS)],
                                              "boardId": int(board_id)}, "label") or {}
            known[key.casefold()] = lab.get("id")
        ids.append(known[key.casefold()])
    return ids


def _column(stacks, value, board_id):
    if value is None or value == "":
        return None
    for stack in stacks:
        if str(stack["id"]) == str(value).strip() or str(stack.get("title") or "").casefold() == str(value).strip().casefold():
            return stack
    raise CloudError(f"No column « {value} » on board {board_id}: deck_board lists them.")


def _put_card(cl, card, changes):
    body = {"id": card["id"], "title": card.get("title"), "stackId": card.get("stackId"), "type": card.get("type") or "plain",
            "order": card.get("order") or 0, "description": card.get("description") or "", "duedate": card.get("duedate"),
            "deletedAt": 0, "archived": bool(card.get("archived")), "startdate": card.get("startdate"),
            "done": card.get("done") or None}
    body.update(changes)
    return cl.deck("PUT", f"/cards/{card['id']}", body, f"card {card['id']}") or card


def _me(cl, uid):
    return cl.user if str(uid).strip().lower() in ("me", "moi", "ich") else str(uid).strip()


def deck_card_save(cl, a, ctx):
    created = False
    if a.get("card_id"):
        card = _card(cl, a["card_id"])
        board_id, stacks = _card_where(cl, card)
    else:
        if not a.get("board_id") and not a.get("column_id"):
            raise CloudError("A new card needs board_id and column (or column_id).")
        if a.get("board_id"):
            board_id, stacks = int(a["board_id"]), _stacks(cl, a["board_id"])
        else:
            board_id, stacks = _board_of_stack(cl, int(a["column_id"]))
        stack = _column(stacks, a.get("column_id") or a.get("column"), board_id)
        if stack is None:
            if not stacks:
                raise CloudError("This board has no column yet: deck_column_save first.")
            stack = stacks[0]
        if not str(a.get("title") or "").strip():
            raise CloudError("A new card needs a title.")
        top = str(a.get("position") or "").lower() == "top"
        order = 0 if top else (max([c.get("order") or 0 for c in stack["cards"]] or [-1]) + 1)
        card = cl.deck("POST", "/cards", {"title": str(a["title"]).strip(), "stackId": stack["id"], "type": "plain",
                                          "order": order}, "card") or {}
        if top:
            cl.deck("PUT", f"/cards/{card['id']}/reorder", {"stackId": stack["id"], "order": 0})
        created = True
        a = {k: v for k, v in a.items() if k not in ("column", "column_id", "position")}
    card_id = card["id"]
    # copy instead of a change: the copy goes to the column given
    if a.get("copy"):
        stack = _column(stacks, a.get("column"), board_id) if a.get("column") else None
        target = stack["id"] if stack else int(a.get("column_id") or card.get("stackId"))
        clone = cl.deck_ocs("POST", f"cards/{card_id}/clone", {"targetStackId": target}, "copy") or {}
        return {"copied": card_id, "card": _card_short(clone) if isinstance(clone, dict) else clone}
    changes = {}
    if a.get("title") is not None and not created:
        changes["title"] = str(a["title"]).strip()
    desc = card.get("description") or ""
    new_desc = str(a["description"]) if a.get("description") is not None else desc
    if a.get("append_description"):
        new_desc = new_desc.rstrip("\n") + ("\n\n" if new_desc.strip() else "") + str(a["append_description"])
    if a.get("checklist_add"):
        items = "\n".join("- [ ] " + str(t).strip() for t in a["checklist_add"] if str(t).strip())
        new_desc = new_desc.rstrip("\n") + ("\n\n" if new_desc.strip() and not _checklist(new_desc) else "\n" if new_desc.strip() else "") + items
    if a.get("checklist_check"):
        new_desc = _set_checks(new_desc, a["checklist_check"], True)
    if a.get("checklist_uncheck"):
        new_desc = _set_checks(new_desc, a["checklist_uncheck"], False)
    if new_desc != desc:
        changes["description"] = new_desc
    if a.get("due") is not None:
        changes["duedate"] = _deck_date(a["due"])
    if a.get("start") is not None:
        changes["startdate"] = _deck_date(a["start"])
    # moving: a column of this board (reorder), or a column of another board (column_id)
    move_to, order = None, None
    if a.get("column") is not None or a.get("column_id") is not None or a.get("position") is not None:
        stack = None
        if a.get("column_id") is not None and not any(s["id"] == int(a["column_id"]) for s in stacks):
            other, other_stacks = _board_of_stack(cl, int(a["column_id"]))
            stack = next(s for s in other_stacks if s["id"] == int(a["column_id"]))
        else:
            stack = _column(stacks, a.get("column_id") or a.get("column"), board_id) or next(
                (s for s in stacks if s["id"] == card.get("stackId")), None)
        if stack is not None:
            pos = a.get("position")
            others = [c for c in stack["cards"] if c["id"] != card_id]
            order = 0 if str(pos).lower() == "top" else int(pos) if str(pos).lstrip("-").isdigit() else len(others)
            if stack["id"] != card.get("stackId") and not any(s["id"] == stack["id"] for s in stacks):
                changes["stackId"], changes["order"] = stack["id"], order        # another board: as the Kanban does
            else:
                move_to = stack["id"]
    if changes:
        card = _put_card(cl, card, changes)
    if move_to is not None and (move_to != card.get("stackId") or a.get("position") is not None):
        cl.deck("PUT", f"/cards/{card_id}/reorder", {"stackId": move_to, "order": order}, "move")
    target_board = board_id if "stackId" not in changes else _board_of_stack(cl, changes["stackId"])[0]
    # labels: the set, or some added / removed
    current = {lab["id"] for lab in card.get("labels") or []}
    if a.get("labels") is not None or a.get("add_labels") or a.get("remove_labels"):
        want = set(current)
        if a.get("labels") is not None:
            want = set(_labels(cl, target_board, a["labels"]))
        want |= set(_labels(cl, target_board, a.get("add_labels") or []))
        want -= set(_labels(cl, target_board, a.get("remove_labels") or [], create=False))
        for lab in want - current:
            cl.deck("POST", f"/cards/{card_id}/label/{lab}", what="label")
        for lab in current - want:
            cl.deck("DELETE", f"/cards/{card_id}/label/{lab}", what="label")
    people = set(_people(card))
    for uid in a.get("assign") or []:
        uid = _me(cl, uid)
        if uid and uid not in people:
            cl.deck("POST", f"/cards/{card_id}/assign", {"userId": uid, "type": 0}, f"assign {uid}")
    for uid in a.get("unassign") or []:
        uid = _me(cl, uid)
        if uid in people:
            cl.deck("PUT", f"/cards/{card_id}/unassign", {"userId": uid, "type": 0}, f"unassign {uid}")
    for dep in a.get("depends_on") or []:
        cl.deck_ocs("POST", f"cards/{card_id}/dependentCards/{int(dep)}", {"boardId": target_board}, f"depends on {dep}")
    if a.get("done") is not None and bool(a["done"]) != bool(card.get("done")):
        cl.deck("PUT", f"/cards/{card_id}/{'done' if a['done'] else 'undone'}", what="done")
    if a.get("archived") is not None and bool(a["archived"]) != bool(card.get("archived")):
        cl.deck("PUT", f"/cards/{card_id}/{'archive' if a['archived'] else 'unarchive'}", what="archive")
    out = deck_card(cl, {"card_id": card_id}, ctx)
    out.pop("comments", None)
    return {"created" if created else "saved": out}


def deck_board_save(cl, a, ctx):
    created = not a.get("board_id")
    if created:
        if not str(a.get("title") or "").strip():
            raise CloudError("A new board needs a title.")
        board = cl.deck("POST", "/boards", {"title": str(a["title"]).strip(),
                                            "color": str(a.get("color") or "0082c9").lstrip("#")}, "board") or {}
        board_id = board["id"]
    else:
        board_id = int(a["board_id"])
        board = cl.deck("GET", f"/boards/{board_id}", what=f"board {board_id}") or {}
        if any(a.get(k) is not None for k in ("title", "color", "archived")):
            cl.deck("PUT", f"/boards/{board_id}", {"id": board_id,
                                                  "title": str(a.get("title") or board.get("title")),
                                                  "color": str(a.get("color") or board.get("color") or "0082c9").lstrip("#"),
                                                  "archived": bool(a["archived"]) if a.get("archived") is not None
                                                  else bool(board.get("archived"))}, f"board {board_id}")
    cl._boards = None
    # labels: on a new board, they replace Deck's default ones
    if a.get("labels"):
        wanted = []
        for i, lab in enumerate(a["labels"]):
            if isinstance(lab, dict):
                wanted.append((str(lab.get("title") or "").strip(), str(lab.get("color") or "").lstrip("#")))
            else:
                wanted.append((str(lab).strip(), ""))
        existing = {str(lab.get("title") or "").casefold(): lab for lab in board.get("labels") or []}
        names = {t.casefold() for t, _ in wanted if t}
        if created:
            for key, lab in existing.items():
                if key not in names:
                    cl.deck("DELETE", f"/labels/{lab['id']}", what="label")
        for i, (title, color) in enumerate(wanted):
            if not title:
                continue
            color = color or LABEL_COLORS[i % len(LABEL_COLORS)]
            if title.casefold() in existing:
                lab = existing[title.casefold()]
                if color and color.upper() != str(lab.get("color") or "").upper():
                    cl.deck("PUT", f"/labels/{lab['id']}", {"id": lab["id"], "title": title, "color": color}, "label")
            else:
                cl.deck("POST", "/labels", {"title": title, "color": color, "boardId": board_id}, "label")
    stacks = _stacks(cl, board_id)
    have = {str(s.get("title") or "").casefold() for s in stacks}
    for title in a.get("columns") or []:
        title = str(title).strip()
        if title and title.casefold() not in have:
            cl.deck("POST", "/stacks", {"title": title, "boardId": board_id, "order": len(have)}, "column")
            have.add(title.casefold())
    if a.get("done_column"):
        stacks = _stacks(cl, board_id)
        stack = _column(stacks, a["done_column"], board_id)
        cl.deck_ocs("PUT", f"stacks/{stack['id']}/done", {"boardId": board_id, "isDone": True}, "done column")
    for spec in a.get("cards") or []:
        if not isinstance(spec, dict) or not str(spec.get("title") or "").strip():
            continue
        args = {"board_id": board_id, "title": spec["title"], "column": spec.get("column")}
        for key in ("description", "due", "start", "labels", "assign", "done"):
            if spec.get(key) is not None:
                args[key] = spec[key]
        if spec.get("checklist"):
            args["checklist_add"] = spec["checklist"]
        deck_card_save(cl, args, ctx)
    return {"created" if created else "saved": deck_board(cl, {"board_id": board_id}, ctx)}


def deck_column_save(cl, a, ctx):
    board_id = int(a["board_id"])
    stacks = _stacks(cl, board_id)
    if a.get("column_id"):
        stack = _column(stacks, a["column_id"], board_id)
        if a.get("title"):
            cl.deck("PUT", f"/stacks/{stack['id']}", {"id": stack["id"], "title": str(a["title"]).strip(),
                                                     "boardId": board_id, "order": stack.get("order") or 0,
                                                     "deletedAt": 0}, "column")
        if a.get("order") is not None:
            cl.deck("PUT", f"/stacks/{stack['id']}/reorder", {"order": int(a["order"])}, "column")
    else:
        if not str(a.get("title") or "").strip():
            raise CloudError("A new column needs a title.")
        stack = cl.deck("POST", "/stacks", {"title": str(a["title"]).strip(), "boardId": board_id,
                                            "order": len(stacks)}, "column") or {}
        if a.get("order") is not None:
            cl.deck("PUT", f"/stacks/{stack['id']}/reorder", {"order": int(a["order"])}, "column")
    if a.get("done_column") is not None:
        cl.deck_ocs("PUT", f"stacks/{stack['id']}/done", {"boardId": board_id, "isDone": bool(a["done_column"])},
                    "done column")
    return {"column": {"id": stack["id"], "title": a.get("title") or stack.get("title"), "board_id": board_id}}


def deck_label_save(cl, a, ctx):
    board_id = int(a["board_id"])
    if a.get("label_id"):
        board = cl.deck("GET", f"/boards/{board_id}", what=f"board {board_id}") or {}
        lab = next((x for x in board.get("labels") or [] if x["id"] == int(a["label_id"])), None)
        if lab is None:
            raise CloudError(f"No label {a['label_id']} on board {board_id}.")
        lab = cl.deck("PUT", f"/labels/{lab['id']}", {"id": lab["id"], "title": str(a.get("title") or lab.get("title")),
                                                     "color": str(a.get("color") or lab.get("color")).lstrip("#")}, "label")
    else:
        if not str(a.get("title") or "").strip():
            raise CloudError("A new label needs a title.")
        lab = cl.deck("POST", "/labels", {"title": str(a["title"]).strip(), "boardId": board_id,
                                          "color": str(a.get("color") or LABEL_COLORS[0]).lstrip("#")}, "label")
    lab = lab or {}
    return {"label": {"id": lab.get("id"), "title": lab.get("title"), "color": lab.get("color")}}


def deck_dependency(cl, a, ctx):
    card = _card(cl, a["card_id"])
    board_id, _ = _card_where(cl, card)
    deps = a.get("depends_on") or []
    deps = deps if isinstance(deps, list) else [deps]
    for dep in deps:
        cl.deck_ocs("DELETE" if a.get("remove") else "POST", f"cards/{card['id']}/dependentCards/{int(dep)}",
                    {"boardId": board_id}, f"dependency {dep}")
    return {"card_id": card["id"], "depends_on": _deps(_card(cl, card["id"]))}


def _thing_url(cl, a) -> str:
    """The Orneos address of what a link points to (what kanban_links and Tâches read)."""
    import links
    if a.get("url"):
        return str(a["url"]).strip()
    if a.get("note_id"):
        return _note_url(cl, a["note_id"])
    if a.get("other_card_id"):
        return f"{cl.server}/apps/deck/card/{int(a['other_card_id'])}"
    if a.get("file_path"):
        info = _propfind(cl, a["file_path"], "0")[0]
        return f"{cl.server}/f/{info['id']}"
    if a.get("task_uid"):
        _, href, _, _ = _find_task(cl, a["task_uid"])
        return links.task_url(cl.server, href, a["task_uid"])
    raise CloudError("Say what to link: note_id, task_uid, file_path, other_card_id or url.")


def deck_link(cl, a, ctx):
    action = a.get("action")
    if action == "linked":
        return {"cards": _linked_cards(cl, _thing_url(cl, a))}
    if action in ("remove", "done"):
        if not a.get("link_id"):
            raise CloudError("link_id is needed (deck_link list gives them).")
        if action == "remove":
            cl.kanban("DELETE", f"/api/links/{int(a['link_id'])}", what="link")
            return {"removed": int(a["link_id"])}
        return {"link": cl.kanban("PUT", f"/api/links/{int(a['link_id'])}/done", {"done": bool(a.get("done", True))}, "link")}
    if not a.get("card_id"):
        raise CloudError("card_id is needed.")
    card_id = int(a["card_id"])
    if action == "list":
        return {"links": cl.kanban("GET", f"/api/cards/{card_id}/links", what=f"card {card_id}") or []}
    if action == "new_task":
        return {"link": cl.kanban("POST", f"/api/cards/{card_id}/links/task", {"title": str(a.get("title") or "")}, "task")}
    if action == "new_note":
        card = _card(cl, card_id)
        board_id, _ = _card_where(cl, card)
        title = str(a.get("title") or card.get("title") or "").strip()
        content = str(a.get("content") or "").rstrip()
        content = (content + "\n\n" if content else "") + f"[{card.get('title')}]({_board_url(cl, board_id, card_id)})"
        note = cl.notes("POST", "/notes", {"title": title, "content": content}, "note") or {}
        url = _note_url(cl, note.get("id"))
        return {"note_id": note.get("id"), "link": cl.kanban("POST", f"/api/cards/{card_id}/links",
                                                             {"url": url, "title": note.get("title") or title, "sub": ""}, "link")}
    if action == "add":
        url = _thing_url(cl, a)
        return {"link": cl.kanban("POST", f"/api/cards/{card_id}/links",
                                  {"url": url, "title": str(a.get("title") or ""), "sub": ""}, "link")}
    raise CloudError("action: list, add, new_note, new_task, remove, done or linked.")


def deck_comment(cl, a, ctx):
    card_id = int(a["card_id"])
    if a.get("message"):
        row = cl.deck_ocs("POST", f"cards/{card_id}/comments", {"message": str(a["message"]),
                                                                 "parentId": int(a.get("reply_to") or 0)}, "comment") or {}
        return {"comment": {"id": row.get("id"), "message": row.get("message")}}
    return {"comments": _comments(cl, card_id, max(1, min(100, int(a.get("limit") or 20))))}


def deck_search(cl, a, ctx):
    if a.get("scope") == "upcoming":
        data = cl.deck_ocs("GET", "overview/upcoming", what="upcoming") or []
        groups = data.values() if isinstance(data, dict) else [data]
        seen, out = set(), []
        for group in groups:
            for card in group if isinstance(group, list) else []:
                if isinstance(card, dict) and card.get("id") not in seen:
                    seen.add(card.get("id"))
                    row = _card_short(card)
                    board = card.get("board") or card.get("relatedBoard") or {}
                    if board.get("id"):
                        row["board_id"], row["board"] = board["id"], board.get("title")
                    out.append(row)
        out.sort(key=lambda r: (not r.get("due"), r.get("due") or ""))
        return {"cards": out}
    query = str(a.get("query") or "").strip()
    if not query:
        raise CloudError("query is empty (or scope: upcoming).")
    rows = cl.deck_ocs("GET", f"search?term={urllib.parse.quote(query)}&limit=50", what="search") or []
    out = []
    for card in rows:
        row = _card_short(card)
        board, stack = card.get("relatedBoard") or {}, card.get("relatedStack") or {}
        if board.get("id"):
            row["board_id"], row["board"] = board["id"], board.get("title")
        if stack.get("title"):
            row["column"] = stack["title"]
        out.append(row)
    return {"query": query, "cards": out}


# ---- removing (asked first) ----------------------------------------------------------------------------------------
def _delete_plan(cl, a):
    """(what the person is asked, the function that removes it)."""
    kind, lang = a.get("kind"), _lang()
    say = SAY.get(lang, SAY["en"])
    if kind == "file":
        path = _cpath(a.get("path") or a.get("id"))
        if path == "/":
            raise CloudError("Give the path of a file or folder.")
        info = _propfind(cl, path, "0")[0]

        def run():
            status, _, _ = cl.request("DELETE", cl.dav_url(path), timeout=120)
            if status not in (200, 204):
                raise CloudError(_refusal(status, None, path))
            return {"deleted": path, "note": "In the cloud's trash (Files › Deleted files)."}
        return say["folder" if info["type"] == "folder" else "file"].format(path), run
    if kind == "note":
        note = cl.notes("GET", f"/notes/{int(a.get('id'))}?exclude=content", what=f"note {a.get('id')}") or {}
        return say["note"].format(note.get("title")), lambda: (cl.notes("DELETE", f"/notes/{int(a['id'])}", what="note"),
                                                               {"deleted": f"note {a['id']}"})[1]
    if kind == "task":
        uid = str(a.get("uid") or a.get("id") or "")
        item, href, etag, ics = _find_task(cl, uid)
        from tasks_core import todo
        title = (todo.index(ics) or {}).get("title")

        def run():
            client, _ = _tasks(cl)
            client.delete(href, etag or None)
            return {"deleted": f"task {uid}"}
        return say["task"].format(title), run
    if kind == "event":
        uid = str(a.get("uid") or a.get("id") or "")
        item, href, etag, ics = _find_event(cl, uid)
        title = (_ical().details(ics) or {}).get("title")
        return say["event"].format(title), lambda: (_dav(cl)[0].delete(href, etag or None), {"deleted": f"event {uid}"})[1]
    if kind == "contact":
        uid = str(a.get("uid") or a.get("id") or "")
        book, href, etag, text = _find_contact(cl, uid)
        name = _vcard().parse(text).get("fn")
        return say["contact"].format(name), lambda: (_dav(cl)[0].delete(href, etag or None), {"deleted": f"contact {uid}"})[1]
    if kind == "table":
        tid = int(a.get("id"))
        table = cl.ocs("GET", f"apps/tables/api/2/tables/{tid}", what=f"table {tid}") or {}
        return say["table"].format(table.get("title")), lambda: (
            cl.ocs("DELETE", f"apps/tables/api/2/tables/{tid}", what="table"), {"deleted": f"table {tid}"})[1]
    if kind == "row":
        rid = int(a.get("id"))
        return say["row"].format(rid), lambda: (_tables_api(cl, "DELETE", f"/rows/{rid}", what="row"), {"deleted": f"row {rid}"})[1]
    if kind == "card":
        card = _card(cl, a.get("id"))
        return say["card"].format(card.get("title")), lambda: (cl.deck("DELETE", f"/cards/{card['id']}", what="card"),
                                                               {"deleted": f"card {card['id']}", "note": "In the board's trash (Kanban)."})[1]
    if kind == "column":
        sid = int(a.get("id"))
        _, stacks = _board_of_stack(cl, sid)
        stack = next(s for s in stacks if s["id"] == sid)
        return say["column"].format(stack.get("title"), len(stack["cards"])), lambda: (
            cl.deck("DELETE", f"/stacks/{sid}", what="column"), {"deleted": f"column {sid}"})[1]
    if kind == "board":
        bid = int(a.get("id"))
        board = cl.deck("GET", f"/boards/{bid}", what=f"board {bid}") or {}
        return say["board"].format(board.get("title")), lambda: (
            cl.deck("DELETE", f"/boards/{bid}", what="board"),
            {"deleted": f"board {bid}", "note": "Restorable for a while from the Kanban (deleted boards)."})[1]
    if kind == "label":
        lid = int(a.get("id"))
        return say["label"].format(lid), lambda: (cl.deck("DELETE", f"/labels/{lid}", what="label"), {"deleted": f"label {lid}"})[1]
    if kind == "comment":
        if not a.get("card_id"):
            raise CloudError("card_id is needed with a comment.")
        cid, card_id = int(a.get("id")), int(a["card_id"])
        return say["comment"].format(card_id), lambda: (
            cl.deck_ocs("DELETE", f"cards/{card_id}/comments/{cid}", what="comment"), {"deleted": f"comment {cid}"})[1]
    if kind == "share":
        sid = int(a.get("id"))
        return say["share"].format(sid), lambda: (
            cl.ocs("DELETE", f"apps/files_sharing/api/v1/shares/{sid}", what="share"), {"deleted": f"share {sid}"})[1]
    raise CloudError("kind: file, note, task, event, contact, card, column, board, label, comment, share, table or row.")


def _share_plan(cl, a, ctx):
    lang = _lang()
    say = SAY.get(lang, SAY["en"])
    path = _cpath(a.get("path"))
    what = say["link"].format(path) if a.get("link") else say["share_with"].format(path, a.get("with") or "?")
    return what, lambda: files_share(cl, a, ctx)


# ---- connectors (orneos app, lib/Connectors/Gateway.php) ----------------------------------------------------------
CONNECTORS = "apps/orneos/api/v1/connectors"
_described: dict = {}                # (account, action) → (time, describe): the call reads the risk it just asked
_off: dict = {}                      # the services of Orneos the person turned off for Ornis, a minute


def _source(ctx) -> str:
    """Who asks, as the person reads it in their journal: « Ornis Code », « Bot · Orla »."""
    bot = str((ctx or {}).get("bot") or "")
    if bot:
        try:
            import ornis_bots
            name = str((ornis_bots.get(bot) or {}).get("name") or "").strip()
        except Exception:  # noqa: BLE001
            name = ""
        return ("Bot · " + name)[:78] if name else "Bot"
    return "Ornis Code" if (ctx or {}).get("agent") else "Plume"


def _handle_of(a) -> tuple[str, str]:
    account, action = str(a.get("account") or "").strip().lower(), str(a.get("action") or "").strip()
    if not account or not action:
        raise CloudError("account and action are needed: take them from connectors_list.")
    return account, action


def _connectors(cl, method, path, body=None):
    """The orneos app's answer, or its refusal in words (the cloud says {error, message})."""
    status, raw, _ = cl.request(method, "/ocs/v2.php/" + CONNECTORS + path + ("&" if "?" in path else "?") + "format=json",
                                body, timeout=120)
    data = _parse(raw)
    inner = (data.get("ocs") or {}).get("data") if isinstance(data, dict) and isinstance(data.get("ocs"), dict) else data
    if 200 <= status < 300:
        return inner
    if isinstance(inner, dict) and inner.get("error"):
        raise CloudError(str(inner.get("message") or {
            "account": "No connected account has this handle: see connectors_list.",
            "action": "This account has no such action: see connectors_list.",
            "runtime": "The connectors are restarting: try again in a minute.",
            "reauth": "The user must connect this account again, in Connectors.",
        }.get(inner["error"], f"Connectors refused: {inner['error']}.")))
    raise CloudError(_refusal(status, data, "connectors"))


def connectors_list(cl, a, ctx):
    return _connectors(cl, "GET", "/tools")


def _describe(cl, account, action):
    import time as _time
    key = (cl.user, account, action)
    kept = _described.get(key)
    if kept and _time.time() - kept[0] < 300:
        return kept[1]
    out = _connectors(cl, "POST", "/describe", {"account": account, "action": action})
    _described[key] = (_time.time(), out)
    if len(_described) > 500:
        for k in sorted(_described, key=lambda k: _described[k][0])[:100]:
            _described.pop(k, None)
    return out


def connectors_describe(cl, a, ctx):
    return _describe(cl, *_handle_of(a))


def connectors_options(cl, a, ctx):
    account, action = _handle_of(a)
    return _connectors(cl, "POST", "/options", {
        "account": account, "action": action, "field": str(a.get("field") or ""),
        "input": a.get("input") if isinstance(a.get("input"), dict) else {}, "search": str(a.get("search") or "")[:200]})


def _connector_call(cl, a, ctx, account, action):
    return _connectors(cl, "POST", "/call", {"account": account, "action": action, "source": _source(ctx),
                                             "input": a.get("input") if isinstance(a.get("input"), dict) else {}})


def connectors_call(cl, a, ctx):
    account, action = _handle_of(a)
    return _connector_call(cl, a, ctx, account, action)


def _connector_plan(cl, a, ctx):
    """None for what only reads or writes; for what sends or deletes: what the window says, the action, its rule."""
    account, action = _handle_of(a)
    info = _describe(cl, account, action)
    risk = str(info.get("risk") or "send")
    if risk not in ("send", "delete") or not info.get("allowed"):
        return None                  # not allowed: the cloud refuses it in words, and journals the refusal
    lang = _lang()
    service, title = str(info.get("service") or account), str(info.get("title") or action)
    label = str(info.get("label") or "")
    where = f"{service} ({label})" if label else service
    what = {"fr": "{} sur {}", "de": "{} bei {}"}.get(lang, "{} on {}").format(title, where)
    rule_label = {"fr": "« {} » sur {}", "de": "„{}“ bei {}"}.get(lang, "“{}” on {}").format(title, where)
    action_run = (lambda: _connector_call(cl, a, ctx, account, action))
    action_run.ornis_rule = (f"connectors:{account}:{action}", rule_label)
    return what, action_run


SERVICE_OF = {"files": "files", "notes": "notes", "tasks": "tasks", "deck": "kanban", "calendar": "calendar",
              "contacts": "contacts", "tables": "tables"}
DELETE_SERVICE = {"file": "files", "note": "notes", "task": "tasks", "event": "calendar", "contact": "contacts",
                  "card": "kanban", "column": "kanban", "board": "kanban", "label": "kanban", "comment": "kanban",
                  "share": "files", "table": "tables", "row": "tables"}
SERVICE_NAME = {
    "fr": {"files": "Fichiers", "notes": "Notes", "tasks": "Tâches", "kanban": "Kanban", "calendar": "Agenda",
           "contacts": "Contacts", "tables": "Tables"},
    "en": {"files": "Files", "notes": "Notes", "tasks": "Tasks", "kanban": "Kanban", "calendar": "Calendar",
           "contacts": "Contacts", "tables": "Tables"},
    "de": {"files": "Dateien", "notes": "Notizen", "tasks": "Aufgaben", "kanban": "Kanban", "calendar": "Kalender",
           "contacts": "Kontakte", "tables": "Tabellen"},
}


def _services_off(cl) -> set:
    import time as _time
    kept = _off.get(cl.user)
    if kept and _time.time() - kept[0] < 60:
        return kept[1]
    try:
        rows = (_connectors(cl, "GET", "/internal") or {}).get("internal") or []
        off = {str(r.get("id")) for r in rows if isinstance(r, dict) and not r.get("on", True)}
    except CloudError:
        off = set()                  # an older cloud without the switches: nothing turned off
    _off[cl.user] = (_time.time(), off)
    return off


def _check_service(cl, name, args) -> None:
    """A service of Orneos the person turned off for Ornis, in Connectors, is refused (the tools stay listed: their
    list never changes, « Cache »)."""
    service = DELETE_SERVICE.get(str(args.get("kind") or "")) if name == "cloud_delete" else SERVICE_OF.get(name.split("_")[0])
    if name == "files_share":
        service = "files"
    if service and service in _services_off(cl):
        shown = SERVICE_NAME.get(_lang(), SERVICE_NAME["en"]).get(service, service)
        raise CloudError(f"The user turned off « {shown} » for Ornis (Connectors, « Les services d'Orneos »): do not use "
                         "it, and tell them they can turn it on again there.")


RULES = {          # the rule « Toujours autoriser » of each kind, as the person reads it
    "fr": {"card": "supprimer des cartes du Kanban", "column": "supprimer des colonnes du Kanban",
           "label": "supprimer des étiquettes du Kanban", "comment": "supprimer des commentaires du Kanban",
           "task": "supprimer des tâches", "event": "supprimer des événements de l'agenda", "note": "supprimer des notes",
           "file": "mettre des fichiers du cloud à la corbeille"},
    "en": {"card": "delete Kanban cards", "column": "delete Kanban columns", "label": "delete Kanban labels",
           "comment": "delete Kanban comments", "task": "delete tasks", "event": "delete calendar events",
           "note": "delete notes", "file": "move cloud files to the trash"},
    "de": {"card": "Kanban-Karten löschen", "column": "Kanban-Spalten löschen", "label": "Kanban-Labels löschen",
           "comment": "Kanban-Kommentare löschen", "task": "Aufgaben löschen", "event": "Kalendertermine löschen",
           "note": "Notizen löschen", "file": "Cloud-Dateien in den Papierkorb legen"},
}

SAY = {
    "fr": {"file": "supprimer le fichier {}", "folder": "supprimer le dossier {} et son contenu", "note": "supprimer la note « {} »",
           "task": "supprimer la tâche « {} »", "card": "supprimer la carte « {} »",
           "column": "supprimer la colonne « {} » ({} cartes)", "board": "supprimer le tableau « {} »",
           "label": "supprimer l'étiquette {}", "comment": "supprimer un commentaire de la carte {}",
           "share": "retirer le partage {}", "link": "créer un lien public vers {}", "share_with": "partager {} avec {}",
           "event": "supprimer l'événement « {} »", "contact": "supprimer le contact « {} »",
           "table": "supprimer le tableau de données « {} »", "row": "supprimer la ligne {}",
           "invite": "envoyer l'invitation « {} » à {}"},
    "en": {"file": "delete the file {}", "folder": "delete the folder {} and its content", "note": "delete the note “{}”",
           "task": "delete the task “{}”", "card": "delete the card “{}”", "column": "delete the column “{}” ({} cards)",
           "board": "delete the board “{}”", "label": "delete the label {}", "comment": "delete a comment of card {}",
           "share": "remove the share {}", "link": "create a public link to {}", "share_with": "share {} with {}",
           "event": "delete the event “{}”", "contact": "delete the contact “{}”", "table": "delete the table “{}”",
           "row": "delete the row {}", "invite": "send the invitation “{}” to {}"},
    "de": {"file": "die Datei {} löschen", "folder": "den Ordner {} samt Inhalt löschen", "note": "die Notiz „{}“ löschen",
           "task": "die Aufgabe „{}“ löschen", "card": "die Karte „{}“ löschen",
           "column": "die Spalte „{}“ löschen ({} Karten)", "board": "das Board „{}“ löschen",
           "label": "das Label {} löschen", "comment": "einen Kommentar der Karte {} löschen",
           "share": "die Freigabe {} entfernen", "link": "einen öffentlichen Link zu {} erstellen",
           "share_with": "{} mit {} teilen", "event": "den Termin „{}“ löschen",
           "contact": "den Kontakt „{}“ löschen", "table": "die Tabelle „{}“ löschen", "row": "die Zeile {} löschen",
           "invite": "die Einladung „{}“ an {} senden"},
}


def _lang() -> str:
    return (os.environ.get("ORNIS_CRON_LANG") or os.environ.get("LANG") or "fr")[:2]


# ---- dispatch ------------------------------------------------------------------------------------------------------
HANDLERS = {
    "files_list": files_list, "files_read": files_read, "files_write": files_write, "files_transfer": files_transfer,
    "files_mkdir": files_mkdir, "files_move": files_move, "files_search": files_search,
    "notes_list": notes_list, "notes_get": notes_get, "notes_save": notes_save,
    "tasks_lists": tasks_lists, "tasks_list": tasks_list, "tasks_save": tasks_save,
    "deck_boards": deck_boards, "deck_board": deck_board, "deck_card": deck_card, "deck_board_save": deck_board_save,
    "deck_column_save": deck_column_save, "deck_label_save": deck_label_save, "deck_card_save": deck_card_save,
    "calendar_list": calendar_list, "calendar_events": calendar_events, "calendar_save": calendar_save,
    "contacts_search": contacts_search, "contacts_save": contacts_save,
    "tables_list": tables_list, "tables_rows": tables_rows, "tables_save": tables_save, "tables_row_save": tables_row_save,
    "deck_dependency": deck_dependency, "deck_link": deck_link, "deck_comment": deck_comment, "deck_search": deck_search,
    "connectors_list": connectors_list, "connectors_describe": connectors_describe,
    "connectors_options": connectors_options, "connectors_call": connectors_call,
}


def run(name: str, args: dict, ctx: dict | None = None, confirm=None, cl: Cloud | None = None) -> dict:
    """One tool: its result (a dict), or CloudError. confirm(what, action) → result, for CONFIRMED tools: it asks
    the person, runs action() on their yes, and raises CloudError on a no. Without it they are refused."""
    if name not in TOOL_NAMES:
        raise CloudError(f"Unknown tool: {name}. Tools: {', '.join(sorted(TOOL_NAMES))}.")
    args = args if isinstance(args, dict) else {}
    cl = cl or Cloud.signed_in()
    try:
        _check_service(cl, name, args)
        if name == "connectors_call":
            plan = _connector_plan(cl, args, ctx)
            if plan is not None:
                if confirm is None:
                    raise CloudError("Sending or deleting through a connector needs the user's confirmation, which "
                                     "cannot be asked here: tell them to ask Ornis in Plume.")
                return confirm(*plan)
        if name == "calendar_save" and args.get("attendees"):      # the cloud mails the invitations
            say = SAY.get(_lang(), SAY["en"])
            title = args.get("title") or (_ical().details(_find_event(cl, str(args["uid"]))[3]).get("title") if args.get("uid") else "")
            what, action = say["invite"].format(title, ", ".join(str(x) for x in args["attendees"])), \
                (lambda: calendar_save(cl, args, ctx))
            if confirm is None:
                raise CloudError("Inviting people needs the user's confirmation, which cannot be asked here.")
            return confirm(what, action)
        if name in CONFIRMED:
            what, action = _delete_plan(cl, args) if name == "cloud_delete" else _share_plan(cl, args, ctx)
            kind = str(args.get("kind") or "") if name == "cloud_delete" else ""
            if kind in ALWAYS_KINDS:
                rules = RULES.get(_lang(), RULES["en"])
                action.ornis_rule = ("cloud:delete:" + kind, rules[kind])
            if confirm is None:
                raise CloudError("This needs the user's confirmation, which cannot be asked here: tell them to do it "
                                 "in the app, or to run the command themselves in a terminal.")
            return confirm(what, action)
        return HANDLERS[name](cl, args, ctx)
    except (KeyError, TypeError, ValueError, StopIteration) as err:
        raise CloudError(f"Bad arguments for {name}: {type(err).__name__} {err}") from err


def window_confirm(what: str, action, bot: str = "") -> dict:
    """The person answers in Ornis's window on this computer (ornis_desktop.run, action « cloud »: its mode, its
    journal), or for a bot in its thread and in Meet (BOT_ASKER). A tool call does not wait past ASK_WAIT: the
    question stays open and the answer still applies."""
    import ornis_desktop
    done = {}
    rule, label = getattr(action, "ornis_rule", ("", ""))
    asker = None
    if bot and BOT_ASKER is not None:
        def asker(request, _bot=bot):
            return BOT_ASKER(request, _bot)

    def ask():
        try:
            done["result"] = ornis_desktop.run("cloud", {"what": what, "_run": action, "rule": rule,
                                                         "rule_label": label, "bot": bot}, asker=asker)
        except Exception as error:  # noqa: BLE001 - an empty result made the bot ask again forever (10/12)
            print(f"Ornis: the cloud request failed: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
            done["result"] = {"error": f"The request failed on this computer ({type(error).__name__}): it may or may "
                                       "not have been done. Check (deck_board, notes_get…) before asking again."}

    worker = threading.Thread(target=ask, name="ornis-cloud-ask", daemon=True)
    worker.start()
    worker.join(ASK_WAIT)
    if worker.is_alive():
        return {"asked": True, "note": "The user has not answered yet: the question stays open in its window, and it "
                                       "is done as soon as they allow it. Say so in one sentence."}
    result = done.get("result")
    if not result:
        raise CloudError("The request failed on this computer: nothing to report. Check before asking again.")
    if isinstance(result, dict) and result.get("refused"):
        raise CloudError(result["refused"])
    if isinstance(result, dict) and result.get("error"):
        raise CloudError(str(result["error"]))
    return result


def call_tool(name: str, args: dict, ctx: dict | None = None, confirm=None) -> dict:
    """MCP result (content blocks) of one tool; what must be confirmed is asked in Ornis's window by default."""
    bot = str((ctx or {}).get("bot") or "")
    try:
        data = run(name, args, ctx, confirm or (lambda what, action: window_confirm(what, action, bot)))
    except CloudError as err:
        return {"content": [{"type": "text", "text": str(err)}], "isError": True}
    except Exception as err:  # noqa: BLE001 - always an answer, never a hung agent
        return {"content": [{"type": "text", "text": f"Failed: {type(err).__name__}"}], "isError": True}
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, separators=(",", ":"))}]}


def handle(msg: dict, ctx: dict | None = None) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method") or "", msg.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": str(params.get("protocolVersion") or "2024-11-05"),
            "capabilities": {"tools": {}}, "serverInfo": {"name": "ornis-cloud", "version": "1.0.0"}}}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        args = dict(params.get("arguments") or {}) if isinstance(params.get("arguments"), dict) else {}
        cwd = str(args.pop("_cwd", "") or "")          # the `plume` command of Code says where it runs
        agent = dict(ctx or {}, agent=True)
        if cwd and not agent.get("folder"):
            agent["cwd"] = cwd
        return {"jsonrpc": "2.0", "id": mid, "result": call_tool(str(params.get("name") or ""), args, agent)}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return None


def main() -> int:
    """Stdio MCP (Content-Length framing), when Plume's local bridge cannot start."""
    import ornis_search_mcp
    ctx = {"folder": os.environ.get("ORNIS_CRON_FOLDER") or "", "lang": _lang()}
    try:
        while True:
            msg = ornis_search_mcp._read()
            if msg is None:
                return 0
            reply = handle(msg, ctx)
            if reply is not None:
                ornis_search_mcp._write(reply)
    except Exception as err:  # noqa: BLE001
        print(f"ornis-cloud: {type(err).__name__}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
