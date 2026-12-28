// An event or a task on one line (month, « +N »): full colour with other people, a tint all day, a mark otherwise; its hour at the end.
import QtQuick
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D

Rectangle {
    id: line
    property var occ
    property bool lit: false
    property bool bar: false            // all day, or over several days
    property bool cutLeft: false        // began the week before / goes on the next one
    property bool cutRight: false
    property bool dim: true
    property date now: new Date()
    readonly property var c: theme.c
    readonly property string look: occ.look || "light"
    readonly property bool task: look === "task"
    readonly property bool gone: look === "declined" || look === "cancelled"
    readonly property bool full: look === "solid"
    readonly property bool asked: look === "ask"
    readonly property color tone: Colors.display(occ.ownColor || occ.color, theme.dark)
    readonly property color fill: Colors.deep(occ.ownColor || occ.color)
    readonly property color ink: full ? "#FFFFFF" : c.text
    readonly property real pale: gone || (task && occ.done) ? 0.6 : dim && occ.endTs * 1000 < +now && !task ? 0.62 : 1
    readonly property string name: occ.title || plume.t.untitled
    readonly property string time: occ.allDay ? "" : D.hm(new Date(occ.start))
    radius: 4
    topLeftRadius: cutLeft ? 0 : 4; bottomLeftRadius: cutLeft ? 0 : 4
    topRightRadius: cutRight ? 0 : 4; bottomRightRadius: cutRight ? 0 : 4
    color: full ? (lit ? Qt.lighter(fill, 1.12) : fill) : bar ? Colors.over(tone, (theme.dark ? 0.32 : 0.16) + (lit ? 0.06 : 0), c.card) : lit ? c.hover : "transparent"
    border.width: asked ? 1.2 : 0
    border.color: tone
    clip: true
    Rectangle {
        id: mark
        visible: !line.full && (!line.bar || line.task)
        x: 5; anchors.verticalCenter: parent.verticalCenter
        width: line.task ? 11 : 8; height: width; radius: line.task ? 5.5 : 3
        color: line.task && !line.occ.done ? "transparent" : line.tone
        border.width: line.task ? 1.4 : 0; border.color: line.tone
        Icon { visible: line.task && !!line.occ.done; anchors.centerIn: parent; name: "check"; size: 8; color: theme.dark ? "#0A1424" : "#FFFFFF" }
    }
    Text {
        id: hour
        textFormat: Text.PlainText
        visible: line.time !== "" && line.width > 96
        anchors.right: parent.right; anchors.rightMargin: 5; anchors.verticalCenter: parent.verticalCenter
        text: line.time
        font.family: "JetBrains Mono"; font.pixelSize: 11
        color: line.full ? Qt.rgba(1, 1, 1, 0.88) : line.c.muted
    }
    Text {
        textFormat: Text.PlainText
        x: mark.visible ? mark.x + mark.width + 6 : 7
        anchors.verticalCenter: parent.verticalCenter
        width: (hour.visible ? hour.x : line.width) - x - 5
        text: (line.cutLeft ? "‹ " : "") + line.name
        elide: Text.ElideRight
        font.family: "Schibsted Grotesk"; font.pixelSize: 12
        font.weight: line.bar || line.full ? Font.DemiBold : Font.Medium
        font.strikeout: line.gone || (line.task && !!line.occ.done)
        color: line.ink
    }
}
