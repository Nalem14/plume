// The side column: the app's kicker, the search, the categories as cards (SmartCard: a line glyph in the
// category's colour, the count in the data face), the folders (a tree: entries and folders drag into them), the
// tags, and at the foot the account and the settings
// (AccountBar, the same place in every app).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: side
    readonly property var c: theme.c
    readonly property var counts: vault.counts
    // the lines are kept and take new contents: made again at each sync, a press or a drag just begun would be lost
    readonly property var folderRows: vault.folders.filter(f => f.shown)
    readonly property var tagRows: vault.tags
    signal toList()
    signal settingsRequested()
    color: c.chrome

    function closeAll() { groupMenu.closeAll() }
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    function show(category) { vault.setQuery(""); search.text = ""; vault.setCategory(category) }

    component Tile: SmartCard {
        id: tile
        property string category
        property bool takes: false            // entries dropped here: starred, or to the trash
        Layout.fillWidth: true
        selected: vault.category === category && vault.query === ""
        onClicked: side.show(category)
        DropArea {
            id: tileDrop
            anchors.fill: parent
            enabled: tile.takes
            keys: ["orneos/passwords"]
            onDropped: drag => { vault.afterDrag("dropOnTile", [drag.source.dragIds, tile.category]); drag.accept() }
            Rectangle { anchors.fill: parent; visible: tileDrop.containsDrag; radius: 10; color: "transparent"; border.width: 2; border.color: side.c.accent }
        }
    }
    component Row_: AbstractButton {
        id: row
        property string category
        property string iconName
        property int count: 0
        property string kind: ""             // folder | tag
        property var item_: null
        readonly property bool active: vault.category === category && vault.query === ""
        readonly property string folderId: kind === "folder" && item_ ? item_.id : ""
        Layout.fillWidth: true
        implicitHeight: 34
        hoverEnabled: true
        Accessible.name: text
        onClicked: side.show(category)
        onActiveChanged: if (active && item_) Qt.callLater(() => side.reveal(row))
        background: Rectangle {
            radius: 7
            color: row.active ? side.c.card : (row.hovered || drop.containsDrag ? side.c.hover : "transparent")
            border.width: drop.containsDrag ? 1.5 : 0
            border.color: side.c.accent
            Band {
                visible: row.active
                anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
                radius: 1.5
                color: side.c.famTools
            }
        }
        contentItem: RowLayout {
            spacing: 8
            AbstractButton {
                visible: row.kind === "folder"
                Layout.leftMargin: 4 + Math.min(row.item_ ? row.item_.depth || 0 : 0, 6) * 14
                implicitWidth: 16; implicitHeight: 28
                enabled: !!(row.item_ && row.item_.children)
                onClicked: vault.toggleFolder(row.item_.id)
                Accessible.name: row.text
                contentItem: Item { Icon { anchors.centerIn: parent; visible: !!(row.item_ && row.item_.children); name: row.item_ && row.item_.open ? "chevronDown" : "chevronRight"; size: 13; color: side.c.muted } }
            }
            Icon { visible: row.kind !== "tag"; Layout.leftMargin: row.kind === "" ? 10 : 0; name: row.iconName; size: 18; color: row.active ? side.c.text : side.c.muted }
            Rectangle { visible: row.kind === "tag"; Layout.leftMargin: 14; Layout.rightMargin: 2; implicitWidth: 11; implicitHeight: 11; radius: 5.5; color: row.item_ && row.item_.color ? row.item_.color : "transparent" }
            Text {
                Layout.fillWidth: true
                text: row.text
                textFormat: Text.PlainText
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                font.weight: row.active ? Font.DemiBold : Font.Normal
                color: side.c.text
            }
            Icon { visible: !!(row.item_ && row.item_.favorite); name: "star"; size: 13; color: side.c.saffron }
            Rectangle {                      // made or changed here, on its way to the cloud
                visible: !!(row.item_ && row.item_.pending)
                implicitWidth: 6; implicitHeight: 6; radius: 3
                color: side.c.saffron
                ToolTip.text: app.t.pending_one
                ToolTip.visible: waits.hovered
                HoverHandler { id: waits }
            }
            Text {
                textFormat: Text.PlainText
                Layout.rightMargin: 10
                text: row.count || ""
                font.family: "JetBrains Mono"; font.pixelSize: 12
                color: side.c.muted
            }
        }
        TapHandler {
            acceptedButtons: Qt.RightButton
            enabled: row.item_ !== null
            onTapped: groupMenu.openFor(row.kind, row.item_, row, row.width - 40, row.height)
        }
        // entries dragged from the list go into the folder or take the tag; a folder dragged onto another goes inside
        DropArea {
            id: drop
            anchors.fill: parent
            enabled: row.item_ !== null
            keys: row.kind === "tag" ? ["orneos/passwords"] : ["orneos/passwords", "orneos/password-folder"]
            onEntered: drag => { if (drag.keys.indexOf("orneos/password-folder") >= 0 && !vault.canMoveFolder(drag.source.folderId, row.item_.id)) drag.accepted = false }
            onDropped: drag => {
                if (drag.keys.indexOf("orneos/password-folder") >= 0) vault.afterDrag("moveFolder", [drag.source.folderId, row.item_.id])
                else vault.afterDrag(row.kind === "tag" ? "dropOnTag" : "dropOnFolder", [drag.source.dragIds, row.item_.id])
                drag.accept()
            }
        }
        DragHandler { id: folderDrag; target: null; enabled: row.folderId !== "" }
        Drag.active: folderDrag.active
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.MoveAction
        Drag.mimeData: ({ "orneos/password-folder": row.folderId })
        Drag.keys: ["orneos/password-folder"]
        Drag.source: row
        Drag.onDragStarted: vault.dragStarted()
        Drag.onDragFinished: vault.dragEnded()
    }
    component Heading: RowLayout {
        id: heading
        property string title
        property string addTip
        property bool root: false             // a folder dropped on « Dossiers » goes back to the top level
        signal add()
        Layout.fillWidth: true
        Layout.bottomMargin: 4
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.leftMargin: 10
            text: heading.title
            font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
            font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
            color: topDrop.containsDrag ? side.c.accent : side.c.muted
            DropArea {
                id: topDrop
                anchors.fill: parent; anchors.margins: -8
                enabled: heading.root
                keys: ["orneos/password-folder"]
                onEntered: drag => { if (!vault.canMoveFolder(drag.source.folderId, "")) drag.accepted = false }
                onDropped: drag => { vault.afterDrag("moveFolder", [drag.source.folderId, ""]); drag.accept() }
            }
        }
        OButton {
            kind: "quiet"; implicitWidth: 28; height_: 28; iconSize: 16
            iconName: heading.root ? "folderPlus" : "plus"; tip: heading.addTip
            onClicked: heading.add()
        }
    }
    // the open folder or tag in sight (one just made may be far down)
    function reveal(item) {
        if (!item) return
        const y = item.mapToItem(lower, 0, 0).y
        if (y < flick.contentY) flick.contentY = Math.max(0, y - 8)
        else if (y + item.height > flick.contentY + flick.height) flick.contentY = Math.min(Math.max(0, flick.contentHeight - flick.height), y + item.height + 8 - flick.height)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        anchors.topMargin: 12
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.bottomMargin: 14
            spacing: 10
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.leftMargin: 4; Layout.topMargin: 4
                text: app.t.app_name
                elide: Text.ElideRight
                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
                color: theme.dark ? side.c.famTools : side.c.muted
            }
        }

        OTextField {
            id: search
            Layout.fillWidth: true
            Layout.bottomMargin: 14
            iconName: "search"
            placeholderText: app.t.search
            onTextChanged: vault.setQuery(text)
            Keys.onDownPressed: side.toList()
            Keys.onReturnPressed: side.toList()
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            rowSpacing: 8; columnSpacing: 8
            Tile { category: "all"; iconName: "key"; tint: side.c.famCommunicate; text: app.t.cat_all; count: side.counts.all || 0 }
            Tile { category: "codes"; iconName: "clock"; tint: side.c.ok; text: app.t.cat_codes; count: side.counts.codes || 0 }
            Tile {
                category: "security"; iconName: (side.counts.security || 0) ? "warning" : "shieldCheck"
                tint: (side.counts.breached || 0) ? side.c.danger : (side.counts.security || 0) ? side.c.saffronInk : side.c.ok
                text: app.t.cat_security; count: side.counts.security || 0
            }
            Tile {
                visible: app.prefs.show_wifi && wifi.available
                category: "wifi"; iconName: "wifi"; tint: side.c.famMedia; text: app.t.cat_wifi; count: wifi.networks.length
            }
            Tile { category: "favorites"; takes: true; iconName: "star"; tint: side.c.saffron; text: app.t.cat_favorites; count: side.counts.favorites || 0 }
            Tile { category: "trash"; takes: true; iconName: "trash"; tint: side.c.muted; text: app.t.cat_trash; count: side.counts.trash || 0 }
        }

        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.topMargin: 18
            contentHeight: lower.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            ColumnLayout {
                id: lower
                width: parent.width
                spacing: 2

                Row_ {
                    visible: (side.counts.shared || 0) > 0
                    category: "shared"; iconName: "people"; text: app.t.cat_shared; count: side.counts.shared || 0
                }

                Heading {
                    Layout.topMargin: (side.counts.shared || 0) > 0 ? 14 : 0
                    title: app.t.folders; addTip: app.t.folder_new; root: true
                    onAdd: groupMenu.create("folder", "")
                }
                Repeater {
                    model: side.folderRows.length
                    Row_ {
                        required property int index
                        readonly property var modelData: side.folderRows[index] || ({ id: "", label: "", count: 0 })
                        category: "folder:" + modelData.id
                        kind: "folder"
                        iconName: "folder"
                        text: modelData.label
                        item_: modelData
                        count: modelData.count
                        Component.onCompleted: if (active) Qt.callLater(side.reveal, this)
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: vault.folders.length === 0
                    Layout.fillWidth: true
                    Layout.leftMargin: 10; Layout.rightMargin: 10
                    text: app.t.folders_none
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: side.c.faint
                }

                Heading {
                    Layout.topMargin: 14
                    title: app.t.tags; addTip: app.t.tag_new
                    onAdd: groupMenu.create("tag", "")
                }
                Repeater {
                    model: side.tagRows.length
                    Row_ {
                        required property int index
                        readonly property var modelData: side.tagRows[index] || ({ id: "", label: "", count: 0 })
                        category: "tag:" + modelData.id
                        kind: "tag"
                        text: modelData.label
                        item_: modelData
                        count: modelData.count
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: vault.tags.length === 0
                    Layout.fillWidth: true
                    Layout.leftMargin: 10; Layout.rightMargin: 10
                    text: app.t.tags_none
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: side.c.faint
                }
                Item { implicitHeight: 8 }
            }
        }

        AccountBar {
            Layout.fillWidth: true
            Layout.topMargin: 6
            Layout.leftMargin: -4; Layout.rightMargin: -4; Layout.bottomMargin: -6
            name: app.profile.name || ""
            email: app.profile.email || ""
            initials: app.profile.initials || ""
            onSettingsRequested: side.settingsRequested()
            OMenuItem { text: app.t.open_cloud; iconName: "cloud"; onTriggered: app.openCloud("/apps/passwords/") }
            OMenuItem { text: app.t.account_security; iconName: "shield"; onTriggered: app.openAccount() }
            OMenuItem { text: app.t.reconnect; iconName: "refresh"; onTriggered: app.openConnect() }
        }
    }
    GroupMenu { id: groupMenu; anchors.fill: parent; onOpened: category => side.show(category) }
}
