// The edge: the whole book on one band, a line per scene, as thick as it is long. It says what is asked of it: how far the book is, who sees each scene, the
// tension, where someone is. A line is chosen by its place; the arrows go from one to the next.
import QtQuick
import QtQuick.Controls
import "../components"
import "ink.js" as Ink

Item {
    id: edge
    property string shows: "state"
    property string cur: ""
    property var hits: null
    property bool bare: false                        // no names of parts
    property bool onDark: false                      // on the blue of the day
    property real lineHeight: 26
    signal chosen(string key)
    property var chapters: []
    property var places: []                          // [{key, x, w, …}] of the lines
    property int at: -1                              // the line of the keyboard
    property int hot: -1
    implicitHeight: 58
    activeFocusOnTab: true
    Accessible.role: Accessible.Slider
    Accessible.name: books.t.edge
    Accessible.description: at >= 0 && at < places.length ? places[at].key ? books.about(places[at].key).title || "" : "" : ""
    function draw() { chapters = books.edge(shows, hits); arrange() }
    onShowsChanged: draw()
    onHitsChanged: draw()
    onVisibleChanged: if (visible) draw()
    Component.onCompleted: draw()
    Connections { target: books; enabled: edge.visible; function onChanged() { edge.draw() } }
    onWidthChanged: arrange()
    // each line has at least two pixels, whatever its length
    function arrange() {
        const cs = chapters, out = []
        if (width <= 0 || !cs.length) { places = []; return }
        const gaps = cs.reduce((a, c, i) => a + (i ? c.first ? 14 : 4 : 0) + c.scenes.length - 1, 0), room = Math.max(1, width - gaps)
        const total = cs.reduce((a, c) => a + c.weight, 0) || 1
        let x = 0
        cs.forEach((c, i) => {
            if (i) x += c.first ? 14 : 4
            c.scenes.forEach((s, j) => {
                if (j) x += 1
                const w = Math.max(1.2, s.weight / total * room)
                out.push(Object.assign({ x: x, w: w, part: j ? "" : c.title }, s))
                x += w
            })
        })
        places = out
        at = out.findIndex(s => s.key === cur)
        band.requestPaint()
    }
    onCurChanged: { at = places.findIndex(s => s.key === cur); band.requestPaint() }
    onHotChanged: band.requestPaint()
    Connections { target: theme; function onChanged() { band.requestPaint() } }
    function near(x) {
        let best = -1, d = 1e9
        places.forEach((s, i) => { const v = x < s.x ? s.x - x : x > s.x + s.w ? x - s.x - s.w : 0; if (v < d) { d = v; best = i } })
        return best
    }

    Repeater {
        model: edge.bare ? [] : edge.places.filter(s => s.part)
        Say { required property var modelData; x: modelData.x; y: edge.onDark ? Math.max(0, edge.height - edge.lineHeight - 40) : 2; text: modelData.part; mono: true; size: 11; color: edge.onDark ? "#D3DCF6" : theme.c.muted }
    }
    Canvas {
        id: band
        anchors.fill: parent
        onPaint: {
            const x = getContext("2d"), low = height - 9
            x.reset()
            edge.places.forEach((s, i) => {
                const here = s.key === edge.cur, h = Math.min(low, (s.high || edge.lineHeight) + (i === edge.hot ? 4 : 0)), color = edge.onDark ? here ? theme.c.saffron : "#FFFFFF" : Ink.line(theme, s.color)
                x.globalAlpha = s.dim ? 0.16 : s.idea ? 0.75 : edge.onDark && !here ? 0.9 : 1
                if (s.idea) {
                    x.save(); x.beginPath(); x.rect(s.x, low - h, s.w, h); x.clip(); x.strokeStyle = color; x.lineWidth = 1.4
                    for (let k = s.x - h; k < s.x + s.w + h; k += 5) { x.beginPath(); x.moveTo(k, low); x.lineTo(k + h * 0.47, low - h); x.stroke() }
                    x.restore()
                } else { x.fillStyle = color; x.beginPath(); x.roundedRect(s.x, low - h, s.w, h, 1.5, 1.5); x.fill() }
                if (here) { x.globalAlpha = 1; x.fillStyle = theme.c.saffron; x.beginPath(); x.roundedRect(s.x, height - 7, s.w, 4, 2, 2); x.fill() }
            })
        }
    }
    Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 6; color: "transparent"; border.width: edge.activeFocus && edge.keys ? 2 : 0; border.color: theme.c.saffron }
    property bool keys: false
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; onPointChanged: edge.hot = hovered ? edge.near(point.position.x) : -1; onHoveredChanged: if (!hovered) edge.hot = -1 }
    TapHandler { onTapped: point => { const s = edge.places[edge.near(point.position.x)]; if (s) edge.chosen(s.key) } }
    Keys.onPressed: event => {
        const n = edge.places.length, k = event.key
        let i = edge.at
        if (k === Qt.Key_Right || k === Qt.Key_Down) i++
        else if (k === Qt.Key_Left || k === Qt.Key_Up) i--
        else if (k === Qt.Key_Home) i = 0
        else if (k === Qt.Key_End) i = n - 1
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) { if (edge.places[edge.at]) edge.chosen(edge.places[edge.at].key); event.accepted = true; return }
        else return
        edge.keys = true; edge.at = Math.max(0, Math.min(n - 1, i)); edge.hot = edge.at; event.accepted = true
    }
    onActiveFocusChanged: if (!activeFocus) { keys = false; hot = -1 }
    // what the line under the pointer is
    Popup {
        objectName: "hint"
        id: tip
        readonly property var s: edge.hot >= 0 ? edge.places[edge.hot] : null
        readonly property var about: s ? books.about(s.key) : ({})
        visible: s !== null && s !== undefined
        closePolicy: Popup.NoAutoClose
        padding: 11; topPadding: 8; bottomPadding: 9
        width: Math.min(280, said.implicitWidth + 22)
        x: s ? Math.max(0, Math.min(edge.width - width, s.x + s.w / 2 - width / 2)) : 0
        y: edge.height + 4
        margins: 8
        background: Rectangle { radius: 8; color: theme.dark ? theme.c.overlay : "#0F2440"; border.width: theme.dark ? 1 : 0; border.color: theme.c.overlayLine }
        contentItem: Column {
            id: said
            spacing: 1
            Say { text: tip.about.title || ""; width: Math.min(implicitWidth, 258); elide: Text.ElideRight; size: 13; font.weight: Font.Bold; color: "white" }
            Say { text: tip.about.sub || ""; width: Math.min(implicitWidth, 258); wrapMode: Text.WordWrap; size: 13; color: "#C5D0E4" }
            Say { visible: text !== ""; text: tip.about.summary || ""; width: Math.min(implicitWidth, 258); wrapMode: Text.WordWrap; topPadding: 3; size: 13; color: "white"; maximumLineCount: 4; elide: Text.ElideRight }
        }
    }
}
