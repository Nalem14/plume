"""The one Ornis beside Notes in its own window (Orneos OS without Plume): Ornis's own panel (orneos-ornis: ornis_core/side.py, qml/Panel.qml), made when it is first opened. In Plume,
its panel serves every module (plume_core/suite.py)."""
import sys

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtQml import QQmlComponent, QQmlContext, QQmlEngine
from PySide6.QtQuick import QQuickItem

import system

FOLDER = system.SHARE / "orneos-ornis"


class Side(QObject):
    changed = Signal()

    def __init__(self, qt, app, lender):
        super().__init__(app)
        self._qt, self._app, self._lender = qt, app, lender
        self._context, self._view, self._keep, self._shown = None, None, [], False
        lender.find = self._chat
        lender.moved.connect(self._lend)

    def _chat(self):
        """Its conversations, made at the first need"""
        if self._context is None and FOLDER.is_dir() and self._app.connected:
            if str(FOLDER) not in sys.path:
                sys.path.append(str(FOLDER))
            from ornis_core import side  # noqa: PLC0415 - only once Ornis is asked for
            self._context, self._file = side.build(self._qt)
            chat = self._context["chat"]
            chat.besideWanted.connect(lambda: self.show(True))
            self._lend()
        return self._context["chat"] if self._context else None

    def _lend(self):
        if self._context is not None:
            self._lender.give(self._context["chat"])

    @Property(bool, notify=changed)
    def shown(self):
        return self._shown

    @Slot(bool)
    def show(self, on):
        if on == self._shown or on and self._chat() is None:
            return
        self._shown = on
        chat = self._context["chat"]
        self.changed.emit()
        chat.set_panel(on)
        chat.set_active(on)

    @Slot()
    def expand(self):
        """« Open in Ornis »"""
        current = self._chat().current
        system.launch("ornis", f"--session={current}" if current else "--new")

    @Slot(QQuickItem, result=QQuickItem)
    def mount(self, host):
        if self._view is not None or self._context is None:
            return self._view
        engine = QQmlEngine.contextForObject(host).engine()
        context = QQmlContext(engine.rootContext(), engine)
        for name, obj in self._context.items():
            context.setContextProperty(name, obj)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(self._file)))
        view = component.create(context)
        if view is None:
            for error in component.errors():
                print("notes: ornis beside", error.toString(), file=sys.stderr)
            return None
        QQmlEngine.setObjectOwnership(view, QQmlEngine.ObjectOwnership.CppOwnership)
        view.setParentItem(host)
        self._view = view
        self._keep += [context, component]
        return view
