// A field and what it finds, with the keyboard: ↑ ↓ to choose, Entrée to take. rows: [{head} | {title, sub, icon, color, …}]
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: s
    property alias text: field.text
    property alias hint: field.placeholderText
    property alias field: field
    property var rows: []
    property string say_
    property int at: -1
    property real tall: 340
    signal typed(string text)
    signal taken(var row)
    readonly property var usable: rows.map((x, i) => x.head ? -1 : i).filter(i => i >= 0)
    onRowsChanged: at = rows.findIndex(x => !x.head)          // not usable: it may not be counted again yet
    function step(d) { if (!usable.length) return; const i = usable.indexOf(at); at = usable[Math.max(0, Math.min(usable.length - 1, i + d))]; list.positionViewAtIndex(at, ListView.Contain) }
    function take(x) { if (x && !x.head) taken(x) }
    spacing: 10
    OTextField {
        id: field
        Layout.fillWidth: true
        iconName: "search"
        Accessible.name: placeholderText
        onTextChanged: s.typed(text)
        onAccepted: s.take(s.rows[s.at])
        Keys.onDownPressed: s.step(1)
        Keys.onUpPressed: s.step(-1)
    }
    Say { visible: s.say_ !== "" && s.rows.length === 0; Layout.fillWidth: true; Layout.topMargin: 6; Layout.bottomMargin: 10; text: s.say_; wrapMode: Text.Wrap; color: theme.c.muted }
    ListView {
        id: list
        visible: s.rows.length > 0
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(s.tall, contentHeight)
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        model: s.rows
        delegate: AbstractButton {
            id: row
            required property var modelData
            required property int index
            width: list.width; height: modelData.head ? 32 : modelData.sub ? 50 : 38
            enabled: !modelData.head
            hoverEnabled: true; focusPolicy: Qt.NoFocus
            Accessible.name: modelData.title || modelData.label || modelData.head || ""
            onHoveredChanged: if (hovered) s.at = index
            onClicked: s.take(modelData)
            background: Rectangle { radius: 6; color: s.at === row.index && row.enabled ? theme.c.hover : "transparent" }
            contentItem: Item {
                Say { visible: !!row.modelData.head; x: 10; anchors.bottom: parent.bottom; anchors.bottomMargin: 4; text: row.modelData.head || ""; font.pixelSize: 13; font.weight: Font.DemiBold; color: theme.c.muted }
                RowLayout {
                    visible: !row.modelData.head
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 12; spacing: 12
                    Item {
                        implicitWidth: 18; implicitHeight: 18
                        Rectangle { anchors.centerIn: parent; visible: !!(row.modelData.color || row.modelData.dot); width: 11; height: 11; radius: 3; color: row.modelData.color || row.modelData.dot || "transparent" }
                        Icon { anchors.centerIn: parent; visible: !row.modelData.color && !row.modelData.dot && !!row.modelData.icon; name: row.modelData.icon || ""; size: 18; hovered: row.hovered; color: theme.c.muted }
                    }
                    Column {
                        Layout.fillWidth: true
                        Say { width: parent.width; text: row.modelData.title || row.modelData.label || ""; font.weight: Font.Medium; font.strikeout: !!row.modelData.done; color: row.modelData.done ? theme.c.muted : theme.c.text }
                        Say { width: parent.width; visible: text !== ""; text: row.modelData.sub || ""; font.pixelSize: 13; color: theme.c.muted }
                    }
                    Rectangle { visible: !!row.modelData.key; implicitWidth: keyText.implicitWidth + 12; implicitHeight: 21; radius: 4; color: "transparent"; border.width: 1; border.color: theme.c.line; Say { id: keyText; anchors.centerIn: parent; text: row.modelData.key || ""; font.family: "JetBrains Mono"; font.pixelSize: 11; color: theme.c.muted } }
                    Icon { visible: !!row.modelData.checked; name: "check"; size: 17; color: theme.c.action }
                }
            }
        }
    }
}
