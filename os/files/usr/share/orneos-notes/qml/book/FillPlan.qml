// The plan filled from the text: what Ornis read of each scene is shown, corrected if need be, and written only then
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: fill
    property var rows: []
    property var off: ({})
    property var texts: ({})
    property string said: ""
    property int at: 0
    property int of: 1
    property bool reading: false
    title: books.t.fromText
    width: Math.min(720, parent ? parent.width - 48 : 720)
    function start() { if (!books.ornis.fillPlan()) return; rows = []; off = ({}); texts = ({}); said = ""; at = 0; of = 1; reading = true; open() }
    onClosed: if (reading) { reading = false; books.ornis.leavePlan() }
    Connections {
        target: books.ornis; enabled: fill.visible
        function onPlanMoved(n, m) { fill.at = n; fill.of = m }
        function onPlanReady(rows, why) { fill.reading = false; fill.rows = rows; fill.said = why; const t = {}; for (const r of rows) t[r.key] = r.summary; fill.texts = t }
    }
    Say { Layout.fillWidth: true; text: books.t.fromText_s; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    RowLayout {
        visible: fill.reading
        Layout.fillWidth: true; Layout.topMargin: 10; Layout.bottomMargin: 20; spacing: 14
        OrnisThinking { text: "" }
        ColumnLayout { Layout.fillWidth: true; spacing: 3; Say { text: books.t.fromTextReads; size: 15; font.weight: Font.Bold } Say { text: books.say("rvStoppedAt", { n: fill.at, m: fill.of }); size: 13; muted: true } Rectangle { Layout.fillWidth: true; Layout.topMargin: 5; implicitHeight: 6; radius: 3; color: theme.c.hover; Rectangle { height: 6; radius: 3; width: parent.width * Math.max(0.03, fill.at / Math.max(1, fill.of)); color: theme.c.action } } }
    }
    Say { visible: fill.said !== ""; Layout.fillWidth: true; text: fill.said; color: theme.c.danger; wrapMode: Text.WordWrap }
    ListView {
        visible: fill.rows.length > 0
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(480, contentHeight)
        clip: true; spacing: 14; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 4000
        model: fill.rows
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: Column {
            id: one
            required property var modelData
            width: ListView.view.width - 12; spacing: 6
            CheckBox {
                id: on
                checked: !fill.off[one.modelData.key]; spacing: 9; leftPadding: 0
                Accessible.name: one.modelData.title
                onToggled: { const o = Object.assign({}, fill.off); if (checked) delete o[one.modelData.key]; else o[one.modelData.key] = true; fill.off = o }
                indicator: Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 19; height: 19; radius: 5; color: on.checked ? theme.c.action : theme.c.field; border.width: on.visualFocus ? 2 : 1; border.color: on.visualFocus ? theme.c.saffron : on.checked ? theme.c.action : theme.c.line; Icon { visible: on.checked; anchors.centerIn: parent; name: "check"; size: 13; color: theme.c.actionText } }
                contentItem: Say { leftPadding: 28; text: one.modelData.title; size: 14.5; font.weight: Font.DemiBold; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
            }
            OTextArea { width: parent.width; height: Math.max(64, implicitHeight); padding: 10; font.pixelSize: 14; enabled: on.checked; opacity: on.checked ? 1 : 0.5; text: fill.texts[one.modelData.key] || ""; Accessible.name: books.t.summary; onTextChanged: fill.texts[one.modelData.key] = text }
            Say { visible: text !== ""; width: parent.width; text: one.modelData.bits; size: 12.5; muted: true; wrapMode: Text.WordWrap }
        }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: fill.close() }, OButton { kind: "primary"; text: books.t.fromTextGo; enabled: fill.rows.some(r => !fill.off[r.key]); onClicked: { const kept = {}; for (const r of fill.rows) if (!fill.off[r.key]) kept[r.key] = fill.texts[r.key]; books.ornis.applyPlan(kept); fill.close() } }]
}
