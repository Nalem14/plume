"""The « Apps » panel of Plume (qml/suite/AppsPanel.qml): every app of Orneos, its search and the pinned ones.

The list is the one of the site and of the cloud (design/apps/catalogue.json, by os/tools/apps.py: apps.json), so an app
has the same name, colour, drawing and search words everywhere. An app Plume has a module for opens here; the others
open in the browser at their own address, signed in. The search is the one of design/apps/panel.js: change both.
"""
import json
import os
import threading
from pathlib import Path
from urllib.parse import quote, urlsplit

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import cloud
import pins
import system
from plume_core.store import fold
from qmlvalue import js_property

# written by os/tools/apps.py (PLUME_CATALOGUE: the tests' own)
CATALOGUE = Path(os.environ.get("PLUME_CATALOGUE") or system.SHARE / "orneos" / "apps.json")
# the apps of the cloud Plume shows itself (the assistant is the Ornis module)
MODULE = {"mail": "mail", "calendar": "calendar", "contacts": "contacts", "notes": "notes", "tasks": "tasks",
          "passwords": "passwords", "assistant": "ornis", "meet": "meet", "photos": "photos"}
OTHER = "other"
SAVE_MS = 350                 # a few pins clicked in a row are one save


def plain(text):
    """As typed or as written: no accents, no capitals, a straight or curly apostrophe is a space."""
    return fold(str(text)).replace("’", " ").replace("'", " ").strip()


def near(q, word):
    """One slip of the fingers: a letter wrong, missing, too many, or two swapped."""
    if len(q) < 4 or len(word) < len(q) - 1:
        return False
    i = 0
    while i < min(len(q), len(word)) and q[i] == word[i]:
        i += 1
    rest = word[i:]
    return (word[i + 1:].startswith(q[i + 1:]) or rest.startswith(q[i + 1:]) or word[i + 1:].startswith(q[i:])
            or (q[i:i + 2] == word[i:i + 2][::-1] and len(q[i:i + 2]) == 2 and word[i + 2:].startswith(q[i + 2:])))


def score(q, app):
    return max(_score(q, plain(name), app["words"]) for name in {app["name"], app["also"]})


def _score(q, name, text):
    words = text.split()
    if name.startswith(q):
        return 100
    if " " + q in " " + name:
        return 85
    if any(w.startswith(q) for w in words):
        return 70
    if len(q) > 2 and q in text:
        return 55
    if len(q) > 1 and q in name:
        return 45
    return 30 if near(q, name) or any(near(q, w) for w in words) else 0


class Apps(QObject):
    pinsChanged = Signal()
    refused = Signal()                       # the cloud would not have the pins: the list is as before
    _read = Signal(object, object)           # account, pins
    _sent = Signal(object, str)              # account, answer

    def __init__(self, plume):
        super().__init__()
        self._plume = plume
        self._data = self._load()
        self._by_key = {a["key"]: a for a in self._data["apps"]}
        self._account = plume.account()
        self._pins, _ = pins.kept(self._account)
        self._before = self._pins            # as the cloud has them, while a change is on its way
        self._reading = False
        self._sending = False
        self._read.connect(self._on_read)
        self._sent.connect(self._on_sent)
        self._save = QTimer(self)
        self._save.setSingleShot(True)
        self._save.setInterval(SAVE_MS)
        self._save.timeout.connect(self._send)
        plume.accountChanged.connect(self._other_account)
        QTimer.singleShot(5000, self.refresh)

    # ---- the list ------------------------------------------------------------------------------------------
    def _load(self):
        try:
            data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        lang, mine = self._plume.lang, set(self._plume.modules)
        if self._plume.edition:              # Orneos OS: the others are apps of their own, on this computer
            mine |= {m for m in MODULE.values() if system.has_app(m)}

        def name(names):
            return names.get(lang) or names["en"]
        groups = {key: name(names) for key, names in data.get("groups", {}).items()}
        apps = []
        for a in data.get("apps", []):
            module = MODULE.get(a["id"], "")
            here = module in mine
            label = name(a["names"])
            host = urlsplit(a["url"]).netloc
            # drive.orneos.eu/apps/files/ is shown as drive.orneos.eu
            address = host if a["cloud"] and host != "app.orneos.eu" else host + urlsplit(a["url"]).path.rstrip("/")
            apps.append({"key": a["id"], "also": label,          # a module: the name it has on Plume's rail (« Courrier »)
                         "name": self._plume.t.get(module, label) if here else label,
                         "short": self._plume.t.get(module, label) if here else name(a.get("short") or a["names"]),
                         "group": a["group"], "groupName": groups.get(a["group"], ""), "family": a["family"],
                         "words": a["words"], "more": bool(a.get("more")), "icon": a["icon"], "glyph": a["glyph"], "address": address,
                         "url": a["url"], "cloud": bool(a["cloud"]), "module": module if here else ""})
        actions = [{"key": c["app"], "path": c["path"], "name": name(c["names"]), "words": c["words"]} for c in data.get("actions", [])]
        return {"search": data.get("search", ""), "default": data.get("default_pins", []),
                "groups": [{"key": key, "name": label} for key, label in groups.items()], "actions": actions, "apps": apps}

    @js_property(constant=True)
    def groups(self):
        return self._data["groups"]

    @js_property(constant=True)
    def all(self):
        """[{key, name, short, group, groupName, family, glyph (SVG), more, address, module ("": in the browser)}]"""
        return self._data["apps"]

    # ---- what is typed --------------------------------------------------------------------------------------
    @Slot(str, result="QVariantMap")
    def find(self, text):
        """{apps: [app + {by}], actions: […]}: the best six; `by`: the word that found it when it is not its name."""
        q = plain(text)
        if not q:
            return {"apps": [], "actions": []}
        shown = self.shown()
        found = sorted(((score(q, a), a) for a in self._data["apps"]), key=lambda r: -(r[0] + (4 if r[1]["key"] in shown else 0)))
        found = [{**a, "by": "" if q in plain(a["name"]) or q in plain(a["also"]) else next((w for w in a["words"].split() if w.startswith(q)), "")}
                 for s, a in found if s][:6]
        top = found[0]["key"] if found else ""
        actions = [{**c, "app": self._by_key[c["key"]]["name"], "family": self._by_key[c["key"]]["family"],
                    "module": self._by_key[c["key"]]["module"], "address": self._by_key[c["key"]]["address"]}
                   for c in self._data["actions"] if c["key"] in self._by_key
                   and (c["key"] == top or " " + q in f" {plain(c['name'])} {c['words']}")][:4]
        return {"apps": found, "actions": actions}

    # ---- opening -------------------------------------------------------------------------------------------
    @Slot(str)
    @Slot(str, str)
    def open(self, key, path=""):
        """In the browser, at the app's own address (path: a page of it, « compose », « new »)."""
        app = self._by_key.get(key)
        if app:
            url = app["url"].rstrip("/") + "/" + path if path else app["url"]
            cloud.open_url(cloud.app_link(url) if app["cloud"] else url)

    @Slot(str, str)
    def act(self, key, path):
        """« Nouveau message », « Nouvelle note »…: in the module when Plume has it, else in the browser."""
        app = self._by_key.get(key)
        if not app or not app["module"]:
            self.open(key, path)
        elif key in ("mail", "calendar"):
            self._plume.handle_args(["--new-message" if key == "mail" else "--new-event"])
        else:
            system.launch(app["module"], "--new")

    @Slot(str)
    def openWeb(self, text):
        cloud.open_url(self._data["search"] + "?q=" + quote(text.strip(), safe=""))

    # ---- the pinned apps -----------------------------------------------------------------------------------
    def shown(self):
        return self._data["default"] if self._pins is None else self._pins

    @js_property(notify=pinsChanged)
    def pins(self):
        """The keys, in order (those of other clients this version does not know left out)."""
        return [key for key in self.shown() if key in self._by_key]

    @js_property(notify=pinsChanged)
    def row(self):
        """The pinned apps that are not on Plume's rail: the row at the top of the panel."""
        rail = set() if self._plume.edition else {m for m in self._plume.modules if m != "photos"}
        return [self._by_key[key] for key in self.pins if self._by_key[key]["module"] not in rail]

    @js_property(notify=pinsChanged)
    def touched(self):
        """The person has chosen pins of their own (the hint is no longer needed)."""
        return self._pins is not None

    def _other_account(self):
        account = self._plume.account()
        if account == self._account:
            return
        self._save.stop()
        self._account = account
        self._pins, _ = pins.kept(account)
        self._before = self._pins
        self.pinsChanged.emit()
        self.refresh()

    @Slot()
    def refresh(self):
        """What another device pinned (when the panel opens: the copy shows at once, the cloud's answer follows)."""
        if not self._account or self._reading or self._sending or self._save.isActive():
            return
        self._reading = True
        account = self._account
        threading.Thread(target=lambda: self._read.emit(account, pins.read(account)), daemon=True).start()

    def _on_read(self, account, found):
        self._reading = False
        if account == self._account and not self._save.isActive() and not self._sending and found != self._pins:
            self._pins = self._before = found
            self.pinsChanged.emit()

    def _change(self, keys):
        self._pins = pins.clean(keys)
        if self._account:                    # at once: Plume closed before it is sent keeps it
            pins.keep(self._account, self._pins, waiting=True)
        self.pinsChanged.emit()
        self._save.start()

    @Slot(str)
    def toggle(self, key):
        now = list(self.shown())
        if key in now:
            now.remove(key)
        elif key in self._by_key:
            now.append(key)
        self._change(now)

    @Slot(str, str, bool)
    def move(self, key, by, after):
        """key next to `by` (dragged along the row, or Ctrl+← / →)."""
        now = [k for k in self.shown() if k != key]
        if key == by or by not in now:
            return
        now.insert(now.index(by) + (1 if after else 0), key)
        if now != list(self.shown()):
            self._change(now)

    def _send(self):
        if not self._account:
            return
        if self._sending:                    # one at a time, the last list wins
            self._save.start()
            return
        self._sending = True
        account, wanted = self._account, list(self._pins or [])
        threading.Thread(target=lambda: self._sent.emit(account, pins.send(account, wanted)), daemon=True).start()

    def _on_sent(self, account, answer):
        self._sending = False
        if account != self._account:
            return
        if answer != "refused":
            if not self._save.isActive():
                self._before = self._pins
            return
        self._save.stop()
        self._pins = self._before
        pins.keep(account, self._pins)
        self.pinsChanged.emit()
        self.refused.emit()
