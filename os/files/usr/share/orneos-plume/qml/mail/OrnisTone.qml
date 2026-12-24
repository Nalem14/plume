// The tone Ornis takes, under the recipients: whose, why, and « Changer ». Written before the recipients changed, the text is
// adapted on demand only.
import QtQuick
import QtQuick.Layouts
import "../components"

RowLayout {
    id: line
    readonly property var c: theme.c
    property var writer
    signal sheetRequested(string box, string key, string label)
    visible: OrnisMail.aid("tone") && writer.to.length > 0
    spacing: 8
    Icon { name: "user"; size: 15; color: line.c.muted }
    Text {
        objectName: "ornisTone"
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: line.visible ? OrnisMail.toneSaid(line.writer.tone) : ""
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: line.c.muted
    }
    OButton { objectName: "toneAdapt"; visible: line.writer.toneMoved; kind: "accent"; height_: 26; text: OrnisMail.t("toneAdapt"); onClicked: line.writer.rewrite({ mode: "tone", label: OrnisMail.t("toneAdapt") }) }
    OButton {
        id: change
        kind: "quiet"; height_: 26
        text: OrnisMail.t("toneChange")
        onClicked: menu.open()
        OMenu {
            id: menu
            y: change.height + 4
            x: change.width - width
            implicitWidth: 300
            readonly property var cards: visible ? OrnisMail.cards(line.writer.box) : ({})
            readonly property var all: line.writer.toPeople.concat(line.writer.ccPeople)
            readonly property var one: line.writer.toPeople.length === 1 ? line.writer.toPeople[0] : line.writer.tone.who
            function mark(k) { return line.writer.toneChoice === k ? "check" : "user" }
            OMenuItem { text: OrnisMail.t("toneAuto"); iconName: menu.mark("auto"); onTriggered: line.writer.toneChoice = "auto" }
            Repeater {
                model: menu.all.length > 1 ? menu.all.filter(a => menu.cards[OrnisMail.rules.toneKey([a.email])]) : []
                OMenuItem {
                    required property var modelData
                    readonly property string key: OrnisMail.rules.toneKey([modelData.email])
                    text: OrnisMail.t("toneLike", { n: modelData.label }); iconName: menu.mark(key)
                    onTriggered: line.writer.toneChoice = key
                }
            }
            OMenuItem { visible: !!menu.cards["*"]; text: OrnisMail.t("toneMine"); iconName: menu.mark("*"); onTriggered: line.writer.toneChoice = "*" }
            OMenuItem { text: OrnisMail.t("toneNeutral"); iconName: menu.mark("neutral"); onTriggered: line.writer.toneChoice = "neutral" }
            Rectangle { visible: !!menu.one; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: line.c.hairline }
            OMenuItem {
                visible: !!menu.one
                text: menu.one ? OrnisMail.t("toneSee", { n: menu.one.label }) : ""; iconName: "edit"
                onTriggered: line.sheetRequested(line.writer.box, OrnisMail.rules.toneKey([menu.one.email]), menu.one.label)
            }
        }
    }
}
