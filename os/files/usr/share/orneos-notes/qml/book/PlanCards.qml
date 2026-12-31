// The scenes as cards, a column per chapter; carried from one to another with the pointer, or with Alt and the arrows
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: board
    property var list: []
    property var held: null                           // {kind, key | chapter, title}
    property var over: null                           // {chapter, at, x, y, w, h} where it would go
    property point at
    property string wanted: ""                        // the card that gets the keyboard once drawn
    function read() { if (books.key) { if (held) { soon.restart(); return } list = books.cards(); if (wanted) Qt.callLater(focusWanted) } }
    Component.onCompleted: { read(); Qt.callLater(() => { const i = list.findIndex(x => x.scenes.some(s => s.key === plan.cur)); if (i > 0) flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, i * 254 - 40)) }) }
    Connections { target: books; function onChanged() { board.read() } }
    Timer { id: soon; interval: 80; onTriggered: board.read() }
    function cardOf(key) { for (let i = 0; i < columns.count; i++) { const col = columns.itemAt(i); if (!col) continue; if (col.modelData.scenes.some(s => s.key === key)) col.drawn = true; for (let j = 0; j < col.cards.count; j++) { const x = col.cards.itemAt(j); if (x && x.modelData.key === key) return x } } return null }
    function focusWanted() { const x = cardOf(wanted); wanted = ""; if (x) { x.forceActiveFocus(Qt.TabFocusReason); see(x) } }
    function see(x) {
        const p = x.mapToItem(flick.contentItem, 0, 0)
        if (p.x < flick.contentX + 20) flick.contentX = Math.max(0, p.x - 28); else if (p.x + x.width > flick.contentX + flick.width) flick.contentX = p.x + x.width - flick.width + 28
        if (p.y < flick.contentY + 50) flick.contentY = Math.max(0, p.y - 60); else if (p.y + x.height > flick.contentY + flick.height) flick.contentY = Math.min(Math.max(0, flick.contentHeight - flick.height), p.y + x.height - flick.height + 20)
    }
    // the arrows go from card to card; with Alt they carry it
    function step(s, key, carry) {
        const i = s.chapter, j = list[i].scenes.findIndex(x => x.key === s.key), side = key === Qt.Key_Left ? -1 : key === Qt.Key_Right ? 1 : 0
        let to = i + side, at = key === Qt.Key_Up ? j - 1 : key === Qt.Key_Down ? j + 1 : j
        if (to < 0 || to >= list.length) return
        if (!carry) {
            while (side && list[to] && !list[to].scenes.length) to += side
            const x = list[to] && list[to].scenes[Math.min(at, list[to].scenes.length - 1)]
            if (x && at >= 0) { wanted = x.key; focusWanted() }
            return
        }
        if (plan.ro || at < 0 || !side && at >= list[i].scenes.length) return
        wanted = s.key
        books.moveScene(s.key, to, key === Qt.Key_Down ? at + 1 : Math.min(at, list[to].scenes.length))
    }
    // ---- carried with the pointer
    function carry(what, item, p) {
        const q = item.mapToItem(flick.contentItem, p.x, p.y)
        held = what; at = item.mapToItem(board, p.x, p.y)
        let best = null
        for (let i = 0; i < columns.count; i++) {
            const col = columns.itemAt(i)
            if (!col || q.x < col.x - 6 || q.x > col.x + col.width + 6) continue
            if (what.kind === "chapter") { if (col.modelData.chapter !== what.chapter) { const right = q.x > col.x + col.width / 2; best = { chapter: col.modelData.chapter, below: right, x: right ? col.x + col.width + 5 : col.x - 7, y: 34, w: 3, h: Math.max(80, col.height - 34) } } break }
            let at_ = col.cards.count, y = col.headHeight + 4
            for (let j = 0; j < col.cards.count; j++) { const x = col.cards.itemAt(j), top = x.y + col.cardsY; if (q.y < top + x.height / 2) { at_ = j; y = top - 5; break } y = top + x.height + 4 }
            best = { chapter: col.modelData.chapter, at: at_, x: col.x, y: y, w: col.width, h: 3 }
            break
        }
        over = best
        const edge = item.mapToItem(flick, p.x, p.y).x
        flick.contentX = Math.max(0, Math.min(Math.max(0, flick.contentWidth - flick.width), flick.contentX + (edge < 50 ? -18 : edge > flick.width - 50 ? 18 : 0)))
    }
    function drop() {
        const a = held, to = over
        held = null; over = null
        if (!a || !to) return
        Qt.callLater(() => { if (a.kind === "chapter") books.moveChapter(a.chapter, to.chapter, to.below); else { board.wanted = a.key; books.moveScene(a.key, to.chapter, to.at) } })
    }
    Flickable {
        id: flick
        anchors.fill: parent
        leftMargin: plan.narrow ? 14 : 28; rightMargin: 28; bottomMargin: 40
        contentWidth: row.width; contentHeight: row.height
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Row {
            id: row
            spacing: 14
            Repeater {
                id: columns
                model: board.list
                Column {
                    id: col
                    required property var modelData
                    required property int index
                    property alias cards: cards
                    // drawn when it comes near what is seen (a long book has hundreds of cards)
                    property bool drawn: false
                    readonly property bool near: index * 254 < flick.contentX + flick.width + 300 && index * 254 + 240 > flick.contentX - 300
                    onNearChanged: if (near) drawn = true
                    Component.onCompleted: if (near) drawn = true
                    readonly property real headHeight: part.height + head.height
                    readonly property real cardsY: stack.y
                    width: 240
                    Item {
                        id: part
                        width: parent.width; height: 26
                        AbstractButton { id: partName; visible: col.modelData.begins && !!col.modelData.part; enabled: !plan.ro; height: 24; implicitWidth: Math.min(236, pl.implicitWidth); hoverEnabled: true; Accessible.name: col.modelData.part; onClicked: moves.part(partName, { part: col.modelData.partAt, own: col.modelData.part, parts: col.modelData.parts, last: col.modelData.lastOfPart }); contentItem: Say { id: pl; text: col.modelData.part; size: 13; font.weight: Font.Bold; color: partName.hovered && !plan.ro ? theme.c.text : theme.c.muted; elide: Text.ElideRight } }
                    }
                    Item {
                        id: head
                        width: parent.width; height: 38
                        HoverHandler { id: over_ }
                        Say { id: no; anchors.verticalCenter: parent.verticalCenter; text: col.modelData.n; mono: true; size: 12; muted: true }
                        AbstractButton {
                            id: name
                            x: no.width + 9; width: parent.width - x - 60; height: 34
                            Accessible.name: col.modelData.title + ", " + books.t.rename
                            enabled: !plan.ro
                            onClicked: book.ask(books.t.chapterName, col.modelData.own, books.t.chapterNone, v => books.renameChapter(col.modelData.chapter, v), true)
                            contentItem: Say { text: col.modelData.title; size: 15; font.weight: Font.Bold; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
                            background: Rectangle { visible: name.visualFocus; radius: 6; color: "transparent"; border.width: 2; border.color: theme.c.saffron }
                        }
                        Say { visible: !over_.hovered || plan.ro; anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; text: col.modelData.words; mono: true; size: 11.5; muted: true }
                        OButton { id: more; visible: !plan.ro; opacity: over_.hovered || visualFocus ? 1 : 0; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "more"; iconSize: 15; tip: books.t.more; onClicked: moves.chapter(more, col.modelData) }
                        DragHandler { target: null; enabled: !plan.ro; dragThreshold: 7; onActiveChanged: if (!active) board.drop(); onCentroidChanged: if (active) board.carry({ kind: "chapter", chapter: col.modelData.chapter, title: col.modelData.title }, head, centroid.position) }
                    }
                    Column {
                        id: stack
                        width: parent.width; spacing: 8
                        Repeater {
                            id: cards
                            model: col.drawn ? col.modelData.scenes : []
                            AbstractButton {
                                id: one
                                required property var modelData
                                required property int index
                                readonly property bool on: modelData.key === plan.cur
                                width: 240; height: inside.implicitHeight + 26
                                hoverEnabled: true
                                opacity: board.held && board.held.key === modelData.key ? 0.4 : 1
                                Accessible.name: modelData.title + ". " + modelData.summary
                                onClicked: plan.pick(modelData.key)
                                onDoubleClicked: book.go("write", modelData.key, { at: "start" })
                                Keys.onPressed: event => {
                                    if ([Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right].indexOf(event.key) >= 0) { board.step(one.modelData, event.key, !!(event.modifiers & Qt.AltModifier)); event.accepted = true }
                                    else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) { if (one.on && beside.scene === one.modelData.key) book.go("write", one.modelData.key, { at: "start" }); else plan.pick(one.modelData.key); event.accepted = true }
                                    else if (event.key === Qt.Key_Menu) { moves.scene(more_, one.modelData); event.accepted = true }
                                }
                                background: Surface {
                                    radius: 9; raised: one.modelData.status > 0 || one.hovered
                                    Rectangle { anchors.fill: parent; radius: 9; color: "transparent"; border.width: one.visualFocus || one.on ? 2 : 1; border.color: one.visualFocus ? theme.c.saffron : one.on ? theme.c.action : theme.c.line }
                                    Rectangle { visible: !!one.modelData.color; x: 1; y: 10; width: 3; height: parent.height - 20; radius: 1.5; color: Ink.ink(theme, one.modelData.color) }
                                }
                                contentItem: Item {
                                    Column {
                                        id: inside
                                        x: 13; y: 11; width: parent.width - 26; spacing: 5
                                        Row { width: parent.width; spacing: 8; Dot { status: one.modelData.status; y: 6 } Say { width: parent.width - 40; text: one.modelData.title; size: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight } }
                                        Say { width: parent.width; text: one.modelData.summary || (plan.ro ? "" : books.t.summaryPh); visible: text !== ""; muted: !one.modelData.summary; size: 13.5; lineHeight: 1.15; wrapMode: Text.WordWrap; maximumLineCount: 6; elide: Text.ElideRight }
                                        Item { visible: !!one.modelData.foot || one.modelData.tension >= 0; width: parent.width; height: 18; Say { width: parent.width - 56; anchors.verticalCenter: parent.verticalCenter; text: one.modelData.foot; size: 12.5; muted: true; elide: Text.ElideRight } Tension { visible: one.modelData.tension >= 0; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; value: one.modelData.tension } }
                                    }
                                }
                                OButton { id: more_; visible: !plan.ro; opacity: one.hovered || visualFocus ? 1 : 0; anchors.right: parent.right; anchors.rightMargin: 5; y: 6; kind: "quiet"; height_: 26; implicitWidth: 28; iconName: "more"; iconSize: 15; tip: books.t.more; onClicked: moves.scene(more_, one.modelData) }
                                TapHandler { enabled: !plan.ro; acceptedButtons: Qt.RightButton; onTapped: p => moves.scene(one, one.modelData, p.position) }
                                DragHandler { target: null; enabled: !plan.ro; dragThreshold: 7; onActiveChanged: if (!active) board.drop(); onCentroidChanged: if (active) board.carry({ kind: "scene", key: one.modelData.key, title: one.modelData.title }, one, centroid.position) }
                            }
                        }
                        OButton { visible: !plan.ro; kind: "quiet"; height_: 32; iconName: "plus"; iconSize: 14; font.pixelSize: 13; text: books.t.scene; onClicked: plan.pick(books.addScene(col.modelData.chapter, ""), true) }
                    }
                }
            }
            Column { visible: !plan.ro; width: 200; Item { width: 1; height: 28 } OButton { kind: "quiet"; iconName: "plus"; iconSize: 15; text: books.t.newChapter; onClicked: plan.pick(books.addChapter(board.list.length - 1), true) } }
        }
        Rectangle { visible: board.over !== null; x: board.over ? board.over.x : 0; y: board.over ? board.over.y : 0; width: board.over ? board.over.w : 0; height: board.over ? board.over.h : 0; radius: 1.5; color: theme.c.action; z: 5 }
    }
    Rectangle { visible: board.held !== null; x: board.at.x + 12; y: board.at.y + 6; z: 10; width: Math.min(230, carried.implicitWidth + 24); height: 32; radius: 7; color: theme.c.overlay; border.width: 1; border.color: theme.c.overlayLine; Say { id: carried; x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: board.held ? board.held.title : ""; size: 13; font.weight: Font.DemiBold } }
}
