"""What the Orneos box shares with Orneos Mail in the browser (the cloud's app inbox), so both show the same:
the reminders « Me rappeler sans réponse » (and those Ornis sets on its own), the templates (the text blocks of the
cloud's Mail), the senders whose pictures load on their own, « Toujours archiver » and every other filter (kept by the
server: they work with Plume closed, on the phone too), the quick actions, and the copy of what is sent.

Through the cloud with this computer's app password (cloud.rest sends OCS-APIRequest: no CSRF token needed): the
routes of the cloud's Mail the web page uses too (nextcloud/apps/inbox/js/inbox-api.js; their contract is checked
after each Mail update, nextcloud/apps/inbox/mail-contract.json) and the app inbox's own (/apps/inbox/api/…).
Each call blocks: from a worker thread only. None (or False) when the cloud cannot be reached or refuses.
External boxes (Gmail, Free…) keep these on this computer.
"""
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET

import cloud

INBOX = "/index.php/apps/inbox/api"
MAIL = "/index.php/apps/mail/api"


def _ok(status):
    return 200 <= status < 300


def _data(body):
    """Mail wraps most answers in {status, data}"""
    if isinstance(body, dict) and "data" in body and body.get("status", "success") == "success":
        return body["data"]
    return body


def bare(message_id):
    """<abc@host> → abc@host (the cloud's form); Plume keeps the brackets, in lower case"""
    return str(message_id or "").strip().strip("<>").strip()


def key(message_id):
    """The form Plume compares with: <abc@host> in lower case"""
    b = bare(message_id).lower()
    return f"<{b}>" if b else ""


# ---- follow-up reminders (the app inbox: Service\FollowUps) -------------------------------------------------
def followups(account):
    """The reminders that are on: [{mid (Plume's form), subject, sent, due, state: pending|due}], or None."""
    status, body = cloud.rest(*account, INBOX + "/followups")
    if not _ok(status) or not isinstance(body, dict):
        return None
    out = []
    for a in body.get("active") or []:
        if isinstance(a, dict) and a.get("mid"):
            sent = int(a.get("sent") or 0)
            # Ornis's own (no day chosen): due since it tagged the message
            due = int(a["due"]) if a.get("due") else sent + 302400
            out.append({"mid": key(a["mid"]), "subject": str(a.get("subject") or ""), "sent": sent, "due": due,
                        "state": "due" if a.get("state") == "due" else "pending"})
    return out


def remind(account, message_id, days):
    """« Me rappeler sans réponse » in `days` days (0 turns it off). True when kept by the cloud, False when the
    cloud does not have the message yet (a message just sent: try again later), None when unreachable."""
    status, _ = cloud.rest(*account, INBOX + "/followups", method="POST", body={"mid": bare(message_id), "days": days})
    if _ok(status):
        return True
    return False if status == 404 else None


# ---- templates (Mail's text blocks) --------------------------------------------------------------------------
def _text(content):
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", str(content or ""))
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def templates(account):
    """[{id, name, html, text}] or None"""
    status, body = cloud.rest(*account, MAIL + "/textBlocks")
    items = _data(body) if _ok(status) else None
    if not isinstance(items, list):
        return None
    return [{"id": i.get("id"), "name": str(i.get("title") or ""), "html": str(i.get("content") or ""),
             "text": _text(i.get("content")), "cloud": True}
            for i in items if isinstance(i, dict) and i.get("title")]


def save_template(account, name, content_html):
    status, body = cloud.rest(*account, MAIL + "/textBlocks", method="POST", body={"title": name, "content": content_html})
    item = _data(body) if _ok(status) else None
    return item.get("id") if isinstance(item, dict) else None


def delete_template(account, block_id):
    status, _ = cloud.rest(*account, f"{MAIL}/textBlocks/{int(block_id)}", method="DELETE")
    return _ok(status)


# ---- senders whose pictures load (Mail's trusted senders) ----------------------------------------------------
def trusted(account):
    """[(email or domain, "individual"|"domain")] or None"""
    status, body = cloud.rest(*account, MAIL + "/trustedsenders")
    items = _data(body) if _ok(status) else None
    if not isinstance(items, list):
        return None
    return [(str(i.get("email") or "").lower(), str(i.get("type") or "individual")) for i in items
            if isinstance(i, dict) and i.get("email")]


def trust(account, email, on, kind="individual"):
    path = f"{MAIL}/trustedsenders/{urllib.parse.quote(email, safe='@')}?type={kind}"
    status, _ = cloud.rest(*account, path, method="PUT" if on else "DELETE")
    return _ok(status)


# ---- « Toujours archiver »: a filter of the account's Sieve script ------------------------------------------
ALWAYS = re.compile(r"^(Toujours archiver|Always archive|Immer archivieren) ?: ")


def _sieve_ready(account, account_id):
    """The Orneos box's filter server (Dovecot on its mail server, port 4190, its IMAP login), turned on the first
    time, as Orneos Mail does (inbox-assist.js › sieveReady)."""
    status, body = cloud.rest(*account, f"{MAIL}/accounts/{int(account_id)}")
    acc = _data(body) if _ok(status) else None
    if not isinstance(acc, dict):
        return False
    if acc.get("sieveEnabled"):
        return True
    host = str(acc.get("imapHost") or "")
    if not re.search(r"(^|\.)orneos\.eu$", host, re.I):
        return False
    status, _ = cloud.rest(*account, f"{MAIL}/sieve/account/{int(account_id)}", method="PUT",
                           body={"sieveEnabled": True, "sieveHost": host, "sievePort": 4190, "sieveSslMode": "tls",
                                 "sieveUser": "", "sievePassword": ""})
    return _ok(status)


def _filters(account, account_id):
    status, body = cloud.rest(*account, f"{MAIL}/filter/{int(account_id)}")
    items = _data(body) if _ok(status) else None
    return items if isinstance(items, list) else None


def _always_of(filters, email):
    for f in filters or []:
        tests = f.get("tests") or []
        if (len(tests) == 1 and tests[0].get("field") == "from" and ALWAYS.match(str(f.get("name") or ""))
                and email in [str(v).lower() for v in tests[0].get("values") or []]
                and any(a.get("type") == "fileinto" for a in f.get("actions") or [])):
            return f
    return None


def always_archived(account, account_id):
    """The senders the server archives as they come (« Toujours archiver », from here or the web), or None"""
    found = _filters(account, account_id)
    return None if found is None else always_of(found)


def always_of(filters):
    out = set()
    for f in filters:
        tests = f.get("tests") or []
        if (len(tests) == 1 and tests[0].get("field") == "from" and ALWAYS.match(str(f.get("name") or ""))
                and any(a.get("type") == "fileinto" for a in f.get("actions") or [])):
            out.update(str(v).lower() for v in tests[0].get("values") or [])
    return sorted(out)


def set_always(account, account_id, email, on, archive_name, label="Toujours archiver"):
    """« Toujours archiver » this sender (or not any more). True when the server has it."""
    email = str(email or "").lower()
    if not email or not _sieve_ready(account, account_id):
        return False
    filters = _filters(account, account_id)
    if filters is None:
        return False
    found = _always_of(filters, email)
    if on and not found:
        if not archive_name:
            return False
        priority = max([0] + [int(f.get("priority") or 0) for f in filters]) + 10
        filters.append({"id": priority, "name": f"{label} : {email}", "enable": True, "operator": "allof",
                        "tests": [{"id": 1, "field": "from", "operator": "is", "values": [email]}],
                        "actions": [{"id": 2, "type": "fileinto", "mailbox": archive_name}, {"id": 3, "type": "stop"}],
                        "priority": priority})
    elif not on and found:
        filters = [f for f in filters if f is not found]
    else:
        return True
    status, _ = cloud.rest(*account, f"{MAIL}/filter/{int(account_id)}", method="PUT", body={"filters": filters})
    return _ok(status)


# ---- filters: the whole list, as the settings of Orneos Mail (inbox-settings.js › filters) --------------------
def filters(account, account_id):
    """The filters of the box, in their order; [] when its filter server was never turned on; None when not read."""
    status, body = cloud.rest(*account, f"{MAIL}/accounts/{int(account_id)}")
    acc = _data(body) if _ok(status) else None
    if not isinstance(acc, dict):
        return None
    if not acc.get("sieveEnabled"):
        return []
    found = _filters(account, account_id)
    return None if found is None else in_order(found)


def in_order(found):
    return sorted((f for f in found if isinstance(f, dict)), key=lambda f: int(f.get("priority") or 0))


def change_filters(account, account_id, change):
    """change(filters) → filters, on the list the server has now: what the web added meanwhile is kept, never the
    list Plume showed. The new list, or None when it could not be read or written."""
    if not _sieve_ready(account, account_id):
        return None
    found = _filters(account, account_id)
    if found is None:
        return None
    wanted = change(in_order(found))
    status, _ = cloud.rest(*account, f"{MAIL}/filter/{int(account_id)}", method="PUT", body={"filters": wanted})
    return in_order(wanted) if _ok(status) else None


# ---- quick actions (Mail's quick-actions and action-step; inbox-organize.js) ----------------------------------
# keywords a server puts on messages (forwarded, junk recorded…): the cloud's Mail lists them as tags (inbox.js)
SYSTEM_KEYWORDS = re.compile(r"^\$?(forwarded|junk|notjunk|nonjunk|junkrecorded|mdnsent|phishing|submitpending|submitted|answered|seen"
                             r"|flagged|deleted|draft|recent|important|labelimportant)$", re.I)


def tags(account):
    """The tags of the account: [{id, label (the IMAP keyword), name, color}], or None"""
    status, body = cloud.rest(*account, INBOX + "/state")
    found = body.get("tags") if _ok(status) and isinstance(body, dict) else None
    if not isinstance(found, list):
        return None
    found = [t for t in found if isinstance(t, dict) and not SYSTEM_KEYWORDS.match(str(t.get("imapLabel") or ""))]
    return [{"id": int(t["id"]), "label": str(t.get("imapLabel") or ""), "name": str(t.get("displayName") or ""),
             "color": str(t.get("color") or "")} for t in found if t.get("id") and t.get("imapLabel")]


def mailboxes(account, account_id, fresh=False):
    """The folders as the cloud numbers them: {name (its path, in clear): id}, or None. fresh: read again on the
    mail server (a folder just made)."""
    status, body = cloud.rest(*account, f"{MAIL}/mailboxes?accountId={int(account_id)}" + ("&forceSync=true" if fresh else ""))
    found = _data(body) if _ok(status) else None
    found = found.get("mailboxes") if isinstance(found, dict) else None
    if not isinstance(found, list):
        return None
    return {str(m["name"]): int(m["databaseId"]) for m in found if isinstance(m, dict) and m.get("databaseId") and m.get("name")}


def quick_actions(account, account_id):
    """[{id, name, steps: [{id, name, tagId, mailboxId}] in their order}] of this box, or None"""
    status, body = cloud.rest(*account, MAIL + "/quick-actions")
    found = _data(body) if _ok(status) else None
    if not isinstance(found, list):
        return None
    out = []
    for a in found:
        if isinstance(a, dict) and a.get("id") and a.get("accountId") == account_id:
            steps = sorted((s for s in a.get("actionSteps") or [] if isinstance(s, dict)), key=lambda s: int(s.get("order") or 0))
            out.append({"id": int(a["id"]), "name": str(a.get("name") or ""),
                        "steps": [{"id": s.get("id"), "name": str(s.get("name") or ""), "tagId": s.get("tagId"),
                                   "mailboxId": s.get("mailboxId")} for s in steps]})
    return out


def save_quick_action(account, account_id, action_id, name, steps):
    """Made (action_id None) or changed; its steps one after the other, their order is the one given: the cloud
    refuses a step out of order. The id, or None when something was refused."""
    if action_id is None:
        status, body = cloud.rest(*account, MAIL + "/quick-actions", method="POST", body={"name": name, "accountId": int(account_id)})
        made = _data(body) if _ok(status) else None
        if not isinstance(made, dict) or not made.get("id"):
            return None
        action_id = int(made["id"])
        if _save_steps(account, action_id, [], steps):
            return action_id
        delete_quick_action(account, action_id)         # not half of it left in the list
        return None
    old = next((a for a in quick_actions(account, account_id) or [] if a["id"] == action_id), None)
    if old is None:
        return None
    if old["name"] != name and not _ok(cloud.rest(*account, f"{MAIL}/quick-actions/{int(action_id)}", method="PUT", body={"name": name})[0]):
        return None
    return action_id if _save_steps(account, action_id, old["steps"], steps) else None


def _save_steps(account, action_id, before, steps):
    """A step is only added after all the others: from the first new one on, those that follow are made again."""
    known, kept = {s["id"] for s in before}, set()
    for s in steps:
        if s.get("id") not in known:
            break
        kept.add(s["id"])
    for s in before:
        if s["id"] not in kept and not _ok(cloud.rest(*account, f"{MAIL}/action-step/{int(s['id'])}", method="DELETE")[0]):
            return False
    for order, s in enumerate(steps, start=1):
        body = {"name": s["name"], "order": order, "tagId": s.get("tagId"), "mailboxId": s.get("mailboxId")}
        if s.get("id") in kept:
            status, _ = cloud.rest(*account, f"{MAIL}/action-step/{int(s['id'])}", method="PUT", body=body)
        else:
            status, _ = cloud.rest(*account, MAIL + "/action-step", method="POST", body=dict(body, actionId=action_id))
        if not _ok(status):
            return False
    return True


def delete_quick_action(account, action_id):
    status, _ = cloud.rest(*account, f"{MAIL}/quick-actions/{int(action_id)}", method="DELETE")
    return _ok(status) or status == 404


def set_save_sent(account, account_id, on):
    """« Garder une copie des messages envoyés », the same setting as on the web"""
    status, _ = cloud.rest(*account, f"{MAIL}/accounts/{int(account_id)}", method="PATCH", body={"saveSentCopy": bool(on)})
    return _ok(status)


# ---- Ornis in Mail (the app inbox: Service\Preferences, Service\Tones) --------------------------------------
def preference(account, name):
    """One of Orneos Mail's own preferences (« ornis-aids »…), or None"""
    status, body = cloud.rest(*account, INBOX + "/state")
    own = body.get("own") if _ok(status) and isinstance(body, dict) else None
    return str(own.get(name) or "") if isinstance(own, dict) else None


def preferences(account):
    """All of them at once: {name: value}, or None"""
    status, body = cloud.rest(*account, INBOX + "/state")
    own = body.get("own") if _ok(status) and isinstance(body, dict) else None
    return own if isinstance(own, dict) else None


def set_preference(account, name, value):
    status, _ = cloud.rest(*account, f"{INBOX}/preferences/{urllib.parse.quote(name)}", method="PUT", body={"value": value})
    return _ok(status)


def tones(account):
    """How the person writes to each of their contacts: {key: card}, or None"""
    status, body = cloud.rest(*account, INBOX + "/tones")
    found = body.get("tones") if _ok(status) and isinstance(body, dict) else None
    return (found if isinstance(found, dict) else {}) if found is not None else None


def set_tone(account, key, card):
    status, _ = cloud.rest(*account, INBOX + "/tones", method="PUT", body={"key": key, "card": card})
    return _ok(status) or status == 400        # not a card for the cloud: kept here, never sent again


def forget_tone(account, key):
    status, _ = cloud.rest(*account, INBOX + "/tones?key=" + urllib.parse.quote(key, safe=""), method="DELETE")
    return _ok(status) or status == 400


def waiting(account):
    """What Ornis said of the messages waiting for the person: {Message-ID: line}, or None (Service\\Waiting)"""
    status, body = cloud.rest(*account, INBOX + "/waiting")
    found = body.get("notes") if _ok(status) and isinstance(body, dict) else None
    return (found if isinstance(found, dict) else {}) if found is not None else None


def set_waiting(account, notes):
    status, _ = cloud.rest(*account, INBOX + "/waiting", method="PUT", body={"notes": notes})
    return _ok(status) or status == 400


def forget_waiting(account):
    status, _ = cloud.rest(*account, INBOX + "/waiting", method="DELETE")
    return _ok(status)


def find_files(account, words):
    """Files of the Drive whose name has all these words, the latest first: [{path, name, size}]"""
    user = urllib.parse.quote(account[1], safe="")
    like = "".join("<d:like><d:prop><d:displayname/></d:prop><d:literal>%" + html.escape(re.sub(r"[%_\\]", "", w)) + "%</d:literal></d:like>" for w in words)
    body = ('<?xml version="1.0"?><d:searchrequest xmlns:d="DAV:"><d:basicsearch><d:select><d:prop><d:displayname/><d:getlastmodified/>'
            f"<d:getcontentlength/><d:resourcetype/></d:prop></d:select><d:from><d:scope><d:href>/files/{user}</d:href><d:depth>infinity</d:depth>"
            f"</d:scope></d:from><d:where>{'<d:and>' + like + '</d:and>' if len(words) > 1 else like}</d:where><d:orderby><d:order><d:prop>"
            "<d:getlastmodified/></d:prop><d:descending/></d:order></d:orderby><d:limit><d:nresults>12</d:nresults></d:limit></d:basicsearch></d:searchrequest>")
    status, raw = cloud.dav(*account, "/remote.php/dav/", "SEARCH", body, content_type="text/xml")
    if status != 207:
        return []
    out, root = [], f"/files/{user}/"
    for r in ET.fromstring(raw).iter("{DAV:}response"):
        href = r.findtext("{DAV:}href") or ""
        if root not in href or next(r.iter("{DAV:}collection"), None) is not None:
            continue
        path = "/" + urllib.parse.unquote(href.split(root, 1)[1])
        size = next(r.iter("{DAV:}getcontentlength"), None)
        out.append({"path": path, "name": path.rsplit("/", 1)[-1], "size": int(size.text or 0) if size is not None else 0})
    return out


def filing(account, email):
    """Where the documents of this sender went last time (Service\\Filing), '' when unknown or gone"""
    status, body = cloud.rest(*account, INBOX + "/person?limit=1&email=" + urllib.parse.quote(email, safe=""))
    return str(body.get("folder") or "") if _ok(status) and isinstance(body, dict) else ""


def set_filing(account, email, path):
    status, _ = cloud.rest(*account, INBOX + "/filing", method="PUT", body={"email": email, "path": path})
    return _ok(status)
