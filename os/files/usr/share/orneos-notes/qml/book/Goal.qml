// The goal of a day, in one small window
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: goal
    title: books.t.goalDay
    width: Math.min(440, parent ? parent.width - 48 : 440)
    function start() { n.text = books.day.goal || ""; lead.text = books.goalSaid(); open(); Qt.callLater(() => { n.forceActiveFocus(); n.selectAll() }) }
    function save() { close(); books.setGoal(Number(n.text) || 0) }
    RowLayout { Layout.fillWidth: true; Say { Layout.fillWidth: true; text: books.t.wordsADay; size: 14.5; font.weight: Font.DemiBold } OTextField { id: n; Layout.preferredWidth: 120; horizontalAlignment: Text.AlignRight; validator: IntValidator { bottom: 0; top: 20000 } inputMethodHints: Qt.ImhDigitsOnly; Accessible.name: books.t.goalDay; onAccepted: goal.save() } }
    Flow { Layout.fillWidth: true; spacing: 6; Repeater { model: [250, 500, 1000, 1667]; OButton { required property int modelData; kind: Number(n.text) === modelData ? "accent" : "secondary"; height_: 30; font.pixelSize: 13; text: books.nb(modelData); onClicked: n.text = modelData } } OButton { kind: Number(n.text) ? "secondary" : "accent"; height_: 30; font.pixelSize: 13; text: books.t.goalNone; onClicked: n.text = "" } }
    Say { id: lead; Layout.fillWidth: true; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: goal.close() }, OButton { kind: "primary"; text: books.t.save; onClicked: goal.save() }]
}
