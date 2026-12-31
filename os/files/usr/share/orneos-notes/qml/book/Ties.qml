// The ties between people, drawn: each one on a circle, a line for what binds two of them
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Column {
    id: ties
    property var d: ({ people: [], links: [], all: 0 })
    spacing: 14
    function read() { if (books.key) { d = books.ties(); lines.requestPaint() } }
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { ties.read() } }
    Connections { target: theme; function onChanged() { lines.requestPaint() } }
    RowLayout {
        width: parent.width; spacing: 12
        Column { Layout.fillWidth: true; spacing: 4; Say { width: parent.width; text: books.t.tiesTitle; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; wrapMode: Text.WordWrap } Say { width: parent.width; text: books.t.tiesHow; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
        OButton { visible: !world.ro; Layout.alignment: Qt.AlignTop; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.newTie; onClicked: tying.start({ a: ties.d.people.length ? ties.d.people[0].key : "" }) }
    }
    Panel { visible: ties.d.all < 2; width: parent.width; Say { width: parent.width; text: books.t.tieNeeds; muted: true; wrapMode: Text.WordWrap } }
    Surface {
        id: frame
        visible: ties.d.all >= 2
        width: parent.width; height: Math.max(360, Math.min(620, 220 + ties.d.people.length * 34)) * Math.min(1, Math.max(0.75, width / 820))
        function place(key) { const n = ties.d.people.length, i = ties.d.people.findIndex(p => p.key === key), a = -Math.PI / 2 + 2 * Math.PI * i / Math.max(1, n); return i < 0 ? null : { x: width / 2 + (n === 1 ? 0 : (width / 2 - Math.min(110, width * 0.16)) * Math.cos(a)), y: height / 2 - 12 + (n === 1 ? 0 : (height / 2 - 66) * Math.sin(a)) } }
        Canvas {
            id: lines
            anchors.fill: parent
            onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
            onPaint: { const x = getContext("2d"); x.reset(); x.strokeStyle = theme.c.line; x.lineWidth = 2; for (const l of ties.d.links) { const a = frame.place(l.a), b = frame.place(l.b); if (a && b) { x.beginPath(); x.moveTo(a.x, a.y); x.lineTo(b.x, b.y); x.stroke() } } }
        }
        Repeater {
            model: ties.d.links
            AbstractButton {
                id: tie
                required property var modelData
                required property int index
                readonly property var a: { frame.width; return frame.place(modelData.a) }
                readonly property var b: { frame.width; return frame.place(modelData.b) }
                readonly property real r: 0.5 + (index % 3 - 1) * 0.09
                visible: a !== null && b !== null
                x: visible ? a.x + (b.x - a.x) * r - width / 2 : 0; y: visible ? a.y + (b.y - a.y) * r - height / 2 : 0
                width: Math.min(190, words.implicitWidth + 16); height: 26
                enabled: !world.ro; hoverEnabled: true
                Accessible.name: ties.d.people.find(p => p.key === modelData.a)?.name + ", " + ties.d.people.find(p => p.key === modelData.b)?.name + ": " + modelData.text
                onClicked: tying.start(modelData)
                background: Rectangle { radius: 13; color: tie.hovered ? theme.c.hover : theme.c.card; border.width: tie.visualFocus ? 2 : 1; border.color: tie.visualFocus ? theme.c.saffron : theme.c.line }
                contentItem: Say { id: words; text: tie.modelData.text || "…"; size: 12.5; muted: !tie.hovered; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
            }
        }
        Repeater {
            model: ties.d.people
            AbstractButton {
                id: who
                required property var modelData
                readonly property var p: { frame.width; frame.height; return frame.place(modelData.key) || { x: 0, y: 0 } }
                x: p.x - width / 2; y: p.y - 28; width: 120; height: 76
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: world.show(modelData.key)
                background: null
                contentItem: Item {
                    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: 56; height: 56; radius: 28; color: Ink.tint(theme, who.modelData.color); border.width: who.hovered || who.visualFocus ? 2 : 0; border.color: who.visualFocus ? theme.c.saffron : Ink.ink(theme, who.modelData.color); Say { anchors.centerIn: parent; text: who.modelData.letter; serif: true; size: 24; font.weight: Font.DemiBold; color: Ink.ink(theme, who.modelData.color) } }
                    Say { y: 59; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: who.modelData.name; size: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                }
            }
        }
    }
    TieDialog { id: tying }
}
