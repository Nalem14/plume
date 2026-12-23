// One message of the chat. In a conversation of two: ours on the right in Klein, the others on the left on a
// card, with their photo and name on the first of a series. In a group (a workspace, like Slack or Discord):
// no bubbles, every message on the left under its author's photo and name, the time in the margin on hover,
// the row lit on hover and in saffron when it mentions us; a day between two days; Talk's system lines in small in the middle. A row
// carries what answers it (the quoted message), its text, its files (images in preview), a poll, the
// reactions, its thread; a voice message (or any sound) plays here, a GIF moves, a link shows its preview.
// On hover, the quick reactions pinned (👍 👀 🎉 at first), « Répondre » and the rest in a menu (forward, pin,
// Notes, Tâches, remind, translate…). A picture opens in the viewer, another file in this computer's app.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

Item {
    id: row
    readonly property var c: theme.c
    required property var model
    required property int index
    // the row as one JS object (MessageModel.ROW: made once, read at native speed); a list of another kind: as it is
    readonly property var m: model.row !== undefined ? model.row : model
    readonly property bool mine: m.self
    // a group or a public conversation: the lines of a workspace, not bubbles
    readonly property bool channel: meet.room.type === 2 || meet.room.type === 3
    readonly property bool onRight: mine && !channel          // our bubble, on the right in Klein
    // a webhook of the conversation wrote it (MeetWebhooks): its name without Talk's « (Bot) », its picture, a badge
    readonly property var hook: m.actorType === "bots" && (meet.webhooks.items || []).length >= 0 ? meet.webhookOf(m.actorId || "") : null
    // the cards a webhook posted with it (MeetCards, meet.card): drawn instead of their Markdown in the text
    property var card: m.actorType === "bots" && !m.deleted && m.id > 0 ? meet.card(m.id) : ({})
    readonly property bool carded: !!(card && card.embeds && card.embeds.length)
    Connections {
        target: meet
        enabled: row.m.actorType === "bots" && !row.carded
        function onCardReady(id) { if (id === row.m.id) row.card = meet.card(id) }
    }
    // the message's colours (richtext.THEMED): links and mention chips, read on our Klein bubble as on a row
    readonly property var ink: onRight
        ? { acc: "#FFFFFF", quo: "#D6DEF5", chf: "#FFFFFF", chb: String(Qt.tint(c.action, Qt.rgba(1, 1, 1, 0.24))),
            mef: "#FFFFFF", meb: String(Qt.tint(c.action, Qt.rgba(1, 1, 1, 0.24))),
            lin: String(Qt.tint(c.action, Qt.rgba(1, 1, 1, 0.4))), thb: String(Qt.tint(c.action, Qt.rgba(1, 1, 1, 0.16))) }
        : { acc: String(c.action), quo: String(c.muted), chf: String(c.tintText), chb: String(c.tint),
            mef: String(theme.dark ? c.text : c.saffronInk), meb: String(Qt.tint(c.card, Qt.alpha(c.saffron, theme.dark ? 0.4 : 0.38))),
            lin: String(c.accentLine), thb: String(c.hover) }
    // a table or a rule in the message (richtext.BLOCK): its pieces, drawn by MarkdownBlocks; otherwise null and
    // the text is one rich text, as always
    readonly property var blocks: {
        const h = row.m.html || ""
        if (row.m.deleted || h.indexOf("\x03") < 0) return null
        try {
            return row.paint(h).split("\x03").map((p, i) => i % 2 ? JSON.parse(p) : { kind: "html", html: p })
                .filter(b => b.kind !== "html" || b.html !== "")
        } catch (e) { return null }
    }
    function paint(html) { return String(html || "").replace(/~(acc|quo|chf|chb|mef|meb|lin|thb)~/g, (_, k) => row.ink[k]) }
    readonly property bool hovering: hover.hovered || actions.hovered || (!!moreMenu.item && moreMenu.item.opened) || (!!picker.item && picker.item.opened)
    property bool compact: false
    property bool inThread: false
    readonly property bool isVoice: m.voice && m.files.length > 0
    signal replyWanted(var message)
    signal editWanted(var message)
    signal quoteClicked(int id)
    signal mentionClicked(string kind, string id)
    signal imageWanted(var file, var album)
    signal forwardWanted(var message)
    signal threadWanted(var message)
    // who reacted, asked when a reaction is hovered: {emoji: [names]}
    property var reactors: ({})
    Connections {
        target: meet
        function onReactorsRead(id, names) { if (id === row.m.id) row.reactors = names }
    }
    // the first unread when the conversation opened: « Nouveaux messages » above it
    readonly property bool unreadLine: meet.firstUnread > 0 && row.m.id === meet.firstUnread
    // a translation by Ornis, under the bubble
    property int translateRequest: -1
    property string translation: ""
    property bool explained: false          // …or what the message means
    Connections {
        target: ornis
        enabled: row.translateRequest >= 0
        function onAnswered(request, kind, text) { if (request === row.translateRequest) row.translation = text }
        function onFailed(request, kind, message) { if (request === row.translateRequest) { row.translateRequest = -1; app.toast(message) } }
    }

    // the list it is shown in: ListView.view, or the one given by ChatPane's slot (a Loader hides the attached one)
    property Item listView: ListView.view
    width: listView ? listView.width : 400
    // a picture folded into the album of the message before it: shown there
    visible: !m.inAlbum
    // a group: air between two authors (a series of one person stays tight), like Slack
    implicitHeight: m.inAlbum ? 0 : column.implicitHeight + (m.grouped ? 2 : (channel && !m.system ? 18 : 8))
    readonly property var album: m.album || []

    HoverHandler { id: hover }

    ColumnLayout {
        id: column
        width: parent.width
        y: row.m.grouped ? 1 : (row.channel && !row.m.system ? 12 : 6)
        spacing: 4

        // the day (a group: on a line across, like a workspace)
        RowLayout {
            visible: row.m.day !== ""
            Layout.fillWidth: true
            Layout.leftMargin: row.compact ? 8 : 16; Layout.rightMargin: row.compact ? 8 : 16
            Layout.topMargin: 10; Layout.bottomMargin: 6
            spacing: 10
            Rectangle { visible: row.channel; Layout.fillWidth: true; implicitHeight: 1; color: row.c.hairline }
            Item { visible: !row.channel; Layout.fillWidth: true }
            Text { textFormat: Text.PlainText;
                text: row.m.day
                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
                color: dayTap.containsMouse ? row.c.text : row.c.faint
                // a click takes the chat to another date
                MouseArea { id: dayTap; anchors.fill: parent; anchors.margins: -6; enabled: !row.inThread; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: meet.together.want("date", { from: row.m.time || 0 }) }
            }
            Rectangle { visible: row.channel; Layout.fillWidth: true; implicitHeight: 1; color: row.c.hairline }
            Item { visible: !row.channel; Layout.fillWidth: true }
        }

        // « Nouveaux messages »
        RowLayout {
            visible: row.unreadLine
            Layout.fillWidth: true
            Layout.leftMargin: row.compact ? 8 : 16; Layout.rightMargin: row.compact ? 8 : 16
            Layout.topMargin: 6; Layout.bottomMargin: 4
            spacing: 10
            Rectangle { Layout.fillWidth: true; implicitHeight: 2; radius: 1; color: row.c.famCommunicate }
            Rectangle {
                implicitWidth: newText.implicitWidth + 16; implicitHeight: 20; radius: 10
                color: row.c.famCommunicate
                Text {
                    id: newText
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: app.t.new_messages
                    font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
                    color: row.c.bg
                }
            }
        }

        // a line of Talk (joined, left, renamed, started a call…)
        Text {
            visible: row.m.system
            Layout.fillWidth: true
            Layout.leftMargin: 40; Layout.rightMargin: 40
            horizontalAlignment: Text.AlignHCenter
            text: row.paint(row.m.html) + "  <span style='color:" + row.c.faint + "'>" + app.clock(row.m.time) + "</span>"
            textFormat: Text.StyledText
            wrapMode: Text.Wrap
            font.pixelSize: 12
            color: row.c.muted
            linkColor: row.c.muted
            onLinkActivated: link => row.openLink(link)
        }

        RowLayout {
            id: body
            visible: !row.m.system
            Layout.fillWidth: true
            Layout.leftMargin: row.compact ? 8 : (row.channel ? 20 : 16)
            Layout.rightMargin: row.compact ? 8 : 16
            layoutDirection: row.onRight ? Qt.RightToLeft : Qt.LeftToRight
            spacing: row.channel ? 12 : 10

            // the photo, on the first of a series (others' messages only)
            Item {
                visible: !row.onRight
                Layout.alignment: Qt.AlignTop
                implicitWidth: row.channel ? 36 : 32; implicitHeight: row.m.grouped && row.channel ? 18 : implicitWidth
                // one of the conversation's Ornis bots: its face, as in Plume (meet.participants: read again when it loads)
                readonly property var botFace: row.m.actorType === "bots" && (meet.participants || []).length >= 0
                                               ? meet.botFace(row.m.actorId || "") : null
                RoomAvatar {
                    visible: !row.m.grouped && !parent.botFace
                    size: parent.implicitWidth
                    source: row.hook ? row.hook.avatar : row.m.avatar
                    name: row.hook ? row.hook.name : row.m.name
                }
                Loader {
                    id: botFaceLoader
                    active: !row.m.grouped && !!parent.botFace; visible: active
                    readonly property var face: parent.botFace
                    readonly property real faceSize: parent.implicitWidth
                    sourceComponent: Component { BotFace { size: botFaceLoader.faceSize; face: botFaceLoader.face || ({}) } }
                }
                // a group: the time of a message that follows another, in the margin on hover (Slack)
                Text {
                    textFormat: Text.PlainText
                    visible: row.channel && row.m.grouped && row.hovering
                    anchors.right: parent.right; anchors.top: parent.top; anchors.topMargin: 2
                    text: app.clock(row.m.time)
                    font.family: "JetBrains Mono"; font.pixelSize: 10
                    color: row.c.faint
                }
            }

            ColumnLayout {
                id: bubbleColumn
                Layout.maximumWidth: Math.floor(row.channel ? Math.min(row.width - (row.compact ? 16 : 36) - 48, 920)
                                                            : Math.min(row.width * (row.compact ? 0.86 : 0.72), 680))
                Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                spacing: row.channel ? 2 : 3

                // the author and the time: two texts (a span's weight and colour were lost: the time looked bold)
                Row {
                    visible: !row.onRight && !row.m.grouped
                    spacing: 8
                    Text {
                        id: authorName
                        textFormat: Text.PlainText         // a guest names himself
                        text: row.hook ? row.hook.name : row.m.name
                        font.pixelSize: row.channel ? 15 : 13; font.weight: row.channel ? Font.Bold : Font.DemiBold
                        color: row.c.text
                    }
                    Rectangle {
                        visible: !!row.hook
                        anchors.verticalCenter: authorName.verticalCenter
                        implicitWidth: hookBadge.implicitWidth + 10; implicitHeight: hookBadge.implicitHeight + 2
                        radius: 4
                        color: row.c.tint
                        Text { id: hookBadge; anchors.centerIn: parent; textFormat: Text.PlainText; text: app.t.hook_badge
                               font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.3; color: row.c.tintText }
                    }
                    Text {
                        anchors.baseline: authorName.baseline
                        textFormat: Text.PlainText
                        text: app.clock(row.m.time)
                        font.pixelSize: row.channel ? 12 : 11; font.weight: Font.Normal
                        color: row.c.faint
                    }
                }

                // the bubble: ours in Klein (a little light from the top), the others' on a raised card
                Item {
                    id: bubble
                    readonly property bool bare: row.m.emojiOnly && !row.m.parent && !row.m.files.length
                    readonly property bool flat: bare || row.channel        // no bubble around it
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    implicitWidth: Math.min(bubbleColumn.Layout.maximumWidth, Math.max(content.implicitWidth + (flat ? 0 : 24), flat ? 1 : 60))
                    implicitHeight: content.implicitHeight + (flat ? 0 : 16)
                    opacity: row.m.pending ? 0.65 : 1
                    // a right click: the message's menu (« Copier l'image » for the picture under the pointer)
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: point => {
                            row.menuFile = null
                            for (let i = 0; i < fileCards.count; i++) {
                                const card = fileCards.itemAt(i)
                                const p = card ? card.mapFromItem(bubble, point.position.x, point.position.y) : null
                                if (card && card.image && card.contains(p)) row.menuFile = card.file
                            }
                            for (let i = 0; i < albumTiles.count; i++) {
                                const tile = albumTiles.itemAt(i)
                                const p = tile ? tile.mapFromItem(bubble, point.position.x, point.position.y) : null
                                if (tile && tile.contains(p)) row.menuFile = tile.file
                            }
                            if (!row.menuFile) {
                                const pictures = (row.album.length > 1 ? row.album : row.m.files).filter(f => (f.preview || f.local) && String(f.mime).startsWith("image/"))
                                if (pictures.length === 1) row.menuFile = pictures[0]
                            }
                            row.showMenu(bubble)
                        }
                    }
                    Surface {
                        anchors.fill: parent
                        visible: !bubble.flat && !row.mine && !row.m.deleted
                        radius: 16
                        color: row.m.mentioned ? row.c.saffronTint : row.c.card
                        Rectangle {
                            anchors.fill: parent; radius: 16; color: "transparent"
                            border.width: row.m.mentioned || row.m.pinned ? 1.5 : 0
                            border.color: row.m.mentioned ? row.c.saffron : Qt.alpha(row.c.saffron, 0.6)
                        }
                    }
                    Rectangle {
                        anchors.fill: parent
                        visible: !bubble.flat && (row.mine || row.m.deleted)
                        radius: 16
                        color: row.m.deleted ? row.c.hover : row.c.action
                        gradient: row.mine && !row.m.deleted ? ours : null
                        Gradient {
                            id: ours
                            GradientStop { position: 0; color: Qt.lighter(row.c.action, theme.dark ? 1.08 : 1.22) }
                            GradientStop { position: 1; color: row.c.action }
                        }
                    }

                    ColumnLayout {
                        id: content
                        x: bubble.flat ? 0 : 12
                        y: bubble.flat ? 0 : 8
                        width: bubble.width - (bubble.flat ? 0 : 24)
                        spacing: 6

                        // what it answers
                        AbstractButton {
                            visible: !!row.m.parent
                            Layout.fillWidth: true
                            implicitHeight: quote.implicitHeight + 10
                            // a private reply: the message in the conversation it comes from
                            onClicked: row.m.parent && row.m.parent.fromToken ? meet.openAt(row.m.parent.fromToken, row.m.parent.id)
                                                                              : row.quoteClicked(row.m.parent ? row.m.parent.id : 0)
                            background: Rectangle {
                                radius: 8
                                color: row.onRight ? Qt.alpha("white", 0.14) : row.c.hover
                                Rectangle { width: 3; height: parent.height - 8; y: 4; x: 4; radius: 1.5; color: row.onRight ? "white" : row.c.action }
                            }
                            contentItem: ColumnLayout {
                                id: quote
                                spacing: 1
                                Text { textFormat: Text.PlainText;
                                    Layout.fillWidth: true; Layout.leftMargin: 14; Layout.topMargin: 5
                                    text: !row.m.parent ? "" : row.m.parent.fromToken && row.m.parent.fromName
                                          ? row.m.parent.name + " · " + app.t.private_from.replace("%1", row.m.parent.fromName) : row.m.parent.name
                                    font.pixelSize: 12; font.weight: Font.DemiBold
                                    color: row.onRight ? row.c.actionText : row.c.action
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.fillWidth: true; Layout.leftMargin: 14; Layout.bottomMargin: 5; Layout.rightMargin: 8
                                    text: row.m.parent ? (row.m.parent.deleted ? app.t.deleted_message : row.m.parent.text) : ""
                                    font.pixelSize: 12
                                    color: row.onRight ? Qt.alpha(row.c.actionText, 0.85) : row.c.muted
                                    elide: Text.ElideRight
                                    maximumLineCount: 2
                                    wrapMode: Text.Wrap
                                    textFormat: Text.PlainText
                                }
                            }
                        }

                        // a voice message: play, its real waveform (a click moves there), its length, the speed,
                        // and « Texte »: what it says, by Ornis
                        // made only for a voice message (61 items: never for every row shown)
                        Loader {
                            active: row.isVoice; visible: active
                            Layout.preferredWidth: 270
                            sourceComponent: Component {
                                ColumnLayout {
                                    id: voiceBox
                                width: parent ? parent.width : 270
                                    spacing: 6
                                    readonly property bool mine: voice.playing === row.m.key
                                    readonly property var wave: { voice.waveRev; return row.isVoice ? voice.wave(row.m.key, row.m.files[0]) : ({}) }
                                    readonly property var peaks: wave.peaks || []
                                    readonly property string text: { voice.textRev; return row.isVoice ? voice.transcript(row.m.key) : "" }
                                    readonly property bool reading: { voice.textRev; return row.isVoice && voice.transcribing(row.m.key) }
                                    readonly property string textError: { voice.textRev; return row.isVoice ? voice.transcriptError(row.m.key) : "" }
                                    readonly property color ink: row.onRight ? row.c.actionText : row.c.text
                                    readonly property color soft: row.onRight ? Qt.alpha(row.c.actionText, 0.8) : row.c.muted
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10
                                        AbstractButton {
                                            implicitWidth: 36; implicitHeight: 36
                                            enabled: voice.available
                                            onClicked: voice.play(row.m.key, row.m.files[0])
                                            Accessible.name: voiceBox.mine && !voice.isPaused ? app.t.voice_pause : app.t.voice_play
                                            background: Rectangle { radius: 18; color: row.onRight ? Qt.alpha("white", 0.22) : row.c.tint }
                                            contentItem: Item {
                                                BusyIndicator { anchors.centerIn: parent; running: voice.loading === row.m.key; visible: running; implicitWidth: 22; implicitHeight: 22 }
                                                Icon {
                                                    anchors.centerIn: parent; visible: voice.loading !== row.m.key
                                                    name: voiceBox.mine && !voice.isPaused ? "pause" : "play"; size: 16
                                                    color: row.onRight ? row.c.actionText : row.c.tintText
                                                }
                                            }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 4
                                            // the peaks of the file itself (before they are read: a quiet flat line)
                                            Item {
                                                id: waveArea
                                                Layout.fillWidth: true
                                                implicitHeight: 24
                                                Row {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    spacing: 2
                                                    Repeater {
                                                        model: 36
                                                        Rectangle {
                                                            required property int index
                                                            readonly property real level: voiceBox.peaks.length ? voiceBox.peaks[index] : 0.12
                                                            width: Math.max(2, (waveArea.width - 70) / 36); radius: width / 2
                                                            height: 3 + 20 * level
                                                            anchors.verticalCenter: parent.verticalCenter
                                                            Behavior on height { NumberAnimation { duration: 180 } }
                                                            color: {
                                                                const done = voiceBox.mine && (index + 0.5) / 36 <= voice.progress
                                                                return row.onRight ? (done ? "white" : Qt.alpha("white", 0.45)) : (done ? row.c.action : row.c.accentLine)
                                                            }
                                                        }
                                                    }
                                                }
                                                MouseArea {
                                                    anchors.fill: parent
                                                    enabled: voice.available
                                                    cursorShape: Qt.PointingHandCursor
                                                    onClicked: mouse => voice.seek(row.m.key, row.m.files[0], mouse.x / width)
                                                }
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true
                                                spacing: 8
                                                Text { textFormat: Text.PlainText
                                                    text: voiceBox.mine ? app.duration(voice.position) + " / " + app.duration(voice.duration || Math.round((voiceBox.wave.ms || 0) / 1000))
                                                          : voiceBox.wave.ms ? app.duration(Math.max(1, Math.round(voiceBox.wave.ms / 1000))) : app.t.voice_message
                                                    font.family: "JetBrains Mono"; font.pixelSize: 11
                                                    color: voiceBox.soft
                                                }
                                                Item { Layout.fillWidth: true }
                                                // the speed, while it plays: 1× → 1.5× → 2×
                                                AbstractButton {
                                                    visible: voiceBox.mine
                                                    implicitWidth: speedText.implicitWidth + 12; implicitHeight: 18
                                                    onClicked: voice.cycle_speed()
                                                    Accessible.name: app.t.voice_speed
                                                    ToolTip.visible: hovered; ToolTip.text: app.t.voice_speed; ToolTip.delay: 500
                                                    background: Rectangle { radius: 9; color: row.onRight ? Qt.alpha("white", 0.22) : row.c.tint }
                                                    contentItem: Text {
                                                        id: speedText
                                                        textFormat: Text.PlainText
                                                        text: Number(voice.speed).toLocaleString(Qt.locale(), "f", voice.speed % 1 ? 1 : 0) + "×"
                                                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.DemiBold
                                                        color: row.onRight ? row.c.actionText : row.c.tintText
                                                    }
                                                }
                                                AbstractButton {
                                                    visible: !voiceBox.text && !row.m.pending
                                                    implicitWidth: textLabel.implicitWidth + 12; implicitHeight: 18
                                                    enabled: !voiceBox.reading
                                                    onClicked: voice.transcribe(row.m.key, row.m.files[0])
                                                    ToolTip.visible: hovered; ToolTip.text: app.t.voice_text_tip; ToolTip.delay: 500
                                                    background: Rectangle { radius: 9; color: parent.hovered ? (row.onRight ? Qt.alpha("white", 0.22) : row.c.hover) : "transparent" }
                                                    contentItem: Text {
                                                        id: textLabel
                                                        textFormat: Text.PlainText
                                                        text: voiceBox.reading ? app.t.voice_text_working : app.t.voice_text
                                                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                                        font.pixelSize: 11; font.weight: Font.DemiBold
                                                        color: voiceBox.soft
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    TextEdit {
                                        visible: voiceBox.text !== "" || voiceBox.textError !== ""
                                        Layout.fillWidth: true
                                        text: voiceBox.text || voiceBox.textError
                                        textFormat: TextEdit.PlainText
                                        readOnly: true; selectByMouse: true
                                        wrapMode: TextEdit.Wrap
                                        font.pixelSize: 13; font.italic: voiceBox.textError !== ""
                                        color: voiceBox.textError ? (row.onRight ? voiceBox.soft : row.c.danger) : voiceBox.ink
                                    }
                                }
                            }
                        }

                        // the files
                        // pictures sent together (an album, WhatsApp-like): 2 side by side, 3 as one large and two, 4 and
                        // more as a square of four with « +N » on the last
                        Item {
                            id: albumGrid
                            visible: row.album.length > 1
                            readonly property int n: row.album.length
                            readonly property real gap: 3
                            readonly property real half: (width - gap) / 2
                            Layout.fillWidth: true
                            Layout.preferredWidth: 320
                            implicitWidth: 320
                            implicitHeight: !visible ? 0 : n === 2 ? 200 : n === 3 ? 180 + gap + half : 2 * half + gap
                            function tile(i) {
                                if (n === 2) return Qt.rect(i * (half + gap), 0, half, 200)
                                if (n === 3) return i === 0 ? Qt.rect(0, 0, width, 180) : Qt.rect((i - 1) * (half + gap), 180 + gap, half, half)
                                return Qt.rect((i % 2) * (half + gap), Math.floor(i / 2) * (half + gap), half, half)
                            }
                            Repeater {
                                id: albumTiles
                                model: albumGrid.visible ? row.album.slice(0, 4) : []
                                delegate: AbstractButton {
                                    id: tileButton
                                    required property var modelData
                                    required property int index
                                    readonly property rect r: albumGrid.tile(index)
                                    readonly property var file: modelData
                                    readonly property bool image: true
                                    x: r.x; y: r.y; width: r.width; height: r.height
                                    hoverEnabled: true
                                    Accessible.name: modelData.name || ""
                                    onClicked: row.imageWanted(modelData, row.album)
                                    contentItem: Item {
                                        clip: true
                                        Image {
                                            anchors.fill: parent
                                            source: tileButton.modelData.local ? tileButton.modelData.local : pictures.url("image://meet/preview/" + tileButton.modelData.id, 480, pictures.rev)
                                            sourceSize: Qt.size(480, 480)
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            Rectangle { anchors.fill: parent; color: row.c.hover; visible: parent.status !== Image.Ready }
                                        }
                                        Rectangle {
                                            anchors.fill: parent
                                            visible: tileButton.index === 3 && albumGrid.n > 4
                                            color: Qt.alpha("#0A192F", 0.55)
                                            Text {
                                                textFormat: Text.PlainText
                                                anchors.centerIn: parent
                                                text: "+" + (albumGrid.n - 3)
                                                font.pixelSize: 26; font.weight: Font.DemiBold; color: "white"
                                            }
                                        }
                                        Rectangle { anchors.fill: parent; color: "white"; opacity: tileButton.hovered ? 0.08 : 0 }
                                    }
                                    background: Item {}
                                }
                            }
                        }

                        Repeater {
                            id: fileCards
                            model: row.isVoice || row.album.length > 1 ? [] : row.m.files
                            delegate: FileCard {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.maximumWidth: video ? implicitWidth : Number.POSITIVE_INFINITY
                                Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                                file: modelData
                                mine: row.onRight
                                onOpened: row.openFile(modelData)
                                onSaveWanted: row.saveFile(modelData)
                            }
                        }
                        // what a video capsule says (« Texte » on the video), by Ornis
                        Repeater {
                            model: row.isVoice || row.album.length > 1 ? [] : row.m.files.filter(f => !!f.id && /^video\//.test(String(f.mime || "")))
                            delegate: TextEdit {
                                required property var modelData
                                readonly property string key: "f" + modelData.id
                                readonly property string said: { voice.textRev; return voice.transcript(key) || voice.transcriptError(key) }
                                visible: said !== ""
                                Layout.fillWidth: true
                                text: said
                                textFormat: TextEdit.PlainText
                                readOnly: true; selectByMouse: true
                                wrapMode: TextEdit.Wrap
                                font.pixelSize: 13
                                color: row.onRight ? row.c.actionText : row.c.text
                            }
                        }

                        // the text: with a table or a rule, its pieces
                        MarkdownBlocks {
                            visible: !!row.blocks && !row.carded
                            Layout.fillWidth: true
                            maxWidth: bubbleColumn.Layout.maximumWidth - (bubble.flat ? 0 : 24)
                            blocks: row.blocks || []
                            fontSize: row.channel ? 14.5 : 14
                            textColor: row.onRight ? row.c.actionText : row.c.body
                            lineColor: row.ink.lin
                            headColor: row.ink.thb
                            selectionColor: row.onRight ? Qt.alpha("white", 0.35) : row.c.tint
                            selectedTextColor: row.onRight ? row.c.actionText : row.c.text
                            onLinkActivated: link => row.openLink(link)
                        }
                        TextEdit {
                            visible: !row.blocks && !row.carded && text !== "" && row.m.html !== "" && (row.m.gif === "" || gifImage.status === AnimatedImage.Error)
                            Layout.fillWidth: true
                            Layout.preferredWidth: Math.min(Math.ceil(implicitWidth), bubbleColumn.Layout.maximumWidth - (bubble.flat ? 0 : 24))
                            // wrapped from the start at the width the layout will give it: the row has its height
                            // when the list makes it (EmbedCard says why)
                            // whole pixels: the layout rounds 376.2 to 376, one word went to a second line, then back
                            width: Layout.preferredWidth
                            text: row.m.deleted ? "<i>" + app.t.deleted_message + "</i>" : row.blocks ? "" : row.paint(row.m.html)
                            textFormat: TextEdit.RichText
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.Wrap
                            font.pixelSize: bubble.bare ? 34 : (row.channel ? 14.5 : 14)
                            color: row.m.deleted ? row.c.muted : (row.onRight ? row.c.actionText : row.c.body)
                            selectionColor: row.onRight ? Qt.alpha("white", 0.35) : row.c.tint
                            selectedTextColor: row.onRight ? row.c.actionText : row.c.text
                            onLinkActivated: link => row.openLink(link)
                            HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                        }

                        // a webhook's message with cards: its own text, then its cards
                        TextEdit {
                            visible: row.carded && !!row.card.html          // a rich text's « text » is never empty
                            Layout.fillWidth: true
                            Layout.preferredWidth: Math.min(Math.ceil(implicitWidth), bubbleColumn.Layout.maximumWidth - (bubble.flat ? 0 : 24))
                            width: Layout.preferredWidth
                            text: row.carded && row.card.html ? row.paint(row.card.html) : ""
                            textFormat: TextEdit.RichText
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.Wrap
                            font.pixelSize: row.channel ? 14.5 : 14
                            color: row.c.body
                            selectionColor: row.c.tint
                            selectedTextColor: row.c.text
                            onLinkActivated: link => row.openLink(link)
                            HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                        }
                        Repeater {
                            model: row.carded ? row.card.embeds : []
                            EmbedCard {
                                required property var modelData
                                embed: modelData
                                host: row
                                maxWidth: bubbleColumn.Layout.maximumWidth - (bubble.flat ? 0 : 24)
                                Layout.topMargin: 2
                            }
                        }

                        // a GIF of Giphy (sent as its link, like Talk web): it moves here
                        AnimatedImage {
                            id: gifImage
                            visible: row.m.gif !== ""
                            property string file: row.m.gif ? meet.gif(row.m.gif, false) : ""
                            Connections {
                                target: meet
                                enabled: row.m.gif !== "" && gifImage.file === ""
                                function onGifReady(id) { if (id === row.m.gif) gifImage.file = meet.gif(row.m.gif, false) }
                            }
                            Layout.preferredWidth: 260
                            Layout.preferredHeight: status === AnimatedImage.Ready && sourceSize.width ? 260 * sourceSize.height / sourceSize.width : 180
                            source: file
                            fillMode: Image.PreserveAspectFit
                            playing: row.visible && Qt.application.state === Qt.ApplicationActive
                            Rectangle { anchors.fill: parent; radius: 10; color: row.c.hover; visible: parent.status !== AnimatedImage.Ready
                                Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: "GIF"; font.family: "JetBrains Mono"; font.pixelSize: 12; color: row.c.faint } }
                        }

                        // a poll
                        Loader {
                            active: !!row.m.poll; visible: active
                            Layout.fillWidth: true
                            sourceComponent: Component { PollCard {
                                width: parent ? parent.width : implicitWidth
                                pollId: row.m.poll ? row.m.poll.id : ""
                                question: row.m.poll ? row.m.poll.question : ""
                                mine: row.onRight
                            } }
                        }
                    }
                }

                // the preview of its first link (the cloud reads the page: this computer never calls the site)
                AbstractButton {
                    id: linkCard
                    property var info: row.m.link ? meet.preview(row.m.link) : ({})
                    Connections {
                        target: meet
                        enabled: row.m.link !== "" && !linkCard.info.title
                        function onPreviewReady(url) { if (url === row.m.link) linkCard.info = meet.preview(url) }
                    }
                    visible: !row.m.deleted && !row.carded && !!(info.title || info.text)
                    // its texts wrapped at their width from the start, the picture's place kept while it loads: the
                    // preview has its height when the row is made (EmbedCard says why)
                    readonly property bool pictured: !!info.image && linkPicture.status !== Image.Error
                    readonly property real textWidth: Math.max(40, Math.min(bubbleColumn.Layout.maximumWidth, 420) - leftPadding - rightPadding - 10 - (pictured ? 82 : 0))
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    Layout.preferredWidth: Math.min(bubbleColumn.Layout.maximumWidth, 420)
                    implicitHeight: Math.max(linkText.implicitHeight + 20, pictured ? 84 : 0)
                    hoverEnabled: true
                    onClicked: app.openUrl(row.m.link)
                    Accessible.name: info.title || row.m.link
                    background: Rectangle {
                        radius: 12
                        color: linkCard.hovered ? row.c.hover : row.c.card
                        border.width: 1; border.color: row.c.hairline
                        Rectangle { x: 6; y: 8; width: 3; height: parent.height - 16; radius: 1.5; color: row.c.famCommunicate }
                    }
                    contentItem: RowLayout {
                        spacing: 10
                        ColumnLayout {
                            id: linkText
                            Layout.fillWidth: true; Layout.leftMargin: 10
                            spacing: 2
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.preferredWidth: linkCard.textWidth; width: linkCard.textWidth; text: linkCard.info.site || ""; font.pixelSize: 11; color: row.c.faint; elide: Text.ElideRight }
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.preferredWidth: linkCard.textWidth; width: linkCard.textWidth; text: linkCard.info.title || ""; font.pixelSize: 13; font.weight: Font.DemiBold; color: row.c.text; elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.Wrap }
                            Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.preferredWidth: linkCard.textWidth; width: linkCard.textWidth; visible: text !== ""; text: linkCard.info.text || ""; font.pixelSize: 12; color: row.c.muted; elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.Wrap }
                        }
                        Image {
                            id: linkPicture
                            visible: linkCard.pictured
                            Layout.preferredWidth: 72; Layout.preferredHeight: 72
                            source: pictures.url(linkCard.info.image || "", 144, pictures.rev)
                            sourceSize: Qt.size(144, 144)
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                        }
                    }
                }

                // its thread (Talk 25): how many answers, opens beside
                AbstractButton {
                    id: threadChip
                    visible: !row.inThread && row.m.thread > 0
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    implicitHeight: 28
                    implicitWidth: threadRow.implicitWidth + 20
                    hoverEnabled: true
                    onClicked: meet.openThread(row.m.thread, row.m.threadTitle || row.m.plain.slice(0, 60))
                    background: Rectangle { radius: 14; color: threadChip.hovered ? row.c.tint : row.c.card; border.width: 1; border.color: row.c.accentLine }
                    contentItem: Row {
                        id: threadRow
                        leftPadding: 2
                        spacing: 6
                        Icon { name: "chat"; size: 14; color: row.c.tintText; anchors.verticalCenter: parent.verticalCenter }
                        Text { textFormat: Text.PlainText;
                            anchors.verticalCenter: parent.verticalCenter
                            text: (row.m.threadTitle ? row.m.threadTitle + " · " : "") + app.plural("replies_count", row.m.threadReplies)
                            font.pixelSize: 12; font.weight: Font.DemiBold; color: row.c.tintText
                        }
                    }
                }

                // Ornis's translation
                Rectangle {
                    visible: row.translateRequest >= 0
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    Layout.maximumWidth: bubbleColumn.Layout.maximumWidth
                    implicitWidth: Math.min(bubbleColumn.Layout.maximumWidth, translated.implicitWidth + 24)
                    implicitHeight: translated.implicitHeight + 34
                    radius: 12
                    color: row.c.tint
                    Row {
                        x: 12; y: 8
                        spacing: 6
                        Icon { name: "ornis"; size: 13; color: row.c.tintText }
                        Text { textFormat: Text.PlainText; text: row.translation === "" ? app.t.ornis_working : row.explained ? app.t.tg_explained : app.t.translation; font.pixelSize: 11; font.weight: Font.DemiBold; color: row.c.tintText }
                    }
                    Text {
                        id: translated
                        x: 12; y: 26
                        width: Math.min(implicitWidth, bubbleColumn.Layout.maximumWidth - 24)
                        text: Safe.noPictures(row.translation)
                        textFormat: Text.MarkdownText
                        wrapMode: Text.Wrap
                        font.pixelSize: 14
                        color: row.c.body
                    }
                }

                // reactions
                // side by side: a Flow has no width of its own in a layout (each went under the other), so
                // it gets the width of its pills, up to the column's
                Flow {
                    id: reactionFlow
                    visible: row.m.reactions.length > 0
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    Layout.preferredWidth: Math.min(natural, bubbleColumn.Layout.maximumWidth)
                    layoutDirection: row.onRight ? Qt.RightToLeft : Qt.LeftToRight
                    spacing: 4
                    property real natural: 0
                    function measure() {
                        let w = 0
                        for (let i = 0; i < reactionPills.count; i++) {
                            const it = reactionPills.itemAt(i)
                            if (it) w += it.implicitWidth + (w > 0 ? spacing : 0)
                        }
                        natural = w
                    }
                    Repeater {
                        id: reactionPills
                        model: row.m.reactions
                        onItemAdded: Qt.callLater(reactionFlow.measure)
                        onItemRemoved: Qt.callLater(reactionFlow.measure)
                        AbstractButton {
                            id: reaction
                            required property var modelData
                            implicitHeight: 26
                            implicitWidth: reactionText.implicitWidth + 16
                            onImplicitWidthChanged: Qt.callLater(reactionFlow.measure)
                            hoverEnabled: true
                            onClicked: meet.react(row.m.id, modelData.emoji)
                            onHoveredChanged: if (hovered) meet.loadReactors(row.m.id)
                            readonly property var names: row.reactors[modelData.emoji] || []
                            ToolTip.visible: hovered && names.length > 0
                            ToolTip.delay: 400
                            // (the tooltips are plain text: Main.qml)
                            ToolTip.text: names.length > 12 ? names.slice(0, 12).join(", ") + " " + app.t.and_more.replace("%1", names.length - 12)
                                                            : names.join(", ")
                            Accessible.name: modelData.emoji + " " + modelData.count + (names.length ? " : " + names.join(", ") : "")
                            background: Rectangle {
                                radius: 13
                                color: reaction.modelData.self ? row.c.tint : (reaction.hovered ? row.c.hover : row.c.card)
                                border.width: 1
                                border.color: reaction.modelData.self ? row.c.accentLine : row.c.hairline
                            }
                            contentItem: Text { textFormat: Text.PlainText;
                                id: reactionText
                                text: reaction.modelData.emoji + " " + reaction.modelData.count
                                font.pixelSize: 13
                                color: reaction.modelData.self ? row.c.tintText : row.c.text
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                }

                // ours: sent / pending / read / not sent
                Row {
                    visible: row.mine && (row.m.failed || row.m.pending || row.m.edited || row.isLastMine)
                    Layout.alignment: row.onRight ? Qt.AlignRight : Qt.AlignLeft
                    spacing: 6
                    Text {
                        textFormat: Text.PlainText
                        visible: row.m.edited && !row.m.deleted
                        text: app.t.edited
                        font.pixelSize: 11; color: row.c.faint
                    }
                    Text { textFormat: Text.PlainText;
                        visible: !row.m.failed && text !== ""
                        text: row.m.pending ? app.t.sending : row.channel ? (row.m.read ? app.t.read : "")
                              : (row.m.read ? app.t.read + " · " : "") + app.clock(row.m.time)
                        font.pixelSize: 11; color: row.c.faint
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: row.m.failed
                        text: app.t.not_sent
                        font.pixelSize: 11; font.weight: Font.DemiBold; color: row.c.danger
                    }
                    Text {
                        visible: row.m.failed
                        text: "<a href='retry'>" + app.t.retry + "</a> · <a href='discard'>" + app.t.discard + "</a>"
                        textFormat: Text.StyledText
                        linkColor: row.c.action
                        font.pixelSize: 11
                        onLinkActivated: link => link === "retry" ? meet.retry(row.m.key) : meet.discard(row.m.key)
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !row.mine && row.m.edited && !row.m.deleted
                    text: app.t.edited
                    font.pixelSize: 11; color: row.c.faint
                }
            }
            Item { Layout.fillWidth: true }
        }
    }

    // a group: the row lit on hover, in saffron with its bar when it mentions us (behind the message)
    Rectangle {
        visible: row.channel && !row.m.system && !row.m.inAlbum && (row.hovering || row.m.mentioned || row.m.pinned)
        z: -1
        x: 0; width: row.width
        y: column.y + body.y - (row.m.grouped ? 1 : 4)
        height: body.height + (row.m.grouped ? 2 : 8)
        color: row.m.mentioned ? Qt.alpha(row.c.saffron, row.hovering ? 0.16 : 0.1)
                               : row.m.pinned && !row.hovering ? Qt.alpha(row.c.saffron, 0.05) : row.c.hover
        Rectangle {
            visible: row.m.mentioned || row.m.pinned
            width: 3; height: parent.height
            color: row.m.mentioned ? row.c.saffron : Qt.alpha(row.c.saffron, 0.6)
        }
    }

    readonly property bool isLastMine: mine && !!listView && listView.model.lastMine === index

    // on hover: quick reactions, answer, more
    Rectangle {
        id: actions
        property bool hovered: actionsHover.hovered
        visible: (row.hovering) && !row.m.system && !row.m.pending && !row.m.failed && !row.m.deleted && row.m.id > 0
        HoverHandler { id: actionsHover }
        anchors.top: parent.top
        anchors.topMargin: (row.m.day !== "" ? 34 : -6) + (row.unreadLine ? 32 : 0)
        x: row.channel ? parent.width - width - 16
                       : row.onRight ? Math.max(8, parent.width - bubble.width - width - 30) : Math.min(parent.width - width - 8, bubble.width + 66)
        width: actionsRow.implicitWidth + 8
        height: 34
        // its buttons are made when it first shows (52 items for each row otherwise)
        property bool wanted: false
        onVisibleChanged: if (visible) wanted = true
        radius: 10
        color: row.c.overlay
        border.width: 1; border.color: row.c.overlayLine
        z: 3
        Loader {
            id: actionsRow
            anchors.centerIn: parent
            active: actions.wanted
            sourceComponent: Component {
            Row {
                spacing: 0
                Repeater {
                    model: app.prefs.quick_reactions || []
                    AbstractButton {
                        required property string modelData
                        width: 30; height: 30
                        onClicked: meet.react(row.m.id, modelData)
                        contentItem: Text { textFormat: Text.PlainText; text: parent.modelData; font.pixelSize: 16; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle { radius: 8; color: parent.hovered ? row.c.hover : "transparent" }
                    }
                }
                OButton { kind: "quiet"; iconName: "smile"; height_: 30; tip: app.t.react; onClicked: { picker.active = true; picker.item.popupAt(actions, true) } }
                OButton { kind: "quiet"; iconName: "reply"; height_: 30; tip: app.t.reply; visible: row.m.replyable; onClicked: row.replyWanted(row.m) }
                // a group: answer in a thread straight from the bar (Slack), or open the one it starts
                OButton { kind: "quiet"; iconName: "chat"; height_: 30
                          tip: row.m.thread > 0 ? app.plural("replies_count", row.m.threadReplies) : app.t.thread_from
                          visible: !!(row.channel && !row.inThread && (row.m.thread > 0 || (meet.room.threads && row.m.replyable)))
                          onClicked: row.m.thread > 0 ? meet.openThread(row.m.thread, row.m.threadTitle || row.m.plain.slice(0, 60)) : row.threadWanted(row.m) }
                OButton { kind: "quiet"; iconName: "more"; height_: 30; tip: app.t.more; onClicked: { row.menuFile = null; row.showMenu(actions) } }
            }
            }
        }
    }

    // the picker, the menu and the save dialog are made when first asked, never for each row shown: hundreds of rows
    // each with its emojis, 15 menu items and a dialog stopped the window for seconds when a conversation opened (15/12)
    Loader { id: picker; active: false; sourceComponent: Component { EmojiPicker { reactions: true; onPicked: emoji => meet.react(row.m.id, emoji) } } }
    function showMenu(at) { moreMenu.active = true; moreMenu.item.popupAt(at, true) }

    function sendTo(place) { meet.askSendTo({ id: row.m.id, plain: row.m.plain || "", name: row.m.name || "" }, place) }

    property var menuFile: null      // the picture the menu's « Copier l'image » copies
    Loader { id: moreMenu; active: false; sourceComponent: Component { MeetMenu {
        OMenuItem { text: app.t.copy_image; iconName: "copy"; visible: !!row.menuFile; onTriggered: meet.copyImage(row.menuFile) }
        OMenuItem { text: app.t.reply; iconName: "reply"; visible: row.m.replyable; onTriggered: row.replyWanted(row.m) }
        OMenuItem { text: app.t.reply_private; iconName: "reply"; visible: row.m.replyable && !row.mine && row.m.actorType === "users" && !!meet.room.privateReply
                    onTriggered: meet.replyPrivately(row.m.id) }
        OMenuItem { text: app.t.copy_text; iconName: "copy"; visible: row.m.plain !== ""; onTriggered: app.copy(row.m.plain) }
        OMenuItem { text: app.t.thread_from; iconName: "chat"; visible: !!meet.room.threads && !row.inThread && row.m.thread === 0 && row.m.replyable
                    onTriggered: row.threadWanted(row.m) }
        OMenuItem { text: app.t.forward; iconName: "forward"; onTriggered: row.forwardWanted(row.m) }
        OMenuItem { text: app.t.save_as; iconName: "download"; visible: row.m.files.length === 1 || !!row.menuFile
                    onTriggered: row.saveFile(row.menuFile || row.m.files[0]) }
        OMenuItem { text: app.t.translate; iconName: "globe"; visible: row.m.plain !== "" && !row.mine
                    onTriggered: { row.translation = ""; row.explained = false; row.translateRequest = ornis.ask("translate", { text: row.m.plain }) } }
        OMenuItem { text: app.t.tg_explain; iconName: "ornis"; visible: row.m.plain !== "" && !row.mine
                    onTriggered: { row.translation = ""; row.explained = true
                                   row.translateRequest = ornis.ask("explain", { room: meet.room.name || "", lines: meet.recentLines(20), text: row.m.plain }) } }
        OMenuItem { text: app.t.copy_link_message; iconName: "link"; onTriggered: { app.copy(meet.room.link + "#message_" + row.m.id); app.toast(app.t.link_copied) } }
        OMenuItem { text: row.m.pinned ? app.t.unpin : app.t.pin; iconName: "pushpin"
                    visible: !row.inThread && (!!meet.room.moderator || meet.room.type === 1)
                    onTriggered: meet.pin(row.m.id, !row.m.pinned) }
        // « Envoyer vers… » a task, a note, a Kanban card, an event (SendToDialog), as Meet web
        OMenuItem { text: app.t.send_to; iconName: "send"; visible: row.m.id > 0 && meet.sendTargets.length > 0
                    onTriggered: row.sendTo("") }      // straight to its window, on the place used last (its tabs change it)
        OMenuItem { text: app.t.remind_hour; iconName: "clock"; onTriggered: meet.remind(row.m.id, 3600) }
        OMenuItem { text: app.t.remind_tomorrow; iconName: "clock"; onTriggered: meet.remind(row.m.id, row.secondsToTomorrow()) }
        OMenuItem { text: app.t.edit; iconName: "edit"; visible: row.editable(); onTriggered: row.editWanted(row.m) }
        // in an album, the picture under the pointer (each one is its own message)
        OMenuItem { text: app.t.delete_message; iconName: "trash"; danger: true; visible: row.mine || meet.room.moderator
                    onTriggered: meet.remove(row.menuFile && row.menuFile.message ? row.menuFile.message : row.m.id) }
    } } }


    // Talk takes a change for a day only (notes to oneself: any time)
    function editable() {
        return row.mine && !row.m.files.length && !row.m.poll && (meet.room.type === 6 || Date.now() / 1000 - row.m.time < 86400)
    }
    function secondsToTomorrow() {
        const now = new Date()
        const t = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 9, 0, 0)
        return Math.round((t - now) / 1000)
    }
    function openFile(file) {
        if (file.preview && String(file.mime).startsWith("image/")) row.imageWanted(file, [])
        else meet.openFile(file)
    }
    function saveFile(file) { saver.active = true; saver.item.file = file; saver.item.open() }
    Loader { id: saver; active: false; sourceComponent: Component { FileDialog {
        property var file: ({})
        fileMode: FileDialog.SaveFile
        title: app.t.save_as
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        selectedFile: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation) + "/" + encodeURIComponent(file.name || "")
        onAccepted: meet.saveFile(file, String(selectedFile))
    } } }

    function openLink(link) {
        if (link.startsWith("mention:")) {
            const parts = link.split(":")
            row.mentionClicked(parts[1], parts.slice(2).join(":"))
        } else if (link.startsWith("file:")) {
            const f = row.m.files.find(x => String(x.id) === link.slice(5))
            if (f) row.openFile(f); else meet.openInCloud(link.slice(5))
        } else {
            app.openUrl(link)
        }
    }
}
