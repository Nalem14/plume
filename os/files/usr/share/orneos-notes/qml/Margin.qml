// The margin: every remark sits level with the line it is about (comments, linked tasks, events, mails and cards, dates found
// in the text, what Ornis noticed when it reads again), as on the web. It stands beside the text (NoteText.aside) and scrolls
// with it; two remarks for neighbouring lines push each other down, never over each other.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: margin
    readonly property var c: theme.c
    property var note                              // the NoteText
    property string key
    property bool readOnly: false
    property bool reviewing: false
    property var remarks: []                       // of Ornis: [{id, quote, fix, say}]
    property int composing: -1                     // the place of the comment being written
    property var byId: ({})
    readonly property int count: list_.count
    property string over: ""
    signal flushRequested()
    signal closeRequested()
    signal reviewRequested()
    signal commentRequested()
    implicitHeight: low + 40
    property real low: 0

    ListModel { id: list_ }

    // ---- what the margin holds now. byHand: something was typed or ticked here (a sync is not)
    function refresh(byHand) {
        const text = note ? note.text : ""
        const found = key ? desk.margin(key, text) : []
        const kept = []
        for (const r of remarks) {
            const at = desk.place(text, r.quote)
            if (at.start === undefined || r.fix && !at.end) continue
            kept.push(r)
            found.push({ id: "r:" + r.id, kind: "remark", pos: at.start, quote: r.quote, fix: r.fix, say: r.say })
        }
        if (kept.length !== remarks.length) remarks = kept
        if (composing >= 0) found.push({ id: "new", kind: "new", pos: Math.min(composing, text.length) })
        found.sort((a, b) => a.pos - b.pos)
        const map = {}
        for (const item of found) map[item.id] = item
        byId = map
        for (let i = 0; i < found.length; i++) {
            const id = found[i].id
            if (i < list_.count && list_.get(i).key === id) continue
            let at = -1
            for (let j = i + 1; j < list_.count; j++) if (list_.get(j).key === id) { at = j; break }
            if (at > 0) list_.move(at, i, 1); else list_.insert(i, { key: id })
        }
        if (list_.count > found.length) list_.remove(found.length, list_.count - found.length)
        // the box of a line linked to a task was ticked here: the task follows
        if (byHand) for (const item of found) if (item.kind === "task" && item.isTask && item.done !== item.lineDone) desk.lineTicked(key, item.ref_id, item.lineDone)
        Qt.callLater(place)
    }
    function place() {
        if (!note) return
        let y = 50
        for (let i = 0; i < list_.count; i++) {
            const box = boxes.itemAt(i)
            if (!box) continue
            const at = note.lineTop((byId[box.key] || {}).pos || 0)
            box.line = at
            y = Math.max(y, at - 6)
            box.y = y
            y += box.height + 8
        }
        low = Math.max(y, hint.visible ? hint.y + hint.height : 0)
    }
    onKeyChanged: { remarks = []; composing = -1; over = ""; list_.clear(); refresh(false) }
    onWidthChanged: Qt.callLater(place)
    Timer { id: soon; interval: 140; property bool byHand: false; onTriggered: { const h = byHand; byHand = false; margin.refresh(h) } }
    Connections {
        target: margin.note ? margin.note.area : null
        function onTextChanged() { if (!margin.note.loading) soon.byHand = true; soon.restart() }
        function onLayoutTickChanged() { Qt.callLater(margin.place) }
    }
    Connections { target: desk; function onMarginChanged(k) { if (k === margin.key) margin.refresh(false) } function onPrefsChanged() { margin.refresh(false) } }
    // a line under the pointer: its remark comes forward
    readonly property int line: note ? note.hoverLine : -1
    onLineChanged: { const it = line < 0 ? null : Object.values(byId).find(x => note.lineStart(x.pos) === line); over = it ? it.id : "" }

    // written here and not in the cards: what they say makes the margin again, and the card is gone before the end
    function sendNew(text) { const at = composing; flushRequested(); composing = -1; desk.comment(key, at, text); refresh(false); note.area.forceActiveFocus() }
    function giveUp() { composing = -1; refresh(false); note.area.forceActiveFocus() }
    function answer(talk, ref, text, index) {
        talk.writing = -2
        flushRequested()
        if (index === undefined) desk.reply(key, ref, text); else desk.reply(key, ref, text, index)
    }
    function dropAnswer(ref, index) { flushRequested(); desk.dropReply(key, ref, index) }
    function settle(ref) { const say = win.toast, words = app.t.resolved_done; flushRequested(); desk.resolve(key, ref); say.show(words) }
    function point(pos) { if (note) note.pointed = pos < 0 ? -1 : note.lineStart(pos) }

    function compose() {
        const a = note.area
        if (composing >= 0) { composing = -1; refresh(false) }          // one at a time: the other line, a field with the keyboard
        composing = a.selectionStart !== a.selectionEnd ? a.selectionEnd : note.lineEnd(a.cursorPosition)
        refresh(false)
    }
    function review(found) {
        remarks = found.map((r, i) => Object.assign({ id: Date.now() + "-" + i }, r))
        refresh(false)
        if (remarks.length) show(byId["r:" + remarks[0].id])
        return remarks.length
    }
    function drop(id) { remarks = remarks.filter(r => "r:" + r.id !== id); refresh(false) }
    function correct(item) {
        const at = desk.place(note.text, item.quote)
        if (at.end) note.replaceRange(at.start, at.end, ornis.carried(note.area.text.slice(at.start, at.end), item.fix))
        drop(item.id)
    }
    function correctAll() { remarks.filter(r => r.fix).forEach(r => correct({ id: "r:" + r.id, quote: r.quote, fix: r.fix })) }
    // the threads in the order of the text; step: the next one (or the one before) from the one shown, else from the cursor
    readonly property var threads: Object.values(byId).filter(i => i.kind === "comment").sort((a, b) => a.pos - b.pos)
    readonly property int threadAt: threads.findIndex(i => i.id === over)
    function step(back) {
        if (!threads.length) return
        const n = threads.length, at = note.area.cursorPosition
        let i = threadAt >= 0 ? threadAt + (back ? -1 : 1) : back ? threads.map(t => t.pos < at).lastIndexOf(true) : threads.findIndex(t => t.pos >= at)
        i = i < 0 ? (back ? n - 1 : 0) : i % n
        if (threadAt >= 0 && back && threadAt === 0) i = n - 1
        over = threads[i].id
        note.area.cursorPosition = Math.min(threads[i].pos, note.area.length)
        show(threads[i])
    }
    function show(item) { if (item) note.contentY = Math.max(0, Math.min(note.contentHeight - note.height, note.lineTop(item.pos) - note.height / 3)) }
    function open(item) {
        const m = /calendars\/[^/]+\/([^/]+)\/([^/]+)$/.exec(item.ref || "")
        if ((item.kind === "task" || item.kind === "reminder") && m) app.openCloud("/apps/tasks/#/calendars/" + m[1] + "/tasks/" + m[2])
        else if (item.kind === "event" && item.at) app.openCloud("/apps/calendar/timeGridDay/" + Qt.formatDate(new Date(item.at * 1000), "yyyy-MM-dd"))
        else notes.openLink(item.ref)
    }
    readonly property var kinds: ({ task: ["checklist", app.t.in_tasks], reminder: ["bell", app.t.reminder], event: ["calendar", app.t.in_calendar],
                                    card: ["kanban", app.t.kanban_card], mail: ["mail", app.t.mail_link], room: ["chat", app.t.meet_link], link: ["link", app.t.linked_to] })

    Rectangle { width: 1; height: parent.height; color: margin.c.saffron }
    // stays in sight while the note scrolls: « suivant » is used far down
    readonly property real top_: note ? Math.max(0, Math.min(note.contentY, height - 50)) : 0
    Rectangle { z: 3; x: 1; y: margin.top_; width: parent.width - 1; height: 46; color: margin.c.card; visible: margin.top_ > 0 }
    RowLayout {
        z: 4
        x: 16; y: 8 + margin.top_
        width: parent.width - 24
        height: 34
        spacing: 2
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.margin; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: margin.c.muted }
        Text { textFormat: Text.PlainText; visible: margin.threads.length > 1 && margin.threadAt >= 0; text: app.t.comment_place.replace("%1", margin.threadAt + 1).replace("%2", margin.threads.length); font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: margin.c.muted }
        OButton { visible: margin.threads.length > 1; kind: "quiet"; height_: 30; implicitWidth: 28; iconName: "chevronUp"; iconSize: 14; tip: app.t.comment_prev + "  (Ctrl+Alt+←)"; onClicked: margin.step(true) }
        OButton { visible: margin.threads.length > 1; kind: "quiet"; height_: 30; implicitWidth: 28; iconName: "chevronDown"; iconSize: 14; tip: app.t.comment_next + "  (Ctrl+Alt+→)"; onClicked: margin.step(false) }
        OButton { visible: margin.remarks.filter(r => r.fix).length > 1; height_: 30; text: app.t.fix_all; onClicked: margin.correctAll() }
        OButton { visible: !margin.readOnly; kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "chat"; iconSize: 16; tip: app.t.comment + "  (Ctrl+Alt+M)"; onClicked: margin.commentRequested() }
        OButton { visible: !margin.readOnly; kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "ornis"; iconSize: 16; tip: app.t.review; enabled: !margin.reviewing; onClicked: margin.reviewRequested() }
        OButton { kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "close"; iconSize: 13; tip: app.t.close; onClicked: margin.closeRequested() }
    }
    OrnisThinking { x: 16; y: 46; z: 3; visible: margin.reviewing; text: app.t.reviewing }
    Text {
        id: hint
        textFormat: Text.PlainText
        visible: margin.count === 0 && !margin.readOnly && !margin.reviewing
        x: 18; y: 52
        width: parent.width - 34
        text: app.t.margin_hint
        wrapMode: Text.WordWrap; lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: margin.c.muted
    }

    component Words: Text {
        width: parent ? parent.width : 0
        textFormat: Text.PlainText
        wrapMode: Text.Wrap; lineHeight: 1.15
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: margin.c.body
    }
    component Head: RowLayout {
        property string icon
        property string title
        property string when
        width: parent ? parent.width : 0
        spacing: 7
        Icon { visible: parent.icon !== ""; name: parent.icon || "note"; size: parent.icon === "ornis-mascot" ? 20 : 16; color: margin.c.muted }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: parent.title; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: margin.c.text }
        Text { textFormat: Text.PlainText; visible: text !== ""; text: parent.when; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: margin.c.muted }
    }
    component Small: OButton { height_: 28; font.pixelSize: 13 }
    // where a comment is written, in the margin itself
    component Write: Column {
        id: form
        property string value: ""
        signal sent(string text)
        signal gaveUp()
        width: parent ? parent.width : 0
        spacing: 8
        function send() { const s = field.text.trim(); if (s) sent(s); else field.forceActiveFocus() }
        OTextArea {
            id: field
            width: parent.width
            height: Math.min(180, Math.max(58, implicitHeight))
            padding: 9
            font.pixelSize: 14
            text: form.value
            placeholderText: app.t.comment_ph
            Accessible.name: app.t.comment_ph
            Component.onCompleted: Qt.callLater(() => { field.forceActiveFocus(); field.cursorPosition = field.length })
            Keys.onPressed: event => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) { form.send(); event.accepted = true }
                else if (event.key === Qt.Key_Escape) { form.gaveUp(); event.accepted = true }
            }
        }
        Flow { width: parent.width; spacing: 6; Small { kind: "primary"; text: app.t.send; onClicked: form.send() } Small { kind: "quiet"; text: app.t.cancel; onClicked: form.gaveUp() } }
    }

    Repeater {
        id: boxes
        model: list_
        onItemAdded: Qt.callLater(margin.place)
        onItemRemoved: Qt.callLater(margin.place)
        Item {
            id: box
            required property string key
            property real line: 0
            property bool settled: false
            readonly property var r: margin.byId[key] || ({ kind: "gone" })
            readonly property bool lit: margin.over === key || hover.hovered || key === "new"
            width: margin.width
            height: card.height
            z: lit ? 2 : 1
            onHeightChanged: Qt.callLater(margin.place)
            Component.onCompleted: Qt.callLater(() => { box.settled = true })
            Behavior on y { enabled: box.settled && Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
            // the mark on the margin's line, level with the words
            Rectangle { x: box.lit ? -8 : -5; y: box.line - box.y + 13; width: box.lit ? 21 : 13; height: 2; color: margin.c.saffron; Behavior on width { NumberAnimation { duration: 120 } } }
            HoverHandler { id: hover; onHoveredChanged: box.aim(hovered) }
            Component.onDestruction: if (hover.hovered && margin) margin.point(-1)
            function aim(on) { margin.point(on && key !== "new" ? r.pos || 0 : -1) }          // (« margin » is a handler's own property)
            TapHandler { onTapped: margin.show(box.r) }
            Surface {
                id: card
                x: 14; width: parent.width - 24
                height: content.implicitHeight + 20
                radius: 8
                raised: box.lit
                color: margin.c.card
                Loader {
                    id: content
                    x: 11; y: 9
                    width: parent.width - 22
                    height: implicitHeight
                    sourceComponent: ({ comment: comment_, new: new_, remark: remark_, date: date_, gone: null })[box.r.kind] ?? (box.r.kind === "gone" ? null : linked_)
                }
            }
            Component { id: new_; Column { width: content.width; spacing: 8; Head { icon: "chat"; title: app.t.you } Write { onSent: text => margin.sendNew(text); onGaveUp: margin.giveUp() } } }
            Component {
                id: comment_
                Column {
                    id: talk
                    property int writing: -2                 // -1: an answer, else the remark being changed
                    width: content.width
                    spacing: 8
                    Repeater {
                        model: box.r.items || []
                        Column {
                            id: said
                            required property var modelData
                            required property int index
                            width: talk.width
                            spacing: 3
                            Rectangle { visible: said.index > 0; width: parent.width; height: 1; color: margin.c.hairline }
                            RowLayout {
                                width: parent.width
                                spacing: 7
                                Rectangle {
                                    implicitWidth: 20; implicitHeight: 20; radius: 10; color: said.modelData.mine ? margin.c.famOrganize : margin.c.famCommunicate
                                    Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: (said.modelData.name || "?")[0].toUpperCase(); font.family: "Schibsted Grotesk"; font.pixelSize: 10; font.weight: Font.Bold; color: theme.dark ? "#0A1424" : "#FFFFFF" }
                                }
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: said.modelData.name; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: margin.c.text }
                                Text { textFormat: Text.PlainText; text: said.modelData.when; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: margin.c.muted }
                                OButton {
                                    id: more
                                    visible: said.modelData.mine && !margin.readOnly
                                    kind: "quiet"; height_: 24; implicitWidth: 26; iconName: "more"; iconSize: 14; tip: app.t.more
                                    onClicked: moreMenu.open()
                                    OMenu {
                                        id: moreMenu
                                        y: more.height + 4; x: more.width - width
                                        implicitWidth: 200
                                        OMenuItem { text: app.t.edit; iconName: "edit"; onTriggered: talk.writing = said.index }
                                        OMenuItem { text: app.t["delete"]; iconName: "trash"; danger: true; onTriggered: margin.dropAnswer(box.r.ref, said.index) }
                                    }
                                }
                            }
                            Words { visible: talk.writing !== said.index; text: said.modelData.text }
                            Loader { width: parent.width; active: talk.writing === said.index; visible: active; sourceComponent: Write { value: said.modelData.text; onSent: text => margin.answer(talk, box.r.ref, text, said.index); onGaveUp: talk.writing = -2 } }
                        }
                    }
                    Loader { width: parent.width; active: talk.writing === -1; visible: active; sourceComponent: Write { onSent: text => margin.answer(talk, box.r.ref, text); onGaveUp: talk.writing = -2 } }
                    Flow {
                        width: parent.width; spacing: 6
                        visible: !margin.readOnly && talk.writing === -2
                        Small { text: app.t.reply; onClicked: talk.writing = -1 }
                        Small { kind: "quiet"; text: app.t.resolved; onClicked: margin.settle(box.r.ref) }
                    }
                }
            }
            Component {
                id: linked_
                Column {
                    readonly property var about: margin.kinds[box.r.kind] || margin.kinds.link
                    width: content.width
                    spacing: 4
                    Head { icon: parent.about[0]; title: box.r.kind === "event" && box.r.when ? box.r.when : parent.about[1]; when: box.r.kind === "event" ? "" : box.r.when || "" }
                    Words { text: box.r.kind === "task" ? (box.r.done ? app.t.task_done_both : app.t.task_both) : box.r.kind === "event" ? app.t.event_linked : box.r.title }
                    Flow {
                        width: parent.width; spacing: 6; topPadding: 4
                        Small { text: app.t.open; onClicked: margin.open(box.r) }
                        Small { visible: !margin.readOnly && !box.r.card; kind: "quiet"; text: app.t.unlink; onClicked: { desk.unlink(margin.key, box.r.ref_id); win.toast.show(app.t.unlinked) } }
                    }
                }
            }
            Component {
                id: date_
                Column {
                    width: content.width
                    spacing: 4
                    Head { icon: box.r.isTask ? "checklist" : "calendar"; title: box.r.when || "" }
                    Words { text: app.t.date_spotted }
                    Flow {
                        width: parent.width; spacing: 6; topPadding: 4
                        Small {
                            text: box.r.isTask ? app.t.make_task : app.t.add_calendar
                            onClicked: { enabled = false; margin.flushRequested(); if (box.r.isTask) desk.makeTask(margin.key, box.r.line, box.r.title, box.r.at, box.r.allDay, false); else desk.makeEvent(margin.key, box.r.line, box.r.title, box.r.at, box.r.allDay); again.start() }
                            Timer { id: again; interval: 5000; onTriggered: parent.enabled = true }
                        }
                        Small { kind: "quiet"; text: app.t.ignore; onClicked: desk.ignoreDate(margin.key, box.r.mark) }
                    }
                }
            }
            Component {
                id: remark_
                Column {
                    width: content.width
                    spacing: 4
                    Head { icon: "ornis-mascot"; title: "Ornis" }
                    Words { visible: !!box.r.fix; textFormat: Text.StyledText; text: box.r.fix ? desk.diff(box.r.quote, box.r.fix, String(margin.c.ok)) : "" }
                    Words { visible: !!box.r.say; text: box.r.say || "" }
                    Flow {
                        width: parent.width; spacing: 6; topPadding: 4
                        Small { visible: !!box.r.fix; kind: "primary"; text: app.t.correct; onClicked: margin.correct(box.r) }
                        Small { visible: !box.r.fix; text: app.t.add_question; onClicked: { const r = box.r; margin.note.area.insert(margin.note.lineEnd(r.pos), "\n\n::: info\n" + r.say + "\n:::\n"); margin.drop(r.id) } }
                        Small { kind: "quiet"; text: app.t.ignore; onClicked: margin.drop(box.key) }
                    }
                }
            }
        }
    }
}
