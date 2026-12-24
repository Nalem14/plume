// « Préremplir ma réponse »: the ready answers to the message, for its sender or for all; a click opens a draft written
// by Ornis, to correct and send oneself. Never in place of Répondre, Répondre à tous, Transférer.
import QtQuick
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: box
    readonly property var c: theme.c
    property var read: null              // the OrnisReading
    property bool toAll
    signal picked(var picks)
    signal told()
    spacing: 8
    function takeFocus() { const first = ready.itemAt(0); if (first) first.forceActiveFocus(Qt.TabFocusReason) }

    Flow {
        Layout.fillWidth: true
        spacing: 12
        Text {
            textFormat: Text.PlainText
            height: 32; verticalAlignment: Text.AlignVCenter
            text: OrnisMail.t("prefillTitle")
            font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.DemiBold
            color: box.c.text
        }
        Segments {
            visible: !!box.read && box.read.others.length > 0
            choices: !box.read ? [] : [OrnisMail.t("prefillOne", { n: OrnisMail.rules.names(box.read.from.label, box.read.from.email).name || box.read.from.label }),
                                       OrnisMail.t("prefillAll", { n: box.read.others.length + 1 })]
            current: box.toAll ? 1 : 0
            onChosen: index => box.toAll = index === 1
            label: OrnisMail.t("prefillTo")
            maximum: box.width
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 8
        Repeater {
            id: ready
            model: box.read ? box.read.presets : []
            OButton {
                required property var modelData
                iconName: "edit"; iconSize: 15
                text: modelData.label
                tip: OrnisMail.rules.plain(OrnisMail.rules.compose(box.read.r, modelData.picks, {}))
                onClicked: box.picked(modelData.picks)
            }
        }
        OButton { kind: "accent"; iconName: mailornis.voice.available ? "mic" : "ornis"; iconSize: 16; text: OrnisMail.t("tell"); onClicked: box.told() }
    }
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: OrnisMail.t("prefillHint")
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: box.c.muted
    }
}
