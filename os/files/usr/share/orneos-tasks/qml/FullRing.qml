// The closed ring of Tâches, the same as on the web: it starts at the top and turns clockwise. The open ring of the
// kit (components/Ring.qml) keeps the shape of the logo; here a full turn is a full day, a list or a session.
import QtQuick

Canvas {
    id: ring
    property var segments: []                     // [{from, to, color}], 0 to 1
    property color trackColor: "transparent"
    property real lineWidth: 5
    property real gap: 0                          // between two segments, in pixels
    property bool marks: false                    // the sixty marks of a clock, inside
    implicitWidth: 60; implicitHeight: 60
    antialiasing: true
    onSegmentsChanged: requestPaint()
    onTrackColorChanged: requestPaint()
    onLineWidthChanged: requestPaint()
    onGapChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d"), c = Math.min(width, height) / 2, r = c - lineWidth / 2, top = -Math.PI / 2
        ctx.reset()
        if (r <= 0) return
        ctx.translate(width / 2, height / 2)
        ctx.lineWidth = lineWidth
        if (trackColor.a > 0) { ctx.strokeStyle = trackColor; ctx.beginPath(); ctx.arc(0, 0, r, 0, 2 * Math.PI, false); ctx.stroke() }
        const cut = segments.length > 1 ? Math.min(gap / r, 2 * Math.PI / segments.length * 0.3) : 0
        for (const s of segments) {
            const a = top + s.from * 2 * Math.PI, b = top + s.to * 2 * Math.PI - cut
            if (b <= a) continue
            ctx.strokeStyle = s.color; ctx.beginPath(); ctx.arc(0, 0, r, a, b, false); ctx.stroke()
        }
        if (!marks) return
        const u = c / 100
        for (let i = 0; i < 60; ++i) {
            const major = i % 5 === 0, t = i * Math.PI / 30, from = 82 * u, to = (major ? 73 : 78) * u
            ctx.lineWidth = Math.max(1, u); ctx.strokeStyle = Qt.rgba(1, 1, 1, major ? 0.6 : 0.35)
            ctx.beginPath(); ctx.moveTo(from * Math.sin(t), -from * Math.cos(t)); ctx.lineTo(to * Math.sin(t), -to * Math.cos(t)); ctx.stroke()
        }
    }
}
