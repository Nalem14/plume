// The colours of a calendar or of an event.
import QtQuick
import QtQuick.Controls
import "../components"
import "words.js" as W

Flow {
    id: root
    property string value
    property string none                // a first choice without a colour (« Celle de l'agenda »)
    signal picked(string color)
    spacing: 8
    OButton { visible: root.none !== ""; height_: 28; text: root.none; iconName: root.value === "" ? "check" : ""; iconSize: 13; onClicked: root.picked("") }
    Repeater {
        // a colour chosen elsewhere has its place too
        model: !root.value || W.PALETTE.some(x => x.toLowerCase() === root.value.toLowerCase()) ? W.PALETTE : [root.value].concat(W.PALETTE)
        AbstractButton {
            id: one
            required property string modelData
            readonly property bool on: modelData.toLowerCase() === root.value.toLowerCase()
            implicitWidth: 28; implicitHeight: 28
            hoverEnabled: true
            Accessible.role: Accessible.RadioButton; Accessible.checked: on; Accessible.name: W.t("color") + " " + modelData
            onClicked: root.picked(modelData)
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            background: Rectangle {
                radius: 14; color: "transparent"
                border.width: one.on || one.visualFocus ? 2 : 0; border.color: one.visualFocus ? theme.c.saffron : one.modelData
                Rectangle { anchors.centerIn: parent; width: one.on ? 18 : one.hovered ? 26 : 22; height: width; radius: width / 2; color: one.modelData; Behavior on width { NumberAnimation { duration: 100 } } }
            }
        }
    }
}
