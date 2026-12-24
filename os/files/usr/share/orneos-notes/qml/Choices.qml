// What « / », « [[ », « # » and « @ » propose while one types (NoteText.qml keeps the list and the keys: ↑ ↓, Entrée or Tab, Échap):
// under the line, above it when there is no room; the keyboard stays in the text.
import QtQuick
import QtQuick.Controls
import "components"

Popup {
    id: menu
    property var note                       // the NoteText
    readonly property var c: note.c
    readonly property bool wide: note.choiceKind !== "#" && note.choiceKind !== ":"
    parent: note.area
    visible: note.choices.length > 0 && note.visible && note.area.activeFocus
    focus: false
    closePolicy: Popup.NoAutoClose
    margins: 8
    padding: 4
    width: Math.min(wide ? 340 : 220, note.width - 16)
    height: Math.min(list.contentHeight, 330) + 8
    readonly property rect at: { note.area.layoutTick; return note.area.positionToRectangle(Math.max(0, Math.min(note.choiceFrom, note.area.length))) }
    readonly property real below: note.height - (note.area.y + at.y + at.height - note.contentY)
    x: Math.min(at.x, note.area.width - width - 8)
    y: below < height + 12 && note.area.y + at.y - note.contentY > height + 8 ? at.y - height - 6 : at.y + at.height + 4
    background: Rectangle { radius: 10; color: menu.c.overlay; border.width: 1; border.color: menu.c.overlayLine }
    contentItem: ListView {
        id: list
        objectName: "choices"
        clip: true
        model: menu.note.choices
        currentIndex: menu.note.choicePick
        highlightMoveDuration: 0
        boundsBehavior: Flickable.StopAtBounds
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        ScrollBar.vertical: ScrollBar { policy: list.contentHeight > list.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        delegate: Rectangle {
            id: row
            required property var modelData
            required property int index
            readonly property bool on: index === menu.note.choicePick
            width: ListView.view.width; height: modelData.sub ? 46 : 36
            radius: 7
            color: on ? menu.c.tint : hover.hovered ? menu.c.hover : "transparent"
            Accessible.role: Accessible.MenuItem
            Accessible.name: modelData.label
            Icon { id: mark; x: 10; anchors.verticalCenter: parent.verticalCenter; name: row.modelData.icon || "note"; size: 18; color: row.on ? menu.c.tintText : menu.c.muted; hovered: row.on || hover.hovered
                   // (its drawing is not cut by the edge of the list)
                   visible: { if (row.modelData.face) return false; const top = row.y + (row.height - 18) / 2 - list.contentY; return top >= 0 && top + 18 <= list.height } }
            Text { textFormat: Text.PlainText; visible: !!row.modelData.face; anchors.centerIn: mark; text: row.modelData.face || ""; font.pixelSize: 19; color: menu.c.text }
            Column {
                anchors { left: mark.right; leftMargin: 10; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                Text { textFormat: Text.PlainText; width: parent.width; text: row.modelData.label; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: row.on ? menu.c.tintText : menu.c.text }
                Text { textFormat: Text.PlainText; width: parent.width; visible: text !== ""; text: row.modelData.sub || ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: menu.c.muted }
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: menu.note.takeChoice(row.index) }
        }
    }
}
