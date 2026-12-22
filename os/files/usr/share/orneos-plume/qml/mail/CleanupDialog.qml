// « Faire le ménage »: the inbox by sender, those who send the most first (newsletters, notifications, shops).
// For each: everything to the archive or the trash at once (« Annuler » as for any move), leave its list
// (List-Unsubscribe of its last message), and « Toujours archiver » (what it sends next goes to the archive as it
// comes). Read from the copy on this computer: nothing is sent anywhere to make the list.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: dialog
    property var senders: []
    property var states: ({})                // address -> unsubscribe state (working, done, none)
    readonly property int total: senders.reduce((n, s) => n + s.count, 0)
    title: plume.t.clean_title
    tint: theme.c.famCommunicate
    width: Math.min(760, parent ? parent.width - 48 : 760)
    height: Math.min(720, parent ? parent.height - 48 : 720)

    function show() {
        reload()
        list.contentY = list.originY
        states = ({})
        open()
    }
    // the list made again after each action: it stays where one was reading
    function reload() {
        const at = list.contentY
        senders = Array.from(mail.cleanupSenders())
        list.forceLayout()
        list.contentY = Math.max(list.originY, Math.min(at, list.originY + list.contentHeight - list.height))
    }
    function size(bytes) {
        return bytes >= 1048576 ? (bytes / 1048576).toLocaleString(Qt.locale(plume.locale), "f", 1) + " " + plume.t.unit_mb
                                : Math.max(1, Math.round(bytes / 1024)) + " " + plume.t.unit_kb
    }
    function setState(email, value) { const s = Object.assign({}, states); s[email] = value; states = s }

    Connections {
        target: mail
        function onCleanupChanged(email, state) { dialog.setState(email, state) }
        function onChanged() { if (dialog.opened) refresh.restart() }
    }
    Timer { id: refresh; interval: 400; onTriggered: dialog.reload() }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: !dialog.senders.length ? plume.t.clean_empty
              : (dialog.senders.length === 1 ? plume.t.clean_lead_one : plume.t.clean_lead).replace("%1", dialog.total).replace("%2", dialog.senders.length)
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }

    ListView {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: 520
        clip: true
        spacing: 6
        model: dialog.senders
        ScrollBar.vertical: ScrollBar {}
        delegate: Rectangle {
            id: line
            required property var modelData
            readonly property string state_: dialog.states[modelData.email] || (modelData.unsubscribed ? "done" : "")
            width: ListView.view.width - 8
            implicitHeight: col.implicitHeight + 20
            radius: 10
            color: theme.c.card
            border.width: 1; border.color: theme.c.hairline
            ColumnLayout {
                id: col
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10; leftMargin: 14 }
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            Layout.fillWidth: true
                            text: line.modelData.name
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
                            color: theme.c.text
                        }
                        Text {
                            Layout.fillWidth: true
                            text: line.modelData.email
                            textFormat: Text.PlainText
                            elide: Text.ElideMiddle
                            font.family: "JetBrains Mono"; font.pixelSize: 11
                            color: theme.c.muted
                        }
                    }
                    // how much: the number, never opened, the room it takes
                    ColumnLayout {
                        spacing: 2
                        Text {
                            textFormat: Text.PlainText
                            Layout.alignment: Qt.AlignRight
                            text: plume.t.clean_count.replace("%1", line.modelData.count)
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                            color: theme.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.alignment: Qt.AlignRight
                            text: (line.modelData.unseen === line.modelData.count ? plume.t.clean_never
                                   : line.modelData.unseen > 0 ? plume.t.clean_unread.replace("%1", line.modelData.unseen) : plume.t.clean_all_read)
                                  + " · " + dialog.size(line.modelData.size)
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: line.modelData.unseen === line.modelData.count ? theme.c.saffronInk : theme.c.muted
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    OButton { height_: 30; iconName: "archive"; text: plume.t.clean_archive_all; onClicked: mail.cleanupMove(line.modelData.email, "archive") }
                    OButton { height_: 30; iconName: "trash"; danger: true; text: plume.t.clean_delete_all; onClicked: mail.cleanupMove(line.modelData.email, "trash") }
                    OButton {
                        visible: !line.modelData.person
                        height_: 30
                        enabled: line.state_ !== "working" && line.state_ !== "done" && line.state_ !== "none"
                        kind: line.state_ === "done" ? "quiet" : "secondary"
                        iconName: line.state_ === "done" ? "check" : "close"
                        text: line.state_ === "working" ? plume.t.unsub_working : line.state_ === "done" ? plume.t.unsub_done
                              : line.state_ === "none" ? plume.t.clean_no_list_short : plume.t.unsubscribe
                        onClicked: mail.cleanupUnsubscribe(line.modelData.email)
                    }
                    OSwitch {
                        text: plume.t.clean_always
                        checked: line.modelData.always
                        onToggled: mail.cleanupAlways(line.modelData.email, checked)
                        ToolTip.visible: hovered; ToolTip.delay: 500; ToolTip.text: plume.t.clean_always_tip
                    }
                }
            }
        }
        EmptyState {
            anchors.centerIn: parent
            visible: dialog.senders.length === 0
            iconName: "check"
            title: plume.t.clean_empty_title
            lead: plume.t.clean_empty
        }
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: plume.t.close; onClicked: dialog.close() }
    ]
}
