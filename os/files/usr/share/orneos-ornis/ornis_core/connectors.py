"""Connectors in Plume (Settings › Connecteurs): the same catalogue, accounts, permissions and journal as the cloud's
Connectors page (orneos app, lib/Connectors/Gateway.php, OCS /apps/orneos/api/v1/connectors), drawn natively.

Connecting a service opens its consent page in the browser (client « plume »: the cloud ends on its own page, « vous
pouvez revenir dans Plume »); Plume follows the flow and shows the account as soon as it is there. A service with a
key is connected here, the key going straight to the cloud's vault: nothing of it is kept on this computer.
Logos are kept in the cache folder (a week), so the catalogue opens at once and offline. Nothing is logged.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

import cloud
import system

API = "/ocs/v2.php/apps/orneos/api/v1/connectors"
LOGO_TTL = 7 * 86400
FLOW_WAIT = 15 * 60                     # a consent page left open: Plume stops following it after this


def _logos() -> Path:
    path = Path(system.CACHE) / "connectors"
    path.mkdir(parents=True, exist_ok=True)
    return path


class Refused(ValueError):
    """The cloud's own no (not a network that failed): its code, and words for the person."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = int(status)


class Connectors(QObject):
    changed = Signal()                  # the catalogue, the accounts, the switches of Orneos's own services
    journalChanged = Signal()
    busyChanged = Signal()
    logosChanged = Signal()
    toast = Signal(str)
    connected = Signal(int, str)        # an account just connected (id, service name): the panel opens it
    failed = Signal(str)                # a refusal, in words for the person
    _loaded = Signal(object)
    _journal = Signal(object, bool)
    _logo = Signal(str, str)
    _done = Signal(str, object)         # what finished in the background (kind, its answer)

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._data = {}
        self._journal_rows = []
        self._journal_more = False
        self._busy = ""
        self._logo_files = {}
        self._asked_logos = set()
        self._flows = {}                # flow id → (time, service name)
        self._loaded.connect(self._on_loaded)
        self._journal.connect(self._on_journal)
        self._logo.connect(self._on_logo)
        self._done.connect(self._on_done)
        self._poll = QTimer(self)
        self._poll.setInterval(1500)
        self._poll.timeout.connect(self._follow)
        self._user = self._who()
        app.accountChanged.connect(self._account_changed)

    def _who(self):
        return tuple((self._app.account() or ())[:2])

    def _account_changed(self):
        """Another account of Orneos: its own connected services, never the previous one's."""
        if self._who() == self._user:
            return
        self._user = self._who()
        self.stopFollowing()
        self._data, self._journal_rows, self._journal_more = {}, [], False
        self._set_busy("")
        self.changed.emit()
        self.journalChanged.emit()
        if self._user:
            self.load()

    # ---- transport -------------------------------------------------------------------------------------------------
    def _cloud(self):
        import ornis_cloud  # noqa: PLC0415 - /usr/share/orneos: the keychain's app password, OCS headers
        return ornis_cloud.Cloud.signed_in()

    def _api(self, method, path, body=None):
        """The cloud's answer, or ValueError with words for the person."""
        import ornis_cloud  # noqa: PLC0415
        try:
            cl = self._cloud()
            status, raw, _ = cl.request(method, API + path + ("&" if "?" in path else "?") + "format=json", body, timeout=60)
        except ornis_cloud.CloudError as err:
            raise ValueError(str(err)) from err
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        inner = (data.get("ocs") or {}).get("data") if isinstance(data, dict) and isinstance(data.get("ocs"), dict) else data
        if 200 <= status < 300:
            return inner if inner is not None else {}
        error = inner.get("error") if isinstance(inner, dict) else ""
        message = inner.get("message") if isinstance(inner, dict) else ""
        t = self._app._t
        raise Refused(status, message or t.get("cx_err_" + str(error or ""), "") or t["cx_err_generic"].replace("%1", str(status)))

    def _bg(self, kind, fn):
        def run():
            try:
                self._done.emit(kind, fn())
            except ValueError as err:
                self._done.emit(kind, {"_error": str(err)})
            except Exception as err:  # noqa: BLE001 - always an answer
                self._done.emit(kind, {"_error": self._app._t["cx_err_generic"].replace("%1", type(err).__name__)})
        threading.Thread(target=run, name="ornis-connectors", daemon=True).start()

    def _set_busy(self, what):
        if self._busy != what:
            self._busy = what
            self.busyChanged.emit()

    # ---- what QML reads ----------------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=changed)
    def data(self):
        """{categories, connectors, accounts, internal, runtime, lang} (Gateway::catalogue), {} until read."""
        return self._data

    @Property("QVariantList", notify=journalChanged)
    def journal(self):
        return self._journal_rows

    @Property(bool, notify=journalChanged)
    def journalMore(self):
        return self._journal_more

    @Property(str, notify=busyChanged)
    def busy(self):
        """What is being done: "" (nothing), "load", "connect:<id>", "account:<id>", "flow"."""
        return self._busy

    @Property("QVariantMap", notify=logosChanged)
    def logos(self):
        """connector id → file URL of its logo, when one is on this computer."""
        return self._logo_files

    # ---- the catalogue -----------------------------------------------------------------------------------------------
    @Slot()
    def load(self):
        if not self._data:
            self._set_busy("load")

        user = self._user

        def work():
            try:
                got = self._api("GET", "")
                if user == self._user:
                    self._loaded.emit(got)
            except ValueError as err:
                self._loaded.emit({"_error": str(err)})
            except Exception:  # noqa: BLE001 - always an answer: else « Chargement » would stay
                self._loaded.emit({"_error": self._app._t["cx_err_offline"]})
        threading.Thread(target=work, name="ornis-connectors", daemon=True).start()

    def _on_loaded(self, data):
        if self._busy == "load":
            self._set_busy("")
        if not isinstance(data, dict) or data.get("_error"):
            if not self._data:
                self._data = {"_error": (data or {}).get("_error") or self._app._t["cx_err_offline"]}
                self.changed.emit()
            return
        self._data = data
        self.changed.emit()
        for c in (data.get("connectors") or []) + (data.get("accounts") or []):
            cid = str(c.get("connector") or c.get("id") or "")
            if cid:
                self.logo(cid)

    @Slot(str)
    def logo(self, cid):
        """Its logo from the cache, else fetched once (the cloud serves it as a picture, never an SVG)."""
        cid = str(cid or "")
        if not cid or cid in self._asked_logos:
            return
        self._asked_logos.add(cid)
        name = hashlib.sha1(cid.encode()).hexdigest()[:16] + ".img"
        path = _logos() / name
        fresh = path.exists() and time.time() - path.stat().st_mtime < LOGO_TTL
        if path.exists() and path.stat().st_size > 0:
            self._on_logo(cid, QUrl.fromLocalFile(str(path)).toString())
        if fresh:
            return

        def work():
            try:
                cl = self._cloud()
                status, raw, headers = cl.request("GET", "/index.php/apps/orneos/connectors/logo/" + cid,
                                                  headers={"Accept": "image/*"}, timeout=20)
            except Exception:  # noqa: BLE001 - offline: the letter stays, asked again at the next opening
                self._asked_logos.discard(cid)
                return
            if status == 200 and raw and str(headers.get("content-type", "")).startswith("image/") \
                    and "svg" not in str(headers.get("content-type", "")):
                tmp = path.with_suffix(".part")
                tmp.write_bytes(raw)
                tmp.replace(path)
                self._logo.emit(cid, QUrl.fromLocalFile(str(path)).toString() + "?" + str(int(time.time())))
            elif status == 404 and path.exists():
                path.unlink(missing_ok=True)
        threading.Thread(target=work, name="ornis-connectors-logo", daemon=True).start()

    def _on_logo(self, cid, url):
        self._logo_files = dict(self._logo_files, **{cid: url})
        self.logosChanged.emit()

    # ---- connecting ----------------------------------------------------------------------------------------------------
    @Slot(str, "QVariantList", "QVariantMap")
    def connect(self, cid, permissions, fields):
        """A service with a key: connected here. With OAuth: its page opens in the browser, Plume follows it."""
        self._set_busy("connect:" + cid)
        body = {"permissions": [str(p) for p in permissions or []], "fields": dict(fields or {}), "client": "plume"}
        self._bg("connect:" + cid, lambda: self._api("POST", "/catalog/" + cid + "/connect", body))

    @Slot(int, "QVariantMap")
    def replaceKey(self, account, fields):
        self._set_busy("account:" + str(account))
        self._bg("connect:", lambda: self._api("POST", f"/accounts/{int(account)}/reconnect",
                                               {"fields": dict(fields or {}), "client": "plume"}))

    @Slot(int)
    def reconnect(self, account):
        """An expired account (or one whose new permissions need the service's yes): its consent page again."""
        self._set_busy("account:" + str(account))
        self._bg("connect:", lambda: self._api("POST", f"/accounts/{int(account)}/reconnect", {"client": "plume"}))

    @Slot(str, str, str)
    def addCustom(self, url, name, token):
        """An MCP server by its address (an official one, or the person's own)."""
        self._set_busy("custom")
        body = {"url": str(url or "").strip(), "name": str(name or "").strip(), "token": str(token or ""), "client": "plume"}
        self._bg("connect:", lambda: self._api("POST", "/custom", body))

    def _name_of(self, cid):
        for c in self._data.get("connectors") or []:
            if c.get("id") == cid:
                return str(c.get("name") or cid)
        return cid

    def _started(self, res, cid=""):
        """A flow (OAuth): the browser, then the following; an account: it is there."""
        if res.get("url") and res.get("flow"):
            self._flows[str(res["flow"])] = (time.time(), self._name_of(cid) if cid else "")
            cloud.open_url(str(res["url"]))
            self._set_busy("flow")
            if not self._poll.isActive():
                self._poll.start()
            self.toast.emit(self._app._t["cx_browser"])
            return
        account = res.get("account") or {}
        self._set_busy("")
        self.load()
        if account:
            self.connected.emit(int(account.get("id") or 0), str(account.get("name") or ""))
            self.toast.emit(self._app._t["cx_connected"].replace("%1", str(account.get("name") or "")))

    def _follow(self):
        if not self._flows:
            self._poll.stop()
            if self._busy == "flow":
                self._set_busy("")
            return
        for flow, (started, name) in list(self._flows.items()):
            if time.time() - started > FLOW_WAIT:
                self._flows.pop(flow, None)
                continue

            def work(flow=flow, name=name):
                try:
                    st = self._api("GET", "/flows/" + flow)
                except Refused as err:
                    st = {"status": "gone" if err.status in (403, 404, 410) else "pending"}
                except Exception:  # noqa: BLE001 - a network that blinks: asked again at the next beat
                    st = {"status": "pending"}
                self._done.emit("flow", dict(st, _flow=flow, _name=name))
            threading.Thread(target=work, name="ornis-connectors-flow", daemon=True).start()

    @Slot()
    def stopFollowing(self):
        self._flows.clear()
        self._poll.stop()
        if self._busy == "flow":
            self._set_busy("")

    # ---- an account ----------------------------------------------------------------------------------------------------
    @Slot(int, "QVariantMap")
    def update(self, account, changes):
        """permissions (list), label (str), paused (bool): what the person changed in the account's card."""
        body = {k: v for k, v in dict(changes or {}).items() if k in ("permissions", "label", "paused")}
        body["client"] = "plume"
        self._set_busy("account:" + str(account))
        self._bg("update", lambda: self._api("PUT", f"/accounts/{int(account)}", body))

    @Slot(int)
    def disconnect(self, account):
        self._set_busy("account:" + str(account))
        self._bg("disconnect", lambda: self._api("DELETE", f"/accounts/{int(account)}"))

    @Slot(str, bool)
    def setInternal(self, service, on):
        rows = [dict(s, on=bool(on)) if s.get("id") == service else s for s in self._data.get("internal") or []]
        self._data = dict(self._data, internal=rows)              # at once; the cloud's answer confirms it
        self.changed.emit()
        self._bg("internal", lambda: self._api("PUT", "/internal/" + service, {"on": bool(on)}))

    # ---- the journal ---------------------------------------------------------------------------------------------------
    @Slot(int)
    def loadJournal(self, account=0):
        self._load_journal(int(account or 0), 0)

    @Slot(int)
    def moreJournal(self, account=0):
        last = self._journal_rows[-1]["id"] if self._journal_rows else 0
        self._load_journal(int(account or 0), int(last))

    def _load_journal(self, account, before):
        query = "?limit=60" + (f"&account={account}" if account else "") + (f"&before={before}" if before else "")

        def work():
            try:
                self._journal.emit(self._api("GET", "/journal" + query), bool(before))
            except ValueError:
                self._journal.emit({"entries": []}, bool(before))
        threading.Thread(target=work, name="ornis-connectors-journal", daemon=True).start()

    def _on_journal(self, data, appended):
        rows = list((data or {}).get("entries") or [])
        self._journal_rows = (self._journal_rows + rows) if appended else rows
        self._journal_more = len(rows) >= 60          # a full page: there may be older ones
        self.journalChanged.emit()

    @Slot()
    def clearJournal(self):
        self._bg("journal_clear", lambda: self._api("DELETE", "/journal"))

    @Slot()
    def openWeb(self):
        """The cloud's Connectors page (the same, larger; the MCP registry and the administration are there)."""
        cloud.open_url(cloud.cloud_link("/apps/orneos/connectors"))

    # ---- answers -------------------------------------------------------------------------------------------------------
    def _on_done(self, kind, res):
        t = self._app._t
        res = res if isinstance(res, dict) else {}
        if kind == "flow":
            flow, status = res.get("_flow"), str(res.get("status") or "")
            if flow not in self._flows:
                return                          # two answers crossed, or the person stopped following it
            if status in ("done", "error", "gone", "refused"):
                self._flows.pop(flow, None)
                if not self._flows:
                    self._poll.stop()
                    if self._busy == "flow":
                        self._set_busy("")
                if status == "done":
                    self.load()
                    self.connected.emit(int(res.get("account") or 0), str(res.get("_name") or ""))
                    self.toast.emit(t["cx_connected"].replace("%1", str(res.get("_name") or "")))
                elif status != "gone":
                    self.failed.emit(t.get("cx_err_" + str(res.get("error") or ""), "") or t["cx_flow_failed"])
            return
        if res.get("_error"):
            self._set_busy("")
            self.failed.emit(res["_error"])
            if kind == "internal":
                self.load()                     # the switch goes back to what the cloud has
            return
        if kind.startswith("connect:"):
            self._started(res, kind.split(":", 1)[1])
        elif kind == "update":
            if res.get("url") and res.get("flow"):   # new permissions the service must approve
                self._started(res)
                return
            self._set_busy("")
            account = res.get("account") or {}
            rows = [account if a.get("id") == account.get("id") else a for a in self._data.get("accounts") or []]
            self._data = dict(self._data, accounts=rows)
            self.changed.emit()
            self.toast.emit(t["cx_saved"])
        elif kind == "disconnect":
            self._set_busy("")
            self.load()
            self.toast.emit(t["cx_disconnected"])
        elif kind == "journal_clear":
            self._journal_rows, self._journal_more = [], False
            self.journalChanged.emit()
            self.toast.emit(t["cx_journal_cleared"])
