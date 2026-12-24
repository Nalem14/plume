"""What a note is given to, or taken with: its public link, a conversation of Meet, a card of the Kanban; and several notes at
once (a tag, one note made of them, an archive, a summary). The same calls and the same texts as Notes on the web
(js/carnet-share.js, js/carnet-home.js): change both together."""
import os
import re
import traceback
import urllib.parse
import zipfile
from datetime import date, datetime

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from notes_core import comments, markdown
from notes_core.api import ApiError

SAID = 14000                                         # what a summary of several notes reads (the web's limit)


def cards_url(server, board, card):
    return f"{server}/index.php/apps/kanban/board/{board}/card/{card}"


def file_name(title):
    return re.sub(r'[*|/\\:"<>?]', "", title).strip()[:80].strip() or "note"


def archive_names(notes):
    """The path of each note in an archive: its folder, its title, a number when two have the same."""
    used, out = set(), []
    for n in notes:
        base = (n["category"] + "/" if n["category"] else "") + file_name(markdown.title_of(n["content"]))
        name, k = base, 2
        while name.casefold() in used:
            name, k = f"{base} ({k})", k + 1
        used.add(name.casefold())
        out.append(name + ".md")
    return out


class Reach(QObject):
    publicReady = Signal(str, "QVariantMap")         # a note's public link (its key): {} when there is none
    roomsReady = Signal("QVariantList", str)         # [{token, name, person}], or why they could not be read
    boardsReady = Signal("QVariantList", str)        # [{value, text}] (as a drop-down takes them)
    stacksReady = Signal(str, "QVariantList")        # a board's columns

    # ---- several notes at once -----------------------------------------------------------------------------------------
    def _picked(self, keys):
        keys = keys.toVariant() if hasattr(keys, "toVariant") else keys
        return [self._notes._notes[k] for k in keys if k in self._notes._notes]

    def _title(self, n):
        return markdown.title_of(n["content"]) or self._app.t["untitled"]

    def _told(self, text, ok=True):
        self._notes.done.emit("reach", ok, text)

    @Slot("QVariantList", str, result=bool)
    def tagMany(self, keys, tag):
        tag = re.sub(r"\s+", "-", tag.strip().lstrip("#").strip())
        if not re.fullmatch(r"[^\W\d_][\w\-/]{0,40}", tag) or self.store is None:
            return False
        among = self._picked(keys)
        for n in among:
            if not n["readonly"] and tag.lower() not in markdown.tags(n["content"]):
                self.store.edit(n["key"], content=markdown.add_tag(n["content"], tag))
                self._notes.noteUpdated.emit(n["key"])
        self._notes._changed_here()
        self._told(self._app.plural("tagged", len(among)))
        return True

    @Slot("QVariantList", result=bool)
    def canMerge(self, keys):
        """Not when an attachment would be lost: it is found from the folder of its note, once the note is in the cloud."""
        among = self._picked(keys)
        held = any(markdown.attachments(n["content"]) for n in among)
        return len(among) > 1 and not (held and (len({n["category"] for n in among}) > 1 or any(not n["rid"] for n in among)))

    @Slot("QVariantList", result=str)
    def merge(self, keys):
        """One note made of several, under their titles; those stay."""
        among = self._picked(keys)
        if not among or self.store is None:
            return ""
        parts = []
        for i, n in enumerate(among):
            text = comments.without_refs(comments.split(n["content"])[0])
            parts.append(f"## {self._title(n)}\n\n{markdown.body(text).strip()}" if i else text.strip())
        key = self.store.create("\n\n".join(parts) + "\n", among[0]["category"])
        self._notes._changed_here()
        return key

    @Slot("QVariantList", result=str)
    def together(self, keys):
        """The text of several notes, for Ornis to sum up."""
        return "\n\n".join(f"# {self._title(n)}\n{markdown.body(markdown.read(n['content']))}" for n in self._picked(keys))[:SAID]

    @Slot("QVariantList", str, result=str)
    def summed(self, keys, answer):
        """The summary of several notes as a note, with its sources."""
        among = self._picked(keys)
        if not among or not answer.strip() or self.store is None:
            return ""
        lines = []
        for n in among:
            about = self._ref(n["key"])
            title = re.sub(r"[\[\]]", "", self._title(n))
            lines.append(f"- [{title}]({about['url']})" if about else f"- {title}")
        head = self._app.t["sum_of"].replace("%1", self._app.plural("notes_count", len(among)))
        key = self.store.create(f"# {head}\n\n{answer.strip()}\n\n## {self._app.t['sources']}\n\n" + "\n".join(lines) + "\n", among[0]["category"])
        self._notes._changed_here()
        return key

    @Slot(result=str)
    def archiveName(self):
        return f"Notes {date.today().isoformat()}.zip"

    @Slot("QVariantList", str, str)
    def export(self, keys, folder, path):
        """An archive: these notes, else those of a folder and its subfolders ("": all), in Markdown with their attachments."""
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        among = self._picked(keys) or [n for n in self._notes._notes.values()
                                       if not folder or n["category"] == folder or n["category"].startswith(folder + "/")]
        if not path or not among:
            return
        # read here: the library belongs to the window's thread
        files, wanted = list(zip(archive_names(among), (n["content"] for n in among), strict=True)), []
        for n in among:
            for ref in dict.fromkeys(markdown.attachments(n["content"])):
                name = os.path.normpath((n["category"] + "/" if n["category"] else "") + urllib.parse.unquote(ref))
                if not name.startswith(("..", "/")):
                    wanted.append((name, self._notes._local_attachment(n, ref), n["rid"], urllib.parse.unquote(ref)))

        def write(api):
            missing, seen, part = 0, set(), path + ".part"
            try:
                with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as out:
                    for name, content in files:
                        out.writestr(name, content)
                    for name, local, rid, ref in wanted:
                        if name in seen:
                            continue
                        seen.add(name)
                        try:
                            out.writestr(name, open(local, "rb").read() if local else api.attachment(rid, ref))
                        except (ApiError, OSError, TypeError, ValueError):
                            missing += 1
                os.replace(part, path)
            except OSError:
                traceback.print_exc()
                if os.path.exists(part):
                    os.remove(part)
                return None
            return missing

        def then(missing):
            if missing is None:
                self._told(self._app.t["export_failed"], False)
            elif missing:
                self._told(self._app.plural("exported_missing", missing), False)
            else:
                self._told(self._app.plural("exported_many", len(files)))
        self._told(self._app.t["exporting"])
        self._notes._job("export", write, then)

    @Slot(str)
    def asTemplate(self, key):
        """A copy in the folder « Modèles »."""
        n = self._notes._notes.get(key)
        if n and self.store:
            self.store.create(comments.without_refs(comments.split(n["content"])[0]), self._notes._template_folder())
            self._notes._changed_here()
            self._told(self._app.t["template_made"])

    # ---- a note's details ------------------------------------------------------------------------------------------------
    @Slot(str, result="QVariantList")
    def details(self, key):
        """[{label, value}]: words, characters, reading time, boxes, dates, owner, access, file."""
        n, t = self._notes._notes.get(key), self._app.t
        if n is None:
            return []
        text = markdown.said(n["content"])
        words = markdown.count(text)
        done, total = markdown.checklist(n["content"])
        own = self._notes.sharedWithMe(key)

        def when(at):
            return self.dayTitle(datetime.fromtimestamp(at).date().isoformat()) + ", " + datetime.fromtimestamp(at).strftime("%H:%M") if at else ""
        out = [(t["d_words"], str(words)), (t["d_characters"], str(len(text))), (t["d_reading"], t["d_minutes"].replace("%1", str(max(1, round(words / 200))))),
               (t["d_boxes"], t["d_boxes_of"].replace("%1", str(done)).replace("%2", str(total)) if total else ""),
               (t["d_created"], when(n["created"])), (t["d_modified"], when(n["modified"])), (t["d_owner"], own.get("owner") or t["you"]),
               (t["d_access"], t["share_can_read"] if n["readonly"] else t["share_can_edit"]), (t["d_folder"], n["category"] or t["d_no_folder"]),
               (t["d_file"], (n["path"] or "").strip("/"))]
        return [{"label": a, "value": b} for a, b in out if b]

    # ---- the public link -----------------------------------------------------------------------------------------------
    def _path(self, key):
        n = self._notes._notes.get(key)
        return n["path"] if n and n["rid"] and n["path"] else ""

    def _public(self, share):
        """What the window shows of a public link."""
        if not share:
            return {}
        until = str(share.get("expiration") or "")[:10]
        return {"id": str(share.get("id")), "url": self._notes.public_url(share), "edit": bool(int(share.get("permissions") or 0) & 2),
                "password": bool(share.get("password") or share.get("share_with")), "expires": until,
                "until": self._app.t["expires_on"].replace("%1", self._app._day(date.fromisoformat(until))) if until else ""}

    def _public_job(self, key, change=None):
        """change(api), then the link as the cloud has it. It is read again after a refusal: the switch tells the truth."""
        path = self._path(key)

        def run(api):
            told = ""
            if change:
                try:
                    change(api)
                except ApiError as error:
                    if error.status == 0:
                        raise
                    told = str(error) if error.body else self._app.t["error_server"]
            return api.public_link(path), told

        def then(result):
            share, told = result
            self.publicReady.emit(key, self._public(share))
            if told:
                self._told(told, False)
            if change:
                self._notes.loadSharing()
        self._notes._job("share", run, then, undo=lambda: self.publicReady.emit(key, {"unread": True}), quiet=change is None)

    @Slot(str)
    def loadPublic(self, key):
        if self._path(key):
            self._public_job(key)

    @Slot(str, bool)
    def setPublic(self, key, on):
        path = self._path(key)
        if not path:
            self._told(self._app.t["share_wait_sync"], False)
            self.publicReady.emit(key, {})
            return

        def change(api):
            now = api.public_link(path)
            if on and not now:
                api.add_public(path)
            elif not on and now:
                api.unshare(now["id"])
        self._public_job(key, change)

    @Slot(str, str, "QVariantMap")
    def changePublic(self, key, share_id, patch):
        """patch: {edit: bool} | {password: str} ("" takes it off) | {expires: "yyyy-mm-dd"} ("": never)."""
        form = {}
        if "edit" in patch:
            form["permissions"] = 3 if patch["edit"] else 1
        if "password" in patch:
            form["password"] = str(patch["password"])
        if "expires" in patch:
            form["expireDate"] = str(patch["expires"])
        self._public_job(key, lambda api: api.set_share(share_id, form))

    @Slot(str)
    def copyPublic(self, url):
        QGuiApplication.clipboard().setText(url)
        self._told(self._app.t["copied"])

    # ---- Meet --------------------------------------------------------------------------------------------------------------
    @Slot()
    def loadRooms(self):
        def read(api):
            try:
                return api.rooms(), ""
            except ApiError as error:
                return [], self._app.t["error_offline_action" if error.status == 0 else "error_server"]
        self._notes._job("rooms", read, lambda r: self.roomsReady.emit(*r), quiet=True)

    @Slot(str, str, str)
    def sendTo(self, key, token, name):
        about = self._ref(key)
        if not about:
            self._told(self._app.t["share_wait_sync"], False)
            return
        self._notes._job("send", lambda api: api.say(token, about["url"]), lambda _r: self._told(self._app.t["sent_in"].replace("%1", name)))

    @Slot(str)
    def askEdit(self, key):
        """A read-only note: its owner is asked, in Meet, to let one write in it."""
        n = self._notes._notes.get(key)
        own = self._notes._sharing[1].get(int(n["rid"])) if n and n["rid"] and self._notes._sharing else None
        about = self._ref(key) if own else None
        if not about or not own.get("uid"):
            return
        text = self._app.t["ask_edit_text"].replace("%1", about["title"]).replace("%2", about["url"])
        self._notes._job("send", lambda api: api.say(api.talk_to(own["uid"]), text),
                         lambda _r: self._told(self._app.t["asked_edit"].replace("%1", own["owner"])))

    # ---- the Kanban -----------------------------------------------------------------------------------------------------------
    @Slot()
    def loadBoards(self):
        def read(api):
            try:
                return [{"value": str(b["id"]), "text": str(b.get("title") or "")} for b in api.boards()], ""
            except ApiError as error:
                return [], self._app.t["error_offline_action" if error.status == 0 else "error_server"]
        self._notes._job("boards", read, lambda r: self.boardsReady.emit(*r), quiet=True)

    @Slot(str)
    def loadStacks(self, board):
        self._notes._job("boards", lambda api: [{"value": str(s["id"]), "text": str(s.get("title") or "")} for s in api.stacks(board)],
                         lambda found: self.stacksReady.emit(board, found))

    @Slot(str, str, str, str, str, str)
    def makeCard(self, key, line, title, board, stack, where):
        """A line becomes a card, which holds the address of the note; the margin keeps it beside the line."""
        about = self._ref(key)
        if not about:
            self._told(self._app.t["share_wait_sync"], False)
            return
        server = self._notes._server()

        def make(api):
            card = api.add_card(stack, title[:255], f"[{about['title']}]({about['url']})")
            return {"kind": "card", "ref": cards_url(server, board, card["id"]), "title": f"{title} ({where})"}
        self._notes._job("link", make, lambda link: self._link(key, link, line, "card_made"))
