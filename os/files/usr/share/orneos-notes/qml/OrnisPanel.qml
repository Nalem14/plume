// Ornis beside the note: what was asked (summary, tidy up, correct, shorter, checklist, tasks, translation,
// continue writing), Ornis at work, then the answer and what to do with it. With a passage selected, it works
// on that passage alone, and « Remplacer » puts the answer in its place. Nothing changes in the note before,
// and Ctrl+Z undoes it. The tasks found go to Tâches, each linked back to the note.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

Item {
    id: panel
    readonly property var c: theme.c
    property var editor
    property string kind: ""
    property string noteKey: ""          // the note asked about: the panel (and its answer) stays with it
    property string asked: ""            // its whole text then: « Remplacer » never takes away what was typed since
    property int request: -1
    property bool working: false
    property string error: ""
    property var result: null
    property var picked: []
    property string lang: ""
    property var part: null              // {start, end, text}: the passage chosen, else null (the whole note)
    property int at: 0                   // « Continuer »: where the new text goes
    readonly property bool opened: kind !== "" && !!editor && editor.key === noteKey
    property string wish: ""             // « Écrire avec Ornis », « Autre demande »: what was asked for
    property var accepted: ({})          // title, folder, tags: what is taken of a proposal
    readonly property var partKinds: ["summary", "tidy", "proofread", "concise", "checklist", "translate", "rephrase", "free"]
    // what a kind needs before it can be asked: a language, or a sentence
    readonly property bool wants: ["write", "free"].indexOf(kind) >= 0
    visible: opened
    width: 380

    function start(k) {
        kind = k
        noteKey = editor.key
        error = ""
        result = null
        lang = ""
        wish = ""
        const sel = editor.selection()
        part = sel.text.trim() !== "" && partKinds.indexOf(k) >= 0 ? sel : null
        at = editor.cursor()
        if (k === "translate" || wants) {
            working = false
            if (wants) { ask_.clear(); Qt.callLater(() => ask_.forceActiveFocus()) }
            return
        }
        ask()
    }
    function ask(again) {
        working = true
        error = ""
        result = null
        const full = editor.currentText()
        asked = full
        request = ornis.ask(kind, kind === "continue" ? { text: full, before: full.slice(0, at), again: !!again }
                                : kind === "write" ? { text: full.slice(0, at) + "⟨here⟩" + full.slice(at), ask: wish, again: !!again }
                                : kind === "free" ? { text: part ? part.text : full, ask: wish, part: true, again: !!again }
                                                     : { text: part ? part.text : full, lang: lang, part: !!part, again: !!again })
    }
    // « Annuler »: in the note it was done in, even when another one is shown by then
    function back() {
        const key = noteKey, e = editor
        return () => { if (e.key !== key) win.openNote(key); else e.undo() }
    }
    function close() { kind = ""; working = false; request = -1 }

    Connections {
        target: ornis
        function onAnswered(id, k, value) {
            if (id !== panel.request) return
            panel.working = false
            panel.result = value
            if (k === "tasks") panel.picked = (value || []).map(() => true)
            if (k === "file") {
                const d = notes.detail(panel.noteKey), have = d.tags || []
                const tags = (value.tags || []).filter(t => have.indexOf(t) < 0)
                panel.result = { title: value.title && value.title !== d.title ? value.title : "", folder: value.folder && value.folder !== d.folder ? value.folder : "", tags: tags }
                panel.accepted = { title: true, folder: true, tags: true }
            }
        }
        function onFailed(id, k, message) {
            if (id !== panel.request) return
            panel.working = false
            panel.error = message
        }
    }
    Component.onCompleted: ornis.loadQuota()

    RectangularShadow { anchors.fill: card; radius: card.radius; blur: 30; offset.y: 10; color: panel.c.shadow }
    Rectangle {
        id: card
        anchors.fill: parent
        anchors.margins: 12
        radius: 12
        color: panel.c.overlay
        border.width: 1; border.color: panel.c.overlayLine

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Rectangle {
                    implicitWidth: 30; implicitHeight: 30; radius: 15
                    color: panel.c.tint
                    Icon { anchors.centerIn: parent; name: "ornis"; size: 18; color: panel.c.accent }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: app.t["ornis_" + panel.kind] || "Ornis"
                        wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.DemiBold
                        color: panel.c.text
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: !!panel.part
                        text: app.t.ornis_on_part
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        color: panel.c.muted
                    }
                }
                OButton {
                    kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "openExternal"; iconSize: 14
                    tip: "Ornis"
                    onClicked: {
                        const txt = (panel.editor ? panel.editor.currentText() : "").slice(0, 1200)
                        app.openInOrnis(txt ? "À propos de cette note :\n\n" + txt + "\n\n" : "")
                        panel.close()
                    }
                }
                OButton { kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "close"; iconSize: 14; tip: app.t.close; onClicked: panel.close() }
            }

            // translation: the language first
            Flow {
                Layout.fillWidth: true
                visible: panel.kind === "translate" && !panel.working && panel.result === null && panel.error === ""
                spacing: 8
                Repeater {
                    model: ["fr", "en", "de", "es", "it"]
                    OButton {
                        required property string modelData
                        text: app.t["lang_" + modelData]
                        onClicked: { panel.lang = modelData; panel.ask() }
                    }
                }
            }

            // what one wants written or changed, in one's own words
            ColumnLayout {
                Layout.fillWidth: true
                visible: panel.wants && !panel.working && panel.result === null && panel.error === ""
                spacing: 10
                OTextArea {
                    id: ask_
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(200, Math.max(84, implicitHeight))
                    placeholderText: panel.kind === "write" ? app.t.write_ph : app.t.free_ph
                    Accessible.name: placeholderText
                    Keys.onPressed: event => {
                        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { event.accepted = true; go.clicked() }
                    }
                }
                OButton { id: go; kind: "primary"; text: app.t.ask_do; enabled: ask_.text.trim() !== ""; onClicked: if (enabled) { panel.wish = ask_.text.trim(); panel.ask() } }
            }

            OrnisThinking { visible: panel.working; Layout.topMargin: 6 }

            // a title, a folder, tags: each taken or not
            ColumnLayout {
                id: proposal
                readonly property var x_: panel.kind === "file" && panel.result ? panel.result : ({ title: "", folder: "", tags: [] })
                readonly property bool any: !!x_.title || !!x_.folder || x_.tags.length > 0
                Layout.fillWidth: true
                visible: panel.kind === "file" && panel.result !== null
                spacing: 10
                Text { textFormat: Text.PlainText; visible: !proposal.any; Layout.fillWidth: true; text: app.t.already_fine; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: panel.c.muted }
                Repeater {
                    model: [{ id: "title", label: app.t.title, value: proposal.x_.title }, { id: "folder", label: app.t.folder_one, value: proposal.x_.folder.replace(/\//g, " › ") }, { id: "tags", label: app.t.tags, value: proposal.x_.tags.map(t => "#" + t).join(" ") }].filter(r => r.value)
                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 10
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 1
                            Text { textFormat: Text.PlainText; text: modelData.label; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: panel.c.muted }
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.value; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: panel.c.text }
                        }
                        OSwitch { Accessible.name: modelData.label; checked: !!panel.accepted[modelData.id]; onToggled: { const o = Object.assign({}, panel.accepted); o[modelData.id] = checked; panel.accepted = o } }
                    }
                }
            }
            Item { visible: panel.kind === "file" || panel.wants && panel.result === null; Layout.fillHeight: true }

            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                visible: panel.error !== ""
                text: panel.error
                wrapMode: Text.WordWrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: panel.c.danger
            }
            OButton { visible: panel.error !== ""; text: app.t.retry; iconName: "refresh"; onClicked: panel.ask() }

            // the answer
            OrnisAnswer {
                visible: panel.result !== null && panel.kind !== "tasks" && panel.kind !== "file"
                Layout.fillHeight: true
                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: panel.result !== null && panel.kind !== "tasks" && panel.kind !== "file"
                    contentWidth: availableWidth
                    clip: true
                    Text {
                        width: parent.width
                        text: typeof panel.result === "string" ? Safe.noPictures(panel.result) : ""
                        textFormat: Text.MarkdownText; linkColor: panel.c.accent
                        wrapMode: Text.WordWrap
                        lineHeight: 1.3
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                        color: panel.c.body
                        onLinkActivated: link => app.openUrl(link)
                    }
                }
            }

            // the tasks found: chosen ones go to Tâches
            OrnisAnswer {
                visible: panel.kind === "tasks" && panel.result !== null
                Layout.fillHeight: true
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: panel.kind === "tasks" && panel.result !== null
                    spacing: 6
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: (panel.result || []).length ? app.t.tasks_found_lead : app.t.tasks_none
                        wrapMode: Text.WordWrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13
                        color: panel.c.muted
                    }
                    ListView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 2
                        model: panel.kind === "tasks" ? (panel.result || []) : []
                        delegate: AbstractButton {
                            id: item
                            required property var modelData
                            required property int index
                            width: ListView.view.width
                            implicitHeight: Math.max(40, lines.implicitHeight + 14)
                            hoverEnabled: true
                            onClicked: { const p = panel.picked.slice(); p[index] = !p[index]; panel.picked = p }
                            background: Rectangle { radius: 8; color: item.hovered ? panel.c.hover : "transparent" }
                            contentItem: RowLayout {
                                spacing: 10
                                Rectangle {
                                    Layout.leftMargin: 6
                                    implicitWidth: 18; implicitHeight: 18; radius: 9
                                    color: panel.picked[item.index] ? panel.c.action : "transparent"
                                    border.width: panel.picked[item.index] ? 0 : 1.5
                                    border.color: panel.c.faint
                                    Icon { anchors.centerIn: parent; visible: !!panel.picked[item.index]; name: "check"; size: 12; color: panel.c.actionText }
                                }
                                ColumnLayout {
                                    id: lines
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: item.modelData.title
                                        wrapMode: Text.WordWrap
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                        color: panel.c.text
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        visible: !!item.modelData.due
                                        text: app.t.due_on.replace("%1", item.modelData.due || "")
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                        color: panel.c.muted
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // what to do with it
            Flow {
                Layout.fillWidth: true
                spacing: 8
                visible: panel.result !== null && !panel.working
                OButton {
                    visible: ["tidy", "proofread", "concise", "checklist", "translate", "rephrase", "free"].indexOf(panel.kind) >= 0
                    kind: "primary"; text: app.t.ornis_replace
                    onClicked: {
                        if (panel.part) {
                            if (!panel.editor.replacePart(panel.part.start, panel.part.end, panel.part.text, ornis.carried(panel.part.text, String(panel.result)))) {
                                win.toast.show(app.t.ornis_part_moved)
                                return
                            }
                        } else {
                            if (panel.editor.currentText() !== panel.asked) {
                                win.toast.show(app.t.ornis_note_changed)
                                return
                            }
                            panel.editor.replaceText(ornis.carried(panel.asked, String(panel.result)))
                        }
                        win.toast.show(app.t.ornis_replaced, app.t.undo, panel.back())
                        panel.close()
                    }
                }
                OButton {
                    visible: panel.kind === "continue" || panel.kind === "write"
                    kind: "primary"; iconName: "edit"; text: app.t.ornis_insert
                    onClicked: { panel.editor.insertAt(panel.at, String(panel.result)); win.toast.show(app.t.ornis_inserted, app.t.undo, panel.back()); panel.close() }
                }
                OButton {
                    visible: panel.kind === "file" && proposal.any
                    kind: "primary"; text: app.t.apply
                    enabled: ["title", "folder", "tags"].some(k => panel.accepted[k])
                    onClicked: {
                        const x = panel.result, ok = panel.accepted
                        panel.editor.flush()
                        notes.file(panel.noteKey, ok.title ? x.title : "", ok.folder ? x.folder : "", ok.tags ? x.tags : [])
                        panel.close()
                    }
                }
                OButton {
                    visible: panel.kind === "translate"
                    text: app.t.ornis_new_note
                    onClicked: { win.openNote(notes.createQuick(panel.result)); panel.close() }
                }
                OButton {
                    visible: panel.kind === "summary" && !panel.part
                    kind: "primary"; text: app.t.ornis_insert_summary
                    onClicked: { panel.editor.insertBelowTitle("> **" + app.t.summary + "**\n" + String(panel.result).split("\n").map(l => "> " + l).join("\n")); panel.close() }
                }
                OButton {
                    visible: panel.kind === "tasks" && (panel.result || []).length > 0
                    kind: "primary"; iconName: "bell"
                    text: app.plural("tasks_add", panel.picked.filter(x => x).length)
                    enabled: panel.picked.some(x => x)
                    onClicked: { desk.sendTasks(panel.noteKey, (panel.result || []).filter((_, i) => panel.picked[i])); panel.close() }
                }
                OButton {
                    visible: panel.kind !== "tasks" && panel.kind !== "file"
                    iconName: "copy"; text: app.t.copy
                    onClicked: { clip.text = String(panel.result); clip.selectAll(); clip.copy(); win.toast.show(app.t.copied) }
                }
                OButton { kind: "quiet"; iconName: "refresh"; text: app.t.ornis_again; onClicked: panel.ask(true) }
            }
            TextEdit { id: clip; visible: false }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: app.t.ornis_privacy + (ornis.quota.percent !== undefined ? "  ·  " + app.t.ornis_quota_used.replace("%1", ornis.quota.percent) : "")
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: panel.c.faint
                }
                BoostBadge { boost: ornis.quota.boost || null }
            }
        }
    }
}
