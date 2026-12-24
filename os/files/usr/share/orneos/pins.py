"""The pinned apps of the account: one list everywhere (the rail of the cloud, the « Apps » panel of the site, of Search
and of Plume, the launcher of Orneos OS). Kept by the cloud: preference orneos/rail_pins, OCS /api/v1/rail; ids of
design/apps/catalogue.json. A copy here shows them at once, and keeps a change made offline until it can be sent.

None: never chosen (the default ones of the catalogue); []: everything unpinned.
"""
import json
import re
import threading

import cloud
import system

API = "/ocs/v2.php/apps/orneos/api/v1/rail?format=json"
FILE = system.STATE / "rail-pins.json"
MAX = 30                                     # Rail.php
_lock = threading.Lock()                     # the window writes the copy while its answer to the cloud comes back
_ID = re.compile(r"[a-z0-9_-]{1,40}")


def clean(ids):
    """As the cloud keeps them: once each, in order. An id this version does not know stays (another device shows it)."""
    out = []
    for one in ids if isinstance(ids, (list, tuple)) else []:
        if isinstance(one, str) and _ID.fullmatch(one) and one not in out:
            out.append(one)
    return out[:MAX]


def _owner(account):
    return f"{account[1]}@{account[0]}"


def kept(account):
    """(pins, not sent yet) of this account from the copy; (None, False) without one."""
    data = system.read_json(FILE, {})
    if not account or data.get("owner") != _owner(account):
        return None, False
    pins = data.get("pins")
    return (clean(pins) if isinstance(pins, list) else None), bool(data.get("waiting"))


def keep(account, pins, waiting=False, only_if=None):
    """Writes the copy (only_if: not when it has changed since). A copy that cannot be written is only a slower start."""
    with _lock:
        if only_if is not None and kept(account) != only_if:
            return
        try:
            system.private_write(FILE, json.dumps({"owner": _owner(account), "pins": pins, "waiting": waiting}))
        except OSError:
            pass


def send(account, pins):
    """"saved", "offline" (keep(…, waiting=True) before: the next read sends it) or "refused"."""
    pins = clean(pins)
    status, _ = cloud.ocs(*account, API, "PUT", {"pins": ",".join(pins)})
    if status == 200:
        keep(account, pins, only_if=(pins, True))
        return "saved"
    return "offline" if status == 0 or status >= 500 else "refused"


def read(account):
    """The pins as the cloud has them (what waited here is sent first), or the copy when it does not answer."""
    pins, waiting = kept(account)
    if waiting and send(account, pins or []) != "refused":
        return pins
    status, data = cloud.ocs(*account, API)
    found = ((data or {}).get("ocs") or {}).get("data") if status == 200 else None
    if not isinstance(found, dict) or "pins" not in found:
        return pins
    now = clean(found["pins"]) if isinstance(found["pins"], list) else None
    keep(account, now, only_if=(pins, waiting))
    return kept(account)[0]                  # changed here while the cloud answered: that one is newer
