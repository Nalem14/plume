// One conversation of the Chat list (Sidebar): in the days below, or under its section. A click opens it; « … »,
// a right click or the Menu key opens its menu; held and dragged, it goes into a section (Sidebar's drag ghost).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

AbstractButton {
    id: row
    required property var modelData
    property var bar                     // the Sidebar: colours, its signals, the drag ghost
    property bool keyed: false           // chosen with the keyboard
    property int indent: 0               // under a section's name
    readonly property bool active: bar.view === "chat" && modelData.id === chat.current
    readonly property bool unread: (modelData.unread || 0) > 0     // answers not read yet (every device)
    signal menuRequested(Item item, real x, real y)
    implicitHeight: 38
    hoverEnabled: true
    opacity: bar.dragging && bar.dragSession === modelData.id ? 0.4 : 1
    Accessible.name: (modelData.label || "") + (unread ? ", " + app.t.unread : "")
    background: Rectangle {
        radius: 7
        color: row.active ? bar.c.card : row.hovered || moreButton.down ? bar.c.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        border.width: row.keyed ? 2 : 0
        border.color: bar.c.saffron
        Band {
            visible: row.active
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8; leftMargin: row.indent }
            radius: 1.5
            color: bar.c.famCommunicate
        }
    }
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: event => row.menuRequested(row, event.position.x, event.position.y)
    }
    DragHandler {                         // into a section, or out of one (drop on the days)
        id: drag
        target: null
        enabled: !row.modelData.project && !!row.bar.dropReady
        grabPermissions: PointerHandler.CanTakeOverFromItems | PointerHandler.CanTakeOverFromHandlersOfDifferentType
        onActiveChanged: active ? row.bar.startDrag(row.modelData, drag.centroid.scenePosition) : row.bar.endDrag()
        onCentroidChanged: if (active) row.bar.moveDrag(drag.centroid.scenePosition)
    }
    contentItem: RowLayout {
        spacing: 8
        Item { implicitWidth: 2 + row.indent }
        Icon {
            visible: !!(row.modelData.scheduled || row.modelData.pending || row.modelData.pinned)
            name: row.modelData.pending ? "warning" : row.modelData.scheduled ? "repeat" : "pushpin"
            size: 15
            color: row.modelData.pending ? bar.c.saffronInk : bar.c.muted
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: row.modelData.label || ""
            elide: Text.ElideRight
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            font.weight: row.active || row.unread ? Font.DemiBold : Font.Normal
            color: bar.c.text
        }
        Rectangle {
            visible: (row.modelData.projectName || "") !== "" && !moreButton.visible && chat.listGroup !== "project"
            implicitWidth: Math.min(78, wsTagRow.implicitWidth + 10)
            implicitHeight: 19
            radius: 6
            color: bar.c.tint
            Row {
                id: wsTagRow
                anchors.centerIn: parent
                spacing: 3
                Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "folder"; size: 10
                    color: bar.c.tintText
                }
                Text {
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(54, implicitWidth)
                    text: row.modelData.projectName || ""
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.Medium
                    color: bar.c.tintText
                }
            }
        }
        Rectangle {                  // a dot, as in every messenger
            visible: row.unread && !moreButton.visible
            implicitWidth: 8; implicitHeight: 8; radius: 4
            color: bar.c.action
        }
        OButton {
            id: moreButton
            visible: row.hovered || row.active || row.keyed
            kind: "quiet"; iconName: "more"; iconSize: 16; height_: 26
            tip: app.t.more
            onClicked: row.menuRequested(moreButton, 0, moreButton.height + 4)
        }
    }
}
