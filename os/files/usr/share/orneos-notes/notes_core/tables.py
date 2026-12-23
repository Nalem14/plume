"""What a note's Markdown says beyond one line: its tables (cells, alignment, each one where it is in the text), and the
marks that open on a line and close on another (« **pre-calculated by⏎half-hour** »). Plain functions on lines; editor.py
draws with them, NoteTable.qml shows the tables."""
import html
import re

LINE = re.compile(r"^\s*\|")
RULE_CELL = re.compile(r"^:?-+:?$")
BREAK = re.compile(r"<br\s*/?>", re.I)
FENCE = re.compile(r"^\s{0,3}(```|~~~)")
# a line that starts something of its own: what is before it does not go on into it
STARTS = re.compile(r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|\||(?:```|~~~)|(?:([-*_])\s*)(?:\1\s*){2,}$)")
ENDS = re.compile(r"^\s*(?:#{1,6}\s|\||(?:```|~~~)|(?:([-*_])\s*)(?:\1\s*){2,}$)")      # …and one nothing goes on from
QUOTE = re.compile(r"^\s{0,3}>\s?")
CROSS = [
    ("code", re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)),
    ("bold", re.compile(r"(\*\*)(?=\S)(.+?)(?<=\S)\1", re.S)),
    ("under", re.compile(r"(?<!\w)(__)(?=\S)(.+?)(?<=\S)__(?!\w)", re.S)),
    ("italic", re.compile(r"(?<![\w*])(\*)(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])|(?<![\w_])(_)(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", re.S)),
    ("strike", re.compile(r"(~~)(?=\S)(.+?)(?<=\S)~~", re.S)),
]


def cells(line):
    """[(from, to)] of the cells of a line, without the spaces around; an escaped « \\| » is a character of its cell."""
    start = len(line) - len(line.lstrip())
    end = len(line.rstrip())
    if line[start:start + 1] == "|":
        start += 1
    bars = [m.start() for m in re.finditer(r"\\.|\|", line[start:end]) if m.group() == "|"]
    bars = [start + b for b in bars]
    if bars and bars[-1] == end - 1:
        end = bars.pop()
    out, at = [], start
    for bar in bars + [end]:
        raw = line[at:bar]
        words = raw.strip()
        if words:
            a = at + len(raw) - len(raw.lstrip())
            out.append((a, a + len(words)))
        else:                                   # empty: typing goes after its first space
            a = min(bar, at + 1)
            out.append((a, a))
        at = bar + 1
    return out


def is_rule(line):
    found = cells(line)
    return bool(found) and all(RULE_CELL.match(line[a:b]) for a, b in found)


def find(lines):
    """The tables of the note: [{first, rule, last (line numbers), align: [left | center | right]}]. As everywhere in
    Markdown, lines of bars are a table once the second one is its rule (|---|---|)."""
    out, i, inside = [], 0, False
    while i < len(lines):
        if FENCE.match(lines[i]):
            inside = not inside
        if inside or not LINE.match(lines[i]) or i + 1 >= len(lines) or not LINE.match(lines[i + 1]) or not is_rule(lines[i + 1]) or is_rule(lines[i]):
            i += 1
            continue
        first = i
        while i < len(lines) and LINE.match(lines[i]):
            i += 1
        rule = lines[first + 1]
        out.append({"first": first, "rule": first + 1, "last": i - 1,
                    "align": ["center" if rule[a] == ":" and rule[b - 1] == ":" and b - a > 1 else "right" if rule[b - 1] == ":" else "left"
                              for a, b in cells(rule)]})
    return out


def words(raw):
    """What a cell says, as one types it in: its line breaks and bars as they are."""
    return BREAK.sub("\n", raw).replace("\\|", "|")


def rich(raw, colors):
    """A cell as rich text for a QML Text: bold, italics, struck, code, links; everything else is plain text."""
    kept = []

    def keep(text):
        kept.append(text)
        return f"\x00{len(kept) - 1}\x00"

    def code(m):
        return keep(f'<span style="font-family:\'JetBrains Mono\';background-color:{colors["codeBg"]}">{html.escape(m.group(2))}</span>')

    def link(m):
        label = m.group(2) or m.group(3)
        style = f'color:{colors["accent"]}'
        return keep(f'<a href="{html.escape(("image:" if m.group(1) else "") + m.group(3), quote=True)}" style="{style}">') + label + keep("</a>")
    text = raw.replace("\x00", "").replace("\\|", "|")
    text = re.sub(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", code, text)
    text = re.sub(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", link, text)
    text = re.sub(r"(?<![\w/\"])https?://[^\s<>()\x00]+[^\s<>().,;:!?'\"\x00]",
                  lambda m: keep(f'<a href="{html.escape(m.group(), quote=True)}" style="color:{colors["accent"]}">{html.escape(m.group())}</a>'), text)
    text = "<br>".join(html.escape(part, quote=False) for part in BREAK.split(text))
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<u>\1</u>", text)
    text = re.sub(r"==(?=[^\s=])(.+?)(?<=[^\s=])==", rf'<span style="background-color:{colors["saffronTint"]}">\1</span>', text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", r"<i>\1</i>", text)
    text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<s>\1</s>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], text)


def bare(raw):
    """Its words alone, to measure them."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", words(raw))
    return re.sub(r"\*\*|__|~~|==|`", "", text)


def paragraphs(lines):
    """[(first, last)] of the paragraphs of more than one line: what a mark can cross."""
    out, inside, first = [], False, None

    def close(last):
        if first is not None and last > first:
            out.append((first, last))
    for i, line in enumerate(lines):
        fence = bool(FENCE.match(line))
        if fence or inside or not line.strip():
            close(i - 1)
            first = None
            inside = inside != fence
            continue
        if first is None or STARTS.match(line) or bool(QUOTE.match(line)) != bool(QUOTE.match(lines[i - 1])):
            close(i - 1)
            first = i
        if ENDS.match(line):
            first = None
    close(len(lines) - 1)
    return out


def crossing(lines):
    """{line number: [(kind, from, to, mark opening here, mark closing here)]} of the marks that span lines."""
    out = {}
    for first, last in paragraphs(lines):
        part = lines[first:last + 1]
        starts, at = [], 0
        for line in part:
            starts.append(at)
            at += len(line) + 1
        joined = "\n".join(part)
        # a « > » of the lines after the first is not of the sentence, nor « - » or « 1. » of the first one
        taken = [False] * len(joined)
        for kind, pattern in CROSS:
            for m in pattern.finditer(joined):
                if any(taken[m.start():m.end()]):
                    continue
                if kind == "code":
                    taken[m.start():m.end()] = [True] * (m.end() - m.start())
                if "\n" not in m.group():
                    continue
                mark = len(m.group(1) or m.group(3) or "") if kind == "italic" else len(m.group(1))
                for k, line in enumerate(part):
                    a, b = max(m.start(), starts[k]), min(m.end(), starts[k] + len(line))
                    if a >= b:
                        continue
                    lead = 0 if a > starts[k] else len(line) - len(line.lstrip())
                    if a == starts[k] and QUOTE.match(line):
                        lead = QUOTE.match(line).end()
                    out.setdefault(first + k, []).append((kind, a - starts[k] + lead, b - starts[k],
                                                          mark if a == m.start() else 0, mark if b == m.end() else 0))
    return out


def follows(lines):
    """{line number: number of the line of its list item}: the lines indented under an item, its text going on."""
    out, item, inside = {}, None, False
    for i, line in enumerate(lines):
        if FENCE.match(line):
            inside, item = not inside, None
        elif inside or not line.strip():
            item = None
        elif re.match(r"^\s*(?:[-*+]|\d+[.)])\s", line):
            item = i
        elif item is not None and line[:1] in " \t" and not STARTS.match(line):
            out[i] = item
        else:
            item = None
    return out
