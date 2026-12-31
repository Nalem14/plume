// A choice as a card: its name, what it is in a line
import QtQuick
import QtQuick.Controls
import "../components"

AbstractButton {
    id: way
    property string sub: ""
    property bool on: false
    property string iconName: ""
    implicitHeight: words.implicitHeight + 24
    hoverEnabled: true
    Accessible.name: text; Accessible.checked: on; Accessible.description: sub
    background: Rectangle { radius: 9; color: way.on ? theme.c.tint : way.hovered ? theme.c.hover : theme.c.card; border.width: way.on || way.visualFocus ? 2 : 1; border.color: way.visualFocus ? theme.c.saffron : way.on ? theme.c.action : theme.c.line }
    contentItem: Item {
        Column {
            id: words
            x: 14; y: 12; width: parent.width - 28; spacing: 2
            Row { width: parent.width; spacing: 8; Icon { visible: way.iconName !== ""; name: way.iconName || "check"; size: 15; color: way.on ? theme.c.action : theme.c.muted; anchors.verticalCenter: parent.verticalCenter } Say { width: parent.width - (way.iconName ? 23 : 0); text: way.text; size: 14.5; font.weight: Font.DemiBold; elide: Text.ElideRight } }
            Say { visible: text !== ""; width: parent.width; text: way.sub; size: 13; muted: true; wrapMode: Text.WordWrap }
        }
    }
}
