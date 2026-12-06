"""What Orneos has to say about the plan, read from the cloud (app orneos, OCS /api/v1/offer, which asks orneos.eu), a
few seconds after the window shows, then every six hours:

- a thin line above the account bar of every module, never a window: the temporary offer (admin > Offres) or a coup de
  pouce (Nudges on orneos.eu: import stopped on a full mailbox, end of the month of Plus offered, Drive or mailbox
  almost full, « Bien démarrer », migration offerte). As on the rail of the cloud: a « high » coup de pouce before the
  offer, a « low » one after it. « × » hides the offer everywhere, or puts the coup de pouce away for a while;
- `account`, « Votre formule » of Réglages › Compte: the plan, Drive and mailbox used, the way up (written by orneos.eu
  in the account's language).

The line is for Plume and Courrier (the `mail` edition on Orneos OS): Agenda and Contacts stay quiet, their settings
still show the plan.
"""
import threading

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot

import cloud

API = "/ocs/v2.php/apps/orneos/api/v1/offer"
EVERY_MS = 6 * 3600 * 1000
ICONS = {"import", "cloud", "mail", "devices", "folder", "gift"}  # names of design/qml-kit/icons.js


def _https(value):
    return isinstance(value, str) and value.startswith("https://")


def pick(data, with_line=True):
    """(line, account) from the OCS answer: the line is the offer or the coup de pouce, as the cloud's rail chooses."""
    data = data if isinstance(data, dict) else {}
    o, n, a = data.get("offer"), data.get("nudge"), data.get("account")
    offer = None
    if isinstance(o, dict) and o.get("id") and o.get("headline") and _https(o.get("url")):
        offer = {k: o.get(k) for k in ("id", "headline", "text", "cta", "url", "hide")}
        offer.update(icon="gift", nudge="")
    nudge = None
    if isinstance(n, dict) and n.get("kind") and n.get("headline") and _https(n.get("url")):
        nudge = {k: n.get(k) for k in ("headline", "text", "cta", "url", "hide")}
        nudge.update(id=0, nudge=str(n["kind"]), icon=n.get("icon") if n.get("icon") in ICONS else "gift",
                     high=n.get("priority") == "high")
    line = None
    if with_line:
        line = nudge if nudge and (nudge["high"] or not offer) else offer
    account = None
    if isinstance(a, dict) and a.get("plan"):
        account = {k: a.get(k) for k in ("title", "plan", "offered_until", "cta", "manage")}
        account["url"] = a.get("url") if _https(a.get("url")) else ""
        account["manage_url"] = a.get("manage_url") if _https(a.get("manage_url")) else ""
        for k in ("drive", "mail"):
            u = a.get(k)
            account[k] = {"label": str(u.get("label", "")), "text": str(u.get("text", "")),
                          "pct": max(0, min(100, int(u.get("pct") or 0)))} if isinstance(u, dict) else None
    return line, account


class Promo(QObject):
    changed = Signal()
    _loaded = Signal("QVariant", "QVariant")

    def __init__(self, plume, edition=""):
        super().__init__()
        self._plume = plume
        self._line = edition in ("", "mail")
        self._offer = None
        self._account = None
        self._busy = False
        self._loaded.connect(self._set)
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.check)
        plume.accountChanged.connect(lambda: QTimer.singleShot(6000, self.check))
        QTimer.singleShot(6000, self.check)
        self._timer.start()

    @Property("QVariant", notify=changed)
    def offer(self):
        """The line above the account bar (offer or coup de pouce), or None."""
        return self._offer

    @Property("QVariant", notify=changed)
    def account(self):
        """« Votre formule » for the settings, or None (offline, old cloud)."""
        return self._account

    @Slot()
    def check(self):
        account = self._plume.account()
        if not account or self._busy:
            return
        self._busy = True
        threading.Thread(target=self._fetch, args=(account,), daemon=True).start()

    def _fetch(self, account):
        line, summary = None, None
        try:
            status, data = cloud.ocs(*account, API + "?format=json")
            if status == 200:
                line, summary = pick(((data or {}).get("ocs") or {}).get("data"), self._line)
        except Exception:  # noqa: BLE001 - offline, old cloud: nothing to show, never an error
            line, summary = None, None
        self._loaded.emit(line, summary)

    def _set(self, line, summary):
        self._busy = False
        if line != self._offer or summary != self._account:
            self._offer = line
            self._account = summary
            self.changed.emit()

    @Slot()
    def open(self):
        if self._offer:
            cloud.open_url(self._offer["url"])

    @Slot(str)
    def openUrl(self, url):
        """A link of « Votre formule » (the pricing card, the subscription on the account page)."""
        if _https(url):
            cloud.open_url(url)

    @Slot()
    def dismiss(self):
        """« × »: gone here at once; the offer everywhere else too, the coup de pouce put away for a while."""
        if not self._offer:
            return
        body = {"nudge": self._offer["nudge"]} if self._offer.get("nudge") else {"offer": int(self._offer["id"])}
        self._offer = None
        self.changed.emit()
        account = self._plume.account()
        if account:
            threading.Thread(target=lambda: cloud.ocs(*account, API + "/dismiss?format=json", "PUT", body), daemon=True).start()
