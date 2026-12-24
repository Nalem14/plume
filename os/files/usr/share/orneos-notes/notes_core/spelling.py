"""Spelling in a note (the checker is Plume's, orneos/spell.py): what its Markdown holds beside words is not checked: the
marks, the addresses of links, #tags, @people, `code` and formulas, a block of code, a table (its cells are checked where
one writes in them), the tags of a fold, a name the note uses inside a sentence. The words keep their place: what is taken out becomes spaces.

The personal dictionary is Plume's when Notes is its module; alone (Orneos OS) it is kept with the settings of Notes.
"""
import functools
import re

from PySide6.QtCore import Slot
from PySide6.QtQuick import QQuickTextDocument

import spell
from notes_core.editor import CALLOUT, COMMENT, FENCE, FOOT, MATH, TABLE, TAG, URL
from qtext import units

CODE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
MENTION = re.compile(r"@\[[^\]]*\]\([^)]*\)")
TARGET = re.compile(r"(?<=\])\([^)\s]*(?:\s+\"[^\"]*\")?\)")          # the address of a link, not its words
HTML = re.compile(r"</?[a-zA-Z]+>")
LEAD = re.compile(r"^\s*(?:>\s?)*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s)?|\d+[.)]\s+)?")
MARKS = re.compile(r"[*~=|\[\]>]")
# a capital inside a sentence, or after « Présents : »: someone, a company, a place
NAMED = re.compile(r"(?<=[\w,;&:] )[A-ZÀ-ÖØ-Þ][\w'’-]*\w")
OUT = (CODE, MATH, COMMENT, MENTION, TARGET, URL, TAG, FOOT, HTML, LEAD, MARKS)


@functools.lru_cache(maxsize=20000)
def bare(line):
    """A line with a space for each character that is not one of its words."""
    for pattern in OUT:
        line = pattern.sub(lambda m: " " * len(m.group(0)), line)
    return line


class Words:
    """The settings a Speller keeps its personal words in, on those of Notes."""
    def __init__(self, app):
        self._app = app

    def get(self, _key, default=None):
        return self._app.pref("spell_words") or default

    def set(self, _key, value):
        self._app.setPref("spell_words", value)


class NoteSpell(spell.Spell):
    _from, _to = 0, 1 << 30             # what is in sight: a long note is not read whole at each key
    _named = (None, frozenset())

    def _names(self):
        """The names of the note: right at the start of a line too (« Inès : préparer la page »)."""
        now, text = self._last
        if self._named[0] != now:
            self._named = (now, frozenset(NAMED.findall(text)))
        return self._named[1]

    def _misspelt(self, text, lang, skip=-1):
        found = super()._misspelt(text, lang, skip)
        return [r for r in found if spell.whole(text[r[0]:r[0] + r[1]]) not in self._names()] if found else found

    @Slot(QQuickTextDocument, int, int, int, result="QVariantList")
    def within(self, handle, typing_at, start, end):
        """ranges(), between two places of the text."""
        self._from, self._to = start, end
        try:
            return [r for r in self.ranges(handle, typing_at) if r[0] + r[1] >= start and r[0] <= end]
        finally:
            self._from, self._to = 0, 1 << 30

    def lines(self, doc):
        whole = units(self._text(doc))
        code = front = False
        at = 0
        for n, text in enumerate(whole.split("\n")):
            if n == 0 and text.strip() == "---":
                front = "\n---" in whole[3:]
            elif front:
                front = text.strip() != "---"
            elif FENCE.match(text):
                code = not code
            elif at + len(text) >= self._from and not code and not TABLE.match(text) and not CALLOUT.match(text):
                yield at, bare(text)
            at += len(text) + 1
            if at > self._to:
                return


def build(app):
    """In Plume, its own checker (the same dictionaries in memory, the same words added); alone, one that reads a
    dictionary when a note is first checked."""
    return NoteSpell(spell.current or spell.Speller(Words(app), app.lang, eager=False))
