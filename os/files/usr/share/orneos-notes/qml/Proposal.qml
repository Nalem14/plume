// What Ornis proposes, in the note, under the words it is about (as on the web, carnet-note.js: propose): it works there, then its answer beside what was
// written, and what to do with it: put it in their place, under them, copy it, ask again, or leave it. Nothing changes in the note before, Ctrl+Z undoes it.
// Of a passage: rephrase, correct, shorten, tidy, checklist, translate, summarize, a wish of one's own; of the note: its summary, what comes next, what one asks
// for. The whole note rewritten is compared in its own window (WholeNote.qml); a conversation is for the Ornis beside.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

FocusScope {
    id: box
    objectName: "proposal"
    readonly property var c: theme.c
    property var pane                    // Editor.qml
    property var note                    // its NoteText
    readonly property var area: note.area
    property string kind: ""
    property var part: null              // {text}: the passage; null: the note
    property string noteKey: ""
    property string wish: ""
    property string lang: ""
    property int request: -1
    property bool working: false
    property string error: ""
    property var result: null
    readonly property bool opened: kind !== ""
    readonly property bool puts: kind === "continue" || kind === "write"        // new words, in the place of none
    readonly property bool onTop: kind === "summary" && !part
    readonly property bool waits: opened && !working && error === "" && result === null
    readonly property bool compared: !!part && result !== null && part.text.length < 1500 && ["proofread", "concise", "rephrase"].indexOf(kind) >= 0

    visible: opened
    enabled: opened
    z: 4
    x: area.leftPadding - 14
    width: area.width - area.leftPadding - area.rightPadding + 28
    height: card.implicitHeight
    y: { area.layoutTick; const at = opened ? note.helper.held() : []; const r = at.length ? area.positionToRectangle(Math.min(at[2], area.length)) : Qt.rect(0, 0, 0, 0); return r.y + r.height + 8 }
    onHeightChanged: keep()
    function keep() { if (opened) { note.helper.setGap(Math.round(height + 22)); area.layoutTick++ } }

    // the end of what these words are in: a table, a callout, a block of code are never opened by it
    function under(at) {
        let end = note.lineEnd(at)
        for (const b of note.tables) if (end >= b.pos && end <= b.end) end = b.end
        for (const b of note.helper.frames) if (end >= b.pos && end <= b.end) end = b.end
        for (const b of note.helper.codes) if (end >= b.pos && end <= b.to) end = note.lineEnd(b.to + 1)
        return end
    }
    function start(what) {
        drop()
        const sel = pane.selection()
        let from = sel.start, to = sel.end, text = sel.text
        const top = what === "summary" && !text.trim(), adds = what === "continue" || what === "write"
        if (!text.trim() && !top && !adds) {             // no words chosen: its paragraph; none there: written from nothing
            from = note.lineStart(area.cursorPosition); to = note.lineEnd(from); text = area.text.slice(from, to)
            if (!text.trim()) { if (what === "free") start("write"); return }
        }
        // the end of a line chosen with it (Maj+↓) is not part of it
        while (!top && !adds && text.endsWith("\n")) { text = text.slice(0, -1); to-- }
        if (top) { from = to = note.lineEnd(note.bodyStart()) }
        else if (adds) from = to = area.cursorPosition
        note.helper.hold(from, to, under(to))
        part = top || adds ? null : { text: text }
        noteKey = pane.key; wish = ""; lang = ""; error = ""; result = null
        kind = what
        keep()
        if (what === "write" || what === "free") { field.clear(); Qt.callLater(() => field.forceActiveFocus()) }
        else if (what !== "translate") ask()
        Qt.callLater(show)
    }
    function ask(again) {
        working = true; error = ""; result = null
        const full = pane.currentText(), at = note.helper.held()[0]
        request = ornis.ask(kind, kind === "continue" ? { text: full, before: full.slice(0, at), again: !!again }
                                : kind === "write" ? { text: full.slice(0, at) + "⟨here⟩" + full.slice(at), ask: wish, again: !!again }
                                : { text: part ? part.text : full, ask: wish, lang: lang, part: !!part, again: !!again })
    }
    function drop() {
        const had = opened && activeFocus
        kind = ""; working = false; request = -1; result = null
        note.helper.setGap(0)
        area.layoutTick++
        if (had) area.forceActiveFocus()
    }
    // seen whole, or from its top when it is higher than the page
    function show() { if (opened) note.ensureVisible(Qt.rect(0, y, 1, Math.min(height, note.height - 90))) }
    function done(message) {
        const key = noteKey, e = pane
        pane.toastWithUndo(message, () => { if (e.key !== key) win.openNote(key); else e.undo() })
    }
    function replace() {
        const at = note.helper.held(), words = part.text, now = ornis.carried(words, String(result))
        if (area.text.slice(at[0], at[1]) !== words) { pane.toastRequest(app.t.ornis_part_moved); return }
        drop()
        pane.replacePart(at[0], at[1], words, now)
        done(app.t.orn_replaced)
    }
    function insert() {
        const at = note.helper.held(), words = String(result), top = onTop, adds = puts
        drop()
        if (adds) pane.insertAt(at[0], words)
        else if (top) pane.insertBelowTitle("::: info\n" + words.trim() + "\n:::")
        else pane.insertAt(at[2], words)
        done(app.t.ornis_inserted)
    }

    Connections {
        target: ornis
        function onAnswered(id, k, value) { if (id !== box.request) return; box.working = false; box.result = String(value || ""); Qt.callLater(box.show) }
        function onFailed(id, k, message) { if (id !== box.request) return; box.working = false; box.error = message; Qt.callLater(box.show) }
    }
    Connections { target: box.pane; function onKeyChanged() { if (box.opened) box.drop() } }
    Keys.onEscapePressed: event => { drop(); event.accepted = true }
    Keys.onShortcutOverride: event => { if (event.key === Qt.Key_Escape) event.accepted = true }

    RectangularShadow { anchors.fill: card; radius: card.radius; blur: 18; offset.y: 5; color: box.c.shadow }
    Rectangle {
        id: card
        width: parent.width
        implicitHeight: column.implicitHeight + 26
        height: implicitHeight
        radius: 10
        color: box.c.card
        border.width: 1; border.color: Qt.tint(box.c.line, Qt.alpha(box.c.action, 0.4))
        // neither the text under it nor its menus take what is clicked here
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; cursorShape: Qt.ArrowCursor }

        ColumnLayout {
            id: column
            x: 14; y: 13
            width: parent.width - 28
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Icon { name: "ornis-mascot"; size: 24 }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: box.onTop ? app.t.orn_summary : box.puts ? app.t.orn_writes : app.t.orn_proposes
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: box.c.text
                    Accessible.role: Accessible.StaticText
                    Accessible.name: text + (box.kind && !box.onTop ? " : " + (app.t["ornis_" + box.kind] || "") : "")
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !box.onTop && !box.puts && box.width > 380
                    text: app.t["ornis_" + box.kind] || ""
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: box.c.muted
                }
            }

            // a translation: into what
            Flow {
                Layout.fillWidth: true
                visible: box.kind === "translate" && box.waits
                spacing: 8
                Repeater {
                    model: ["fr", "en", "de", "es", "it"]
                    OButton { required property string modelData; text: app.t["lang_" + modelData]; onClicked: { box.lang = modelData; box.ask() } }
                }
            }
            // what one wants written or changed, in one's own words
            RowLayout {
                Layout.fillWidth: true
                visible: (box.kind === "write" || box.kind === "free") && box.waits
                spacing: 8
                OTextArea {
                    id: field
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(160, Math.max(44, implicitHeight))
                    placeholderText: box.kind === "write" ? app.t.write_ph : app.t.free_ph
                    Accessible.name: placeholderText
                    Keys.onPressed: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { event.accepted = true; go.clicked() } }
                }
                OButton { id: go; Layout.alignment: Qt.AlignBottom; kind: "primary"; text: app.t.ask_do; enabled: field.text.trim() !== ""; onClicked: if (enabled) { box.wish = field.text.trim(); box.ask() } }
            }

            OrnisThinking { visible: box.working; showMascot: false }
            Skeleton { visible: box.working; Layout.fillWidth: true; tone: box.c.line; lead: false; rows: 2; rowHeight: 34 }

            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                visible: box.error !== ""
                text: box.error
                wrapMode: Text.WordWrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: box.c.danger
            }
            // the words changed, or the text as one will read it
            Text {
                objectName: "proposed"
                Layout.fillWidth: true
                visible: box.result !== null
                textFormat: box.compared ? Text.RichText : Text.MarkdownText
                text: box.result === null ? "" : box.compared ? desk.reworded(box.part.text, box.result, String(box.c.ok)) : Safe.noPictures(box.result)
                linkColor: box.c.accent
                wrapMode: Text.Wrap
                lineHeight: 1.3
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                color: box.c.body
                onLinkActivated: link => app.openUrl(link)
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                OButton { visible: box.result !== null && !!box.part; kind: "primary"; height_: 32; text: app.t.replace; onClicked: box.replace() }
                OButton { visible: box.result !== null && box.onTop; kind: "primary"; height_: 32; text: app.t.orn_keep_top; onClicked: box.insert() }
                OButton { visible: box.result !== null && box.puts; kind: "primary"; height_: 32; text: app.t.ornis_insert; onClicked: box.insert() }
                OButton { visible: box.result !== null && !!box.part; height_: 32; text: app.t.orn_below; onClicked: box.insert() }
                OButton { visible: box.result !== null && box.kind === "translate"; height_: 32; text: app.t.orn_new_note; onClicked: { const words = box.result; box.drop(); win.openNote(notes.createQuick(words)) } }
                OButton { visible: box.result !== null; height_: 32; iconName: "copy"; text: app.t.copy; onClicked: { notes.copyPiece("", box.result); pane.toastRequest(app.t.copied) } }
                OButton { visible: box.result !== null; height_: 32; iconName: "refresh"; text: app.t.ornis_again; onClicked: box.ask(true) }
                OButton { visible: box.error !== ""; height_: 32; iconName: "refresh"; text: app.t.retry; onClicked: box.ask() }
                OButton { kind: "quiet"; height_: 32; text: box.working ? app.t.orn_stop : box.error !== "" ? app.t.close : app.t.orn_drop; onClicked: box.drop() }
            }
            OrnisLine { Layout.fillWidth: true }
        }
    }
}
