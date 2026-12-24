// A square box, ticked or not (a choice, not a task).
import QtQuick
import "components"

Rectangle {
    property bool on: false
    implicitWidth: 20; implicitHeight: 20; radius: 5
    color: on ? theme.c.action : "transparent"
    border.width: on ? 0 : 2; border.color: theme.c.muted
    Icon { anchors.centerIn: parent; visible: parent.on; name: "check"; size: 14; color: theme.c.actionText }
}
