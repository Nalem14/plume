"""Ornis beside another app in its own window (Notes on Orneos OS, without Plume): the same panel (Panel.qml) and the same conversations, without what needs the whole window (Code,
bots, routines, browser)."""
from pathlib import Path

import system
from ornis_core.app import App
from ornis_core.chat import Chat
from ornis_core.projects import Projects
from ornis_core.theme import Theme

QML = Path(__file__).resolve().parent.parent / "qml"


class SideChat(Chat):
    """What is typed here is kept apart: Ornis may be open in its own window meanwhile"""
    DRAFTS = system.STATE / "ornis-drafts-beside.json"
    VERSIONS = system.STATE / "ornis-versions-beside.json"


def build(qt):
    """→ (context, view)"""
    theme, app = Theme(qt), App()
    chat = SideChat(app)
    chat.projects = projects = Projects(app, chat)
    app.project_folder = lambda sid: projects.local_folder(sid)
    app.path_bases = lambda: [p for p in [projects.local_folder(chat.current) or ""] if p]
    projects.toast.connect(app.toast)
    # its colours are those of the window it is in (the system's), not the setting of Ornis in its own window
    qt.aboutToQuit.connect(chat.flush)
    return {"app": app, "theme": theme, "chat": chat, "projects": projects}, QML / "Panel.qml"
