"""The typography of a language while one writes, and on a whole text: js/livre-text.js in Python (os/tests/notes/booktwin.py compares them).
One set of rules, `typed`, says what a key becomes after what is already on the line. French: « … » and — with their no-break spaces,
the thin one before ; ! ?, ’ and …; each language has its quotes."""
import re

from notes_core import book_md as md
from notes_core.book_js import rounded, rx, size, trim

NB, THIN = "\u00a0", "\u202f"
# (open, close, open within, close within)
QUOTES = {"fr": ("«" + NB, NB + "»", "“", "”"), "en": ("“", "”", "‘", "’"), "uk": ("‘", "’", "“", "”"), "de": ("„", "“", "‚", "‘"),
          "guill": ("»", "«", "›", "‹"), "swiss": ("«", "»", "‹", "›")}
LANG = "fr"                          # the language of the window, for a book that says none


def lang(data):
    return str((data or {}).get("language") or LANG)[:2].lower()


def quotes(data):
    """The quotes a book uses: chosen for it, else those of its language"""
    chosen = (data or {}).get("quotes")
    return chosen if chosen in QUOTES else {"fr": "fr", "de": "de"}.get(str((data or {}).get("language") or LANG)[:2], "en")


_OPENS = rx(r"[\s\u00a0\u202f([{—–\-«‹„‚“‘]$")
_FREE = rx(r"[ \u00a0\u202f]$")
_WORD = rx(r"[\p{L}\p{N}»”’)\]…%]$")


def _quote(pre, style, single):
    """One more quote sign after pre: does it open or close, and which one"""
    q = QUOTES[style]
    o, c, io, ic = trim(q[0]), trim(q[1]), q[2], q[3]
    opens = not pre or bool(_OPENS.search(pre[-1]))
    level = max(0, pre.count(o) - (0 if o == c else pre.count(c)))
    if single:
        return (io if level else o if style == "uk" else io) if opens else "’"
    if style == "uk":
        return io if opens else ic
    if opens:
        return io if level else q[0]
    # the inner one is closed first
    if level and pre.count(io) > pre.count(ic):
        return ic
    return q[1]


def typed(pre, ch, lang_, style):
    """ch typed after pre (the text of the line before the caret) → (signs taken off, what is written) or None"""
    fr, last = lang_ == "fr", pre[-1:]
    if ch == '"':
        s = _quote(pre, style, False)
        return (1 if s[0] == NB and last in (" ", NB, THIN) and last else 0, s)          # « bonjour » already spaced by hand
    if ch == "'":
        space = not (last and trim(last))
        return (0, _quote(pre, style, True) if style == "uk" or space and pre and lang_ != "fr" else "’")
    if ch == " ":
        if pre in ("-", "–", "—"):                                          # a dialogue: « - » alone at the beginning of the line
            return (1, ("–" if lang_ == "de" else "—") + NB)
        # « and a space by hand, or a second space after the one that came with it
        if fr and style == "fr" and last == "«":
            return (0, NB)
        if last == NB and (pre[-2:-1] == "«" or pre in ("—" + NB, "–" + NB)):
            return (0, "")
        return None
    if ch == "-" and last == "-" and not (pre.endswith("--") or pre == "-"):
        return (1, "–" if lang_ == "de" else "—")
    if ch == "." and pre.endswith("..") and (len(pre) == 2 or pre[-3] != "."):
        return (2, "…")
    if fr and ch in ";!?:»" and ch:
        sp = NB if ch in ":»" else THIN
        if last == " " and trim(pre[-2:-1]):
            return (1, sp + ch)
        if ch == ":" and (last.isascii() and last.isdigit() or re.search(r"(?:^|[%s])(?:https?|mailto|tel|ftp)\Z" % _SP, pre, re.I)):
            return None
        if last and (trim(last) if ch == "»" else _WORD.search(last)):
            return (0, sp + ch)
    return None


from notes_core.book_js import SPACES as _SP  # noqa: E402

# what is not prose is left as it is: links, addresses, code, HTML, the anchors of the comments
KEPT = rx(r"(`[^`]*`|!?\[[^\]]*\]\([^)]*\)|\[\^[^\]]+\]|<[^>\n]+>|https?:\/\/\S+|\\.|&\w+;)")
SIGNS = frozenset("\"' -.;!?:»")
_LAST = re.compile(r"[^\n\r\u2028\u2029](?=[*_~]+\Z)")


def _line(text, lang_, style):
    """A line of prose, as if it were typed again"""
    out, plain = "", ""
    for i, part in enumerate(KEPT.split(text)):
        if i % 2:
            out += part
            plain += part[1:] if part[0] == "\\" else "x"
            continue
        if SIGNS.isdisjoint(part) and not ("*" in part or "_" in part or "~" in part):
            out += part
            plain += part
            continue
        run = 0                                    # what comes before a sign that may change goes in one piece
        for j, ch in enumerate(part):
            mark = ch in "*_~"
            if not mark and ch not in SIGNS:
                continue
            piece = part[run:j]
            out += piece
            plain += piece
            run = j + 1
            if mark:                               # the marks of bold and italic are not signs of the text
                out += ch
                continue
            r = typed(plain, ch, lang_, style)
            if not r:
                out += ch
                plain += ch
                continue
            for _ in range(r[0]):
                plain = plain[:-1]
                out = _LAST.sub("", out, count=1) if out[-1:] in ("*", "_", "~") and out else out[:-1]
            out += r[1]
            plain += r[1]
        out += part[run:]
        plain += part[run:]
    return out


def clean(text, o=None):
    """The whole Markdown of a scene with the typography of its language. o: {language, quotes, dialogue: « - » at the start of a line is someone
    speaking, not a list}. Done twice, it changes nothing more."""
    for _ in range(3):
        was, text = text, _pass(text, o or {})
        if text == was:
            break
    return text


_FENCE = rx(r"^\s*(```|~~~)")
_LEFT = rx(r"^\s*\[\^[^\]]+\]:|^\s*\||^\s*([-*_])(\s*\1){2,}\s*$")
_HEAD = rx(r"^(\s*(?:#{1,6}\s+|>\s?|\d+[.)]\s+|[*+]\s+)?)(.*)$")
_DASH = rx(r"^\s*[-–—]\s+\S")
_HYPHEN = rx(r"^\s*-")
_DASHES = rx(r"^[-–—]\s+")


def _pass(text, o):
    lang_, style, code, out = lang(o), quotes(o), False, []
    for line in str(text or "").split("\n"):
        if _FENCE.search(line):
            code = not code
        elif not code and trim(line) and not _LEFT.search(line):
            m = _HEAD.match(line)
            if _DASH.search(line):
                if o.get("dialogue") or not _HYPHEN.search(line):
                    rest = _DASHES.sub(("–" if lang_ == "de" else "—") + NB, trim(line), count=1)
                    line = rest[:2] + _line(rest[2:], lang_, style)
            elif m:
                line = m[1] + _line(m[2], lang_, style)
        out.append(line)
    return "\n".join(out)


def faults(text, o=None):
    """How many places the typography would change (said before publishing)"""
    a, b, n = str(text or "").split("\n"), clean(text, o).split("\n"), 0
    for x, y in zip(a, b):
        if x != y:
            n += max(1, sum(1 for op, _v in md.diff(md.words(x), md.words(y)) if op == "+"))
    return n


def minutes(words, aloud=False):
    """Minutes to read (or to read aloud) so many words"""
    return max(1, rounded(words / (150 if aloud else 230)))


def pages(signs):
    """The printed pages publishers count: 1 500 signs, spaces included"""
    return max(1, rounded(signs / 1500))


__all__ = ["NB", "QUOTES", "clean", "faults", "lang", "minutes", "pages", "quotes", "size", "typed"]
