"""Ornis in Courrier, as in Orneos Mail in the browser (nextcloud/apps/inbox, the same rules: qml/mail/mail-ornis-core.js):
the aids the person ticked, one request at a time to the cloud's AI, how they write to each contact, the documents of
their Drive. The prompts are written and the answers read in QML, with the shared rules; here is what needs the
network, the mail kept on this computer, or a file.

What fails says why: {kind, when} with kind quota (« when » Ornis is back), busy (too many requests at once: the limit
is not reached), offline, session, slow, unclear or failed; the screens turn it into a sentence, « Réessayer », and the
AI offers at the limit only. Nothing asked is kept or logged.

How the person writes (the tones): a card by contact, never the messages. For the Orneos box the cards are in the cloud
(the same as in the browser; a copy here, to write offline); what is learnt from an external box (Gmail, Free…) stays
on this computer.
"""
import json
import re
import shutil
import threading
import time
import urllib.parse
import uuid

from PySide6.QtCore import Property, QObject, Signal, Slot

import cloud
import system
from plume_core import cloudmail, mime
from plume_core.strings import language

TASK = "core:text2text:chat"
ORNEOS = "orneos"
FETCHED = system.CACHE / "plume-drive"          # documents of the Drive put in a message, a week at most
SHARED = {"ornis_ribs": "ornis-ribs", "ornis_langs": "ornis-langs"}      # here: in the browser
OFFERS = {"fr": "tableau-de-bord/ia", "de": "dashboard/ki"}


class Stopped(Exception):
    """A request that gave nothing: .kind says why, .until when Ornis is back (seconds, or None)"""

    def __init__(self, kind, until=None):
        super().__init__(kind)
        self.kind, self.until = kind, until


def _data(body):
    return ((body.get("ocs") or {}).get("data") or {}) if isinstance(body, dict) else {}


def blocked(account, otherwise="busy"):
    """A refusal (429) may be the limit or only too many requests at once: the cloud's own figures decide."""
    import ornis_limits  # noqa: PLC0415
    try:
        limits = ornis_limits.fetch(*account)
    except Exception:  # noqa: BLE001 - not known: never « limit reached » without being sure
        limits = None
    stop = limits.get("blocked") if isinstance(limits, dict) else None
    if isinstance(stop, dict) and stop.get("resets_at"):
        return Stopped("quota", int(stop["resets_at"]))
    return Stopped(otherwise)


def _failure(account, text):
    text = str(text or "").lower()
    if "quota" not in text:
        return Stopped("failed")
    until = re.search(r"until (\d{9,})", text)
    return Stopped("quota", int(until.group(1))) if until else blocked(account, "quota")


def ask(account, system_prompt, prompt, seconds=90, cancelled=lambda: False, app="orneos-mail"):
    """One request to the cloud's AI → its answer; Stopped when there is none. Blocks: from a thread only."""
    payload = {"type": TASK, "appId": app, "customId": "mail" if app == "orneos-mail" else "plume",
               "input": {"input": prompt, "system_prompt": system_prompt, "history": []}}
    status, body = cloud.ocs(*account, "/ocs/v2.php/taskprocessing/schedule?format=json", method="POST", body=payload)
    if status == 0:
        raise Stopped("offline")
    if status in (401, 403, 412):
        raise Stopped("session")
    task = _data(body).get("task")
    if not isinstance(task, dict) or task.get("id") is None:
        why = _failure(account, json.dumps(body))
        raise why if why.kind == "quota" or status != 429 else blocked(account)
    return follow(account, task["id"], seconds, cancelled)


def follow(account, ident, seconds=90, cancelled=lambda: False, forget=""):
    """The answer of a request the cloud took, then nothing of it left there (forget: the path that erases it)"""
    number = urllib.parse.quote(str(ident), safe="")
    path = f"/ocs/v2.php/taskprocessing/task/{number}?format=json"
    end, pause, lost, over = time.time() + seconds, 0.5, 0, False
    try:
        while True:
            if cancelled():
                raise Stopped("cancel")
            if time.time() > end:
                raise Stopped("slow")
            time.sleep(pause)
            pause = min(2.0, pause * 1.3)
            status, body = cloud.ocs(*account, path)
            if status in (401, 403, 412):
                raise Stopped("session")
            current = _data(body).get("task") or {}
            state = str(current.get("status") or "")
            if not state:
                lost += 1
                if lost > 5:
                    raise Stopped("offline" if status == 0 else "failed")
                continue
            lost = 0
            if state in ("STATUS_SUCCESSFUL", "3"):
                over = True
                out = current.get("output") or {}
                return str(out.get("output") or out.get("text") or "")
            if state in ("STATUS_FAILED", "4", "STATUS_CANCELLED", "5"):
                over = True
                raise _failure(account, current.get("errorMessage") or current.get("userFacingErrorMessage"))
    finally:
        if not over:        # given up: the cloud does not finish it (nor count it)
            cloud.ocs(*account, f"/ocs/v2.php/taskprocessing/tasks/{number}/cancel?format=json", method="POST")
        # the mail it was about is not kept in the cloud once answered (privacy page, #plume); its usage stays counted
        cloud.ocs(*account, forget or path, method="DELETE")


def tone_key(emails):
    """The name of a card, as OrneosMailCore.toneKey: addresses in lower case, sorted"""
    return ",".join(sorted({str(e or "").strip().lower() for e in emails} - {""}))


class MailOrnis(QObject):
    answered = Signal(int, str)                 # request, the raw answer
    stopped = Signal(int, "QVariantMap")        # request, {kind, when}
    changed = Signal()
    aidsChanged = Signal()
    knownChanged = Signal()
    tonesChanged = Signal()
    samplesRead = Signal(int, "QVariantList")   # request, [text]
    filesFound = Signal(int, "QVariantList")    # request, [{path, name, size}]
    fetched = Signal(int, "QVariantList", "QStringList")   # request, the files here, the names that failed
    _main = Signal(object)

    def __init__(self, plume, store, mail, agenda, ornis):
        super().__init__()
        self._plume, self._store, self._mail, self._agenda, self._ornis = plume, store, mail, agenda, ornis
        self._next = 0
        self._live = set()
        self._paused = 0.0
        self._loaded, self._load_at = False, 0.0
        self._main.connect(lambda fn: fn())
        from plume_core.mailvoice import Voice  # noqa: PLC0415
        self._voice = Voice(self.transcribe, self)
        from plume_core.mailwaiting import Waiting  # noqa: PLC0415
        self._waiting = Waiting(self, store, mail)
        from plume_core.mailaround import Around  # noqa: PLC0415
        self._around = Around(self, store, mail, agenda)
        from plume_core.mailwatch import Watch  # noqa: PLC0415
        self._watch = Watch(self, store, mail)
        mail.notice = self._notice

    @Property(QObject, constant=True)
    def voice(self):
        return self._voice

    @Property(QObject, constant=True)
    def waiting(self):
        return self._waiting

    @Property(QObject, constant=True)
    def around(self):
        return self._around

    @Property(QObject, constant=True)
    def watch(self):
        return self._watch

    def _number(self):
        self._next += 1
        return self._next

    def _thread(self, work, then):
        def run():
            try:
                value = work()
            except Exception:  # noqa: BLE001 - a thread never ends without its answer
                value = None
            try:
                self._main.emit(lambda: then(value))
            except RuntimeError:                # Plume closed meanwhile
                pass
        threading.Thread(target=run, daemon=True, name="plume-mail-ornis").start()

    # ---- asking ---------------------------------------------------------------------------------------------
    @Property(bool, notify=changed)
    def ready(self):
        """An aid that runs by itself may ask: the limit is not reached, the last request did not come too soon"""
        return time.time() >= self._paused and self._plume.account() is not None

    @Property(str, constant=True)
    def offers(self):
        lang = language()
        return f"https://orneos.eu/{lang}/{OFFERS.get(lang, 'dashboard/ai')}?from=plume"

    def problem(self, why):
        import ornis_limits  # noqa: PLC0415
        when = ornis_limits.when(why.until, language()) if why.until and why.until > time.time() else ""
        return {"kind": why.kind, "when": when}

    @Slot(str, float, result="QVariantMap")
    def voiceProblem(self, kind, until):
        """What Voice.failed says, as the other refusals"""
        return self.problem(Stopped(kind, until or None))

    @Slot(str, str, int, result=int)
    def run(self, system_prompt, prompt, seconds):
        """One request; answered(id, text) or stopped(id, {kind, when}) follows, nothing after cancel(id)."""
        request = self._number()
        self._live.add(request)
        account = self._plume.account()

        def work():
            if account is None:
                return None, Stopped("session")
            try:
                return ask(account, system_prompt, prompt, max(5, seconds), lambda: request not in self._live), None
            except Stopped as why:
                return None, why
            except Exception:  # noqa: BLE001
                return None, Stopped("failed")

        def then(result):
            if request not in self._live:
                return
            self._live.discard(request)
            answer, why = result or (None, Stopped("failed"))
            if why is None:
                self.answered.emit(request, answer)
            else:
                if why.kind in ("quota", "busy"):
                    self._paused = time.time() + 45 if why.kind == "busy" else (why.until or time.time() + 600)
                    self.changed.emit()
                self.stopped.emit(request, self.problem(why))
            self._ornis.loadQuota()
        self._thread(work, then)
        return request

    @Slot(int)
    def cancel(self, request):
        self._live.discard(request)

    def transcribe(self, data, mime_type):
        """What was said, for mailvoice.Voice (in a thread); Stopped when it cannot be written"""
        account = self._plume.account()
        try:
            return self._ornis._dictated(data, mime_type, self._voice.names)
        except Exception as error:  # noqa: BLE001
            code = getattr(error, "code", None)
            if code == 429:
                raise blocked(account) from None
            raise Stopped({0: "offline", 401: "session", 412: "session", 413: "long"}.get(code, "failed")) from None

    # ---- the aids: nothing by itself until the person ticks it, the same boxes as in the browser ------------------
    @Property(str, notify=aidsChanged)
    def aids(self):
        """« ask » until the first window is answered, then « on:read,reply… »"""
        return str(self._store.get("ornis_aids", "ask") or "ask")

    @Slot(str)
    def setAids(self, value):
        self._store.set("ornis_aids", str(value))
        self._store.set("ornis_aids_sent", False)
        self.aidsChanged.emit()
        self._push("ornis_aids", "ornis-aids")

    @Property(str, notify=aidsChanged)
    def never(self):
        """« Jamais lus »: addresses and @domains Ornis never reads by itself, as mail-ornis-core.js writes them"""
        return str(self._store.get("ornis_never", "") or "")

    @Slot(str)
    def setNever(self, value):
        self._store.set("ornis_never", str(value))
        self._store.set("ornis_never_sent", False)
        self.aidsChanged.emit()
        self._push("ornis_never", "ornis-never")

    # what the person confirmed, the same in the browser: the accounts they know (marks, never a number: OrneosMailCore.ribMark),
    # the languages they read
    @Property(str, notify=knownChanged)
    def ribs(self):
        return ",".join(x for x in (str(self._store.get("ornis_ribs", "") or ""), str(self._store.get("ornis_ribs_here", "") or "")) if x)

    @Slot(str, str, bool)
    def knowRib(self, mark, box, on):
        """An external box says nothing of its correspondents to the cloud: its marks stay on this computer"""
        name = "ornis_ribs" if box == ORNEOS else "ornis_ribs_here"
        kept = [x for x in str(self._store.get(name, "") or "").split(",") if x and x != mark]
        self._know(name, ",".join((kept + [mark] if on else kept)[-200:]))

    @Slot()
    def forgetRibs(self):
        self._know("ornis_ribs", "")
        self._know("ornis_ribs_here", "")

    @Property(str, notify=knownChanged)
    def langs(self):
        return str(self._store.get("ornis_langs", "") or "")

    @Slot(str)
    def setLangs(self, value):
        self._know("ornis_langs", str(value))

    def _know(self, name, value):
        self._store.set(name, value)
        self.knownChanged.emit()
        if name in SHARED:
            self._store.set(name + "_sent", False)
            self._push(name, SHARED[name])

    # small things remembered on this computer only (the texts sent again and again, as marks; the proposals refused)
    @Slot(str, result=str)
    def remembered(self, name):
        kept = self._store.get("mail_hint_" + name) or {}
        return str(kept.get("value") or "") if kept.get("owner") == self._owner() else ""

    @Slot(str, str)
    def remember(self, name, value):
        self._store.set("mail_hint_" + name, {"owner": self._owner(), "value": value})

    def _push(self, name, theirs):
        """A choice made here, to the browser; kept « not sent » until it is there"""
        account, value = self._plume.account(), str(self._store.get(name, "") or "")
        if account is None:
            return

        def then(ok):
            if ok and value == str(self._store.get(name, "") or ""):
                self._store.set(name + "_sent", True)
        self._thread(lambda: cloudmail.set_preference(account, theirs, value), then)

    @Property(bool, notify=aidsChanged)
    def mayAsk(self):
        """The first window may open: never answered here nor in the browser, and not put off this week"""
        return self._loaded and self.aids == "ask" and time.time() >= float(self._store.get("ornis_aids_later", 0) or 0)

    @Slot()
    def later(self):
        self._store.set("ornis_aids_later", time.time() + 7 * 86400)
        self.aidsChanged.emit()

    @Slot()
    def loadSoon(self):
        """Back in Plume: read again, not more than once every two minutes"""
        if self._loaded and time.time() - self._load_at > 120:
            self.load()

    @Slot()
    def load(self):
        """What the browser knows: the aids chosen there, the cards. Once the mailbox is ready, then with each sync."""
        account = self._plume.account()
        if account is None:
            return

        self._load_at = time.time()

        def then(result):
            theirs, cards, notes = result or (None, None, None)
            aids = str((theirs or {}).get("ornis-aids") or "")
            if aids.startswith("on:") and (self._store.get("ornis_aids_sent", True) or self.aids == "ask"):
                if aids != self.aids:
                    self._store.set("ornis_aids", aids)
            elif self.aids != "ask":
                self._push("ornis_aids", "ornis-aids")
            if not self._store.get("ornis_never_sent", True):
                self._push("ornis_never", "ornis-never")
            elif theirs is not None and "ornis-never" in theirs:
                self._store.set("ornis_never", str(theirs["ornis-never"] or ""))
            for name, browser in SHARED.items():
                if not self._store.get(name + "_sent", True):
                    self._push(name, browser)
                elif theirs is not None and browser in theirs:
                    self._store.set(name, str(theirs[browser] or ""))
            self._loaded = True
            self.aidsChanged.emit()
            self.knownChanged.emit()
            if cards is not None:
                self._merge(cards)
            if notes is not None and self._reads_inbox():
                self._waiting.merge(notes)
        reads = self._reads_inbox()
        self._thread(lambda: (cloudmail.preferences(account), cloudmail.tones(account), cloudmail.waiting(account) if reads else None), then)

    def _aid(self, name):
        return self.aids.startswith("on:") and name in self.aids[3:].split(",")

    def _reads_inbox(self):
        return self._aid("inbox") or self._aid("notify")

    def _notice(self, fresh, usual):
        """New messages while Plume is not in use (mail.py): with the aid « notify », the notification says what is asked"""
        if self._aid("notify") and self.ready and len(fresh) <= 8:
            self._waiting.notice(fresh, usual)
        else:
            usual()

    # ---- how I write to them ----------------------------------------------------------------------------------------
    def _owner(self):
        account = self._plume.account()
        return [account[0].rstrip("/"), account[1]] if account else None

    def _cards(self):
        """{box: {key: card}}; another account signed in: nothing of the previous one's"""
        kept = self._store.get("mail_tones") or {}
        return kept.get("boxes") or {} if kept.get("owner") == self._owner() else {}

    def _keep(self, boxes):
        self._store.set("mail_tones", {"owner": self._owner(), "boxes": boxes})
        self.tonesChanged.emit()

    def _merge(self, cards):
        """The cloud's cards, but for those written here that it does not have yet (sent again)"""
        boxes = dict(self._cards())
        mine = boxes.get(ORNEOS) or {}
        waiting = {k: c for k, c in mine.items() if c.get("unsent")}
        merged = {k: c for k, c in cards.items() if isinstance(c, dict)}
        merged.update(waiting)
        for key in [k for k, c in waiting.items() if c.get("gone")]:
            merged.pop(key, None)
        if merged != mine:
            boxes[ORNEOS] = {**merged, **{k: c for k, c in waiting.items() if c.get("gone")}}
            self._keep(boxes)
        for key, card in waiting.items():
            self._send(key, None if card.get("gone") else card)

    def _send(self, key, card):
        account = self._plume.account()
        if account is None:
            return

        def then(ok):
            boxes = dict(self._cards())
            mine = dict(boxes.get(ORNEOS) or {})
            if not ok or key not in mine or mine[key].get("at") != (card or {}).get("at", mine[key].get("at")):
                return
            if card is None:
                mine.pop(key)
            else:
                mine[key] = {k: v for k, v in mine[key].items() if k != "unsent"}
            boxes[ORNEOS] = mine
            self._keep(boxes)
        plain = {k: v for k, v in (card or {}).items() if k != "unsent"}
        self._thread(lambda: cloudmail.set_tone(account, key, plain) if card else cloudmail.forget_tone(account, key), then)

    @Slot(str, result="QVariantMap")
    def tones(self, box):
        """{key: card} to write from this box: its own cards, else those of the others (all of them are here)"""
        boxes, out = self._cards(), {}
        for name in [b for b in boxes if b != box] + [box]:
            out.update({k: c for k, c in (boxes.get(name) or {}).items() if not c.get("gone")})
        return out

    @Property("QVariantList", notify=tonesChanged)
    def toneList(self):
        """Every card, for the settings: [{box, key, card, here}] (here: kept on this computer only)"""
        out = [{"box": box, "key": key, "card": card, "here": box != ORNEOS}
               for box, cards in self._cards().items() for key, card in cards.items() if not card.get("gone")]
        return sorted(out, key=lambda c: (c["key"] != "*", str(c["card"].get("label") or c["key"]).lower()))

    @Slot(str, str, "QVariantMap")
    def setTone(self, box, key, card):
        card = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(card).items()}
        boxes = dict(self._cards())
        boxes[box] = {**(boxes.get(box) or {}), key: {**card, "key": key, **({"unsent": True} if box == ORNEOS else {})}}
        self._keep(boxes)
        if box == ORNEOS:
            self._send(key, boxes[box][key])

    @Slot(str, str)
    def forgetTone(self, box, key):
        boxes = dict(self._cards())
        cards = dict(boxes.get(box) or {})
        if box == ORNEOS and key in cards:
            cards[key] = {"key": key, "gone": True, "unsent": True}       # until the cloud has forgotten it too
        else:
            cards.pop(key, None)
        boxes[box] = cards
        self._keep(boxes)
        if box == ORNEOS:
            self._send(key, None)

    @Slot()
    def forgetTones(self):
        for card in self.toneList:
            self.forgetTone(card["box"], card["key"])

    @Slot(str, str, int, result=int)
    def readSamples(self, box, key, most):
        """My last messages to exactly these people from this box ('*': to anyone, one by recipient), without quotes nor
        signature: samplesRead(id, [text]). The browser asks the same of the cloud (MailBridge::sentTo)."""
        request = self._number()
        wanted = [] if key == "*" else key.split(",")
        mine = self._mail.addresses()
        from plume_core.mailwaiting import excluded  # noqa: PLC0415
        sql = ("SELECT m.id, m.recipients FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
               "WHERE f.role = 'sent' AND f.box = ? " + ("AND lower(m.recipients) LIKE ? " if wanted else "")
               + "ORDER BY m.date_ts DESC LIMIT 200")
        best, rest, seen = [], [], set()
        for row in self._store.query(sql, (box, f"%{wanted[0]}%") if wanted else (box,)):
            try:
                people = json.loads(row["recipients"] or "[]")
            except ValueError:
                continue
            to = tone_key(p.get("email") for p in people if isinstance(p, dict) and str(p.get("email") or "").lower() not in mine)
            if not to:
                continue
            if not wanted:
                if to not in seen and not excluded(self.never, to.split(",")):
                    seen.add(to)
                    best.append(row["id"])
            elif to == key:
                best.append(row["id"])
            elif len(wanted) == 1 and wanted[0] in to.split(","):
                rest.append(row["id"])
        ids = (best + rest)[:max(1, most)]
        if not ids:
            self._main.emit(lambda: self.samplesRead.emit(request, []))
            return request

        def loaded(raws):
            def work():
                out = []
                for i in ids:
                    if i in raws:
                        text = mime._drop_quotes(mime.read(raws[i], whole=False).get("text") or "")
                        # a forwarded line or an empty message says nothing of a way of writing
                        text = re.split(r"\n[ \t\xa0]*--[ \t\xa0]*(?:\n|$)", text)[0].strip()
                        if len(text) > 25:
                            out.append(text)
                return out
            self._thread(work, lambda out: self.samplesRead.emit(request, out or []))
        self._mail._load_raws(ids, loaded)
        return request

    # ---- the agenda, the Drive ------------------------------------------------------------------------------------
    @Slot(str, str, result=str)
    def moment(self, start, end):
        """« free », « busy », or « » for a moment gone or an agenda that is not there yet"""
        return self._agenda.moment(start, end)

    @Slot("QVariantList", result=int)
    def findFiles(self, words):
        """Documents of the Drive whose name has these words, the latest first: filesFound(id, [{path, name, size}])"""
        request, account = self._number(), self._plume.account()
        words = [w for w in (str(w).strip() for w in words) if len(w) > 2][:3]
        if account is None or not words:
            self._main.emit(lambda: self.filesFound.emit(request, []))
            return request
        self._thread(lambda: cloudmail.find_files(account, words), lambda found: self.filesFound.emit(request, found or []))
        return request

    @Slot("QStringList", result=int)
    def fetchFiles(self, paths):
        """These documents of the Drive on this computer, to join them: fetched(id, [local path], [name that failed])"""
        request, account = self._number(), self._plume.account()

        def work():
            FETCHED.mkdir(parents=True, exist_ok=True)
            for old in FETCHED.iterdir():
                if time.time() - old.stat().st_mtime > 7 * 86400:
                    shutil.rmtree(old, ignore_errors=True)
            got, lost = [], []
            user = urllib.parse.quote(account[1], safe="") if account else ""
            for path in paths:
                name = path.rsplit("/", 1)[-1]
                target = FETCHED / uuid.uuid4().hex[:12] / mime.safe_name(name)
                url = f"{account[0].rstrip('/')}/remote.php/dav/files/{user}/{urllib.parse.quote(path.lstrip('/'), safe='/')}" if account else ""
                if account and cloud.download(url, account[1], account[2], target, timeout=120) == 200:
                    got.append(str(target))
                else:
                    lost.append(name)
            return got, lost

        def then(result):
            got, lost = result or ([], [p.rsplit("/", 1)[-1] for p in paths])
            self.fetched.emit(request, got, lost)
        self._thread(work, then)
        return request
