"""What Agenda asks the cloud beyond the events themselves (those are synced, sync.py): the calendars' own settings, who
they are shared with and their public page, who looks after my agenda, my hours of work, the days away, the trash, the
polls and booking pages of the cloud's calendar, the links of times sent, the settings shared with Orneos Agenda in the
browser. The same requests as nextcloud/apps/orneos_agenda/js/agenda-api.js, checked there after each update of the
cloud's calendar (tools/agenda-check.php): what changes there changes here.

Each call blocks: from a worker thread only. A refusal is a Refused, whose `why` is the key of a sentence (calwords).
"""
import re
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime, time as clock, timedelta
from zoneinfo import ZoneInfo

import cloud

DAV = "/remote.php/dav"
OWN = "/index.php/apps/orneos_agenda/api"
CAL = "/index.php/apps/calendar"
BOOK = CAL + "/v1/appointment_configs"
POLL = "/ocs/v2.php/calendar/proposal"
AWAY = "/ocs/v2.php/apps/dav/api/v1/outOfOffice/"
WEEK = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
NS = ('xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:o="http://owncloud.org/ns" xmlns:n="http://nextcloud.com/ns" '
      'xmlns:s="http://calendarserver.org/ns/" xmlns:x="http://apple.com/ns/ical/"')
LIST = ("<d:displayname/><d:resourcetype/><d:current-user-privilege-set/><c:schedule-calendar-transp/><x:calendar-color/><o:owner-principal/>"
        "<n:owner-displayname/><o:invite/><s:publish-url/><s:source/><n:deleted-at/><n:default-alarm-part-day/><n:default-alarm-full-day/>"
        "<n:disable-alarm-notifications/>")


class Refused(Exception):
    def __init__(self, why, status=0):
        super().__init__(why)
        self.why, self.status = why, status


def why(status):
    return {0: "errOffline", 507: "errFull", 429: "errTooMany", 403: "errForbidden", 404: "errGone"}.get(status, "errFailed")


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def enc(text):
    return urllib.parse.quote(str(text), safe="")


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _kids(el, name):
    return [x for x in el.iter() if _tag(x) == name and x is not el] if el is not None else []


def _hrefs(el):
    return [(h.text or "").strip() for h in _kids(el, "href")]


class Response:
    """One <response>: only the properties the server has"""

    def __init__(self, el):
        self.href = (next((h.text for h in el if _tag(h) == "href"), "") or "").strip()
        self.props = {}
        for part in (p for p in el if _tag(p) == "propstat"):
            status = next((s.text or "" for s in part if _tag(s) == "status"), "")
            if re.search(r"\s2\d\d(\s|$)", status):
                for prop in (p for p in part if _tag(p) == "prop"):
                    for x in prop:
                        self.props.setdefault(_tag(x), x)

    def el(self, name):
        return self.props.get(name)

    def get(self, name):
        el = self.props.get(name)
        return "".join(el.itertext()).strip() if el is not None else ""


def principal(href):
    m = re.search(r"principals/(users|groups|circles)/([^/]+)/?$", href or "")
    return (m[1][:-1], urllib.parse.unquote_plus(m[2])) if m else ("", "")


class CalCloud:
    """account: (server, user, password); uid: the account's own name in the cloud (its calendars' address)"""

    def __init__(self, account, uid=""):
        self.account, self.uid = account, uid or account[1]
        self.server = account[0].rstrip("/")

    # ---- the wire ------------------------------------------------------------------------------------------
    def rest(self, path, method="GET", body=None):
        status, answer = cloud.rest(*self.account, path, method=method, body=body)
        if not 200 <= status < 300:
            raise Refused(why(status), status)
        if isinstance(answer, dict) and "ocs" in answer:
            return answer["ocs"].get("data")
        if isinstance(answer, dict) and "status" in answer and "data" in answer:
            return answer["data"]
        return answer

    def dav(self, method, url, body=None, depth=None, kind=None):
        extra = {} if kind is None else {"content_type": kind}
        status, raw = cloud.dav(*self.account, url, method, body, None if depth is None else str(depth), **extra)
        if not 200 <= status < 300:
            raise Refused(why(status), status)
        if status != 207 or not raw:
            return []
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as error:
            raise Refused("errFailed", status) from error
        if method == "PROPPATCH" and re.search(rb"HTTP/1\.1 [45]\d\d", raw):
            raise Refused("errForbidden", 403)
        return [Response(x) for x in root if _tag(x) == "response"]

    @staticmethod
    def xml(tag, body):
        return f'<?xml version="1.0" encoding="utf-8"?><{tag} {NS}>{body}</{tag}>'

    def _find(self, url, props, depth=0):
        return self.dav("PROPFIND", url, self.xml("d:propfind", f"<d:prop>{props}</d:prop>"), depth)

    def _set(self, url, props, removed=""):
        body = (f"<d:set><d:prop>{props}</d:prop></d:set>" if props else "") + (f"<d:remove><d:prop>{removed}</d:prop></d:remove>" if removed else "")
        self.dav("PROPPATCH", url, self.xml("d:propertyupdate", body))

    @property
    def home(self):
        return f"{DAV}/calendars/{enc(self.uid)}/"

    @property
    def me(self):
        return f"{DAV}/principals/users/{enc(self.uid)}/"

    def link(self, path):
        """An address of Orneos Agenda in the browser, to give to anybody"""
        host = re.sub(r"^(https?://)app\.(orneos\.eu)$", r"\1agenda.\2", self.server)
        return f"{host}/apps/orneos_agenda{path}"

    # ---- ours: the settings and booking pages, in one answer ------------------------------------------------
    def state(self):
        """{prefs, settings, pages}; Refused when Orneos Agenda is not open to this account"""
        got = self.rest(OWN + "/state")
        if not isinstance(got, dict) or "prefs" not in got:
            raise Refused("errFailed")
        return got

    def set_prefs(self, prefs):
        return self.rest(OWN + "/prefs", "PUT", {"prefs": prefs})

    def set_setting(self, key, value):
        self.rest(f"{CAL}/v1/config/{enc(key)}", "POST", {"value": ("yes" if value else "no") if isinstance(value, bool) else str(value)})

    # ---- calendars -------------------------------------------------------------------------------------------
    def calendars(self):
        """({href: {free, quiet, alarm, alarmDay, shares, pub, source, mine, owner}}, [what is in the trash])"""
        found, gone = {}, []
        for r in self._find(self.home, LIST, 1):
            kind = r.el("resourcetype")
            types = {_tag(x) for x in kind} if kind is not None else set()
            if "deleted-calendar" in types:
                gone.append({"cal": True, "title": r.get("displayname"), "href": r.href, "at": _stamp(r.get("deleted-at")), "color": r.get("calendar-color")[:7]})
                continue
            if not types & {"calendar", "subscribed"}:
                continue
            owner = principal(r.get("owner-principal"))[1] or self.uid

            def number(name, r=r):
                text = r.get(name)
                return int(text) if re.fullmatch(r"-?\d+", text) else None
            shares = []
            for u in _kids(r.el("invite"), "user"):
                href = (_hrefs(u) or [""])[0]
                who, ident = principal(href)
                if not who or (who == "user" and ident == owner):
                    continue            # with a public link, the cloud also names the owner
                named = _kids(u, "common-name")
                shares.append({"type": who, "id": ident, "href": href, "name": (named[0].text if named and named[0].text else ident),
                               "write": bool(_kids(u, "read-write"))})
            pub = r.get("publish-url")
            found[r.href.rstrip("/") + "/"] = {
                "free": bool(_kids(r.el("schedule-calendar-transp"), "transparent")), "quiet": r.get("disable-alarm-notifications") in ("1", "true"),
                "alarm": number("default-alarm-part-day"), "alarmDay": number("default-alarm-full-day"), "shares": shares,
                "pub": pub.rstrip("/").split("/")[-1] if pub else "", "source": (_hrefs(r.el("source")) or [""])[0], "mine": owner == self.uid, "owner": owner,
            }
        return found, gone

    def set_calendar(self, href, fields):
        """free, quiet (true or false); alarm, alarmDay (seconds before, None: as the account)"""
        props = removed = ""
        if "free" in fields:
            props += f"<c:schedule-calendar-transp><c:{'transparent' if fields['free'] else 'opaque'}/></c:schedule-calendar-transp>"
        if "quiet" in fields:
            props += f"<n:disable-alarm-notifications>{int(bool(fields['quiet']))}</n:disable-alarm-notifications>"
        for key, name in (("alarm", "default-alarm-part-day"), ("alarmDay", "default-alarm-full-day")):
            if key in fields:
                if fields[key] is None:
                    removed += f"<n:{name}/>"
                else:
                    props += f"<n:{name}>{int(fields[key])}</n:{name}>"
        self._set(href, props, removed)

    def share(self, href, who, write):
        self.dav("POST", href, self.xml("o:share", f"<o:set><d:href>{esc(who)}</d:href>{'<o:read-write/>' if write else ''}</o:set>"))

    def unshare(self, href, who):
        self.dav("POST", href, self.xml("o:share", f"<o:remove><d:href>{esc(who)}</d:href></o:remove>"))

    def publish(self, href, on):
        self.dav("POST", href, self.xml("s:publish-calendar" if on else "s:unpublish-calendar", ""))

    def birthdays(self, on):
        """Of my contacts: asked of my own calendars (/apps/dav/enableBirthdayCalendar is the administrator's); off, the calendar goes"""
        if on:
            self.dav("POST", self.home, '<x:enable-birthday-calendar xmlns:x="http://nextcloud.com/ns"/>')
            return
        try:
            self.dav("DELETE", self.home + "contact_birthdays/")
        except Refused as error:
            if error.status != 404:
                raise

    def write(self, href, ics):
        """A calendar object, without a word to its guests"""
        self.dav("PUT", href, ics, kind="text/calendar; charset=utf-8")

    def export(self, href):
        status, raw = cloud.dav(*self.account, href + "?export", "GET")
        if status != 200:
            raise Refused(why(status), status)
        return raw

    def sharees(self, text):
        """People, groups and teams: the cloud only suggests who shares a team with me, or an exact name"""
        found, seen = [], set()
        base = f"/ocs/v2.php/apps/files_sharing/api/v1/sharees?format=json&perPage=12&lookup=false&search={enc(text)}&itemType="
        for path, kinds in ((base + "file&shareType[]=0&shareType[]=1", {"users": "user", "groups": "group"}), (base + "principals", {"circles": "circle"})):
            try:
                got = self.rest(path) or {}
            except Refused as error:
                if not error.status:
                    raise
                continue
            for source in (got.get("exact") or {}, got):
                for kind, name in kinds.items():
                    for x in source.get(kind) or []:
                        ident = (x.get("value") or {}).get("shareWith", "")
                        href = f"principal:principals/{kind}/{enc(ident)}"
                        if ident and href not in seen:
                            seen.add(href)
                            found.append({"type": name, "id": ident, "name": x.get("label") or ident, "href": href, "sub": x.get("shareWithDisplayNameUnique") or ""})
        return found

    # ---- me: where invitations go, my hours, who looks after my agenda ---------------------------------------
    def person(self, uid):
        r = (self._find(f"{DAV}/principals/users/{enc(uid)}/", "<d:displayname/><c:calendar-user-address-set/>") or [None])[0]
        mails = [h[7:].lower() for h in _hrefs(r.el("calendar-user-address-set")) if h.lower().startswith("mailto:")] if r else []
        return {"id": uid, "name": (r.get("displayname") if r else "") or uid, "email": urllib.parse.unquote(mails[0]) if mails else ""}

    def profile(self):
        """{def: where invitations are written, owners: who lets me look after their agenda}"""
        r = (self._find(self.me, "<c:schedule-default-calendar-URL/><s:calendar-proxy-read-for/><s:calendar-proxy-write-for/>") or [None])[0]
        if r is None:
            return {"def": "", "owners": []}

        def names(tag):
            return [p[1] for p in map(principal, _hrefs(r.el(tag))) if p[0] == "user"]
        write = names("calendar-proxy-write-for")
        where = (_hrefs(r.el("schedule-default-calendar-URL")) or [""])[0]
        return {"def": urllib.parse.unquote(where.rstrip("/").split("/")[-1]) if where else "",
                "owners": [{**self.person(u), "write": True} for u in write]
                          + [{**self.person(u), "write": False} for u in names("calendar-proxy-read-for") if u not in write]}

    def set_default(self, uri):
        self._set(self.me, f"<c:schedule-default-calendar-URL><d:href>{esc(self.home + enc(uri) + '/')}</d:href></c:schedule-default-calendar-URL>")

    def helpers(self):
        out = []
        for kind in ("write", "read"):
            r = (self._find(f"{self.me}calendar-proxy-{kind}/", "<d:group-member-set/>") or [None])[0]
            for _, ident in map(principal, _hrefs(r.el("group-member-set")) if r else []):
                if ident and not any(x["id"] == ident for x in out):
                    out.append({**self.person(ident), "write": kind == "write"})
        return out

    def set_helpers(self, people):
        for kind in ("write", "read"):
            who = "".join(f"<d:href>{esc(f'{DAV}/principals/users/' + enc(p['id']) + '/')}</d:href>" for p in people if bool(p["write"]) == (kind == "write"))
            self._set(f"{self.me}calendar-proxy-{kind}/", f"<d:group-member-set>{who}</d:group-member-set>")

    def leave_owner(self, uid):
        self.rest(f"{OWN}/owners/{enc(uid)}", "DELETE")

    def hours(self):
        """{zone, days: {MO: [[540, 1080]], …}} or None"""
        r = (self._find(self.home + "inbox/", "<c:calendar-availability/>") or [None])[0]
        text = r.get("calendar-availability") if r else ""
        if not text:
            return None
        zone, days = "", {}
        for block in text.split("BEGIN:AVAILABLE")[1:]:
            a = re.search(r"DTSTART(?:;TZID=([^:;\r\n]+))?[^:]*:\d{8}T(\d\d)(\d\d)", block)
            z = re.search(r"DTEND[^:]*:\d{8}T(\d\d)(\d\d)", block)
            on = re.search(r"BYDAY=([A-Z,]+)", block)
            if a and z and on:
                zone = a[1] or zone
                for day in on[1].split(","):
                    end = int(z[1]) * 60 + int(z[2])
                    days.setdefault(day, []).append([int(a[2]) * 60 + int(a[3]), 1440 if end in (0, 1439) else end])
        return {"zone": zone, "days": {k: sorted(v) for k, v in days.items()}}

    def set_hours(self, days, zone, zone_text):
        """zone_text: its VTIMEZONE. The cloud reads the zone's name there, and answers 500 to any absence without it"""
        monday = date.today() - timedelta(days=date.today().weekday())
        blocks = ""
        for i, key in enumerate(WEEK):
            for a, z in days.get(key) or []:
                on = (monday + timedelta(days=i)).strftime("%Y%m%d")
                a, z = min(int(a), 1439), min(int(z), 1439)
                blocks += (f"BEGIN:AVAILABLE\r\nDTSTART;TZID={zone}:{on}T{a // 60:02d}{a % 60:02d}00\r\nDTEND;TZID={zone}:{on}T{z // 60:02d}{z % 60:02d}00\r\n"
                           f"UID:{uuid.uuid4()}\r\nRRULE:FREQ=WEEKLY;BYDAY={key}\r\nEND:AVAILABLE\r\n")
        text = ("BEGIN:VCALENDAR\r\nPRODID:-//Orneos//Agenda//FR\r\nVERSION:2.0\r\n" + zone_text.strip().replace("\r\n", "\n").replace("\n", "\r\n")
                + "\r\nBEGIN:VAVAILABILITY\r\n" + blocks + "END:VAVAILABILITY\r\nEND:VCALENDAR\r\n")
        self._set(self.home + "inbox/", f"<c:calendar-availability>{esc(text)}</c:calendar-availability>")

    # ---- days away -------------------------------------------------------------------------------------------
    def absence(self):
        try:
            return self.rest(AWAY + enc(self.uid) + "?format=json")
        except Refused as error:
            if error.status == 404:
                return None
            raise

    def set_absence(self, fields):
        path = AWAY + enc(self.uid) + "?format=json"
        if not fields:
            self.rest(path, "DELETE")
        else:
            self.rest(path, "POST", {"firstDay": fields["from"], "lastDay": fields["to"], "status": fields["status"].strip(),
                                     "message": fields["message"].strip(), "replacementUserId": None})

    # ---- the trash -------------------------------------------------------------------------------------------
    def trash(self, read):
        """read(ics) → {title, start, allDay} of what is in it"""
        out = self.calendars()[1]
        for comp in ("VEVENT", "VTODO"):
            body = self.xml("c:calendar-query", "<d:prop><c:calendar-data/><n:deleted-at/><n:source-calendar-uri/><n:calendar-uri/></d:prop><c:filter>"
                            f'<c:comp-filter name="VCALENDAR"><c:comp-filter name="{comp}"/></c:comp-filter></c:filter>')
            try:
                rows = self.dav("REPORT", self.home + "trashbin/objects", body, 1)
            except Refused as error:
                if not error.status:
                    raise
                rows = []
            for r in rows:
                info = read(r.get("calendar-data"))
                if info is not None and not any(x["href"] == r.href for x in out):
                    out.append({"cal": False, "task": comp == "VTODO", "href": r.href, "at": _stamp(r.get("deleted-at")),
                                "from": r.get("calendar-uri") or r.get("source-calendar-uri"), **info})
        return sorted(out, key=lambda x: -x["at"])

    def restore(self, item):
        status, _ = cloud._call(self.server + item["href"], *self.account[1:], "MOVE",      # noqa: SLF001 - the one MOVE with its own headers
                                headers={"Destination": f"{self.server}{self.home}trashbin/restore/file"})
        if not 200 <= status < 300:
            raise Refused("noHome" if status in (404, 409) else why(status), status)

    def purge(self, item):
        status, _ = cloud._call(self.server + item["href"], *self.account[1:], "DELETE",      # noqa: SLF001
                                headers={"X-NC-CalDAV-No-Trashbin": "1"} if item.get("cal") else None)
        if not (200 <= status < 300 or status == 404):
            raise Refused(why(status), status)

    # ---- booking pages, polls, links of times ----------------------------------------------------------------
    def save_page(self, form):
        body = page_to_cloud(form)
        return self.rest(BOOK + (f"/{body['id']}" if body["id"] else ""), "PUT" if body["id"] else "POST", body if body["id"] else {k: v for k, v in body.items() if k != "id"})

    def remove_page(self, ident):
        self.rest(f"{BOOK}/{int(ident)}", "DELETE")

    def polls(self):
        got = self.rest(POLL + "/list?format=json", "POST", {})
        return sorted(got if isinstance(got, list) else list((got or {}).values()), key=lambda p: -int(p.get("id") or 0))

    def save_poll(self, poll):
        self.rest(f"{POLL}/{'modify' if poll.get('id') else 'create'}?format=json", "POST", {"proposal": poll})

    def remove_poll(self, ident):
        self.rest(POLL + "/destroy?format=json", "POST", {"id": int(ident)})

    def close_poll(self, ident, date_id, zone):
        self.rest(POLL + "/convert?format=json", "POST", {"proposalId": int(ident), "dateId": int(date_id), "options": {"timezone": zone, "attendancePreset": True}})

    def offers(self):
        return self.rest(OWN + "/offers") or []

    def add_offer(self, offer):
        return self.rest(OWN + "/offers", "POST", {"offer": offer})

    def remove_offer(self, ident):
        self.rest(f"{OWN}/offers/{int(ident)}", "DELETE")

    # ---- the Drive, and what the other apps hold (to put beside an event) ------------------------------------
    @property
    def _files(self):
        return f"{DAV}/files/{enc(self.uid)}"

    @staticmethod
    def _path(path):
        return "/".join(enc(part) for part in path.split("/"))

    def _file(self, r):
        path = urllib.parse.unquote(r.href).split("/files/" + self.uid, 1)[-1].rstrip("/") or "/"
        ident = r.get("fileid")
        return {"path": path, "name": path.rsplit("/", 1)[-1], "id": ident, "type": r.get("getcontenttype"), "size": int(r.get("getcontentlength") or 0),
                "dir": bool(_kids(r.el("resourcetype"), "collection")), "url": f"{self.server}/f/{ident}"}

    FILE = "<d:getcontenttype/><d:getcontentlength/><d:resourcetype/><o:fileid/>"

    def folder(self, path):
        rows = [self._file(r) for r in self._find(self._files + self._path("" if path == "/" else path) + "/", self.FILE, 1)[1:]]
        return sorted((f for f in rows if not f["name"].startswith(".")), key=lambda f: (not f["dir"], f["name"].casefold()))

    def send_file(self, folder, name, kind, data):
        """Kept beside a file of the same name, never over it → the file"""
        at = ""
        for part in (p for p in folder.split("/") if p):
            at += "/" + part
            try:
                self.dav("MKCOL", self._files + self._path(at))
            except Refused as error:
                if error.status != 405:
                    raise
        stem, dot, ending = name.rpartition(".")
        stem, ending = (stem, dot + ending) if stem else (name, "")
        for i in range(1, 60):
            path = f"{at}/{stem}{f' ({i})' if i > 1 else ''}{ending}"
            status, _ = cloud._call(self.server + self._files + self._path(path), *self.account[1:], "PUT", data,      # noqa: SLF001 - never over another file
                                    {"If-None-Match": "*", "Content-Type": kind or "application/octet-stream"}, timeout=600)
            if 200 <= status < 300:
                return self._file(self._find(self._files + self._path(path), self.FILE)[0])
            if status != 412:
                raise Refused(why(status), status)
        raise Refused("errFailed")

    def share_file(self, path):
        """A link anybody can open"""
        return (self.rest("/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json", "POST", {"path": path, "shareType": 3, "permissions": 1}) or {}).get("url", "")

    def search(self, provider, text, limit=15):
        got = self.rest(f"/ocs/v2.php/search/providers/{enc(provider)}/search?format=json&limit={limit}&term={enc(text)}") or {}
        return [{"title": x.get("title") or "", "sub": x.get("subline") or "", "url": urllib.parse.urljoin(self.server + "/", x.get("resourceUrl") or ""),
                 "path": (x.get("attributes") or {}).get("path", ""), "id": str((x.get("attributes") or {}).get("fileId", ""))} for x in got.get("entries") or []]

    def notes(self):
        got = self.rest("/index.php/apps/notes/api/v1/notes?exclude=content")
        return sorted(got if isinstance(got, list) else [], key=lambda x: -(x.get("modified") or 0))

    def note(self, ident):
        got = self.rest(f"/index.php/apps/notes/api/v1/notes/{int(ident)}")
        # "error": its storage failed, what stands for the text is the name of the error
        return got.get("content") or "" if isinstance(got, dict) and not got.get("error") else ""

    def open_cards(self, text):
        got = self.rest("/index.php/apps/kanban/api/cards/open" + (f"?q={enc(text)}" if text else ""))
        return got if isinstance(got, list) else (got or {}).get("cards") or []

    def rooms(self):
        got = self.rest("/ocs/v2.php/apps/spreed/api/v4/room?format=json") or []
        return [{"title": r.get("displayName") or "", "url": f"{self.server}/call/{r['token']}"} for r in sorted(got, key=lambda r: -(r.get("lastActivity") or 0))
                if r.get("type") in (2, 3) and not r.get("isArchived")]

    def app(self, folder, path):
        return f"{self.server}/apps/{folder}{path}"

    def room(self, name):
        got = self.rest("/ocs/v2.php/apps/spreed/api/v4/room?format=json", "POST", {"roomType": 3, "roomName": (name or "Meet")[:255]}) or {}
        return f"{self.server}/call/{got['token']}" if got.get("token") else ""


def _stamp(text):
    if re.fullmatch(r"\d+", text or ""):
        return int(text)
    try:
        return int(datetime.fromisoformat((text or "").replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


# ---- a booking page: what the cloud keeps ↔ what the form holds (days {MO: [[540, 720]]}, minutes everywhere) --------
def _of_day(zone, seconds):
    at = datetime.fromtimestamp(seconds, ZoneInfo(zone))
    return at.hour * 60 + at.minute


def page_to_form(p, home):
    a = p.get("availability") or {}
    zone = a.get("timezoneId") or home
    try:
        ZoneInfo(zone)
    except (KeyError, ValueError, OSError):
        zone = home
    days = {}
    for key in WEEK:
        spans = []
        for s in (a.get("slots") or {}).get(key) or []:
            start, end = _of_day(zone, s["start"]), _of_day(zone, s["end"])
            end = 1440 if end in (0, 1439) else end
            if end > start:
                spans.append([start, end])
        days[key] = sorted(spans)

    def minutes(name):
        return round((p.get(name) or 0) / 60)
    return {"id": p.get("id") or 0, "token": p.get("token") or "", "name": p.get("name") or "", "description": p.get("description") or "",
            "location": p.get("location") or "", "pub": p.get("visibility") == "PUBLIC", "cal": p.get("targetCalendarUri") or "",
            "busy": list(p.get("calendarFreeBusyUris") or []), "zone": zone, "days": days, "start": p.get("start") or 0, "end": p.get("end") or 0,
            "len": minutes("length"), "step": minutes("increment"), "before": minutes("preparationDuration"), "after": minutes("followupDuration"),
            "notice": minutes("timeBeforeNextSlot"), "max": p.get("dailyMax") or 0, "limit": round((p.get("futureLimit") or 0) / 86400),
            "meet": bool(p.get("createTalkRoom"))}


def page_to_cloud(f):
    zone = ZoneInfo(f["zone"])
    today = datetime.now(zone).date()

    def stamp(minutes):
        m = min(int(minutes), 1439)
        return int(datetime.combine(today, clock(m // 60, m % 60), zone).timestamp())
    slots = {k: [{"start": stamp(a), "end": stamp(z)} for a, z in f["days"].get(k) or [] if z > a] for k in WEEK}
    return {"id": int(f.get("id") or 0), "name": f["name"].strip(), "description": f["description"], "location": f["location"],
            "visibility": "PUBLIC" if f["pub"] else "PRIVATE", "targetCalendarUri": f["cal"], "calendarFreeBusyUris": list(f["busy"]),
            "availability": {"timezoneId": f["zone"], "slots": slots}, "start": int(f["start"]) or None, "end": int(f["end"]) or None,
            "length": int(f["len"]) * 60, "increment": int(f["step"]) * 60, "preparationDuration": int(f["before"]) * 60,
            "followupDuration": int(f["after"]) * 60, "timeBeforeNextSlot": int(f["notice"]) * 60, "dailyMax": int(f["max"]) or None,
            "futureLimit": int(f["limit"]) * 86400 or None, "createTalkRoom": bool(f["meet"])}


def upload(account, path, field, name, mime, data):
    """One file sent as a form → (status, answer)"""
    edge = uuid.uuid4().hex
    body = (f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n').encode() + data + f"\r\n--{edge}--\r\n".encode()
    status, raw = cloud._call(account[0].rstrip("/") + path, *account[1:], "POST", body, {"Content-Type": f"multipart/form-data; boundary={edge}"}, timeout=180)  # noqa: SLF001
    return status, cloud._parse(raw)      # noqa: SLF001
