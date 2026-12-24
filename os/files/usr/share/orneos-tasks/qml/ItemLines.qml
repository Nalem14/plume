// Tasks about to be added, or changes about to be made: each kept or not, and put right before it is.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ListView {
    id: lines
    property bool edits: true
    property var items: []
    signal changed(var items)
    function put(i, field, value) { changed(tasks.read("items", [items, i, field, value]).items) }
    model: items
    implicitHeight: contentHeight
    clip: true; boundsBehavior: Flickable.StopAtBounds
    interactive: false
    delegate: Item {
        id: line
        required property var modelData
        required property int index
        width: lines.width; height: Math.max(50, words.height + 14)
        Rectangle { visible: line.index > 0; width: parent.width; height: 1; color: theme.c.line }
        MouseArea { anchors.fill: parent; onClicked: box.clicked() }
        AbstractButton {
            id: box
            x: 2 + 24 * (line.modelData.level || 0); anchors.verticalCenter: parent.verticalCenter
            width: 24; height: 24; focusPolicy: Qt.TabFocus
            Accessible.role: Accessible.CheckBox; Accessible.checked: !line.modelData.off; Accessible.name: line.modelData.title
            onClicked: lines.edits ? lines.put(line.index, "off", !line.modelData.off) : lines.changed(lines.items.map((x, i) => i === line.index ? Object.assign({}, x, { off: !x.off }) : x))
            background: Rectangle { radius: 7; color: "transparent"; border.width: box.visualFocus ? 2 : 0; border.color: theme.c.saffron }
            contentItem: Item { Mark { anchors.centerIn: parent; on: !line.modelData.off } }
        }
        Column {
            id: words
            anchors.left: box.right; anchors.leftMargin: 11; anchors.right: edit.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
            opacity: line.modelData.off ? 0.5 : 1
            Say { width: parent.width; text: line.modelData.title; wrapMode: Text.Wrap; maximumLineCount: 2; font.weight: Font.Medium; font.strikeout: !!line.modelData.off }
            Flow {
                width: parent.width; spacing: 10
                Repeater {
                    model: line.modelData.meta || []
                    Row {
                        id: said
                        required property var modelData
                        spacing: 5
                        readonly property color tone: modelData.c === "late" ? theme.c.danger : modelData.c === "tag" ? theme.c.famOrganize : theme.c.muted
                        Rectangle { anchors.verticalCenter: parent.verticalCenter; visible: !!said.modelData.dot; width: 9; height: 9; radius: 3; color: said.modelData.dot || "transparent" }
                        Icon { anchors.verticalCenter: parent.verticalCenter; visible: !!said.modelData.i; name: said.modelData.i || ""; size: 14; color: said.tone }
                        Say { text: said.modelData.t; font.pixelSize: 13; color: said.tone; width: Math.min(implicitWidth, words.width - 20) }
                    }
                }
            }
        }
        IconBtn { id: edit; visible: lines.edits; width: visible ? 34 : 0; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; iconName: "edit"; iconSize: 16; tip: app.words.edit
            onClicked: win.menus.show("item", [line.index, line.modelData], edit, null, v => {
                if (v[1] === "ask") win.show("ask", { title: app.words.title, value: v[2], then: s => lines.put(line.index, "title", s) })
                else if (v[1] === "date") win.show("date", { title: line.modelData.title, day: v[2].slice(0, 10), time: v[2].slice(11), clear: v[2] !== "", then: (day, time) => lines.put(line.index, "due", day ? day + (time ? "T" + time : "") : "") })
                else lines.put(line.index, v[1], v[2])
            }) }
    }
}
