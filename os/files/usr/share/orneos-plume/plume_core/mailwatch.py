"""What Ornis needs of the mailboxes beyond the opened message (the browser's inbox-watch.js and inbox-ask.js): the words
of the PDF of an invoice, someone else with the same name, the messages that may answer a question. The rules (what an
account number is, which one is the usual one, what to look for, which messages are the likeliest) are the shared ones, in
the screens. Nothing of a question nor of an account number is kept or logged.
"""
import json
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import ornis_pdf_text
from plume_core import cloudmail, mime
from plume_core.mailwaiting import is_pdf
from plume_core.store import fold

FOLDERS, PATIENCE = 12, 12000        # looked into by box, and for how long (ms)
ORDER = {"inbox": 0, "sent": 1, "archive": 2}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _day(iso):
    try:
        return time.strptime(str(iso or ""), "%Y-%m-%d")
    except ValueError:
        return None


class Watch(QObject):
    pdfRead = Signal(int, str)                  # request, the words of its PDF
    found = Signal(int, "QVariantList")         # request, [{id, mid, at, subject, from, to, preview, words, who, …}]

    def __init__(self, engine, store, mail):
        super().__init__(engine)
        self._engine, self._store, self._mail = engine, store, mail

    @Slot(int, result=int)
    def pdfWords(self, message_id):
        """The words of the first two PDF documents of this message, small ones only: pdfRead"""
        request = self._engine._number()

        def loaded(raws):
            def work():
                raw = raws.get(message_id)
                files = [a for a in mime.read(raw, whole=False)["attachments"] if is_pdf(a)][:2] if raw else []
                return "\n\n".join(ornis_pdf_text.words(mime.attachment(raw, a["index"])[1] or b"") for a in files)
            self._engine._thread(work, lambda out: self.pdfRead.emit(request, out or ""))
        self._mail._load_raws([message_id], loaded)
        return request

    @Slot(str, str, result="QStringList")
    def twins(self, name, email):
        """The other addresses that write under this very name, the latest first"""
        name, email, mine = fold(str(name or "").strip()), str(email or "").lower(), self._mail.addresses()
        if len(name) < 3 or "@" in name:
            return []
        rows = self._store.query("SELECT lower(m.from_email) AS email FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
                                 "WHERE f.role NOT IN ('trash', 'junk', 'drafts', 'sent') AND fold(trim(m.from_name)) = ? AND lower(m.from_email) != ? "
                                 "GROUP BY lower(m.from_email) ORDER BY MAX(m.date_ts) DESC LIMIT 5", (name, email))
        return [r["email"] for r in rows if r["email"] and r["email"] not in mine][:2]

    # ---- a question ----------------------------------------------------------------------------------------------------
    def _folders(self):
        """Every mailbox, its main folders; never the drafts, nor what is in the bin or the spam"""
        by_box = {}
        for i in self._mail._all_folders():
            folder = self._mail._folder(i)
            if folder is not None and folder["role"] != "drafts":
                by_box.setdefault(folder["box"], []).append(folder)
        return [f for all_ in by_box.values() for f in sorted(all_, key=lambda f: ORDER.get(f["role"], 3))[:FOLDERS]]

    @Slot("QVariantMap", result=int)
    def find(self, plan):
        """plan: {words: [], who, since, until} (OrneosMailCore.parseSearch). First what is on this computer, then the
        servers of each mailbox, bodies too; found once they all answered, or after a while with what is there."""
        plan = dict(plan.toVariant() if hasattr(plan, "toVariant") else plan)
        request, hits = self._engine._number(), {}
        words, who = [str(w) for w in plan.get("words") or [] if str(w).strip()][:3], str(plan.get("who") or "").strip()
        since, until = _day(plan.get("since")), _day(plan.get("until"))

        def hit(ids, how):
            for i in ids:
                hits.setdefault(i, {"words": False, "who": False})[how] = True
        folders = self._folders()
        ids = ",".join(str(f["id"]) for f in folders) or "-1"
        for word in words:
            hit(self._local(ids, ("m.subject", "m.preview", "m.from_name"), word), "words")
        if who:
            hit(self._local(ids, ("m.from_name", "m.from_email", "m.recipients"), who), "who")
        left = [len(folders)]

        def finish():
            if left[0] is None:
                return
            left[0] = None
            self.found.emit(request, self._hits(hits, since, until))

        def one():
            if left[0] is not None:
                left[0] -= 1
                if left[0] <= 0:
                    finish()
        dates = [(k, f"{d.tm_mday:02d}-{MONTHS[d.tm_mon - 1]}-{d.tm_year}") for k, d in (("SINCE", since), ("BEFORE", until and time.localtime(time.mktime(until) + 90000))) if d]
        asks = [([("TEXT", w)] + dates, "words") for w in words] + ([([(k, who)] + dates, "who") for k in ("FROM", "TO")] if who else [])
        for folder in folders:
            def run(conn, folder=folder):
                if left[0] is None:
                    return
                conn.select(folder["path"])
                for criteria, how in asks:
                    uids = conn.search_criteria(criteria)
                    # the first ones too: « le premier devis »
                    uids = sorted(set(uids[:8] + uids[-20:]))
                    if not uids:
                        continue
                    cached = {r["uid"] for r in self._store.query("SELECT uid FROM messages WHERE folder_id = ?", (folder["id"],))}
                    missing = [u for u in uids if u not in cached]
                    if missing:
                        self._mail._insert_headers(folder["id"], conn.headers(missing))
                    got = [r["id"] for r in self._store.query(f"SELECT id FROM messages WHERE folder_id = ? AND uid IN ({','.join(str(int(u)) for u in uids)})", (folder["id"],))]
                    self._engine._main.emit(lambda got=got, how=how: hit(got, how))
            self._mail._job(run, folder["box"], quiet=True, after=lambda: self._engine._main.emit(one))
        if not folders:
            self._engine._main.emit(finish)
        QTimer.singleShot(PATIENCE, finish)
        return request

    def _local(self, ids, columns, word):
        folded = [f"fold_people({c})" if c == "m.recipients" else f"fold({c})" for c in columns]
        return [r["id"] for r in self._store.query(
            f"SELECT m.id FROM messages m WHERE m.folder_id IN ({ids}) AND (" + " OR ".join(f"instr({c}, ?) > 0" for c in folded) + ") ORDER BY m.date_ts DESC LIMIT 60",
            [fold(word)] * len(columns))]

    def _hits(self, hits, since, until):
        out, hidden = [], self._mail._hidden
        first, last = time.mktime(since) if since else 0, time.mktime(until) + 90000 if until else float("inf")
        marks = ",".join("?" * len(hits))
        for r in self._store.query("SELECT m.id, m.message_id, m.date_ts, m.from_name, m.from_email, m.recipients, m.subject, m.preview, f.role, f.box FROM messages m "
                                   f"JOIN mail_folders f ON f.id = m.folder_id WHERE m.id IN ({marks})", list(hits)) if hits else []:
            if r["id"] in hidden or "BEGIN PGP MESSAGE" in r["preview"] or not first <= r["date_ts"] < last:
                continue
            try:
                to = [a for a in json.loads(r["recipients"] or "[]") if isinstance(a, dict) and a.get("email")]
            except ValueError:
                to = []
            sent = r["role"] == "sent" or r["from_email"].lower() in self._mail.addresses()

            def said(name, email):
                return f"{name} <{email}>" if name and name != email else email
            other = to[0] if sent and to else {"name": r["from_name"], "email": r["from_email"]}
            out.append({"id": r["id"], "mid": cloudmail.bare(r["message_id"]).lower(), "at": r["date_ts"], "subject": r["subject"], "preview": r["preview"][:300],
                        "from": said(r["from_name"], r["from_email"]), "to": ", ".join(said(a.get("name"), a["email"]) for a in to[:6]), "box": r["box"], "sent": sent,
                        "label": other.get("name") or other["email"], "email": other["email"],
                        "emails": [r["from_email"]] + ([a["email"] for a in to] if sent else []), **hits[r["id"]]})
        return out
