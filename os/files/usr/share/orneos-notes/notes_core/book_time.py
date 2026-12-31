"""The time of a book: js/livre-time.js in Python (os/tests/notes/booktwin.py compares them). What a date says, the scenes in the order of the
facts, the periods and their marks; what the calendar says (the day of the week named in the text, a holiday, someone there before being
born); ages. Days are counted from 1970, as the web does; years before Christ do not exist here either."""
import math
from functools import lru_cache
from datetime import date as _date

from notes_core import book_md as md, book_model as M, book_text as T
from notes_core.book_js import rx, show, trim
from notes_core.book_strings import STRINGS

LANG = 0                             # 0 French, 1 English, 2 German: the language of the window
_EPOCH = _date(1970, 1, 1).toordinal()
MONTHS = (("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"),
          ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
          ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"))
SHORT = (("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."),
         ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec"),
         ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."))
ALONE = SHORT[:2] + (("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),)
DAYS = {"fr": ("dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"),
        "en": ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
        "de": ("Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag")}


def t(key, **values):
    """A text of the book in the language of the window (texts written from the web's by tools/book-share.js)"""
    s = STRINGS[key][LANG]
    for k, v in values.items():
        s = s.replace("{" + k + "}", show(v))
    return s


def tn(key, n, /, **values):
    """« 1 scène », « 3 scènes »"""
    one = n < 2 if LANG == 0 else n == 1
    return t(key + ("_one" if one else "_other"), **(values or {"n": n}))


def cap(s):
    return s[:1].upper() + s[1:]


def nb(n):
    """« 12 345 », as the language writes it"""
    return f"{math.floor(float(n) + .5):,}".replace(",", ("\u202f", ",", ".")[LANG])


def utc(y, m, d):
    """Days since 1970; a month or a day too many goes on in the next ones"""
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    if y < 1:                                       # beyond what Python's calendar knows: 400 years are always as long
        k = (400 - y) // 400
        return utc(y + 400 * k, m, d) - 146097 * k
    if y > 9999:
        k = (y - 9999 + 399) // 400
        return utc(y - 400 * k, m, d) + 146097 * k
    return _date(y, m, 1).toordinal() - _EPOCH + d - 1


def day(n):
    """(year, month, day, day of the week from Sunday) of so many days since 1970"""
    k, ordinal = 0, n + _EPOCH
    while ordinal < 1:
        ordinal += 146097
        k -= 1
    while ordinal > 3652059:
        ordinal -= 146097
        k += 1
    x = _date.fromordinal(ordinal)
    return x.year + 400 * k, x.month, x.day, (n + 4) % 7


class When:
    """What a date says: from_ and to in days; y, m, d; time in minutes (-1: none); own: a count of days without a calendar (« jour 12 »)"""
    __slots__ = ("from_", "to", "y", "m", "d", "time", "own")

    def __init__(self, from_, to, y=0, m=0, d=0, time=-1, own=False):
        self.from_, self.to, self.y, self.m, self.d, self.time, self.own = from_, to, y, m, d, time, own

    @property
    def mid(self):
        return (self.from_ + self.to) / 2 + (self.time / 1440 if self.time >= 0 else 0)


_ISO = rx(r"^(\d{1,4})(?:-(\d\d)(?:-(\d\d))?)?(?:[T ](\d\d):(\d\d))?$")
_OWN = rx(r"^(?:jour|j|day|d|tag|t)\.?\s*(-?\d{1,5})(?:\s*,?\s*(\d\d?)[:h](\d\d)?)?$", "i")


def read(s):
    """None when it only has words"""
    s = trim("" if s is None else show(s))
    m = _ISO.match(s)
    if m and len(m[1]) == 4:
        y, mo, d = int(m[1]), int(m[2] or 0), int(m[3] or 0)
        if mo > 12 or d and (mo < 1 or day(utc(y, mo, d))[2] != d):
            return None
        return When(utc(y, mo or 1, d or 1), utc(y, mo, d) if d else utc(y, mo + 1, 1) - 1 if mo else utc(y, 12, 31), y, mo, d,
                    int(m[4]) * 60 + int(m[5]) if m[4] else -1)
    m = _OWN.match(s)
    if not m:
        return None
    return When(int(m[1]), int(m[1]), d=int(m[1]), time=int(m[2]) * 60 + int(m[3] or 0) if m[2] else -1, own=True)


class Dated:
    __slots__ = ("scene", "when", "at")

    def __init__(self, scene, when, at):
        self.scene, self.when, self.at = scene, when, at


def order(scenes):
    """(dated in the order of the facts, dated in the order of reading, without a date)"""
    dated, none = [], []
    for i, s in enumerate(scenes):
        if s.note is None:
            continue
        w = read(s.note.data.get("date"))
        if w:
            dated.append(Dated(s, w, i))
        else:
            none.append(s)
    return sorted(dated, key=lambda x: (x.when.own, x.when.mid, x.at)), dated, none


class Period:
    __slots__ = ("from_", "to", "own", "list")

    def __init__(self, from_, to, own):
        self.from_, self.to, self.own, self.list = from_, to, own, []


def periods(dated):
    """The facts cut where nothing happens for long"""
    out = []
    for own in (False, True):
        ls = [x for x in dated if x.when.own == own]
        if not ls:
            continue
        gaps, end, cuts = [], ls[0].when.to, set()
        for i, x in enumerate(ls):
            if i:
                gaps.append((x.when.from_ - end, i))
            end = max(end, x.when.to)
        span = end - ls[0].when.from_
        for gap, i in sorted(gaps, key=lambda g: -g[0])[:7]:
            if not (gap > 120 and gap > span * .35):
                break
            cuts.add(i)
            span -= gap
        for i, x in enumerate(ls):
            if not i or i in cuts:
                out.append(Period(x.when.from_, x.when.to, own))
            p = out[-1]
            p.to = max(p.to, x.when.to)
            p.list.append(x)
    return out


def say_day_month(n):
    _y, m, d, _w = day(n)
    return f"{d}{'.' if LANG == 2 else ''} {SHORT[LANG][m - 1]}"


def weekday(n):
    return DAYS[("fr", "en", "de")[LANG]][day(n)[3]]


def say_full(n):
    """« dimanche 15 août 1976 »"""
    y, m, d, _w = day(n)
    return f"{weekday(n)}{',' if LANG == 2 else ''} {d}{'.' if LANG == 2 else ''} {MONTHS[LANG][m - 1]} {y}"


def ticks(p, n):
    """The marks of a period: [(day, label)], at most n of them"""
    span, out = p.to - p.from_, []

    def first(steps, size):
        return next((s for s in steps if size / s <= n), None)
    if p.own:
        step = first((1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000, 20000), span)
        x = math.ceil(p.from_ / step) * step
        while x <= p.to:
            out.append((x, t("dayN", n=x)))
            x += step
        return out
    ay, am, _d, _w = day(p.from_)
    by, bm, _d, _w = day(p.to)
    months = (by - ay) * 12 + bm - am
    if span <= 45:
        step = first((1, 2, 3, 7, 14, 21), span) or 21
        return [(x, say_day_month(x)) for x in range(p.from_, p.to + 1, step)]
    if months <= n * 6:
        step = first((1, 2, 3, 6), months) or 6
        for k in range(months + 1):
            y = ay * 12 + am - 1 + k
            if y % step:
                continue
            x = utc(y // 12, y % 12 + 1, 1)
            if x >= p.from_:
                out.append((x, ALONE[LANG][y % 12]))
        if out:
            return out
    step = first((1, 2, 5, 10, 20, 25, 50, 100, 250, 500, 1000), span / 365)
    y = math.ceil(ay / step) * step
    while utc(y, 1, 1) <= p.to:
        if utc(y, 1, 1) >= p.from_:
            out.append((utc(y, 1, 1), str(y)))
        y += step
    return out


def years(p):
    if p.own:
        return t("dayN", n=p.from_) if p.from_ == p.to else t("daysTo", a=p.from_, b=p.to)
    a, b = day(p.from_)[0], day(p.to)[0]
    return str(a) if a == b else f"{a}-{b}"


# ---- the calendar --------------------------------------------------------------------------------------------------------
# not that day itself: every Monday, next Monday, « lundi dernier »
_AROUND = {
    "fr": (rx(r"(?:chaque|le|les|du|un|des|jusqu[’']à|avant|après|depuis|dès|pour)\s+$", "i"), rx(r"^\s*(?:dernier|prochain|suivant|précédent|passé|d[’']avant|d[’']après|en huit)", "i")),
    "en": (rx(r"(?:every|each|last|next|by|until|before|after|since|on|a)\s+$", "i"), rx(r"^(?:s\b|\s+(?:before|after|next|last))", "i")),
    "de": (rx(r"(?:jeden?|letzten?|nächsten?|kommenden?|vorigen?|bis|vor|nach|seit|am|einen?)\s+$", "i"), rx(r"^s\b", "i"))}
_SPOKEN = rx(r"^\s*[—–-]")
_SAID = rx(r"«[^»]*»|“[^”]*”|„[^“”]*[“”]|»[^«\n]*«")


@lru_cache(maxsize=4000)
def weekdays(text, lang):
    """The days of the week the telling names, dialogues left aside: [(word, 0 to 6)]"""
    names = DAYS.get(lang)
    if not names:
        return []
    prose = _SAID.sub(" ", "\n".join(md.plain(x) for x in str(text).split("\n") if not _SPOKEN.search(x)))
    low, seen, out, around = prose.lower(), set(), [], _AROUND[lang]
    for i, w in enumerate(names + (("Sonnabend",) if lang == "de" else ())):
        if w.lower() not in low:
            continue
        for m in rx(r"(?<![\p{L}])" + w + r"(?![\p{L}])", "i" if lang == "fr" else "").finditer(prose):
            if around[0].search(prose[max(0, m.start() - 14):m.start()]) or around[1].search(prose[m.start() + len(w):m.start() + len(w) + 14]):
                continue
            if i % 7 not in seen:
                seen.add(i % 7)
                out.append((m.start(), m[0], 6 if i == 7 else i))
            break
    return [(word, d) for _at, word, d in sorted(out, key=lambda x: x[0])]


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e, g = b // 4, b % 4, (8 * b + 13) // 25
    h, i, k = (19 * a + b - d - g + 15) % 30, c // 4, c % 4
    x = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * x) // 451
    n = h + x - 7 * m + 114
    return utc(y, n // 31, n % 31 + 1)


def holiday(w, lang):
    """A day off in the country of this language (France, Germany): what is closed in the scene"""
    if not w or not w.d or w.own or w.y < 1920:
        return False
    k, p = w.m * 100 + w.d, w.from_ - easter(w.y)
    if lang == "fr":
        return k in (101, 501, 714, 815, 1101, 1111, 1225) or k == 508 and (w.y >= 1982 or 1953 <= w.y < 1960) or p in (1, 39, 50)
    return lang == "de" and (k in (101, 501, 1225, 1226) or k == 1003 and w.y >= 1990 or p in (-2, 1, 39, 50))


def age(born, n):
    """Age in years on that day; None when it is not known"""
    b = read(born)
    if not b or b.own:
        return None
    y, m, d, _w = day(n)
    a = y - b.y
    return a - 1 if b.d and m * 100 + d < b.m * 100 + b.d else a


def say(s):
    """« 15 août 1976 », from what a card says: a date, a month, a year, or words (L.day)"""
    s = show(s) if s not in (None, "") else ""
    m = rx(r"^(\d{4})-(\d\d)(?:-(\d\d))?(?:[T ](\d\d:\d\d))?$").match(s)
    if not m:
        return s
    y, (_y, mo, d, _w) = int(m[1]), day(utc(2000, int(m[2]), int(m[3] or 1)))       # « 1976-02-30 »: the first of March
    text = f"{d}{'.' if LANG == 2 else ''} {SHORT[LANG][mo - 1]} {y}" if m[3] else f"{MONTHS[LANG][mo - 1]} {y}"
    return text + (", " + m[4] if m[4] else "")


_NAMES = (("janv", "jan"), ("fev", "feb"), ("mars", "mar"), ("avr", "apr"), ("mai", "may"), ("juin", "jun"), ("juil", "jul"), ("aou", "aug"), ("sep",),
          ("oct", "okt"), ("nov",), ("dec", "dez"))


def read_day(s):
    """« 15 août 1976 », « août 1976 », « 15/08/1976 », « 1976 »: as it is sorted; other words stay as they are (L.readDay)"""
    s = trim(str(s or ""))
    if not s or rx(r"^\d{4}(-\d\d){0,2}$").match(s):
        return s
    m = rx(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$").match(s)
    if m:
        return f"{m[3]}-{m[2]:0>2}-{m[1]:0>2}"
    m = rx(r"^(?:\p{L}+\.?,?\s+)?(?:(\d{1,2})(?:er|st|nd|rd|th|\.)?\s+)?(\p{L}+)\.?,?\s+(?:(\d{1,2})(?:st|nd|rd|th)?,\s*)?(\d{4})$").match(s)
    if m:
        w, k = fold(m[2]), -1
        for i, names in enumerate(_NAMES):
            if any(w.startswith(x) for x in names):
                k = i
        if k >= 0:
            d = m[1] or m[3]
            return f"{m[4]}-{k + 1:02d}" + (f"-{d:0>2}" if d else "")
    return s


def fold(s):
    """C.fold: lower case, without the accents"""
    import unicodedata
    s = str(s or "")
    if s.isascii():
        return s.lower()
    return "".join(c for c in unicodedata.normalize("NFD", s) if not "\u0300" <= c <= "\u036f").lower()


def lang_index(code):
    return {"fr": 0, "en": 1, "de": 2}.get(str(code)[:2], 1)


def set_language(code):
    """The language of the window: its texts, its numbers, its dates, and what a book that says none is written in"""
    global LANG
    LANG = lang_index(code)
    T.LANG = ("fr", "en", "de")[LANG]


class Check:
    __slots__ = ("id", "scene", "text", "find")

    def __init__(self, id, scene, text, find):
        self.id, self.scene, self.text, self.find = id, scene, text, find


def checks(K):
    """What does not agree, each with its own id: what the writer has said to be as wanted (« fine » in the card of the scene) is left out"""
    out, lang, who = [], T.lang(K.data()), {}
    for x in K.cards("person"):
        d = x.data
        who[d.get("key")] = (x.title, read(d.get("born")), read(d.get("died")))
    for s in M.scenes(K.read()):
        n = s.note
        w = n is not None and read(n.data.get("date"))
        if not w or w.own:
            continue
        d, fine = n.data, M.as_list(n.data.get("fine"))

        def add(id_, text, find=None):
            if id_ not in fine:
                out.append(Check(id_, s, text, find))
        if w.d:
            named = weekdays(n.text, lang)
            if named and not any(x[1] == day(w.from_)[3] for x in named):
                add("weekday", t("ckWeekday", d=cap(say_full(w.from_)), w=named[0][0]), named[0][0])
        seen = []
        for k in [M.ref_key(r) for r in [d.get("pov"), *M.as_list(d.get("who"))] if r]:
            if k in seen or k not in who:
                continue
            seen.append(k)
            name, born, died = who[k]
            if born and not born.own and w.to < born.from_:
                add("born-" + k, t("ckBorn", n=name, d=say(d.get("date"))))
            if died and not died.own and w.from_ > died.to:
                add("died-" + k, t("ckDied", n=name, d=say(d.get("date"))))
    return out
