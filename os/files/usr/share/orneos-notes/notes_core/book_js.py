"""What the Book mode of Notes needs of JavaScript, so that a book reads the same here and on the web (js/livre-*.js): its regular
expressions (`rx` turns one, written as it is there, into Python's: \\s, \\w, \\b, \\p{…}, « . » and « $ » do not mean the same thing in both),
its trim, its numbers, its order of texts. The two are compared on the same inputs by os/tests/notes/booktwin.py.
"""
import json
import math
import re
import sys
import unicodedata
from functools import lru_cache

SPACES = "\t\n\x0b\x0c\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
SPACE_SET = "\t\n\x0b\x0c\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
WORD = "A-Za-z0-9_"


@lru_cache(None)
def _ranges(kind):
    """The characters of a Unicode category (« L », « N », « Lu ») as the inside of a [ ]"""
    out, start = [], None
    for code in range(0x323B0):
        if 0xD800 <= code < 0xE000:
            inside = False
        else:
            inside = unicodedata.category(chr(code)).startswith(kind)
        if inside and start is None:
            start = code
        elif not inside and start is not None:
            out.append((start, code - 1))
            start = None
    if start is not None:
        out.append((start, 0x323AF))
    return "".join(re.escape(chr(a)) if a == b else f"{re.escape(chr(a))}-{re.escape(chr(b))}" for a, b in out)


def _translate(src):
    out, i, inside, n = [], 0, False, len(src)
    while i < n:
        ch = src[i]
        if ch == "\\":
            nxt = src[i + 1]
            if nxt in "pP":
                end = src.index("}", i)
                chars = _ranges(src[i + 3:end])
                out.append(chars if inside else f"[{'^' if nxt == 'P' else ''}{chars}]")
                i = end + 1
                continue
            if nxt == "s":
                out.append(SPACES if inside else f"[{SPACES}]")
            elif nxt == "S":
                if inside:                              # only ever « [\s\S] »: anything
                    out.append("\\S")
                else:
                    out.append(f"[^{SPACES}]")
            elif nxt == "d":
                out.append("0-9" if inside else "[0-9]")
            elif nxt == "w":
                out.append(WORD if inside else f"[{WORD}]")
            elif nxt == "W":
                out.append(f"[^{WORD}]")
            elif nxt == "b":
                out.append(f"(?:(?<=[{WORD}])(?![{WORD}])|(?<![{WORD}])(?=[{WORD}]))")
            elif nxt == "/":
                out.append("/")
            else:
                out.append(src[i:i + 2])
            i += 2
            continue
        if inside:
            if ch == "]":
                inside = False
            elif ch == "[":
                ch = "\\["
            out.append(ch)
        elif ch == "[":
            inside = True
            out.append(ch)
            if src[i + 1] == "^":
                out.append("^")
                i += 1
        elif ch == ".":
            out.append("[^\n\r\u2028\u2029]")
        elif ch == "$":
            out.append("\\Z")
        else:
            out.append(ch)
        i += 1
    return "".join(out).replace(f"[{SPACES}\\S]", "[\\s\\S]")


@lru_cache(None)
def rx(src, flags=""):
    """A regular expression of js/livre-*.js, without its slashes; flags: « i », « m » (« ^ » only)"""
    source = _translate(src)
    if "m" in flags:
        source = source.replace("\\Z", "(?=\n|\\Z)")
    return re.compile(source, (re.I if "i" in flags else 0) | (re.M if "m" in flags else 0))


def trim(s):
    return s.strip(SPACE_SET)


def rtrim(s):
    return s.rstrip(SPACE_SET)


def ltrim(s):
    return s.lstrip(SPACE_SET)


def squash(s):
    """.replace(/\\s+/g, ' ').trim()"""
    return trim(rx(r"\s+").sub(" ", s))


def size(s):
    """A text's length as JavaScript counts it: an emoji is two"""
    return len(s) if s.isascii() else len(s) + sum(c > "\uffff" for c in s)


def head(s, n):
    """.slice(0, n), an emoji never cut in two"""
    if size(s) <= n:
        return s
    out, k = [], 0
    for c in s:
        k += 2 if c > "\uffff" else 1
        if k > n:
            break
        out.append(c)
    return "".join(out)


def order(s):
    """What sorts texts as JavaScript's < does"""
    return s.encode("utf-16-be", "surrogatepass")


def number(s):
    """+s, for what is written like a number"""
    value = float(s)
    if value.is_integer() and abs(value) <= 2 ** 53:
        return int(value)
    return value


def show(v):
    """String(v)"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        text = repr(v)
        if "e" in text:
            base, _, power = text.partition("e")
            power = int(power)
            if -7 < power < 0:                           # Python goes to 1e-05 where JavaScript still writes 0.00001
                return format(v, f".{len(base.replace('-', '').replace('.', '')) - 1 - power}f")
            return f"{base}e{'+' if power > 0 else '-'}{abs(power)}"
        return text
    if isinstance(v, list):
        return ",".join(show(x) for x in v)
    return str(v)


def quoted(s):
    return json.dumps(s, ensure_ascii=False)


def rounded(x):
    """Math.round"""
    return math.floor(x + 0.5)


def num(value):
    """A number typed by someone, else 0"""
    try:
        return float(str(value).strip().replace(",", ".") or 0)
    except ValueError:
        return 0.0


def whole_number(value):
    return int(num(value))


intern = sys.intern
