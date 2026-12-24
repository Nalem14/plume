"""Files of tasks: what other apps export, read as our tasks; our own, written for another app or a spreadsheet. Pure Python, no Qt,
nothing sent anywhere.

⚠️ The same reading as nextcloud/apps/orneos_tasks/js/tasks-import.js and the same columns as js/tasks-rows.js (exportCsv).
"""
import csv
import io
import json
import re
import zipfile
from datetime import datetime

from tasks_core import todo
from tasks_core.book import fold
from tasks_core.parse import parse

KINDS = (".csv", ".ics", ".json", ".txt")
MOST_FILES, MOST_BYTES = 3000, 30_000_000
# the headings of the tables, folded (no capitals, no accents)
NAMES = {
    "type": ["type"],
    "title": ["content", "title", "titre", "titel", "task", "tache", "aufgabe", "name", "nom", "subject", "objet", "betreff", "task name", "summary"],
    "notes": ["description", "notes", "note", "notiz", "notizen", "body", "details", "beschreibung"],
    "list": ["list", "liste", "project", "projet", "projekt", "list name", "folder", "nom de la liste"],
    "section": ["section", "abschnitt"],
    "level": ["indent"],
    "due": ["date", "due", "due date", "echeance", "fallig", "falligkeit", "fallig am", "duedate", "date d’echeance", "date d'echeance", "deadline"],
    "start": ["start", "start date", "debut", "beginn", "startdatum"],
    "priority": ["priority", "priorite", "prioritat", "importance", "wichtigkeit"],
    "tags": ["tags", "labels", "etiquettes", "categories", "kategorien", "categorie"],
    "done": ["status", "state", "etat", "completed", "termine", "terminee", "done", "erledigt"],
    "minutes": ["duration", "duree", "dauer", "minutes"],
    "who": ["confiee a", "assigned to", "zugewiesen an"],
    "location": ["lieu", "place", "location", "ort"],
    "url": ["url", "link", "adresse"],
    "done_at": ["terminee le", "completed at", "completed date"]}
# the headings of our own export, in the three languages (webwords.py)
OWN = (("title", "csv_title"), ("list", "csv_list"), ("section", "csv_section"), ("start", "csv_start"), ("due", "csv_due"), ("minutes", "csv_minutes"),
       ("priority", "csv_priority"), ("done", "csv_state"), ("tags", "csv_tags"), ("location", "csv_place"), ("url", "csv_url"), ("notes", "csv_note"),
       ("done_at", "csv_doneAt"))
COLUMNS = ("title", "list", "section", "start", "due", "minutes", "priority", "state", "tags", "who", "place", "url", "note", "doneAt", "workStart", "workEnd", "worked")
YES = re.compile(r"^(1|x|yes|true|oui|ja|wahr|vrai|completed|complete|done|termine|terminee|erledigt|abgeschlossen)$")
DAYS = {"sunday": "SU", "monday": "MO", "tuesday": "TU", "wednesday": "WE", "thursday": "TH", "friday": "FR", "saturday": "SA"}


def clean(value):
    return str("" if value is None else value).strip()


def moment(text, month_first=False):
    """« 2026-12-24T18:00:00Z », « 24/12/2026 18:00 », « 12/24/2026 6:00 PM » → our text, or "" """
    s = clean(text)
    m = re.fullmatch(r"(\d{4}-\d\d-\d\d)(?:[T ](\d\d):(\d\d)(?::\d\d(?:\.\d+)?)?(Z|[+-]\d\d:?\d\d)?)?", s)
    if m:
        try:
            if m[4]:
                if re.search(r"[T ]00:00:00(\.0+)?(Z|\+00:?00)$", s):   # midnight in London: a date, whatever the zone here
                    return m[1]
                iso = re.sub(r"\.\d+", "", s.replace(" ", "T")).replace("Z", "+00:00")
                return todo.stamp_of(datetime.fromisoformat(iso).astimezone().replace(tzinfo=None))
            datetime.strptime(m[1], "%Y-%m-%d")
        except ValueError:
            return ""
        return m[1] + (f"T{m[2]}:{m[3]}" if m[2] else "")
    m = re.fullmatch(r"(\d{1,2})[/.\- ](\d{1,2})[/.\- ](\d{4}|\d\d)(?:,?\s+(\d{1,2})[:h](\d\d)(?::\d\d)?\s*([ap]\.?m\.?)?)?", s, re.I)
    if not m:
        return ""
    d, o = int(m[1]), int(m[2])
    if month_first and o <= 31 and d <= 12 or o > 12:
        d, o = o, d
    hour = int(m[4] or 0)
    if m[6]:
        hour = hour % 12 + (12 if m[6].lower().startswith("p") else 0)
    try:
        at = datetime(2000 + int(m[3]) if len(m[3]) < 3 else int(m[3]), o, d, hour, int(m[5] or 0))
    except ValueError:
        return ""
    return at.strftime("%Y-%m-%dT%H:%M" if m[4] else "%Y-%m-%d")


def _task(title, **more):
    return {"title": title, "notes": "", "list": "", "section": "", "level": 0, "due": "", "start": "", "tags": [], "minutes": 0, "priority": 0, "done": False,
            "done_at": "", "repeat": "", "location": "", "url": "", **more}


# ---- tables -------------------------------------------------------------------------------------------------------------
def table(text):
    text = text.lstrip("\ufeff")
    head = text.split("\n", 1)[0]
    sep = max((",", ";", "\t"), key=head.count)
    csv.field_size_limit(MOST_BYTES)
    return [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=sep) if any(clean(x) for x in r)]


def from_csv(text, name, words, month_first=False):
    rows = table(text)
    if len(rows) < 2:
        return []
    head, at = [fold(x).strip() for x in rows[0]], {}
    for key, names in NAMES.items():
        i = next((j for j, x in enumerate(head) if x in names and j not in at.values()), -1)
        if i >= 0:
            at[key] = i
    for key, label in OWN:
        i = next((j for j, x in enumerate(head) if x == fold(words.say(label))), -1)
        if i >= 0 and key not in at:
            at[key] = i
    if "title" not in at:
        return None
    todoist = "type" in at and "content" in head

    def cell(row, i):
        return clean(row[i]) if 0 <= i < len(row) else ""

    def v(row, key):
        return cell(row, at.get(key, -1))
    language, unit = (head.index(x) if x in head else -1 for x in ("date_lang", "duration_unit"))
    month_first = month_first or any(re.match(r"\d{1,2}/(1[3-9]|2\d|3[01])/", v(r, "due")) for r in rows[1:])
    section, out = "", []
    for r in rows[1:]:
        kind, title = v(r, "type").lower(), v(r, "title")
        if kind == "section":
            section = title
            continue
        if kind == "note":
            if out and title:
                out[-1]["notes"] += ("\n\n" if out[-1]["notes"] else "") + title
            continue
        if kind and todoist and kind != "task" or not title:
            continue
        tags, rank = [g for g in re.split(r"[,;]\s*", v(r, "tags")) if g], fold(v(r, "priority"))
        level = int(v(r, "level")) if v(r, "level").isdigit() else 1
        o = _task(title, notes=v(r, "notes"), list=v(r, "list") or name, section=section if todoist else v(r, "section"), level=max(0, level - 1),
                  start=moment(v(r, "start"), month_first), tags=tags, done=bool(YES.match(fold(v(r, "done")))), location=v(r, "location"), url=v(r, "url"),
                  done_at=moment(v(r, "done_at"), month_first))
        if todoist:                              # « @tag » and « [text](address) » inside the title
            title = re.sub(r"(^|\s)@([\w-]+)", lambda m: tags.append(m[2]) or m[1], title)
            title = re.sub(r"\[([^\]]+)\]\((https?:[^)\s]+)\)", lambda m: o.update(url=o["url"] or m[2]) or m[1], title)
            o["title"] = re.sub(r"\s+", " ", re.sub(r"^\*\s+", "", title)).strip() or o["title"]
        due = v(r, "due")
        o["due"] = moment(due, month_first)
        if due and not o["due"]:                 # « every monday », « demain à 18 h »
            said = cell(r, language)[:2]
            x = parse("x " + due, said if said in ("fr", "de") else "en" if todoist else words.lang)
            o["due"], o["repeat"] = x["due"], x["repeat"]
            if x["repeat"] and not x["due"]:
                o["due"] = words.today
        o["priority"] = {"1": 1, "2": 5, "3": 9}.get(rank, 0) if todoist else 1 if re.match(r"high|haute|hoch|importante?|wichtig|urgent", rank) else \
            5 if re.match(r"medium|moyenne|mittel", rank) else 9 if re.match(r"low|basse|niedrig", rank) else int(rank) if re.fullmatch(r"\d", rank) else 0
        m = v(r, "minutes")
        if m:
            o["minutes"] = words.read_dur(m + (" h" if m.isdigit() and "day" in cell(r, unit) else ""))
        out.append(o)
    return out


# ---- JSON: Google Takeout, Microsoft To Do ------------------------------------------------------------------------------------
def _google(data, name):
    out = []
    for l in data.get("items") or []:
        items = [y for y in l.get("items") or [] if isinstance(y, dict)]
        ids, kids = {y.get("id") for y in items}, {}
        for y in items:
            kids.setdefault(y.get("parent") if y.get("parent") in ids else None, []).append(y)

        def go(y, level, seen):
            if y.get("id") in seen:
                return
            if y.get("title") and not y.get("deleted"):
                out.append(_task(clean(y["title"]), notes=clean(y.get("notes")), list=l.get("title") or name, level=level, due=moment(y.get("due")),
                                 done=y.get("status") == "completed", done_at=moment(y.get("completed")), url=((y.get("links") or [{}])[0] or {}).get("link") or ""))
            for z in sorted(kids.get(y.get("id"), []) if y.get("id") else [], key=lambda z: z.get("position") or ""):
                go(z, level + 1, seen | {y.get("id")})
        for y in sorted(kids.get(None, []), key=lambda y: y.get("position") or ""):
            go(y, 0, frozenset())
    return out


def _when(d):
    if isinstance(d, dict):
        d = d.get("dateTime") or d.get("DateTime")
    return moment(re.sub(r"T00:00:00$", "", re.sub(r"\.0+$", "", str(d)))) if d else ""


def _rule(r):
    p = (r or {}).get("pattern") if isinstance(r, dict) else None
    if not p:
        return ""
    kind = str(p.get("type") or "").lower()
    freq = "DAILY" if kind.startswith("daily") else "WEEKLY" if kind.startswith("weekly") else "MONTHLY" if "monthly" in kind else "YEARLY" if "yearly" in kind else ""
    if not freq:
        return ""
    days = [DAYS[d.lower()] for d in p.get("daysOfWeek") or [] if str(d).lower() in DAYS] if freq == "WEEKLY" else []
    return f"FREQ={freq}" + (f";INTERVAL={int(p['interval'])}" if int(p.get("interval") or 1) > 1 else "") + (f";BYDAY={','.join(days)}" if days else "")


def from_json(text, name):
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if isinstance(data, dict) and data.get("kind") == "tasks#taskLists":
        return _google(data, name)
    lists = data if isinstance(data, list) else next((data[k] for k in ("lists", "value", "taskLists") if isinstance(data.get(k), list)), None) if isinstance(data, dict) else None
    if lists is None:
        return None
    out = []

    def one(y, l):
        title = clean(y.get("title") or y.get("subject"))
        if not title:
            return
        body = y.get("body")
        notes = clean(body.get("content") if isinstance(body, dict) else body or y.get("notes") or y.get("note"))
        out.append(_task(title, notes=notes, list=l or name, due=_when(y.get("dueDateTime") or y.get("due")), start=_when(y.get("startDateTime")),
                         tags=[str(g) for g in y.get("categories") or y.get("tags") or []], priority=1 if y.get("importance") == "high" else 0,
                         done=y.get("status") == "completed" or y.get("completed") is True, done_at=_when(y.get("completedDateTime")), repeat=_rule(y.get("recurrence"))))
        for z in y.get("checklistItems") or y.get("subtasks") or []:
            step = clean(z.get("displayName") or z.get("title"))
            if step:
                out.append(_task(step, list=l or name, level=1, done=bool(z.get("isChecked") or z.get("completed"))))
    for l in lists:
        if not isinstance(l, dict):
            continue
        inside = l.get("tasks") if isinstance(l.get("tasks"), list) else l.get("items")
        if isinstance(inside, list):
            for y in inside:
                if isinstance(y, dict):
                    one(y, l.get("displayName") or l.get("title") or l.get("name"))
        else:
            one(l, "")
    return out


# ---- .ics: each task kept whole (reminders, repeating, what we do not show) -----------------------------------------------------------
def from_ics(text, name, words):
    found = [(ics, todo.index(ics)) for ics in todo.cut(text) if not re.search(r"^RECURRENCE-ID", ics, re.M | re.I)]
    found = [x for x in found if x[1]]
    title = re.search(r"^X-WR-CALNAME[^:\r\n]*:(.+)$", text, re.M | re.I)
    by, kids, seen, out = {t["uid"]: 1 for _, t in found}, {}, set(), []
    for x in found:
        p = x[1].get("parent")
        if p and p in by and p != x[1]["uid"]:
            kids.setdefault(p, []).append(x)

    def go(x, level):
        t = x[1]
        if t["uid"] in seen:
            return
        seen.add(t["uid"])
        out.append(_task(t.get("title") or words.say("untitled"), ics=x[0], uid=t["uid"], list=clean(title and title[1]) or name, level=level, done=bool(t.get("closed")),
                         due=t.get("deadline") or ""))
        for k in kids.get(t["uid"], []):
            go(k, level + 1)
    for x in found:
        if x[1].get("parent") not in by:
            go(x, 0)
    for x in found:                              # a loop of parents: still brought in
        go(x, 0)
    return out


def from_text(text, name, words, month_first=False):
    out = []
    for line in text.splitlines():
        if line.strip():
            x = parse(re.sub(r"^\s*(?:[-*+•]\s+)?(?:\[[ xX]\]\s*)?", "", line), words.lang, month_first=month_first)
            out.append(_task(x["title"], list=name, due=x["due"], tags=x["tags"], priority=x["priority"], minutes=x["minutes"], repeat=x["repeat"],
                             done=bool(re.search(r"\[[xX]\]", line))))
    return out


# ---- a file -------------------------------------------------------------------------------------------------------------------------------
def base(path):
    """The name of the list a file makes."""
    name = re.sub(r"\.[^.]+$", "", re.split(r"[\\/]", str(path))[-1])
    return re.sub(r"\s*\[\d+\]$", "", name).replace("_", " ").strip()


def _decode(data):
    for coding in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8", "cp1252"):
        try:
            return data.decode(coding)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def _parts(name, data):
    if not name.lower().endswith(".zip"):
        return [(name, _decode(data))]
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for i in z.infolist()[:MOST_FILES]:
            if i.filename.lower().endswith(KINDS) and i.file_size <= MOST_BYTES:
                with z.open(i) as f:             # never more than announced
                    out.append((i.filename, _decode(f.read(MOST_BYTES))))
    return out


def read(files, words, month_first=False):
    """files: [(name, bytes)] → (tasks, the names of those not understood)"""
    out, bad = [], []
    for name, data in files:
        ok = False
        try:
            parts = _parts(name, data)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError):
            parts = []
        for part, text in parts:
            found = None
            if re.search("BEGIN:VCALENDAR", text[:4000], re.I):
                found = from_ics(text, base(part), words)
            elif re.match(r"\ufeff?\s*[\[{]", text) and not part.lower().endswith((".csv", ".txt")):
                found = from_json(text.lstrip("\ufeff"), base(part))
            elif part.lower().endswith(".csv") or not part.lower().endswith(".txt") and re.match(r"[^\n]*[,;\t][^\n]*\n", text):
                found = from_csv(text, base(part), words, month_first)
            elif part.lower().endswith(".txt"):
                found = from_text(text, base(part), words, month_first)
            if found is not None:
                ok = True
                out += found
        if not ok:
            bad.append(name)
    return [x for x in out if x["title"]], bad


# ---- ours, for elsewhere ------------------------------------------------------------------------------------------------------------------------
def safe_name(name):
    return re.sub(r'[\\/:*?"<>|]', " ", str(name)).strip() or "tasks"


def to_csv(tasks, list_name, words):
    """tasks: the index rows; list_name(href)."""
    def cell(v):
        v = str("" if v is None else v)
        if v[:1] in ("=", "+", "-", "@"):        # a spreadsheet would run it
            v = "'" + v
        return '"' + v.replace('"', '""') + '"' if re.search(r'[";\n,]', v) else v

    def day(v):
        return (v or "").replace("T", " ")
    lines = [[words.say("csv_" + c) for c in COLUMNS]]
    for t in tasks:
        state = "stCancelled" if t.get("cancelled") else "stDone" if t.get("done") else "stNow" if t.get("status") == "IN-PROCESS" else "stTodo"
        real = todo.real(t) if t.get("work") else None
        lines.append([t.get("title"), list_name(t["list"]), t.get("section"), day(t.get("start")), day(t.get("deadline")), t.get("minutes") or "", t.get("priority") or "",
                      words.say(state), ", ".join(t.get("tags") or []), t.get("who_name") or t.get("who"), t.get("location"), t.get("url"), t.get("notes"),
                      day(todo.stamp_of(datetime.fromtimestamp(t["done_ts"]))) if t.get("done_ts") else "",
                      *([day(real[0]), day(real[1]), todo.spent_minutes(t)] if real else ["", "", ""])])
    return "\ufeff" + "\r\n".join(",".join(cell(c) for c in line) for line in lines) + "\r\n"
