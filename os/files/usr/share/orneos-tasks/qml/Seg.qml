// A choice between two or three ways of showing something, side by side.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"

Rectangle {
    id: seg
    property var options: []                       // [{v, icon, t}]
    property string value
    property bool small: false                     // icons alone
    property bool wide: false                      // fills its width
    signal picked(string v)
    implicitWidth: row.implicitWidth + 6; implicitHeight: 36
    radius: 8; color: theme.c.chrome
    border.width: theme.dark ? 1 : 0; border.color: theme.c.line
    Row {
        id: row
        x: 3; y: 3; spacing: 2
        Repeater {
            model: seg.options
            AbstractButton {
                id: b
                required property var modelData
                readonly property bool on: seg.value === modelData.v
                height: 30; width: seg.wide ? (seg.width - 6 - 2 * (seg.options.length - 1)) / seg.options.length : line.implicitWidth + (seg.small ? 18 : 24)
                hoverEnabled: true
                focusPolicy: Qt.TabFocus
                Accessible.name: modelData.t
                Accessible.checked: on
                onClicked: seg.picked(modelData.v)
                background: Item {
                    RectangularShadow { visible: b.on; anchors.fill: f; radius: 6; blur: 4; offset.y: 1; color: theme.c.elev }
                    Rectangle { id: f; anchors.fill: parent; radius: 6; color: b.on ? theme.c.card : b.hovered ? Qt.alpha(theme.c.text, 0.05) : "transparent"; border.width: b.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                }
                contentItem: Item {
                    Row {
                        id: line
                        anchors.centerIn: parent; spacing: 6
                        Icon { anchors.verticalCenter: parent.verticalCenter; visible: !!b.modelData.icon; name: b.modelData.icon || ""; size: 17; hovered: b.hovered; color: b.on ? theme.c.text : theme.c.muted }
                        Say { anchors.verticalCenter: parent.verticalCenter; visible: !seg.small || !b.modelData.icon; text: b.modelData.t; font.pixelSize: 13; font.weight: Font.DemiBold; color: b.on ? theme.c.text : theme.c.muted }
                    }
                }
                ToolTip.text: modelData.t; ToolTip.visible: hovered && seg.small; ToolTip.delay: 450
            }
        }
    }
}
