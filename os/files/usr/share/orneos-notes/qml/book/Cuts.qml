// The cuttings: what was taken off the text, which knows where it came from
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: cuts
    property var list: []
    title: books.t.bookCuts
    width: Math.min(640, parent ? parent.width - 48 : 640)
    function start() { books.flush(); list = books.cuts(); open() }
    Connections { target: books; enabled: cuts.opened; function onChanged() { cuts.list = books.cuts() } }
    function back(note, there) {
        close()
        const w = book.page === "write" && stage.item ? stage.item.here : null, to = books.putBack(note, there, w ? w.area.cursorPosition : 0)
        if (to.scene) book.go("write", to.scene, { at: "start", focus: false })
    }
    Say { Layout.fillWidth: true; text: cuts.list.length ? books.t.cutsLead : books.t.cutsEmpty; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    Repeater {
        model: cuts.list
        ColumnLayout {
            id: cut
            required property var modelData
            Layout.fillWidth: true; spacing: 6
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; Layout.bottomMargin: 6; color: theme.c.line }
            Say { Layout.fillWidth: true; text: cut.modelData.text.replace(/[*_~]/g, ""); serif: true; size: 16; lineHeight: 1.3; wrapMode: Text.Wrap; maximumLineCount: 12; elide: Text.ElideRight }
            Say { Layout.fillWidth: true; text: cut.modelData.sub; size: 12.5; muted: true; wrapMode: Text.WordWrap }
            Flow { Layout.fillWidth: true; Layout.bottomMargin: 6; visible: !book.ro; spacing: 6; OButton { height_: 30; font.pixelSize: 13; visible: book.page === "write"; text: books.t.putBackHere; onClicked: cuts.back(cut.modelData.key, false) } OButton { height_: 30; font.pixelSize: 13; visible: cut.modelData.there; text: books.t.putBackThere; onClicked: cuts.back(cut.modelData.key, true) } OButton { kind: "quiet"; height_: 30; font.pixelSize: 13; danger: true; text: books.t["delete"]; onClicked: books.dropCut(cut.modelData.key) } }
        }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.close; onClicked: cuts.close() }]
}
