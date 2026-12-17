"""The cloud's Passwords app (API 1.0), with the app password of Orneos Connect.

Server-side encryption only, like the browser extension: an account that protects its passwords with a
master password (client-side encryption) is told so and sent to the cloud.
"""
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

import cloud

BASE = "/index.php/apps/passwords/api/1.0"
ROOT_FOLDER = "00000000-0000-0000-0000-000000000000"
DETAILS = "model+tag-ids"
LIGHT = "revision"                # no "model": the cloud answers ids and revisions only, without decrypting anything


class ApiError(Exception):
    def __init__(self, status, message=""):
        super().__init__(message or f"HTTP {status}")
        self.status = status          # 0: no network


def sha1(text):
    return hashlib.sha1((text or "").encode()).hexdigest()


class Api:
    def __init__(self, account):
        self.server, self.user, self.password = account

    def call(self, method, path, body=None):
        status, data = cloud.rest(self.server, self.user, self.password, BASE + path, method=method, body=body)
        if status == 0:
            raise ApiError(0, "offline")
        if status >= 400:
            message = data.get("message") if isinstance(data, dict) else ""
            raise ApiError(status, str(message or ""))
        return data

    # ---- reading -----------------------------------------------------------------------------------------
    def locked(self):
        """True when the account uses client-side encryption (a master password this app does not handle)."""
        data = self.call("GET", "/session/request")
        return bool(isinstance(data, dict) and (data.get("challenge") or data.get("token")))

    def passwords(self, details=DETAILS):
        return self.call("POST", "/password/list", {"details": details}) or []

    def trashed(self, details=DETAILS):
        return self.call("POST", "/password/find", {"criteria": {"trashed": True}, "details": details}) or []

    def show(self, entry_id, details="model+tag-ids"):
        return self.call("POST", "/password/show", {"id": entry_id, "details": details})

    def history(self, entry_id):
        data = self.show(entry_id, "model+revisions")
        return (data or {}).get("revisions") or []

    def folders(self):
        return self.call("POST", "/folder/list", {"details": "model"}) or []

    def tags(self):
        return self.call("POST", "/tag/list", {"details": "model"}) or []

    def trashed_groups(self, what):
        """The folders or the tags in the trash (what: "folder" | "tag")."""
        return self.call("POST", f"/{what}/find", {"criteria": {"trashed": True}, "details": "model"}) or []

    def shares(self):
        return self.call("POST", "/share/list", {"details": "model"}) or []

    # ---- writing -----------------------------------------------------------------------------------------
    @staticmethod
    def payload(entry):
        """Every field: the API resets the ones left out."""
        return {
            "password": entry.get("password") or "",
            "hash": sha1(entry.get("password")),
            "username": entry.get("username") or "",
            "label": entry.get("label") or "",
            "url": entry.get("url") or "",
            "notes": entry.get("notes") or "",
            "customFields": json.dumps(entry.get("customFields") or [], ensure_ascii=False),
            "folder": entry.get("folder") or ROOT_FOLDER,
            "favorite": bool(entry.get("favorite")),
            "hidden": False,
            "cseType": "none",
            "cseKey": "",
            # an empty list means "leave them": one empty name is what takes the last tag off
            "tags": list(entry.get("tags") or []) or [""],
        }

    def create(self, entry):
        return self.call("POST", "/password/create", self.payload(entry))

    def update(self, entry, revision):
        body = self.payload(entry)
        body.update({"id": entry["id"], "revision": revision})
        return self.call("PATCH", "/password/update", body)

    def delete(self, entry_id):
        """To the trash the first time, for good the second."""
        return self.call("DELETE", "/password/delete", {"id": entry_id})

    def restore(self, entry_id):
        return self.call("PATCH", "/password/restore", {"id": entry_id})

    # folders and tags, the same calls for both (what: "folder" | "tag")
    @staticmethod
    def group_payload(what, group):
        body = {"label": group.get("label") or "", "favorite": bool(group.get("favorite"))}
        if what == "folder":
            body["parent"] = group.get("parent") or ROOT_FOLDER
        else:
            body["color"] = group.get("color") or "#002FA7"
        return body

    def create_group(self, what, group):
        return self.call("POST", f"/{what}/create", self.group_payload(what, group))

    def update_group(self, what, group, revision):
        body = self.group_payload(what, group)
        body["id"] = group["id"]
        if revision:
            body["revision"] = revision
        return self.call("PATCH", f"/{what}/update", body)

    def show_group(self, what, group_id):
        return self.call("POST", f"/{what}/show", {"id": group_id, "details": "model"})

    def delete_group(self, what, group_id):
        """To the trash the first time (a folder takes what it holds along), for good the second."""
        return self.call("DELETE", f"/{what}/delete", {"id": group_id})

    def restore_group(self, what, group_id):
        return self.call("PATCH", f"/{what}/restore", {"id": group_id})

    # ---- sharing (with other accounts of the cloud) --------------------------------------------------------
    def recipients(self, search):
        data = self.call("POST", "/share/recipients", {"search": search, "limit": 8, "withGroups": False})
        return [r for r in (data or []) if isinstance(r, dict) and r.get("type", "user") == "user"]

    def share(self, entry_id, recipient, editable, shareable=False, expires=0):
        return self.call("POST", "/share/create", {"password": entry_id, "recipient": recipient, "type": "user", "expires": expires or None,
                                                   "editable": bool(editable), "shareable": bool(shareable)})

    def update_share(self, share_id, editable, shareable=False, expires=0):
        return self.call("PATCH", "/share/update", {"id": share_id, "editable": bool(editable), "shareable": bool(shareable),
                                                    "expires": expires or None})

    def unshare(self, share_id):
        return self.call("DELETE", "/share/delete", {"id": share_id})

    # ---- the account's settings of the Passwords app (alerts, security review) ----------------------------
    def settings(self, keys):
        data = self.call("POST", "/settings/get", list(keys))
        return data if isinstance(data, dict) else {}

    def set_settings(self, values):
        return self.call("POST", "/settings/set", values)

    # ---- services ----------------------------------------------------------------------------------------
    def change_url(self, domain):
        """Where the site lets one change a password (/.well-known/change-password when it has one)."""
        data = self.call("POST", "/service/password-change", {"domain": domain})
        return (data or {}).get("url") or ""

    def favicon(self, domain, size=64):
        """Image bytes of a site's icon, fetched by the cloud (the site never sees this computer). b"" when the
        cloud only has its letter placeholder (its file name ends in _default): the window draws its own tile."""
        url = f"{self.server}{BASE}/service/favicon/{urllib.parse.quote(domain, safe='')}/{size}"
        req = urllib.request.Request(url, headers={"Authorization": cloud.auth_header(self.user, self.password),
                                                   "User-Agent": "Orneos OS", "Accept": "image/*"})
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                if "_default" in (res.headers.get("Content-Disposition") or ""):
                    return b""
                raw = res.read(512 * 1024)
        except urllib.error.HTTPError:
            return b""
        except (urllib.error.URLError, OSError, TimeoutError):
            raise ApiError(0, "offline")
        image = raw[:4] in (b"\x89PNG", b"GIF8", b"RIFF") or raw[:3] == b"\xff\xd8\xff"
        return raw if image else b""
