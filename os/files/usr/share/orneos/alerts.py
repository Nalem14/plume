"""What tells the user that something came while they look elsewhere, as Slack and Discord do: the sound, the
flash of the taskbar, and the quiet hours. Shared by Plume and the apps of Orneos OS (Meet in its own window):
one setting for all, in notify.json beside their data.

- sound: "plume" (« Pétillant »: three bubble pops rising for a message of Meet, two lower ones for a mail),
  "soft" (one pop for both), "none" (os/tools/notify-sounds.py). Played by QSoundEffect (QtMultimedia); without it, the system's notification alone.
- meet: "all" (every message of a conversation not muted), "direct" (one-to-one and mentions), "none".
- quiet hours (quiet, quiet_from, quiet_to, quiet_weekend): nothing rings; only direct messages, mentions and
  calls still show (without a sound), mails wait in the inbox.
Nothing here leaves the computer.
"""
import json
import time
from datetime import datetime
from pathlib import Path

import system

CONFIG = system.DATA / "notify.json"
SOUNDS = Path(__file__).resolve().parent / "sounds"
DEFAULTS = {"sound": "plume", "meet": "all", "quiet": False, "quiet_from": "22:00", "quiet_to": "08:00",
            "quiet_weekend": False}
_effects = {}
_last = [0.0]


def settings():
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    out = dict(DEFAULTS)
    if isinstance(saved, dict):
        out.update({k: v for k, v in saved.items() if k in DEFAULTS and isinstance(v, type(DEFAULTS[k]))})
    return out


def save(key, value):
    if key not in DEFAULTS or not isinstance(value, type(DEFAULTS[key])):
        return
    values = settings()
    values[key] = value
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(values), encoding="utf-8")
    except OSError:
        pass


def _minutes(text):
    try:
        h, m = (int(x) for x in str(text).split(":"))
        return h * 60 + m
    except ValueError:
        return 0


def quiet_now(now=None):
    """Inside the quiet hours (22:00 → 08:00 crosses midnight), or a weekend day when they hold then too."""
    s = settings()
    if not s["quiet"]:
        return False
    now = now or datetime.now()
    if s["quiet_weekend"] and now.weekday() >= 5:
        return True
    start, end, at = _minutes(s["quiet_from"]), _minutes(s["quiet_to"]), now.hour * 60 + now.minute
    if start == end:
        return False
    return start <= at < end if start < end else (at >= start or at < end)


def meet_wants(message):
    """Should this message of Meet be told (the level chosen here, the conversation's own, the quiet hours)?
    message: {oneToOne, mention, always, muted, important}."""
    if message.get("muted"):
        return False
    direct = bool(message.get("oneToOne") or message.get("mention"))
    level = settings()["meet"]
    if level == "none":
        return False
    if quiet_now() and not direct:
        return False
    if direct or message.get("always"):
        return True
    # Talk gives « mentions » to every group by default (nothing tells it from a choice): with « Tous les
    # messages », only a conversation in « sourdine » stays silent
    return level == "all"


def chime(kind="message"):
    """The sound of a message ("message") or a mail ("mail"), once in a while at most (a burst of messages: one
    sound), never in the quiet hours; and the taskbar asks for attention (Windows, Linux)."""
    attention()
    s = settings()
    if s["sound"] == "none" or quiet_now() or time.time() - _last[0] < 1.5:
        return
    _last[0] = time.time()
    play("soft" if s["sound"] == "soft" else kind)


def play(name):
    """Play one of the sounds (the « Écouter » of the settings too)."""
    try:
        from PySide6.QtCore import QUrl  # noqa: PLC0415
        from PySide6.QtMultimedia import QSoundEffect  # noqa: PLC0415
    except ImportError:
        return
    path = SOUNDS / f"{name if name in ('message', 'mail', 'soft') else 'message'}.wav"
    if not path.is_file():
        return
    effect = _effects.get(name)
    if effect is None:
        effect = _effects[name] = QSoundEffect()
        effect.setSource(QUrl.fromLocalFile(str(path)))
        effect.setVolume(0.7)
    effect.play()


def attention():
    """The window behind asks to be looked at: its button in the taskbar flashes (until it is in front)."""
    try:
        from PySide6.QtCore import Qt  # noqa: PLC0415
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
    except ImportError:
        return
    if QGuiApplication.instance() is None or QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive:
        return
    for window in QGuiApplication.topLevelWindows():
        if window.isVisible() and window.transientParent() is None:
            window.alert(0)
            break
