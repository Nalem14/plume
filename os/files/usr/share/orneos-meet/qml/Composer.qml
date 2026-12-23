// Writing in the conversation, on a card that floats above the bottom: the text (Markdown as in Talk, Ctrl+B and
// Ctrl+I), @ for a person of the conversation, « : » for an emoji (« :fete »), « / » for a command (/gif,
// /sondage, /appel, /resumer…), emojis, GIFs (Giphy through the cloud), files (the button, pasted, dropped on
// the conversation: they wait above the field and leave with the text as their caption), a note, a task or a
// mail dropped from its app (its link), a poll, a voice message (the microphone, while the field is empty),
// « Envoyer plus tard », « Envoyer sans notifier » (for the next message); « Répondre » and « Modifier » show
// above the field. The others see that we write. « :) », « <3 »… become their emoji when the message leaves.
// The draft stays with each conversation (offline too). Entrée sends (Maj+Entrée: a new line), or Ctrl+Entrée
// in the settings. In a group (not between two people), the text selected shows a bar of formatting as in Slack
// (bold, italic, struck, code, link, quote, list: the Markdown marks around it), and the field shows the Markdown
// as it will read.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"
import "emoji.js" as Emoji

Rectangle {
    id: composer
    readonly property var c: theme.c
    readonly property bool typing: field.activeFocus
    property bool compact: false
    property var reply: null
    property var editing: null
    // in a thread (ThreadPane): the same field, without what belongs to the conversation (voice, polls, later…)
    property int thread: 0
    property bool inThread: false
    readonly property string room: meet.current
    property string token: inThread ? room + "/" + thread : room        // what its drafts are kept under
    readonly property var rows: inThread ? meet.threadMessages : meet.messages
    function say(text, answered, quiet) {
        if (inThread) meet.sendInThread(text, answered); else meet.send(text, answered, quiet)
    }
    property bool suggesting: false
    property var attachments: []          // files waiting to leave with the message: fileInfo maps
    property bool silent: false           // the next message leaves without notifying anyone
    // Ctrl+Space in the empty field: a voice message while the keys are held (released: it goes); a short press
    // keeps recording, to send or hear with the buttons
    property bool holding: false
    property double holdStart: 0
    function holdToRecord() {
        if (inThread || !voice.available || voice.recording || voice.recordingVideo || composer.editing) return
        voice.record()
        holding = true
        holdStart = Date.now()
        composer.forceActiveFocus()               // the field hides while recording: the release comes here
    }
    Keys.onReleased: event => {
        if (!holding || event.isAutoRepeat || event.key !== Qt.Key_Space) return
        holding = false
        event.accepted = true
        if (Date.now() - holdStart >= 600 && voice.recording) voice.finish(true)
        else composer.forceActiveFocus()
    }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Escape && voice.recording) { holding = false; voice.finish(false); event.accepted = true }
    }
    // × or Escape above the field: the answer or the change is let be, what was written before comes back
    function letBe() { if (editing) stopEditing(); else { reply = null; saveDraft() } }
    readonly property bool pollsAllowed: !inThread && meet.room.type === 2 || meet.room.type === 3   // Talk: group and public only
    signal laterWanted(string text)
    signal scheduledWanted(var message)
    signal suggestWanted()
    signal command(string id, string arg)
    color: "transparent"
    implicitHeight: column.implicitHeight + 24

    // added to what is written, never in its place
    function insertText(text) {
        const before = field.text.replace(/\s+$/, "")
        field.text = before ? before + (before.indexOf("\n") >= 0 ? "\n" : " ") + text : text
        focusText(); field.cursorPosition = field.length
    }
    // a message scheduled from the field: it leaves the field then only (the window may have been closed instead)
    function scheduled(room, text) {
        if (room === token && !editing && field.text.trim() === text) { field.text = ""; reply = null }
    }

    function focusText() { field.forceActiveFocus() }
    function replyTo(message) { stopEditing(); reply = message; saveDraft(); focusText() }
    // what was being written before « Modifier »: it comes back once the message is changed, or let be
    property var before: null
    function edit(message) {
        if (!editing) { saveDraft(); before = { text: field.text, reply: reply } }
        reply = null; editing = message
        field.text = message.typed !== undefined ? message.typed : message.plain
        focusText(); field.cursorPosition = field.length
    }
    function stopEditing() {
        if (!editing) return
        const b = before || { text: "", reply: null }
        editing = null; before = null
        field.text = b.text; reply = b.reply
        field.cursorPosition = field.length
    }
    function withFiles(list, links) {
        list = list.slice()
        for (const link of links) {
            const info = meet.fileInfo(String(link))
            if (info.url && !list.some(a => a.url === info.url)) list.push(info)
        }
        return list
    }
    function addFiles(links) { attachments = withFiles(attachments, links); focusText() }

    // ---- what the cloud refused after we moved on: never lost, given back above the field ----
    property var given: ({})              // conversation -> [{what, data}]
    readonly property var givenHere: given[token] || []
    function giveBack(what, room, data) {
        if (room === token && field.text === "" && !editing && !attachments.length && (what === "edit" || what === "schedule")) {
            take({ what: what, data: data }); return
        }
        const all = Object.assign({}, given)
        all[room] = (all[room] || []).concat([{ what: what, data: data }])
        given = all
    }
    function dropGiven(i) {
        const all = Object.assign({}, given)
        all[token] = givenHere.filter((g, n) => n !== i)
        given = all
    }
    function take(g) {
        if (g.what === "edit") {
            const i = rows.indexOf(String(g.data.id))
            edit(Object.assign({}, i >= 0 ? rows.get(i) : { id: g.data.id, plain: g.data.text }, { typed: g.data.text }))
        } else if (g.what === "schedule") laterWanted(g.data.text)
        else if (g.what === "scheduled") scheduledWanted(g.data)
        else if (g.what === "poll") pollDialog.start(g.data)
    }
    Connections { target: meet; enabled: !composer.inThread; function onGivenBack(what, room, data) { composer.giveBack(what, room, data) } }
    function insertLinks(items) {
        const text = items.filter(i => i && i.url).map(i => "[" + (i.title || i.url) + "](" + i.url + ")").join("\n")
        if (text) { field.insert(field.cursorPosition, (field.text && !field.text.endsWith("\n") ? " " : "") + text); focusText() }
    }
    // a group or a public conversation: formatting at hand (the bar on the selection, the Markdown shown)
    readonly property bool formatting: meet.room.type === 2 || meet.room.type === 3
    // the marks around the selection; again on a text already marked: they leave (as in Slack)
    function wrap(mark) {
        let a = field.selectionStart, b = field.selectionEnd
        const t = field.text
        // the spaces selected stay outside: « **mot **» would not read as bold
        while (a < b && /\s/.test(t[a])) a++
        while (b > a && /\s/.test(t[b - 1])) b--
        const n = mark.length
        if (a !== b && t.slice(a - n, a) === mark && t.slice(b, b + n) === mark) {
            field.remove(b, b + n); field.remove(a - n, a)
            field.select(a - n, b - n); return
        }
        const inside = t.slice(a, b)
        if (inside.startsWith(mark) && inside.endsWith(mark) && inside.length >= 2 * n) {
            field.remove(a, b); field.insert(a, inside.slice(n, inside.length - n))
            field.select(a, b - 2 * n); return
        }
        field.remove(a, b)
        field.insert(a, mark + inside + mark)
        if (a === b) field.cursorPosition = a + n
        else field.select(a + n, b + n)
    }
    // code: in a line, between backticks; over several lines, a block
    function code() {
        const inside = field.text.slice(field.selectionStart, field.selectionEnd)
        if (inside.indexOf("\n") < 0) { wrap("`"); return }
        const a = field.selectionStart
        const block = (a > 0 && field.text[a - 1] !== "\n" ? "\n" : "") + "```\n" + inside + "\n```\n"
        field.remove(a, field.selectionEnd); field.insert(a, block)
    }
    // a link on the words selected: « [mots](https://) », the address chosen, to type or paste over
    function link() {
        const a = field.selectionStart, b = field.selectionEnd
        const inside = field.text.slice(a, b)
        if (/^https?:\/\/\S+$/.test(inside)) { field.remove(a, b); field.insert(a, "[" + inside + "](" + inside + ")"); return }
        field.remove(a, b); field.insert(a, "[" + inside + "](https://)")
        field.select(a + inside.length + 3, a + inside.length + 11)
    }
    // each line of the selection begins with `prefix` (« > », « - »); all begin with it: it leaves
    function prefixLines(prefix) {
        const t = field.text
        const a = t.lastIndexOf("\n", field.selectionStart - 1) + 1
        let b = t.indexOf("\n", Math.max(field.selectionEnd - (field.selectionEnd > field.selectionStart && t[field.selectionEnd - 1] === "\n" ? 1 : 0), a))
        if (b < 0) b = t.length
        const lines = t.slice(a, b).split("\n")
        const all = lines.every(l => l.startsWith(prefix) || l === "")
        const out = lines.map(l => l === "" ? l : all ? l.slice(prefix.length) : prefix + l).join("\n")
        field.remove(a, b); field.insert(a, out)
        field.select(a, a + out.length)
    }
    // mentions as in Slack: the field shows « @Johnny Bucaille » in a chip, Talk receives « @johnny » (or « @"id" »)
    function mentionToken(p) {
        if (p.actorId === "all") return "@all"
        if (p.bot) return "@" + p.name             // an Ornis bot: its name as written (BotGateway::mentions), not a Talk id
        const id = p.actorType === "guests" ? "guest/" + p.actorId : p.actorId
        return /[\s/"]/.test(id) ? '@"' + id + '"' : "@" + id
    }
    function mentionables() {
        const people = (meet.participants || []).filter(p => !p.group && p.name)
        return meet.room.type !== 1 ? people.concat([{ actorId: "all", name: app.t.mention_all, actorType: "users" }]) : people
    }
    function encode(text) {
        const list = mentionables().map(p => ({ label: "@" + p.name, token: mentionToken(p) }))
            .sort((a, b) => b.label.length - a.label.length)
        let out = "", i = 0
        while (i < text.length) {
            const before = i === 0 ? " " : text[i - 1]
            const hit = text[i] === "@" && !/[\w@-]/.test(before)
                ? list.find(x => text.startsWith(x.label, i) && !/[\w-]/.test(text[i + x.label.length] || " ")) : null
            if (hit) { out += hit.token; i += hit.label.length } else { out += text[i]; i++ }
        }
        return out
    }
    function markMentions() {
        meet.markMentions(field.textDocument, mentionables().map(p => "@" + p.name), String(c.tintText), String(c.tint),
                          formatting, String(c.faint))
    }
    Connections { target: meet; function onRoomChanged() { composer.markMentions() } }
    Connections { target: theme; function onChanged() { composer.markMentions() } }

    function send() {
        let text = composer.encode(field.text.trim())
        if (!text && !attachments.length) return
        if (!editing && !attachments.length && commands.run(text)) return
        text = Emoji.emoticons(text)
        if (editing) {
            if (field.text.trim() !== String(editing.plain || "").trim()) meet.edit(editing.id, text)
            mentions.close()
            stopEditing()
            return
        }
        if (attachments.length) {
            const urls = attachments.map(a => a.url)
            attachments = []
            if (inThread) meet.sendFilesInThread(urls, text, reply ? reply.id : 0)
            else meet.sendFiles(urls, text, reply ? reply.id : 0, silent)
        } else say(text, reply ? reply.id : 0, silent)
        silent = false
        field.text = ""
        reply = null
        mentions.close()
        typingStop.stop()
        meet.setTyping(false)
    }

    // something already in the cloud (PickerDialogs.qml): the message answered and « sans notifier » go with it
    function pick(kind) {
        const with_ = { thread: inThread ? meet.thread.id : 0, reply: reply && !editing ? reply.id : 0, silent: !inThread && silent }
        meet.together.want(kind, with_)
    }
    Connections {
        target: meet.together.picker
        function onShared(token, thread) {
            if (token !== meet.current || thread !== (composer.inThread ? meet.thread.id : 0)) return
            if (!composer.editing) composer.reply = null
            composer.silent = false
            composer.focusText()
        }
    }

    // the draft of each conversation: its text and the message answered are kept on this computer; the files waiting,
    // a message being changed and « sans notifier », while the app runs
    property string draftToken: ""
    property var kept: ({})
    Component.onCompleted: arrive()
    function saveDraft() {
        draftTimer.stop()
        if (!draftToken || editing || inThread) return
        meet.saveDraft(field.text, reply && !reply.fromToken ? reply.id : 0, draftToken)
    }
    onTokenChanged: { leave(); arrive() }
    function leave() {
        // the last keys of the conversation left, not yet written: to its draft, not to the new one
        const thread_ = draftToken.indexOf("/") > 0
        if (draftTimer.running) saveDraft()
        if (draftToken) {
            if (attachments.length || editing || reply || silent || (thread_ && field.text))
                kept[draftToken] = { attachments: attachments, reply: reply, editing: editing, text: editing || thread_ ? field.text : "", before: before, silent: silent }
            else delete kept[draftToken]
        }
        draftToken = ""
        holding = false
        mentions.close()
        typingStop.stop()
    }
    function arrive() {
        const k = kept[token] || {}
        delete kept[token]
        attachments = k.attachments || []; silent = !!k.silent
        reply = k.reply || null; editing = k.editing || null; before = k.before || null
        field.text = editing || inThread ? k.text || "" : (meet.room.draft || "")
        field.cursorPosition = field.length
        draftToken = token
        draftTimer.stop()
        answered = !reply && !editing && !inThread ? meet.room.draftReply || 0 : 0
        findAnswered()
        markMentions()
    }
    // the message a draft answers, once the conversation's messages are here
    property int answered: 0
    function findAnswered() {
        if (!answered) return
        const i = meet.messages.indexOf(String(answered))
        if (i < 0) return
        answered = 0
        if (!reply && !editing) reply = meet.messages.get(i)
    }
    Connections {
        target: meet.messages
        enabled: composer.answered > 0
        function onModelReset() { composer.findAnswered() }
        function onRowsInserted() { composer.findAnswered() }
    }
    Connections { target: meet; function onQuitting() { composer.saveDraft() } }
    Timer { id: draftTimer; interval: 600; onTriggered: composer.saveDraft() }
    // « … écrit » for the others: on while keys come, off 4 s after the last one (or when sent)
    Timer { id: typingStop; interval: 4000; onTriggered: meet.setTyping(false) }

    // the floating card
    Surface {
        x: column.x - 8; y: column.y - 8
        width: column.width + 16; height: column.height + 16
        radius: 14
    }

    ColumnLayout {
        id: column
        x: composer.compact ? 14 : 24
        y: 12
        width: parent.width - 2 * x
        spacing: 8

        // answering / editing
        Rectangle {
            visible: composer.reply !== null || composer.editing !== null
            Layout.fillWidth: true
            implicitHeight: 44
            radius: 8
            color: composer.c.card
            border.width: 1; border.color: composer.c.hairline
            Rectangle { x: 6; y: 6; width: 3; height: parent.height - 12; radius: 1.5; color: composer.editing ? composer.c.saffron : composer.c.action }
            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 40
                spacing: 0
                Text { textFormat: Text.PlainText;
                    Layout.fillWidth: true
                    text: composer.editing ? app.t.editing : composer.reply && composer.reply.fromToken
                          ? app.t.replying_private.replace("%1", composer.reply.name).replace("%2", composer.reply.fromName || "")
                          : app.t.replying_to.replace("%1", composer.reply ? composer.reply.name : "")
                    font.pixelSize: 12; font.weight: Font.DemiBold
                    color: composer.editing ? composer.c.saffronInk : composer.c.action
                }
                Text {
                    Layout.fillWidth: true
                    text: composer.reply ? composer.reply.plain : (composer.editing ? composer.editing.plain : "")
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    font.pixelSize: 12; color: composer.c.muted
                }
            }
            OButton {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; anchors.rightMargin: 4
                kind: "quiet"; iconName: "close"; height_: 28; tip: app.t.cancel
                onClicked: composer.letBe()
            }
        }

        // refused by the cloud once we had moved on: what was typed, to take back
        Repeater {
            model: composer.givenHere
            Rectangle {
                id: back
                required property var modelData
                required property int index
                Layout.fillWidth: true
                implicitHeight: 40
                radius: 8
                color: composer.c.saffronTint
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12; anchors.rightMargin: 4
                    spacing: 6
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: app.t.given_back.replace("%1", String(back.modelData.data.text || back.modelData.data.question || "").replace(/\s*\n\s*/g, " · "))
                        elide: Text.ElideRight
                        font.pixelSize: 13; font.weight: Font.DemiBold; color: composer.c.saffronInk
                    }
                    OButton { kind: "quiet"; height_: 30; text: app.t.take_back; onClicked: { const g = back.modelData; composer.dropGiven(back.index); composer.take(g) } }
                    OButton { kind: "quiet"; height_: 30; iconName: "close"; iconSize: 12; tip: app.t.close; onClicked: composer.dropGiven(back.index) }
                }
            }
        }

        // « sans notifier » chosen for the next message
        Rectangle {
            visible: composer.silent
            Layout.preferredHeight: 28
            Layout.preferredWidth: silentRow.implicitWidth + 40
            radius: 14
            color: composer.c.saffronTint
            Row {
                id: silentRow
                x: 10; anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Icon { name: "bell"; size: 13; color: composer.c.saffronInk; anchors.verticalCenter: parent.verticalCenter }
                Text { textFormat: Text.PlainText; text: app.t.silent_next; font.pixelSize: 12; font.weight: Font.DemiBold; color: composer.c.saffronInk; anchors.verticalCenter: parent.verticalCenter }
            }
            AbstractButton {
                anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                width: 18; height: 18
                Accessible.name: app.t.cancel
                onClicked: composer.silent = false
                contentItem: Icon { name: "close"; size: 12; color: composer.c.saffronInk }
            }
        }

        // the files waiting to leave: a picture shows, the others by name; × takes one back
        Flow {
            visible: composer.attachments.length > 0
            Layout.fillWidth: true
            spacing: 8
            Repeater {
                model: composer.attachments
                Rectangle {
                    id: chip
                    required property var modelData
                    required property int index
                    width: modelData.image ? 84 : Math.min(240, chipRow.implicitWidth + 44)
                    height: modelData.image ? 84 : 44
                    radius: 10
                    color: composer.c.card
                    border.width: 1; border.color: composer.c.hairline
                    clip: true
                    Image {
                        visible: chip.modelData.image
                        anchors.fill: parent; anchors.margins: 1
                        source: chip.modelData.image ? chip.modelData.url : ""
                        sourceSize: Qt.size(168, 168)
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                    }
                    Row {
                        id: chipRow
                        visible: !chip.modelData.image
                        x: 10; anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Icon { name: String(chip.modelData.mime).indexOf("pdf") >= 0 ? "pdf" : "clip"; size: 16; color: composer.c.tintText; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text { textFormat: Text.PlainText; text: chip.modelData.name; width: Math.min(implicitWidth, 150); elide: Text.ElideMiddle; font.pixelSize: 12; font.weight: Font.Medium; color: composer.c.text }
                            Text { textFormat: Text.PlainText; text: app.size(chip.modelData.size); font.pixelSize: 11; color: composer.c.muted }
                        }
                    }
                    AbstractButton {
                        anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 4
                        width: 22; height: 22
                        Accessible.name: app.t.remove
                        onClicked: { const l = composer.attachments.slice(); l.splice(chip.index, 1); composer.attachments = l }
                        background: Rectangle { radius: 11; color: Qt.alpha("#0A192F", 0.6) }
                        contentItem: Icon { name: "close"; size: 12; color: "white" }
                    }
                }
            }
        }

        // recording a voice message (pause, stop to hear it first) or an async video capsule
        RowLayout {
            visible: !composer.inThread && (voice.recording || voice.recordingVideo)
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            spacing: 10
            OButton { kind: "quiet"; iconName: "trash"; tip: app.t.cancel; onClicked: voice.recordingVideo ? voice.stop_video(false) : voice.finish(false) }
            Rectangle {
                implicitWidth: 10; implicitHeight: 10; radius: 5
                color: voice.paused ? composer.c.muted : composer.c.danger
                SequentialAnimation on opacity { running: (voice.recording && !voice.paused) || voice.recordingVideo; loops: Animation.Infinite
                    NumberAnimation { to: 0.25; duration: 600 } NumberAnimation { to: 1; duration: 600 } }
            }
            Text { textFormat: Text.PlainText; text: app.duration(voice.elapsed) + (voice.recordingVideo ? " / 2:00" : ""); font.family: "JetBrains Mono"; font.pixelSize: 15; color: composer.c.text }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: voice.recordingVideo ? (voice.recordingMode === "screen" ? app.t.screen_capsule : app.t.video_capsule) : voice.paused ? app.t.voice_paused : composer.holding ? app.t.voice_release : app.t.recording; font.pixelSize: 13; color: composer.c.muted; elide: Text.ElideRight }
            OButton { visible: voice.recording; kind: "quiet"; iconName: voice.paused ? "mic" : "pause"; tip: voice.paused ? app.t.voice_resume : app.t.voice_pause_rec; onClicked: voice.toggle_pause() }
            OButton { visible: voice.recording; kind: "quiet"; iconName: "stop"; tip: app.t.voice_review_tip; onClicked: { composer.holding = false; voice.stop_for_review() } }
            OButton { kind: "primary"; iconName: "send"; text: app.t.send; onClicked: { composer.holding = false; voice.recordingVideo ? voice.stop_video(true) : voice.finish(true) } }
        }
        // a recording stopped to be heard before it goes
        RowLayout {
            visible: !composer.inThread && voice.review !== "" && !voice.recording && !voice.recordingVideo
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            spacing: 10
            OButton { kind: "quiet"; iconName: "trash"; tip: app.t.voice_discard; onClicked: voice.discard_review() }
            OButton {
                kind: "quiet"; iconName: voice.playing === "review" && !voice.isPaused ? "pause" : "play"
                tip: app.t.voice_listen
                onClicked: voice.play("review", { local: voice.review })
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 4; radius: 2
                color: composer.c.line
                Rectangle { width: parent.width * (voice.playing === "review" ? voice.progress : 0); height: parent.height; radius: 2; color: composer.c.action }
            }
            Text { textFormat: Text.PlainText; text: voice.playing === "review" ? app.duration(voice.position) + " / " + app.duration(voice.reviewSeconds) : app.duration(voice.reviewSeconds); font.family: "JetBrains Mono"; font.pixelSize: 13; color: composer.c.text }
            OButton { kind: "primary"; iconName: "send"; text: app.t.send; onClicked: voice.send_review() }
        }
        Connections {
            target: voice
            enabled: !composer.inThread
            // for the conversation it was recorded in, the open one or not
            function onRecordedVideo(path, room) {
                if (!room || room === composer.token) { composer.addFiles([path]); return }
                const k = composer.kept[room] || {}
                k.attachments = composer.withFiles(k.attachments || [], [path])
                composer.kept[room] = k
            }
        }

        RowLayout {
            visible: composer.inThread || !voice.recording && !voice.recordingVideo && voice.review === ""
            Layout.fillWidth: true
            spacing: 6
            OButton {
                id: addButton
                Layout.alignment: Qt.AlignBottom
                kind: "quiet"; iconName: "plus"; tip: app.t.add
                onClicked: addMenu.popupAt(addButton, true)
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Math.min(180, Math.max(40, field.implicitHeight + 4))
                radius: 10
                color: composer.c.field
                border.width: field.activeFocus ? 2 : 1
                border.color: field.activeFocus ? composer.c.action : composer.c.line
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 2
                    TextArea {
                        id: field
                        objectName: composer.inThread ? "threadField" : "composerField"
                        // narrow: « Écrire… » alone (the name of the conversation would wrap the line)
                        placeholderText: composer.inThread ? app.t.reply_in_thread : meet.room.name && composer.width >= 520 ? app.t.write_to.replace("%1", meet.room.name) : app.t.write
                        placeholderTextColor: composer.c.faint
                        wrapMode: TextArea.Wrap
                        font.pixelSize: 14
                        color: composer.c.text
                        selectionColor: composer.c.tint
                        selectedTextColor: composer.c.text
                        background: null
                        leftPadding: 10; rightPadding: 10; topPadding: 9; bottomPadding: 9
                        onTextChanged: {
                            draftTimer.restart(); mentions.update()
                            if (activeFocus && text !== "" && !composer.editing) { meet.setTyping(true); typingStop.restart() }
                            else if (text === "") { typingStop.stop(); meet.setTyping(false) }
                        }
                        Keys.onPressed: event => {
                            // a picture copied, or files copied in the file manager: attached; text: as usual
                            if (event.matches(StandardKey.Paste)) {
                                const image = meet.clipboardImage()
                                const files = image ? [image] : meet.clipboardFiles()
                                if (files.length) { composer.addFiles(files); event.accepted = true; return }
                            }
                            if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Space && !event.isAutoRepeat && field.text.trim() === "") {
                                composer.holdToRecord(); event.accepted = true; return
                            }
                            if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_B) { composer.wrap("**"); event.accepted = true; return }
                            if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_I) { composer.wrap("_"); event.accepted = true; return }
                            if (composer.formatting && (event.modifiers & Qt.ControlModifier) && (event.modifiers & Qt.ShiftModifier)) {
                                if (event.key === Qt.Key_X) { composer.wrap("~~"); event.accepted = true; return }
                                if (event.key === Qt.Key_C) { composer.code(); event.accepted = true; return }
                            }
                            if (mentions.opened && (event.key === Qt.Key_Down || event.key === Qt.Key_Up)) {
                                mentions.move(event.key === Qt.Key_Down ? 1 : -1); event.accepted = true; return
                            }
                            if (mentions.opened && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Tab)) {
                                mentions.pick(); event.accepted = true; return
                            }
                            if (event.key === Qt.Key_Escape) {
                                if (mentions.opened) mentions.close()
                                else if (composer.reply || composer.editing) composer.letBe()
                                event.accepted = true
                                return
                            }
                            if (event.key === Qt.Key_Up && field.text === "") {
                                // the last of ours, to change it (as in Talk)
                                const rows = composer.rows
                                for (let i = rows.rowCount() - 1; i >= 0 && i > rows.rowCount() - 40; i--) {
                                    const m = rows.get(i)
                                    if (m.self && !m.deleted && !m.system && m.id > 0 && !m.files.length && !m.poll
                                            && (meet.room.type === 6 || Date.now() / 1000 - m.time < 86400)) { composer.edit(m); event.accepted = true; return }
                                }
                            }
                            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                const ctrl = event.modifiers & Qt.ControlModifier
                                const shift = event.modifiers & Qt.ShiftModifier
                                if ((app.prefs.enter_sends && !shift && !ctrl) || (!app.prefs.enter_sends && ctrl)) {
                                    composer.send(); event.accepted = true
                                }
                            }
                        }
                    }
                }
            }
            OButton {
                id: emojiButton
                Layout.alignment: Qt.AlignBottom
                kind: "quiet"; iconName: "smile"; tip: app.t.emoji
                onClicked: emoji.popupAt(emojiButton, true)
            }
            OButton {
                id: gifButton
                Layout.alignment: Qt.AlignBottom
                kind: "quiet"; text: "GIF"; tip: app.t.gif_tip
                onClicked: gifs.show(gifButton, "")
            }
            OButton {
                id: capsuleButton
                visible: !composer.inThread && (voice.videoAvailable || voice.screenAvailable) && field.text.trim() === "" && !composer.editing && !composer.attachments.length
                Layout.alignment: Qt.AlignBottom
                kind: "quiet"; iconName: "video"; tip: app.t.video_capsule
                onClicked: {
                    if (voice.videoAvailable && voice.screenAvailable)
                        capsuleMenu.open()
                    else if (voice.screenAvailable)
                        screenPicker.askCapsule()
                    else
                        voice.recordVideo()
                }
                MeetMenu {
                    id: capsuleMenu
                    y: -implicitHeight - 6
                    OMenuItem { visible: voice.videoAvailable; text: app.t.capsule_camera; iconName: "video"; onTriggered: voice.recordVideo() }
                    OMenuItem { visible: voice.screenAvailable; text: app.t.capsule_screen; iconName: "screen"; onTriggered: screenPicker.askCapsule() }
                }
            }
            OButton {
                visible: !composer.inThread && voice.available && field.text.trim() === "" && !composer.editing && !composer.attachments.length
                Layout.alignment: Qt.AlignBottom
                kind: "quiet"; iconName: "mic"; tip: app.t.voice_message + "  (" + app.t.voice_hold_key + ")"
                onClicked: voice.record()
            }
            OButton {
                visible: composer.inThread || !(voice.available && field.text.trim() === "" && !composer.editing && !composer.attachments.length)
                Layout.alignment: Qt.AlignBottom
                kind: "primary"; iconName: composer.editing ? "check" : "send"
                tip: (composer.editing ? app.t.save : app.t.send) + (composer.editing || composer.inThread ? "" : " · " + app.t.hold_for_later)
                enabled: field.text.trim() !== "" || composer.attachments.length > 0
                onClicked: composer.send()
                onPressAndHold: if (!composer.editing && !composer.inThread) composer.laterWanted(field.text.trim())
            }
        }
    }

    EmojiPicker {
        id: emoji
        objectName: composer.inThread ? "threadEmoji" : "composerEmoji"
        onPicked: e => { field.insert(field.cursorPosition, e); field.forceActiveFocus() }
    }

    MeetMenu {
        id: addMenu
        OMenuItem { text: app.t.share_file; iconName: "clip"; onTriggered: files.open() }
        OMenuItem { text: app.t.pk_drive; iconName: "folder"; onTriggered: composer.pick("drive") }
        OMenuItem { text: app.t.pk_note; iconName: "note"; onTriggered: composer.pick("note") }
        OMenuItem { text: app.t.tg_new; iconName: "document"; onTriggered: meet.together.want("document", { thread: composer.inThread ? meet.thread.id : 0 }) }
        OMenuItem { text: app.t.tg_location; iconName: "location"; visible: !composer.inThread; onTriggered: meet.together.want("location", {}) }
        OMenuItem { text: app.t.new_poll; iconName: "list"; visible: composer.pollsAllowed; onTriggered: pollDialog.start() }
        OMenuItem { text: app.t.send_later; iconName: "clock"; visible: !composer.inThread; onTriggered: composer.laterWanted(composer.editing ? "" : field.text.trim()) }
        OMenuItem { text: app.t.suggest_replies; iconName: "ornis"; visible: !composer.inThread; enabled: !composer.suggesting; onTriggered: composer.suggestWanted() }
        OMenuItem { text: app.t.new_thread; iconName: "chat"; visible: !composer.inThread && !!meet.room.threads; onTriggered: threadDialog.open() }
        // with a text: it leaves now, silently; without: the next message will (a chip above the field says so)
        OMenuItem { text: app.t.silent_send; iconName: "bell"; visible: !composer.inThread
                    onTriggered: { if (field.text.trim()) { composer.silent = true; composer.send() } else { composer.silent = true; composer.focusText() } } }
    }

    FileDialog {
        id: files
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.HomeLocation)
        fileMode: FileDialog.OpenFiles
        title: app.t.share_file
        onAccepted: composer.addFiles(selectedFiles.map(u => String(u)))
    }

    PollDialog { id: pollDialog }

    // the formatting of the text selected, above it (a group only): it never takes the focus from the field
    Rectangle {
        id: formatBar
        objectName: composer.inThread ? "threadFormatBar" : "formatBar"
        // where the selection begins: read once when the selection changes (never a binding on the field's text or
        // width, which lays the text out again at each change)
        property rect at: Qt.rect(0, 0, 0, 0)
        function place() {
            if (composer.formatting && field.selectionStart !== field.selectionEnd)
                at = field.positionToRectangle(field.selectionStart)
        }
        Connections {
            target: field
            enabled: composer.formatting
            function onSelectionStartChanged() { Qt.callLater(formatBar.place) }
            function onSelectionEndChanged() { Qt.callLater(formatBar.place) }
        }
        visible: composer.formatting && field.activeFocus && field.selectionStart !== field.selectionEnd && !mentions.opened
        z: 10
        width: formatRow.implicitWidth + 8
        height: formatRow.implicitHeight + 8
        radius: 10
        color: composer.c.card
        border.width: 1; border.color: composer.c.line
        x: { const p = field.mapToItem(composer, at.x, 0); return Math.max(8, Math.min(p.x - width / 2, composer.width - width - 8)) }
        y: field.mapToItem(composer, 0, at.y).y - height - 6
        Row {
            id: formatRow
            anchors.centerIn: parent
            spacing: 2
            Repeater {
                model: [
                    { icon: "bold", tip: app.t.fmt_bold, run: () => composer.wrap("**") },
                    { icon: "italic", tip: app.t.fmt_italic, run: () => composer.wrap("_") },
                    { icon: "strike", tip: app.t.fmt_strike, run: () => composer.wrap("~~") },
                    { icon: "code", tip: app.t.fmt_code, run: () => composer.code() },
                    { icon: "link", tip: app.t.fmt_link, run: () => composer.link() },
                    { icon: "quote", tip: app.t.fmt_quote, run: () => composer.prefixLines("> ") },
                    { icon: "list", tip: app.t.fmt_list, run: () => composer.prefixLines("- ") }
                ]
                delegate: OButton {
                    required property var modelData
                    kind: "quiet"; iconName: modelData.icon; tip: modelData.tip
                    height_: 30; iconSize: 16
                    focusPolicy: Qt.NoFocus
                    onClicked: modelData.run()
                }
            }
        }
    }

    GifPicker {
        id: gifs
        onPicked: url => { composer.say(url, composer.reply ? composer.reply.id : 0, false); composer.reply = null; composer.focusText() }
    }

    // a new thread: its title, then the message as its first one
    ODialog {
        id: threadDialog
        title: app.t.new_thread
        tint: composer.c.famCommunicate
        onOpened: {
            threadText.text = field.text.trim()
            threadTitle.text = threadText.text.split("\n")[0].slice(0, 60)
            threadTitle.forceActiveFocus(); threadTitle.selectAll()
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.new_thread_lead; wrapMode: Text.WordWrap; font.pixelSize: 13; color: composer.c.muted }
        OTextField { id: threadTitle; Layout.fillWidth: true; placeholderText: app.t.thread_title; onAccepted: threadText.forceActiveFocus() }
        OTextArea { id: threadText; Layout.fillWidth: true; Layout.preferredHeight: 110; placeholderText: app.t.thread_first }
        footer: [
            OButton { text: app.t.cancel; onClicked: threadDialog.close() },
            OButton {
                id: startThread
                kind: "primary"; text: app.t.create
                enabled: threadText.text.trim() !== ""
                onClicked: { meet.startThread(threadTitle.text, Emoji.emoticons(composer.encode(threadText.text.trim())), true); if (!composer.editing) field.text = ""; threadDialog.close() }
            }
        ]
    }

    // the commands: « / » at the start of the field. Their names in French, English and German all work.
    QtObject {
        id: commands
        readonly property var list: [
            { id: "gif", names: ["gif"], arg: true },
            { id: "poll", names: ["sondage", "poll", "umfrage"] },
            { id: "call", names: ["appel", "call", "anruf"] },
            { id: "video", names: ["visio", "video"] },
            { id: "file", names: ["fichier", "file", "datei"] },
            { id: "thread", names: ["fil", "thread"], arg: true },
            { id: "silent", names: ["silencieux", "silent", "leise"], arg: true },
            { id: "later", names: ["plus-tard", "later", "spaeter"], arg: true },
            { id: "meeting", names: ["reunion", "meeting", "besprechung"] },
            { id: "summary", names: ["resumer", "summary", "zusammenfassen"] },
            { id: "minutes", names: ["compte-rendu", "minutes", "protokoll"] },
            { id: "tasks", names: ["taches", "tasks", "aufgaben"] },
            { id: "ask", names: ["ornis", "ask", "fragen"], arg: true },
            { id: "search", names: ["chercher", "search", "suchen"], arg: true },
            { id: "code", names: ["code"] },
            { id: "shrug", names: ["shrug", "bof"], arg: true }
        ]
        function name(c) { return app.t["cmd_" + c.id] }
        function find(word) {
            const w = Emoji.fold(word)
            return list.find(c => c.names.indexOf(w) >= 0 || Emoji.fold(name(c)) === w)
        }
        // what this conversation can do: Talk takes polls in group and public conversations only, threads where it has them
        readonly property var threaded: ["gif", "file", "code", "shrug"]
        function usable(c) { if (composer.inThread) return threaded.indexOf(c.id) >= 0; return (c.id !== "poll" || composer.pollsAllowed) && (c.id !== "thread" || !!meet.room.threads) }
        function matching(q) {
            q = Emoji.fold(q)
            return list.filter(c => usable(c) && (c.names.some(n => n.indexOf(q) === 0) || Emoji.fold(name(c)).indexOf(q) === 0))
        }
        // the whole text is a command: done, true; anything else (a path, an unknown word) is a message
        function run(text) {
            const m = text.match(/^\/(\S+)(?:\s+([\s\S]*))?$/)
            const c = m ? find(m[1]) : null
            if (!c || !usable(c)) return false
            const arg = (m[2] || "").trim()
            field.text = ""
            if (c.id === "gif") gifs.show(gifButton, arg)
            else if (c.id === "poll") pollDialog.start()
            else if (c.id === "file") files.open()
            else if (c.id === "thread") { field.text = arg; threadDialog.open() }
            else if (c.id === "silent") { composer.silent = true; if (arg) { field.text = arg; composer.send() } }
            else if (c.id === "later") { field.text = arg; composer.laterWanted(arg) }
            else if (c.id === "code") { field.text = "```\n\n```"; field.cursorPosition = 4 }
            else if (c.id === "shrug") { composer.say((arg ? arg + " " : "") + "¯\\_(ツ)_/¯", composer.reply ? composer.reply.id : 0, false); composer.reply = null }
            else composer.command(c.id, arg)
            return true
        }
    }

    // @ the people of the conversation (and « tout le monde »), « : » an emoji, « / » a command
    MeetMenu {
        id: mentions
        property var matches: []
        property string mode: "mention"
        property int chosen: 0
        property int start: -1
        implicitWidth: mode === "command" ? 360 : 264
        y: -implicitHeight - 4          // follows its height: fewer matches, still just above the field
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        focus: false
        function place() {
            chosen = 0
            if (!matches.length) { close(); return }
            const p = field.mapToItem(composer, field.cursorRectangle.x, 0)
            x = Math.max(8, Math.min(p.x, composer.width - implicitWidth - 8))
            if (!opened) open()
        }
        function update() {
            const before = field.text.slice(0, field.cursorPosition)
            const slash = before.match(/^\/(\S{0,20})$/)
            if (slash && !composer.editing) {
                mode = "command"; start = 0
                matches = commands.matching(slash[1]).map(c => ({ command: c }))
                place(); return
            }
            // « : » alone or followed by a word, a face (« :D », « ;) », « <3 »): their emojis
            const word = before.match(/(^|\s)(:[^\s:]{0,24}|[^\s:@\/][^\s]{1,2})$/)
            const faces = word ? Emoji.suggest(word[2], app.prefs.recent_emojis || [], 8) : []
            if (faces.length) {
                mode = "emoji"; start = field.cursorPosition - word[2].length
                matches = faces
                place(); return
            }
            const m = before.match(/(^|\s)@([^\s@]{0,30})$/)
            mode = "mention"
            if (!m) { close(); return }
            start = field.cursorPosition - m[2].length - 1
            const q = Emoji.fold(m[2])
            const people = meet.participants.filter(p => !p.self && !p.group && (!p.bot || p.mayWake) && (Emoji.fold(p.name).indexOf(q) >= 0 || Emoji.fold(p.actorId).indexOf(q) >= 0))
            const all = meet.room.type !== 1 && "all".indexOf(q) === 0 ? [{ actorId: "all", name: app.t.mention_all, actorType: "users", avatar: "" }] : []
            matches = all.concat(people).slice(0, 8)
            place()
        }
        function move(d) { chosen = (chosen + d + matches.length) % matches.length }
        function pick() {
            const p = matches[chosen]
            if (!p) return
            if (mode === "emoji") {
                field.remove(start, field.cursorPosition)
                field.insert(start, p.emoji)
                const recent = app.prefs.recent_emojis || []
                app.setPref("recent_emojis", [p.emoji].concat(recent.filter(r => r !== p.emoji)).slice(0, 16))
                close(); field.forceActiveFocus(); return
            }
            if (mode === "command") {
                close()
                if (p.command.arg) { field.text = "/" + commands.name(p.command) + " "; field.cursorPosition = field.length; field.forceActiveFocus() }
                else commands.run("/" + p.command.names[0])
                return
            }
            // the name, as Slack shows it (a chip in the field); Talk's « @id » is written at sending (encode)
            field.remove(start, field.cursorPosition)
            field.insert(start, "@" + p.name + " ")
            close()
            field.forceActiveFocus()
        }
        Repeater {
            model: mentions.matches
            AbstractButton {
                id: who
                required property var modelData
                required property int index
                width: mentions.implicitWidth - 14
                implicitHeight: 40
                hoverEnabled: true
                onClicked: { mentions.chosen = index; mentions.pick() }
                // the choice (arrows) in the accent's tint with its bar, the pointer lighter: both seen on the menu's card
                background: Rectangle {
                    radius: 8
                    color: who.index === mentions.chosen ? composer.c.tint : who.hovered ? Qt.alpha(composer.c.tint, 0.55) : "transparent"
                    Rectangle {
                        visible: who.index === mentions.chosen
                        x: 2; y: 8; width: 3; height: parent.height - 16; radius: 1.5
                        color: composer.c.accent
                    }
                }
                onHoveredChanged: if (hovered) mentions.chosen = index
                contentItem: RowLayout {
                    spacing: 10
                    RoomAvatar { visible: mentions.mode === "mention" && !who.modelData.bot; Layout.leftMargin: 8; size: 26; source: who.modelData.avatar || ""; name: who.modelData.name || "" }
                    BotFace { visible: mentions.mode === "mention" && !!who.modelData.bot && !!who.modelData.face; Layout.leftMargin: 8; size: 26; face: who.modelData.face || ({}) }
                    Text { visible: mentions.mode === "emoji"; Layout.leftMargin: 8; textFormat: Text.PlainText; text: who.modelData.emoji || ""; font.pixelSize: 20 }
                    Text { visible: mentions.mode === "command"; Layout.leftMargin: 8; textFormat: Text.PlainText; text: who.modelData.command ? "/" + commands.name(who.modelData.command) : ""
                           font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium; color: composer.c.action }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: mentions.mode === "command" ? 12 : 14
                           color: mentions.mode === "mention" ? composer.c.text : composer.c.muted
                           text: mentions.mode === "mention" ? (who.modelData.name || "") : mentions.mode === "emoji" ? (who.modelData.face || (who.modelData.code ? ":" + who.modelData.code + ":" : ""))
                                 : (who.modelData.command ? app.t["cmd_" + who.modelData.command.id + "_d"] : "") }
                }
            }
        }
    }
    // the screen of a screen capsule: chosen and confirmed before anything is recorded
    ScreenPicker { id: screenPicker }
}
