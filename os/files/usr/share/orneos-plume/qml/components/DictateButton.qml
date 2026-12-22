// The microphone of a box that Ornis reads (« Décrire l'événement »…): a click records, another one stops and the
// cloud transcribes it (ornis_voice, as in Ornis; Échap throws it away). The text comes back by `said`, a problem by
// `problem`. Not shown without a microphone module.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

AbstractButton {
    id: mic
    readonly property var v: ornis.voice
    readonly property var c: theme.c
    property bool mine: false          // this button started the recording: the text is for its box only
    signal said(string text)
    signal problem(string text)

    visible: !!v && v.available
    implicitWidth: v && v.recording && mine ? micRow.implicitWidth + 18 : 30
    implicitHeight: 30
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    enabled: !!v && (!v.busy || !mine) && (!v.recording || mine)
    onClicked: { mine = true; v.toggle() }
    Accessible.name: v && v.recording ? plume.t.dictate_stop : v && v.busy && mine ? plume.t.dictate_busy : plume.t.dictate
    Accessible.role: Accessible.Button
    ToolTip.text: Accessible.name
    ToolTip.delay: 450
    ToolTip.visible: hovered
    Keys.onEscapePressed: event => { if (v.recording && mine) { v.cancel(); mine = false; event.accepted = true } else event.accepted = false }
    background: Rectangle {
        radius: height / 2
        color: mic.v && mic.v.recording && mic.mine ? mic.c.danger : mic.hovered ? mic.c.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120; easing.type: Easing.OutCubic } }
        Rectangle {
            anchors.fill: parent; anchors.margins: -3
            radius: height / 2; color: "transparent"
            border.width: 2; border.color: mic.c.saffron
            visible: mic.visualFocus
        }
    }
    contentItem: Item {
        RowLayout {
            id: micRow
            anchors.centerIn: parent
            spacing: 6
            readonly property bool live: mic.v && mic.v.recording && mic.mine
            Rectangle { visible: micRow.live; Layout.preferredWidth: 9; Layout.preferredHeight: 9; radius: 2; color: "white" }
            Icon {
                visible: !micRow.live
                name: "mic"; size: 17
                color: mic.hovered ? mic.c.text : mic.c.muted
                opacity: mic.v && mic.v.busy && mic.mine ? pulse.value : 1
            }
            Text {
                textFormat: Text.PlainText
                visible: micRow.live
                text: mic.v ? Math.floor(mic.v.elapsed / 60) + ":" + String(mic.v.elapsed % 60).padStart(2, "0") : ""
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                font.features: { "tnum": 1 }
                color: "white"
            }
        }
        QtObject { id: pulse; property real value: 1 }
        SequentialAnimation {
            running: !!mic.v && mic.v.busy && mic.mine && Qt.styleHints.reduceMotion !== true
            loops: Animation.Infinite
            NumberAnimation { target: pulse; property: "value"; to: 0.35; duration: 500 }
            NumberAnimation { target: pulse; property: "value"; to: 1; duration: 500 }
        }
    }
    Connections {
        target: mic.v
        function onText(text) { if (mic.mine) { mic.mine = false; mic.said(text) } }
        function onFailed(text) { if (mic.mine) { mic.mine = false; mic.problem(text) } }
    }
    // closed while it records (the editor shut): nothing is sent
    onVisibleChanged: if (!visible && mine && v.recording) { v.cancel(); mine = false }
}
