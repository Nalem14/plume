// A tie between two people, in a few words
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: tie
    property var was: ({})
    property var people: []
    title: was.raw ? books.t.ties : books.t.newTie
    width: Math.min(480, parent ? parent.width - 48 : 480)
    function start(l) {
        was = l
        people = books.world()[0].rows
        if (people.length < 2) { win.toast.show(books.t.tieNeeds); return }
        words.text = l.text || ""
        const i = Math.max(0, people.findIndex(p => p.key === l.a))
        a.currentIndex = i; b.currentIndex = l.b ? people.findIndex(p => p.key === l.b) : i ? 0 : 1
        open(); Qt.callLater(() => words.forceActiveFocus())
    }
    function save() { if (a.currentIndex === b.currentIndex) { win.toast.show(books.t.tieNeeds); return } close(); books.setTie(people[a.currentIndex].key, people[b.currentIndex].key, words.text, was.raw ? was.a : "", was.raw || "") }
    RowLayout { Layout.fillWidth: true; spacing: 10; OComboBox { id: a; Layout.fillWidth: true; Layout.preferredWidth: 10; model: tie.people.map(p => ({ text: p.name })) } Icon { name: "link"; size: 17; color: theme.c.muted } OComboBox { id: b; Layout.fillWidth: true; Layout.preferredWidth: 10; model: tie.people.map(p => ({ text: p.name })) } }
    OTextField { id: words; Layout.fillWidth: true; placeholderText: books.t.tiePh; Accessible.name: books.t.tieIs; maximumLength: 120; onAccepted: tie.save() }
    footer: [OButton { visible: !!tie.was.raw; kind: "quiet"; danger: true; text: books.t.remove; onClicked: { tie.close(); books.setTie("", "", "", tie.was.a, tie.was.raw) } }, Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: tie.close() }, OButton { kind: "primary"; text: books.t.save; onClicked: tie.save() }]
}
