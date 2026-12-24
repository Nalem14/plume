// A passage picked in the message with the mouse: a small bar just under it to answer it (quoted), or make it a task, a note
// or a Kanban card (as nextcloud/apps/inbox/js/inbox-passage.js). Nothing is asked to Ornis: the words are the ones picked.
import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import "../components"

Item {
    id: bar
    objectName: "passageBar"
    readonly property var c: theme.c
    property string words
    property int messageId: 0
    readonly property bool shown: words !== ""
    signal picked(string kind, string words, int messageId)
    visible: shown
    width: row.implicitWidth + 8; height: 38
    Accessible.role: Accessible.ToolBar
    Accessible.name: OrnisMail.t("passage")
    RectangularShadow { anchors.fill: sheet; radius: 10; blur: 20; offset.y: 6; color: bar.c.shadow }
    Rectangle { id: sheet; anchors.fill: parent; radius: 10; color: bar.c.overlay; border.width: 1; border.color: bar.c.overlayLine }
    MouseArea { anchors.fill: parent; hoverEnabled: true }       // nothing reaches the page underneath
    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: [["reply", "reply", "passageReply"], ["task", "checklist", "passageTask"], ["note", "note", "passageNote"], ["card", "kanban", "passageCard"]]
            OButton {
                required property var modelData
                objectName: "passage-" + modelData[0]
                kind: "quiet"; height_: 30; iconName: modelData[1]; iconSize: 15
                focusPolicy: Qt.NoFocus
                text: OrnisMail.t(modelData[2])
                onClicked: { const w = bar.words, id = bar.messageId; bar.words = ""; bar.picked(modelData[0], w, id) }
            }
        }
    }
}
