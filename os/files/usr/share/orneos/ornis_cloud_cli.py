"""`plume`: the cloud of the Orneos account from a terminal — the same tools as the `ornis-cloud` MCP (ornis_cloud).

    plume help [tool]                      what there is, and a tool's options
    plume deck boards                      = plume deck_boards
    plume deck card-save --card-id 12 --done true
    plume tasks save '{"title":"Appeler Léa","due":"2026-12-12"}'
    plume files list --path /Documents --json

Orneos OS: /usr/bin/plume. Packaged Plume: `Plume --ornis-helper=cloud-cli …`. In Ornis Code, its launcher
(ornis_code.ensure_cron_bins) sets ORNIS_CLOUD_URL / ORNIS_CLOUD_TOKEN: the command then goes through Plume's local
MCP bridge (same answers, same window to confirm), and ORNIS_CLOUD_AGENT: without the bridge, what must be confirmed
is refused. Elsewhere it signs in with the account of this computer (cloud.account()); a removal or a share asks
« o/N » in a terminal, or needs --yes in a script.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ornis_cloud  # noqa: E402

DOMAINS = {"files": "files_list", "notes": "notes_list", "tasks": "tasks_list", "deck": "deck_boards",
           "kanban": "deck_boards", "calendar": "calendar_events", "contacts": "contacts_search", "tables": "tables_list",
           "cloud": None}
SCHEMAS = {tool["name"]: tool for tool in ornis_cloud.TOOLS}
WORDS = {
    "fr": {"confirm": "Confirmer : {} ? [o/N] ", "yes": ("o", "oui", "y", "yes"), "refused": "Annulé.",
           "script": "Il faut confirmer : relancez avec --yes."},
    "en": {"confirm": "Confirm: {}? [y/N] ", "yes": ("y", "yes"), "refused": "Cancelled.",
           "script": "This needs a confirmation: run it again with --yes."},
    "de": {"confirm": "Bestätigen: {}? [j/N] ", "yes": ("j", "ja", "y", "yes"), "refused": "Abgebrochen.",
           "script": "Bestätigung nötig: erneut mit --yes ausführen."},
}


def _words():
    return WORDS.get(ornis_cloud._lang(), WORDS["en"])


USAGE = """usage: plume <tool> [--option value …] ['{json}'] [--json] [--yes]
       plume <files|notes|tasks|deck|calendar|contacts|tables> <action> …   (plume deck card-save = plume deck_card_save)
       plume help [tool]

The cloud of the Orneos account signed in on this computer: Files, Notes, Tasks, Kanban.
"""


def usage() -> str:
    lines = [USAGE.rstrip("\n")]
    group = ""
    for tool in ornis_cloud.TOOLS:
        prefix = tool["name"].split("_", 1)[0]
        if prefix != group:
            group = prefix
            lines.append("")
        first = tool["description"].split(". ")[0].rstrip(".")
        lines.append(f"  {tool['name']:<18} {first[:96]}")
    lines.append("\nplume help <tool> gives its options.")
    return "\n".join(lines) + "\n"


def tool_help(name: str) -> str:
    tool = SCHEMAS[name]
    lines = [f"plume {name.replace('_', ' ', 1).replace('_', '-')}   (= plume {name})", "", tool["description"], ""]
    schema = tool["inputSchema"]
    required = set(schema.get("required") or [])
    for key, spec in (schema.get("properties") or {}).items():
        kind = spec.get("type")
        kind = "/".join(kind) if isinstance(kind, list) else kind
        if kind == "array":
            kind = "list (JSON)" if (spec.get("items") or {}).get("type") in ("object", ["string", "object"]) else "list (a,b or JSON)"
        if spec.get("enum"):
            kind = "|".join(spec["enum"])
        lines.append(f"  --{key.replace('_', '-'):<20} {kind}{'  (required)' if key in required else ''}")
    return "\n".join(lines) + "\n"


def _value(spec: dict, raw: str):
    kind = spec.get("type")
    kinds = kind if isinstance(kind, list) else [kind]
    text = raw.strip()
    if "array" in kinds:
        if text.startswith("["):
            return json.loads(text)
        items = [x.strip() for x in text.split(",") if x.strip()]
        sub = (spec.get("items") or {}).get("type")
        if sub == "integer" or (isinstance(sub, list) and "integer" in sub):
            return [int(x) if x.lstrip("-").isdigit() else x for x in items]
        return items
    if "boolean" in kinds:
        return text.lower() in ("1", "true", "yes", "oui", "o", "y", "ja", "on")
    if "integer" in kinds and text.lstrip("-").isdigit():
        return int(text)
    if "object" in kinds or text.startswith("{"):
        try:
            return json.loads(text)
        except ValueError:
            pass
    return raw


def parse(argv: list[str]) -> tuple[str, dict, dict]:
    """(tool, arguments, options) from the command line."""
    options = {"json": False, "yes": False, "help": False}
    rest = []
    for arg in argv:
        if arg == "--json":
            options["json"] = True
        elif arg in ("--yes", "-y"):
            options["yes"] = True
        elif arg in ("--help", "-h"):
            options["help"] = True
        else:
            rest.append(arg)
    if not rest or rest[0] == "help":
        options["help"] = True
        return (rest[1].replace("-", "_") if len(rest) > 1 else ""), {}, options
    name = rest.pop(0).replace("-", "_")
    if name in DOMAINS and name not in SCHEMAS:
        if rest and not rest[0].startswith(("-", "{")):
            name = ("deck" if name == "kanban" else name) + "_" + rest.pop(0).replace("-", "_")
        elif DOMAINS[name]:
            name = DOMAINS[name]
    if name not in SCHEMAS:
        raise ornis_cloud.CloudError(f"Unknown command: {name}. « plume help » lists them.")
    props = SCHEMAS[name]["inputSchema"].get("properties") or {}
    args: dict = {}
    i = 0
    while i < len(rest):
        arg = rest[i]
        if arg.startswith("{"):
            data = json.loads(arg)
            if not isinstance(data, dict):
                raise ornis_cloud.CloudError("The JSON argument must be an object.")
            args.update(data)
        elif arg.startswith("--"):
            key, _, raw = arg[2:].partition("=")
            key = key.replace("-", "_")
            if key not in props:
                raise ornis_cloud.CloudError(f"{name} has no option --{key.replace('_', '-')}. « plume help {name} ».")
            if not _ and (i + 1 >= len(rest) or rest[i + 1].startswith("--")):
                if props[key].get("type") != "boolean":
                    raise ornis_cloud.CloudError(f"--{key.replace('_', '-')} needs a value.")
                args[key] = True
            else:
                if not _:
                    i += 1
                    raw = rest[i]
                args[key] = _value(props[key], raw)
        else:
            raise ornis_cloud.CloudError(f"What is « {arg} »? Options are --name value, or one JSON object.")
        i += 1
    return name, args, options


def _via_bridge(name: str, args: dict):
    """The answer of Plume's local MCP bridge (Ornis Code), or None when it is not there."""
    url, token = os.environ.get("ORNIS_CLOUD_URL") or "", os.environ.get("ORNIS_CLOUD_TOKEN") or ""
    if not url or not token:
        return None
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": dict(args, _cwd=os.getcwd())}}).encode()
    req = urllib.request.Request(url, body, {"Authorization": "Bearer " + token, "Content-Type": "application/json",
                                             "Accept": "application/json"}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 127.0.0.1: never a proxy
    try:
        with opener.open(req, timeout=180) as res:
            reply = json.loads(res.read() or b"{}")
    except (urllib.error.URLError, OSError, ValueError):
        return None                                   # Plume closed since: the command signs in itself
    result = (reply or {}).get("result") or {}
    text = "".join(b.get("text", "") for b in result.get("content") or [] if isinstance(b, dict))
    if result.get("isError"):
        raise ornis_cloud.CloudError(text or "error")
    try:
        return json.loads(text)
    except ValueError:
        return {"text": text}


def _terminal_confirm(yes: bool):
    agent = bool(os.environ.get("ORNIS_CLOUD_AGENT"))

    def confirm(what: str, action):
        words = _words()
        if agent:
            raise ornis_cloud.CloudError("This needs the user's confirmation in Ornis's window, which only the "
                                         "ornis-cloud tools can ask: use the tool, or tell the user to do it.")
        if not yes:
            if not sys.stdin.isatty():
                raise ornis_cloud.CloudError(words["script"])
            try:
                answer = input(words["confirm"].format(what)).strip().lower()
            except EOFError:
                answer = ""
            if answer not in words["yes"]:
                raise ornis_cloud.CloudError(words["refused"])
        return action()
    return confirm


def show(value, indent: int = 0) -> list[str]:
    """A readable view of an answer (lists of things one per line, their id first)."""
    pad = "  " * indent
    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines.append(f"{pad}{key}:")
                lines += show(item, indent + 1)
            else:
                lines.append(f"{pad}{key}: {_scalar(item)}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                head = [str(item[k]) for k in ("id", "uid", "n") if item.get(k) is not None][:1]
                title = item.get("title") or item.get("name") or item.get("path") or item.get("message") or ""
                rest = {k: v for k, v in item.items() if k not in ("id", "uid", "n", "title", "name", "message")
                        and not (k == "path" and not item.get("title") and not item.get("name"))}
                simple = {k: v for k, v in rest.items() if not isinstance(v, (dict, list)) or not v}
                extra = "  ".join(f"{k}={_scalar(v)}" for k, v in simple.items())
                lines.append(f"{pad}- {' '.join(head + [str(title)]).strip()}" + (f"   {extra}" if extra else ""))
                for k, v in rest.items():
                    if isinstance(v, (dict, list)) and v:
                        if isinstance(v, list) and all(not isinstance(x, (dict, list)) for x in v):
                            lines.append(f"{pad}    {k}: {', '.join(str(x) for x in v)}")
                        else:
                            lines.append(f"{pad}    {k}:")
                            lines += show(v, indent + 3)
            else:
                lines.append(f"{pad}- {_scalar(item)}")
    else:
        lines.append(pad + _scalar(value))
    return lines


def _scalar(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    if value is None or value == [] or value == {}:
        return "-"
    text = str(value)
    return text if "\n" not in text else "\n    " + text.replace("\n", "\n    ")


def main(argv: list[str] | None = None) -> int:
    argv = [a for a in (sys.argv[1:] if argv is None else argv) if not a.startswith("--ornis-helper=")]
    try:
        name, args, options = parse(argv)
    except (ornis_cloud.CloudError, ValueError) as err:
        sys.stderr.write(f"plume: {err}\n")
        return 2
    if options["help"]:
        sys.stdout.write(tool_help(name) if name in SCHEMAS else usage())
        return 0
    try:
        result = _via_bridge(name, args)
        if result is None:
            result = ornis_cloud.run(name, args, {"cwd": os.getcwd(), "agent": bool(os.environ.get("ORNIS_CLOUD_AGENT"))}
                                     if os.environ.get("ORNIS_CLOUD_AGENT") else None,
                                     _terminal_confirm(options["yes"]))
    except ornis_cloud.CloudError as err:
        sys.stderr.write(f"plume: {err}\n")
        return 1
    except KeyboardInterrupt:
        return 130
    if options["json"] or os.environ.get("ORNIS_CLOUD_AGENT"):
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=None if os.environ.get("ORNIS_CLOUD_AGENT") else 2) + "\n")
    else:
        sys.stdout.write("\n".join(show(result)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
