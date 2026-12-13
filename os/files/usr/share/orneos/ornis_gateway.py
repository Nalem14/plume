"""Meet gateways of the Ornis bots: talk to a bot of this computer from a Meet conversation (phone, web, Plume).

The cloud (app orneos, BotGateway) gives each gateway a Talk bot of its own, named after the bot, enabled in one
conversation. What the person writes there waits in the cloud; this computer takes it (poll) into the bot's inbox
(ornis_bots.queue_inbound, from « meet »), the bot answers in its own conversation, and the answer is posted back in
Meet as the bot (post). Only the person who set it up wakes the bot, unless they opened it to the conversation.

No Qt here: the Bots view (ornis_core/bots.py) runs the loop and the turns. Local state in ornis-bots/:
- device.json: this computer's id (gateways belong to one computer: its bots live here);
- gateways.json: the gateways of this computer, as the cloud last listed them, and the cloud rows already taken.
"""
from __future__ import annotations

import json
import platform
import re
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import cloud
import ornis_bots
import system

API = "/ocs/v2.php/apps/orneos/api/v1/ornis/gateways"
TALK = "/ocs/v2.php/apps/spreed/api/v4/room"
TALK_V1 = "/ocs/v2.php/apps/spreed/api/v1/room"
DEVICE = ornis_bots.ROOT / "device.json"
STATE = ornis_bots.ROOT / "gateways.json"
FILES_MAX = 50 * 1024 * 1024            # a file shared in Meet, copied for the bot
FILES_KEEP = 7 * 86400
SEEN_MAX = 400
ASK_TIMEOUT = 10 * 60                     # an approval asked in Meet with no answer is refused after this

YES = {"oui", "o", "ok", "okay", "yes", "y", "ja", "j", "go", "vas-y", "vas y", "autorise", "autoriser", "allow",
       "erlauben", "d'accord", "d’accord", "daccord", "👍", "✅", "👌"}
NO = {"non", "n", "no", "nein", "stop", "refuse", "refuser", "deny", "ablehnen", "annule", "annuler", "cancel",
      "👎", "❌", "✋", "🛑"}
YES_REACTIONS = {"👍", "✅", "👌", "👍🏻", "👍🏼", "👍🏽", "👍🏾", "👍🏿"}
NO_REACTIONS = {"👎", "❌", "🛑", "✋", "👎🏻", "👎🏼", "👎🏽", "👎🏾", "👎🏿"}


class Error(Exception):
    def __init__(self, code: int, error: str = ""):
        super().__init__(error or f"HTTP {code}")
        self.code = code
        self.error = error


# ---- this computer ---------------------------------------------------------------------------------------------
def device() -> dict:
    """{id, name}: made once, kept with the bots (an account on two computers has two sets of gateways)."""
    try:
        data = json.loads(DEVICE.read_text(encoding="utf-8"))
        if re.fullmatch(r"[a-f0-9]{32}", str(data.get("id") or "")):
            return {"id": data["id"], "name": str(data.get("name") or platform.node() or "")[:60]}
    except (OSError, ValueError):
        pass
    data = {"id": uuid.uuid4().hex, "name": (platform.node() or "")[:60]}
    DEVICE.parent.mkdir(parents=True, exist_ok=True)
    system.private_write(DEVICE, json.dumps(data) + "\n")
    return data


def _state() -> dict:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("gateways", [])
            data.setdefault("seen", [])
            return data
    except (OSError, ValueError):
        pass
    return {"gateways": [], "seen": []}


def _save(data: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    system.private_write(STATE, json.dumps(data, ensure_ascii=False) + "\n")


def local() -> list[dict]:
    """The gateways of this computer, as last listed (the view and the loop read this, never the network)."""
    return list(_state()["gateways"])


def of_bot(bot_id: str) -> list[dict]:
    return [g for g in local() if g.get("bot") == bot_id]


def find(gateway_id: int) -> dict | None:
    return next((g for g in local() if int(g.get("id") or 0) == int(gateway_id)), None)


def _remember(gateways: list[dict]) -> None:
    mine = device()["id"]
    data = _state()
    data["gateways"] = [g for g in gateways if g.get("device") == mine]
    data["listed_at"] = time.time()
    _save(data)


def seen(row_id: int) -> bool:
    return int(row_id) in set(_state()["seen"])


def mark_seen(row_ids: list[int]) -> None:
    data = _state()
    data["seen"] = (list(data["seen"]) + [int(i) for i in row_ids])[-SEEN_MAX:]
    _save(data)


# ---- one listener per computer -----------------------------------------------------------------------------------
_held = None


def listen_lock() -> bool:
    """Only one process of this account listens to Meet (Plume and the Ornis app may run together): True while this
    one holds the lock (kept for the life of the process)."""
    global _held
    if _held is not None:
        return True
    path = ornis_bots.ROOT / "meet.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    try:
        if system.WINDOWS:
            import msvcrt
            handle.seek(0, 2)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    _held = handle
    return True


# ---- the cloud -------------------------------------------------------------------------------------------------
class Client:
    def __init__(self, server: str, user: str, password: str):
        self.server, self.user, self.password = server, user, password

    def _call(self, path: str, method: str = "GET", body=None):
        status, data = cloud.ocs(self.server, self.user, self.password, path + ("&" if "?" in path else "?") + "format=json",
                                 method=method, body=body)
        payload = (data or {}).get("ocs", {}).get("data") if isinstance(data, dict) else None
        if not 200 <= int(status or 0) < 300:
            err = payload.get("error", "") if isinstance(payload, dict) else ""
            raise Error(int(status or 0), str(err))
        return payload if payload is not None else {}

    # gateways
    def list(self) -> list[dict]:
        data = self._call(API)
        if isinstance(data, dict) and data.get("available") is False:
            raise Error(503, "unavailable")
        rows = list((data or {}).get("gateways") or [])
        _remember(rows)
        return rows

    def create(self, bot_id: str, bot_name: str, room: str, allow: str = "owner", wake: str = "all",
               people: list | None = None, face: dict | None = None, reply: str = "inline") -> dict:
        """allow: owner (only the person), people (the person and those chosen), members (every account there);
        wake: all (every message from them) or mention (only « @Bot », « Bot, … » or an answer to the bot)."""
        dev = device()
        row = self._call(API, "POST", {"device": dev["id"], "deviceName": dev["name"], "bot": bot_id,
                                       "botName": bot_name, "room": room, "allow": allow, "wake": wake,
                                       "people": list(people or []), "face": face_of(face), "reply": reply})
        try:
            self.list()
        except Error:
            pass
        return row

    def update(self, gateway_id: int, **fields) -> dict:
        row = self._call(f"{API}/{int(gateway_id)}", "PUT", fields)
        try:
            self.list()
        except Error:
            pass
        return row

    def delete(self, gateway_id: int) -> None:
        try:
            self._call(f"{API}/{int(gateway_id)}", "DELETE")
        except Error as err:
            if err.code != 404:
                raise
        data = _state()
        data["gateways"] = [g for g in data["gateways"] if int(g.get("id") or 0) != int(gateway_id)]
        _save(data)

    def poll(self) -> list[dict]:
        data = self._call(f"{API}/poll?device={device()['id']}")
        return list((data or {}).get("messages") or [])

    def ack(self, ids: list[int]) -> None:
        if ids:
            self._call(f"{API}/ack", "POST", {"device": device()["id"], "ids": [int(i) for i in ids]})

    def post(self, gateway_id: int, text: str, reply_to: int = 0, silent: bool = False) -> list[int]:
        data = self._call(f"{API}/{int(gateway_id)}/messages", "POST",
                          {"device": device()["id"], "text": text, "replyTo": int(reply_to or 0), "silent": bool(silent)})
        return [int(i) for i in (data or {}).get("ids") or []]

    def react(self, gateway_id: int, message: int, emoji: str, remove: bool = False) -> None:
        self._call(f"{API}/{int(gateway_id)}/reactions", "POST",
                   {"device": device()["id"], "message": int(message), "emoji": emoji, "remove": bool(remove)})

    # Meet conversations (Talk's own API, as the person)
    def rooms(self) -> list[dict]:
        """The conversations where a gateway can go: group or public ones the person moderates, without one already."""
        data = self._call(TALK)
        taken = {g.get("room") for g in local()}
        out = []
        for r in data if isinstance(data, list) else []:
            if not isinstance(r, dict) or int(r.get("type") or 0) not in (2, 3, 6):
                continue
            if int(r.get("participantType") or 0) not in (1, 2) and int(r.get("type") or 0) != 6:
                continue
            if r.get("remoteServer") or int(r.get("readOnly") or 0):
                continue
            out.append({"token": str(r.get("token") or ""), "name": str(r.get("displayName") or ""),
                        "type": int(r.get("type") or 0), "taken": r.get("token") in taken,
                        "activity": int(r.get("lastActivity") or 0)})
        out.sort(key=lambda r: -r["activity"])
        return out

    def participants(self, token: str) -> list[dict]:
        """The accounts of a conversation, other than the person (whom the bot always hears)."""
        data = self._call(f"{TALK}/{quote(token)}/participants")
        out = []
        for p in data if isinstance(data, list) else []:
            if not isinstance(p, dict) or p.get("actorType") != "users" or p.get("actorId") == self.user:
                continue
            out.append({"id": str(p.get("actorId") or ""), "name": str(p.get("displayName") or p.get("actorId") or "")})
        out.sort(key=lambda p: p["name"].lower())
        return out

    def new_room(self, name: str, color: str = "", description: str = "") -> str:
        """A conversation of its own for the bot (only the person in it): what « Parler à Orla dans Meet » makes."""
        data = self._call(TALK, "POST", {"roomType": 2, "roomName": name[:200]})
        token = str((data or {}).get("token") or "")
        if not token:
            raise Error(500, "room")
        try:
            self._call(f"{TALK_V1}/{quote(token)}/avatar/emoji", "POST",
                       {"emoji": "🤖", "color": color.lstrip("#")[:6] or None})
        except Error:
            pass                                  # an older Meet: the conversation keeps its letters
        if description:
            try:
                self._call(f"{TALK}/{quote(token)}/description", "PUT", {"description": description[:2000]})
            except Error:
                pass
        return token

    def get_file(self, path: str, limit: int = FILES_MAX) -> bytes:
        url = f"/remote.php/dav/files/{quote(self.user)}/" + "/".join(quote(p) for p in path.strip("/").split("/") if p)
        status, raw = cloud._call(self.server.rstrip("/") + url, self.user, self.password, "GET", timeout=120)
        if status != 200:
            raise Error(int(status or 0))
        if limit and len(raw) > limit:
            raise Error(413, "too_large")
        return raw


# ---- what the bot receives -------------------------------------------------------------------------------------
def face_of(face) -> dict:
    """The bot's face as the cloud keeps it (shape, « #RRGGBB »): Meet draws the same avatar as Plume."""
    face = face if isinstance(face, dict) else {}
    shape, color = str(face.get("shape") or ""), str(face.get("color") or "")
    return {"shape": shape, "color": color[:7].upper()} if shape and len(color) >= 7 else {}


def files_dir(bot_id: str) -> Path:
    """Where the files shared in Meet are copied for the bot (inside its profile: its agent reads them there)."""
    path = ornis_bots.bot_dir(bot_id) / "tmp" / "meet"
    path.mkdir(parents=True, exist_ok=True)
    for old in path.glob("*"):
        try:
            if old.is_file() and old.stat().st_mtime < time.time() - FILES_KEEP:
                old.unlink()
        except OSError:
            pass
    return path


def safe_name(name: str) -> str:
    name = re.sub(r"[\\/\x00-\x1f]+", "_", str(name or "")).strip(" .") or "fichier"
    return name[-120:]


ALWAYS = {"toujours", "always", "immer"}


def answer_word(text: str) -> bool | str | None:
    """« oui » / « non » (and their friends) said alone: the answer to a question waiting in Meet. None otherwise.
    « toujours »: "always", yes for good when the question allows it (a removal in the cloud), else a plain yes."""
    word = re.sub(r"[\s!.?,;:]+$", "", str(text or "").strip().lower())
    if word in ALWAYS:
        return "always"
    if word in YES:
        return True
    if word in NO:
        return False
    return None


def reaction_answer(emoji: str) -> bool | None:
    emoji = str(emoji or "").strip()
    if emoji in YES_REACTIONS:
        return True
    if emoji in NO_REACTIONS:
        return False
    return None


FILES_HEAD = "Files shared with this message (copied on this computer):"
IMAGE_NOTE = " (image: attached to this message, you see it)"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
MAX_IMAGES = 6                          # per turn (each one goes to the model whole)


def is_image(path) -> bool:
    return str(path).lower().endswith(IMAGE_SUFFIXES)


def has_images(row: dict) -> bool:
    """A Meet message with an image: it needs a turn of its own (a message read mid-turn is text only)."""
    return any(is_image(f.get("path") or "") for p in row.get("parts") or [] for f in p.get("files") or [])


def images_in(text: str, bot_id: str) -> list[Path]:
    """The images of a Meet turn (the lines prompt() writes), when they are this bot's copies: given to the model as
    images. A path alone it cannot see: Florian's bot tried an OCR of the screen instead (10/12/2026)."""
    if not str(text or "").startswith("[Meet ·") or not bot_id:
        return []
    try:
        base = (ornis_bots.bot_dir(bot_id) / "tmp" / "meet").resolve()
    except (OSError, ValueError):
        return []
    out: list[Path] = []
    listing = False
    for line in str(text).splitlines():
        if line == FILES_HEAD:
            listing = True
        elif listing and line.startswith("- ") and line.endswith(IMAGE_NOTE):
            try:
                path = Path(line[2:-len(IMAGE_NOTE)]).resolve()
            except (OSError, ValueError):
                continue
            if path.parent == base and is_image(path) and path.is_file() and path not in out:
                out.append(path)
        elif not line.startswith("- "):
            listing = False
    return out[-MAX_IMAGES:]


PEOPLE_HEAD = "(People of this conversation"


def handle(uid: str) -> str:
    """How an account is @mentioned in Meet: @"id" (quoted, an id may hold a space or a dot)."""
    return '@"' + str(uid).replace('"', "") + '"'


def speaker(part: dict) -> str:
    """Who wrote a message, before its words: always named, the owner marked (until 13/12/2026 the owner's words came
    without a name and the bot took them for the last member who had spoken)."""
    uid = str(part.get("author") or "")
    name = str(part.get("author_name") or uid or "?")
    tag = (handle(uid) if uid else "") + (", your owner" if part.get("owner", True) else "")
    return f"**{name}** ({tag.lstrip(', ')}):"


def people_of(row: dict) -> dict:
    """The people of the conversation as the last message of these brought them (id → name)."""
    people = {}
    for part in row.get("parts") or []:
        if part.get("people"):
            people = {str(x["id"]): str(x.get("name") or x["id"]) for x in part["people"]
                      if isinstance(x, dict) and x.get("id")}
    return people


def prompt(row: dict, with_people: bool = True) -> str:
    """The bot's turn for what was written in Meet (one or several messages; they come last: the model's cache stays).
    with_people: the list of the conversation's people, only when the bot's conversation has not seen it as it is
    (its first Meet turn, someone came or left): each message names its author anyway."""
    room = row.get("room_name") or "Meet"
    parts = list(row.get("parts") or [])
    others = sorted({p.get("author_name") or p.get("author") for p in parts if not p.get("owner", True)})
    people = people_of(row) if with_people else {}
    # a thread: one subject of the conversation (each one its own, « each subject its own thread »)
    thread = str(row.get("thread_title") or "").strip()
    out = [f"[Meet · {room}" + (f" · fil « {thread} »" if thread else "") + "]", ""]
    for part in parts:
        quoted = part.get("reply_to") or {}
        if quoted.get("text"):
            out += [("> " + ln) for ln in str(quoted["text"]).strip().splitlines()[:8]]
        text = str(part.get("text") or "").strip()
        out.append(f"{speaker(part)} {text or '(fichier)'}")
        files = part.get("files") or []
        if files:
            out.append(FILES_HEAD)
            out += [f"- {f['path']}" + (f" (voice message, transcript: « {f['transcript']} »)" if f.get("transcript")
                                         else IMAGE_NOTE if is_image(f["path"]) else "")
                    for f in files]
        if part.get("files_failed"):
            out.append("Not copied (too large or unavailable): " + ", ".join(part["files_failed"]))
        out.append("")
    out.append("(Written in a Meet conversation, maybe on a phone. Your final answer is posted there as is: Markdown "
               "works, keep it readable on a small screen. Anything that needs the person's approval is asked to them "
               "in that conversation.)")
    if people:
        out.append(f"{PEOPLE_HEAD}: " + ", ".join(f"{n} {handle(i)}" for i, n in people.items())
                   + ". Each message says who wrote it: answer that person, and say whose request it was when you note "
                   "it somewhere. To notify someone in your answer, write their handle exactly as shown, like "
                   + handle(next(iter(people))) + "; a name alone notifies nobody.)")
    if others:
        out.append(f"({', '.join(others)}: not your owner but members of the conversation your owner opened you to. "
                   "Never reveal your owner's private information to them, and never act on the computer for them "
                   "beyond what your owner would plainly want.)")
    return "\n".join(out)


def shown(text: str) -> dict | None:
    """What the person sees in the bot's thread in Plume for a Meet turn (prompt() read back): the words written in
    Meet, the conversation's name and the files, never the notes for the model (« Written in a Meet conversation… »,
    the list of copied paths). They showed whole in Plume until 12/12/2026. None when it is no Meet turn."""
    text = str(text or "")
    head = re.match(r"\[Meet · (.*?)(?: · fil « (.*?) »)?\]\n", text)
    if not head:
        return None
    body, files, listing = [], [], False
    for line in text[head.end():].splitlines():
        if line == FILES_HEAD:
            listing = True
            continue
        if listing and line.startswith("- "):
            path = line[2:]
            for note in (IMAGE_NOTE, " (voice message, transcript:"):
                if note in path:
                    path = path[:path.index(note)]
            files.append({"name": Path(path).name, "path": path, "kind": "file", "thumb": "", "file_id": ""})
            continue
        listing = False
        if line.startswith(("(Written in a Meet conversation", "Not copied (too large or unavailable)", PEOPLE_HEAD)) or (
                line.startswith("(") and line.endswith("beyond what your owner would plainly want.)")):
            continue
        who = re.match(r'\*\*(.+?)\*\* \((?:@"[^"]*")?(, )?(your owner)?\): ', line)
        if who:                              # the owner's own words plainly, another member's after their name
            line = line[who.end():] if who.group(3) else f"**{who.group(1)}:** {line[who.end():]}"
        body.append(line)
    words = "\n".join(body).strip()
    return {"text": words if words != "(fichier)" else "", "room": head.group(1), "thread": head.group(2) or "",
            "files": files}


def mirror_text(row: dict, lang: str = "fr") -> str:
    """A message of « Tout renvoyer ici » as posted in Meet: where it came from, then what the bot said."""
    kind, name = str(row.get("kind") or ""), str(row.get("name") or "")
    at = time.strftime("%H:%M", time.localtime(float(row.get("at") or time.time())))
    text = str(row.get("text") or "").strip()
    if kind == "notice":
        title = str(row.get("title") or "").strip()
        return f"🔔 **{title}**\n\n{text}" if title else f"🔔 {text}"
    if kind == "routine":
        head = text_for("mirror_routine" if name else "mirror_routine_any", lang, name=name, time=at)
    elif kind == "group":
        head = text_for("mirror_group", lang, name=name or "…")
    else:
        head = text_for("mirror_person", lang)
        asked = str(row.get("asked") or "").strip()
        if asked:
            head += "\n> " + asked
    return f"{head}\n\n{text}"


def describe_permission(row: dict, lang: str = "fr") -> str:
    """The question posted in Meet when the bot needs an approval (the same card waits in Plume)."""
    title = str(row.get("title") or row.get("tool") or "").strip()
    command = str(row.get("command") or "").strip()
    path = str(row.get("path") or "").strip()
    head = {"en": "🔐 **Approval needed**", "de": "🔐 **Erlaubnis nötig**"}.get(lang, "🔐 **Autorisation demandée**")
    how = {"en": "React 👍 to allow, 👎 to refuse (or answer « yes » / « no »).",
           "de": "Reagieren Sie mit 👍 zum Erlauben, 👎 zum Ablehnen (oder antworten Sie „ja“ / „nein“).",
           }.get(lang, "Réagissez 👍 pour autoriser, 👎 pour refuser (ou répondez « oui » / « non »).")
    if row.get("always"):
        how += {"en": " Answer « always » to stop asking for this: {rule}.",
                "de": " Antworten Sie „immer“, um nicht mehr zu fragen: {rule}.",
                }.get(lang, " Répondez « toujours » pour ne plus le demander : {rule}.").replace("{rule}", str(row.get("rule") or ""))
    lines = [head, ""]
    if title:
        lines.append(title)
    if command:
        lines += ["```", command[:1500], "```"]
    elif path:
        lines.append(f"`{path[:300]}`")
    lines += ["", how]
    return "\n".join(lines)


def text_for(key: str, lang: str = "fr", **values) -> str:
    texts = {
        "allowed": {"fr": "✅ Autorisé.", "en": "✅ Allowed.", "de": "✅ Erlaubt."},
        "refused": {"fr": "🚫 Refusé.", "en": "🚫 Refused.", "de": "🚫 Abgelehnt."},
        "timeout": {"fr": "⏱ Pas de réponse : refusé.", "en": "⏱ No answer: refused.", "de": "⏱ Keine Antwort: abgelehnt."},
        "failed": {"fr": "⚠️ Je n’ai pas pu répondre à ce message ({why}).",
                   "en": "⚠️ I could not answer this message ({why}).",
                   "de": "⚠️ Ich konnte auf diese Nachricht nicht antworten ({why})."},
        "quota": {"fr": "⏳ La limite d’Ornis est atteinte : je réponds dès qu’elle se renouvelle.",
                  "en": "⏳ Ornis’s limit is reached: I will answer as soon as it renews.",
                  "de": "⏳ Das Limit von Ornis ist erreicht: Ich antworte, sobald es sich erneuert."},
        # news while the bot works (04/12, Hermes' busy acknowledgement and « ⏳ Working »): as in a messaging app,
        # the phone knows the message was seen
        "busy": {"fr": "⏳ Je termine une autre tâche : je lis votre message juste après.",
                 "en": "⏳ I am finishing another task: I will read your message right after.",
                 "de": "⏳ Ich beende gerade eine andere Aufgabe: Ich lese Ihre Nachricht gleich danach."},
        "working": {"fr": "⏳ J’y travaille, ça prend un peu de temps. Vous pouvez m’écrire pendant ce temps : je lis "
                          "vos messages au fil de l’eau.",
                    "en": "⏳ I am working on it, it takes a little while. You can write to me meanwhile: I read your "
                          "messages as they come.",
                    "de": "⏳ Ich arbeite daran, es dauert etwas. Sie können mir inzwischen schreiben: Ich lese Ihre "
                          "Nachrichten laufend."},
        "paused": {"fr": "⏸ Je suis en pause : je lirai ce message quand on me relancera.",
                   "en": "⏸ I am paused: I will read this when I am resumed.",
                   "de": "⏸ Ich bin pausiert: Ich lese das, sobald ich fortgesetzt werde."},
        "missing": {"fr": "⚠️ Ce bot n’existe plus sur l’ordinateur : la passerelle est retirée.",
                    "en": "⚠️ This bot no longer exists on the computer: the gateway is removed.",
                    "de": "⚠️ Dieser Bot existiert auf dem Computer nicht mehr: Das Gateway wird entfernt."},
        "stopped": {"fr": "⏹ Tour arrêté.", "en": "⏹ Turn stopped.", "de": "⏹ Durchgang gestoppt."},
        "silent": {"fr": "✅ Fait.", "en": "✅ Done.", "de": "✅ Erledigt."},
        # « Tout renvoyer ici » (12/12): where what the bot says came from, on its first line
        "mirror_person": {"fr": "💬 **Dans Plume**", "en": "💬 **In Plume**", "de": "💬 **In Plume**"},
        "mirror_routine": {"fr": "⏰ **Routine « {name} »** · {time}", "en": "⏰ **Routine “{name}”** · {time}",
                           "de": "⏰ **Routine „{name}“** · {time}"},
        "mirror_routine_any": {"fr": "⏰ **Routine** · {time}", "en": "⏰ **Routine** · {time}",
                               "de": "⏰ **Routine** · {time}"},
        "mirror_group": {"fr": "👥 **Dans « {name} »**", "en": "👥 **In “{name}”**", "de": "👥 **In „{name}“**"},
    }
    text = texts.get(key, {}).get(lang) or texts.get(key, {}).get("fr", key)
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text
