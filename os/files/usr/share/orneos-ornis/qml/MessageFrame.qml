// The frame of every message box of Ornis (Chat, Code, bots, groups), the same as Ornis on the web: rounded 20, a soft
// shadow, a Klein edge with a halo while one types. It never takes the mode's colour: the mode's chip says it.
// Dashed: a temporary conversation.
import QtQuick
import QtQuick.Effects
import QtQuick.Shapes

Rectangle {
    id: frame
    property bool lit: false             // typed in, or something held above it
    property bool dashed: false
    readonly property color edge: lit ? theme.c.action : theme.c.line
    radius: 20
    color: theme.c.field
    border.width: 1
    border.color: dashed ? "transparent" : edge
    Behavior on border.color { ColorAnimation { duration: 140 } }
    RectangularShadow {
        z: -2
        anchors.fill: parent
        radius: frame.radius
        blur: 26; offset.y: 8
        color: theme.c.elev
    }
    Rectangle {                          // the halo
        z: -1
        anchors.fill: parent; anchors.margins: -3
        radius: frame.radius + 3
        color: Qt.alpha(theme.c.action, 0.14)
        opacity: frame.lit ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }
    Loader {
        anchors.fill: parent
        active: frame.dashed
        sourceComponent: Shape {
            id: dashes
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: "transparent"
                strokeColor: frame.edge; strokeWidth: 1.2
                strokeStyle: ShapePath.DashLine; dashPattern: [4, 3]
                PathRectangle { x: 0.5; y: 0.5; width: dashes.width - 1; height: dashes.height - 1; radius: frame.radius }
            }
        }
    }
}
