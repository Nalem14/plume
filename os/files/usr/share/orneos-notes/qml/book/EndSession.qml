// « Finir la séance »: a word for the next time, and when it will be
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: end
    width: Math.min(500, parent ? parent.width - 48 : 500)
    function start() { books.flush(); title = books.day.words ? books.count("wordsDay", books.day.words) : books.t.endSession; word.text = books.day.word || ""; pick.reset(); open(); Qt.callLater(() => word.forceActiveFocus()) }
    function done() { close(); books.setWord(word.text); const at = pick.at(); if (at) books.addSession(at); book.go("today") }
    Say { Layout.fillWidth: true; text: books.t.hemingway; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.25 }
    OTextArea { id: word; objectName: "endWord"; Layout.fillWidth: true; Layout.preferredHeight: 96; placeholderText: books.t.wordPh; Accessible.name: books.t.nextTime }
    Column { Layout.fillWidth: true; Say { text: books.t.nextSession; size: 14.5; font.weight: Font.DemiBold } Say { text: books.t.inCalendar; size: 13; muted: true } }
    SessionPick { id: pick; Layout.fillWidth: true }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: end.close() }, OButton { kind: "primary"; text: books.t.endSession; onClicked: end.done() }]
}
