// What Ornis proposes (a day in order, a week in balance): its words, then take it or leave it. Nothing is written before.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: card
    property var plan: ({})                        // {say, busy, note, some}
    property string more
    property bool lined: false
    signal no()
    signal yes()
    radius: 10; color: theme.c.card
    border.width: lined ? 1 : 0; border.color: theme.c.line
    implicitHeight: row.implicitHeight + 28
    RowLayout {
        id: row
        x: 16; y: 14; width: parent.width - 32
        spacing: 14
        Icon { Layout.alignment: Qt.AlignTop; name: "ornis-mascot"; size: 34; thinking: !!card.plan.busy }
        Column {
            Layout.fillWidth: true; Layout.alignment: Qt.AlignTop
            spacing: 6
            Text {
                width: parent.width
                textFormat: Text.StyledText
                function safe(x) { return String(x || "").replace(/&/g, "&amp;").replace(/</g, "&lt;") }
                text: safe(card.plan.say) + (card.more && card.plan.say ? " <font color='" + theme.c.muted + "'>" + safe(card.more) + "</font>" : "")
                visible: !!card.plan.say
                wrapMode: Text.Wrap; lineHeight: 1.2
                font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text
            }
            Thinking { visible: !!card.plan.busy; text: app.words[tasks.page.view === "week" ? "evenThinking" : "planThinking"] }
            Say { visible: !card.plan.busy && !!card.plan.note; width: parent.width; text: card.plan.note || ""; wrapMode: Text.Wrap; color: theme.c.muted }
        }
        RowLayout {
            Layout.alignment: Qt.AlignTop
            spacing: 8
            OButton { text: app.words.cancel; onClicked: card.no() }
            OButton { kind: "primary"; text: app.words.adopt; enabled: !!card.plan.some; onClicked: card.yes() }
        }
    }
}
