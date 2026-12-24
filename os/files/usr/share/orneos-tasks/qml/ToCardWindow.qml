// A task made a card of the Kanban: which board, which column; the task stays, linked, or goes. d: {key}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var boards: null
    property var stacks: null
    property int board: 0
    property int stack: 0
    property string say_
    property bool busy: false
    title: app.words.toKanban
    width: Math.min(460, parent ? parent.width - 32 : 460)
    function pick(b) { board = b; stacks = null; stack = 0; tasks.act("readStacks", [b]) }
    Connections {
        target: tasks
        function onAnswered(name, a) {
            if (name === "boards") { w.boards = a.rows; w.say_ = a.say || ""; if (a.rows.length) w.pick(a.last) }
            else if (name === "stacks" && a.board === w.board) { w.stacks = a.rows; w.stack = a.rows.length ? a.rows[0].value : 0 }
            else if (name === "made") { w.busy = false; if (a.ok) w.close() }
        }
    }
    Thinking { visible: !w.boards; Layout.fillWidth: true; text: app.words.loading }
    Say { visible: w.say_ !== ""; Layout.fillWidth: true; text: w.say_; wrapMode: Text.Wrap; color: theme.c.muted }
    Field { visible: !!w.boards && w.boards.length > 0; label: app.words.board; OComboBox { implicitWidth: 240; model: w.boards || []; onModelChanged: select(w.board); onActivated: w.pick(currentValue); Connections { target: w; function onBoardChanged() { parent.select(w.board) } } } }
    Field { visible: !!w.boards && w.boards.length > 0; label: app.words.column; OComboBox { implicitWidth: 240; enabled: !!w.stacks; model: w.stacks || []; onActivated: w.stack = currentValue } }
    Field { visible: !!w.boards && w.boards.length > 0; label: app.words.removeTask; sub: app.words.removeTaskSub; OSwitch { id: off; Accessible.name: app.words.removeTask } }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: app.words.createCard; enabled: w.stack > 0 && !w.busy; onClicked: { w.busy = true; tasks.act("makeCard", [w.d.key, w.board, w.stack, off.checked]) } }
    ]
}
