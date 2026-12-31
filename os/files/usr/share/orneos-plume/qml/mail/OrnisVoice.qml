// Speaking to the composer, as in the browser (inbox-voice.js): the words appear while one speaks, « Terminer » or Entrée
// ends, Échap throws it away. A piece that could not be written stays: « Réessayer » writes it from the same sound, or
// what is already there is kept. listen(title, done, cancel): one at a time in Plume.
import QtQuick
import QtQuick.Layouts
import "../components"

Rectangle {
    id: strip
    readonly property var c: theme.c
    readonly property var v: mailornis.voice
    property string title
    property var names: []               // who is written to, said perhaps: heard better
    readonly property bool mine: OrnisMail.listening === strip       // the one that listens now
    property var problem: null
    property var onSaid: null
    property var onGivenUp: null
    readonly property bool live: mine && v.state === "recording"

    visible: mine
    implicitHeight: mine ? box.implicitHeight + 24 : 0
    radius: 10
    color: c.card
    border.width: 1; border.color: live ? c.danger : c.line

    function listen(label, done, cancel) {
        if (OrnisMail.listening)             // another one was: its words are not for here
            OrnisMail.listening.giveUp()
        title = label
        onSaid = done
        onGivenUp = cancel || null
        problem = null
        OrnisMail.listening = strip
        v.names = names
        v.start()
        finish.forceActiveFocus()
    }
    function end(text) {
        const done = onSaid
        stop()
        if (done && text) done(text)
    }
    function giveUp() {
        const cancel = onGivenUp
        stop()
        if (cancel) cancel()
    }
    // closed without a word
    function stop() {
        if (mine) { OrnisMail.listening = null; v.cancel() }
        problem = null; onSaid = null; onGivenUp = null
    }
    Connections {
        target: strip.v
        enabled: strip.mine
        function onDone(text) { strip.end(text) }
        function onFailed(kind, until) { strip.problem = mailornis.voiceProblem(kind, until || 0) }
    }
    Component.onDestruction: stop()
    Keys.onEscapePressed: giveUp()

    ColumnLayout {
        id: box
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            // the level of the voice: one sees that it hears
            Row {
                visible: strip.live
                spacing: 3
                Repeater {
                    model: 5
                    Rectangle {
                        required property int index
                        anchors.verticalCenter: parent.verticalCenter
                        width: 3; radius: 1.5
                        height: 5 + (strip.v ? strip.v.level : 0) * [10, 17, 22, 15, 9][index]
                        color: strip.c.danger
                        Behavior on height { NumberAnimation { duration: 90 } }
                    }
                }
            }
            Icon { visible: !strip.live; name: "mic"; size: 17; color: strip.c.muted }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: strip.title
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                color: strip.c.text
            }
            Text {
                textFormat: Text.PlainText
                visible: strip.live
                text: Math.floor(strip.v.elapsed / 60) + ":" + String(strip.v.elapsed % 60).padStart(2, "0")
                font.family: "JetBrains Mono"; font.pixelSize: 13
                color: strip.c.muted
            }
        }
        Text {
            textFormat: Text.PlainText
            visible: !strip.problem || strip.v.words !== ""
            Layout.fillWidth: true
            text: strip.v.words !== "" ? strip.v.words + (strip.live ? " …" : "") : OrnisMail.t(strip.v.state === "writing" ? "voiceWriting" : "voiceSpeak")
            wrapMode: Text.Wrap
            lineHeight: 1.25
            font.family: "Schibsted Grotesk"; font.pixelSize: 15
            color: strip.v.words !== "" ? strip.c.text : strip.c.muted
        }
        OrnisProblem { Layout.fillWidth: true; problem: strip.problem; closable: false; onRetry: { strip.problem = null; strip.v.retry() } }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            OButton {
                id: finish
                visible: !strip.problem
                enabled: strip.live
                kind: "primary"; height_: 30; iconName: "check"; iconSize: 15
                text: OrnisMail.t("voiceDone")
                onClicked: strip.v.stop()
                Keys.onReturnPressed: strip.v.stop()
                Keys.onEnterPressed: strip.v.stop()
            }
            OButton { visible: !!strip.problem && strip.v.words !== ""; kind: "primary"; height_: 30; text: OrnisMail.t("voiceKeep"); onClicked: strip.end(strip.v.words) }
            OButton { kind: "quiet"; height_: 30; text: OrnisMail.t("cancel"); onClicked: strip.giveUp() }
            Item { Layout.fillWidth: true }
        }
    }
}
