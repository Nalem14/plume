"""Nothing forgotten in Courrier: who waits for the person, who has not answered them, what is worth knowing now, each in
one line (the browser's js/inbox-board.js). The screen (qml/mail/OrnisWaiting.qml) decides with the shared rules and asks
Ornis; here is what it needs from the cache of the mailboxes, and the lines kept: those of the Orneos box shared with
the browser (nextcloud/apps/inbox/lib/Service/Waiting.php: a message is read once for both), those of an external box on
this computer only. Never the message itself: its line, 21 days, by Message-ID.
"""
import json
import time
import zlib

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from plume_core import cloudmail, mime
from plume_core.app import initials

ORNEOS = "orneos"
DAYS, MOST = 21, 300
PDF_MOST = 3 << 20
FIELDS = ("kind", "line", "due", "file", "lang", "at", "done")


def excluded(never, emails):
    """One of these addresses is in « Jamais lus » (mail-ornis-core.js: never)"""
    never = [x for x in str(never or "").split(",") if x]
    for email in (str(e or "").lower() for e in emails):
        host = email.rsplit("@", 1)[-1]
        if email and any(x == email or x[0] == "@" and (host == x[1:] or host.endswith("." + x[1:])) for x in never):
            return True
    return False


def is_pdf(a):
    return ("pdf" in a["type"].lower() or a["name"].lower().endswith(".pdf")) and a["size"] <= PDF_MOST


class Waiting(QObject):
    changed = Signal()
    textsRead = Signal(int, "QVariantMap")      # request, {id: {text, bulk, sealed}}
    noticeWanted = Signal(int, "QVariantList")  # request, the new messages: what to say of them?

    def __init__(self, engine, store, mail):
        super().__init__(engine)
        self._engine, self._store, self._mail = engine, store, mail
        self._notices = {}

    # ---- the lines kept ------------------------------------------------------------------------------------------
    def _notes(self):
        kept = self._store.get("mail_waiting") or {}
        return dict(kept.get("notes") or {}) if kept.get("owner") == self._engine._owner() else {}

    def _keep(self, notes):
        old = time.time() - DAYS * 86400
        fresh = sorted(((m, n) for m, n in notes.items() if n.get("at", 0) > old), key=lambda x: -x[1]["at"])[:MOST]
        self._store.set("mail_waiting", {"owner": self._engine._owner(), "notes": dict(fresh)})
        self.changed.emit()

    def merge(self, cloud):
        """The browser's lines; those written here that it does not have yet stay, and are sent again"""
        mine = self._notes()
        unsent = {m: n for m, n in mine.items() if n.get("unsent")}
        merged = {m: n for m, n in mine.items() if n.get("box") != ORNEOS}
        for mid, note in cloud.items():
            if isinstance(note, dict) and note.get("kind"):
                merged[mid] = {**{k: note.get(k) for k in FIELDS}, "box": ORNEOS, "answered": bool(note.get("answered")), "at": int(note.get("at") or 0)}
        merged.update(unsent)
        if merged != mine:
            self._keep(merged)
        if unsent:
            self._push(unsent)

    def _push(self, notes):
        account = self._engine._plume.account()
        if account is None or not notes:
            return
        sent = {m: {k: n.get(k) for k in FIELDS if k != "done" or n.get("done") or n.get("undone")} for m, n in list(notes.items())[:40]}

        def then(ok):
            now = self._notes()
            if ok:
                for mid, note in sent.items():
                    if mid in now and all(now[mid].get(k) == v for k, v in note.items()) and bool(now[mid].get("done")) == bool(note.get("done")):
                        now[mid].pop("unsent", None)
                        now[mid].pop("undone", None)
                self._store.set("mail_waiting", {"owner": self._engine._owner(), "notes": now})
        self._engine._thread(lambda: cloudmail.set_waiting(account, sent), then)

    @Slot(result=bool)
    def any(self):
        return bool(self._notes())

    @Slot("QVariantList", result="QVariantList")
    def notes(self, mids):
        """What is kept of these messages: [{mid, kind, line}]"""
        kept = self._notes()
        return [{"mid": m, "kind": kept[m].get("kind"), "line": kept[m].get("line") or ""} for m in mids if m in kept]

    @Slot("QVariantMap")
    def keep(self, some):
        """{Message-ID: {kind, line, due, file, lang, at, done, box}} as Ornis said, or as the person settled it"""
        some = json.loads(json.dumps(some, default=lambda v: v.toVariant() if hasattr(v, "toVariant") else str(v)))
        notes, mine = self._notes(), {}
        for mid, note in some.items():
            # settled in the browser meanwhile, it stays so: « not done » is only sent when the person took it back
            undone = note.get("done") is False and bool(notes.get(mid, {}).get("done"))
            note = {**notes.get(mid, {}), **note, **({"undone": True} if undone else {})}
            note["at"], note["done"] = int(note.get("at") or 0), bool(note.get("done"))
            if note.get("box") == ORNEOS:
                note["unsent"] = True
                mine[mid] = note
            notes[mid] = note
        self._keep(notes)
        self._push(mine)

    @Slot()
    def forget(self):
        """The aid was turned off: nothing is kept, here nor in the cloud"""
        had = self._notes()
        self._store.set("mail_waiting", {})
        account = self._engine._plume.account()
        if account is not None and any(n.get("box") == ORNEOS for n in had.values()):
            self._engine._thread(lambda: cloudmail.forget_waiting(account), lambda _: None)
        self.changed.emit()

    # ---- the messages ---------------------------------------------------------------------------------------------
    def _rows(self, where, args=()):
        hidden = self._mail._hidden
        return [r for r in self._store.query(
            "SELECT m.id, m.message_id, m.date_ts, m.from_name, m.from_email, m.recipients, m.subject, m.answered, m.seen, f.role, f.box "
            f"FROM messages m JOIN mail_folders f ON f.id = m.folder_id WHERE m.message_id != '' AND {where} ORDER BY m.date_ts DESC", args)
            if r["id"] not in hidden]

    def _replied(self):
        """The messages the person answered, wherever from: another program does not always set \\Answered"""
        out = set()
        for r in self._store.query("SELECT m.in_reply_to FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
                                   "WHERE f.role = 'sent' AND m.in_reply_to != '' AND m.date_ts > ?", (time.time() - DAYS * 86400,)):
            out.update(cloudmail.key(x) for x in r["in_reply_to"].split())
        return out

    def _late(self):
        """The messages sent whose reminder has come, with the message itself: [row]"""
        now, due = time.time(), {}
        for i in self._mail._mine_followups():
            if i["due"] <= now:
                due[i["mid"]] = i
        if not due:
            return []
        return [r for r in self._rows(f"f.role = 'sent' AND lower(m.message_id) IN ({','.join('?' * len(due))})", list(due))]

    def _person(self, row):
        """Who the line is about: the sender, or the first one a message was sent to"""
        if row["role"] != "sent":
            return row["from_name"] or row["from_email"], row["from_email"]
        try:
            to = [a for a in json.loads(row["recipients"] or "[]") if isinstance(a, dict) and a.get("email")]
        except ValueError:
            to = []
        return (to[0].get("name") or to[0]["email"], to[0]["email"]) if to else ("", "")

    def _line(self, row, **more):
        name, email = self._person(row)
        return {"seen": bool(row["seen"]), "initials": initials(name), "tint": zlib.crc32((email or name).encode()) % 4, "id": row["id"], "mid": cloudmail.bare(row["message_id"]), "at": row["date_ts"], "name": name, "email": email,
                "subject": row["subject"], "box": row["box"], "sent": row["role"] == "sent", **more}

    @Slot(int, result="QVariantList")
    def candidates(self, days):
        """What has no line yet, the latest first: the reminders that have come, then the inboxes of the last `days`"""
        notes, mine, replied, seen, out = self._notes(), self._mail.addresses(), self._replied(), set(), []
        for r in self._late() + self._rows("f.role = 'inbox' AND m.date_ts > ?", (time.time() - days * 86400,)):
            mid = cloudmail.bare(r["message_id"])
            if mid in notes or mid in seen:
                continue
            seen.add(mid)
            out.append(self._line(r, mine=r["from_email"].lower() in mine,
                                  answered=bool(r["answered"]) or cloudmail.key(mid) in replied))
        return out

    @Slot(result="QVariantList")
    def open(self):
        """The lines still worth showing, with their message as it is now: not answered, not settled, not moved away"""
        notes, replied, out, threads = self._notes(), self._replied(), [], self._mail._threads()
        wanted = {m for m, n in notes.items() if n.get("kind") in ("reply", "do", "know") and not n.get("done") and not n.get("answered")}
        newest = {}
        for r in self._rows("f.role = 'inbox' AND m.date_ts > ?", (time.time() - DAYS * 86400,)) if wanted else []:
            mid, thread = cloudmail.bare(r["message_id"]), threads.get(r["id"])
            if mid not in notes or thread in newest:
                continue                # a newer message of the conversation has its own line
            newest[thread] = mid
            if mid in wanted and not r["answered"] and cloudmail.key(mid) not in replied:
                n = notes[mid]
                out.append(self._line(r, kind=n["kind"], line=n.get("line") or "", due=n.get("due") or "", file=n.get("file") or ""))
        for r in self._late():
            n = notes.get(cloudmail.bare(r["message_id"])) or {}
            if not n.get("done"):
                out.append(self._line(r, kind="wait", due="", file="", line=(n.get("line") if n.get("kind") == "wait" else "") or r["subject"] or self._engine._plume.t["subject_empty"]))
        return out

    @Slot(int, result="QVariantList")
    def letters(self, days):
        """The letters sent out in number that are still in an inbox, with their line when Ornis wrote it"""
        notes, seen, out = self._notes(), set(), []
        if not any(n.get("kind") == "letter" for n in notes.values()):
            return out
        for r in self._rows("f.role = 'inbox' AND m.date_ts > ?", (time.time() - days * 86400,)):
            mid = cloudmail.bare(r["message_id"])
            n = notes.get(mid) or {}
            if n.get("kind") == "letter" and not n.get("done") and mid not in seen:
                seen.add(mid)
                out.append(self._line(r, line=n.get("line") or "", lang=n.get("lang") or ""))
        return out

    @Slot("QVariantList", result=int)
    def readTexts(self, ids):
        """The words of these messages, without what they quote: textsRead(request, {id: {text, bulk, sealed, pdfs}}); pdfs:
        the names of their PDF documents, small enough to be looked into (mailwatch.py)"""
        request, ids = self._engine._number(), [int(i) for i in ids]

        def loaded(raws):
            def work():
                out = {}
                for i in ids:
                    if i not in raws:
                        continue
                    try:
                        found = mime.read(raws[i], whole=False)
                        text, sub = found.get("text") or "", found.get("unsubscribe") or {}
                        sealed = "-----BEGIN PGP MESSAGE-----" in text or mime.parse(raws[i]).get_content_type() in ("multipart/encrypted", "application/pkcs7-mime", "application/x-pkcs7-mime")
                        out[str(i)] = {"text": mime._drop_quotes(text).strip(), "bulk": bool(sub.get("https") or sub.get("mailto")), "sealed": sealed,
                                       "pdfs": [a["name"] for a in found.get("attachments") or [] if is_pdf(a)]}
                    except Exception:  # noqa: BLE001 - one odd message: the others are read
                        continue
                return out
            self._engine._thread(work, lambda out: self.textsRead.emit(request, out or {}))
        self._mail._load_raws(ids, loaded)
        return request

    # ---- the notification says what is asked ---------------------------------------------------------------------------
    def notice(self, fresh, usual):
        """New messages, Plume not in use: the screen says what to tell of them (tell), `usual` when it does not in time"""
        rows = {cloudmail.key(h["message_id"]): h for h in fresh if h.get("message_id")}
        found = self._rows(f"f.role = 'inbox' AND lower(m.message_id) IN ({','.join('?' * len(rows))})", list(rows)) if rows else []
        if len(found) < len(fresh):
            usual()
            return
        request, notes, mine = self._engine._number(), self._notes(), self._mail.addresses()
        self._notices[request] = usual
        QTimer.singleShot(15000, lambda: self.tell(request, None))
        self.noticeWanted.emit(request, [self._line(r, mine=r["from_email"].lower() in mine, answered=bool(r["answered"]), note=notes.get(cloudmail.bare(r["message_id"])) or {}) for r in found])

    @Slot(int, "QVariantList")
    def tell(self, request, lines):
        """[{mid, name, line}] to say ([]: nothing worth a notification), None: the usual notification"""
        usual = self._notices.pop(request, None)
        if usual is None:
            return
        if lines is None:
            usual()
            return
        lines = [dict(x.toVariant() if hasattr(x, "toVariant") else x) for x in lines]
        still = {cloudmail.bare(r["message_id"]) for r in self._rows(f"m.seen = 0 AND m.message_id IN ({','.join('?' * len(lines) * 2)})",
                                                                      [v for x in lines for v in (x["mid"], f"<{x['mid']}>")])} if lines else set()
        self._mail.notify_lines([x for x in lines if x["mid"] in still])      # read elsewhere meanwhile: nothing

    @Slot(int)
    def usual(self, request):
        self.tell(request, None)
