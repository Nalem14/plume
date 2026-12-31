// Who sees a scene, who is there, where it is, which threads it carries: a chip for each, and « + » to choose or name another.
import QtQuick
import QtQuick.Controls
import "../components"
import "ink.js" as Ink

Column {
    id: refs
    property string label
    property string field                            // pov | who | place | threads
    property string kind: "person"
    property string scene
    property var values: []
    property bool readOnly: false
    readonly property bool one: field === "pov" || field === "place"
    spacing: 5
    function choose(item) {
        const had = values.map(v => v.key)
        chooser.ask(item, books.t.nameOr, words => {
            const list = books.find_cards(refs.kind, words).filter(c => had.indexOf(c.ref.split(" ")[0]) < 0), name = words.trim()
            const rows = list.map(c => ({ dot: c.color, text: c.name, sub: c.sub, run: () => books.addRef(refs.scene, refs.field, c.ref) }))
            if (name && !list.some(c => c.name.toLowerCase() === name.toLowerCase())) rows.push({ icon: "plus", text: books.say("createNamed", { q: name }), run: () => books.addRef(refs.scene, refs.field, books.newCard(refs.kind, name)) })
            if (!rows.length) rows.push({ head: books.t["noCard_" + refs.kind] })
            return rows
        })
    }
    Say { visible: refs.label !== ""; text: refs.label; size: 13; font.weight: Font.DemiBold; muted: true }
    Flow {
        width: refs.width
        spacing: 6
        Repeater {
            model: refs.values
            AbstractButton {
                id: chip
                required property var modelData
                implicitHeight: 28
                implicitWidth: Math.min(refs.width, words.implicitWidth + (refs.readOnly ? 20 : 40))
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: if (modelData.there) book.fiche(modelData.key)
                background: Rectangle { radius: 6; color: Ink.tint(theme, chip.modelData.color); border.width: chip.hovered || chip.visualFocus ? 1 : 0; border.color: Ink.ink(theme, chip.modelData.color) }
                contentItem: Item {
                    Say { id: words; x: 10; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, parent.width - (refs.readOnly ? 20 : 38)); elide: Text.ElideRight; text: chip.modelData.name; size: 13.5; color: Ink.ink(theme, chip.modelData.color); font.weight: Font.Medium }
                    AbstractButton {
                        visible: !refs.readOnly
                        anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                        width: 22; height: 22; hoverEnabled: true
                        Accessible.name: books.t.remove + " " + chip.modelData.name
                        onClicked: books.dropRef(refs.scene, refs.field, chip.modelData.ref)
                        contentItem: Item { Icon { anchors.centerIn: parent; name: "close"; size: 11; color: Ink.ink(theme, chip.modelData.color); opacity: parent.parent.hovered ? 1 : 0.6 } }
                    }
                }
            }
        }
        AbstractButton {
            id: add
            visible: !refs.readOnly && (!refs.one || !refs.values.length)
            implicitHeight: 28; implicitWidth: refs.values.length ? 34 : plus.implicitWidth + 20
            hoverEnabled: true
            Accessible.name: books.t.add + ", " + refs.label
            onClicked: refs.choose(add)
            background: Rectangle { radius: 6; color: theme.c.hover; border.width: add.hovered || add.visualFocus ? 1 : 0; border.color: theme.c.muted }
            contentItem: Item { Row { id: plus; anchors.centerIn: parent; spacing: 6; Icon { name: "plus"; size: 13; color: theme.c.muted; anchors.verticalCenter: parent.verticalCenter } Say { visible: !refs.values.length; text: books.t.add; size: 13.5; muted: true } } }
        }
    }
    Choose { id: chooser }
}
