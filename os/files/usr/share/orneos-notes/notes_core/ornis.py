"""Ornis in Notes: one request is one task of the cloud's AI (core:text2text:chat), within the account's limits, sent only when
the person asks: the note they work on or, for a question, the few notes that share its words (the screen says which). It
summarizes, tidies up, corrects, translates, reads again in the margin, writes, files, cleans a dictation, reads a photo.

Same instructions, word for word, as Notes on the web (js/carnet-ornis.js): change both together. The instruction never changes
from one call to the next and what moves (the note, the day, the question) comes last, so that the model's cache holds.
Answers stay in memory, never on disk nor in a log; the task is deleted in the cloud once read.
"""
import json
import re
import threading
import time
import uuid
from datetime import date
from urllib.parse import quote

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

import cloud
from notes_core import comments, markdown

TASK = "core:text2text:chat"
LIMIT = 14000
LANGS = {"fr": "French", "en": "English", "de": "German", "es": "Spanish", "it": "Italian", "nl": "Dutch", "pt": "Portuguese"}
SYSTEM = ("You are Ornis, the assistant of Orneos, built into Notes, its notes app. Notes are Markdown. "
          "Answer with the requested content only: no preamble, no comment, no code fences around it. "
          "Never invent facts that are not in the text you were given.")
STYLE = {
    "proofread": "Correct spelling, grammar and punctuation. Change nothing else: same words, tone, Markdown and layout.",
    "tidy": ("Tidy up this note: a clear first line as its title, short sections with ## headings where it helps, "
             "lists for enumerations, checklists (- [ ]) for things to do. Keep every piece of information, the "
             "language, the links, the images (![...](...)) and the #tags."),
    "concise": "Make it shorter and clearer, keeping every piece of information, the Markdown and the language.",
    "checklist": ("Turn the things to do or to buy in this text into a Markdown checklist (- [ ] item), one item per "
                  "line. Keep the first line (the title) and the language. Keep items already checked as - [x]."),
}

# the same requests for a passage chosen in the note (it goes back in its place: no title, no whole note)
PART = {
    "proofread": "Correct spelling, grammar and punctuation of this passage of a note. Change nothing else: same words, "
                 "tone, Markdown and layout.",
    "tidy": ("Tidy up this passage of a note: lists for enumerations, checklists (- [ ]) for things to do, short "
             "paragraphs. No title. Keep every piece of information, the language, the links and the #tags."),
    "concise": "Make this passage of a note shorter and clearer, keeping every piece of information, the Markdown and "
               "the language.",
    "rephrase": "Rephrase this passage of a note so that it reads better: same meaning, same length, same tone, same "
                "language, same Markdown.",
    "checklist": ("Turn the things to do or to buy in this passage into a Markdown checklist (- [ ] item), one item per "
                  "line, in its language. Keep items already checked as - [x]."),
}


def _unthink(text):
    return re.sub(r"(?s)^\s*<think>.*?</think>", "", text or "").strip()


def _clean(text):
    text = _unthink(text)
    return re.sub(r"(?s)^```[a-z]*\n(.*)\n```$", r"\1", text).strip()


def _json(text, opening="[", closing="]"):
    text = _unthink(text)
    a, b = text.find(opening), text.rfind(closing)
    if a < 0 or b <= a:
        return None
    try:
        value = json.loads(text[a:b + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, list if opening == "[" else dict) else None


def tags_of(values):
    """At most three tags as Ornis said them, written as the notes write theirs."""
    out = []
    for value in values if isinstance(values, list) else []:
        tag = re.sub(r"[^\w\-/]", "", re.sub(r"\s+", "-", str(value).lstrip("#").strip().lower()))
        if tag[:1].isalpha():
            out.append(tag)
    return out[:3]


def passage(text, question, most):
    """The part of a long note that shares most words with the question."""
    if len(text) <= most:
        return text
    from notes_core.library import fold  # noqa: PLC0415 - library.py is the one that needs the rest of the app
    words = [w for w in re.split(r"[\W_]+", fold(question)) if len(w) > 2]
    parts = re.split(r"\n{2,}", text)
    score = [sum(w in fold(p) for w in words) for p in parts]
    keep, size = set(), 0
    for i in sorted(range(len(parts)), key=lambda i: (-score[i], i)):
        if size + len(parts[i]) > most:
            if size > most * 0.6:
                break
            continue
        keep.add(i)
        size += len(parts[i]) + 2
    return "\n\n".join(p for i, p in enumerate(parts) if i in keep) or text[:most]


def sourced(answer, count):
    """An answer to a question of the notes, as (text, [{at, quote}], next questions): its numbers follow the order of the
    text, at is the place of the note in what was sent."""
    following, proofs = [], []
    if "###NEXT" in answer:
        answer, _, rest = answer.partition("###NEXT")
        for item in _json(rest) or []:
            following += [v for v in item.values() if isinstance(v, str)] if isinstance(item, dict) else [str(item)]
    if "###SOURCES" in answer:
        answer, _, rest = answer.partition("###SOURCES")
        proofs = [p for p in _json(rest) or [] if isinstance(p, dict)]
    answer = re.sub(r"\[(\d+(?:\s*[,;]\s*\d+)+)\]", lambda m: " ".join(f"[{n}]" for n in re.split(r"\s*[,;]\s*", m[1])), answer).strip()
    answer = re.sub(r"\n+((?:[ \t]*\[\d+\])+)[ \t]*(?=\n|$)", r" \1", answer)       # a number alone on its line: the sentence before
    order, sources = {}, []

    def number(m):
        n = int(m[1])
        if not 1 <= n <= count:
            return ""
        if n not in order:
            order[n] = len(sources) + 1
            proof = next((p for p in proofs if str(p.get("n")) == str(n)), {})
            sources.append({"at": n - 1, "quote": str(proof.get("quote") or "").strip()})
        return f"[{order[n]}]"
    return re.sub(r"\[(\d+)\](?!\()", number, answer), sources, [q for q in following if q][:3]


class Ornis(QObject):
    answered = Signal(int, str, "QVariant")
    failed = Signal(int, str, str)
    changed = Signal()
    _done = Signal(int, str, object, str)
    _quotaRead = Signal(object)

    def __init__(self, app, library=None):
        super().__init__()
        self._app, self._library = app, library
        self._next = 0
        self._busy = set()
        self._cache = {}
        self._quota = None
        self._done.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._quotaRead.connect(self._set_quota)
        from notes_core.capture import Voice  # noqa: PLC0415
        self._voice = Voice(self._transcribe, app.t, app.lang, self)

    @Property(bool, notify=changed)
    def busy(self):
        return bool(self._busy)

    @Property("QVariantMap", notify=changed)
    def quota(self):
        return self._quota or {}

    @Slot(str, "QVariantMap", result=int)
    def ask(self, kind, data):
        """kind: summary | proofread | tidy | concise | checklist | translate {lang} | continue {before} | tasks | review | file |
        write {ask} | voice, and for a passage (part: true) rephrase and free {ask} too. data.text: the note, or the passage."""
        data = {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(data).items()}
        again = bool(data.pop("again", False))                  # « Refaire »: another answer, not the one kept
        for part in ("text", "before"):
            if data.get(part):
                data[part] = comments.bare(str(data[part]))
        text = str(data.get("text") or "")
        if len(text) > LIMIT:
            # the answer takes the place of the text: cut, the end of the note would go with it
            if kind in STYLE or kind in PART or kind in ("translate", "free"):
                self._next += 1
                self._done.emit(self._next, kind, "", self._app.t["ornis_too_long"])
                return self._next
            data["text"] = text[:LIMIT]
        if kind == "file":
            data = {**data, "text": text[:6000], **self._places()}
        return self._start(kind, data, self._prompt(kind, data), self._read(kind), again)

    def _read(self, kind):
        """What to make of the answer: the text itself, or the things listed in it (None: not understood)."""
        def tasks(answer):
            found = _json(answer)
            return None if found is None else [
                {"title": str(i["title"]).strip(), "due": str(i.get("due") or "")[:10], "who": str(i.get("who") or "").strip(),
                 "line": str(i.get("line") or "").strip()} for i in found if isinstance(i, dict) and str(i.get("title") or "").strip()]

        def review(answer):
            found = _json(answer)
            return None if found is None else [
                {"quote": str(i["quote"]).strip(), "fix": str(i.get("fix") or "").strip(), "say": str(i.get("say") or "").strip()}
                for i in found if isinstance(i, dict) and i.get("quote") and (i.get("fix") or i.get("say")) and i.get("fix") != i["quote"]][:12]

        def file(answer):
            x = _json(answer, "{", "}")
            return None if x is None else {"title": str(x.get("title") or "").strip(), "folder": str(x.get("folder") or "").strip(),
                                           "tags": tags_of(x.get("tags"))}
        return {"tasks": tasks, "review": review, "file": file}.get(kind, lambda answer: answer or None)

    def _places(self):
        n = self._library
        return {"folders": " ; ".join(f["path"] for f in n.allFolders if f["path"])[:6000] if n else "",
                "tags": ", ".join(t["tag"] for t in n.allTags[:80]) if n else ""}

    def _start(self, kind, data, prompt, read, again=False):
        self._next += 1
        request = self._next
        key = kind + ":" + json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        if key in self._cache and not again:
            self._done.emit(request, kind, self._cache[key], "")
            return request
        account = self._app.account()
        if account is None:
            self._done.emit(request, kind, "", self._app.t["ornis_offline"])
            return request
        self._busy.add(request)
        self.changed.emit()

        def run():
            answer, error = self._run_task(account, prompt)
            result = None if error else read(answer)
            if not error and result is None:
                error = "failed"
            if not error:
                self._cache[key] = result
            self._done.emit(request, kind, result, self._said(account, error))
            self._refresh_quota(account)
        threading.Thread(target=run, daemon=True).start()
        return request

    def _said(self, account, error):
        """What to tell for this error, « » for none."""
        if not error:
            return ""
        message = self._app.t["ornis_quota" if error == "quota" else "ornis_offline" if error == "offline" else "ornis_failed"]
        return (_limit_message(account) or message) if error == "quota" else message

    @Slot(str, str, str, result="QVariantMap")
    def question(self, question, scope, before):
        """A question on the notes of a scope ("" all, "month", "folder:…", "tag:…", "note:key"): {id, notes: [{key, title}]}, the
        notes that are sent. The answer comes by `answered` with kind "ask": {text, sources: [{n, key, title, quote, line, at}], next}."""
        notes = self._library.askable(question + " " + before, scope)
        if not notes:
            self._next += 1
            self._done.emit(self._next, "ask", "", self._app.t["ask_nothing"])
            return {"id": self._next, "notes": []}
        named = [{"key": n["key"], "title": markdown.title_of(n["content"]) or self._app.t["untitled"], "modified": n["modified"]} for n in notes]
        text = "\n\n----\n\n".join(
            f"[{i + 1}] « {named[i]['title']} »" + (f" ({n['category']})" if n["category"] else "")
            + f", {date.fromtimestamp(n['modified'] or 0).isoformat()}\n" + passage(markdown.read(n["content"]), question, 3600)
            for i, n in enumerate(notes))
        data = {"text": text, "ask": question, "before": before[-3000:]}

        def read(answer):
            if not answer:
                return None
            said, sources, following = sourced(answer, len(notes))
            return {"text": said, "next": following, "read": len(notes),
                    "sources": [{"n": i + 1, **named[s["at"]], "quote": s["quote"], **self._library.around(notes[s["at"]]["content"], s["quote"])}
                                for i, s in enumerate(sources)]}
        return {"id": self._start("ask", data, self._prompt("ask", data), read), "notes": named}

    @Slot(result=int)
    def sort(self):
        """« Ranger avec Ornis »: the notes that have neither folder nor tag → [{key, title, folder, tags}] (kind "sort")."""
        notes = self._library.untidy()
        places = self._places()
        from notes_core.desk import digest  # noqa: PLC0415
        titles = [markdown.title_of(n["content"]) or self._app.t["untitled"] for n in notes]
        text = "\n\n".join(f"[{i + 1}] {titles[i]}\n{digest(n['content'])['text']}" for i, n in enumerate(notes))
        known = {f["path"] for f in self._library.allFolders if f["path"]}

        def read(answer):
            found = _json(answer)
            if found is None:
                return None
            out = []
            for x in found:
                at = x.get("n") if isinstance(x, dict) else None
                if not isinstance(at, int) or not 1 <= at <= len(notes):
                    continue
                folder = str(x.get("folder") or "")
                row = {"key": notes[at - 1]["key"], "title": titles[at - 1], "folder": folder if folder in known else "", "tags": tags_of(x.get("tags"))}
                if row["folder"] or row["tags"]:
                    out.append(row)
            return out
        data = {"text": text, **places}
        return self._start("sort", data, self._prompt("sort", data), read)

    # ---- what is said, what is photographed ------------------------------------------------------------------------
    @Property(QObject, constant=True)
    def voice(self):
        return self._voice

    @Property(bool, constant=True)
    def canDictate(self):
        return self._voice.available

    def _transcribe(self, data, mime):
        """A recording as text, by the cloud (counted in the Ornis limit, nothing kept there)."""
        account = self._app.account()
        status, body = _upload(account, "/ocs/v2.php/apps/orneos/api/v1/ornis/transcribe?format=json", "audio", "dictation", mime, data) if account else (0, None)
        said = ((body or {}).get("ocs") or {}).get("data") if isinstance(body, dict) else None
        if status not in (200, 100) or not isinstance(said, dict):
            raise _Refused(429 if status == 402 else status)
        return str(said.get("text") or "").strip()

    @Slot(str, str, result=str)
    def carried(self, before, after):
        """What Ornis wrote in place of this text, with its comments and its metadata"""
        return markdown.carry(before, after)

    @Slot(str, result=int)
    def photo(self, path):
        """A photo (a file of this computer, already small) read as Markdown: kind "photo"."""
        self._next += 1
        request = self._next
        account = self._app.account()
        if account is None:
            self._done.emit(request, "photo", "", self._app.t["ornis_offline"])
            return request
        self._busy.add(request)
        self.changed.emit()

        def run():
            result, error = "", "failed"
            try:
                with open(path, "rb") as file:
                    data = file.read()
                status, body = _upload(account, "/index.php/apps/orneos_notes/api/ornis/photo", "photo", "photo.jpg", "image/jpeg", data)
                task = body.get("task") if isinstance(body, dict) else None
                if task:
                    result, error = self._wait(account, task, f"/index.php/apps/orneos_notes/api/ornis/photo/{int(task)}")
                else:
                    error = "offline" if status == 0 else "quota" if status in (402, 429) else "failed"
            except OSError:
                pass
            self._done.emit(request, "photo", result, self._said(account, error))
            self._refresh_quota(account)
        threading.Thread(target=run, daemon=True).start()
        return request

    # ---- the instructions (the same as the web's) --------------------------------------------------------------------
    def _prompt(self, kind, data):
        lang = LANGS.get(self._app.lang, "French")
        text, today = str(data.get("text") or ""), date.today().isoformat()
        wish = str(data.get("ask") or "")
        target = LANGS.get(str(data.get("lang") or "en"), "English")
        if data.get("part"):
            # a passage chosen in the note: the same request, for it alone (it goes back in its place)
            if kind == "summary":
                return (f"Summarize this passage of a note in {lang} in 1 to 4 short Markdown bullet points, nothing "
                        "else.\n\n" + text)
            if kind == "translate":
                return (f"Translate this passage of a note into {target}. Keep the Markdown, the links and the #tags "
                        "as they are. Answer with the translated passage only.\n\n" + text)
            if kind == "free":
                return ("Rewrite this passage of a note as the person asks. Keep its Markdown and its language unless they ask "
                        "otherwise. Answer with the new passage only.\n\nWhat they ask: " + wish + "\n\nThe passage:\n" + text)
            if kind in PART:
                return PART[kind] + " Answer with the new passage only.\n\n" + text
        if kind in STYLE:
            return STYLE[kind] + " Answer with the whole new note only.\n\n" + text
        if kind == "summary":
            return (f"Summarize this note in {lang} as 2 to 5 short Markdown bullet points (the essentials, decisions "
                    "and what remains to do), nothing else.\n\n" + text)
        if kind == "translate":
            return (f"Translate this note into {target}. Keep the Markdown, the links, the images and the #tags as they "
                    "are. Answer with the translated note only.\n\n" + text)
        if kind == "continue":
            return ("Continue writing this note from where the text stops (marked ⟨here⟩), in its language, tone and "
                    "Markdown: 1 to 3 short paragraphs or list items that follow naturally. Do not repeat what is "
                    "already written. Answer with the new text only.\n\n" + str(data.get("before") or text)[-LIMIT:] + "⟨here⟩")
        if kind == "write":
            return ("Write what the person asks for, to be inserted in their note at the place marked ⟨here⟩: Markdown, no title, "
                    "in the language of their request. Answer with the text to insert only.\n\nThe note:\n" + text
                    + "\n\nWhat they ask: " + wish)
        if kind == "tasks":
            return ("Find the tasks in this note: things the person (or someone named) has to do. Answer with a JSON array only, "
                    'like [{"title": "Call the plumber", "due": "2026-10-22", "who": "", "line": "the exact words of the note"}]. '
                    'The title is short, in the language of the note, and starts with a verb; "due" is a date (YYYY-MM-DD) only '
                    'when the note gives one, else ""; "who" is the name of the person in charge when the note names one. Skip '
                    "items already checked (- [x]). [] when there is none.\n\n" + text + "\n\nToday: " + today)
        if kind == "review":
            return ("Proofread this note like a careful colleague writing in its margin. Find at most 12 things: spelling or "
                    "grammar mistakes, numbers or dates that contradict each other, something forgotten, a question worth asking. "
                    'Answer with a JSON array only, like [{"quote": "exact words copied from the note, 3 to 12 words, on one '
                    'line", "fix": "the same words corrected, or empty", "say": "for anything other than a mistake: one short '
                    f'sentence in {lang}, else empty"}}]. A mistake has "fix"; a question or an omission has "say". Never comment on '
                    "style, never praise. [] when nothing is worth saying.\n\n" + text + "\n\nToday: " + today)
        existing = "\n\nExisting folders: " + str(data.get("folders") or "") + "\nExisting tags: " + str(data.get("tags") or "")
        if kind == "file":
            return ("Suggest a title, a folder and tags for this note. Answer with a JSON object only: "
                    '{"title": "...", "folder": "...", "tags": ["..."]}. The title is short, in the language of the note. The '
                    'folder is one of the existing folders when one fits, else "" . One to three tags, one word each, lower case, '
                    "existing ones first." + existing + "\n\nThe note:\n" + text)
        if kind == "sort":
            return ("Here are notes that have no folder and no tag. For each one, choose the existing folder that fits (or \"\" "
                    "when none does) and one or two tags (lower case, one word, existing ones first). Answer with a JSON array "
                    'only: [{"n": 1, "folder": "...", "tags": ["..."]}].' + existing + "\n\n" + text)
        if kind == "voice":
            return ("Here is what a person dictated for a note. Write it out cleanly in the same language: a short title as a # "
                    "heading on the first line, then the ideas in order, without hesitations and corrections (« no, rather… » "
                    "keeps only the correction). Lists when several items follow each other, - [ ] for things to do. Keep every "
                    "piece of information, add none.\n\n" + text)
        before = str(data.get("before") or "")
        return ("Answer the person's question from their own notes below, and from them only (say so in one sentence when they do "
                "not tell). Answer in the language of the question, in short Markdown paragraphs, the answer first. After each "
                "statement put the number of the note it comes from in brackets, like [2]. Then, on a new line, write ###SOURCES "
                "and a JSON array giving for each number used the words that prove it, copied exactly from the note on one line: "
                '[{"n": 2, "quote": "..."}]. After it, on a new line, ###NEXT and a JSON array of two short other questions these '
                "notes can answer.\n\nThe notes:\n\n" + text + "\n\n"
                + (f"Earlier in this conversation:\n{before}\n\n" if before else "") + f"Today: {today}\nThe question: {wish}")

    def _finish(self, request, kind, result, error):
        if request in self._busy:
            self._busy.discard(request)
            self.changed.emit()
        if error:
            self.failed.emit(request, kind, error)
        else:
            self.answered.emit(request, kind, result)

    def _run_task(self, account, prompt):
        server, user, password = account
        payload = {"type": TASK, "appId": "orneos-notes", "customId": "notes",
                   "input": {"input": prompt, "system_prompt": SYSTEM, "history": []}}
        status, body = cloud.ocs(server, user, password, "/ocs/v2.php/taskprocessing/schedule?format=json",
                                 method="POST", body=payload)
        data = ((body or {}).get("ocs") or {}).get("data") if isinstance(body, dict) else None
        task = (data or {}).get("task") if isinstance(data, dict) else None
        if status == 0:
            return "", "offline"
        if status in (402, 429) or (isinstance(body, dict) and "quota" in json.dumps(body).lower() and not task):
            return "", "quota"
        if not isinstance(task, dict) or task.get("id") is None:
            return "", "failed"
        path = f"/ocs/v2.php/taskprocessing/task/{quote(str(task['id']), safe='')}?format=json"
        return self._wait(account, task["id"], path)

    def _wait(self, account, task, forget):
        """The answer of a task; it is deleted in the cloud (forget) once read."""
        server, user, password = account
        path = f"/ocs/v2.php/taskprocessing/task/{quote(str(task), safe='')}?format=json"
        try:
            return self._watch(server, user, password, path)
        finally:
            cloud.ocs(server, user, password, forget, method="DELETE")

    def _watch(self, server, user, password, path):
        deadline, pause = time.time() + 180, 0.4
        while time.time() < deadline:
            time.sleep(pause)
            pause = min(2.0, pause * 1.3)
            status, body = cloud.ocs(server, user, password, path)
            if status not in (200, 100) or not isinstance(body, dict):
                continue
            current = ((body.get("ocs") or {}).get("data") or {}).get("task") or {}
            state = str(current.get("status") or "")
            if state in ("STATUS_SUCCESSFUL", "3"):
                out = current.get("output") or {}
                return _clean(str(out.get("output") or out.get("text") or "")), ""
            if state in ("STATUS_FAILED", "4", "STATUS_CANCELLED", "5"):
                return "", "quota" if re.search("quota|limit", str(current.get("errorMessage") or ""), re.I) else "failed"
        return "", "failed"

    @Slot()
    def loadQuota(self):
        account = self._app.account()
        if account is not None:
            threading.Thread(target=self._refresh_quota, args=(account,), daemon=True).start()

    def _refresh_quota(self, account):
        server, user, password = account
        import ornis_limits  # noqa: PLC0415 - the window that will stop Ornis first (session, week…)
        from notes_core.strings import language  # noqa: PLC0415
        try:
            quota = ornis_limits.ring(ornis_limits.fetch(server, user, password), language())
        except Exception:  # noqa: BLE001 - offline: no ring
            quota = None
        self._quotaRead.emit(quota)

    def _set_quota(self, quota):
        self._quota = quota
        self.changed.emit()


class _Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _upload(account, path, field, name, mime, data):
    """(status, JSON) of a file sent as a form."""
    server, user, password = account
    line = uuid.uuid4().hex
    body = (f'--{line}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n').encode() \
        + data + f"\r\n--{line}--\r\n".encode()
    # up to ten minutes of sound: more than ocs()'s 20 s
    status, raw = cloud._call(server.rstrip("/") + path, user, password, "POST", body, {"Content-Type": f"multipart/form-data; boundary={line}"}, timeout=120)
    return status, cloud._parse(raw)


def _limit_message(account) -> str:
    """« Session d’Ornis terminée. Ornis revient à 15:12. » when Ornis's limit stopped a request (ornis_limits.py),
    « » when the cloud does not say (the app keeps its own sentence)."""
    import ornis_limits  # noqa: PLC0415
    from notes_core.strings import language  # noqa: PLC0415
    try:
        return ornis_limits.message(ornis_limits.fetch(*account), language())
    except Exception:  # noqa: BLE001 - offline: the app's own sentence
        return ""
