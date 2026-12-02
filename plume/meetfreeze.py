"""Meet's window without a cloud (a stub in place of Talk), messages injected: does opening a conversation, typing
and selecting in the composer block the event loop? A watchdog dumps every thread's stack after 20 s of silence.
Usage: python plume/ci/meetfreeze.py <dir of orneos-meet> <dir of orneos> [out dir]"""
import faulthandler
import os
import sys
import threading
import time

MEET, ORNEOS = sys.argv[1], sys.argv[2]
OUT = sys.argv[3] if len(sys.argv) > 3 else "."
sys.path[:0] = [MEET, ORNEOS]
os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"

from PySide6.QtCore import QEventLoop, QObject, QPoint, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWebEngineQuick import QtWebEngineQuick  # noqa: E402

beats = [time.time()]
stage = ["start"]


def dog():
    while True:
        time.sleep(2)
        if time.time() - beats[-1] > 20:
            print(f"FREEZE during « {stage[0]} »: event loop blocked {round(time.time() - beats[-1])} s", flush=True)
            faulthandler.dump_traceback(all_threads=True)
            os._exit(3)


threading.Thread(target=dog, daemon=True).start()

import system  # noqa: E402
from meet_core import bundle  # noqa: E402

REPORT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "meetfreeze.txt"), encoding="utf-8").read()


class StubTalk:
    user, server, password = "me", "https://cloud.invalid", ""

    def __getattr__(self, name):
        return lambda *a, **k: (0, None)


def msg(i, who, text, params=None):
    return {"id": i, "token": "", "actorType": "users", "actorId": who, "actorDisplayName": who.title(),
            "timestamp": 1764680000 + i * 60, "message": text, "messageParameters": params or {},
            "systemMessage": "", "messageType": "comment", "reactions": {}, "markdown": True}


def pump(seconds):
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


QtWebEngineQuick.initialize()
qt = QGuiApplication(sys.argv)
QQuickStyle.setStyle("Basic")
system.add_fonts()
meet = bundle.build(qt)
library, app = meet.context["meet"], meet.context["app"]
app._account = ("https://cloud.invalid", "me", "")
library._talk = StubTalk()
library._store = None
CASES = {
    "group": None, "duo": None,
    "plain": "Bonjour, un message tout simple.\nSur deux lignes avec **gras** et `code`.",
    "lists": "Points :\n- un\n  - deux\n    - [x] trois\n- quatre\n1. un\n2. deux\n\n3. trois",
    "heads": "# Grand\n## Moyen\n### Petit\n---\n> citation\ntexte",
    "table": "Tableau :\n| A | B |\n|---|---|\n| 1 | 2 |",
    "wide": "| Service | État |\n|---|---|\n| Client — support | livré (09:17) |\n| Projet — `suivi.csv` | **figé depuis le 20/11, et une cellule assez longue pour devoir passer à la ligne dans une fenêtre étroite** |",
    "report": REPORT,
}
rooms = [{"token": k, "type": 1 if k == "duo" else 2, "name": k, "displayName": k, "canPost": True, "participantType": 1, "permissions": 254}
         for k in CASES]
library._rooms = rooms
messages = {k: [msg(i + 1, "orla", v)] for i, (k, v) in enumerate(CASES.items())}
messages["group"] = [msg(11, "orla", REPORT), msg(12, "me", "Merci **Orla**, et le tableau ?\n- un\n  - deux\n1. trois"),
                     msg(13, "johnny", "Hello {mention-user1} https://www.prepmymeal.fr/produit_test",
                         {"mention-user1": {"type": "user", "id": "me", "name": "Me"}})]
messages["duo"] = [msg(14, "johnny", "https://www.prepmymeal.fr/produits/plats_cuisines?x=1"), msg(15, "me", "ok _top_ ~~non~~ `code`"),
                   msg(16, "johnny", "---\n> cité\n### titre")]
engine = QQmlApplicationEngine()
warnings = []
engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
bundle.add_images(engine, library)
for name, obj in meet.context.items():
    engine.rootContext().setContextProperty(name, obj)
engine.load(QUrl.fromLocalFile(os.path.join(MEET, "qml", "Main.qml")) if not hasattr(meet, "window") else QUrl.fromLocalFile(str(meet.window)))
window = engine.rootObjects()[0]
hb = QTimer()
hb.timeout.connect(lambda: beats.append(time.time()))
hb.start(50)
window.show()
app.accountChanged.emit()
library.roomsChanged.emit() if hasattr(library, "roomsChanged") else None
failures = 0


def stall_since(t0):
    marks = [t0] + [b for b in beats if b >= t0] + [time.time()]
    return max(b - a for a, b in zip(marks, marks[1:]))


QUICK = os.environ.get("MEETFREEZE_QUICK") == "1"
for width, height in ((1000, 560),) if QUICK else ((1000, 560), (760, 520), (1000, 560)):
    window.resize(width, height)
    for token in (["group", "duo", "report"] if QUICK else CASES):
        stage[0] = f"open {token} at {width}"
        t0 = time.time()
        library.open(token)
        library.model.reset(library._rows(messages[token]))
        library.roomChanged.emit()
        pump(3)
        field = window.findChild(QObject, "composerField")
        if field is None:
            print("FAIL no composer"); failures += 1; continue
        stage[0] = f"type in {token} at {width}"
        field.forceActiveFocus()
        for ch in "Bonjour **tout** le monde, voici un _essai_ assez long pour passer à la ligne " * 2:
            target = window.activeFocusItem() or window
            for kind in (QEvent.KeyPress, QEvent.KeyRelease):
                QGuiApplication.sendEvent(target, QKeyEvent(kind, 0, Qt.NoModifier, ch))
            qt.processEvents()
        pump(1)
        field.select(8, 16)
        pump(1)
        field.select(0, 0)
        field.setProperty("text", "")
        pump(1)
        s = stall_since(t0)
        print(f"{'ok  ' if s < 5 else 'SLOW'} {token} at {width}x{height}: longest stall {s:.2f} s", flush=True)
        failures += s >= 5
    window.grabWindow().save(os.path.join(OUT, f"meetfreeze-{width}.png"))
own = [w for w in warnings if "orneos-meet" in w]
print("QML warnings:", len(own)); print("\n".join(own[:10]))
print("failures:", failures)
os._exit(1 if failures else 0)
