"""The comments of a note, as the cloud's editor keeps them in its Markdown: a reference in the line
(« [^comment-ab12] ») and, at the end of the text, a block per thread:

    [^comment-ab12]:
        - @[Camille](mention://user/camille) *(2026-12-23T10:00:00.000Z)*
          Le devis est-il signé ?

The window shows them in the margin: the blocks (the tail) are never in the text one writes in. Only text in, text out.
"""
import re
import urllib.parse
import uuid
from datetime import datetime, timezone

BLOCK = re.compile(r"^\[\^(comment-[\w-]+)\]:[ \t]*(.*)$")
REF = re.compile(r"\[\^(comment-[\w-]+)\](?!:)")
AUTHOR = re.compile(r"^\s*[-*+]\s+(?:@\[((?:\\.|[^\]])*)\]\(mention://user/([^)]*)\)|@(\S[^*]*?))?\s*(?:\*\(([^)]*)\)\*)?\s*$")
FRONT = re.compile(r"---[ \t]*\n(?:[\s\S]*?\n)?---[ \t]*(?:\n+|$)")
MENTION = re.compile(r"@\[((?:\\.|[^\]])*)\]\(mention://user/[^)]*\)")
FENCE = re.compile(r"^\s{0,3}(```|~~~)")


def split(content):
    """(the text one writes in, the tail): content == body + tail, always."""
    text = content or ""
    if "[^comment-" not in text:
        return text, ""
    pos, code, start, after = 0, False, -1, True
    for line in text.split("\n"):
        if FENCE.match(line):
            code = not code
        if not code and BLOCK.match(line):
            if start < 0:
                start = pos
            after = True
        elif start >= 0 and line.strip() and not line.startswith((" ", "\t")):
            after = False                 # something else follows: these blocks are not the end of the note
            start = -1
        pos += len(line) + 1
    if start < 0 or not after:
        return text, ""
    while start > 0 and text[start - 1] == "\n":
        start -= 1
    return text[:start] + ("\n" if start else ""), text[start + (1 if start else 0):]


def _time(stamp):
    try:
        return int(datetime.fromisoformat(stamp.strip().replace("Z", "+00:00")).timestamp())
    except (ValueError, AttributeError):
        return 0


def _blocks(tail):
    """[(id, [{uid, name, stamp, text}])] in the order of the file."""
    out, items = [], None
    for line in (tail or "").split("\n"):
        m = BLOCK.match(line)
        if m:
            items = []
            out.append((m.group(1), items))
            if m.group(2).strip():        # written by hand on the same line: a remark of nobody
                items.append({"uid": "", "name": "", "stamp": "", "text": m.group(2).strip()})
            continue
        if items is None or not line.strip():
            if items and items[-1]["text"]:
                items[-1]["text"] += "\n"
            continue
        m = AUTHOR.match(line)
        if m and (m.group(1) or m.group(3) or m.group(4)):
            items.append({"uid": urllib.parse.unquote(m.group(2) or ""), "stamp": m.group(4) or "",
                          "name": re.sub(r"\\(.)", r"\1", m.group(1) or m.group(3) or ""), "text": ""})
        elif items:
            items[-1]["text"] += ("" if not items[-1]["text"] or items[-1]["text"].endswith("\n") else "\n") + line.strip()
        else:
            items.append({"uid": "", "name": "", "stamp": "", "text": line.strip()})
    for _id, items in out:
        for item in items:
            item["text"] = item["text"].strip()
    return out


def _render(blocks):
    out = []
    for ref, items in blocks:
        lines = [f"[^{ref}]:"]
        for i, item in enumerate(items):
            name = re.sub(r"([\[\]\\])", r"\\\1", item["name"])
            who = f"@[{name}](mention://user/{urllib.parse.quote(item['uid'], safe='')})" if item["uid"] else f"@{item['name']}" if item["name"] else ""
            stamp = f" *({item['stamp']})*" if item["stamp"] else ""
            if i:
                lines.append("")
            lines.append(f"    - {who}{stamp}")
            lines += ["      " + part if part.strip() else "" for part in item["text"].split("\n")]
        out.append("\n".join(lines))
    return "\n\n".join(out)


def _join(body, blocks):
    """The note with these threads, without those whose reference left the text (as the cloud's editor does)."""
    refs = {m.group(1) for m in REF.finditer(body)}
    kept = [(r, items) for r, items in blocks if r in refs and items]
    if not kept:
        return body
    return body.rstrip("\n") + "\n\n" + _render(kept) + "\n"


def join(body, tail):
    """What is saved: the text as it is now, with its comments. The tail is kept to the letter when nothing left."""
    if not tail:
        return body
    refs = {m.group(1) for m in REF.finditer(body)}
    blocks = _blocks(tail)
    if all(r in refs for r, _items in blocks):
        return body.rstrip("\n") + "\n" + ("" if tail.startswith("\n") else "\n") + tail
    return _join(body, blocks)


def threads(content):
    """[{id, pos, items: [{uid, name, at, text}]}] of the comments shown in the margin (pos: in the text without its tail)."""
    body, tail = split(content)
    if not tail:
        return []
    where = {}
    for m in REF.finditer(body):
        where.setdefault(m.group(1), m.start())
    out = []
    for ref, items in _blocks(tail):
        shown = [{"uid": i["uid"], "name": i["name"], "at": _time(i["stamp"]),
                  "text": MENTION.sub(lambda m: "@" + re.sub(r"\\(.)", r"\1", m.group(1)), i["text"])} for i in items]
        if ref in where and any(i["text"] for i in shown):
            out.append({"id": ref, "pos": where[ref], "items": shown})
    return sorted(out, key=lambda t: t["pos"])


def _stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now().microsecond // 1000:03d}Z"


def add(content, pos, uid, name, text):
    """(the note with a comment of uid at pos of its text, its id)."""
    body, tail = split(content)
    pos = max(0, min(pos, len(body)))
    ref = "comment-" + uuid.uuid4().hex[:8]
    body = body[:pos] + f"[^{ref}]" + body[pos:]
    return _join(body, _blocks(tail) + [(ref, [{"uid": uid, "name": name, "stamp": _stamp(), "text": text.strip()}])]), ref


def reply(content, ref, uid, name, text, index=-1):
    """One more remark in the thread; index: the one of the thread to write again instead."""
    body, tail = split(content)
    blocks = _blocks(tail)
    for r, items in blocks:
        if r == ref:
            if 0 <= index < len(items):
                items[index]["text"] = text.strip()
            else:
                items.append({"uid": uid, "name": name, "stamp": _stamp(), "text": text.strip()})
    return _join(body, blocks)


def drop(content, ref, index):
    """A remark taken off; the last one takes the thread with it."""
    body, tail = split(content)
    blocks = _blocks(tail)
    for r, items in blocks:
        if r == ref and 0 <= index < len(items):
            del items[index]
            if not items:
                return resolve(content, ref)
    return _join(body, blocks)


def resolve(content, ref):
    body, tail = split(content)
    return _join(body.replace(f"[^{ref}]", ""), [b for b in _blocks(tail) if b[0] != ref])


def without_refs(text):
    return REF.sub("", text or "")


def front(text):
    """How long the metadata at the head of the file are (--- … ---, kept by the cloud's editor), 0 when there are none."""
    m = FRONT.match(text or "")
    return m.end() if m else 0


def bare(text):
    """What Ornis reads of a note: neither the metadata of its file nor the comments of its margin."""
    body = split(text)[0]
    return without_refs(body[front(body):])


def carry(before, after, words):
    """The text that replaces a note (or a passage) with the metadata and the comments of the one before: each comment on
    the line that says most of the same words, after the same ones when they are still there. words(line): a line's words."""
    body, tail = split(before)
    head = body[:front(body)]
    out = after or ""
    out = without_refs(out[front(out):] if head else out)
    lines, refs = body[len(head):].split("\n"), []
    for i, line in enumerate(lines):
        for m in REF.finditer(line):
            refs.append((m.group(0), without_refs(line), without_refs(line[:m.start()]), i / len(lines)))
    if not refs:
        return head + out
    to, code, rows, skip = out.split("\n"), False, [], out[:front(out)].count("\n")
    for i, line in enumerate(to[skip:], skip):
        if FENCE.match(line):
            code = not code
        elif not code and words(line):
            rows.append((i, words(line)))
    if not rows:
        return head + out
    for ref, line, near, part in reversed(refs):
        mine = words(line)
        score, at = max(((sum(w in there for w in mine) / max(len(mine), len(there), 1), -i) for i, there in rows))
        at = -at if score >= 0.2 else rows[min(len(rows) - 1, int(part * len(rows)))][0]
        target, pos = to[at], -1
        for size in (24, 12, 5):
            some = near[-size:]
            if pos < 0 and len(some.strip()) > 2 and some in target:
                pos = target.index(some) + len(some)
        if pos < 0:
            pos = len(re.sub(r"\s*\|?\s*$", "", target))
        to[at] = target[:pos] + ref + target[pos:]
    out = "\n".join(to)
    return head + (out.rstrip("\n") + "\n\n" + tail.strip("\n") + "\n" if tail else out)
