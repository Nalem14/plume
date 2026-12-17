// A folder or a tag, to make or to change: its name, where the folder goes, the tag's colour.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property string kind: "folder"       // folder | tag
    property string groupId              // "" for a new one
    property string parentId
    property string color
    readonly property var colors: ["#002FA7", "#2F7D6D", "#E09600", "#C8381E", "#6E5BB8", "#1A5F7A", "#7A3B6E", "#5B6B82"]
    signal made(string id)
    width: Math.min(420, parent ? parent.width - 48 : 420)
    title: kind === "tag" ? (groupId ? app.t.tag_edit : app.t.tag_new)
         : groupId ? app.t.folder_rename
         : parentId ? app.t.folder_new_in.replace("%1", (vault.folders.find(f => f.id === parentId) || { label: "" }).label) : app.t.folder_new

    function create(what, parentOf) {
        kind = what; groupId = ""; parentId = parentOf || ""
        color = colors[vault.tags.length % colors.length]
        start("")
    }
    function change(what, group) {
        kind = what; groupId = group.id; parentId = ""
        color = group.color || colors[0]
        start(group.label)
    }
    // asked from a menu, which gives the keyboard back to what had it as it closes
    onOpened: if (!name.activeFocus) { name.forceActiveFocus(); name.selectAll() }
    function start(label) {
        name.text = label
        open()
        name.forceActiveFocus()
        name.selectAll()
    }
    function accept() {
        const label = name.text.trim()
        if (!label)
            return
        close()
        if (kind === "tag") {
            if (groupId) vault.changeTag(groupId, label, color)
            else made(vault.createTag(label, color))
        } else if (groupId) vault.renameFolder(groupId, label)
        else made(vault.createFolder(label, parentId))
    }

    OTextField {
        id: name
        Layout.fillWidth: true
        placeholderText: dialog.kind === "tag" ? app.t.tag_name : app.t.folder_name
        onAccepted: dialog.accept()
    }
    Flow {
        Layout.fillWidth: true
        visible: dialog.kind === "tag"
        spacing: 8
        Repeater {
            // a colour chosen in the web app is offered too
            model: dialog.kind !== "tag" ? [] : dialog.colors.concat(dialog.groupId ? vault.tags.filter(t => t.id === dialog.groupId && dialog.colors.indexOf(t.color) < 0).map(t => t.color) : [])
            AbstractButton {
                id: swatch
                required property string modelData
                implicitWidth: 30; implicitHeight: 30
                Accessible.name: app.t.color + " " + modelData
                onClicked: dialog.color = modelData
                background: Rectangle {
                    radius: 15; color: "transparent"
                    border.width: 2; border.color: dialog.color === swatch.modelData ? theme.c.text : swatch.visualFocus ? theme.c.saffron : "transparent"
                    Rectangle { anchors.fill: parent; anchors.margins: 4; radius: 11; color: swatch.modelData }
                }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; enabled: name.text.trim() !== ""; text: dialog.groupId ? app.t.save : app.t.create; onClicked: dialog.accept() }
    ]
}
