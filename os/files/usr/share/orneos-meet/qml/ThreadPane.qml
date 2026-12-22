// A thread of the conversation (Talk 25), beside the chat: its title, its messages, the composer to answer in it (files,
// GIFs, mentions, a message of the thread answered or changed: each thread keeps what is being written).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: pane
    readonly property var c: theme.c
    signal closeWanted()
    signal forwardWanted(var message)
    color: c.chrome

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 64
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.tint(pane.c.chrome, Qt.alpha(pane.c.famCommunicate, theme.dark ? 0.16 : 0.08)) }
                GradientStop { position: 1; color: pane.c.chrome }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: pane.c.hairline }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 8
                spacing: 10
                Icon { name: "chat"; size: 18; color: pane.c.famCommunicate }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text {
                        textFormat: Text.PlainText
                        text: app.t.thread
                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
                        color: pane.c.famCommunicate
                    }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: meet.thread.title || ""; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold; color: pane.c.text }
                }
                OButton { kind: "quiet"; iconName: "close"; tip: app.t.close; onClicked: pane.closeWanted() }
            }
        }

        ListView {
            id: list
            objectName: "threadList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: meet.threadMessages
            topMargin: 8; bottomMargin: 8
            boundsBehavior: Flickable.StopAtBounds
            ListScrollBar { list: list }      // not ScrollBar.vertical (a loop with the list, ChatPane)
            delegate: MessageRow {
                compact: true; inThread: true
                onImageWanted: (file, album) => threadViewer.show(file, album)
                onReplyWanted: message => composer.replyTo(message)
                onEditWanted: message => composer.edit(message)
                onForwardWanted: message => pane.forwardWanted(message)
                onMentionClicked: (kind, id) => { if (kind === "user" && id !== app.profile.user) meet.openWith(id) }
                // the message answered: here when it is of the thread, else in the conversation
                onQuoteClicked: id => {
                    const i = meet.threadMessages.indexOf(String(id))
                    if (i >= 0) { list.stick = false; list.positionViewAtIndex(i, ListView.Center) } else meet.jumpTo(id)
                }
            }
            // at the end until one reads higher up: what comes then never moves the view
            property bool stick: true
            onMovementEnded: stick = atYEnd
            onCountChanged: toEnd()
            onContentHeightChanged: if (!atYEnd) toEnd()
            onHeightChanged: toEnd()
            function toEnd() { if (stick) { Qt.callLater(atEnd); settle.restart() } }
            // from the last row itself, in one move, as in ChatPane (positionViewAtEnd stops above bottomMargin)
            function atEnd() {
                if (count < 1 || !stick) return
                if (!itemAtIndex(count - 1)) positionViewAtEnd()
                const last = itemAtIndex(count - 1)
                const y = Math.max(originY - topMargin, (last ? last.y + last.height : originY + contentHeight) + bottomMargin - height)
                if (Math.abs(contentY - y) >= 0.5) contentY = y
            }
            Timer { id: settle; interval: 120; onTriggered: list.atEnd() }
            Connections {
                target: meet.threadMessages
                function onModelReset() { list.toEnd() }
            }
            header: Item {
                width: ListView.view.width
                height: visible ? 40 : 0
                visible: !!meet.thread.older
                OButton {
                    anchors.centerIn: parent
                    kind: "quiet"; height_: 30; iconName: "collapse"; text: app.t.thread_older
                    enabled: !meet.thread.loading
                    onClicked: { list.stick = false; meet.loadOlderThread() }
                }
            }
            BusyIndicator { anchors.centerIn: parent; running: list.count === 0 && !!meet.thread.loading; visible: running; implicitWidth: 28; implicitHeight: 28 }
            ColumnLayout {
                anchors.centerIn: parent
                width: parent.width - 48
                visible: !!meet.thread.failed && list.count === 0
                spacing: 10
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.thread_failed; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
                       font.pixelSize: 13; color: pane.c.muted }
                OButton { Layout.alignment: Qt.AlignHCenter; text: app.t.retry; onClicked: meet.retryThread() }
            }
        }

        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: pane.c.hairline }
        Composer {
            id: composer
            objectName: "threadComposer"
            Layout.fillWidth: true
            compact: true
            inThread: true
            thread: meet.thread.token === meet.current ? meet.thread.id || 0 : 0
            visible: meet.room.canPost !== false
        }
    }
    Connections {
        target: meet
        function onExtrasChanged() { if (meet.thread.id !== pane.shown) { pane.shown = meet.thread.id || 0; list.stick = true } }
    }
    property int shown: 0
    readonly property bool typing: composer.typing
    ImageViewer { id: threadViewer }
}
