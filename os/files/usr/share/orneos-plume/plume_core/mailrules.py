"""Sorting in Courrier, as in Orneos Mail in the browser: the filters of the server and the quick actions
(nextcloud/apps/inbox: inbox-settings.js › filters, inbox-organize.js › quick actions).

The Orneos box: both live in the cloud, the same list as on the web. A copy is kept here, shown at once and used offline;
what the person changes shows at once too, then goes to the cloud, one change after the other. A filter is always changed
on the list the server has now, never on the copy. What the cloud refuses comes back in its editor (refused).
An external box (Gmail, Free…): its quick actions stay on this computer; its filters are its provider's.

A step or a filter names a tag by its IMAP keyword and a folder by its path in clear (« Clients/Été »), here as on the
server: the numbers the cloud gives them are looked up only when a quick action is saved.
"""
import copy
import sys
import threading
import time
import uuid

from PySide6.QtCore import QObject, Property, Signal, Slot

from plume_core import cloudmail, imap
from qmlvalue import js_property

ORNEOS = "orneos"
CACHE = "mail_rules_cloud"
HERE = "mail_quick_here"                    # {box: [action]}, the external boxes'
STEPS = ("markAsRead", "markAsUnread", "markAsFavorite", "markAsImportant", "applyTag", "removeTags", "markAsSpam",
         "moveThread", "deleteThread")
FINAL = ("markAsSpam", "moveThread", "deleteThread")      # the message leaves: the cloud refuses any step after these
FOLLOW_UP = "$follow_up"                    # « En attente de réponse », Ornis's: never offered, never taken off


def plain(value):
    """What QML gives, as the cloud wants it: lists and dicts, whole numbers without « .0 »"""
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class MailRules(QObject):
    changed = Signal()                            # what is listed differs (the lines are made again)
    stateChanged = Signal()
    refused = Signal(str, str, "QVariantMap")     # "filter" or "quick", the box, what was being saved
    filterWanted = Signal("QVariantMap")          # the filter to write in its editor (from the menu of a message)
    _main = Signal(object)

    def __init__(self, plume, store, mail):
        super().__init__(mail)
        self._plume, self._store, self._mail = plume, store, mail
        self._t = plume.t
        self._lock = threading.Lock()
        self._todo = []
        self._running = False
        self._waiting = 0                   # changes the cloud has not answered yet: what is read meanwhile is older
        self._reading = False
        self._failed = False
        self._real = {}                     # an action just made: its id here → the cloud's
        self._main.connect(lambda fn: fn())
        mail.cloudSynced.connect(self.refresh)
        mail.boxesChanged.connect(self.changed)
        mail.changed.connect(self._account_seen)
        mail.boxRemoved.connect(self.forget_box)
        mail.custom_labels = self.custom_labels
        self._seen = None

    # ---- the copy of what the cloud has ------------------------------------------------------------------
    def _owner(self):
        return self._mail._owner()

    def _cache(self):
        kept = self._store.get(CACHE)
        return kept if isinstance(kept, dict) and kept.get("owner") == self._owner() else {"owner": self._owner()}

    def _keep(self, **values):
        before = self._cache()
        now = dict(before, **values)
        if now != before:
            self._store.set(CACHE, now)
            if values.get("filters") is not None:
                self._store.set("mail_always_archive_cloud", cloudmail.always_of(values["filters"]))
            self.changed.emit()
        self.stateChanged.emit()

    def _account_seen(self):
        """The cloud's account became known (or another one): its lists are read"""
        now = (self._owner(), self._mail._cloud_account_id())
        if now != self._seen:
            self._seen = now
            self._failed = False
            self.changed.emit()
            self.stateChanged.emit()
            if now[1] and not self._mail._passive:
                self.refresh()

    # ---- one thing after the other, in a thread -----------------------------------------------------------
    def _later(self, work, then, change=True):
        account = self._plume.account()
        account_id = self._mail._cloud_account_id()
        if not account or not account_id:
            then(None)
            return
        self._waiting += change
        with self._lock:
            self._todo.append((account, account_id, work, then, change))
            if self._running:
                return
            self._running = True
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self):
        while True:
            with self._lock:
                if not self._todo:
                    self._running = False
                    return
                account, account_id, work, then, change = self._todo.pop(0)
            try:
                value = work(account, account_id)
            except Exception as error:  # noqa: BLE001 - an answer of another shape: as if the cloud had not answered
                print("plume: mail rules:", type(error).__name__, error, file=sys.stderr)
                value = None

            def back(account=account, then=then, value=value, change=change):
                self._waiting -= change
                if account == self._plume.account():
                    then(value)
            try:
                self._main.emit(back)
            except RuntimeError:            # Plume closed meanwhile
                return

    @Slot()
    @Slot(bool)
    def refresh(self, fresh=False):
        """Reads what the web changed. fresh: the folders too (the settings are open)."""
        if self._reading or not self._mail._cloud_account_id():
            return
        self._reading = True

        def work(account, account_id):
            return {"tags": cloudmail.tags(account), "folders": cloudmail.mailboxes(account, account_id, fresh),
                    "quick": cloudmail.quick_actions(account, account_id), "filters": cloudmail.filters(account, account_id)}

        def then(found):
            self._reading = False
            found = found or {}
            self._failed = found.get("filters") is None
            if self._waiting:               # something changed here since: read again once the cloud has it
                self.stateChanged.emit()
                return
            self._keep(**{k: v for k, v in found.items() if v is not None})
        self._later(work, then, change=False)
        self.stateChanged.emit()

    @Property(str, notify=stateChanged)
    def state(self):
        """"ready", "loading" (never read yet), "failed" (never read, and the cloud does not answer)"""
        if self._cache().get("filters") is not None:
            return "ready"
        return "failed" if self._failed and not self._reading else "loading"

    # ---- tags and folders, to choose from -------------------------------------------------------------------
    def _tag_name(self, label):
        if label in imap.TAGS:
            return self._t[f"tag_{imap.TAGS.index(label) + 1}"]
        return next((t["name"] for t in self._cache().get("tags") or [] if t["label"] == label), "")

    @Slot(str, bool, result="QVariantList")
    def tagChoices(self, box, important):
        """[{text, value: the keyword, number (1 to 5) or color}]. important: « Important » too (a quick action has its own
        step for it)"""
        out = [{"text": self._t[f"tag_{n}"], "value": tag, "number": n} for n, tag in enumerate(imap.TAGS, start=1)
               if important or n > 1]
        if box == ORNEOS:
            out += [{"text": t["name"] or t["label"], "value": t["label"], "color": t["color"] or "#8A94A6", "number": 0}
                    for t in self._cache().get("tags") or [] if t["label"] not in imap.TAGS and t["label"] != FOLLOW_UP]
        return out

    def custom_labels(self):
        """The keywords of the tags made on the web: Plume does not show them, « retirer toutes » takes them off too"""
        return [t["label"] for t in self._cache().get("tags") or [] if t["label"] not in imap.TAGS and t["label"] != FOLLOW_UP]

    def _folders(self, box):
        rows = self._store.query("SELECT id, path, role, full FROM mail_folders WHERE box = ? AND noselect = 0", (box,))
        order = {role: i for i, role in enumerate(self._mail.role_order)}
        return sorted((dict(r) for r in rows), key=lambda f: (order.get(f["role"], 99), f["full"].lower()))

    @staticmethod
    def _path(folder):
        return imap.imap_utf7_decode(folder["path"])

    def _folder_name(self, folder):
        return self._t.get("folder_" + folder["role"], folder["full"]) if folder.get("role") else folder["full"]

    @Slot(str, result="QVariantList")
    def folderChoices(self, box):
        """[{text, value: the path in clear}]"""
        return [{"text": self._folder_name(f), "value": self._path(f)} for f in self._folders(box) if f.get("role") != "drafts"]

    def _folder_at(self, box, path):
        return next((f for f in self._folders(box) if self._path(f) == path), None) if path else None

    def _folder_said(self, box, path):
        found = self._folder_at(box, path)
        return self._folder_name(found) if found else path

    # ---- filters ------------------------------------------------------------------------------------------
    def _filters(self):
        return copy.deepcopy(self._cache().get("filters") or [])

    @js_property(notify=changed)
    def filters(self):
        return [dict(f, summary=self.summary(f)) for f in self._filters()]

    def summary(self, f):
        """« Expéditeur contient « facture » → ranger dans Factures », as in the browser"""
        t = self._t
        said = []
        for x in f.get("tests") or []:
            field = t.get("rule_field_" + str(x.get("field")), t["rule_field_subject"])
            op = t.get("rule_op_" + str(x.get("operator")), t["rule_op_contains"])
            said.append(f"{field} {op} " + t["rule_quoted"].replace("%1", " / ".join(str(v) for v in x.get("values") or [])))
        when = f" {t['rule_or'] if f.get('operator') == 'anyof' else t['rule_and']} ".join(said)
        done = []
        for a in f.get("actions") or []:
            kind = a.get("type")
            if kind == "fileinto":
                done.append(t["rule_said_move"].replace("%1", self._folder_said(ORNEOS, str(a.get("mailbox") or ""))))
            elif kind == "addflag":
                label = str(a.get("flag") or "")
                done.append(t["rule_said_tag"].replace("%1", self._tag_name(label) or label))
            elif kind == "addsystemflag":
                done.append(t["step_markAsFavorite" if a.get("flag") == "\\Flagged" else "step_markAsRead"])
            elif kind == "redirect":
                done.append(t["rule_said_redirect"].replace("%1", str(a.get("recipient") or "")))
            elif kind != "stop":
                done.append(str(kind))
        if f.get("operator") == "true":
            when = t["rule_every"]
        return f"{when or t['rule_no_test']} → {', '.join(done) or ('…' if not f.get('actions') else t['rule_act_stop'])}"

    def _change(self, change, draft=None):
        before = self._cache().get("filters")
        self._keep(filters=change(self._filters()))

        def then(now):
            if now is not None:
                if not self._waiting:
                    self._keep(filters=now)
                return
            self._keep(filters=before)
            self.refresh()
            if draft is not None:
                self.refused.emit("filter", ORNEOS, draft)
            else:
                self._plume.toast.emit(self._t["rule_failed"])
        self._later(lambda account, account_id: cloudmail.change_filters(account, account_id, change), then)

    @Slot("QVariantMap")
    def saveFilter(self, draft):
        """Made (without id, or gone meanwhile: the last one) or changed"""
        draft = {k: v for k, v in plain(draft).items() if k not in ("summary", "fresh")}
        fresh = not draft.get("id")
        draft["id"] = draft.get("id") or int(time.time() * 1000)
        draft["name"] = str(draft.get("name") or "").strip() or self._t["rule_new"]
        draft.setdefault("enable", True)

        def change(found):
            old = next((f for f in found if str(f.get("id")) == str(draft["id"])), None)
            if old is not None:
                mine = dict(draft, priority=old.get("priority") or 0)
                return [mine if f is old else f for f in found]
            return found + [dict(draft, priority=max([0] + [int(f.get("priority") or 0) for f in found]) + 10)]
        self._change(change, dict(draft, fresh=fresh))

    @Slot("QVariant", bool)
    def enableFilter(self, ident, on):
        ident = str(plain(ident))
        self._change(lambda found: [dict(f, enable=bool(on)) if str(f.get("id")) == ident else f for f in found])

    @Slot("QVariant")
    def deleteFilter(self, ident):
        ident = str(plain(ident))
        self._change(lambda found: [f for f in found if str(f.get("id")) != ident])

    @Slot("QVariant")
    def raiseFilter(self, ident):
        """Applied before the one above it"""
        ident = str(plain(ident))

        def change(found):
            at = next((i for i, f in enumerate(found) if str(f.get("id")) == ident), 0)
            if at > 0:
                found = found[:at - 1] + [found[at], found[at - 1]] + found[at + 1:]
            return [dict(f, priority=(i + 1) * 10) for i, f in enumerate(found)]
        self._change(change)

    @Slot(str, str)
    def filterFor(self, email, name):
        """« Créer un filtre » from a message: its sender, to file where the person says"""
        self.filterWanted.emit({"name": self._t["rule_name_from"].replace("%1", name or email), "enable": True, "operator": "allof",
                                "tests": [{"id": 1, "field": "from", "operator": "contains", "values": [email]}],
                                "actions": [{"id": 1, "type": "fileinto", "mailbox": ""}, {"id": 2, "type": "stop"}]})

    # ---- quick actions --------------------------------------------------------------------------------------
    def _shown(self, action):
        """An action of the cloud, its steps by keyword and path"""
        cache = self._cache()
        tags = {t["id"]: t["label"] for t in cache.get("tags") or []}
        folders = {ident: path for path, ident in (cache.get("folders") or {}).items()}
        steps = [{"id": s.get("id"), "name": s["name"],
                  "tag": s.get("tag") or tags.get(s.get("tagId"), ""), "folder": s.get("folder") or folders.get(s.get("mailboxId"), "")}
                 for s in action.get("steps") or []]
        return {"id": str(action["id"]), "name": action["name"], "steps": steps}

    def actions_of(self, box):
        if box == ORNEOS:
            return [self._shown(a) for a in self._cache().get("quick") or []]
        return copy.deepcopy((self._store.get(HERE) or {}).get(box) or [])

    @js_property(notify=changed)
    def quick(self):
        """{box: [{id, name, steps, summary}]}"""
        boxes = [ORNEOS] + [c["key"] for c in self._mail._configs()]
        return {box: [dict(a, summary=self._steps_said(box, a)) for a in self.actions_of(box)] for box in boxes}

    def _steps_said(self, box, action):
        said = []
        for s in action["steps"]:
            text = self._t.get("step_" + s["name"], s["name"])
            more = self._tag_name(s["tag"]) or s["tag"] if s["name"] == "applyTag" else \
                self._folder_said(box, s["folder"]) if s["name"] == "moveThread" else ""
            said.append(f"{text} {self._t['rule_quoted'].replace('%1', more)}" if more else text)
        return " → ".join(said)

    @staticmethod
    def problem(action):
        """Why it cannot be saved: "name", "steps", "incomplete", or "" """
        steps = action.get("steps") or []
        if not str(action.get("name") or "").strip():
            return "name"
        if not steps or any(s.get("name") not in STEPS for s in steps):
            return "steps"
        if any((s["name"] == "applyTag" and not s.get("tag")) or (s["name"] == "moveThread" and not s.get("folder")) for s in steps):
            return "incomplete"
        return "steps" if any(s["name"] in FINAL for s in steps[:-1]) else ""

    @Slot(str, "QVariantMap")
    def saveQuick(self, box, action):
        action = plain(action)
        if self.problem(action):
            return
        ident = str(action.get("id") or "")
        name = str(action["name"]).strip()[:255]
        steps = [{"id": s.get("id"), "name": s["name"], "tag": s.get("tag") or "", "folder": s.get("folder") or ""} for s in action["steps"]]
        shown = {"id": ident or "new-" + uuid.uuid4().hex[:8], "name": name, "steps": steps}

        def put(found):
            if any(str(a["id"]) == shown["id"] for a in found):
                return [shown if str(a["id"]) == shown["id"] else a for a in found]
            return found + [shown]
        if box != ORNEOS:
            here = dict(self._store.get(HERE) or {})
            here[box] = put(self.actions_of(box))
            self._store.set(HERE, here)
            self.changed.emit()
            self._plume.toast.emit(self._t["quick_saved"])
            return
        before = self._cache().get("quick") or []
        self._keep(quick=put(before))

        def work(account, account_id):
            real = self._real.get(shown["id"], shown["id"])
            numbered = self._numbered(account, account_id, steps)
            if numbered is None:
                return None
            made = cloudmail.save_quick_action(account, account_id, int(real) if real.isdigit() else None, name, numbered)
            if made is None:
                return None
            self._real[shown["id"]] = str(made)
            return {"quick": cloudmail.quick_actions(account, account_id), "tags": cloudmail.tags(account),
                    "folders": cloudmail.mailboxes(account, account_id)}

        def then(now):
            if now is None:
                self._keep(quick=[a for a in before if not str(a["id"]).startswith("new-")])
                self.refresh()
                self.refused.emit("quick", box, dict(shown, id=ident))
            elif not self._waiting:
                self._keep(**{k: v for k, v in now.items() if v is not None})
        self._later(work, then)
        self._plume.toast.emit(self._t["quick_saved"])

    @staticmethod
    def _numbered(account, account_id, steps):
        """The steps with the numbers the cloud gives to tags and folders, or None when one of them is not there"""
        tags = folders = None
        out = []
        for s in steps:
            step = {"id": s.get("id"), "name": s["name"], "tagId": None, "mailboxId": None}
            if s["name"] == "applyTag":
                tags = tags if tags is not None else {t["label"]: t["id"] for t in cloudmail.tags(account) or []}
                step["tagId"] = tags.get(s["tag"])
                if step["tagId"] is None:
                    return None
            if s["name"] == "moveThread":
                folders = folders if folders is not None else cloudmail.mailboxes(account, account_id) or {}
                if s["folder"] not in folders:          # a folder made a moment ago
                    folders = cloudmail.mailboxes(account, account_id, True) or {}
                step["mailboxId"] = folders.get(s["folder"])
                if step["mailboxId"] is None:
                    return None
            out.append(step)
        return out

    @Slot(str, str)
    def deleteQuick(self, box, ident):
        if box != ORNEOS:
            here = dict(self._store.get(HERE) or {})
            here[box] = [a for a in self.actions_of(box) if a["id"] != ident]
            self._store.set(HERE, here)
            self.changed.emit()
            return
        self._keep(quick=[a for a in self._cache().get("quick") or [] if str(a["id"]) != ident])

        def work(account, _account_id):
            real = self._real.get(ident, ident)
            return not real.isdigit() or cloudmail.delete_quick_action(account, int(real)) or None

        def then(done):
            if done is None:
                self.refresh()
                self._plume.toast.emit(self._t["quick_failed"])
        self._later(work, then)

    @Slot("QVariantList", str, str, result="QVariantMap")
    def run(self, leads, box, ident):
        """The steps, in their order, on these lines (their whole conversations). What takes the message away is left to
        the view, which asks when it must and opens the next one: {role: "" or as mail.moveTo, unread: left unread}"""
        action = next((a for a in self.actions_of(box) if a["id"] == ident), None)
        out = {"role": "", "unread": False}
        if action is None:
            return out
        mail = self._mail
        leads = [int(i) for i in plain(leads)]
        ids = mail._lines(leads)
        missing = False
        for s in action["steps"]:
            name = s["name"]
            if name in ("markAsRead", "markAsUnread"):
                mail._store_flag(ids, "seen", "\\Seen", name == "markAsRead")
                out["unread"] = name == "markAsUnread"
            elif name == "markAsFavorite":
                mail.setFlaggedMany(leads, True)
            elif name == "markAsImportant":
                mail._set_tag(ids, 1, True)
            elif name == "applyTag":
                label = s["tag"]
                if label in imap.TAGS:
                    mail._set_tag(ids, imap.TAGS.index(label) + 1, True)
                elif label:
                    mail._write_flag(mail._rows(ids), label, True)
                    self._plume.toast.emit(self._t["tag_added"].replace("%1", self._tag_name(label) or label))
                else:
                    missing = True
            elif name == "removeTags":
                mail._clear_tags(ids, important=False)      # « Important » is a mark of its own here, as on the web
            elif name == "markAsSpam":
                out["role"] = "junk"
            elif name == "deleteThread":
                out["role"] = "trash"
            elif name == "moveThread":
                folder = self._folder_at(box, s["folder"])
                missing = missing or folder is None
                out["role"] = str(folder["id"]) if folder else ""
        if missing:
            self._plume.toast.emit(self._t["quick_missing"])
        return out

    def forget_box(self, key):
        """An external box taken away: its quick actions go with it"""
        here = dict(self._store.get(HERE) or {})
        if here.pop(key, None) is not None:
            self._store.set(HERE, here)
