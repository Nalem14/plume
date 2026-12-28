// One event in the time grid, title then time, the same reading as in the browser: full colour with other people, a tint
// of it alone, hatched while an invitation waits for its answer, dashed when it is only a maybe, struck through when
// declined or cancelled.
import QtQuick
import QtQuick.Controls
import "../components"
import "../components/colors.js" as Colors

AbstractButton {
    id: block
    property var occ
    property bool cutTop: false        // began the day before / goes on the next day (after midnight)
    property bool cutBottom: false
    property bool selected: false      // in the selection (Ctrl+clic, Ctrl+A): what Ctrl+C copies
    readonly property var c: theme.c
    property bool leaving: false       // Ornis proposes another time for it
    property bool past: false
    property bool ringLit: false       // the pointer is on the ring of a task
    function onRing(x, y) { return task && x < 26 && y < 26 }
    readonly property string look: occ.look || "light"
    readonly property color tone: Colors.display(occ.ownColor || occ.color, theme.dark)
    readonly property bool solid: look === "solid"
    readonly property bool waiting: look === "ask"
    readonly property bool maybe: look === "maybe"
    readonly property bool task: look === "task"        // of Tâches: outlined, a ring to tick before its title
    readonly property bool declined: look === "declined" || look === "cancelled"
    // the colour of a filled block, deep enough for white text; the text on it
    readonly property color fill: Colors.deep(occ.ownColor || occ.color)
    readonly property color ink: solid ? "#FFFFFF" : c.text
    readonly property color ink2: solid ? Qt.rgba(1, 1, 1, 0.88) : c.muted
    readonly property bool compact: height < 40

    hoverEnabled: true
    opacity: leaving ? 0.34 : declined || (task && occ.done) ? 0.55 : past ? 0.62 : 1
    readonly property string label: occ.title || plume.t.untitled
    Accessible.name: label + ", " + timeText.whole

    background: Hatch {
        ink: block.waiting ? Colors.over(block.tone, theme.dark ? 0.30 : 0.18, block.c.card) : block.maybe ? Qt.alpha(block.c.card, 0.5) : "transparent"
        step: 11
        radius: 6
        topLeftRadius: block.cutTop ? 0 : 6; topRightRadius: block.cutTop ? 0 : 6
        bottomLeftRadius: block.cutBottom ? 0 : 6; bottomRightRadius: block.cutBottom ? 0 : 6
        color: block.task ? (block.hovered ? block.c.hover : block.c.card) : block.solid ? (block.hovered ? Qt.lighter(block.fill, 1.12) : block.fill)
             : Colors.over(block.tone, (block.waiting ? 0 : theme.dark ? 0.30 : 0.15) + (block.hovered ? 0.06 : 0), block.c.card)
        border.width: block.waiting ? 1.5 : block.solid ? 0 : 1
        border.color: Qt.alpha(block.tone, block.task ? 0.8 : block.waiting ? 0.9 : block.occ.free ? 0.8 : 0.35)
        Rectangle {
            anchors.fill: parent; anchors.margins: -2; radius: 8; color: "transparent"
            border.width: 2; border.color: block.c.saffron; visible: block.visualFocus
        }
        Rectangle {
            anchors.fill: parent; anchors.margins: -2; radius: 8; color: "transparent"
            border.width: 2; border.color: block.c.action; visible: block.selected && !block.visualFocus
        }
    }
    // a word longer than the block is cut with « … » rather than broken in two
    readonly property real room: width - (task ? 31 : 12)
    TextMetrics {
        id: longest
        font: title.font
        text: block.label.split(/\s+/).reduce((a, b) => b.length > a.length ? b : a, "")
    }
    FontMetrics { id: titleLine; font: title.font }
    contentItem: Item {
        clip: true
        Column {
            x: block.task ? 27 : 8; y: block.compact ? (block.height - height) / 2 : Math.max(1, Math.min(5, (block.height - height) / 2))
            width: parent.width - x - 4
            spacing: 1
            Text {
                id: title
                textFormat: Text.PlainText
                width: parent.width
                text: block.compact ? block.label + "  " + timeText.whole : block.label
                elide: block.room < 40 ? Text.ElideNone : Text.ElideRight       // a few letters say more than « … »
                maximumLineCount: block.compact ? 1 : Math.max(1, Math.floor((block.height - 21) / titleLine.height))
                wrapMode: block.compact || longest.advanceWidth > block.room ? Text.NoWrap : Text.WordWrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                font.strikeout: block.declined || (block.task && !!block.occ.done)
                color: block.ink
            }
            Text {
                id: timeText
                textFormat: Text.PlainText
                visible: !block.compact && block.room >= 40
                readonly property string from: Qt.formatTime(new Date(block.occ.start), "HH:mm")
                readonly property string whole: from + " – " + Qt.formatTime(new Date(block.occ.end), "HH:mm")
                text: block.compact || block.room >= 88 ? whole : from
                font.family: "JetBrains Mono"; font.pixelSize: 11
                color: block.ink2
            }
            Text {
                textFormat: Text.PlainText
                visible: !block.compact && block.occ.location !== "" && block.height - title.height > 46
                width: parent.width
                text: block.occ.location
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: block.ink2
            }
        }
        Rectangle {
            visible: block.task
            x: 7; y: block.compact ? (block.height - height) / 2 : 6
            width: 14; height: 14; radius: 7
            color: block.occ.done ? block.tone : block.ringLit ? Qt.alpha(block.tone, 0.25) : "transparent"
            border.width: 1.6; border.color: block.tone
            Icon { visible: !!block.occ.done || block.ringLit; anchors.centerIn: parent; name: "check"; size: 9; color: block.occ.done ? (theme.dark ? "#0A1424" : "#FFFFFF") : block.tone }
        }
        Icon {
            visible: block.occ.meet !== "" && block.height > 48 && block.width > 70
            anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 6
            name: "video"; size: 14; color: block.solid ? "#FFFFFF" : block.tone
        }
    }
}
