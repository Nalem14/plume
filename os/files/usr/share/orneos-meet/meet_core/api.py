"""The cloud's Talk (spreed) API, as Meet uses it: conversations, chat, calls, the signaling settings.

Every call is blocking (urllib, the app password of Orneos Connect): run them off the UI thread. They return
(status, data) like cloud.ocs, data being the `ocs.data` part; status 0 means no network. The Talk version is
read once from the capabilities (`features`), so newer calls are only made when the server has them.
Reference: https://nextcloud-talk.readthedocs.io/en/latest/ (API v4 for conversations and calls, v1 for chat).

Each Talk keeps its cookies: Talk finds the conversation session of a request (joining a call, leaving it) in
the PHP session, not in the request, so the session cookie must follow (the Android app does the same).
"""
import email.utils
import http.client
import http.cookiejar
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import cloud

BASE = "/ocs/v2.php/apps/spreed/api"

# conversation types (`type`)
ONE_TO_ONE, GROUP, PUBLIC, CHANGELOG, FORMER_ONE_TO_ONE, NOTE_TO_SELF = 1, 2, 3, 4, 5, 6
# call flags (`inCall`, `participantFlags`)
IN_CALL, WITH_AUDIO, WITH_VIDEO, WITH_PHONE = 1, 2, 4, 8
# notification levels
NOTIFY_DEFAULT, NOTIFY_ALWAYS, NOTIFY_MENTION, NOTIFY_NEVER = 0, 1, 2, 3
# participant types
OWNER, MODERATOR, USER, GUEST, USER_SELF_JOINED, GUEST_MODERATOR = 1, 2, 3, 4, 5, 6


def local_zone():
    """This computer's time zone, as an IANA name (Europe/Paris), UTC when unknown."""
    tz = os.environ.get("TZ", "").lstrip(":")
    if "/" in tz:
        return tz
    path = os.path.realpath("/etc/localtime")
    if "zoneinfo/" in path:
        return path.split("zoneinfo/", 1)[1]
    try:                                    # Windows, macOS: Qt knows the IANA name
        from PySide6.QtCore import QTimeZone  # noqa: PLC0415
        key = bytes(QTimeZone.systemTimeZoneId().data()).decode()
    except ImportError:
        key = ""
    return key if "/" in key else "UTC"


class Talk:
    """One account's door to Talk. Cheap to make; holds the capabilities once read."""

    def __init__(self, server, user, password):
        self.server, self.user, self.password = server.rstrip("/"), user, password
        self._features = None
        self._config = {}
        self._apps = set()               # the cloud's apps that say so in its capabilities (notes, deck…)
        self._not_before = 0.0
        self._read_at = 0.0              # when they were read from the cloud (0: known from the last time only)
        self.on_features = None          # called (in the thread that read them) with what to keep for the next start
        self.skew = 0.0                  # the cloud's clock less this computer's, in seconds
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def _call(self, url, method="GET", data=None, headers=None, timeout=20):
        hdrs = {"Authorization": cloud.auth_header(self.user, self.password), "User-Agent": "Orneos Meet",
                "OCS-APIRequest": "true", "Accept": "application/json"}
        hdrs.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with self._opener.open(req, timeout=timeout) as res:
                self._clock(res.headers.get("Date"))
                return res.status, res.read()
        except urllib.error.HTTPError as error:
            return error.code, cloud.error_body(error)
        except (OSError, http.client.HTTPException):    # no network, or cut in the middle of the answer
            return 0, b""

    def _clock(self, date):
        """The cloud's hour, from its answers: a computer whose clock is wrong still knows a call just started."""
        try:
            self.skew = email.utils.parsedate_to_datetime(date).timestamp() - time.time()
        except (TypeError, ValueError):
            pass

    def now(self):
        """The hour of the cloud (what its messages and calls are dated with)."""
        return time.time() + self.skew

    def download(self, url, target, timeout=60):
        return cloud.download(url, self.user, self.password, target, timeout, opener=self._opener)

    # ---- plumbing ----------------------------------------------------------------------------------------
    def _req(self, method, path, body=None, query=None, timeout=20, headers=None):
        url = self.server + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
        status, raw = self._call(url, method, data, hdrs, timeout=timeout)
        if status == 200 and raw.lstrip()[:1] == b"<":
            return 0, None                    # a page instead of the answer (the sign-in of a public Wi-Fi): no network
        parsed = cloud._parse(raw)
        ocs = parsed.get("ocs") if isinstance(parsed, dict) else None
        if isinstance(ocs, dict):
            return status, ocs.get("data")
        return status, parsed

    def get(self, path, **query):
        return self._req("GET", path, query=query)

    # ---- capabilities ------------------------------------------------------------------------------------
    FEATURES_AGE = 6 * 3600          # the app runs for days, the cloud is updated meanwhile: read again

    def features(self):
        """The `spreed` features of the server (a set), kept for some hours. Offline: those of the last time. The
        interface never waits for them: on its thread, only what is known already is given."""
        if threading.current_thread() is threading.main_thread() and self.on_features is not None:
            return self._features or set()
        stale = not self._read_at or time.monotonic() - self._read_at > self.FEATURES_AGE
        if stale and time.monotonic() > self._not_before:
            status, data = self._req("GET", "/ocs/v2.php/cloud/capabilities")
            capabilities = data.get("capabilities") if isinstance(data, dict) else None
            if status == 200 and isinstance(capabilities, dict):
                spreed = capabilities.get("spreed") if isinstance(capabilities.get("spreed"), dict) else {}
                self._features = set(spreed.get("features") or [])
                self._config = spreed.get("config") if isinstance(spreed.get("config"), dict) else {}
                self._apps = set(capabilities)
                self._read_at = time.monotonic() or 1.0
                if self.on_features is not None:
                    self.on_features(self.known())
            else:
                self._not_before = time.monotonic() + 5      # offline: not one more wait at each question
        return self._features or set()

    def known(self):
        """What the cloud can do, to keep on this computer (know() gives it back at the next start)."""
        return {"features": sorted(self._features or []), "config": self._config, "apps": sorted(self._apps)}

    def know(self, kept):
        if isinstance(kept, dict) and kept.get("features") and self._features is None:
            self._features, self._apps = set(kept["features"]), set(kept.get("apps") or [])
            self._config = kept.get("config") if isinstance(kept.get("config"), dict) else {}

    def has(self, feature):
        return feature in self.features()

    def has_app(self, name):
        """An app of the cloud that tells its capabilities (notes, deck…), read with the features."""
        self.features()
        return name in self._apps

    def config(self, section, key, default=None):
        self.features()
        part = self._config.get(section)
        return part.get(key, default) if isinstance(part, dict) else default

    # ---- presence ----------------------------------------------------------------------------------------
    def heartbeat(self, status):
        """Tell the cloud we are here (« online ») or the window is behind (« away »), like Talk web every
        5 min: without it the cloud shows us offline 15 min after our last one. A status chosen by hand stays."""
        return self._req("PUT", "/ocs/v2.php/apps/user_status/api/v1/heartbeat", {"status": status})

    def my_status(self):
        return self._req("GET", "/ocs/v2.php/apps/user_status/api/v1/user_status")

    def set_status(self, status):
        """online, away, dnd, busy or invisible: chosen by hand, the heartbeat no longer changes it."""
        return self._req("PUT", "/ocs/v2.php/apps/user_status/api/v1/user_status/status", {"statusType": status})

    def set_status_message(self, icon, message, clear_at=None):
        """A message with its emoji (clear_at: a Unix time, or None to keep it); both empty: none."""
        if not icon and not message:
            return self._req("DELETE", "/ocs/v2.php/apps/user_status/api/v1/user_status/message")
        return self._req("PUT", "/ocs/v2.php/apps/user_status/api/v1/user_status/message/custom",
                         {"statusIcon": icon or None, "message": message or None, "clearAt": clear_at})

    # ---- conversations -----------------------------------------------------------------------------------
    def rooms(self, modified_since=0):
        """All conversations of the account (with `includeStatus`: the presence of one-to-one partners)."""
        return self._req("GET", f"{BASE}/v4/room", query={"includeStatus": "true",
                                                          "modifiedSince": modified_since or None})

    def room(self, token):
        return self._req("GET", f"{BASE}/v4/room/{token}")

    def create_room(self, room_type, name="", invite="", source="users", obj_type=None, obj_id=None):
        """A one-to-one (invite = the user id), a group or a public conversation."""
        body = {"roomType": room_type, "roomName": name}
        if invite:
            body["invite"] = invite
            body["source"] = source
        if obj_type:
            body["objectType"], body["objectId"] = obj_type, obj_id
        return self._req("POST", f"{BASE}/v4/room", body)

    def rename(self, token, name):
        return self._req("PUT", f"{BASE}/v4/room/{token}", {"roomName": name})

    def set_description(self, token, text):
        return self._req("PUT", f"{BASE}/v4/room/{token}/description", {"description": text})

    def delete_room(self, token):
        return self._req("DELETE", f"{BASE}/v4/room/{token}")

    def leave_room(self, token):
        """Leave the conversation for good (not the same as leaving the chat view)."""
        return self._req("DELETE", f"{BASE}/v4/room/{token}/participants/self")

    def favorite(self, token, on):
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/favorite")

    def archive(self, token, on):
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/archive")

    def notify_level(self, token, level):
        return self._req("POST", f"{BASE}/v4/room/{token}/notify", {"level": level})

    def notify_calls(self, token, on):
        return self._req("POST", f"{BASE}/v4/room/{token}/notify-calls", {"level": 1 if on else 0})

    def make_public(self, token, on):
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/public")

    def set_password(self, token, password):
        return self._req("PUT", f"{BASE}/v4/room/{token}/password", {"password": password})

    def set_lobby(self, token, on, timer=0):
        body = {"state": 1 if on else 0}
        if timer:
            body["timer"] = int(timer)
        return self._req("PUT", f"{BASE}/v4/room/{token}/webinar/lobby", body)

    def set_read_only(self, token, on):
        return self._req("PUT", f"{BASE}/v4/room/{token}/read-only", {"state": 1 if on else 0})

    def set_permissions(self, token, mode, permissions):
        """mode: "default" | "call"; permissions: the bit field of the API."""
        return self._req("PUT", f"{BASE}/v4/room/{token}/permissions/{mode}", {"permissions": permissions})

    def set_message_expiration(self, token, seconds):
        return self._req("POST", f"{BASE}/v4/room/{token}/message-expiration", {"seconds": int(seconds)})

    def set_listable(self, token, scope):
        """Who finds it without an invitation: 0 nobody, 1 the accounts of the cloud, 2 them and the guests app."""
        return self._req("PUT", f"{BASE}/v4/room/{token}/listable", {"scope": int(scope)})

    def set_mention_permissions(self, token, moderators_only):
        return self._req("PUT", f"{BASE}/v4/room/{token}/mention-permissions",
                         {"mentionPermissions": 1 if moderators_only else 0})

    def set_attendee_permissions(self, token, attendee_id, method, permissions):
        """method: set | add | remove (one person: what the conversation's permissions give no longer counts)."""
        return self._req("PUT", f"{BASE}/v4/room/{token}/attendees/permissions",
                         {"attendeeId": attendee_id, "method": method, "permissions": int(permissions)})

    def set_important(self, token, on):
        """Notified even in « Ne pas déranger »."""
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/important")

    def set_sensitive(self, token, on):
        """No last message in the list, no text in the notifications."""
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/sensitive")

    def preserve(self, token, on):
        """Owners: never cleared by the retention of meetings (event, instant meeting)."""
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/preserve")

    def clear_history(self, token):
        """Every message of the conversation, for everyone (moderators)."""
        return self._req("DELETE", f"{BASE}/v1/chat/{token}")

    def avatar_emoji(self, token, emoji, color=None):
        return self._req("POST", f"{BASE}/v1/room/{token}/avatar/emoji", {"emoji": emoji, "color": color})

    def delete_avatar(self, token):
        return self._req("DELETE", f"{BASE}/v1/room/{token}/avatar")

    def _upload(self, path, local, fields=None, field="file"):
        """A multipart POST of one file (field `file` unless told): a picture, a CSV."""
        name = os.path.basename(local)
        with open(local, "rb") as f:
            content = f.read()
        mime = "text/csv" if name.lower().endswith(".csv") else \
            "image/png" if name.lower().endswith(".png") else "image/jpeg"
        return self._multipart(path, field, name, mime, content, fields, 60)

    def _multipart(self, path, field, name, mime, content, fields, timeout):
        boundary = "orneos" + os.urandom(12).hex()
        parts = []
        for key, value in (fields or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                     f'Content-Type: {mime}\r\n\r\n'.encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        status, raw = self._call(self.server + path, "POST", b"".join(parts),
                                 {"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=timeout)
        parsed = cloud._parse(raw)
        ocs = parsed.get("ocs") if isinstance(parsed, dict) else None
        return status, ocs.get("data") if isinstance(ocs, dict) else parsed

    def upload_avatar(self, token, local):
        return self._upload(f"{BASE}/v1/room/{token}/avatar", local)

    def import_emails(self, token, local, test_run=False):
        """A CSV of addresses (columns email, name): each one invited by e-mail. test_run: only counted."""
        return self._upload(f"{BASE}/v4/room/{token}/import-emails", local, {"testRun": "true" if test_run else "false"})

    def resend_invitations(self, token, attendee_id=None):
        """The e-mail invitations again: one person, or every one invited by e-mail."""
        return self._req("POST", f"{BASE}/v4/room/{token}/participants/resend-invitations",
                         {"attendeeId": attendee_id} if attendee_id else {})

    # ---- tags (the account's own, Talk 22+: `conversation-tags`) ------------------------------------------
    def tags(self):
        status, data = self._req("GET", f"{BASE}/v4/tags")
        return status, data if isinstance(data, list) else []

    def create_tag(self, name):
        return self._req("POST", f"{BASE}/v4/tags", {"name": name})

    def rename_tag(self, tag_id, name):
        return self._req("PUT", f"{BASE}/v4/tags/{tag_id}", {"name": name})

    def delete_tag(self, tag_id):
        return self._req("DELETE", f"{BASE}/v4/tags/{tag_id}")

    def set_room_tags(self, token, tag_ids):
        return self._req("POST", f"{BASE}/v4/room/{token}/tags", {"tagIds": [str(t) for t in tag_ids]})

    # ---- bots --------------------------------------------------------------------------------------------
    def bots(self, token):
        """The bots a moderator can turn on here (state 0 off, 1 on, 2 always on)."""
        status, data = self._req("GET", f"{BASE}/v1/bot/{token}")
        return status, data if isinstance(data, list) else []

    def set_bot(self, token, bot_id, on):
        return self._req("POST" if on else "DELETE", f"{BASE}/v1/bot/{token}/{int(bot_id)}")

    def mark_read(self, token, last_id=None):
        body = {"lastReadMessage": last_id} if last_id else {}
        return self._req("POST", f"{BASE}/v1/chat/{token}/read", body)

    def mark_unread(self, token):
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/read")

    # ---- participants ------------------------------------------------------------------------------------
    def participants(self, token):
        return self._req("GET", f"{BASE}/v4/room/{token}/participants", query={"includeStatus": "true"})

    def room_bots(self, token):
        """The Ornis bots of a conversation (app orneos, BotGateway): Talk lists them neither among the participants
        nor in « @ ». An older cloud answers 404: none."""
        return self._req("GET", f"/ocs/v2.php/apps/orneos/api/v1/ornis/gateways/room/{urllib.parse.quote(token)}")

    # ---- webhooks (app orneos, MeetWebhooks) ---------------------------------------------------------------------
    def _hooks(self, token, rest=""):
        return f"/ocs/v2.php/apps/orneos/api/v1/meet/{urllib.parse.quote(token)}/webhooks{rest}"

    def room_webhooks(self, token):
        """The webhooks of a conversation: {canManage, webhooks: [{id, name, actorId, avatar, url…}]}; the address
        and the counters for its moderators only. An older cloud answers 404: none."""
        return self._req("GET", self._hooks(token))

    def create_webhook(self, token, name):
        return self._req("POST", self._hooks(token), {"name": name})

    def rename_webhook(self, token, hook_id, name):
        return self._req("PUT", self._hooks(token, f"/{int(hook_id)}"), {"name": name})

    def regenerate_webhook(self, token, hook_id):
        return self._req("POST", self._hooks(token, f"/{int(hook_id)}/secret"))

    def delete_webhook(self, token, hook_id):
        return self._req("DELETE", self._hooks(token, f"/{int(hook_id)}"))

    def set_webhook_avatar(self, token, hook_id, local):
        return self._upload(self._hooks(token, f"/{int(hook_id)}/avatar"), local, field="image")

    def remove_webhook_avatar(self, token, hook_id):
        return self._req("DELETE", self._hooks(token, f"/{int(hook_id)}/avatar"))

    def message_cards(self, token, ids):
        """The cards (Discord embeds) webhooks posted with these messages: {cards: {id: {content, embeds}}}. An older
        cloud answers 404: none."""
        return self._req("GET", f"/ocs/v2.php/apps/orneos/api/v1/meet/{urllib.parse.quote(token)}/cards",
                         query={"ids": ",".join(str(int(i)) for i in ids)})

    def card_picture(self, message, slot):
        return self._call(f"{self.server}/index.php/apps/orneos/meet/cards/{int(message)}/{slot}", headers={"Accept": "image/*"})

    def webhook_avatar(self, hook_id, version):
        return self._call(f"{self.server}/index.php/apps/orneos/meet/webhooks/{int(hook_id)}/avatar?v={int(version)}",
                          headers={"Accept": "image/*"})

    def add_participant(self, token, new, source="users"):
        """source: users | groups | circles (teams) | emails | federated_users"""
        return self._req("POST", f"{BASE}/v4/room/{token}/participants", {"newParticipant": new, "source": source})

    def remove_participant(self, token, attendee_id):
        return self._req("DELETE", f"{BASE}/v4/room/{token}/attendees", {"attendeeId": attendee_id})

    def set_moderator(self, token, attendee_id, on, owner=False):
        """on: moderator (owner=True: owner, Talk 22+ `promote-demote-owner`); off: back to a participant."""
        body = {"attendeeId": attendee_id}
        if on and owner:
            body["participantType"] = OWNER
        return self._req("POST" if on else "DELETE", f"{BASE}/v4/room/{token}/moderators", body)

    def ban(self, token, actor_type, actor_id, note=""):
        """Moderators: out of the conversation, and cannot come back (Talk 20+: `ban-v1`)."""
        return self._req("POST", f"{BASE}/v1/ban/{token}",
                         {"actorType": actor_type, "actorId": actor_id, "internalNote": note})

    def bans(self, token):
        status, data = self._req("GET", f"{BASE}/v1/ban/{token}")
        return status, data if isinstance(data, list) else []

    def unban(self, token, ban_id):
        return self._req("DELETE", f"{BASE}/v1/ban/{token}/{int(ban_id)}")

    def join(self, token, password="", force=True):
        """Enter the conversation (a Nextcloud session, needed for the signaling and the call): data.sessionId."""
        body = {"force": force}
        if password:
            body["password"] = password
        return self._req("POST", f"{BASE}/v4/room/{token}/participants/active", body)

    def leave(self, token):
        return self._req("DELETE", f"{BASE}/v4/room/{token}/participants/active")

    def autocomplete(self, search, item_type="", item_id="", limit=12):
        """People to invite: accounts of the cloud, groups, teams, emails (core autocomplete, like Talk)."""
        shares = ["0", "1", "4", "7"]   # user, group, email, team
        return self._req("GET", "/ocs/v2.php/core/autocomplete/get",
                         query={"search": search, "itemType": item_type or "call", "itemId": item_id or "new",
                                "shareTypes[]": shares, "limit": limit})

    # ---- chat --------------------------------------------------------------------------------------------
    def messages(self, token, last_known=0, future=False, limit=100, timeout=30, include_last=False, thread=0,
                 mark_notifications=True):
        """History (future=False: older than last_known) or the long poll for new messages (future=True).

        The long poll answers 304 after `timeout` seconds without anything new (timeout=0: at once, the
        catch-up). mark_notifications=False: a conversation read ahead of time (not looked at), whose
        mention notifications must stay."""
        query = {"lookIntoFuture": 1 if future else 0, "limit": limit, "setReadMarker": 0,
                 "includeLastKnown": 1 if include_last else 0}
        if future and not mark_notifications:
            query["markNotificationsAsRead"] = 0
        if last_known:
            query["lastKnownMessageId"] = last_known
        if future:
            query["timeout"] = timeout
        if thread:
            query["threadId"] = int(thread)
        status, data = self._req("GET", f"{BASE}/v1/chat/{token}", query=query,
                                 timeout=(timeout + 15) if future and timeout else 25)
        return status, data if isinstance(data, list) else []

    def context(self, token, message_id, limit=50):
        """The messages around one (a search result, a link to a message)."""
        return self._req("GET", f"{BASE}/v1/chat/{token}/{message_id}/context", query={"limit": limit})

    def send(self, token, text, reply_to=0, silent=False, reference_id="", thread_title="", thread=0, reply_token=""):
        """reply_token: the conversation the message answered comes from (a private reply, `private-reply`)."""
        body = {"message": text, "actorDisplayName": "", "silent": silent}
        if reply_to:
            body["replyTo"] = reply_to
            if reply_token and reply_token != token:
                body["replyToToken"] = reply_token
        elif thread:
            body["threadId"] = int(thread)
        if reference_id:
            body["referenceId"] = reference_id
        if thread_title:
            body["threadTitle"] = thread_title
        return self._req("POST", f"{BASE}/v1/chat/{token}", body)

    def edit(self, token, message_id, text):
        return self._req("PUT", f"{BASE}/v1/chat/{token}/{message_id}", {"message": text})

    def delete_message(self, token, message_id):
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/{message_id}")

    def react(self, token, message_id, emoji, on=True):
        return self._req("POST" if on else "DELETE", f"{BASE}/v1/reaction/{token}/{message_id}",
                         {"reaction": emoji})

    def reactions(self, token, message_id):
        return self._req("GET", f"{BASE}/v1/reaction/{token}/{message_id}")

    def schedule(self, token, text, send_at, reply_to=0, silent=False):
        """A message sent later by the server (`scheduled-messages`)."""
        body = {"message": text, "sendAt": int(send_at), "silent": bool(silent)}
        if reply_to:
            body["replyTo"] = reply_to
        return self._req("POST", f"{BASE}/v1/chat/{token}/schedule", body)

    def scheduled(self, token):
        status, data = self._req("GET", f"{BASE}/v1/chat/{token}/schedule")
        return status, data if isinstance(data, list) else []

    def edit_scheduled(self, token, message_id, text, send_at, silent=False):
        return self._req("POST", f"{BASE}/v1/chat/{token}/schedule/{message_id}",
                         {"message": text, "sendAt": int(send_at), "silent": bool(silent)})

    def delete_scheduled(self, token, message_id):
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/schedule/{message_id}")

    def upcoming_reminders(self):
        status, data = self._req("GET", f"{BASE}/v1/chat/upcoming-reminders")
        return status, data if isinstance(data, list) else []

    # ---- pinned messages, threads (Talk 25) ----------------------------------------------------------------
    def pin(self, token, message_id, on=True, until=0):
        if on:
            return self._req("POST", f"{BASE}/v1/chat/{token}/{message_id}/pin", {"pinUntil": int(until)} if until else {})
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/{message_id}/pin")

    def hide_pin(self, token, message_id):
        """Hide the pinned message for oneself only."""
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/{message_id}/pin/self")

    def threads(self, token, limit=50):
        status, data = self._req("GET", f"{BASE}/v1/chat/{token}/threads/recent", query={"limit": limit})
        return status, data if isinstance(data, list) else []

    def subscribed_threads(self, limit=100):
        """The threads followed in every conversation (Talk 25, « Fils de discussion » of Talk web)."""
        status, data = self._req("GET", f"{BASE}/v1/chat/subscribed-threads", query={"limit": limit})
        return status, data if isinstance(data, list) else []

    def remind(self, token, message_id, timestamp, on=True):
        if on:
            return self._req("POST", f"{BASE}/v1/chat/{token}/{message_id}/reminder", {"timestamp": int(timestamp)})
        return self._req("DELETE", f"{BASE}/v1/chat/{token}/{message_id}/reminder")

    def share_file(self, token, path, reply_to=0, caption="", meta=None, reply_token="", permissions=0):
        """Share a file of the cloud into the conversation (a share of type 10, like Talk). reply_token: a private
        reply to a message of another conversation (Talk 25.0.10). permissions: 1 read, 2 write, 16 share again; 0, as the
        cloud gives."""
        meta = dict({"messageType": "comment"}, **(meta or {}))
        if caption:
            meta["caption"] = caption
        if reply_to:
            meta["replyTo"] = reply_to
            if reply_token and reply_token != token:
                meta["replyToToken"] = reply_token
        body = {"shareType": 10, "shareWith": token, "path": path, "talkMetaData": json.dumps(meta)}
        if permissions:
            body["permissions"] = permissions
        return self._req("POST", "/ocs/v2.php/apps/files_sharing/api/v1/shares", body)

    def shared_items(self, token, item_type="", limit=50, before=0):
        """before: the items older than this message (the next page)."""
        if item_type:
            query = {"objectType": item_type, "limit": limit}
            if before:
                query["lastKnownMessageId"] = before
            return self._req("GET", f"{BASE}/v1/chat/{token}/share", query=query)
        return self._req("GET", f"{BASE}/v1/chat/{token}/share/overview", query={"limit": min(limit, 20)})

    def search(self, token, term, limit=25):
        """Messages of one conversation (the unified search's `talk-message-current` provider)."""
        status, data = self._req("GET", "/ocs/v2.php/search/providers/talk-message-current/search",
                                 query={"term": term, "limit": limit, "from": f"/call/{token}"})
        return status, (data or {}).get("entries") or []

    def typing(self, token, on):
        """Typing is relayed by the signaling (HPB) only: kept here for the internal signaling (no-op)."""
        return 0, None

    # ---- polls -------------------------------------------------------------------------------------------
    def create_poll(self, token, question, options, multiple=False, anonymous=False):
        return self._req("POST", f"{BASE}/v1/poll/{token}", {
            "question": question, "options": list(options), "resultMode": 1 if anonymous else 0,
            "maxVotes": 0 if multiple else 1})

    def poll(self, token, poll_id):
        return self._req("GET", f"{BASE}/v1/poll/{token}/{poll_id}")

    def vote(self, token, poll_id, option_ids):
        return self._req("POST", f"{BASE}/v1/poll/{token}/{poll_id}", {"optionIds": list(option_ids)})

    def close_poll(self, token, poll_id):
        return self._req("DELETE", f"{BASE}/v1/poll/{token}/{poll_id}")

    # ---- calls -------------------------------------------------------------------------------------------
    def signaling_settings(self, token):
        """Where and how to reach the signaling server (HPB), the STUN/TURN servers and the hello ticket."""
        return self._req("GET", f"{BASE}/v3/signaling/settings", query={"token": token})

    def join_call(self, token, flags=IN_CALL | WITH_AUDIO | WITH_VIDEO, silent=False, recording_consent=False):
        """recording_consent: the person agreed to the recording (Talk refuses the call without it when the cloud or
        the conversation asks for it, `recording-consent`)."""
        body = {"flags": flags, "silent": silent}
        if recording_consent:
            body["recordingConsent"] = True
        return self._req("POST", f"{BASE}/v4/call/{token}", body)

    # ---- recording (Talk's recording server films the call, then keeps the file in the Drive of who started it) ----
    def start_recording(self, token, status):
        """status 1: video, 2: audio only. The room goes to « starting » (3/4), then to 1/2 once the server films."""
        return self._req("POST", f"{BASE}/v1/recording/{token}", {"status": int(status)})

    def stop_recording(self, token):
        return self._req("DELETE", f"{BASE}/v1/recording/{token}")

    def dismiss_recording(self, token, timestamp):
        return self._req("DELETE", f"{BASE}/v1/recording/{token}/notification", query={"timestamp": int(timestamp)})

    def recording_notices(self, token):
        """The cloud's notifications of this conversation's recordings (Talk's « Share to chat » and « Dismiss »; also
        transcripts and summaries), as the web reads them: [{id, subject, title, message, file, datetime, actions}]."""
        status, data = self._req("GET", "/ocs/v2.php/apps/notifications/api/v2/notifications")
        if status != 200 or not isinstance(data, list):
            return status, []
        out = []
        for n in data:
            if not isinstance(n, dict) or n.get("app") != "spreed" or n.get("object_type") != "recording" or n.get("object_id") != token:
                continue
            params = n.get("messageRichParameters") or {}
            f = params.get("file") if isinstance(params, dict) else None
            out.append({"id": int(n.get("notification_id") or 0), "subject": n.get("subject") or "",
                        "title": n.get("subject") or "", "message": n.get("message") or "",
                        "file": {"id": str((f or {}).get("id") or ""), "name": (f or {}).get("name") or "",
                                 "path": (f or {}).get("path") or ""} if isinstance(f, dict) else None,
                        "datetime": n.get("datetime") or "",
                        "actions": [{"label": a.get("label") or "", "link": a.get("link") or "", "type": a.get("type") or "GET",
                                     "primary": bool(a.get("primary"))} for a in n.get("actions") or [] if isinstance(a, dict)]})
        return 200, out

    def meet_pref(self, key):
        """A preference of Meet web (our cloud app), when the account has it: (status, value). 404 without Meet."""
        status, data = self._req("GET", f"/index.php/apps/meet/api/preferences/{urllib.parse.quote(key)}")
        return status, (data or {}).get("value") if isinstance(data, dict) else None

    def set_meet_pref(self, key, value):
        return self._req("PUT", f"/index.php/apps/meet/api/preferences/{urllib.parse.quote(key)}", {"value": value})

    # ---- work in the conversation (together.py) ----------------------------------------------------------------------
    def message_at(self, token, timestamp):
        """The first message shown from a moment on: {id}, 0 when there is none (our cloud app)."""
        return self._req("GET", f"/index.php/apps/meet/api/message-at/{token}", query={"timestamp": int(timestamp)})

    def templates(self):
        """The documents the cloud can make: [{app, label, extension}]."""
        return self._req("GET", "/ocs/v2.php/apps/files/api/v1/templates")

    def template_create(self, path):
        return self._req("POST", "/ocs/v2.php/apps/files/api/v1/templates/create", {"filePath": path}, timeout=60)

    def share_permissions(self, share_id, permissions):
        return self._req("PUT", f"/ocs/v2.php/apps/files_sharing/api/v1/shares/{share_id}", {"permissions": permissions})

    def share_object(self, token, kind, object_id, meta):
        """A rich object in the conversation (a position)."""
        return self._req("POST", f"{BASE}/v1/chat/{token}/share", {"objectType": kind, "objectId": object_id, "metaData": meta})

    AWAY = "/ocs/v2.php/apps/dav/api/v1/outOfOffice/"

    def absence(self, uid):
        """Someone away now: {startDate, endDate, shortMessage, message, replacementUserId…}; 404 when they are not."""
        return self._req("GET", self.AWAY + urllib.parse.quote(uid, safe="") + "/now")

    def my_absence(self):
        return self._req("GET", self.AWAY + urllib.parse.quote(self.user, safe=""))

    def set_absence(self, first, last, short, message, other):
        return self._req("POST", self.AWAY + urllib.parse.quote(self.user, safe=""), {
            "firstDay": first, "lastDay": last, "status": short, "message": message, "replacementUserId": other or None})

    def clear_absence(self):
        return self._req("DELETE", self.AWAY + urllib.parse.quote(self.user, safe=""))

    def set_setting(self, key, value):
        """A setting of the account in Talk (read receipts, typing, attachments folder…)."""
        return self._req("POST", f"{BASE}/v1/settings/user", {"key": key, "value": value})

    def told(self, section, key, value):
        """A setting just changed: known here without reading the capabilities again."""
        part = self._config.setdefault(section, {})
        if isinstance(part, dict):
            part[key] = value
        if self.on_features is not None and self._features is not None:
            self.on_features(self.known())

    def fresh(self):
        """What the cloud can do and the settings, read again now."""
        self._read_at = None
        return self.features()

    def call_people(self, token, target):
        """The people of the call under way, as a CSV on this computer (moderators): the status."""
        return self.download(f"{self.server}{BASE}/v4/call/{token}/download?format=csv", target)

    # ---- « Envoyer vers… » (as Meet web's meet-sendto.js): Tâches and Agenda (CalDAV), Notes, Kanban (Deck) --------
    def calendars(self):
        """The calendars the account can write to: [{href, uri, name, events, tasks}], « personal » first; None offline."""
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
                '<d:displayname/><d:resourcetype/><c:supported-calendar-component-set/><d:current-user-privilege-set/>'
                '</d:prop></d:propfind>')
        url = f"{self.server}/remote.php/dav/calendars/{urllib.parse.quote(self.user)}/"
        status, raw = self._call(url, "PROPFIND", body.encode(), {"Depth": "1", "Content-Type": "application/xml", "Accept": "application/xml"})
        if status != 207:
            return None
        import xml.etree.ElementTree as ET  # noqa: PLC0415
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            return None
        ns = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}
        out = []
        for resp in root.findall("d:response", ns):
            prop = resp.find("d:propstat/d:prop", ns)
            if prop is None or prop.find("d:resourcetype/c:calendar", ns) is None:
                continue
            privileges = prop.find("d:current-user-privilege-set", ns)
            if privileges is None or (privileges.find(".//d:write", ns) is None and privileges.find(".//d:all", ns) is None):
                continue
            comps = [c.get("name") for c in prop.findall("c:supported-calendar-component-set/c:comp", ns)]
            href = (resp.findtext("d:href", "", ns) or "").rstrip("/") + "/"
            uri = href.rstrip("/").rsplit("/", 1)[-1]
            out.append({"href": href, "uri": uri, "name": prop.findtext("d:displayname", "", ns) or uri,
                        "events": not comps or "VEVENT" in comps, "tasks": not comps or "VTODO" in comps})
        out.sort(key=lambda c: (c["uri"] != "personal", c["name"].lower()))
        return out

    def make_calendar(self, kind, name):
        """The list or calendar made when the account has none: « taches » (tasks only, the slug Tâches and Ornis
        use) or « personal » (events and tasks, as the cloud makes it). Its href, or "" when it failed."""
        from xml.sax.saxutils import escape  # noqa: PLC0415
        slug = "taches" if kind == "task" else "personal"
        comps = '<c:comp name="VTODO"/>' if kind == "task" else '<c:comp name="VEVENT"/><c:comp name="VTODO"/>'
        path = f"/remote.php/dav/calendars/{urllib.parse.quote(self.user)}/{slug}/"
        body = ('<?xml version="1.0" encoding="utf-8"?><c:mkcalendar xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" '
                f'xmlns:a="http://apple.com/ns/ical/"><d:set><d:prop><d:displayname>{escape(name)}</d:displayname>'
                f'<a:calendar-color>{"#8A5A00" if kind == "task" else "#002FA7"}</a:calendar-color>'
                f'<c:supported-calendar-component-set>{comps}</c:supported-calendar-component-set></d:prop></d:set></c:mkcalendar>')
        status, _ = self._call(self.server + path, "MKCALENDAR", body.encode(), {"Content-Type": "application/xml; charset=utf-8"})
        return path if status in (201, 405) else ""      # 405: it exists already

    def put_ics(self, href, uid, text):
        """A new event or task (iCalendar text) in a calendar (its href): the status."""
        status, _ = self._call(self.server + href.rstrip("/") + "/" + urllib.parse.quote(uid) + ".ics", "PUT", text.encode(),
                               {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})
        return status

    def notes_categories(self):
        """The folders of Notes in use (sorted); None when Notes does not answer."""
        status, data = self._req("GET", "/index.php/apps/notes/api/v1/notes",
                                 query={"exclude": "content,etag,favorite,modified,readonly,title"})
        if status != 200 or not isinstance(data, list):
            return None
        return sorted({n.get("category") for n in data if isinstance(n, dict) and n.get("category")}, key=str.lower)

    def notes_list(self):
        """The notes of the account, without their text: [{id, title, category, modified, internalPath}]."""
        return self._req("GET", "/index.php/apps/notes/api/v1/notes", query={"exclude": "content,etag,favorite"}, timeout=40)

    def create_note(self, title, content, category):
        body = {"title": title, "content": content, "category": category}
        status, data = self._req("POST", "/index.php/apps/notes/api/v1/notes", body)
        if status == 423:              # Notes makes its folder on a first note and holds it locked a moment
            import time  # noqa: PLC0415
            time.sleep(1.2)
            status, data = self._req("POST", "/index.php/apps/notes/api/v1/notes", body)
        return status, data

    def deck_boards(self):
        """The boards the account can write to (not archived): [{id, title}]; None when Deck does not answer."""
        status, data = self._req("GET", "/index.php/apps/deck/api/v1.0/boards")
        if status != 200 or not isinstance(data, list):
            return None
        out = [{"id": b.get("id"), "title": b.get("title") or ""} for b in data if isinstance(b, dict)
               and not b.get("archived") and not b.get("deletedAt") and (b.get("permissions") or {}).get("PERMISSION_EDIT")]
        return sorted(out, key=lambda b: b["title"].lower())

    def deck_stacks(self, board):
        status, data = self._req("GET", f"/index.php/apps/deck/api/v1.0/boards/{int(board)}/stacks")
        if status != 200 or not isinstance(data, list):
            return None
        return [{"id": s.get("id"), "title": s.get("title") or ""} for s in
                sorted((x for x in data if isinstance(x, dict)), key=lambda x: (x.get("order") or 0, x.get("id") or 0))]

    def deck_card(self, board, stack, title, description, duedate=""):
        body = {"title": title, "type": "plain", "order": 999, "description": description}
        if duedate:
            body["duedate"] = duedate
        return self._req("POST", f"/index.php/apps/deck/api/v1.0/boards/{int(board)}/stacks/{int(stack)}/cards", body)

    def call_report(self, token, report):
        """The technical report of a call (engine › report: states, kind of path, audio bytes; Meet web's
        CallReportController), kept on the server to understand a call where the sound did not flow."""
        return self._req("POST", f"/index.php/apps/meet/api/call-report/{urllib.parse.quote(token)}", {"report": report})

    # ---- the list in sections (Meet web's Service\Sections: the same for the web and Plume) ----------------------
    # ---- the notes of a call (the cloud's app meet, NotesController) -----------------------------------------
    def _notes(self, token, rest=""):
        return f"/index.php/apps/meet/api/notes/{urllib.parse.quote(token)}{rest}"

    def notes_all(self, token):
        return self._req("GET", self._notes(token))

    def notes_live(self, token):
        return self._req("GET", self._notes(token, "/live"))

    def notes_one(self, token, notes_id):
        return self._req("GET", self._notes(token, f"/{int(notes_id)}"))

    def notes_start(self, token):
        return self._req("POST", self._notes(token), {})

    def notes_stop(self, token):
        return self._req("POST", self._notes(token, "/stop"), {})

    def notes_write(self, token, notes_id):
        return self._req("POST", self._notes(token, f"/{int(notes_id)}/write"), {})

    def notes_delete(self, token, notes_id):
        return self._req("DELETE", self._notes(token, f"/{int(notes_id)}"))

    def notes_voice(self, token, sound, mime, ago, length=0):
        """A piece of our voice (bytes), begun `ago` ms ago, `length` ms of speech: {text, said}."""
        return self._multipart(self._notes(token, "/voice"), "audio", "voice", mime, sound, {"ago": int(ago), "length": int(length)}, 90)

    def sidebar(self):
        """{sections: [{id, name, collapsed}], rooms: {token: sectionId}, bots: [token], prefs: {...}}; 404 without Meet web."""
        return self._req("GET", "/index.php/apps/meet/api/sidebar")

    def create_section(self, name):
        return self._req("POST", "/index.php/apps/meet/api/sections", {"name": name})

    def update_section(self, section_id, **fields):
        return self._req("PUT", f"/index.php/apps/meet/api/sections/{int(section_id)}", fields)

    def delete_section(self, section_id):
        return self._req("DELETE", f"/index.php/apps/meet/api/sections/{int(section_id)}")

    def order_sections(self, ids):
        return self._req("PUT", "/index.php/apps/meet/api/sections/order", {"ids": [int(i) for i in ids]})

    def order_rooms(self, section_id, tokens):
        return self._req("PUT", f"/index.php/apps/meet/api/sections/{int(section_id)}/rooms", {"tokens": list(tokens)})

    def place_room(self, token, section_id):
        return self._req("PUT", f"/index.php/apps/meet/api/sections/room/{token}", {"section": int(section_id or 0)})

    def notification_action(self, link, method):
        """An action of a notification, as the cloud gives it (absolute link, method)."""
        path = link.split(self.server, 1)[1] if link.startswith(self.server) else link
        return self._req(method.upper() or "GET", path)

    def update_call(self, token, flags):
        return self._req("PUT", f"{BASE}/v4/call/{token}", {"flags": flags})

    def leave_call(self, token, for_all=False):
        return self._req("DELETE", f"{BASE}/v4/call/{token}", {"all": for_all} if for_all else None)

    def ring_attendee(self, token, attendee_id):
        """Ring one participant again (`send-call-notification`)."""
        return self._req("POST", f"{BASE}/v4/call/{token}/ring/{attendee_id}")

    def call_peers(self, token):
        return self._req("GET", f"{BASE}/v4/call/{token}")

    # ---- breakout rooms ----------------------------------------------------------------------------------
    # mode: 1 automatic (Talk shares the people out), 2 manual (attendeeMap), 3 free (each one chooses)
    def breakout_rooms(self, token):
        status, data = self._req("GET", f"{BASE}/v4/room/{token}/breakout-rooms")
        return status, data if isinstance(data, list) else []

    def breakout_participants(self, token):
        return self._req("GET", f"{BASE}/v4/room/{token}/breakout-rooms/participants")

    def configure_breakout(self, token, mode, amount, attendee_map=None):
        body = {"mode": int(mode), "amount": int(amount)}
        if attendee_map:
            body["attendeeMap"] = json.dumps({str(k): int(v) for k, v in attendee_map.items()})
        return self._req("POST", f"{BASE}/v1/breakout-rooms/{token}", body)

    def remove_breakout(self, token):
        return self._req("DELETE", f"{BASE}/v1/breakout-rooms/{token}")

    def start_breakout(self, token, on=True):
        return self._req("POST" if on else "DELETE", f"{BASE}/v1/breakout-rooms/{token}/rooms")

    def broadcast(self, token, text):
        return self._req("POST", f"{BASE}/v1/breakout-rooms/{token}/broadcast", {"message": text})

    def ask_assistance(self, token, on=True):
        return self._req("POST" if on else "DELETE", f"{BASE}/v1/breakout-rooms/{token}/request-assistance")

    def switch_breakout(self, token, target):
        return self._req("POST", f"{BASE}/v1/breakout-rooms/{token}/switch", {"target": target})

    # ---- the calendar (Talk 21+) -------------------------------------------------------------------------
    def upcoming_events(self):
        """The meetings of the next days that have a conversation (dashboard events)."""
        status, data = self._req("GET", f"{BASE}/v4/dashboard/events")
        return status, data if isinstance(data, list) else []

    def schedule_meeting(self, token, calendar, start, end=0, title="", description="", attendees=None):
        """An event in the calendar `calendar` (its last URI part) for this conversation; everyone invited."""
        body = {"calendarUri": calendar, "start": int(start)}
        if end:
            body["end"] = int(end)
        if title:
            body["title"] = title
        if description:
            body["description"] = description
        if attendees is not None:
            body["attendeeIds"] = list(attendees)
        status, data = self._req("POST", f"{BASE}/v4/room/{token}/meeting", body)
        # Talk 25 fails (500) for an account with no time zone yet (never signed in to the cloud in a browser:
        # Talk does new DateTimeZone(null)). Nextcloud then reads the calendar's: give it this computer's, once.
        if status == 500 and self._calendar_timezone(calendar):
            status, data = self._req("POST", f"{BASE}/v4/room/{token}/meeting", body)
        return status, data

    def _calendar_timezone(self, calendar):
        """Set the calendar's time zone when it has none. True when it was set."""
        url = f"{self.server}/remote.php/dav/calendars/{urllib.parse.quote(self.user)}/{urllib.parse.quote(calendar)}/"
        ask = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
               '<d:prop><c:calendar-timezone/></d:prop></d:propfind>')
        status, raw = self._call(url, "PROPFIND", ask.encode(), {"Depth": "0", "Content-Type": "application/xml"})
        if status != 207 or b"BEGIN:VTIMEZONE" in raw:
            return False
        zone = local_zone()
        vtimezone = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Orneos//Meet//EN\r\nBEGIN:VTIMEZONE\r\n"
                     f"TZID:{zone}\r\nEND:VTIMEZONE\r\nEND:VCALENDAR\r\n")
        body = ('<?xml version="1.0"?><d:propertyupdate xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                f'<d:set><d:prop><c:calendar-timezone><![CDATA[{vtimezone}]]></c:calendar-timezone></d:prop></d:set>'
                '</d:propertyupdate>')
        status, _ = self._call(url, "PROPPATCH", body.encode(), {"Content-Type": "application/xml"})
        return status == 207

    # ---- avatars -----------------------------------------------------------------------------------------
    def avatar(self, token, dark=False):
        """The picture of a conversation (bytes), as the cloud draws it."""
        url = f"{self.server}{BASE}/v1/room/{token}/avatar" + ("/dark" if dark else "")
        return self._call(url, headers={"Accept": "image/*"})

    def user_avatar(self, user_id, size=128, dark=False):
        url = f"{self.server}/index.php/avatar/{urllib.parse.quote(user_id)}/{size}" + ("/dark" if dark else "")
        return self._call(url, headers={"Accept": "image/*"})
