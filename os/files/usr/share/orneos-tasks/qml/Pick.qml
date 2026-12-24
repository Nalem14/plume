// One of several choices, as a small key: pressed or not.
import QtQuick
import QtQuick.Controls

AbstractButton {
    id: k
    property bool on: false
    property string tip
    implicitHeight: 32; implicitWidth: Math.max(34, label.implicitWidth + 22)
    hoverEnabled: true; focusPolicy: Qt.TabFocus
    Accessible.name: tip || text; Accessible.checked: on
    background: Rectangle { radius: 6; color: k.on ? theme.c.tint : "transparent"; border.width: k.visualFocus ? 2 : 1; border.color: k.visualFocus ? theme.c.saffron : k.on || k.hovered ? theme.c.action : theme.c.line }
    contentItem: Item { Say { id: label; anchors.centerIn: parent; width: Math.min(implicitWidth, k.width - 6); text: k.text; font.pixelSize: 13; font.weight: Font.DemiBold; color: k.on ? theme.c.action : theme.c.text } }
}
