// The timer of a task, in its card: one round button, the time that goes by, what was planned, the dates it gives.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

Rectangle {
    id: box
    property var w: ({})
    property string taskKey
    readonly property bool mine: !!w.timer && w.timer.mine
    readonly property real spent: Look.spent(w.timer, win.now)
    radius: 10; color: mine ? theme.c.saffronTint : theme.c.card
    border.width: 1; border.color: mine ? theme.c.saffron : theme.c.line
    implicitHeight: inner.height + 20
    Column {
        id: inner
        x: 10; y: 10; width: parent.width - 18
        RowLayout {
            width: parent.width; spacing: 12
            AbstractButton {
                id: go
                implicitWidth: 44; implicitHeight: 44
                enabled: !!box.w.edit && !!box.w.open
                hoverEnabled: true; focusPolicy: Qt.TabFocus
                Accessible.name: box.w.label || ""
                onClicked: tasks.act("work", [box.taskKey])
                background: Rectangle { radius: 22; color: !go.enabled ? theme.c.chrome : box.mine ? theme.c.saffron : go.hovered ? theme.c.actionHover : theme.c.action; border.width: go.visualFocus ? 2 : 0; border.color: theme.c.text }
                contentItem: Item { Icon { anchors.centerIn: parent; name: !go.enabled ? "clock" : box.mine ? "pause" : "play"; filled: go.enabled && !box.mine; size: 20; color: !go.enabled ? theme.c.muted : box.mine ? "#1C1400" : theme.c.actionText } }
                ToolTip.text: (box.w.label || "") + "  (C)"; ToolTip.visible: hovered; ToolTip.delay: 450
            }
            Column {
                Layout.fillWidth: true
                Say { width: parent.width; text: box.w.any ? Look.clock(box.spent) : app.words.wkStart; font.family: box.w.any ? "JetBrains Mono" : "Schibsted Grotesk"; font.pixelSize: box.w.any ? 20 : 15; font.weight: Font.DemiBold }
                Say { width: parent.width; text: (box.w.sub || "") + (box.w.of ? ", " + box.w.of : ""); font.pixelSize: 13; color: theme.c.muted }
            }
            IconBtn { id: more; visible: !!box.w.edit && !!box.w.any; iconName: "more"; tip: app.words.wkEdit; onClicked: win.menu("work", [box.taskKey], more) }
        }
        Item { visible: bar.visible; width: 1; height: 8 }
        Rectangle {
            id: bar
            visible: (box.w.limit || 0) > 0 && !!box.w.any
            width: parent.width; height: 4; radius: 2; color: Qt.alpha(theme.c.text, 0.12)
            Rectangle { width: parent.width * Math.min(1, box.spent / Math.max(1, box.w.limit || 1)); height: 4; radius: 2; color: box.spent > box.w.limit ? theme.c.saffron : theme.c.ok }
        }
        Flow {
            visible: !!box.w.said || !!box.w.use
            width: parent.width; spacing: 10; topPadding: 6
            Say { visible: text !== ""; text: box.w.said || ""; font.pixelSize: 13; color: theme.c.muted; width: Math.min(implicitWidth, inner.width) }
            AbstractButton {
                id: use
                visible: !!box.w.use; hoverEnabled: true; focusPolicy: Qt.TabFocus
                Accessible.name: box.w.use || ""
                onClicked: tasks.act("workUse", [box.taskKey])
                background: null
                contentItem: Say { text: box.w.use || ""; font.pixelSize: 13; font.weight: Font.DemiBold; font.underline: use.hovered || use.visualFocus; color: theme.c.action }
            }
        }
    }
}
