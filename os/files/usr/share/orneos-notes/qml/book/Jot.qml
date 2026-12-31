// « Noter une idée »: written at once, wherever one is on the page; it waits in « Idées à placer »
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: jot
    title: books.t.noteIdea
    width: Math.min(480, parent ? parent.width - 48 : 480)
    function start() { words.text = ""; open(); Qt.callLater(() => words.forceActiveFocus()) }
    function keep() { const s = words.text.trim(); if (!s) { words.forceActiveFocus(); return } close(); books.addIdea(s); win.toast.show(books.t.ideaKept) }
    OTextArea {
        id: words
        objectName: "jot"
        Layout.fillWidth: true; Layout.preferredHeight: Math.max(92, Math.min(260, implicitHeight))
        padding: 11; font.pixelSize: 15
        placeholderText: books.t.ideaPh; Accessible.name: books.t.noteIdea
        onTextChanged: if (length > 2000) remove(2000, length)
        Keys.onPressed: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { event.accepted = true; jot.keep() } }
    }
    Say { Layout.fillWidth: true; text: books.t.ideaLead; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: jot.close() }, OButton { kind: "primary"; text: books.t.keep; enabled: words.text.trim() !== ""; onClicked: jot.keep() }]
}
