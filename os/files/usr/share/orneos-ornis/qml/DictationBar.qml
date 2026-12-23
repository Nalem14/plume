// While one speaks (then while the words come back): the time, the voice as a wave, « Annuler » and « Terminer », in the
// place of the text, the same as Ornis on the web. Entrée ends, Échap throws the recording away.
import QtQuick
import QtQuick.Layouts
import "components"

FocusScope {
    id: bar
    readonly property var v: chat.voice
    readonly property var c: theme.c
    readonly property bool on: v.recording || v.busy
    signal ended()                       // the box has the keyboard again
    property var levels: []
    readonly property int count: Math.max(1, Math.floor(wave.width / 7))
    implicitHeight: 54
    visible: on
    onOnChanged: {
        levels = []
        if (!parent || !parent.visible) return     // another box is the one shown
        if (on) bar.forceActiveFocus()
        else ended()
    }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Escape && v.recording) v.cancel()
        else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && v.recording) v.stop()
        else return
        event.accepted = true
    }
    Timer {
        interval: 80; repeat: true; running: bar.visible && bar.v.recording
        onTriggered: bar.levels = bar.levels.concat([bar.v.level]).slice(-bar.count)
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 18; anchors.rightMargin: 9
        spacing: 10
        Rectangle {
            implicitWidth: 10; implicitHeight: 10; radius: 5; color: bar.v.recording ? bar.c.danger : bar.c.action
            SequentialAnimation on opacity {
                running: bar.visible && Qt.styleHints.reduceMotion !== true
                loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 700 }
                NumberAnimation { to: 1; duration: 700 }
            }
        }
        Text {
            visible: bar.v.recording
            textFormat: Text.PlainText
            text: Math.floor(bar.v.elapsed / 60) + ":" + String(bar.v.elapsed % 60).padStart(2, "0")
            font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
            font.features: { "tnum": 1 }
            color: bar.c.text
        }
        Text {
            visible: bar.v.busy
            textFormat: Text.PlainText
            text: app.t.dictate_busy
            font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: bar.c.muted
        }
        Item {
            id: wave
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            clip: true
            Accessible.ignored: true
            Row {
                visible: bar.v.recording
                anchors.right: parent.right; height: parent.height
                spacing: 3
                Repeater {
                    model: bar.count
                    Item {
                        required property int index
                        readonly property real level: bar.levels[index - bar.count + bar.levels.length] || 0
                        width: 4; height: 28
                        Rectangle { anchors.centerIn: parent; width: 4; radius: 2; height: 4 + 24 * parent.level
                                    color: parent.level > 0 ? bar.c.action : bar.c.accentLine }
                    }
                }
            }
        }
        OButton { visible: bar.v.recording; kind: "quiet"; pill: true; text: app.t.cancel; height_: 34; onClicked: bar.v.cancel() }
        OButton { visible: bar.v.recording; kind: "primary"; pill: true; text: app.t.dictate_end; height_: 34; onClicked: bar.v.stop() }
    }
}
