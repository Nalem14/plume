// « Proposer un titre, un dossier, des étiquettes »: what Ornis would call the note and where it would put it, each taken or not.
import QtQuick
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    objectName: "placeDialog"
    readonly property var c: theme.c
    property var pane
    property string key: ""
    property int request: -1
    property bool working: false
    property string error: ""
    property var result: null
    property var taken: ({})
    readonly property var rows: !result ? [] : [{ id: "title", label: app.t.title, value: result.title }, { id: "folder", label: app.t.folder_one, value: result.folder.replace(/\//g, " › ") },
        { id: "tags", label: app.t.tags, value: result.tags.map(t => "#" + t).join(" ") }].filter(r => r.value)
    width: Math.min(520, parent ? parent.width - 48 : 520)
    title: app.t.ornis_file

    function start() { key = pane.key; open(); ask() }
    function ask(again) { working = true; error = ""; result = null; request = ornis.ask("file", { text: pane.currentText(), again: !!again }) }
    onClosed: { request = -1; working = false; result = null }
    Connections {
        target: ornis
        function onAnswered(id, k, value) {
            if (id !== dialog.request) return
            const d = notes.detail(dialog.key), have = d.tags || []
            dialog.working = false
            dialog.taken = { title: true, folder: true, tags: true }
            dialog.result = { title: value.title && value.title !== d.title ? value.title : "", folder: value.folder && value.folder !== d.folder ? value.folder : "", tags: (value.tags || []).filter(t => have.indexOf(t) < 0) }
        }
        function onFailed(id, k, message) { if (id === dialog.request) { dialog.working = false; dialog.error = message } }
    }
    OrnisThinking { visible: dialog.working }
    Skeleton { visible: dialog.working; Layout.fillWidth: true; tone: dialog.c.line; lead: false; rows: 3 }
    Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: dialog.error !== "" || dialog.result !== null && !dialog.rows.length; text: dialog.error || app.t.already_fine; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.error ? dialog.c.danger : dialog.c.muted }
    OButton { visible: dialog.error !== ""; text: app.t.retry; iconName: "refresh"; onClicked: dialog.ask() }
    Repeater {
        model: dialog.rows
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 10
            ColumnLayout {
                Layout.fillWidth: true; spacing: 1
                Text { textFormat: Text.PlainText; text: modelData.label; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: dialog.c.muted }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.value; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: dialog.c.text }
            }
            OSwitch { Accessible.name: modelData.label; checked: !!dialog.taken[modelData.id]; onToggled: { const o = Object.assign({}, dialog.taken); o[modelData.id] = checked; dialog.taken = o } }
        }
    }
    OrnisLine { Layout.fillWidth: true }
    footer: [
        OButton { visible: dialog.result !== null; kind: "quiet"; iconName: "refresh"; text: app.t.ornis_again; onClicked: dialog.ask(true) },
        Item { Layout.fillWidth: true },
        OButton { text: dialog.working ? app.t.orn_stop : app.t.cancel; onClicked: dialog.close() },
        OButton {
            visible: dialog.rows.length > 0
            kind: "primary"; text: app.t.apply
            enabled: dialog.rows.some(r => dialog.taken[r.id])
            onClicked: {
                const x = dialog.result, ok = dialog.taken
                if (dialog.pane.key === dialog.key) dialog.pane.flush()
                notes.file(dialog.key, ok.title ? x.title : "", ok.folder ? x.folder : "", ok.tags ? x.tags : [])
                dialog.close()
            }
        }
    ]
}
