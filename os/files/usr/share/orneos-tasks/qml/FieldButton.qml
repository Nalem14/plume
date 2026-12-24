// A button on the Klein field: outlined in white, or solid white for the one that counts.
import QtQuick
import QtQuick.Controls
import "components"
import "components/keys.js" as KeyNames

AbstractButton {
    id: b
    property string iconName
    property bool solid: false
    property int tall: 36
    property string tip
    implicitHeight: tall
    implicitWidth: line.implicitWidth + 28
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    opacity: enabled ? 1 : 0.5
    Accessible.name: text
    background: Rectangle {
        radius: 6
        color: b.solid ? (b.hovered ? "#E4EAFA" : "#FFFFFF") : Qt.rgba(1, 1, 1, b.hovered ? 0.22 : 0.12)
        border.width: b.visualFocus ? 2 : b.solid ? 0 : 1; border.color: b.visualFocus ? "#F0A202" : Qt.rgba(1, 1, 1, 0.34)
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    contentItem: Item {
        implicitWidth: line.implicitWidth
        Row {
            id: line
            anchors.centerIn: parent; spacing: 8
            Icon { anchors.verticalCenter: parent.verticalCenter; visible: b.iconName !== ""; name: b.iconName; size: 18; hovered: b.hovered; color: b.solid ? "#002FA7" : "#FFFFFF" }
            Say { anchors.verticalCenter: parent.verticalCenter; text: b.text; font.weight: Font.DemiBold; color: b.solid ? "#002FA7" : "#FFFFFF" }
        }
    }
    ToolTip.text: KeyNames.tip(tip); ToolTip.visible: hovered && tip !== ""; ToolTip.delay: 450
}
