// Buttons on as many lines as they need, each line centred (a Flow only starts from the left).
import QtQuick

Item {
    id: box
    property int spacing: 8
    implicitHeight: 0
    onWidthChanged: Qt.callLater(lay)
    onChildrenChanged: Qt.callLater(lay)
    Component.onCompleted: { for (const c of children) { c.widthChanged.connect(() => Qt.callLater(box.lay)); c.visibleChanged.connect(() => Qt.callLater(box.lay)) } lay() }
    function lay() {
        const lines = [[]]
        let w = 0, y = 0
        for (const c of children) {
            if (!c.visible) continue
            if (w > 0 && w + spacing + c.width > width) { lines.push([]); w = 0 }
            w += (w > 0 ? spacing : 0) + c.width
            lines[lines.length - 1].push(c)
        }
        for (const line of lines) {
            let x = (width - line.reduce((n, c) => n + c.width, spacing * (line.length - 1))) / 2, h = 0
            for (const c of line) { c.x = Math.round(x); c.y = y; x += c.width + spacing; h = Math.max(h, c.height) }
            y += h + spacing
        }
        implicitHeight = Math.max(0, y - spacing)
    }
}
