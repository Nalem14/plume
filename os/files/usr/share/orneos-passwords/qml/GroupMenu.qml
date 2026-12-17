// The right click on a folder or a tag, the same in the side column and in the list, with its dialogs.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: root
    property var g: ({})                 // {id, label, kind, favorite, color, parent}
    readonly property bool folder: g.kind === "folder"
    signal opened(string category)       // a folder just made is shown

    function openFor(kind, group, item, x, y) {
        g = Object.assign({}, group, { kind: kind })
        const p = item.mapToItem(root, x, y)
        menu.x = p.x; menu.y = p.y
        menu.open()
    }
    function create(kind, parent) { dialog.create(kind, parent) }
    function closeAll() { menu.close(); dialog.close(); mover.closeAll(); question.close() }      // the app locks
    function remove() {
        const it = g
        if (it.kind === "tag") { vault.deleteTag(it.id); return }
        if (!vault.counts["folder:" + it.id]) { vault.deleteFolder(it.id, true); return }
        question.ask(app.t.folder_delete_title.replace("%1", it.label), app.plural("folder_delete_count", vault.counts["folder:" + it.id]),
                     [{ id: "cancel", text: app.t.cancel }, { id: "keep", text: app.t.folder_keep }, { id: "yes", text: app.t.folder_delete_with, kind: "danger" }],
                     choice => vault.deleteFolder(it.id, choice === "yes"))
    }

    OMenu {
        id: menu
        OMenuItem { visible: root.folder; text: app.t.folder_new_inside; iconName: "folderPlus"; onTriggered: dialog.create("folder", root.g.id) }
        OMenuItem { text: root.folder ? app.t.folder_rename : app.t.tag_edit; iconName: "edit"; onTriggered: dialog.change(root.g.kind, root.g) }
        OMenuItem { visible: root.folder; text: app.t.move_to; iconName: "move"; onTriggered: mover.openForFolder(root.g) }
        OMenuItem {
            text: root.g.favorite ? app.t.favorite_remove : app.t.favorite_add; iconName: "star"
            onTriggered: root.folder ? vault.favoriteFolder(root.g.id, !root.g.favorite) : vault.favoriteTag(root.g.id, !root.g.favorite)
        }
        OMenuItem { text: root.folder ? app.t.folder_delete : app.t.tag_delete; iconName: "trash"; danger: true; onTriggered: root.remove() }
    }
    GroupDialog { id: dialog; onMade: id => { if (id) root.opened(kind + ":" + id) } }
    MoveDialog { id: mover }
    ChoiceDialog { id: question }
}
