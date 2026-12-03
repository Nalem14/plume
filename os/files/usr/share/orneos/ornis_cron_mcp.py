"""Built-in MCP server `ornis-cron`: CRUD for local Code-mode cron tasks (cron.json).

Started by Vibe with each Code session (ornis_code.mcp_servers). Packaged Plume:
`Plume --ornis-helper=cron-mcp`. Stdio MCP (JSON-RPC, Content-Length framing).
"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid

# share/orneos on the path when launched as a helper
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ornis_cron  # noqa: E402

TOOLS = [
    {
        "name": "cron_list",
        "description": "List local Code-mode cron tasks on this computer (id, title, schedule, paused, next run, last runs).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "cron_create",
        "description": (
            "Create a local Code cron task. schedule is a 5-field crontab or @daily/@hourly/@weekly/@monthly "
            "(wall-clock; min every 15 minutes; no @reboot). kind=chat opens a new Code conversation with prompt; "
            "kind=script runs command in the folder. Pick a short kebab-case id and a clear title/description."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["id", "title", "description", "kind", "schedule"],
            "properties": {
                "id": {"type": "string", "description": "kebab-case id, 3–40 chars (e.g. rapport-voitures)"},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "kind": {"type": "string", "enum": ["chat", "script"]},
                "schedule": {"type": "string", "description": "crontab e.g. 0 8 * * * or @daily"},
                "prompt": {"type": "string", "description": "Required when kind=chat"},
                "command": {"type": "string", "description": "Required when kind=script"},
                "folder": {"type": "string", "description": "Project folder; defaults to ORNIS_CRON_FOLDER / cwd"},
                "paused": {"type": "boolean"},
                "bot": {"type": "string", "description": "Bot id: a routine of that bot (defaults to ORNIS_BOT_ID)"},
                "precheck": {"type": "string",
                             "description": ("kind=chat only, optional: a shell command run in the folder before each "
                                             "run. Exit 0 with some output: the routine runs with that output joined "
                                             "to its prompt. Otherwise the run is skipped without calling the model "
                                             "(use it for « only when something changed »). Empty string removes it.")},
                "context": {"type": "string", "enum": ["isolated", "thread"],
                            "description": ("Bot routines only. isolated (default): a fresh session per run, memory and "
                                            "files are its only continuity, its final answer is posted to the bot's "
                                            "thread. thread: runs inside the bot's thread and sees the whole "
                                            "conversation (much costlier; only when the routine truly needs it).")},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cron_update",
        "description": "Update fields of an existing cron task (title, description, schedule, prompt, command, paused, context, precheck).",
        "inputSchema": {
            "type": "object",
            "required": ["id"],
            "properties": {
                "id": {"type": "string"},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "schedule": {"type": "string"},
                "prompt": {"type": "string"},
                "command": {"type": "string"},
                "paused": {"type": "boolean"},
                "kind": {"type": "string", "enum": ["chat", "script"]},
                "bot": {"type": "string"},
                "precheck": {"type": "string",
                             "description": ("kind=chat only, optional: a shell command run in the folder before each "
                                             "run. Exit 0 with some output: the routine runs with that output joined "
                                             "to its prompt. Otherwise the run is skipped without calling the model "
                                             "(use it for « only when something changed »). Empty string removes it.")},
                "context": {"type": "string", "enum": ["isolated", "thread"],
                            "description": ("Bot routines only. isolated (default): a fresh session per run, memory and "
                                            "files are its only continuity, its final answer is posted to the bot's "
                                            "thread. thread: runs inside the bot's thread and sees the whole "
                                            "conversation (much costlier; only when the routine truly needs it).")},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cron_pause",
        "description": "Pause a cron task (keeps it, skips due times).",
        "inputSchema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}, "additionalProperties": False},
    },
    {
        "name": "cron_resume",
        "description": "Resume a paused cron task.",
        "inputSchema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}, "additionalProperties": False},
    },
    {
        "name": "cron_run",
        "description": "Queue a cron task to run soon (Ornis/Plume picks it up within ~20s). If a Code agent is already open on that folder, the run is deferred ~15 min instead of starting a second agent. The lightning button in the UI always starts immediately.",
        "inputSchema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}, "additionalProperties": False},
    },
    {
        "name": "cron_delete",
        "description": "Delete a cron task. Past conversations stay on disk.",
        "inputSchema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}, "additionalProperties": False},
    },
    {
        "name": "cron_history",
        "description": "List recent runs of a task (status, summary, linked session id).",
        "inputSchema": {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "string"}, "limit": {"type": "integer"}},
            "additionalProperties": False,
        },
    },
]


def _context() -> dict:
    """Folder/lang from env, else the sidecar written by ornis_code.mcp_servers (thin MCP envs)."""
    try:
        path = ornis_cron.ROOT / "cron-mcp-context.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def _folder(args: dict, ctx: dict | None = None) -> str:
    """The session's own folder first (HTTP bridge: one URL per Code session), else env / sidecar / cwd."""
    side = _context()
    return str(args.get("folder") or (ctx or {}).get("folder") or os.environ.get("ORNIS_CRON_FOLDER")
               or side.get("folder") or os.getcwd()).strip()


def _lang(ctx: dict | None = None) -> str:
    side = _context()
    return ((ctx or {}).get("lang") or os.environ.get("ORNIS_CRON_LANG") or side.get("lang") or "fr")[:2]


def _ok(data) -> dict:
    res = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}]}
    if isinstance(data, dict):
        res["structuredContent"] = data
    return res


def _err(msg: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": str(msg)}, ensure_ascii=False)}], "isError": True}


def call_tool(name: str, args: dict, ctx: dict | None = None) -> dict:
    args = args or {}
    try:
        if name == "cron_list":
            rows = []
            for t in ornis_cron.tasks():
                runs = list(t.get("runs") or [])
                last = runs[0] if runs else {}
                rows.append({
                    "id": t.get("id"), "title": t.get("title"), "description": t.get("description"),
                    "kind": t.get("kind"), "schedule": t.get("schedule"),
                    "scheduleLabel": t.get("scheduleLabel"), "paused": t.get("paused"),
                    "bot": t.get("bot") or "", "context": ornis_cron.context_of(t),
                    "folder": t.get("folder"), "next_run": t.get("next_run"),
                    "last_status": last.get("status"), "last_summary": last.get("summary"),
                    "last_run_at": last.get("started"), "last_session": last.get("session"),
                    "runs_count": len(runs),
                })
            return _ok({"tasks": rows})
        if name == "cron_create":
            bot = str(args.get("bot") or (ctx.get("bot", "") if ctx is not None else os.environ.get("ORNIS_BOT_ID", ""))).strip().lower()
            row = {
                "id": args["id"], "title": args.get("title") or args["id"],
                "description": args.get("description") or "",
                "kind": args.get("kind") or "chat",
                "schedule": args["schedule"],
                "prompt": args.get("prompt") or "",
                "command": args.get("command") or "",
                "folder": _folder(args, ctx),
                "paused": bool(args.get("paused", False)),
                "lang": _lang(ctx),
            }
            if args.get("precheck"):
                row["precheck"] = args["precheck"]
            if bot:
                row["bot"] = bot
                if args.get("context"):
                    row["context"] = args["context"]
            else:
                row["pending"] = "create"     # the app confirms it (ask mode) or clears it; never runs while pending
            created = ornis_cron.upsert(row, create=True)
            return _ok({"created": True, "task": {
                "id": created["id"], "title": created["title"], "schedule": created["schedule"],
                "scheduleLabel": created["scheduleLabel"], "kind": created["kind"],
                "folder": created["folder"], "next_run": created["next_run"],
                "bot": created.get("bot") or "", "context": ornis_cron.context_of(created),
            }, "hint": "Confirm to the user in one sentence: scheduleLabel, folder, where results will go."})
        if name == "cron_update":
            fields = {k: args[k] for k in ("title", "description", "schedule", "prompt", "command", "paused", "kind", "bot",
                                             "context", "precheck")
                      if k in args and args[k] is not None}
            if "schedule" in fields:
                fields["schedule"] = ornis_cron.validate_schedule(fields["schedule"])
            with ornis_cron._locked():
                before = ornis_cron.get(args["id"])
                if not before:
                    raise ValueError(f"unknown task: {args['id']}")
                is_bot = bool(before.get("bot") or fields.get("bot")
                              or (ctx.get("bot", "") if ctx is not None else os.environ.get("ORNIS_BOT_ID", "")))
                if not is_bot:
                    if before.get("pending") == "create":
                        fields["pending"] = "create"     # still not confirmed: the card stays « créée », not « modifiée »
                    else:
                        fields["pending"] = "update"
                        if before.get("pending") != "update":   # keep the version the user last accepted
                            fields["pending_previous"] = {k: v for k, v in before.items()
                                                          if k not in ("runs", "pending", "pending_previous", "force_run")}
                updated = ornis_cron.patch(args["id"], fields, _lang(ctx))
            return _ok({"updated": True, "task": {
                "id": updated["id"], "title": updated["title"], "schedule": updated["schedule"],
                "scheduleLabel": updated["scheduleLabel"], "paused": updated["paused"],
                "context": ornis_cron.context_of(updated),
            }})
        if name == "cron_pause":
            return _ok({"paused": True, "task": ornis_cron.set_paused(args["id"], True, _lang(ctx))["id"]})
        if name == "cron_resume":
            ornis_cron.set_paused(args["id"], False, _lang(ctx))
            ornis_cron.bump_next(args["id"])
            return _ok({"resumed": True, "id": args["id"]})
        if name == "cron_run":
            # Mark a manual trigger request the app picks up (next_run := now)
            with ornis_cron._locked():
                t = ornis_cron.get(args["id"])
                if not t:
                    raise ValueError(f"unknown task: {args['id']}")
                t["next_run"] = time.time() - 1
                t["force_run"] = True
                ornis_cron.upsert(t, create=False)
            if t.get("pending"):
                hint = ("Waiting for the person's approval in the app: it runs once they accept it. "
                        "Tell them; do not conclude that the scheduler is broken.")
            elif ornis_cron.context_of(t) == "isolated":
                hint = (f"It runs in a fresh session of the bot « {t['bot']} » within about 20 seconds, without waiting "
                        "for its thread (one run of that bot's routines at a time); its answer is then posted to the "
                        "bot's thread. Check later with cron_history.")
            elif t.get("bot") and t.get("kind") == "chat":
                hint = (f"It runs in the thread of the bot « {t['bot']} », after the turn that bot is in now "
                        "(never two at once in one thread) — if you are that bot, it starts once you end this turn. "
                        "Only one conversation routine runs at a time on this computer; it may also wait for another "
                        "one to finish. Check later with cron_history; « queued » with nothing yet is normal.")
            else:
                hint = ("The running Ornis/Plume app starts it within about 20 seconds (a conversation routine may wait "
                        "for another one to finish). Check with cron_history.")
            return _ok({"queued": True, "id": args["id"], "hint": hint})
        if name == "cron_delete":
            if not ornis_cron.remove(args["id"]):
                raise ValueError(f"unknown task: {args['id']}")
            return _ok({"deleted": True, "id": args["id"]})
        if name == "cron_history":
            t = ornis_cron.get(args["id"])
            if not t:
                raise ValueError(f"unknown task: {args['id']}")
            limit = max(1, min(40, int(args.get("limit") or 10)))
            return _ok({"id": t["id"], "runs": (t.get("runs") or [])[:limit]})
        return _err(f"unknown tool: {name}")
    except (ValueError, KeyError, TypeError) as err:
        return _err(str(err))


def _read_message():
    headers = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        if b":" in line:
            k, v = line.decode("utf-8", "replace").split(":", 1)
            headers[k.strip().lower()] = v.strip()
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = sys.stdin.buffer.read(length)
    return json.loads(body.decode("utf-8"))


def _write_message(msg: dict) -> None:
    data = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(data)}\r\n\r\n".encode("ascii") + data)
    sys.stdout.buffer.flush()


def handle(msg: dict, ctx: dict | None = None) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": params.get("protocolVersion") or "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "ornis-cron", "version": "1.0.0"},
        }}
    if method == "notifications/initialized" or method == "initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name") or ""
        args = params.get("arguments") or {}
        return {"jsonrpc": "2.0", "id": mid, "result": call_tool(name, args, ctx)}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return None


def main() -> int:
    # Never print to stdout except MCP frames (Vibe treats any noise as transport failure)
    try:
        while True:
            try:
                msg = _read_message()
            except (ValueError, OSError):
                return 1
            if msg is None:
                return 0
            reply = handle(msg)
            if reply is not None:
                _write_message(reply)
    except Exception as err:  # noqa: BLE001
        try:
            import ornis_cron  # noqa: PLC0415
            log = ornis_cron.ROOT / "cron-mcp.log"
            ornis_cron.ROOT.mkdir(parents=True, exist_ok=True)
            log.write_text(f"{type(err).__name__}: {err}\n", encoding="utf-8")
        except OSError:
            pass
        print(f"ornis-cron: {type(err).__name__}: {err}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
