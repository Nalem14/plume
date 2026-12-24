// The steps Ornis proposes for a task: each kept or not, then added at once.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Column {
    id: ghosts
    property var g: ({ items: [] })
    topPadding: 4; bottomPadding: 8; spacing: 4
    Item { visible: !!ghosts.g.busy; width: parent.width; height: 34; Thinking { anchors.verticalCenter: parent.verticalCenter; visible: !!ghosts.g.busy; text: app.words.splitThinking } }
    Repeater {
        model: ghosts.g.items || []
        AbstractButton {
            id: step
            required property var modelData
            required property int index
            x: -8; width: ghosts.width + 16; height: Math.max(38, stepText.height + 16)
            hoverEnabled: true; focusPolicy: Qt.TabFocus
            Accessible.role: Accessible.CheckBox; Accessible.checked: !modelData.off; Accessible.name: modelData.title
            onClicked: tasks.act("ghost", [index])
            background: Rectangle { radius: 6; color: theme.c.saffronTint; border.width: step.visualFocus ? 2 : 0; border.color: theme.c.saffron }
            contentItem: RowLayout {
                spacing: 10
                Mark { Layout.leftMargin: 8; on: !step.modelData.off }
                Say { id: stepText; Layout.fillWidth: true; text: step.modelData.title; wrapMode: Text.Wrap; font.strikeout: !!step.modelData.off; color: step.modelData.off ? theme.c.muted : theme.c.text }
                Say { Layout.rightMargin: 10; visible: text !== ""; text: step.modelData.length || ""; font.pixelSize: 13; color: theme.c.muted }
            }
            SequentialAnimation on opacity { PropertyAction { value: 0 } PauseAnimation { duration: Math.min(10, step.index) * 80 } NumberAnimation { to: 1; duration: 240 } }
        }
    }
    Row {
        visible: !ghosts.g.busy; spacing: 8; topPadding: 6
        OButton { kind: "primary"; height_: 32; enabled: (ghosts.g.n || 0) > 0; text: ghosts.g.add || ""; onClicked: tasks.act("ghostOk", []) }
        OButton { height_: 32; text: app.words.noThanks; onClicked: tasks.act("ghostNo", []) }
    }
}
