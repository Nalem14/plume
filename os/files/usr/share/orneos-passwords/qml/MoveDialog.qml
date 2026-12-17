// Moving one entry, several, or a folder into another folder.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var ids: []
    property var folder: null
    title: folder ? app.t.folder_move.replace("%1", folder.label) : ids.length > 1 ? app.plural("move_many", ids.length) : app.t.move_to
    width: Math.min(440, parent ? parent.width - 48 : 440)

    function openFor(list) {
        folder = null
        ids = list
        place.value = list.length === 1 ? (vault.detail(list[0]).folder || "") : ""
        open()
    }
    function openForFolder(f) {
        ids = []
        folder = f
        place.value = vault.folders.some(x => x.id === f.parent) ? f.parent : ""
        open()
    }
    function closeAll() { place.closeAll(); close() }
    FolderPicker {
        id: place
        Layout.fillWidth: true
        moving: dialog.folder ? dialog.folder.id : ""
        noneText: dialog.folder ? app.t.folder_top : app.t.folder_none
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton {
            kind: "primary"; text: app.t.move
            onClicked: {
                if (dialog.folder) vault.moveFolder(dialog.folder.id, place.value)
                else vault.moveMany(dialog.ids, place.value)
                dialog.close()
            }
        }
    ]
}
