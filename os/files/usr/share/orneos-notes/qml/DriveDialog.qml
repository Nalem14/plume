// « Fichier du Drive »: the files of the account, by folder or by name, several at once, kept from one folder to the next; a copy
// of each goes beside the note, or a link to it in the text (notes_core/drive.py). The same dialog as Meet's « + » (qml/PickerDialogs.qml).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    objectName: "driveDialog"
    readonly property var at: drive.at
    property string key
    property var chosen: []                 // paths, in the order chosen
    width: Math.min(560, parent ? parent.width - 48 : 560)
    title: app.t.drive_file
    tint: c.famOrganize

    readonly property bool heavy: at.busy || chosen.some(p => big.indexOf(p) >= 0)      // one too large to be copied: a link only
    property var big: []
    function link() { if (chosen.length) drive.link(key, chosen) }
    function start(k) { key = k; chosen = []; big = []; find.text = ""; drive.browse(at.path); open() }
    onOpened: find.forceActiveFocus()
    onClosed: drive.cancel()
    function take(f) {
        if (f.dir) { find.text = ""; later.stop(); drive.browse(f.path) }
        else {
            if (f.big && big.indexOf(f.path) < 0) big = big.concat([f.path])
            chosen = chosen.includes(f.path) ? chosen.filter(p => p !== f.path) : chosen.concat([f.path])
        }
    }
    function up() { drive.browse(at.path.replace(/\/[^\/]+$/, "") || "/") }
    function go() { if (heavy) link(); else if (chosen.length) drive.take(key, chosen) }

    OTextField {
        id: find
        objectName: "driveSearch"
        Layout.fillWidth: true
        iconName: "search"
        placeholderText: app.t.drive_search
        onTextEdited: later.restart()
        onAccepted: { later.stop(); drive.search(text) }
        Keys.onDownPressed: { files.currentIndex = Math.max(0, files.currentIndex); files.forceActiveFocus() }
        Timer { id: later; interval: 300; onTriggered: if (dialog.visible) drive.search(find.text) }
    }
    RowLayout {
        Layout.fillWidth: true
        visible: !dialog.at.words
        spacing: 8
        OButton { objectName: "driveUp"; kind: "quiet"; height_: 32; implicitWidth: 34; iconName: "chevronUp"; tip: app.t.drive_up; enabled: dialog.at.path !== "/"; onClicked: dialog.up() }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: dialog.at.path === "/" ? "Drive" : "Drive" + dialog.at.path.replace(/\//g, " › "); elide: Text.ElideLeft; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
    }
    ListView {
        id: files
        objectName: "driveList"
        Layout.fillWidth: true
        Layout.preferredHeight: 320
        clip: true
        enabled: !dialog.at.busy
        opacity: enabled ? 1 : 0.5
        model: dialog.at.list
        currentIndex: -1
        keyNavigationEnabled: true
        boundsBehavior: Flickable.StopAtBounds
        ListScrollBar { list: files }
        Keys.onPressed: e => {
            const f = dialog.at.list[currentIndex], enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter
            if (f && (e.key === Qt.Key_Space || enter && (f.dir || !dialog.chosen.length))) { dialog.take(f); e.accepted = true }
            else if (enter) { dialog.go(); e.accepted = true }
            else if (e.key === Qt.Key_Backspace && dialog.at.path !== "/" && !dialog.at.words) { dialog.up(); e.accepted = true }
        }
        delegate: AbstractButton {
            id: row
            required property var modelData
            required property int index
            readonly property bool on: dialog.chosen.includes(modelData.path)
            readonly property bool lit: ListView.isCurrentItem && ListView.view.activeFocus
            width: ListView.view.width
            implicitHeight: 48
            hoverEnabled: true
            Accessible.name: modelData.name
            Accessible.checkable: !modelData.dir
            Accessible.checked: on
            onClicked: dialog.take(modelData)
            background: Rectangle { radius: 8; color: row.on ? dialog.c.tint : row.hovered || row.lit ? dialog.c.hover : "transparent"; border.width: row.visualFocus || row.lit ? 2 : 0; border.color: dialog.c.saffron }
            contentItem: RowLayout {
                spacing: 10
                opacity: row.enabled ? 1 : 0.5
                Icon { Layout.leftMargin: 8; name: row.modelData.icon; size: 18; color: dialog.c.famOrganize }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: row.modelData.name; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
                    Text { Layout.fillWidth: true; visible: text !== ""; textFormat: Text.PlainText; text: row.modelData.big ? app.t.drive_big : row.modelData.about; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: dialog.c.muted }
                }
                Icon { Layout.rightMargin: 8; visible: row.modelData.dir; name: "chevronRight"; size: 14; color: dialog.c.muted }
                Rectangle {
                    Layout.rightMargin: 8
                    visible: !row.modelData.dir
                    implicitWidth: 18; implicitHeight: 18; radius: 5
                    color: row.on ? dialog.c.action : "transparent"
                    border.width: row.on ? 0 : 1; border.color: dialog.c.muted
                    Icon { anchors.centerIn: parent; visible: row.on; name: "check"; size: 13; color: dialog.c.actionText }
                }
            }
        }
        Column {
            anchors.centerIn: parent
            width: parent.width - 32
            spacing: 10
            visible: dialog.at.loading || !dialog.at.list.length
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted
                   text: dialog.at.loading ? app.t.drive_loading : dialog.at.problem ? app.t.drive_problem : dialog.at.words ? app.t.drive_none : app.t.drive_empty }
            OButton { anchors.horizontalCenter: parent.horizontalCenter; visible: dialog.at.problem; text: app.t.retry; onClicked: drive.browse(dialog.at.path) }
        }
    }
    footer: [
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: dialog.at.busy ? app.t.drive_busy : ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { objectName: "driveLink"; text: app.t.drive_link; tip: app.t.drive_link_tip; enabled: dialog.chosen.length > 0 && !dialog.at.busy; onClicked: dialog.link() },
        OButton { objectName: "driveInsert"; kind: "primary"; text: dialog.chosen.length > 1 ? app.t.drive_insert_n.replace("%1", dialog.chosen.length) : app.t.insert
                  enabled: dialog.chosen.length > 0 && !dialog.heavy; onClicked: dialog.go() }
    ]
}
