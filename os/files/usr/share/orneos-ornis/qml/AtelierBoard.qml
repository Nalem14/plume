// Bots › Atelier: the room's own panel, when no bot is asked for (the person's desk, the whiteboard). Two tabs:
// Demandes, the bots waiting for the person (« Répondre » opens the bot: the answer is given in its conversation's
// PermissionDock, the same as everywhere), and Semaine des routines, every bot's routines as sticky notes on the
// days of the week (cron.botWeek), moved from one day to another (cron.moveDay, saved as the Manage sheet saves) and
// opened in the Manage sheet (cron.manage, CronSheet). Nothing here talks to a model.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: board
    property string tab: "asks"                  // asks | week
    signal tabChosen(string tab)
    signal botRequested(string id, string tab)   // a bot in the panel (its conversation: its request is there)
    signal foldRequested()
    signal closeRequested()
    readonly property var c: theme.c
    // bots.room is rebuilt at each read: read once per change, and only while the panel shows
    readonly property var roster: visible ? bots.room : []
    readonly property var asking: roster.filter(b => b.asking)
    readonly property var days: String(app.t.atelier_days || "").split(",")
    readonly property int today: { visible; cron.botWeek; return (new Date().getDay() + 6) % 7 }            // 0 = Monday, as the post-its' days
    property string picked: ""                  // a post-it touched: the next day touched receives it
    color: c.bg

    function botOf(id) { return roster.find(b => b.id === id) || null }
    function notes(day) { return cron.botWeek.filter(r => r.day === day) }
    function move(id, day) {
        picked = ""
        const err = cron.moveDay(id, day)
        if (err) toast.show(err)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // the header: the room's name, what it gathers; fold, close
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 16; Layout.rightMargin: 8
            Layout.preferredHeight: 56
            spacing: 4
            Icon { name: "grid"; size: 18; color: board.c.muted }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 6
                spacing: 1
                Text {
                    textFormat: Text.PlainText
                    text: app.t.atelier_title
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: board.c.text
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: app.t.atelier_room_sub
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 11
                    color: board.c.muted
                }
            }
            OButton { kind: "quiet"; iconName: "sidebar"; iconSize: 15; tip: app.t.atelier_pane_hide; onClicked: board.foldRequested() }
            OButton { kind: "quiet"; iconName: "close"; iconSize: 15; tip: app.t.atelier_close; onClicked: board.closeRequested() }
        }

        // the tabs
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10
            spacing: 4
            Repeater {
                model: [{ key: "asks", label: app.t.atelier_tab_asks, icon: "inbox" },
                        { key: "week", label: app.t.atelier_tab_week, icon: "calendar" }]
                AbstractButton {
                    id: tabButton
                    required property var modelData
                    readonly property bool on: board.tab === modelData.key
                    Layout.preferredHeight: 32
                    hoverEnabled: true
                    onClicked: board.tabChosen(modelData.key)
                    Accessible.name: modelData.label
                    contentItem: RowLayout {
                        spacing: 6
                        Icon { name: tabButton.modelData.icon; size: 15; color: tabButton.on ? board.c.text : board.c.muted }
                        Text {
                            textFormat: Text.PlainText
                            text: tabButton.modelData.label
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            font.weight: tabButton.on ? Font.DemiBold : Font.Medium
                            color: tabButton.on ? board.c.text : board.c.muted
                        }
                        Rectangle {                      // a request waits
                            visible: tabButton.modelData.key === "asks" && board.asking.length > 0
                            width: 7; height: 7; radius: 3.5
                            color: board.c.saffron
                        }
                    }
                    leftPadding: 10; rightPadding: 10
                    background: Rectangle {
                        radius: 8
                        color: tabButton.on ? board.c.card : tabButton.hovered ? board.c.hover : "transparent"
                        border.width: tabButton.on ? 1 : 0
                        border.color: board.c.line
                    }
                }
            }
            Item { Layout.fillWidth: true }
        }
        Rectangle { Layout.fillWidth: true; Layout.topMargin: 8; Layout.preferredHeight: 1; color: board.c.hairline }

        // Demandes: who waits for the person, and for what
        ListView {
            id: asks
            objectName: "atelierAsks"
            visible: board.tab === "asks"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            topMargin: 12; bottomMargin: 12; leftMargin: 12; rightMargin: 12
            model: board.asking
            delegate: Rectangle {
                id: ask
                required property var modelData
                width: asks.width - 24
                implicitHeight: askRow.implicitHeight + 24
                radius: 12
                color: board.c.card
                border.width: 1; border.color: board.c.line
                RowLayout {
                    id: askRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 12 }
                    spacing: 10
                    BotFace { Layout.alignment: Qt.AlignTop; size: 30; face: ask.modelData.face || ({}) }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: ask.modelData.title
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                            color: board.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: ask.modelData.askText || app.t.atelier_asks_question
                            wrapMode: Text.Wrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: board.c.muted
                        }
                    }
                    OButton {
                        kind: "primary"; text: app.t.atelier_answer; height_: 30
                        onClicked: board.botRequested(ask.modelData.id, "chat")
                    }
                }
            }
            Text {
                textFormat: Text.PlainText
                visible: asks.count === 0
                anchors.centerIn: parent
                width: parent.width - 48
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: app.t.atelier_asks_empty
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: board.c.muted
            }
        }

        // Semaine des routines: a row per day, the post-its on it
        Flickable {
            id: week
            visible: board.tab === "week"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentHeight: weekCol.implicitHeight + 24
            boundsBehavior: Flickable.StopAtBounds
            interactive: ghost.noteId === ""
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            Column {
                id: weekCol
                x: 12; y: 12
                width: week.width - 24
                spacing: 6
                Text {
                    textFormat: Text.PlainText
                    width: parent.width
                    visible: cron.botWeek.length > 0
                    text: app.t.atelier_week_hint
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 11
                    color: board.c.muted
                    bottomPadding: 4
                }
                Text {
                    textFormat: Text.PlainText
                    width: parent.width
                    visible: cron.botWeek.length === 0
                    topPadding: 40
                    horizontalAlignment: Text.AlignHCenter
                    text: app.t.atelier_week_empty
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: board.c.muted
                }
                Repeater {
                    id: dayRows
                    // -1 every day, 0…6 the days (drop zones); -2 Monday to Friday, -3 other rhythms (shown when used)
                    model: cron.botWeek.length === 0 ? [] : [-1, 0, 1, 2, 3, 4, 5, 6]
                                .concat(board.notes(-2).length ? [-2] : []).concat(board.notes(-3).length ? [-3] : [])
                    Rectangle {
                        id: dayRow
                        required property var modelData
                        readonly property int day: modelData
                        readonly property bool zone: day >= -1
                        readonly property bool target: zone && (ghost.noteId !== "" ? ghost.over === day : board.picked !== "")
                        objectName: "atelierDay" + day
                        width: weekCol.width
                        height: Math.max(44, flow.implicitHeight + 16)
                        radius: 10
                        color: target ? board.c.tint : day === board.today ? board.c.card : "transparent"
                        border.width: 1
                        border.color: target ? board.c.famCommunicate : board.c.line
                        TapHandler {
                            enabled: dayRow.zone && board.picked !== ""
                            onTapped: board.move(board.picked, dayRow.day)
                        }
                        Text {
                            id: dayName
                            textFormat: Text.PlainText
                            x: 10; y: 14
                            width: dayRow.day >= 0 ? 34 : 96
                            text: dayRow.day >= 0 ? (board.days[dayRow.day] || "") : dayRow.day === -1 ? app.t.atelier_week_daily
                                : dayRow.day === -2 ? app.t.atelier_week_weekdays : app.t.atelier_week_other
                            wrapMode: Text.Wrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                            color: dayRow.day === board.today ? board.c.text : board.c.muted
                        }
                        Flow {
                            id: flow
                            x: dayName.x + dayName.width + 8; y: 8
                            width: dayRow.width - x - 8
                            spacing: 6
                            Repeater {
                                model: board.notes(dayRow.day)
                                Rectangle {
                                    id: note
                                    required property var modelData
                                    readonly property var owner: board.botOf(modelData.bot)
                                    readonly property bool isPicked: board.picked === modelData.id
                                    objectName: "atelierNote_" + modelData.id
                                    width: Math.min(flow.width, 160)
                                    height: noteCol.implicitHeight + 12
                                    radius: 6
                                    opacity: ghost.noteId === modelData.id ? 0.35 : modelData.paused ? 0.55 : 1
                                    color: board.c.card
                                    border.width: isPicked ? 2 : 1
                                    border.color: isPicked ? board.c.famCommunicate : board.c.line
                                    Rectangle {               // the bot's colour, as the corner of a sticky note
                                        width: 4; height: parent.height - 8; x: 4; y: 4; radius: 2
                                        color: (note.owner && note.owner.face && note.owner.face.color) || board.c.muted
                                    }
                                    Column {
                                        id: noteCol
                                        x: 14; y: 6
                                        width: note.width - 20
                                        spacing: 1
                                        Text {
                                            textFormat: Text.PlainText
                                            width: parent.width
                                            text: note.modelData.title
                                            elide: Text.ElideRight
                                            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                                            color: board.c.text
                                        }
                                        Text {
                                            textFormat: Text.PlainText
                                            width: parent.width
                                            text: (note.owner ? note.owner.title : "") + (note.modelData.time ? " · " + note.modelData.time
                                                  : note.modelData.scheduleLabel ? " · " + note.modelData.scheduleLabel : "")
                                            elide: Text.ElideRight
                                            font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                            color: board.c.muted
                                        }
                                    }
                                    OButton {                 // touched: its Manage sheet
                                        visible: note.isPicked
                                        anchors { right: parent.right; top: parent.top; margins: 2 }
                                        kind: "quiet"; iconName: "edit"; iconSize: 13; height_: 24
                                        tip: app.t.bots_edit || ""
                                        onClicked: { board.picked = ""; cron.manage(note.modelData.id) }
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        anchors.rightMargin: note.isPicked ? 28 : 0
                                        cursorShape: note.modelData.day === -3 ? Qt.PointingHandCursor : Qt.OpenHandCursor
                                        preventStealing: true
                                        property point start
                                        onPressed: mouse => start = Qt.point(mouse.x, mouse.y)
                                        onPositionChanged: mouse => {
                                            if (note.modelData.day === -3) return
                                            if (ghost.noteId === "" && Math.abs(mouse.x - start.x) + Math.abs(mouse.y - start.y) < 8) return
                                            const p = mapToItem(board, mouse.x, mouse.y)
                                            if (ghost.noteId === "") ghost.begin(note, p)
                                            ghost.follow(p)
                                        }
                                        // the week read again while one was held: nothing stays in the air
                                        Component.onDestruction: if (ghost.noteId === note.modelData.id) ghost.end()
                                        onCanceled: ghost.end()
                                        onReleased: {
                                            if (ghost.noteId === "") return
                                            const day = ghost.over, id = ghost.noteId
                                            ghost.end()
                                            if (day !== -99) board.move(id, day)
                                        }
                                        onClicked: {
                                            if (note.modelData.day === -3) { cron.manage(note.modelData.id); return }
                                            board.picked = note.isPicked ? "" : note.modelData.id
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // the post-it being dragged, over everything; the day under it lights up
    Rectangle {
        id: ghost
        property string noteId: ""
        property int over: -99
        visible: noteId !== ""
        z: 100
        width: 150; height: ghostText.implicitHeight + 14
        radius: 6
        color: board.c.card
        border.width: 2; border.color: board.c.famCommunicate
        rotation: -3
        Text {
            id: ghostText
            textFormat: Text.PlainText
            anchors { fill: parent; leftMargin: 10; rightMargin: 8; topMargin: 7 }
            elide: Text.ElideRight
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
            color: board.c.text
        }
        function begin(note, p) { noteId = note.modelData.id; ghostText.text = note.modelData.title; board.picked = "" }
        function follow(p) {
            x = p.x - width / 2; y = p.y - height / 2
            over = -99
            for (let i = 0; i < dayRows.count; i++) {
                const row = dayRows.itemAt(i)
                if (!row || !row.zone) continue
                const q = row.mapFromItem(board, p.x, p.y)
                if (q.x >= 0 && q.y >= 0 && q.x <= row.width && q.y <= row.height) { over = row.day; break }
            }
        }
        function end() { noteId = ""; over = -99 }
    }
}
