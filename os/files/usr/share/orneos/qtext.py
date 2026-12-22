"""Positions in a text as Qt counts them (UTF-16: an emoji is two), for the code that reads a QTextDocument in Python
(where it is one). Without this, everything after an emoji was off by one: boxes, chips, matches, colours."""
import re

_WIDE = re.compile("[\U00010000-\U0010ffff]")


def units(text):
    """The text with one character per Qt position (an emoji becomes its two halves): for regular expressions and find()."""
    text = text or ""
    if text.isascii():
        return text
    return _WIDE.sub(lambda m: "".join(chr(int.from_bytes(m.group().encode("utf-16-le")[i:i + 2], "little")) for i in (0, 2)), text)


def whole(text):
    """A piece of units() as a normal text again."""
    return text if text.isascii() else text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
