// A new task from anywhere: the same line as the page's, with what one can say in it at a click. d: {text, ctx}
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Win {
    id: w
    title: app.words.newTask
    width: Math.min(640, parent ? parent.width - 32 : 640)
    y: parent ? Math.min(parent.height * 0.16, parent.height - height - 24) : 0
    anchors.centerIn: undefined
    x: parent ? (parent.width - width) / 2 : 0
    onOpened: { if (d.text) line.type(d.text); else line.focusLine() }
    CaptureLine { id: line; Layout.fillWidth: true; Layout.preferredHeight: implicitHeight; ctx: w.d.ctx || null; onAdded: w.close(); onGaveUp: w.close() }
    Flow {
        Layout.fillWidth: true; spacing: 6
        Repeater {
            model: [[app.words.wTomorrow, "today", app.words.tomorrow], [app.words.wTime, "clock", app.words.time], [" #", "tag", app.words.tag], [" !!!", "flag", app.words.priority], [" @", "user", app.words.person], [" /", "folder", app.words.list]]
            Chip {
                required property var modelData
                plain: true; iconName: modelData[1]; text: modelData[2]; focusPolicy: Qt.NoFocus; implicitHeight: 32
                onClicked: { line.type(line.text.replace(/\s+$/, "") + (line.text.trim() ? modelData[0] : modelData[0].trim())); line.suggest() }
            }
        }
        Chip { visible: ornis.usable; plain: true; iconName: "image"; text: app.words.photo; implicitHeight: 32; onClicked: { w.close(); tasks.act("askOrnis", ["photo"]) } }
    }
}
