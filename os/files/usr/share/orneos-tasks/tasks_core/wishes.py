"""The settings of the account in Tâches, the same on every device: ours (prefs: the opening page, the hours, the sorting, the
sections, the smart lists, the models…), and what the Tasks app of the cloud keeps (settings: the default list; collections:
what the left column shows). Shown at once, kept in the copy until the cloud has them: changed offline, they go up later and
win over what the cloud says meanwhile.

⚠️ The same as « The person's settings » in Tâches on the web (nextcloud/apps/orneos_tasks/js/tasks-store.js).
Pure Python, no Qt; the store's lock covers the reads and the writes (the window sets, the sync thread sends).
"""
import json

from tasks_core.book import COLLECTIONS, PREFS, SORTS, TILES, uri_of

STATE = "/index.php/apps/orneos_tasks/api/state"
KINDS = ("prefs", "settings", "collections")
# what Tâches kept on this computer before: the names of the views then → now
OLD = {"today": "day", "scheduled": "week", "all": "all", "flagged": "important", "completed": "done", "mail": "mail"}


def none():
    return {k: {} for k in KINDS}


def some(wish):
    return any(wish[k] for k in KINDS)


class Wishes:
    def __init__(self, store):
        self.store = store
        self._state = self._read("state")
        self._wish = self._read("wish")
        for k in KINDS:
            self._state[k].update(self._wish[k])

    def _read(self, name):
        try:
            found = json.loads(self.store.meta(name, "") or "{}")
        except ValueError:
            found = {}
        return {k: dict(found.get(k) or {}) if isinstance(found, dict) and isinstance(found.get(k), dict) else {} for k in KINDS}

    def _keep(self):
        self.store.set_meta("state", json.dumps(self._state))
        self.store.set_meta("wish", json.dumps(self._wish))

    @property
    def prefs(self):
        with self.store.lock:
            return {**PREFS, **{k: v for k, v in self._state["prefs"].items() if k in PREFS and v is not None}}

    @property
    def settings(self):
        with self.store.lock:
            return dict(self._state["settings"])

    @property
    def collections(self):
        with self.store.lock:
            return dict(self._state["collections"])

    @property
    def waiting(self):
        with self.store.lock:
            return some(self._wish)

    @property
    def read(self):
        """The cloud's settings were read once: until then the local ones are only the defaults."""
        return self.store.meta("state_read") == "1"

    def _ask(self, kind, fields):
        with self.store.lock:
            fields = {k: v for k, v in fields.items() if self._state[kind].get(k, PREFS.get(k) if kind == "prefs" else None) != v}
            if not fields:
                return False
            self._state[kind].update(fields)
            self._wish[kind].update(fields)
            self._keep()
            return True

    def set_prefs(self, fields):
        return self._ask("prefs", {k: v for k, v in fields.items() if k in PREFS})

    def set_setting(self, key, value):
        return self._ask("settings", {key: value})

    # ---- the tiles of the left column --------------------------------------------------------------------------
    def mode(self, tile):
        """0 hidden, 1 shown, 2 when it holds something. 2 is also what every account has without choosing: it only counts
        once chosen (prefs.autoCols)."""
        name = COLLECTIONS.get(tile, tile)
        kept = self.collections.get(name)
        kept = int(kept) if str(kept).isdigit() else None
        return 0 if kept == 0 else 2 if kept == 2 and name in (self.prefs["autoCols"] or []) else 1

    def set_mode(self, tile, mode):
        name, auto = COLLECTIONS.get(tile, tile), list(self.prefs["autoCols"] or [])
        if (name in auto) != (mode == 2):
            self.set_prefs({"autoCols": auto + [name] if mode == 2 else [x for x in auto if x != name]})
        return self._ask("collections", {name: int(mode)})

    # ---- to and from the cloud --------------------------------------------------------------------------------------
    def sync(self, call):
        """call(method, path, body) → (status, body), status 0 without network. What waits goes first, then the cloud's own
        is read. → what the cloud refused ([key])"""
        refused = self._send(call)
        status, body = call("GET", STATE, None)
        if status == 200 and isinstance(body, dict):
            with self.store.lock:
                for k in KINDS:
                    found = body.get(k)
                    if isinstance(found, dict):                  # an empty one comes as a list
                        self._state[k] = {**found, **self._wish[k]}
                    elif isinstance(found, list) and k == "collections":
                        self._state[k] = dict(self._wish[k])
                self._keep()
                self.store.set_meta("state_read", "1")
        return refused

    def _send(self, call):
        with self.store.lock:
            sent = {k: dict(self._wish[k]) for k in KINDS}
        refused = []

        def told(kind, fields, status, keep=()):
            """Sent, or refused for good: no longer waiting, unless changed again meanwhile. Else it waits for the next sync."""
            if status == 0 or status >= 500 or status in (401, 404, 429):
                return
            if status >= 300:
                refused.extend(fields)
            with self.store.lock:
                for k, v in fields.items():
                    if k in self._wish[kind] and self._wish[kind][k] == v:
                        del self._wish[kind][k]
                self._keep()
        if sent["prefs"]:
            told("prefs", sent["prefs"], call("PUT", "/index.php/apps/orneos_tasks/api/prefs", {"prefs": sent["prefs"]})[0])
        for k, v in sent["settings"].items():
            value = int(v) if isinstance(v, bool) else v          # Tasks answers 200 to a boolean and keeps nothing
            told("settings", {k: v}, call("POST", f"/index.php/apps/tasks/api/v1/settings/{k}", {"value": value})[0])
        for k, v in sent["collections"].items():
            told("collections", {k: v}, call("POST", f"/index.php/apps/tasks/api/v1/collection/{k}/visibility/{v}", {})[0])
        return refused

    # ---- once: what this computer kept before the settings were the account's ----------------------------------------
    def bring(self, local):
        """local: the preferences of an older Tâches (tasks.json). They complete the account's, never replace a choice made
        there. → the tasks to fold (their subtasks were folded on this computer)"""
        if self.store.meta("brought") == "1" or not self.read:
            return []
        prefs, fields = self.prefs, {}
        smart = {s.get("id"): s for s in prefs["smart"]}
        for s in local.get("smart_lists") or []:
            if isinstance(s, dict) and s.get("id") and str(s.get("name") or "").strip() and s["id"] not in smart:
                smart[s["id"]] = {
                    "id": str(s["id"]), "name": str(s["name"]).strip(), "color": s.get("color") or "",
                    "lists": [uri_of(h) for h in s.get("lists") or [] if not str(h).startswith("local:")], "tags": list(s.get("tags") or []),
                    "match": "any" if s.get("match") == "any" else "all", "due": {"overdue": "late", "any": "some"}.get(s.get("due"), s.get("due") or ""),
                    "priority": int(s.get("priority") or 0), "minutes": 0, "who": "", "text": "", "flagged": bool(s.get("flagged"))}
        if len(smart) > len(prefs["smart"]):
            fields["smart"] = list(smart.values())
        sections, sorts = dict(prefs["sections"]), dict(prefs["sorts"])
        for key, value in local.items():
            if key.startswith("sections_") and isinstance(value, list) and value and "local:" not in key:
                sections.setdefault(uri_of(key), [str(v) for v in value])
            elif key.startswith("sort_") and value in SORTS and "local:" not in key:
                view = key[5:]
                name = OLD.get(view) or ("s:" + view[6:] if view.startswith("smart:") else "l:" + uri_of(view) if "/" in view else "")
                if name and not (name in ("day", "week")) and not (value == "manual" and not name.startswith("l:")):
                    sorts.setdefault(name, {"by": value, "desc": False})
        if sections != prefs["sections"]:
            fields["sections"] = sections
        if sorts != prefs["sorts"]:
            fields["sorts"] = sorts
        tiles = [OLD.get(t) for t in local.get("tiles") or [] if OLD.get(t) in TILES]
        if tiles and not prefs["tiles"]:
            fields["tiles"] = [COLLECTIONS[t] for t in tiles + [t for t in TILES if t not in tiles]]
        if fields:
            self.set_prefs(fields)
        for t in local.get("tiles_hidden") or []:
            if OLD.get(t) in TILES and COLLECTIONS[OLD[t]] not in self.collections:
                self.set_mode(OLD[t], 0)
        uri = uri_of(local.get("default_list"))
        if uri and not str(local["default_list"]).startswith("local:") and not self.settings.get("defaultCalendarId"):
            self.set_setting("defaultCalendarId", uri)
        self.store.set_meta("brought", "1")
        return [str(k) for k in local.get("collapsed") or []]
