"""What Agenda works out from the events of the cache, the same way as on the web (nextcloud/apps/orneos_agenda/js/
agenda-store.js, agenda-views.js): how full a day is, what is free, the next times that fit, the rows of the planning, the
density of a year, where the time goes. Pure functions over the occurrences Agenda gives (agenda.py › events); a day is
"YYYY-MM-DD", a time minutes of that day. Nothing here knows Qt nor the network.
"""
from datetime import date, datetime, timedelta

DAY = 86400
WEEK = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def plus(day, n):
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def gap(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def weekend(day):
    return date.fromisoformat(day).weekday() >= 5


def monday(day):
    return plus(day, -date.fromisoformat(day).weekday())


def first(day, start=1):
    """The first day of the week of `day`, as the person counts them: 1 Monday, 0 Sunday, 6 Saturday."""
    return plus(day, -((date.fromisoformat(day).weekday() + 1 - start) % 7))


def band(item):
    """Whole days, and what lasts a day or more"""
    return item["allDay"] or item["endTs"] - item["startTs"] >= DAY


def takes(item):
    """Does it take time? Not when free, declined, called off, nor in a calendar that never counts, nor in somebody else's agenda"""
    return not item.get("free") and item.get("look") not in ("declined", "cancelled") and not item.get("calFree") and not item.get("task") and not item.get("behalf")


def _minutes(ts, tz):
    at = datetime.fromtimestamp(ts, tz)
    return at.date().isoformat(), at.hour * 60 + at.minute


class Days:
    """The occurrences of a range by day."""

    def __init__(self, items, tz, now=None):
        self.tz, self.by = tz, {}
        self.now = now if now is not None else datetime.now(tz).timestamp()
        self.today, self.now_min = _minutes(self.now, tz)
        for item in items:
            day, last = self.first(item), self.last(item)
            while day <= last:
                self.by.setdefault(day, []).append(item)
                day = plus(day, 1)

    def first(self, item):
        return _minutes(item["startTs"], self.tz)[0]

    def last(self, item):
        return _minutes(item["endTs"] - 1 if item["endTs"] > item["startTs"] else item["startTs"], self.tz)[0]

    def at(self, day, minutes):
        """A time of the clock → seconds (the day the clocks change has 23 or 25 hours)"""
        d = date.fromisoformat(plus(day, minutes // 1440))
        return int(datetime(d.year, d.month, d.day, minutes % 1440 // 60, minutes % 60, tzinfo=self.tz).timestamp())

    def within(self, item, day):
        """The minutes of an item within a day: [from, to]"""
        a, m = _minutes(item["startTs"], self.tz)
        z, k = _minutes(item["endTs"], self.tz)
        return [m if a == day else 0, k if z == day else 1440]

    def day(self, day):
        return self.by.get(day, [])

    def busy(self, day, bands=True):
        """The busy stretches, joined, trips included. Whole days do not count, nor what one only follows; without `bands`, nor what
        lasts a day or more (a leave from midnight to midnight)"""
        spans = []
        for item in self.day(day):
            if not takes(item) or item.get("followed") or item["allDay"] or (not bands and band(item)):
                continue
            a, z = self.within(item, day)
            if self.first(item) == day:
                a = max(0, a - item.get("travel", 0))
            spans.append((a, z))
        out = []
        for a, z in sorted(spans):
            if out and a <= out[-1][1]:
                out[-1][1] = max(out[-1][1], z)
            elif z > a:
                out.append([a, z])
        return out

    def load(self, day):
        """The minutes taken: a leave of several days fills none of them"""
        return sum(z - a for a, z in self.busy(day, False))

    def free(self, day, least, start, end):
        """What is free between two times, at least `least` minutes; today, only what is to come"""
        at, out = start, []
        if day == self.today:
            at = max(at, -(-self.now_min // 15) * 15)
        for a, z in self.busy(day) + [[end, end]]:
            if min(a, end) - at >= least:
                out.append([at, min(a, end)])
            at = max(at, z)
        return out

    def clash(self, a, z, but=None):
        """The items an event at these moments would sit on"""
        found, seen = [], set()
        day, last = _minutes(a, self.tz)[0], _minutes(max(a, z - 1), self.tz)[0]
        while day <= last:
            for item in self.day(day):
                if not item["allDay"] and item["startTs"] < z and item["endTs"] > a and takes(item) and item["key"] != but and item["key"] not in seen:
                    seen.add(item["key"])
                    found.append(item)
            day = plus(day, 1)
        return found

    def slots(self, minutes, count, hours=None, start=None, days=45, per_day=2, others=None):
        """The next free times for so many minutes, in the hours of work, round hours first within a day.
        hours: {"MO": [[540, 720]…]…} or None (9–12, 14–18 on working days); others: {day: [[from, to]]}, when somebody else is taken"""
        out, day = [], start or self.today

        def open_(d):
            wd = date.fromisoformat(d).weekday()
            if hours and any(hours.values()):
                return hours.get(WEEK[wd]) or []
            return [] if wd >= 5 else [[540, 720], [840, 1080]]
        for _ in range(days):
            had = 0
            for a, z in open_(day):
                for lo, hi in self.free(day, minutes, a, z):
                    for step in (60, 30):
                        m = -(-lo // step) * step
                        while m + minutes <= hi and had < per_day and len(out) < count:
                            if any(x < m + minutes and y > m for x, y in (others or {}).get(day) or []):
                                m += step
                                continue
                            s = self.at(day, m)
                            e = s + minutes * 60
                            if not any(o["a"] < e and o["z"] > s for o in out):
                                out.append({"a": s, "z": e, "day": day, "min": m})
                                had += 1
                            m += max(step, minutes)
            if len(out) >= count:
                break
            day = plus(day, 1)
        return sorted(out, key=lambda o: o["a"])

    # ---- the planning: a day at a time, with what is free between -----------------------------------------
    def rows(self, day, start, length, tasks=()):
        """[{kind: all | task | now | event | gap, …}] of a day; [] when nothing stands on it (today always has its line).
        tasks: [(minute, or -1 without an hour, task)], in the same order of the day as the events: the line of now goes between both"""
        items = self.day(day)
        if not items and not tasks and day != self.today:
            return []
        out, told = [], day != self.today
        at = self.now_min if day == self.today else start
        for item in (i for i in items if band(i)):
            k = gap(self.first(item), day) + 1
            n = gap(self.first(item), self.last(item)) + 1
            out.append({"kind": "all", "item": item, "n": k if n > 1 else 0, "of": n})
        out += [{"kind": "task", "item": task, "from": -1} for m, task in tasks if m < 0]
        timed = [(*self.within(i, day), i, False) for i in items if not band(i)] + [(m, m, task, True) for m, task in tasks if m >= 0]
        for a, z, item, task in sorted(timed, key=lambda t: (t[0], t[3], t[1])):   # at the same minute, the event first
            if not told and a > self.now_min:
                out.append({"kind": "now"})
                told = True
            if task:
                out.append({"kind": "task", "item": item, "from": a})
                continue
            room = a - item.get("travel", 0) - at
            if takes(item):
                if room >= 45 and day >= self.today:
                    out.append({"kind": "gap", "from": at, "to": min(at + length, a), "len": room // 5 * 5})
                at = max(at, z)
            out.append({"kind": "event", "item": item, "from": a, "to": z, "len": round((item["endTs"] - item["startTs"]) / 60),
                        "leave": a - item["travel"] if item.get("travel") else -1, "past": item["endTs"] <= self.now})
        if not told:
            out.append({"kind": "now"})
        return out
