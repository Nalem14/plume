// « Détails de la note »: words, reading time, dates, owner, access, file.
import QtQuick
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    property var rows: []
    width: Math.min(420, parent ? parent.width - 48 : 420)
    title: app.t.details
    function openFor(key) { rows = desk.details(key); open() }
    Repeater {
        model: dialog.rows
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 16
            Text { textFormat: Text.PlainText; Layout.preferredWidth: 130; Layout.alignment: Qt.AlignTop; text: modelData.label; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.muted }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.value; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: dialog.c.text }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.close; onClicked: dialog.close() }
    ]
}
