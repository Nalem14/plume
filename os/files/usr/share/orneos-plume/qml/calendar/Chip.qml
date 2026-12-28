// One thing understood of a sentence (its day, its hour, a person…): an icon, a word, its colour. Clicked, it changes.
import QtQuick
import QtQuick.Controls
import "../components"

AbstractButton {
    id: chip
    property string iconName
    property color ink: theme.c.text
    property color ground: theme.c.bg
    property bool live: true            // something happens when it is clicked
    readonly property var c: theme.c
    implicitHeight: 28
    implicitWidth: Math.min(row.implicitWidth + 18, 320)
    hoverEnabled: live
    focusPolicy: live ? Qt.TabFocus : Qt.NoFocus
    Accessible.role: live ? Accessible.Button : Accessible.StaticText
    Accessible.name: text
    HoverHandler { enabled: chip.live; cursorShape: Qt.PointingHandCursor }
    background: Rectangle {
        radius: 6
        color: chip.ground
        border.width: chip.visualFocus ? 2 : chip.live && chip.hovered ? 1 : 0
        border.color: chip.visualFocus ? chip.c.saffron : chip.ink
    }
    contentItem: Item {
        Row {
            id: row
            anchors.verticalCenter: parent.verticalCenter
            x: 9
            spacing: 6
            Icon { visible: chip.iconName !== ""; anchors.verticalCenter: parent.verticalCenter; name: chip.iconName; size: 15; color: chip.ink }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, 280)
                elide: Text.ElideRight
                text: chip.text
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                color: chip.ink
            }
        }
    }
}
