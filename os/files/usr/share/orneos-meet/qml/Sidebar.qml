// The side column: the app's kicker, the search, « Nouvelle conversation », four cards (the home with the
// meetings of the day, what is unread, the mentions, the favourites), then the conversations (favourites first,
// then by activity) and at the foot the account and the settings. A conversation with a call going on shows it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: side
    readonly property var c: theme.c
    readonly property var counts: meet.counts
    signal openRoom(string token)
    signal newConversation()
    signal settingsRequested()
    signal callRoom(string token, bool video)
    signal homeWanted()
    signal roomSettingsWanted(string page)
    property bool showThreads: false     // the threads followed in every conversation, in place of the conversations
    readonly property int meetingsToday: (meet.home.events || []).filter(e => app.day(e.start) === app.t.today).length
    color: c.chrome

    // ---- a group dragged in the list (DragHandler of a row): where it would land, then there ----
    property var dragging: null
    property Item menuRow: null           // the row whose menu is open (« Ranger dans… » opens beside it)
    property int dropIndex: -1
    property bool dropBefore: false
    property bool dropOnHead: false
    property point dragAt: Qt.point(0, 0)
    function dragStart(room, pos) { dragging = room; dragMove(pos) }
    function dragMove(pos) {
        dragAt = side.mapFromItem(null, pos.x, pos.y)
        const p = list.mapFromItem(null, pos.x, pos.y)
        if (p.y < 24) list.contentY = Math.max(0, list.contentY - 14)          // near an edge: the list scrolls
        else if (p.y > list.height - 24) list.contentY = Math.min(Math.max(0, list.contentHeight - list.height), list.contentY + 14)
        const i = list.indexAt(10, p.y + list.contentY)
        const item = i >= 0 ? list.itemAtIndex(i) : null
        const r = i >= 0 ? meet.rooms[i] : null
        if (!r || !item || (r.header && !(r.header === "groups" || r.header === "section" || r.header === "other"))
                || (!r.header && r.kind !== "groups")) { dropIndex = -1; return }
        dropIndex = i
        dropOnHead = !!r.header
        dropBefore = p.y + list.contentY < item.y + item.height / 2
    }
    function dragEnd() {
        const room = dragging, i = dropIndex, before = dropBefore
        dragging = null; dropIndex = -1
        if (!room || i < 0) return
        const r = meet.rooms[i]
        if (!r || r.token === room.token) return
        if (r.header === "section") meet.placeRoom(room.token, r.sectionId)
        else if (r.header) meet.placeRoom(room.token, 0)
        else if (r.sectionId) meet.putRoomAt(room.token, r.sectionId, r.token, before)
        else meet.placeRoom(room.token, 0)
    }

    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    function setSearch(text) { search.text = text; focusSearch() }
    function step(delta) {
        const rows = meet.rooms.filter(r => !r.header)
        if (!rows.length) return
        let i = rows.findIndex(r => r.token === meet.current)
        i = Math.max(0, Math.min(rows.length - 1, i + delta))
        side.openRoom(rows[i].token)
        list.positionViewAtIndex(meet.rooms.findIndex(r => r.token === rows[i].token), ListView.Contain)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        anchors.topMargin: 12
        anchors.bottomMargin: 0
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.bottomMargin: 12; Layout.topMargin: 4
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.leftMargin: 4
                text: app.t.app_name
                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
                color: side.c.famCommunicate
            }
            Text {
                textFormat: Text.PlainText
                visible: meet.state === "offline"
                text: app.t.offline
                font.pixelSize: 12; color: side.c.saffronInk
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.bottomMargin: 10
            spacing: 8
            OTextField {
                id: search
                Layout.fillWidth: true
                iconName: "search"
                placeholderText: app.t.search_conversations
                onTextChanged: meet.setQuery(text)
                Keys.onDownPressed: { list.forceActiveFocus(); if (list.currentIndex < 0 || !list.go(0)) { list.currentIndex = -1; list.go(1) } }
                Keys.onReturnPressed: { const r = meet.rooms.find(x => !x.header); if (r) side.openRoom(r.token) }
            }
            OButton {
                kind: "primary"
                iconName: "compose"
                tip: app.t.new_conversation + " (Ctrl+N)"
                onClicked: side.newConversation()
            }
        }
        GridLayout {
            Layout.fillWidth: true
            Layout.bottomMargin: 6
            columns: 2
            rowSpacing: 8; columnSpacing: 8
            SmartCard {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                tint: side.c.famCommunicate; iconName: "today"; text: app.t.home
                count: side.meetingsToday ? String(side.meetingsToday) : ""
                selected: meet.current === "" && meet.filter === "all"
                // the home and every conversation again: a filter chosen before goes
                onClicked: { side.showThreads = false; meet.setFilter("all"); search.text = ""; side.homeWanted() }
            }
            Repeater {
                model: [
                    { value: "unread", icon: "inbox", text: app.t.filter_unread, count: side.counts.unread || 0, tint: side.c.famCommunicate },
                    { value: "mentions", icon: "bell", text: app.t.filter_mentions, count: side.counts.mentions || 0, tint: side.c.saffronInk },
                    { value: "favorites", icon: "star", text: app.t.filter_favorites, count: side.counts.favorites || 0, tint: side.c.famOrganize }
                ]
                SmartCard {
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    tint: modelData.tint; iconName: modelData.icon; text: modelData.text
                    count: String(modelData.count)
                    selected: meet.filter === modelData.value
                    onClicked: { side.showThreads = false; meet.setFilter(meet.filter === modelData.value ? "all" : modelData.value) }
                }
            }
        }
        AbstractButton {
            id: threadsButton
            objectName: "threadsButton"
            Layout.fillWidth: true
            Layout.topMargin: 6
            implicitHeight: 40
            hoverEnabled: true
            Accessible.name: side.showThreads ? app.t.back_to_conversations : app.t.followed_threads
            onClicked: { side.showThreads = !side.showThreads; if (side.showThreads) meet.loadThreads() }
            background: Rectangle {
                radius: 10
                color: side.showThreads ? Qt.alpha(side.c.famCommunicate, theme.dark ? 0.18 : 0.08)
                       : threadsButton.hovered ? side.c.hover : "transparent"
            }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 10; name: side.showThreads ? "arrow" : "chat"; size: 16
                       rotation: side.showThreads ? 180 : 0; color: side.c.text }
                Text {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: side.showThreads ? app.t.back_to_conversations : app.t.followed_threads
                    font.pixelSize: 13; font.weight: Font.Medium
                    color: side.c.text
                    elide: Text.ElideRight
                }
            }
        }
        // the account's tags: a click shows only their conversations
        Flow {
            visible: meet.tags.length > 0 && !side.showThreads
            Layout.fillWidth: true
            Layout.topMargin: 6
            spacing: 6
            Repeater {
                model: meet.tags
                AbstractButton {
                    id: tagChip
                    required property var modelData
                    required property int index
                    readonly property bool on: meet.filter === "tag:" + modelData.id
                    readonly property color tone: side.c["tag" + (index % 5 + 1)]
                    implicitHeight: 28
                    implicitWidth: tagRow.implicitWidth + 18
                    hoverEnabled: true
                    Accessible.role: Accessible.CheckBox
                    Accessible.checked: on
                    Accessible.name: modelData.name
                    onClicked: meet.setFilter(on ? "all" : "tag:" + modelData.id)
                    background: Rectangle {
                        radius: 14
                        color: tagChip.on ? Qt.alpha(tagChip.tone, theme.dark ? 0.26 : 0.14) : tagChip.hovered ? side.c.hover : "transparent"
                        border.width: 1; border.color: tagChip.on ? Qt.alpha(tagChip.tone, 0.6) : side.c.line
                    }
                    contentItem: RowLayout {
                        id: tagRow
                        spacing: 6
                        Rectangle { Layout.leftMargin: 9; implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: tagChip.tone }
                        Text { textFormat: Text.PlainText; text: tagChip.modelData.name; font.pixelSize: 12; color: side.c.text }
                        Text { textFormat: Text.PlainText; Layout.rightMargin: 9; visible: tagChip.modelData.count > 0; text: tagChip.modelData.count; font.pixelSize: 11; color: side.c.faint }
                    }
                }
            }
        }
        RowLayout {
            visible: side.showThreads || meet.filter !== "all" || !meet.sectioned || search.text !== ""
            Layout.fillWidth: true
            Layout.topMargin: 10; Layout.bottomMargin: 6
            Layout.leftMargin: 6; Layout.rightMargin: 4
            Text { textFormat: Text.PlainText;
                Layout.fillWidth: true
                text: side.showThreads ? app.t.followed_threads : meet.filter === "unread" ? app.t.filter_unread : meet.filter === "mentions" ? app.t.filter_mentions
                      : meet.filter === "favorites" ? app.t.filter_favorites : meet.filter === "archived" ? app.t.filter_archived
                      : meet.filter.startsWith("tag:") ? ((meet.tags.find(t => "tag:" + t.id === meet.filter) || {}).name || app.t.conversations)
                      : app.t.conversations
                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
                color: side.c.faint
            }
            AbstractButton {
                visible: meet.filter !== "all" && !side.showThreads
                implicitHeight: 20; implicitWidth: allText.implicitWidth
                onClicked: meet.setFilter("all")
                contentItem: Text { id: allText; textFormat: Text.PlainText; text: app.t.show_all; font.pixelSize: 12; color: side.c.action }
            }
        }

        // the threads followed in every conversation: a click opens the conversation and the thread beside it
        ListView {
            id: threadList
            visible: side.showThreads
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: meet.followedThreads
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Text {
                textFormat: Text.PlainText
                visible: threadList.count === 0
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                text: app.t.no_threads
                wrapMode: Text.Wrap
                font.pixelSize: 13; color: side.c.muted
            }
            delegate: AbstractButton {
                id: trow
                required property var modelData
                readonly property bool active: meet.thread.id === modelData.id && meet.current === modelData.token
                width: ListView.view.width
                implicitHeight: 64
                hoverEnabled: true
                Accessible.name: modelData.title
                onClicked: { side.openRoom(modelData.token); meet.openThread(modelData.id, modelData.title) }
                background: Rectangle {
                    radius: 10
                    color: trow.active ? Qt.alpha(side.c.famCommunicate, theme.dark ? 0.18 : 0.08)
                           : trow.hovered ? side.c.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 10
                    Rectangle {
                        Layout.leftMargin: 10
                        implicitWidth: 40; implicitHeight: 40; radius: 20
                        color: Qt.alpha(side.c.famCommunicate, theme.dark ? 0.22 : 0.1)
                        Icon { anchors.centerIn: parent; name: "chat"; size: 18; color: side.c.famCommunicate }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.rightMargin: 14
                        spacing: 2
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: trow.modelData.title + (trow.modelData.room ? " · " + trow.modelData.room : "")
                                elide: Text.ElideRight
                                font.pixelSize: 12; color: side.c.muted
                            }
                            Rectangle {
                                visible: trow.modelData.replies > 0
                                implicitHeight: 18; implicitWidth: replies.implicitWidth + 22; radius: 9
                                color: Qt.alpha(side.c.famCommunicate, theme.dark ? 0.25 : 0.12)
                                RowLayout {
                                    anchors.centerIn: parent
                                    spacing: 3
                                    Icon { name: "reply"; size: 11; color: side.c.action }
                                    Text { id: replies; textFormat: Text.PlainText; text: trow.modelData.replies; font.pixelSize: 11; font.weight: Font.DemiBold; color: side.c.action }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: (trow.modelData.who ? trow.modelData.who + (app.lang === "fr" ? " : " : ": ") : "") + trow.modelData.text
                                elide: Text.ElideRight
                                font.pixelSize: 14; font.weight: Font.Medium; color: side.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                text: app.short(trow.modelData.activity)
                                font.family: "JetBrains Mono"; font.pixelSize: 11; color: side.c.faint
                            }
                        }
                    }
                }
            }
        }

        ListView {
            id: list
            visible: !side.showThreads
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: meet.roomsModel
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            // ↑ ↓ go from one conversation to the next, over the titles; the row they stand on shows it
            keyNavigationEnabled: false
            function go(d) {
                const rows = meet.rooms
                let i = currentIndex + d
                while (d !== 0 && i >= 0 && i < rows.length && rows[i].header) i += d
                if (i < 0 || i >= rows.length || rows[i].header) return false
                currentIndex = i
                positionViewAtIndex(i, ListView.Contain)
                return true
            }
            Keys.onDownPressed: go(1)
            Keys.onUpPressed: if (!go(-1)) search.forceActiveFocus()
            Keys.onReturnPressed: open()
            Keys.onEnterPressed: open()
            function open() { const r = meet.rooms[currentIndex]; if (r && !r.header) side.openRoom(r.token) }

            delegate: Item {
                id: cell
                required property var modelData
                required property int index
                width: ListView.view.width
                height: modelData.header ? head.height : 64
                // where a dragged group would land: a line above or below
                Rectangle {
                    z: 3
                    visible: side.dragging !== null && side.dropIndex === cell.index && !cell.modelData.header
                    x: 8; width: parent.width - 16; height: 3; radius: 1.5
                    y: side.dropBefore ? -2 : parent.height - 1
                    color: side.c.action
                }

                // ---- a title of the list: Groupes, one of the person's sections, Conversations, Bots ----
                AbstractButton {
                    id: head
                    readonly property var d: cell.modelData
                    readonly property bool plain: d.header === "other"
                    readonly property bool hint: d.header === "section" && d.empty && !d.folded
                    // folded with something unread inside: the title stands out (bold, dark, a band at its start, the count in colour)
                    readonly property bool calls: !!d.folded && (d.unread > 0 || !!d.at)
                    visible: !!d.header
                    width: cell.width
                    height: !visible ? 0 : (d.sub ? 30 : (d.first ? 34 : 44)) + (hint ? 40 : 0)
                    enabled: !plain
                    hoverEnabled: true
                    Accessible.role: Accessible.Button
                    Accessible.name: (d.label || "") + (d.folded ? " ▸" : "")
                    onClicked: meet.foldSection(d.header, d.sectionId || 0)
                    background: Item {}
                    contentItem: Item {
                        Rectangle {
                            id: headBar
                            anchors { left: parent.left; right: parent.right; leftMargin: head.d.sub ? 14 : 0 }
                            y: (head.d.sub ? 0 : (head.d.first ? 4 : 14))
                            height: 30; radius: 8
                            color: side.dropIndex === cell.index && side.dragging !== null && side.dropOnHead ? side.c.tint
                                   : head.hovered ? side.c.hover : "transparent"
                            border.width: side.dropIndex === cell.index && side.dragging !== null && side.dropOnHead ? 2 : 0
                            border.color: side.c.action
                            Rectangle { visible: head.calls; x: 0; y: 7; width: 3; height: 16; radius: 1.5; color: head.d.at ? side.c.saffron : side.c.action }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 6; anchors.rightMargin: 2
                                spacing: 6
                                Icon { visible: !head.plain; name: head.d.folded ? "expand" : "collapse"; size: 13; color: side.c.faint }
                                Item { visible: head.plain; implicitWidth: 13 }
                                Text {
                                    Layout.fillWidth: true
                                    text: head.d.label || ""
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    font.family: head.d.sub ? Qt.application.font.family : "JetBrains Mono"
                                    font.pixelSize: head.d.sub ? 12.5 : 11
                                    font.weight: head.calls || (head.d.sub && !head.plain) ? Font.Bold : Font.Medium
                                    font.capitalization: head.d.sub ? Font.MixedCase : Font.AllUppercase
                                    font.letterSpacing: head.d.sub ? 0.2 : 0.9
                                    color: head.calls ? side.c.text : head.d.sub && !head.plain ? side.c.body : side.c.faint
                                }
                                Rectangle {
                                    visible: head.calls
                                    implicitWidth: Math.max(20, foldCount.implicitWidth + 10); implicitHeight: 18; radius: 9
                                    color: head.d.at ? side.c.saffron : side.c.action
                                    Text { id: foldCount; anchors.centerIn: parent; textFormat: Text.PlainText
                                        text: head.d.at ? "@" : (head.d.unread > 99 ? "99+" : head.d.unread)
                                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Bold
                                        color: head.d.at ? side.c.saffronText : side.c.actionText }
                                }
                                OButton {
                                    visible: head.d.header === "groups" && meet.ownSections
                                    kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 26; implicitWidth: 26
                                    tip: app.t.new_section
                                    onClicked: sectionDialog.start("", 0, "")
                                }
                                OButton {
                                    id: sortButton
                                    visible: !!head.d.first
                                    kind: "quiet"; iconName: "sort"; iconSize: 14; height_: 26; implicitWidth: 26
                                    tip: app.t.list_sort
                                    onClicked: sortMenu.popupAt(sortButton, true)
                                }
                                OButton {
                                    id: secMore
                                    visible: head.d.header === "section"
                                    kind: "quiet"; iconName: "more"; iconSize: 14; height_: 26; implicitWidth: 26
                                    tip: app.t.section_options
                                    onClicked: { sectionMenu.sec = head.d; sectionMenu.popupAt(secMore, true) }
                                }
                            }
                        }
                        Text {
                            visible: head.hint
                            anchors { left: parent.left; right: parent.right; top: headBar.bottom; leftMargin: 34; rightMargin: 8; topMargin: 4 }
                            text: app.t.section_empty
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                            font.pixelSize: 12; color: side.c.faint
                        }
                    }
                }

            AbstractButton {
                id: row
                readonly property var modelData: cell.modelData
                readonly property int index: cell.index
                readonly property bool active: meet.current === modelData.token
                visible: !modelData.header
                opacity: side.dragging && side.dragging.token === modelData.token ? 0.45 : 1
                width: cell.width
                implicitHeight: 64
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: side.openRoom(modelData.token)
                background: Item {
                    Rectangle {
                        anchors.fill: parent
                        radius: 10
                        visible: !row.active
                        color: row.hovered ? side.c.hover : "transparent"
                    }
                    Rectangle {
                        anchors.fill: parent; z: 2
                        radius: 10
                        visible: list.activeFocus && list.currentIndex === row.index
                        color: "transparent"
                        border.width: 2; border.color: side.c.action
                    }
                    Surface {
                        anchors.fill: parent
                        visible: row.active
                        radius: 10
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Qt.tint(side.c.card, Qt.alpha(side.c.famCommunicate, theme.dark ? 0.14 : 0.07)) }
                            GradientStop { position: 1; color: side.c.card }
                        }
                        Band {
                            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 12; bottomMargin: 12 }
                            radius: 1.5
                            color: side.c.famCommunicate
                        }
                    }
                }
                contentItem: RowLayout {
                    spacing: 10
                    RoomAvatar {
                        Layout.leftMargin: 10
                        room: row.modelData
                        size: 40
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.rightMargin: 14         // the time and the counts: off the card's edge
                        spacing: 2
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text { textFormat: Text.PlainText;
                                Layout.fillWidth: true
                                text: row.modelData.name
                                elide: Text.ElideRight
                                font.pixelSize: 14
                                font.weight: row.modelData.unread > 0 ? Font.DemiBold : Font.Medium
                                color: side.c.text
                            }
                            Icon { visible: row.modelData.favorite; name: "star"; size: 12; color: side.c.saffron }
                            Icon { visible: row.modelData.muted; name: "bell"; size: 12; color: side.c.faint }
                            Text { textFormat: Text.PlainText;
                                text: app.short(row.modelData.activity)
                                font.family: "JetBrains Mono"; font.pixelSize: 11
                                color: row.modelData.unread > 0 ? side.c.action : side.c.faint
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Rectangle {
                                visible: row.modelData.hasCall
                                implicitWidth: callLabel.implicitWidth + 16; implicitHeight: 20; radius: 10
                                color: side.c.ok
                                Text {
                                    id: callLabel
                                    textFormat: Text.PlainText
                                    anchors.centerIn: parent
                                    text: app.t.call_ongoing
                                    font.pixelSize: 11; font.weight: Font.DemiBold
                                    color: "white"
                                }
                            }
                            Text { textFormat: Text.PlainText;
                                Layout.fillWidth: true
                                visible: row.active && meet.typing.length > 0
                                text: app.typingText(meet.typing)
                                elide: Text.ElideRight
                                font.pixelSize: 13; font.italic: true
                                color: side.c.famCommunicate
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: !(row.active && meet.typing.length > 0)
                                text: row.modelData.preview
                                elide: Text.ElideRight
                                maximumLineCount: 1
                                textFormat: Text.PlainText
                                font.pixelSize: 13
                                color: row.modelData.unread > 0 ? side.c.body : side.c.muted
                            }
                            Rectangle {
                                visible: row.modelData.unread > 0
                                implicitWidth: Math.max(20, unreadText.implicitWidth + 10); implicitHeight: 20; radius: 10
                                Layout.rightMargin: 8
                                color: row.modelData.mention || row.modelData.type === 1 ? side.c.action : side.c.hover
                                Text { textFormat: Text.PlainText;
                                    id: unreadText
                                    anchors.centerIn: parent
                                    text: row.modelData.mention && row.modelData.type !== 1 ? "@" : (row.modelData.unread > 99 ? "99+" : row.modelData.unread)
                                    font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.DemiBold
                                    color: row.modelData.mention || row.modelData.type === 1 ? side.c.actionText : side.c.text
                                }
                            }
                        }
                    }
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: { roomMenu.room = row.modelData; side.menuRow = row; roomMenu.popupAt(row) }
                }
                // a group dragged onto a section (its title, or next to one of its conversations), as on the web
                DragHandler {
                    target: null
                    enabled: row.modelData.kind === "groups" && meet.ownSections
                    dragThreshold: 10
                    onActiveChanged: active ? side.dragStart(row.modelData, centroid.scenePosition) : side.dragEnd()
                    onCentroidChanged: if (active) side.dragMove(centroid.scenePosition)
                }
            }
            }

            footer: AbstractButton {
                visible: (side.counts.archived || 0) > 0 && meet.filter !== "archived"
                width: ListView.view.width
                height: visible ? 40 : 0
                hoverEnabled: true
                onClicked: meet.setFilter("archived")
                background: Rectangle { radius: 8; color: parent.hovered ? side.c.hover : "transparent" }
                contentItem: RowLayout {
                    spacing: 10
                    Icon { Layout.leftMargin: 14; name: "archive"; size: 16; color: side.c.muted }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.filter_archived; font.pixelSize: 13; color: side.c.muted }
                    Text { textFormat: Text.PlainText; Layout.rightMargin: 12; text: side.counts.archived || 0; font.family: "JetBrains Mono"; font.pixelSize: 12; color: side.c.faint }
                }
            }

            // « 3 non lues plus bas / plus haut », as on the web (Slack, Discord): a click shows the next one
            property var hidden: ({ up: [], down: [], upAt: false, downAt: false })
            function unreadOutOfSight() {
                const rows = meet.rooms, up = [], down = []
                let upAt = false, downAt = false
                const first = indexAt(10, contentY + 20), last = indexAt(10, contentY + height - 20)
                for (let i = 0; i < rows.length; i++) {
                    const r = rows[i]
                    if (r.header || !((r.unread > 0 && !r.muted) || r.mention)) continue
                    if (first >= 0 && i < first) { up.push(i); upAt = upAt || r.mention }
                    else if (last >= 0 && i > last) { down.push(i); downAt = downAt || r.mention }
                }
                hidden = { up: up, down: down, upAt: upAt, downAt: downAt }
            }
            onContentYChanged: unreadOutOfSight()
            onHeightChanged: unreadOutOfSight()
            onCountChanged: Qt.callLater(unreadOutOfSight)
            Connections { target: meet; function onChanged() { Qt.callLater(list.unreadOutOfSight) } }
            Repeater {
                model: [["up", app.t.unread_above], ["down", app.t.unread_below]]
                AbstractButton {
                    id: pill
                    required property var modelData
                    readonly property var items: modelData[0] === "up" ? list.hidden.up : list.hidden.down
                    readonly property bool at: modelData[0] === "up" ? list.hidden.upAt : list.hidden.downAt
                    z: 5
                    visible: items.length > 0 && !side.dragging
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: modelData[0] === "up" ? 6 : list.height - height - 8
                    implicitHeight: 30
                    implicitWidth: pillRow.implicitWidth + 24
                    hoverEnabled: true
                    Accessible.name: pillText.text
                    onClicked: list.positionViewAtIndex(modelData[0] === "up" ? items[items.length - 1] : items[0], ListView.Center)
                    background: Rectangle { radius: 15; color: pill.at ? side.c.saffron : side.c.action; opacity: pill.hovered ? 0.92 : 1
                        border.width: pill.visualFocus ? 2 : 0; border.color: side.c.saffron }
                    contentItem: Item { RowLayout {
                        id: pillRow
                        anchors.centerIn: parent
                        spacing: 6
                        Icon { name: pill.modelData[0] === "up" ? "collapse" : "expand"; size: 13; color: pill.at ? "#1B1300" : side.c.actionText }
                        Text { id: pillText; textFormat: Text.PlainText; text: pill.at ? app.t.mentions_here : app.plural(pill.modelData[0] === "up" ? "unread_above" : "unread_below", pill.items.length)
                            font.pixelSize: 13; font.weight: Font.Bold; color: pill.at ? "#1B1300" : side.c.actionText }
                    } }
                }
            }

            EmptyState {
                anchors.centerIn: parent
                width: parent.width - 20
                visible: list.count === 0 && meet.state !== "loading"
                iconName: "chat"
                title: search.text ? app.t.no_match : app.t.no_conversations
                lead: search.text ? "" : app.t.no_conversations_lead
                actionText: search.text ? "" : app.t.new_conversation
                onActivated: side.newConversation()
            }
            Column {
                anchors.fill: parent
                spacing: 8
                visible: list.count === 0 && meet.state === "loading"
                Repeater { model: 6; Skeleton { width: parent.width; height: 56 } }
            }
        }

        // a voice message still playing while another conversation is open: who, where, pause, its progress
        Rectangle {
            id: nowPlaying
            readonly property var np: voice.nowPlaying
            visible: !!np.key && np.key !== "review" && np.room !== meet.current
            Layout.fillWidth: true
            Layout.leftMargin: 8; Layout.rightMargin: 8
            implicitHeight: 52
            radius: 10
            color: side.c.tint
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: side.openRoom(nowPlaying.np.room) }
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 6
                spacing: 8
                OButton { kind: "quiet"; iconName: voice.isPaused ? "play" : "pause"; tip: voice.isPaused ? app.t.voice_play : app.t.voice_pause; onClicked: voice.toggle_play() }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text {
                        Layout.fillWidth: true
                        text: app.t.voice_now.replace("%1", nowPlaying.np.author || app.t.voice_message).replace("%2", nowPlaying.np.roomName || "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        font.pixelSize: 12; font.weight: Font.DemiBold
                        color: side.c.text
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 3; radius: 1.5
                        color: side.c.line
                        Rectangle { width: parent.width * voice.progress; height: parent.height; radius: 1.5; color: side.c.action }
                    }
                }
                Text { textFormat: Text.PlainText; text: app.duration(voice.position); font.family: "JetBrains Mono"; font.pixelSize: 11; color: side.c.muted }
                OButton { kind: "quiet"; iconName: "close"; iconSize: 12; implicitWidth: 28; tip: app.t.close; onClicked: voice.stop_playing() }
            }
        }

        AccountBar {
            id: account
            Layout.fillWidth: true
            Layout.leftMargin: -14; Layout.rightMargin: -14
            name: app.profile.name || ""
            email: app.profile.email || ""
            initials: app.profile.initials || ""
            avatar: app.profile.avatar ? pictures.url(app.profile.avatar + (theme.dark ? "/dark" : ""), 60, pictures.rev) : ""
            onSettingsRequested: side.settingsRequested()
            // our status, as the others see it: chosen here, its message beside
            readonly property var mine: meet.myStatus
            dot: side.statusColor(mine.status)
            detail: mine.message ? ((mine.icon ? mine.icon + " " : "") + mine.message) : meet.together.mine.line || ""
            OMenuItem { text: side.statusLabel("online", account.mine.status); dot: side.statusColor("online"); onTriggered: meet.setMyStatus("online") }
            OMenuItem { text: side.statusLabel("away", account.mine.status); dot: side.statusColor("away"); onTriggered: meet.setMyStatus("away") }
            OMenuItem { text: side.statusLabel("busy", account.mine.status); dot: side.statusColor("busy"); onTriggered: meet.setMyStatus("busy") }
            OMenuItem { text: side.statusLabel("dnd", account.mine.status); dot: side.statusColor("dnd"); onTriggered: meet.setMyStatus("dnd") }
            OMenuItem { text: side.statusLabel("invisible", account.mine.status); dot: side.statusColor("invisible"); onTriggered: meet.setMyStatus("invisible") }
            OMenuItem { text: account.mine.message ? (account.mine.icon ? account.mine.icon + " " : "") + account.mine.message : app.t.status_message
                        iconName: "edit"; onTriggered: statusDialog.start() }
            OMenuItem { objectName: "menuAbsence"; text: meet.together.mine.line || app.t.tg_absence; iconName: "calendar"; onTriggered: meet.together.want("absence", {}) }
            OMenuItem { text: app.t.open_in_cloud; iconName: "cloud"; onTriggered: app.openCloud("/apps/spreed/") }
        }
    }

    // the name of a new section, or a section renamed
    ODialog {
        id: sectionDialog
        property string token: ""
        property int sectionId: 0
        title: sectionId ? app.t.rename_section : app.t.new_section_title
        tint: theme.c.famCommunicate
        function start(tk, id, name) { token = tk; sectionId = id; sectionName.text = name; open(); sectionName.forceActiveFocus() }
        function save() {
            const n = sectionName.text.trim()
            if (!n) return
            if (sectionId) meet.renameSection(sectionId, n); else meet.newSection(n, token)
            close()
        }
        OTextField { id: sectionName; Layout.fillWidth: true; Layout.leftMargin: 22; Layout.rightMargin: 22; placeholderText: app.t.section_name_hint; onAccepted: sectionDialog.save() }
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 22; Layout.rightMargin: 22; Layout.bottomMargin: 6
            Item { Layout.fillWidth: true }
            OButton { text: app.t.cancel; onClicked: sectionDialog.close() }
            OButton { kind: "primary"; text: sectionDialog.sectionId ? app.t.save : app.t.create; enabled: sectionName.text.trim() !== ""; onClicked: sectionDialog.save() }
        }
    }
    MeetMenu {
        id: sectionMenu
        property var sec: ({})
        readonly property int at: meet.sections.findIndex(x => x.id === sec.sectionId)
        OMenuItem { text: app.t.rename_section; iconName: "edit"; onTriggered: sectionDialog.start("", sectionMenu.sec.sectionId, sectionMenu.sec.label) }
        OMenuItem { text: app.t.move_up; iconName: "collapse"; enabled: sectionMenu.at > 0; onTriggered: meet.moveSection(sectionMenu.sec.sectionId, -1) }
        OMenuItem { text: app.t.move_down; iconName: "expand"; enabled: sectionMenu.at >= 0 && sectionMenu.at < meet.sections.length - 1; onTriggered: meet.moveSection(sectionMenu.sec.sectionId, 1) }
        OMenuItem {
            text: app.t.delete_section; iconName: "trash"; danger: true
            onTriggered: { const id = sectionMenu.sec.sectionId
                choice.ask(app.t.delete_section_title.replace("%1", sectionMenu.sec.label), app.t.delete_section_lead, [
                    { id: "cancel", text: app.t.cancel }, { id: "delete", text: app.t.delete_section, kind: "danger" }],
                    c => { if (c === "delete") meet.deleteSection(id) }) }
        }
    }
    MeetMenu {
        id: sortMenu
        OMenuItem { text: app.t.sort_activity; iconName: (meet.listSort || "activity") !== "alphabetical" ? "check" : "clock"; onTriggered: meet.setSort("activity") }
        OMenuItem { text: app.t.sort_alpha; iconName: meet.listSort === "alphabetical" ? "check" : "sort"; onTriggered: meet.setSort("alphabetical") }
        OMenuItem { text: app.t.filter_archived; iconName: "archive"; onTriggered: meet.setFilter("archived") }
    }
    // « Ranger dans… »: one of the person's sections, none, or a new one
    MeetMenu {
        id: fileMenu
        property string token: ""
        Repeater {
            model: meet.sections
            OMenuItem {
                required property var modelData
                text: modelData.name
                iconName: meet.roomSection(fileMenu.token) === modelData.id ? "check" : "folder"
                onTriggered: meet.placeRoom(fileMenu.token, modelData.id)
            }
        }
        OMenuItem { visible: meet.sections.length > 0; text: app.t.no_section; iconName: meet.roomSection(fileMenu.token) === 0 ? "check" : "close"; onTriggered: meet.placeRoom(fileMenu.token, 0) }
        OMenuItem { text: app.t.new_section; iconName: "plus"; onTriggered: sectionDialog.start(fileMenu.token, 0, "") }
    }
    // the group dragged, under the pointer
    Rectangle {
        z: 10
        visible: side.dragging !== null
        x: side.dragAt.x + 12; y: side.dragAt.y - height / 2
        width: Math.min(220, ghostText.implicitWidth + 24); height: 30; radius: 15
        color: side.c.card; border.width: 1; border.color: side.c.line
        Text { id: ghostText; anchors.centerIn: parent; width: parent.width - 24; elide: Text.ElideRight; textFormat: Text.PlainText
            text: side.dragging ? side.dragging.name : ""; font.pixelSize: 13; font.weight: Font.DemiBold; color: side.c.text }
    }

    MeetMenu {
        id: roomMenu
        property var room: ({})
        OMenuItem {
            text: roomMenu.room.favorite ? app.t.unfavorite : app.t.favorite
            iconName: "star"
            onTriggered: meet.setFavorite(!roomMenu.room.favorite, roomMenu.room.token)
        }
        OMenuItem { text: app.t.call_audio; iconName: "phone"; visible: !!roomMenu.room.canCall; onTriggered: side.callRoom(roomMenu.room.token, false) }
        OMenuItem { text: app.t.call_video; iconName: "video"; visible: !!roomMenu.room.canCall; onTriggered: side.callRoom(roomMenu.room.token, true) }
        OMenuItem {
            text: roomMenu.room.muted ? app.t.unmute_conversation : app.t.mute_conversation
            iconName: "bell"
            onTriggered: meet.setNotify(roomMenu.room.muted ? 0 : 3, roomMenu.room.token)
        }
        OMenuItem {
            text: roomMenu.room.archived ? app.t.unarchive : app.t.archive
            iconName: "archive"
            onTriggered: meet.setArchived(!roomMenu.room.archived, roomMenu.room.token)
        }
        OMenuItem { readonly property bool unread: roomMenu.room.unread > 0 || !!roomMenu.room.mention
                    text: unread ? app.t.mark_read : app.t.mark_unread; iconName: unread ? "check" : "inbox"
                    onTriggered: unread ? meet.markRead(roomMenu.room.token) : meet.markUnread(roomMenu.room.token) }
        OMenuItem { text: app.t.copy_link; iconName: "link"; onTriggered: { app.copy(roomMenu.room.link); toastOf(app.t.link_copied) } }
        OMenuItem { text: app.t.rs_tags; iconName: "tag"; visible: meet.canTag; onTriggered: { side.openRoom(roomMenu.room.token); side.roomSettingsWanted("me") } }
        OMenuItem { text: app.t.file_into; iconName: "folder"; visible: meet.ownSections && meet.sectioned && meet.roomKind(roomMenu.room.token || "") === "groups"
                    onTriggered: { fileMenu.token = roomMenu.room.token; fileMenu.popupAt(side.menuRow || list) } }
        OMenuItem { text: app.t.settings_conversation; iconName: "settings"; onTriggered: { side.openRoom(roomMenu.room.token); side.roomSettingsWanted("") } }
        OMenuItem {
            text: app.t.leave_conversation; iconName: "export"; danger: true
            visible: roomMenu.room.canLeave !== false
            onTriggered: choice.ask(app.t.leave_conversation + " : " + roomMenu.room.name, app.t.leave_lead, [
                { id: "cancel", text: app.t.cancel }, { id: "leave", text: app.t.leave, kind: "danger" }],
                id => { if (id === "leave") meet.leaveRoom(roomMenu.room.token) })
        }
        OMenuItem {
            text: app.t.delete_conversation; iconName: "trash"; danger: true
            visible: roomMenu.room.canDelete === true
            onTriggered: choice.ask(app.t.delete_conversation, app.t.delete_lead, [
                { id: "cancel", text: app.t.cancel }, { id: "delete", text: app.t.delete_for_all, kind: "danger" }],
                id => { if (id === "delete") meet.deleteRoom(roomMenu.room.token) })
        }
    }
    function toastOf(text) { app.toast(text) }

    function statusColor(status) {
        return status === "online" ? theme.c.ok : status === "away" ? theme.c.saffron
             : status === "dnd" || status === "busy" ? theme.c.danger : status === "invisible" || status === "offline" ? theme.c.faint : ""
    }
    // the current one ticked
    function statusLabel(status, current) { return app.t["status_" + status] + (status === current ? "  ✓" : "") }
    StatusDialog { id: statusDialog; objectName: "statusDialog" }
}
