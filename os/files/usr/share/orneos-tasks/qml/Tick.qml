// The round box of a task, in its list's colour: the mark shows on hover, draws itself when ticked; its progress fills it.
import QtQuick
import QtQuick.Controls
import "components"
import "look.js" as Look

AbstractButton {
    id: tick
    property var row: ({})
    property int size: 24
    property bool still: false            // shown only (a template, a preview)
    property bool onField: false          // on the Klein field: white
    readonly property color tone: onField ? "#FFFFFF" : Look.ink(row.color, theme.c)
    readonly property bool on: !!row.done
    implicitWidth: size; implicitHeight: size
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    enabled: !still && row.tick !== false
    opacity: enabled || still ? 1 : 0.45
    Accessible.role: Accessible.CheckBox
    Accessible.checked: on
    Accessible.name: app.say("tickName", { t: row.title || "" })
    onClicked: tasks.act("tick", [row.key])
    // a wider target than the circle, as on the web
    containmentMask: Item { parent: tick; x: -8; y: -8; width: tick.width + 16; height: tick.height + 16 }

    background: Rectangle {
        radius: width / 2
        color: tick.on && !tick.row.cancelled ? tick.tone : tick.hovered && !tick.onField ? Look.pale(tick.row.color, theme.c) : "transparent"
        border.width: tick.size > 20 ? 2 : 1.6
        border.color: tick.row.cancelled ? Qt.alpha(tick.tone, 0.55) : tick.tone
        scale: tick.pressed ? 0.88 : 1
        Behavior on color { ColorAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
        Loader {
            anchors.fill: parent
            anchors.margins: 1
            active: (tick.row.pct || 0) > 0 && !tick.on
            sourceComponent: Canvas {
                readonly property real part: tick.row.pct / 100
                readonly property color ground: tick.onField ? Qt.rgba(1, 1, 1, 0.35) : Look.mix(tick.row.color, theme.c.card, 0.32)
                onPartChanged: requestPaint()
                onGroundChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d"), r = width / 2
                    ctx.reset(); ctx.fillStyle = ground
                    ctx.beginPath(); ctx.moveTo(r, r)
                    ctx.arc(r, r, r - 1, -Math.PI / 2, -Math.PI / 2 + part * 2 * Math.PI); ctx.closePath(); ctx.fill()
                }
            }
        }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            name: tick.row.cancelled ? "close" : "check"
            size: Math.round(tick.size * 0.66)
            color: tick.row.cancelled ? theme.c.muted : tick.on ? (tick.onField ? "#002FA7" : theme.c.card) : tick.tone
            opacity: tick.on || tick.row.cancelled ? 1 : tick.hovered ? 0.9 : 0
            scale: tick.on ? 1 : 0.85
            Behavior on opacity { NumberAnimation { duration: 140 } }
            Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
        }
    }
}
