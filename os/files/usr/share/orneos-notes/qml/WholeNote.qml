// The whole note rewritten by Ornis (put in order, corrected, shorter, as a checklist, in another language), beside the present one before anything changes:
// what differs, word by word, or the result as one will read it. Then in its place (Ctrl+Z undoes it), or in a new note.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

ODialog {
    id: dialog
    objectName: "wholeNote"
    readonly property var c: theme.c
    property var pane
    property string kind: ""
    property string key: ""
    property string asked: ""
    property string lang: ""
    property int request: -1
    property bool working: false
    property string error: ""
    property var result: null
    property string shown: "diff"
    readonly property var rows: result === null || shown !== "diff" ? [] : desk.changes(asked, result, String(c.ok))
    readonly property bool same: result !== null && shown === "diff" && !rows.some(r => r.kind !== "same")
    width: Math.min(820, parent ? parent.width - 32 : 820)
    title: app.t["ornis_" + kind] || ""

    function start(what) {
        if (!pane.currentText().trim()) return
        kind = what; key = pane.key; lang = ""; error = ""; result = null; working = false
        shown = what === "translate" ? "new" : "diff"
        open()
        if (what !== "translate") ask()
    }
    function ask(again) {
        working = true; error = ""; result = null
        asked = pane.currentText()
        request = ornis.ask(kind, { text: asked, lang: lang, part: false, again: !!again })
    }
    onClosed: { request = -1; working = false; result = null }
    Connections {
        target: ornis
        function onAnswered(id, k, value) { if (id === dialog.request) { dialog.working = false; dialog.result = String(value || "") } }
        function onFailed(id, k, message) { if (id === dialog.request) { dialog.working = false; dialog.error = message } }
    }

    Flow {
        Layout.fillWidth: true
        visible: dialog.kind === "translate" && !dialog.working && dialog.result === null && dialog.error === ""
        spacing: 8
        Repeater {
            model: ["fr", "en", "de", "es", "it"]
            OButton { required property string modelData; text: app.t["lang_" + modelData]; onClicked: { dialog.lang = modelData; dialog.ask() } }
        }
    }
    Flow {
        Layout.fillWidth: true
        visible: dialog.result !== null
        spacing: 12
        Icon { name: "ornis-mascot"; size: 24; height: 34 }
        Text {
            textFormat: Text.PlainText
            width: Math.min(implicitWidth, parent.width - 36); height: 34
            verticalAlignment: Text.AlignVCenter
            text: app.t.orn_compare
            wrapMode: Text.WordWrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: dialog.c.muted
        }
        Segments { model: [{ value: "diff", text: app.t.orn_changes }, { value: "new", text: app.t.orn_result }]; value: dialog.shown; onPicked: v => dialog.shown = v }
    }
    OrnisThinking { visible: dialog.working }
    Skeleton { visible: dialog.working; Layout.fillWidth: true; tone: dialog.c.line; lead: false; rows: 6 }
    Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: dialog.error !== "" || dialog.same; text: dialog.error || app.t.orn_nothing; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.error ? dialog.c.danger : dialog.c.muted }
    OButton { visible: dialog.error !== ""; text: app.t.retry; iconName: "refresh"; onClicked: dialog.ask() }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(440, (dialog.shown === "diff" ? list.contentHeight : reading.contentHeight) + 24)
        visible: dialog.result !== null && !dialog.same
        radius: 10
        color: dialog.c.bg
        border.width: 1; border.color: dialog.c.line
        ListView {
            id: list
            anchors.fill: parent; anchors.margins: 12
            visible: dialog.shown === "diff"
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { }
            model: dialog.rows
            delegate: DiffLine { required property var modelData; width: ListView.view.width - 10; line: modelData }
        }
        ScrollView {
            anchors.fill: parent; anchors.margins: 12
            visible: dialog.shown === "new"
            contentWidth: availableWidth
            clip: true
            Text {
                id: reading
                width: parent.width
                text: dialog.result === null ? "" : Safe.noPictures(dialog.result)
                textFormat: Text.MarkdownText; linkColor: dialog.c.accent
                wrapMode: Text.WordWrap
                lineHeight: 1.3
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                color: dialog.c.body
                onLinkActivated: link => app.openUrl(link)
            }
        }
    }
    OrnisLine { Layout.fillWidth: true }

    footer: [
        OButton { visible: dialog.result !== null; kind: "quiet"; implicitWidth: 36; iconName: "copy"; tip: app.t.copy; onClicked: { notes.copyPiece("", dialog.result); dialog.pane.toastRequest(app.t.copied) } },
        OButton { visible: dialog.result !== null; kind: "quiet"; implicitWidth: 36; iconName: "refresh"; tip: app.t.ornis_again; onClicked: dialog.ask(true) },
        Item { Layout.fillWidth: true },
        OButton { text: dialog.working ? app.t.orn_stop : app.t.cancel; onClicked: dialog.close() },
        OButton { visible: dialog.result !== null; text: app.t.orn_new_note; onClicked: { const words = dialog.result; dialog.close(); win.openNote(notes.createQuick(words)) } },
        OButton {
            visible: dialog.result !== null && !dialog.same
            kind: "primary"; text: app.t.replace
            onClicked: {
                const e = dialog.pane, key = dialog.key, words = dialog.result
                if (e.key !== key || e.currentText() !== dialog.asked) { e.toastRequest(app.t.ornis_note_changed); return }
                dialog.close()
                e.replaceText(ornis.carried(dialog.asked, words))
                e.toastWithUndo(app.t.ornis_replaced, () => { if (e.key !== key) win.openNote(key); else e.undo() })
            }
        }
    ]
}
