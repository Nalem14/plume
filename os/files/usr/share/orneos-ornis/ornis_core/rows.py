"""A list of rows for a QML ListView, changed only where it differs (18/12/2026).

A ListView over a JS array (`model: chat.messages`) makes all its rows again, and goes back to its top, each time the
array really changes: a 👍 on an old answer, a step of a tool, a file's name read lost the place where one was
reading. Rows.set() compares the new rows with the shown ones by their key: removed and inserted where they differ,
told « changed » where a row is the same one with other values, nothing where nothing moved.

`reverse`: the last row first, for a list laid out from its bottom (ListView.BottomToTop) as a messaging app: it opens
on the newest message and stays on it while rows arrive or grow. Each row reaches QML as `modelData` (the delegates
written for a JS array keep working).
"""
import difflib

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Qt


class Rows(QAbstractListModel):
    ROW = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None, key: str = "id", reverse: bool = False):
        super().__init__(parent)
        self.key = key
        self.reverse = reverse
        self.rows: list[dict] = []          # as shown (the last first when reversed)

    def roleNames(self):
        return {self.ROW: QByteArray(b"modelData")}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role != self.ROW or not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        return self.rows[index.row()]

    def _keys(self, rows: list[dict]) -> list:
        # a row without its key (a message being sent): its place and role, so that it stays the same row
        return [str(r.get(self.key)) if r.get(self.key) not in (None, "") else f"#{r.get('role')}" for r in rows]

    def set(self, rows) -> None:
        new = [dict(r) for r in (rows or [])]
        if self.reverse:
            new.reverse()
        old = self.rows
        if not old or not new:
            if old or new:
                self.beginResetModel()
                self.rows = new
                self.endResetModel()
            return
        a, b = self._keys(old), self._keys(new)
        if a == b:
            changed = [i for i in range(len(new)) if old[i] != new[i]]
            self.rows = new
            for i in changed:
                self.dataChanged.emit(self.index(i), self.index(i), [self.ROW])
            return
        cur = old                                  # the view reads it as it changes
        ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
        for tag, i1, i2, j1, j2 in reversed(ops):   # from the end: the indices before stay valid
            if tag in ("delete", "replace") and i2 > i1:
                self.beginRemoveRows(QModelIndex(), i1, i2 - 1)
                del cur[i1:i2]
                self.endRemoveRows()
            if tag in ("insert", "replace") and j2 > j1:
                self.beginInsertRows(QModelIndex(), i1, i1 + (j2 - j1) - 1)
                cur[i1:i1] = new[j1:j2]
                self.endInsertRows()
        changed = [i for i in range(len(new)) if cur[i] != new[i]]
        self.rows = new
        for i in changed:
            self.dataChanged.emit(self.index(i), self.index(i), [self.ROW])
