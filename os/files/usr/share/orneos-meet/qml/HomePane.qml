// The home of Meet, when no conversation is open, as Meet web's meet-home.js: the day on a card of the family (the
// meetings, who is waiting, a bot waiting for an approval; « Rejoindre » and « Nouvelle réunion »), three ways to start
// (meet now, schedule, a new conversation; keys N, P, C), the meetings of the calendar (« Ouvrir l'agenda »), your bots,
// and what waits for you (mentions, unread conversations of two, invitations from other clouds) with the reminders.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: home
    readonly property var c: theme.c
    readonly property var events: meet.home.events || []
    readonly property var reminders: meet.home.reminders || []
    readonly property int todayCount: events.filter(e => app.day(e.start) === app.t.today && e.end * 1000 > now).length
    readonly property var coming: events.filter(e => e.end * 1000 > now).slice(0, 8)
    readonly property bool anyToday: coming.some(e => app.day(e.start) === app.t.today)
    readonly property var bots: meet.home.bots || []
    readonly property var invitations: meet.home.invitations || []
    readonly property var waiting: meet.waiting
    readonly property bool wide: width > 860
    readonly property bool typing: !!(Window.activeFocusItem && Window.activeFocusItem.hasOwnProperty("cursorPosition"))
    property double now: Date.now()
    // a dialog or a menu is over the home: its keys are not ours
    readonly property bool covered: {
        const over = Overlay.overlay
        for (let i = Window.activeFocusItem; i; i = i.parent) if (i === over) return true
        return false
    }
    signal newConversation()
    signal roomWanted(string token, int id)
    signal callRoom(string token, bool video)
    signal planWanted()
    color: c.bg

    Timer { interval: 30000; running: home.visible; repeat: true; onTriggered: home.now = Date.now() }
    onVisibleChanged: if (visible) meet.loadHome()

    function greeting() {
        const h = new Date().getHours()
        const first = String(app.profile.name || "").split(" ")[0]
        const word = h < 5 ? app.t.hello_night : (h < 18 ? app.t.hello_day : app.t.hello_evening)
        return first ? word + ", " + first : word
    }
    function soon(e) {
        const s = e.start * 1000
        return e.active || (s - home.now < 10 * 60000 && e.end * 1000 > home.now)
    }

    // a way to meet: a card with its glyph on a disc of its colour, two lines
    component Way: AbstractButton {
        id: way
        property string iconName
        property string lead
        property string key
        property color tint: home.c.famCommunicate
        implicitHeight: 104
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        background: Surface {
            raised: true
            radius: 12
            color: way.hovered ? Qt.tint(home.c.card, Qt.alpha(way.tint, theme.dark ? 0.10 : 0.05)) : home.c.card
            Rectangle {
                width: 3; radius: 1.5
                anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 14; bottomMargin: 14 }
                color: way.tint
            }
            Rectangle {
                anchors.fill: parent; anchors.margins: -3
                radius: 15; color: "transparent"
                border.width: 2; border.color: home.c.saffron
                visible: way.visualFocus
            }
        }
        contentItem: RowLayout {
            spacing: 14
            Rectangle {
                Layout.leftMargin: 8
                implicitWidth: 44; implicitHeight: 44; radius: 22
                color: Qt.alpha(way.tint, theme.dark ? 0.22 : 0.12)
                Icon { anchors.centerIn: parent; name: way.iconName; size: 22; color: way.tint; hovered: way.hovered }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: way.text; font.pixelSize: 15; font.weight: Font.DemiBold; color: home.c.text; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: way.lead; font.pixelSize: 13; color: home.c.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
            }
            Rectangle {
                visible: way.key !== ""
                Layout.alignment: Qt.AlignTop
                implicitWidth: 22; implicitHeight: 22; radius: 5
                color: "transparent"; border.width: 1; border.color: home.c.line
                Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: way.key; font.family: "JetBrains Mono"; font.pixelSize: 11; color: home.c.muted }
            }
        }
        leftPadding: 14; rightPadding: 12; topPadding: 12; bottomPadding: 12
    }

    component Heading: Text {
        textFormat: Text.PlainText
        Layout.topMargin: 10
        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
        color: home.c.faint
    }

    Flickable {
        anchors.fill: parent
        contentWidth: width
        contentHeight: column.implicitHeight + 48
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: column
            x: Math.max(20, (parent.width - 920) / 2)
            y: 20
            width: Math.min(920, parent.width - 40)
            spacing: 14

            Hero {
                Layout.fillWidth: true
                tint: home.c.famCommunicate
                kicker: app.day(Math.round(home.now / 1000)) + " · " + app.clock(Math.round(home.now / 1000))
                title: home.greeting()
                meta: [home.todayCount ? app.plural("meetings_today", home.todayCount) : app.t.no_meeting_today,
                       home.waiting.length ? app.plural("waiting_count", home.waiting.length) : "",
                       (home.bots.find(b => b.online && b.waiting) || {}).name ? app.t.bot_waits.replace("%1", home.bots.find(b => b.online && b.waiting).name) : ""]
                      .filter(x => x).join(" · ")
                offline: meet.state === "offline"
                offlineText: app.t.offline
                leading: Rectangle {
                    width: 56; height: 56; radius: 28
                    color: Qt.alpha(home.c.famCommunicate, theme.dark ? 0.22 : 0.12)
                    border.width: 2; border.color: Qt.alpha(home.c.famCommunicate, 0.35)
                    Icon { anchors.centerIn: parent; name: "video"; size: 24; color: home.c.famCommunicate }
                }
                // narrow: the two buttons as icons (their names in the tooltip), the greeting keeps its room
                OButton {
                    objectName: "homeJoin"
                    kind: "secondary"; iconName: "link"; text: home.width < 640 ? "" : app.t.home_join; tip: app.t.home_join
                    onClicked: joinDialog.open()
                }
                OButton {
                    kind: "primary"; iconName: "video"; text: home.width < 640 ? "" : app.t.meet_now; tip: app.t.meet_now
                    onClicked: meet.meetNow(app.t.meeting_of.replace("%1", app.profile.name || ""))
                }
            }

            // our absence, announced or running: its days, its words, changed or deleted from here
            Rectangle {
                id: gone
                objectName: "homeAbsence"
                readonly property var mine: meet.together.mine
                visible: !!mine.line
                Layout.fillWidth: true
                implicitHeight: goneRow.implicitHeight + 20
                radius: 12
                color: home.c.saffronTint
                RowLayout {
                    id: goneRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 16; rightMargin: 10 }
                    spacing: 12
                    Icon { name: "calendar"; size: 20; color: home.c.text }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: gone.mine.line || ""; font.pixelSize: 14; font.weight: Font.DemiBold; color: home.c.text; wrapMode: Text.Wrap }
                        Text {
                            textFormat: Text.PlainText; Layout.fillWidth: true
                            text: [gone.mine.short, gone.mine.message !== gone.mine.short ? gone.mine.message : ""].filter(x => x).join(" · ").replace(/\s+/g, " ")
                            visible: text !== ""; font.pixelSize: 13; color: home.c.muted; elide: Text.ElideRight
                        }
                    }
                    OButton { objectName: "homeAbsenceEdit"; text: app.t.edit; onClicked: meet.together.want("absence", {}) }
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: home.width > 760 ? 3 : 1
                rowSpacing: 12; columnSpacing: 12
                Way {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    iconName: "video"; text: app.t.home_instant; lead: app.t.home_instant_lead; key: "N"
                    onClicked: meet.meetNow(app.t.meeting_of.replace("%1", app.profile.name || ""))
                }
                Way {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    iconName: "calendar"; text: app.t.home_plan; lead: app.t.plan_meeting_lead; key: "P"
                    tint: home.c.famOrganize
                    onClicked: home.planWanted()
                }
                Way {
                    objectName: "homeNewConv"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    iconName: "people"; text: app.t.new_conversation; lead: app.t.home_new_conv_lead; key: "C"
                    tint: home.c.famDocs
                    onClicked: home.newConversation()
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: home.wide ? 2 : 1
                columnSpacing: 20; rowSpacing: 14

                // the meetings, then the bots
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 3
                    Layout.alignment: Qt.AlignTop
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 30             // the two titles on one line, with or without a link beside
                        Heading { text: home.anyToday ? app.t.today : app.t.upcoming; Layout.fillWidth: true }
                        Text {
                            objectName: "homeCalendar"
                            Layout.topMargin: 10
                            text: "<a href='#'>" + app.t.open_calendar + "</a>"
                            textFormat: Text.StyledText; linkColor: home.c.action; font.pixelSize: 13
                            onLinkActivated: app.openCloud("/apps/calendar/")
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                        }
                    }
                    Surface {
                        visible: home.coming.length === 0
                        Layout.fillWidth: true
                        implicitHeight: emptyCol.implicitHeight + 40
                        raised: false
                        color: Qt.alpha(home.c.card, 0.6)
                        ColumnLayout {
                            id: emptyCol
                            anchors.centerIn: parent
                            width: parent.width - 48
                            spacing: 10
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                implicitWidth: 44; implicitHeight: 44; radius: 12
                                color: Qt.alpha(home.c.famCommunicate, theme.dark ? 0.22 : 0.10)
                                Icon { anchors.centerIn: parent; name: "calendar"; size: 20; color: home.c.famCommunicate }
                            }
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.home_no_upcoming; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 13; color: home.c.muted }
                            OButton { Layout.alignment: Qt.AlignHCenter; iconName: "calendar"; height_: 30; text: app.t.home_plan; onClicked: home.planWanted() }
                        }
                    }
                    Repeater {
                        model: home.coming
                        Surface {
                            id: event
                            required property var modelData
                            readonly property bool now: home.soon(modelData)
                            Layout.fillWidth: true
                            implicitHeight: 84
                            gradient: now ? live : null
                            Gradient {
                                id: live
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: Qt.tint(home.c.card, Qt.alpha(home.c.ok, theme.dark ? 0.18 : 0.10)) }
                                GradientStop { position: 0.6; color: home.c.card }
                            }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 18; anchors.rightMargin: 14
                                spacing: 14
                                ColumnLayout {
                                    Layout.preferredWidth: 70
                                    spacing: 0
                                    Text { textFormat: Text.PlainText; text: app.clock(event.modelData.start)
                                           font.family: "JetBrains Mono"; font.pixelSize: 20; font.weight: Font.Medium; font.letterSpacing: -0.6
                                           color: event.now ? home.c.ok : home.c.text }
                                    Text { textFormat: Text.PlainText; text: app.day(event.modelData.start); font.pixelSize: 12; color: home.c.muted
                                           elide: Text.ElideRight; Layout.maximumWidth: 80 }
                                }
                                Rectangle { implicitWidth: 1; Layout.fillHeight: true; Layout.topMargin: 16; Layout.bottomMargin: 16; color: home.c.hairline }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: event.modelData.title; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold; color: home.c.text }
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true
                                           text: event.now ? (event.modelData.active ? app.t.call_ongoing : app.t.starting_soon)
                                                 : app.t.until.replace("%1", app.clock(event.modelData.end)) + (event.modelData.invited ? " · " + app.plural("invited_count", event.modelData.invited) : "")
                                           elide: Text.ElideRight; font.pixelSize: 13; color: event.now ? home.c.okInk : home.c.muted }
                                }
                                OButton {
                                    kind: event.now ? "primary" : "quiet"
                                    iconName: event.now ? "video" : ""
                                    text: event.now ? app.t.join_call : app.t.open
                                    onClicked: event.now ? home.callRoom(event.modelData.token, true) : meet.open(event.modelData.token)
                                }
                            }
                        }
                    }

                    Heading { text: app.t.your_bots; visible: home.bots.length > 0 }
                    Flow {
                        visible: home.bots.length > 0
                        Layout.fillWidth: true
                        spacing: 12
                        Repeater {
                            model: home.bots
                            AbstractButton {
                                id: botCard
                                required property var modelData
                                objectName: "homeBot"
                                width: Math.max(180, (parent.width - 24) / 3)
                                implicitHeight: 72
                                enabled: modelData.alive && modelData.token !== ""
                                hoverEnabled: true
                                Accessible.name: modelData.name
                                onClicked: meet.open(modelData.token)
                                background: Surface { raised: true; radius: 12; color: botCard.hovered ? Qt.tint(home.c.card, Qt.alpha(home.c.famCommunicate, 0.06)) : home.c.card
                                                      opacity: botCard.enabled ? 1 : 0.55 }
                                contentItem: RowLayout {
                                    spacing: 12
                                    BotFace { Layout.leftMargin: 14; face: botCard.modelData.face; size: 40; busy: botCard.modelData.online && botCard.modelData.busy }
                                    ColumnLayout {
                                        Layout.fillWidth: true; Layout.rightMargin: 12
                                        spacing: 2
                                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: botCard.modelData.name; elide: Text.ElideRight; font.pixelSize: 14; font.weight: Font.DemiBold; color: home.c.text }
                                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 12; color: home.c.muted
                                               text: botCard.modelData.room && botCard.modelData.room !== botCard.modelData.name
                                                     ? (botCard.modelData.online ? app.t.bot_online_in : app.t.bot_offline_in).replace("%1", botCard.modelData.room)
                                                     : (botCard.modelData.online ? app.t.bot_online : app.t.bot_offline) }
                                    }
                                }
                            }
                        }
                    }
                }

                // what waits for you, then the reminders
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 2
                    Layout.alignment: Qt.AlignTop
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 30
                        Layout.bottomMargin: 4                 // what follows starts level with the meetings
                        Heading { text: app.t.waiting_you; Layout.fillWidth: true }
                        Text {
                            visible: home.waiting.length > 6
                            Layout.topMargin: 10
                            text: "<a href='#'>" + app.t.see_all_unread + "</a>"
                            textFormat: Text.StyledText; linkColor: home.c.action; font.pixelSize: 13
                            onLinkActivated: meet.setFilter("unread")
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                        }
                    }
                    Repeater {
                        model: home.invitations
                        Surface {
                            id: invite
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: 64; radius: 10
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 10
                                spacing: 10
                                Rectangle { implicitWidth: 36; implicitHeight: 36; radius: 18; color: Qt.alpha(home.c.famCommunicate, 0.14)
                                            Icon { anchors.centerIn: parent; name: "globe"; size: 16; color: home.c.famCommunicate } }
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 1
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: invite.modelData.room; elide: Text.ElideRight; font.pixelSize: 14; font.weight: Font.DemiBold; color: home.c.text }
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 12; color: home.c.muted
                                           text: app.t.invitation_from.replace("%1", invite.modelData.from).replace("%2", invite.modelData.server) }
                                }
                                OButton { kind: "primary"; height_: 28; text: app.t.accept_invitation; onClicked: meet.answerInvitation(invite.modelData.id, true) }
                                OButton { kind: "quiet"; height_: 28; text: app.t.decline; onClicked: meet.answerInvitation(invite.modelData.id, false) }
                            }
                        }
                    }
                    Repeater {
                        model: home.waiting.slice(0, 6)
                        AbstractButton {
                            id: wait
                            required property var modelData
                            objectName: "homeWaiting"
                            Layout.fillWidth: true
                            implicitHeight: 60
                            hoverEnabled: true
                            Accessible.name: modelData.name
                            onClicked: meet.open(modelData.token)
                            background: Surface { radius: 10; color: wait.hovered ? Qt.tint(home.c.card, Qt.alpha(home.c.famCommunicate, 0.06)) : home.c.card }
                            contentItem: RowLayout {
                                spacing: 10
                                RoomAvatar { Layout.leftMargin: 12; size: 36; source: wait.modelData.avatar; name: wait.modelData.name }
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 1
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: wait.modelData.name; elide: Text.ElideRight; font.pixelSize: 14; font.weight: Font.DemiBold; color: home.c.text }
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: wait.modelData.preview; elide: Text.ElideRight; font.pixelSize: 12; color: home.c.muted }
                                }
                                Rectangle {
                                    Layout.rightMargin: 12
                                    implicitWidth: Math.max(22, waitCount.implicitWidth + 12); implicitHeight: 20; radius: 10
                                    color: wait.modelData.mention && wait.modelData.type !== 1 ? home.c.saffron : home.c.action
                                    Text { id: waitCount; textFormat: Text.PlainText; anchors.centerIn: parent; font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Bold
                                           text: wait.modelData.mention && wait.modelData.type !== 1 ? "@" : (wait.modelData.unread > 99 ? "99+" : wait.modelData.unread)
                                           color: wait.modelData.mention && wait.modelData.type !== 1 ? home.c.saffronText : home.c.actionText }
                                }
                            }
                        }
                    }
                    Rectangle {
                        objectName: "homeCaughtUp"
                        visible: home.waiting.length === 0 && home.invitations.length === 0
                        Layout.fillWidth: true
                        implicitHeight: caught.implicitHeight + 28
                        radius: 10
                        color: "transparent"
                        border.width: 1; border.color: home.c.line
                        RowLayout {
                            id: caught
                            anchors.fill: parent; anchors.margins: 14
                            spacing: 12
                            Rectangle { implicitWidth: 36; implicitHeight: 36; radius: 10; color: Qt.alpha(home.c.ok, theme.dark ? 0.24 : 0.14)
                                        Icon { anchors.centerIn: parent; name: "check"; size: 16; color: home.c.ok } }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 2
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.all_caught_up; font.pixelSize: 14; font.weight: Font.DemiBold; color: home.c.text }
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.all_caught_up_lead; wrapMode: Text.WordWrap; font.pixelSize: 12; color: home.c.muted }
                            }
                        }
                    }

                    Heading { text: app.t.reminders; visible: home.reminders.length > 0 }
                    Repeater {
                        model: home.reminders
                        Surface {
                            id: reminder
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: 64
                            radius: 10
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 16; anchors.rightMargin: 12
                                spacing: 12
                                Icon { name: "clock"; size: 18; color: home.c.saffronInk }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: reminder.modelData.name + " · " + app.when(reminder.modelData.at); font.pixelSize: 12; font.weight: Font.DemiBold; color: home.c.saffronInk; elide: Text.ElideRight }
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: reminder.modelData.text; font.pixelSize: 13; color: home.c.body; elide: Text.ElideRight }
                                }
                                OButton {
                                    text: app.t.see; kind: "quiet"
                                    onClicked: home.roomWanted(reminder.modelData.token, reminder.modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // N, P, C as on the web (not while typing, not over a dialog)
    Shortcut { sequence: "N"; enabled: home.visible && !home.typing && !home.covered; onActivated: meet.meetNow(app.t.meeting_of.replace("%1", app.profile.name || "")) }
    Shortcut { sequence: "P"; enabled: home.visible && !home.typing && !home.covered; onActivated: home.planWanted() }
    Shortcut { sequence: "C"; enabled: home.visible && !home.typing && !home.covered; onActivated: home.newConversation() }

    ODialog {
        id: joinDialog
        title: app.t.join_link
        tint: home.c.famDocs
        onOpened: { link.text = ""; link.forceActiveFocus() }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.join_link_help; wrapMode: Text.WordWrap; font.pixelSize: 13; color: home.c.muted }
        OTextField {
            id: link
            Layout.fillWidth: true
            iconName: "link"
            placeholderText: "https://app.orneos.eu/call/…"
            onAccepted: if (joinButton.enabled) joinButton.clicked()
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: link.text.trim().length > 7 && !joinButton.enabled
               text: app.t.join_invalid; wrapMode: Text.WordWrap; font.pixelSize: 12; color: home.c.danger }
        footer: [
            OButton { text: app.t.cancel; onClicked: joinDialog.close() },
            OButton {
                id: joinButton
                kind: "primary"; text: app.t.join_call
                enabled: /^https?:\/\/\S+\/call\/[A-Za-z0-9]+/.test(link.text.trim())
                onClicked: { app.openUrl(link.text.trim()); joinDialog.close() }
            }
        ]
    }
}
