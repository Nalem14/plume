// « Ranger avec Ornis »: a folder and tags for the notes that have none, each accepted or not before anything moves.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property int request: -1
    property int count: 0
    property string error: ""
    property var rows: null
    property var on: []
    readonly property int chosen: on.filter(x => x).length
    width: Math.min(600, parent ? parent.width - 48 : 600)
    title: app.t.tidy_home
    function start() {
        count = desk.untidy; rows = null; on = []; error = ""
        open()
        request = ornis.sort()
    }
    onClosed: request = -1
    Connections {
        target: ornis
        function onAnswered(id, kind, value) { if (id === dialog.request) { dialog.request = -1; dialog.rows = value || []; dialog.on = dialog.rows.map(() => true) } }
        function onFailed(id, kind, message) { if (id === dialog.request) { dialog.request = -1; dialog.error = message } }
    }
    OrnisThinking { visible: dialog.request >= 0; text: app.t.ornis_reads.replace("%1", app.plural("notes_count", dialog.count)) }
    Text {
        textFormat: Text.PlainText
        visible: text !== ""
        Layout.fillWidth: true
        text: dialog.error || (dialog.rows === null ? "" : dialog.rows.length ? app.plural("tidy_lead", dialog.count) : app.t.tidy_none)
        wrapMode: Text.WordWrap; lineHeight: 1.2
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: dialog.error ? dialog.c.danger : dialog.c.muted
    }
    Repeater {
        model: dialog.rows || []
        RowLayout {
            required property var modelData
            required property int index
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.title; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: dialog.c.text }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: [modelData.folder].concat((modelData.tags || []).map(x => "#" + x)).filter(x => x).join(", "); elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted }
            }
            OSwitch { Accessible.name: modelData.title; checked: !!dialog.on[index]; onToggled: { const o = dialog.on.slice(); o[index] = checked; dialog.on = o } }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: dialog.rows && dialog.rows.length ? app.t.cancel : app.t.close; onClicked: dialog.close() },
        OButton { visible: !!dialog.rows && dialog.rows.length > 0; kind: "primary"; text: app.plural("tidy_n", dialog.chosen); enabled: dialog.chosen > 0; onClicked: { desk.tidy(dialog.rows.filter((_, i) => dialog.on[i])); dialog.close() } }
    ]
}
