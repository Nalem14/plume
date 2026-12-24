"""Ornis in Tâches: break a task down, order a day, spread a week, find the tasks in a text or a photo, tidy the undated ones, a word
on a task that waits.

One request is one task of the cloud's AI (core:text2text:chat), within the account's limits, sent only when the person asks. The app
does what can be counted (free time, slots, dates, who is in the list); Ornis chooses, words and explains. The instruction never
changes from one call to the next and what moves (the tasks, the day) comes last, so that the model's cache holds. The task is deleted
in the cloud once read; answers stay in memory, and neither a request nor an answer is ever written to a log.

⚠️ Same instructions, word for word, as nextcloud/apps/orneos_tasks/js/tasks-ornis.js (os/tests/tasks/parity.sh compares them).
"""
import json
import re
import threading
import time
import traceback
import uuid
from datetime import date, datetime
from urllib.parse import quote

from PySide6.QtCore import QBuffer, QIODevice, QObject, Property, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QImage, QImageReader

import cloud
from ornis_voice import Dictation
from tasks_core.book import fold
from tasks_core.pages import person

TASK = "core:text2text:chat"
LIMIT = 14000
WAIT = 180
LANGS = {"fr": "French", "en": "English", "de": "German"}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")     # never the system's language
SYSTEM = ('You are Ornis, the assistant of Orneos, built into Tâches, its tasks and reminders app. Answer with the requested content '
          'only: no preamble, no comment, no code fences around it. Never invent facts that are not in the text you were given.')
ASK = {
    "split": ('Break this task down into 3 to 7 concrete subtasks, in %LANG%, in the order to do them, each short and starting with a verb, '
             'with how long each one takes. Do not repeat the subtasks it already has. Answer with a JSON array only, like [{"title": '
             '"Measure the window", "minutes": 20}].'),
    "plan": ('Here are the tasks of the person\'s day and the time they have left. Choose in what order to do them: late and important ones '
            'first, quick ones grouped, what has to be ready for an appointment before it, heavy work where the free time is longest. Say '
            'which ones can wait until tomorrow when they do not all fit. For a task marked "(length unknown)", give a realistic length '
            'in minutes. Answer with a JSON object only: {"order": [3, 1, 2], "later": [4], "minutes": {"2": 20}, "say": "one or two '
            'short sentences in %LANG%, said to the person (vous / you / Sie), about what comes first and why"}. In "say", never speak of '
            'what waits until tomorrow or does not fit: the app says it itself, from "later". Use the numbers of the tasks. Only name '
            'tasks and facts that are given.'),
    "extract": ('Find the tasks in this text: things the person (or someone named) has to do. Go through it sentence by sentence and leave '
               'none out. What someone asks the reader for counts too, even said politely or indirectly: "I would need the photos before '
               'Thursday" is the task of sending the photos, due on Thursday. Answer with a JSON array only, like [{"title": "Call the '
               'plumber", "due": "2026-10-22T09:00", "who": "", "list": "", "tags": [], "minutes": 0, "priority": ""}]. "title" is short, in '
               'the language of the text, and starts with a verb. "due" only when the text gives a date, else "": YYYY-MM-DDTHH:MM when it '
               'gives an hour ("tomorrow at 9" keeps its 09:00), YYYY-MM-DD when it does not; never make up an hour. "who" is the name of '
               'the person in charge when the text names someone else than its reader, never the person the message is written to. "list" is '
               'one of the person\'s lists when one clearly fits, else "". "minutes" only when the text says how long. "priority" is "high" '
               'only when the text says it is urgent or important. [] when there is nothing to do.'),
    "balance": ('Here is the person\'s week: for each day, how long its tasks and its appointments take, how long the tasks of that day may '
               'take at most, and its tasks. Some days are too full. Move tasks from the full days to lighter ones until every day fits, the '
               'long and less important ones first so that few tasks move. Never move a task after its deadline (a task without one may move '
               'freely), never an important one, never onto a weekend unless it is already there, and never fill a day over its own maximum. '
               'This is a proposal: nothing has moved yet. Answer with a JSON object only: {"moves": [{"task": 3, "day": "2026-10-22"}], '
               '"say": "one or two short sentences in %LANG%, said to the person (vous / you / Sie), about what you propose to move and '
               'why"}. No move when the week is fine.'),
    "tidy": ('Here are tasks without a date. For each one, propose where to put it: one of the person\'s lists when another one than its '
            'own clearly fits, else "", one or two tags (existing ones first, one lower case word each, [] when none fits), how long it '
            'takes in minutes, and a day this week or the next when it should not wait, else "". Answer with a JSON array only: [{"n": 1, '
            '"list": "", "tags": ["..."], "minutes": 20, "day": ""}].'),
    "review": ('Here is a task that has been waiting. In %LANG%, say in one short sentence (at most 20 words, said to the person: vous / you '
              '/ Sie) what would get it moving: a first small step, a day that suits it given their free time, handing it over, or dropping '
              'it. Answer with that sentence only.'),
}


class Trouble(Exception):
    """message: a sentence to show; quota: it is the limit of the account that stopped it."""
    def __init__(self, message="", quota=False, offline=False):
        super().__init__("ornis")                # never the message in a trace
        self.message, self.quota, self.offline = message, quota, offline


class Stopped(Exception):
    pass


# ---- what is said, what is read (pure) ----------------------------------------------------------------------------------------
def instruction(kind, lang):
    return ASK[kind].replace("%LANG%", LANGS.get(lang, "French"))


def cleaned(text):
    text = re.sub(r"(?s)^\s*<think>.*?</think>", "", text or "").strip()
    return re.sub(r"(?s)^```[a-z]*\n(.*)\n```$", r"\1", text).strip()


def json_in(text, start, end):
    a, b = text.find(start), text.rfind(end)
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(text[a:b + 1])
    except ValueError:
        return None


def number(value):
    try:
        n = int(float(value) + .5)
    except (TypeError, ValueError, OverflowError):
        return 0
    return n if 0 < n <= 1440 else 0


def day_of(value):
    """The date Ornis gave, when it is one."""
    m = re.match(r"(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d))?", str(value or ""))
    if not m:
        return ""
    try:
        datetime.strptime(m[1] + (m[2] or "00:00"), "%Y-%m-%d%H:%M")
    except ValueError:
        return ""
    return m[1] + (f"T{m[2]}" if m[2] and m[2] != "00:00" else "")


def tags_of(value):
    found = [re.sub(r"\s+", "-", re.sub(r"^#", "", str(g)).strip()) for g in (value if isinstance(value, list) else [])]
    return [g for g in found if g[:1].isalpha()][:3]


def near(items, name):
    """The list or the person of that name: the whole of it, else its first word."""
    f = fold(str(name or "")).strip()
    if not f:
        return None
    return next((x for x in items if fold(x["name"]) == f), None) or next((x for x in items if fold(x["name"]).split()[:1] == f.split()[:1]), None)


def today():
    now = datetime.now()
    return "Today: " + ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[now.weekday()] + " " + now.strftime("%Y-%m-%d")


def line(book, t, i, week=False):
    due, start = t.get("deadline") or "", t.get("start") or ""
    return (f"{i + 1}. {t.get('title') or ''}" + (f" ({t['minutes']} min)" if t.get("minutes") else " (length unknown)")
            + (" [important]" if 0 < (t.get("priority") or 0) < 5 else "") + (" [late]" if book.late(t) else "")
            + (f" [due {due}]" if due and not week else f" [deadline {due[:10]}]" if week and start and due else "")
            + f" [list: {(book.lists.get(t['list']) or {}).get('name', '')}]")


def picked(numbers, tasks):
    """The keys of the numbers given, each once."""
    out = []
    for n in numbers if isinstance(numbers, list) else []:
        n = number(n)
        if 0 < n <= len(tasks) and tasks[n - 1]["key"] not in out:
            out.append(tasks[n - 1]["key"])
    return out


def read_split(text):
    x = json_in(text, "[", "]")
    if not isinstance(x, list):
        return None
    found = [{"title": y.strip(), "minutes": 0} if isinstance(y, str) else {"title": str(y.get("title") or "").strip(), "minutes": number(y.get("minutes"))}
             for y in x if isinstance(y, (str, dict))]
    return [y for y in found if y["title"]][:12]


def read_plan(text, tasks):
    x = json_in(text, "{", "}")
    if not isinstance(x, dict):
        return None
    later = picked(x.get("later"), tasks)
    order = [k for k in picked(x.get("order"), tasks) if k not in later]
    order += [t["key"] for t in tasks if t["key"] not in order and t["key"] not in later]
    said = x.get("minutes") if isinstance(x.get("minutes"), dict) else {}
    minutes = {t["key"]: max(5, int(number(said.get(str(i + 1))) / 5 + .5) * 5) for i, t in enumerate(tasks) if not t.get("minutes") and number(said.get(str(i + 1)))}
    return {"order": order, "later": later, "minutes": minutes, "say": x["say"].strip() if isinstance(x.get("say"), str) else ""}


def read_extract(text, book, lists):
    x = json_in(text, "[", "]")
    if not isinstance(x, list):
        return None
    out = []
    for y in [y for y in x if isinstance(y, dict) and str(y.get("title") or "").strip()][:60]:
        l, who = near(lists, y.get("list")), near(book.people(), y.get("who"))
        out.append({"title": str(y["title"]).strip(), "due": day_of(y.get("due")), "list": l["href"] if l else "", "who": person(who["id"], who["name"]) if who else None,
                    "who_said": str(y.get("who") or "").strip(), "tags": tags_of(y.get("tags")), "minutes": number(y.get("minutes")), "priority": 1 if y.get("priority") == "high" else 0})
    return out


def read_balance(text, book, tasks, days):
    x = json_in(text, "{", "}")
    if not isinstance(x, dict):
        return None
    moves = []
    for m in x.get("moves") if isinstance(x.get("moves"), list) else []:
        n, day = number(m.get("task")) if isinstance(m, dict) else 0, day_of(m.get("day"))[:10] if isinstance(m, dict) else ""
        if 0 < n <= len(tasks) and day in days and book.day(tasks[n - 1]) != day:
            moves.append((tasks[n - 1]["key"], day))
    return {"moves": moves, "say": str(x.get("say") or "").strip()}


def read_tidy(text, book, tasks, lists):
    x = json_in(text, "[", "]")
    if not isinstance(x, list):
        return None
    out = []
    for y in x:
        n = number(y.get("n")) if isinstance(y, dict) else 0
        if not 0 < n <= len(tasks):
            continue
        t, l, day = tasks[n - 1], near(lists, y.get("list")), day_of(y.get("day"))[:10]
        has = [g.lower() for g in t.get("tags") or []]
        one = {"key": t["key"], "list": l["href"] if l and l["href"] != t["list"] else "", "tags": [g for g in tags_of(y.get("tags")) if g.lower() not in has],
               "minutes": 0 if t.get("minutes") else number(y.get("minutes")), "day": day if day >= book.today else ""}
        if one["list"] or one["tags"] or one["minutes"] or one["day"]:
            out.append(one)
    return out


# ---- the requests ----------------------------------------------------------------------------------------------------------------------
class Ornis(QObject):
    changed = Signal()
    _ran = Signal(object)

    def __init__(self, app):
        super().__init__()
        self._app, self._quota, self._busy = app, None, 0
        self._ran.connect(lambda fn: fn(), Qt.ConnectionType.QueuedConnection)
        app.accountChanged.connect(self.changed)
        self._voice = Dictation(self._transcribe, app.t, app.lang, self)

    # ---- for the windows
    @Property(bool, notify=changed)
    def busy(self):
        return self._busy > 0

    @Property(int, constant=True)
    def limit(self):
        """How much of a pasted text Ornis reads."""
        return LIMIT

    @Property("QVariantMap", notify=changed)
    def quota(self):
        return self._quota or {}

    @Property(QObject, constant=True)
    def voice(self):
        return self._voice

    @Slot()
    def loadQuota(self):
        account = self._app.account()
        if account is not None:
            threading.Thread(target=self._read_quota, args=(account,), daemon=True).start()

    @Property(bool, notify=changed)
    def usable(self):
        """An account is connected: Ornis can be asked."""
        return self._app.account() is not None

    # ---- one request, on a thread; got and failed are called in the window's
    def _start(self, call, read, stop, got, failed):
        account, t = self._app.account(), self._app.w
        self._busy += 1
        self.changed.emit()

        def finish(fn, *args):
            self._busy -= 1
            self.changed.emit()
            if not (stop and stop.now):
                fn(*args)

        def run():
            try:
                if account is None:
                    raise Trouble(offline=True)
                found = read(call(account))
                if found is None:
                    raise Trouble()
                self._ran.emit(lambda: finish(got, found))
            except Stopped:
                self._ran.emit(lambda: finish(lambda: None))
            except Trouble as e:
                e.message = e.message or (_limit_message(account) or t.say("orLimit") if e.quota else t.say("orOffline" if e.offline else "orFailed"))
                self._ran.emit(lambda e=e: finish(failed, e))
            except Exception as e:               # noqa: BLE001 - an answer nobody foresaw; its type only, never its text
                print("ornis:", type(e).__name__, traceback.extract_tb(e.__traceback__)[-1][1:3])
                self._ran.emit(lambda: finish(failed, Trouble(t.say("orFailed"))))
            if account is not None:
                self._read_quota(account)
        threading.Thread(target=run, daemon=True).start()

    def _ask(self, kind, text, read, stop, got, failed):
        body = {"type": TASK, "appId": "orneos-tasks", "customId": "tasks",
                "input": {"input": instruction(kind, self._app.lang) + "\n\n" + text, "system_prompt": SYSTEM, "history": []}}

        def call(account):
            status, answer = cloud.ocs(*account, "/ocs/v2.php/taskprocessing/schedule?format=json", method="POST", body=body)
            task = _data(answer).get("task")
            if not isinstance(task, dict) or task.get("id") is None:
                _refused(status, answer)
            return self._wait(account, task["id"], stop, f"/ocs/v2.php/taskprocessing/task/{quote(str(task['id']), safe='')}?format=json")
        self._start(call, read, stop, got, failed)

    @staticmethod
    def _wait(account, task, stop, forget):
        path, end, pause, odd = f"/ocs/v2.php/taskprocessing/task/{quote(str(task), safe='')}?format=json", time.monotonic() + WAIT, .35, 0
        try:
            while time.monotonic() < end:
                time.sleep(pause)
                pause = min(1.6, pause * 1.25)
                if stop and stop.now:
                    raise Stopped
                status, answer = cloud.ocs(*account, path)
                now = _data(answer).get("task")
                if not isinstance(now, dict):
                    odd += 0 if status == 0 or status >= 500 else 1
                    if odd > 3:
                        _refused(status, answer)
                    continue
                state = str(now.get("status") or "")
                if state in ("STATUS_SUCCESSFUL", "3"):
                    out = now.get("output") or {}
                    text = cleaned(str(out.get("output") or out.get("text") or ""))
                    if not text:
                        raise Trouble()
                    return text
                if state in ("STATUS_FAILED", "4", "STATUS_CANCELLED", "5"):
                    raise Trouble(quota=bool(re.search("quota|limit", str(now.get("errorMessage") or ""), re.I)))
            raise Trouble()
        finally:                                 # nothing of it stays in the cloud
            cloud.ocs(*account, forget, method="DELETE")

    # ---- what one can ask
    def split(self, book, t, stop, got, failed):
        kids = "; ".join(k.get("title") or "" for k in book.kids(t)) or "none"
        self._ask("split", f"Task: {t.get('title') or ''}\nNotes: {(t.get('notes') or '')[:2000]}\nSubtasks it already has: {kids}", read_split, stop, got, failed)

    def plan(self, book, tasks, slots, busy, stop, got, failed):
        """tasks in the app's own order; slots: the free time, as « 10:30-12:30 »."""
        text = "Tasks:\n" + "\n".join(line(book, t, i) for i, t in enumerate(tasks)) + "\n\nFree time: " + (", ".join(slots) or "none") \
            + "\nAppointments: " + (", ".join(busy) or "none") + "\n" + today() + ", " + datetime.now().strftime("%H:%M")
        self._ask("plan", text, lambda s: read_plan(s, tasks), stop, got, failed)

    def extract(self, book, lists, text, stop, got, failed):
        ask = "The person's lists: " + "; ".join(l["name"] for l in lists) + "\n\nThe text:\n" + str(text)[:LIMIT] + "\n\n" + today()
        self._ask("extract", ask, lambda s: read_extract(s, book, lists), stop, got, failed)

    def balance(self, book, days, stop, got, failed):
        """days: [{day, minutes, busy, room, full, tasks}]"""
        tasks, parts = [], []
        for d in days:
            head = (f"{d['day']} ({DAYS[date.fromisoformat(d['day']).weekday()]}): {d['minutes']} min of tasks, {d['busy']} min of appointments, at most {d['room']} min of tasks"
                    + (" [too full]" if d["full"] else ""))
            rows = []
            for t in d["tasks"]:
                tasks.append(t)
                rows.append("  " + line(book, t, len(tasks) - 1, True))
            parts.append(head + "\n" + "\n".join(rows))
        self._ask("balance", "\n".join(parts) + "\n\n" + today(), lambda s: read_balance(s, book, tasks, {d["day"] for d in days}), stop, got, failed)

    def tidy(self, book, tasks, lists, stop, got, failed):
        text = "The person's lists: " + "; ".join(l["name"] for l in lists) + "\nExisting tags: " + ", ".join(g["tag"] for g in book.tags()[:60]) \
            + "\n\nTasks:\n" + "\n".join(line(book, t, i) for i, t in enumerate(tasks)) + "\n\n" + today()
        self._ask("tidy", text, lambda s: read_tidy(s, book, tasks, lists), stop, got, failed)

    def advise(self, book, t, free, got, failed):
        due = f", due {t['deadline']}" if t.get("deadline") else ", no date"
        age = max(0, int((time.time() - (t.get("created") or time.time())) // 86400))
        text = f"Task: {t.get('title') or ''}\nNotes: {(t.get('notes') or '')[:600]}\nCreated {age} days ago, put off {t.get('moved') or 0} times{due}.\nFree time of the next days: {free}\n{today()}"
        self._ask("review", text, lambda s: s.split("\n")[0][:220] or None, None, got, failed)

    # ---- a photo, a voice
    def photo(self, path, stop, got, failed):
        """What is written on a picture: its text."""
        t = self._app.w

        def call(account):
            reader = QImageReader(QUrl(path).toLocalFile() if str(path).startswith("file:") else str(path))
            reader.setAutoTransform(True)
            image = reader.read()
            if image.isNull():
                raise Trouble(t.say("photoType"))
            if max(image.width(), image.height()) > 2000:
                image = image.scaled(2000, 2000, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            image.convertToFormat(QImage.Format.Format_RGB32).save(buffer, "JPG", 88)
            status, answer = upload(account, "/index.php/apps/orneos_tasks/api/ornis/photo", "photo", "photo.jpg", "image/jpeg", bytes(buffer.data().data()))
            if status in (413, 415):
                raise Trouble(t.say("photoBig" if status == 413 else "photoType"))
            if not isinstance(answer, dict) or not answer.get("task"):
                _refused(status, answer)
            return self._wait(account, answer["task"], stop, f"/index.php/apps/orneos_tasks/api/ornis/photo/{int(answer['task'])}")
        self._start(call, lambda s: s, stop, got, failed)

    def _transcribe(self, data, mime):
        """A recording as text, by the cloud (counted in the Ornis limit, nothing kept there)."""
        account = self._app.account()
        status, answer = upload(account, "/ocs/v2.php/apps/orneos/api/v1/ornis/transcribe?format=json", "audio", "dictation", mime, data) if account else (0, None)
        said = _data(answer)
        if status not in (200, 100) or "text" not in said:
            raise _Coded(429 if status == 402 else status)
        return str(said.get("text") or "").strip()

    # ---- the ring of the limits
    def _read_quota(self, account):
        import ornis_limits  # noqa: PLC0415 - the window that will stop Ornis first (session, week…)
        try:
            quota = ornis_limits.ring(ornis_limits.fetch(*account), self._app.lang)
        except Exception:                        # noqa: BLE001 - offline: no ring
            quota = None

        def show():
            self._quota = quota
            self.changed.emit()
        self._ran.emit(show)


class _Coded(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _data(answer):
    data = (answer.get("ocs") or {}).get("data") if isinstance(answer, dict) else None
    return data if isinstance(data, dict) else {}


def _refused(status, answer):
    said = json.dumps(answer).lower() if isinstance(answer, dict) else ""
    raise Trouble(quota=status in (402, 429) or "quota" in said, offline=status == 0)


def upload(account, path, field, name, mime, data):
    server, user, password = account
    edge = uuid.uuid4().hex
    body = (f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n').encode() + data + f"\r\n--{edge}--\r\n".encode()
    status, raw = cloud._call(server.rstrip("/") + path, user, password, "POST", body, {"Content-Type": f"multipart/form-data; boundary={edge}"}, timeout=180)
    return status, cloud._parse(raw)


def _limit_message(account) -> str:
    """« Session d’Ornis terminée. Ornis revient à 15:12. » when Ornis's limit stopped a request (ornis_limits.py), « » when the cloud
    does not say (the app keeps its own sentence)."""
    import ornis_limits  # noqa: PLC0415
    from tasks_core.strings import language  # noqa: PLC0415
    try:
        return ornis_limits.message(ornis_limits.fetch(*account), language())
    except Exception:  # noqa: BLE001 - offline: the app's own sentence
        return ""
