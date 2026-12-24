"""Links between the things of the account, as macOS links them: a mail, a note, a task or a photo dragged into
a note or onto a task becomes a link with its title, and a click opens it in its own app.

The addresses work beyond Orneos OS when they can: a note or a task is linked by its address in the cloud
(the cloud's Notes and Tasks open it on the web, on a phone), a photo by its file in the cloud (/f/<id>), a mail
by its Message-ID (https://app.orneos.eu/apps/orneos/mail/…: Plume finds it in any mailbox, the cloud's Mail
on the web; orneos://mail/… before December 2026, still read). orneos:// is handled by /usr/libexec/orneos-link (eu.orneos.link.desktop);
the native apps send their own clicks there too, so a cloud address of a note opens in Notes, not the browser.

Dragged or copied, a link travels as MIME (JSON [{url, title, kind}]) beside text/plain (its address).
Pure Python; reading the titles opens the other apps' caches read-only (nothing is written there).
"""
import json
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.parse
from datetime import datetime

import system

MIME = "application/x-orneos-link"
KINDS = ("mail", "note", "task", "photo", "meet")
ICONS = {"mail": "mail", "note": "note", "task": "done", "photo": "image", "meet": "video", "card": "kanban"}
# a note by its address, the one of the Notes app or ours; « ?at=… »: the line it leads to (« Copier le lien de la ligne »)
NOTE_PATH = re.compile(r"^https?://[^/]+(?:/index\.php)?/apps/(?:notes/(?:#/)?note|orneos_notes/n)/(\d+)"
                       r"|^https://notes\.orneos\.eu(?:/index\.php)?/n/(\d+)")
# a task by its address, the one of the Tasks app or ours (« Copier le lien »: /t/<uid>)
_OURS = r"(?:t/([^/?#\s]+)|l/[^/?#\s]+\?(?:[^#\s]*&)?u=([^&#\s]+))"
TASK_PATH = re.compile(r"^https?://[^/]+(?:/index\.php)?/apps/(?:tasks/#/calendars/[^/]+/tasks/([^/?#]+)|orneos_tasks/" + _OURS + ")"
                       r"|^https://tasks\.orneos\.eu(?:/index\.php)?/" + _OURS)
PHOTO_PATH = re.compile(r"^https?://[^/]+(?:/index\.php)?/f/(\d+)$")
# a card of the Kanban (or an older address of Deck): no native app, it opens in the cloud's Kanban
CARD_PATH = re.compile(r"^https?://[^/]+(?:/index\.php)?/apps/(?:kanban/board/\d+/card|deck/(?:#/)?(?:board/\d+/)?card)/(\d+)")
# a conversation of Meet: only our cloud's (another Nextcloud's call opens in the browser)
MEET_PATH = re.compile(r"^https://(?:app\.orneos\.eu|cloud\.bucaille-thommy\.fr)(?:/index\.php)?/call/([a-z0-9]{4,30})"
                       r"(?:[/?#]|$)", re.I)
# a mail by its Message-ID in the cloud (the app orneos sends the browser to it in Mail)
MAIL_BASE = "https://app.orneos.eu/apps/orneos/mail/"
MAIL_PATH = re.compile(r"^https://(?:app\.orneos\.eu|cloud\.bucaille-thommy\.fr)(?:/index\.php)?/apps/orneos/mail/"
                       r"([^\s?#]+)$")
DATA = system.DATA
CACHE = system.CACHE


# ---- addresses ---------------------------------------------------------------------------------------------
def _mail_ref(message_id):
    return urllib.parse.quote(str(message_id).strip().strip("<>"), safe="@.-_")


def mail_url(message_id):
    """A mail by its Message-ID: an https address, opened in Plume here and in the cloud's Mail elsewhere."""
    # a "/" stays as it is: the web server refuses an encoded one (%2F), the cloud's route takes it
    return MAIL_BASE + urllib.parse.quote(str(message_id).strip().strip("<>"), safe="@.-_/")


def note_url(server, rid, key="", line=""):
    """The note in the cloud (its id there), or orneos://note/<key> while it exists only here; line: the words of the line to
    show, as Notes on the web copies them (its own address: the one of the Notes app loses them on the way)."""
    at = "?at=" + urllib.parse.quote(line[:80], safe="") if line else ""
    if not rid:
        return f"orneos://note/{key}{at}"
    return f"{server.rstrip('/')}/apps/{'orneos_notes/n' if line else 'notes/note'}/{int(rid)}{at}"


def note_line(url):
    """The words of the line a link to a note leads to, "" for the whole note."""
    if parse(url)[0] != "note":
        return ""
    return (urllib.parse.parse_qs(urllib.parse.urlsplit(str(url)).query).get("at") or [""])[0]


def task_url(server, href, uid=""):
    """The task in the cloud's Tasks (its list and file), or orneos://task/<uid> before it reached the cloud."""
    parts = [p for p in str(href or "").split("/") if p]
    if server and len(parts) >= 2 and parts[-1].endswith(".ics"):
        return f"{server.rstrip('/')}/apps/tasks/#/calendars/{parts[-2]}/tasks/{parts[-1]}"
    return "orneos://task/" + urllib.parse.quote(uid, safe="@.-_")


def photo_url(server, fileid):
    """A photo by its file in the cloud: Files opens it on the web, Photos here."""
    return f"{server.rstrip('/')}/f/{int(fileid)}"


def meet_url(server, token):
    """A conversation of Meet by its address in the cloud (Talk opens it on the web, Meet here)."""
    return f"{server.rstrip('/')}/call/{token}"


def parse(url):
    """(kind, ref) of a link to a mail, a note or a task: the Message-ID with its <>, a note's cloud id (or
    its key here), a task's file name in the cloud (or its uid). ("", "") for any other address."""
    url = str(url or "").strip()
    if url.startswith("orneos://"):
        kind, _, ref = url[9:].partition("/")
        ref = urllib.parse.unquote(ref.partition("?")[0] if kind == "note" else ref)
        if kind == "mail" and ref:
            return "mail", f"<{ref}>"
        if kind in ("note", "task", "photo", "meet", "call") and ref:
            return kind, ref
        return "", ""
    m = MAIL_PATH.match(url)
    if m:
        return "mail", f"<{urllib.parse.unquote(m.group(1))}>"
    m = NOTE_PATH.match(url)
    if m:
        return "note", m.group(1) or m.group(2)
    m = TASK_PATH.match(url)
    if m:
        return "task", urllib.parse.unquote(next(g for g in m.groups() if g))
    m = PHOTO_PATH.match(url)
    if m:
        return "photo", m.group(1)
    m = CARD_PATH.match(url)
    if m:
        return "card", m.group(1)
    m = MEET_PATH.match(url)
    if m:
        # a link to one message of it (« Copier le lien du message »): "token#id", Meet opens it there
        message = re.search(r"#message_(\d+)", url)
        return "meet", m.group(1).lower() + ("#" + message.group(1) if message else "")
    return "", ""


def is_link(url):
    return parse(url)[0] != ""


# an orneos:// address (or the https address of a mail) written in a text (the notes of a task, an event's description): Tâches and Agenda show it
# as a link with its title and take it out of the text, where it would be an unreadable address
INLINE = re.compile(r"orneos://(?:mail|note|task|photo|meet|call)/[^\s<>\"']+"
                    r"|https://(?:app\.orneos\.eu|cloud\.bucaille-thommy\.fr)(?:/index\.php)?/apps/orneos/mail/[^\s<>\"'?#]+"
                    # a note, a task or a card of the cloud by its address (the description of a Kanban card, Deck's tasks)
                    r"|https://notes\.orneos\.eu/n/\d+(?:\?at=[^\s<>\"']*)?"
                    r"|https://tasks\.orneos\.eu/t/[^\s<>\"'?#]+"
                    r"|https://(?:app\.orneos\.eu|cloud\.bucaille-thommy\.fr)(?:/index\.php)?/apps/(?:(?:notes/note|orneos_notes/n)/\d+(?:\?at=[^\s<>\"']*)?"
                    r"|tasks/#/calendars/[^/\s]+/tasks/[^\s<>\"'?#]+|orneos_tasks/t/[^\s<>\"'?#]+|kanban/board/\d+/card/\d+)")
# the line Plume wrote before it in an event (« Depuis le message « … » »): it goes with the address
_LEAD = re.compile(r"^(?:Depuis le message|From the message|Aus der Nachricht) .{0,300}$")


def split_text(text):
    """(text without its orneos:// addresses, [addresses]) : the lines left empty go, a line that only said where
    the address came from goes with it."""
    found = list(dict.fromkeys(INLINE.findall(str(text or ""))))
    if not found:
        return str(text or ""), []
    lines = str(text).split("\n")
    out = []
    for i, line in enumerate(lines):
        rest = INLINE.sub("", line).strip()
        if not rest and line.strip():
            if out and _LEAD.match(out[-1].strip()):
                out.pop()
            continue
        if _LEAD.match(line.strip()) and i + 1 < len(lines) and INLINE.fullmatch(lines[i + 1].strip() or "-"):
            out.append(line)                   # dropped with the next line
            continue
        out.append(INLINE.sub("", line).rstrip() if INLINE.search(line) else line)
    clean = "\n".join(out)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, found


# ---- opening ------------------------------------------------------------------------------------------------
def _qt_open(url):
    """Through Qt when the caller is a Qt app: Qt asks the compositor for an activation token and hands it to
    xdg-open, then orneos-link, then the app (which passes it on to its running window). Without it, KWin keeps
    an app that is already open (Plume) behind: the click seems to do nothing."""
    if "PySide6.QtGui" not in sys.modules:
        return False
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices, QGuiApplication
    return QGuiApplication.instance() is not None and QDesktopServices.openUrl(QUrl(url))


def open_link(url):
    """In its own app (Plume, Notes, Tâches, Meet); any other address in the browser. True when something opened.
    In Plume, a mail, a note or a task opens in its module of the same window. orneos://call/<token> joins the
    call of a conversation (meeting.join)."""
    kind, ref = parse(url)
    app = {"mail": "mail", "note": "notes", "task": "tasks", "photo": "photos", "meet": "meet", "call": "meet"}.get(kind)
    arg = {"mail": "--message-id=", "meet": "--room=", "call": "--call="}.get(kind, "--show=") + ref
    line = note_line(url)
    args = [arg] + (["--at=" + line] if line else [])
    if app and system.in_process(app):
        return system.launch(app, *args)
    if app and system.has_app(app):
        # always orneos:// here: an https address would go to the browser
        if _qt_open("orneos://mail/" + _mail_ref(ref) if kind == "mail" else f"orneos://{kind}/" + urllib.parse.quote(ref, safe="@.-_")
                    + ("?at=" + urllib.parse.quote(line, safe="") if line else "")):
            return True
        return system.launch(app, *args)
    if kind == "card":
        try:
            import cloud
            cloud.open_url(cloud.cloud_link(urllib.parse.urlsplit(str(url)).path))
            return True
        except Exception:
            pass
    if str(url).startswith(("https://", "http://", "mailto:")):
        system.open_url(str(url))
        return True
    return False


# ---- what a link is called (the caches of Plume, Notes and Tâches, read-only) ---------------------------------
def _query(path, sql, args):
    if not path.exists():
        return None
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
        db.row_factory = sqlite3.Row
        try:
            return db.execute(sql, args).fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return None


def describe(url):
    """{url, kind, title, sub} of a link, its title read where the thing lives; title "" when unknown here."""
    kind, ref = parse(url)
    out = {"url": url, "kind": kind, "title": "", "sub": ""}
    if kind == "mail":
        row = _query(CACHE / "plume.db", "SELECT subject, from_name, from_email FROM messages WHERE message_id = ? "
                                         "ORDER BY date_ts DESC LIMIT 1", (ref,))
        if row is not None:
            out.update(title=row["subject"] or "", sub=row["from_name"] or row["from_email"] or "")
    elif kind == "note":
        sql = "SELECT title, content FROM notes WHERE " + ("rid = ?" if ref.isdigit() else "key = ?")
        row = _query(DATA / "notes.db", sql, (int(ref) if ref.isdigit() else ref,))
        if row is not None:
            first = next((l.strip("# ").strip() for l in (row["content"] or "").split("\n") if l.strip()), "")
            out["title"] = first or row["title"] or ""
    elif kind == "photo" and ref.isdigit():
        row = _query(DATA / "photos.db", "SELECT name FROM photos WHERE fileid = ?", (int(ref),))
        if row is not None:
            out["title"] = row["name"] or ""
    elif kind == "meet":
        row = _query(DATA / "meet.db", "SELECT data FROM rooms WHERE token = ?", (ref.partition("#")[0],))
        if row is not None:
            try:
                out["title"] = str(json.loads(row["data"] or "{}").get("displayName") or "")
            except json.JSONDecodeError:
                pass
    elif kind == "card":
        row = _query(DATA / "tasks.db", "SELECT data FROM tasks WHERE uid = ? LIMIT 1", ("deck-card-" + ref,))
        if row is not None:
            try:
                out["title"] = str(json.loads(row["data"] or "{}").get("title") or "")
            except json.JSONDecodeError:
                pass
    elif kind == "task":
        row = _query(DATA / "tasks.db", "SELECT data FROM tasks WHERE uid = ? OR href LIKE ? LIMIT 1", (ref, "%/" + ref))
        if row is not None:
            try:
                out["title"] = str(json.loads(row["data"] or "{}").get("title") or "")
            except json.JSONDecodeError:
                pass
    return out


def fold(text):
    """Lower case, without accents: « équipe » is found with « equipe », « Échéance » with « eche »."""
    text = str(text or "")
    if text.isascii():
        return text.lower()
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)).lower()


def _has(column, words):
    """The SQL condition « every word is in there », in any order, and its arguments."""
    return " AND ".join([f"instr(fold({column}), ?) > 0"] * len(words)) or "1", tuple(words)


def _rows(path, sql, args):
    if not path.exists():
        return []
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
        db.row_factory = sqlite3.Row
        db.create_function("fold", 1, fold, deterministic=True)
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []


def search(query, server="", kinds=KINDS, limit=8):
    """Things to link, for « Lier à… »: notes, tasks, conversations of Meet and recent mails whose title has the words typed (the
    most recent first when nothing is typed). [{url, kind, title, sub}]."""
    words = fold(query).split()
    out = []
    if "note" in kinds:
        has, args = _has("title || ' ' || content", words)
        for r in _rows(DATA / "notes.db", "SELECT key, rid, title, category FROM notes WHERE deleted = 0 AND "
                                          f"{has} ORDER BY modified DESC LIMIT ?", (*args, limit)):
            out.append({"url": note_url(server, r["rid"], r["key"]), "kind": "note", "title": r["title"], "sub": r["category"]})
    if "task" in kinds:
        found = []
        # the title is inside the JSON (its accents may be escaped): read, then looked at
        for r in _rows(DATA / "tasks.db", "SELECT uid, href, data FROM tasks WHERE deleted = 0 ORDER BY rowid DESC", ()):
            try:
                data = json.loads(r["data"] or "{}")
            except json.JSONDecodeError:
                continue
            title = str(data.get("title") or "")
            if title and not data.get("done") and all(w in fold(title) for w in words):
                found.append({"url": task_url(server, r["href"], r["uid"]), "kind": "task", "title": title, "sub": ""})
                if len(found) >= limit:
                    break
        out += found
    if "meet" in kinds and server:
        found = []
        for r in _rows(DATA / "meet.db", "SELECT token, data FROM rooms ORDER BY activity DESC LIMIT 200", ()):
            try:
                data = json.loads(r["data"] or "{}")
            except json.JSONDecodeError:
                continue
            title = str(data.get("displayName") or "")
            if title and int(data.get("type") or 0) != 4 and all(w in fold(title) for w in words):
                found.append({"url": meet_url(server, r["token"]), "kind": "meet", "title": title, "sub": ""})
        out += found[:limit]
    if "mail" in kinds:
        seen = set()
        has, args = _has("subject || ' ' || from_name || ' ' || from_email", words)
        for r in _rows(CACHE / "plume.db", "SELECT message_id, subject, from_name, from_email FROM messages WHERE "
                                           f"message_id <> '' AND {has} ORDER BY date_ts DESC LIMIT ?", (*args, limit * 2)):
            if r["message_id"] in seen:
                continue
            seen.add(r["message_id"])
            out.append({"url": mail_url(r["message_id"]), "kind": "mail", "title": r["subject"] or "",
                        "sub": r["from_name"] or r["from_email"] or ""})
            if len(seen) >= limit:
                break
    return out


def _first_email(value):
    """The first address of a card: the column is a JSON list."""
    try:
        listed = json.loads(value or "[]")
    except json.JSONDecodeError:
        listed = str(value or "").split(",")
    for e in listed if isinstance(listed, list) else []:
        e = str(e.get("value") or "") if isinstance(e, dict) else str(e)
        if "@" in e:
            return e.strip()
    return ""


def search_all(query, server="", limit=4, nearest=None):
    """Unified fast search across all local app caches for Ctrl+K: mails, notes, tasks, events, contacts,
    Meet rooms, and password entry titles (never secrets). [{kind, ref, url, title, sub}].
    nearest(ics): the occurrence of an event to show, the next one ({start, rid, allDay})."""
    words = fold(query).split()
    if not words:
        return []
    out = []
    # Events (upcoming first, then recent)
    has, args = _has("e.title", words)
    now = time.time()
    found = []
    for r in _rows(CACHE / "plume.db",
                   "SELECT e.id, e.title, e.start_ts, e.recurring, e.ics FROM events e JOIN collections c ON c.id = e.collection_id "
                   f"WHERE c.enabled = 1 AND {has} ORDER BY e.recurring DESC, ABS(e.start_ts - ?) LIMIT 40", (*args, int(now))):
        start = datetime.fromtimestamp(r["start_ts"])
        item = nearest(r["ics"]) if nearest else None
        if item:                               # a weekly meeting: its next one, not the first of the series
            start = datetime.fromisoformat(item["start"][:19])
        year = "/%Y" if start.year != datetime.now().year else ""
        found.append((start.timestamp(), {
            "kind": "event", "ref": f"{r['id']}|{start:%Y-%m-%dT%H:%M}|{item['rid'] if item else ''}", "url": "",
            "title": r["title"] or "", "sub": start.strftime("%d/%m" + year + ("" if item and item["allDay"] else " %H:%M"))}))
    found.sort(key=lambda f: (f[0] < now - 3600, abs(f[0] - now)))
    out += [item for _, item in found[:limit]]
    # Contacts
    has, args = _has("name || ' ' || emails || ' ' || org", words)
    for r in _rows(CACHE / "plume.db",
                   f"SELECT id, name, emails, org FROM contacts WHERE {has} "
                   "ORDER BY sort_key ASC LIMIT ?", (*args, limit)):
        email = _first_email(r["emails"])
        out.append({"kind": "contact", "ref": str(r["id"]), "url": "",
                    "title": r["name"] or email, "sub": email or r["org"] or ""})
    # Mails, Notes, Tasks, Meet via existing search()
    for item in search(query, server, kinds=("mail", "note", "task", "meet"), limit=limit):
        kind = item["kind"]
        ref = parse(item["url"])[1]
        out.append({"kind": kind, "ref": ref, "url": item["url"], "title": item["title"], "sub": item["sub"]})
    # Passwords (names & urls only — never secrets)
    has, args = _has("label || ' ' || url", words)
    for r in _rows(DATA / "passwords.db",
                   f"SELECT id, label, url FROM passwords WHERE deleted = 0 AND {has} "
                   "ORDER BY label ASC LIMIT ?", (*args, limit)):
        out.append({"kind": "password", "ref": str(r["id"]), "url": "", "title": r["label"] or r["url"] or "", "sub": r["url"] or ""})
    return out


# ---- dragging and copying ------------------------------------------------------------------------------------
def encode(items):
    """The MIME payload of links being dragged or copied: [{url, title, kind}]."""
    return json.dumps([{"url": i["url"], "title": i.get("title") or "", "kind": i.get("kind") or parse(i["url"])[0]}
                       for i in items if i.get("url")], ensure_ascii=False)


def decode(payload):
    """Links from a MIME payload (or a plain address that is one); [] when there are none."""
    text = payload.decode("utf-8", "replace") if isinstance(payload, (bytes, bytearray)) else str(payload or "")
    text = text.strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            items = json.loads(text)
        except json.JSONDecodeError:
            return []
        return [{"url": str(i["url"]), "title": str(i.get("title") or ""), "kind": str(i.get("kind") or parse(i["url"])[0])}
                for i in items if isinstance(i, dict) and i.get("url")]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines and all(is_link(l) for l in lines):
        return [dict(describe(l)) for l in lines]
    return []


def markdown(item):
    """A link written in a note: [title](address), its brackets escaped."""
    title = (item.get("title") or "").replace("[", "(").replace("]", ")").strip() or item["url"]
    return f"[{title}]({item['url']})"
