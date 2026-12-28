"""What the QML sees of the window: the account Connect stored, small preferences, dates in words, links.
(Tâches)

The account is the app password of Orneos Connect (cloud.account()); its files are watched, so connecting,
reconnecting or signing out elsewhere shows here without a restart.
"""
import json
import os
from datetime import datetime

from PySide6.QtCore import QFileSystemWatcher, QObject, Property, QSize, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

import cloud
import system
from qmlvalue import js_property
from tasks_core.strings import language, strings
from tasks_core.words import Words

CONFIG = cloud.CFG.parent / "tasks.json"
# what belongs to this computer; the settings of Tâches itself are the account's (wishes.py)
PREFS = {
    "notify": True,              # reminders as notifications
    "badge": True,               # today's count on the icon
    "last": {},                  # the page shown last
    "focus": {},                 # « Se concentrer » under way
    "work_hidden": "",           # the paused timer put away from the bar
    "board": "",                 # the Kanban board last used
}
# what an older Tâches kept here: brought once to the account (wishes.bring), then left alone
OLD = ("smart_lists", "tiles", "tiles_hidden", "default_list", "collapsed")
OLD_START = ("sort_", "sections_")


def initials(name):
    parts = [p for p in str(name).replace(".", " ").replace("_", " ").split() if p]
    if not parts:
        return "?"
    return parts[0][:2].upper() if len(parts) == 1 else (parts[0][0] + parts[-1][0]).upper()


class App(QObject):
    accountChanged = Signal()
    prefsChanged = Signal()
    toast = Signal(str)
    raiseRequested = Signal()
    showRequested = Signal(str)             # a note to open (KRunner, --show, a link from Tâches)
    actionRequested = Signal(str, str)      # "new" | "view" | "search" | "add" | "addjson", value

    def __init__(self):
        super().__init__()
        self._t = strings()
        self._lang = language()
        try:
            self._config = json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._config = {}
        if not isinstance(self._config, dict):
            self._config = {}
        self._prefs = dict(PREFS)
        self._prefs.update({k: v for k, v in self._config.items() if k in PREFS and isinstance(v, type(PREFS[k]))})
        self.w = Words(self._lang)
        self._account = None
        self._profile = {}
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._files_changed)
        self._watcher.fileChanged.connect(self._files_changed)
        cloud.CFG.parent.mkdir(parents=True, exist_ok=True)
        self._watcher.addPath(str(cloud.CFG.parent))
        self._files_changed()

    # ---- account ---------------------------------------------------------------------------------------
    def _files_changed(self, *_):
        for path in (cloud.CFG, cloud.TOKEN):
            if path.exists() and str(path) not in self._watcher.files():
                self._watcher.addPath(str(path))
        account = cloud.account_now(self._account)
        if account != self._account:
            self._account = account
            self._profile = {}
            self.accountChanged.emit()

    def account(self):
        return self._account

    def set_profile(self, profile):
        self._profile = profile or {}
        self.accountChanged.emit()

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

    # ---- texts, preferences, window --------------------------------------------------------------------
    @js_property(constant=True)
    def t(self):
        return self._t

    @js_property(constant=True)
    def words(self):
        return self.w.table()

    @Slot(str, "QVariantMap", result=str)
    def say(self, key, values):
        """A text of the web's own table with its blanks filled: app.say("nOfM", {n: 2, m: 5})."""
        return self.w.say(key, **{k: int(v) if isinstance(v, float) and v.is_integer() else v for k, v in values.items()})

    @Slot(str, int, result=str)
    def count(self, key, n):
        return self.w.count(key, n)

    @Property(str, constant=True)
    def lang(self):
        return self._lang

    @js_property(notify=prefsChanged)
    def prefs(self):
        return dict(self._prefs)

    def pref(self, key):
        return self._prefs.get(key, PREFS.get(key))

    @Slot(str, "QVariant")
    def setPref(self, key, value):
        if key not in PREFS:
            return
        value = value.toVariant() if hasattr(value, "toVariant") else value
        if self._prefs.get(key) == value:
            return
        self._prefs[key] = value
        self._config[key] = value
        self._write()
        self.prefsChanged.emit()

    def old_prefs(self):
        return {k: v for k, v in self._config.items() if k in OLD or k.startswith(OLD_START)}

    def _write(self):
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            part = CONFIG.with_suffix(".part")          # whole or not at all: a full disk does not lose the settings
            part.write_text(json.dumps(self._config))
            os.replace(part, CONFIG)
        except OSError:
            pass

    @Property(QSize, constant=True)
    def windowSize(self):
        size = self._config.get("window")
        if not (isinstance(size, list) and len(size) == 2):
            size = [1180, 760]
        return QSize(max(760, int(size[0])), max(500, int(size[1])))

    @Slot(int, int)
    def saveWindow(self, width, height):
        self._config["window"] = [width, height]
        self._write()

    # ---- the rest of the desktop -----------------------------------------------------------------------
    @Slot(str)
    def openUrl(self, url):
        if url.startswith(("https://", "http://", "mailto:", "tel:", "webcal:")):
            cloud.open_url(url)

    @Slot(str)
    def openCloud(self, path):
        cloud.open_url(cloud.cloud_link(path or "/apps/orneos_tasks/"))

    @Slot(str)
    def openFile(self, path):
        if path and os.path.exists(path):
            system.open_url(path)

    @Slot()
    def openConnect(self):
        system.launch("connect")

    @Slot()
    def openNotes(self):
        system.launch("notes")

    @Slot()
    def openPlume(self):
        system.launch("mail")

    @staticmethod
    def _spawn(cmd):
        system.spawn(cmd)

    def handle_args(self, args, activation_token=""):
        """--show=UID, --new, --view=day|week|all|list:<href>|…, --search=WORDS, --add TEXT (natural language, from
        KRunner), --add-json JSON (from Notes), --refresh (Plume tagged a mail « À faire »), --place=JSON, --tick=UID, --back=MARK (from the Agenda), --agent (no window:
        reminders only)."""
        show = "--agent" not in args
        actions, i = [], 0
        while i < len(args):
            arg = args[i]
            if arg.startswith("--show="):
                actions.append(("show", arg.split("=", 1)[1]))
            elif arg == "--new":
                actions.append(("new", ""))
            elif arg.startswith(("--view=", "--search=")):
                actions.append((arg[2:].split("=", 1)[0], arg.split("=", 1)[1]))
            elif arg == "--refresh":
                actions.append(("refresh", ""))
                show = False
            elif arg.startswith(("--place=", "--tick=", "--back=")):         # from the Agenda: no window
                actions.append((arg[2:].split("=", 1)[0], arg.split("=", 1)[1]))
                show = False
            elif arg in ("--add", "--add-json") and i + 1 < len(args):
                actions.append(("add" if arg == "--add" else "addjson", args[i + 1]))
                show = False
                i += 1
            i += 1
        if activation_token:
            os.environ["XDG_ACTIVATION_TOKEN"] = activation_token
        if show:
            self.raiseRequested.emit()          # first: the window exists for what follows
        for action, value in actions:
            if action == "show":
                self.showRequested.emit(value)
            else:
                self.actionRequested.emit(action, value)

    @Slot(result=str)
    def clipboard(self):
        return QGuiApplication.clipboard().text()

    @Slot(result=str)
    def clipboardImage(self):
        """A picture copied (a screenshot): kept in a file for Ornis to read, "" when there is none."""
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            return ""
        path = system.CACHE / "tasks-pasted.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path) if image.save(str(path)) else ""

    @Slot(result=str)
    def modifier(self):
        """The key held during a click on the list: "shift" (a range), "ctrl" (one more), or ""."""
        held = QGuiApplication.queryKeyboardModifiers()
        if held & Qt.KeyboardModifier.ShiftModifier:
            return "shift"
        return "ctrl" if held & Qt.KeyboardModifier.ControlModifier else ""

    @Slot(str, int, result=str)
    def plural(self, key, count):
        """A count in words: "1 note", "3 notes" (French takes the singular for 0 and 1)."""
        one, _, many = self._t.get(key, "").partition("|")
        text = one if (count <= 1 if self._lang == "fr" else count == 1) or not many else many
        return text.replace("%1", str(count))

    def _day(self, tm):
        months = self._t["months_long"].split(",")
        if self._lang == "en":
            return f"{months[tm.month - 1]} {tm.day}, {tm.year}"
        if self._lang == "de":
            return f"{tm.day}. {months[tm.month - 1]} {tm.year}"
        return f"{tm.day} {months[tm.month - 1]} {tm.year}"

    @Property(bool, constant=True)
    def month_first(self):
        """12/11 is the 11th of December in the US, the 12th of November elsewhere."""
        return os.environ.get("LC_TIME", os.environ.get("LANG", "")).startswith("en_US")

    @Slot(int, result=str)
    def clock(self, timestamp):
        moment = datetime.fromtimestamp(int(timestamp))
        return system.clock12(moment).lower() if self.month_first else moment.strftime("%H:%M")

    @Slot(int, result=str)
    def long(self, timestamp):
        """Above the note: « 20 octobre 2026 à 14:32 »."""
        if not timestamp:
            return ""
        moment = datetime.fromtimestamp(int(timestamp))
        clock = moment.strftime("%H:%M") if self._lang != "en" else system.clock12(moment)
        return self._t["date_at"].replace("%1", self._day(moment)).replace("%2", clock)
