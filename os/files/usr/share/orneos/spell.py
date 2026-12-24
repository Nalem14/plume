"""Spelling, as you type, in the composer of Plume and in Notes: misspelt words get a red wavy line (drawn over the text
by RichEditor.qml and by Notes' Waves.qml: nothing goes into the text), and a right click on one offers corrections,
« Ajouter au dictionnaire » and « Ignorer ». Notes says which parts of a line are not words (lines: marks, addresses, code).

French, English and German, read from word lists with their frequency (dictionaries/, pyspellchecker's, MIT):
nothing leaves the computer, and nothing more to install on Windows, macOS or Linux. The language of the
message is found by its common words (a message in English written from a French Plume is checked in English);
the language of Plume is always loaded, the others only when a message is in them.

What is not checked: words with a capital (names, companies, acronyms; at the start of a sentence a capital is
checked), words with digits, addresses and links, the word being typed (until a space or a pause), and the
words of the personal dictionary (pref_spell_words, kept with the settings; one for every module of Plume).
"""
import gzip
import json
import re
import threading
import unicodedata
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtQuick import QQuickTextDocument

from qtext import units, whole

HERE = Path(__file__).resolve().parent / "dictionaries"
LANGS = ("fr", "en", "de")
# common words that tell the language of a text (a handful is enough: they make most of any text)
STOPWORDS = {
    "fr": {"le", "la", "les", "et", "est", "je", "vous", "pour", "pas", "que", "des", "une", "un", "du", "dans",
           "sur", "avec", "nous", "il", "elle", "ce", "qui", "mais", "bonjour", "merci", "au", "aux", "en", "ne"},
    "en": {"the", "and", "is", "you", "to", "of", "for", "that", "it", "with", "on", "are", "this", "be", "we",
           "have", "your", "will", "can", "hi", "hello", "thanks", "please", "regards", "best", "a", "an", "in"},
    "de": {"der", "die", "das", "und", "ist", "ich", "sie", "nicht", "mit", "zu", "den", "ein", "eine", "für",
           "auf", "es", "wir", "dem", "sind", "hallo", "danke", "bitte", "grüße", "gruß", "liebe", "von", "auch"},
}
# what mail is written with, and the dictionaries lack
EXTRA = {
    "fr": {"mail", "mails", "email", "emails", "e-mail", "e-mails", "visio", "visios", "ok", "pj", "webinaire",
           "webinaires", "newsletter", "newsletters", "wifi", "wi-fi", "smartphone", "smartphones", "tchat", "cc",
           "cci", "rdv", "orneos", "plume", "ornis", "covoiturage", "télétravail", "lien", "liens", "spam", "spams",
           "cdlt", "bisous", "bizz", "coucou", "mdr", "lol", "btw", "asap"},
    "en": {"ok", "okay", "email", "emails", "e-mail", "wifi", "orneos", "plume", "ornis", "asap", "fyi", "btw",
           "lol", "cc", "bcc", "webinar", "webinars"},
    "de": {"ok", "okay", "email", "emails", "e-mail", "wlan", "wifi", "orneos", "plume", "ornis", "lg", "vg",
           "mfg", "cc", "bcc", "webinar", "webinare", "homeoffice"},
}
ELISIONS = {"l", "d", "j", "m", "n", "s", "t", "c", "qu", "jusqu", "lorsqu", "puisqu", "quoiqu", "quelqu", "presqu"}
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)
SKIP = re.compile(r"\S+@\S+|(?:https?://|www\.)\S+|\S*[/\\]\S*|\S*\d\S*", re.UNICODE)
current = None                   # the Speller of this process: the modules of Plume share its dictionaries and its words
LETTERS = "abcdefghijklmnopqrstuvwxyzàâäçéèêëîïôöùûüÿœæß'-"


def fold(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def normal(word):
    """How a word is looked up: lower case, typographic apostrophe, œ and æ written out (the lists do)."""
    return word.lower().replace("’", "'").replace("œ", "oe").replace("æ", "ae")


class Dictionary:
    def __init__(self, lang):
        with gzip.open(HERE / f"{lang}.json.gz", "rt", encoding="utf-8") as f:
            self.words = json.load(f)
        for w in EXTRA.get(lang, ()):
            self.words.setdefault(w, 1000)
        self._folded = None
        self._lock = threading.Lock()

    def folded(self):
        """The most frequent word for each spelling without accents (deja → déjà), built on first use."""
        with self._lock:
            if self._folded is None:
                best = {}
                for w, n in self.words.items():
                    k = fold(w)
                    if k != w and (k not in best or n > self.words[best[k]]):
                        best[k] = w
                self._folded = best
            return self._folded


class Speller(QObject):
    """The dictionaries (loaded once, in the background) and the personal words."""
    loaded = Signal(str)
    wordsChanged = Signal()              # a word added or ignored, names known: every editor asks again
    _done = Signal(str, object)

    def __init__(self, store, ui_lang, parent=None, eager=True):
        """store: get/set of the settings (the personal words); eager: the dictionary of the interface is read at once."""
        super().__init__(parent)
        global current
        current = self
        self._store = store
        self.ui_lang = ui_lang if ui_lang in LANGS else "en"
        self._dicts = {}
        self._loading = set()
        self._ignored = set()
        self._names = set()
        self._personal = {normal(w) for w in (store.get("pref_spell_words", []) or []) if isinstance(w, str)}
        self._done.connect(self._loaded)
        if eager:
            self.load(self.ui_lang)

    # ---- dictionaries -----------------------------------------------------------------------------------
    def load(self, lang):
        if lang in self._dicts or lang in self._loading or lang not in LANGS:
            return
        self._loading.add(lang)

        def run():
            try:
                found = Dictionary(lang)
            except (OSError, ValueError):
                found = None
            self._done.emit(lang, found)
        threading.Thread(target=run, daemon=True).start()

    def _loaded(self, lang, found):
        self._loading.discard(lang)
        if found is not None:
            self._dicts[lang] = found
            self.loaded.emit(lang)

    def ready(self, lang):
        return lang in self._dicts

    def language_of(self, text):
        """The language of a text by its common words, or "" when it says too little."""
        counts = {lang: 0 for lang in LANGS}
        total = 0
        for m in WORD.finditer(text[:4000]):
            w = normal(m.group(0))
            total += 1
            for lang, words in STOPWORDS.items():
                if w in words:
                    counts[lang] += 1
        best = max(counts, key=counts.get)
        if counts[best] < 2 or counts[best] < total * 0.08:
            return ""
        return best

    def set_names(self, names):
        """Names of my contacts and of my addresses: right even at the start of a sentence."""
        self._names = {normal(w) for n in names for w in WORD.findall(n or "") if len(w) > 1}
        self.wordsChanged.emit()

    # ---- words ------------------------------------------------------------------------------------------
    def known(self, word, lang):
        w = normal(word)
        if w in self._personal or w in self._ignored or w in self._names:
            return True
        langs = [lang] if lang in self._dicts else []
        if self.ui_lang != lang and self.ui_lang in self._dicts:
            langs.append(self.ui_lang)
        if not langs:
            return True                          # nothing loaded yet: no red line rather than a wrong one
        for code in langs:
            words = self._dicts[code].words
            if w in words:
                return True
            if "'" in w:
                head, _, tail = w.partition("'")
                if code == "fr" and (head in ELISIONS or head + "'" in words) and (not tail or tail in words or self.known(tail, code)):
                    return True
                if code == "en" and head in words and tail in ("s", "t", "ll", "re", "ve", "d", "m"):
                    return True
                if code == "de" and head in words and tail == "s":
                    return True
        return False

    def suggestions(self, word, lang, count=5):
        lang = lang if lang in self._dicts else self.ui_lang
        found = self._dicts.get(lang)
        if found is None:
            return []
        w = normal(word)
        words = found.words
        ranked = {}
        accent = found.folded().get(fold(w))
        if accent and accent != w:
            ranked[accent] = words[accent] * 1000          # only the accents were missing: first
        first = self._edits(w)
        for c in first:
            if c in words and c != w:
                ranked[c] = max(ranked.get(c, 0), words[c] * (5 if fold(c) == fold(w) else 1))
        if len(ranked) < 3 and len(w) <= 12:
            for e in first:
                for c in self._edits(e):
                    if c in words and c != w and c not in ranked:
                        ranked[c] = words[c] / 50
        out = sorted(ranked, key=lambda c: -ranked[c])[:count]
        if word[:1].isupper():
            out = [c[:1].upper() + c[1:] for c in out]
        return out

    @staticmethod
    def _edits(w):
        splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
        deletes = [a + b[1:] for a, b in splits if b]
        swaps = [a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1]
        replaces = [a + c + b[1:] for a, b in splits if b for c in LETTERS]
        inserts = [a + c + b for a, b in splits for c in LETTERS]
        return set(deletes + swaps + replaces + inserts)

    def add(self, word):
        self._personal.add(normal(word))
        self._store.set("pref_spell_words", sorted(self._personal))
        self.wordsChanged.emit()

    def ignore(self, word):
        self._ignored.add(normal(word))
        self.wordsChanged.emit()

    # ---- texts -----------------------------------------------------------------------------------------
    def misspelt(self, text, lang, skip_end=-1):
        """(start, length) of each misspelt word of a paragraph; skip_end: the word ending there is being typed."""
        out = []
        skipped = [(m.start(), m.end()) for m in SKIP.finditer(text)]
        for m in WORD.finditer(text):
            start, end, word = m.start(), m.end(), m.group(0)
            if len(word) < 2 or any(a <= start < b for a, b in skipped) or end == skip_end:
                continue
            if any(ch.isupper() for ch in word[1:]):
                continue                                  # acronyms, CamelCase names
            if word[0].isupper():
                before = text[:start].rstrip()
                if before and before[-1] not in ".!?:…«\"(":
                    continue                              # a name, a company
            if not self.known(word, lang):
                out.append((start, end - start))
        return out


class Spell(QObject):
    """What QML calls: the misspelt words of an editor (drawn by RichEditor as red waves, never put in the text),
    the word under the mouse and its corrections, add, ignore. revision changes when the answer may have (a
    dictionary loaded, a word added): the editors ask again."""
    revisionChanged = Signal()

    def __init__(self, speller, parent=None):
        super().__init__(parent)
        self._speller = speller
        self._revision = 0
        self._langs = {}                 # the language of each editor's text
        self._last = (None, "")          # (document, its revision), its text
        self._read = {}                  # (language, line) -> its misspelt words: a long text is not read again at each key
        speller.loaded.connect(self._bump)
        speller.wordsChanged.connect(self._bump)

    def _bump(self, *_):
        self._revision += 1
        self._read.clear()
        self.revisionChanged.emit()

    @Property(int, notify=revisionChanged)
    def revision(self):
        return self._revision

    def _text(self, doc):
        """The text of the editor, read once for what is asked between two keys."""
        now = (id(doc), doc.revision())
        if self._last[0] != now:
            self._last = (now, doc.toPlainText())
        return self._last[1]

    def _lang(self, doc):
        text = self._text(doc)
        lang = self._speller.language_of(text) or self._langs.get(id(doc)) or self._speller.ui_lang
        self._langs[id(doc)] = lang
        for code in {lang, self._speller.ui_lang}:
            if not self._speller.ready(code):
                self._speller.load(code)      # revision changes once loaded
        return lang

    def lines(self, doc):
        """(position, words) of the paragraphs to check; the subclasses blank out (a space each) what is not words."""
        block = doc.begin()
        while block.isValid():
            yield block.position(), units(block.text())
            block = block.next()

    def _misspelt(self, text, lang, skip=-1):
        if skip >= 0:
            return self._speller.misspelt(text, lang, skip)
        if (lang, text) not in self._read:
            if len(self._read) > 20000:
                self._read.clear()
            self._read[lang, text] = self._speller.misspelt(text, lang)
        return self._read[lang, text]

    @Slot(QQuickTextDocument, result=str)
    def language(self, handle):
        return self._lang(handle.textDocument())

    @Slot(QQuickTextDocument, int, result="QVariantList")
    def ranges(self, handle, typing_at):
        """[[start, length]] of the misspelt words of the whole text; typing_at: the caret, when a word is being
        typed there (it waits for a space or a pause), else -1."""
        doc = handle.textDocument()
        lang = self._lang(doc)
        out = []
        for at, text in self.lines(doc):
            if text.strip():
                skip = typing_at - at if at <= typing_at <= at + len(text) else -1
                out.extend([at + a, n] for a, n in self._misspelt(text, lang, skip))
        return out

    @Slot(QQuickTextDocument, int, result="QVariantMap")
    def wordAt(self, handle, position):
        """{word, start, end, suggestions} when a misspelt word is at this position, else {}."""
        doc = handle.textDocument()
        lang = self._lang(doc)
        at, text = next(((p, t) for p, t in self.lines(doc) if p <= position <= p + len(t)), (0, ""))
        for start, length in self._misspelt(text, lang):
            if start <= position - at <= start + length:
                word = whole(text[start:start + length])
                return {"word": word, "start": at + start, "end": at + start + length,
                        "suggestions": self._speller.suggestions(word, lang)}
        return {}

    @Slot(str)
    def add(self, word):
        self._speller.add(word)

    @Slot(str)
    def ignore(self, word):
        self._speller.ignore(word)

    @Slot("QStringList")
    def names(self, names):
        self._speller.set_names(list(names))
