// The tab « Fils » of a group, in place of the chat: its threads, searched by title, by who started them or by
// their last message, filtered (all, those I follow, those I started), most recent first. Each thread: its title,
// who started it, the last word and when, its replies; a click opens it beside the chat (ThreadPane).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "emoji.js" as Emoji

Rectangle {
    id: threads
    readonly property var c: theme.c
    color: c.bg
    property string filter: ""          // "", followed, mine
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }

    readonly property var all: (meet.extras.threads || []).slice().sort((a, b) => b.activity - a.activity)
    readonly property var counts: ({
        "": all.length,
        followed: all.filter(t => t.followed).length,
        mine: all.filter(t => t.mine).length
    })
    readonly property var shown: {
        const q = Emoji.fold(search.text.trim())
        return all.filter(t => (!q || Emoji.fold(t.title + " " + (t.author || "") + " " + (t.lastText || "")).indexOf(q) >= 0)
                           && (filter === "" || (filter === "followed" ? t.followed : t.mine)))
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 24; anchors.rightMargin: 24; anchors.topMargin: 16
        spacing: 12

        OTextField {
            id: search
            Layout.fillWidth: true
            iconName: "search"
            placeholderText: app.t.threads_find
            Keys.onEscapePressed: text = ""
        }

        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: [{ id: "", text: app.t.anyone_threads }, { id: "followed", text: app.t.threads_followed },
                        { id: "mine", text: app.t.threads_mine }]
                AbstractButton {
                    id: chip
                    required property var modelData
                    readonly property bool on: threads.filter === modelData.id
                    visible: modelData.id === "" || (threads.counts[modelData.id] || 0) > 0
                    implicitHeight: 30
                    implicitWidth: chipText.implicitWidth + 24
                    hoverEnabled: true
                    onClicked: threads.filter = modelData.id
                    background: Rectangle {
                        radius: 15
                        color: chip.on ? threads.c.tint : chip.hovered ? threads.c.hover : "transparent"
                        border.width: 1; border.color: chip.on ? threads.c.accentLine : threads.c.hairline
                    }
                    contentItem: Item {
                        Text {
                            id: chipText
                            anchors.centerIn: parent
                            textFormat: Text.PlainText
                            text: chip.modelData.text + "  " + (threads.counts[chip.modelData.id] || 0)
                            font.pixelSize: 13; font.weight: chip.on ? Font.DemiBold : Font.Normal
                            color: chip.on ? threads.c.tintText : threads.c.text
                        }
                    }
                }
            }
        }

        EmptyState {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: threads.shown.length === 0
            iconName: "chat"
            title: threads.all.length ? app.t.threads_no_match : app.t.threads_none
            actionText: threads.all.length ? app.t.clear_filters : ""
            onActivated: { search.text = ""; threads.filter = "" }
        }

        ListView {
            id: list
            visible: threads.shown.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: threads.shown
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: AbstractButton {
                id: row
                required property var modelData
                readonly property bool current: (meet.thread || {}).id === modelData.id
                width: ListView.view.width
                implicitHeight: 64
                hoverEnabled: true
                Accessible.name: modelData.title
                onClicked: meet.openThread(modelData.id, modelData.title)
                background: Rectangle {
                    radius: 10
                    color: row.current ? threads.c.tint : row.hovered ? threads.c.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 12
                    Rectangle {
                        Layout.leftMargin: 6
                        width: 36; height: 36; radius: 10
                        color: Qt.alpha(threads.c.famCommunicate, 0.14)
                        Icon { anchors.centerIn: parent; name: "chat"; size: 18; color: threads.c.famCommunicate }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: row.modelData.title || app.t.threads
                                elide: Text.ElideRight
                                font.pixelSize: 14; font.weight: Font.DemiBold; color: threads.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                text: row.modelData.activity ? app.ago(row.modelData.activity) : ""
                                font.family: "JetBrains Mono"; font.pixelSize: 11; color: threads.c.faint
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: text !== ""
                            textFormat: Text.PlainText
                            text: row.modelData.replies > 0 && row.modelData.lastText
                                  ? (row.modelData.lastAuthor ? row.modelData.lastAuthor + (app.lang === "fr" ? " : " : ": ") : "") + row.modelData.lastText
                                  : (row.modelData.author ? app.t.threads_started_by.replace("%1", row.modelData.author) : "")
                            elide: Text.ElideRight
                            font.pixelSize: 12; color: threads.c.muted
                        }
                    }
                    Rectangle {
                        Layout.rightMargin: 6
                        implicitWidth: repliesText.implicitWidth + 14; implicitHeight: 22; radius: 11
                        color: row.modelData.replies > 0 ? threads.c.tint : "transparent"
                        border.width: row.modelData.replies > 0 ? 0 : 1; border.color: threads.c.hairline
                        Text {
                            id: repliesText
                            anchors.centerIn: parent
                            textFormat: Text.PlainText
                            text: app.plural("replies_count", row.modelData.replies)
                            font.pixelSize: 11; font.weight: Font.DemiBold
                            color: row.modelData.replies > 0 ? threads.c.tintText : threads.c.muted
                        }
                    }
                }
            }
        }
    }
}
