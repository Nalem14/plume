// A cover, drawn from the title when there is no picture (js/livre-edge.js): water, rings, trains, hills, a grid.
import QtQuick
import QtQuick.Effects
import "ink.js" as Ink

Item {
    id: cover
    property var book: ({})                          // {kind, tint, title, author, image}
    property bool small: false
    property bool flat: false                        // as a picture: no shadow, no rounded corner, the name of the author
    readonly property var k: Ink.covers[book.tint] || Ink.covers.klein
    readonly property real u: width / 200            // drawn on a page of 200 by 300
    implicitWidth: 104
    height: width * 1.5
    // the title in lines of at most twelve signs, as big as they allow
    readonly property var lines: {
        const out = []
        for (const w of String(book.title || "").split(/\s+/)) {
            const l = out.length ? out[out.length - 1] : null
            if (l !== null && (l + " " + w).length <= 12) out[out.length - 1] = l + " " + w
            else out.push(w)
        }
        return out.slice(0, 5)
    }
    readonly property real big: Math.max(13, Math.min(32, Math.floor(200 / Math.max.apply(null, lines.map(l => l.length).concat([1])) * 1.42), Math.floor(108 / Math.max(1, lines.length))))
    readonly property real end: 18 + big + (lines.length - 1) * big * 1.06
    readonly property real top_: Math.max(118, end + 34)

    RectangularShadow { visible: !cover.small && !cover.flat; anchors.fill: page; radius: 4; blur: 26; spread: -8; offset.y: 14; color: theme.c.elev }
    RectangularShadow { visible: !cover.flat; anchors.fill: page; radius: 3; blur: 4; offset.y: 1; color: Qt.alpha(theme.c.elev, 0.5) }
    Rectangle {
        id: page
        anchors.fill: parent
        radius: cover.flat ? 0 : cover.small ? 2 : 4
        color: cover.k[0]
        clip: true
        Image { anchors.fill: parent; visible: cover.book.kind === "picture"; source: visible ? cover.book.image || "" : ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 480 }
        Canvas {
            id: art
            anchors.fill: parent
            visible: cover.book.kind !== "picture"
            property var seed: [cover.book.kind, cover.book.tint, cover.top_, width]
            onSeedChanged: requestPaint()
            onPaint: {
                const x = getContext("2d"), top = cover.top_, k = 300 - top, ink = cover.k[1], mark = cover.k[2], kind = cover.book.kind
                x.reset(); x.scale(cover.u, cover.u)
                const disc = (cx, cy, r) => { x.globalAlpha = 1; x.fillStyle = mark; x.beginPath(); x.arc(cx, cy, r, 0, 7); x.fill() }
                const bar = (a, b, w, h, r, alpha, on) => { x.globalAlpha = alpha; x.fillStyle = on ? mark : ink; x.beginPath(); x.roundedRect(a, b, w, h, r, r); x.fill() }
                x.strokeStyle = ink
                if (kind === "water") {
                    x.globalAlpha = 0.75
                    for (let i = 0; i < 14; i++) { const y = top + k * Math.pow(i / 13.2, 1.55); x.lineWidth = 0.7 + i * 0.17; x.beginPath(); x.moveTo(0, y); x.lineTo(200, y); x.stroke() }
                    disc(146, top + 3, 17)
                } else if (kind === "rings") {
                    x.save(); x.beginPath(); x.rect(0, top - 8, 200, 300); x.clip(); x.globalAlpha = 0.75; x.lineWidth = 1
                    for (let i = 0; i < 9; i++) { const a = 7 + i * 14, b = 9 + i * 15; x.beginPath(); x.ellipse(128 - a, top + k * 0.55 - b, 2 * a, 2 * b); x.stroke() }
                    x.restore()
                } else if (kind === "trains") {
                    [168, 120, 150, 60, 140, 96, 168].forEach((w, i) => bar(16, top + i * (k - 24) / 7, w, (k - 24) / 14, (k - 24) / 28, i === 3 ? 1 : 0.55, i === 3))
                } else if (kind === "hills") {
                    disc(58, top + 20, 20); x.fillStyle = ink
                    x.globalAlpha = 0.55; x.beginPath(); x.moveTo(0, top + k * 0.5); x.quadraticCurveTo(50, top + k * 0.2, 104, top + k * 0.48); x.quadraticCurveTo(158, top + k * 0.76, 200, top + k * 0.36); x.lineTo(200, 300); x.lineTo(0, 300); x.fill()
                    x.globalAlpha = 0.85; x.beginPath(); x.moveTo(0, top + k * 0.72); x.quadraticCurveTo(62, top + k * 0.5, 120, top + k * 0.74); x.quadraticCurveTo(178, top + k * 0.98, 200, top + k * 0.66); x.lineTo(200, 300); x.lineTo(0, 300); x.fill()
                } else {
                    const g = k / 4.6
                    for (let i = 0; i < 24; i++) bar(17 + i % 6 * 28.4, top + Math.floor(i / 6) * g, 22, g * 0.74, 0, i === 15 ? 1 : [0.25, 0.6, 0.9, 0.45, 0.75][i * 7 % 5] * 0.55, i === 15)
                }
            }
        }
        Repeater {
            model: cover.book.kind === "picture" ? [] : cover.lines
            Text {
                required property string modelData
                required property int index
                x: 17 * cover.u; y: (18 + index * cover.big * 1.06) * cover.u
                textFormat: Text.PlainText; text: modelData
                font.family: "Literata"; font.pixelSize: Math.max(1, cover.big * cover.u); font.weight: Font.DemiBold
                color: cover.k[1]
            }
        }
        Text {
            visible: cover.book.kind !== "picture" && (!cover.small || cover.flat)
            x: 17 * cover.u; y: (cover.end + 11) * cover.u; width: parent.width - 2 * x
            textFormat: Text.PlainText; text: String(cover.book.author || "").slice(0, 34); elide: Text.ElideRight
            font.family: "Literata"; font.pixelSize: Math.max(1, 11 * cover.u)
            color: cover.k[1]
        }
        // the back of the book
        Rectangle { visible: !cover.small; width: 5; height: parent.height; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#40000000" } GradientStop { position: 1; color: "transparent" } } }
    }
}
