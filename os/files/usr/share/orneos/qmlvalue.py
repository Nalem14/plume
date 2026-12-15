"""Dicts and lists for QML, converted once rather than at every read.

A QVariantMap or QVariantList property reaches QML as a reference to the property: each `app.t.save`, or each
`room.name` after `property var room: meet.room`, reads the property again and converts the whole value (1.5 ms
for the 900 texts of Plume). With hundreds of such reads in a view, switching modules, opening a message or a
conversation, even hovering the rail, stalled the window. A JS object made by the engine reads in a few µs.

    @js_property(notify=changed)        # or constant=True
    def rooms(self): return [...]

QML gets one JS object per value (made again only when the getter returns something else); Python still reads
the plain dict or list. Without an engine (use() not called), QML gets the plain value as before.
⚠️ QML must not change what it gets (sort, push, assign): the same object is handed to every reader.
"""
import atexit
import copy
import weakref

from PySide6.QtCore import Property

_engine = [None]


_caches = weakref.WeakSet()      # every JsCache
_owners = weakref.WeakSet()      # every object holding a js_property's value


def use(engine):
    """The QML engine of the app (one per process), right after making it."""
    _engine[0] = engine
    engine.destroyed.connect(_engine_gone)
    atexit.register(_engine_gone)


def _engine_gone(*_):
    # the JS values die with their engine: none kept past it. Freed later by Python (its shutdown, after the engine),
    # each touched the engine gone: a crash on quitting (139)
    _engine[0] = None
    for cache in list(_caches):
        cache._made.clear()
    for owner in list(_owners):
        for slot in [k for k in owner.__dict__ if k.startswith("_js_")]:
            del owner.__dict__[slot]


class _JsProperty(Property):
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return self._plain(obj)


def js_property(notify=None, constant=False):
    def wrap(fget):
        slot = "_js_" + fget.__name__

        def read(self):
            value = fget(self)
            engine = _engine[0]
            if engine is None:
                return value
            hit = self.__dict__.get(slot)
            if hit is not None and hit[0] is engine and (constant or hit[1] == value):
                return hit[2]
            js = engine.toScriptValue(value)
            try:
                kept = None if constant else copy.deepcopy(value)
            except Exception:           # noqa: BLE001 - not copyable: converted at every read, as before
                return js
            self.__dict__[slot] = (engine, kept, js)
            try:
                _owners.add(self)
            except TypeError:           # not weakly referenceable: kept until it goes
                pass
            return js

        prop = _JsProperty("QVariant", read, constant=True) if constant else _JsProperty("QVariant", read, notify=notify)
        prop._plain = fget
        return prop
    return wrap


class JsCache:
    """One JS object per dict, made once while the dict is the same object (a model's rows: a role that hands QML
    the whole row, read field by field at native speed instead of going back to Python and converting at each read).
    Without an engine, the dict itself."""
    def __init__(self):
        self._made = {}
        _caches.add(self)

    def get(self, row):
        engine = _engine[0]
        if engine is None:
            return row
        hit = self._made.get(id(row))
        if hit is not None and hit[0] is row:
            return hit[1]
        # keys starting with « _ » stay in Python (a message's raw copy from the server: QML never reads it)
        js = engine.toScriptValue({k: v for k, v in row.items() if not k.startswith("_")})
        self._made[id(row)] = (row, js)
        return js

    def forget(self, row):
        """A row changed in place: made again at its next read."""
        self._made.pop(id(row), None)

    def keep_only(self, rows):
        """Forget the rows no longer shown (the list changed)."""
        alive = {id(r) for r in rows}
        for key in [k for k in self._made if k not in alive]:
            del self._made[key]

