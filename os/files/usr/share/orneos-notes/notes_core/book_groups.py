"""What the readers say, gathered by passage and found again in the text of today (js/livre-readers.js), compared with the web by os/tests/notes/booktwin.py.
box: {readers: [{id, name…}], remarks: [{id, reader, kind, scene, chapter, quote, text, mood, state, reply}]}"""
import re

from notes_core import book_checks as Q, book_md as md, book_model as M
from notes_core.book_js import size
from notes_core.book_time import t
from qtext import units, whole

MOODS = ("love", "fun", "moved", "lost", "long", "doubt")
GOOD = ("love", "fun", "moved")
_REF = re.compile(r"\[\^comment-[\w-]+\]")


def found(K, m):
    """The passage as it is in the text of today: (from, to, text) or None"""
    n = K.card(m.get("scene")) if m.get("scene") else None
    if n is None:
        return None
    text = n.text
    p = Q.locate(text, m.get("quote") or "")
    return (p.from_, p.to, md.plain(_REF.sub("", whole(units(text)[p.from_:p.to])))) if p else None


def _alike(a, b):
    a, b = Q.flat(a), Q.flat(b)
    return a == b or size(a) > 12 and size(b) > 12 and (a in b or b in a)


def groups(K, box):
    """[{id, key (scene), number, quote, f: its place, remarks, who, state, mood, good}], what most say first"""
    out, order, by = [], {s.key: i for i, s in enumerate(M.scenes(K.read()))}, {r["id"]: r for r in box["readers"]}
    for m in box["remarks"]:
        if m["kind"] != "note" or m["reader"] not in by:
            continue
        f, scene, quote = found(K, m), m.get("scene") or "", m.get("quote") or ""

        def same(x):
            if x["key"] != scene or not scene and x["number"] != m["chapter"]:
                return False
            return not scene or bool(f[0] < x["f"][1] and x["f"][0] < f[1] if f and x["f"] else not f and not x["f"] and _alike(x["quote"], quote))
        g = next((x for x in out if same(x)), None)
        if g is None:
            g = {"id": f"g{m['id']}", "key": scene, "number": m["chapter"], "quote": f[2] if f else quote, "f": f and (f[0], f[1]), "remarks": [], "who": []}
            out.append(g)
        elif f and g["f"]:
            was, now = size(g["quote"]), size(f[2])
            if now <= 240 if now > was else was > 240:
                g["quote"] = f[2]
            g["f"] = (min(f[0], g["f"][0]), max(f[1], g["f"][1]))
        g["remarks"].append(m)
        if by[m["reader"]] not in g["who"]:
            g["who"].append(by[m["reader"]])
    for g in out:
        n = {k: sum(m.get("mood") == k for m in g["remarks"]) for k in MOODS}
        g["mood"] = max(MOODS, key=lambda k: n[k]) if any(n.values()) else ""
        g["good"] = all(m.get("mood") in GOOD for m in g["remarks"])
        states = [m.get("state") or "" for m in g["remarks"]]
        g["state"] = "" if "" in states else "todo" if "todo" in states else states[-1]
    return sorted(out, key=lambda g: (-len(g["who"]), order.get(g["key"], 10 ** 6), g["f"][0] if g["f"] else 0, g["number"]))


def of_scene(K, box, scene):
    """For the margin of a scene, in the order of the text: [{id, quote (as it is there now), who, text, mood, state, reply}]"""
    by, out = {r["id"]: r for r in box["readers"]}, []
    for m in box["remarks"]:
        if m["kind"] == "note" and m.get("scene") == scene and m["reader"] in by and (m.get("state") or "") in ("", "todo"):
            f = found(K, m)
            if f:
                out.append({"id": m["id"], "quote": f[2], "from": f[0], "who": by[m["reader"]]["name"], "text": m.get("text") or "", "mood": t("rdMood_" + m["mood"]) if m.get("mood") else "", "state": m.get("state") or "", "reply": m.get("reply") or ""})
    return sorted(out, key=lambda x: x["from"])


def digest(K, box):
    """All that was said, as a text, for whoever sums it up"""
    from notes_core.book_js import head  # noqa: PLC0415
    by, out = {r["id"]: r for r in box["readers"]}, []
    for g in groups(K, box):
        f = M.find(K.B, g["key"]) if g["key"] else None
        said = " ; ".join(f"{by[m['reader']]['name']} ({', '.join(x for x in (t('rdMood_' + m['mood']) if m.get('mood') else '', m.get('text') or '') if x)})" for m in g["remarks"])
        out.append("- " + t("chapterN", n=f.number if f else g["number"]) + (f" « {head(g['quote'], 220)} »" if g["quote"] else "") + " : " + said)
    out += [f"- {t('chapterN', n=m['chapter'])}, {m['quote']} {by[m['reader']]['name']} : {m['text']}" for m in box["remarks"] if m["kind"] == "answer" and m["reader"] in by]
    return "\n".join(out)


__all__ = ["GOOD", "MOODS", "digest", "found", "groups", "of_scene"]
