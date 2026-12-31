"""A text that comes from elsewhere (another device, someone else, both versions joined) put in the one being written: only what differs changes, and the cursor
stays at the same letter of the same word, whatever came before it, after it or in its place. As Notes on the web (carnet-editor.js: patch, follow, moved).
Positions are those of the texts given: for a QTextDocument, texts of qtext.units()."""
import re
from collections import Counter
from difflib import SequenceMatcher

PIECE = re.compile("[\ud800-\udbff][\udc00-\udfff]|\\w+|\\s+|[^\\w\\s]")      # an emoji is never cut in two
HALF = re.compile("[\ud800-\udfff]")
MANY = 90000                      # pairs of lines compared, at most: beyond, the lines that are the same guide


def _words(line):
    return Counter(w for w in re.findall(r"\w+", line) if len(w) > 1)


def _pairs(a, b):
    """The lines of a that became lines of b, in order: [(i, j)], those that kept the most words"""
    n, m = len(a), len(b)
    A, B = [_words(x) for x in a], [_words(x) for x in b]
    sa, sb = [sum(x.values()) for x in A], [sum(x.values()) for x in B]

    def near(i, j):
        if a[i] == b[j]:
            return 1.5 if a[i].strip() else .02
        if not a[i].strip() or not b[j].strip():
            return .001
        same = sum((A[i] & B[j]).values())
        return .004 + (2 * same / (sa[i] + sb[j]) if same else 0)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, under = best[i], best[i + 1]
        for j in range(m - 1, -1, -1):
            row[j] = max(under[j], row[j + 1], under[j + 1] + near(i, j))
    out, i, j = [], 0, 0
    while i < n and j < m:
        if best[i][j] == best[i + 1][j + 1] + near(i, j):
            out.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    return out


def _inside(a, b, at):
    """One line changed: the words that differ"""
    x, y, out = PIECE.findall(a), PIECE.findall(b), []
    px, py = [0], [0]
    for w in x:
        px.append(px[-1] + len(w))
    for w in y:
        py.append(py[-1] + len(w))
    for tag, i, j, k, m in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        start, end, text = px[i], px[j], b[py[k]:py[m]]
        while start < end and text and a[start] == text[0] and not HALF.match(text[0]):           # a word made longer keeps its beginning
            start, text = start + 1, text[1:]
        while start < end and text and a[end - 1] == text[-1] and not HALF.match(text[-1]):
            end, text = end - 1, text[:-1]
        out.append((at + start, at + end, text))
    return out


def pairs(a, b, least=.3):
    """Two lists of lines, whatever their length → [(i, j)]: the same line, or one that kept enough of its words"""
    near = _pairs(a, b) if len(a) * len(b) <= MANY else [(i + x, k + x) for i, k, n in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() for x in range(n)]

    def kept(x, y):
        p, q = Counter(re.findall(r"\w+", x.lower())), Counter(re.findall(r"\w+", y.lower()))
        return x == y or 2 * sum((p & q).values()) >= least * (sum(p.values()) + sum(q.values())) > 0
    return [(i, j) for i, j in near if kept(a[i], b[j])]


def edits(had, now):
    """What makes had into now: [(from, to, text)], in order, apart from each other"""
    if had == now:
        return []
    a, b = had.split("\n"), now.split("\n")
    top = 0
    while top < min(len(a), len(b)) and a[top] == b[top]:
        top += 1
    end = 0
    while end < min(len(a), len(b)) - top and a[-1 - end] == b[-1 - end]:
        end += 1
    # one line of each side stays in, so that a line added has a neighbour to stand by
    top, end = max(0, top - 1), max(0, end - 1)
    end = min(end, len(a) - top, len(b) - top)
    mid, new = a[top:len(a) - end], b[top:len(b) - end]
    if len(mid) * len(new) <= MANY:
        kept = _pairs(mid, new)
    else:
        kept = []
        for tag, i, j, k, m in SequenceMatcher(None, mid, new, autojunk=False).get_opcodes():
            if tag == "equal" or j - i == m - k:
                kept += zip(range(i, j), range(k, m))
            elif (j - i) * (m - k) <= MANY:
                kept += [(i + x, k + y) for x, y in _pairs(mid[i:j], new[k:m])]
    starts, at = [], sum(len(x) + 1 for x in a[:top])
    for line in mid:
        starts.append(at)
        at += len(line) + 1
    if not kept:
        return [(starts[0], starts[-1] + len(mid[-1]), "\n".join(new))]
    out, i, j = [], 0, 0
    for x, y in [*kept, (len(mid), len(new))]:
        gone, more = mid[i:x], new[j:y]
        if gone or more:
            if i:                                             # after the line before, with the end of that line
                frm = starts[i - 1] + len(mid[i - 1])
                to = starts[x - 1] + len(mid[x - 1])
                out.append((frm, to, "".join("\n" + line for line in more)))
            else:                                             # before the first line kept
                out.append((starts[0], starts[x], "".join(line + "\n" for line in more)))
        if x < len(mid):
            out += _inside(mid[x], new[y], starts[x])
        i, j = x + 1, y + 1
    return out


def moved(had, changes, pos):
    """Where a place of the text stands once these changes are made"""
    by = 0
    for start, end, text in changes:
        if pos < start:
            break
        if start == end:
            if pos > start:
                by += len(text)
                continue
            # right where something comes: a word keeps its cursor behind it, the beginning of a line goes with the line
            if (pos == 0 or had[pos - 1] == "\n") and not text.startswith("\n"):
                by += len(text)
            break
        if pos >= end:
            by += len(text) - (end - start)
            continue
        same = 0
        while same < min(pos - start, len(text)) and had[start + same] == text[same]:
            same += 1
        return start + by + same
    return pos + by


def applied(had, changes):
    out, at = [], 0
    for start, end, text in changes:
        out += [had[at:start], text]
        at = end
    return "".join(out) + had[at:]
