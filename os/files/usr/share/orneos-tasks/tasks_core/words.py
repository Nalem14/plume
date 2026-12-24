"""What Tâches says: the texts of the web app (webwords.py, generated), a date, a length, a reminder and a repeat in words.
The same sentences as nextcloud/apps/orneos_tasks/js/{tasks-core,tasks-card,tasks-windows}.js. Pure Python, no Qt."""
import re
from datetime import date, datetime

from tasks_core import todo
from tasks_core.book import gap, hm, minutes_of
from tasks_core.webwords import WORDS

NB = "\u00a0"
LANGS = ("fr", "en", "de")
WEEK = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
MONTHS = {
    "fr": "janvier,février,mars,avril,mai,juin,juillet,août,septembre,octobre,novembre,décembre",
    "en": "January,February,March,April,May,June,July,August,September,October,November,December",
    "de": "Januar,Februar,März,April,Mai,Juni,Juli,August,September,Oktober,November,Dezember"}
SHORT = {
    "fr": "janv.,févr.,mars,avr.,mai,juin,juil.,août,sept.,oct.,nov.,déc.",
    "en": "Jan,Feb,Mar,Apr,May,Jun,Jul,Aug,Sep,Oct,Nov,Dec",
    "de": "Jan.,Feb.,März,Apr.,Mai,Juni,Juli,Aug.,Sept.,Okt.,Nov.,Dez."}
DAYS = {
    "fr": "lundi,mardi,mercredi,jeudi,vendredi,samedi,dimanche",
    "en": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday",
    "de": "Montag,Dienstag,Mittwoch,Donnerstag,Freitag,Samstag,Sonntag"}
DAYS_SHORT = {"fr": "lun.,mar.,mer.,jeu.,ven.,sam.,dim.", "en": "Mon,Tue,Wed,Thu,Fri,Sat,Sun", "de": "Mo,Di,Mi,Do,Fr,Sa,So"}
# « On the » of a monthly repeat: any day, a working day, a day of the weekend
SETS = {"ANY": WEEK, "WORK": WEEK[:5], "WEND": WEEK[5:]}


def level(priority):
    """0, 1 (high: 1 to 4), 5 or 9 (low: 6 to 9)."""
    p = int(priority or 0)
    return 0 if p <= 0 else 1 if p < 5 else 5 if p == 5 else 9


def cap(text):
    return text[:1].upper() + text[1:]


def ints(value):
    return [int(v) for v in str(value or "").split(",") if re.fullmatch(r"-?\d+", v.strip()) and int(v)]


def set_of(days):
    """« MO,TU,WE,TH,FR » → WORK; one day → itself; anything else → ""."""
    days = [d for d in WEEK if d in days]
    return days[0] if len(days) == 1 else next((k for k, v in SETS.items() if list(v) == days), "")


def nth_rule(parts):
    """The rank and the day of a rule (« 2TU », or « TU » and BYSETPOS=2), None when these two say it badly."""
    days = [d for d in (parts.get("BYDAY") or "").split(",") if d]
    m = re.fullmatch(r"([+-]?\d+)([A-Z]{2})", days[0]) if len(days) == 1 else None
    pos = int(m.group(1)) if m else int(parts["BYSETPOS"]) if re.fullmatch(r"[+-]?\d+", parts.get("BYSETPOS") or "") else 0
    on = m.group(2) if m else set_of(days) if days and all(d in WEEK for d in days) else ""
    good = on and (not m or not parts.get("BYSETPOS")) and not parts.get("BYMONTHDAY") and pos in (1, 2, 3, 4, 5, -1, -2)
    return (pos, on) if good else None


def nth_of(day):
    """Its rank in its month: the 2nd Tuesday."""
    return -(-int(day[8:10]) // 7)


def last_of(day):
    from tasks_core.book import plus
    return plus(day, 7)[5:7] != day[5:7]


class Words:
    def __init__(self, lang="fr", today=None):
        self.lang = lang if lang in LANGS else "en"
        self._i = LANGS.index(self.lang)
        self._today = today                        # the tests' own day

    @property
    def today(self):
        return self._today or date.today().isoformat()

    def table(self):
        return {k: v[self._i] for k, v in WORDS.items()}

    def say(self, key, **values):
        text = WORDS[key][self._i]
        for k, v in values.items():
            text = text.replace("{" + k + "}", str(v))
        return text

    def one(self, n):
        return abs(n) < 2 if self.lang == "fr" else n == 1

    def count(self, key, n, **values):
        return self.say(key + ("_one" if self.one(n) else "_other"), n=n, **values)

    def both(self, items):
        """« a, b et c »."""
        items = [str(i) for i in items]
        last = {"fr": " et ", "en": ", and " if len(items) > 2 else " and ", "de": " und "}[self.lang]
        return ", ".join(items[:-1]) + last + items[-1] if len(items) > 1 else "".join(items)

    # ---- dates -----------------------------------------------------------------------------------------------------
    def weekday(self, day, short=False):
        i = date.fromisoformat(day[:10]).weekday() if "-" in day else WEEK.index(day)
        return (DAYS_SHORT if short else DAYS)[self.lang].split(",")[i]

    def month(self, m, short=False):
        return (SHORT if short else MONTHS)[self.lang].split(",")[m - 1]

    def date(self, day, short=False, year=False, weekday=False):
        """« 25 décembre 2026 », « mardi 25 décembre »."""
        d = date.fromisoformat(day[:10])
        m = self.month(d.month, short)
        text = f"{m} {d.day}" if self.lang == "en" else f"{d.day}. {m}" if self.lang == "de" else f"{d.day} {m}"
        if year:
            text += f", {d.year}" if self.lang == "en" else f" {d.year}"
        if weekday:
            text = f"{self.weekday(day, short)}{',' if self.lang != 'fr' else ''} {text}"
        return text

    def day(self, day, low=False):
        """« Aujourd’hui », « Demain », « Hier », « Vendredi 25 », « 8 janvier »."""
        if not day:
            return self.say("noDateLow" if low else "noDate")
        n = gap(self.today, day)
        if -1 <= n <= 1:
            x = self.say(("yesterday", "today", "tomorrow")[n + 1])
            return x[:1].lower() + x[1:] if low else x
        if 1 < n < 7:
            x = f"{self.weekday(day)}{',' if self.lang == 'de' else ''} {int(day[8:10])}{'.' if self.lang == 'de' else ''}"
        else:
            x = self.date(day, year=not (day[:4] == self.today[:4] or 0 < n < 90))
        return x if low else cap(x)

    @staticmethod
    def clock(value):
        """« 9:05 » from a moment, "" from a day."""
        return hm(minutes_of(value)) if todo.timed(value or "") else ""

    def moment(self, value, low=False):
        """« Demain à 18:00 »."""
        if value and todo.timed(value):
            return self.say("dayAt", d=self.day(value[:10], low), t=self.clock(value))
        return self.day(value, low)

    def stamp(self, ts, low=False):
        return self.moment(datetime.fromtimestamp(ts).strftime("%Y-%m-%dT%H:%M"), low)

    def ago(self, ts):
        n = gap(datetime.fromtimestamp(ts).date().isoformat(), self.today)
        return self.say("today").lower() if n <= 0 else self.say("yesterday").lower() if n == 1 else self.say("daysAgo", n=n)

    @staticmethod
    def dur(minutes):
        m = int(minutes)
        return f"{m}{NB}min" if m < 60 else f"{m // 60}{NB}h" + (f"{NB}{m % 60:02d}" if m % 60 else "")

    def read_dur(self, text):
        """« 45 », « 1 h 30 », « 1,5 h » typed → minutes, 0 when it is none."""
        x = str(text or "").lower().replace(",", ".").replace(NB, " ")
        m = re.fullmatch(r"\s*(\d+)\s*(?:h|std|stunden?|heures?|hours?|hrs?|:)\s*(\d{1,2})?\s*(?:min|m)?\s*", x)
        if m:
            return min(1440, int(m.group(1)) * 60 + int(m.group(2) or 0))
        m = re.match(r"\s*(\d*\.\d+)\s*(?:h|std)", x)
        if m:
            return min(1440, round(float(m.group(1)) * 60))
        m = re.fullmatch(r"\s*(\d+)\s*(?:min\w*|m|')?\s*", x)
        return min(1440, int(m.group(1))) if m else 0

    # ---- a reminder ---------------------------------------------------------------------------------------------------
    def _length(self, minutes):
        a = abs(minutes)
        for unit, key in ((10080, "nWeeks"), (1440, "nDays"), (60, "nHours")):
            if a % unit == 0:
                return self.count(key, a // unit)
        return self.count("nMinutes", a)

    def alarm(self, a, start="", due=""):
        """« 15 minutes avant », « La veille à 9:00 », « Demain à 18:00, par e-mail »."""
        if a.get("place"):
            return self.say("atPlace") + ("" if a["place"] is True else " : " + str(a["place"]))
        rel, minutes = a.get("rel"), int(a.get("min") or 0)
        if a.get("at"):
            text = self.moment(a["at"])
        else:
            base = due or start if rel == "END" or not start else start
            if not todo.timed(base or ""):
                d, at = minutes // 1440, minutes % 1440
                h = hm(540 if at == 0 and minutes <= 0 else at)
                text = self.say("thatDayAt", t=h) if d == 0 or minutes == 0 else self.say("dayBeforeAt", t=h) if d == -1 else \
                    self.say("nDaysBeforeAt", n=-d, t=h) if d < 0 else self.say("nDaysAfterAt", n=d, t=h)
            else:
                text = self.say("atTheTime") if minutes == 0 else self.say("before" if minutes < 0 else "after", d=self._length(minutes))
            if rel == "START" and due and start:
                text += " " + self.say("ofStart")
        return text + {"EMAIL": ", " + self.say("byMail"), "AUDIO": ", " + self.say("withSound")}.get(a.get("action"), "")

    # ---- a repeat --------------------------------------------------------------------------------------------------------
    def rank(self, p):
        return self.say("nth_" + ("last" if p == -1 else "prev" if p < -1 else str(min(5, p))))

    def set_name(self, key):
        return self.say({"ANY": "anyDay", "WORK": "workday", "WEND": "weekendDay"}[key]) if key in SETS else self.weekday(key)

    def _month_days(self, days):
        """« le 1er et 15 », « le 31 et le dernier jour »."""
        plain = sorted(d for d in days if d > 0)
        numbers = [self.say("dayNo1" if d == 1 else "dayNo", n=d) for d in plain]
        if not plain:
            return self.say("lastDay") if -1 in days else ""
        text = self.say("onDay", d=numbers[0]) if len(numbers) == 1 else self.say("onTheDays", d=self.both(numbers))
        return self.say("andLast", d=text) if -1 in days else text

    def rule(self, rule, day=""):
        """« Toutes les 2 semaines, le lundi et le jeudi, jusqu’au 3 mars »."""
        r = todo.rule_parts(todo.REPEATS.get(rule, rule))
        k = max(1, int(r["INTERVAL"])) if str(r.get("INTERVAL") or "").isdigit() else 1
        days, freq, out = [d for d in (r.get("BYDAY") or "").split(",") if d], r.get("FREQ"), []

        def ends():
            if str(r.get("COUNT") or "").isdigit():
                out.append(self.count("nTimes", int(r["COUNT"])))
            elif re.match(r"\d{8}", r.get("UNTIL") or ""):
                u = r["UNTIL"]
                try:
                    end = f"{u[:4]}-{u[4:6]}-{u[6:8]}"
                    if u.endswith("Z") and len(u) >= 15:
                        end = datetime.fromisoformat(f"{end}T{u[9:11]}:{u[11:13]}:{u[13:15]}+00:00").astimezone().date().isoformat()
                    out.append(self.say("until", d=self.day(end, True)))
                except ValueError:
                    pass
            return ", ".join(x for x in out if x)
        if freq == "DAILY":
            out.append(self.count("everyDay", k))
        elif freq == "WEEKLY":
            some = [d for d in WEEK if d in days] if all(d in WEEK for d in days) else []
            if k == 1 and some == list(WEEK[:5]):
                out.append(self.say("everyWeekday"))
            else:
                out.append(self.count("everyWeek", k))
                some = some or ([WEEK[date.fromisoformat(day[:10]).weekday()]] if day else [])
                if len(some) == 7:
                    out[0] = self.say("everyDay_one")
                elif some:
                    out.append(self.say("onDays", d=self.both(self.weekday(d) for d in some)))
        elif freq in ("MONTHLY", "YEARLY"):
            year, nth, md = freq == "YEARLY", nth_rule(r), ints(r.get("BYMONTHDAY"))
            months = [m for m in ints(r.get("BYMONTH")) if 0 < m < 13]
            d0, m0 = (int(day[8:10]), int(day[5:7])) if day else (0, 0)
            out.append(self.count("everyYear" if year else "everyMonth", k))

            def named(x):
                m = re.fullmatch(r"([+-]?\d+)([A-Z]{2})", x)
                return self.say("nthDay", n=self.rank(-1 if int(m.group(1)) < 0 else int(m.group(1))), d=self.weekday(m.group(2))) \
                    if m and m.group(2) in WEEK else self.weekday(x) if x in WEEK else x
            if days:
                out.append(self.say("onPrev" if nth and nth[0] == -2 else "onDays",
                                    d=self.say("nthDay", n=self.rank(nth[0]), d=self.set_name(nth[1])) if nth else self.both(map(named, days))))
            elif year and len(md) < 2 and md[:1] != [-1] and len(months) < 2 and (md or d0) and (months or m0):
                m, d = months[0] if months else m0, md[0] if md else d0
                out.append(self.say("onDate", d=self.date(f"2024-{m:02d}-01").replace("1", str(d), 1)))
                return ends()
            elif md or d0:
                out.append(self._month_days(md or [d0]))
            if months:
                out.append(self.say("inMonths", d=self.both(self.month(m) for m in sorted(months))))
        else:
            return self.say("repeats")
        return ends()
