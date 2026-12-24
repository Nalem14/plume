// What stands under a title: the date, the hour, the length, what is attached, the list, the tags; and the timer while it runs.
import QtQuick
import QtQuick.Controls
import "components"
import "look.js" as Look

Flow {
    id: meta
    property var row: ({})
    property bool small: false           // a card of a day or of a column
    property bool oneLine: !small
    property real most: 260
    readonly property bool running: !!row.timer && row.timer.n > 0
    spacing: small ? 8 : 12
    height: oneLine ? 19 : implicitHeight
    clip: oneLine
    visible: running || (row.meta || []).length > 0 || !!row.minutes && small || small && !!row.who

    // at work now: its seconds go by
    Row {
        visible: meta.running
        spacing: 5
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 7; height: 7; radius: 4; color: theme.c.saffron
            SequentialAnimation on opacity {
                running: meta.running && win.shown; loops: Animation.Infinite
                NumberAnimation { to: 0.25; duration: 800; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 800; easing.type: Easing.InOutSine }
            }
        }
        Say {
            height: 19; verticalAlignment: Text.AlignVCenter
            text: meta.running ? Look.clock(Look.spent(meta.row.timer, win.now)) : ""
            font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold
            color: theme.c.famOrganize
        }
    }
    Repeater {
        model: meta.row.meta || []
        Row {
            id: part
            required property var modelData
            readonly property color tone: modelData.c === "late" ? theme.c.danger : modelData.c === "tag" ? theme.c.famOrganize : modelData.c === "time" ? theme.c.text : theme.c.muted
            height: 19
            spacing: 4
            Icon { anchors.verticalCenter: parent.verticalCenter; visible: part.modelData.i !== ""; name: part.modelData.i || ""; size: 14; color: part.tone }
            Rectangle { anchors.verticalCenter: parent.verticalCenter; visible: part.modelData.c === "list"; width: 9; height: 9; radius: 3; color: visible ? Look.ink(part.modelData.col, theme.c) : "transparent" }
            Say {
                visible: text !== ""
                height: 19; verticalAlignment: Text.AlignVCenter
                width: Math.min(implicitWidth, meta.most, Math.max(40, meta.width - (part.modelData.i || part.modelData.c === "list" ? 20 : 0)))
                text: part.modelData.t || ""
                font.family: part.modelData.c === "time" ? "JetBrains Mono" : "Schibsted Grotesk"
                font.pixelSize: part.modelData.c === "time" ? 12 : 13
                font.weight: part.modelData.c === "late" ? Font.DemiBold : Font.Normal
                color: part.tone
            }
            HoverHandler { id: over; enabled: !!part.modelData.tip }
            ToolTip.text: part.modelData.tip || ""
            ToolTip.visible: over.hovered && ToolTip.text !== ""
            ToolTip.delay: 450
        }
    }
    Say {
        visible: meta.small && !!meta.row.minutes
        height: 19; verticalAlignment: Text.AlignVCenter
        text: meta.row.minutes || ""; font.pixelSize: 13; color: theme.c.muted
    }
    Avatar { visible: meta.small && !!meta.row.who; who: meta.row.who || ({}); size: 19 }
}
