// The documents of the Drive that may be the one asked for: the likeliest ticked, others to look for by their name.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: dialog
    objectName: "drivePick"
    property var files: []
    property var picked: []
    property bool looking
    property bool fetching
    property string error
    property int request: 0
    signal chosen(var paths)
    title: OrnisMail.t("filesPick")
    tint: theme.c.famDocs
    width: Math.min(520, parent ? parent.width - 32 : 520)
    function choose(found, words) {
        files = (found || []).slice(0, 6); picked = files.length ? [files[0].path] : []
        error = ""; fetching = false; looking = false
        search.text = words || ""
        open()
        if (!files.length && words) look()
    }
    function look() {
        const words = search.text.trim().split(/\s+/)
        looking = true
        const mine = request = OrnisMail.wait(mailornis.findFiles(words), found => {
            if (mine !== request) return
            looking = false; files = found.slice(0, 6); picked = files.length ? [files[0].path] : []
        }, () => { looking = false })
    }
    function size(bytes) {
        return bytes >= 1048576 ? (bytes / 1048576).toLocaleString(Qt.locale(plume.locale), "f", 1) + " " + plume.t.unit_mb : Math.max(1, Math.round(bytes / 1024)) + " " + plume.t.unit_kb
    }
    function toggle(path) { picked = picked.indexOf(path) >= 0 ? picked.filter(p => p !== path) : picked.concat([path]) }
    function fetch() {
        fetching = true; error = ""
        OrnisMail.wait(mailornis.fetchFiles(picked), got => {
            fetching = false
            if (got.files.length) dialog.chosen(got.files)
            if (got.lost.length) error = plume.t.drive_fetch_failed.replace("%1", got.lost.join(", "))
            else close()
        }, () => { fetching = false })
    }
    OTextField {
        id: search
        Layout.fillWidth: true
        iconName: "search"
        placeholderText: plume.t.drive_search
        onTextEdited: typed.restart()
        onAccepted: dialog.look()
        Timer { id: typed; interval: 400; onTriggered: if (search.text.trim().length > 2) dialog.look() }
    }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        Repeater {
            model: dialog.files
            AbstractButton {
                id: file
                required property var modelData
                checked: dialog.picked.indexOf(modelData.path) >= 0
                Layout.fillWidth: true
                implicitHeight: 48
                hoverEnabled: true
                Accessible.role: Accessible.CheckBox
                Accessible.name: modelData.name
                Accessible.checked: checked
                onClicked: dialog.toggle(modelData.path)
                background: Rectangle { radius: 8; color: file.hovered ? theme.c.hover : "transparent"; border.width: file.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                contentItem: RowLayout {
                    spacing: 10
                    Rectangle {
                        Layout.leftMargin: 8
                        implicitWidth: 18; implicitHeight: 18; radius: 5
                        color: file.checked ? theme.c.action : theme.c.field
                        border.width: file.checked ? 0 : 1; border.color: theme.c.faint
                        Icon { anchors.centerIn: parent; visible: file.checked; name: "check"; size: 12; color: theme.c.actionText }
                    }
                    Icon { name: "document"; size: 19; color: theme.c.famDocs }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: file.modelData.name; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text }
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: String(file.modelData.path).replace(/\/[^\/]*$/, "") || "/"; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted }
                    }
                    Text { textFormat: Text.PlainText; Layout.rightMargin: 8; text: dialog.size(file.modelData.size || 0); font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                }
            }
        }
        Text { textFormat: Text.PlainText; visible: !dialog.files.length; text: dialog.looking ? plume.t.loading : OrnisMail.t("noteFileNone"); font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.muted }
        Text { textFormat: Text.PlainText; visible: dialog.error !== ""; Layout.fillWidth: true; wrapMode: Text.Wrap; text: dialog.error; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.danger; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("cancel"); onClicked: dialog.close() },
        OButton { objectName: "driveGo"; kind: "primary"; iconName: "clip"; enabled: dialog.picked.length > 0 && !dialog.fetching; text: dialog.fetching ? plume.t.loading : OrnisMail.t("filesAttach"); onClicked: dialog.fetch() }
    ]
}
