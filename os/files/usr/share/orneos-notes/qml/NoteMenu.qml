// What can be done with a note, or with the several chosen: the same menu on a card of the home and on a line of the list.
import QtQuick
import QtQuick.Controls
import "components"
import "palette.js" as Palette

OMenu {
    id: rowMenu
    property var row: ({})
    property var chosen: []
    readonly property bool many: chosen.length > 1 && chosen.indexOf(row.key) >= 0
    readonly property var keys: many ? chosen : [row.key]
    readonly property var tones: theme.dark ? Palette.dark.lines : Palette.light.lines
    readonly property string now: row.key ? desk.look(row.key).color : ""
    signal opened_(string key)
    signal deleteRequested(var keys)
    signal moveRequested(var keys)
    signal tasksRequested(string key)
    signal shareRequested(string key)
    signal cleared()

    OMenuItem { visible: !rowMenu.row.trashed; text: rowMenu.row.pinned ? app.t.unpin : app.t.pin; iconName: "pushpin"; onTriggered: rowMenu.many ? notes.pinMany(rowMenu.keys, !rowMenu.row.pinned) : notes.togglePin(rowMenu.row.key) }
    // the colours of a card
    Row {
        id: tones_
        visible: !rowMenu.row.trashed
        height: visible ? 40 : 0
        leftPadding: 8
        spacing: 2
        Accessible.role: Accessible.Grouping
        Accessible.name: app.t.note_color
        Repeater {
            model: ["", "klein", "vdg", "safran", "teal", "prune"]
            AbstractButton {
                id: tone
                required property string modelData
                width: 34; height: 40
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                Accessible.name: app.t["c_" + (modelData || "none")]
                ToolTip.text: Accessible.name; ToolTip.visible: hovered; ToolTip.delay: 450
                onClicked: { desk.setLook(rowMenu.keys, { color: modelData }); rowMenu.done() }
                Rectangle {
                    anchors.centerIn: parent
                    width: 22; height: 22; radius: 11
                    color: tone.modelData ? rowMenu.tones[tone.modelData] : "transparent"
                    border.width: tone.modelData ? 0 : 1.5; border.color: rowMenu.c.faint
                    Rectangle { visible: !tone.modelData; anchors.centerIn: parent; width: 18; height: 1.5; rotation: -45; color: rowMenu.c.faint }
                    Rectangle {
                        anchors.centerIn: parent
                        width: 28; height: 28; radius: 14; color: "transparent"
                        border.width: 2; border.color: rowMenu.c.saffron
                        visible: tone.modelData === rowMenu.now || tone.hovered
                        opacity: tone.modelData === rowMenu.now ? 1 : 0.4
                    }
                }
            }
        }
    }
    OMenuItem { visible: books.enabled && !rowMenu.many && !rowMenu.row.trashed && !rowMenu.row.readonly && !!rowMenu.row.key && !books.placeOf(rowMenu.row.key).book; text: books.t.inBook; iconName: "books"; onTriggered: win.putInBook(rowMenu.row.key, rowMenu.parent) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.row.readonly; text: app.t.move_to + "…"; iconName: "move"; onTriggered: rowMenu.moveRequested(rowMenu.keys) }
    OMenuItem { visible: !rowMenu.row.trashed; text: app.t.tag_add; iconName: "hash"; enabled: !rowMenu.row.readonly || rowMenu.many; onTriggered: win.tagNotes(rowMenu.keys) }
    OMenuItem { visible: !rowMenu.row.trashed && rowMenu.many; text: app.t.merge_notes; iconName: "note"; enabled: rowMenu.many && desk.canMerge(rowMenu.keys); onTriggered: { win.mergeNotes(rowMenu.keys); rowMenu.cleared() } }
    OMenuItem { visible: !rowMenu.row.trashed && rowMenu.many; text: app.t.sum_notes; iconName: "ornis"; enabled: notes.online; onTriggered: { win.sumNotes(rowMenu.keys); rowMenu.cleared() } }
    OMenuItem { visible: !rowMenu.row.trashed && rowMenu.many; text: app.t.export_many; iconName: "export"; onTriggered: win.exportNotes(rowMenu.keys, "") }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.duplicate; iconName: "duplicate"; onTriggered: rowMenu.opened_(notes.duplicate(rowMenu.row.key)) }
    OMenuItem { visible: !rowMenu.row.trashed; text: app.t.link_copy; iconName: "link"; onTriggered: notes.copyLinks(rowMenu.keys) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many && (!rowMenu.row.readonly || rowMenu.row.sharedKind === "in"); text: app.t.share_people; iconName: "people"; enabled: notes.online; onTriggered: rowMenu.shareRequested(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.share_link; iconName: "link"; enabled: notes.online; onTriggered: notes.shareLink(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.send_meet; iconName: "chat"; enabled: notes.online; onTriggered: win.sendNote(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.share_mail; iconName: "mail"; onTriggered: notes.mail(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.share_tasks; iconName: "bell"; onTriggered: rowMenu.tasksRequested(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.details; iconName: "info"; onTriggered: win.showDetails(rowMenu.row.key) }
    OMenuItem { visible: !rowMenu.row.trashed && !rowMenu.many; text: app.t.open_cloud; iconName: "cloud"; onTriggered: notes.openInCloud(rowMenu.row.key) }
    OMenuItem { visible: !!rowMenu.row.trashed; text: app.t.restore + (rowMenu.many ? " (" + rowMenu.chosen.length + ")" : ""); iconName: "restore"; onTriggered: { notes.restore(rowMenu.keys); rowMenu.cleared() } }
    OMenuItem {
        visible: !rowMenu.row.readonly || !!rowMenu.row.trashed
        text: (rowMenu.row.trashed ? app.t.delete_forever : app.t.delete_note) + (rowMenu.many ? " (" + rowMenu.chosen.length + ")" : "")
        iconName: "trash"
        onTriggered: rowMenu.deleteRequested(rowMenu.keys)
    }
}
