// A Kanban card from a passage picked in a message (as inbox-ornis.js › cardDialog with a passage): its title, the board and
// the column (those of last time), a date, the words. The message stays linked to the card.
import QtQuick
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D

ODialog {
    id: dialog
    objectName: "cardDialog"
    guard: true
    property var link: ({ url: "", title: "", sender: "" })
    property var boards: []
    property var stacks: []
    property var last: ({})
    property bool looking
    property bool saving
    property var problem: null
    property int request: 0
    title: OrnisMail.t("kanbanCard")
    tint: theme.c.famOrganize
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function show(title_, text_, link_) {
        name.text = title_; words.text = text_; link = link_; saving = false
        dated.checked = false; day.value = D.addDays(D.startOfDay(new Date()), 1); time.value = "18:00"
        open()
        name.forceActiveFocus()
        look()
    }
    function look() {
        problem = null; looking = true; boards = []; stacks = []
        request = OrnisMail.wait(mailornis.around.boards(), r => {
            looking = false
            if (!r.ok) { problem = { kind: r.offline ? "offline" : "failed", when: "" }; return }
            last = r.last || {}
            boards = r.items.map(b => ({ text: b.title, value: b.id }))
            boardBox.currentIndex = Math.max(0, boards.findIndex(b => b.value === last.board))
            columns()
        }, () => {})
    }
    function columns() {
        const board = boards[boardBox.currentIndex]
        stacks = []
        if (!board) return
        OrnisMail.cancel(request)
        request = OrnisMail.wait(mailornis.around.stacks(board.value), r => {
            if (!r.ok) { problem = { kind: r.offline ? "offline" : "failed", when: "" }; return }
            stacks = r.items.map(s => ({ text: s.title, value: s.id }))
            stackBox.currentIndex = Math.max(0, stacks.findIndex(s => s.value === last.stack))
        }, () => {})
    }
    function make() {
        const board = boards[boardBox.currentIndex], stack = stacks[stackBox.currentIndex]
        if (!name.text.trim() || !board || !stack || saving) return
        time.commit()
        saving = true
        const lost = r => { saving = false; plume.toast(r && r.offline ? OrnisMail.t("offlineShort") : OrnisMail.t("kanbanFailed")) }
        request = OrnisMail.wait(mailornis.around.card(board.value, stack.value, { title: name.text.trim(), text: words.text, due: dated.checked ? D.iso(day.value) + "T" + time.value : "",
                                                                                  url: link.url, subject: link.title, sender: link.sender }), r => {
            if (!r.ok) { lost(r); return }
            saving = false
            close()
            win.say(OrnisMail.t("kanbanCreated", { s: stack.text }), OrnisMail.t("open"), () => plume.openUrl(r.url))
        }, lost)
    }
    onClosed: { OrnisMail.cancel(request); saving = false }
    component Label_: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 5
        Label_ { text: OrnisMail.t("evTitle") }
        OTextField { id: name; objectName: "cardName"; Layout.fillWidth: true; maximumLength: 255; Accessible.name: OrnisMail.t("evTitle"); onAccepted: dialog.make() }
    }
    OrnisProblem { Layout.fillWidth: true; problem: dialog.problem; closable: false; onRetry: dialog.look() }
    RowLayout {
        visible: !dialog.problem
        Layout.fillWidth: true
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            spacing: 5
            Label_ { text: OrnisMail.t("kanbanBoard") }
            OComboBox { id: boardBox; objectName: "cardBoard"; Layout.fillWidth: true; enabled: dialog.boards.length > 0; Accessible.name: OrnisMail.t("kanbanBoard")
                        model: dialog.boards.length ? dialog.boards : [{ text: dialog.looking ? plume.t.loading : OrnisMail.t("kanbanNoBoard"), value: 0 }]; onActivated: dialog.columns() }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            spacing: 5
            Label_ { text: OrnisMail.t("kanbanColumn") }
            OComboBox { id: stackBox; objectName: "cardStack"; Layout.fillWidth: true; enabled: dialog.stacks.length > 0; model: dialog.stacks; Accessible.name: OrnisMail.t("kanbanColumn") }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 10
        OSwitch { id: dated; height: 38; text: OrnisMail.t("taskDue") }
        DateField { id: day; visible: dated.checked }
        TimeField { id: time; visible: dated.checked }
    }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 5
        Label_ { text: OrnisMail.t("evNotes") }
        OTextArea { id: words; Layout.fillWidth: true; Layout.preferredHeight: 130; Accessible.name: OrnisMail.t("evNotes") }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("cancel"); onClicked: dialog.close() },
        OButton { objectName: "cardMake"; kind: "primary"; iconName: "kanban"; text: dialog.saving ? OrnisMail.t("saving") : OrnisMail.t("create")
                  enabled: name.text.trim() !== "" && dialog.stacks.length > 0 && !dialog.saving; onClicked: dialog.make() }
    ]
}
