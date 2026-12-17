// A tag: its colour and its name. A click opens it, or takes it off (removable).
import QtQuick
import QtQuick.Controls
import "components"

AbstractButton {
    id: chip
    property var tag: ({})
    property bool removable: false
    readonly property var c: theme.c
    implicitHeight: 28
    implicitWidth: Math.min(220, line.implicitWidth + 20)
    hoverEnabled: true
    Accessible.name: tag.label || ""
    ToolTip.text: app.t.remove
    ToolTip.delay: 450
    ToolTip.visible: removable && hovered
    background: Rectangle {
        radius: 14
        color: Qt.tint(chip.c.card, Qt.alpha(dot.color, chip.hovered ? 0.2 : 0.1))
        border.width: chip.visualFocus ? 2 : 1
        border.color: chip.visualFocus ? chip.c.saffron : Qt.alpha(dot.color, 0.35)
    }
    contentItem: Item {
        Row {
            id: line
            anchors.centerIn: parent
            spacing: 7
            Rectangle { id: dot; anchors.verticalCenter: parent.verticalCenter; width: 9; height: 9; radius: 4.5; color: chip.tag.color || "#002FA7" }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, 160)
                text: chip.tag.label || ""
                textFormat: Text.PlainText
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                color: chip.c.text
            }
            Icon { visible: chip.removable; anchors.verticalCenter: parent.verticalCenter; name: "close"; size: 11; color: chip.c.muted }
        }
    }
}
