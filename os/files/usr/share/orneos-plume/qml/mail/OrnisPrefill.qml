// « Préremplir ma réponse »: the ready answers to the message, for its sender or for all, each on its card with its first
// words; a click opens a draft written by Ornis, to correct and send oneself. Never in place of Répondre, Répondre à tous,
// Transférer. Always in sight at the foot of the message (Reader): right under a short one, over the end of a long one.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Rectangle {
    id: box
    readonly property var c: theme.c
    property var read: null              // the OrnisReading
    property bool toAll
    property bool low                    // little height: the names of the answers only
    readonly property var presets: read ? read.presets : []
    readonly property bool wait: !!read && read.again            // asked again, in the tone just learnt or corrected
    readonly property string said: OrnisMail.t(wait ? "prefillTone" : "prefillHint")
    readonly property bool brief: low || width < 190 * Math.max(2, presets.length) + 40
    signal picked(var picks)
    signal told()
    function takeFocus() { const first = brief ? chips.itemAt(0) : ready.itemAt(0); if (first) first.forceActiveFocus(Qt.TabFocusReason) }
    objectName: "ornisPrefill"
    implicitHeight: col.implicitHeight + 24
    radius: 12
    color: Qt.tint(c.card, Qt.alpha(c.accent, theme.dark ? 0.12 : 0.05))
    border.width: 1; border.color: Qt.tint(c.line, Qt.alpha(c.accent, 0.25))
    Accessible.role: Accessible.Grouping
    Accessible.name: OrnisMail.t("prefillTitle")

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12; leftMargin: 14; rightMargin: 14 }
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Icon { name: "ornis"; size: 18; color: box.c.accent }
            Text {
                id: title
                textFormat: Text.PlainText
                text: OrnisMail.t("prefillTitle")
                Layout.fillWidth: !hint.visible
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
                color: box.c.text
            }
            Text {
                id: hint
                // whole, or under the answers
                visible: box.width - 28 - 18 - title.implicitWidth - (to.visible ? to.implicitWidth + 10 : 0) - (tell.visible ? tell.implicitWidth + 10 : 0) - 20 >= Math.ceil(implicitWidth)
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: box.said
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: box.c.muted
            }
            Segments {
                id: to
                visible: !!box.read && box.read.others.length > 0
                choices: !box.read ? [] : [OrnisMail.t("prefillOne", { n: box.read.called }), OrnisMail.t("prefillAll", { n: box.read.others.length + 1 })]
                current: box.toAll ? 1 : 0
                onChosen: index => box.toAll = index === 1
                label: OrnisMail.t("prefillTo")
                maximum: box.width * 0.5
            }
            OButton { id: tell; visible: !box.brief || !to.visible && box.width > 420; kind: "accent"; height_: 32; iconName: mailornis.voice.available ? "mic" : "ornis"; iconSize: 16; text: OrnisMail.t("tell"); onClicked: box.told() }
        }
        RowLayout {
            visible: !box.brief
            Layout.fillWidth: true
            spacing: 10
            uniformCellSizes: true
            Repeater {
                id: ready
                model: box.brief ? [] : box.presets
                AbstractButton {
                    id: one
                    required property var modelData
                    objectName: "prefillCard"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 1
                    Layout.maximumWidth: 420
                    hoverEnabled: true
                    padding: 12; topPadding: 10; bottomPadding: 10
                    text: modelData.label
                    Accessible.description: gist.text + " " + OrnisMail.t("prefillHint")
                    ToolTip.text: OrnisMail.rules.plain(box.read ? box.read.words(modelData.picks) : "")
                    ToolTip.visible: hovered; ToolTip.delay: 600
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    enabled: !box.wait
                    onClicked: box.picked(modelData.picks)
                    Keys.onReturnPressed: clicked()
                    Keys.onEnterPressed: clicked()
                    background: Rectangle {
                        radius: 10
                        color: box.c.card
                        border.width: one.visualFocus ? 2 : 1
                        border.color: one.visualFocus ? box.c.saffron : one.hovered ? box.c.accent : box.c.line
                        Behavior on border.color { ColorAnimation { duration: 140 } }
                    }
                    contentItem: ColumnLayout {
                        spacing: 3
                        opacity: box.wait ? 0.35 : 1
                        Behavior on opacity { NumberAnimation { duration: 180 } }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: one.text; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: one.hovered ? box.c.accent : box.c.text }
                            Icon { name: "edit"; size: 15; color: one.hovered ? box.c.accent : box.c.muted }
                        }
                        Text {
                            id: gist
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            text: box.read && box.read.r ? OrnisMail.whole(OrnisMail.rules.gist(box.read.r, one.modelData.picks)) : ""
                            wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                            lineHeight: 1.15
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: box.c.muted
                        }
                    }
                }
            }
        }
        Flow {
            visible: box.brief
            Layout.fillWidth: true
            spacing: 8
            Repeater {
                id: chips
                model: box.brief ? box.presets : []
                OButton {
                    required property var modelData
                    objectName: "prefillCard"
                    iconName: "edit"; iconSize: 15; height_: 32
                    enabled: !box.wait
                    text: modelData.label
                    tip: OrnisMail.rules.plain(box.read ? box.read.words(modelData.picks) : "")
                    onClicked: box.picked(modelData.picks)
                }
            }
            OButton { visible: !tell.visible; kind: "accent"; height_: 32; iconName: mailornis.voice.available ? "mic" : "ornis"; iconSize: 16; text: OrnisMail.t("tell"); onClicked: box.told() }
        }
        Text {
            visible: !hint.visible && !box.low
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: box.said
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 13
            color: box.c.muted
        }
    }
}
