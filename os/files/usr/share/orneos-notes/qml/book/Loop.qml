// How much of the goal of the day is written: a ring that closes
import QtQuick
import QtQuick.Shapes

Shape {
    property real part: 0
    property bool done: false
    width: 20; height: 20
    preferredRendererType: Shape.CurveRenderer
    ShapePath { strokeColor: theme.c.line; strokeWidth: 2.8; fillColor: "transparent"; PathAngleArc { centerX: 10; centerY: 10; radiusX: 8; radiusY: 8; startAngle: 0; sweepAngle: 360 } }
    ShapePath { strokeColor: done ? theme.c.ok : theme.c.saffron; strokeWidth: part > 0 ? 2.8 : 0; capStyle: ShapePath.RoundCap; fillColor: "transparent"; PathAngleArc { centerX: 10; centerY: 10; radiusX: 8; radiusY: 8; startAngle: -90; sweepAngle: Math.max(0.01, part) * 360 } }
}
