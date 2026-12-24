// Two choices or more, one of them on (none: current -1). A choice is a text, or {text, icon, tip}.
import QtQuick
import QtQuick.Controls
import "../components"

Rectangle {
    id: seg
    readonly property var c: theme.c
    property var choices: []
    property int current: 0
    property string label                // what it chooses, for a screen reader
    signal chosen(int index)
    implicitWidth: row.implicitWidth + 6
    implicitHeight: row.implicitHeight + 6
    radius: 7
    color: c.hover
    Accessible.role: Accessible.Grouping
    Accessible.name: label
    Flow {
        id: row
        x: 3; y: 3
        // on several lines when its place is narrower than its choices
        readonly property real all: { let w = 0; for (let i = 0; i < children.length; ++i) w += children[i].implicitWidth || 0; return w }
        width: Math.min(all, seg.parent && seg.maximum > 0 ? seg.maximum - 6 : all)
        Repeater {
            model: seg.choices
            AbstractButton {
                id: one
                required property var modelData
                required property int index
                readonly property bool on: seg.current === index
                readonly property string icon_: modelData.icon || ""
                implicitWidth: icon_ ? 32 : words.implicitWidth + 20; implicitHeight: 26
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                text: typeof modelData === "string" ? modelData : modelData.text || ""
                Accessible.name: text || modelData.tip || ""
                Accessible.checkable: true
                Accessible.checked: on
                ToolTip.text: modelData.tip || ""
                ToolTip.delay: 500
                ToolTip.visible: hovered && ToolTip.text !== ""
                onClicked: seg.chosen(index)
                background: Rectangle {
                    radius: 5
                    color: one.on ? seg.c.card : "transparent"
                    border.width: one.visualFocus ? 2 : one.on ? 1 : 0; border.color: one.visualFocus ? seg.c.saffron : seg.c.line
                }
                contentItem: Item {
                    Text {
                        id: words
                        anchors.centerIn: parent
                        visible: one.icon_ === ""
                        textFormat: Text.PlainText
                        text: one.text
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: one.on ? Font.DemiBold : Font.Medium
                        color: one.on ? seg.c.accent : one.hovered ? seg.c.text : seg.c.muted
                    }
                    Icon { anchors.centerIn: parent; visible: one.icon_ !== ""; name: one.icon_; size: 15; color: one.on ? seg.c.accent : seg.c.muted }
                }
            }
        }
    }
    property real maximum: 0
}
