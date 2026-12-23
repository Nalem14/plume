// « Ajouter une étiquette… » to one or several notes; the tags already used are proposed.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    property var keys: []
    property bool bad: false
    signal added()
    readonly property var known: { const f = name.text.trim().replace(/^#/, "").toLowerCase(); return notes.allTags.filter(t => !f || t.tag.toLowerCase().indexOf(f) >= 0).slice(0, 8) }
    width: Math.min(420, parent ? parent.width - 48 : 420)
    title: app.t.tag_add.replace("…", "")
    function openFor(k) { keys = k; bad = false; name.text = ""; open(); name.forceActiveFocus() }
    function save(tag) { if (!tag.trim()) return; if (desk.tagMany(keys, tag)) { close(); dialog.added() } else bad = true }

    OTextField { id: name; Layout.fillWidth: true; iconName: "hash"; placeholderText: app.t.tag_name; onTextChanged: dialog.bad = false; onAccepted: dialog.save(text) }
    Text { textFormat: Text.PlainText; visible: dialog.bad; Layout.fillWidth: true; text: app.t.tag_bad; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.danger }
    Flow {
        visible: dialog.known.length > 0
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: dialog.known
            OButton { required property var modelData; height_: 30; text: "#" + modelData.tag; onClicked: dialog.save(modelData.tag) }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; text: app.t.add; enabled: name.text.trim() !== ""; onClicked: dialog.save(name.text) }
    ]
}
