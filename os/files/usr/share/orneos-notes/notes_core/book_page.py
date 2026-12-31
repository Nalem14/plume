"""A scene as one writes it: in the file, a paragraph is parted from the next one by an empty line; on the sheet it is only the next line, set in as in a
book. `shown` takes the empty lines out, `written` puts them back: where nothing changed, the file keeps its own, to the letter.

A line cut inside a paragraph (« two spaces » in the file, Maj+Entrée on the sheet) is U+2028 there: the same paragraph for Qt.
The threads of the comments are not on the sheet (comments.py): `written` gives them back."""
import re

from notes_core import book_md as md, comments
from notes_core.book_js import SPACE_SET, trim

BREAK = "\u2028"
_TIGHT = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|>|\||\[\^[^\]]+\]:)")
_FENCE = re.compile(r"^\s{0,3}(```|~~~)")


def _paragraphs(text):
    """[(how many empty lines before it, line, where it begins)] of the lines that say something; the lines of a paragraph are one, the lines of a list, of a table, of a
    block of code are each one of their own"""
    out, gap, code, at = [], 0, False, 0
    for line in text.split("\n"):
        fence, start, at = bool(_FENCE.match(line)), at, at + len(line) + 1
        if not code and not trim(line):
            gap += 1
            continue
        if out and not gap and not code and not fence and not _TIGHT.match(line) and not _FENCE.match(out[-1][1]) and not _TIGHT.match(out[-1][1]):
            out[-1][1] += BREAK + line
        else:
            out.append([gap, line, start])
        gap = 0
        if fence:
            code = not code
    return out


def shown(text):
    """The text of a scene as it is on the sheet"""
    body = comments.split(text)[0]
    out, first = [], True
    for gap, line, _at in _paragraphs(body):
        # one empty line is what parts two paragraphs; more of them show
        out.append("\n" * (0 if first else max(1, gap)) + line)
        first = False
    return "".join(out)


def _rule(before, line, code):
    """What goes between two lines nobody has parted yet"""
    if code or _FENCE.match(line) and before[1] or before[0] and _FENCE.match(before[0]) and before[1]:
        return "\n"
    a, b = _TIGHT.match(before[0]), _TIGHT.match(line)
    return "\n" if a and b and (a[0].strip()[:1].isdigit() == b[0].strip()[:1].isdigit()) and (a[0].strip()[:1] == ">") == (b[0].strip()[:1] == ">") else "\n\n"


def _lines(sheet):
    """[(gap, line, in code)] of the sheet"""
    out, gap, code = [], 0, False
    for line in sheet.split("\n"):
        fence = bool(_FENCE.match(line))
        if not code and not trim(line.replace(BREAK, "")):
            gap += 1
            continue
        out.append((gap, line, code and not fence))
        gap = 0
        if fence:
            code = not code
    return out


def _hard(line, soft):
    """A line cut by hand keeps its cut in the file: two spaces at its end (soft: the lines that were only wrapped there)"""
    parts = line.split(BREAK)
    return "\n".join([p if p in soft or p.endswith(("  ", "\\")) else p.rstrip(" ") + "  " for p in parts[:-1]] + parts[-1:])


def written(sheet, was=""):
    """The text of a scene for its file. was: the text of the file the sheet was made from"""
    body, tail = comments.split(was or "")
    if sheet == shown(was or ""):
        return was or ""
    old, new = _paragraphs(body), _lines(sheet)
    # each line that did not change keeps the empty lines it had before it
    place, i, j = {}, 0, 0
    for op, v in md.diff([x[1] for x in old], [x[1] for x in new]):
        if op != "+":
            if op == "=":
                place.update({j + k: i + k for k in range(len(v))})
                j += len(v)
            i += len(v)
        else:
            j += len(v)
    out, code, soft = [], False, {p for x in old for p in x[1].split(BREAK)[:-1]}
    for n, (gap, line, inside) in enumerate(new):
        text = line.replace(BREAK, "\n") if n in place else _hard(line, soft)
        if not n:
            out.append(text)
        elif gap:                                                  # empty lines on the sheet: as many more in the file
            out.append("\n" * (gap + 2) + text)
        elif n in place and n - 1 in place and place[n - 1] == place[n] - 1:
            g = old[place[n]][0]
            out.append(("\n" if g == 0 else "\n\n") + text)
        else:
            out.append(_rule((new[n - 1][1], code), line, inside) + text)
        if _FENCE.match(line):
            code = not code
    text = "".join(out)
    text = text + "\n" if text else ""
    return comments.join(text, tail) if tail else text


def _spans(text):
    """[(from, to, where it is on the sheet)] of each paragraph of the file"""
    out, on = [], 0
    for gap, line, start in _paragraphs(comments.split(text)[0]):
        on += max(1, gap) if out else 0
        out.append((start, start + len(line), on))
        on += len(line)
    return out


def on_sheet(text, pos):
    """A place of the file, on the sheet"""
    found = 0
    for a, b, on in _spans(text):
        if pos < a:
            return on
        found = on + min(pos, b) - a
        if pos <= b:
            break
    return found


def in_file(text, pos):
    """A place of the sheet, in the text of the file"""
    found = 0
    for a, b, on in _spans(text):
        if pos < on:
            return a
        found = a + min(pos - on, b - a)
        if pos <= on + b - a:
            break
    return found


__all__ = ["BREAK", "SPACE_SET", "in_file", "on_sheet", "shown", "written"]
