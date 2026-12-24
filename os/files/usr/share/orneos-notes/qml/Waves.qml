// The misspelt words of a text, underlined over it (nothing goes into the text): those in sight only, read again as one types.
// The word being typed waits for a space or a pause. spell: notes_core/spelling.py.
import QtQuick

Item {
    id: waves
    property var field                      // the TextArea it lies in
    property var view: null                 // the Flickable the text scrolls in, null when all of it shows
    property real offset: 0                  // where the text starts in the view
    property bool on: false
    property var shown: []                  // [[start, length]] of the misspelt words in sight
    anchors.fill: parent

    function read(typing) {
        if (!on) { if (shown.length) shown = []; return }
        const from = view ? field.positionAt(0, Math.max(0, view.contentY - offset - 200)) : 0
        const to = view ? field.positionAt(field.width, view.contentY - offset + view.height + 200) : field.length
        shown = spell.within(field.textDocument, typing && field.activeFocus ? field.cursorPosition : -1, from, to).slice(0, 200)
    }
    onOnChanged: read(false)
    Component.onCompleted: read(false)
    Timer { id: pause; interval: 700; onTriggered: waves.read(false) }
    Timer { id: soon; interval: 60; onTriggered: waves.read(true) }
    Connections { target: spell; function onRevisionChanged() { waves.read(true); pause.restart() } }
    Connections {
        target: waves.field
        function onTextChanged() { if (waves.on) { waves.read(true); pause.restart() } }
        function onContentHeightChanged() { soon.restart() }
        function onWidthChanged() { soon.restart() }
        function onActiveFocusChanged() { if (waves.on) pause.restart() }
    }
    Connections { target: waves.view; function onContentYChanged() { if (!soon.running) soon.start() } function onHeightChanged() { soon.restart() } }

    Repeater {
        model: waves.shown.length                 // (by number: the drawings stay while one types)
        Canvas {
            required property int index
            readonly property var modelData: waves.shown[index] || [0, 0]
            readonly property var tick: [waves.field.width, waves.field.contentHeight, waves.field.layoutTick]
            readonly property rect a: { tick; return waves.field.positionToRectangle(modelData[0]) }
            readonly property rect b: { tick; return waves.field.positionToRectangle(modelData[0] + modelData[1]) }
            x: a.x; y: a.y + a.height - 3
            width: Math.max(4, b.x - a.x); height: 4
            visible: Math.abs(b.y - a.y) < 2
            onWidthChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                ctx.strokeStyle = theme.c.danger
                ctx.lineWidth = 1.2
                ctx.beginPath()
                for (let px = 0; px <= width; px += 2)
                    px === 0 ? ctx.moveTo(px, 3) : ctx.lineTo(px, (px / 2) % 2 ? 1 : 3)
                ctx.stroke()
            }
        }
    }
}
