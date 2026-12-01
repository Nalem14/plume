// A thin bar that runs while something loads from the cloud (the files of a conversation, people being added):
// the place stays as it is, the bar only says « on it ». Indeterminate, accent of Meet.
import QtQuick

Item {
    id: bar
    property bool running: false
    property color color: theme.c.famCommunicate
    implicitHeight: 3
    visible: running
    clip: true
    Rectangle { anchors.fill: parent; color: Qt.alpha(bar.color, 0.14) }
    Rectangle {
        id: runner
        height: parent.height; radius: height / 2
        width: Math.max(60, bar.width * 0.28)
        color: bar.color
        NumberAnimation on x {
            running: bar.running && bar.visible
            from: -runner.width; to: bar.width
            duration: 1100; loops: Animation.Infinite; easing.type: Easing.InOutQuad
        }
    }
}
