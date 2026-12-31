// Ten strokes that rise: the tension of a scene (-1: not said).
import QtQuick
import "ink.js" as Ink

Row {
    property int value: -1
    property real tall: 14
    spacing: 1.5
    height: tall
    Repeater {
        model: 10
        Rectangle {
            required property int index
            anchors.bottom: parent.bottom
            width: 3; height: parent.tall * (0.3 + index * 0.07); radius: 1
            color: index < parent.value ? Ink.ink(theme, "prune") : theme.c.line
        }
    }
}
