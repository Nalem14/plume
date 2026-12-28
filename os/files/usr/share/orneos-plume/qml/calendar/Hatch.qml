// Slanted lines on a surface: a trip, an invitation not answered yet (docs/REFONTE-ORNIS.md: what is not settled is hatched).
import QtQuick

Rectangle {
    id: hatch
    property color ink: "black"
    property real step: 6
    color: "transparent"
    Canvas {
        anchors.fill: parent
        anchors.margins: hatch.border.width
        property color ink: hatch.ink
        onInkChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const g = getContext("2d")
            g.clearRect(0, 0, width, height)
            g.strokeStyle = ink
            g.lineWidth = 1.2
            g.beginPath()
            for (let x = -height; x < width; x += hatch.step) {
                g.moveTo(x, height)
                g.lineTo(x + height, 0)
            }
            g.stroke()
        }
    }
}
