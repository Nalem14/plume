"""The notes of a call (QML: `calls.notes`), the same as Meet web's (js/meet-call.js, js/meet-notes.js; the cloud's side is
the app meet, lib/Service/Notes.php). Someone turns them on and pays for them with their Ornis limits; each one's voice is
written down only once they agree; the minutes are written by the cloud when the call ends, then posted in the
conversation. The engine (engine/notes.js) cuts our voice into sentences; here each piece goes to the cloud and its words
to the others of the call. Nothing of it is kept on this computer.
"""
import base64
import time
from datetime import datetime

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

CAPTION_SECONDS = 8


class CallNotes(QObject):
    changed = Signal()                 # the notes of the call, our answer, busy
    linesChanged = Signal()            # its transcript
    captionChanged = Signal()
    told = Signal(str, bool)           # a word for the person: (text, is it a problem)
    listChanged = Signal()             # the notes of a conversation, one of them (the page)
    ended = Signal(str, int)           # we left a call with notes: its conversation, their id

    def __init__(self, calls):
        super().__init__(calls)
        self.calls, self.app, self.library = calls, calls.app, calls.library
        self._live = None              # {id, by, byName, …} of the call we are in
        self._answers = {}             # notes id → may our voice be written down
        self._over = False             # the limit of who pays is reached
        self._busy = False
        self._lines = []
        self._caption = {}
        self._sending = 0
        self._voice_done = False
        self._waits = []               # [(until, not before, then)]: the last words on their way
        self._wait_timer = QTimer(self)
        self._wait_timer.setInterval(80)
        self._wait_timer.timeout.connect(self._check_waits)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(lambda: self._show_caption({}))
        self._page = {"token": "", "loaded": False, "list": [], "one": None, "error": ""}
        self._again = QTimer(self)     # notes under way, or being written: read again until they are there
        self._again.setSingleShot(True)
        self._again.timeout.connect(lambda: self._read_one(self._page["token"], (self._page["one"] or {}).get("id", 0)))
        self.app.accountChanged.connect(self._account_changed)

    # ---- for the QML ---------------------------------------------------------------------------------------
    @Property("QVariantMap", notify=changed)
    def live(self):
        """The notes being taken: {id, by, byName, mine, mayStop, agreed: "yes" | "no" | "" (not answered)}, or {}."""
        n = self._live
        if not n:
            return {}
        answer = self._answers.get(n["id"])
        mine = n.get("by") == self._me()
        return {"id": n["id"], "by": n.get("by", ""), "byName": n.get("byName") or self.app.t["stage_guest"], "mine": mine,
                "mayStop": mine or bool(self.library.room.get("moderator") and self.library.current == self.calls.token),
                "agreed": "" if answer is None else "yes" if answer else "no", "over": self._over}

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property("QVariantList", notify=linesChanged)
    def lines(self):
        return self._lines

    @Property("QVariantMap", notify=captionChanged)
    def caption(self):
        return self._caption

    @Property("QVariantMap", notify=listChanged)
    def page(self):
        return self._page

    # ---- during the call -----------------------------------------------------------------------------------
    def _me(self):
        talk = self.library.talk()
        return talk.user if talk else ""

    def _token(self):
        call = self.calls.call
        return self.calls.token if call is not None and call.phase == "in_call" else ""

    def _tell_page(self, value):
        call = self.calls.call
        if call is not None:
            call.send("notes", value)

    def reset(self):
        self._live, self._over, self._busy, self._lines = None, False, False, []
        self._hide.stop()
        self._caption = {}
        self.changed.emit()
        self.linesChanged.emit()
        self.captionChanged.emit()

    def load(self):
        """What the cloud says of this call's notes: on joining, and when someone turns them on or off."""
        token, talk = self._token(), self.library.talk()
        if not token or talk is None:
            return

        def then(result):
            if token == self._token() and isinstance(result, tuple) and result[0] == 200 and isinstance(result[1], dict):
                self._set(result[1].get("live"))
        self.library._bg(lambda: talk.notes_live(token), then)

    def _set(self, live):
        before, live = self._live, live if isinstance(live, dict) and live.get("id") else None
        if (before or {}).get("id") == (live or {}).get("id"):
            return
        self._live, self._over = live, False
        if live:
            if live.get("by") == self._me():
                self._answers[live["id"]] = True
            self._read_lines(live["id"])
        else:
            self.told.emit(self.app.t["cn_ended"], False)
            self._show_caption({})
        self._tick()
        self.changed.emit()

    def _read_lines(self, notes_id):
        """What was said before we came."""
        token, talk = self._token(), self.library.talk()

        def then(result):
            if not self._live or self._live["id"] != notes_id or not isinstance(result, tuple) or not isinstance(result[1], dict):
                return
            have = {(x["said"], x["text"]) for x in self._lines}
            for x in result[1].get("lines") or []:
                if (x["said"], x["text"]) not in have:
                    self._lines.append(self._line(x.get("name", ""), x["actor"][6:] if x.get("actor", "").startswith("users/") else "",
                                                  x["text"], x["said"]))
            self._lines = sorted(self._lines, key=lambda x: x["said"])
            self.linesChanged.emit()
        self.library._bg(lambda: talk.notes_one(token, notes_id), then)

    def _line(self, name, user, text, said):
        return {"name": name or self.app.t["stage_guest"], "userId": user, "text": text, "said": int(said),
                "time": time.strftime("%H:%M", time.localtime(int(said) / 1000))}

    def _tick(self):
        self._tell_page(bool(self._live and self._answers.get(self._live["id"]) and not self._over))

    @Slot(bool)
    def set(self, on):
        """« Prendre des notes », « Arrêter les notes »."""
        token, talk = self._token(), self.library.talk()
        if not token or talk is None or self._busy:
            return
        self._busy = True
        self.changed.emit()

        def then(result):
            self._busy = False
            self.changed.emit()
            status, data = result if isinstance(result, tuple) else (0, None)
            if token != self._token():
                return
            if status != 200:
                quota = isinstance(data, dict) and data.get("error") == "quota"
                self.told.emit(self.app.t["cn_no_quota" if quota else "cn_failed"], True)
                return
            if on and data.get("by") == self._me() and not self._live:
                self.told.emit(self.app.t["cn_started"], False)
            self._set(data if on else None)
            self.calls.send("tell", {"data": {"type": "orneos-notes", "on": on}})
        if on:
            self.library._bg(lambda: talk.notes_start(token), then)
        else:                          # everyone's sentence under way is part of the minutes
            self.last_words(lambda: self.library._bg(lambda: talk.notes_stop(token), then), everyone=True)

    @Slot(bool)
    def answer(self, yes):
        """« Acceptez-vous que votre voix soit transcrite ? », and later in the menu."""
        if self._live:
            self._answers[self._live["id"]] = bool(yes)
            self._tick()
            self.changed.emit()

    def heard(self, data):
        """An event of the engine for the notes; True when it was one."""
        kind = data.get("type")
        if kind == "voice":
            self._send(data, 0)
        elif kind == "voiceDone":
            self._voice_done = True
        elif kind == "note":
            msg = data.get("data") or {}
            if msg.get("type") == "orneos-notes":
                if msg.get("ending"):
                    self._tell_page(False)
                else:
                    self.load()
            elif msg.get("type") == "orneos-caption" and msg.get("text"):
                people = (self.calls.state or {}).get("people") or []
                who = next((p for p in people if p.get("session") == data.get("session")), None)
                if who is not None:
                    self._add(self._line(who.get("name") or data.get("name") or "", who.get("userId") or "",
                                         str(msg["text"])[:4000], msg.get("said") or time.time() * 1000), True)
        else:
            return False
        return True

    def _add(self, line, other):
        self._lines = [*self._lines, line]
        self.linesChanged.emit()
        if other and self.app.pref("subtitles"):
            self._show_caption(line)
            self._hide.start(CAPTION_SECONDS * 1000)

    def _show_caption(self, line):
        if line != self._caption:
            self._caption = line
            self.captionChanged.emit()

    def _send(self, data, tries):
        """A piece of our voice → its words, kept by the cloud, told to the others."""
        call, talk = self.calls.call or getattr(self.calls, "_last", None), self.library.talk()
        if not self._live or talk is None or call is None or not data.get("data"):
            return
        token, born, notes_id = call.token, time.monotonic(), self._live["id"]
        if not tries:
            self._sending += 1

        def then(result):
            status, body = result if isinstance(result, tuple) else (0, None)
            error = body.get("error") if isinstance(body, dict) else ""
            here = self._live and self._live["id"] == notes_id
            if (status == 0 or status >= 500) and tries < 3 and here:
                later = dict(data, ago=int(data.get("ago") or 0) + int((time.monotonic() - born) * 1000) + 2000 * (tries + 1))
                QTimer.singleShot(2000 * (tries + 1), lambda: self._send(later, tries + 1) if self._live else self._sent())
                return
            self._sent()
            if status == 200 and isinstance(body, dict) and body.get("text") and here:
                self._add(self._line(self.app.profile.get("name", ""), self._me(), body["text"], body["said"]), False)
                self.calls.send("tell", {"data": {"type": "orneos-caption", "text": body["text"], "said": body["said"],
                                                  "name": self.app.profile.get("name", ""), "userId": self._me()}})
            elif error == "quota" and here and not self._over:
                self._over = True
                self._tick()
                self.changed.emit()
                self.told.emit(self.app.t["cn_quota"].replace("%1", self._live.get("byName") or ""), True)
            elif error == "off":
                self.load()
        try:
            sound = base64.b64decode(data["data"])
        except ValueError:
            self._sent()
            return
        self.library._bg(lambda: talk.notes_voice(token, sound, data.get("mime") or "audio/webm", int(data.get("ago") or 0),
                                                   int(data.get("length") or 0)), then)

    def _sent(self):
        self._sending = max(0, self._sending - 1)

    def last_words(self, then, everyone=False):
        """then() once the sentence under way is with the cloud (five seconds at most); at once without notes."""
        if not self._live or not self.calls.call:
            then()
            return
        if everyone:
            self.calls.send("tell", {"data": {"type": "orneos-notes", "ending": True}})
        self._voice_done = False
        self._tell_page({"last": True})
        now = time.monotonic()
        self._waits.append((now + 5, now + 2.5 if everyone else now, then))
        self._wait_timer.start()

    def _check_waits(self):
        now, left = time.monotonic(), []
        for until, after, then in self._waits:
            if now > until or (self._voice_done and not self._sending and now >= after):
                then()
            else:
                left.append((until, after, then))
        self._waits = left
        if not left:
            self._wait_timer.stop()

    def leaving(self, token):
        """The call is over for us: the page of its notes, when something was said."""
        notes_id = self._live["id"] if self._live and self._lines else 0
        self.reset()
        if notes_id:
            self.ended.emit(token, notes_id)

    # ---- the notes of a conversation ------------------------------------------------------------------------
    def _account_changed(self):
        self._again.stop()
        self._page = {"token": "", "loaded": False, "list": [], "one": None, "error": ""}
        self.listChanged.emit()

    @Slot(str)
    def openList(self, token):
        talk = self.library.talk()
        if talk is None:
            return
        self._again.stop()
        self._page = {"token": token, "loaded": self._page["token"] == token and self._page["loaded"],
                      "list": self._page["list"] if self._page["token"] == token else [], "one": None, "error": ""}
        self.listChanged.emit()

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if self._page["token"] != token:
                return
            ok = status == 200 and isinstance(data, dict)
            self._page = dict(self._page, loaded=True, error="" if ok else self.app.t["cn_unread"],
                              list=[self._seen(n) for n in data["notes"]] if ok else self._page["list"])
            self.listChanged.emit()
        self.library._bg(lambda: talk.notes_all(token), then)

    @Slot(str, int)
    def openOne(self, token, notes_id):
        self._again.stop()
        self._page = {"token": token, "loaded": False, "list": self._page["list"] if self._page["token"] == token else [],
                      "one": {"id": notes_id}, "error": ""}
        self.listChanged.emit()
        self._read_one(token, notes_id)

    @Slot()
    def closePage(self):
        self._again.stop()

    def _read_one(self, token, notes_id):
        talk = self.library.talk()
        if talk is None or not notes_id:
            return

        def then(result):
            if self._page["token"] != token or (self._page["one"] or {}).get("id") != notes_id:
                return
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200 and isinstance(data, dict):
                self._page = dict(self._page, loaded=True, error="", one=self._seen(data))
                if data.get("status") in ("live", "writing"):
                    self._again.start(10000 if data["status"] == "live" else 3000)
            elif status == 0 or status >= 500:
                self._page = dict(self._page, loaded=True, error="" if self._page["one"].get("status") else self.app.t["cn_unread"])
                self._again.start(6000)
            else:
                self._page = dict(self._page, loaded=True, error=self.app.t["cn_gone"])
            self.listChanged.emit()
        self.library._bg(lambda: talk.notes_one(token, notes_id), then)

    def _seen(self, n):
        """Notes as the page shows them."""
        t, started = self.app.t, int(n.get("started") or 0)
        minutes = n.get("minutes") if isinstance(n.get("minutes"), dict) else None
        if minutes:                    # « 26 décembre » rather than 2026-12-26 (`due` stays for Tâches)
            minutes = dict(minutes, actions=[dict(a, when=self._due(a.get("due"))) for a in minutes.get("actions") or []])
        status = n.get("status", "")
        lines = [self._line(x.get("name", ""), x["actor"][6:] if x.get("actor", "").startswith("users/") else "", x["text"], x["said"])
                 for x in n.get("lines") or []]
        return {"id": n["id"], "status": status, "byName": n.get("byName") or "", "mine": n.get("by") == self._me(), "started": started,
                "when": self.app.day(started) + " · " + time.strftime("%H:%M", time.localtime(started)),
                "length": max(1, round(((n.get("ended") or time.time()) - started) / 60)),
                "voices": len({x.get("actor") for x in n.get("lines") or []}), "words": sum(len(x["text"].split()) for x in lines),
                "minutes": minutes or {}, "hasMinutes": bool(minutes), "lines": lines,
                "state": minutes["summary"] if minutes else t["cn_state_" + (status if status in ("live", "writing") else "transcript")]}

    def _due(self, day):
        try:
            when = datetime.strptime(str(day or ""), "%Y-%m-%d")
        except ValueError:
            return ""
        return self.app.day(when.timestamp() + 43200)

    @Slot()
    def write(self):
        """The minutes again, when they could not be written."""
        token, one, talk = self._page["token"], self._page["one"], self.library.talk()
        if not one or talk is None:
            return

        def then(result):
            status, data = result if isinstance(result, tuple) else (0, None)
            if status == 200:
                self._read_one(token, one["id"])
            else:
                self.told.emit(self.app.t["cn_no_quota" if isinstance(data, dict) and data.get("error") == "quota" else "cn_retry"], True)
        self.library._bg(lambda: talk.notes_write(token, one["id"]), then)

    @Slot()
    def remove(self):
        token, one, talk = self._page["token"], self._page["one"], self.library.talk()
        if not one or talk is None:
            return

        def then(result):
            if isinstance(result, tuple) and result[0] in (200, 404):
                self.told.emit(self.app.t["cn_deleted"], False)
                self.openList(token)
            else:
                self.told.emit(self.app.t["cn_retry"], True)
        self.library._bg(lambda: talk.notes_delete(token, one["id"]), then)

    @Slot(result=str)
    def markdown(self):
        """The minutes as a note (« Envoyer dans Notes »)."""
        m, t = (self._page["one"] or {}).get("minutes") or {}, self.app.t
        if not m:
            return ""
        out = m["summary"]
        actions = [a["title"] + (f" ({a['who']})" if a.get("who") else "") + (f" · {a['when']}" if a.get("when") else "") for a in m.get("actions") or []]
        for title, items in ((t["cn_decisions"], m.get("decisions")), (t["cn_actions"], actions), (t["cn_questions"], m.get("questions"))):
            if items:
                out += f"\n\n**{title}**\n" + "\n".join("- " + x for x in items)
        return out

    @Slot(result=str)
    def transcript(self):
        return "\n".join(f"{x['name']} ({x['time']}): {x['text']}" for x in (self._page["one"] or {}).get("lines") or [])
