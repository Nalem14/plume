"""What a note's Markdown says without drawing it: its title (the first line, like on macOS), the line shown
under it in the list, its #tags, checklist progress, the images it shows and the tasks it lists."""
import re
from functools import lru_cache

from notes_core import comments, tables

TITLE_MAX = 100
_MARK = re.compile(r"^\s{0,3}(#{1,6}\s+|>\s*|[-*+]\s+\[[ xX]\]\s+|[-*+]\s+|\d+[.)]\s+)")
_INLINE = [
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),          # images: their alt text
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),           # links: their text
    (re.compile(r"(\*\*|__)(.+?)\1"), r"\2"),
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"), r"\1"),
    (re.compile(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])"), r"\1"),
    (re.compile(r"~~(.+?)~~"), r"\1"),
    (re.compile(r"==(?=[^\s=])(.+?)(?<=[^\s=])=="), r"\1"),
    (re.compile(r"\[\^[^\]\s]+\]"), ""),                         # the number of a footnote
    (re.compile(r"`([^`]+)`"), r"\1"),
]
_BLOCK = re.compile(r"^\s*(?::::.*|</?details>|-{3,}|\*{3,}|_{3,})\s*$", re.I)
_TAGS = re.compile(r"</?(?:details|summary)>", re.I)
TAG = re.compile(r"(?:(?<=\s)|^)#([^\W\d_][\w\-/]{0,40})", re.UNICODE)
CHECK = re.compile(r"^(\s*)[-*+]\s+\[([ xX])\]\s+(.*)$")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"^\s{0,3}(```|~~~)")


def plain(line):
    """A line without its Markdown marks. A row of a table: its cells, one after the other; its rule (|---|): nothing."""
    if line.lstrip().startswith("|"):
        if tables.is_rule(line):
            return ""
        line = " · ".join(tables.words(line[a:b]).replace("\n", " ") for a, b in tables.cells(line) if b > a)
    if _BLOCK.match(line):                                    # « ::: warn », « <details> »: how it looks, not what it says
        return ""
    line = _MARK.sub("", _TAGS.sub("", comments.without_refs(line)), count=1)
    for pattern, repl in _INLINE:
        line = pattern.sub(repl, line)
    return line.strip()


def lines_outside_code(content):
    """(index, line) of the lines that are not inside a ``` block, nor in the metadata of the file."""
    inside = False
    head = (content or "")[:comments.front(content)].count("\n")
    for i, line in enumerate((content or "").split("\n")):
        if i < head:                                          # the metadata of the file
            continue
        if FENCE.match(line):
            inside = not inside
            continue
        if not inside:
            yield i, line


def title_of(content):
    """The first line with words in it, without its marks ("# Courses" → "Courses")."""
    for line in (content or "")[comments.front(content):].split("\n"):
        text = plain(line)
        if text:
            return text[:TITLE_MAX].strip()
    return ""


def preview(content, limit=160):
    """The first words after the title, on one line (what the list shows under the title)."""
    seen_title = False
    out = []
    for _i, line in lines_outside_code(comments.split(content)[0]):
        text = plain(line)
        if not text:
            continue
        if not seen_title:
            seen_title = True
            continue
        out.append(text)
        if sum(len(x) for x in out) > limit:
            break
    return " ".join(out)[:limit]


def tags(content):
    """The #tags of a note (see _tags), kept: a list asks for them again at every redraw"""
    return list(_tags(content))


@lru_cache(maxsize=512)
def _tags(content):
    """The #tags of a note, without the # and in lower case, each once (headings are not tags: "# Titre")."""
    found = []
    for _i, line in lines_outside_code(content):
        if re.match(r"^\s{0,3}#{1,6}\s", line):
            line = re.sub(r"^\s{0,3}#{1,6}\s", "", line)
        line = re.sub(r"`[^`]*`|\]\([^)]*\)|https?://\S+", " ", line)
        for match in TAG.finditer(line):
            tag = match.group(1).rstrip("-/").lower()
            if tag and tag not in found:
                found.append(tag)
    return found


def checklist(content):
    """(done, total) of the checklist items."""
    done = total = 0
    for _i, line in lines_outside_code(content):
        m = CHECK.match(line)
        if m:
            total += 1
            done += m.group(2) in "xX"
    return done, total


def open_items(content):
    """The unchecked checklist items, in order: what « Envoyer vers Tâches » takes."""
    return [plain(m.group(3)) for _i, line in lines_outside_code(content)
            for m in [CHECK.match(line)] if m and m.group(2) == " " and plain(m.group(3))]


def images(content):
    """The images the note shows: [(alt, path)], attachments (relative paths) and web images alike."""
    return [(m.group(1), m.group(2)) for _i, line in lines_outside_code(content) for m in IMAGE.finditer(line)]


def is_attachment(path):
    return not re.match(r"^[a-z][a-z0-9+.-]*:", path or "", re.I)


LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def files(content):
    """The files attached to the note that are not images: [(label, path)] (« 📎 rapport.pdf »)."""
    return [(m.group(2).replace("📎", "").strip(), m.group(3)) for _i, line in lines_outside_code(content)
            for m in LINK.finditer(line) if not m.group(1) and is_attachment(m.group(3))
            and not m.group(3).startswith("#")]


def attachments(content):
    """Every attachment the note links (images and files), in order."""
    return [m.group(3) for _i, line in lines_outside_code(content) for m in LINK.finditer(line)
            if is_attachment(m.group(3)) and not m.group(3).startswith("#")]


def _tag_pattern(tag, nested):
    # « #tag » as a word, whatever its case; nested: « #tag/sous » too
    tail = r"(?=$|[^\w\-/]|/)" if nested else r"(?=$|[^\w\-/])"
    return re.compile(r"(?:(?<=\s)|^)#" + re.escape(tag) + tail, re.IGNORECASE | re.UNICODE)


def _outside_inline_code(line, fn):
    parts = re.split(r"(`[^`]*`)", line)
    return "".join(p if p.startswith("`") and p.endswith("`") and len(p) > 1 else fn(p) for p in parts)


def rename_tag(content, old, new):
    """#old (and #old/…) becomes #new, outside code; the rest of the text stays exactly as it was."""
    pattern = _tag_pattern(old, True)
    lines = (content or "").split("\n")
    for i, line in lines_outside_code(content):
        lines[i] = _outside_inline_code(line, lambda part: pattern.sub("#" + new, part))
    return "\n".join(lines)


def remove_tag(content, tag):
    """#tag goes from the text (with the space before it); a line left empty by it goes too."""
    pattern = re.compile(r"[ \t]?" + _tag_pattern(tag, False).pattern, re.IGNORECASE | re.UNICODE)
    lines = (content or "").split("\n")
    drop = set()
    for i, line in lines_outside_code(content):
        changed = _outside_inline_code(line, lambda part: pattern.sub("", part))
        if changed != line and not changed.strip():
            drop.add(i)
        lines[i] = changed
    return "\n".join(line for i, line in enumerate(lines) if i not in drop)


def read(content):
    """The text as one reads it, without the comments of its margin (what is printed, sent, given to Ornis)."""
    return comments.bare(content)


def carry(before, after):
    """What Ornis wrote in place of a note or of a passage, with the metadata and the comments it was not shown."""
    return comments.carry(before, after, lambda line: re.findall(r"[^\W_]+", plain(line).lower()))


def body(content):
    """The text after the title."""
    lines = (content or "")[comments.front(content):].split("\n")
    for i, line in enumerate(lines):
        if plain(line):
            return "\n".join(lines[i + 1:]).lstrip("\n")
    return ""


def add_tag(content, tag):
    """#tag at the end of the note (on its line of tags when it has one)."""
    if tag.lower() in tags(content):
        return content
    text, tail = comments.split(content)                  # the threads of its comments stay the end of the file
    text = text.rstrip()
    last = text.split("\n")[-1]
    return text + (" #" if re.fullmatch(r"(#[^\W\d_][\w\-/]*\s*)+", last) else "\n\n#") + tag + "\n" + ("\n" + tail.lstrip("\n") if tail else "")


def said(content):
    """The text one reads in a note: neither its marks, nor its code, nor its comments."""
    lines = (comments.without_refs(plain(line)).strip() for _i, line in lines_outside_code(comments.split(content)[0]))
    return "\n".join(line for line in lines if line)


def count(text):
    """How many words (« aujourd'hui » and « rendez-vous » are one)."""
    return len(re.findall(r"[^\W_]+(?:['’\-][^\W_]+)*", text))
