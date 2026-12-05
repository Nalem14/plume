"""What the Orneos box shares with Orneos Mail in the browser (the cloud's app inbox), so both show the same:
the reminders « Me rappeler sans réponse » (and those Ornis sets on its own), the templates (the text blocks of the
cloud's Mail), the senders whose pictures load on their own, and « Toujours archiver » (a filter of the server: it
works with Plume closed, on the phone too).

Through the cloud with this computer's app password (cloud.rest sends OCS-APIRequest: no CSRF token needed): the
routes of the cloud's Mail the web page uses too (nextcloud/apps/inbox/js/inbox-api.js; their contract is checked
after each Mail update, nextcloud/apps/inbox/mail-contract.json) and the app inbox's own (/apps/inbox/api/…).
Each call blocks: from a worker thread only. None (or False) when the cloud cannot be reached or refuses.
External boxes (Gmail, Free…) keep these on this computer.
"""
import html
import re
import urllib.parse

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
    filters = _filters(account, account_id)
    if filters is None:
        return None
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
