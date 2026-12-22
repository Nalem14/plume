// « Parler dans Meet… »: the Meet conversations where the person talks to this bot from anywhere (ornis_core/gateways.py).
// A new conversation of the bot's own (recommended) or one they moderate. Per conversation, its permissions: who can
// wake it (only them, them and people they choose, every member) and when (every message, or only when named or
// answered). Approvals are always theirs alone, asked there (👍 / 👎).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dlg
    property var bot: ({})
    property var gateways: []
    property var rooms: []
    property string roomsProblem: ""
    property bool adding: false
    property string target: "new"           // "new" or a conversation's token
    property string newAllow: "owner"
    property string newWake: "all"
    property string newReply: "inline"
    property var newPeople: []
    readonly property var meet: bots.meet
    title: app.t.bots_meet_title.replace("%1", bot.title || bot.id || "")
    width: Math.min(560, Overlay.overlay ? Overlay.overlay.width - 48 : 560)

    function openFor(b) {
        bot = b
        target = "new"
        newAllow = "owner"; newWake = "all"; newReply = "inline"; newPeople = []
        reload()
        adding = gateways.length === 0
        rooms = []
        roomsProblem = ""
        meet.refresh()
        meet.listRooms()
        open()
    }
    function reload() { gateways = meet.ofBot(bot.id || ""); mirror = meet.mirrorOf(bot.id || "") }
    // « Tout renvoyer ici »: what the bot says elsewhere (Plume, routines, groups, notifications) also posted in one
    // of its conversations (12/12)
    property var mirror: ({})
    readonly property var mirrorKinds: [["person", app.t.bots_meet_mirror_person], ["routine", app.t.bots_meet_mirror_routine],
                                        ["group", app.t.bots_meet_mirror_group], ["notice", app.t.bots_meet_mirror_notice]]
    function setMirror(gid, kinds) { meet.setMirror(bot.id || "", gid, kinds); mirror = meet.mirrorOf(bot.id || "") }
    function plural(text, n) {
        const p = String(text).split("|")
        return (n === 1 ? p[0] : (p[1] || p[0])).replace("%1", n)
    }
    function whoLabel(g) {
        return g.allow === "members" ? app.t.bots_meet_who_members
             : g.allow === "people" ? plural(app.t.bots_meet_people_short, (g.people || []).length)
             : app.t.bots_meet_who_owner
    }

    Connections {
        target: dlg.meet
        function onChanged() { if (dlg.visible) {
            const had = dlg.gateways.length             // the form closes once its conversation is there, not at any news
            dlg.reload()
            if (dlg.gateways.length > had) dlg.adding = false
        } }
        function onRoomsListed(found, why) { dlg.rooms = found; dlg.roomsProblem = why }
    }

    // who can wake the bot in one conversation, and when; the people of the conversation listed on demand
    component Permissions: ColumnLayout {
        id: perms
        property string token: ""
        property string allow: "owner"
        property string wake: "all"
        property string reply: "inline"
        property var people: []
        property bool canChoose: true        // a new conversation of its own has nobody else yet
        property var candidates: []
        property bool loading: false
        signal allowPicked(string value)
        signal wakePicked(string value)
        signal replyPicked(string value)
        signal peoplePicked(var list)
        Layout.fillWidth: true
        spacing: 6

        function load() {
            if (allow !== "people" || !token || !canChoose) return
            loading = true
            dlg.meet.listPeople(token)
        }
        onAllowChanged: load()
        onTokenChanged: { candidates = []; load() }
        Component.onCompleted: load()
        Connections {
            target: dlg.meet
            function onPeopleListed(tok, rows, why) { if (tok === perms.token) { perms.candidates = rows; perms.loading = false } }
        }

        Text {
            textFormat: Text.PlainText
            text: app.t.bots_meet_who
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        OComboBox {
            id: whoBox
            Layout.fillWidth: true
            enabled: dlg.meet.busy === ""
            model: [
                { text: app.t.bots_meet_who_owner, value: "owner" },
                { text: app.t.bots_meet_who_people, value: "people" },
                { text: app.t.bots_meet_who_members, value: "members" }
            ]
            Component.onCompleted: select(perms.allow)
            onActivated: perms.allowPicked(currentValue)
            Connections { target: perms; function onAllowChanged() { whoBox.select(perms.allow) } }
        }
        Text {
            textFormat: Text.PlainText
            visible: perms.allow === "people" && (!perms.canChoose || perms.loading || perms.candidates.length === 0)
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: !perms.canChoose ? app.t.bots_meet_people_later
                : perms.loading ? app.t.bots_meet_people_loading : app.t.bots_meet_people_empty
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
        }
        Repeater {
            model: perms.allow === "people" && perms.canChoose ? perms.candidates : []
            RowLayout {
                id: personRow
                required property var modelData
                Layout.fillWidth: true
                Layout.leftMargin: 4
                Icon { name: "user"; size: 14; color: theme.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: personRow.modelData.name
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text
                }
                OSwitch {
                    checked: (perms.people || []).indexOf(personRow.modelData.id) >= 0
                    enabled: dlg.meet.busy === ""
                    Accessible.name: personRow.modelData.name
                    onToggled: {
                        const list = (perms.people || []).filter(p => p !== personRow.modelData.id)
                        if (checked) list.push(personRow.modelData.id)
                        perms.peoplePicked(list)
                    }
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            Layout.topMargin: 4
            text: app.t.bots_meet_wake
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        OComboBox {
            id: wakeBox
            Layout.fillWidth: true
            enabled: dlg.meet.busy === ""
            model: [
                { text: app.t.bots_meet_wake_all, value: "all" },
                { text: app.t.bots_meet_wake_mention, value: "mention" }
            ]
            Component.onCompleted: select(perms.wake)
            onActivated: perms.wakePicked(currentValue)
            Connections { target: perms; function onWakeChanged() { wakeBox.select(perms.wake) } }
        }
        Text {
            textFormat: Text.PlainText
            visible: perms.wake === "mention"
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: app.t.bots_meet_wake_hint.split("%1").join(dlg.bot.title || dlg.bot.id || "")
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
        }
        // where it answers: in the conversation, or each subject in a thread of its own
        Text {
            textFormat: Text.PlainText
            Layout.topMargin: 4
            text: app.t.bots_meet_reply
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        OComboBox {
            id: replyBox
            Layout.fillWidth: true
            enabled: dlg.meet.busy === ""
            model: [
                { text: app.t.bots_meet_reply_inline, value: "inline" },
                { text: app.t.bots_meet_reply_thread, value: "thread" }
            ]
            Component.onCompleted: select(perms.reply)
            onActivated: perms.replyPicked(currentValue)
            Connections { target: perms; function onReplyChanged() { replyBox.select(perms.reply) } }
        }
        Text {
            textFormat: Text.PlainText
            visible: perms.reply === "thread"
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: app.t.bots_meet_reply_hint.split("%1").join(dlg.bot.title || dlg.bot.id || "")
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
        }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.bots_meet_sub
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
    }

    // ---- the conversations already tied to this bot
    Repeater {
        model: dlg.gateways
        Rectangle {
            id: gwRow
            required property var modelData
            property bool open_: dlg.gateways.length === 1
            Layout.fillWidth: true
            implicitHeight: gwCol.implicitHeight + 20
            radius: 10
            color: "transparent"
            border.width: 1
            border.color: theme.c.line
            ColumnLayout {
                id: gwCol
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                          leftMargin: 14; rightMargin: 8 }
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Icon { name: "chat"; size: 18; color: gwRow.modelData.alive ? theme.c.accent : theme.c.muted }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: gwRow.modelData.alive ? (gwRow.modelData.roomName || "Meet") : app.t.bots_meet_room_gone
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                            color: gwRow.modelData.alive ? theme.c.text : theme.c.muted
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: dlg.whoLabel(gwRow.modelData) + " · "
                                  + (gwRow.modelData.wake === "mention" ? app.t.bots_meet_wake_mention_short : app.t.bots_meet_wake_all_short)
                                  + (gwRow.modelData.reply === "thread" ? " · " + app.t.bots_meet_reply_thread_short : "")
                                  + (Number(dlg.mirror.gateway || 0) === Number(gwRow.modelData.id) ? " · " + app.t.bots_meet_mirror_badge : "")
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
                        }
                    }
                    OButton {
                        visible: gwRow.modelData.alive
                        kind: "quiet"; iconName: "settings"; tip: app.t.bots_meet_who
                        onClicked: gwRow.open_ = !gwRow.open_
                    }
                    OButton {
                        visible: gwRow.modelData.alive
                        kind: "quiet"; iconName: "link"; tip: app.t.bots_meet_open
                        onClicked: dlg.meet.openRoom(gwRow.modelData.room)
                    }
                    OButton {
                        kind: "quiet"; iconName: "trash"; tip: app.t.bots_meet_remove; danger: true
                        enabled: dlg.meet.busy === ""
                        onClicked: dlg.meet.remove(gwRow.modelData.id)
                    }
                }
                // everything the bot says, also here (one conversation per bot)
                ColumnLayout {
                    id: mirrorBox
                    visible: gwRow.modelData.alive
                    readonly property bool on: Number(dlg.mirror.gateway || 0) === Number(gwRow.modelData.id)
                    Layout.fillWidth: true
                    Layout.rightMargin: 6
                    spacing: 4
                    OSwitch {
                        id: mirrorSwitch
                        objectName: "meetMirror"
                        Layout.fillWidth: true
                        text: app.t.bots_meet_mirror
                        checked: mirrorBox.on
                        enabled: dlg.meet.busy === ""
                        onToggled: dlg.setMirror(checked ? gwRow.modelData.id : 0, checked ? ["person", "routine", "group", "notice"] : [])
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: app.t.bots_meet_mirror_sub
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
                    }
                    Flow {
                        visible: mirrorBox.on
                        Layout.fillWidth: true
                        Layout.topMargin: 2
                        spacing: 6
                        Repeater {
                            model: dlg.mirrorKinds
                            AbstractButton {
                                id: kindChip
                                required property var modelData
                                readonly property bool picked: (dlg.mirror.kinds || []).indexOf(modelData[0]) >= 0
                                implicitHeight: 28
                                leftPadding: 10; rightPadding: 10
                                implicitWidth: kindRow.implicitWidth + leftPadding + rightPadding
                                hoverEnabled: true
                                checkable: true
                                checked: picked
                                Accessible.name: modelData[1]
                                Accessible.checked: picked
                                onClicked: {
                                    const kinds = (dlg.mirror.kinds || []).filter(k => k !== modelData[0])
                                    if (!picked) kinds.push(modelData[0])
                                    dlg.setMirror(kinds.length ? gwRow.modelData.id : 0, kinds)
                                }
                                background: Rectangle {
                                    radius: 14
                                    color: kindChip.picked ? theme.c.tint : kindChip.hovered ? theme.c.hover : "transparent"
                                    border.width: 1; border.color: kindChip.picked ? theme.c.accent : theme.c.line
                                }
                                contentItem: Row {
                                    id: kindRow
                                    spacing: 5
                                    Icon { visible: kindChip.picked; anchors.verticalCenter: parent.verticalCenter; name: "check"; size: 12; color: theme.c.tintText }
                                    Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: kindChip.modelData[1]
                                           font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                                           color: kindChip.picked ? theme.c.tintText : theme.c.text }
                                }
                            }
                        }
                    }
                }
                Permissions {
                    visible: gwRow.modelData.alive && gwRow.open_
                    Layout.rightMargin: 6
                    Layout.bottomMargin: 2
                    token: gwRow.modelData.room
                    allow: gwRow.modelData.allow
                    wake: gwRow.modelData.wake || "all"
                    reply: gwRow.modelData.reply || "inline"
                    people: gwRow.modelData.people || []
                    onAllowPicked: value => dlg.meet.setAllow(gwRow.modelData.id, value)
                    onWakePicked: value => dlg.meet.setWake(gwRow.modelData.id, value)
                    onReplyPicked: value => dlg.meet.setReply(gwRow.modelData.id, value)
                    onPeoplePicked: list => dlg.meet.setPeople(gwRow.modelData.id, list)
                }
            }
        }
    }

    OButton {
        visible: !dlg.adding && dlg.gateways.length > 0
        kind: "quiet"; iconName: "plus"; text: app.t.bots_meet_add_another
        onClicked: dlg.adding = true
    }

    // ---- a new tie
    ColumnLayout {
        visible: dlg.adding
        Layout.fillWidth: true
        spacing: 8
        Repeater {
            model: [
                { key: "new", title: app.t.bots_meet_new, text: app.t.bots_meet_new_sub },
                { key: "existing", title: app.t.bots_meet_existing, text: app.t.bots_meet_existing_sub }
            ]
            AbstractButton {
                id: choice
                required property var modelData
                readonly property bool chosen: modelData.key === "new" ? dlg.target === "new" : dlg.target !== "new"
                Layout.fillWidth: true
                implicitHeight: choiceCol.implicitHeight + 22
                hoverEnabled: true
                onClicked: {
                    if (modelData.key === "new") dlg.target = "new"
                    else if (dlg.target === "new") {
                        const free = dlg.rooms.filter(r => !r.taken)
                        dlg.target = free.length ? free[0].token : ""
                    }
                    dlg.newPeople = []
                }
                Accessible.role: Accessible.RadioButton
                Accessible.checked: chosen
                Accessible.name: modelData.title + ", " + modelData.text
                background: Rectangle {
                    radius: 10
                    color: choice.hovered ? theme.c.hover : "transparent"
                    border.width: choice.chosen ? 2 : 1
                    border.color: choice.chosen ? theme.c.accent : theme.c.line
                }
                contentItem: Item {
                    ColumnLayout {
                        id: choiceCol
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                                  leftMargin: 14; rightMargin: 14 }
                        spacing: 3
                        Text {
                            textFormat: Text.PlainText
                            text: choice.modelData.title
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: choice.modelData.text
                            wrapMode: Text.Wrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
                        }
                    }
                }
            }
        }
        OComboBox {
            id: roomBox
            Layout.fillWidth: true
            visible: dlg.target !== "new"
            model: dlg.rooms.filter(r => !r.taken).map(r => ({ text: r.name || r.token, value: r.token }))
            onActivated: { dlg.target = currentValue; dlg.newPeople = [] }
            onModelChanged: if (dlg.target !== "new") select(dlg.target)
        }
        Text {
            textFormat: Text.PlainText
            visible: dlg.target !== "new" && dlg.rooms.filter(r => !r.taken).length === 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: dlg.roomsProblem === "offline" ? app.t.failed_offline : app.t.bots_meet_no_rooms
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
        }
        Permissions {
            token: dlg.target === "new" ? "" : dlg.target
            canChoose: dlg.target !== "new"
            allow: dlg.newAllow
            wake: dlg.newWake
            reply: dlg.newReply
            people: dlg.newPeople
            onAllowPicked: value => dlg.newAllow = value
            onWakePicked: value => dlg.newWake = value
            onReplyPicked: value => dlg.newReply = value
            onPeoplePicked: list => dlg.newPeople = list
        }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.bots_meet_approvals + " " + app.t.bots_meet_note
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: dlg.adding ? app.t.cancel : app.t.close; onClicked: dlg.close() },
        OButton {
            visible: dlg.adding
            kind: "primary"; iconName: "chat"
            text: dlg.meet.busy === "add" ? app.t.bots_meet_adding : app.t.bots_meet_go
            enabled: dlg.meet.busy === "" && app.connected && (dlg.target === "new" || dlg.target !== "")
            onClicked: dlg.meet.add(dlg.bot.id, dlg.target === "new" ? "" : dlg.target, dlg.newAllow, dlg.newWake,
                                    dlg.target === "new" ? [] : dlg.newPeople, dlg.newReply)
        }
    ]
}
