// Bots › Atelier: the same bots as the list, living in a room (maquette: design/maquettes/atelier-bots.html).
// Only another way in: a bot opens in the CodeView set beside this view (OrnisView), its tabs are BenchPanel's.
// Nothing here talks to a model: the room's life is drawn, never asked (no AI call, no cost). The room: AtelierRoom.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: atelier
    property bool paneShown: false              // the panel beside the room (the open bot's CodeView, or AtelierBoard)
    property bool paneAvailable: code.bot !== ""   // something to show in it
    signal botRequested(string id, string tab)  // open a bot in the panel, on a tab (chat, routines, files…)
    signal botMenuRequested(string id, Item item, real x, real y)   // a bot touched: its quick card (the bot's menu)
    signal hint(string text)
    signal createRequested()                    // the door: a new bot
    signal listRequested()                      // back to the list view
    signal paneToggled()
    signal roomTabRequested(string tab)         // the room's panel: asks (the person's desk), week (the whiteboard)
    readonly property var c: theme.c
    // bots.room is rebuilt at each read (every profile from disk) and changes at each streamed word: read only while
    // the Atelier shows; hidden, the room keeps the last rows (shown again, nobody walks in anew)
    property var rows: []
    readonly property var live: visible ? bots.room : null
    onLiveChanged: if (live) rows = live
    color: c.bg

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // the header: title, new bot, list view, panel
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20; Layout.rightMargin: 12
            Layout.preferredHeight: 56
            spacing: 6
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Text {
                    textFormat: Text.PlainText
                    text: app.t.atelier_title
                    font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.DemiBold
                    color: atelier.c.text
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: app.t.atelier_sub
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: atelier.c.muted
                }
            }
            OButton { kind: "quiet"; iconName: "plus"; iconSize: 15; tip: app.t.bots_new; onClicked: atelier.createRequested() }
            OButton {
                objectName: "atelierCalm"
                kind: "quiet"; iconName: app.prefs.atelier_calm === true ? "play" : "pause"; iconSize: 15
                tip: app.prefs.atelier_calm === true ? app.t.atelier_calm_off : app.t.atelier_calm_on
                onClicked: app.setPref("atelier_calm", app.prefs.atelier_calm !== true)
            }
            Item {
                implicitWidth: asksButton.implicitWidth; implicitHeight: asksButton.implicitHeight
                OButton {
                    id: asksButton
                    kind: "quiet"; iconName: "inbox"; iconSize: 15; tip: app.t.atelier_tab_asks
                    onClicked: atelier.roomTabRequested("asks")
                }
                Rectangle {                             // a request waits
                    visible: atelier.rows.some(b => b.asking)
                    anchors { right: parent.right; top: parent.top; margins: 5 }
                    width: 7; height: 7; radius: 3.5
                    color: atelier.c.saffron
                }
            }
            OButton { objectName: "atelierWeek"; kind: "quiet"; iconName: "calendar"; iconSize: 15; tip: app.t.atelier_tab_week; onClicked: atelier.roomTabRequested("week") }
            OButton { kind: "quiet"; iconName: "list"; iconSize: 15; tip: app.t.atelier_list; onClicked: atelier.listRequested() }
            OButton {
                objectName: "atelierPaneToggle"
                visible: atelier.paneAvailable
                kind: "quiet"; iconName: "sidebar"; iconSize: 15
                tip: atelier.paneShown ? app.t.atelier_pane_hide : app.t.atelier_pane_show
                onClicked: atelier.paneToggled()
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: atelier.c.hairline }

        // the room: the bots at their desks (AtelierRoom), touched to open them beside it
        Item {
            id: roomArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            AtelierRoom {
                id: room
                objectName: "atelierRoom"
                anchors.fill: parent
                rows: atelier.rows
                visible: atelier.rows.length > 0
                calm: app.prefs.atelier_calm === true || Qt.styleHints.reduceMotion === true
                onBotClicked: (id, x, y) => atelier.botMenuRequested(id, room, x, y)
                onDeskClicked: (id, tab) => atelier.botRequested(id, tab)
                onShelfClicked: code.bot !== "" ? atelier.botRequested(code.bot, "files") : atelier.hint(app.t.atelier_shelf_hint)
                onDoorClicked: atelier.createRequested()
                onYouClicked: atelier.roomTabRequested("asks")
                onBoardClicked: atelier.roomTabRequested("week")
                onHint: text => atelier.hint(text)
            }

            EmptyState {
                anchors.fill: parent
                visible: atelier.rows.length === 0
                iconName: "bot"
                title: app.t.atelier_empty_title
                lead: app.t.atelier_empty_lead
                actionText: app.t.bots_new
                actionIcon: "plus"
                onActivated: atelier.createRequested()
            }
        }
    }
}
