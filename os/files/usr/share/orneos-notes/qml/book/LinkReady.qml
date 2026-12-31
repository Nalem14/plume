// The link of a reader is there: written in an e-mail, or copied
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: ready
    property var r: ({})
    title: books.say("rdReady", { n: r.name || "" })
    width: Math.min(520, parent ? parent.width - 48 : 520)
    Connections { target: books.readers; function onReady(r) { if (r.link) { ready.r = r; ready.open() } } }
    Say { Layout.fillWidth: true; text: books.t.rdReady_s; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    RowLayout {
        Layout.fillWidth: true; spacing: 6
        OTextField { id: field; Layout.fillWidth: true; readOnly: true; iconName: "link"; text: ready.r.link || ""; Accessible.name: books.t.rdLink; onActiveFocusChanged: if (activeFocus) selectAll() }
        OButton { implicitWidth: 40; iconName: "copy"; tip: books.t.rdLink; onClicked: { books.copyText(ready.r.link); win.toast.show(books.t.rdLinkDone) } }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.close; onClicked: ready.close() }, OButton { kind: "primary"; iconName: "mail"; iconSize: 16; text: books.t.rdMail; onClicked: { book.mail(ready.r); ready.close() } }]
}
