// The left column: search, the tiles, the lists (dragged to be ordered), the smart lists, who tasks are given to, the tags, the
// trash; then the timer that runs, the state of the sync, the account and the settings. Everything here takes a dragged task.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "components/keys.js" as KeyNames
import "look.js" as Look

Rectangle {
    id: side
    readonly property var s: tasks.side
    readonly property bool compact: height < 640
    property string aboveList: ""            // a list dragged: beside which one it would go
    property bool below: false
    color: theme.c.bg

    function folded(k) { return (s.folded || []).indexOf(k) >= 0 }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 16; Layout.rightMargin: 10; Layout.topMargin: 14
            spacing: 10
            Rectangle {
                implicitWidth: 34; implicitHeight: 34; radius: 8; color: theme.c.saffronTint
                Icon { anchors.centerIn: parent; name: "checklist"; size: 19; color: theme.c.famOrganize }
            }
            Say { Layout.fillWidth: true; text: app.words.app; font.pixelSize: 21; font.weight: Font.DemiBold; font.letterSpacing: -0.4 }
            IconBtn { visible: ornis.usable; iconName: "ornis"; iconSize: 21; tone: theme.c.action; tip: app.words.addOrnis; onClicked: tasks.act("askOrnis", ["text"]) }
            IconBtn { visible: win.narrow; iconName: "close"; tip: app.words.close; onClicked: win.drawer = false }
        }
        AbstractButton {
            id: find
            Layout.fillWidth: true
            Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.topMargin: 12
            implicitHeight: 38
            hoverEnabled: true
            focusPolicy: Qt.TabFocus
            Accessible.name: app.words.search
            onClicked: win.openPalette("")
            background: Rectangle { radius: 6; color: theme.c.card; border.width: find.visualFocus ? 2 : 1; border.color: find.visualFocus ? theme.c.saffron : find.hovered ? theme.c.accentLine : theme.c.line }
            contentItem: RowLayout {
                spacing: 9
                Icon { Layout.leftMargin: 10; name: "search"; size: 17; color: theme.c.muted }
                Say { Layout.fillWidth: true; text: app.words.search; color: theme.c.muted }
                Rectangle {
                    Layout.rightMargin: 8
                    implicitWidth: keyText.implicitWidth + 12; implicitHeight: 21; radius: 4; color: theme.c.card; border.width: 1; border.color: theme.c.line
                    Say { id: keyText; anchors.centerIn: parent; text: KeyNames.keys(win.viewKeys ? "Ctrl+K" : "Ctrl+F"); font.family: "JetBrains Mono"; font.pixelSize: 11; color: theme.c.muted }
                }
            }
        }
        Flickable {
            id: flick
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.topMargin: 10
            contentHeight: col.height + 12
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: flick.contentHeight > flick.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
            Column {
                id: col
                x: 12; y: 2; width: flick.width - 24
                Grid {
                    width: parent.width
                    columns: 2; columnSpacing: 8; rowSpacing: 8
                    Repeater {
                        model: side.s.tiles || []
                        AbstractButton {
                            id: tile
                            required property var modelData
                            readonly property color tint: theme.c[modelData.tint === "saffron" ? "famOrganize" : modelData.tint] || theme.c.action
                            width: (col.width - 8) / 2; height: 62
                            hoverEnabled: true
                            focusPolicy: Qt.TabFocus
                            objectName: "tile:" + modelData.v
                            Accessible.name: modelData.name + " " + modelData.n
                            onClicked: win.go({ v: modelData.v })
                            background: Item {
                                RectangularShadow { anchors.fill: tileFace; radius: 8; blur: tile.hovered ? 14 : 4; offset.y: tile.hovered ? 5 : 1; color: theme.c.elev; opacity: 0.7 }
                                Rectangle {
                                    id: tileFace
                                    anchors.fill: parent; radius: 8
                                    color: tileDrop.lit ? theme.c.tint : tile.modelData.on ? (tile.modelData.tint === "saffron" ? theme.c.saffronTint : Look.mix(tile.tint, theme.c.card, theme.dark ? 0.2 : 0.11)) : theme.c.card
                                    border.width: tile.modelData.on || tileDrop.lit || tile.visualFocus ? 2 : 1
                                    border.color: tile.visualFocus ? theme.c.saffron : tileDrop.lit ? theme.c.action : tile.modelData.on ? tile.tint : theme.c.line
                                }
                            }
                            contentItem: Item {
                                Icon { x: 11; y: 9; visible: tile.modelData.icon !== ""; name: tile.modelData.icon; size: 21; color: tile.tint }
                                DayRing { x: 10; y: 8; width: 22; height: 22; visible: tile.modelData.icon === ""; n: side.s.ring ? side.s.ring.n : 0; k: side.s.ring ? side.s.ring.k : 0; lineWidth: 3 }
                                Say { anchors.right: parent.right; anchors.rightMargin: 11; y: 9; text: tile.modelData.n; font.family: "JetBrains Mono"; font.pixelSize: 17; font.weight: Font.DemiBold }
                                Say { x: 11; y: 36; width: parent.width - 20; text: tile.modelData.name; font.pixelSize: 13; font.weight: Font.DemiBold }
                            }
                            DropSpot { id: tileDrop; anchors.fill: parent; target: tile.modelData.drop === "day" ? "day:" + win.today() : tile.modelData.drop }
                        }
                    }
                }
                Item { width: 1; height: 8 }
                Nav { visible: (side.s.mail || 0) > 0; iconName: "mail"; text: app.words.mailToDo; n: side.s.mail || 0; on: tasks.page.view === "mail"; onClicked: win.go({ v: "mail" }) }
                Nav { iconName: "history"; text: app.words.review; n: side.s.stale || 0; on: tasks.page.view === "review"; onClicked: win.go({ v: "review" }) }

                Head { k: "lists"; text: app.words.lists; tip: app.words.newList; onAdded: tasks.act("newList", []) }
                Repeater {
                    model: side.folded("lists") ? [] : side.s.lists || []
                    Nav {
                        id: listRow
                        required property var modelData
                        objectName: "list:" + modelData.name
                        dot: modelData.color
                        text: modelData.board ? app.say("kanbanName", { n: modelData.name }) : modelData.name
                        n: modelData.n; on: modelData.on
                        faces: modelData.faces
                        marks: (modelData["public"] ? ["globe"] : []).concat(modelData.readonly && !modelData.board ? ["lock"] : [], modelData.board ? ["kanban"] : [])
                        target: modelData.readonly ? "" : "list:" + modelData.href
                        lineAbove: side.aboveList === modelData.href && !side.below
                        lineBelow: side.aboveList === modelData.href && side.below
                        opacity: listDrag.active ? 0.4 : 1
                        onClicked: win.go({ v: "list", list: modelData.href })
                        onAsked: (x, y) => win.menus.show("list", [modelData.href], listRow, Qt.point(x, y))
                        DragHandler { id: listDrag; target: null; enabled: listRow.modelData.mine && !listRow.modelData.board; onActiveChanged: if (active) win.prepareChip(listRow.modelData.name) }
                        Drag.active: listDrag.active
                        Drag.dragType: Drag.Automatic
                        Drag.supportedActions: Qt.MoveAction
                        Drag.imageSource: win.dragImage
                        Drag.mimeData: ({ "orneos/list": modelData.href })
                        Drag.onDragStarted: tasks.dragStarted()
                        Drag.onDragFinished: { side.aboveList = ""; tasks.dragEnded() }
                        DropArea {
                            anchors.fill: parent
                            keys: ["orneos/list"]
                            enabled: listRow.modelData.mine && !listRow.modelData.board
                            onPositionChanged: drag => { side.aboveList = listRow.modelData.href; side.below = drag.y > height / 2 }
                            onExited: if (side.aboveList === listRow.modelData.href) side.aboveList = ""
                            onDropped: drop => { side.aboveList = ""; drop.accept(); tasks.afterDrag("dropList", [String(drop.getDataAsString("orneos/list")), listRow.modelData.href, side.below]) }
                        }
                    }
                }

                Head { k: "smart"; text: app.words.smartLists; tip: app.words.newSmart; onAdded: tasks.act("newSmart", []) }
                Repeater {
                    model: side.folded("smart") ? [] : side.s.smart || []
                    Nav {
                        id: smartRow
                        required property var modelData
                        iconName: "sort"; iconTone: modelData.color ? Look.ink(modelData.color, theme.c) : theme.c.muted
                        text: modelData.name; n: modelData.n; on: modelData.on
                        onClicked: win.go({ v: "smart", smart: modelData.id })
                        onAsked: (x, y) => win.menus.show("smart", [modelData.id], smartRow, Qt.point(x, y))
                    }
                }
                Repeater {
                    model: side.folded("smart") ? [] : side.s.people || []
                    Nav { required property var modelData; who: modelData; text: modelData.title; n: modelData.n; on: modelData.on; onClicked: win.go({ v: "who", who: modelData.id }) }
                }

                Head { visible: (side.s.tags || []).length > 0; k: "tags"; text: app.words.tags }
                Flow {
                    visible: !side.folded("tags") && (side.s.tags || []).length > 0
                    x: 6; width: parent.width - 12; spacing: 6
                    topPadding: 4; bottomPadding: 8
                    Repeater {
                        model: side.s.tags || []
                        Chip {
                            required property var modelData
                            implicitHeight: 26
                            text: "#" + modelData.tag; lit: modelData.on || tagDrop.lit; most: col.width - 14
                            onClicked: win.go({ v: "tag", tag: modelData.tag })
                            DropSpot { id: tagDrop; anchors.fill: parent; target: "tag:" + parent.modelData.tag }
                        }
                    }
                }
                Nav { iconName: "trash"; text: app.words.trash; n: side.s.trashed || 0; on: tasks.page.view === "trash"; onClicked: win.go({ v: "trash" }) }
            }
        }
        TimerBar { Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.topMargin: 4; Layout.bottomMargin: 8; visible: shown && !win.narrow }
        AbstractButton {
            id: status
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.bottomMargin: 2
            implicitHeight: 30
            hoverEnabled: true
            focusPolicy: Qt.TabFocus
            Accessible.name: words.text
            onClicked: tasks.refresh()
            background: Rectangle { radius: 6; color: status.hovered ? theme.c.hover : "transparent"; border.width: status.visualFocus ? 2 : 0; border.color: theme.c.saffron }
            contentItem: RowLayout {
                spacing: 8
                Rectangle {
                    Layout.leftMargin: 8
                    implicitWidth: 8; implicitHeight: 8; radius: 4
                    color: tasks.online ? theme.c.ok : theme.c.saffron
                    SequentialAnimation on opacity {
                        running: tasks.syncing && win.shown; loops: Animation.Infinite; alwaysRunToEnd: true
                        NumberAnimation { to: 0.3; duration: 450 }
                        NumberAnimation { to: 1; duration: 450 }
                    }
                }
                Say {
                    id: words
                    Layout.fillWidth: true
                    text: status.hovered && tasks.online ? app.words.syncNow : !tasks.online ? (tasks.pending > 0 ? app.count("offlineWait", tasks.pending) : app.words.offline) : tasks.syncing ? app.words.syncing : app.words.upToDate
                    font.pixelSize: 13; color: theme.c.muted
                }
            }
        }
        AccountBar {
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10
            name: app.profile.name || ""; email: app.profile.email || ""; initials: app.profile.initials || ""
            onSettingsRequested: win.go({ v: "settings" })
            OMenuItem { text: app.words.importTitle; iconName: "import"; onTriggered: tasks.act("import", []) }
            OMenuItem { text: app.words.shortcuts; iconName: "info"; onTriggered: tasks.act("showKeys", []) }
            OMenuItem { text: app.t.open_cloud; iconName: "openExternal"; onTriggered: app.openCloud("") }
        }
    }
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: theme.c.line }

    component Head: RowLayout {
        id: head
        property string k
        property string text
        property string tip
        signal added()
        width: parent ? parent.width : 0
        height: 40
        spacing: 2
        AbstractButton {
            id: fold
            Layout.fillWidth: true; Layout.leftMargin: 10; Layout.topMargin: 10
            hoverEnabled: true
            focusPolicy: Qt.TabFocus
            Accessible.name: head.text
            onClicked: tasks.act("fold", [head.k])
            background: null
            contentItem: Row {
                spacing: 4
                Say { text: head.text; font.pixelSize: 13; font.weight: Font.DemiBold; color: theme.c.muted }
                Icon { anchors.verticalCenter: parent.verticalCenter; visible: fold.hovered || fold.visualFocus || side.folded(head.k); name: side.folded(head.k) ? "chevronRight" : "chevronDown"; size: 13; color: theme.c.muted }
            }
        }
        IconBtn { visible: head.tip !== ""; Layout.topMargin: 10; size: 26; iconSize: 16; iconName: "plus"; tip: head.tip; onClicked: head.added() }
    }
    component Nav: AbstractButton {
        id: nav
        property string iconName
        property color iconTone: on ? theme.c.famOrganize : theme.c.muted
        property string dot
        property var who: null
        property var faces: []
        property var marks: []
        property int n: 0
        property bool on: false
        property string target
        property bool lineAbove: false
        property bool lineBelow: false
        signal asked(real x, real y)
        width: parent ? parent.width : 0
        height: 36
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        Accessible.name: text + (n ? " " + n : "")
        background: Item {
            RectangularShadow { visible: nav.on; anchors.fill: navFace; radius: 6; blur: 10; offset.y: 3; color: theme.c.elev }
            Rectangle {
                id: navFace
                anchors.fill: parent; radius: 6
                color: navDrop.lit ? theme.c.tint : nav.on ? theme.c.card : nav.hovered ? Qt.alpha(theme.c.text, 0.05) : "transparent"
                border.width: navDrop.lit || nav.visualFocus ? 2 : 0
                border.color: nav.visualFocus ? theme.c.saffron : theme.c.action
            }
            Rectangle { visible: nav.lineAbove || nav.lineBelow; x: 6; y: nav.lineBelow ? parent.height - 1 : -1; width: parent.width - 12; height: 2; radius: 1; color: theme.c.action }
        }
        contentItem: RowLayout {
            spacing: 10
            Item {
                Layout.leftMargin: 9
                implicitWidth: 19; implicitHeight: 21
                Icon { anchors.centerIn: parent; visible: nav.iconName !== ""; name: nav.iconName; size: 18; color: nav.iconTone }
                Rectangle { anchors.centerIn: parent; visible: nav.dot !== ""; width: 11; height: 11; radius: 3; color: visible ? Look.ink(nav.dot, theme.c) : "transparent" }
                Avatar { anchors.centerIn: parent; visible: !!nav.who; who: nav.who || ({}); size: 21; named: false }
            }
            Say { Layout.fillWidth: true; text: nav.text; font.weight: nav.on ? Font.DemiBold : Font.Medium }
            Row {
                visible: nav.faces.length > 0
                spacing: 3
                Repeater { model: nav.faces.slice(0, 3); Avatar { required property var modelData; who: modelData; size: 21 } }
            }
            Repeater { model: nav.marks; Icon { required property var modelData; name: modelData; size: 15; color: theme.c.muted } }
            Say { visible: nav.n > 0; Layout.rightMargin: 10; text: nav.n; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
            Item { visible: nav.n <= 0; implicitWidth: 6; implicitHeight: 1 }
        }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: mouse => nav.asked(mouse.x, mouse.y) }
        DropSpot { id: navDrop; anchors.fill: parent; target: nav.target }
    }
}
