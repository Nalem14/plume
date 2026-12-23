// A few choices side by side, one of them on: [{value, text, family}].
import QtQuick
import QtQuick.Controls
import "components"

Rectangle {
    id: seg
    readonly property var c: theme.c
    property var model: []
    property var value
    signal picked(var value)
    implicitHeight: 34
    implicitWidth: row.implicitWidth + 6
    radius: 8
    color: c.hover
    Row {
        id: row
        anchors.centerIn: parent
        Repeater {
            model: seg.model
            AbstractButton {
                id: one
                required property var modelData
                readonly property bool on: seg.value === modelData.value
                implicitWidth: label.implicitWidth + 24; implicitHeight: 28
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.text; Accessible.checked: on
                onClicked: seg.picked(modelData.value)
                background: Rectangle { radius: 6; color: one.on ? seg.c.card : "transparent"; border.width: one.visualFocus ? 2 : 0; border.color: seg.c.saffron }
                contentItem: Text { id: label; textFormat: Text.PlainText; text: one.modelData.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: one.modelData.family || "Schibsted Grotesk"; font.pixelSize: 13; font.weight: one.on ? Font.DemiBold : Font.Medium; color: one.on || one.hovered ? seg.c.text : seg.c.muted }
            }
        }
    }
}
