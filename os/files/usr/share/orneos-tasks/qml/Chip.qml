// A small label one can press: what was understood of a line, a tag, a filter, the list of a task.
import QtQuick
import QtQuick.Controls
import "components"
import "look.js" as Look

AbstractButton {
    id: chip
    property string iconName
    property string trail                 // an icon after the text (a cross, an arrow)
    property string dot
    property string tip
    property color tint: theme.c.muted
    property bool plain: false            // outlined, for a choice
    property bool lit: false
    property real most: 280
    implicitHeight: 28
    implicitWidth: Math.min(most, line.implicitWidth + 18)
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    Accessible.name: text
    readonly property color face: plain ? theme.c.text : lit ? theme.c.famOrganize : tint
    background: Rectangle {
        radius: 6
        color: chip.plain ? "transparent" : chip.lit ? theme.c.saffronTint : Look.mix(chip.tint, theme.c.card, theme.dark ? 0.2 : 0.12)
        border.width: chip.visualFocus ? 2 : chip.plain || chip.hovered && chip.enabled ? 1 : 0
        border.color: chip.visualFocus ? theme.c.saffron : chip.hovered ? chip.face : theme.c.line
    }
    contentItem: Item {
        implicitWidth: line.implicitWidth
        Row {
            id: line
            anchors.verticalCenter: parent.verticalCenter; x: (parent.width - width) / 2
            spacing: 6
            Icon { anchors.verticalCenter: parent.verticalCenter; visible: chip.iconName !== ""; name: chip.iconName; size: 15; color: chip.face }
            Rectangle { anchors.verticalCenter: parent.verticalCenter; visible: chip.dot !== ""; width: 10; height: 10; radius: 3; color: chip.dot || "transparent" }
            Say { anchors.verticalCenter: parent.verticalCenter; text: chip.text; font.pixelSize: 13; font.weight: Font.DemiBold; color: chip.face; width: Math.min(implicitWidth, chip.most - 18 - (chip.iconName || chip.dot ? 21 : 0) - (chip.trail ? 19 : 0)) }
            Icon { anchors.verticalCenter: parent.verticalCenter; visible: chip.trail !== ""; name: chip.trail; size: 13; color: chip.plain ? theme.c.muted : chip.face }
        }
    }
    ToolTip.text: tip; ToolTip.visible: hovered && tip !== ""; ToolTip.delay: 450
}
