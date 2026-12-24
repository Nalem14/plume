// What a task is linked to: a mail, a note, a file… or a card of the Kanban, with the time spent and the progress of everyone's tasks.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: link
    property var l: ({})
    property bool edit: false
    property string taskKey
    readonly property var card: l.card || null
    height: 57
    AbstractButton {
        id: face
        y: 7; width: parent.width; height: 50
        hoverEnabled: true; focusPolicy: Qt.TabFocus
        Accessible.name: link.l.title || ""
        onClicked: tasks.act("openLink", [link.l.url])
        background: Rectangle { radius: 8; color: theme.c.card; border.width: face.visualFocus ? 2 : 1; border.color: face.visualFocus ? theme.c.saffron : face.hovered ? theme.c.action : theme.c.line }
        contentItem: RowLayout {
            spacing: 10
            Item {
                Layout.leftMargin: 10; implicitWidth: 20; implicitHeight: 20
                Icon { anchors.centerIn: parent; visible: !link.card; name: link.l.icon || "link"; size: 20; color: theme.c.muted }
                Rectangle { anchors.centerIn: parent; visible: !!link.card; width: 11; height: 11; radius: 3; color: link.card && link.card.color || "transparent" }
            }
            Column {
                Layout.fillWidth: true
                Say { width: parent.width; text: link.l.title || ""; font.weight: Font.Medium; font.strikeout: !!link.card && !!link.card.done; color: link.card && link.card.done ? theme.c.muted : theme.c.text }
                Say { width: parent.width; text: link.l.sub || ""; font.pixelSize: 13; color: theme.c.muted }
            }
            Row {
                visible: !!link.card && link.card.pct >= 0
                spacing: 5
                FullRing { anchors.verticalCenter: parent.verticalCenter; width: 15; height: 15; lineWidth: 3; trackColor: theme.c.line; segments: link.card && link.card.pct > 0 ? [{ from: 0, to: Number(link.card.pct) / 100, color: Number(link.card.pct) === 100 ? theme.c.ok : theme.c.saffron }] : [] }
                Say { text: link.card ? link.card.pct + "\u00a0%" : ""; font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted }
                HoverHandler { id: pctHover }
                ToolTip.text: app.words.cardProgress; ToolTip.visible: pctHover.hovered; ToolTip.delay: 450
            }
            Row {
                visible: !!link.card && !!link.card.time
                spacing: 6
                Row { spacing: -5; Repeater { model: link.card && link.card.by ? link.card.by.slice(0, 3) : []; Avatar { required property var modelData; who: modelData; size: 19; named: false } } }
                Say { text: link.card ? link.card.time || "" : ""; font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold }
                HoverHandler { id: timeHover }
                ToolTip.text: link.card ? link.card.tip || app.words.cardTime : ""; ToolTip.visible: timeHover.hovered; ToolTip.delay: 450
            }
            IconBtn { visible: link.edit && !link.l.fixed; opacity: face.hovered || visualFocus ? 1 : 0; Layout.rightMargin: 4; size: 30; iconSize: 15; iconName: "close"; tip: app.words.unlink; onClicked: tasks.act("unlink", [link.taskKey, link.l.i]) }
            Item { implicitWidth: 4; visible: !link.edit || !!link.l.fixed }
        }
    }
}
