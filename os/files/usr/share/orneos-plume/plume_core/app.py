"""What the QML sees of Plume: the account Connect stored, the current module, the unread count.

The account is the app password of Orneos Connect (cloud.account()). Files it reads are watched, so
connecting, reconnecting or signing out elsewhere shows up here without a restart. The unread count is
the one orneos-notify already writes for the dock (mail.badge): one number for the whole desktop.
"""
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse
from datetime import datetime, timedelta

from PySide6.QtCore import QFileSystemWatcher, QObject, Property, QSize, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

import alerts
import cloud
import links
import meeting
import system
from qmlvalue import js_property
from plume_core import mime
from plume_core.strings import language, strings

MAC = __import__("sys").platform == "darwin"


def key_names(text, lang=""):
    """Shortcuts as the keyboard says them: ⌘ ⇧ ⌥ on a Mac (Qt's Ctrl is the Command key there), Strg in German."""
    text = str(text)
    if MAC:
        text = re.sub(r"\b(?:Ctrl|Strg)\+", "⌘", text)
        text = re.sub(r"\b(?:Ctrl|Strg) ", "⌘ ", text)
        text = re.sub(r"\b(?:Shift|Maj|Umschalt)\+", "⇧", text)
        text = re.sub(r"\bAlt\+", "⌥", text)
        return text
    if lang == "de":
        text = re.sub(r"\bCtrl\b", "Strg", text)
    return text

MODULES = ("mail", "calendar", "contacts")
# Plume, the suite, adds the apps it shows as modules (suite.py): notes, tasks, ornis.
# On Orneos OS each of the three is its own app (an edition: Courrier, Agenda, Contacts, `plume --edition=mail`):
# one module, no rail; what belongs to another module opens that app (system.launch).
# small preferences of the window (the mail and Ornis ones live with their module)
PREFS = {"mail_advance": True, "mail_confirm": True, "ornis_panel": False,
         # Courrier: seconds before an opened message counts as read (0: at once), a warning when the text speaks
         # of an attachment and there is none
         "mail_read_delay": 0, "mail_attach_check": True, "mail_smart_from": True, "mail_spell": True, "mail_zoom": 100, "mail_board_folded": False, "mail_letters_open": False, "composer_size": [860, 720],
         # Agenda: the view it opens on, the hour its grid shows first, a new event's length (minutes), reminder
         # and calendar (-1: the last one used, 0: the cloud's « Personnel »), the tasks of Tâches shown on their day
         "cal_view": "week", "cal_day_start": 7, "cal_duration": 60, "cal_reminder": "10", "cal_default": -1,
         "cal_tasks": True,
         # the Week view on 5 days, the working hours (« 9-18 »: the others greyed, "" : none), the height of an hour
         "cal_workweek": False, "cal_work_hours": "", "cal_zoom": 56,
         # Tâches: the list the last task made from Plume went to (the « Nouvelle tâche » dialog starts there)
         "task_list": ""}


def initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").replace("_", " ").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


class Plume(QObject):
    changed = Signal()
    prefsChanged = Signal()
    settingsRequested = Signal(str)
    accountChanged = Signal()
    unreadChanged = Signal()
    raiseRequested = Signal()
    autostartChanged = Signal()
    toast = Signal(str)
    planRequested = Signal(str)
    eventProposed = Signal("QVariantMap")
    taskProposed = Signal("QVariantMap")       # a task to check before it is made (from a mail, a drop on the rail)
    calendarRequested = Signal(str, str)       # "invitations" | "date" | "event" (id|start), value
    filesToSend = Signal("QVariantList")
    composeRequested = Signal(str)
    messageRequested = Signal(str)             # a Message-ID to open (a task of Tâches made from a mail)
    contactRequested = Signal(int)             # a contact id to select (Ctrl+K)
    importRequested = Signal(str)
    actionRequested = Signal(str)              # new_message, new_event, new_contact
    connectionChanged = Signal()
    _profileLoaded = Signal(dict)

    def __init__(self, store, modules=MODULES, edition=""):
        super().__init__()
        self._store = store
        self._t = strings()
        self._lang = language()
        if MAC:
            self._t = {k: key_names(v) if isinstance(v, str) and ("Ctrl" in v or "Strg" in v) else v for k, v in self._t.items()}
        self._edition = edition
        self._modules = [edition] if edition else list(modules)
        module = edition or store.get("module", "mail")
        self._module = module if module in self._modules else self._modules[0]
        self._account = None
        self._profile = {}
        self._unread = 0
        self._last_sync = 0.0
        self._online = {"mail": True, "dav": True}
        self._profileLoaded.connect(self._set_profile)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._files_changed)
        self._watcher.fileChanged.connect(self._files_changed)
        for folder in (cloud.CFG.parent, cloud.STATE):
            folder.mkdir(parents=True, exist_ok=True)
            self._watcher.addPath(str(folder))
        self._files_changed()

    # ---- account and unread count, from the files Connect and orneos-notify keep ------------------------
    def _files_changed(self, *_):
        for path in (cloud.CFG, cloud.TOKEN, cloud.STATE / "mail.badge"):
            if path.exists() and str(path) not in self._watcher.files():
                self._watcher.addPath(str(path))
        account = cloud.account_now(self._account)
        if account != self._account:
            self._account = account
            self._profile = {}
            self.accountChanged.emit()
            if account:
                threading.Thread(target=self._load_profile, args=(account,), daemon=True).start()
        try:
            unread = int((cloud.STATE / "mail.badge").read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            unread = 0
        if unread != self._unread:
            self._unread = unread
            self.unreadChanged.emit()

    def _load_profile(self, account):
        info = cloud.userinfo(*account)
        if info:
            self._profileLoaded.emit({
                "name": str(info.get("displayname") or info.get("display-name") or account[1]),
                "email": str(info.get("email") or ""),
            })

    def _set_profile(self, profile):
        self._profile = profile
        self.accountChanged.emit()

    def account(self):
        """(server, user, app password) or None: for the sync workers."""
        return self._account

    @Property(bool, notify=accountChanged)
    def connected(self):
        return self._account is not None

    @js_property(notify=accountChanged)
    def profile(self):
        if not self._account:
            return {}
        user = self._account[1]
        name = self._profile.get("name") or user
        email = self._profile.get("email") or (user if "@" in user else f"{user}@orneos.eu")
        return {"user": user, "name": name, "email": email, "initials": initials(name)}

    @Property(int, notify=unreadChanged)
    def unread(self):
        return self._unread

    # ---- navigation ---------------------------------------------------------------------------------
    @Property(str, notify=changed)
    def module(self):
        return self._module

    @Property("QVariantList", constant=True)
    def modules(self):
        return self._modules

    @Property(str, constant=True)
    def edition(self):
        """"" for Plume; mail, calendar or contacts for one app of Orneos OS."""
        return self._edition

    @Property(str, constant=True)
    def appName(self):
        return self._t[self._edition] if self._edition else "Plume"

    @Slot(result=str)
    def modifier(self):
        """The key held during a click on a list: "shift" (a range), "ctrl" (one more), or ""."""
        held = QGuiApplication.queryKeyboardModifiers()
        if held & Qt.KeyboardModifier.ShiftModifier:
            return "shift"
        return "ctrl" if held & Qt.KeyboardModifier.ControlModifier else ""

    @Slot(str)
    def setModule(self, module):
        if module in self._modules and module != self._module:
            self._module = module
            self._store.set("module", module)
            self.changed.emit()
        elif module not in self._modules:
            system.launch(module)                  # Orneos OS: Courrier, Agenda or Contacts, their own app

    @Slot(str, str)
    def open(self, module, arg=""):
        """A module, here or in its own app, with what to do there (--new-event…)."""
        self.handle_args(["--" + module] + ([arg] if arg else []))

    @js_property(notify=prefsChanged)
    def prefs(self):
        return {key: self._store.get("pref_" + key, default) for key, default in PREFS.items()}

    @Slot(str, "QVariant")
    def setPref(self, key, value):
        if key in PREFS:
            self._store.set("pref_" + key, value.toVariant() if hasattr(value, "toVariant") else value)
            self.prefsChanged.emit()

    @Slot(str)
    def openSettings(self, section=""):
        self.settingsRequested.emit(section)

    @js_property(constant=True)
    def t(self):
        return self._t

    @Property(str, constant=True)
    def lang(self):
        return self._lang

    @Slot(str, result=str)
    def k(self, text):
        """A shortcut as shown: plume.k("Ctrl+B") is ⌘B on a Mac, Strg+B in German."""
        return key_names(text, self._lang)

    @Property(bool, constant=True)
    def noWebEngine(self):
        return os.environ.get("PLUME_NO_WEBENGINE") == "1"

    @Property(str, constant=True)
    def locale(self):
        return {"fr": "fr_FR", "en": "en_GB", "de": "de_DE"}[self._lang]

    @Slot(str)
    def syncFailed(self, kind):
        """A sync or a save went wrong: one short line at the bottom of the window."""
        self.toast.emit(self._t.get("error_" + kind, self._t["error_server"]))

    @Slot(str, bool)
    def reached(self, kind, ok):
        """The mail server ("mail") or the cloud ("dav") answered, or not. Offline is the only state the
        windows show, with when it last answered ("Hors ligne · à jour il y a 5 min")."""
        changed = ok != self._online.get(kind)
        self._online[kind] = ok
        if ok and time.time() - int(self._store.get("reached_" + kind, 0) or 0) > 60:
            self._store.set("reached_" + kind, int(time.time()))
            changed = True
        if changed:
            self.connectionChanged.emit()

    @js_property(notify=connectionChanged)
    def connection(self):
        return {kind: {"online": online, "at": int(self._store.get("reached_" + kind, 0) or 0)}
                for kind, online in self._online.items()}

    @Slot(str, result=str)
    def offlineLine(self, kind):
        """« Hors ligne · à jour il y a 5 min »."""
        at = int(self._store.get("reached_" + kind, 0) or 0)
        if not at:
            return self._t["offline"]
        delta = time.time() - at
        when = (self._t["ago_now"] if delta < 60 else
                self._t["ago_minutes"].replace("%1", str(int(delta // 60))) if delta < 3600 else
                self._t["ago_hours"].replace("%1", str(int(delta // 3600))) if delta < 86400 else
                self._t["ago_days"].replace("%1", str(int(delta // 86400))))
        return self._t["offline"] + " · " + self._t["synced_at"].replace("%1", when)

    def stale(self, seconds):
        now = time.monotonic()
        if now - self._last_sync < seconds:
            return False
        self._last_sync = now
        return True

    def _window_key(self):
        return "window_" + self._edition if self._edition else "window"

    @Property(QSize, constant=True)
    def windowSize(self):
        """As it was left, never larger than the screen of today (an external one unplugged since)."""
        size = self._store.get(self._window_key(), [1100, 760] if self._edition else [1280, 800])
        screen = QGuiApplication.primaryScreen() if isinstance(QGuiApplication.instance(), QGuiApplication) else None
        room = screen.availableSize() if screen is not None else QSize(16384, 16384)
        return QSize(max(900, min(int(size[0]), room.width())), max(580, min(int(size[1]), room.height())))

    # set by plume.py before the window: started with the session (tray only), and the window only hides
    background = False
    keep_running = False

    @Property(bool, constant=True)
    def startHidden(self):
        return self.background

    @Property(bool, constant=True)
    def keepRunning(self):
        return self.keep_running

    # opening with the session (Windows, macOS, Linux without Orneos OS): the Settings' switch and the tray's
    @Property(bool, notify=autostartChanged)
    def autostart(self):
        return system.autostart_enabled()

    @Slot(bool)
    def setAutostart(self, on):
        try:
            system.set_autostart(bool(on))
        except OSError as error:
            print(f"plume: autostart: {error}", flush=True)
        self.autostartChanged.emit()

    @Property(bool, constant=True)
    def windowMaximized(self):
        return bool(self._store.get(self._window_key() + "_maximized" if self._edition else "maximized", False))

    @Slot(int, int, bool)
    def saveWindow(self, width, height, maximized):
        if not maximized:
            self._store.set(self._window_key(), [width, height])
        self._store.set(self._window_key() + "_maximized" if self._edition else "maximized", maximized)

    def handle_args(self, args, activation_token=""):
        """Arguments of `plume`, from the command line or a second launch: a module, mailto:, an .ics,
        --invitations, --date=YYYY-MM-DD (from the clock), --message-id=<id> (a task of Tâches),
        --attach FILE… (« Send with Orneos Mail »), orneos://… (a link to a mail, a note or a task),
        --event=<id>|<start>[|<occurrence>], --contact=<id>, --plan=<address>, --propose=<json>, --new-message|event|contact.
        Files are attached only through --attach: a mailto: link from a web page never attaches anything.
        What belongs to a module of another app (Courrier, Agenda, Contacts on Orneos OS) is handed to it."""
        files = []
        attaching = False
        shown = False

        def here(module, arg):
            """The module in this window (True), or the argument handed to its own app."""
            nonlocal shown
            if module in self._modules:
                self.setModule(module)
                shown = True
                return True
            system.launch(module, arg)
            return False

        for arg in args:
            if attaching and not arg.startswith("--"):
                path = mime.local_path(arg)
                if os.path.isfile(path):
                    files.append(os.path.abspath(path))
                continue
            attaching = arg == "--attach"
            value = arg.split("=", 1)[1] if "=" in arg else ""
            if arg in ("--background", "--attach"):
                continue                           # started with the session: the tray only
            if arg in ("--mail", "--calendar", "--contacts", "--notes", "--tasks", "--passwords", "--ornis", "--meet"):
                if arg[2:] in self._modules:
                    shown = True
                self.setModule(arg[2:])
            elif arg == "--invitations":
                if here("calendar", arg):
                    self.calendarRequested.emit("invitations", "")
            elif arg.startswith("--message-id="):
                if here("mail", arg):
                    self.messageRequested.emit(value)
            elif arg.startswith("--date="):
                if here("calendar", arg):
                    self.calendarRequested.emit("date", value[:10])
            elif arg.startswith("--event="):
                if here("calendar", arg):
                    self.calendarRequested.emit("event", value)
            elif arg.startswith("--contact="):
                if here("contacts", arg) and value.isdigit():
                    self.contactRequested.emit(int(value))
            elif arg.startswith("--plan="):
                if here("calendar", arg):
                    self.planRequested.emit(value)
            elif arg.startswith("--propose="):
                try:
                    event = json.loads(value)
                except ValueError:
                    continue
                if here("calendar", arg):
                    self.eventProposed.emit(event)
            elif arg in ("--new-message", "--new-event", "--new-contact"):
                if here({"message": "mail", "event": "calendar", "contact": "contacts"}[arg[6:]], arg):
                    self.actionRequested.emit(arg[2:].replace("-", "_"))
            elif arg.lower().startswith("otpauth://"):
                system.launch("passwords", arg)     # a site's two-factor code: Mots de passe sets it up
            elif arg.startswith("orneos://"):
                # Windows and macOS hand Plume the links between mails, notes and tasks (orneos-link on Orneos OS)
                links.open_link(arg)
            elif arg.startswith("mailto:"):
                if here("mail", arg):
                    self.composeRequested.emit(arg)
            elif arg.startswith(("webcal:", "webcals:")):
                # a subscription, kept by the cloud: Agenda asks for its name and colour, then the cloud follows it
                if "calendar" in self._modules or system.has_app("calendar"):
                    if here("calendar", arg):
                        self.calendarRequested.emit("subscribe", arg)
                elif not system.spawn(["/usr/libexec/orneos-open", arg]):
                    cloud.open_url(cloud.cloud_link("/apps/calendar/"))
            elif arg.lower().endswith(".ics"):
                if here("calendar", arg):
                    self.importRequested.emit(arg)
        if files:
            if "mail" in self._modules:
                self.setModule("mail")
                self.filesToSend.emit(files)
                shown = True
            else:
                system.launch("mail", "--attach", *files)
        if activation_token:
            # Qt Wayland hands this token to xdg-activation on the next requestActivate()
            os.environ["XDG_ACTIVATION_TOKEN"] = activation_token
        # nothing for this window (all of it went to another app): it stays where it is
        if "--background" not in args and (shown or not args or not self._edition):
            self.raiseRequested.emit()

    # ---- the rest of the desktop -----------------------------------------------------------------------
    @Slot()
    def openConnect(self):
        system.launch("connect")

    @Slot(str)
    def openCloud(self, path):
        cloud.open_url(cloud.cloud_link(path))

    @Slot(str)
    def compose(self, address):
        """Write to someone (an address or a mailto: link), in Plume's composer."""
        uri = address if address.startswith("mailto:") else "mailto:" + address
        self.handle_args([uri])

    @Slot(str)
    def composeInCloud(self, uri):
        """Mail not connected yet in Plume: the cloud's composer, with the same address."""
        cloud.open_url(cloud.cloud_link("/apps/mail/compose?uri=" + urllib.parse.quote(uri, safe="")))

    @Slot(str)
    def planWith(self, address):
        """A new event with this person as guest (from a contact card)."""
        self.handle_args(["--plan=" + address])

    @Slot("QVariantMap")
    def proposeEvent(self, event):
        """An event found by Ornis (in a message): the calendar opens its editor with it, to check and add."""
        event = event.toVariant() if hasattr(event, "toVariant") else dict(event)
        self.handle_args(["--propose=" + json.dumps(event, default=str)])

    @Slot(int, str)
    def showEvent(self, event_id, start):
        """An event in the calendar (from a mail's invitation): its week, its card open."""
        self.handle_args([f"--event={event_id}|{start}"])

    # ---- Notifications (alerts.py, shared with Meet in its own window) ------------------------------------------
    notifyChanged = Signal()

    @js_property(notify=notifyChanged)
    def notifyPrefs(self):
        return alerts.settings()

    @Slot(str, "QVariant")
    def setNotify(self, key, value):
        value = value.toVariant() if hasattr(value, "toVariant") else value
        alerts.save(key, value)
        self.notifyChanged.emit()

    @Slot(str)
    def testSound(self, name):
        """« Écouter »: the sound of a message, of a mail, or the discreet one."""
        alerts.play(name)

    @Slot(result=bool)
    def quietNow(self):
        return alerts.quiet_now()

    @Slot(str, result="QVariantMap")
    def textLinks(self, text):
        """An event's notes: {text without its orneos:// addresses, links: [{url, title, kind, icon}]}, the links
        shown as such (with the mail's subject) rather than as unreadable addresses."""
        clean, found = links.split_text(text)
        icons = {"mail": "mail", "note": "note", "task": "checklist", "photo": "image", "meet": "video"}
        out = []
        for url in found:
            d = links.describe(url)
            kind = d["kind"] or links.parse(url)[0]
            # not in this computer's copy: the subject Plume wrote before it (« Depuis le message « … » »)
            said = re.search(r"[«“„]\s*(.+?)\s*[»”“]\s*\n\s*" + re.escape(url), text or "")
            out.append({"url": url, "kind": kind, "icon": icons.get(kind, "link"),
                        "title": d["title"] or (said.group(1) if said else "") or self._t.get("link_" + kind, self._t["open_link"])})
        return {"text": clean, "links": out}

    @Slot(str, result=str)
    def mailLink(self, message_id):
        """https://app.orneos.eu/apps/orneos/mail/<Message-ID>: the link to a mail that Plume opens in any mailbox (tasks, events, notes)."""
        return links.mail_url(message_id) if str(message_id or "").strip() else ""

    @Slot(str)
    def openUrl(self, url):
        if links.is_link(url):           # a mail, a note, a task… linked from an event or a task: opened here
            links.open_link(url)
            return
        if meeting.join(url):            # « Rejoindre » an Orneos Meet call: the Meet module or app
            return
        if url.startswith(("https://", "http://")):
            cloud.open_url(url)

    @Slot(str, str, bool)
    def meetWith(self, address, name, video):
        """« Discuter » / « Visio » with a contact or a sender: Meet (its module or app) finds their account."""
        args = [f"--to={address}"] + ([f"--name={name}"] if name else []) + (["--video"] if video else [])
        if not system.launch("meet", *args):
            cloud.open_url(cloud.cloud_link("/apps/spreed/"))

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)
        self.toast.emit(self.t["copied"])

    # « À propos » (Settings): the version, this computer, Orneos's pages in the account's language
    SITE_PAGES = {
        "news": {"fr": "nouveautes", "en": "whats-new", "de": "neuigkeiten"},
        "help": {"fr": "aide", "en": "help", "de": "hilfe"},
        "legal": {"fr": "mentions-legales", "en": "legal", "de": "impressum"},
        "sovereignty": {"fr": "souverainete", "en": "data-sovereignty", "de": "datensouveraenitaet"},
    }

    @Property(str, constant=True)
    def version(self):
        from plume_core import VERSION  # noqa: PLC0415
        return VERSION

    @Property(str, constant=True)
    def aboutInfo(self):
        """What support asks for, in one line to copy: Plume's version, the system, the processor."""
        import platform  # noqa: PLC0415
        if system.MACOS:
            os_name = "macOS " + platform.mac_ver()[0]
        elif system.WINDOWS:
            os_name = "Windows " + platform.version()
        else:
            os_name = "Linux " + platform.release()
        return f"Plume {self.version} · {os_name} · {platform.machine()}"

    @Slot(str)
    def openSite(self, page):
        slug = (self.SITE_PAGES.get(page) or {}).get(self._lang)
        if slug:
            cloud.open_url(f"https://orneos.eu/{self._lang}/{slug}")

    @Slot()
    def openAccount(self):
        slug = {"fr": "tableau-de-bord/compte", "en": "dashboard/account", "de": "dashboard/konto"}[self._lang]
        cloud.open_url(f"https://orneos.eu/{self._lang}/{slug}")

    @Slot(str, result="QVariantList")
    def searchAll(self, query):
        """Ctrl+K: unified search across mails, events, contacts, notes, tasks, Meet, and password titles."""
        server = self._account[0] if self._account else ""
        items = links.search_all(query, server, limit=4, nearest=self._nearest)
        icons = {"mail": "mail", "event": "calendar", "contact": "contacts", "note": "note",
                 "task": "checklist", "meet": "video", "password": "key"}
        labels = {k: self._t.get(f"palette_kind_{k}", k) for k in icons}
        for it in items:
            it["icon"] = icons.get(it["kind"], "search")
            it["kindLabel"] = labels.get(it["kind"], "")
        return items

    @staticmethod
    def _nearest(ics):
        """{start, rid, allDay} of the next occurrence of an event, else its last one."""
        from plume_core import ical  # noqa: PLC0415
        now = datetime.now(ical.local_zone())
        for since, until, last in ((now, now + timedelta(days=400), 0), (now - timedelta(days=800), now, -1)):
            found = sorted(ical.occurrences(ics, since, until), key=lambda o: o["startTs"])
            if found:
                return found[last]
        return None

    @Slot(str, str, str)
    def openItem(self, kind, ref, url=""):
        """Ctrl+K: open a search result directly in its module or app."""
        if kind == "mail" and ref:
            self.handle_args(["--mail", f"--message-id={ref}"])
        elif kind == "event" and ref:
            self.handle_args(["--calendar", f"--event={ref}"])
        elif kind == "contact" and ref.isdigit():
            if "contacts" in self._modules:
                self.setModule("contacts")
                self.contactRequested.emit(int(ref))
            else:
                system.launch("contacts", f"--contact={ref}")
        elif kind == "password" and ref:
            system.launch("passwords", f"--show={ref}")
        elif url:
            links.open_link(url)

    @Slot(str, result="QVariantList")
    def parseLinks(self, payload):
        """Parse an application/x-orneos-link JSON or plain URL into [{url, title, kind}]."""
        return links.decode(payload)

    @Slot(str, str, result=bool)
    def addTaskFromLink(self, title, url):
        """A task from a dragged mail, note or event: the « Nouvelle tâche » dialog, filled, to check and add."""
        if not system.has_app("tasks"):
            self.toast.emit(self._t["app_missing"])
            return False
        self.taskProposed.emit({"title": (title or "").strip(), "url": url or ""})
        return True

    @Slot(str, str, result=bool)
    def addTaskFromMail(self, subject, message_id):
        """« Créer une tâche » on a mail: the dialog, with the mail linked (a click on it in Tâches opens it here)."""
        return self.addTaskFromLink(subject, links.mail_url(message_id) if message_id else "")

    @Slot(str, str, str, str)
    @Slot(str, str, str, str, str)
    def addTaskFromPassage(self, title, due, subject, message_id, notes=""):
        """What Ornis found to do in a mail (« Envoyer le plan », « 2027-01-04 »), or a passage picked in it (its words
        in the notes): the same dialog, with its date"""
        if not system.has_app("tasks"):
            self.toast.emit(self._t["app_missing"])
            return
        self.taskProposed.emit({"title": title.strip(), "due": due, "linkTitle": subject.strip(), "notes": notes,
                                "url": links.mail_url(message_id) if message_id else ""})

    @Slot(str, result=str)
    def mailLink(self, message_id):
        return links.mail_url(message_id) if message_id else ""

    @Slot(result="QVariantMap")
    def taskLists(self):
        """The lists of Tâches a task can go to ({lists: [{text, value, color}], chosen}), read from its copy."""
        path = system.DATA / "tasks.db"
        out = []
        if path.exists():
            try:
                db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
                db.row_factory = sqlite3.Row
                try:
                    rows = db.execute("SELECT href, name, color, events FROM lists WHERE state <> 'deleted' AND readonly = 0 "
                                      "ORDER BY ord, name").fetchall()
                finally:
                    db.close()
                out = [{"text": r["name"] or self._t["tasks"], "value": r["href"], "color": r["color"] or "", "events": r["events"]}
                       for r in rows]
            except sqlite3.Error:
                out = []
        chosen = str(self._store.get("pref_task_list", "") or "")
        if not any(l["value"] == chosen for l in out):
            try:
                chosen = str(json.loads((cloud.CFG.parent / "tasks.json").read_text(encoding="utf-8")).get("default_list") or "")
            except (OSError, ValueError, AttributeError):
                chosen = ""
        if not any(l["value"] == chosen for l in out):
            chosen = next((l["value"] for l in out if not l["events"]), out[0]["value"] if out else "")
        return {"lists": [{k: l[k] for k in ("text", "value", "color")} for l in out], "chosen": chosen}

    @Slot("QVariantMap", result=bool)
    def addTask(self, fields):
        """The task of the dialog, made by Tâches (its module here, or its app): title, list, due, priority,
        flagged, notes, links [{url, title}]. The list chosen is the next one's."""
        fields = fields.toVariant() if hasattr(fields, "toVariant") else dict(fields)
        title = str(fields.get("title") or "").strip()
        if not title:
            return False
        item = {"title": title}
        for k in ("due", "notes", "list"):
            if fields.get(k):
                item[k] = str(fields[k])
        if int(fields.get("priority") or 0):
            item["priority"] = int(fields["priority"])
        if fields.get("flagged"):
            item["flagged"] = True
        found = [{"url": str(l.get("url") or ""), "title": str(l.get("title") or "")}
                 for l in (fields.get("links") or []) if isinstance(l, dict) and l.get("url")]
        # a mail, a note, a task, a photo, a Meet conversation: a link of the task; a web address: its URL
        if [l for l in found if links.is_link(l["url"])]:
            item["links"] = [l for l in found if links.is_link(l["url"])]
        web = next((l["url"] for l in found if not links.is_link(l["url"]) and l["url"].startswith(("https://", "http://"))), "")
        if web:
            item["url"] = web
        ok = system.launch("tasks", "--add-json", json.dumps([item]))
        if ok:
            if item.get("list"):
                self.setPref("task_list", item["list"])
            self.toast.emit(self._t["task_added"])
        else:
            self.toast.emit(self._t["app_missing"])
        return ok

    @Slot("QVariantMap")
    def planFromMail(self, event):
        """« Ajouter à l'agenda » on a mail: the event editor opens over the mail (no switch to Agenda), with the
        mail linked in its notes; Ornis fills the date when the event has none yet."""
        event = event.toVariant() if hasattr(event, "toVariant") else dict(event)
        self.eventProposed.emit(event)

    @Slot(result="QVariantMap")
    def morningBriefData(self):
        """Gather today's events, top unread inbox mails, and priority open tasks in <20 ms from local caches."""
        from plume_core import ical  # noqa: PLC0415 - icalendar is slow to load, and only read here
        tz = ical.local_zone()
        now = datetime.now(tz)
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = (today + timedelta(days=1)).replace(tzinfo=tz)       # 23 or 25 hours on the days the clock changes
        day_end = int(tomorrow.timestamp())
        events, mails, tasks_out = [], [], []
        try:
            for r in self._store.query(
                    "SELECT e.id, e.ics FROM events e JOIN collections c ON c.id = e.collection_id WHERE c.enabled = 1 "
                    "AND e.start_ts < ? AND (e.end_ts IS NULL OR e.end_ts >= ?)", (day_end, int(today.timestamp()))):
                for o in ical.occurrences(r["ics"], today, tomorrow, set(self._store.get("my_addresses", []) or [])):
                    if o["myStatus"] == "DECLINED" or not o["allDay"] and o["endTs"] <= now.timestamp():
                        continue                     # refused, or over already
                    before = o["startTs"] < today.timestamp()
                    events.append({"id": r["id"], "ref": f"{r['id']}|{o['start'][:16]}|{o['rid']}",
                                   "title": o["title"] or self._t["untitled"], "allDay": o["allDay"],
                                   "time": self._t["all_day_short"] if o["allDay"] or before else o["start"][11:16],
                                   "ts": 0 if o["allDay"] else o["startTs"]})
            events = sorted(events, key=lambda e: (e["ts"], e["title"]))[:8]
            for r in self._store.query("SELECT m.message_id, m.subject, m.from_name, m.from_email FROM messages m "
                                       "JOIN mail_folders f ON f.id = m.folder_id "
                                       "WHERE f.role = 'inbox' AND m.seen = 0 ORDER BY m.date_ts DESC LIMIT 5"):
                mails.append({"ref": r["message_id"], "title": r["subject"] or self._t["subject_empty"],
                              "from": r["from_name"] or r["from_email"] or ""})
        except sqlite3.Error:
            pass
        t_path = system.DATA / "tasks.db"
        if t_path.exists():
            try:
                tdb = sqlite3.connect(f"file:{t_path}?mode=ro", uri=True, timeout=1)
                tdb.row_factory = sqlite3.Row
                try:
                    rows = tdb.execute("SELECT uid, data FROM tasks WHERE deleted = 0 ORDER BY rowid DESC").fetchall()
                finally:
                    tdb.close()
                for r in rows:
                    try:
                        d = json.loads(r["data"] or "{}")
                    except ValueError:
                        continue
                    due, priority = int(d.get("due_ts") or 0), int(d.get("priority") or 0)
                    if d.get("done") or d.get("cancelled") or not d.get("title") or due >= day_end and not priority:
                        continue
                    # iCalendar: 1 is the highest, 9 the lowest, 0 none
                    tasks_out.append({"uid": r["uid"], "title": str(d["title"]), "due": bool(due and due < day_end),
                                      "marks": ical.priority_marks(priority),
                                      "order": (not (due and due < day_end), priority or 10, due or day_end)})
                tasks_out = sorted(tasks_out, key=lambda t: t["order"])[:5]
                for t in tasks_out:
                    t.pop("order")
            except (sqlite3.Error, TypeError, ValueError):
                pass
        intro = {
            "fr": f"Fais-moi un brief clair et motivant de ma journée ({now.strftime('%d/%m/%Y')}) :",
            "en": f"Give me a clear, motivating brief for my day ({now.strftime('%Y-%m-%d')}):",
            "de": f"Gib mir ein klares, motivierendes Briefing für meinen Tag ({now.strftime('%d.%m.%Y')}):",
        }[self._lang]
        prompt_parts = [intro]
        if events:
            prompt_parts.append(self._t["brief_events"] + " : " + "; ".join(f"{e['time']} {e['title']}" for e in events))
        if mails:
            prompt_parts.append(self._t["brief_mails"] + " : " + "; ".join(f"{m['title']} ({m['from']})" for m in mails))
        if tasks_out:
            prompt_parts.append(self._t["brief_tasks"] + " : " + "; ".join(t["title"] for t in tasks_out))
        return {"events": events, "mails": mails, "tasks": tasks_out, "prompt": "\n".join(prompt_parts)}

    @Slot(str)
    def askOrnis(self, question):
        # Orneos OS: the top-bar applet (Super+O); Plume: its Ornis module; else the cloud's assistant
        question = question.strip()
        if system.in_process("ornis"):
            system.launch("ornis", *(["--ask=" + question] if question else []))
        elif not system.spawn(["/usr/libexec/orneos-ornis", "--ask", question] if question
                              else ["/usr/libexec/orneos-ornis", "--open"]):
            cloud.open_url(cloud.cloud_link("/apps/assistant/"))

    @staticmethod
    def _spawn(cmd):
        system.spawn(cmd)
