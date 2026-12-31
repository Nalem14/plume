"""The Markdown of a book's files as the web reads it (js/carnet-md.js): the words of a line without its marks, the lines that say
something, the text without its comments, two texts compared. Kept apart from markdown.py, which draws the lists of notes: here every
answer is the web's, letter for letter, because two devices join the same files (book_model.py). Compared by os/tests/notes/booktwin.py.
"""
import html as _html
from functools import lru_cache

from notes_core.book_js import rx, trim

MARK = rx(r"^\s{0,3}(#{1,6}\s+|>\s*|[-*+]\s+\[[ xX]\]\s+|[-*+]\s+|\d+[.)]\s+)")
INLINE = [
    (rx(r"\[\^[^\]\s]+\]"), lambda m: ""), (rx(r"!\[([^\]]*)\]\([^)]*\)"), lambda m: m[1]),
    (rx(r"\[([^\]]+)\]\((?:<[^>]*>|[^)]*)\)"), lambda m: m[1]), (rx(r"(\*\*|__)(.+?)\1"), lambda m: m[2]),
    (rx(r"(^|[^\w*])\*(?!\s)(.+?)(?!\s)\*(?![\w*])"), lambda m: m[1] + m[2]),
    (rx(r"(^|[^\w_])_(?!\s)(.+?)(?!\s)_(?![\w_])"), lambda m: m[1] + m[2]), (rx(r"~~(.+?)~~"), lambda m: m[1]),
    (rx(r"==(.+?)=="), lambda m: m[1]), (rx(r"`([^`]+)`"), lambda m: m[1]),
    (rx(r"\\([\\`*_{}[\]()#+\-.!|~=<>])"), lambda m: m[1]),
]
FENCE = rx(r"^\s{0,3}(```|~~~)")
NOTE = rx(r"^\s{0,3}\[\^[^\]]+\]:")
RULE = rx(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
BLOCK = rx(r"^\s*(:::|<\/?(details|summary)>?|---+\s*$|\*\*\*+\s*$)")
SPECIAL = set("[!*_~=`\\")


def rule(line):
    return "-" in line and "|" in line and bool(RULE.search(line))


def cells(line):
    s = trim(line)
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    out, cur, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 2] == "|":
            cur += "|"
            i += 1
        elif s[i] == "|":
            out.append(trim(cur))
            cur = ""
        else:
            cur += s[i]
        i += 1
    out.append(trim(cur))
    return out


@lru_cache(maxsize=20000)
def plain(line):
    if rx(r"^\s*\|").search(line):
        if rule(line):
            return ""
        line = " · ".join(c for c in cells(line) if c)
    if BLOCK.search(line):
        line = rx(r"^\s*(:::.*|---+|\*\*\*+)\s*$").sub("", rx(r"<\/?(details|summary)>").sub("", line), count=1)
    line = MARK.sub("", line, count=1)
    if not SPECIAL.isdisjoint(line):
        for pattern, repl in INLINE:
            line = pattern.sub(repl, line)
    return trim(line)


def lines(content):
    """[(i, line, code)] of the text without its metadata nor the notes kept at its end"""
    all_ = str(content or "").split("\n")
    out, code, notes, i = [], False, False, 0
    if rx(r"^---\s*$").search(all_[0]):
        try:
            i = all_.index("---", 1) + 1
        except ValueError:
            i = 0
    for i in range(i, len(all_)):
        line = all_[i]
        if FENCE.search(line):
            code = not code
            notes = False
            out.append((i, line, True))
            continue
        if not code and "[^" in line and NOTE.search(line):
            notes = True
            continue
        if notes:
            if not trim(line) or rx(r"^\s").search(line):
                continue
            notes = False
        out.append((i, line, code))
    return out


FRONT = rx(r"^---[ \t]*\n(?:[\s\S]*?\n)?---[ \t]*(?:\n+|$)")
REF = rx(r"\[\^(comment-[\w-]+)\](?!:)")
THREAD = rx(r"^\[\^comment-[\w-]+\]:")


def parts(s):
    """(front, body, tail): the metadata, the text, the threads of its comments"""
    s = str(s or "")
    m = FRONT.match(s)
    f = m.group(0) if m else ""
    ls, at, code = s[len(f):].split("\n"), -1, False
    if "[^comment-" not in s:
        return f, s[len(f):], ""
    for i, line in enumerate(ls):
        if FENCE.search(line):
            code = not code
        if not code and THREAD.search(line):
            if at < 0:
                at = i
        elif at >= 0 and trim(line) and not rx(r"^\s").search(line):
            at = -1
    return f, "\n".join(ls if at < 0 else ls[:at]), "" if at < 0 else trim("\n".join(ls[at:]))


def bare(s):
    return REF.sub("", parts(s)[1])


def diff(a, b):
    """[(op, [items])] with « = », « - », « + »: the shortest way from a to b, the same one as the web's"""
    s = e = 0
    n, m = len(a), len(b)
    while s < n and s < m and a[s] == b[s]:
        s += 1
    while e < n - s and e < m - s and a[n - 1 - e] == b[m - 1 - e]:
        e += 1
    x, y, out = a[s:n - e], b[s:m - e], []

    def add(op, v):
        if out and out[-1][0] == op:
            out[-1][1].append(v)
        else:
            out.append((op, [v]))
    if s:
        out.append(("=", list(a[:s])))
    n, m = len(x), len(y)
    if n * m > 4e6:
        for v in x:
            add("-", v)
        for v in y:
            add("+", v)
    elif n or m:
        rows = [None] * (n + 1)
        rows[n] = below = [0] * (m + 1)
        for i in range(n - 1, -1, -1):
            here, xi, right = [0] * (m + 1), x[i], 0
            for j in range(m - 1, -1, -1):
                if xi == y[j]:
                    right = below[j + 1] + 1
                elif below[j] > right:
                    right = below[j]
                here[j] = right
            rows[i] = below = here
        i = j = 0
        while i < n and j < m:
            if x[i] == y[j]:
                add("=", x[i])
                i += 1
                j += 1
            elif rows[i + 1][j] >= rows[i][j + 1]:
                add("-", x[i])
                i += 1
            else:
                add("+", y[j])
                j += 1
        while i < n:
            add("-", x[i])
            i += 1
        while j < m:
            add("+", y[j])
            j += 1
    if e:
        for v in a[len(a) - e:]:
            add("=", v)
    return out


WORDS = rx(r"\s+|[\p{L}\p{N}_'’-]+|[^\s\p{L}\p{N}]")


def words(s):
    return WORDS.findall(str(s))


def esc(s):
    return _html.escape(str(s)).replace("&#x27;", "'")


def diff_words(a, b, gone="%s", new="%s"):
    """« la même ligne, avant, après », as HTML; gone and new: how each is drawn"""
    out = []
    for op, v in diff(words(a), words(b)):
        v = esc("".join(v))
        out.append(v if op == "=" else (gone if op == "-" else new) % v)
    return "".join(out)
