// « Demander »: a question answered from the notes, each statement with its source in the margin, level with it. Only the few
// notes that share its words are sent (the page says how many); questions and answers stay in this window's memory.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

Item {
    id: asks
    readonly property var c: theme.c
    property bool compact: false
    property string scope: ""                       // "" | month | folder:… | tag:… | note:key
    property var talk: []                           // [{q, id, notes, r, error}]
    signal openAt(string key, string words)
    signal foldersRequested()

    readonly property string scopeName: !scope ? app.t.all_notes : scope === "month" ? app.t.since_month : scope.indexOf("folder:") === 0 ? scope.slice(7).split("/").pop()
        : scope.indexOf("tag:") === 0 ? "#" + scope.slice(4) : "« " + (notes.detail(scope.slice(5)).title || app.t.untitled) + " »"
    function start(q, where) {
        if (where !== undefined && where !== scope) { scope = where; talk = [] }
        if (q) ask(q); else Qt.callLater(() => field.forceActiveFocus())
    }
    function look(where) { if (scope !== where) { scope = where; talk = [] } field.forceActiveFocus() }
    function ask(q) {
        q = q.trim()
        if (!q) return
        const before = talk.filter(x => x.r).slice(-2).map(x => "Q: " + x.q + "\nA: " + plain(x.r.text)).join("\n")
        field.text = ""
        const sent = ornis.question(q, scope, before)
        talk = talk.concat([{ q: q, id: sent.id, notes: sent.notes, r: null, error: "" }])
        Qt.callLater(end)
    }
    function plain(text) { return text.replace(/ ?\[\d+\]/g, "") }
    function set(id, patch) { talk = talk.map(x => x.id === id ? Object.assign({}, x, patch) : x); Qt.callLater(end) }
    function end() { const it = pages.itemAt(talk.length - 1); if (it) page.contentY = Math.max(0, Math.min(it.y, page.contentHeight - page.height)) }
    function escaped(text) { return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    function link(s) { return notes.linkOf(s.key) }
    // the answer as a note: its numbers become links to the notes they come from
    function keep(x) {
        const body = "# " + x.q + "\n\n" + x.r.text.replace(/\[(\d+)\]/g, (m, k) => { const s = x.r.sources[k - 1]; return s ? "([" + k + "](" + link(s) + "))" : "" })
            + "\n\n## " + app.t.ask_sources + "\n\n" + x.r.sources.map(s => s.n + ". [" + s.title.replace(/[\[\]]/g, "") + "](" + link(s) + ")").join("\n") + "\n"
        const key = notes.createQuick(body)
        win.toast.show(app.t.answer_kept, app.t.open, () => win.openNote(key))
    }
    property int tasksFor: -1
    property var tasksOf: null
    Connections {
        target: ornis
        function onAnswered(id, kind, value) {
            if (kind === "ask") asks.set(id, { r: value })
            else if (id === asks.tasksFor) { asks.tasksFor = -1; if ((value || []).length) sender.start(value); else win.toast.show(app.t.tasks_none_found) }
        }
        function onFailed(id, kind, message) { if (kind === "ask") asks.set(id, { error: message }); else if (id === asks.tasksFor) { asks.tasksFor = -1; win.toast.show(message) } }
    }

    Rectangle { anchors.fill: parent; color: asks.c.bg }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12
        // ---- the question
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 52
            radius: 10
            color: asks.c.card
            border.width: field.activeFocus ? 2 : 1; border.color: field.activeFocus ? asks.c.action : asks.c.line
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: asks.compact ? 6 : 16; anchors.rightMargin: 8
                spacing: 8
                OButton { visible: asks.compact; kind: "quiet"; implicitWidth: 36; iconName: "sidebar"; tip: app.t.folders; onClicked: asks.foldersRequested() }
                Icon { name: "ornis"; size: 20; color: asks.c.accent }
                TextField {
                    id: field
                    Layout.fillWidth: true
                    placeholderText: app.t.ask_ph
                    Accessible.name: app.t.ask_home
                    placeholderTextColor: asks.c.muted
                    font.family: "Schibsted Grotesk"; font.pixelSize: 16
                    color: asks.c.text
                    background: null
                    selectByMouse: true
                    onAccepted: asks.ask(text)
                }
                OButton {
                    id: where
                    kind: "quiet"; text: asks.scopeName; iconName: "folder"; tip: app.t.where_to_look
                    Layout.maximumWidth: 220; clip: true
                    onClicked: scopeMenu.open()
                    OMenu {
                        id: scopeMenu
                        y: where.height + 6; x: where.width - width
                        heading: app.t.where_to_look
                        OMenuItem { text: app.t.all_notes; iconName: asks.scope === "" ? "check" : "note"; onTriggered: asks.look("") }
                        OMenuItem { text: app.t.since_month; iconName: asks.scope === "month" ? "check" : "clock"; onTriggered: asks.look("month") }
                        Rectangle { width: parent.width; height: 1; color: asks.c.hairline }
                        Repeater { model: scopeMenu.visible ? notes.allFolders.filter(f => f.path) : []; OMenuItem { required property var modelData; text: modelData.path.replace(/\//g, " › "); iconName: asks.scope === "folder:" + modelData.path ? "check" : "folder"; onTriggered: asks.look("folder:" + modelData.path) } }
                        Repeater { model: scopeMenu.visible ? notes.allTags.slice(0, 40) : []; OMenuItem { required property var modelData; text: modelData.tag; iconName: asks.scope === "tag:" + modelData.tag ? "check" : "hash"; onTriggered: asks.look("tag:" + modelData.tag) } }
                    }
                }
                OButton { kind: "primary"; text: app.t.ask_do; enabled: field.text.trim() !== ""; onClicked: asks.ask(field.text) }
            }
        }
        Surface {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            Flickable {
                id: page
                anchors.fill: parent
                contentHeight: asks.talk.length ? column.implicitHeight : height
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                // nothing asked yet: a few ideas from the notes themselves
                ColumnLayout {
                    visible: !asks.talk.length
                    y: Math.max(24, page.height * 0.14)
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(620, parent.width - 48)
                    spacing: 12
                    Icon { name: "ornis-mascot"; size: 72 }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.ask_home; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 28; font.weight: Font.Bold; font.letterSpacing: -0.6; color: asks.c.text }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.ask_home_lead.replace("%1", app.plural("notes_count", notes.counts.all || 0)); wrapMode: Text.WordWrap; lineHeight: 1.25; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: asks.c.muted }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        Repeater { model: asks.visible && !asks.talk.length ? asks.ideas() : []; OButton { required property string modelData; text: modelData; onClicked: asks.ask(modelData) } }
                    }
                }
                Column {
                    id: column
                    width: page.width
                    Repeater {
                        id: pages
                        model: asks.talk.length
                        Item {
                            id: one
                            required property int index
                            readonly property var x_: asks.talk[index] || ({ q: "", notes: [] })
                            readonly property var r: x_.r
                            readonly property real side: page.width >= 760 ? 290 : 0
                            property int lit: 0
                            width: column.width
                            height: Math.max(words.implicitHeight + 70, side ? sources.low + 20 : 0)
                            Rectangle { visible: one.index > 0; width: parent.width; height: 1; color: asks.c.hairline }
                            Rectangle { visible: one.side > 0; x: parent.width - one.side; width: 1; height: parent.height; color: asks.c.saffron }
                            ColumnLayout {
                                id: words
                                x: Math.max(28, (parent.width - one.side - 760) / 2); y: 30
                                width: parent.width - one.side - 2 * x
                                spacing: 12
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: one.x_.q; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 24; font.weight: Font.Bold; font.letterSpacing: -0.4; color: asks.c.text }
                                OrnisThinking { visible: !one.r && !one.x_.error; text: one.x_.notes.length ? app.t.ornis_reads.replace("%1", app.plural("notes_count", one.x_.notes.length)) : app.t.ornis_looks }
                                Text { textFormat: Text.PlainText; visible: one.x_.error !== ""; Layout.fillWidth: true; text: one.x_.error; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: asks.c.danger }
                                OButton { visible: one.x_.error !== ""; text: app.t.retry; iconName: "refresh"; onClicked: { const q = one.x_.q; asks.talk = asks.talk.filter(x => x !== one.x_); asks.ask(q) } }
                                RowLayout {
                                    visible: !!one.r
                                    spacing: 8
                                    Icon { name: "ornis-mascot"; size: 24 }
                                    Text { textFormat: Text.PlainText; text: one.r ? app.t.answer_from.replace("%1", app.plural("notes_count", one.r.sources.length || one.r.read)) : ""; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: asks.c.muted }
                                }
                                TextEdit {
                                    id: answer
                                    visible: !!one.r
                                    Layout.fillWidth: true
                                    readOnly: true
                                    selectByMouse: true
                                    textFormat: TextEdit.MarkdownText
                                    text: one.r ? Safe.noPictures(one.r.text).replace(/\[(\d+)\](?!\()/g, (m, k) => "[\\[" + k + "\\]](cite:" + k + ")") : ""
                                    readonly property color linkInk: asks.c.accent
                                    function tint() { desk.tintLinks(textDocument, String(linkInk)) }
                                    onTextChanged: Qt.callLater(tint)
                                    onLinkInkChanged: Qt.callLater(tint)
                                    wrapMode: TextEdit.Wrap
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 16
                                    color: asks.c.body
                                    selectionColor: asks.c.tint; selectedTextColor: asks.c.text
                                    onLinkHovered: link => one.lit = link.indexOf("cite:") === 0 ? parseInt(link.slice(5)) : 0
                                    onLinkActivated: link => {
                                        if (link.indexOf("cite:") !== 0) { notes.openLink(link); return }
                                        const s = one.r.sources[parseInt(link.slice(5)) - 1]
                                        if (s) asks.openAt(s.key, s.quote)
                                    }
                                    HoverHandler { cursorShape: answer.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                                    onContentHeightChanged: Qt.callLater(sources.place)
                                    onWidthChanged: Qt.callLater(sources.place)
                                }
                                Flow {
                                    visible: !!one.r
                                    Layout.fillWidth: true
                                    Layout.topMargin: 4
                                    spacing: 8
                                    OButton { iconName: "note"; text: app.t.make_note; onClicked: asks.keep(one.x_) }
                                    OButton { iconName: "copy"; text: app.t.copy; onClicked: { clip.text = asks.plain(one.r.text); clip.selectAll(); clip.copy(); win.toast.show(app.t.copied) } }
                                    OButton { iconName: "checklist"; text: app.t.ornis_send_tasks; enabled: asks.tasksFor < 0; onClicked: { asks.tasksOf = one.r; asks.tasksFor = ornis.ask("tasks", { text: asks.plain(one.r.text) }) } }
                                }
                                Text { textFormat: Text.PlainText; visible: next.visible; Layout.topMargin: 10; text: app.t.ask_others; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: asks.c.muted }
                                Flow {
                                    id: next
                                    visible: !!one.r && one.r.next.length > 0 && one.index === asks.talk.length - 1
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Repeater { model: one.r ? one.r.next : []; OButton { required property string modelData; text: modelData; onClicked: asks.ask(modelData) } }
                                }
                                // the window narrow: the sources under the answer
                                Repeater {
                                    model: !one.side && one.r ? one.r.sources : []
                                    SourceCard { required property var modelData; Layout.fillWidth: true; s: modelData; lit: true }
                                }
                            }
                            Item {
                                id: sources
                                visible: one.side > 0
                                x: parent.width - one.side; width: one.side; height: parent.height
                                property real low: 0
                                function place() {
                                    if (!one.r) return
                                    const shown = answer.getText(0, answer.length)
                                    let y = 16
                                    for (let i = 0; i < cards.count; i++) {
                                        const card = cards.itemAt(i)
                                        if (!card) continue
                                        const at = shown.indexOf("[" + (i + 1) + "]")
                                        card.line = at < 0 ? y : words.y + answer.y + answer.positionToRectangle(at).y
                                        y = Math.max(y, card.line - 8)
                                        card.y = y
                                        y += card.height + 8
                                    }
                                    low = y
                                }
                                Repeater {
                                    id: cards
                                    model: one.side && one.r ? one.r.sources : []
                                    onItemAdded: Qt.callLater(sources.place)
                                    SourceCard {
                                        id: source
                                        required property var modelData
                                        required property int index
                                        property real line: 0
                                        x: 14; width: one.side - 26
                                        s: modelData
                                        lit: one.lit === modelData.n || hovered_
                                        onHeightChanged: Qt.callLater(sources.place)
                                        Rectangle { x: source.lit ? -22 : -19; y: source.line - source.y + 10; width: source.lit ? 21 : 13; height: 2; color: asks.c.saffron }
                                    }
                                }
                                // while Ornis reads: the notes it was given
                                Column {
                                    visible: !one.r && !one.x_.error
                                    x: 18; y: 24; width: parent.width - 34
                                    spacing: 10
                                    Repeater {
                                        model: one.x_.notes.slice(0, 8)
                                        Row { required property var modelData; spacing: 8; Icon { name: "note"; size: 16; color: asks.c.muted } Text { textFormat: Text.PlainText; width: one.side - 62; text: modelData.title; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: asks.c.muted } }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    TextEdit { id: clip; visible: false }
    function ideas() {
        const last = desk.cards.filter(r => (r.text || "").length > 60).slice(0, 2), tag = notes.allTags[0]
        return [app.t.idea_todo].concat(last[0] ? [app.t.idea_sum.replace("%1", last[0].title)] : [], tag ? [app.t.idea_tag.replace("%1", tag.tag)] : [], [app.t.idea_week]).slice(0, 4)
    }

    component SourceCard: Item {
        id: card
        property var s
        property bool lit: false
        readonly property bool hovered_: pointer.hovered
        implicitHeight: inside.implicitHeight + 20
        height: implicitHeight
        HoverHandler { id: pointer }
        Surface { anchors.fill: parent; radius: 8; raised: card.lit }
        Column {
            id: inside
            x: 11; y: 9
            width: parent.width - 22
            spacing: 5
            RowLayout {
                width: parent.width
                spacing: 7
                Rectangle { implicitWidth: 20; implicitHeight: 20; radius: 5; color: asks.c.tint; Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: card.s.n; font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Bold; color: asks.c.tintText } }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: card.s.title; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: asks.c.text }
                Text { textFormat: Text.PlainText; text: app.short(card.s.modified); font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: asks.c.muted }
            }
            Text {
                width: parent.width
                textFormat: Text.StyledText
                readonly property string q: asks.escaped(card.s.said || "")
                text: q ? "« " + asks.escaped(card.s.before || "") + "<b>" + q + "</b>" + asks.escaped(card.s.after || "") + " »" : ""
                visible: q !== ""
                wrapMode: Text.Wrap; lineHeight: 1.15
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: asks.c.body
            }
            OButton { height_: 28; text: card.s.quote ? app.t.ask_open : app.t.open; onClicked: asks.openAt(card.s.key, card.s.quote) }
        }
    }

    // the tasks found in an answer: chosen, then sent to Tasks
    ODialog {
        id: sender
        property var rows: []
        property var on: []
        title: app.t.ornis_send_tasks
        function start(list) { rows = list; on = list.map(() => true); open() }
        Repeater {
            model: sender.rows
            RowLayout {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 1
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.title; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: asks.c.text }
                    Text { textFormat: Text.PlainText; visible: text !== ""; text: modelData.due ? desk.dayTitle(modelData.due) : ""; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: asks.c.muted }
                }
                OSwitch { Accessible.name: modelData.title; checked: !!sender.on[index]; onToggled: { const o = sender.on.slice(); o[index] = checked; sender.on = o } }
            }
        }
        footer: [
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: sender.close() },
            OButton { kind: "primary"; text: app.plural("tasks_add", sender.on.filter(x => x).length); enabled: sender.on.some(x => x); onClicked: { const s = asks.tasksOf.sources[0]; desk.sendTasks(s ? s.key : "", sender.rows.filter((_, i) => sender.on[i])); sender.close() } }
        ]
    }
}
