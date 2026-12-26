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
        onClicked: tones.open()
        OMenu {
            id: tones       // not « menu »: a line of a menu has a property of that name, and it wins
            y: change.height + 4
            x: change.width - width
            implicitWidth: 330
            readonly property var cards: visible ? OrnisMail.cards(line.writer.box) : ({})
            readonly property var auto: visible ? OrnisMail.pick(line.writer.box, line.writer.toPeople, line.writer.ccPeople, "auto") : ({ mode: "" })
            readonly property bool several: line.writer.toPeople.length > 1
            function key(a) { return OrnisMail.rules.toneKey([a.email]) }
            function mark(k) { return line.writer.toneChoice === k ? "check" : "user" }
            // one person: their tone, mine, a neutral one; several: by all of them, or as with one of them
            OMenuItem {
                text: tones.auto.mode === "person" ? OrnisMail.t("toneTheirs", { n: tones.auto.who.label }) : tones.auto.mode === "group" ? OrnisMail.t("toneOurs")
                    : tones.auto.mode === "general" && tones.auto.card ? OrnisMail.t("toneMine") : OrnisMail.t("toneAuto")
                iconName: tones.mark("auto")
                onTriggered: line.writer.toneChoice = "auto"
            }
            Repeater {
                model: tones.several ? line.writer.toPeople.filter(a => tones.cards[tones.key(a)]) : []
                OMenuItem {
                    required property var modelData
                    text: OrnisMail.t("toneLike", { n: modelData.label }); iconName: tones.mark(tones.key(modelData))
                    onTriggered: line.writer.toneChoice = tones.key(modelData)
                }
            }
            OMenuItem { visible: !!tones.cards["*"] && tones.auto.mode !== "general"; text: OrnisMail.t("toneMine"); iconName: tones.mark("*"); onTriggered: line.writer.toneChoice = "*" }
            OMenuItem { visible: tones.auto.mode !== "neutral"; text: OrnisMail.t("toneNeutral"); iconName: tones.mark("neutral"); onTriggered: line.writer.toneChoice = "neutral" }
            Rectangle { width: parent ? parent.width : 0; height: 1; color: line.c.hairline }
            // the card in use, to correct
            OMenuItem {
                visible: tones.auto.mode === "group"
                text: OrnisMail.t("toneSeeGroup"); iconName: "edit"
                onTriggered: line.sheetRequested(line.writer.box, tones.auto.key, tones.auto.card.label || line.writer.toPeople.map(a => a.label).join(", "))
            }
            Repeater {
                model: tones.visible ? line.writer.toPeople.slice(0, 3) : []
                OMenuItem {
                    required property var modelData
                    readonly property bool known: !!tones.cards[tones.key(modelData)]
                    text: OrnisMail.t(known ? "toneSee" : "toneLearn", { n: modelData.label }); iconName: known ? "edit" : "ornis"
                    onTriggered: line.sheetRequested(line.writer.box, tones.key(modelData), modelData.label)
                }
            }
        }
    }
}
