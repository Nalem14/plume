// A task as a small card: a day of the week, a column of a board, the ones without a date.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"
import "look.js" as Look

Item {
    id: card
    property var row: ({})
    readonly property bool sel: tasks.sel === row.key
    readonly property bool picked: tasks.picked.indexOf(row.key) >= 0
    readonly property bool lit: win.cur === row.key && win.byKeys
    property bool over: false
    implicitWidth: 180
    implicitHeight: Math.max(38, words.height + 17)
    objectName: "card:" + (row.key || "")
    Accessible.role: Accessible.ListItem
    Accessible.name: row.title || ""
    opacity: win.dragged.indexOf(row.key) >= 0 ? 0.35 : row.done && !row.leaving ? 0.6 : 1

    HoverHandler { id: hover }
    Item {
        id: body
        width: parent.width; height: parent.height
        states: State { when: !!card.row.leaving; PropertyChanges { body.opacity: 0; body.x: 24 } }
        transitions: Transition {
            to: "*"; from: ""
            SequentialAnimation { PauseAnimation { duration: 400 } NumberAnimation { properties: "opacity,x"; duration: 240; easing.type: Easing.InCubic } }
        }
        RectangularShadow { anchors.fill: face; radius: 7; blur: hover.hovered ? 14 : 4; offset.y: hover.hovered ? 5 : 1; color: theme.c.elev; opacity: hover.hovered ? 1 : 0.55 }
        Rectangle {
            id: face
            anchors.fill: parent; radius: 7
            color: card.over || card.picked ? theme.c.tint : theme.c.card
            border.width: card.sel || card.over || card.lit ? 2 : 1
            border.color: card.lit ? theme.c.saffron : card.sel || card.over || card.picked ? theme.c.action : theme.c.line
            Rectangle { x: 0; width: 3; height: parent.height; topLeftRadius: 7; bottomLeftRadius: 7; color: Look.ink(card.row.color, theme.c) }
        }
        DragSource {
            key: card.row.key || ""; on: !!card.row.edit; hovered: hover.hovered
            onClicked: win.clicked(card.row.key, false)
            onDoubled: if (card.row.edit) win.editTitle(card.row.key)
            onAsked: (x, y) => win.taskMenu(card.row.key, card, x, y)
        }
        Tick { id: box; x: 10; y: 9; size: 19; row: card.row }
        Column {
            id: words
            anchors.left: box.right; anchors.leftMargin: 7
            anchors.right: parent.right; anchors.rightMargin: 8
            y: 8; spacing: 3
            Text {
                width: parent.width
                // the mark in its colour, then the title as it was typed
                textFormat: Text.StyledText
                text: (card.row.star ? "<font color='" + theme.c.danger + "'><b>!</b></font> " : "") + String(card.row.title || "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
                wrapMode: Text.Wrap; maximumLineCount: 6; elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; font.strikeout: !!card.row.done
                lineHeight: 1.12
                color: card.row.done ? theme.c.muted : theme.c.text
            }
            Meta { width: parent.width; row: card.row; small: true }
        }
    }
    ToolTip.text: card.row.listName || ""
    ToolTip.visible: hover.hovered && !dragging && ToolTip.text !== ""
    ToolTip.delay: 900
    readonly property bool dragging: win.dragged.length > 0
}
