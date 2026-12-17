// Where an entry (or a folder) goes: the folders in the order of the tree, each under its parent, and a button
// to make one on the spot. `value` is the choice ("" for none): the list may change under it (a sync, a folder
// just made), the choice stays.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

RowLayout {
    id: picker
    property string value: ""
    property string noneText: app.t.folder_none
    property string moving: ""           // the folder being moved: neither itself nor what it holds is offered
    spacing: 4

    function inside(id) {
        for (let at = vault.folders.find(f => f.id === id), n = 0; at && n < 50; at = vault.folders.find(f => f.id === at.parent), ++n)
            if (at.id === picker.moving)
                return true
        return false
    }
    function show() {
        const now = vault.real(value)
        let at = 0
        for (let i = 0; i < box.model.length; ++i)
            if (box.model[i].value === now) at = i
        box.currentIndex = at
    }
    function closeAll() { maker.close() }
    onValueChanged: show()
    Component.onCompleted: show()

    OComboBox {
        id: box
        Layout.fillWidth: true
        model: [{ text: picker.noneText, value: "", path: picker.noneText }].concat(
                   vault.folders.filter(f => !picker.moving || !picker.inside(f.id))
                                .map(f => ({ text: " ".repeat(f.depth) + f.label, value: f.id, path: f.path })))
        displayText: currentIndex >= 0 && model[currentIndex] ? model[currentIndex].path : picker.noneText
        onModelChanged: Qt.callLater(picker.show)
        onActivated: index => picker.value = model[index].value
        Accessible.name: app.t.folder
    }
    OButton {
        kind: "quiet"; implicitWidth: 34; iconName: "folderPlus"; tip: app.t.folder_new
        onClicked: maker.create("folder", "")
    }
    GroupDialog { id: maker; onMade: id => picker.value = id }
}
