// The state of a scene, or the colour of who sees it: hollow, it is only an idea.
import QtQuick
import "ink.js" as Ink

Rectangle {
    property int status: 1
    property string color_: ""              // of who sees it; else the colour of its state
    readonly property color k: color_ ? Ink.ink(theme, color_) : Ink.state(theme, status)
    implicitWidth: 9; implicitHeight: 9
    radius: 2.5
    color: status ? k : "transparent"
    border.width: status ? 0 : 1.5
    border.color: k
}
