// Something is being worked out: a small arc that turns, and its words.
import QtQuick

Row {
    id: think
    property string text
    spacing: 10
    Item {
        anchors.verticalCenter: parent.verticalCenter
        width: 16; height: 16
        Rectangle { anchors.fill: parent; radius: 8; color: "transparent"; border.width: 2; border.color: theme.c.line }
        Canvas {
            anchors.fill: parent
            onPaint: { const g = getContext("2d"); g.reset(); g.strokeStyle = "#F0A202"; g.lineWidth = 2; g.beginPath(); g.arc(8, 8, 7, -Math.PI / 2, 0); g.stroke() }
            RotationAnimator on rotation { running: think.visible; from: 0; to: 360; duration: 900; loops: Animation.Infinite }
        }
    }
    Say { anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, think.parent ? think.parent.width - 26 : implicitWidth); text: think.text; color: theme.c.muted }
}
