"""The files of the account's Drive, to choose from in an app (the Drive of Meet's « + », « Fichier du Drive » in Notes): what a
folder holds, a search by name, a file. Blocking calls, for a worker thread; (status, …) with 0 when there is no network.
"""
import email.utils
import posixpath
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import cloud

PROPS = "<d:resourcetype/><d:getcontentlength/><d:getlastmodified/><oc:permissions/><oc:fileid/>"
SPACES = 'xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"'
FOUND = 60                       # a search shows this many
# the icon of a file by its ending
ICONS = {"document": "doc docx odt rtf pdf", "sheet": "xls xlsx ods csv", "slides": "ppt pptx odp", "whiteboard": "whiteboard",
         "image": "png jpg jpeg gif webp heic heif svg bmp tiff avif", "note": "md txt"}
ICON_OF = {ext: icon for icon, exts in ICONS.items() for ext in exts.split()}


def icon(row):
    return "folder" if row["dir"] else ICON_OF.get(row["name"].rpartition(".")[2].lower(), "document")


def rows(raw, user):
    """The answer of a PROPFIND or a SEARCH: [{path, name, dir, size, at, shareable, id}], hidden ones left out."""
    out = []
    for r in ET.fromstring(raw).findall("{DAV:}response"):
        href = urllib.parse.unquote(urllib.parse.urlsplit(r.findtext("{DAV:}href") or "").path)
        path = "/" + href.split(f"/files/{user}", 1)[-1].strip("/")
        if any(part.startswith(".") for part in path.split("/")):
            continue
        try:
            at = int(email.utils.parsedate_to_datetime(r.findtext(".//{DAV:}getlastmodified") or "").timestamp())
        except (TypeError, ValueError):
            at = 0
        rights = r.findtext(".//{http://owncloud.org/ns}permissions")
        size = r.findtext(".//{DAV:}getcontentlength") or ""
        out.append({"path": path, "name": posixpath.basename(path), "dir": r.find(".//{DAV:}collection") is not None,
                    "size": int(size) if size.isdigit() else 0, "at": at, "shareable": rights is None or "R" in rights,
                    "id": r.findtext(".//{http://owncloud.org/ns}fileid") or ""})
    return out


def _address(user, path):
    return f"/remote.php/dav/files/{urllib.parse.quote(user)}{urllib.parse.quote(path)}"


def ask_folder(account, path):
    return cloud.dav(*account, _address(account[1], path), "PROPFIND",
                     f'<?xml version="1.0"?><d:propfind {SPACES}><d:prop>{PROPS}</d:prop></d:propfind>', depth="1")


def ask_words(account, words):
    """Files and folders of the whole Drive whose name holds the words, the latest first."""
    like = escape("%" + words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    return cloud.dav(*account, "/remote.php/dav/", "SEARCH",
                     f'<?xml version="1.0"?><d:searchrequest {SPACES}><d:basicsearch><d:select><d:prop>{PROPS}</d:prop></d:select>'
                     f'<d:from><d:scope><d:href>/files/{escape(urllib.parse.quote(account[1]))}</d:href><d:depth>infinity</d:depth></d:scope></d:from>'
                     f'<d:where><d:like><d:prop><d:displayname/></d:prop><d:literal>{like}</d:literal></d:like></d:where>'
                     '<d:orderby><d:order><d:prop><d:getlastmodified/></d:prop><d:descending/></d:order></d:orderby>'
                     f'<d:limit><d:nresults>{FOUND}</d:nresults></d:limit></d:basicsearch></d:searchrequest>', content_type="text/xml; charset=utf-8")


def folder(account, path):
    """(status, what the folder holds: folders first, then files, by name)."""
    status, raw = ask_folder(account, path)
    found = [r for r in rows(raw, account[1]) if r["path"] != path] if status == 207 else []
    return status, sorted(found, key=lambda r: (not r["dir"], r["name"].lower()))


def search(account, words):
    status, raw = ask_words(account, words)
    return status, sorted((r for r in rows(raw, account[1]) if r["path"] != "/"), key=lambda r: -r["at"]) if status == 207 else []


def content(account, path):
    """(status, the bytes of a file)."""
    return cloud.dav(*account, _address(account[1], path), "GET")
