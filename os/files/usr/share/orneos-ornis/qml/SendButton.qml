// The round button of every message box of Ornis: an arrow (the paper plane is for an e-mail), a clock when the message
// waits for the reply, a square with a turning arc while Ornis works.
import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import "components"

AbstractButton {
    id: button
    property bool stopping: false        // Ornis works and nothing is written: a click stops it
    property bool waiting: false         // written while Ornis works: sent after the reply
    readonly property var c: theme.c
    implicitWidth: 36; implicitHeight: 36
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: stopping ? app.t.stop : waiting ? app.t.send_later : app.t.send
    ToolTip.text: Accessible.name; ToolTip.delay: 450; ToolTip.visible: hovered
    background: Rectangle {
        radius: width / 2
        color: button.stopping ? button.c.text : !button.enabled ? button.c.hover : button.hovered ? button.c.actionHover : button.c.action
        Behavior on color { ColorAnimation { duration: 120; easing.type: Easing.OutCubic } }
        Rectangle {
            anchors.fill: parent; anchors.margins: -3
            radius: width / 2; color: "transparent"
            border.width: 2; border.color: button.c.saffron
            visible: button.visualFocus
        }
        Loader {
            anchors.fill: parent; anchors.margins: -4
            active: button.stopping && !button.visualFocus
            sourceComponent: Shape {
                id: arc
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    fillColor: "transparent"; strokeColor: button.c.saffron; strokeWidth: 2; capStyle: ShapePath.RoundCap
                    PathAngleArc { centerX: arc.width / 2; centerY: arc.height / 2; radiusX: arc.width / 2 - 1; radiusY: arc.width / 2 - 1
                                   startAngle: -135; sweepAngle: 84 }
                }
                ShapePath {
                    fillColor: "transparent"; strokeColor: button.c.accent; strokeWidth: 2; capStyle: ShapePath.RoundCap
                    PathAngleArc { centerX: arc.width / 2; centerY: arc.height / 2; radiusX: arc.width / 2 - 1; radiusY: arc.width / 2 - 1
                                   startAngle: -45; sweepAngle: 84 }
                }
                RotationAnimator on rotation {
                    running: button.visible && Qt.styleHints.reduceMotion !== true
                    from: 0; to: 360; duration: 1300; loops: Animation.Infinite
                }
            }
        }
    }
    contentItem: Item {
        Rectangle { visible: button.stopping; anchors.centerIn: parent; width: 11; height: 11; radius: 2.5; color: button.c.bg }
        Icon {
            visible: !button.stopping
            anchors.centerIn: parent
            name: button.waiting ? "clock" : "arrowUp"; size: 19
            color: button.enabled ? button.c.actionText : button.c.muted
        }
    }
}
