// A folder of the Drive to choose: one goes in and out of them, a new one can be made where one is.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: pick
    objectName: "driveFolder"
    property string path: "/"
    property var folders: []
    property bool looking
    property bool lost
    property bool writable
    property bool naming
    property int request: 0
    signal chosen(string path)
    title: OrnisMail.t("saveToFilesTitle")
    tint: theme.c.famDocs
    width: Math.min(480, parent ? parent.width - 32 : 480)
    function choose(from) { open(); go(from || "/") }
    function go(to) {
        path = to; looking = true; lost = false; naming = false; folders = []
        const mine = request = OrnisMail.wait(mailornis.around.folders(to), r => {
            if (mine !== request) return
            looking = false
            // the folder is gone: the one above
            if (r.gone && to !== "/") { go(to.replace(/\/[^\/]*$/, "") || "/"); return }
            lost = !r.ok; folders = r.folders || []; writable = r.writable
        }, () => {})
    }
    function make() {
        const name = field.text.trim()
        if (!name) return
        looking = true
        OrnisMail.wait(mailornis.around.newFolder(path, name), r => { looking = false; if (r.ok) go(r.path); else plume.toast(plume.t.drive_folder_failed) }, () => {})
    }
    onClosed: { OrnisMail.cancel(request); request = 0 }

    RowLayout {
        Layout.fillWidth: true
        spacing: 6
        OButton { objectName: "folderUp"; kind: "quiet"; height_: 32; implicitWidth: 32; iconName: "chevronLeft"; tip: plume.t.drive_folder_up; enabled: pick.path !== "/"; onClicked: pick.go(pick.path.replace(/\/[^\/]*$/, "") || "/") }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: pick.path === "/" ? OrnisMail.t("driveRoot") : OrnisMail.t("driveRoot") + " › " + pick.path.slice(1).split("/").join(" › ")
            elide: Text.ElideLeft
            font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
            color: theme.c.text
        }
        OButton { visible: !pick.naming; kind: "quiet"; height_: 32; implicitWidth: 32; iconName: "folderPlus"; tip: plume.t.drive_folder_new; enabled: pick.writable; onClicked: { pick.naming = true; field.text = ""; field.forceActiveFocus() } }
    }
    RowLayout {
        visible: pick.naming
        Layout.fillWidth: true
        spacing: 8
        OTextField { id: field; Layout.fillWidth: true; placeholderText: plume.t.drive_folder_new; maximumLength: 120; onAccepted: pick.make() }
        OButton { text: OrnisMail.t("create"); enabled: field.text.trim() !== ""; onClicked: pick.make() }
    }
    ListView {
        id: list
        objectName: "folderList"
        Layout.fillWidth: true
        implicitHeight: 280
        clip: true
        model: pick.folders
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        delegate: AbstractButton {
            id: row
            required property string modelData
            width: ListView.view.width
            height: 40
            hoverEnabled: true
            Accessible.name: modelData
            onClicked: pick.go((pick.path === "/" ? "" : pick.path) + "/" + modelData)
            background: Rectangle { radius: 8; color: row.hovered ? theme.c.hover : "transparent"; border.width: row.visualFocus ? 2 : 0; border.color: theme.c.saffron }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 8; name: "folder"; size: 18; color: theme.c.famDocs }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: row.modelData; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text }
                Icon { Layout.rightMargin: 8; name: "chevronRight"; size: 14; color: theme.c.muted }
            }
        }
        Skeleton { anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 } visible: pick.looking; lead: false; rows: 4; rowHeight: 40 }
        Text {
            textFormat: Text.PlainText
            anchors.centerIn: parent
            width: parent.width - 32
            visible: !pick.looking && !pick.folders.length && !pick.lost
            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            text: plume.t.drive_folder_empty
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: theme.c.muted
        }
        OrnisProblem { anchors { left: parent.left; right: parent.right; top: parent.top } visible: pick.lost; problem: pick.lost ? { kind: "offline", when: "" } : null; closable: false; onRetry: pick.go(pick.path) }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("cancel"); onClicked: pick.close() },
        OButton { objectName: "folderChosen"; kind: "primary"; iconName: "check"; text: plume.t.drive_folder_this; enabled: pick.writable && !pick.looking; onClicked: { const p = pick.path; pick.close(); pick.chosen(p) } }
    ]
}
