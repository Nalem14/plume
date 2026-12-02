// The list of messages while it fills: lines shaped like the real ones (initials, sender and time, subject,
// preview) under a day heading, with a light wave running down them. Never a "Loading…" text.
import QtQuick

Item {
    id: skeleton
    readonly property var c: theme.c
    property int rows: 9
    readonly property real rowHeight: 84                 // the height of a line of the list
    readonly property bool motion: Qt.styleHints.reduceMotion !== true
    // 0 → 1 down the list, then again: each line lights up as the wave passes it
    property real wave: 0
    readonly property color tone: c.line
    clip: true

    NumberAnimation on wave {
        running: skeleton.visible && skeleton.motion
        from: -0.3; to: 1.3
        duration: 1600
        loops: Animation.Infinite
        easing.type: Easing.InOutSine
    }

    // the day heading
    Rectangle { x: 18; y: 18; width: 64; height: 8; radius: 4; color: skeleton.tone; opacity: 0.8 }

    Repeater {
        model: skeleton.rows
        delegate: Item {
            id: line
            required property int index
            // a little of each line's length changes, as real senders and subjects do
            readonly property var widths: [[0.42, 0.70, 0.88], [0.30, 0.56, 0.80], [0.50, 0.64, 0.92],
                                            [0.36, 0.76, 0.72], [0.46, 0.52, 0.86]][index % 5]
            readonly property real place: (index + 0.5) / skeleton.rows
            readonly property real light: skeleton.motion ? Math.max(0, 1 - Math.abs(skeleton.wave - place) * 3.2) : 0
            x: 6
            y: 36 + index * skeleton.rowHeight
            width: skeleton.width - 12
            height: skeleton.rowHeight
            // the lines fade out toward the bottom: there is more, it is not a list of nine
            opacity: Math.max(0.25, 1 - index * 0.085)

            Rectangle {
                anchors.fill: parent; anchors.topMargin: 2; anchors.bottomMargin: 2
                radius: 10
                color: Qt.alpha(skeleton.c.hover, 0.9 * line.light)
            }
            Rectangle {
                x: 12; y: 14; width: 36; height: 36; radius: 18
                color: skeleton.tone
            }
            Item {
                x: 60; y: 16
                width: parent.width - 60 - 12
                height: 56
                Rectangle { width: parent.width * line.widths[0]; height: 11; radius: 5.5; color: skeleton.tone }
                Rectangle { anchors.right: parent.right; width: 34; height: 9; radius: 4.5; color: skeleton.tone; opacity: 0.8; y: 1 }
                Rectangle { y: 21; width: parent.width * line.widths[1]; height: 10; radius: 5; color: skeleton.tone; opacity: 0.85 }
                Rectangle { y: 40; width: parent.width * line.widths[2]; height: 9; radius: 4.5; color: skeleton.tone; opacity: 0.55 }
            }
        }
    }
}
