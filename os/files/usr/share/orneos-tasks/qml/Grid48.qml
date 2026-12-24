// The fine grid of the Klein field.
import QtQuick

Canvas {
    id: grid
    property color line: Qt.rgba(1, 1, 1, theme.dark ? 0.07 : 0.09)
    onLineChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const g = getContext("2d")
        g.reset(); g.fillStyle = line
        for (let x = 47; x < width; x += 48) g.fillRect(x, 0, 1, height)
        for (let y = 47; y < height; y += 48) g.fillRect(0, y, width, 1)
    }
}
