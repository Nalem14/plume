// The titles of a long note, as on the web (C.rail): a few dashes beside its text, one per title, the one being read longer;
// the outline opens when the pointer comes near, a click goes there. Nothing on a short note.
import QtQuick
import QtQuick.Controls
import "components"

Item {
    id: rail
    required property var host                  // the Editor: headings(), goTo()
    required property var note                  // its NoteText
    readonly property var c: theme.c
    property var rows: []                       // [{level, title, pos, after}]
    property int current: 0
    property int hot: -1
    readonly property int top_: rows.reduce((a, r) => Math.min(a, r.level), 9)
    readonly property bool wanted: rows.length > 1 && note.contentHeight > note.height * 1.1 && width >= 460
    readonly property bool open: card.visible
    anchors.fill: parent
    visible: wanted

    function read() {
        const body = note.area.text
        const found = host.headings()
        rows = found.map((r, i) => {
            const from = body.indexOf("\n", r.pos), to = i + 1 < found.length ? found[i + 1].pos : body.length
            const said = from < 0 ? "" : body.slice(from, Math.min(to, from + 400)).replace(/^\s*(?:[-*+]|\d+\.)\s+(?:\[[ xX]\]\s+)?/gm, "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[*_`~>#|]/g, "").replace(/\s+/g, " ").trim()
            return { level: r.level, title: r.title, pos: r.pos, after: said.slice(0, 110) }
        })
        spot()
    }
    /** The title one is reading under */
    function spot() {
        if (!rows.length) return
        const y = note.contentY + 96
        let k = 0
        for (let i = 0; i < rows.length; i++) if (note.area.y + note.area.positionToRectangle(rows[i].pos).y <= y) k = i
        if (note.contentY + note.height >= note.contentHeight - 4) k = rows.length - 1
        current = k
    }
    function show() { closing.stop(); if (!card.visible) { card.visible = true; near(current) } }
    function hide() { closing.stop(); card.visible = false; hot = -1 }
    function near(i) { titles.positionViewAtIndex(i, ListView.Center) }
    function choose(i) { const at = rows[i].pos; host.goTo(at); current = i }

    Timer { id: reading; interval: 200; onTriggered: rail.read() }
    Timer { id: closing; interval: 220; onTriggered: rail.hide() }
    Connections { target: rail.note.area; function onTextChanged() { reading.restart() } }
    Connections { target: rail.note; function onContentYChanged() { Qt.callLater(rail.spot) } function onWidthChanged() { reading.restart() } }
    Connections { target: rail.host; function onKeyChanged() { rail.hide(); rail.rows = []; reading.restart() } }
    Component.onCompleted: reading.restart()

    AbstractButton {
        id: strip
        objectName: "titleRail"
        anchors.right: parent.right
        anchors.rightMargin: (rail.note.asideWidth > 0 ? rail.note.asideWidth : 0) + 12
        anchors.verticalCenter: parent.verticalCenter
        readonly property real step: Math.max(3, Math.min(11, (rail.height - 60) / Math.max(1, rail.rows.length)))
        width: 36; height: dashes.height + 16
        focusPolicy: Qt.TabFocus
        hoverEnabled: true
        Accessible.name: app.t.outline
        background: Rectangle { radius: 6; color: "transparent"; border.width: strip.visualFocus ? 2 : 0; border.color: rail.c.saffron }
        contentItem: Item {
            Column {
                id: dashes
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                Repeater {
                    model: rail.rows
                    Item {
                        required property var modelData
                        required property int index
                        width: 26; height: strip.step
                        Rectangle {
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            readonly property bool on: parent.index === rail.current
                            width: on ? 22 : [16, 11, 7][Math.min(2, parent.modelData.level - rail.top_)]
                            height: 2; radius: 1
                            color: on ? rail.c.text : rail.c.muted
                            opacity: on || parent.index === rail.hot ? 1 : 0.45
                            Behavior on width { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 120 } }
                        }
                    }
                }
            }
        }
        function under(y) { return Math.max(0, Math.min(rail.rows.length - 1, Math.floor((y - (height - dashes.height) / 2) / step))) }
        HoverHandler {
            id: over
            cursorShape: Qt.PointingHandCursor
            onHoveredChanged: { if (hovered) rail.show(); else { rail.hot = -1; closing.restart() } }
            onPointChanged: if (hovered) { const i = strip.under(point.position.y); if (i !== rail.hot) { rail.hot = i; rail.near(i) } }
        }
        onClicked: { if (over.hovered) rail.choose(strip.under(over.point.position.y)); else { rail.show(); titles.currentIndex = rail.current; titles.forceActiveFocus() } }
        Keys.onReturnPressed: clicked()
    }
    Surface {
        id: card
        visible: false
        raised: true
        radius: 12
        color: rail.c.card
        anchors.right: strip.left; anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(300, rail.width - 120)
        height: Math.min(480, rail.height - 40, titles.contentHeight + 16)
        Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.width: 1; border.color: rail.c.line }
        HoverHandler { onHoveredChanged: { if (hovered) closing.stop(); else closing.restart() } }
        ListView {
            id: titles
            anchors.fill: parent; anchors.margins: 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: rail.rows
            keyNavigationEnabled: true
            ListScrollBar { list: titles }
            Keys.onReturnPressed: rail.choose(currentIndex)
            Keys.onEscapePressed: { rail.hide(); strip.forceActiveFocus() }
            onActiveFocusChanged: if (!activeFocus && !over.hovered) closing.restart()
            delegate: AbstractButton {
                id: row
                required property var modelData
                required property int index
                readonly property bool on: index === rail.current
                width: ListView.view.width
                implicitHeight: said.implicitHeight + 12
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                Accessible.name: modelData.title
                onClicked: rail.choose(index)
                background: Rectangle {
                    radius: 6
                    color: row.on || row.hovered || row.index === rail.hot ? rail.c.hover : "transparent"
                    border.width: titles.activeFocus && titles.currentIndex === row.index ? 2 : 0; border.color: rail.c.saffron
                }
                contentItem: Item {
                    Column {
                        id: said
                        y: 6
                        x: 8 + 14 * Math.min(2, row.modelData.level - rail.top_)
                        width: parent.width - x - 8
                        spacing: 2
                        Text {
                            width: parent.width
                            textFormat: Text.PlainText
                            text: row.modelData.title
                            elide: Text.ElideRight; maximumLineCount: row.on ? 2 : 1; wrapMode: Text.Wrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: row.on ? Font.Bold : Font.Medium
                            color: row.on || row.hovered || row.index === rail.hot ? rail.c.text : rail.c.muted
                        }
                        Text {
                            visible: row.on && row.modelData.after !== ""
                            width: parent.width
                            textFormat: Text.PlainText
                            text: row.modelData.after
                            elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.Wrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: rail.c.muted
                        }
                    }
                }
            }
        }
    }
}
