// The tags of one entry or of a selection: each switch acts at once (on: every entry has it).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var ids: []
    property var rows: []
    title: ids.length === 1 ? app.t.tags_for.replace("%1", (rows[0] || {}).label || "") : app.plural("tags_for_many", ids.length)
    width: Math.min(420, parent ? parent.width - 48 : 420)
    function openFor(list) { ids = list; read(); open() }
    function closeAll() { maker.close(); close() }
    function read() { rows = ids.map(i => vault.detail(i)).filter(d => d.id) }
    function all(tag) { return rows.length > 0 && rows.every(r => r.tags.some(t => t.id === tag)) }
    Connections { target: vault; enabled: dialog.visible; function onChanged() { dialog.read() } }

    Text {
        textFormat: Text.PlainText
        visible: vault.tags.length === 0
        Layout.fillWidth: true
        text: app.t.tags_none
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    Repeater {
        model: vault.tags
        RowLayout {
            id: line
            required property var modelData
            Layout.fillWidth: true
            spacing: 10
            Rectangle { implicitWidth: 11; implicitHeight: 11; radius: 5.5; color: line.modelData.color }
            Text {
                Layout.fillWidth: true
                text: line.modelData.label; textFormat: Text.PlainText
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                color: theme.c.text
            }
            OSwitch {
                checked: dialog.all(line.modelData.id)
                Accessible.name: line.modelData.label
                onToggled: vault.tagMany(dialog.ids, line.modelData.id, checked)
            }
        }
    }
    OButton { kind: "quiet"; iconName: "plus"; text: app.t.tag_new; onClicked: maker.create("tag", "") }
    GroupDialog { id: maker; onMade: id => vault.tagMany(dialog.ids, id, true) }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }
    ]
}
