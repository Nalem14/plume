"""Around a message of Courrier: what Plume already knows of someone (the last messages with them, their documents, the
meetings to come), a document filed in the Drive, a note or a Kanban card from a passage (the browser's inbox-person.js,
inbox-filing.js and inbox-passage.js). No AI here. The messages come from the mailboxes' cache on this computer, those of
external boxes too: nothing of them leaves it, and the folders used for their senders are remembered here only. The rules
(who an event is with, which folder to propose) are the shared ones, in the screen (qml/mail/mail-ornis-core.js).
"""
import json
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal, Slot

import cloud
from plume_core import cloudmail, mime
from plume_core.app import initials
from plume_core.mailwaiting import ORNEOS
from plume_core.store import fold

CLOSED = (".ics", ".p7s", ".asc", ".vcf")     # parts of a message, not documents
SENDERS = 300


def _dav(account, path):
    return f"{account[0].rstrip('/')}/remote.php/dav/files/{urllib.parse.quote(account[1], safe='')}/{urllib.parse.quote(path.strip('/'), safe='/')}"


def _props(account, path, depth):
    """(status, [(path, is a folder, writable, size)]) of a folder of the Drive and, with depth 1, what it holds"""
    body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><d:resourcetype/>'
            "<d:getcontentlength/><oc:permissions/></d:prop></d:propfind>")
    status, raw = cloud.dav(*account, _dav(account, path), "PROPFIND", body, depth=str(depth))
    if status != 207:
        return status, []
    out, root = [], f"/files/{urllib.parse.quote(account[1], safe='')}"
    for r in ET.fromstring(raw).iter("{DAV:}response"):
        href = r.findtext("{DAV:}href") or ""
        # the server may write the name of the person another way than we do (%40, @)
        at = urllib.parse.unquote(href).split(urllib.parse.unquote(root), 1)
        if len(at) != 2:
            continue
        size = next(r.iter("{DAV:}getcontentlength"), None)
        rights = next(r.iter("{http://owncloud.org/ns}permissions"), None)
        folder = next(r.iter("{DAV:}collection"), None) is not None
        out.append(("/" + at[1].strip("/"), folder, rights is None or "C" in (rights.text or ""), int((size.text if size is not None else "") or 0)))
    return status, out


class Around(QObject):
    documentsFound = Signal(int, "QVariantList")   # request, [{id, index, name, size, type, at, mid, subject, box, from}]
    folderFound = Signal(int, str)                 # request, the folder last used for this sender ("": none)
    foldersRead = Signal(int, "QVariantMap")       # request, {ok, folders: [name], writable}
    filed = Signal(int, "QVariantMap")             # request, {done: [index], left: [index], why}
    made = Signal(int, "QVariantMap")              # request, {ok, …}: a note, a card, the boards, the columns

    def __init__(self, engine, store, mail, agenda):
        super().__init__(engine)
        self._engine, self._store, self._mail, self._agenda = engine, store, mail, agenda

    def _account(self):
        return self._engine._plume.account()

    @Slot(str, str, result="QVariantMap")
    def face(self, name, email):
        """Their initials and their colour, as in the list"""
        return {"initials": initials(name or email or "?"), "tint": zlib.crc32((email or name or "").encode()) % 4}

    # ---- someone ---------------------------------------------------------------------------------------------------
    @Slot(str, int, result="QVariantList")
    @Slot(str, int, bool, result="QVariantList")
    def exchanges(self, email, limit, files=False):
        """The last messages with this address, the latest first: [{id, mid, at, subject, preview, sent, sealed, box}];
        files: only those received with a document. What is in the bin or in the spam says nothing of someone."""
        email = str(email or "").strip().lower()
        if "@" not in email:
            return []
        hidden, seen, out = self._mail._hidden, set(), []
        way = ("lower(m.from_email) = ? AND f.role != 'sent' AND m.attachments = 1" if files else
               "(lower(m.from_email) = ? AND f.role != 'sent' OR f.role = 'sent' AND instr(lower(m.recipients), ?) > 0)")
        for r in self._store.query(
                "SELECT m.id, m.message_id, m.date_ts, m.subject, m.preview, m.recipients, m.from_name, m.size, m.attachments, f.role, f.box FROM messages m "
                f"JOIN mail_folders f ON f.id = m.folder_id WHERE f.role NOT IN ('trash', 'junk', 'drafts') AND {way} "
                "ORDER BY m.date_ts DESC LIMIT 200", (email,) if files else (email, email)):
            sent = r["role"] == "sent"
            if r["id"] in hidden or sent and email not in self._to(r["recipients"]):
                continue
            mid = cloudmail.bare(r["message_id"]).lower() or f"#{r['id']}"
            if mid in seen:                 # the same message in two folders: once
                continue
            seen.add(mid)
            out.append({"id": r["id"], "mid": cloudmail.bare(r["message_id"]), "at": r["date_ts"], "subject": r["subject"], "name": "" if sent else r["from_name"],
                        "preview": r["preview"][:200], "sent": sent, "sealed": "BEGIN PGP MESSAGE" in r["preview"], "box": r["box"],
                        "size": r["size"] or 0, "files": bool(r["attachments"])})
            if len(out) >= limit:
                break
        return out

    @staticmethod
    def _to(recipients):
        try:
            return {str(a.get("email") or "").lower() for a in json.loads(recipients or "[]") if isinstance(a, dict)}
        except ValueError:
            return set()

    @Slot("QVariantList", int, result=int)
    def documents(self, ids, most):
        """The documents of these messages (theirs, the latest first): documentsFound"""
        request, ids = self._engine._number(), [int(i) for i in ids][:3]
        rows = {i: self._mail._message(i) for i in ids}

        def loaded(raws):
            def work():
                out = []
                for i in ids:
                    if i in raws and rows[i] is not None:
                        r = rows[i]
                        of = {"id": i, "at": r["date_ts"], "mid": cloudmail.bare(r["message_id"]), "subject": r["subject"], "box": r["box"],
                              "from": {"label": r["from_name"] or r["from_email"], "email": r["from_email"]}}
                        out += [{**of, "index": a["index"], "name": a["name"], "size": a["size"], "type": a["type"]}
                                for a in mime.read(raws[i]).get("attachments") or [] if a.get("name") and not a["name"].lower().endswith(CLOSED)]
                return out[:most]
            self._engine._thread(work, lambda out: self.documentsFound.emit(request, out or []))
        if ids:
            self._mail._load_raws(ids, loaded)
        else:
            self._engine._main.emit(lambda: self.documentsFound.emit(request, []))
        return request

    # ---- the meetings to come ----------------------------------------------------------------------------------------
    @Slot(int, result="QVariantList")
    def meetings(self, days):
        """What is in the agenda from an hour ago on, the soonest first: [{uid, eventId, rid, title, place, start, end (ms),
        allDay, join, day, people: [{email, label}]}]; people: the others, never me; a meeting refused is not one"""
        now, mine, out, guests = datetime.now(), {a.lower() for a in self._mail.addresses()} | {a.lower() for a in self._agenda._sync.addresses}, [], {}
        with_people = {r["id"] for r in self._store.query("SELECT id FROM events WHERE ics LIKE '%ATTENDEE%' AND (end_ts IS NULL OR end_ts >= ?)", (int(time.time()) - 3600,))}
        for o in self._agenda.occurrences((now - timedelta(hours=1)).date().isoformat(), days):
            if o.get("myStatus") == "DECLINED" or o["endTs"] < time.time() - 3600:
                continue
            people, uid = [], str(o["eventId"])
            if o["eventId"] in with_people:
                at = (o["eventId"], o["rid"])
                if at not in guests:
                    guests[at] = self._agenda.details(*at)
                info = guests[at]
                uid = info.get("uid") or uid
                found = {}
                for a in [{"email": info.get("organizer"), "name": info.get("organizerName")}] + (info.get("attendees") or []):
                    email = str(a.get("email") or "").lower()
                    if "@" in email and email not in mine and a.get("status") != "DECLINED":
                        found[email] = str(a.get("name") or "") or found.get(email, "")
                people = [{"email": e, "label": n or e} for e, n in found.items()]
            out.append({"uid": uid, "ref": f"{o['eventId']}|{o['start'][:16]}|{o['rid']}", "eventId": o["eventId"], "rid": o["rid"], "title": o["title"], "place": o["location"], "start": int(o["startTs"] * 1000),
                        "end": int(o["endTs"] * 1000), "allDay": o["allDay"], "join": o.get("meet") or "", "people": people})
        return sorted(out, key=lambda e: e["start"])

    @Slot(result="QStringList")
    def putOff(self):
        """The meetings settled in « À savoir »"""
        return list(self._store.get("mail_meets_off") or [])

    @Slot(str)
    def putOffOne(self, key):
        self._store.set("mail_meets_off", ([k for k in self.putOff() if k != key] + [key])[-30:])

    # ---- a document in the Drive --------------------------------------------------------------------------------------
    def _filing(self):
        kept = self._store.get("mail_filing") or {}
        return dict(kept.get("senders") or {}) if kept.get("owner") == self._engine._owner() else {}

    @Slot(str, str, result=int)
    def folderOf(self, email, box):
        """Where the documents of this sender went last time, if that folder is still there: folderFound. The Orneos box
        shares it with the browser (nextcloud/apps/inbox/lib/Service/Filing.php)."""
        request, account, email = self._engine._number(), self._account(), str(email or "").strip().lower()
        here = str((self._filing().get(email) or {}).get("path") or "")

        def work():
            if account is None:
                return ""
            if box == ORNEOS:
                found = cloudmail.filing(account, email)
                if found:
                    return found
            return here if here and any(p == here and c and w for p, c, w, _ in _props(account, here, 0)[1]) else ""
        self._engine._thread(work, lambda found: self.folderFound.emit(request, found or ""))
        return request

    @Slot(str, result=int)
    def folders(self, path):
        """The folders in this one, by name: foldersRead"""
        request, account = self._engine._number(), self._account()

        def work():
            status, found = _props(account, path, 1)
            here = "/" + path.strip("/")
            inside = [p.rsplit("/", 1)[-1] for p, folder, _, _ in found if folder and p != here and not p.rsplit("/", 1)[-1].startswith(".")]
            return {"ok": status == 207, "gone": status == 404, "folders": sorted(inside, key=fold),
                    "writable": next((w for p, _, w, _ in found if p == here), False)}
        self._engine._thread(work if account else lambda: None, lambda out: self.foldersRead.emit(request, out or {"ok": False, "gone": False, "folders": [], "writable": False}))
        return request

    @Slot(str, str, result=int)
    def newFolder(self, parent, name):
        """made: {ok, path}"""
        request, account = self._engine._number(), self._account()
        name = " ".join(str(name or "").replace("/", " ").replace("\\", " ").split())
        path = "/" + "/".join(p for p in (parent.strip("/"), name) if p)

        def work():
            status, _ = cloud.dav(*account, _dav(account, path), "MKCOL", None)
            return {"ok": status in (201, 405), "path": path}       # 405: it is there already
        self._engine._thread(work if account and name and name not in (".", "..") else lambda: None, lambda out: self.made.emit(request, out or {"ok": False, "path": path}))
        return request

    @Slot(int, "QVariantList", str, str, str, result=int)
    def file(self, message_id, indexes, folder, email, box):
        """These attachments in this folder of the Drive, under their name (« name (2).pdf » when another document has it):
        filed. What is already there, the same name and size, is not sent twice: a retry after a cut leaves one copy."""
        request, account, indexes = self._engine._number(), self._account(), [int(i) for i in indexes]
        email = str(email or "").strip().lower()
        email = "" if "@" not in email or email in self._mail.addresses() else email

        def loaded(raws):
            def work():
                raw, done = raws.get(message_id), []
                if raw is None or account is None:
                    return {"done": [], "left": indexes, "why": "offline"}
                why = ""
                for index in indexes:
                    name, data = mime.attachment(raw, index)
                    status = 0 if data is None else self._send(account, folder, mime.safe_name(name), data)
                    if status != 201:
                        why = {0: "offline", 404: "gone", 409: "gone", 403: "refused", 507: "full"}.get(status, "failed") if data is not None else "failed"
                        break
                    done.append(index)
                if len(done) == len(indexes) and email and box == ORNEOS:
                    cloudmail.set_filing(account, email, folder)
                return {"done": done, "left": [i for i in indexes if i not in done], "why": why}

            def then(out):
                out = out or {"done": [], "left": indexes, "why": "failed"}
                if not out["left"] and email:
                    senders = {**self._filing(), email: {"path": folder, "at": int(time.time())}}
                    last = sorted(senders.items(), key=lambda x: -x[1]["at"])[:SENDERS]
                    self._store.set("mail_filing", {"owner": self._engine._owner(), "senders": dict(last)})
                self.filed.emit(request, out)
            self._engine._thread(work, then)
        self._mail._load_raws([message_id], loaded)
        return request

    @staticmethod
    def _send(account, folder, name, data):
        """201 once it is there"""
        stem, dot, ext = name.rpartition(".")
        stem, ext = (stem, dot + ext) if stem else (name, "")
        for n in range(1, 60):
            path = f"{folder.rstrip('/')}/{stem}{f' ({n})' if n > 1 else ''}{ext}"
            status, _ = cloud._call(_dav(account, path), account[1], account[2], "PUT", data,
                                    {"Content-Type": "application/octet-stream", "If-None-Match": "*"}, timeout=300)
            if status in (201, 204):
                return 201
            if status != 412:
                return status
            there = _props(account, path, 0)[1]
            if there and not there[0][1] and there[0][3] == len(data):
                return 201
        return 412

    @Slot(str)
    def openFolder(self, folder):
        """This folder of the Drive, in the browser"""
        cloud.open_url(cloud.cloud_link("/apps/files/files?dir=" + urllib.parse.quote(folder, safe="/")))

    # ---- a note, a card ------------------------------------------------------------------------------------------------
    def _ask(self, work):
        request, account = self._engine._number(), self._account()
        self._engine._thread(lambda: work(account) if account else None, lambda out: self.made.emit(request, out or {"ok": False}))
        return request

    @Slot(str, str, str, result=int)
    def note(self, title, content, key):
        """A note in Notes: made {ok, url}. key: the same one when it is sent again, for one note only"""
        def work(account):
            status, body = cloud.rest(*account, "/index.php/apps/orneos_notes/api/notes", method="POST", body={"title": title, "content": content, "key": key})
            ok = 200 <= status < 300 and isinstance(body, dict) and body.get("id")
            return {"ok": bool(ok), "offline": status == 0, "url": f"{account[0].rstrip('/')}/apps/orneos_notes/n/{int(body['id'])}" if ok else ""}
        return self._ask(work)

    @Slot(result=int)
    def boards(self):
        """The boards one can write in: made {ok, items: [{id, title}], last: {board, stack}}"""
        last = self._store.get("mail_card_target") or {}

        def work(account):
            status, body = cloud.rest(*account, "/index.php/apps/deck/boards")
            if status != 200 or not isinstance(body, list):
                return {"ok": False, "offline": status == 0}
            items = [{"id": b["id"], "title": str(b.get("title") or "")} for b in body if isinstance(b, dict) and not b.get("archived") and not b.get("deletedAt")
                     and (b.get("permissions") or {}).get("PERMISSION_EDIT")]
            return {"ok": True, "items": items, "last": last}
        return self._ask(work)

    @Slot(int, result=int)
    def stacks(self, board):
        def work(account):
            status, body = cloud.rest(*account, f"/index.php/apps/deck/stacks/{board}")
            ok = status == 200 and isinstance(body, list)
            return {"ok": ok, "offline": status == 0, "items": [{"id": s["id"], "title": str(s.get("title") or "")} for s in body if isinstance(s, dict)] if ok else []}
        return self._ask(work)

    @Slot(int, int, "QVariantMap", result=int)
    def card(self, board, stack, fields):
        """fields: {title, text, due (local ISO, "" none), url, subject, sender}: made {ok, url}"""
        fields = dict(fields.toVariant() if hasattr(fields, "toVariant") else fields)
        self._store.set("mail_card_target", {"board": board, "stack": stack})

        def work(account):
            title = str(fields.get("title") or "").strip()[:255]
            status, made = cloud.rest(*account, "/index.php/apps/deck/cards", method="POST", body={"title": title, "stackId": stack, "type": "plain", "order": 0})
            if status != 200 or not isinstance(made, dict) or not made.get("id"):
                return {"ok": False, "offline": status == 0}
            owner = made.get("owner")
            due = datetime.fromisoformat(fields["due"]).astimezone().isoformat() if fields.get("due") else None
            cloud.rest(*account, f"/index.php/apps/deck/cards/{made['id']}", method="PUT",
                       body={"id": made["id"], "title": title, "stackId": stack, "type": "plain", "owner": owner.get("uid") if isinstance(owner, dict) else owner,
                             "order": 0, "description": str(fields.get("text") or "").strip(), "duedate": due, "deletedAt": 0})
            if fields.get("url"):
                cloud.rest(*account, f"/index.php/apps/kanban/api/cards/{made['id']}/links", method="POST",
                           body={"url": fields["url"], "title": fields.get("subject") or "", "sub": fields.get("sender") or ""})
            return {"ok": True, "url": f"{account[0].rstrip('/')}/apps/kanban/board/{board}/card/{made['id']}"}
        return self._ask(work)
