// A question about my agenda, typed in the search: « Quand ai-je vu Nora ? ». Offered above what the search finds, asked with a
// click (or Entrée when it is a question), answered by Ornis with the events it speaks of. Nothing is sent before that.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "words.js" as W

Rectangle {
    id: band
    color: c.card
    objectName: "askBand"
    readonly property var c: theme.c
    property string question
    property int job: 0
    property var said: null                   // {say, items}, or {problem}
    readonly property bool asks: mailornis.ready && (/\?\s*$/.test(question) || question.trim().split(/\s+/).length > 3)
    signal opened(var occ, Item anchorItem)
    function ask() { stop(); said = null; job = agenda.web.answer(question.trim()) }
    function stop() { if (job) agenda.web.stop(job); job = 0 }
    onQuestionChanged: { stop(); said = null }
    visible: asks
    implicitHeight: asks ? box.implicitHeight + 20 : 0
    Connections {
        target: agenda.web
        enabled: band.job > 0
        function onOrnisSaid(number, answer) { if (number === band.job) { band.job = 0; band.said = answer } }
        function onOrnisFailed(number, phrase) { if (number === band.job) { band.job = 0; band.said = { problem: phrase, say: "", items: [] } } }
    }
    Rectangle {
        id: box
        x: 32; y: 16; width: parent.width - 64
        implicitHeight: inside.implicitHeight + 24
        radius: 12
        color: band.c.tint
        ColumnLayout {
            id: inside
            x: 14; y: 12; width: parent.width - 28
            spacing: 8
            RowLayout {
                spacing: 10
                Icon { name: "ornis-mascot"; size: 24; thinking: band.job > 0 }
                Txt {
                    Layout.fillWidth: true
                    font.weight: band.said && band.said.say ? Font.Normal : Font.DemiBold
                    font.pixelSize: 15
                    color: band.said && band.said.problem ? band.c.danger : band.c.text
                    text: band.said ? band.said.problem || band.said.say : band.job ? W.t("thinking") : W.t("askOrnis", { q: band.question.trim() })
                }
                OButton { objectName: "askOrnis"; visible: !band.said && !band.job; kind: "primary"; height_: 32; iconName: "ornis"; iconSize: 15; text: W.t("askGo"); onClicked: band.ask() }
                OButton { visible: band.job > 0; height_: 32; text: W.t("stop"); onClicked: band.stop() }
            }
            Repeater {
                model: band.said ? band.said.items : []
                AbstractButton {
                    id: hit
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 40
                    hoverEnabled: true
                    Accessible.name: modelData.title + ", " + W.whenOf(modelData, true)
                    onClicked: band.opened(modelData, hit)
                    background: Rectangle { radius: 8; color: hit.hovered ? band.c.hover : band.c.card; border.width: hit.visualFocus ? 2 : 0; border.color: band.c.saffron }
                    contentItem: RowLayout {
                        spacing: 9
                        Rectangle { Layout.leftMargin: 12; implicitWidth: 9; implicitHeight: 9; radius: 3; color: Colors.display(hit.modelData.ownColor || hit.modelData.color, theme.dark) }
                        Txt { Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: Font.Medium; text: hit.modelData.title || W.t("untitled") }
                        Txt { Layout.rightMargin: 12; font.pixelSize: 13; color: band.c.muted; text: W.whenOf(hit.modelData, true) }
                    }
                }
            }
        }
    }
}
