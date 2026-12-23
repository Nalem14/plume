// « En faire une carte du Kanban… »: its title, its board and its column (the last ones chosen come back).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    property string key
    property var line: ({})
    property var boards: []
    property var stacks: []
    property string error: ""
    width: Math.min(460, parent ? parent.width - 48 : 460)
    title: app.t.new_card

    function start(k, l) {
        key = k; line = l || {}; error = ""; stacks = []
        name.text = line.title || notes.detail(k).title || app.t.untitled
        desk.loadBoards()
        open()
        name.forceActiveFocus(); name.selectAll()
    }
    function pickBoard() { stacks = []; if (board.currentValue) desk.loadStacks(board.currentValue) }
    readonly property bool ready: name.text.trim() !== "" && boards.length > 0 && stacks.length > 0 && !!column.currentValue
    function save() {
        if (!ready) return
        app.setPref("card_board", board.currentValue); app.setPref("card_stack", column.currentValue)
        desk.makeCard(key, line.text || "", name.text.trim(), board.currentValue, column.currentValue, board.currentText)
        close()
    }
    Connections {
        target: desk
        function onBoardsReady(rows, error) {
            dialog.error = error || (rows.length ? "" : app.t.no_board)
            dialog.boards = rows
            board.currentIndex = rows.length ? 0 : -1
            board.select(app.prefs.card_board || "")
            dialog.pickBoard()
        }
        function onStacksReady(id, rows) {
            if (id !== board.currentValue) return
            dialog.stacks = rows
            column.currentIndex = rows.length ? 0 : -1
            column.select(app.prefs.card_stack || "")
        }
    }
    component Label_: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.muted }

    OTextField { id: name; Layout.fillWidth: true; Accessible.name: app.t.title; onAccepted: dialog.save() }
    Text { textFormat: Text.PlainText; visible: dialog.error !== ""; Layout.fillWidth: true; text: dialog.error; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.muted }
    RowLayout {
        visible: dialog.error === ""
        Layout.fillWidth: true
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Label_ { text: app.t.board }
            OComboBox { id: board; Layout.fillWidth: true; enabled: dialog.boards.length > 0; model: dialog.boards; Accessible.name: app.t.board; onActivated: dialog.pickBoard() }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Label_ { text: app.t.column }
            OComboBox { id: column; Layout.fillWidth: true; enabled: dialog.stacks.length > 0; model: dialog.stacks; Accessible.name: app.t.column }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; text: app.t.create; enabled: dialog.ready; onClicked: dialog.save() }
    ]
}
