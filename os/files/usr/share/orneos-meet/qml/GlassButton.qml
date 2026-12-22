// A round button over a picture or a video: smoked glass, white icon (or a short text), always readable on any
// frame. `big` for full screen. An icon alone always says what it does (tip).
import QtQuick
import QtQuick.Controls
import "components"

AbstractButton {
    id: b
    property string iconName: ""
    property bool filled: false
    property bool big: false
    property bool solid: false           // the main action (play): a white disc, the icon in Klein
    property string tip
    readonly property real side: solid ? (big ? 72 : 56) : (big ? 40 : 30)
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    implicitHeight: side
    implicitWidth: text ? label.implicitWidth + (big ? 24 : 18) : side
    Accessible.name: text || tip
    ToolTip.visible: tip !== "" && hovered && !solid
    ToolTip.text: tip
    ToolTip.delay: 500

    background: Rectangle {
        radius: height / 2
        color: b.solid ? (b.hovered ? "white" : Qt.alpha("white", 0.94))
             : b.down ? Qt.alpha("white", 0.3) : b.hovered ? Qt.alpha("white", 0.2) : Qt.alpha("#0A192F", 0.5)
        border.width: b.solid ? 0 : 1
        border.color: Qt.alpha("white", 0.14)
        scale: b.solid && b.hovered ? 1.06 : 1
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            // a play triangle looks centred a little to the right
            anchors.horizontalCenterOffset: b.iconName === "play" && b.solid ? 2 : 0
            visible: !b.text && b.iconName !== ""
            name: b.iconName
            filled: b.filled
            size: b.solid ? (b.big ? 30 : 24) : (b.big ? 20 : 16)
            color: b.solid ? theme.c.action : "white"
        }
        Text {
            id: label
            textFormat: Text.PlainText
            anchors.centerIn: parent
            visible: !!b.text
            text: b.text
            font.pixelSize: b.big ? 14 : 12; font.weight: Font.DemiBold
            font.features: { "tnum": 1 }
            color: "white"
        }
    }
}
