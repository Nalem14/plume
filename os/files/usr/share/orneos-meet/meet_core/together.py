"""Work without leaving the conversation (QML: `meet.together`), the same as Meet web's (js/meet-more.js): a new document or
whiteboard of the cloud made and shared here, the chat taken to a date, the absence of the other one and ours, our position,
and the settings kept by the cloud with the account (read receipts, typing, attachments folder, archived conversations).
The dialogs are in qml/TogetherDialogs.qml: `want(kind, data)` opens one from anywhere.
"""
import datetime
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET

from PySide6.QtCore import Property, QCoreApplication, QDate, QDateTime, QObject, QTimer, QTimeZone, Signal, Slot

import cloud
from .picker import Picker

KINDS = ("docx", "xlsx", "pptx", "whiteboard", "md")
AWAY_AGE = 600                   # the absence of someone is read again after ten minutes
# the settings of the account: ours → (Talk's key, where its value is told in the capabilities, when nothing is told)
SETTINGS = {"read": ("read_status_privacy", "chat", "read-privacy", 0), "typing": ("typing_privacy", "chat", "typing-privacy", 0),
            "folder": ("attachment_folder", "attachments", "folder", "/Talk"), "unarchive": ("conversations_unarchive", "conversations", "unarchive", "never")}


class Together(QObject):
    wanted = Signal(str, "QVariantMap")    # a dialog to open: document, drive, note, date, absence, folder
    changed = Signal()                     # the kinds of documents, busy
    made = Signal(str, str)                # the document is shared: (name, its address)
    failed = Signal(str)
    said = Signal(str)                     # a word that is not a problem
    awayChanged = Signal()
    mineChanged = Signal()                 # our absence
    saved = Signal()                       # …kept by the cloud: its dialog closes
    settingsChanged = Signal()
    foldersChanged = Signal()
    located = Signal()
    ringTried = Signal()                   # « Essayer la sonnerie » (bundle.py: sounds.tryRing)

    def __init__(self, library):
        super().__init__(library)
        self.library, self.app = library, library.app
        self._kinds, self._busy = None, False
        self._away = {}                    # uid → [when read, what the cloud said]
        self._mine = {"loaded": False}
        self._folders = {"path": "/", "list": [], "loading": False}
        self._source = None
        self._picker = Picker(self)
        library.roomChanged.connect(self._room_changed)
        self._shown = {}
        self.app.accountChanged.connect(self._account_changed)

    def _account_changed(self):
        self._kinds, self._away, self._shown, self._mine = None, {}, {}, {"loaded": False}
        self.changed.emit()
        self.awayChanged.emit()
        self.mineChanged.emit()
        self.settingsChanged.emit()

    def _trouble(self, result, words):
        status = result[0] if isinstance(result, tuple) else 0
        self.failed.emit(self.app.t["offline_action"] if status == 0 else self.app.t["share_full"] if status == 507 else self.app.t[words])

    @Slot()
    def tryRing(self):
        self.ringTried.emit()

    @Slot(str, "QVariantMap")
    def want(self, kind, data):
        self.wanted.emit(kind, data)

    @Property(QObject, constant=True)
    def picker(self):
        """The files of the Drive and the notes, to share here (picker.py)."""
        return self._picker

    # ---- a new document ------------------------------------------------------------------------------------
    @Property("QVariantList", notify=changed)
    def kinds(self):
        """What the cloud can make: [{ext, text}], as its apps are (Office, whiteboard, text)."""
        return [{"ext": k, "text": self.app.t["tg_" + k]} for k in self._kinds or []]

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Slot()
    def loadKinds(self):
        talk = self.library.talk()
        if talk is None or self._kinds is not None:
            return

        def then(result):
            if not isinstance(result, tuple) or result[0] != 200 or not isinstance(result[1], list):
                self._trouble(result, "tg_failed")
                return
            offered = {str(c.get("extension") or "").lstrip(".") for c in result[1] if isinstance(c, dict)}
            self._kinds = [k for k in KINDS if k in offered]
            self.changed.emit()
        self.library._bg(talk.templates, then)

    @Slot(str, result=str)
    def suggested(self, ext):
        """The name proposed: « Document · Équipe produit · 23 décembre »."""
        now, months = datetime.datetime.now(), self.app.t["tg_months"].split(",")
        return f"{self.app.t['tg_' + ext]} · {self.library.room.get('name') or 'Meet'} · {now.day} {months[now.month - 1]}"

    @Slot(str, str, int)
    def create(self, ext, name, thread):
        """The document made in the attachments folder under a free name, then shared here, everyone writing in it."""
        talk, token = self.library.talk(), self.library.current
        name = " ".join(re.sub(r'[\\/:*?"<>|]+', " ", name).split())[:120]
        if talk is None or not token or self._busy or not name:
            return
        self._busy = True
        self.changed.emit()

        def work():
            folder = str(talk.config("attachments", "folder", "/Talk") or "/Talk").rstrip("/")
            root = f"/remote.php/dav/files/{urllib.parse.quote(talk.user)}"
            if folder:
                cloud.dav(talk.server, talk.user, talk.password, root + urllib.parse.quote(folder), "MKCOL")
            path = ""
            for n in range(1, 100):
                path = f"{folder}/{name}{'' if n == 1 else f' ({n})'}.{ext}"
                status, _ = cloud._call(talk.server + root + urllib.parse.quote(path), talk.user, talk.password, "HEAD")
                if status == 404:
                    break
                if status == 0:
                    return 0, None
            status, made = talk.template_create(path)
            if status not in (200, 201) or not isinstance(made, dict):
                return status or 0, None
            status, share = talk.share_file(token, path, meta={"threadId": thread} if thread else None)
            if status not in (200, 201):
                return status, None
            # what the share gave, plus writing (1 read, 2 write, 16 share again)
            rights = int((share or {}).get("permissions") or 1) if isinstance(share, dict) else 3
            if isinstance(share, dict) and share.get("id") and not rights & 2:
                talk.share_permissions(share["id"], rights | 2)
            return 200, (path.rsplit("/", 1)[-1], f"{talk.server}/f/{made.get('fileid')}")

        def then(result):
            self._busy = False
            self.changed.emit()
            if isinstance(result, tuple) and result[0] == 200:
                self.made.emit(*result[1])
            else:
                self._trouble(result, "tg_failed")
        self.library._bg(work, then)

    # ---- the chat at a date --------------------------------------------------------------------------------
    @Slot(str)
    def goTo(self, iso):
        """The first message from that day on ("YYYY-MM-DD"), "": the first of all."""
        talk, token = self.library.talk(), self.library.current
        if talk is None or not token:
            return
        at = int(datetime.datetime.fromisoformat(iso).timestamp()) if iso else 0

        def then(result):
            if token != self.library.current:
                return
            if not isinstance(result, tuple) or result[0] != 200 or not isinstance(result[1], dict):
                self._trouble(result, "tg_date_failed")
            elif result[1].get("id"):
                self.library.jumpTo(int(result[1]["id"]))
            else:
                self.said.emit(self.app.t["tg_date_none"])
                self.library.toLatest()
        self.library._bg(lambda: talk.message_at(token, at), then)

    # ---- away ----------------------------------------------------------------------------------------------
    def _other(self):
        room = self.library._room or {}
        return str(room.get("name") or "") if room.get("type") == 1 else ""

    def _room_changed(self):
        """A conversation of two: is the other one away? Read once in a while."""
        uid, talk = self._other(), self.library.talk()
        known = self._away.get(uid)
        if uid and talk is not None and (known is None or QDateTime.currentSecsSinceEpoch() - known[0] > AWAY_AGE):
            self._away[uid] = [QDateTime.currentSecsSinceEpoch(), known[1] if known else None]

            def then(result):
                status, data = result if isinstance(result, tuple) else (0, None)
                if status in (200, 404):
                    self._away[uid][1] = data if status == 200 and isinstance(data, dict) and data.get("endDate") else None
                    self._show_away()
            self.library._bg(lambda: talk.absence(uid), then)
        self._show_away()

    def _show_away(self):
        uid = self._other()
        data = (self._away.get(uid) or [0, None])[1] if uid else None
        shown = {}
        if data and int(data["endDate"]) > QDateTime.currentSecsSinceEpoch():
            last = QDateTime.fromSecsSinceEpoch(int(data["endDate"]) - 1).date()
            name = self.library.room.get("name") or uid
            months = self.app.t["tg_months"].split(",")
            short, message = str(data.get("shortMessage") or "").strip(), str(data.get("message") or "").strip()
            shown = {"name": name, "short": short, "message": "" if message == short else message,
                     "text": self.app.t["tg_away_today"].replace("%1", name) if last == QDate.currentDate()
                     else self.app.t["tg_away"].replace("%1", name).replace("%2", f"{last.day()} {months[last.month() - 1]}"),
                     "other": data.get("replacementUserId") or "", "otherName": data.get("replacementUserDisplayName") or data.get("replacementUserId") or ""}
        if shown != self._shown:
            self._shown = shown
            self.awayChanged.emit()

    @Property("QVariantMap", notify=awayChanged)
    def away(self):
        """The other one of a conversation of two is away: {name, text, short, message, other, otherName}, or {}."""
        return self._shown

    @Property("QVariantMap", notify=mineChanged)
    def mine(self):
        """Our absence: {loaded, set, line, from, to, short, message, other, otherName}. line: « Absence du 29 décembre au
        4 janvier », as long as it is not over: the home, the account at the foot of the list and its menu show it."""
        return self._mine

    def _line(self, first, last):
        today = datetime.date.today().isoformat()
        if not first or not last or last < today:
            return ""
        months, dot = self.app.t["tg_months"].split(","), "." if self.app.lang == "de" else ""

        def day(iso):
            d = datetime.date.fromisoformat(iso)
            return f"{d.day}{dot} {months[d.month - 1]}"
        if first <= today:
            return self.app.t["tg_mine_today"] if last == today else self.app.t["tg_mine_until"].replace("%1", day(last))
        return self.app.t["tg_mine_on"].replace("%1", day(first)) if first == last else \
            self.app.t["tg_mine_from"].replace("%1", day(first)).replace("%2", day(last))

    @Slot()
    def loadMine(self):
        """For its dialog: read again, a failure is said."""
        self._mine = dict(self._mine, loaded=False)
        self.mineChanged.emit()
        self.readMine(False)

    def readMine(self, quiet=True):
        talk = self.library.talk()
        if talk is None:
            return

        def then(result):
            status, d = result if isinstance(result, tuple) else (0, None)
            if status not in (200, 404):
                if not quiet:
                    self._trouble(result, "tg_absence_failed")
                return
            d = d if status == 200 and isinstance(d, dict) else {}
            today = datetime.date.today().isoformat()
            mine = {"loaded": True, "set": bool(d.get("firstDay")), "line": self._line(d.get("firstDay"), d.get("lastDay")), "from": d.get("firstDay") or today, "to": d.get("lastDay") or today,
                          "short": d.get("status") or "", "message": d.get("message") or "",
                          "other": d.get("replacementUserId") or "", "otherName": d.get("replacementUserDisplayName") or d.get("replacementUserId") or ""}
            if mine != self._mine:                # the same again: what is being typed in the dialog stays
                self._mine = mine
                self.mineChanged.emit()
        self.library._bg(talk.my_absence, then)

    @Slot(str, str, str, str, str)
    def saveMine(self, first, last, short, message, other):
        talk = self.library.talk()
        if talk is None:
            return

        def then(result):
            if isinstance(result, tuple) and result[0] == 200:
                self.said.emit(self.app.t["tg_absence_saved"])
                self.saved.emit()
                self._mine = dict(self._mine, set=True, line=self._line(first, last), short=short.strip(), message=message.strip(), other=other, **{"from": first, "to": last})
                self.mineChanged.emit()
                self.readMine()
            else:
                self._trouble(result, "tg_absence_failed")
        self.library._bg(lambda: talk.set_absence(first, last, short.strip(), message.strip(), other), then)

    @Slot()
    def clearMine(self):
        talk = self.library.talk()
        if talk is None:
            return

        def then(result):
            if isinstance(result, tuple) and result[0] in (200, 404):
                self.said.emit(self.app.t["tg_absence_cleared"])
                self.saved.emit()
                self._mine = {"loaded": False}
                self.mineChanged.emit()
            else:
                self._trouble(result, "tg_absence_failed")
        self.library._bg(talk.clear_absence, then)

    # ---- the time where someone is -------------------------------------------------------------------------
    @Slot(str, result=str)
    def clockIn(self, zone):
        """« 14:05 » in a time zone (Europe/Paris), "" when it is not known here."""
        tz = QTimeZone(zone.encode()) if zone else None
        return QDateTime.currentDateTime().toTimeZone(tz).toString("HH:mm") if tz is not None and tz.isValid() else ""

    # ---- our position --------------------------------------------------------------------------------------
    @Slot()
    def shareLocation(self):
        """Where this computer is (the system is asked, and asks the person), sent in the conversation once."""
        talk, token = self.library.talk(), self.library.current
        if talk is None or not token or self._source is not None:
            return
        try:
            from PySide6.QtCore import QLocationPermission, Qt  # noqa: PLC0415
            wish = QLocationPermission()
            wish.setAccuracy(QLocationPermission.Accuracy.Precise)
            app = QCoreApplication.instance()
            if app.checkPermission(wish) == Qt.PermissionStatus.Undetermined:
                app.requestPermission(wish, self, lambda p: self._locate(talk, token) if p.status() == Qt.PermissionStatus.Granted else self._nowhere())
                return
            if app.checkPermission(wish) == Qt.PermissionStatus.Denied:
                self._nowhere()
                return
        except (ImportError, AttributeError, TypeError):
            pass
        self._locate(talk, token)

    def _nowhere(self):
        self._source = None
        self.failed.emit(self.app.t["tg_location_failed"])

    def _locate(self, talk, token):
        try:
            from PySide6.QtPositioning import QGeoPositionInfoSource  # noqa: PLC0415
            source = QGeoPositionInfoSource.createDefaultSource(self)
        except ImportError:
            source = None
        if source is None:
            self._nowhere()
            return
        self._source = source

        def done(info=None):
            if self._source is not source:
                return
            self._source = None
            source.deleteLater()
            at = info.coordinate() if info is not None else None
            if at is None or not at.isValid():
                self._nowhere()
            else:
                self._send_position(talk, token, at.latitude(), at.longitude())
        source.positionUpdated.connect(done)
        source.errorOccurred.connect(lambda _error: done())
        source.requestUpdate(15000)
        QTimer.singleShot(20000, done)          # a source that never answers

    def _send_position(self, talk, token, lat, lon):
        lat, lon = f"{lat:.6f}", f"{lon:.6f}"
        name = f"{self.app.t['tg_location']} · {datetime.datetime.now():%H:%M}"

        def then(result):
            if isinstance(result, tuple) and result[0] in (200, 201):
                self.located.emit()
            else:
                self._trouble(result, "tg_location_unsent")
        self.library._bg(lambda: talk.share_object(token, "geo-location", f"geo:{lat},{lon}", json.dumps(
            {"type": "geo-location", "id": f"geo:{lat},{lon}", "latitude": lat, "longitude": lon, "name": name})), then)

    # ---- the settings kept with the account ----------------------------------------------------------------
    @Property("QVariantMap", notify=settingsChanged)
    def settings(self):
        """{read, typing: shown to the others; folder; unarchive: never, mention, always; canUnarchive}"""
        talk = self.library.talk()
        if talk is None:
            return {}
        out = {k: talk.config(section, key, default) for k, (_, section, key, default) in SETTINGS.items()}
        return {"read": int(out["read"] or 0) == 0, "typing": int(out["typing"] or 0) == 0, "folder": out["folder"] or "/Talk",
                "unarchive": out["unarchive"] or "never", "canUnarchive": talk.has("archived-conversations-v2")}

    @Slot()
    def loadSettings(self):
        """Read again from the cloud: they may have been changed on the web."""
        talk = self.library.talk()
        if talk is not None:
            self.library._bg(talk.fresh, lambda _result: self.settingsChanged.emit())

    @Slot(str, "QVariant")
    def setSetting(self, name, value):
        talk = self.library.talk()
        if talk is None or name not in SETTINGS:
            return
        key, section, known, default = SETTINGS[name]
        value = str(value) if name in ("folder", "unarchive") else 0 if value else 1     # Talk: 0 public, 1 private
        before = talk.config(section, known, default)
        talk.told(section, known, value)
        self.settingsChanged.emit()

        def then(result):
            if not isinstance(result, tuple) or result[0] != 200:
                talk.told(section, known, before)
                self.settingsChanged.emit()
                self._trouble(result, "room_action_failed")
        self.library._bg(lambda: talk.set_setting(key, value), then)

    @Property("QVariantMap", notify=foldersChanged)
    def folders(self):
        """The folder shown to choose: {path, list: [name], loading}."""
        return self._folders

    @Slot(str)
    def openFolder(self, path):
        talk = self.library.talk()
        path = "/" + path.strip("/")
        if talk is None:
            return
        self._folders = {"path": path, "list": [], "loading": True}
        self.foldersChanged.emit()

        def work():
            root = f"/remote.php/dav/files/{urllib.parse.quote(talk.user)}"
            body = '<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
            status, raw = cloud.dav(talk.server, talk.user, talk.password, root + urllib.parse.quote(path), "PROPFIND", body, depth="1")
            if status != 207:
                return status, []
            names = []
            for r in ET.fromstring(raw).findall("{DAV:}response"):
                here = urllib.parse.unquote(r.findtext("{DAV:}href") or "").rstrip("/")
                if r.find(".//{DAV:}collection") is not None and here.split(f"/files/{talk.user}", 1)[-1].strip("/") != path.strip("/"):
                    names.append(here.rsplit("/", 1)[-1])
            return 207, sorted((n for n in names if not n.startswith(".")), key=str.lower)

        def then(result):
            if self._folders["path"] != path:
                return
            status, names = result if isinstance(result, tuple) else (0, [])
            if status == 404 and path != "/":          # not made yet (the first file will): from the top
                self.openFolder("/")
                return
            self._folders = {"path": path, "list": names, "loading": False}
            self.foldersChanged.emit()
            if status != 207:
                self._trouble(result, "room_action_failed")
        self.library._bg(work, then)

    # ---- the people of the call, for the moderators ---------------------------------------------------------
    @Property(bool, notify=settingsChanged)
    def canList(self):
        talk = self.library.talk()
        return talk is not None and talk.has("download-call-participants")

    @Slot(str, str)
    def savePeople(self, token, target):
        """Who is in the call, as a CSV where the person said."""
        from PySide6.QtCore import QUrl  # noqa: PLC0415
        talk = self.library.talk()
        path = QUrl(target).toLocalFile() if target.startswith("file:") else target
        if talk is None or not path:
            return

        def then(status):
            if status == 200:
                self.said.emit(self.app.t["tg_people_saved"])
            else:
                self._trouble((status if isinstance(status, int) else 0, None), "room_action_failed")
        self.library._bg(lambda: talk.call_people(token, path), then)
