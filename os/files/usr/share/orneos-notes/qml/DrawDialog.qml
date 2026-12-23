// A drawing by the mouse, the finger or the pen (its pressure counts), kept in the note as a picture that carries its strokes:
// it opens again here, or on the web, to go on. What is drawn is drawn once on the canvas; only an eraser draws it all again.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var editor: null
    property string old: ""                       // the reference of the drawing opened again
    property var strokes: []
    property var gone: []
    property var now: null
    property string ink: "ink"
    property real size: 2.6
    property bool erasing: false
    property bool dirty: false
    readonly property var inks: ({ "ink": theme.dark ? "#E8ECF3" : "#0F2440", "l-klein": theme.dark ? "#8A9EFF" : "#002FA7", "l-vdg": theme.dark ? "#5CC2AC" : "#2A7262", "danger": theme.dark ? "#FF7A5C" : "#B8331B", "safran": "#F0A202" })
    signal noted(string key)
    width: Math.min(940, parent ? parent.width - 48 : 940)
    title: app.t.drawing
    guard: true
    function state() { return dirty ? String(strokes.length) : "" }

    function start(e, ref) {
        editor = e || null; old = ref || ""
        strokes = []; gone = []; now = null; erasing = false; dirty = false; ink = "ink"
        open()
        if (old) capture.openDrawing(editor.key, old)
    }
    Connections {
        target: capture
        function onDrawingReady(ref, d) {
            if (ref !== dialog.old || !dialog.visible) return
            if (!d.s) { win.toast.show(app.t.drawing_old); return }
            const k = Math.min(1, sheet.width / d.w, sheet.height / d.h)
            dialog.strokes = d.s.map(s => ({ c: s.c, w: s.w * k, p: s.p.map(p => [p[0] * k, p[1] * k, p[2]]) }))
            sheet.again()
        }
    }
    function save() {
        if (!strokes.length) return
        if (!dirty) { close(); return }
        const key = editor ? editor.key : ""
        if (editor) editor.flush()
        const out = capture.drawing(key, strokes, old)
        if (out.insert) editor.insertAt(editor.cursor(), out.insert)
        else if (!editor && out.key) noted(out.key)
        dirty = false
        close()
    }
    function rub(x, y) {
        const kept = strokes.filter(s => !s.p.some(q => Math.hypot(q[0] - x, q[1] - y) < 12))
        if (kept.length === strokes.length) return
        gone = strokes.filter(s => kept.indexOf(s) < 0); strokes = kept; dirty = true; sheet.again()
    }
    function undo() { if (!strokes.length) return; const s = strokes.slice(); gone = gone.concat([s.pop()]); strokes = s; dirty = true; sheet.again() }
    function redo() { if (!gone.length) return; const g = gone.slice(); strokes = strokes.concat([g.pop()]); gone = g; dirty = true; sheet.again() }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(260, Math.min(460, (dialog.parent ? dialog.parent.height : 700) - 260))
        radius: 8
        color: dialog.c.card
        border.width: 1; border.color: dialog.c.line
        Canvas {
            id: sheet
            anchors.fill: parent; anchors.margins: 1
            property bool whole: true
            property int drawnTo: 0
            renderStrategy: Canvas.Cooperative
            Accessible.name: app.t.drawing
            function again() { whole = true; requestPaint() }
            onWidthChanged: again()
            onHeightChanged: again()
            function line(ctx, s, from) {
                const p = s.p
                ctx.strokeStyle = ctx.fillStyle = dialog.inks[s.c] || dialog.inks.ink
                ctx.lineCap = ctx.lineJoin = "round"
                if (p.length < 2) { ctx.beginPath(); ctx.arc(p[0][0], p[0][1], s.w * 0.7, 0, 7); ctx.fill(); return }
                for (let i = Math.max(1, from); i < p.length; i++) {
                    const a = p[i - 1], b = p[i], z = p[i - 2] || a
                    ctx.lineWidth = s.w * (0.45 + 1.1 * (b[2] || 0.5))
                    ctx.beginPath(); ctx.moveTo((z[0] + a[0]) / 2, (z[1] + a[1]) / 2); ctx.quadraticCurveTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); ctx.stroke()
                }
            }
            onPaint: {
                const ctx = getContext("2d")
                if (whole) { ctx.clearRect(0, 0, width, height); dialog.strokes.forEach(s => line(ctx, s, 1)); drawnTo = 0; whole = false }
                if (dialog.now) { line(ctx, dialog.now, drawnTo); drawnTo = dialog.now.p.length }
            }
            PointHandler {
                id: hand
                acceptedDevices: PointerDevice.AllDevices
                acceptedButtons: Qt.LeftButton
                target: null
                readonly property bool eraser: dialog.erasing || point.device && point.device.pointerType === PointerDevice.Eraser
                function at() { const q = point.position, pen = point.device && point.device.pointerType === PointerDevice.Pen; return [Math.round(q.x * 10) / 10, Math.round(q.y * 10) / 10, pen ? Math.round(point.pressure * 100) / 100 : 0.5] }
                onActiveChanged: {
                    if (active) {
                        if (eraser) { dialog.rub(point.position.x, point.position.y); return }
                        sheet.drawnTo = 0
                        dialog.now = { c: dialog.ink, w: dialog.size, p: [at()] }
                        dialog.gone = []
                        sheet.requestPaint()
                    } else if (dialog.now) {
                        dialog.strokes = dialog.strokes.concat([dialog.now]); dialog.now = null; dialog.dirty = true
                    }
                }
                onPointChanged: {
                    if (!active) return
                    if (eraser && !dialog.now) { dialog.rub(point.position.x, point.position.y); return }
                    if (!dialog.now) return
                    const p = at(), last = dialog.now.p[dialog.now.p.length - 1]
                    if (Math.hypot(last[0] - p[0], last[1] - p[1]) > 1.2) { dialog.now.p.push(p); sheet.requestPaint() }
                }
            }
            HoverHandler { cursorShape: Qt.CrossCursor }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: ["ink", "l-klein", "l-vdg", "danger", "safran"]
            AbstractButton {
                id: pot
                required property string modelData
                required property int index
                width: 36; height: 36
                Accessible.name: app.t.drawing + " " + (index + 1)
                onClicked: { dialog.ink = modelData; dialog.erasing = false }
                Rectangle { anchors.centerIn: parent; width: 22; height: 22; radius: 11; color: dialog.inks[pot.modelData] }
                Rectangle { anchors.centerIn: parent; width: 30; height: 30; radius: 15; color: "transparent"; border.width: 2; border.color: dialog.c.saffron; visible: !dialog.erasing && dialog.ink === pot.modelData || pot.visualFocus }
            }
        }
        Item { width: 8; height: 36 }
        Repeater {
            model: [{ w: 1.6, text: app.t.fine }, { w: 2.6, text: app.t.medium }, { w: 5.5, text: app.t.thick }]
            OButton { required property var modelData; height_: 36; text: modelData.text; kind: dialog.size === modelData.w ? "accent" : "quiet"; onClicked: { dialog.size = modelData.w; dialog.erasing = false } }
        }
        Item { width: 8; height: 36 }
        OButton { height_: 36; text: app.t.eraser; kind: dialog.erasing ? "accent" : "quiet"; onClicked: dialog.erasing = !dialog.erasing }
        OButton { height_: 36; implicitWidth: 38; kind: "quiet"; iconName: "reply"; tip: app.t.undo + "  (Ctrl+Z)"; enabled: dialog.strokes.length > 0; onClicked: dialog.undo() }
        OButton { height_: 36; implicitWidth: 38; kind: "quiet"; iconName: "forward"; tip: app.t.redo + "  (Ctrl+Maj+Z)"; enabled: dialog.gone.length > 0; onClicked: dialog.redo() }
        OButton { height_: 36; implicitWidth: 38; kind: "quiet"; iconName: "trash"; tip: app.t.erase; enabled: dialog.strokes.length > 0; onClicked: { dialog.gone = dialog.strokes; dialog.strokes = []; dialog.dirty = true; sheet.again() } }
    }
    Shortcut { sequence: "Ctrl+Z"; enabled: dialog.visible; onActivated: dialog.undo() }
    Shortcut { sequence: "Ctrl+Shift+Z"; enabled: dialog.visible; onActivated: dialog.redo() }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; text: dialog.old || !dialog.editor ? app.t.save : app.t.add_to_note; enabled: dialog.strokes.length > 0; onClicked: dialog.save() }
    ]
}
