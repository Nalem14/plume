// « Aa »: the letters of the sheet, its paragraphs, the typography of the keys, the spelling, other eyes
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Popup {
    id: pop
    property var write
    width: 336; padding: 16; margins: 8
    background: Item { Surface { anchors.fill: parent; color: theme.c.overlay } Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.width: 1; border.color: theme.c.overlayLine } }
    component Line: RowLayout { width: parent ? parent.width : 0; spacing: 10 }
    component Name: Column { property string text; property string sub; Layout.fillWidth: true; Say { width: parent.width; text: parent.text; size: 14; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: parent.sub; size: 12.5; muted: true; wrapMode: Text.WordWrap } }
    contentItem: Column {
        spacing: 14
        Line { Name { text: books.t.font } Segments { value: books.view.font || "serif"; model: [{ value: "serif", text: "Literata", family: "Literata" }, { value: "sans", text: "Sans" }, { value: "mono", text: "Mono", family: "JetBrains Mono" }]; onPicked: v => books.setView("font", v === "serif" ? null : v) } }
        Line { Name { text: books.t.size } OButton { height_: 30; implicitWidth: 34; text: "−"; Accessible.name: books.t.smaller; enabled: pop.write.sizeAt > 0; onClicked: books.setView("size", pop.write.sizeAt - 1) } Say { text: pop.write.size; mono: true; size: 13; Layout.preferredWidth: 26; horizontalAlignment: Text.AlignHCenter } OButton { height_: 30; implicitWidth: 34; text: "+"; Accessible.name: books.t.bigger; enabled: pop.write.sizeAt < 5; onClicked: books.setView("size", pop.write.sizeAt + 1) } }
        Line { Name { text: books.t.paragraphs } Segments { value: pop.write.air ? "air" : "book"; model: [{ value: "book", text: books.t.paraBook }, { value: "air", text: books.t.paraAir }]; onPicked: v => books.setView("para", v === "book" ? null : v) } }
        Line { visible: !pop.write.ro; Name { text: books.t.typoOn; sub: books.t.typoOn_s } OSwitch { checked: books.view.typo !== "off"; Accessible.name: books.t.typoOn; onToggled: books.setView("typo", checked ? null : "off") } }
        Line { visible: !pop.write.ro; Name { text: books.t.spellOn } OSwitch { checked: books.view.spell !== "off"; Accessible.name: books.t.spellOn; onToggled: books.setView("spell", checked ? null : "off") } }
        Line { Name { text: books.t.freshEye; sub: books.t.freshEye_s } OSwitch { checked: pop.write.fresh; Accessible.name: books.t.freshEye; onToggled: pop.write.fresh = checked } }
    }
}
