"""The cloud's Notes app (API v1), with the app password of Orneos Connect, plus what it does not offer: the looks
and links of a note (our own app of the cloud, OWN, shared with Notes on the web), the notes deleted recently (the
Files trash: a note is a Markdown file in the Notes folder), and a note shared by a public link or with people of the
cloud (the sharing API, on the note's file).

Notes are files: a note's id is its file id, its title its file name, its category the folder it is in, and
its ETag changes with its content. A change sent with If-Match is refused (412) when the cloud's copy moved.
"""
import http.client
import json
import re
import ssl
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from base64 import b64encode

BASE = "/index.php/apps/notes/api/v1"
OWN = "/index.php/apps/orneos_notes/api"
D, NC, OC = "DAV:", "http://nextcloud.com/ns", "http://owncloud.org/ns"


class ApiError(Exception):
    def __init__(self, status, message="", body=None):
        super().__init__(message or f"HTTP {status}")
        self.status = status          # 0: no network
        self.body = body
        self.unread = False           # the cloud has this note but could not read its text: it alone waits


def failed(remote):
    """The storage of the cloud failed while it read this note: the Notes app still answers 200, with the name of its error
    as the text ("Erreur : OCP\\Files\\GenericFileException", "error": true). That is never the text of the note."""
    return isinstance(remote, dict) and bool(remote.get("error"))


def without_text(remote):
    """What such an answer says for sure (id, ETag, title, folder), without the text nor "read only", both made up"""
    return {k: v for k, v in remote.items() if k not in ("content", "readonly")} if failed(remote) else remote


class Api:
    """One keep-alive connection (the worker thread makes several calls in a row)."""

    def __init__(self, account, timeout=30):
        self.server, self.user, self.password = account
        parts = urllib.parse.urlsplit(self.server)
        self._scheme, self._host, self._prefix = parts.scheme, parts.netloc, parts.path.rstrip("/")
        self._auth = "Basic " + b64encode(f"{self.user}:{self.password}".encode()).decode()
        self._timeout = timeout
        self._conn = None

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def request(self, method, path, body=None, headers=None):
        """(status, headers, raw body). Once more on a dropped keep-alive connection."""
        all_headers = {"Authorization": self._auth, "User-Agent": "Orneos Notes", "OCS-APIRequest": "true",
                       "Accept": "application/json"}
        all_headers.update(headers or {})
        data = body.encode() if isinstance(body, str) else body
        for attempt in (1, 2):
            kept = self._conn is not None
            try:
                if self._conn is None:
                    if self._scheme == "https":
                        self._conn = http.client.HTTPSConnection(self._host, timeout=self._timeout,
                                                                 context=ssl.create_default_context())
                    else:
                        self._conn = http.client.HTTPConnection(self._host, timeout=self._timeout)
                self._conn.request(method, self._prefix + path, body=data, headers=all_headers)
                res = self._conn.getresponse()
                raw = res.read()
                return res.status, {k.lower(): v for k, v in res.getheaders()}, raw
            except (http.client.HTTPException, ConnectionError, TimeoutError, OSError) as error:
                self.close()
                # a write is sent again only on a kept connection the server had closed: after a timeout the cloud may
                # have done it already (a new note would be there twice)
                again = method in ("GET", "PROPFIND") or kept and not isinstance(error, TimeoutError)
                if attempt == 2 or not again:
                    raise ApiError(0, "offline")
        raise ApiError(0, "offline")

    def call(self, method, path, body=None, headers=None):
        extra = dict(headers or {})
        payload = None
        if body is not None:
            extra.setdefault("Content-Type", "application/json")
            payload = json.dumps(body)
        status, res_headers, raw = self.request(method, BASE + path, payload, extra)
        try:
            data = json.loads(raw) if raw else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = None
        if status >= 400:
            message = data.get("message") if isinstance(data, dict) else ""
            raise ApiError(status, str(message or ""), data)
        return data, res_headers

    # ---- notes ---------------------------------------------------------------------------------------------
    def settings(self):
        data, _ = self.call("GET", "/settings")
        return data if isinstance(data, dict) else {}

    def notes_meta(self):
        """Every note without its content: ids, ETags, titles, folders (to see what changed)."""
        data, _ = self.call("GET", "/notes?exclude=content")
        return [n for n in (data or []) if isinstance(n, dict) and n.get("id") is not None]

    def notes_full(self):
        """Every note with its text; those the cloud could not read are left out (read again on the next sync)."""
        data, _ = self.call("GET", "/notes")
        return [n for n in (data or []) if isinstance(n, dict) and n.get("id") is not None and not failed(n)]

    def note(self, note_id):
        data, _ = self.call("GET", f"/notes/{int(note_id)}")
        if failed(data):
            error = ApiError(503, "unreadable note")
            error.unread = True
            raise error
        return data

    own = None                   # our app of the cloud (OWN) is there for this account: None as long as nobody asked

    def create(self, note, key=""):
        """A new note. Our own route when the account has it: written in one go (the Notes app writes the file twice and,
        when it is read in between, leaves an empty twin), and the same key never makes a second one."""
        if self.own is not False:
            try:
                return self.mine("POST", "/notes", {"title": note["title"], "content": note["content"], "key": key,
                                                    "category": note["category"], "favorite": bool(note["favorite"]),
                                                    "modified": int(note["modified"] or 0)})
            except ApiError as error:
                if error.status not in (404, 405):
                    raise
                self.own = False
        data, _ = self.call("POST", "/notes", {"title": note["title"], "content": note["content"],
                                               "category": note["category"], "favorite": bool(note["favorite"]),
                                               "modified": int(note["modified"] or 0)})
        return data

    def create_all(self, notes):
        """Some notes of a book in one call: the notes in the same order, None for one that could not be made; None when the cloud does not offer it"""
        try:
            made = self.mine("POST", "/books/notes", {"notes": notes})
        except ApiError as error:
            if error.status in (0, 401, 429):
                raise
            return None
        return made if isinstance(made, list) else None

    def book_ornis(self, body, stop, on_text):
        """Ornis in a book: its answer as it is written → {text, windows}. stop: {now, close()} set from another thread; ApiError(0) when the network fails, with .began"""
        began = [False]
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        make = http.client.HTTPSConnection if self._scheme == "https" else http.client.HTTPConnection
        conn = make(self._host, timeout=170, **({"context": ssl.create_default_context()} if self._scheme == "https" else {}))
        try:
            conn.connect()
            stop.conn = conn
            conn.request("POST", self._prefix + OWN + "/books/ornis", body=payload, headers={"Authorization": self._auth, "User-Agent": "Orneos Notes", "OCS-APIRequest": "true",
                                                                                           "Accept": "text/event-stream", "Content-Type": "application/json"})
            res = conn.getresponse()
            if res.status >= 300 or "text/event-stream" not in (res.getheader("Content-Type") or ""):
                raise ApiError(404 if res.status < 400 else res.status)
            said, out = [], None
            for raw in res:
                if stop.now:
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    d = json.loads(line[5:])
                except ValueError:
                    continue
                if d.get("t"):
                    began[0] = True
                    said.append(d["t"])
                    on_text("".join(said))
                elif d.get("end"):
                    out = {"text": "".join(said), "windows": d.get("windows") or []}
                elif d.get("error"):
                    raise ApiError(429 if d["error"] == "quota" else 502, d["error"])
            if out is None:
                raise ConnectionError
            return out
        except (http.client.HTTPException, ConnectionError, TimeoutError, OSError, AttributeError, ValueError):
            # (AttributeError, ValueError: closed from the other thread while it was read)
            error = ApiError(0, "offline")
            error.began = began[0]
            raise error from None
        finally:
            stop.conn = None
            conn.close()

    def update(self, note_id, note, etag):
        """Refused with 412 (ApiError, the cloud's note in .body) when the note changed in the cloud since etag."""
        headers = {"If-Match": f'"{etag}"'} if etag else {}
        data, _ = self.call("PUT", f"/notes/{int(note_id)}",
                            {"title": note["title"], "content": note["content"], "category": note["category"],
                             "favorite": bool(note["favorite"]), "modified": int(note["modified"] or 0)}, headers)
        return data

    def delete(self, note_id):
        """To the cloud's Files trash (30 days)."""
        try:
            self.call("DELETE", f"/notes/{int(note_id)}")
        except ApiError as error:
            if error.status != 404:
                raise

    # ---- what the cloud keeps of a note beside its text: colour, paper, links of its margin, preferences ------------
    def mine(self, method, path, body=None):
        """Our app of the cloud (orneos_notes). 404: this account does not have it (yet)."""
        status, headers, raw = self.request(method, OWN + path, json.dumps(body) if body is not None else None,
                                            {"Content-Type": "application/json"} if body is not None else None)
        try:
            data = json.loads(raw) if raw else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = None
        if status >= 300 or data is None:
            # a page instead of an answer (a redirection to the site): the app is not there
            raise ApiError(404 if status < 400 else status, str(data.get("message") or "") if isinstance(data, dict) else "", data)
        self.own = True
        return data

    def state(self):
        """{prefs, notes: {id: look}, settings}."""
        data = self.mine("GET", "/state")
        return data if isinstance(data, dict) else {}

    def set_prefs(self, prefs):
        return self.mine("PUT", "/prefs", {"prefs": prefs})

    def set_look(self, note_id, patch):
        return self.mine("PUT", f"/notes/{int(note_id)}", {"data": patch})

    def created(self, ids):
        """{id: when the note was made} (the Notes app only says when it changed)."""
        data = self.mine("POST", "/created", {"ids": [int(i) for i in ids]})
        return {int(k): int(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def _form(self, path, field, name, data, content_type, extra=None):
        boundary = "orneos" + uuid.uuid4().hex
        parts = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                         for k, v in (extra or {}).items())
        body = (parts + f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\n"
                f"Content-Type: {content_type}\r\n\r\n".encode() + data + f"\r\n--{boundary}--\r\n".encode())
        status, _, raw = self.request("POST", path, body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            answer = json.loads(raw) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            answer = {}
        if status >= 300:
            raise ApiError(status if status >= 400 else 404, "", answer)
        return answer

    def photo(self, data, content_type="image/jpeg"):
        """The words of a photo, read by Ornis: the id of the task to follow."""
        return int(self._form(OWN + "/ornis/photo", "photo", "photo.jpg", data, content_type).get("task") or 0)

    def forget_photo(self, task):
        try:
            self.mine("DELETE", f"/ornis/photo/{int(task)}")
        except ApiError:
            pass                               # the cloud drops it by itself a little later

    def transcribe(self, data, name="audio.ogg", content_type="audio/ogg", language=""):
        answer = self._form("/ocs/v2.php/apps/orneos/api/v1/ornis/transcribe?format=json", "audio", name, data, content_type,
                            {"language": language} if language else None)
        return str((((answer.get("ocs") or {}).get("data") or {}).get("text")) or "").strip()

    # ---- attachments (images shown in a note, kept in the folder .attachments.<id> beside it) ----------------
    def upload(self, note_id, name, data, content_type="application/octet-stream"):
        """The attachment's path relative to the note (".attachments.123/photo.png"), as the note links it."""
        boundary = "orneos" + uuid.uuid4().hex
        safe = name.replace('"', "").replace("\r", "").replace("\n", "") or "image.png"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe}\"\r\n"
                f"Content-Type: {content_type}\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        status, _, raw = self.request("POST", f"{BASE}/attachment/{int(note_id)}", body,
                                      {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        if status >= 400:
            raise ApiError(status, "upload")
        try:
            return (json.loads(raw) or {}).get("filename") or ""
        except (json.JSONDecodeError, UnicodeDecodeError):
            return ""

    def attachment(self, note_id, path):
        status, _, raw = self.request("GET", f"{BASE}/attachment/{int(note_id)}?path={urllib.parse.quote(path)}",
                                      None, {"Accept": "*/*"})
        if status >= 400:
            raise ApiError(status, "attachment")
        return raw

    # ---- recently deleted (the Files trash, filtered on the Notes folder) -----------------------------------
    def _dav(self, method, path, body=None, headers=None):
        all_headers = {"Content-Type": "application/xml; charset=utf-8"} if body else {}
        all_headers.update(headers or {})
        return self.request(method, path, body, all_headers)

    def trash(self, notes_path):
        """[{name, title, category, deleted, href}] of the notes deleted from the Notes folder."""
        folder = "/" + (notes_path or "Notes").strip("/") + "/"
        body = (f'<d:propfind xmlns:d="{D}" xmlns:nc="{NC}" xmlns:oc="{OC}"><d:prop><nc:trashbin-filename/>'
                '<nc:trashbin-original-location/><nc:trashbin-deletion-time/><d:getcontentlength/>'
                '<d:resourcetype/></d:prop></d:propfind>')
        status, _, raw = self._dav("PROPFIND", f"/remote.php/dav/trashbin/{urllib.parse.quote(self.user)}/trash/",
                                   body, {"Depth": "1"})
        if status != 207:
            raise ApiError(status, "trash")
        out = []
        for resp in ET.fromstring(raw).findall(f"{{{D}}}response"):
            href = resp.findtext(f"{{{D}}}href") or ""
            props = resp.find(f".//{{{D}}}prop")
            if props is None or props.find(f"{{{D}}}resourcetype/{{{D}}}collection") is not None:
                continue
            original = "/" + (props.findtext(f"{{{NC}}}trashbin-original-location") or "").lstrip("/")
            name = props.findtext(f"{{{NC}}}trashbin-filename") or ""
            if not original.startswith(folder) or not name.lower().endswith((".md", ".txt", ".markdown")):
                continue
            inside = original[len(folder):]
            if "/.attachments." in "/" + inside:
                continue
            category = inside.rsplit("/", 1)[0] if "/" in inside else ""
            out.append({"href": href, "name": name, "title": name.rsplit(".", 1)[0], "category": category,
                        "original": original.strip("/"),
                        "deleted": int(props.findtext(f"{{{NC}}}trashbin-deletion-time") or 0)})
        return sorted(out, key=lambda x: -x["deleted"])

    # ---- versions (the Files versions of the note's file: the cloud keeps them 90 days) ------------------------
    def versions(self, file_id):
        """[{href, modified, size}] of the earlier versions of a note (its id is its file's), newest first. Nextcloud
        (26 and later) lists the current version too, with the file's mtime: it is no file of the versions folder (a GET
        of it is a 404, the cloud's error popup), and it is the note itself: left out, as « Current version » of Files."""
        body = (f'<d:propfind xmlns:d="{D}"><d:prop><d:getlastmodified/><d:getcontentlength/></d:prop></d:propfind>')
        status, _, raw = self._dav("PROPFIND", f"/remote.php/dav/versions/{urllib.parse.quote(self.user)}/versions/{int(file_id)}",
                                   body, {"Depth": "1"})
        if status == 404:
            return []
        if status != 207:
            raise ApiError(status, "versions")
        out = []
        for resp in ET.fromstring(raw).findall(f"{{{D}}}response"):
            href = resp.findtext(f"{{{D}}}href") or ""
            name = href.rstrip("/").rsplit("/", 1)[-1]
            if not name.isdigit() or href.rstrip("/").endswith(f"/versions/{int(file_id)}"):
                continue                       # the collection itself
            props = resp.find(f".//{{{D}}}prop")
            size = props.findtext(f"{{{D}}}getcontentlength") if props is not None else ""
            out.append({"href": href, "modified": int(name), "size": int(size or 0)})
        current = self._mtime(file_id)
        out = [v for v in out if v["modified"] != current] if current else out
        return sorted(out, key=lambda v: -v["modified"])

    def _mtime(self, file_id):
        """The modification time of the note's file (the current version's timestamp), 0 if unknown."""
        try:
            data, _ = self.call("GET", f"/notes/{int(file_id)}?exclude=content")
        except ApiError:
            return 0
        return int(data.get("modified") or 0) if isinstance(data, dict) else 0

    def version_content(self, href):
        status, _, raw = self._dav("GET", urllib.parse.urlsplit(href).path)
        if status >= 400:
            raise ApiError(status, "version")
        return raw.decode("utf-8", "replace")

    def trash_content(self, href):
        status, _, raw = self._dav("GET", urllib.parse.urlsplit(href).path)
        if status >= 400:
            raise ApiError(status, "trash item")
        return raw.decode("utf-8", "replace")

    def mkdir(self, notes_path, category):
        """The folders of a category, made when they are not there."""
        at = f"/remote.php/dav/files/{urllib.parse.quote(self.user)}"
        for part in ((notes_path or "Notes").strip("/") + "/" + category.strip("/")).split("/"):
            at += "/" + urllib.parse.quote(part, safe="")
            status, _, _ = self._dav("MKCOL", at)
            if status not in (201, 405):
                raise ApiError(status, "folder")

    def put_file(self, path, data):
        """A file of the Drive, written or written again; path: from the root of the files"""
        status, _, _ = self._dav("PUT", self._file(path), data, {"Content-Type": "application/octet-stream"})
        if status not in (200, 201, 204):
            raise ApiError(status, "file")

    def restore(self, href, category="", notes_path="Notes"):
        """Its folder first: Notes removes a folder left empty, and the trash puts back what has no folder any more at
        the root of the files, out of the notes."""
        if category:
            self.mkdir(notes_path, category)
        path = urllib.parse.urlsplit(href).path
        name = path.rstrip("/").rsplit("/", 1)[-1]
        target = f"{self.server}/remote.php/dav/trashbin/{urllib.parse.quote(self.user)}/restore/{name}"
        status, _, _ = self._dav("MOVE", path, None, {"Destination": target})
        if status not in (200, 201, 204):
            raise ApiError(status, "restore")

    def purge(self, href):
        status, _, _ = self._dav("DELETE", urllib.parse.urlsplit(href).path)
        if status not in (200, 204, 404):
            raise ApiError(status, "purge")

    # ---- sharing with people of the cloud (the sharing API, on the note's file, as in the cloud) ---------------
    SHARES = "/ocs/v2.php/apps/files_sharing/api/v1/shares"
    PEOPLE = (0, 1, 4, 7)            # an account, a group, an e-mail address, a team

    def _ocs(self, method, path, form=None):
        body = urllib.parse.urlencode(form) if form is not None else None
        status, _, raw = self.request(method, path + ("&" if "?" in path else "?") + "format=json", body,
                                      {"Content-Type": "application/x-www-form-urlencoded"} if body else None)
        if status >= 400:
            # what the cloud says of it, in the account's language (« ce mot de passe est trop courant »)
            try:
                told = str(((json.loads(raw or b"{}").get("ocs") or {}).get("meta") or {}).get("message") or "")
            except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
                told = ""
            raise ApiError(status, told or "share", {"told": told} if told else None)
        try:
            return (json.loads(raw or b"{}").get("ocs") or {}).get("data")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    def sharees(self, search):
        """[{type, with, name, sub}]: the accounts, groups, teams and e-mail addresses that match (exact first)."""
        query = urllib.parse.urlencode({"search": search, "itemType": "file", "perPage": 8, "lookup": "false"})
        data = self._ocs("GET", f"/ocs/v2.php/apps/files_sharing/api/v1/sharees?{query}") or {}
        out, seen = [], set()
        for group in (data.get("exact") or {}, data):
            for kind in ("users", "groups", "circles", "emails"):
                for item in group.get(kind) or []:
                    value = item.get("value") or {}
                    entry = (int(value.get("shareType", -1)), str(value.get("shareWith") or ""))
                    if entry[0] in self.PEOPLE and entry[1] and entry not in seen:
                        seen.add(entry)
                        out.append({"type": entry[0], "with": entry[1], "name": str(item.get("label") or entry[1]),
                                    "sub": str(item.get("shareWithDisplayNameUnique") or item.get("subline") or "")})
        return out

    def shares(self, internal_path):
        """[{id, type, with, name, editable}]: the people the note is shared with (not its public link)."""
        query = urllib.parse.urlencode({"path": internal_path, "reshares": "false"})
        return [{"id": str(s.get("id")), "type": int(s.get("share_type")), "with": str(s.get("share_with") or ""),
                 "name": str(s.get("share_with_displayname") or s.get("share_with") or ""),
                 "editable": bool(int(s.get("permissions") or 0) & 2)}
                for s in self._ocs("GET", f"{self.SHARES}?{query}") or []
                if isinstance(s, dict) and int(s.get("share_type", -1)) in self.PEOPLE]

    def share(self, internal_path, share_type, share_with, editable, write=3):
        """write: what one who may write can do (15 for a folder: files made and taken away in it too)"""
        return self._ocs("POST", self.SHARES, {"path": internal_path, "shareType": int(share_type),
                                               "shareWith": share_with, "permissions": write if editable else 1})

    def public_link(self, internal_path):
        """The note's public link as the cloud has it (its token, rights, password, expiry), None without one."""
        query = urllib.parse.urlencode({"path": internal_path, "reshares": "false"})
        return next((s for s in self._ocs("GET", f"{self.SHARES}?{query}") or [] if isinstance(s, dict) and int(s.get("share_type", -1)) == 3), None)

    def add_public(self, internal_path):
        return self._ocs("POST", self.SHARES, {"path": internal_path, "shareType": 3, "permissions": 1})

    def set_share(self, share_id, form):
        return self._ocs("PUT", f"{self.SHARES}/{urllib.parse.quote(str(share_id))}", form)

    # ---- Meet and the Kanban, as the web app calls them ----------------------------------------------------------
    def rooms(self):
        """[{token, name, person}] of the conversations one can write in, the last active first."""
        found = [r for r in self._ocs("GET", "/ocs/v2.php/apps/spreed/api/v4/room") or [] if isinstance(r, dict)
                 and not r.get("readOnly") and int(r.get("type") or 0) < 4 and (r.get("permissions") is None or int(r["permissions"]) & 128)]
        return [{"token": str(r["token"]), "name": str(r.get("displayName") or r.get("name") or ""), "person": int(r["type"]) == 1}
                for r in sorted(found, key=lambda r: -int(r.get("lastActivity") or 0))]

    def talk_to(self, uid):
        """The conversation with this person (the one there is, or a new one): its token."""
        return str((self._ocs("POST", "/ocs/v2.php/apps/spreed/api/v4/room", {"roomType": 1, "invite": uid}) or {}).get("token") or "")

    def say(self, token, text):
        return self._ocs("POST", f"/ocs/v2.php/apps/spreed/api/v1/chat/{urllib.parse.quote(token)}", {"message": text})

    def _deck(self, method, path, body=None):
        status, _, raw = self.request(method, "/index.php/apps/deck" + path, json.dumps(body) if body is not None else None,
                                      {"Content-Type": "application/json"} if body is not None else None)
        if status >= 300:
            raise ApiError(status, "kanban")
        try:
            return json.loads(raw or b"null")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ApiError(502, "kanban") from None

    def boards(self):
        return [b for b in self._deck("GET", "/boards") or [] if not b.get("archived") and not b.get("deletedAt")
                and (b.get("permissions") or {}).get("PERMISSION_EDIT")]

    def stacks(self, board):
        return self._deck("GET", f"/stacks/{int(board)}") or []

    def add_card(self, stack, title, text):
        return self._deck("POST", "/cards", {"title": title, "stackId": int(stack), "type": "plain", "order": 999, "description": text})

    def update_share(self, share_id, editable, write=3):
        return self._ocs("PUT", f"{self.SHARES}/{urllib.parse.quote(str(share_id))}", {"permissions": write if editable else 1})

    # ---- folders someone shared: a book one is invited to write in ------------------------------------------------
    def given(self):
        """[{id, path, name, who, edit}] of the folders others shared with the account"""
        out = []
        for s in self._ocs("GET", f"{self.SHARES}?shared_with_me=true") or []:
            if isinstance(s, dict) and s.get("item_type") == "folder":
                path = str(s.get("path") or s.get("file_target") or "")
                out.append({"id": str(s.get("id")), "path": path, "name": path.rstrip("/").rsplit("/", 1)[-1],
                            "who": str(s.get("displayname_owner") or s.get("uid_owner") or ""), "edit": bool(int(s.get("permissions") or 0) & 2)})
        return out

    def _file(self, path):
        return f"/remote.php/dav/files/{urllib.parse.quote(self.user)}/" + urllib.parse.quote(path.strip("/"))

    def book_in(self, path):
        """The index of the book there is in this folder (a note at its top), None without one"""
        status, _, raw = self._dav("PROPFIND", self._file(path), f'<d:propfind xmlns:d="{D}"><d:prop><d:getcontentlength/></d:prop></d:propfind>', {"Depth": "1"})
        if status != 207:
            raise ApiError(status, "folder")
        files = [(r.findtext(f"{{{D}}}href") or "", int(r.findtext(f".//{{{D}}}getcontentlength") or 0)) for r in ET.fromstring(raw).findall(f"{{{D}}}response")[1:]]
        for href, _size in [x for x in files if re.search(r"\.(md|markdown|txt)$", urllib.parse.unquote(x[0]), re.I) and x[1] < 400000][:4]:
            status, _, raw = self.request("GET", urllib.parse.urlsplit(href).path)
            text = raw.decode("utf-8", "replace") if status == 200 else ""
            if re.match(r"---\n(?:[^\n]*\n)*?book: book\n", text):
                return text
        return None

    def adopt(self, path, notes_path, category, name):
        """A folder someone shared, put among the notes of this account only (the same files)"""
        self.mkdir(notes_path, category)
        target = self.server + self._file((notes_path or "Notes").strip("/") + "/" + category + "/" + name)
        status, _, _ = self._dav("MOVE", self._file(path), None, {"Destination": target, "Overwrite": "F"})
        if status not in (201, 204):
            raise ApiError(status, "folder")

    def unshare(self, share_id):
        return self._ocs("DELETE", f"{self.SHARES}/{urllib.parse.quote(str(share_id))}")

    def sharing(self):
        """Every share of the account in one go: ({file id: [{id, type, with, name, editable}]} of what it shares
        (a public link is type 3), {file id: {id, owner, editable}} of what is shared with it)."""
        out, received = {}, {}
        for s in self._ocs("GET", f"{self.SHARES}?reshares=false") or []:
            if isinstance(s, dict) and int(s.get("share_type", -1)) in self.PEOPLE + (3,) and s.get("file_source"):
                out.setdefault(int(s["file_source"]), []).append(
                    {"id": str(s.get("id")), "type": int(s["share_type"]), "with": str(s.get("share_with") or ""),
                     "name": str(s.get("share_with_displayname") or s.get("share_with") or ""),
                     "editable": bool(int(s.get("permissions") or 0) & 2)})
        for s in self._ocs("GET", f"{self.SHARES}?shared_with_me=true") or []:
            if isinstance(s, dict) and s.get("file_source"):
                received[int(s["file_source"])] = {"id": str(s.get("id")), "editable": bool(int(s.get("permissions") or 0) & 2),
                                                   "owner": str(s.get("displayname_owner") or s.get("uid_owner") or ""),
                                                   "uid": str(s.get("uid_owner") or "")}
        return out, received
