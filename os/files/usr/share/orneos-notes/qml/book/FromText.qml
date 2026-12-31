// What the text says of a character or of a place, found by Ornis: each detail is shown with its words and its scene, kept or left
import QtQuick
import QtQuick.Layouts
import "../components"

Column {
    id: tools
    property string card
    property var st: ({ can: false, state: "", found: [], said: "" })
    function read() { st = card && books.key ? books.ornis.card(card) : { can: false, state: "", found: [], said: "" } }
    visible: st.can
    spacing: 8
    onCardChanged: read()
    Component.onCompleted: read()
    Connections { target: books.ornis; function onCardChanged(key) { if (key === tools.card) tools.read() } function onChanged() { tools.read() } }
    Row { visible: tools.st.state === "busy"; spacing: 10; OrnisThinking { text: "" } Say { anchors.verticalCenter: parent.verticalCenter; text: visible ? books.say("cardReads", { n: tools.st.n }) : ""; muted: true } }
    Say { visible: tools.st.state !== "busy" && !tools.st.found.length && text !== ""; width: parent.width; text: tools.st.said; muted: tools.st.state !== "bad"; color: tools.st.state === "bad" ? theme.c.danger : theme.c.muted; wrapMode: Text.WordWrap }
    Say { visible: tools.st.found.length > 0; text: books.t.cardFound; size: 14.5; font.weight: Font.Bold }
    Repeater {
        model: tools.st.found
        RowLayout {
            id: one
            required property var modelData
            required property int index
            width: tools.width; spacing: 6
            Column { Layout.fillWidth: true; Say { width: parent.width; text: one.modelData.v; size: 14.5; wrapMode: Text.WordWrap } Say { width: parent.width; text: "« " + one.modelData.q + " »"; serif: true; size: 13; muted: true; wrapMode: Text.Wrap } }
            Source { of: one.modelData.source }
            OButton { kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "check"; iconSize: 15; tip: books.t.keep; onClicked: books.ornis.settleCard(tools.card, one.index, true) }
            OButton { kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "close"; iconSize: 11; tip: books.t.ignore; onClicked: books.ornis.settleCard(tools.card, one.index, false) }
        }
    }
    OButton { visible: tools.st.found.length > 1; height_: 30; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: books.t.cardKeepAll; onClicked: books.ornis.settleCard(tools.card, -1, true) }
    OButton { visible: tools.st.state !== "busy" && !tools.st.found.length; height_: 30; font.pixelSize: 13; iconName: "ornis"; iconSize: 14; text: books.t.cardRead; onClicked: books.ornis.readCard(tools.card) }
}
