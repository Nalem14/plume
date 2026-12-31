// The margin of the sheet: what sits beside its lines (comments, tasks), the card of the scene, the cards of who and what is in it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Item {
    id: side
    property var write
    readonly property var c: theme.c
    property real low: 0
    property var composing: null                      // {b, at}: a comment being written
    property var items: []                            // [{id, key, b, …}] of every scene, in order
    height: write.page.contentHeight

    // ---- each remark level with its line, never over another one
    function compose(b, at) { composing = { b: b, at: at }; arrange() }
    function arrange() {
        if (!visible) return
        const out = []
        for (let i = 0; ; i++) {
            const b = write.blockAt(i)
            if (!b) break
            for (const r of b.remarks) out.push(Object.assign({ uid: b.key + r.id, block: b }, r))
            if (composing && composing.b === b) out.push({ uid: "new", id: "new", kind: "new", pos: composing.at, block: b })
        }
        items = out
        rows.set(out)
        Qt.callLater(place)
    }
    function place() {
        if (!write || !write.offsetOf) return        // the page has just been left
        let y = write.page.contentY > 0 || true ? 58 : 58
        for (let i = 0; i < cards.count; i++) {
            const box = cards.itemAt(i)
            if (!box || !box.r || !box.r.block) continue
            const at = write.offsetOf(box.r.block) + box.r.block.topOf(box.r.pos)
            box.line = at
            y = Math.max(y, at - 6)
            box.y = y
            y += box.height + 8
        }
        low = y + 40
    }
    ListModel {
        id: rows
        property var by: ({})
        function set(list) {
            const map = {}
            for (const r of list) map[r.uid] = r
            by = map
            for (let i = 0; i < list.length; i++) {
                if (i < count && get(i).uid === list[i].uid) continue
                let at = -1
                for (let j = i + 1; j < count; j++) if (get(j).uid === list[i].uid) { at = j; break }
                if (at > 0) move(at, i, 1); else insert(i, { uid: list[i].uid })
            }
            if (count > list.length) remove(list.length, count - list.length)
        }
    }
    onVisibleChanged: if (visible) Qt.callLater(arrange)
    onWidthChanged: Qt.callLater(place)
    Connections { target: side.write; function onTabChanged() { Qt.callLater(side.arrange) } }

    Rectangle { anchors.fill: parent; color: side.write.thin ? side.c.card : "transparent" }
    Rectangle { width: 1; height: parent.height; color: side.c.line }
    // stays in sight while the sheet scrolls
    Rectangle {
        z: 4
        x: 1; y: side.write.page.contentY; width: parent.width - 1; height: 52
        color: side.c.card
        Segments { id: tabs; x: 12; y: 10; width: parent.width - 24 - (side.write.thin ? 34 : 0); value: side.write.tab; model: [{ value: "margin", text: books.t.margin }, { value: "scene", text: books.t.scene }, { value: "card", text: books.t.cardTab }]; onPicked: v => side.write.tab = v }
        OButton { visible: side.write.thin; anchors.right: parent.right; anchors.rightMargin: 8; y: 12; kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "close"; iconSize: 13; tip: books.t.close; onClicked: side.write.showMargin(false) }
    }
    Say { visible: side.write.tab === "margin" && !side.items.length; x: 18; y: side.write.page.contentY + 66; width: parent.width - 36; text: books.t.marginEmpty; muted: true; size: 13.5; wrapMode: Text.WordWrap; lineHeight: 1.25 }

    // ---- the card of the scene, of who is in it: they keep their own place while the sheet scrolls
    Flickable {
        visible: side.write.tab !== "margin"
        x: 1; y: side.write.page.contentY + 52; width: parent.width - 1; height: side.write.page.height - 52
        contentHeight: (side.write.tab === "scene" ? scene.implicitHeight : who.implicitHeight) + 40
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        SceneCard { id: scene; visible: side.write.tab === "scene"; x: 20; y: 12; width: parent.width - 40; scene: visible ? side.write.cur : "" }
        Column {
            id: who
            visible: side.write.tab === "card"
            x: 16; y: 10; width: parent.width - 32
            spacing: 12
            property string open_: ""
            readonly property var here: { books.key; const d = visible ? card_.d : {}; const out = []; for (const k of ["pov", "who", "place", "threads"]) for (const r of d[k] || []) if (r.there && !out.some(x => x.key === r.key)) out.push(r); return out }
            SceneCard { id: card_; visible: false; height: 0; scene: who.visible ? side.write.cur : "" }
            Say { visible: !who.here.length; width: parent.width; text: books.t.sideNone; muted: true; size: 13.5; wrapMode: Text.WordWrap }
            Flow {
                width: parent.width; spacing: 6
                Repeater {
                    model: who.here
                    AbstractButton {
                        id: name
                        required property var modelData
                        readonly property bool on: (who.open_ && who.here.some(x => x.key === who.open_) ? who.open_ : who.here[0].key) === modelData.key
                        implicitHeight: 28; implicitWidth: word.implicitWidth + 20
                        hoverEnabled: true; Accessible.name: modelData.name
                        onClicked: who.open_ = modelData.key
                        background: Rectangle { radius: 6; color: Ink.tint(theme, name.modelData.color); border.width: name.on || name.visualFocus ? 1.5 : 0; border.color: Ink.ink(theme, name.modelData.color) }
                        contentItem: Say { id: word; text: name.modelData.name; size: 13.5; font.weight: Font.Medium; color: Ink.ink(theme, name.modelData.color); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
            Loader { width: parent.width; active: who.visible && who.here.length > 0; sourceComponent: Component { Brief { width: who.width; card: who.here.some(x => x.key === who.open_) ? who.open_ : who.here.length ? who.here[0].key : "" } } }
        }
    }

    // ---- the remarks
    component Words: Say { width: parent ? parent.width : 0; wrapMode: Text.Wrap; lineHeight: 1.15; size: 13; color: theme.c.body }
    component Small: OButton { height_: 28; font.pixelSize: 13 }
    // the remark being written: kept, or given up
    function sent(text) { const k = composing; composing = null; if (text) books.comment(k.b.key, k.at, text); arrange(); k.b.area.forceActiveFocus() }
    component Form: Column {
        id: form
        property string value: ""
        signal sent(string text)
        signal gaveUp()
        width: parent ? parent.width : 0
        spacing: 8
        function send() { const s = field.text.trim(); if (s) sent(s); else field.forceActiveFocus() }
        OTextArea {
            id: field
            width: parent.width; height: Math.min(180, Math.max(58, implicitHeight))
            padding: 9; font.pixelSize: 14
            text: form.value; placeholderText: app.t.comment_ph; Accessible.name: app.t.comment_ph
            Component.onCompleted: Qt.callLater(() => { field.forceActiveFocus(); field.cursorPosition = field.length })
            Keys.onPressed: event => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) { form.send(); event.accepted = true }
                else if (event.key === Qt.Key_Escape) { form.gaveUp(); event.accepted = true }
            }
        }
        Flow { width: parent.width; spacing: 6; Small { kind: "primary"; text: app.t.send; onClicked: form.send() } Small { kind: "quiet"; text: app.t.cancel; onClicked: form.gaveUp() } }
    }
    Repeater {
        id: cards
        model: rows
        onItemAdded: Qt.callLater(side.place)
        onItemRemoved: Qt.callLater(side.place)
        Item {
            id: box
            required property string uid
            property real line: 0
            property int writing: -2                  // -2: nothing, -1: an answer, n: the remark written again
            readonly property var r: rows.by[uid] || ({ kind: "gone", items: [] })
            visible: side.write.tab === "margin"
            width: side.width; height: card.height
            onHeightChanged: Qt.callLater(side.place)
            Behavior on y { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
            Rectangle { x: hover.hovered ? -8 : -5; y: box.line - box.y + 13; width: hover.hovered ? 21 : 13; height: 2; color: side.c.saffron }
            HoverHandler { id: hover; onHoveredChanged: { const b = box.r.block; if (!b || box.r.kind === "new") return; side.write.shown_ = hovered ? { key: b.key, start: box.r.end > box.r.pos ? box.r.pos : b.lineStart(box.r.pos), end: box.r.end > box.r.pos ? box.r.end : b.lineEnd(box.r.pos) } : null } }
            Surface {
                id: card
                x: 14; width: parent.width - 26; height: inside.implicitHeight + 20; radius: 8; raised: hover.hovered || box.r.kind === "new"
                Rectangle { anchors.fill: parent; radius: 8; color: "transparent"; border.width: 1; border.color: side.c.line }
                Column {
                    id: inside
                    x: 11; y: 9; width: parent.width - 22
                    spacing: 8
                    // a new remark
                    Loader { width: parent.width; active: box.r.kind === "new"; visible: active; sourceComponent: Component { Form { onSent: text => side.sent(text); onGaveUp: side.sent("") } } }
                    // a thread
                    Repeater {
                        model: box.r.kind === "comment" ? box.r.items : []
                        Column {
                            id: said
                            required property var modelData
                            required property int index
                            width: inside.width; spacing: 3
                            RowLayout {
                                width: parent.width; spacing: 6
                                Say { Layout.fillWidth: true; text: said.modelData.name; size: 13; font.weight: Font.Bold; elide: Text.ElideRight }
                                Say { text: said.modelData.when || ""; size: 12; muted: true }
                                OButton { id: dots; visible: said.modelData.mine && !side.write.ro; kind: "quiet"; height_: 22; implicitWidth: 24; iconName: "more"; iconSize: 14; tip: books.t.more; onClicked: talk.show(dots, [{ icon: "edit", text: books.t.edit, run: () => box.writing = said.index }, { icon: "trash", text: books.t["delete"], danger: true, run: () => books.dropReply(box.r.block.key, box.r.ref, said.index) }]) }
                            }
                            Words { visible: box.writing !== said.index; text: said.modelData.text }
                            Loader { width: parent.width; active: box.writing === said.index; visible: active; sourceComponent: Component { Form { value: said.modelData.text; onSent: text => { box.writing = -2; books.reply(box.r.block.key, box.r.ref, text, said.index) } onGaveUp: box.writing = -2 } } }
                        }
                    }
                    Loader { width: parent.width; active: box.writing === -1; visible: active; sourceComponent: Component { Form { onSent: text => { box.writing = -2; books.reply(box.r.block.key, box.r.ref, text, -1) } onGaveUp: box.writing = -2 } } }
                    Flow { visible: box.r.kind === "comment" && box.writing === -2 && !side.write.ro; width: parent.width; spacing: 6; Small { text: app.t.reply; onClicked: box.writing = -1 } Small { kind: "quiet"; iconName: "check"; iconSize: 14; text: app.t.resolved; onClicked: books.resolve(box.r.block.key, box.r.ref) } }
                    Loader { width: parent.width; active: box.r.kind === "ornis"; visible: active; sourceComponent: Component { Remark { small: true; ro: side.write.ro; x_: box.r.remark || ({}) } } }
                    // what a reader says
                    Column {
                        visible: box.r.kind === "reader"
                        width: parent.width; spacing: 6
                        Say { width: parent.width; text: box.r.name || ""; size: 13; font.weight: Font.Bold; elide: Text.ElideRight }
                        Words { visible: text !== ""; text: box.r.kind === "reader" ? box.r.text || "" : "" }
                        Flow { visible: !side.write.ro; width: parent.width; spacing: 6; Small { text: books.t.rvSettled; onClicked: books.readers.settleOne(box.r.n, "fixed") } Small { kind: "quiet"; text: books.t.asWanted; onClicked: books.readers.settleOne(box.r.n, "kept") } Small { kind: "quiet"; text: books.t.rvReader; onClicked: book.go("readers") } }
                    }
                    // a task, an event, a card linked to the line
                    RowLayout {
                        visible: ["task", "reminder", "event", "card", "mail", "room", "link"].indexOf(box.r.kind) >= 0
                        width: parent.width; spacing: 8
                        Icon { name: ({ task: "checklist", reminder: "bell", event: "calendar", card: "kanban", mail: "mail", room: "chat", link: "link" })[box.r.kind] || "link"; size: 16; color: side.c.muted }
                        Column { Layout.fillWidth: true; Words { text: box.r.title || ""; font.strikeout: !!box.r.done } Say { visible: text !== ""; text: box.r.when || ""; size: 12; muted: true } }
                        OButton { visible: !side.write.ro && !!box.r.ref_id; kind: "quiet"; height_: 24; implicitWidth: 26; iconName: "close"; iconSize: 11; tip: books.t.remove; onClicked: desk.unlink(box.r.block.row.note, box.r.ref_id) }
                        TapHandler { onTapped: if (box.r.ref) notes.openLink(box.r.ref) }
                    }
                }
            }
        }
    }
    Choose { id: talk; implicitWidth: 200 }
}
