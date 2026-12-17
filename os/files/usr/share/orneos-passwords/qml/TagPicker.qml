// The tags of an entry: each one leaves with a click, « + » adds one or makes it. `value` holds their ids; with
// `live`, nothing is kept here: added(id) and removed(id) say what to do at once.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Flow {
    id: picker
    property var value: []
    property bool live: false
    property bool editable: true
    signal added(string id)
    signal removed(string id)
    signal opened(string id)
    readonly property var ids: value.map(i => vault.real(i))
    spacing: 6

    function closeAll() { menu.close(); maker.close() }
    function add(id) {
        if (!id || ids.indexOf(vault.real(id)) >= 0) return
        if (!live) value = value.concat([id])
        added(id)
    }
    function remove(id) {
        if (!live) value = value.filter(x => vault.real(x) !== id)
        removed(id)
    }

    Repeater {
        model: vault.tags.filter(t => picker.ids.indexOf(t.id) >= 0)
        TagChip {
            required property var modelData
            tag: modelData
            removable: !picker.live
            onClicked: picker.live ? picker.opened(modelData.id) : picker.remove(modelData.id)
        }
    }
    OButton {
        id: plus
        visible: picker.editable
        kind: "quiet"; height_: 28; iconName: "tag"; iconSize: 15
        text: picker.ids.length ? "" : app.t.tag_add
        tip: picker.ids.length ? app.t.tag_add : ""
        onClicked: menu.open()
        OMenu {
            id: menu
            y: plus.height + 4
            Repeater {
                model: vault.tags
                OMenuItem {
                    required property var modelData
                    readonly property bool mine: picker.ids.indexOf(modelData.id) >= 0
                    text: modelData.label; dot: modelData.color
                    switchable: true; on: mine
                    onTriggered: mine ? picker.remove(modelData.id) : picker.add(modelData.id)
                }
            }
            Rectangle { visible: vault.tags.length > 0; width: parent.width; height: 1; color: theme.c.hairline }
            OMenuItem { text: app.t.tag_new; iconName: "plus"; onTriggered: maker.create("tag", "") }
        }
    }
    GroupDialog { id: maker; onMade: id => picker.add(id) }
}
