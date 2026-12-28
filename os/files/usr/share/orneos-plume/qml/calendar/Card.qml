// A card of a page of Agenda: its content one under the other.
import QtQuick

Rectangle {
    id: card
    default property alias content: inside.data
    property real pad: 18
    property real topPad: pad
    property real bottomPad: pad
    property alias spacing: inside.spacing
    readonly property var c: theme.c
    width: parent ? parent.width : 0
    implicitHeight: inside.implicitHeight + topPad + bottomPad
    height: implicitHeight
    radius: 12
    color: c.card
    border.width: 1; border.color: c.line
    Column { id: inside; x: card.pad; y: card.topPad; width: card.width - card.pad * 2 }
}
