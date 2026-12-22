// Two lists behind one switch, as in other assistants: the conversations, pinned first then newest first by day
// (the same ones as in the cloud and the top-bar panel), or the tasks Ornis runs on its own; a search for the one
// shown, today's allowance (the ring), and at the foot the account and the settings
// (AccountBar, the same place in every app). The mascot heads the app (docs/ORNIS-MASCOT.md).
// A row's actions: the « … » button, a right click, or the keyboard (F2 renames, Suppr deletes).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/keys.js" as KeyNames

Rectangle {
    id: side
    property string view
    property string mode: "chats"        // chats | projects | tasks (Activité: a view over the last list)
    property string listMode: "chats"    // the list shown: chats | projects (Chat | Code, Bots)
    property string codeTab: "sessions"  // sessions | bots: the Code tab or the Bots tab (both are listMode projects)
    // the tab lit in Chat · Code · Bots (bots run on Code, hence the same listMode underneath)
    readonly property string tab: listMode !== "projects" ? "chats" : codeTab === "bots" ? "bots" : "code"
    property bool searchOpen: false
    property string taskId               // the task shown on the right
    property string query
    signal chosen(string id)
    signal newChat()
    signal newProjectChat(string path)
    signal projectChosen(string id)        // a project of the Work mode: its page
    signal projectCreateRequested()
    signal codeChosen(string folder, string session)
    signal codeMenuRequested(var session, Item item, real x, real y)
    signal projectPickRequested()
    signal modeChosen(string mode)
    signal botChosen(string id)
    signal botCreateRequested()
    signal botImportRequested(string path)   // a .ornisbot dropped on the Bots column
    signal botEditRequested(string id)
    signal botMenuRequested(var bot, Item item, real x, real y)
    signal groupMenuRequested(var group, Item item, real x, real y)
    signal groupChosen(string id)
    signal atelierChosen()                // Bots: the Atelier, a room where the bots live (AtelierView)
    signal groupCreateRequested()
    signal taskChosen(string id)
    signal jobChosen(string session)
    signal menuRequested(var session, Item item, real x, real y)
    signal deleteRequested(string id)
    signal renameRequested(string id, string title)
    signal settingsRequested()
    signal usageRequested()            // the gauge: Settings › Utilisation
    signal hideRequested()
    signal sectionCreateRequested(string session)       // the section dialog (OrnisView), the conversation going in
    signal sectionRenameRequested(string id, string name)
    signal sectionDeleteRequested(string id, string name)
    readonly property var c: theme.c

    // a conversation dragged into a section, or out of one (ChatRow's DragHandler; dropped on a DropArea of the list)
    readonly property bool dropReady: projects.sections.length > 0 && !side.query && !viewButton.custom
    property bool dragging: false
    property string dragSession
    property string dragFrom             // its section ("" : in the days)
    property string dragLabel
    property string dropTarget           // a section's id, or "out"
    function startDrag(row, pos) {
        dragSession = row.id; dragFrom = row.section || ""; dragLabel = row.label || ""; dropTarget = ""
        moveDrag(pos)
        dragging = true
    }
    function moveDrag(pos) {
        const p = side.mapFromItem(null, pos.x, pos.y)
        ghost.x = Math.max(4, Math.min(p.x - 14, side.width - ghost.width - 4))     // inside the column
        ghost.y = p.y - ghost.height / 2
        ghost.Drag.hotSpot.x = p.x - ghost.x            // the drop is where the pointer is
    }
    function endDrag() {
        if (dragging)
            ghost.Drag.drop()            // the DropArea moves it later (Qt.callLater): the list is rebuilt by it
        dragging = false; dropTarget = ""
    }
    color: c.chrome

    function focusSearch() { searchOpen = true; search.forceActiveFocus(); search.selectAll() }
    function closeSearch() { search.text = ""; searchOpen = false }
    // the tasks of the search, and whether the other list has answers not read yet (a dot on its side of the switch)
    // the Tasks list: the Work jobs (recent, live) then the scheduled tasks, each under its title
    readonly property var tasks: {
        const words = side.query.toLowerCase().split(/\s+/).filter(w => w)
        const match = text => words.every(w => text.toLowerCase().indexOf(w) >= 0)
        const jobs = chat.jobs.filter(j => match(j.title + " " + j.label)).map(j => ({
            kind: "job", id: "job:" + j.session, session: j.session, prompt: j.title, repeat: j.label,
            status: j.status, unread: j.unread, section: app.t.jobs_section }))
        const scheduled = chat.scheduled.filter(t => match(t.prompt + " " + t.repeat)).map(t => Object.assign({ kind: "task", section: app.t.scheduled_section }, t))
        // Code working in a folder of this computer (its session goes on while another conversation is open)
        const coding = code.working.filter(w => match(w.title + " " + w.folderName)).map(w => (
            { kind: "code", id: "code:" + w.session, session: w.session, folder: w.folder, prompt: w.title || app.t.code_new,
              repeat: (w.asks ? app.t.atelier_asking : app.t.mode_code) + " · " + w.folderName, status: "running", unread: 0, section: app.t.jobs_section }))
        return coding.concat(jobs).concat(scheduled)
    }
    readonly property bool chatsUnread: chat.sessions.some(s => s.unread > 0)
    // bots waiting for the person (an approval, a question), from wherever they were asked: a saffron dot on « Bots »
    readonly property int botsAsking: bots.list.filter(b => b.asking && !b.paused).length
    // what works in the background now (goals, research, Code): counted beside « Activité »
    readonly property int running: chat.jobs.filter(j => j.status === "running").length + Math.max(code.working.length, code.busy ? 1 : 0)
    readonly property bool tasksUnread: chat.scheduled.some(t => t.unread > 0) || chat.jobs.some(j => j.unread > 0)
    readonly property var shownList: listMode === "projects" ? projectList : list


    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        // the app's name, then search and hide: icons, as in Vibe and ChatGPT (the list keeps the room)
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 2
            spacing: 2
            Icon { Layout.leftMargin: 2; name: "ornis-mascot"; size: 24 }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.leftMargin: 6
                text: app.t.app_name
                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
                color: side.c.famCommunicate
            }
            OButton {
                id: searchButton
                kind: "quiet"; iconName: "search"; iconSize: 17; height_: 30
                tip: (side.listMode === "projects" ? app.t.code_search : app.t.search_tip) + "  (Ctrl+F)"
                onClicked: side.searchOpen ? side.closeSearch() : side.focusSearch()
                background: Rectangle { radius: 8; color: side.searchOpen ? side.c.tint : searchButton.hovered ? side.c.hover : "transparent" }
            }
            OButton {                        // the views of the list: what to show, how to group it (Chat)
                id: viewButton
                visible: side.listMode === "chats"
                readonly property bool custom: chat.listFilter !== "all" || chat.listGroup !== "date"
                kind: "quiet"; iconName: "sort"; iconSize: 17; height_: 30; tip: app.t.list_view_tip
                onClicked: {
                    const at = viewButton.mapToItem(side, 0, viewButton.height + 4)
                    viewMenu.x = Math.min(at.x, side.width - viewMenu.implicitWidth - 8)
                    viewMenu.y = at.y
                    viewMenu.open()
                }
                background: Rectangle {
                    radius: 8
                    color: viewButton.custom ? side.c.tint : viewButton.hovered || viewMenu.opened ? side.c.hover : "transparent"
                    border.width: viewButton.custom ? 1 : 0; border.color: side.c.accentLine
                }
            }
            OButton {
                kind: "quiet"; iconName: "sidebar"; iconSize: 17; height_: 30; tip: app.t.hide_sidebar + "  (Ctrl+B)"
                onClicked: side.hideRequested()
            }
        }

        // the search, opened by its icon or Ctrl+F; Échap closes it
        OTextField {
            id: search
            Layout.fillWidth: true
            visible: side.searchOpen
            iconName: "search"
            placeholderText: side.listMode === "projects"
                ? (side.codeTab === "bots" ? app.t.bots_search : app.t.code_search)
                : app.t.search
            onTextChanged: {
                side.query = text
                chat.setQuery(text)
                if (side.listMode === "projects" && side.codeTab === "bots") bots.setQuery(text)
            }
            Keys.onDownPressed: { side.shownList.currentIndex = 0; side.shownList.forceActiveFocus() }
            Keys.onEscapePressed: side.closeSearch()
        }
        // a view other than the default: said here, and undone in one click
        RowLayout {
            visible: side.listMode === "chats" && viewButton.custom
            Layout.fillWidth: true
            spacing: 6
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                Layout.leftMargin: 4
                text: [chat.listFilter !== "all" ? app.t["filter_" + chat.listFilter] : "",
                       chat.listGroup !== "date" ? app.t["list_by_" + chat.listGroup] : ""].filter(x => x).join(" · ")
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                color: side.c.tintText
            }
            OButton {
                kind: "quiet"; iconName: "close"; iconSize: 12; height_: 22; tip: app.t.filter_reset
                onClicked: { chat.setListFilter("all"); chat.setListGroup("date") }
            }
        }

        // Chat · Code · Bots: the mode first, a pill that slides to the one chosen
        Rectangle {
            id: segments
            visible: app.prefs.local_tools !== false
            Layout.fillWidth: true
            Layout.topMargin: 2
            implicitHeight: 36
            radius: 11
            color: side.c.field
            border.width: 1; border.color: side.c.line
            Accessible.role: Accessible.PageTabList
            Accessible.name: app.t.mode_switch
            readonly property real third: (width - 6) / 3
            Rectangle {                      // the pill under the mode chosen
                x: 3 + (side.tab === "bots" ? 2 : side.tab === "code" ? 1 : 0) * segments.third
                y: 3
                width: segments.third; height: segments.height - 6
                radius: 8
                color: side.c.card
                border.width: 1; border.color: side.c.line
                Behavior on x { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                Rectangle {                  // a hint of depth under it
                    z: -1
                    anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 2 }
                    height: parent.height; radius: parent.radius
                    color: Qt.rgba(0, 0, 0, theme.dark ? 0.35 : 0.06)
                }
            }
            Row {
                anchors.fill: parent
                anchors.margins: 3
                Repeater {
                    model: [
                        { key: "chats", label: app.t.seg_chat, icon: "chat", dot: side.chatsUnread },
                        { key: "code", label: app.t.seg_code, icon: "code", dot: false },
                        { key: "bots", label: app.t.seg_bots, icon: "bot", dot: side.botsAsking > 0, ask: side.botsAsking > 0 }
                    ]
                    AbstractButton {
                        id: seg
                        required property var modelData
                        readonly property bool on: side.tab === modelData.key
                        readonly property bool locked: modelData.key !== "chats" && !chat.paid
                        width: segments.third; height: parent.height
                        hoverEnabled: true
                        onClicked: side.modeChosen(modelData.key === "code" ? "projects" : modelData.key)
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData.label + (modelData.ask ? ", " + app.t.atelier_asking : modelData.dot ? ", " + app.t.unread : "")
                                         + (locked ? ", " + app.t.seg_locked : "")
                        Accessible.selected: on
                        background: Rectangle {
                            radius: 8
                            color: !seg.on && seg.hovered ? side.c.hover : "transparent"
                            border.width: seg.visualFocus ? 2 : 0; border.color: side.c.saffron
                        }
                        contentItem: Item {
                            Row {
                                anchors.centerIn: parent
                                spacing: 7
                                Icon { anchors.verticalCenter: parent.verticalCenter; name: seg.modelData.icon; size: 15
                                       visible: !seg.locked   // three to a row: the lock takes the icon's place
                                       color: seg.on ? side.c.famCommunicate : side.c.muted
                                       Behavior on color { ColorAnimation { duration: 160 } } }
                                Text {
                                    textFormat: Text.PlainText
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: seg.modelData.label
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.weight: seg.on ? Font.DemiBold : Font.Medium
                                    color: seg.on ? side.c.text : side.c.muted
                                    Behavior on color { ColorAnimation { duration: 160 } }
                                }
                                Icon {                   // Code and Bots on a free plan: the plans open instead
                                    visible: seg.locked
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: "lock"; size: 12; color: side.c.muted
                                }
                                Rectangle {
                                    visible: seg.modelData.dot && (!seg.on || !!seg.modelData.ask)
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 7; height: 7; radius: 3.5
                                    color: seg.modelData.ask ? side.c.saffron : side.c.action
                                }
                            }
                        }
                    }
                }
            }
        }

        // what to do next, in the mode chosen, then the background work (a view, shown over either list)
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1
            AbstractButton {                 // « Nouvelle discussion » or « Nouvelle session » / « Nouveau bot »
                id: newRow
                Layout.fillWidth: true
                implicitHeight: 36
                hoverEnabled: true
                visible: !(side.listMode === "projects" && side.codeTab === "bots")
                onClicked: side.newChat()
                readonly property string label: side.listMode === "projects" ? app.t.new_session : app.t.new_discussion
                Accessible.name: label
                background: Rectangle {
                    radius: 8
                    color: newRow.down ? side.c.tint : newRow.hovered ? side.c.hover : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                    border.width: newRow.visualFocus ? 2 : 0
                    border.color: side.c.saffron
                }
                contentItem: RowLayout {
                    spacing: 10
                    Rectangle {              // the « + » in a small tile of the family's colour: the way in
                        Layout.leftMargin: 2
                        implicitWidth: 22; implicitHeight: 22; radius: 7
                        color: side.c.famCommunicate
                        Icon { anchors.centerIn: parent; name: "plus"; size: 14; color: "white" }
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: newRow.label
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                        color: side.c.text
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: newRow.hovered
                        Layout.rightMargin: 8
                        text: KeyNames.keys("Ctrl+N")
                        font.family: "JetBrains Mono"; font.pixelSize: 11
                        color: side.c.muted
                    }
                }
            }
            AbstractButton {                 // Activité: what works in the background (objectifs, recherches, Code, tâches)
                id: activityRow
                readonly property bool on: side.mode === "tasks"
                Layout.fillWidth: true
                implicitHeight: 36
                hoverEnabled: true
                onClicked: side.modeChosen("tasks")
                Accessible.name: app.t.mode_tasks + (side.running > 0 ? ", " + app.plural("running_count", side.running) : "")
                                 + (side.tasksUnread ? ", " + app.t.unread : "")
                ToolTip.text: KeyNames.tip(app.t.mode_tasks + "  (Ctrl+Shift+S)"); ToolTip.delay: 600; ToolTip.visible: hovered
                background: Rectangle {
                    radius: 8
                    color: activityRow.on ? side.c.card : activityRow.hovered ? side.c.hover : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                    border.width: activityRow.visualFocus ? 2 : 0
                    border.color: side.c.saffron
                    Band {
                        visible: activityRow.on
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
                        radius: 1.5
                        color: side.c.famCommunicate
                    }
                }
                contentItem: RowLayout {
                    spacing: 10
                    Item {
                        Layout.leftMargin: 2
                        implicitWidth: 22; implicitHeight: 22
                        Icon { anchors.centerIn: parent; name: "repeat"; size: 16; color: activityRow.on ? side.c.famCommunicate : side.c.muted }
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: app.t.mode_tasks
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                        font.weight: activityRow.on ? Font.DemiBold : Font.Normal
                        color: side.c.text
                    }
                    Rectangle {                  // « 2 en cours », with a beat
                        visible: side.running > 0
                        Layout.rightMargin: side.tasksUnread && !activityRow.on ? 0 : 6
                        implicitWidth: runRow.implicitWidth + 14; implicitHeight: 20
                        radius: 10
                        color: side.c.tint
                        Row {
                            id: runRow
                            anchors.centerIn: parent
                            spacing: 5
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 6; height: 6; radius: 3
                                color: side.c.famCommunicate
                                SequentialAnimation on opacity {
                                    running: side.running > 0 && Qt.styleHints.reduceMotion !== true
                                    loops: Animation.Infinite
                                    NumberAnimation { from: 1; to: 0.3; duration: 650; easing.type: Easing.InOutSine }
                                    NumberAnimation { from: 0.3; to: 1; duration: 650; easing.type: Easing.InOutSine }
                                }
                            }
                            Text {
                                textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                text: app.plural("running_count", side.running)
                                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                                color: side.c.tintText
                            }
                        }
                    }
                    Rectangle {
                        visible: side.tasksUnread && !activityRow.on
                        Layout.rightMargin: 8
                        implicitWidth: 8; implicitHeight: 8; radius: 4
                        color: side.c.action
                    }
                }
            }
        }

        ListView {
            id: list
            visible: side.listMode === "chats"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: chat.sessions
            spacing: 1
            currentIndex: -1
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            readonly property var focused: currentIndex >= 0 && currentIndex < count ? chat.sessions[currentIndex] : null
            Keys.onReturnPressed: if (focused) side.chosen(focused.id)
            Keys.onDeletePressed: if (focused) side.deleteRequested(focused.id)
            Keys.onPressed: event => {
                if (event.key === Qt.Key_F2 && focused) { side.renameRequested(focused.id, focused.title); event.accepted = true }
                else if (event.key === Qt.Key_Menu && focused && currentItem) {
                    side.menuRequested(focused, currentItem, currentItem.width - 40, currentItem.height); event.accepted = true
                }
            }
            Keys.onUpPressed: event => { if (currentIndex <= 0) search.forceActiveFocus(); else decrementCurrentIndex() }
            // the header (projects, sections) grows upwards when it changes: kept in view when the user was at the top
            property bool atTop: true
            onMovementEnded: atTop = contentY - originY < 4

            // the Work mode's projects first, as in ChatGPT: a new one, then the most recent ones (their conversations
            // are under them, not in the list below; a search still finds them)
            header: ColumnLayout {
                width: ListView.view.width
                spacing: 1
                visible: !side.query
                height: visible ? implicitHeight : 0
                onHeightChanged: Qt.callLater(() => { if (list.atTop) list.contentY = list.originY })
                property bool showAll: false
                readonly property var shown: projects.items.slice(0, showAll ? 50 : 5)
                Text {
                    textFormat: Text.PlainText
                    topPadding: 8; bottomPadding: 4; leftPadding: 10
                    text: app.t.projects_section
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    color: side.c.muted
                }
                AbstractButton {
                    id: newProj
                    Layout.fillWidth: true
                    implicitHeight: 36
                    hoverEnabled: true
                    onClicked: side.projectCreateRequested()
                    Accessible.name: app.t.project_new
                    background: Rectangle { radius: 7; color: newProj.hovered ? side.c.hover : "transparent" }
                    contentItem: RowLayout {
                        spacing: 9
                        Item { implicitWidth: 2 }
                        Icon { name: "folderPlus"; size: 16; color: side.c.muted }
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.project_new; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: side.c.text }
                    }
                }
                Repeater {
                    model: parent.shown
                    AbstractButton {
                        id: projRow
                        required property var modelData
                        readonly property bool active: side.view === "project" && projects.opened === modelData.id
                                                       || side.view === "chat" && chat.project === modelData.id
                        readonly property var tones: [side.c.famCommunicate, side.c.famDocs, side.c.famOrganize, side.c.famMedia, side.c.famSpace, side.c.famTools]
                        Layout.fillWidth: true
                        implicitHeight: 36
                        hoverEnabled: true
                        onClicked: side.projectChosen(modelData.id)
                        Accessible.name: modelData.name + ", " + app.plural("project_chats", modelData.count)
                        ToolTip.text: modelData.folderSub ? modelData.name + "\n" + modelData.folderSub : modelData.name
                        ToolTip.visible: hovered
                        ToolTip.delay: 700
                        background: Rectangle {
                            radius: 7
                            color: projRow.active ? side.c.card : projRow.hovered ? side.c.hover : "transparent"
                        }
                        contentItem: RowLayout {
                            spacing: 9
                            Item { implicitWidth: 2 }
                            Rectangle {
                                implicitWidth: 20; implicitHeight: 20; radius: 6
                                color: projRow.tones[projRow.modelData.tone || 0]
                                Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: projRow.modelData.initial; font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.Bold; color: "white" }
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: projRow.modelData.name
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                font.weight: projRow.active ? Font.DemiBold : Font.Normal
                                color: side.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                visible: projRow.modelData.count > 0
                                rightPadding: 8
                                text: projRow.modelData.count
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: side.c.muted
                            }
                        }
                    }
                }
                AbstractButton {
                    visible: projects.items.length > 5
                    Layout.fillWidth: true
                    implicitHeight: 30
                    onClicked: parent.showAll = !parent.showAll
                    background: null
                    contentItem: Text {
                        textFormat: Text.PlainText
                        leftPadding: 39
                        text: parent.parent.showAll ? app.t.project_show_less : app.t.project_show_more.replace("%1", projects.items.length - 5)
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13
                        color: side.c.muted
                    }
                }

                // the sections: the user's own groups of conversations, each folds (its conversations leave the days)
                RowLayout {
                    visible: !viewButton.custom
                    Layout.fillWidth: true
                    Layout.topMargin: 6
                    spacing: 4
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        topPadding: 6; bottomPadding: 4; leftPadding: 10
                        text: app.t.sections_title
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                        color: side.c.muted
                    }
                    OButton {
                        kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 24
                        tip: app.t.section_new
                        onClicked: side.sectionCreateRequested("")
                    }
                }
                Repeater {
                    model: viewButton.custom ? [] : projects.sections
                    ColumnLayout {
                        id: secBlock
                        required property var modelData
                        property bool showAll: false
                        readonly property bool dropHere: side.dropTarget === modelData.id
                        Layout.fillWidth: true
                        spacing: 1
                        AbstractButton {         // the heading: a click folds or unfolds it; a conversation dropped here goes in
                            id: secHead
                            Layout.fillWidth: true
                            implicitHeight: 32
                            hoverEnabled: true
                            onClicked: projects.toggleSection(secBlock.modelData.id)
                            Accessible.name: secBlock.modelData.name + ", " + app.plural("section_count", secBlock.modelData.count)
                                             + ", " + (secBlock.modelData.folded ? app.t.section_unfold : app.t.section_fold)
                            background: Rectangle {
                                radius: 7
                                color: secBlock.dropHere ? side.c.tint : secHead.hovered || secMenu.opened ? side.c.hover : "transparent"
                                border.width: secBlock.dropHere || secHead.visualFocus ? 1.5 : 0
                                border.color: secBlock.dropHere ? side.c.famCommunicate : side.c.saffron
                            }
                            TapHandler {
                                acceptedButtons: Qt.RightButton
                                onTapped: event => { secMenu.x = Math.min(event.position.x, secHead.width - secMenu.implicitWidth); secMenu.y = event.position.y; secMenu.open() }
                            }
                            DropArea {
                                anchors.fill: parent
                                keys: ["ornis-chat"]
                                onEntered: drag => { drag.accepted = side.dragFrom !== secBlock.modelData.id; if (drag.accepted) side.dropTarget = secBlock.modelData.id }
                                onExited: if (side.dropTarget === secBlock.modelData.id) side.dropTarget = ""
                                // later: the list is rebuilt by the move, this heading with it
                                onDropped: drop => { const sid = side.dragSession, sec = secBlock.modelData.id; side.dropTarget = ""
                                                     Qt.callLater(() => projects.place(sid, sec)) }
                            }
                            contentItem: RowLayout {
                                spacing: 7
                                Item { implicitWidth: 2 }
                                Icon {
                                    name: "chevronDown"; size: 12; color: side.c.faint
                                    rotation: secBlock.modelData.folded ? -90 : 0
                                    Behavior on rotation { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: secBlock.modelData.name
                                    elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                                    color: side.c.text
                                }
                                Rectangle {          // folded with answers not read: the dot stays seen
                                    visible: secBlock.modelData.folded && secBlock.modelData.unread > 0 && !secHead.hovered
                                    implicitWidth: 7; implicitHeight: 7; radius: 3.5
                                    color: side.c.action
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    visible: secBlock.modelData.count > 0 && !secHead.hovered && !secMenu.opened
                                    rightPadding: 8
                                    text: secBlock.modelData.count
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                    color: side.c.muted
                                }
                                OButton {
                                    visible: secHead.hovered || secMenu.opened
                                    kind: "quiet"; iconName: "more"; iconSize: 15; height_: 24
                                    tip: app.t.more
                                    onClicked: { secMenu.x = secHead.width - secMenu.implicitWidth; secMenu.y = secHead.height + 2; secMenu.open() }
                                }
                            }
                            OMenu {
                                id: secMenu
                                OMenuItem { text: app.t.section_rename; iconName: "edit"
                                            onTriggered: side.sectionRenameRequested(secBlock.modelData.id, secBlock.modelData.name) }
                                OMenuItem { text: secBlock.modelData.folded ? app.t.section_unfold : app.t.section_fold
                                            iconName: secBlock.modelData.folded ? "expand" : "collapse"
                                            onTriggered: projects.toggleSection(secBlock.modelData.id) }
                                OMenuItem { text: app.t.section_up; iconName: ""; leftPadding: 38; visible: !!projects.sections[0] && projects.sections[0].id !== secBlock.modelData.id
                                            onTriggered: projects.moveSection(secBlock.modelData.id, -1) }
                                OMenuItem { text: app.t.section_down; iconName: ""; leftPadding: 38
                                            visible: projects.sections.length > 0 && projects.sections[projects.sections.length - 1].id !== secBlock.modelData.id
                                            onTriggered: projects.moveSection(secBlock.modelData.id, 1) }
                                Rectangle { width: parent ? parent.width : 0; height: 1; color: side.c.hairline }
                                OMenuItem { text: app.t.section_delete; iconName: "trash"; danger: true
                                            onTriggered: side.sectionDeleteRequested(secBlock.modelData.id, secBlock.modelData.name) }
                            }
                        }
                        Repeater {
                            model: secBlock.modelData.folded ? [] : secBlock.modelData.sessions.slice(0, secBlock.showAll ? 500 : 8)
                            ChatRow {
                                bar: side
                                indent: 18
                                Layout.fillWidth: true
                                onClicked: side.chosen(modelData.id)
                                onMenuRequested: (item, x, y) => side.menuRequested(modelData, item, x, y)
                            }
                        }
                        AbstractButton {
                            visible: !secBlock.modelData.folded && secBlock.modelData.count > 8
                            Layout.fillWidth: true
                            implicitHeight: 28
                            onClicked: secBlock.showAll = !secBlock.showAll
                            background: null
                            contentItem: Text {
                                textFormat: Text.PlainText
                                leftPadding: 39
                                text: secBlock.showAll ? app.t.project_show_less : app.t.project_show_more.replace("%1", secBlock.modelData.count - 8)
                                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                color: side.c.muted
                            }
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: !secBlock.modelData.folded && secBlock.modelData.count === 0
                            Layout.fillWidth: true
                            leftPadding: 39; rightPadding: 8; topPadding: 2; bottomPadding: 6
                            wrapMode: Text.Wrap
                            text: app.t.section_empty
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: side.c.faint
                        }
                    }
                }
            }

            section.property: "group"
            section.delegate: Text {
                textFormat: Text.PlainText
                required property string section
                width: ListView.view.width
                topPadding: 12; bottomPadding: 6; leftPadding: 10
                text: section
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: side.c.muted
            }
            delegate: ChatRow {
                required property int index
                bar: side
                width: ListView.view.width
                keyed: Window.activeFocusItem === list && list.currentIndex === index
                onClicked: { list.currentIndex = index; side.chosen(modelData.id) }
                onMenuRequested: (item, x, y) => side.menuRequested(modelData, item, x, y)
            }

            DropArea {                       // dropped on the days: out of its section
                parent: list
                anchors.fill: parent
                z: -1
                keys: ["ornis-chat"]
                onEntered: drag => { drag.accepted = side.dragFrom !== ""; side.dropTarget = drag.accepted ? "out" : "" }
                onExited: if (side.dropTarget === "out") side.dropTarget = ""
                onDropped: drop => { const sid = side.dragSession, from = side.dragFrom; side.dropTarget = ""
                                     if (from) Qt.callLater(() => projects.place(sid, "")) }
            }

            Column {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 24
                width: parent.width - 20
                spacing: 10
                visible: list.count === 0 && chat.count > 0 && (side.query || viewButton.custom)
                Text {
                    textFormat: Text.PlainText
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: side.query ? app.t.no_results : app.t.filter_empty
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: side.c.muted
                }
                OButton {
                    visible: !side.query && viewButton.custom
                    anchors.horizontalCenter: parent.horizontalCenter
                    kind: "quiet"; text: app.t.filter_reset
                    onClicked: { chat.setListFilter("all"); chat.setListGroup("date") }
                }
            }
        }

        // Bots
        ColumnLayout {
            visible: side.listMode === "projects" && side.codeTab === "bots"
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 4

            // the Atelier: the same bots, in a room (AtelierView); the list below stays as it is
            AbstractButton {
                id: atelierRow
                objectName: "atelierEntry"
                readonly property bool on: side.view === "code" && app.prefs.bots_atelier === true
                visible: bots.roomCount > 0         // no bot yet: only the list, less to take in on arrival
                Layout.fillWidth: true
                Layout.bottomMargin: 4
                implicitHeight: 48
                hoverEnabled: true
                // a switch: on, the room; touched again (or its switch), back to the list
                function flip() { if (on) app.setPref("bots_atelier", false); else side.atelierChosen() }
                onClicked: flip()
                Accessible.name: app.t.atelier_title + ", " + app.t.atelier_sub
                Accessible.checkable: true
                Accessible.checked: on
                background: Rectangle {
                    radius: 8
                    color: atelierRow.on ? side.c.card : atelierRow.hovered ? side.c.hover : "transparent"
                    border.width: atelierRow.visualFocus ? 2 : 0; border.color: side.c.saffron
                }
                contentItem: RowLayout {
                    spacing: 10
                    Item { implicitWidth: 2 }
                    Rectangle {
                        implicitWidth: 30; implicitHeight: 30; radius: 9
                        color: atelierRow.on ? side.c.famCommunicate : side.c.field
                        border.width: atelierRow.on ? 0 : 1; border.color: side.c.line
                        Icon { anchors.centerIn: parent; name: "grid"; size: 16; color: atelierRow.on ? "#FFFFFF" : side.c.famCommunicate }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: app.t.atelier_title
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            font.weight: atelierRow.on ? Font.DemiBold : Font.Medium
                            color: side.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: app.t.atelier_sub
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: side.c.muted
                        }
                    }
                    OSwitch {
                        objectName: "atelierSwitch"
                        checked: atelierRow.on
                        padding: 0
                        focusPolicy: Qt.NoFocus
                        onClicked: { checked = Qt.binding(() => atelierRow.on); atelierRow.flip() }
                        Accessible.ignored: true
                    }
                    Item { implicitWidth: 2 }
                }
            }

            // Groupes: several bots in one room (each answers as itself)
            RowLayout {
                Layout.fillWidth: true
                visible: bots.groups.length > 0 || bots.list.length + bots.hidden.length >= 2
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: app.t.groups_title
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.5
                    color: side.c.muted
                }
                OButton {
                    kind: "quiet"; iconName: "plus"; iconSize: 15; height_: 26
                    tip: app.t.groups_new
                    onClicked: side.groupCreateRequested()
                }
            }
            Stable { id: groupRows; source: bots.groups }
            Repeater {
                model: groupRows.value
                AbstractButton {
                    id: gRow
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 48
                    hoverEnabled: true
                    onClicked: side.groupChosen(modelData.id)
                    Accessible.name: modelData.title + (modelData.unread ? ", " + modelData.unread : "")
                    TapHandler {              // settings, shared folder, delete: as a bot's menu
                        acceptedButtons: Qt.RightButton
                        onTapped: event => side.groupMenuRequested(gRow.modelData, gRow, event.position.x, event.position.y)
                    }
                    background: Rectangle {
                        radius: 8
                        color: gRow.modelData.current && side.view === "group" ? side.c.card : gRow.hovered ? side.c.hover : "transparent"
                    }
                    contentItem: RowLayout {
                        spacing: 10
                        Item { implicitWidth: 2 }
                        Item {                    // the members' faces, overlapping
                            implicitWidth: 30; implicitHeight: 30
                            Repeater {
                                model: gRow.modelData.faces.slice(0, 3)
                                Rectangle {
                                    required property var modelData
                                    required property int index
                                    x: [0, 12, 6][index]; y: [0, 4, 14][index]
                                    width: 18; height: 18; radius: 9
                                    color: side.c.chrome
                                    z: 3 - index
                                    BotFace { anchors.centerIn: parent; face: modelData; size: 16; busy: gRow.modelData.busy }
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: gRow.modelData.title
                                    elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.weight: gRow.modelData.unread ? Font.DemiBold : Font.Medium
                                    color: side.c.text
                                }
                                Text { textFormat: Text.PlainText; text: gRow.modelData.when; font.family: "Schibsted Grotesk"; font.pixelSize: 11; color: side.c.faint }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: gRow.modelData.busy ? app.t.groups_busy : (gRow.modelData.preview || gRow.modelData.description)
                                    elide: Text.ElideRight
                                    maximumLineCount: 1; wrapMode: Text.NoWrap
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.italic: gRow.modelData.busy
                                    color: gRow.modelData.busy ? side.c.accent : side.c.muted
                                }
                                UnreadBadge { count: gRow.modelData.unread }
                            }
                        }
                        Item { implicitWidth: 2 }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: app.t.bots_tab_bots
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.5
                    color: side.c.muted
                }
                OButton {
                    kind: "quiet"; iconName: "plus"; iconSize: 15; height_: 26
                    tip: app.t.bots_new
                    onClicked: side.botCreateRequested()
                }
            }

            ListView {
                id: botList
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 2
                boundsBehavior: Flickable.StopAtBounds
                model: botRows.value
                Stable { id: botRows; source: bots.list }
                delegate: AbstractButton {
                    id: bRow
                    required property var modelData
                    width: ListView.view.width
                    implicitHeight: 52
                    hoverEnabled: true
                    onClicked: side.botChosen(modelData.id)
                    // waiting for the person (an approval, a question): in sight from the list, also when another bot
                    // asked it (18/12: « c'était DANS le chat que je devais aller »)
                    readonly property bool asking: !!modelData.asking && !modelData.paused
                    Accessible.name: modelData.title + (asking ? ", " + app.t.atelier_asking : "")
                                     + (modelData.unread ? ", " + modelData.unread : "")
                    background: Rectangle {
                        radius: 8
                        color: bRow.modelData.current && side.view === "code" ? side.c.card
                             : bRow.asking ? (bRow.hovered ? Qt.darker(side.c.saffronTint, 1.04) : side.c.saffronTint)
                             : bRow.hovered ? side.c.hover : "transparent"
                        border.width: bRow.asking ? 1 : 0
                        border.color: side.c.saffron
                    }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: event => side.botMenuRequested(bRow.modelData, bRow, event.position.x, event.position.y)
                    }
                    contentItem: RowLayout {
                        spacing: 10
                        Item { implicitWidth: 2 }
                        BotFace { face: bRow.modelData.face; size: 30; busy: bRow.modelData.busy; opacity: bRow.modelData.paused ? 0.45 : 1 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: !bRow.modelData.badge
                                    Layout.maximumWidth: bRow.modelData.badge ? Math.ceil(implicitWidth) + 1 : -1
                                    Layout.minimumWidth: 30
                                    text: bRow.modelData.title
                                    elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.weight: bRow.modelData.current ? Font.DemiBold : Font.Medium
                                    color: side.c.text
                                }
                                BotBadge {
                                    text: bRow.modelData.badge || ""
                                    tint: (bRow.modelData.face && bRow.modelData.face.color) || side.c.accent
                                    size: 10
                                    Layout.maximumWidth: 110
                                    clip: true
                                }
                                Item { visible: !!bRow.modelData.badge; Layout.fillWidth: true }
                                Rectangle {
                                    visible: bRow.modelData.busy && !bRow.asking
                                    implicitWidth: 7; implicitHeight: 7; radius: 3.5
                                    color: side.c.saffron
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    text: bRow.modelData.when
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                    color: side.c.faint
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: bRow.modelData.paused ? app.t.bots_paused : bRow.asking ? app.t.atelier_asking
                                          : (bRow.modelData.preview || bRow.modelData.description)
                                    elide: Text.ElideRight
                                    maximumLineCount: 1; wrapMode: Text.NoWrap
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                    font.weight: bRow.asking ? Font.DemiBold : bRow.modelData.unread ? Font.Medium : Font.Normal
                                    color: bRow.asking ? side.c.saffronInk : bRow.modelData.unread ? side.c.text : side.c.muted
                                }
                                Rectangle {             // « ! » : it waits for you
                                    visible: bRow.asking
                                    implicitWidth: 18; implicitHeight: 18; radius: 9
                                    color: side.c.saffron
                                    Text {
                                        textFormat: Text.PlainText
                                        anchors.centerIn: parent
                                        text: "!"
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Bold
                                        color: side.c.saffronText
                                    }
                                }
                                UnreadBadge { count: bRow.asking ? 0 : bRow.modelData.unread }
                            }
                        }
                        Item { implicitWidth: 2 }
                    }
                }
            }

            ColumnLayout {
                visible: bots.hidden.length > 0
                Layout.fillWidth: true
                spacing: 2
                AbstractButton {
                    id: hiddenToggle
                    property bool open: false
                    Layout.fillWidth: true
                    implicitHeight: 28
                    onClicked: open = !open
                    contentItem: Text {
                        textFormat: Text.PlainText
                        text: (hiddenToggle.open ? "▾ " : "▸ ") + app.t.bots_hidden.replace("%1", bots.hidden.length)
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: side.c.faint
                        leftPadding: 8; verticalAlignment: Text.AlignVCenter
                    }
                }
                Repeater {
                    model: hiddenToggle.open ? bots.hidden : []
                    AbstractButton {
                        id: hRow
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: 44
                        hoverEnabled: true
                        onClicked: side.botChosen(modelData.id)
                        background: Rectangle {
                            radius: 8
                            color: hRow.modelData.current ? side.c.card : hRow.hovered ? side.c.hover : "transparent"
                        }
                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            onTapped: event => side.botMenuRequested(hRow.modelData, hRow, event.position.x, event.position.y)
                        }
                        contentItem: RowLayout {
                            spacing: 10
                            Item { implicitWidth: 2 }
                            BotFace { face: hRow.modelData.face; size: 24 }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: hRow.modelData.title
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                color: side.c.muted
                            }
                        }
                    }
                }
            }

            Text {
                textFormat: Text.PlainText
                visible: botList.count === 0
                Layout.fillWidth: true
                Layout.topMargin: 24
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: app.t.bots_empty
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: side.c.muted
            }
        }

        // Code: folders scroll above; local cron tasks stick below with their own scroll (Hermès-style)
        ColumnLayout {
            visible: side.listMode === "projects" && side.codeTab === "sessions"
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

        ListView {
            id: projectList
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            currentIndex: -1
            model: projectRows.value
            Stable {
                id: projectRows
                source: code.folders.filter(p => {
                    if (!side.query) return true
                    const q = side.query.toLowerCase()
                    return (p.name + " " + p.sub).toLowerCase().indexOf(q) >= 0
                        || code.recent.some(s => s.folder === p.path && (s.title || "").toLowerCase().indexOf(q) >= 0)
                })
            }
            delegate: Column {
                id: folderBlock
                required property var modelData
                required property int index
                // its sessions (on this computer only), pinned first; a search keeps the ones it finds
                // Cron runs live under the Cron section; a search still finds them here
                readonly property var sessions: sessionRows.value || []
                Stable {
                    id: sessionRows
                    source: code.recent.filter(s => s.folder === folderBlock.modelData.path
                            && (!s.cron || side.query)
                            && (!side.query || (s.title || "").toLowerCase().indexOf(side.query.toLowerCase()) >= 0
                                || (folderBlock.modelData.name || "").toLowerCase().indexOf(side.query.toLowerCase()) >= 0))
                        .map(s => ({ id: s.id, label: s.title || app.t.code_new, when: s.when, folder: s.folder, title: s.title,
                                     pinned: !!s.pinned, unread: s.unread || 0, code: true }))
                }
                readonly property bool folded: !side.query && (app.prefs.projects_folded || []).indexOf(modelData.path) >= 0
                readonly property bool holdsOpen: side.view === "code" && code.folder === modelData.path
                property bool showAll: false
                width: ListView.view.width
                topPadding: index === 0 ? 2 : 8
                spacing: 1

                AbstractButton {             // the heading: the folder's name; a click folds or unfolds it
                    id: head
                    width: parent.width
                    implicitHeight: 32
                    hoverEnabled: true
                    onClicked: app.toggleProjectFold(folderBlock.modelData.path)
                    Accessible.name: folderBlock.modelData.name + ", " + app.plural("project_chats", folderBlock.sessions.length)
                                     + ", " + (folderBlock.folded ? app.t.project_unfold : app.t.project_fold)
                    ToolTip.visible: hovered && !headPlus.hovered && !headMore.hovered
                    ToolTip.delay: 700
                    ToolTip.text: folderBlock.modelData.missing ? folderBlock.modelData.path + "\n" + app.t.project_missing : folderBlock.modelData.path
                    background: Rectangle { radius: 8; color: head.hovered || folderMenu.opened ? side.c.hover : "transparent"
                        Behavior on color { ColorAnimation { duration: 120 } } }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: event => { folderMenu.x = Math.min(event.position.x, head.width - folderMenu.implicitWidth); folderMenu.y = event.position.y; folderMenu.open() }
                    }
                    contentItem: RowLayout {
                        spacing: 7
                        Item { implicitWidth: 2 }
                        Icon {
                            name: "chevronDown"; size: 12; color: side.c.faint
                            rotation: folderBlock.folded ? -90 : 0
                            Behavior on rotation { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                        }
                        Icon {
                            name: "folder"; size: 15
                            color: folderBlock.holdsOpen ? side.c.famCommunicate : side.c.muted
                            opacity: folderBlock.modelData.missing ? 0.45 : 1
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: folderBlock.modelData.name
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                            color: folderBlock.modelData.missing ? side.c.muted : folderBlock.holdsOpen ? side.c.text : side.c.muted
                            font.strikeout: !!folderBlock.modelData.missing
                        }
                        Text {                   // folded: how many it hides
                            textFormat: Text.PlainText
                            visible: folderBlock.folded && folderBlock.sessions.length > 0 && !head.hovered
                            Layout.rightMargin: 8
                            text: folderBlock.sessions.length
                            font.family: "Schibsted Grotesk"; font.pixelSize: 11
                            font.features: { "tnum": 1 }
                            color: side.c.faint
                        }
                        OButton {
                            id: headPlus
                            visible: head.hovered || folderMenu.opened
                            enabled: !folderBlock.modelData.missing
                            kind: "quiet"; iconName: "plus"; iconSize: 15; height_: 24
                            tip: app.t.folder_new_session
                            onClicked: side.newProjectChat(folderBlock.modelData.path)
                        }
                        OButton {
                            id: headMore
                            visible: head.hovered || folderMenu.opened
                            Layout.rightMargin: 2
                            kind: "quiet"; iconName: "more"; iconSize: 15; height_: 24
                            tip: app.t.more
                            onClicked: { folderMenu.x = head.width - folderMenu.implicitWidth; folderMenu.y = head.height + 2; folderMenu.open() }
                        }
                    }
                    OMenu {
                        id: folderMenu
                        OMenuItem { text: app.t.folder_new_session; iconName: "plus"; enabled: !folderBlock.modelData.missing
                                    onTriggered: side.newProjectChat(folderBlock.modelData.path) }
                        OMenuItem { text: app.t.project_open_folder; iconName: "folder"; enabled: !folderBlock.modelData.missing
                                    onTriggered: app.openFolder(folderBlock.modelData.path) }
                        OMenuItem { text: folderBlock.folded ? app.t.project_unfold : app.t.project_fold
                                    iconName: folderBlock.folded ? "expand" : "collapse"
                                    onTriggered: app.toggleProjectFold(folderBlock.modelData.path) }
                        Rectangle { width: parent ? parent.width : 0; height: 1; color: side.c.hairline }
                        OMenuItem { text: app.t.project_remove; iconName: "close"; onTriggered: code.forgetFolder(folderBlock.modelData.path) }
                    }
                }

                Repeater {                   // the sessions: plain rows, the open one as in Chat
                    model: folderBlock.folded ? [] : folderBlock.sessions.slice(0, folderBlock.showAll || side.query ? 50 : 5)
                    AbstractButton {
                        id: sRow
                        required property var modelData
                        readonly property bool current: side.view === "code" && modelData.id === code.session
                        readonly property string doing: code.activity[modelData.id] || ""       // "busy", "asks" or nothing
                        width: folderBlock.width
                        implicitHeight: 34
                        hoverEnabled: true
                        onClicked: side.codeChosen(modelData.folder, modelData.id)
                        Accessible.name: modelData.label + (modelData.unread ? ", " + app.t.unread : "")
                        background: Rectangle {
                            radius: 8
                            color: sRow.current ? side.c.card : sRow.hovered ? side.c.hover : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                            Band {
                                visible: sRow.current
                                anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
                                radius: 1.5
                                color: side.c.famCommunicate
                            }
                        }
                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            onTapped: event => side.codeMenuRequested(sRow.modelData, sRow, event.position.x, event.position.y)
                        }
                        contentItem: RowLayout {
                            spacing: 7
                            Item { implicitWidth: 42 }   // under the folder's name
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: sRow.modelData.label
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                font.weight: sRow.current || sRow.modelData.unread ? Font.DemiBold : Font.Normal
                                color: side.c.text
                            }
                            Rectangle {
                                visible: sRow.modelData.unread > 0
                                implicitWidth: 7; implicitHeight: 7; radius: 3.5
                                color: side.c.action
                            }
                            Rectangle {              // Ornis works in it now (shown or not): a beat instead of the time,
                                visible: sRow.doing !== ""          // still and saffron when it waits for you
                                implicitWidth: 7; implicitHeight: 7; radius: 3.5
                                color: sRow.doing === "asks" ? side.c.famOrganize : side.c.famCommunicate
                                opacity: 1
                                SequentialAnimation on opacity {
                                    running: sRow.doing === "busy" && parent.visible && Qt.styleHints.reduceMotion !== true
                                    loops: Animation.Infinite
                                    NumberAnimation { from: 1; to: 0.3; duration: 650; easing.type: Easing.InOutSine }
                                    NumberAnimation { from: 0.3; to: 1; duration: 650; easing.type: Easing.InOutSine }
                                }
                            }
                            Icon { visible: sRow.modelData.pinned && !sRow.hovered; name: "pushpin"; size: 12; color: side.c.faint }
                            Text {                   // today its time, else its day (« 04/11 »): the title keeps the room
                                textFormat: Text.PlainText
                                visible: sRow.doing === "" && !sRow.hovered
                                text: String(sRow.modelData.when || "").split(" ")[0]
                                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                font.features: { "tnum": 1 }
                                color: side.c.faint
                            }
                            OButton {
                                id: sMore
                                visible: sRow.hovered
                                kind: "quiet"; iconName: "more"; iconSize: 15; height_: 24
                                tip: app.t.more
                                onClicked: side.codeMenuRequested(sRow.modelData, sMore, 0, sMore.height + 4)
                            }
                            Item { implicitWidth: 2 }
                        }
                    }
                }
                AbstractButton {             // more of them
                    id: moreSessions
                    visible: !folderBlock.folded && !side.query && folderBlock.sessions.length > 5
                    x: 44
                    implicitHeight: 26
                    implicitWidth: moreLabel.implicitWidth + 16
                    hoverEnabled: true
                    onClicked: folderBlock.showAll = !folderBlock.showAll
                    background: Rectangle { radius: 7; color: moreSessions.hovered ? side.c.hover : "transparent" }
                    contentItem: Text {
                        id: moreLabel
                        textFormat: Text.PlainText
                        leftPadding: 8
                        text: folderBlock.showAll ? app.t.project_show_less : app.t.project_show_more.replace("%1", folderBlock.sessions.length - 5)
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                        color: side.c.accent
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                AbstractButton {             // nothing in it yet: the way to start
                    id: startHere
                    visible: !folderBlock.folded && folderBlock.sessions.length === 0 && !folderBlock.modelData.missing && !side.query
                    width: folderBlock.width
                    implicitHeight: 30
                    hoverEnabled: true
                    onClicked: side.newProjectChat(folderBlock.modelData.path)
                    background: Rectangle { radius: 8; color: startHere.hovered ? side.c.hover : "transparent" }
                    contentItem: RowLayout {
                        spacing: 7
                        Item { implicitWidth: 40 }
                        Icon { name: "plus"; size: 12; color: startHere.hovered ? side.c.accent : side.c.faint }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: app.t.folder_start
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: startHere.hovered ? side.c.accent : side.c.faint
                        }
                    }
                }
            }

            footer: Item {
                width: ListView.view.width
                height: projectList.count > 0 ? openRow.implicitHeight + 14 : 0
                visible: projectList.count > 0
                AbstractButton {             // another folder to work in
                    id: openRow
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    implicitHeight: 34
                    hoverEnabled: true
                    onClicked: side.projectPickRequested()
                    Accessible.name: app.t.projects_add
                    background: Rectangle { radius: 8; color: openRow.hovered ? side.c.hover : "transparent" }
                    contentItem: RowLayout {
                        spacing: 7
                        Item { implicitWidth: 21 }
                        Icon { name: "folderPlus"; size: 15; color: openRow.hovered ? side.c.accent : side.c.muted }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: app.t.projects_add
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: openRow.hovered ? side.c.accent : side.c.muted
                        }
                    }
                }
            }

            Column {                         // no folder yet
                anchors.horizontalCenter: parent.horizontalCenter
                y: 28
                width: parent.width - 20
                spacing: 12
                visible: projectList.count === 0
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 48; height: 48; radius: 14
                    color: side.c.tint
                    Icon { anchors.centerIn: parent; name: "code"; size: 22; color: side.c.tintText }
                }
                Text {
                    textFormat: Text.PlainText
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: side.query ? app.t.no_results : app.t.code_tab_lead
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: side.c.muted
                }
                OButton {
                    visible: !side.query
                    anchors.horizontalCenter: parent.horizontalCenter
                    kind: "secondary"; iconName: "folderPlus"; text: app.t.projects_add
                    onClicked: side.projectPickRequested()
                }
            }
        }

        // sticky Cron block: own scroll, under the folders (clip so expand never covers quota / AccountBar)
        Rectangle {
            id: cronPanel
            Layout.fillWidth: true
            readonly property int cap: Math.max(120, parent.height * 0.38)
            Layout.preferredHeight: Math.min(1 + cronHeader.height + Math.max(cronList.contentHeight, cronList.count ? 8 : 40), cap)
            Layout.maximumHeight: cap
            clip: true
            color: "transparent"
            Column {
                width: parent.width
                Rectangle { width: parent.width; height: 1; color: side.c.hairline }
                RowLayout {
                    id: cronHeader
                    width: parent.width
                    height: 30
                    spacing: 6
                    Item { implicitWidth: 4 }
                    Icon { name: "clock"; size: 13; color: side.c.faint }
                    Text {
                        textFormat: Text.PlainText
                        text: app.t.cron_section
                        font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                        font.capitalization: Font.AllUppercase
                        color: side.c.faint
                    }
                    Item { Layout.fillWidth: true }
                    OButton {
                        kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 24
                        tip: app.t.cron_new
                        onClicked: cron.manage("")
                    }
                    Item { implicitWidth: 2 }
                }
                ListView {
                    id: cronList
                    width: parent.width
                    // Follow the panel's laid-out height (already capped), so expand scrolls instead of overflowing
                    height: Math.max(0, cronPanel.height - cronHeader.height - 1)
                    clip: true
                    spacing: 1
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    model: cron.tasks.filter(t => {
                        if (!side.query) return true
                        const q = side.query.toLowerCase()
                        return (t.title + " " + t.id + " " + (t.scheduleLabel || "")).toLowerCase().indexOf(q) >= 0
                    })
                    delegate: Column {
                        id: cronBlock
                        required property var modelData
                        width: ListView.view.width
                        property bool showAll: false
                        AbstractButton {
                            id: cronHead
                            width: parent.width
                            implicitHeight: 34
                            hoverEnabled: true
                            opacity: modelData.paused ? 0.55 : 1
                            onClicked: cron.toggleExpand(modelData.id)
                            background: Rectangle { radius: 8; color: cronHead.hovered ? side.c.hover : "transparent" }
                            contentItem: RowLayout {
                                spacing: 6
                                Item { implicitWidth: 2 }
                                Icon {
                                    name: "chevronDown"; size: 11; color: side.c.faint
                                    rotation: modelData.expanded ? 0 : -90
                                    Behavior on rotation { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: modelData.title
                                    elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    color: side.c.text
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    visible: !!modelData.pending && !modelData.running
                                    text: app.t.cron_pending
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 10
                                    color: side.c.faint
                                }
                                Rectangle {
                                    visible: modelData.running
                                    implicitWidth: 7; implicitHeight: 7; radius: 3.5
                                    color: side.c.famCommunicate
                                    SequentialAnimation on opacity {
                                        running: parent.visible && Qt.styleHints.reduceMotion !== true
                                        loops: Animation.Infinite
                                        NumberAnimation { from: 1; to: 0.3; duration: 650; easing.type: Easing.InOutSine }
                                        NumberAnimation { from: 0.3; to: 1; duration: 650; easing.type: Easing.InOutSine }
                                    }
                                }
                                OButton {
                                    visible: cronHead.hovered || modelData.running
                                    kind: "quiet"; iconName: "bolt"; iconSize: 14; height_: 24
                                    tip: app.t.cron_run_now
                                    enabled: !modelData.running && !modelData.paused
                                    onClicked: cron.runNow(modelData.id)
                                }
                                OButton {
                                    visible: cronHead.hovered
                                    kind: "quiet"; iconName: "clock"; iconSize: 14; height_: 24
                                    tip: app.t.cron_manage
                                    onClicked: cron.manage(modelData.id)
                                }
                                Item { implicitWidth: 2 }
                            }
                        }
                        Repeater {
                            model: modelData.expanded ? (cronBlock.showAll ? modelData.sessions : modelData.shownSessions) : []
                            AbstractButton {
                                id: cronRun
                                required property var modelData
                                width: cronBlock.width
                                implicitHeight: 30
                                hoverEnabled: true
                                onClicked: cron.openRun(modelData.folder, modelData.id)
                                background: Rectangle {
                                    radius: 8
                                    color: (side.view === "code" && modelData.id === code.session) ? side.c.card
                                           : cronRun.hovered ? side.c.hover : "transparent"
                                }
                                contentItem: RowLayout {
                                    spacing: 6
                                    Item { implicitWidth: 42 }
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: modelData.status === "running" && modelData.summary
                                              ? modelData.summary
                                              : (modelData.when || modelData.summary || modelData.id)
                                        elide: Text.ElideRight
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                        color: side.c.text
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        visible: modelData.status && modelData.status !== "ok"
                                        text: app.t["cron_status_" + modelData.status] || ""
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 10
                                        color: side.c.faint
                                    }
                                    Item { implicitWidth: 4 }
                                }
                            }
                        }
                        AbstractButton {
                            visible: modelData.expanded && modelData.moreSessions > 0
                            x: 44
                            implicitHeight: 24
                            implicitWidth: cronMoreLabel.implicitWidth + 16
                            onClicked: cronBlock.showAll = !cronBlock.showAll
                            contentItem: Text {
                                id: cronMoreLabel
                                textFormat: Text.PlainText
                                leftPadding: 8
                                text: cronBlock.showAll ? app.t.project_show_less
                                      : app.t.project_show_more.replace("%1", modelData.moreSessions)
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                                color: side.c.accent
                            }
                        }
                    }
                    Column {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 8
                        width: parent.width - 16
                        visible: cronList.count === 0
                        Text {
                            textFormat: Text.PlainText
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                            text: app.t.cron_empty
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: side.c.faint
                        }
                    }
                }
            }
        }
        } // ColumnLayout Code + Cron


        QuotaGauge { Layout.fillWidth: true; Layout.leftMargin: 4; onDetailsRequested: side.usageRequested() }
        OMenu {
            id: viewMenu
            parent: side
            implicitWidth: 236
            heading: app.t.list_show
            Repeater {
                model: ["all", "unread", "pinned", "projects", "loose", "pending", "remembered", "jobs", "archived"]
                OMenuItem {
                    required property string modelData
                    visible: (modelData !== "projects" && modelData !== "loose") || projects.items.length > 0
                    text: app.t["filter_" + modelData]
                    iconName: chat.listFilter === modelData ? "check" : ""
                    leftPadding: chat.listFilter === modelData ? 10 : 38
                    onTriggered: chat.setListFilter(modelData)
                }
            }
            Rectangle { width: parent ? parent.width : 0; height: 9; color: "transparent"
                Rectangle { anchors.centerIn: parent; width: parent.width - 12; height: 1; color: side.c.line } }
            Text {
                textFormat: Text.PlainText
                leftPadding: 10; topPadding: 2; bottomPadding: 4
                text: app.t.list_group_by
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: side.c.muted
            }
            Repeater {
                model: app.prefs.local_tools !== false ? ["date", "project", "status"] : ["date", "status"]
                OMenuItem {
                    required property string modelData
                    text: app.t["group_" + modelData]
                    iconName: chat.listGroup === modelData ? "check" : ""
                    leftPadding: chat.listGroup === modelData ? 10 : 38
                    onTriggered: chat.setListGroup(modelData)
                }
            }
        }
        AccountBar {
            Layout.fillWidth: true
            Layout.leftMargin: -4; Layout.rightMargin: -4; Layout.bottomMargin: -6
            name: app.profile.name || ""
            email: app.profile.email || ""
            initials: app.profile.initials || ""
            onSettingsRequested: side.settingsRequested()
            OMenuItem { text: app.t.open_cloud; iconName: "cloud"; onTriggered: app.openCloud("") }
            OMenuItem { text: app.t.quota_more; iconName: "star"; onTriggered: side.usageRequested() }
            OMenuItem { text: app.t.reconnect; iconName: "refresh"; onTriggered: app.openConnect() }
        }
    }

    DropArea {                           // a .ornisbot dropped on the Bots column: the « Importer un bot » window, filled
        id: botDrop
        anchors.fill: parent
        z: 10
        enabled: side.listMode === "projects" && side.codeTab === "bots"
        keys: ["text/uri-list"]
        onEntered: drag => { if (!/\.ornisbot/i.test(String(drag.urls || ""))) drag.accepted = false }
        onDropped: drop => {
            const url = (drop.urls || []).map(String).find(u => /\.ornisbot$/i.test(u))
            if (url) { drop.acceptProposedAction(); side.botImportRequested(app.localPath(url)) }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: 6
            visible: botDrop.containsDrag
            radius: 10
            color: Qt.alpha(side.c.accent, 0.08)
            border.width: 2; border.color: side.c.accent
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                width: parent.width - 24
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: app.t.bots_drop
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                color: side.c.accent
            }
        }
    }

    // unread answers of a bot or a group (it spoke while you were elsewhere)
    component UnreadBadge: Rectangle {
        property int count: 0
        visible: count > 0
        implicitWidth: Math.max(18, badgeText.implicitWidth + 10); implicitHeight: 18
        radius: 9
        color: side.c.famCommunicate
        Text {
            id: badgeText
            textFormat: Text.PlainText
            anchors.centerIn: parent
            text: parent.count > 9 ? "9+" : parent.count
            font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
            color: "white"
        }
    }

    Rectangle {                              // the conversation being dragged, under the pointer
        id: ghost
        visible: side.dragging
        z: 100
        width: Math.min(side.width - 24, ghostText.implicitWidth + 40); height: 30; radius: 8
        color: side.c.card
        border.width: 1; border.color: side.dropTarget ? side.c.famCommunicate : side.c.line
        Drag.active: side.dragging
        Drag.keys: ["ornis-chat"]
        Drag.hotSpot.y: 15
        Row {
            anchors.verticalCenter: parent.verticalCenter
            x: 10
            spacing: 7
            Icon { anchors.verticalCenter: parent.verticalCenter; name: "chat"; size: 14; color: side.c.famCommunicate }
            Text {
                id: ghostText
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, side.width - 70)
                elide: Text.ElideRight
                text: side.dropTarget === "out" ? app.t.section_drop_out : side.dragLabel
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                color: side.c.text
            }
        }
    }
}
