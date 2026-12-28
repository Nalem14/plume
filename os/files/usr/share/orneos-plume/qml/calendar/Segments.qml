// A choice of a few words, side by side: [[value, label]].
import QtQuick
import QtQuick.Controls

Rectangle {
    id: seg
    readonly property var c: theme.c
    property var options: []
    property var value
    property bool stretch: false
    signal picked(var value)
    readonly property real words: { let w = 0; for (const o of options) w += meter.advanceWidth(o[1]); return w }
    FontMetrics { id: meter; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold }
    implicitWidth: line.implicitWidth + 6
    implicitHeight: 34
    radius: 8
    color: c.chrome
    Row {
        id: line
        x: 3; y: 3
        Repeater {
            model: seg.options
            AbstractButton {
                id: choice
                required property var modelData
                readonly property bool on: seg.value === modelData[0]
                // stretched: what is left is shared, a longer word keeps its room
                readonly property real natural: meter.advanceWidth(modelData[1])
                width: !seg.stretch ? word.implicitWidth + 24 : seg.words + 8 * seg.options.length > seg.width - 6 ? natural * (seg.width - 6) / seg.words
                       : natural + (seg.width - 6 - seg.words) / seg.options.length
                height: seg.height - 6
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton; Accessible.checked: on; Accessible.name: modelData[1]
                onClicked: seg.picked(modelData[0])
                background: Rectangle { radius: 6; color: choice.on ? seg.c.card : "transparent"; border.width: choice.visualFocus ? 2 : 0; border.color: seg.c.saffron }
                contentItem: Text {
                    id: word
                    textFormat: Text.PlainText; elide: Text.ElideRight
                    text: choice.modelData[1]
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: choice.on || choice.hovered ? seg.c.text : seg.c.muted
                }
            }
        }
    }
}
