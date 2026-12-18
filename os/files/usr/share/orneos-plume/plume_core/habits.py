"""What the mail cache says of my habits, for the composer: the address I write from to someone (the « De » chosen
for me), the people I usually put with them, the domain of an address that looks mistyped, the recipient who is
not of my company. All from the headers Plume keeps (Envoyés and the received mail), on this computer only.

The address I write from, to a set of recipients:
  1. what I sent them (Envoyés): the address it left from, three times the weight of
  2. what they sent me: the address of mine they wrote to (else the mailbox that received it);
  each message counts less with its age (half after two months). The first recipient weighs most.
  3. Nobody known: the others of their domain (anyone at agaphone.com gets what my colleagues there get), when it is
     a company's domain (not gmail.com, orange.fr, orneos.eu…).
The answer counts only when it stands out: enough weight, well ahead of the next address.
"""
import json
import re
import time
from collections import defaultdict

# domains of everyone: a habit with one of their users says nothing of the others
PUBLIC_DOMAINS = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.fr", "hotmail.de", "hotmail.co.uk", "outlook.com",
    "outlook.fr", "outlook.de", "live.com", "live.fr", "live.de", "msn.com", "yahoo.com", "yahoo.fr", "yahoo.de",
    "yahoo.co.uk", "ymail.com", "icloud.com", "me.com", "mac.com", "aol.com", "aol.fr", "orange.fr", "wanadoo.fr",
    "free.fr", "sfr.fr", "neuf.fr", "laposte.net", "bbox.fr", "numericable.fr", "gmx.de", "gmx.fr", "gmx.net",
    "gmx.com", "web.de", "t-online.de", "freenet.de", "posteo.de", "mailbox.org", "proton.me", "protonmail.com",
    "pm.me", "tutanota.com", "tuta.io", "zoho.com", "yandex.com", "mail.com", "orneos.eu", "skynet.be",
    "bluewin.ch", "sunrise.ch", "videotron.ca", "telenet.be", "aliceadsl.fr", "club-internet.fr", "voila.fr",
}
# the ones a typo is checked against even before I write to them
COMMON_DOMAINS = {
    "gmail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.fr", "live.com", "yahoo.com",
    "yahoo.fr", "icloud.com", "me.com", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net", "gmx.de",
    "gmx.fr", "web.de", "t-online.de", "proton.me", "protonmail.com", "orneos.eu", "aol.com", "msn.com",
}
AUTOMATIC = re.compile(r"(?i)^(no-?reply|ne-?pas-?repondre|do-?not-?reply|notifications?|mailer-daemon|bounces?|"
                       r"newsletter|news|info|noreply-\w+|alerts?|postmaster)[@+.-]")
HALF_LIFE_DAYS = 60
SENT_WEIGHT = 3.0


def _emails(raw):
    try:
        people = json.loads(raw or "[]")
    except ValueError:
        return []
    return [(p.get("email") or "").strip().lower() for p in people if isinstance(p, dict)] if isinstance(people, list) else []


def _people(raw):
    try:
        people = json.loads(raw or "[]")
    except ValueError:
        return []
    return [p for p in people if isinstance(p, dict) and p.get("email")] if isinstance(people, list) else []


def domain_of(address):
    address = (address or "").strip().lower()
    return address.rsplit("@", 1)[1] if "@" in address else ""


def _recent(ts, now):
    age = max(0.0, (now - (ts or 0)) / 86400)
    return 1.0 / (1.0 + age / HALF_LIFE_DAYS)


def _distance(a, b, limit=2):
    """Damerau-Levenshtein distance (adjacent swaps count one), stopped above limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


class Habits:
    def __init__(self, store):
        self._store = store
        self._domains = (0.0, {})

    # ---- the address I write from ---------------------------------------------------------------------------
    def sender_for(self, addresses, identities, now=None):
        """{email, reason ("usual" | "domain"), who, strong, evidence} for these recipients, or {} when my habits
        say nothing clear. identities: [{email, box}] as Mail._identities gives them. strong: several messages
        say so, and none from any other of my addresses (the warning before sending stands on it)."""
        now = now or time.time()
        mine = {(i.get("email") or "").lower(): i for i in identities if i.get("email")}
        if len(mine) < 2:
            return {}
        by_box = {}
        for i in identities:
            by_box.setdefault(i.get("box"), (i.get("email") or "").lower())
        wanted = [a.strip().lower() for a in addresses if a and "@" in a and a.strip().lower() not in mine][:6]
        if not wanted:
            return {}
        score, evidence, names = defaultdict(float), defaultdict(int), {}
        for position, address in enumerate(wanted):
            self._weigh(address, False, 1.0 if position == 0 else 0.6, mine, by_box, now, score, evidence, names)
        reason, who = "usual", ""
        if not score:
            seen = set()
            for address in wanted:
                domain = domain_of(address)
                if domain and domain not in PUBLIC_DOMAINS and domain not in seen \
                        and domain not in {domain_of(m) for m in mine}:
                    seen.add(domain)
                    self._weigh(domain, True, 0.8, mine, by_box, now, score, evidence, names)
            reason, who = "domain", ", ".join(sorted(seen))
        if not score:
            return {}
        ranked = sorted(score.items(), key=lambda kv: -kv[1])
        best, top = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        if top < 0.9 or top < second * 1.6:
            return {}
        if reason == "usual":
            who = names.get(wanted[0]) or wanted[0]
        others = sum(n for e, n in evidence.items() if e != best)
        return {"email": mine[best]["email"], "reason": reason, "who": who,
                "strong": evidence[best] >= 3 and others == 0, "evidence": dict(evidence)}

    def _weigh(self, target, whole_domain, weight, mine, by_box, now, score, evidence, names):
        like = f"%@{target}%" if whole_domain else f"%{target}%"
        sent = self._store.query(
            "SELECT m.from_email, m.date_ts, m.recipients FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
            "WHERE f.role = 'sent' AND lower(m.recipients) LIKE ? ORDER BY m.date_ts DESC LIMIT 300", (like,))
        for r in sent:
            people = _people(r["recipients"])
            hit = [p for p in people if (domain_of(p["email"]) == target if whole_domain else p["email"].lower() == target)]
            frm = (r["from_email"] or "").lower()
            if not hit or frm not in mine:
                continue
            if not whole_domain and hit[0].get("name") and target not in names:
                names[target] = hit[0]["name"]
            score[frm] += SENT_WEIGHT * weight * _recent(r["date_ts"], now)
            evidence[frm] += 1
        if whole_domain:
            received = self._store.query(
                "SELECT m.from_name, m.from_email, m.recipients, m.date_ts, f.box FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
                "WHERE f.role NOT IN ('sent', 'drafts', 'spam', 'trash') AND lower(m.from_email) LIKE ? ORDER BY m.date_ts DESC LIMIT 300",
                ("%@" + target,))
        else:
            received = self._store.query(
                "SELECT m.from_name, m.from_email, m.recipients, m.date_ts, f.box FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
                "WHERE f.role NOT IN ('sent', 'drafts', 'spam', 'trash') AND lower(m.from_email) = ? ORDER BY m.date_ts DESC LIMIT 300",
                (target,))
        for r in received:
            to_me = [e for e in _emails(r["recipients"]) if e in mine]
            mine_hit = to_me[0] if to_me else by_box.get(r["box"])
            if not mine_hit:
                continue
            if not whole_domain and r["from_name"] and target not in names:
                names[target] = r["from_name"]
            score[mine_hit] += weight * _recent(r["date_ts"], now)
            evidence[mine_hit] += 1

    # ---- the recipients ---------------------------------------------------------------------------------------
    def hints(self, sender, addresses, identities, now=None):
        """What the composer shows under the recipients: {typos: [{address, suggestion}], companions:
        [{email, name, with}], external: [addresses], company: domain}."""
        now = now or time.time()
        mine = {(i.get("email") or "").lower() for i in identities if i.get("email")}
        present = [a.strip().lower() for a in addresses if a and "@" in a]
        return {"typos": self.typos(present),
                "companions": self.companions(present, mine, now),
                **self.external(sender, present)}

    def known_domains(self, now=None):
        """{domain: count} of the people I wrote to or heard from (kept a minute)."""
        now = now or time.time()
        at, found = self._domains
        if now - at < 60 and found:
            return found
        counts = defaultdict(int)
        for r in self._store.query("SELECT lower(m.from_email) AS e FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
                                   "WHERE f.role NOT IN ('sent', 'drafts', 'spam')"):
            d = domain_of(r["e"])
            if d:
                counts[d] += 1
        for r in self._store.query("SELECT m.recipients FROM messages m JOIN mail_folders f ON f.id = m.folder_id WHERE f.role = 'sent'"):
            for e in _emails(r["recipients"]):
                d = domain_of(e)
                if d:
                    counts[d] += 2
        for r in self._store.query("SELECT emails FROM contacts WHERE emails != '[]'"):
            try:
                for e in json.loads(r["emails"]):
                    d = domain_of(e)
                    if d:
                        counts[d] += 2
            except (ValueError, TypeError):
                pass
        self._domains = (now, dict(counts))
        return self._domains[1]

    def typos(self, addresses):
        """An address whose domain is unknown and one letter (two for a long one) away from a known one:
        jean@gmial.com → jean@gmail.com."""
        known = self.known_domains()
        out = []
        for address in addresses:
            local, _, domain = address.rpartition("@")
            if not domain or domain in COMMON_DOMAINS or known.get(domain, 0) >= 2:
                continue
            best, best_count = "", 0
            for candidate in set(known) | COMMON_DOMAINS:
                count = known.get(candidate, 0) + (5 if candidate in COMMON_DOMAINS else 0)
                if candidate == domain or count < 2:
                    continue
                limit = 2 if len(domain) >= 9 else 1
                if _distance(domain, candidate, limit) <= limit and count > best_count:
                    best, best_count = candidate, count
            if best:
                out.append({"address": address, "suggestion": f"{local}@{best}"})
        return out

    def companions(self, addresses, mine, now):
        """People I nearly always write to along with these (at least 3 times, in at least half of what I sent
        them in the year), and not in this message: « vous mettez souvent Marie en copie avec Johnny »."""
        if not addresses:
            return []
        first = addresses[0]
        rows = self._store.query(
            "SELECT m.recipients, m.date_ts FROM messages m JOIN mail_folders f ON f.id = m.folder_id "
            "WHERE f.role = 'sent' AND lower(m.recipients) LIKE ? AND m.date_ts > ? ORDER BY m.date_ts DESC LIMIT 200",
            ("%" + first + "%", int(now - 365 * 86400)))
        together, total, names = defaultdict(int), 0, {}
        for r in rows:
            people = _people(r["recipients"])
            emails = [p["email"].lower() for p in people]
            if not all(a in emails for a in addresses):
                continue
            total += 1
            for p in people:
                e = p["email"].lower()
                if p.get("name"):
                    names.setdefault(e, p["name"])
                if e not in addresses and e not in mine:
                    together[e] += 1
        if total < 3:
            return []
        out = [{"email": e, "name": names.get(e, ""), "with": first, "withName": names.get(first, "")}
               for e, n in together.items()
               if n >= 3 and n >= total * 0.5 and not AUTOMATIC.search(e)]
        out.sort(key=lambda x: -together[x["email"]])
        return out[:2]

    @staticmethod
    def external(sender, addresses):
        """From my company's address to several colleagues and someone outside: who is outside."""
        company = domain_of(sender)
        if not company or company in PUBLIC_DOMAINS:
            return {"external": [], "company": company}
        inside = [a for a in addresses if domain_of(a) == company]
        outside = [a for a in addresses if domain_of(a) != company]
        return {"external": outside if len(inside) >= 2 and outside else [], "company": company}
