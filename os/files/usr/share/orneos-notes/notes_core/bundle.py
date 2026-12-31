"""The objects of Notes, made once: for its own window (notes.py) or for its module in Plume."""
from pathlib import Path

from module import Bundle
from notes_core.app import App
from notes_core.books import Books
from notes_core.capture import Capture
from notes_core import spelling
from notes_core.desk import Desk
from notes_core.drive import Drive
from notes_core.editor import EditorHelper
from notes_core.lender import Lender
from notes_core.library import Library
from notes_core.ornis import Ornis
from notes_core.theme import Theme

QML = Path(__file__).resolve().parent.parent / "qml"


def build(qt, quick=False, alone=False):
    """alone: in its own window (notes.py): it shows Ornis beside it itself (side.py); in Plume, Plume does"""
    theme = Theme(qt)
    app = App()
    library = Library(app)
    desk = Desk(app, library)
    ornis = Ornis(app, library)
    capture = Capture(app, library, ornis)
    books = Books(app, library, desk, theme)
    qt.aboutToQuit.connect(books.ornis.shut)
    qt.aboutToQuit.connect(books.press.shut)
    qt.aboutToQuit.connect(library.shutdown)

    def on_active():
        if library.stale(60):
            library.refresh()

    lender = Lender(app, library, books)
    side = None
    if alone:
        from notes_core.side import Side  # noqa: PLC0415
        side = Side(qt, app, lender)
    context = {"app": app, "theme": theme, "notes": library, "desk": desk, "ornis": ornis, "capture": capture,
               "spell": spelling.build(app), "drive": Drive(app, library), "books": books, "lender": lender, "ornisBeside": side,
               "editorHelper": EditorHelper(theme), "quickHelper": EditorHelper(theme), "journalHelper": EditorHelper(theme), "startQuick": quick}
    return Bundle("notes", app, context, QML / "NotesView.qml", QML / "Main.qml", on_active)
