"""A Talk message as Meet shows it: the placeholders of Talk ({mention-user1}, {file0}, {actor}…) replaced by
names and attachments, Talk's Markdown made into the small HTML subset a QML Text draws, everything else
escaped (nothing from the cloud ever reaches the view as markup).

render() returns {html, plain, files, poll, location, mentioned, emojiOnly}. Links in the HTML are ours:
  mention:<type>:<id>    a person, a group, a team (QML opens the person)
  file:<id>              an attachment (QML opens or saves it)
  https://…              a link in the text (opened in the browser)
"""
import html
import json
import re
import urllib.parse

URL = re.compile(r"(?<![^\W_])(?<![/\"'=])https?://[^\s<>\"'\x00-\x04]+")
NAMED = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\((https?://(?:[^()\s\"'<>\x00-\x04]|\([^()\s\"'<>\x00-\x04]*\))+)\)")
ANGLED = re.compile(r"&lt;(https?://[^\s<>\"'\x00-\x04]+?)&gt;")
EMOJI = re.compile(r"^(?:[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍\U0001F3FB-\U0001F3FF\s])+$")
TOKEN = re.compile(r"\{([a-z0-9-]+)\}")


def _address(found, before=""):
    """Where an address of the text ends: not the punctuation of the sentence, nor the « ) » it stands in, nor the marks
    of a bold around it; its own parentheses stay (…/Paris_(Texas))."""
    url = re.split(r"&[lg]t;|\]\(", found)[0]
    while url:
        last = url[-1]
        if last == ";" and re.search(r"&\w+;$", url):
            break                                          # an « & » of the address (escaped)
        if last in ".,;:!?*~" or (last == "_" and before == "_") or \
                (last == ")" and url.count(")") > url.count("(")) or (last == "]" and url.count("]") > url.count("[")):
            url = url[:-1]
        else:
            break
    return url if len(url) > len("https://") else ""


def first_url(text):
    """The first web address of a plain text, as the message shows it, or ""."""
    for m in URL.finditer(html.escape(text, quote=False)):
        url = _address(m.group(0), text[m.start() - 1:m.start()])
        if url:
            return html.unescape(url)
    return ""


def _link(url, label, accent):
    return f'<a href="{url}" style="color:{accent}">{label}</a>'


def _addresses(text, accent, keep=lambda link: link):
    def one(m):
        url = _address(m.group(0), text[m.start() - 1:m.start()])
        return keep(_link(url, url, accent)) + m.group(0)[len(url):] if url else m.group(0)
    return URL.sub(one, text)


def _inline(text, accent):
    """Markdown of one line (already escaped): code, bold, italic, strike, links. Code and addresses are put aside first:
    the « _ » and « * » they hold are theirs (…/__init__.py is not a word in bold), and a link never stands in another."""
    kept = []

    def keep(piece):
        kept.append(piece)
        return f"\x00{len(kept) - 1}\x00"

    def styles(text):
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)
        text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
        text = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<i>\1</i>", text)
        return re.sub(r"~~(.+?)~~", r"<s>\1</s>", text)
    text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{m.group(1)}</code>"), text)
    # no quote in an address: it stays an address
    text = NAMED.sub(lambda m: keep(_link(m.group(2), m.group(1) if "://" in m.group(1) else styles(m.group(1)), accent)), text)
    text = ANGLED.sub(lambda m: keep(_link(m.group(1), m.group(1), accent)), text)
    text = styles(_addresses(text, accent, keep))
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], text)
    return text


TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
LIST_ITEM = re.compile(r"^(\s*)(?:([-*+])|(\d+)[.)])\s+(.*)$")
RULE = re.compile(r"^\s{0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")


def _cells(line):
    """The cells of a row of a table: « | a | b | », pipes escaped as « \\| » kept in their cell."""
    line = line.strip().replace("\\|", "\x02")
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip().replace("\x02", "|") for c in line.split("|")]


# A table or a rule is never drawn by Qt's rich text (a <table> in a TextEdit sized by its own width froze Plume on
# Intel Macs, Qt 6.9: the layout and the width answered each other forever). They leave the HTML as blocks, between
# two BLOCK marks: « \x03{json}\x03 », that MessageRow draws itself (MarkdownBlocks.qml). A message without one keeps
# the HTML alone, as before.
BLOCK = "\x03"


def _table(head, rule, rows, accent):
    """A Markdown table as data: the cells' HTML (inline Markdown), their plain text (to measure), the alignment."""
    aligns = []
    for c in _cells(rule):
        left, right = c.startswith(":"), c.endswith(":")
        aligns.append("center" if left and right else "right" if right else "left")
    width = len(aligns)

    def row(cells):
        return [(cells + [""] * width)[:width][i] for i in range(width)]
    return {"kind": "table", "aligns": aligns,
            "rows": [[_inline(c, accent) for c in row(_cells(r))] for r in [head] + rows]}


def _list(items, accent):
    """Items [(indent, tag, start, text)] as nested lists: deeper indentation, a list inside the item above."""
    out, stack = [], []          # stack: (indent, tag)

    def close_to(indent):
        while stack and stack[-1][0] > indent:
            out.append(f"</li></{stack.pop()[1]}>")
    for indent, tag, start, body in items:
        close_to(indent)
        if stack and stack[-1][0] == indent and stack[-1][1] != tag:      # « - » after « 1. » at the same depth
            out.append(f"</li></{stack.pop()[1]}>")
        if not stack or stack[-1][0] < indent:
            first = f' start="{start}"' if tag == "ol" and start not in (None, 1) else ""
            out.append(f"<{tag}{first}><li>")
            stack.append((indent, tag))
        else:
            out.append("</li><li>")
        task = re.match(r"^\[([ xX])\]\s+(.*)$", body)
        if task:
            body = ("☑ " if task.group(1) != " " else "☐ ") + task.group(2)
        out.append(_inline(body, accent))
    close_to(-1)
    return "".join(out)


def markdown(text, accent="#002FA7", markdown_on=True, colors=None, blocks=None):
    """Markdown (escaped first) to HTML, as a bot or a person writes it: blocks of code, quotes, nested lists and
    task lists, headings, then inline. Tables and rules go to `blocks` (a placeholder « \x04n\x04 » where they
    stand); without a list for them, a table stays its text."""
    colors = colors or dict(LIGHT, accent=accent)
    text = text.replace("\x00", "")                # our own mark (_inline)
    text = html.escape(text, quote=False)
    if not markdown_on:
        return _addresses(text, accent).replace("\n", "<br>")
    out, block, in_code, items = [], [], False, []

    def flush_list():
        if items:
            out.append(_list(items, accent))
            items.clear()
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.strip().startswith("```"):
            if in_code:
                out.append("<pre>" + "\n".join(block) + "</pre>")
                block, in_code = [], False
            else:
                flush_list()
                in_code = True
            continue
        if in_code:
            block.append(line)
            continue
        # a table: a row of cells, then its rule « |---|:---:| », then its rows
        if blocks is not None and "|" in line and i < len(lines) and TABLE_RULE.match(lines[i]) and "|" in lines[i]:
            flush_list()
            rule, rows = lines[i], []
            i += 1
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(lines[i])
                i += 1
            blocks.append(_table(line, rule, rows, accent))
            out.append(f"\x04{len(blocks) - 1}\x04")
            continue
        m = LIST_ITEM.match(line)
        if m:
            indent = len(m.group(1).replace("\t", "    "))
            items.append((indent, "ol" if m.group(3) else "ul", int(m.group(3)) if m.group(3) else None, m.group(4)))
            continue
        if items and line.startswith(("  ", "\t")) and line.strip():     # the next line of an item
            indent, tag, start, body = items[-1]
            items[-1] = (indent, tag, start, body + " " + line.strip())
            continue
        flush_list()
        if RULE.match(line) and blocks is not None:
            blocks.append({"kind": "rule"})
            out.append(f"\x04{len(blocks) - 1}\x04")
        elif line.startswith("&gt;"):
            quote = colors["quote"]
            out.append(f'<span style="color:{quote}">▎ {_inline(line[4:].lstrip(), accent)}</span><br>')
        elif HEADING.match(line):
            level, title = HEADING.match(line).groups()
            size = {1: "x-large", 2: "large"}.get(len(level))
            title = _inline(title, accent)
            out.append(f'<span style="font-size:{size}"><b>{title}</b></span><br>' if size else f"<b>{title}</b><br>")
        else:
            out.append(_inline(line, accent) + "<br>")
    if in_code:
        out.append("<pre>" + "\n".join(block) + "</pre>")
    flush_list()
    result = "".join(out)
    # a list or a block already starts on its own line; a table or a rule stands alone
    result = re.sub(r"<br>(<(?:ul|ol|pre)[\s>])", r"\1", result)
    result = re.sub(r"(?:<br>)*(\x04\d+\x04)(?:<br>)?", r"\1", result)
    return result[:-4] if result.endswith("<br>") else result


def _file(p):
    return {
        "id": str(p.get("id", "")), "name": p.get("name", ""), "mime": p.get("mimetype", ""),
        "size": int(p.get("size") or 0), "path": p.get("path", ""), "link": p.get("link", ""),
        "preview": p.get("preview-available") == "yes", "width": int(p.get("width") or 0),
        "height": int(p.get("height") or 0), "blurhash": p.get("blurhash", ""),
        "writable": bool(int(p.get("permissions") or 0) & 2),
    }


GUEST_FILE = re.compile(r"/apps/meet/file/([a-z0-9]{4,30})/")


def guest_token(message, p):
    m = GUEST_FILE.search(str(p.get("link") or ""))
    return str(p.get("conversation") or message.get("token") or (m.group(1) if m else ""))


def guest_file_url(server, fid, size=0):
    """The address of a guest's file ("gf:<conversation>:<signed id>") on Meet's app, or of its preview at that size"""
    _, token, signed = (fid.split(":", 2) + ["", ""])[:3]
    query = f"?x={size}&y={size}" if size else ""
    return f"{server}/index.php/apps/meet/file/{urllib.parse.quote(token)}/{urllib.parse.quote(signed)}{query}"


def _guest_file(p, message):
    """A guest's file: its id says where to ask for it ("gf:<conversation>:<signed id>", images.py and Library.download)"""
    f = _file(p)
    f["id"] = f"gf:{guest_token(message, p)}:{f['id']}"
    f["path"] = ""
    return f


# themed=True: the colours are marks the view fills from its theme and the place of the message (MessageRow.paint):
# our own message is a Klein bubble one to one, a plain row in a group; light or dark. A mention is a chip, as in
# Slack: the accent's tint, saffron when it names us (or the whole conversation).
THEMED = {"accent": "~acc~", "quote": "~quo~", "chip": "~chf~", "chipBg": "~chb~", "me": "~mef~", "meBg": "~meb~",
          "line": "~lin~", "head": "~thb~"}
LIGHT = {"accent": "#002FA7", "quote": "#7A8699", "chip": "#002FA7", "chipBg": "#DCE3F7", "me": "#7A5200", "meBg": "#FBE3A6",
         "line": "#D5DBE5", "head": "#EEF1F7"}


def render(message, me="", accent="#002FA7", mention="#002FA7", themed=False):
    """The parts of one Talk message for the view."""
    colors = THEMED if themed else dict(LIGHT, accent=accent, chip=mention)
    accent = colors["accent"]
    params = message.get("messageParameters") or {}
    if isinstance(params, list):                 # Talk sends [] for none
        params = {}
    text = message.get("message") or ""
    files, poll, location, mentioned = [], None, None, False
    names = {}
    for key, p in params.items():
        if not isinstance(p, dict):
            continue
        kind = p.get("type")
        if kind == "file":
            files.append(_file(p))
        elif kind == "talk-attachment" and GUEST_FILE.search(str(p.get("link") or "")):              # sent by a guest (Meet's GuestFileController): kept by our app, not Talk
            files.append(_guest_file(p, message))
        elif kind == "talk-poll":
            poll = {"id": str(p.get("id", "")), "question": p.get("name", "")}
        elif kind == "geo-location":
            location = {"name": p.get("name", ""), "lat": p.get("latitude", ""), "lon": p.get("longitude", "")}
        if kind in ("user", "guest", "email", "user-group", "group", "circle", "call", "federated_user"):
            names[key] = p
            if (kind == "user" and p.get("id") == me) or kind == "call":
                mentioned = mentioned or key.startswith("mention")

    # plain text (for previews, notifications, copy): the names in place of the placeholders
    def plain_token(m):
        p = params.get(m.group(1))
        if not isinstance(p, dict):
            return m.group(0)
        if p.get("type") in ("file", "talk-attachment"):
            return p.get("name", "")
        name = p.get("name", "")
        return ("@" + name) if m.group(1).startswith("mention") else name
    plain = TOKEN.sub(plain_token, text)

    # html: placeholders become marks that survive the escaping, then links and chips
    marks = {}

    def mark(m):
        key = m.group(1)
        if key not in params or not isinstance(params[key], dict):
            return m.group(0)
        marks[key] = params[key]
        return f"\x01{key}\x01"
    marked = TOKEN.sub(mark, text)
    blocks = []
    body = markdown(marked, accent, message.get("markdown", True) is not False, colors, blocks)

    def chip(m):
        p = marks.get(m.group(1), {})
        kind = p.get("type", "")
        name = html.escape(p.get("name", ""))
        if kind in ("file", "talk-attachment"):
            fid = _guest_file(p, message)["id"] if kind == "talk-attachment" and GUEST_FILE.search(str(p.get("link") or "")) else str(p.get("id", ""))
            return f'<a href="file:{html.escape(fid)}" style="color:{accent}">{name}</a>'
        if m.group(1).startswith("mention") or m.group(1) == "actor" or kind in ("user", "guest", "call", "user-group", "circle"):
            target = f'mention:{html.escape(kind)}:{html.escape(str(p.get("id", "")))}'
            if not m.group(1).startswith("mention"):     # {actor} of a line of Talk: the name, as a link
                return f'<a href="{target}" style="color:{colors["chip"]};text-decoration:none">{name}</a>'
            ours = kind == "call" or (kind == "user" and p.get("id") == me)
            fg, bg = (colors["me"], colors["meBg"]) if ours else (colors["chip"], colors["chipBg"])
            return (f'<a href="{target}" style="color:{fg};text-decoration:none">'
                    f'<span style="color:{fg};background-color:{bg};font-weight:600">&#8239;@{name}&#8239;</span></a>')
        return name
    body = re.sub(r"\x01([a-z0-9-]+)\x01", chip, body)
    if blocks:
        for b in blocks:
            if b["kind"] == "table":
                b["rows"] = [[re.sub(r"\x01([a-z0-9-]+)\x01", chip, c) for c in r] for r in b["rows"]]
                b["plain"] = [[html.unescape(re.sub(r"<[^>]+>", "", c)) for c in r] for r in b["rows"]]
        body = re.sub(r"\x04(\d+)\x04", lambda m: BLOCK + json.dumps(blocks[int(m.group(1))], ensure_ascii=False) + BLOCK, body)
    # a message that is only a file or a poll: its card says it all
    if (files or poll) and TOKEN.fullmatch(text.strip() or "x"):
        body = ""
    stripped = plain.strip()
    emoji_only = bool(stripped) and len(stripped) <= 12 and bool(EMOJI.match(stripped))
    return {"html": body, "plain": plain, "files": files, "poll": poll, "location": location,
            "mentioned": mentioned, "emojiOnly": emoji_only}
