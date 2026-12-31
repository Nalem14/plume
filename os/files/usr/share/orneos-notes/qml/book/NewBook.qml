// A new book: its name, what it is, the language it is written in
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: maker
    title: books.t.newBook
    width: Math.min(480, parent ? parent.width - 48 : 480)
    function start() { name.text = ""; kind.currentIndex = 0; lang.currentIndex = Math.max(0, books.choices.languages.findIndex(l => l.value === app.lang)); open(); Qt.callLater(() => name.forceActiveFocus()) }
    function make() { close(); const made = books.create({ title: name.text, kind: books.choices.kinds[kind.currentIndex].value, language: books.choices.languages[lang.currentIndex].value }); book.open(made.key, "write", made.scene, { at: "start" }) }
    OTextField { id: name; Layout.fillWidth: true; implicitHeight: 44; font.pixelSize: 17; placeholderText: books.t.titlePhBook; Accessible.name: books.t.title; maximumLength: 200; onAccepted: maker.make() }
    GridLayout {
        Layout.fillWidth: true
        columns: 2; columnSpacing: 14; rowSpacing: 10
        Say { text: books.t.kind; size: 14.5; font.weight: Font.DemiBold; Layout.fillWidth: true }
        OComboBox { id: kind; Layout.preferredWidth: 220; model: books.choices.kinds; Accessible.name: books.t.kind }
        Column { Layout.fillWidth: true; Say { text: books.t.writtenIn; size: 14.5; font.weight: Font.DemiBold } Say { width: parent.width; text: books.t.writtenIn_s; size: 13; muted: true; wrapMode: Text.WordWrap } }
        OComboBox { id: lang; Layout.preferredWidth: 220; model: books.choices.languages; Accessible.name: books.t.writtenIn }
    }
    Say { Layout.fillWidth: true; text: books.t.newBookLead; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    footer: [OButton { kind: "quiet"; iconName: "upload"; iconSize: 15; text: books.t.importBook; onClicked: { maker.close(); book.importInto("") } }, Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: maker.close() }, OButton { kind: "primary"; text: books.t.create; onClicked: maker.make() }]
}
