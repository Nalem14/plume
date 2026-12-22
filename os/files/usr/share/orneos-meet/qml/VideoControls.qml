// The controls over a video (in the conversation and in full screen): play/pause, a timeline you can click or drag
// (the time under the pointer shows above it), the time, the speed (1× → 1.5× → 2×, the same as voice messages),
// the sound, full screen. A soft shade from the bottom keeps them readable on any frame.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia
import "components"

Item {
    id: bar
    property var player: null            // a MediaPlayer
    property var audio: null             // its AudioOutput
    property bool big: false
    property bool fullscreen: false
    property real knownMs: 0             // the length before the player knows it (read with the poster)
    signal fullscreenWanted()
    readonly property real length: player && player.duration > 0 ? player.duration : knownMs
    readonly property bool playing: player && player.playbackState === MediaPlayer.PlayingState
    readonly property bool scrubbing: seekArea.pressed
    implicitHeight: big ? 96 : 64

    // the shade
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha("#050B16", 0) }
            GradientStop { position: 1; color: Qt.alpha("#050B16", 0.78) }
        }
    }

    ColumnLayout {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        anchors.leftMargin: bar.big ? 24 : 10; anchors.rightMargin: bar.big ? 24 : 10; anchors.bottomMargin: bar.big ? 16 : 6
        spacing: bar.big ? 6 : 2

        // the timeline
        Item {
            id: timeline
            Layout.fillWidth: true
            implicitHeight: bar.big ? 22 : 16
            readonly property real done: bar.length > 0 ? Math.min(1, (seekArea.pressed ? seekArea.at : bar.player.position) / bar.length) : 0
            readonly property bool hot: seekArea.containsMouse || seekArea.pressed
            Rectangle {
                id: track
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: timeline.hot ? (bar.big ? 6 : 5) : (bar.big ? 4 : 3)
                radius: height / 2
                color: Qt.alpha("white", 0.28)
                Behavior on height { NumberAnimation { duration: 100 } }
                Rectangle {     // where the pointer would go
                    visible: seekArea.containsMouse && !seekArea.pressed
                    width: seekArea.mouseX; height: parent.height; radius: parent.radius
                    color: Qt.alpha("white", 0.22)
                }
                Rectangle {
                    width: parent.width * timeline.done; height: parent.height; radius: parent.radius
                    color: "white"
                }
            }
            Rectangle {         // the knob
                x: track.width * timeline.done - width / 2
                anchors.verticalCenter: parent.verticalCenter
                width: timeline.hot ? (bar.big ? 16 : 12) : 0; height: width; radius: width / 2
                color: "white"
                Behavior on width { NumberAnimation { duration: 100 } }
            }
            // the time under the pointer
            Rectangle {
                visible: seekArea.containsMouse && bar.length > 0
                readonly property real t: Math.max(0, Math.min(1, seekArea.mouseX / timeline.width)) * bar.length
                x: Math.max(0, Math.min(timeline.width - width, seekArea.mouseX - width / 2))
                y: -height - 6
                width: hoverTime.implicitWidth + 12; height: hoverTime.implicitHeight + 6; radius: 6
                color: Qt.alpha("#050B16", 0.86)
                Text {
                    id: hoverTime
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: app.duration(Math.floor(parent.t / 1000))
                    font.pixelSize: 11; font.weight: Font.DemiBold; font.features: { "tnum": 1 }; color: "white"
                }
            }
            MouseArea {
                id: seekArea
                property real at: 0
                anchors.fill: parent
                anchors.topMargin: -6; anchors.bottomMargin: -4
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                preventStealing: true
                function place(x) { at = Math.max(0, Math.min(1, x / width)) * bar.length }
                onPressed: mouse => place(mouse.x)
                onPositionChanged: mouse => { if (pressed) { place(mouse.x); bar.player.position = at } }
                onReleased: bar.player.position = at
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: bar.big ? 10 : 4
            GlassButton {
                big: bar.big
                iconName: bar.playing ? "pauseBars" : "play"; filled: true
                tip: bar.playing ? app.t.video_pause : app.t.video_play
                background.opacity: hovered ? 1 : 0
                onClicked: bar.playing ? bar.player.pause() : bar.player.play()
            }
            GlassButton {
                visible: bar.audio !== null
                big: bar.big
                iconName: bar.audio && bar.audio.muted ? "volumeOff" : "volume"
                tip: bar.audio && bar.audio.muted ? app.t.video_unmute : app.t.video_mute
                background.opacity: hovered ? 1 : 0
                onClicked: bar.audio.muted = !bar.audio.muted
            }
            Text {
                textFormat: Text.PlainText
                Layout.leftMargin: 4
                text: app.duration(Math.floor((seekArea.pressed ? seekArea.at : bar.player.position) / 1000))
                      + (bar.length > 0 ? "  /  " + app.duration(Math.round(bar.length / 1000)) : "")
                font.pixelSize: bar.big ? 14 : 12; font.weight: Font.Medium; font.features: { "tnum": 1 }
                color: "white"
            }
            Item { Layout.fillWidth: true }
            GlassButton {
                big: bar.big
                text: Number(voice.speed).toLocaleString(Qt.locale(), "f", voice.speed % 1 ? 1 : 0) + "×"
                tip: app.t.video_speed
                ToolTip.visible: hovered
                onClicked: voice.cycle_speed()
            }
            GlassButton {
                big: bar.big
                iconName: bar.fullscreen ? "minimize" : "maximize"
                tip: bar.fullscreen ? app.t.video_exit_fullscreen : app.t.video_fullscreen
                background.opacity: hovered ? 1 : 0
                onClicked: bar.fullscreenWanted()
            }
        }
    }
}
