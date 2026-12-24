"""The rows of a page as a model that changes by what changed: a task added slides in, one done slides out, the others stay
as they are (their focus, the scroll, an animation under way). Each row is a dict with a « key »; QML reads it whole (`row`),
made a JS object once."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Slot

from qmlvalue import JsCache

ROW, KIND, KEY = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2, Qt.ItemDataRole.UserRole + 3


class RowsModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []
        self._js = JsCache()

    def roleNames(self):
        return {ROW: b"row", KIND: b"kind", KEY: b"rowKey"}

    def rowCount(self, parent=QModelIndex()):  # noqa: B008 - Qt's own signature
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role):
        if not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        return self._js.get(row) if role == ROW else row.get("k") if role == KIND else row["key"] if role == KEY else None

    @property
    def rows(self):
        return self._rows

    @Slot(str, result=int)
    def indexOf(self, key):
        return next((i for i, r in enumerate(self._rows) if r["key"] == key), -1)

    @Slot(str, result=str)
    def secOf(self, key):
        """The section a row stands in: the one of the title above it."""
        g = next((r.get("g") for r in self._rows if r["key"] == key), None)
        return next((r.get("sec") or "" for r in self._rows if r["k"] == "head" and r.get("g") == g), "")

    @Slot(str, int, result=str)
    def step(self, key, by):
        """The next task (or the one before) for the keyboard: a done or folded part is skipped."""
        keys = [r["key"] for r in self._rows if r["k"] in ("task", "sub")]
        if not keys:
            return ""
        return keys[max(0, min(len(keys) - 1, keys.index(key) + by))] if key in keys else keys[0 if by > 0 else -1]

    def set(self, rows, whole=False):
        """whole: another page, nothing to compare."""
        top = QModelIndex()
        wanted = {r["key"] for r in rows}
        if whole or len(wanted) != len(rows) or len(wanted & {r["key"] for r in self._rows}) * 2 < min(len(rows), len(self._rows)):
            self.beginResetModel()
            self._rows = list(rows)
            self.endResetModel()
            self._js.keep_only(self._rows)
            return
        i = len(self._rows)
        while i:                                          # the ones gone, by runs
            i -= 1
            if self._rows[i]["key"] in wanted:
                continue
            last = i
            while i and self._rows[i - 1]["key"] not in wanted:
                i -= 1
            self.beginRemoveRows(top, i, last)
            del self._rows[i:last + 1]
            self.endRemoveRows()
        at = {r["key"] for r in self._rows}
        for i, new in enumerate(rows):
            if new["key"] not in at:
                self.beginInsertRows(top, i, i)
                self._rows.insert(i, new)
                self.endInsertRows()
                continue
            if self._rows[i]["key"] != new["key"]:
                j = next(j for j in range(i + 1, len(self._rows)) if self._rows[j]["key"] == new["key"])
                self.beginMoveRows(top, j, j, top, i)
                self._rows.insert(i, self._rows.pop(j))
                self.endMoveRows()
            if self._rows[i] != new:
                self._rows[i] = new
                index = self.index(i)
                self.dataChanged.emit(index, index)
        self._js.keep_only(self._rows)
