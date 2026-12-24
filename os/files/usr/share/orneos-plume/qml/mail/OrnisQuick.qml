// Under the text of the composer: what was just dictated or written from an idea (each can become the other), then the
// quick rewritings and « Dire à Ornis ». Shown with the aid « reply »; the Ornis menu has them all anyway.
import QtQuick
import QtQuick.Layouts
import "../components"

Item {
    id: quick
    readonly property var c: theme.c
    property var writer
    readonly property bool tools: OrnisMail.aid("reply") && !writer.reviewing
    readonly property bool turning: !!writer.said && !writer.reviewing && writer.mode === ""
    visible: tools || turning
    implicitHeight: visible ? col.implicitHeight + 16 : 0
    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 6 }
        spacing: 8
        Flow {
            visible: quick.turning
            Layout.fillWidth: true
            spacing: 10
            Text {
                textFormat: Text.PlainText
                height: 30; verticalAlignment: Text.AlignVCenter
                text: quick.writer.said ? OrnisMail.t(quick.writer.said.how === "words" ? "saidWords" : "saidOrnis") : ""
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: quick.c.muted
            }
            OButton {
                objectName: "ornisTurn"
                height_: 30
                text: quick.writer.said ? OrnisMail.t(quick.writer.said.how === "words" ? "saidWrite" : "saidKeep") : ""
                onClicked: quick.writer.turnSaid()
            }
        }
        Flow {
            visible: quick.tools
            Layout.fillWidth: true
            spacing: 6
            Item { width: 24; height: 30; Icon { anchors.verticalCenter: parent.verticalCenter; name: "ornis"; size: 17; color: quick.c.accent } }
            Repeater {
                model: [["concise", "quickShort"], ["friendly", "quickWarm"], ["proofread", "ornisProofread"]]
                OButton {
                    required property var modelData
                    height_: 30
                    text: OrnisMail.t(modelData[1])
                    onClicked: quick.writer.rewrite({ mode: modelData[0], label: text, sel: quick.writer.selection() })
                }
            }
            OButton { height_: 30; kind: "accent"; iconName: mailornis.voice.available ? "mic" : "ornis"; iconSize: 15; text: OrnisMail.t("tell"); onClicked: quick.writer.tell({ voice: mailornis.voice.available }) }
        }
    }
}
