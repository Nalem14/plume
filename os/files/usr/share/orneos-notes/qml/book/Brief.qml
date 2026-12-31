// A card of the world, beside the text: what the text says of it, what the writer knows.
import QtQuick
import "../components"

Column {
    id: brief
    property string card
    property var d: ({})
    spacing: 10
    function read() { d = card ? books.fiche(card) : {} }
    onCardChanged: read()
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { brief.read() } }
    Say { width: parent.width; text: brief.d.name || ""; size: 17; font.weight: Font.Bold; wrapMode: Text.WordWrap }
    Say { visible: text !== ""; width: parent.width; text: brief.d.role || ""; size: 14; muted: true; wrapMode: Text.WordWrap }
    Column {
        visible: (brief.d.facts || []).length > 0
        width: parent.width; spacing: 4
        Say { text: books.t.textSays; size: 13; font.weight: Font.DemiBold; muted: true }
        Repeater { model: brief.d.facts || []; Item { id: fact; required property var modelData; width: brief.width; height: Math.max(24, line.implicitHeight); Say { id: line; width: parent.width - at.width - 8; text: fact.modelData.text; size: 14; wrapMode: Text.WordWrap } Source { id: at; anchors.right: parent.right; of: fact.modelData.source } } }
    }
    Repeater { model: (brief.d.fields || []).filter(f => f.value); Column { id: f; required property var modelData; width: brief.width; spacing: 1; Say { text: f.modelData.label; size: 13; font.weight: Font.DemiBold; muted: true } Say { width: parent.width; text: f.modelData.value; size: 14; wrapMode: Text.WordWrap } } }
    Repeater { model: brief.d.ties || []; Say { required property var modelData; width: brief.width; text: modelData.other + (modelData.text ? ", " + modelData.text : ""); size: 14; wrapMode: Text.WordWrap } }
    Say { visible: text !== ""; width: parent.width; text: brief.d.notes || ""; size: 14; muted: true; wrapMode: Text.WordWrap }
    OButton { text: books.t.open; iconName: "openExternal"; iconSize: 14; onClicked: book.fiche(brief.card) }
}
