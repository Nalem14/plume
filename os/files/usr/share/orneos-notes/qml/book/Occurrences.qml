// Every place a word is in; each one opens there
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: where
    property var rows: []
    width: Math.min(700, parent ? parent.width - 48 : 700)
    function start(word) { const d = books.ornis.places(word); title = d.title; rows = d.rows; open() }
    ListView {
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(460, contentHeight)
        clip: true; boundsBehavior: Flickable.StopAtBounds
        model: where.rows
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: AbstractButton {
            id: one
            required property var modelData
            width: ListView.view.width; height: words.implicitHeight + 18
            hoverEnabled: true
            Accessible.name: modelData.before + modelData.word + modelData.after
            onClicked: { where.close(); book.go("write", modelData.scene, { find: modelData.find }) }
            background: Rectangle { radius: 6; color: one.hovered || one.visualFocus ? theme.c.hover : "transparent" }
            contentItem: Item {
                Text { id: words; x: 10; y: 9; width: parent.width - 78; wrapMode: Text.Wrap; textFormat: Text.StyledText; font.family: "Literata"; font.pixelSize: 15; color: theme.c.body; text: win_.esc(one.modelData.before) + "<b>" + win_.esc(one.modelData.word) + "</b>" + win_.esc(one.modelData.after) }
                Say { anchors.right: parent.right; anchors.rightMargin: 14; y: 12; text: one.modelData.n; mono: true; size: 11.5; muted: true }
            }
        }
    }
    QtObject { id: win_; function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;") } }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.close; onClicked: where.close() }]
}
