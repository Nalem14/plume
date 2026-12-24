"""The first date of a line (« jeudi 7 janvier à 9 h », « demain », « 12/01 à 14:30 »), found here, without any AI, in the
three languages. The same forms, the same answers and the same fingerprint of a line as the margin of Notes in the
cloud (nextcloud/apps/orneos_notes/js/carnet-margin.js › Carnet.dates): a date put aside in one is put aside in the
other. Change both together (os/tests/notes/coretest.py compares them case by case).
"""
import re
import unicodedata
from datetime import datetime, timedelta
from functools import lru_cache

MONTHS = [["janvier", "janv", "january", "jan", "januar", "jänner"], ["fevrier", "fevr", "february", "feb", "februar"],
          ["mars", "march", "mar", "marz", "maerz"], ["avril", "avr", "april", "apr"], ["mai", "may"],
          ["juin", "june", "jun", "juni"], ["juillet", "juil", "july", "jul", "juli"], ["aout", "august", "aug"],
          ["septembre", "sept", "september", "sep"], ["octobre", "oct", "october", "oktober", "okt"],
          ["novembre", "nov", "november"], ["decembre", "dec", "december", "dezember", "dez"]]
DAYS = [["dimanche", "sunday", "sonntag"], ["lundi", "monday", "montag"], ["mardi", "tuesday", "dienstag"],
        ["mercredi", "wednesday", "mittwoch"], ["jeudi", "thursday", "donnerstag"], ["vendredi", "friday", "freitag"],
        ["samedi", "saturday", "samstag"]]                       # 0 = Sunday, as in JavaScript
MO = "|".join(sorted(sum(MONTHS, []), key=len, reverse=True))
DA = "|".join(sum(DAYS, []))
TIME = (r"(?:\s*,?\s*(?:a|at|um|vers|gegen|around)?\s*(\d{1,2})\s*(?:h|:|uhr|am\b|pm\b)\s*(\d{2})?"
        r"(?:\s*(am|pm)\b)?(?:\s*uhr)?)?")


def _index(sets, word):
    return next((i for i, s in enumerate(sets) if word in s), -1)


def _time(day, hh, mm=None, half=None):
    """(datetime, all day)"""
    if not hh:
        return day, True
    hour = int(hh)
    if half == "pm" and hour < 12:
        hour += 12
    if half == "am" and hour == 12:
        hour = 0
    if hour > 23 or int(mm or 0) > 59:
        return day, True
    return day.replace(hour=hour, minute=int(mm or 0)), False


def _ymd(now, year, month, day, hh, mm, half):
    if not 0 <= month <= 11 or not 1 <= day <= 31:
        return None
    try:
        d = datetime(year or now.year, month + 1, day)
        if not year and _midnight(now) - d > timedelta(days=120):
            d = datetime(now.year + 1, month + 1, day)           # « 7 janvier », written in December
    except ValueError:
        return None
    return _time(d, hh, mm, half)


def _midnight(d):
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def _slashed(m, now, _lang):
    before = (m.string[:m.start()].strip().split(" ") or [""])[-1]
    if not m[3] and not re.fullmatch(r"(le|au|du|the|on|am|bis|avant|by|vor)?", before):
        return None
    year = 0 if not m[3] else 2000 + int(m[3]) if int(m[3]) < 100 else int(m[3])
    return _ymd(now, year, int(m[2]) - 1, int(m[1]), m[4], m[5], m[6])


def _day_number(m, now, _lang):
    for i in range(62):
        d = _midnight(now) + timedelta(days=i)
        if d.day == int(m[2]) and (d.weekday() + 1) % 7 == _index(DAYS, m[1]):
            return _time(d, m[3], m[4], m[5])
    return None


def _weekday(m, now, _lang):
    ahead = (_index(DAYS, m[1]) - (now.weekday() + 1) % 7 + 7) % 7 or 7
    return _time(_midnight(now) + timedelta(days=ahead), m[2], m[3], m[4])


def _relative(m, now, _lang):
    d = _midnight(now) + timedelta(days=2 if re.match(r"apres|day|uber", m[1]) else 1)
    if m[3]:
        return _time(d, m[3], m[4], m[5])
    return _time(d, {"matin": 9, "morning": 9, "midi": 12}.get(m[2], 19), "00") if m[2] else _time(d, None)


FORMS = [
    (re.compile(rf"(?:\b({DA})\s*,?\s*(?:le |the |den |dem )?)?\b(\d{{1,2}})(?:er|st|nd|rd|th|\.)?\s+(?:of )?({MO})\b\.?"
                rf"(?:\s+(\d{{4}}))?" + TIME, re.A),
     lambda m, now, lang: _ymd(now, int(m[4] or 0), _index(MONTHS, m[3]), int(m[2]), m[5], m[6], m[7]), False),
    (re.compile(rf"\b({MO})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:\s*,?\s*(\d{{4}}))?" + TIME, re.A),
     lambda m, now, lang: _ymd(now, int(m[3] or 0), _index(MONTHS, m[1]), int(m[2]), m[4], m[5], m[6])
     if lang == "en" else None, False),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b" + TIME, re.A),
     lambda m, now, lang: _ymd(now, int(m[1]), int(m[2]) - 1, int(m[3]), m[4], m[5], m[6]), False),
    (re.compile(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{4}|\d{2}))?(?![\d/.%€$])" + TIME, re.A), _slashed, False),
    (re.compile(rf"\b({DA})\s+(\d{{1,2}})(?:er|th|\.)?\b(?!\s*(?:h|:|uhr|am\b|pm\b))" + TIME, re.A), _day_number, False),
    (re.compile(rf"\b({DA})\b(?:\s+(?:prochain|next|nachste))?" + TIME, re.A), _weekday, True),
    (re.compile(r"\b(apres-demain|day after tomorrow|ubermorgen|demain|tomorrow|morgen(?! fruh))\b"
                r"(?:\s+(matin|midi|soir|morning|evening|abend))?" + TIME, re.A), _relative, False),
]


@lru_cache(maxsize=8192)
def _flat(text):
    """Lower case, no accent, letter for letter: a place found here is the same place in the text"""
    out = []
    for c in text:
        f = "".join(x for x in unicodedata.normalize("NFD", c) if not "\u0300" <= x <= "\u036f").lower()
        out.append(f if len(f) == 1 else c.lower() if len(c.lower()) == 1 else c)
    return "".join(out).replace("\u00a0", " ").replace("\u202f", " ")


def find(text, now=None, lang="fr"):
    """{at (datetime), all_day, start, end, weak} or None; weak: a week day alone (« vendredi »)"""
    now = now or datetime.now()
    flat = _flat(text)
    for pattern, get, weak in FORMS:
        m = pattern.search(flat)
        found = m and get(m, now, lang)
        if not found:
            continue
        at, all_day = found
        if not all_day and re.search(r"\d\s*pm\b", m[0]) and at.hour < 12:
            at = at.replace(hour=at.hour + 12)
        if at < _midnight(now):
            return None
        return {"at": at, "all_day": all_day, "start": m.start(), "end": m.start() + len(re.sub(r"[\s,]+$", "", m[0])),
                "weak": weak and all_day}
    return None


def without(text, found):
    """The line without its date: « Commander les charnières avant mardi 29 » → « Commander les charnières »"""
    if not found:
        return text
    head = re.sub(r"[\s,(]*(?:avant|pour|d[’']ici|le|du|au|dès|by|before|on|until|bis|vor|am|zum)?\s*(?:le|the|den|dem)?\s*$",
                  "", text[:found["start"]], flags=re.I)
    out = re.sub(r"\s+", " ", head + " " + text[found["end"]:])
    return re.sub(r"^[\s,.;:)]+|\s*[,.;:]\s*$", "", out).strip() or text


def key(text):
    """The fingerprint of a line put aside, the same as the web's: 32-bit arithmetic on UTF-16 units, base 36"""
    raw = text.encode("utf-16-le", "surrogatepass")
    a = 5381
    for i in range(len(raw) - 2, -1, -2):
        a = (a * 33) & 0xffffffff
        a ^= raw[i] | raw[i + 1] << 8
    out, digits = "", "0123456789abcdefghijklmnopqrstuvwxyz"
    while True:
        a, r = divmod(a, 36)
        out = digits[r] + out
        if not a:
            return out
