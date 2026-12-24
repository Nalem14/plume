// A month to choose a day in; each day says with a dot that it already has tasks. The arrows of the keyboard go from day to day.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: grid
    property string day
    property string month: day.slice(0, 7)
    property bool loads: true
    readonly property var m: tasks.read("month", [month])
    signal picked(string day)
    signal chosen()                                // the day already lit, pressed again: that is the one
    function go(v) { month = v.slice(0, 7); picked(v) }
    function plus(d, n) { const x = new Date(d + "T12:00"); x.setDate(x.getDate() + n); return x.getFullYear() + "-" + ("0" + (x.getMonth() + 1)).slice(-2) + "-" + ("0" + x.getDate()).slice(-2) }
    onDayChanged: if (day) month = day.slice(0, 7)
    spacing: 6
    RowLayout {
        Layout.fillWidth: true
        IconBtn { iconName: "chevronLeft"; tip: app.words.earlier; onClicked: grid.month = grid.m.before }
        Say { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; text: grid.m.title; font.pixelSize: 15; font.weight: Font.DemiBold }
        IconBtn { iconName: "chevronRight"; tip: app.words.later; onClicked: grid.month = grid.m.after }
    }
    Grid {
        id: cells
        Layout.fillWidth: true
        columns: 7; rowSpacing: 2
        focus: true
        activeFocusOnTab: true
        Keys.onPressed: event => {
            const n = { [Qt.Key_Left]: -1, [Qt.Key_Right]: 1, [Qt.Key_Up]: -7, [Qt.Key_Down]: 7 }[event.key]
            if (n) { grid.go(grid.plus(grid.day, n)); event.accepted = true }
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) { grid.chosen(); event.accepted = true }
        }
        Repeater { model: grid.m.heads; Say { required property string modelData; width: cells.width / 7; height: 24; horizontalAlignment: Text.AlignHCenter; text: modelData; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted } }
        Repeater {
            model: grid.m.days
            AbstractButton {
                id: cell
                required property var modelData
                readonly property bool on: modelData.day === grid.day
                width: cells.width / 7; height: 38
                hoverEnabled: true; focusPolicy: Qt.NoFocus
                Accessible.name: modelData.tip; Accessible.checked: on
                onClicked: { cells.forceActiveFocus(); if (on) grid.chosen(); else grid.go(modelData.day) }
                background: Item {
                    Rectangle {
                        anchors.centerIn: parent; width: 36; height: 36; radius: 8
                        color: cell.on ? theme.c.action : cell.hovered ? theme.c.hover : "transparent"
                        border.width: cell.on && cells.activeFocus ? 2 : cell.modelData.today && !cell.on ? 1 : 0
                        border.color: cell.on ? theme.c.saffron : theme.c.famOrganize
                    }
                }
                contentItem: Item {
                    Say { anchors.centerIn: parent; anchors.verticalCenterOffset: grid.loads && cell.modelData.n ? -3 : 0; text: cell.modelData.d; font.weight: cell.on || cell.modelData.today ? Font.DemiBold : Font.Medium; color: cell.on ? theme.c.actionText : !cell.modelData.in ? Qt.alpha(theme.c.muted, 0.55) : cell.modelData.today ? theme.c.famOrganize : cell.modelData.off ? theme.c.muted : theme.c.text }
                    Rectangle { visible: grid.loads && cell.modelData.n > 0; anchors.horizontalCenter: parent.horizontalCenter; y: parent.height - 9; width: Math.min(16, 4 + 3 * (cell.modelData.n - 1)); height: 4; radius: 2; color: cell.on ? theme.c.actionText : theme.c.saffron }
                }
                ToolTip.text: modelData.tip; ToolTip.visible: hovered; ToolTip.delay: 600
            }
        }
    }
}
